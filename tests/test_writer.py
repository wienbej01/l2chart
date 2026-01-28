from __future__ import annotations

import json
from pathlib import Path

import pyarrow.parquet as pq

from l2viz.core.schemas import Bar, DepthUpdate, Quote, Trade
from l2viz.store.writer import SessionWriter


def test_session_writer_creates_parquet_and_meta(tmp_path: Path) -> None:
    writer = SessionWriter(
        tmp_path,
        session_id="test_session",
        symbol_list=["TEST"],
        session_date="2026-01-01",
        flush_events=1,
        flush_seconds=0.0,
    )

    writer.append_trade(Trade(ts=1.0, symbol="TEST", price=10.0, size=5, aggr="BUY"))
    writer.append_quote(
        Quote(ts=1.0, symbol="TEST", bid_px=9.9, bid_sz=10, ask_px=10.1, ask_sz=12)
    )
    writer.append_depth(
        DepthUpdate(ts=1.0, symbol="TEST", side="BID", price=9.9, size=10, level=1)
    )
    writer.append_bar(
        Bar(
            bar_start_ts=0.0,
            bar_end_ts=60.0,
            symbol="TEST",
            o=10.0,
            h=10.0,
            l=10.0,
            c=10.0,
            v=5,
        ),
        60,
    )
    writer.close()

    base = tmp_path / "date=2026-01-01" / "session_id=test_session" / "symbol=TEST"
    trades_path = base / "trades.parquet"
    quotes_path = base / "quotes.parquet"
    depth_path = base / "l2_events.parquet"
    bars_path = base / "bars_1m.parquet"
    meta_path = tmp_path / "date=2026-01-01" / "session_id=test_session" / "meta.json"

    assert trades_path.exists()
    assert quotes_path.exists()
    assert depth_path.exists()
    assert bars_path.exists()
    assert meta_path.exists()

    assert pq.ParquetFile(trades_path).read().num_rows == 1
    assert pq.ParquetFile(quotes_path).read().num_rows == 1
    assert pq.ParquetFile(depth_path).read().num_rows == 1
    assert pq.ParquetFile(bars_path).read().num_rows == 1

    meta = json.loads(meta_path.read_text())
    assert meta["session_id"] == "test_session"
    assert meta["symbols"] == ["TEST"]
