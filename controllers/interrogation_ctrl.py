"""Контроллер допроса как фасад над специализированными сервисами.

Публичный API сохранён для UI и тестов. Очередь визитов, диалоги/тактики,
работа с уликами и силовые меры живут в отдельных сервисах.
"""

from typing import Optional

from controllers.clue_interrogation_service import ClueInterrogationService
from controllers.tactic_service import TacticService
from controllers.visitor_queue_service import VisitorQueueService
from core.entities import Character, GameState, WindowIncident
from core.event_bus import EventBus


class InterrogationController:
    """Фасад допроса, входящих заявлений и доверительных бесед у окошка."""

    def __init__(self, bus: EventBus, state: GameState):
        self.bus = bus
        self.state = state
        self.current_visitor: Optional[Character] = None

        self.clue_service = ClueInterrogationService(bus, state)
        self.tactic_service = TacticService(bus, state, self.clue_service)
        self.queue_service = VisitorQueueService(bus, state)

    # --- Совместимые приватные обёртки -------------------------------------

    def _pick_greeting_no_repeat(self, ch: Character):
        return self.tactic_service.pick_greeting_no_repeat(ch)

    def _can_verify(self, v: Character) -> bool:
        """Кто может проверять подлинность улик (роль задаётся в data/roster_db.py)."""
        return self.clue_service.can_verify(v)

    def _consume_action(self) -> bool:
        if not self.current_visitor:
            return False
        if self.state.visitor_actions_left <= 0:
            self.bus.publish(
                "SYSTEM_MSG",
                text="Лимит действий (3/3) исчерпан. Нажмите «Следующий →».",
            )
            return False
        self.state.visitor_actions_left -= 1
        return True

    # --- Очередь и заявления ----------------------------------------------

    def set_daily_call_queue(self, char_ids: list[str]) -> bool:
        return self.queue_service.set_daily_call_queue(char_ids)

    def call_next_in_queue(self) -> bool:
        if self.state.phase != "day_duty":
            return False

        ch = self.queue_service.take_next_visitor()
        if ch is None:
            self.current_visitor = None
            self.bus.publish("VISITOR_DISMISSED", reason="queue_empty")
            self.bus.publish(
                "SYSTEM_MSG",
                text="Список вызовов пуст. Наберите до 6 свидетелей по Телефону или завершите смену.",
            )
            return False

        self.current_visitor = ch
        incident = self.get_current_incident()
        greeting, emo = self.tactic_service.build_opening_greeting(ch, incident)
        self.bus.publish(
            "VISITOR_CALLED",
            char_id=ch.char_id,
            name=ch.name,
            text=greeting,
            emotion=emo,
            actions_left=self.state.visitor_actions_left,
            incident=incident,
        )
        return True

    def get_current_incident(self) -> Optional[WindowIncident]:
        v = self.current_visitor
        if not v:
            return None
        return next(
            (
                inc
                for inc in self.state.daily_incidents
                if inc.visitor_id == v.char_id and not inc.resolved
            ),
            None,
        )

    def resolve_current_incident(self, accept: bool) -> bool:
        """Разрешает входящую жалобу/заявление посетителя (не тратит очки допроса)."""
        v = self.current_visitor
        inc = self.get_current_incident()
        if not v or not inc:
            return False
        return self.tactic_service.resolve_incident(v, inc, accept)

    # --- Разговоры ---------------------------------------------------------

    def ask_about_self(self) -> None:
        """Бесплатное действие: личность жителя от 1-го лица; знакомство теплит контакт (+6)."""
        v = self.current_visitor
        if not v:
            return
        self.tactic_service.ask_about_self(v)

    def talk_heart_to_heart(self) -> bool:
        """Беседа по душам с суточным лимитом и проверкой обид."""
        v = self.current_visitor
        if not v or not self._consume_action():
            return False
        return self.tactic_service.talk_heart_to_heart(v)

    def ask_night_whereabouts(self, half: int = 1) -> None:
        """Честная сверка с реальным ночным расписанием."""
        v = self.current_visitor
        if not v or not self._consume_action():
            return
        self.tactic_service.ask_night_whereabouts(v, half)

    def ask_about_sightings(self) -> None:
        v = self.current_visitor
        if not v or not self._consume_action():
            return
        self.tactic_service.ask_about_sightings(v)

    def chat_or_specialist(self) -> bool:
        """Живая беседа или профессиональное наблюдение специалиста."""
        v = self.current_visitor
        if not v:
            return False
        return self.tactic_service.chat_or_specialist(v)

    # --- Тактики и улики ---------------------------------------------------

    def apply_tactic(self, tactic: str, extra: Optional[str] = None) -> bool:
        v = self.current_visitor
        if not v or not self._consume_action():
            return False
        return self.tactic_service.apply_tactic(v, tactic, extra)

    def show_or_give_clue(self, clue_id: str, transfer: bool = False) -> None:
        v = self.current_visitor
        clue = self.state.clues.get(clue_id)
        if not v or not clue or not self._consume_action():
            return
        self.clue_service.show_or_give_clue(v, clue_id, transfer)

    def confront_with_fact(self, fact_id: str) -> bool:
        """Проверка записи блокнота и очная ставка по противоречию."""
        v = self.current_visitor
        fact = next((f for f in self.state.facts if f.fact_id == fact_id), None)
        if not v or not fact or not self._consume_action():
            return False
        return self.clue_service.confront_with_fact(v, fact_id)

    # --- Силовые меры ------------------------------------------------------

    def send_visitor_to_kpz(self) -> None:
        v = self.current_visitor
        if not v:
            return
        self.current_visitor = None
        self.tactic_service.send_visitor_to_kpz(v)

    def shoot_visitor(self) -> bool:
        v = self.current_visitor
        if not v or not self.state.revolver_drawn or self.state.bullets <= 0:
            return False
        self.current_visitor = None
        return self.tactic_service.shoot_visitor(v)
