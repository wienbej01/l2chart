"""Module entrypoint for l2viz."""

from __future__ import annotations

import argparse
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from l2viz.core.config import AppConfig, load_config
from l2viz.core.event_bus import EventBus
from l2viz.core.schemas import DepthUpdate, Quote, Trade
from l2viz.engine.candle_agg import CandleAggregator
from l2viz.engine.feature_engine import FeatureEngine
from l2viz.engine.vwap import VwapCalculator
from l2viz.ib.client import IBFeed
from l2viz.replay.replayer import ReplayEngine, ReplaySession
from l2viz.store.writer import SessionWriter
from l2viz.ui.app import run_ui


def _latest_date(*base_dirs: Path) -> str:
    dates = []
    for base_dir in base_dirs:
        for path in base_dir.glob("date=*"):
            if path.is_dir() and path.name.startswith("date="):
                dates.append(path.name.split("date=")[-1])
    if not dates:
        joined = ", ".join(str(d) for d in base_dirs)
        raise FileNotFoundError(f"No date partitions under {joined}")
    return sorted(dates)[-1]


def _load_app_config() -> AppConfig:
    root_dir = Path(__file__).resolve().parents[1]
    return load_config(root_dir)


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

def run_live(args: argparse.Namespace) -> None:
    cfg = _load_app_config()
    symbols = args.symbols or cfg.symbols
    date = args.date or _latest_date(cfg.raw_l2_dir, cfg.features_l2_dir)
    source_dir = _resolve_source_dir(cfg, date, args.raw_l2_dir)

    bus = EventBus()
    counts: dict[str, int] = defaultdict(int)
    last_event: dict[str, Any] = {"event": None}

    def on_event(event: Any) -> None:
        counts[type(event).__name__] += 1
        last_event["event"] = event

    bus.subscribe(on_event)
    feed = IBFeed(
        bus,
        raw_l2_dir=source_dir,
        symbols=symbols,
        date=date,
        poll_interval=args.poll_interval,
        follow=not args.no_follow,
    )
    feed.connect()

    print(f"Streaming {symbols} from {source_dir} date={date} ...")
    last_print = time.time()
    last_sample = time.time()
    sample_every = max(1.0, args.sample_every)

    try:
        while True:
            time.sleep(0.1)
            now = time.time()
            if now - last_print >= 1.0:
                q = counts.get("Quote", 0)
                d = counts.get("DepthUpdate", 0)
                t = counts.get("Trade", 0)
                print(f"events/sec quotes={q} depth={d} trades={t}")
                counts.clear()
                last_print = now
            if now - last_sample >= sample_every and last_event["event"] is not None:
                print(f"sample: {last_event['event']}")
                last_sample = now
    except KeyboardInterrupt:
        print("Stopping...")
    finally:
        feed.disconnect()


def run_record(args: argparse.Namespace) -> None:
    cfg = _load_app_config()
    symbols = args.symbols or cfg.symbols
    date = args.date or _latest_date(cfg.raw_l2_dir, cfg.features_l2_dir)
    source_dir = _resolve_source_dir(cfg, date, args.raw_l2_dir)
    session_id = args.session_id or f"{date.replace('-', '')}_{int(time.time())}"
    out_dir = Path(args.out_dir) if args.out_dir else Path("./recordings")

    bus = EventBus()
    candle_aggs = {
        60: CandleAggregator([60]),
        120: CandleAggregator([120]),
        300: CandleAggregator([300]),
    }
    vwap_calc = VwapCalculator()
    writer = SessionWriter(
        out_dir,
        session_id=session_id,
        symbol_list=symbols,
        session_date=date,
        flush_seconds=args.flush_seconds,
        flush_events=args.flush_events,
        threshold_pack_id=cfg.default_threshold_pack,
    )

    def on_event(event: Any) -> None:
        if isinstance(event, Trade):
            writer.append_trade(event)
            vwap_calc.update(event)
            for interval, agg in candle_aggs.items():
                for bar in agg.on_trade(event):
                    writer.append_bar(bar, interval)
        elif isinstance(event, Quote):
            writer.append_quote(event)
        elif isinstance(event, DepthUpdate):
            writer.append_depth(event)

    bus.subscribe(on_event)

    feed = IBFeed(
        bus,
        raw_l2_dir=source_dir,
        symbols=symbols,
        date=date,
        poll_interval=args.poll_interval,
        follow=not args.no_follow,
    )
    feed.connect()

    print(f"Recording {symbols} from {source_dir} date={date} to {out_dir} ...")

    try:
        while True:
            time.sleep(0.1)
    except KeyboardInterrupt:
        print("Stopping...")
    finally:
        feed.disconnect()
        for interval, agg in candle_aggs.items():
            for bar in agg.finalize():
                writer.append_bar(bar, interval)
        writer.close()


def run_replay(args: argparse.Namespace) -> None:
    cfg = _load_app_config()
    session_root = Path(args.session)
    session = ReplaySession(session_root, symbols=args.symbols)
    engine = ReplayEngine(session, speed=args.speed, jump_to_ts=args.jump_to)

    bus = EventBus()
    counts: dict[str, int] = defaultdict(int)
    last_feature: dict[str, Any] = {"slice": None}
    last_print = time.time()
    last_sample = time.time()
    sample_every = max(1.0, args.sample_every)

    feature_engine = FeatureEngine.from_config(
        cfg,
        symbols=session.symbols,
        cadence_ms=args.cadence_ms,
        tick_size=args.tick_size,
        session_date=session.session_date or None,
    )
    candle_aggs = {
        60: CandleAggregator([60]),
        120: CandleAggregator([120]),
        300: CandleAggregator([300]),
    }

    def on_event(event: Any) -> None:
        nonlocal last_print, last_sample
        counts[type(event).__name__] += 1
        slices = feature_engine.ingest(event)
        if slices:
            last_feature["slice"] = slices[-1]
        if isinstance(event, Trade):
            for interval, agg in candle_aggs.items():
                agg.on_trade(event)

        now = time.time()
        if now - last_print >= 1.0:
            q = counts.get("Quote", 0)
            d = counts.get("DepthUpdate", 0)
            t = counts.get("Trade", 0)
            print(f"events/sec quotes={q} depth={d} trades={t}")
            counts.clear()
            last_print = now
        if now - last_sample >= sample_every and last_feature["slice"] is not None:
            print(f"feature sample: {last_feature['slice']}")
            last_sample = now

    bus.subscribe(on_event)

    if args.pause:
        input("Replay paused. Press Enter to start...")

    engine.run([bus.publish])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="l2viz")
    subparsers = parser.add_subparsers(dest="command")

    live_parser = subparsers.add_parser("live", help="Stream L2 data from parquet")
    live_parser.add_argument("--symbols", nargs="+", help="Symbols to stream")
    live_parser.add_argument("--date", help="YYYY-MM-DD date to stream")
    live_parser.add_argument("--raw-l2-dir", help="Override L2 base directory")
    live_parser.add_argument("--poll-interval", type=float, default=1.0)
    live_parser.add_argument("--sample-every", type=float, default=5.0)
    live_parser.add_argument(
        "--no-follow",
        action="store_true",
        help="Stop after existing files are processed",
    )

    record_parser = subparsers.add_parser("record", help="Record L2 data to parquet")
    record_parser.add_argument("--symbols", nargs="+", help="Symbols to record")
    record_parser.add_argument("--date", help="YYYY-MM-DD date to record")
    record_parser.add_argument("--raw-l2-dir", help="Override L2 base directory")
    record_parser.add_argument("--out", dest="out_dir", help="Output root dir")
    record_parser.add_argument("--session-id", help="Override session id")
    record_parser.add_argument("--poll-interval", type=float, default=1.0)
    record_parser.add_argument("--flush-seconds", type=float, default=5.0)
    record_parser.add_argument("--flush-events", type=int, default=1000)
    record_parser.add_argument(
        "--no-follow",
        action="store_true",
        help="Stop after existing files are processed",
    )

    replay_parser = subparsers.add_parser("replay", help="Replay a recorded session")
    replay_parser.add_argument("--session", required=True, help="Path to session folder")
    replay_parser.add_argument("--symbols", nargs="+", help="Subset of symbols to replay")
    replay_parser.add_argument("--speed", type=float, default=1.0, help="Playback speed (1-10x)")
    replay_parser.add_argument("--jump-to", type=float, help="Jump to epoch seconds")
    replay_parser.add_argument("--pause", action="store_true", help="Start paused")
    replay_parser.add_argument("--sample-every", type=float, default=5.0)
    replay_parser.add_argument("--cadence-ms", type=int, default=200)
    replay_parser.add_argument("--tick-size", type=float, default=None)

    ui_parser = subparsers.add_parser("ui", help="Launch the L2Viz UI")
    ui_parser.add_argument("--mode", choices=["live", "replay"], default="live")
    ui_parser.add_argument("--symbols", nargs="+", help="Symbols to display")
    ui_parser.add_argument("--date", help="YYYY-MM-DD date to stream")
    ui_parser.add_argument("--raw-l2-dir", help="Override L2 base directory")
    ui_parser.add_argument("--session", dest="session_path", help="Replay session path")
    ui_parser.add_argument("--speed", type=float, default=1.0)
    ui_parser.add_argument("--jump-to", type=float)
    ui_parser.add_argument("--tick-size", type=float, default=None)
    ui_parser.add_argument("--cadence-ms", type=int, default=200)
    ui_parser.add_argument("--poll-interval", type=float, default=1.0)

    args = parser.parse_args(argv)
    if args.command == "live":
        run_live(args)
        return 0
    if args.command == "record":
        run_record(args)
        return 0
    if args.command == "replay":
        run_replay(args)
        return 0
    if args.command == "ui":
        return run_ui(
            mode=args.mode,
            symbols=args.symbols,
            date=args.date,
            raw_l2_dir=args.raw_l2_dir,
            session_path=args.session_path,
            speed=args.speed,
            jump_to=args.jump_to,
            tick_size=args.tick_size,
            cadence_ms=args.cadence_ms,
            poll_interval=args.poll_interval,
        )

    _load_app_config()
    print("OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
