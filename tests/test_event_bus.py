from __future__ import annotations

from dataclasses import dataclass

from l2viz.core.event_bus import EventBus


@dataclass(frozen=True)
class DummyEvent:
    symbol: str
    value: int


def test_event_bus_filters() -> None:
    bus = EventBus()
    seen_all = []
    seen_symbol = []
    seen_type = []

    bus.subscribe(lambda e: seen_all.append(e))
    bus.subscribe(lambda e: seen_symbol.append(e), symbol="AAPL")
    bus.subscribe(lambda e: seen_type.append(e), event_type=DummyEvent)

    bus.publish(DummyEvent(symbol="AAPL", value=1))
    bus.publish(DummyEvent(symbol="MSFT", value=2))

    assert len(seen_all) == 2
    assert len(seen_symbol) == 1
    assert seen_symbol[0].symbol == "AAPL"
    assert len(seen_type) == 2
