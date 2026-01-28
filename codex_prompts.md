```md
# L2Viz — Codex-CLI Execution Prompts (Per Sprint)

Use the prompts below **one sprint at a time** with `codex-cli`.  
Each sprint prompt includes: scope, constraints, deliverables, tests, and **required user interactions**.

> Important: Do not start a later sprint until the current sprint’s exit criteria are met.

---

## Sprint 0 — Repo scaffold + schemas + config

### Codex-CLI Prompt
You are building a new repo called **l2viz** for a Python desktop L2 visualization/replay tool.

**Hard constraints**
- US equities only
- IBKR Portal provides top-10 L2 for 3 tickers real-time only
- App must record and replay its own history
- Top-10 honesty: do not implement “deep book” features
- No invented IB fields; ask when uncertain
- Deterministic replay is a first-class requirement

**Task**
1) Create a clean repo scaffold:
```

l2viz/
pyproject.toml
README.md
config/
threshold_packs.yaml
symbols.yaml
l2viz/
**init**.py
ib/
core/
engine/
store/
replay/
ui/
tests/

```

2) Implement strict typed schemas in `l2viz/core/schemas.py` using `dataclasses` + `typing` (or pydantic if you justify it):
- Trade(ts, symbol, price, size, aggr, bid_px?, ask_px?)
- Quote(ts, symbol, bid_px, bid_sz, ask_px, ask_sz)
- DepthUpdate(ts, symbol, side, price, size, level?, op?)
- Bar(bar_start_ts, bar_end_ts, symbol, o,h,l,c,v)
- FeatureSlice(ts, symbol, fields: dict[str, float|int|str|None])

3) Add config loaders:
- `l2viz/core/config.py` loads YAML threshold packs + symbol overrides.
- Default threshold pack: `us_equity_top10_v1` (create a placeholder pack with documented fields).

4) Add minimal CLI entry `python -m l2viz` that prints “OK” and loads config.

**User interaction requirement (must ask and block until answered)**
- Ask user for:
  - Python version target (default propose 3.11)
  - OS target (Linux/macOS/Windows)
If not answered, proceed with defaults but write them in README as assumptions.

**Deliverables**
- All files created
- README with architecture overview + assumptions

**Tests**
- Add `pytest` and one smoke test:
  - import schemas, load config, run module entrypoint.

Stop after completing Sprint 0 and print a short “Sprint 0 Exit Report”.

---

## Sprint 1 — IB feed adapter + normalization (no UI)

### Codex-CLI Prompt
Implement IBKR connectivity for live normalized event streaming.

**Hard constraints**
- Do NOT invent missing IB fields.
- If depth op types are unclear, ask user.
- Design for 3 concurrent tickers.
- Must emit normalized events (Trade/Quote/DepthUpdate) into an event bus.

**Task**
1) Implement `l2viz/core/event_bus.py`:
- minimal pub/sub interface (in-process):
  - publish(event)
  - subscribe(callback)
  - optional topic by symbol/type
Keep it simple and testable.

2) Implement `l2viz/ib/client.py` with an `IBFeed` class that:
- connects to IBKR (Gateway/TWS/Portal — code should support Portal/Gateway as typical IB API connection)
- subscribe(symbol) -> start streaming trades, top-of-book quotes, and market depth (top-10)
- normalize to schemas and publish to event_bus
- reconnect/backoff strategy, heartbeat metrics

3) Implement aggressor inference helper in `l2viz/ib/adapters.py`:
- If trade px >= ask-eps -> BUY; <= bid+eps -> SELL; else UNK
- eps defaults to 0.25*tick, with tick resolved from contract details or config

**User interaction requirement (must ask and block until answered)**
Ask:
- Does your IB feed provide depth updates with explicit operation type (insert/update/delete), or only level state updates?
- Do you receive trades separately from quotes, and do trade events include bid/ask at trade time?

If unanswered, implement both pathways:
- `DepthUpdate.op` optional
- treat missing op as “UPD” but document as degraded (and feature pulling/replenishment will degrade)

**Deliverables**
- CLI `python -m l2viz live --symbols AAPL MSFT NVDA` that prints live event counts/sec and a sample event every N seconds.

**Tests**
- Unit tests for aggressor inference with tick + eps
- Unit tests for event bus publish/subscribe

Stop and print “Sprint 1 Exit Report”.

---

## Sprint 2 — Persistent recording layer

### Codex-CLI Prompt
Add deterministic recording to parquet + meta.json.

**Hard constraints**
- Must write per session:
  - trades.parquet
  - quotes.parquet
  - l2_events.parquet
  - meta.json
- Must not lose schema fidelity
- Must be safe under bursty event rates

**Task**
1) Implement `l2viz/store/writer.py`:
- `SessionWriter(root_dir, session_id, symbol_list)`
- append_trade / append_quote / append_depth
- buffered flush every (configurable) N seconds or N events
- parquet via pyarrow; compression ZSTD
- meta.json includes:
  - symbol, date, threshold_pack_id, data quality counters

2) Implement `l2viz/store/layout.py`:
- partition scheme: `root/YYYY-MM-DD/<symbol>/...`

3) Wire `python -m l2viz record --symbols ... --out <dir>`:
- uses IBFeed -> EventBus -> Writer

**User interaction requirement**
Ask for preferred recording root dir; default to `./recordings`.

**Tests**
- Write a short synthetic stream and verify files exist and reload to the same row counts.
- Schema field presence test.

Stop and print “Sprint 2 Exit Report”.

---

## Sprint 3 — Bars + VWAP engine

### Codex-CLI Prompt
Add 1m/2m/5m OHLCV aggregation + session VWAP.

**Hard constraints**
- Must reconcile VWAP incremental vs batch
- Bars must be correct across minute boundaries
- Must work in live and replay paths

**Task**
1) Implement `l2viz/engine/candle_agg.py`:
- ingest Trades
- maintain rolling current bars for intervals [60, 120, 300] seconds
- emit Bar updates

2) Implement `l2viz/engine/vwap.py`:
- incremental VWAP from trades (price*size / size)
- reset at session start (use date boundaries; document assumptions)

3) Add storage:
- writer also writes `bars_1m.parquet`, `bars_2m.parquet`, `bars_5m.parquet`

**Tests**
- Deterministic synthetic trade stream -> exact bars
- VWAP incremental equals batch within tolerance

Stop and print “Sprint 3 Exit Report”.

---

## Sprint 4 — L2 top-10 book + determinism

### Codex-CLI Prompt
Maintain a top-10 L2 state and support replay determinism.

**Hard constraints**
- Top-10 honesty only
- Must handle missing `op` by using level/price update semantics robustly
- Determinism test required

**Task**
1) Implement `l2viz/engine/book.py`:
- `L2BookTop10` with per-side ordered levels
- apply DepthUpdate to update state
- expose:
  - get_dom()
  - depth_to_ticks([2,5,10])
  - void_index()

2) Support two ingestion modes:
- event-driven (depth updates)
- snapshot-driven (optional adapter, only if required by user historic data)

3) Add determinism test:
- feed recorded depth events twice -> final DOM hash identical

**User interaction requirement**
Ask: is your 2-week saved dataset depth stored as events or snapshots? If snapshots only, implement snapshot adapter now.

Stop and print “Sprint 4 Exit Report”.

---

## Sprint 5 — Core trade-mode features

### Codex-CLI Prompt
Implement high-ROI L2 derivatives for manual trading.

**Features**
- spread + inside sizes
- microprice + queue shift (EWMA)
- depth-to-2/5/10 ticks
- void index
- CVD windows 10s/30s
- sweep markers

**Task**
1) Implement feature modules under `l2viz/engine/features/`:
- `depth_metrics.py`
- `microprice.py`
- `cvd.py`
- `sweeps.py`

2) Implement `FeatureEngine` that:
- ingests Trade/Quote/DepthUpdate
- emits FeatureSlice at cadence (200ms default)

3) Load thresholds from `threshold_packs.yaml` (`us_equity_top10_v1`), and implement adaptive scaling:
- median depth-to-5ticks
- rolling 10s volume

**Tests**
- feature smoke tests on synthetic streams
- no NaNs, stable cadence

Stop and print “Sprint 5 Exit Report”.

---

## Sprint 6 — Key levels: absorption, pulling, replenishment

### Codex-CLI Prompt
Add VWAP/PDH/PDL key level logic + absorption/pull/refill tags.

**Task**
1) Key levels:
- VWAP (dynamic)
- PDH/PDL (load from prior-day bars if available; else require user input or compute from recorded previous day session)
Implement fallback logic and document.

2) Implement:
- absorption vs acceptance (zone_ticks=1, window=20s)
- pulling bursts (5s window)
- replenishment count (30s window)

3) Emit level tags in FeatureSlice:
- nearest_key_level_price
- level_status {ABSORB|ACCEPT|PULL|REFILL|NONE}
- scores (absorption_score, pull_ratio, refill_count)

**User interaction requirement**
Ask user: do you want PDH/PDL computed from your own recordings only (recommended) or pulled from an external data source (not recommended for v1)? If external, stop and ask for provider details.

Stop and print “Sprint 6 Exit Report”.

---

## Sprint 7 — Replay engine (live/replay parity)

### Codex-CLI Prompt
Implement deterministic replay that drives the same engine as live.

**Task**
1) Implement `l2viz/replay/replayer.py`:
- load trades + quotes + l2 events parquet
- merge by timestamp
- feed into the same Engine + FeatureEngine
- playback controls: speed (1x–10x), pause, jump to timestamp (coarse is ok)

2) CLI:
- `python -m l2viz replay --session <path> --speed 5`

**Tests**
- replay twice -> identical final book hash and feature hashes
- basic performance: 10x replay does not crash

Stop and print “Sprint 7 Exit Report”.

---

## Sprint 8 — PySide6 UI (manual trading)

### Codex-CLI Prompt
Build the desktop GUI.

**Layout**
- Left: candles + VWAP (1m default, toggle 2/5m)
- Middle: near-touch heatmap (top-10 only)
- Right: DOM ladder (10 levels each side)
- Bottom: decision strip

**Task**
1) Implement PySide6 app skeleton:
- `l2viz/ui/app.py`, `main_window.py`
2) Widgets:
- candles_widget (pyqtgraph)
- dom_widget (table or custom painter)
- heatmap_widget (ImageItem top-10 bands)
- decision_strip (labels)
3) Live mode:
- subscribe to event bus updates
4) Replay mode:
- subscribe to replay engine outputs

**User interaction requirement**
After first working UI, prompt the user for feedback on density and readability; implement one iteration of improvements.

Stop and print “Sprint 8 Exit Report”.

---

## Sprint 9 — Stocks-in-play workflow

### Codex-CLI Prompt
Support rapid daily ticker rotation.

**Task**
- UI input:
  - paste 1–3 tickers and subscribe
- Ensure symbol switch resets:
  - VWAP session state
  - rolling medians
  - feature ringbuffers
- Store per-session config in meta.json
- Add a “session template” concept:
  - threshold pack + adaptive scaling only, no per-symbol permanence required

Stop and print “Sprint 9 Exit Report”.

---

## Sprint 10 — Guardrails + polish + docs

### Codex-CLI Prompt
Finalize with quality gates, performance, docs.

**Task**
- Data quality indicator:
  - stale quote time
  - depth gaps
  - unknown aggressor %
- Gray out features when degraded
- Performance tuning:
  - reduce heatmap cadence
  - cap redraw rate
- Docs:
  - setup instructions
  - IBKR connectivity notes
  - how to record/replay
- Add `make demo` script that replays a session.

Stop and print “Sprint 10 Exit Report”.

---

# How to run each sprint

Recommended workflow:
1) Create branch per sprint:
   - `git checkout -b sprint-0`
2) Run Codex prompt
3) Run tests locally:
   - `pytest -q`
4) Run manual smoke:
   - `python -m l2viz ...`
5) Merge when exit criteria met

---

# Notes for Codex

- Keep the heatmap honest: top-10 bands only.
- Do not claim “order intent”; only show computed statistics.
- Prefer robust, explainable metrics over fancy models.
- Every sprint must produce runnable code and at least one test.
```
