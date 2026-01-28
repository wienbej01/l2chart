from __future__ import annotations

import hashlib
from pathlib import Path

from l2viz.core.schemas import DepthUpdate, Quote, Trade
from l2viz.engine.book import L2BookTop10
from l2viz.engine.feature_engine import FeatureEngine
from l2viz.replay.replayer import ReplaySession
from l2viz.store.writer import SessionWriter


def _hash_dom(book: L2BookTop10) -> str:
    dom = book.get_dom()
    payload = repr({"bids": dom["bids"], "asks": dom["asks"]}).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def _hash_fields(fields: dict) -> str:
    payload = repr(sorted(fields.items())).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def test_replay_determinism(tmp_path: Path) -> None:
    session_id = "s1"
    symbol = "TEST"
    writer = SessionWriter(
        tmp_path,
        session_id=session_id,
        symbol_list=[symbol],
        session_date="2026-01-27",
        flush_events=1,
        flush_seconds=0.0,
    )
    events = [
        Quote(ts=1.0, symbol=symbol, bid_px=100.0, bid_sz=10, ask_px=100.1, ask_sz=12),
        DepthUpdate(ts=1.0, symbol=symbol, side="BID", price=100.0, size=10, level=1),
        DepthUpdate(ts=1.0, symbol=symbol, side="ASK", price=100.1, size=12, level=1),
        Trade(ts=2.0, symbol=symbol, price=100.1, size=5, aggr="BUY"),
        Trade(ts=2.1, symbol=symbol, price=100.12, size=6, aggr="BUY"),
        DepthUpdate(ts=3.0, symbol=symbol, side="BID", price=100.0, size=8, level=1),
    ]
    for event in events:
        if isinstance(event, Trade):
            writer.append_trade(event)
        elif isinstance(event, Quote):
            writer.append_quote(event)
        else:
            writer.append_depth(event)
    writer.close()

    session_root = tmp_path / "date=2026-01-27" / "session_id=s1"
    session = ReplaySession(session_root, symbols=[symbol])

    def run_hashes() -> tuple[str, str]:
        book = L2BookTop10(max_levels=10, tick_size=0.01)
        engine = FeatureEngine(
            thresholds={},
            symbols=[symbol],
            cadence_ms=0,
            tick_size=0.01,
        )
        last_fields: dict | None = None
        for event in session.iter_events():
            if isinstance(event, DepthUpdate):
                book.apply_update(event)
            slices = engine.ingest(event)
            if slices:
                last_fields = slices[-1].fields
        assert last_fields is not None
        return _hash_dom(book), _hash_fields(last_fields)

    hash1 = run_hashes()
    hash2 = run_hashes()
    assert hash1 == hash2
