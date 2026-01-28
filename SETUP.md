# L2Viz Setup Guide

## Prerequisites

- **Python:** 3.11 or 3.12
- **OS:** Linux (tested on Ubuntu/Debian)
- **IBKR Account:** Interactive Brokers account with market data subscriptions
- **Data Source:** Access to `/home/jacobw/gcs-mount/l2/l2_maximum/` (or configure alternative)

## Installation

### 1. Clone Repository

```bash
cd /home/jacobw/quantstack
git clone <repo-url> chart_module
cd chart_module
```

### 2. Install Dependencies

Using UV (recommended):

```bash
# Install UV if not already installed
curl -LsSf https://astral.sh/uv/install.sh | sh

# Create virtual environment and install
uv venv
source .venv/bin/activate
uv pip install -e .
```

Using pip:

```bash
python3.11 -m venv .venv
source .venv/bin/activate
pip install -e .
```

### 3. Verify Installation

```bash
python -m l2viz --help
pytest tests/ -v
```

## Configuration

### Threshold Packs

Edit `config/threshold_packs.yaml` to customize feature thresholds:

```yaml
us_equity_top10_v1:
  sweep_min_travel_ticks: 4
  sweep_max_time_ms: 500
  min_aggr_shares: 1000
  pull_ratio_min: 0.7
  key_levels:
    zone_ticks: 1
    absorption_window_s: 20
    pull_window_s: 5
    refill_window_s: 30
```

### Symbols

Edit `config/symbols.yaml` for default symbol list:

```yaml
symbols:
  - AAPL
  - MSFT
  - NVDA
```

### Key Levels (Optional)

Edit `config/key_levels.yaml` to configure PDH/PDL provider:

```yaml
provider: polygon  # or null for no external provider
api_key_env: POLYGON_API_KEY
polygon_base_url: https://api.polygon.io
pdh_pdl_lookback_days: 7
```

Set environment variable:

```bash
export POLYGON_API_KEY=your_api_key_here
```

## IBKR Connectivity

### Data Source Options

L2Viz reads from **parquet files** written by the `l2-scalping.service`, not directly from IBKR.

**Default paths:**
- Raw L2: `/home/jacobw/gcs-mount/l2/l2_maximum/raw/`
- Features: `/home/jacobw/gcs-mount/l2/l2_maximum/features_v2/`
- SIP selection: `/home/jacobw/gcs-mount/l2/l2_maximum/selection_log/`

### Live Mode

Live mode reads from the latest date partition:

```bash
python -m l2viz live --symbols AAPL MSFT NVDA
```

This polls the parquet files written by `l2-scalping.service` in near-real-time.

**Requirements:**
- `l2-scalping.service` must be running
- Market data subscriptions active in IBKR
- GCS mount accessible

### Replay Mode

Replay mode reads from recorded sessions:

```bash
python -m l2viz replay --session ./recordings/date=2026-01-27/session_id=20260127_1769570293
```

**No IBKR connection required for replay.**

## Recording Sessions

### Start Recording

```bash
python -m l2viz record --symbols AAPL MSFT NVDA --out ./recordings
```

This will:
1. Read live data from GCS mount
2. Write normalized events to `./recordings/date=YYYY-MM-DD/session_id=<timestamp>/`
3. Create parquet files: `trades.parquet`, `quotes.parquet`, `depth.parquet`, `bars_*.parquet`
4. Write `meta.json` with session metadata

### Recording Structure

```
recordings/
└── date=2026-01-27/
    └── session_id=20260127_1769570293/
        ├── meta.json
        ├── symbol=AAPL/
        │   ├── trades.parquet
        │   ├── quotes.parquet
        │   ├── depth.parquet
        │   ├── bars_1m.parquet
        │   ├── bars_2m.parquet
        │   └── bars_5m.parquet
        ├── symbol=MSFT/
        └── symbol=NVDA/
```

### Session Metadata

`meta.json` contains:

```json
{
  "session_id": "20260127_1769570293",
  "session_date": "2026-01-27",
  "symbols": ["AAPL", "MSFT", "NVDA"],
  "threshold_pack_id": "us_equity_top10_v1",
  "counts": {
    "trades": 12543,
    "quotes": 45678,
    "depth": 89012
  },
  "data_quality": {
    "dropped_events": 0,
    "unknown_aggressor": 234,
    "unknown_aggressor_frac": 0.0186,
    "depth_gaps": 5
  },
  "ts_start": 1706356800.0,
  "ts_end": 1706380400.0
}
```

## Replay Sessions

### Basic Replay

```bash
python -m l2viz replay --session ./recordings/date=2026-01-27/session_id=20260127_1769570293
```

### Replay with Speed Control

```bash
# 5x speed
python -m l2viz replay --session <path> --speed 5

# 10x speed
python -m l2viz replay --session <path> --speed 10
```

### Replay Specific Symbols

```bash
python -m l2viz replay --session <path> --symbols AAPL MSFT
```

### Jump to Timestamp

```bash
python -m l2viz replay --session <path> --jump-to 1706360000.0
```

## UI Usage

### Main Window Layout

```
┌─────────────────────────────────────────────────────────────┐
│ L2Viz — Manual Trading Console    [DQ] [Ticker Selector]   │
├─────────────────────────────────────────────────────────────┤
│                                                              │
│  ┌──────────┐  ┌──────────┐  ┌──────────┐                 │
│  │ Candles  │  │ Heatmap  │  │   DOM    │                 │
│  │  +VWAP   │  │ (Top-10) │  │ (Ladder) │                 │
│  │          │  │          │  │          │                 │
│  └──────────┘  └──────────┘  └──────────┘                 │
│                                                              │
├─────────────────────────────────────────────────────────────┤
│ Decision Strip: [Features]                                  │
└─────────────────────────────────────────────────────────────┘
```

### Data Quality Indicators

Header shows:
- **Quote:** Staleness (fresh / Xs / STALE)
- **Depth gaps:** Count of depth discontinuities
- **Unknown aggr:** Percentage of trades with unknown aggressor

**Color coding:**
- 🟢 Green: Good quality
- 🟠 Orange: Degraded
- 🔴 Red: Poor quality

When data quality is poor, decision strip is grayed out.

### Ticker Switching

Use dropdown to switch between:
- **Live (SIP):** Current day's selected tickers
- **Historic:** Previously recorded sessions

Switching resets all state (VWAP, book, features).

## Troubleshooting

### "No date partitions found"

**Cause:** GCS mount not accessible or no data for date.

**Fix:**
```bash
# Check mount
ls /home/jacobw/gcs-mount/l2/l2_maximum/raw/

# Specify date explicitly
python -m l2viz live --date 2026-01-27
```

### "Failed to load PDH/PDL"

**Cause:** Polygon API key not set or invalid.

**Fix:**
```bash
export POLYGON_API_KEY=your_key
# Or disable in config/key_levels.yaml
provider: null
```

### UI Not Updating

**Cause:** Parquet files not being written by l2-scalping.service.

**Fix:**
```bash
# Check service status
systemctl status l2-scalping.service

# Check latest files
ls -lht /home/jacobw/gcs-mount/l2/l2_maximum/raw/date=$(date +%Y-%m-%d)/
```

### High CPU Usage

**Cause:** Too many symbols or high event rate.

**Fix:**
- Reduce to 1-2 symbols
- Increase heatmap cadence in code (default 500ms)
- Reduce feature engine cadence (default 200ms)

## Performance Tuning

### Heatmap Update Rate

Edit `l2viz/ui/main_window.py`:

```python
self._heatmap = HeatmapWidget(update_cadence_ms=1000)  # 1 second
```

### Feature Engine Cadence

Edit `l2viz/ui/app.py`:

```python
feature_engine = FeatureEngine.from_config(
    cfg,
    symbols=symbols,
    cadence_ms=500,  # 500ms instead of 200ms
    ...
)
```

### Replay Speed Limits

Max recommended: 10x for 3 symbols, 20x for 1 symbol.

## Demo Mode

Run a quick demo replay:

```bash
make demo
```

This replays a pre-recorded session at 5x speed.

## Next Steps

1. Record a session during market hours
2. Replay and analyze key levels (VWAP, PDH/PDL)
3. Observe absorption/pull/refill patterns
4. Adjust threshold pack for your trading style
5. Use ticker selector to compare multiple stocks

## Support

- Check `tests/` for usage examples
- Review `DESIGN_CONSIDERATIONS.md` for architecture
- See `featureset.md` for feature definitions
