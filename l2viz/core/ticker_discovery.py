"""Discover available tickers from SIP selection log and historic recordings."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path


@dataclass
class TickerInfo:
    symbol: str
    source: str  # "live" or "historic"
    date: str | None = None  # YYYY-MM-DD for historic


def discover_sip_tickers(selection_log_dir: Path) -> list[TickerInfo]:
    """Scan SIP selection log for live tickers."""
    tickers = []
    if not selection_log_dir.exists():
        return tickers
    
    for date_dir in sorted(selection_log_dir.glob("date=*"), reverse=True):
        date = date_dir.name.split("=")[-1]
        for parquet_file in date_dir.glob("*.parquet"):
            try:
                import pyarrow.parquet as pq
                table = pq.read_table(parquet_file)
                if "symbol" in table.column_names:
                    symbols = table.column("symbol").to_pylist()
                    for sym in set(symbols):
                        tickers.append(TickerInfo(symbol=sym, source="live", date=date))
                    break  # Only need one file per date
            except Exception:
                continue
        if tickers:
            break  # Only get most recent date
    
    return tickers


def discover_historic_tickers(recordings_dir: Path) -> list[TickerInfo]:
    """Scan recordings directory for historic sessions."""
    tickers = []
    if not recordings_dir.exists():
        return tickers
    
    for date_dir in sorted(recordings_dir.glob("date=*"), reverse=True):
        date = date_dir.name.split("=")[-1]
        for symbol_dir in date_dir.iterdir():
            if symbol_dir.is_dir():
                symbol = symbol_dir.name
                tickers.append(TickerInfo(symbol=symbol, source="historic", date=date))
    
    return tickers


def discover_all_tickers(
    selection_log_dir: Path | None = None,
    recordings_dir: Path | None = None,
) -> list[TickerInfo]:
    """Discover all available tickers from both sources."""
    tickers = []
    
    if selection_log_dir:
        tickers.extend(discover_sip_tickers(selection_log_dir))
    
    if recordings_dir:
        tickers.extend(discover_historic_tickers(recordings_dir))
    
    return tickers
