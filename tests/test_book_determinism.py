from __future__ import annotations

import hashlib

from l2viz.core.schemas import DepthUpdate
from l2viz.engine.book import L2BookTop10


def _hash_dom(book: L2BookTop10) -> str:
    dom = book.get_dom()
    payload = repr({"bids": dom["bids"], "asks": dom["asks"]}).encode("utf-8")
    return hashlib.sha256(payload).hexdigest()


def test_book_determinism() -> None:
    updates = [
        DepthUpdate(ts=1.0, symbol="TEST", side="BID", price=100.0, size=10, level=1, op="INS"),
        DepthUpdate(ts=1.0, symbol="TEST", side="BID", price=99.5, size=8, level=2, op="INS"),
        DepthUpdate(ts=1.0, symbol="TEST", side="ASK", price=100.5, size=12, level=1, op="INS"),
        DepthUpdate(ts=1.0, symbol="TEST", side="ASK", price=101.0, size=7, level=2, op="INS"),
        DepthUpdate(ts=2.0, symbol="TEST", side="BID", price=100.0, size=12, level=1, op="UPD"),
        DepthUpdate(ts=2.0, symbol="TEST", side="ASK", price=100.5, size=0, level=1, op="DEL"),
        DepthUpdate(ts=2.0, symbol="TEST", side="ASK", price=100.6, size=9, level=1, op="INS"),
        DepthUpdate(ts=3.0, symbol="TEST", side="BID", price=99.0, size=5, level=None, op=None),
        DepthUpdate(ts=4.0, symbol="TEST", side="ASK", price=101.2, size=0, level=None, op=None),
    ]

    first = L2BookTop10(max_levels=10, tick_size=0.01)
    for update in updates:
        first.apply_update(update)
    first_hash = _hash_dom(first)

    second = L2BookTop10(max_levels=10, tick_size=0.01)
    for update in updates:
        second.apply_update(update)
    second_hash = _hash_dom(second)

    assert first_hash == second_hash
