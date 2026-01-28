```md
# L2Viz — Alpha Candidates vs Context Features + Alpha Registry & Gating Logic (Codex-CLI Build Spec)

This document specifies:
1) Which `featureset_v1` columns are **alpha candidates** vs **context-only**
2) A concrete **alpha registry + gating** architecture that Codex-CLI can implement

Scope: US equities, SIP tickers, IB top-10 L2, live + replay.

---

## Part A — Feature Taxonomy: Alpha Candidates vs Context-Only

### Definitions
- **Alpha candidate**: can plausibly improve expectancy *after costs* when used as a predictor/condition for entry/exit within a short horizon.
- **Context-only**: improves interpretation, risk, or filtering, but is rarely a direct predictor across regimes; typically used for gating, normalization, or safety.

### A1) Alpha candidates (Tier 1: highest ROI)
These are the features most likely to yield **conditional** alpha, especially when gated by cohort.

**Order-flow + travel**
- `cvd_10s`, `cvd_30s`, `cvd_10s_norm`, `cvd_30s_norm`
- `sweep_cnt_1m`, `sweep_buy_cnt_1m`, `sweep_sell_cnt_1m`, `sweep_max_run_ticks_1m`
- (event-aligned) `event_type=SWEEP`, `event_strength`

**Liquidity structure / thinness**
- `void_frac_x2`, `void_frac_x5`, `void_frac_x10`
- `depth_total_x2`, `depth_total_x5`, `depth_total_x10`
- `depth_imb_x2`, `depth_imb_x5`, `depth_imb_x10`

**Key-level interaction**
- `absorption_score_vwap_last`, `absorption_score_vwap_max_1m`
- `pull_ratio_near_touch_max_1m`, `pull_removed_shares_max_1m`
- `refill_cnt_vwap_1m`
- (event-aligned) `event_type=ABSORB_CROSS`, `PULL_BURST`, `VWAP_TOUCH`

These drive “accept vs reject”, “continue vs fade”, and “clean travel vs chop”.

### A2) Alpha candidates (Tier 2: situational / execution alpha)
Often useful as *trade selection + execution* rather than direction.

- `microprice_bias_ticks` (very short horizon)
- `inside_imbalance`
- `spread_mid_ticks`
- `depth_bid_x2/x5/x10`, `depth_ask_x2/x5/x10` (absolute levels; better used as normalized features)

### A3) Context-only (Tier 0: foundation, gating, normalization)
These are essential but not “alpha” by themselves.

**Price backbone / normalization**
- `tick_size`
- `o,h,l,c,v`, `ret_1m`, `range_1m`, `body_1m`
- `atr_14_1m`, `atr_14_1m_median` (session summary)
- `mid_px`, `bid_px`, `ask_px` (raw state)

**Level distances** (usually gating/context)
- `dist_to_vwap_ticks`, `dist_to_pdh_ticks`, `dist_to_pdl_ticks`
- `pdh`, `pdl`, `vwap`

**Data quality**
- `dq_*` fields (`dq_is_degraded`, staleness, gaps, unknown aggressor)
These should gate and/or mask signals.

### A4) “Quarantine” features (tempting, but high overfit risk)
Implement for UI/research visualization, but treat as **non-alpha** unless proven robust.
- `depth_imb_x10` (farther from touch within top10 is still fragile)
- any “composite score” without cohort gating
- any feature derived from assumed order intent

---

## Part B — Alpha Forest Architecture (Registry + Gating)

### Key principles
- **Many small alphas**, each with:
  - narrow activation conditions
  - short horizon
  - explicit kill-switch conditions
- Alphas must be **gated**, not averaged.
- A “forest” is a **router**: select active alpha(s) by regime and conditions.

---

## B1) Core abstractions

### `AlphaSignal`
Represents one alpha hypothesis.
- inputs: `FeatureSlice` (live) or event-aligned row (research)
- outputs: `SignalDecision`

`SignalDecision` fields:
- `alpha_id`
- `ts`
- `symbol`
- `direction` ∈ {LONG, SHORT, FLAT}
- `confidence` ∈ [0,1]
- `horizon_s` (int)
- `entry_style` ∈ {PASSIVE, AGGRESSIVE, NONE}
- `risk_hint` (dict) e.g. stop_ticks, target_ticks
- `explain` (short string)

### `Gate`
A boolean predicate over the current state.
- can reference:
  - features
  - cohort id
  - data quality flags
  - time-of-day (optional)
- must have a short `name` and `reason` text for UI/logging.

### `AlphaRegistry`
Loads alpha definitions from YAML; instantiates AlphaSignals and Gates.

### `AlphaRouter`
The forest engine.
- evaluates all alphas for a symbol at time t
- filters by gates
- ranks candidates
- selects **at most 1** (or at most K) to be active
- emits final decision + diagnostic info.

---

## B2) Concrete file/dir layout for Codex

```

l2viz/
research/
alpha_eval.py
alpha_registry.yaml
label_spec.yaml
l2viz/
alpha/
**init**.py
base.py          # AlphaSignal, Gate, Decision dataclasses
gates.py         # reusable gate predicates
alphas/
absorption_fade.py
void_continuation.py
pull_flush.py
cvd_divergence_fade.py
registry.py      # loads YAML -> objects
router.py        # gating + selection logic
scoring.py       # confidence scoring helpers
engine/
...
ui/
...

````

---

## B3) Alpha registry YAML spec

File: `research/alpha_registry.yaml`

```yaml
registry_id: alpha_forest_v1

global_gates:
  - id: gate_data_quality
    type: data_quality
    params:
      require_not_degraded: true

  - id: gate_market_hours
    type: market_hours
    params:
      start_hhmm: "09:35"
      end_hhmm: "15:55"
      timezone: "America/New_York"

alphas:
  - alpha_id: A1_absorption_fade
    module: l2viz.alpha.alphas.absorption_fade
    class: AbsorptionFadeAlpha
    priority: 50
    horizon_s: 60
    direction: BOTH
    cohort_gate:
      allow: ["C_absorb_thick", "C_grindy_thick"]
    gates:
      - type: key_level_proximity
        params: { level: "VWAP", max_dist_ticks: 2 }
      - type: min_liquidity
        params: { min_depth_total_x5: 5000, max_void_frac_x5: 0.30 }
    params:
      absorbed_score_min: 500
      min_aggr_shares: 800
      pull_ratio_max: 0.55
      cvd_align_required: false
      entry_style: PASSIVE

  - alpha_id: A2_void_continuation
    module: l2viz.alpha.alphas.void_continuation
    class: VoidContinuationAlpha
    priority: 60
    horizon_s: 30
    direction: TREND
    cohort_gate:
      allow: ["C_thin_sweep", "C_thin_volatile"]
    gates:
      - type: min_void
        params: { min_void_frac_x5: 0.40 }
      - type: sweep_recent
        params: { within_s: 20, min_sweep_ticks: 4 }
      - type: flow_alignment
        params: { cvd_10s_norm_min: 0.10 }
    params:
      entry_style: AGGRESSIVE
      stop_ticks: 4
      target_ticks: 8

  - alpha_id: A3_pull_flush
    module: l2viz.alpha.alphas.pull_flush
    class: PullFlushAlpha
    priority: 55
    horizon_s: 20
    direction: BOTH
    cohort_gate:
      allow: ["C_thin_sweep", "C_absorb_thick", "C_mixed"]
    gates:
      - type: pull_burst
        params: { removed_min: 2000, pull_ratio_min: 0.7 }
      - type: no_refill
        params: { max_refill_cnt_vwap_1m: 0 }
    params:
      entry_style: AGGRESSIVE
      stop_ticks: 3
      target_ticks: 6
````

Notes:

* `cohort_id` comes from your R1/R2 pipeline (stored in DuckDB and optionally attached in live via simple rules until ML cohorting is online).
* Each alpha has **its own gates**.

---

## B4) Standard gates (implement as reusable predicates)

Implement in `l2viz/alpha/gates.py`:

* `DataQualityGate(require_not_degraded: bool)`
* `MarketHoursGate(start_hhmm, end_hhmm, tz)`
* `KeyLevelProximityGate(level, max_dist_ticks)`
* `MinLiquidityGate(min_depth_total_x5, max_void_frac_x5)`
* `MinVoidGate(min_void_frac_x5)`
* `SweepRecentGate(within_s, min_sweep_ticks)`
* `FlowAlignmentGate(cvd_10s_norm_min)`
* `PullBurstGate(removed_min, pull_ratio_min)`
* `NoRefillGate(max_refill_cnt_vwap_1m)`

Each gate returns:

* `passed: bool`
* `reason: str` (for UI trace)

---

## B5) Alpha scoring & selection (router rules)

### Selection rules (forest behavior)

1. Evaluate all alphas for symbol at time t
2. Apply:

   * global gates
   * cohort gate
   * alpha-specific gates
3. Compute alpha decision + confidence
4. Pick the **highest priority** alpha among those with confidence ≥ threshold
5. If multiple tie in priority, pick highest confidence
6. If none pass, emit FLAT

### Confidence requirements

Global minimum confidence:

* trade mode: `min_conf = 0.55` (start conservative)

### Conflict rules

If an alpha emits LONG and another emits SHORT:

* do **not** net them
* pick winner by priority then confidence

Implementation detail: allow optional “K=2” mode for monitoring multiple candidates, but only one is “active”.

---

## Part C — Mapping current features to alpha candidates (practical combos)

Use these as starting alpha definitions (v1 forest).

### A1 — Absorption Fade (VWAP)

Inputs:

* `absorption_score_vwap_last`
* `pull_ratio_last` or `pull_ratio_near_touch_max_1m`
* `depth_total_x5`
* `void_frac_x5`
* `dist_to_vwap_ticks`

Logic:

* if within 2 ticks of VWAP and absorption high and pull low and void low → fade back

### A2 — Void Continuation (post-sweep)

Inputs:

* `void_frac_x5`
* `sweep_recent` (from event state)
* `cvd_10s_norm`
* `depth_total_x2` (confirm thin)

Logic:

* if void high + sweep happened + CVD aligns → continuation

### A3 — Pull Flush (fake support/resistance)

Inputs:

* pull burst metrics
* refill count (must be zero)
* spread ticks (avoid wide spreads)

Logic:

* pull burst at near-touch then immediate break likely → trade with direction of break

### A4 — CVD Divergence Fade (secondary)

Inputs:

* price making new high/low near VWAP or PDH/PDL
* `cvd_30s_norm` diverges (opposite sign)
* `sweep_cnt_1m` low (avoid sweepy momentum)

---

## Part D — Research-to-Live Bridging

### D1) Research evaluation outputs needed

For each alpha candidate:

* activation rate per cohort
* expectancy (mean ticks) when active
* hit rate for TB labels
* MAE/MFE distributions
* cost sensitivity (spread + slippage proxy)

Store in DuckDB:

* table `alpha_stats(alpha_id, cohort_id, n, mean_ret_ticks, sharpe_proxy, hit_rate, mae_p50, mae_p90, mfe_p50, ...)`

### D2) Live gating without full ML

Until cohort ML is stable, implement a **rules-based cohort proxy**:

* if `median_spread_ticks <= 1` and `median_depth_x5 high` → thick cohort
* if `void_frac_x5_p90 high` and sweep rate high → thin-sweep cohort
  This can be computed intra-session from rolling medians.

---

## Part E — Codex-CLI Implementation Sprints (Research Add-on)

### R-Sprint 1: Implement alpha framework (registry + gates + router)

Deliverables:

* `l2viz/alpha/*` modules
* YAML registry loader
* unit tests for gates and router selection

### R-Sprint 2: Implement 3 alphas (A1–A3) + router integration

Deliverables:

* alpha classes
* confidence scoring
* CLI `python -m l2viz alpha sim --session <path>` to replay and output decisions

### R-Sprint 3: Alpha evaluation harness (offline)

Deliverables:

* join features + labels
* compute alpha stats per cohort
* write to DuckDB

### R-Sprint 4: UI integration (explainable)

Deliverables:

* UI shows:

  * active alpha id
  * confidence
  * reason text (gates passed/failed)
  * top 2 candidate alphas (optional)

---

## Acceptance tests (must implement)

1. Router determinism:

* replay twice → identical alpha decisions (hash)

2. Gate trace correctness:

* failed gate reason displayed and logged

3. Alpha selection sanity:

* if A2 priority > A1 and both fire, A2 wins

4. “Do no harm”:

* if `dq_is_degraded`, router emits FLAT

---

## Codex-CLI Prompt (start with R-Sprint 1)

Copy this into codex-cli:

“You are implementing L2Viz Research Extension R-Sprint 1: alpha forest framework. Build `l2viz/alpha` with dataclasses for decisions, reusable gates with reason strings, a YAML registry loader, and an AlphaRouter that gates+selects 1 active alpha by priority then confidence. Add unit tests for gates and router. Do not implement any alpha strategies yet; only the framework. Ensure determinism: router decisions must depend only on input FeatureSlice + registry config. Provide CLI `python -m l2viz alpha validate-registry <path>`.”

```
```
