"""Sweep detection helpers."""

from __future__ import annotations

from dataclasses import dataclass

from l2viz.core.schemas import Trade


@dataclass
class SweepEvent:
    ts: float
    side: str
    run_ticks: float
    aggr_shares: int


class SweepDetector:
    """Detects short burst sweeps based on aggressive trades."""

    def __init__(
        self,
        *,
        tick_size: float | None,
        min_travel_ticks: int,
        max_time_ms: int,
        min_aggr_shares: int,
    ) -> None:
        self.tick_size = tick_size
        self.min_travel_ticks = min_travel_ticks
        self.max_time_s = max_time_ms / 1000.0
        self.min_aggr_shares = min_aggr_shares
        self._reset_state()
        self.total_count = 0
        self.buy_count = 0
        self.sell_count = 0
        self.max_run_ticks = 0.0

    def update(self, trade: Trade) -> SweepEvent | None:
        if self.tick_size is None:
            return None
        if trade.aggr not in {"BUY", "SELL"}:
            return None
        if self._direction != trade.aggr or trade.ts - self._last_ts > self.max_time_s:
            self._start(trade)
        else:
            self._last_ts = trade.ts
            self._last_price = trade.price
            self._aggr_shares += trade.size

        run_ticks = abs(self._last_price - self._start_price) / self.tick_size
        if (
            run_ticks >= self.min_travel_ticks
            and self._aggr_shares >= self.min_aggr_shares
            and (trade.ts - self._start_ts) <= self.max_time_s
        ):
            event = SweepEvent(
                ts=trade.ts,
                side=trade.aggr,
                run_ticks=run_ticks,
                aggr_shares=self._aggr_shares,
            )
            self._record_event(event)
            self._start(trade)
            return event
        return None

    def _record_event(self, event: SweepEvent) -> None:
        self.total_count += 1
        if event.side == "BUY":
            self.buy_count += 1
        else:
            self.sell_count += 1
        self.max_run_ticks = max(self.max_run_ticks, event.run_ticks)

    def _start(self, trade: Trade) -> None:
        self._direction = trade.aggr
        self._start_ts = trade.ts
        self._last_ts = trade.ts
        self._start_price = trade.price
        self._last_price = trade.price
        self._aggr_shares = trade.size

    def _reset_state(self) -> None:
        self._direction: str | None = None
        self._start_ts = 0.0
        self._last_ts = 0.0
        self._start_price = 0.0
        self._last_price = 0.0
        self._aggr_shares = 0
