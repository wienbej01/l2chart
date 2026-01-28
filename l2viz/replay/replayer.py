"""Deterministic replay engine for recorded sessions."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Iterable
import bisect
import json
import time

import pyarrow as pa
import pyarrow.parquet as pq

from l2viz.core.schemas import DepthUpdate, Quote, Trade


_EVENT_PRIORITY = {
    Quote: 0,
    DepthUpdate: 1,
    Trade: 2,
}


@dataclass(frozen=True)
class ReplayEvent:
    ts: float
    priority: int
    symbol: str
    seq: int
    event: Trade | Quote | DepthUpdate


class ReplaySession:
    """Load recorded events into a deterministic sequence."""

    def __init__(self, session_root: Path, symbols: Iterable[str] | None = None) -> None:
        self.session_root = session_root
        self._meta = self._load_meta()
        self.session_date = str(self._meta.get("session_date") or "")
        self.symbols = list(symbols or self._meta.get("symbols") or self._infer_symbols())
        if not self.symbols:
            raise ValueError(f"No symbols found under {session_root}")
        self._events: list[ReplayEvent] | None = None

    def events(self) -> list[ReplayEvent]:
        if self._events is None:
            self._events = self._load_events()
        return self._events

    def iter_events(self) -> Iterable[Trade | Quote | DepthUpdate]:
        for item in self.events():
            yield item.event

    def _load_meta(self) -> dict:
        meta_path = self.session_root / "meta.json"
        if not meta_path.exists():
            return {}
        with meta_path.open("r", encoding="utf-8") as handle:
            return json.load(handle)

    def _infer_symbols(self) -> list[str]:
        symbols = []
        for path in sorted(self.session_root.glob("symbol=*")):
            if path.is_dir():
                symbols.append(path.name.split("symbol=")[-1])
        return symbols

    def _load_events(self) -> list[ReplayEvent]:
        items: list[ReplayEvent] = []
        seq = 0
        for symbol in self.symbols:
            symbol_dir = self.session_root / f"symbol={symbol}"
            seq = self._load_trades(symbol, symbol_dir, items, seq)
            seq = self._load_quotes(symbol, symbol_dir, items, seq)
            seq = self._load_depth(symbol, symbol_dir, items, seq)
        items.sort(key=lambda item: (item.ts, item.priority, item.symbol, item.seq))
        return items

    def _load_trades(
        self,
        symbol: str,
        symbol_dir: Path,
        items: list[ReplayEvent],
        seq: int,
    ) -> int:
        path = symbol_dir / "trades.parquet"
        if not path.exists():
            return seq
        for row in _read_rows(path):
            event = Trade(
                ts=float(row["ts"]),
                symbol=symbol,
                price=float(row["price"]),
                size=int(row["size"]),
                aggr=str(row["aggr"]),
                bid_px=_opt_float(row.get("bid_px")),
                ask_px=_opt_float(row.get("ask_px")),
            )
            items.append(
                ReplayEvent(
                    ts=event.ts,
                    priority=_EVENT_PRIORITY[Trade],
                    symbol=symbol,
                    seq=seq,
                    event=event,
                )
            )
            seq += 1
        return seq

    def _load_quotes(
        self,
        symbol: str,
        symbol_dir: Path,
        items: list[ReplayEvent],
        seq: int,
    ) -> int:
        path = symbol_dir / "quotes.parquet"
        if not path.exists():
            return seq
        for row in _read_rows(path):
            event = Quote(
                ts=float(row["ts"]),
                symbol=symbol,
                bid_px=float(row["bid_px"]),
                bid_sz=int(row["bid_sz"]),
                ask_px=float(row["ask_px"]),
                ask_sz=int(row["ask_sz"]),
            )
            items.append(
                ReplayEvent(
                    ts=event.ts,
                    priority=_EVENT_PRIORITY[Quote],
                    symbol=symbol,
                    seq=seq,
                    event=event,
                )
            )
            seq += 1
        return seq

    def _load_depth(
        self,
        symbol: str,
        symbol_dir: Path,
        items: list[ReplayEvent],
        seq: int,
    ) -> int:
        path = symbol_dir / "l2_events.parquet"
        if not path.exists():
            return seq
        for row in _read_rows(path):
            level = row.get("level")
            op = row.get("op")
            event = DepthUpdate(
                ts=float(row["ts"]),
                symbol=symbol,
                side=str(row["side"]),
                price=float(row["price"]),
                size=int(row["size"]),
                level=int(level) if level is not None else None,
                op=str(op) if op is not None else None,
            )
            items.append(
                ReplayEvent(
                    ts=event.ts,
                    priority=_EVENT_PRIORITY[DepthUpdate],
                    symbol=symbol,
                    seq=seq,
                    event=event,
                )
            )
            seq += 1
        return seq


class ReplayEngine:
    """Drive deterministic replay with basic playback controls."""

    def __init__(
        self,
        session: ReplaySession,
        *,
        speed: float = 1.0,
        jump_to_ts: float | None = None,
    ) -> None:
        self.session = session
        self.speed = _clamp_speed(speed)
        self._paused = False
        self._events = session.events()
        self._timestamps = [item.ts for item in self._events]
        self._index = 0
        if jump_to_ts is not None:
            self.jump_to(jump_to_ts)

    def pause(self) -> None:
        self._paused = True

    def resume(self) -> None:
        self._paused = False

    def jump_to(self, ts: float) -> None:
        self._index = bisect.bisect_left(self._timestamps, ts)

    def run(self, callbacks: Iterable[Callable[[Trade | Quote | DepthUpdate], None]]) -> None:
        prev_ts: float | None = None
        callbacks_list = list(callbacks)
        while self._index < len(self._events):
            if self._paused:
                time.sleep(0.05)
                continue
            item = self._events[self._index]
            if prev_ts is not None:
                delay = (item.ts - prev_ts) / self.speed
                if delay > 0:
                    time.sleep(delay)
            for callback in callbacks_list:
                callback(item.event)
            prev_ts = item.ts
            self._index += 1


def _read_rows(path: Path) -> list[dict]:
    # Use ParquetFile to read single file directly, avoiding dataset API
    pf = pq.ParquetFile(str(path))
    table = pf.read()
    # Convert dictionary columns to string to avoid merge issues
    schema = table.schema
    for i, field in enumerate(schema):
        if pa.types.is_dictionary(field.type):
            col = table.column(i).dictionary_decode()
            table = table.set_column(i, field.name, col)
    return table.to_pylist()


def _opt_float(value: object | None) -> float | None:
    if value is None:
        return None
    return float(value)


def _clamp_speed(speed: float) -> float:
    if speed <= 0:
        return 1.0
    return max(0.1, min(speed, 10.0))
