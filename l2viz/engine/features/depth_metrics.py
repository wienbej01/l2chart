"""Depth-to-X ticks and void helpers."""

from __future__ import annotations

from l2viz.engine.book import L2BookTop10


def compute_depth_metrics(
    book: L2BookTop10,
    *,
    ticks: tuple[int, ...] = (2, 5, 10),
) -> dict[str, float | None]:
    depth = book.get_depth_to_ticks(ticks)
    results: dict[str, float | None] = {}
    for tick in ticks:
        bid = float(depth["bids"].get(tick, 0.0))
        ask = float(depth["asks"].get(tick, 0.0))
        total = bid + ask
        imb = (bid - ask) / total if total > 0 else 0.0
        results[f"depth_bid_x{tick}"] = bid
        results[f"depth_ask_x{tick}"] = ask
        results[f"depth_total_x{tick}"] = total
        results[f"depth_imb_x{tick}"] = imb
    results["void_index"] = book.get_void_index()
    return results
