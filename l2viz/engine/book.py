"""Top-10 L2 book state with deterministic updates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

from l2viz.core.schemas import DepthUpdate


_OP_INSERT = {"INS", "INSERT", "ADD", "NEW"}
_OP_UPDATE = {"UPD", "UPDATE", "MOD", "CHANGE"}
_OP_DELETE = {"DEL", "DELETE", "REMOVE", "RM"}


def _normalize_side(side: str) -> str:
    side_norm = side.upper()
    if side_norm in {"BID", "B", "BUY"}:
        return "BID"
    if side_norm in {"ASK", "A", "SELL"}:
        return "ASK"
    raise ValueError(f"Unknown side '{side}'")


def _normalize_op(op: str | None) -> str | None:
    if not op:
        return None
    op_norm = op.upper()
    if op_norm in _OP_INSERT:
        return "INS"
    if op_norm in _OP_UPDATE:
        return "UPD"
    if op_norm in _OP_DELETE:
        return "DEL"
    return op_norm


@dataclass
class _BookSide:
    side: str
    max_levels: int
    levels: list[tuple[float, float]]

    def set_levels(self, levels: Iterable[tuple[float, float]]) -> None:
        cleaned: list[tuple[float, float]] = []
        for price, size in levels:
            if size <= 0:
                continue
            cleaned.append((float(price), float(size)))
        self.levels = cleaned
        self._sort_trim()

    def apply_update(self, update: DepthUpdate) -> None:
        op = _normalize_op(update.op)
        if update.level is not None:
            self._apply_with_level(update, op)
        else:
            self._apply_with_price(update, op)

    def _apply_with_price(self, update: DepthUpdate, op: str | None) -> None:
        price = float(update.price)
        size = float(update.size)
        if op == "DEL" or size <= 0:
            self._remove_by_price(price)
            return

        if self._replace_by_price(price, size):
            self._sort_trim()
            return

        if op == "INS" or op == "UPD" or op is None:
            self.levels.append((price, size))
            self._sort_trim()

    def _apply_with_level(self, update: DepthUpdate, op: str | None) -> None:
        idx = max(update.level - 1, 0)
        price = float(update.price)
        size = float(update.size)

        if op == "DEL" or size <= 0:
            if 0 <= idx < len(self.levels):
                del self.levels[idx]
            else:
                self._remove_by_price(price)
            self._sort_trim()
            return

        if op == "INS":
            self._remove_by_price(price)
            if idx >= len(self.levels):
                self.levels.append((price, size))
            else:
                self.levels.insert(idx, (price, size))
            self._sort_trim()
            return

        if 0 <= idx < len(self.levels):
            self.levels[idx] = (price, size)
        else:
            self.levels.append((price, size))
        self._sort_trim()

    def _remove_by_price(self, price: float) -> None:
        self.levels = [(px, sz) for px, sz in self.levels if px != price]

    def _replace_by_price(self, price: float, size: float) -> bool:
        for idx, (px, _sz) in enumerate(self.levels):
            if px == price:
                self.levels[idx] = (price, size)
                return True
        return False

    def _sort_trim(self) -> None:
        reverse = self.side == "BID"
        self.levels = sorted(self.levels, key=lambda lvl: lvl[0], reverse=reverse)
        if len(self.levels) > self.max_levels:
            self.levels = self.levels[: self.max_levels]


class L2BookTop10:
    """Maintain top-10 L2 book with deterministic updates."""

    def __init__(self, *, max_levels: int = 10, tick_size: float | None = None) -> None:
        if max_levels <= 0:
            raise ValueError("max_levels must be positive")
        if tick_size is not None and tick_size <= 0:
            raise ValueError("tick_size must be positive when provided")
        self.max_levels = max_levels
        self.tick_size = tick_size
        self.symbol: str | None = None
        self._bids = _BookSide("BID", max_levels, [])
        self._asks = _BookSide("ASK", max_levels, [])

    def apply_update(self, update: DepthUpdate) -> None:
        self._assert_symbol(update.symbol)
        side = _normalize_side(update.side)
        if side == "BID":
            self._bids.apply_update(update)
        else:
            self._asks.apply_update(update)

    def apply_snapshot(
        self,
        *,
        symbol: str,
        bids: Iterable[tuple[float, float]],
        asks: Iterable[tuple[float, float]],
    ) -> None:
        self._assert_symbol(symbol)
        self._bids.set_levels(bids)
        self._asks.set_levels(asks)

    def get_dom(self) -> dict[str, list[tuple[float, float]]]:
        return {
            "bids": list(self._bids.levels),
            "asks": list(self._asks.levels),
        }

    def depth_to_ticks(self, ticks: Iterable[int]) -> dict[str, dict[int, float]]:
        ticks_list = sorted(set(int(t) for t in ticks))
        return {
            "bids": self._depth_to_ticks_side(self._bids.levels, ticks_list, is_bid=True),
            "asks": self._depth_to_ticks_side(self._asks.levels, ticks_list, is_bid=False),
        }

    def get_depth_to_ticks(self, ticks: Iterable[int]) -> dict[str, dict[int, float]]:
        return self.depth_to_ticks(ticks)

    def void_index(self) -> float | None:
        if self.tick_size is None:
            return None
        bid_void = self._void_index_side(self._bids.levels)
        ask_void = self._void_index_side(self._asks.levels)
        if bid_void is None and ask_void is None:
            return None
        if bid_void is None:
            return ask_void
        if ask_void is None:
            return bid_void
        return 0.5 * (bid_void + ask_void)

    def get_void_index(self) -> float | None:
        return self.void_index()

    def _assert_symbol(self, symbol: str) -> None:
        if self.symbol is None:
            self.symbol = symbol
            return
        if self.symbol != symbol:
            raise ValueError(
                f"L2BookTop10 handles a single symbol ({self.symbol}); got {symbol}"
            )

    def _depth_to_ticks_side(
        self,
        levels: list[tuple[float, float]],
        ticks: list[int],
        *,
        is_bid: bool,
    ) -> dict[int, float]:
        depth: dict[int, float] = {tick: 0.0 for tick in ticks}
        if not levels:
            return depth

        best_price = levels[0][0]
        for tick in ticks:
            if self.tick_size is None:
                depth[tick] = float(sum(size for _px, size in levels[:tick]))
                continue
            price_limit = (
                best_price - tick * self.tick_size
                if is_bid
                else best_price + tick * self.tick_size
            )
            if is_bid:
                depth[tick] = float(sum(size for px, size in levels if px >= price_limit))
            else:
                depth[tick] = float(sum(size for px, size in levels if px <= price_limit))
        return depth

    def _void_index_side(self, levels: list[tuple[float, float]]) -> float | None:
        if self.tick_size is None:
            return None
        if len(levels) < 2:
            return 0.0
        gap_ticks = 0
        for prev, curr in zip(levels, levels[1:]):
            gap = abs(prev[0] - curr[0])
            gap_tick_count = int(round(gap / self.tick_size)) - 1
            if gap_tick_count > 0:
                gap_ticks += gap_tick_count
        denom = max(self.max_levels - 1, 1)
        return min(1.0, gap_ticks / denom)

