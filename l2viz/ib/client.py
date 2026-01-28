"""Parquet-backed IB feed adapter (l2-scalping output)."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from pathlib import Path

from l2viz.core.event_bus import EventBus
from l2viz.core.schemas import DepthUpdate, Quote
from l2viz.ib.parquet_source import ParquetDepthSource


@dataclass
class FeedMetrics:
    quotes: int = 0
    depth_updates: int = 0
    errors: int = 0
    last_ts: float | None = None


class IBFeed:
    """IB feed interface backed by l2-scalping parquet output."""

    def __init__(
        self,
        event_bus: EventBus,
        *,
        raw_l2_dir: Path,
        symbols: list[str],
        date: str,
        poll_interval: float = 1.0,
        follow: bool = True,
    ) -> None:
        self._event_bus = event_bus
        self._source = ParquetDepthSource(
            raw_l2_dir,
            date=date,
            symbols=symbols,
            poll_interval=poll_interval,
            follow=follow,
        )
        self._running = False
        self._thread: threading.Thread | None = None
        self._lock = threading.Lock()
        self._metrics = FeedMetrics()

    def connect(self) -> None:
        if self._running:
            return
        self._running = True
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def disconnect(self) -> None:
        self._running = False
        if self._thread:
            self._thread.join(timeout=2)

    def get_metrics(self) -> FeedMetrics:
        with self._lock:
            return FeedMetrics(
                quotes=self._metrics.quotes,
                depth_updates=self._metrics.depth_updates,
                errors=self._metrics.errors,
                last_ts=self._metrics.last_ts,
            )

    def _run(self) -> None:
        backoff = 1.0
        while self._running:
            try:
                for snapshot in self._source.stream():
                    if not self._running:
                        break
                    self._handle_snapshot(snapshot)
                if not self._source.follow:
                    break
            except Exception:
                with self._lock:
                    self._metrics.errors += 1
                time.sleep(backoff)
                backoff = min(backoff * 2, 10.0)
            else:
                backoff = 1.0

    def _handle_snapshot(self, snapshot) -> None:
        ts = snapshot.ts
        symbol = snapshot.symbol
        if snapshot.bids and snapshot.asks:
            bid_px, bid_sz = snapshot.bids[0]
            ask_px, ask_sz = snapshot.asks[0]
            quote = Quote(
                ts=ts,
                symbol=symbol,
                bid_px=float(bid_px),
                bid_sz=int(bid_sz),
                ask_px=float(ask_px),
                ask_sz=int(ask_sz),
            )
            self._event_bus.publish(quote)
            with self._lock:
                self._metrics.quotes += 1
                self._metrics.last_ts = ts

        for level, (price, size) in enumerate(snapshot.bids, start=1):
            update = DepthUpdate(
                ts=ts,
                symbol=symbol,
                side="BID",
                price=float(price),
                size=int(size),
                level=level,
                op=None,
            )
            self._event_bus.publish(update)
            with self._lock:
                self._metrics.depth_updates += 1
                self._metrics.last_ts = ts

        for level, (price, size) in enumerate(snapshot.asks, start=1):
            update = DepthUpdate(
                ts=ts,
                symbol=symbol,
                side="ASK",
                price=float(price),
                size=int(size),
                level=level,
                op=None,
            )
            self._event_bus.publish(update)
            with self._lock:
                self._metrics.depth_updates += 1
                self._metrics.last_ts = ts
