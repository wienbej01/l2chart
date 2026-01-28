"""Core dataclass schemas for normalized L2 events."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Mapping


@dataclass(frozen=True)
class Trade:
    ts: float
    symbol: str
    price: float
    size: int
    aggr: str
    bid_px: float | None = None
    ask_px: float | None = None


@dataclass(frozen=True)
class Quote:
    ts: float
    symbol: str
    bid_px: float
    bid_sz: int
    ask_px: float
    ask_sz: int


@dataclass(frozen=True)
class DepthUpdate:
    ts: float
    symbol: str
    side: str
    price: float
    size: int
    level: int | None = None
    op: str | None = None


@dataclass(frozen=True)
class Bar:
    bar_start_ts: float
    bar_end_ts: float
    symbol: str
    o: float
    h: float
    l: float
    c: float
    v: int


@dataclass(frozen=True)
class FeatureSlice:
    ts: float
    symbol: str
    fields: Mapping[str, float | int | str | None] = field(default_factory=dict)
