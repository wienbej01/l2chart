## Research-mode extensions

```md
# L2Viz — Follow-up: Research-Mode Extensions (Multi-session Stats, ML Labeling)

This follow-up adds **research-mode** capabilities on top of the manual-trading v1:
- Multi-session analytics across rotating *stocks-in-play*
- Feature store suitable for ML
- Labeling pipelines (event-based + outcome-based)
- Evaluation harness with anti-overfit guardrails

Assumption: v1 already records `trades/quotes/l2_events/bars/features/meta`.

---

## R1 — Multi-session “SIP Cohort” Analytics

### Goal
Analyze many tickers across many days without relying on ticker continuity, by grouping sessions into **behavior cohorts** (“stocks in play” regimes).

### Deliverables
- `research/` package + CLI
- Session index database (DuckDB)
- Summary tables + plots exports

### Tasks
1) Build a session index
- Create `research/session_index.py`
- Ingest all `meta.json` + parquet paths into **DuckDB** (recommended) or SQLite.
- Track:
  - symbol
  - date
  - session_id
  - data quality stats
  - inferred liquidity tier (from median spread, median depth-to-5t, 10s volume)

2) Compute per-session aggregates
- `research/aggregate_session.py` outputs:
  - liquidity metrics: median spread, median depth-to-2/5/10, void index stats
  - flow metrics: CVD distribution, sweep rate
  - level interaction: absorption frequency at VWAP, pull burst rate near touch
  - volatility: ATR(1m), range, realized vol proxies

3) Define SIP cohort clustering
- `research/cohorts.py`:
  - feature vector per session (normalized robustly)
  - cluster (k-means / HDBSCAN optional) into cohorts like:
    - “thin book / high sweep”
    - “thick book / absorption-heavy”
    - “grindy / low sweep”
- Output: cohort_id per session in DuckDB

### Acceptance criteria
- You can run: `python -m l2viz research index --root recordings/`
- You can run: `python -m l2viz research cohort --date 2026-01-01:2026-02-01`
- Produces:
  - `session_summary.parquet`
  - `cohort_assignments.parquet`

---

## R2 — Feature Store for ML (Event-aligned + Bar-aligned)

### Goal
Produce consistent datasets for ML models:
- **Bar-aligned** (1m/2m/5m rows)
- **Event-aligned** (key moments: sweeps, level touches, pull bursts)

### Deliverables
- `featureset_v1` spec with exact columns
- Exporter writing `ml_features.parquet` + `dataset_meta.json`

### Tasks
1) Feature set schema (bar-aligned)
For each bar (1m primary):
- price features: returns, range, close-vwap, distance to PDH/PDL
- L2 features: depth_to_2/5/10 (bid/ask), void_index, microprice_bias stats
- flow: CVD(10/30) at bar end, sweep_count in bar
- level tags: absorption_score near VWAP, pull_ratio near VWAP, refill_count
- data quality flags

2) Feature set schema (event-aligned)
Create rows when any trigger occurs:
- sweep detected
- absorption crosses threshold at VWAP
- pull burst flagged near touch
- price touches VWAP/PDH/PDL zone
Each row includes:
- timestamp
- event_type
- features snapshot (same columns as bar-aligned where possible)
- forward labels placeholders (to be filled by labeling module)

3) Exporter
- `research/export_ml.py`:
  - loads recorded session
  - computes aligned datasets
  - writes:
    - `ml/bar_1m_features.parquet`
    - `ml/event_features.parquet`
    - `ml/dataset_meta.json`

### Acceptance criteria
- Dataset export runs for a session in < 1–2 minutes
- Columns stable across sessions
- No missing files; fail loud if required raw inputs absent

---

## R3 — ML Labeling: Outcomes, Barriers, and Microstructure Events

### Goal
Generate labels suitable for:
- classification (up/down/flat)
- regression (future return / MAE)
- event prediction (sweep next 10s)
- trade simulation labels (triple-barrier)

### Deliverables
- `label_spec.yaml`
- Label generator outputs `labels.parquet`
- Joiner produces `ml_training.parquet`

### Labeling modes

#### A) Triple-barrier labels (bar-aligned)
Parameters (per cohort or global):
- horizon: 30s / 60s / 5m
- upper/lower barrier: k * ATR(1m) or fixed ticks (for SIP scalps often ticks are better)
- neutral zone: small band to reduce noise

Output:
- `tb_label` ∈ {+1,0,-1}
- `tb_time_to_hit`
- `tb_return_at_horizon`

#### B) Event-conditional labels (event-aligned)
For each event row:
- `fwd_return_10s/30s/60s`
- `max_adverse_excursion`, `max_favorable_excursion` in horizon
- `did_sweep_next_10s` (binary)
- `did_cross_vwap_next_60s` (binary)

#### C) “Execution pain” labels
Useful for manual-to-auto transition:
- `slippage_proxy`: mid at event time vs mid after 1s/3s
- `air_pocket_followthrough`: void_index high + large move probability

### Tasks
- `research/labeling.py` implementing:
  - robust horizon sampling
  - tick-size aware calculations
  - optional cohort-specific calibration (different barriers by cohort)

### Acceptance criteria
- Labels reproducible (seeded, deterministic)
- Label distribution sanity checks:
  - no single class > 80% unless flagged
- Outputs join cleanly with feature datasets

---

## R4 — Backtest-lite Evaluation Harness (Anti-overfit Gates)

### Goal
A simple evaluation loop that prevents you from “discovering edges” that are actually noise.

### Deliverables
- Walk-forward split by **date**, not random
- Cohort-aware splits (train on cohort A, test on cohort A/B)
- Metrics report + leakage checks

### Tasks
1) Splits
- `research/splits.py`
- Default:
  - train: older dates
  - validation: recent dates
  - test: most recent block
- Optional:
  - leave-one-symbol-out within a date block
  - cohort holdout (train on some cohorts, test on others)

2) Baselines
- Always compute:
  - naive momentum baseline
  - mean reversion baseline
  - random predictor baseline
If your model can’t beat baselines, it’s not alpha, it’s arts and crafts.

3) Gates
- Data leakage checks:
  - no future bars used
  - all features timestamped <= label time
- Stability checks:
  - performance variance across sessions
  - performance by cohort
- Report:
  - accuracy/F1 for classification
  - IC for regression
  - calibration curves
  - per-session PnL proxy (optional)

### Acceptance criteria
- One command produces a full report folder:
  - `python -m l2viz research eval --dataset ml_training.parquet`
- Fails loud on leakage
- Saves metrics + plots

---

## R5 — Semi-automatic Annotation (Human-in-the-loop)

### Goal
Let you label “good” vs “bad” setups during replay and save to a training set.

### Deliverables
- UI hotkeys + annotation panel
- Annotations saved to `annotations.parquet`

### Tasks
- In replay UI:
  - hotkeys: mark event as “A+ setup”, “avoid”, “noise”
  - store:
    - ts, symbol, cohort_id, screenshot optional, notes
- Join with event_features to build supervised “pattern classifier”

### Acceptance criteria
- You can annotate quickly without pausing trading logic
- Labels survive session reload

---

## R6 — Research-mode Visualizations

### Deliverables
- Session summary dashboards (export to HTML or PNG)
- Cohort comparison plots

### Must-have plots
- absorption score distribution by cohort
- pull burst frequency by cohort
- void index vs sweep probability
- CVD divergence vs reversal probability
- heatmap “stability” score vs follow-through

---

## Suggested Research Threshold Packs (for labeling)

Because tickers rotate daily, tune by **session liquidity tier**:
- Tier 1: very liquid (median spread 1 tick, high depth)
- Tier 2: medium
- Tier 3: thin/volatile SIP (wider spreads, frequent voids)

Create `research_threshold_packs.yaml` that maps tier->barriers:
- barrier in ticks (preferred) + fallback ATR scaling

---

## Execution order (recommended)

1) R1 session index + cohorts
2) R2 feature store export
3) R3 labeling
4) R4 evaluation harness + gates
5) R5 human annotation
6) R6 visualization polish

---

## Codex-CLI prompt template for research sprints

When you start research implementation, use this template:

“You are implementing L2Viz research-mode extension R#. Hard constraints: deterministic, no leakage, date-based splits, cohort-aware, parquet outputs, fail loud on missing files, stable schemas. Produce CLI commands, tests, and a short README under research/ describing dataset schemas and evaluation methodology.”
```
