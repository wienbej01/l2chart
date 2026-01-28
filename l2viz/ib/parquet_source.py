"""Parquet-backed depth snapshot source (l2-scalping output)."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator
import math
import time

import pyarrow.parquet as pq


@dataclass(frozen=True)
class DepthSnapshot:
    ts: float
    symbol: str
    bids: list[tuple[float, float]]
    asks: list[tuple[float, float]]


def _is_valid_number(value: float | None) -> bool:
    if value is None:
        return False
    if isinstance(value, float) and math.isnan(value):
        return False
    return True


def _parse_ts(row: dict) -> float:
    ts_epoch = row.get("ts_epoch")
    if ts_epoch is not None and _is_valid_number(ts_epoch):
        return float(ts_epoch)
    ts_utc = row.get("ts_utc")
    if isinstance(ts_utc, str):
        try:
            return datetime.fromisoformat(ts_utc).replace(tzinfo=timezone.utc).timestamp()
        except ValueError:
            pass
    return time.time()


def _extract_levels(row: dict, side: str) -> list[tuple[float, float]]:
    levels: list[tuple[float, float]] = []
    idx = 1
    while True:
        px_key = f"{side}_px_{idx}"
        sz_key = f"{side}_sz_{idx}"
        if px_key not in row or sz_key not in row:
            break
        px = row.get(px_key)
        sz = row.get(sz_key)
        if _is_valid_number(px) and _is_valid_number(sz):
            levels.append((float(px), float(sz)))
        idx += 1
    return levels


def _extract_top_of_book(row: dict) -> tuple[list[tuple[float, float]], list[tuple[float, float]]]:
    bid_px = row.get("bid")
    bid_sz = row.get("bid_size")
    ask_px = row.get("ask")
    ask_sz = row.get("ask_size")
    if _is_valid_number(bid_px) and _is_valid_number(bid_sz):
        bids = [(float(bid_px), float(bid_sz))]
    else:
        bids = []
    if _is_valid_number(ask_px) and _is_valid_number(ask_sz):
        asks = [(float(ask_px), float(ask_sz))]
    else:
        asks = []
    return bids, asks


class ParquetDepthSource:
    """Streams depth snapshots from parquet files under a date/symbol partition."""

    def __init__(
        self,
        base_dir: Path,
        *,
        date: str,
        symbols: list[str],
        poll_interval: float = 1.0,
        follow: bool = True,
    ) -> None:
        self.base_dir = base_dir
        self.date = date
        self.symbols = symbols
        self.poll_interval = poll_interval
        self.follow = follow
        self._processed: set[Path] = set()

    def _list_files(self, symbol: str) -> list[Path]:
        symbol_dir = self.base_dir / f"date={self.date}" / f"symbol={symbol}"
        return sorted(symbol_dir.glob("*.parquet"))

    def stream(self) -> Iterator[DepthSnapshot]:
        while True:
            new_data = False
            for symbol in self.symbols:
                for path in self._list_files(symbol):
                    if path in self._processed:
                        continue
                    new_data = True
                    yield from self._read_file(path, symbol)
                    self._processed.add(path)
            if not self.follow and not new_data:
                break
            if not new_data:
                time.sleep(self.poll_interval)

    def _read_file(self, path: Path, symbol: str) -> Iterator[DepthSnapshot]:
        parquet = pq.ParquetFile(path)
        for batch in parquet.iter_batches():
            data = batch.to_pydict()
            columns = list(data.keys())
            rows = zip(*(data[col] for col in columns))
            for values in rows:
                row = dict(zip(columns, values))
                row_symbol = str(row.get("symbol") or symbol)
                bids = _extract_levels(row, "bid")
                asks = _extract_levels(row, "ask")
                if not bids and not asks:
                    bids, asks = _extract_top_of_book(row)
                if not bids or not asks:
                    continue
                yield DepthSnapshot(
                    ts=_parse_ts(row),
                    symbol=row_symbol,
                    bids=bids,
                    asks=asks,
                )
