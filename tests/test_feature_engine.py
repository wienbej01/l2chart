from __future__ import annotations

import math

from l2viz.core.schemas import DepthUpdate, Quote, Trade
from l2viz.engine.feature_engine import FeatureEngine


def test_feature_engine_emits_without_nans() -> None:
    thresholds = {
        "sweep_min_travel_ticks": 2,
        "sweep_max_time_ms": 500,
        "min_aggr_shares": 10,
    }
    engine = FeatureEngine(
        thresholds=thresholds,
        symbols=["TEST"],
        cadence_ms=200,
        tick_size=0.01,
    )

    events = [
        DepthUpdate(ts=0.0, symbol="TEST", side="BID", price=100.0, size=10, level=1),
        DepthUpdate(ts=0.0, symbol="TEST", side="ASK", price=100.1, size=12, level=1),
        Quote(ts=0.0, symbol="TEST", bid_px=100.0, bid_sz=10, ask_px=100.1, ask_sz=12),
        Trade(ts=0.1, symbol="TEST", price=100.1, size=6, aggr="BUY"),
        Trade(ts=0.2, symbol="TEST", price=100.12, size=6, aggr="BUY"),
        Trade(ts=0.3, symbol="TEST", price=100.14, size=6, aggr="BUY"),
        Quote(ts=0.4, symbol="TEST", bid_px=100.02, bid_sz=9, ask_px=100.12, ask_sz=11),
    ]

    slices = []
    for event in events:
        slices.extend(engine.ingest(event))

    assert slices
    for slice_ in slices:
        for value in slice_.fields.values():
            if isinstance(value, float):
                assert not math.isnan(value)
