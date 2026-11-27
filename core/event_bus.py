from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from core.logging_config import get_logger

_logger = get_logger(__name__)


@dataclass
class GameEvent:
    name: str
    payload: dict[str, Any] = field(default_factory=dict)


class EventBus:
    """Лёгкая шина событий (Publish/Subscribe) для связи ядра и интерфейса."""

    def __init__(self):
        self._subscribers: dict[str, list[Callable[[GameEvent], None]]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Callable[[GameEvent], None]) -> None:
        if handler not in self._subscribers[event_name]:
            self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: Callable[[GameEvent], None]) -> None:
        if handler in self._subscribers[event_name]:
            self._subscribers[event_name].remove(handler)

    def publish(self, event_name: str, **payload: Any) -> None:
        event = GameEvent(name=event_name, payload=payload)
        handlers = list(self._subscribers.get(event_name, ()))
        _logger.debug("%s -> %d подписчик(ов) | %s", event_name, len(handlers), payload)
        for handler in handlers:
            handler(event)
