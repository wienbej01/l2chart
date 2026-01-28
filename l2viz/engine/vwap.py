"""Incremental VWAP calculator."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from zoneinfo import ZoneInfo

from l2viz.core.schemas import Trade


@dataclass
class VwapState:
    pv: float = 0.0
    vol: int = 0
    vwap: float = 0.0


class VwapCalculator:
    """Incremental VWAP per symbol, resetting at ET date boundaries."""

    def __init__(self, timezone: str = "America/New_York") -> None:
        self._tz = ZoneInfo(timezone)
        self._state: dict[str, VwapState] = {}
        self._last_date: dict[str, str] = {}

    def update(self, trade: Trade) -> float:
        session_date = self._session_date(trade.ts)
        if self._last_date.get(trade.symbol) != session_date:
            self._state[trade.symbol] = VwapState()
            self._last_date[trade.symbol] = session_date

        state = self._state[trade.symbol]
        state.pv += trade.price * trade.size
        state.vol += trade.size
        if state.vol:
            state.vwap = state.pv / state.vol
        return state.vwap

    def get(self, symbol: str) -> float | None:
        state = self._state.get(symbol)
        if not state:
            return None
        return state.vwap

    def reset(self, symbol: str | None = None) -> None:
        if symbol is None:
            self._state.clear()
            self._last_date.clear()
            return
        self._state.pop(symbol, None)
        self._last_date.pop(symbol, None)

    def _session_date(self, ts: float) -> str:
        dt = datetime.fromtimestamp(ts, tz=self._tz)
        return dt.strftime("%Y-%m-%d")
