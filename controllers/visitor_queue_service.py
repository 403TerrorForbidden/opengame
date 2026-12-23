"""Очередь вызовов жителей на дневной приём."""

from core.entities import Character, GameState
from core.event_bus import EventBus
from data.config_loader import get_game_config

DAILY_CALL_LIMIT = 6


class VisitorQueueService:
    """Формирует очередь вызовов и выдаёт следующего допустимого посетителя (строго до 6 в смену)."""

    def __init__(self, bus: EventBus, state: GameState):
        self.bus = bus
        self.state = state

    def _call_limit(self) -> int:
        return int(get_game_config().get("balance", {}).get("daily_call_limit", DAILY_CALL_LIMIT))

    def remaining_call_budget(self) -> int:
        used = max(0, int(getattr(self.state, "calls_used_today", 0)))
        return max(0, self._call_limit() - used)

    def set_daily_call_queue(self, char_ids: list[str]) -> bool:
        remaining = self.remaining_call_budget()
        if remaining <= 0:
            self.state.call_queue = []
            self.state.calls_left_today = 0
            self.bus.publish("QUEUE_UPDATED", queue=[])
            self.bus.publish(
                "SYSTEM_MSG",
                text="Дневной лимит вызовов (6/6) исчерпан. Завершайте смену и переходите к вечеру.",
            )
            return False

        valid: list[str] = []
        for cid in char_ids:
            if len(valid) >= remaining:
                break
            ch = self.state.characters.get(cid)
            if ch and ch.alive and not ch.exiled and not ch.in_kpz and cid not in valid:
                valid.append(cid)
        self.state.call_queue = valid
        self.state.calls_left_today = remaining
        self.bus.publish("QUEUE_UPDATED", queue=valid)
        return True

    def consume_call(self) -> bool:
        """Списывает 1 вызов из дневного бюджета (максимум 6). Возвращает False, если лимит исчерпан."""
        if self.remaining_call_budget() <= 0:
            self.state.call_queue.clear()
            self.state.calls_left_today = 0
            return False
        self.state.calls_used_today = int(getattr(self.state, "calls_used_today", 0)) + 1
        self.state.calls_left_today = self.remaining_call_budget()
        return True

    def take_next_visitor(self) -> Character | None:
        """Снимает с очереди следующего живого и доступного жителя, списывая 1 дневной вызов."""
        if self.remaining_call_budget() <= 0:
            self.state.call_queue.clear()
            self.state.calls_left_today = 0
            return None

        while self.state.call_queue:
            next_id = self.state.call_queue.pop(0)
            ch = self.state.characters.get(next_id)
            if ch and ch.alive and not ch.exiled and not ch.in_kpz:
                if not self.consume_call():
                    return None
                self.state.visitor_actions_left = 3
                return ch
        self.state.calls_left_today = self.remaining_call_budget()
        return None
