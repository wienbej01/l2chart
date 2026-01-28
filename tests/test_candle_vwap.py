from __future__ import annotations

from l2viz.core.schemas import Trade
from l2viz.engine.candle_agg import CandleAggregator
from l2viz.engine.vwap import VwapCalculator


def test_candle_aggregation() -> None:
    agg = CandleAggregator([60])
    trades = [
        Trade(ts=0.0, symbol="TEST", price=10.0, size=1, aggr="BUY"),
        Trade(ts=30.0, symbol="TEST", price=12.0, size=2, aggr="BUY"),
        Trade(ts=59.0, symbol="TEST", price=11.0, size=1, aggr="SELL"),
        Trade(ts=60.0, symbol="TEST", price=13.0, size=1, aggr="BUY"),
    ]

    bars = []
    for trade in trades:
        bars.extend(agg.on_trade(trade))

    assert len(bars) == 1
    bar = bars[0]
    assert bar.bar_start_ts == 0.0
    assert bar.bar_end_ts == 60.0
    assert bar.o == 10.0
    assert bar.h == 12.0
    assert bar.l == 10.0
    assert bar.c == 11.0
    assert bar.v == 4

    tail = agg.finalize()
    assert len(tail) == 1
    assert tail[0].bar_start_ts == 60.0
    assert tail[0].c == 13.0


def test_vwap_incremental_matches_batch() -> None:
    calc = VwapCalculator()
    trades = [
        Trade(ts=0.0, symbol="TEST", price=10.0, size=2, aggr="BUY"),
        Trade(ts=1.0, symbol="TEST", price=12.0, size=3, aggr="BUY"),
        Trade(ts=2.0, symbol="TEST", price=11.0, size=5, aggr="SELL"),
    ]
    for trade in trades:
        calc.update(trade)

    batch = (10.0 * 2 + 12.0 * 3 + 11.0 * 5) / (2 + 3 + 5)
    assert abs(calc.get("TEST") - batch) < 1e-9
