from __future__ import annotations

from l2viz.core.schemas import Trade
from l2viz.engine.book import L2BookTop10
from l2viz.engine.key_levels import KeyLevelTracker


def test_key_level_absorption() -> None:
    book = L2BookTop10(max_levels=10, tick_size=0.01)
    book.apply_snapshot(
        symbol="TEST",
        bids=[(100.0, 50.0)],
        asks=[(100.01, 50.0)],
    )

    tracker = KeyLevelTracker(
        tick_size=0.01,
        zone_ticks=1,
        absorption_window_s=20,
        pull_window_s=5,
        refill_window_s=30,
    )
    tracker.set_levels({"VWAP": 100.0})
    tracker.update_depth(ts=0.0, book=book)

    trade = Trade(ts=1.0, symbol="TEST", price=100.0, size=200, aggr="BUY")
    tracker.update_trade(trade, book)
    metrics = tracker.metrics(
        ts=1.0,
        mid_price=100.005,
        absorption_score_min=100,
        pull_ratio_min=0.9,
        refill_min_count=5,
    )
    assert metrics["level_status"] == "ABSORB"


def test_key_level_pull() -> None:
    book = L2BookTop10(max_levels=10, tick_size=0.01)
    book.apply_snapshot(
        symbol="TEST",
        bids=[(100.0, 80.0)],
        asks=[(100.01, 80.0)],
    )

    tracker = KeyLevelTracker(
        tick_size=0.01,
        zone_ticks=1,
        absorption_window_s=20,
        pull_window_s=5,
        refill_window_s=30,
    )
    tracker.set_levels({"VWAP": 100.0})
    tracker.update_depth(ts=0.0, book=book)

    book.apply_snapshot(
        symbol="TEST",
        bids=[(100.0, 20.0)],
        asks=[(100.01, 20.0)],
    )
    tracker.update_depth(ts=1.0, book=book)
    metrics = tracker.metrics(
        ts=1.0,
        mid_price=100.005,
        absorption_score_min=1000,
        pull_ratio_min=0.5,
        refill_min_count=5,
    )
    assert metrics["level_status"] == "PULL"
