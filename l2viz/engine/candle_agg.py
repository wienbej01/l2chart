"""Trade-driven candle aggregation."""

from __future__ import annotations

from dataclasses import dataclass
import math

from l2viz.core.schemas import Bar, Trade


@dataclass
class _BarState:
    bar_start_ts: float
    bar_end_ts: float
    o: float
    h: float
    l: float
    c: float
    v: int


class CandleAggregator:
    """Aggregate trades into OHLCV bars for multiple intervals."""

    def __init__(self, intervals_s: list[int]) -> None:
        if not intervals_s:
            raise ValueError("intervals_s must be non-empty")
        self._intervals = sorted(set(intervals_s))
        self._states: dict[tuple[str, int], _BarState] = {}

    def on_trade(self, trade: Trade) -> list[Bar]:
        bars: list[Bar] = []
        for interval in self._intervals:
            bars.extend(self._update_interval(trade, interval))
        return bars

    def finalize(self) -> list[Bar]:
        bars = [self._to_bar(key, state) for key, state in list(self._states.items())]
        self._states.clear()
        return bars

    def _update_interval(self, trade: Trade, interval: int) -> list[Bar]:
        key = (trade.symbol, interval)
        state = self._states.get(key)
        bar_start = self._bar_start(trade.ts, interval)
        bar_end = bar_start + interval

        if state is None:
            self._states[key] = _BarState(
                bar_start_ts=bar_start,
                bar_end_ts=bar_end,
                o=trade.price,
                h=trade.price,
                l=trade.price,
                c=trade.price,
                v=trade.size,
            )
            return []

        if trade.ts >= state.bar_end_ts:
            completed = self._to_bar(key, state)
            self._states[key] = _BarState(
                bar_start_ts=bar_start,
                bar_end_ts=bar_end,
                o=trade.price,
                h=trade.price,
                l=trade.price,
                c=trade.price,
                v=trade.size,
            )
            return [completed]

        state.h = max(state.h, trade.price)
        state.l = min(state.l, trade.price)
        state.c = trade.price
        state.v += trade.size
        return []

    @staticmethod
    def _bar_start(ts: float, interval: int) -> float:
        return math.floor(ts / interval) * interval

    @staticmethod
    def _to_bar(key: tuple[str, int], state: _BarState) -> Bar:
        symbol, _interval = key
        return Bar(
            bar_start_ts=state.bar_start_ts,
            bar_end_ts=state.bar_end_ts,
            symbol=symbol,
            o=state.o,
            h=state.h,
            l=state.l,
            c=state.c,
            v=state.v,
        )
