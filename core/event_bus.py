from collections import defaultdict
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List


@dataclass
class GameEvent:
    name: str
    payload: Dict[str, Any] = field(default_factory=dict)


class EventBus:
    """Лёгкая шина событий (Publish/Subscribe) для связи ядра и интерфейса"""

    def __init__(self):
        self._subscribers: Dict[str, List[Callable[[GameEvent], None]]] = defaultdict(list)

    def subscribe(self, event_name: str, handler: Callable[[GameEvent], None]) -> None:
        if handler not in self._subscribers[event_name]:
            self._subscribers[event_name].append(handler)

    def unsubscribe(self, event_name: str, handler: Callable[[GameEvent], None]) -> None:
        if handler in self._subscribers[event_name]:
            self._subscribers[event_name].remove(handler)

    def publish(self, event_name: str, **payload: Any) -> None:
        event = GameEvent(name=event_name, payload=payload)
        for handler in list(self._subscribers.get(event_name, ())):
            handler(event)
