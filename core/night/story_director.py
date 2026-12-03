"""Режиссёр 3 актов кампании, кризисных событий и предметных зацепок."""

from core.content.dialogues import ACT_EVENT_VARIANTS, ACT_EVENTS, STORY_LEADS

from ..night.crises import CRISIS_CHOICES
from ..models.entities import GameState, Lead


def seed_story_leads(state: GameState) -> None:
    """Регистрирует каталог зацепок в состоянии новой игры (изначально нераскрыты)."""
    if not hasattr(state, "leads") or state.leads is None:
        state.leads = {}
    for lead_id, spec in STORY_LEADS.items():
        if lead_id not in state.leads:
            state.leads[lead_id] = Lead(
                lead_id=lead_id,
                title=spec["title"],
                kind=spec["kind"],
                owner_id=spec["owner_id"],
                description=spec["description"],
                discovered=False,
                verified=False,
            )


def discover_lead(state: GameState, lead_id: str) -> Lead | None:
    """Открывает предметную зацепку и добавляет запись в журнал дела Громова."""
    seed_story_leads(state)
    lead = state.leads.get(lead_id)
    if not lead:
        return None
    if not lead.discovered:
        lead.discovered = True
        note = f"[Зацепка] {lead.title}: {lead.description}"
        if note not in state.gromov_notes:
            state.gromov_notes.append(note)
    return lead




def _variant_for(ev_id: str, state: GameState) -> tuple[str, str] | None:
    """Выбирает вариант текста бита, если мир реагирует на поведение игрока."""
    variants = ACT_EVENT_VARIANTS.get(ev_id)
    if not variants:
        return None
    proven = len(getattr(state, "proven_cult_ids", ()) or ()) >= 1
    unjustified = bool(getattr(state, "unjustified_victims", None))
    for cond_id in ("unjustified", "proven_cult"):
        spec = variants.get(cond_id)
        if not spec:
            continue
        if cond_id == "unjustified" and unjustified:
            return spec["log"], spec["crisis_text"]
        if cond_id == "proven_cult" and proven:
            return spec["log"], spec["crisis_text"]
    return None

def advance_story_director(state: GameState, logs: list[str]) -> None:
    """Обновляет номер акта (1..3) и активирует кризисные события посёлка «Заря-12»."""
    seed_story_leads(state)
    prev_act = getattr(state, "act", 1)

    if (
        state.day >= 7
        or state.ritual_progress >= 65
        or (state.day >= 5 and len(state.proven_cult_ids) >= 2)
    ):
        state.act = 3
    elif state.day >= 4 or state.ritual_progress >= 25 or state.gromov_chapter >= 4:
        state.act = 2
    else:
        state.act = 1

    if state.act > prev_act:
        logs.append(f"=== НАСТУПИЛ АКТ {state.act} РАССЛЕДОВАНИЯ ===")

    triggered = getattr(state, "act_events_triggered", None)
    if triggered is None:
        state.act_events_triggered = []
        triggered = state.act_events_triggered

    state.pending_crisis_text = ""
    state.pending_crisis_id = ""
    for ev_id, ev in ACT_EVENTS.items():
        if ev_id in triggered:
            continue
        # Реакция на поведение: поджог вспыхивает раньше, если культ уже на взводе
        early = (
            ev_id == "act3_arson_attempt"
            and state.day >= ev["min_day"] - 2
            and (state.ritual_progress >= 55 or len(state.proven_cult_ids) >= 2)
        )
        if (state.day >= ev["min_day"] or early) and state.act >= ev["act"]:
            triggered.append(ev_id)
            variant = _variant_for(ev_id, state)
            log_text = variant[0] if variant else ev["log"]
            crisis_text = variant[1] if variant else ev["crisis_text"]
            logs.append(f"[{ev['title']}] {log_text}")
            state.pending_crisis_text = crisis_text
            if ev_id in CRISIS_CHOICES:
                state.pending_crisis_id = ev_id
            if ev_id == "act2_film_developed":
                discover_lead(state, "lead_film_paramedic")
            elif ev_id == "act2_bread_scare":
                discover_lead(state, "lead_ergot_sample")
            elif ev_id == "act3_final_ultimatum":
                discover_lead(state, "lead_mill_stakes")
            break
