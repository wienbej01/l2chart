"""CVD tracking helpers."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass

from l2viz.core.schemas import Trade


@dataclass
class CvdSnapshot:
    cvd_10s: int
    cvd_30s: int
    vol_10s: int
    vol_30s: int


class CvdTracker:
    """Tracks cumulative volume delta over rolling windows."""

    def __init__(self, *, windows_s: tuple[int, int] = (10, 30)) -> None:
        self._windows = windows_s
        self._max_window = max(windows_s)
        self._trades: deque[tuple[float, int, int]] = deque()

    def update(self, trade: Trade) -> None:
        signed = 0
        if trade.aggr == "BUY":
            signed = trade.size
        elif trade.aggr == "SELL":
            signed = -trade.size
        self._trades.append((trade.ts, signed, trade.size))
        self._trim(trade.ts)

    def snapshot(self, ts: float) -> CvdSnapshot:
        self._trim(ts)
        cvd_10s, vol_10s = self._sum_window(ts, self._windows[0])
        cvd_30s, vol_30s = self._sum_window(ts, self._windows[1])
        return CvdSnapshot(
            cvd_10s=cvd_10s,
            cvd_30s=cvd_30s,
            vol_10s=vol_10s,
            vol_30s=vol_30s,
        )

    def _sum_window(self, ts: float, window_s: int) -> tuple[int, int]:
        cutoff = ts - window_s
        cvd = 0
        vol = 0
        for event_ts, signed, size in self._trades:
            if event_ts < cutoff:
                continue
            cvd += signed
            vol += size
        return cvd, vol

    def _trim(self, ts: float) -> None:
        cutoff = ts - self._max_window
        while self._trades and self._trades[0][0] < cutoff:
            self._trades.popleft()
