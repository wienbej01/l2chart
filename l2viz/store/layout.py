"""Storage layout helpers for session recordings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SessionLayout:
    root_dir: Path
    session_date: str
    session_id: str

    def session_root(self) -> Path:
        return self.root_dir / f"date={self.session_date}" / f"session_id={self.session_id}"

    def symbol_dir(self, symbol: str) -> Path:
        return self.session_root() / f"symbol={symbol}"

    def trades_path(self, symbol: str) -> Path:
        return self.symbol_dir(symbol) / "trades.parquet"

    def quotes_path(self, symbol: str) -> Path:
        return self.symbol_dir(symbol) / "quotes.parquet"

    def depth_path(self, symbol: str) -> Path:
        return self.symbol_dir(symbol) / "l2_events.parquet"

    def bars_path(self, symbol: str, interval_s: int) -> Path:
        if interval_s == 60:
            name = "bars_1m.parquet"
        elif interval_s == 120:
            name = "bars_2m.parquet"
        elif interval_s == 300:
            name = "bars_5m.parquet"
        else:
            raise ValueError(f"Unsupported bar interval: {interval_s}")
        return self.symbol_dir(symbol) / name

    def meta_path(self) -> Path:
        return self.session_root() / "meta.json"
