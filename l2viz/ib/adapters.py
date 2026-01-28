"""Helpers for IBKR-style event normalization."""

from __future__ import annotations


def infer_aggressor(
    trade_px: float,
    bid_px: float | None,
    ask_px: float | None,
    *,
    tick_size: float,
    eps_mult: float = 0.25,
) -> str:
    if bid_px is None or ask_px is None:
        return "UNK"
    eps = tick_size * eps_mult
    if trade_px >= ask_px - eps:
        return "BUY"
    if trade_px <= bid_px + eps:
        return "SELL"
    return "UNK"
