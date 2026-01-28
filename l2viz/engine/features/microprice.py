"""Microprice and inside size helpers."""

from __future__ import annotations


def compute_microprice(
    bid_px: float | None,
    bid_sz: float | None,
    ask_px: float | None,
    ask_sz: float | None,
) -> tuple[float | None, float | None, float | None]:
    if bid_px is None or ask_px is None or bid_sz is None or ask_sz is None:
        return None, None, None
    spread = ask_px - bid_px
    denom = bid_sz + ask_sz
    if denom <= 0:
        return None, spread, None
    microprice = (bid_px * ask_sz + ask_px * bid_sz) / denom
    inside_imbalance = (bid_sz - ask_sz) / denom
    return microprice, spread, inside_imbalance
