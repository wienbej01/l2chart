from __future__ import annotations

from l2viz.ib.adapters import infer_aggressor


def test_infer_aggressor_buy_sell_unknown() -> None:
    tick = 0.01
    bid = 100.00
    ask = 100.02

    assert infer_aggressor(100.02, bid, ask, tick_size=tick) == "BUY"
    assert infer_aggressor(100.00, bid, ask, tick_size=tick) == "SELL"
    assert infer_aggressor(100.01, bid, ask, tick_size=tick) == "UNK"
