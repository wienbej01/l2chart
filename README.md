# L2Viz (L2 Chart Module)

L2Viz is a Python desktop application for **manual L2 trading** with **candlestick charts showing significant L2 levels**. It identifies and displays only the most important order book levels (99th percentile) as clean horizontal lines, helping traders see where large orders align with price action.

## Key Features

- **Candlestick Charts:** 1m/2m/5m bars from Polygon API (selectable)
- **Significant L2 Levels:** Only 99th percentile orders shown as horizontal lines
- **Historical Tracking:** See where large orders were active over time
- **Clean Aesthetic:** Dark theme, minimal noise, focus on what matters
- **Real-time Updates:** Live L2 data from parquet files
- **Session Recording:** Capture and replay for analysis

## Quick Start

```bash
# Set Polygon API key for candlesticks
export POLYGON_API_KEY=your_key_here

# Launch live UI
python -m l2viz ui --mode live --symbols T INTC SBUX
```

## What You See

- **Candlesticks:** Teal (up) and coral (down) bars showing price action
- **Significant Levels:** Dashed horizontal lines at 99th percentile L2 prices
  - **Teal lines:** Large bid orders (support)
  - **Coral lines:** Large ask orders (resistance)
  - **Line span:** Shows when the level was active
  - **Labels:** Price and size (e.g., "24.00 (5k)")
- **DOM Ladder:** Real-time order book (10 levels) on the right

## Why This Matters

Traditional L2 displays show **all** order book levels, creating noise. L2Viz shows **only significant levels** (99th percentile+) that:
- Persisted for 30+ seconds
- Were unusually large compared to recent history
- Likely represent real support/resistance

This lets you see **where large orders align with price action** without the clutter.

## Installation

```bash
cd ~/quantstack/chart_module
pip install -e .
```

## Configuration

### Polygon API Key
```bash
export POLYGON_API_KEY=your_key_here
```

### Adjust Significance Threshold
Edit `l2viz/ui/combined_chart_widget.py`:
```python
self._level_tracker = SignificantLevelTracker(
    quantile=0.99,  # 99th percentile (change to 0.999 for 99.9th)
    min_duration_s=30.0,  # Minimum persistence time
)
```

## Usage

### Live Trading
```bash
python -m l2viz ui --mode live --symbols T INTC SBUX
```

### Record Session
```bash
python -m l2viz record --symbols T INTC SBUX --out ./recordings
```

### Replay Session
```bash
python -m l2viz ui --mode replay --session ./recordings/date=YYYY-MM-DD/session_id=<id>
```

## Value for Trading

### Scalping: ⭐⭐⭐⭐⭐
- See where large orders are sitting
- Identify support/resistance instantly
- No noise from small orders

### Order Flow: ⭐⭐⭐⭐⭐
- Track when large orders appear/disappear
- See if levels hold or get pulled
- Correlate with price action

### Support/Resistance: ⭐⭐⭐⭐⭐
- Historical levels visible as lines
- See if current orders align with prior levels
- Strong levels have both price history and large orders

## Architecture

- **Candlesticks:** Polygon API (1/2/5-minute bars)
- **L2 Data:** Live parquet files from l2-scalping.service
- **Significant Levels:** 99th percentile tracking with 30s persistence
- **UI:** PySide6 + pyqtgraph

## Requirements

- Python 3.11+
- Polygon API key
- Access to L2 data (parquet files)

## Documentation

- `PROJECT_COMPLETE_V1.1.md` - Full documentation
- `SETUP.md` - Installation guide
- `SPRINT_11_EXIT_REPORT.md` - UI design details

## Status

✅ **Production Ready** - v1.1 (2026-01-29)

## License

MIT

## Repository

https://github.com/wienbej01/l2chart.git
