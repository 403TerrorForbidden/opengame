"""Очередь вызовов жителей на дневной приём."""

from typing import List, Optional

from core.entities import Character, GameState
from core.event_bus import EventBus


class VisitorQueueService:
    """Формирует очередь вызовов и выдаёт следующего допустимого посетителя."""

    def __init__(self, bus: EventBus, state: GameState):
        self.bus = bus
        self.state = state

    def set_daily_call_queue(self, char_ids: List[str]) -> bool:
        valid: List[str] = []
        for cid in char_ids[:6]:
            ch = self.state.characters.get(cid)
            if ch and ch.alive and not ch.exiled and not ch.in_kpz and cid not in valid:
                valid.append(cid)
        self.state.call_queue = valid
        self.state.calls_left_today = len(valid)
        self.bus.publish("QUEUE_UPDATED", queue=valid)
        return True

    def take_next_visitor(self) -> Optional[Character]:
        """Снимает с очереди следующего живого и доступного жителя."""
        while self.state.call_queue:
            next_id = self.state.call_queue.pop(0)
            ch = self.state.characters.get(next_id)
            if ch and ch.alive and not ch.exiled and not ch.in_kpz:
                self.state.calls_left_today = len(self.state.call_queue)
                self.state.visitor_actions_left = 3
                return ch
        return None
