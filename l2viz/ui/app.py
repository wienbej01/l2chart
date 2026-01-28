"""Run the L2Viz UI in live or replay mode."""

from __future__ import annotations

import threading
import time
from pathlib import Path

from PySide6 import QtWidgets

from l2viz.core.config import AppConfig, load_config
from l2viz.core.event_bus import EventBus
from l2viz.core.ticker_discovery import discover_all_tickers
from l2viz.data.polygon_bars import PolygonBarFetcher
from l2viz.engine.feature_engine import FeatureEngine
from l2viz.ib.client import IBFeed
from l2viz.replay.replayer import ReplayEngine, ReplaySession
from l2viz.ui.main_window import EventBridge, MainWindow


def run_ui(
    *,
    mode: str,
    symbols: list[str] | None,
    date: str | None,
    raw_l2_dir: str | None,
    session_path: str | None,
    speed: float,
    jump_to: float | None,
    tick_size: float | None,
    cadence_ms: int,
    poll_interval: float,
) -> int:
    cfg = _load_app_config()
    
    # Discover available tickers
    selection_log_dir = Path("/home/jacobw/gcs-mount/l2/l2_maximum/selection_log")
    recordings_dir = Path("./recordings")
    available_tickers = discover_all_tickers(
        selection_log_dir if selection_log_dir.exists() else None,
        recordings_dir if recordings_dir.exists() else None,
    )
    
    replay_session = None
    if mode == "replay":
        if not session_path:
            raise ValueError("--session is required for replay mode")
        replay_session = ReplaySession(Path(session_path), symbols=symbols)
        symbols = replay_session.symbols
        date = replay_session.session_date or date
    else:
        symbols = symbols or cfg.symbols
        if date is None:
            date = _latest_date(cfg)

    app = QtWidgets.QApplication([])
    bus = EventBus()
    bridge = EventBridge()
    bus.subscribe(bridge.publish)
    
    feature_engine = FeatureEngine.from_config(
        cfg,
        symbols=symbols,
        cadence_ms=cadence_ms,
        tick_size=tick_size,
        session_date=date,
    )
    
    # Initialize bar fetcher
    bar_fetcher = PolygonBarFetcher()
    current_interval = [1]  # Mutable to share between closures
    
    def fetch_and_display_bars(interval_minutes: int):
        """Fetch bars from Polygon and display."""
        current_interval[0] = interval_minutes
        for symbol in symbols:
            bars = bar_fetcher.fetch_bars(symbol, interval_minutes=interval_minutes, lookback_hours=4)
            if bars and symbol == window._current_symbol:
                window._combined_chart.set_bars(bars)
                print(f"Loaded {len(bars)} {interval_minutes}m bars for {symbol}")
    
    def on_ticker_change(ticker_info):
        """Handle ticker change from UI - reset state for symbol."""
        if not ticker_info:
            return
        symbol = ticker_info.symbol
        print(f"Switching to: {symbol} ({ticker_info.source}, {ticker_info.date})")
        window.reset_symbol_state(symbol)
        feature_engine.reset_symbol(symbol)
        # Fetch bars for new symbol
        fetch_and_display_bars(current_interval[0])
    
    window = MainWindow(
        symbols,
        tick_size=tick_size,
        available_tickers=available_tickers if available_tickers else None,
        on_ticker_change=on_ticker_change,
    )
    bridge.event_received.connect(window.on_event)
    
    # Connect interval change signal
    window._combined_chart.interval_changed.connect(fetch_and_display_bars)
    
    # Fetch initial bars
    fetch_and_display_bars(1)

    def on_event(event) -> None:
        slices = feature_engine.ingest(event)
        if slices:
            last = slices[-1]
            window.on_feature(last.fields, last.symbol, last.ts)

    bus.subscribe(on_event)

    cleanup = _start_source(
        cfg=cfg,
        mode=mode,
        symbols=symbols,
        date=date,
        raw_l2_dir=raw_l2_dir,
        session_path=session_path,
        session=replay_session,
        speed=speed,
        jump_to=jump_to,
        poll_interval=poll_interval,
        bus=bus,
    )

    app.aboutToQuit.connect(cleanup)
    window.show()
    return app.exec()


def _load_app_config() -> AppConfig:
    root_dir = Path(__file__).resolve().parents[2]
    return load_config(root_dir)


def _start_source(
    *,
    cfg: AppConfig,
    mode: str,
    symbols: list[str],
    date: str | None,
    raw_l2_dir: str | None,
    session_path: str | None,
    session: ReplaySession | None,
    speed: float,
    jump_to: float | None,
    poll_interval: float,
    bus: EventBus,
) -> callable:
    if mode == "replay":
        if session is None:
            if not session_path:
                raise ValueError("--session is required for replay mode")
            session = ReplaySession(Path(session_path), symbols=symbols)
        engine = ReplayEngine(session, speed=speed, jump_to_ts=jump_to)

        def run_replay() -> None:
            try:
                print(f"Replay thread starting with {len(session.events())} events...")
                engine.run([bus.publish])
                print("Replay thread finished")
            except Exception as e:
                print(f"Replay thread error: {e}")
                import traceback
                traceback.print_exc()

        thread = threading.Thread(target=run_replay, daemon=True)
        thread.start()

        def cleanup() -> None:
            return None

        return cleanup

    source_date = date or _latest_date(cfg)
    source_dir = _resolve_source_dir(cfg, source_date, raw_l2_dir)
    feed = IBFeed(
        bus,
        raw_l2_dir=source_dir,
        symbols=symbols,
        date=source_date,
        poll_interval=poll_interval,
        follow=True,
    )
    feed.connect()

    def cleanup() -> None:
        feed.disconnect()
        time.sleep(0.1)

    return cleanup


def _latest_date(cfg: AppConfig) -> str:
    dates = []
    for base_dir in (cfg.raw_l2_dir, cfg.features_l2_dir):
        for path in base_dir.glob("date=*"):
            if path.is_dir() and path.name.startswith("date="):
                dates.append(path.name.split("date=")[-1])
    if not dates:
        raise FileNotFoundError(
            f"No date partitions under {cfg.raw_l2_dir} or {cfg.features_l2_dir}"
        )
    return sorted(dates)[-1]


def _resolve_source_dir(cfg: AppConfig, date: str, override: str | None) -> Path:
    if override:
        return Path(override)
    raw_dir = cfg.raw_l2_dir / f"date={date}"
    if raw_dir.exists():
        return cfg.raw_l2_dir
    feat_dir = cfg.features_l2_dir / f"date={date}"
    if feat_dir.exists():
        return cfg.features_l2_dir
    raise FileNotFoundError(
        f"No L2 data found for {date} under {cfg.raw_l2_dir} or {cfg.features_l2_dir}"
    )
