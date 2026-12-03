"""
Оркестратор ночной симуляции: ритуал, свидетели, следователи, культ и утро.

Дополнительно: вечерняя экспертиза показаний (кросс-чек рапортов против лжи
гения) и ночной визит сломанного Психа к окну дежурки.
"""

from ..dialogue.memory import psycho_whisper
from ..models.entities import GameState
from ..rules import get_living_residents
from ..rules.evidence import sweep_false_statements
from .cult_actions import run_cult_actions
from .detectives import run_detective_actions
from .morning import apply_morning_transition
from .ritual import simulate_ritual_progress
from .schedules import build_night_schedules
from .sightings import distribute_sightings, simulate_night_sightings


def resolve_night_phase(state: GameState) -> list[str]:
    """Ночная симуляция без 5-дневного лимита: прогресс ритуала (10/6/4 + отчаяние),
    гео-свидетели, детективы, записка и утренние заявления."""
    logs: list[str] = []
    state.last_night_findings.clear()

    logs.extend(sweep_false_statements(state))

    schedules = build_night_schedules(state)
    living = get_living_residents(state)

    ritual_logs, desperation_mode = simulate_ritual_progress(state, schedules, living)
    logs.extend(ritual_logs)

    new_sightings = simulate_night_sightings(state, schedules, living, desperation_mode)
    distribute_sightings(state, new_sightings)

    logs.extend(run_detective_actions(state, schedules, living))
    logs.extend(run_cult_actions(state, living))

    psycho = next(
        (c for c in living if c.layer2_faction == "psycho" and c.alive and not c.in_kpz),
        None,
    )
    if psycho and state.day >= 2:
        whisper = psycho_whisper(state, psycho)
        if whisper:
            logs.append(
                f"НОЧНОЙ ВИЗИТ: {psycho.name} постучал в окно дежурной части и прошептал {whisper}"
            )

    logs.extend(apply_morning_transition(state, living))

    state.phase = "morning_report"
    # Ответ фракции на исполненную записку добавляется ВЕЧЕРОМ (до ночи) и был бы
    # потерян при полной замене night_log — переносим его в свежую сводку.
    if getattr(state, "note_reply", "") and state.note_reply not in logs:
        logs.insert(0, state.note_reply)
    state.note_reply = ""
    state.night_log = logs
    return logs