"""Координатор допросов, входящих инцидентов и социальных тактик у окошка."""

from typing import Optional, Tuple

from controllers.clue_interrogation_service import ClueInterrogationService
from controllers.incident_service import IncidentService
from controllers.social_tactic_service import SocialTacticService
from core.entities import Character, GameState, WindowIncident
from core.event_bus import EventBus


class TacticService:
    """Единый фасад над IncidentService и SocialTacticService (обратная совместимость API)."""

    def __init__(self, bus: EventBus, state: GameState, clue_service: ClueInterrogationService):
        self.bus = bus
        self.state = state
        self.clue_service = clue_service
        self.incidents = IncidentService(bus, state, clue_service)
        self.social = SocialTacticService(bus, state, clue_service)
        self._recent_greetings = self.incidents._recent_greetings

    def pick_greeting_no_repeat(self, ch: Character) -> Tuple[str, str]:
        return self.incidents.pick_greeting_no_repeat(ch)

    def build_opening_greeting(
        self, ch: Character, incident: Optional[WindowIncident]
    ) -> Tuple[str, str]:
        return self.incidents.build_opening_greeting(ch, incident)

    def resolve_incident(self, v: Character, inc: WindowIncident, accept: bool) -> bool:
        return self.incidents.resolve_incident(v, inc, accept)

    def ask_about_self(self, v: Character) -> None:
        self.social.ask_about_self(v)

    def talk_heart_to_heart(self, v: Character) -> bool:
        return self.social.talk_heart_to_heart(v)

    def extract_insight_to_notebook(
        self, speaker: Character, tag: str = "Инсайд"
    ) -> Optional[Tuple[str, int, str]]:
        return self.social.extract_insight_to_notebook(speaker, tag=tag)

    def try_emit_cover_or_slander(self, speaker: Character) -> Optional[str]:
        return self.social.try_emit_cover_or_slander(speaker)

    def ask_night_whereabouts(self, v: Character, half: int = 1) -> None:
        self.social.ask_night_whereabouts(v, half=half)

    def ask_about_sightings(self, v: Character) -> None:
        self.social.ask_about_sightings(v)

    def apply_tactic(self, v: Character, tactic: str, extra: Optional[str] = None) -> bool:
        return self.social.apply_tactic(v, tactic, extra=extra)

    def chat_or_specialist(self, v: Character) -> bool:
        return self.social.chat_or_specialist(v)

    def send_visitor_to_kpz(self, v: Character) -> None:
        self.social.send_visitor_to_kpz(v)

    def shoot_visitor(self, v: Character) -> bool:
        return self.social.shoot_visitor(v)
