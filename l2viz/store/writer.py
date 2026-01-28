"""Parquet session writer for normalized events."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterable
from zoneinfo import ZoneInfo

import pyarrow as pa
import pyarrow.parquet as pq

from l2viz.core.schemas import Bar, DepthUpdate, Quote, Trade
from l2viz.store.layout import SessionLayout


TRADE_SCHEMA = pa.schema(
    [
        ("ts", pa.float64()),
        ("price", pa.float64()),
        ("size", pa.int64()),
        ("aggr", pa.string()),
        ("bid_px", pa.float64()),
        ("ask_px", pa.float64()),
    ]
)

QUOTE_SCHEMA = pa.schema(
    [
        ("ts", pa.float64()),
        ("bid_px", pa.float64()),
        ("bid_sz", pa.int64()),
        ("ask_px", pa.float64()),
        ("ask_sz", pa.int64()),
    ]
)

DEPTH_SCHEMA = pa.schema(
    [
        ("ts", pa.float64()),
        ("side", pa.string()),
        ("price", pa.float64()),
        ("size", pa.int64()),
        ("level", pa.int64()),
        ("op", pa.string()),
    ]
)

BAR_SCHEMA = pa.schema(
    [
        ("bar_start_ts", pa.float64()),
        ("bar_end_ts", pa.float64()),
        ("o", pa.float64()),
        ("h", pa.float64()),
        ("l", pa.float64()),
        ("c", pa.float64()),
        ("v", pa.int64()),
    ]
)

BAR_INTERVALS = (60, 120, 300)

@dataclass
class DataQualityCounters:
    dropped_events: int = 0
    unknown_aggressor: int = 0
    depth_gaps: int = 0


class SessionWriter:
    """Record Trade/Quote/DepthUpdate events to parquet with a session meta.json."""

    def __init__(
        self,
        root_dir: Path,
        session_id: str,
        symbol_list: list[str],
        *,
        session_date: str | None = None,
        flush_seconds: float = 5.0,
        flush_events: int = 1000,
        compression: str = "zstd",
        threshold_pack_id: str | None = None,
        depth_gap_s: float = 1.0,
    ) -> None:
        self.root_dir = root_dir
        self.session_id = session_id
        self.symbol_list = symbol_list
        self.session_date = session_date or self._default_session_date()
        self.flush_seconds = flush_seconds
        self.flush_events = flush_events
        self.compression = compression
        self.threshold_pack_id = threshold_pack_id
        self.depth_gap_s = depth_gap_s

        self.layout = SessionLayout(root_dir, self.session_date, self.session_id)
        self.layout.session_root().mkdir(parents=True, exist_ok=True)

        self._trade_buffers: dict[str, list[dict]] = {sym: [] for sym in symbol_list}
        self._quote_buffers: dict[str, list[dict]] = {sym: [] for sym in symbol_list}
        self._depth_buffers: dict[str, list[dict]] = {sym: [] for sym in symbol_list}
        self._bar_buffers: dict[int, dict[str, list[dict]]] = {
            interval: {sym: [] for sym in symbol_list} for interval in BAR_INTERVALS
        }

        self._writers: dict[tuple[str, str], pq.ParquetWriter] = {}
        self._last_flush = time.monotonic()
        self._dq = DataQualityCounters()
        self._counts = {"trades": 0, "quotes": 0, "depth": 0}
        self._bar_counts = {interval: 0 for interval in BAR_INTERVALS}
        self._ts_start: float | None = None
        self._ts_end: float | None = None
        self._last_depth_ts: dict[str, float] = {}

    def append_trade(self, trade: Trade) -> None:
        if trade.symbol not in self._trade_buffers:
            self._dq.dropped_events += 1
            return
        if trade.aggr == "UNK":
            self._dq.unknown_aggressor += 1
        self._trade_buffers[trade.symbol].append(
            {
                "ts": float(trade.ts),
                "price": float(trade.price),
                "size": int(trade.size),
                "aggr": trade.aggr,
                "bid_px": trade.bid_px,
                "ask_px": trade.ask_px,
            }
        )
        self._counts["trades"] += 1
        self._update_ts(trade.ts)
        self._maybe_flush()

    def append_quote(self, quote: Quote) -> None:
        if quote.symbol not in self._quote_buffers:
            self._dq.dropped_events += 1
            return
        self._quote_buffers[quote.symbol].append(
            {
                "ts": float(quote.ts),
                "bid_px": float(quote.bid_px),
                "bid_sz": int(quote.bid_sz),
                "ask_px": float(quote.ask_px),
                "ask_sz": int(quote.ask_sz),
            }
        )
        self._counts["quotes"] += 1
        self._update_ts(quote.ts)
        self._maybe_flush()

    def append_depth(self, depth: DepthUpdate) -> None:
        if depth.symbol not in self._depth_buffers:
            self._dq.dropped_events += 1
            return
        last_ts = self._last_depth_ts.get(depth.symbol)
        if last_ts is not None and depth.ts - last_ts > self.depth_gap_s:
            self._dq.depth_gaps += 1
        self._last_depth_ts[depth.symbol] = float(depth.ts)
        self._depth_buffers[depth.symbol].append(
            {
                "ts": float(depth.ts),
                "side": depth.side,
                "price": float(depth.price),
                "size": int(depth.size),
                "level": depth.level,
                "op": depth.op,
            }
        )
        self._counts["depth"] += 1
        self._update_ts(depth.ts)
        self._maybe_flush()

    def append_bar(self, bar: Bar, interval_s: int) -> None:
        if interval_s not in self._bar_buffers:
            raise ValueError(f"Unsupported bar interval: {interval_s}")
        if bar.symbol not in self._bar_buffers[interval_s]:
            self._dq.dropped_events += 1
            return
        self._bar_buffers[interval_s][bar.symbol].append(
            {
                "bar_start_ts": float(bar.bar_start_ts),
                "bar_end_ts": float(bar.bar_end_ts),
                "o": float(bar.o),
                "h": float(bar.h),
                "l": float(bar.l),
                "c": float(bar.c),
                "v": int(bar.v),
            }
        )
        self._bar_counts[interval_s] += 1
        self._update_ts(bar.bar_end_ts)
        self._maybe_flush()

    def flush(self) -> None:
        self._flush_buffers("trades", self._trade_buffers, TRADE_SCHEMA)
        self._flush_buffers("quotes", self._quote_buffers, QUOTE_SCHEMA)
        self._flush_buffers("depth", self._depth_buffers, DEPTH_SCHEMA)
        for interval in BAR_INTERVALS:
            self._flush_bar_buffers(interval)
        self._last_flush = time.monotonic()

    def close(self) -> None:
        self.flush()
        for writer in self._writers.values():
            writer.close()
        self._writers.clear()
        self._write_meta()

    def _default_session_date(self) -> str:
        now = datetime.now(timezone.utc).astimezone(ZoneInfo("America/New_York"))
        return now.strftime("%Y-%m-%d")

    def _update_ts(self, ts: float) -> None:
        if self._ts_start is None or ts < self._ts_start:
            self._ts_start = ts
        if self._ts_end is None or ts > self._ts_end:
            self._ts_end = ts

    def _maybe_flush(self) -> None:
        total = sum(len(buf) for buf in self._trade_buffers.values())
        total += sum(len(buf) for buf in self._quote_buffers.values())
        total += sum(len(buf) for buf in self._depth_buffers.values())
        total += sum(
            len(buf)
            for interval in BAR_INTERVALS
            for buf in self._bar_buffers[interval].values()
        )
        elapsed = time.monotonic() - self._last_flush
        if total >= self.flush_events or elapsed >= self.flush_seconds:
            self.flush()

    def _flush_buffers(
        self,
        kind: str,
        buffers: dict[str, list[dict]],
        schema: pa.Schema,
    ) -> None:
        for symbol, rows in buffers.items():
            if not rows:
                continue
            writer = self._get_writer(symbol, kind, schema)
            table = pa.Table.from_pylist(rows, schema=schema)
            writer.write_table(table)
            rows.clear()

    def _flush_bar_buffers(self, interval: int) -> None:
        buffers = self._bar_buffers[interval]
        for symbol, rows in buffers.items():
            if not rows:
                continue
            writer = self._get_bar_writer(symbol, interval)
            table = pa.Table.from_pylist(rows, schema=BAR_SCHEMA)
            writer.write_table(table)
            rows.clear()

    def _get_writer(self, symbol: str, kind: str, schema: pa.Schema) -> pq.ParquetWriter:
        key = (symbol, kind)
        if key in self._writers:
            return self._writers[key]

        symbol_dir = self.layout.symbol_dir(symbol)
        symbol_dir.mkdir(parents=True, exist_ok=True)
        if kind == "trades":
            path = self.layout.trades_path(symbol)
        elif kind == "quotes":
            path = self.layout.quotes_path(symbol)
        else:
            path = self.layout.depth_path(symbol)
        writer = pq.ParquetWriter(
            path,
            schema=schema,
            compression=self.compression,
            use_dictionary=False,
        )
        self._writers[key] = writer
        return writer

    def _get_bar_writer(self, symbol: str, interval: int) -> pq.ParquetWriter:
        key = (symbol, f"bars_{interval}")
        if key in self._writers:
            return self._writers[key]
        symbol_dir = self.layout.symbol_dir(symbol)
        symbol_dir.mkdir(parents=True, exist_ok=True)
        path = self.layout.bars_path(symbol, interval)
        writer = pq.ParquetWriter(
            path,
            schema=BAR_SCHEMA,
            compression=self.compression,
            use_dictionary=False,
        )
        self._writers[key] = writer
        return writer

    def _write_meta(self) -> None:
        trade_count = self._counts["trades"]
        unknown_aggr_frac = (
            self._dq.unknown_aggressor / trade_count if trade_count else 0.0
        )
        bars_summary = {
            "1m": self._bar_counts[60],
            "2m": self._bar_counts[120],
            "5m": self._bar_counts[300],
        }
        meta = {
            "session_id": self.session_id,
            "session_date": self.session_date,
            "symbols": self.symbol_list,
            "threshold_pack_id": self.threshold_pack_id,
            "counts": self._counts,
            "bars": bars_summary,
            "data_quality": {
                "dropped_events": self._dq.dropped_events,
                "unknown_aggressor": self._dq.unknown_aggressor,
                "unknown_aggressor_frac": unknown_aggr_frac,
                "depth_gaps": self._dq.depth_gaps,
                "depth_gap_threshold_s": self.depth_gap_s,
            },
            "ts_start": self._ts_start,
            "ts_end": self._ts_end,
        }
        path = self.layout.meta_path()
        with path.open("w", encoding="utf-8") as handle:
            json.dump(meta, handle, indent=2, sort_keys=True)
