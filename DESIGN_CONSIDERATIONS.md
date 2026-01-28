# Chart Module Design Considerations (IBKR Gateway + systemd)

Date: 2026-01-28
Repo: /home/jacobw/quantstack

## Goal
Build a **visual-only** module that shows **2-minute OHLC bars** TradingView-style and **high-volume L2 depth** on the same chart. No execution, no indicators (for now). Must reuse existing IBKR Gateway access and systemd-based orchestration documented in `/docs`.

## Constraints & Repo Protocols
- IBKR access is via `qx_broker.ibkr` and the ib_insync connection protocol.
- Single event loop per service; no direct `ib_insync.IB` calls from worker threads.
- L2 depth limits: `num_rows <= 5`, `max_symbols <= 3`.
- Must respect client ID ranges and avoid collisions (see `docs/IBKR_IB_INSYNC_CONNECTION_PROTOCOL.md`).
- IBKR Gateway (TWS API) is manually authenticated each day; systemd `ibkr-gateway-ready.service` must gate startup.

## Proposed Architecture (Two-Process)
1) **Data Service (Python)**
   - Connects to IBKR via `IBKRSession`.
   - Subscribes to L1/real-time bars and L2 depth.
   - Aggregates 5s bars (or ticks) into 2-minute OHLC.
   - Emits streaming updates (WebSocket/ZeroMQ/IPC) for UI consumption.

2) **UI Service (Python + JS)**
   - Serves a web UI (FastAPI/Starlette) with TradingView-like candlestick chart.
   - Consumes streaming data from the data service.
   - Renders L2 overlays (heatmap/ladder/histogram) and candles.

Rationale: decouples IBKR connection rules and latency from UI rendering.

## Data Sources & Aggregation
- **OHLC**:
  - Preferred: `reqRealTimeBars` (5s bars). Aggregate into 2-minute candles aligned to ET clock boundaries.
  - Alternative: `reqTickByTickData` trades and build bars directly.
- **L2 Depth**:
  - Use `IBKRMarketDepth` snapshots (top 5 levels). Sample at ~2–5 Hz for UI.
  - Compute "high-volume" levels by size or size×price; keep top-N or above percentile.

## Visualization Options
- **Candlesticks**: TradingView Lightweight Charts (JS) for faithful rendering and performance.
- **L2 visualization**:
  - **Heatmap overlay**: rectangles across time/price with color = depth size.
  - **Depth ladder**: side panel with bid/ask bars at current time.
  - **Hybrid**: ladder + small heatmap strip.

## Systemd Integration
- New service `l2-chart.service`:
  - `After=ibkr-gateway-ready.service`
  - `Requires=ibkr-gateway-ready.service`
- Use a dedicated client ID range (e.g., 700–799) to avoid collisions.
- Optional timer to auto-start at market open.

## Config-First Plan
Add a YAML config, e.g. `configs/chart_visualizer.yaml`:
- symbols
- market data type
- depth levels and sampling rate
- 2-minute bucket alignment rules
- UI theme and overlay options
- backfill window

## Backfill Strategy
- On startup, fetch the last 1–2 hours of 5s bars to seed the chart.
- L2 history is live-only unless reading from `data/l2_maximum` and reconstructing.

## Risks & Mitigations
- **Depth subscription cap**: l2-scalping may already consume all 3 slots.
  - Mitigation A: reuse L2 data written by `l2_scalping`.
  - Mitigation B: build a single L2 fan-out service to share subscriptions.
- **Latency and UI load**: throttle depth updates; send deltas or top-N levels only.
- **IBKR disconnects**: implement reconnect + status indicators; follow protocol.

## Minimal MVP Steps
1) Build a real-time bar subscriber + 2-min aggregator.
2) Add L2 snapshot sampler with high-volume filter.
3) Web UI (Lightweight Charts) with candles + L2 ladder.
4) WebSocket streaming from data service to UI.
5) Systemd unit + config.

## Clarifications Needed for Implementation
- Preferred L2 display: heatmap overlay vs depth ladder vs both.
- Will this run concurrently with l2-scalping (depth limit)?
- Web UI ok, or require desktop (PyQt/pyqtgraph)?

## Suggested File Layout (if implemented)
- `qx_data/live/ibkr_realtime_bars.py`
- `qx_data/live/ohlc_aggregator.py`
- `qx_data/live/l2_depth_stream.py`
- `qx_cli/chart_server.py`
- `qx_cli/static/chart.html`
- `configs/chart_visualizer.yaml`
- `systemd/l2-chart.service`

## Reference Docs
- `docs/IBKR_IB_INSYNC_CONNECTION_PROTOCOL.md`
- `docs/SYSTEM_GUIDE.md`
