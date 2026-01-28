"""In-process pub/sub for normalized events."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable


@dataclass(frozen=True)
class Subscription:
    callback: Callable[[Any], None]
    symbol: str | None
    event_type: type | None


def _event_symbol(event: Any) -> str | None:
    return getattr(event, "symbol", None)


def _event_type(event: Any) -> type:
    return type(event)


class EventBus:
    """Minimal event bus with optional symbol/type filters."""

    def __init__(self) -> None:
        self._subscriptions: list[Subscription] = []

    def subscribe(
        self,
        callback: Callable[[Any], None],
        *,
        symbol: str | None = None,
        event_type: type | None = None,
    ) -> None:
        self._subscriptions.append(Subscription(callback, symbol, event_type))

    def publish(self, event: Any) -> None:
        for sub in list(self._subscriptions):
            if sub.symbol and sub.symbol != _event_symbol(event):
                continue
            if sub.event_type and sub.event_type is not _event_type(event):
                continue
            sub.callback(event)
