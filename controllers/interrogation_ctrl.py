"""Контроллер допроса как фасад над специализированными сервисами.

Публичный API сохранён для UI и тестов. Очередь визитов, диалоги/тактики,
работа с уликами и силовые меры живут в отдельных сервисах.
"""

from controllers.clue_interrogation_service import ClueInterrogationService
from controllers.tactic_service import TacticService
from controllers.visitor_queue_service import VisitorQueueService
from core.dialogue_engine import DialogueEngine
from core.entities import (
    Character,
    DialogueChoice,
    DialogueTopic,
    DialogueTurn,
    GameState,
    WindowIncident,
)
from core.event_bus import EventBus
from core.rules.verification import verification_refusal


class InterrogationController:
    """Фасад допроса, входящих заявлений, ветвящихся бесед и арок у окошка."""

    def __init__(self, bus: EventBus, state: GameState):
        self.bus = bus
        self.state = state
        self.current_visitor: Character | None = None

        self.clue_service = ClueInterrogationService(bus, state)
        self.tactic_service = TacticService(bus, state, self.clue_service)
        self.queue_service = VisitorQueueService(bus, state)
        self.dialogue_engine = DialogueEngine(state)
        self.dialogue_engine.restore_state(getattr(state, "dialogue_engine_state", {}))
        visitor_id = getattr(state, "current_visitor_id", "")
        if visitor_id:
            visitor = state.characters.get(visitor_id)
            if visitor is not None and visitor.alive and not visitor.exiled and not visitor.in_kpz:
                self.current_visitor = visitor
        if self.current_visitor is None:
            state.current_visitor_id = ""
            state.current_dialogue = None

    def _sync_dialogue_state(self) -> None:
        self.state.dialogue_engine_state = self.dialogue_engine.export_state()

    def _remember_turn(self, turn: DialogueTurn) -> None:
        self.state.current_dialogue = turn
        if self.current_visitor is not None:
            self.state.current_visitor_id = self.current_visitor.char_id
        self._sync_dialogue_state()

    def remember_dialogue_payload(self, payload: dict) -> None:
        visitor = self.current_visitor
        choices = []
        for choice in payload.get("choices") or []:
            if isinstance(choice, DialogueChoice):
                choices.append(choice)
            elif isinstance(choice, dict):
                choices.append(DialogueChoice(**choice))
        turn = DialogueTurn(
            speaker_name=payload.get("speaker") or (visitor.name if visitor else ""),
            text=str(payload.get("text", "")),
            emotion=payload.get("emotion", "neutral"),
            choices=choices,
            speaker_id=payload.get("speaker_id") or (visitor.char_id if visitor else ""),
            topic_id=payload.get("topic_id", ""),
            active_node_id=payload.get("active_node_id", ""),
            completed=bool(payload.get("completed", False)),
        )
        self._remember_turn(turn)

    def clear_dialogue(self) -> None:
        if self.current_visitor is not None:
            self.dialogue_engine.end_conversation(self.current_visitor)
        self.current_visitor = None
        self.state.current_visitor_id = ""
        self.state.current_dialogue = None
        self._sync_dialogue_state()

    def _publish_visitor_called(
        self, visitor: Character, text: str, emotion: str, incident: WindowIncident | None
    ) -> None:
        turn = DialogueTurn(
            speaker_name=visitor.name,
            text=text,
            emotion=emotion,
            speaker_id=visitor.char_id,
        )
        self._remember_turn(turn)
        self.bus.publish(
            "VISITOR_CALLED",
            char_id=visitor.char_id,
            name=visitor.name,
            text=text,
            emotion=emotion,
            actions_left=self.state.visitor_actions_left,
            incident=incident,
        )

    def _publish_turn(self, turn: DialogueTurn) -> None:
        self._remember_turn(turn)
        self.bus.publish(
            "SHOW_DIALOGUE",
            text=turn.text,
            emotion=turn.emotion,
            choices=turn.choices,
            speaker=turn.speaker_name,
            speaker_id=turn.speaker_id,
            topic_id=turn.topic_id,
            active_node_id=turn.active_node_id,
            completed=turn.completed,
        )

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

    def call_resident_to_window(self, char_id: str) -> bool:
        ch = self.state.characters.get(char_id)
        if not ch or not ch.alive or ch.exiled or ch.in_kpz:
            return False
        if self.state.phase == "day_duty":
            if not self.queue_service.consume_call():
                self.bus.publish(
                    "SYSTEM_MSG",
                    text="Лимит вызовов на смену (6/6) исчерпан. Завершите смену >>",
                )
                return False
            if char_id in self.state.call_queue:
                self.state.call_queue.remove(char_id)
        self.state.visitor_actions_left = 3
        self.current_visitor = ch

        self.dialogue_engine.start_conversation(ch)
        self._sync_dialogue_state()
        incident = self.get_current_incident()
        greeting, emo = self.tactic_service.build_opening_greeting(ch, incident)
        self._publish_visitor_called(ch, greeting, emo, incident)
        return True

    def call_next_in_queue(self) -> bool:
        if self.state.phase != "day_duty":
            return False

        ch = self.queue_service.take_next_visitor()
        if ch is None:
            self.clear_dialogue()
            self.bus.publish("VISITOR_DISMISSED", reason="queue_empty")
            rem = self.queue_service.remaining_call_budget()
            msg = (
                "Дневной лимит вызовов (6/6) исчерпан. Нажмите «Завершить смену >>»."
                if rem <= 0
                else f"Очередь пуста (осталось вызовов на смену: {rem}/6). Вызовите по Телефону."
            )
            self.bus.publish("SYSTEM_MSG", text=msg)
            return False

        self.current_visitor = ch
        self.dialogue_engine.start_conversation(ch)
        self._sync_dialogue_state()
        incident = self.get_current_incident()
        greeting, emo = self.tactic_service.build_opening_greeting(ch, incident)
        self._publish_visitor_called(ch, greeting, emo, incident)
        return True

    def get_current_incident(self) -> WindowIncident | None:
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

    # --- Контекстные ветвящиеся разговоры и арки ----------------------------

    def get_contextual_topics(self) -> list[DialogueTopic]:
        return self.dialogue_engine.get_contextual_topics(self.current_visitor)

    def start_topic(self, topic_id: str) -> DialogueTurn | None:
        v = self.current_visitor
        if not v:
            return None
        topics = self.get_contextual_topics()
        topic = next((t for t in topics if t.topic_id == topic_id), None)
        if topic_id.startswith("arc:"):
            can_arc, _ = self.dialogue_engine.can_advance_arc(v)
            if not can_arc:
                turn = self.dialogue_engine.start_topic(v, topic_id)
                self._publish_turn(turn)
                return turn
        if topic and topic.cost > 0 and not self._consume_action():
            return None
        turn = self.dialogue_engine.start_topic(v, topic_id)
        self._publish_turn(turn)
        return turn

    def choose_dialogue_branch(self, choice_id: str) -> DialogueTurn | None:
        v = self.current_visitor
        if not v:
            return None
        turn = self.dialogue_engine.choose_branch(v, choice_id)
        self._publish_turn(turn)
        return turn

    def present_lead(self, lead_id: str) -> DialogueTurn | None:
        v = self.current_visitor
        if not v or not self._consume_action():
            return None
        turn = self.dialogue_engine.present_lead(v, lead_id)
        self._publish_turn(turn)
        return turn

    # --- Совместимые методы разговоров --------------------------------------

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

    def apply_tactic(self, tactic: str, extra: str | None = None) -> bool:
        v = self.current_visitor
        if not v or not self._consume_action():
            return False
        return self.tactic_service.apply_tactic(v, tactic, extra)

    def show_clue(self, clue_id: str) -> None:
        v = self.current_visitor
        clue = self.state.clues.get(clue_id)
        if not v or not clue or not clue.discovered_by_player or not self._consume_action():
            return
        self.clue_service.show_clue(v, clue_id)

    def verify_clue(self, clue_id: str) -> None:
        v = self.current_visitor
        clue = self.state.clues.get(clue_id)
        if not v or not clue or not clue.discovered_by_player:
            return
        refusal = verification_refusal(self.state, v, clue)
        if refusal:
            self.bus.publish("SHOW_DIALOGUE", text=refusal, emotion="neutral")
            return
        if not self._consume_action():
            return
        self.clue_service.verify_clue(v, clue_id)

    def give_clue(self, clue_id: str) -> None:
        v = self.current_visitor
        clue = self.state.clues.get(clue_id)
        if not v or not clue or not clue.discovered_by_player or not self._consume_action():
            return
        self.clue_service.give_clue(v, clue_id)

    def show_or_give_clue(self, clue_id: str, transfer: bool = False) -> None:
        """Совместимая обёртка: показ без экспертизы или безвозвратная передача."""
        if transfer:
            self.give_clue(clue_id)
        else:
            self.show_clue(clue_id)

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
        self.clear_dialogue()
        self.tactic_service.send_visitor_to_kpz(v)

    def shoot_visitor(self) -> bool:
        v = self.current_visitor
        if not v or not self.state.revolver_drawn or self.state.bullets <= 0:
            return False
        self.clear_dialogue()
        return self.tactic_service.shoot_visitor(v)
