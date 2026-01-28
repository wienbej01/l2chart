"""Key level helpers (VWAP, PDH/PDL) and near-touch tags."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta
import json
import os
from pathlib import Path
from typing import Iterable
from urllib.parse import urlencode
from urllib.request import urlopen

from l2viz.core.schemas import Trade
from l2viz.engine.book import L2BookTop10


@dataclass(frozen=True)
class KeyLevels:
    vwap: float | None
    pdh: float | None
    pdl: float | None


class PolygonKeyLevelProvider:
    """Fetch prior-day high/low via Polygon aggregate bars."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        api_key_env: str = "POLYGON_API_KEY",
        base_url: str = "https://api.polygon.io",
        lookback_days: int = 7,
        timeout_s: int = 10,
    ) -> None:
        self.api_key = api_key or _load_api_key(api_key_env)
        if not self.api_key:
            raise ValueError(
                f"Polygon API key missing. Set {api_key_env} or pass api_key."
            )
        self.base_url = base_url.rstrip("/")
        self.lookback_days = lookback_days
        self.timeout_s = timeout_s
        self._cache: dict[tuple[str, str], tuple[float | None, float | None]] = {}

    def get_pdh_pdl(self, symbol: str, session_date: str) -> tuple[float | None, float | None]:
        key = (symbol, session_date)
        if key in self._cache:
            return self._cache[key]
        target = date.fromisoformat(session_date)
        start = (target - timedelta(days=self.lookback_days)).isoformat()
        end = (target - timedelta(days=1)).isoformat()
        path = f"{self.base_url}/v2/aggs/ticker/{symbol}/range/1/day/{start}/{end}"
        params = urlencode(
            {
                "adjusted": "true",
                "sort": "asc",
                "limit": "50000",
                "apiKey": self.api_key,
            }
        )
        url = f"{path}?{params}"
        with urlopen(url, timeout=self.timeout_s) as response:
            payload = json.loads(response.read().decode("utf-8"))
        results = payload.get("results") or []
        if not results:
            self._cache[key] = (None, None)
            return None, None
        last = results[-1]
        pdh = float(last.get("h")) if last.get("h") is not None else None
        pdl = float(last.get("l")) if last.get("l") is not None else None
        self._cache[key] = (pdh, pdl)
        return pdh, pdl


@dataclass
class _WindowState:
    window_s: float
    start_ts: float | None = None
    start_depth: float = 0.0
    min_depth: float = 0.0
    last_depth: float = 0.0
    aggr_buy: int = 0
    aggr_sell: int = 0
    refill_count: int = 0

    def reset(self, ts: float, depth: float) -> None:
        self.start_ts = ts
        self.start_depth = depth
        self.min_depth = depth
        self.last_depth = depth
        self.aggr_buy = 0
        self.aggr_sell = 0
        self.refill_count = 0

    def _ensure_window(self, ts: float, depth: float) -> None:
        if self.start_ts is None or (ts - self.start_ts) > self.window_s:
            self.reset(ts, depth)

    def update_depth(self, ts: float, depth: float) -> None:
        self._ensure_window(ts, depth)
        if depth > self.last_depth:
            self.refill_count += 1
        self.min_depth = min(self.min_depth, depth)
        self.last_depth = depth

    def update_trade(self, ts: float, side: str, size: int, depth: float) -> None:
        self._ensure_window(ts, depth)
        if side == "BUY":
            self.aggr_buy += size
        elif side == "SELL":
            self.aggr_sell += size


@dataclass
class _LevelState:
    absorption: _WindowState
    pull: _WindowState
    refill: _WindowState


class KeyLevelTracker:
    """Track absorption, pull, and refill tags near key levels."""

    def __init__(
        self,
        *,
        tick_size: float | None,
        zone_ticks: int,
        absorption_window_s: float,
        pull_window_s: float,
        refill_window_s: float,
    ) -> None:
        self.tick_size = tick_size
        self.zone_ticks = zone_ticks
        self._levels: dict[str, float] = {}
        self._states: dict[str, _LevelState] = {}
        self._absorption_window_s = absorption_window_s
        self._pull_window_s = pull_window_s
        self._refill_window_s = refill_window_s

    def set_levels(self, levels: dict[str, float | None]) -> None:
        self._levels = {name: price for name, price in levels.items() if price is not None}
        for name in self._levels:
            if name not in self._states:
                self._states[name] = _LevelState(
                    absorption=_WindowState(self._absorption_window_s),
                    pull=_WindowState(self._pull_window_s),
                    refill=_WindowState(self._refill_window_s),
                )

    def update_depth(self, ts: float, book: L2BookTop10) -> None:
        if self.tick_size is None or not self._levels:
            return
        for name, level_price in self._levels.items():
            depth = _depth_near_level(book, level_price, self.tick_size, self.zone_ticks)
            state = self._states[name]
            state.absorption.update_depth(ts, depth)
            state.pull.update_depth(ts, depth)
            state.refill.update_depth(ts, depth)

    def update_trade(self, trade: Trade, book: L2BookTop10) -> None:
        if self.tick_size is None or not self._levels:
            return
        for name, level_price in self._levels.items():
            if abs(trade.price - level_price) > self.zone_ticks * self.tick_size:
                continue
            depth = _depth_near_level(book, level_price, self.tick_size, self.zone_ticks)
            state = self._states[name]
            state.absorption.update_trade(trade.ts, trade.aggr, trade.size, depth)

    def metrics(
        self,
        *,
        ts: float,
        mid_price: float | None,
        absorption_score_min: float,
        pull_ratio_min: float,
        refill_min_count: int,
    ) -> dict[str, object | None]:
        if self.tick_size is None or not self._levels or mid_price is None:
            return _empty_level_metrics()

        nearest_name, nearest_price, dist_ticks = _nearest_level(
            mid_price, self._levels, self.tick_size
        )
        if dist_ticks is None or dist_ticks > self.zone_ticks:
            return {
                **_empty_level_metrics(),
                "nearest_key_level_price": nearest_price,
            }

        state = self._states[nearest_name]
        absorption_score, accept_score = _absorption_scores(state.absorption)
        pull_ratio = _pull_ratio(state.pull)
        refill_count = int(state.refill.refill_count)

        status = "NONE"
        if pull_ratio >= pull_ratio_min:
            status = "PULL"
        elif refill_count >= refill_min_count:
            status = "REFILL"
        elif absorption_score >= absorption_score_min:
            status = "ABSORB"
        elif accept_score >= absorption_score_min:
            status = "ACCEPT"

        return {
            "nearest_key_level_price": nearest_price,
            "level_status": status,
            "absorption_score": absorption_score,
            "pull_ratio": pull_ratio,
            "refill_count": refill_count,
        }


def _depth_near_level(
    book: L2BookTop10,
    level_price: float,
    tick_size: float,
    zone_ticks: int,
) -> float:
    if tick_size <= 0:
        return 0.0
    bound = zone_ticks * tick_size
    dom = book.get_dom()
    depth = 0.0
    for side in ("bids", "asks"):
        for price, size in dom[side]:
            if abs(price - level_price) <= bound:
                depth += float(size)
    return depth


def _nearest_level(
    mid_price: float,
    levels: dict[str, float],
    tick_size: float,
) -> tuple[str, float, float | None]:
    nearest_name = ""
    nearest_price = 0.0
    nearest_dist = None
    for name, price in levels.items():
        dist_ticks = abs(mid_price - price) / tick_size
        if nearest_dist is None or dist_ticks < nearest_dist:
            nearest_name = name
            nearest_price = price
            nearest_dist = dist_ticks
    return nearest_name, nearest_price, nearest_dist


def _absorption_scores(window: _WindowState) -> tuple[float, float]:
    if window.start_ts is None:
        return 0.0, 0.0
    aggr_total = window.aggr_buy + window.aggr_sell
    depth_drop = max(0.0, window.start_depth - window.min_depth)
    absorption_score = max(0.0, aggr_total - depth_drop)
    accept_score = max(0.0, depth_drop - aggr_total)
    return absorption_score, accept_score


def _pull_ratio(window: _WindowState) -> float:
    if window.start_ts is None:
        return 0.0
    removed = max(0.0, window.start_depth - window.min_depth)
    return removed / max(1.0, window.start_depth)


def _empty_level_metrics() -> dict[str, object | None]:
    return {
        "nearest_key_level_price": None,
        "level_status": "NONE",
        "absorption_score": 0.0,
        "pull_ratio": 0.0,
        "refill_count": 0,
    }


def _load_api_key(env_key: str) -> str | None:
    value = os.environ.get(env_key)
    if value:
        return value
    bashrc = Path("~/.bashrc").expanduser()
    if not bashrc.exists():
        return None
    return _parse_bashrc_for_key(bashrc, env_key)


def _parse_bashrc_for_key(path: Path, env_key: str) -> str | None:
    try:
        content = path.read_text(encoding="utf-8")
    except OSError:
        return None
    for raw in content.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export ") :].strip()
        if not line.startswith(f"{env_key}="):
            continue
        value = line.split("=", 1)[1].strip()
        if not value:
            return None
        if value[0] in {"'", "\""}:
            quote = value[0]
            end = value.find(quote, 1)
            return value[1:end] if end != -1 else value[1:]
        return value.split("#", 1)[0].strip()
    return None
