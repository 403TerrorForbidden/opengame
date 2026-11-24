"""Оркестратор ночной симуляции: ритуал, свидетели, следователи, культ и утро."""

from typing import List

from ..models.entities import GameState
from .cult_actions import run_cult_actions
from .detectives import run_detective_actions
from .morning import apply_morning_transition
from .ritual import simulate_ritual_progress
from .schedules import build_night_schedules
from .sightings import distribute_sightings, simulate_night_sightings
from ..rules import get_living_residents


def resolve_night_phase(state: GameState) -> List[str]:
    """Ночная симуляция без 5-дневного лимита: прогресс ритуала (10/6/4 + отчаяние),
    гео-свидетели, детективы, записка и утренние заявления."""
    logs: List[str] = []
    state.last_night_findings.clear()
    schedules = build_night_schedules(state)
    living = get_living_residents(state)

    ritual_logs, desperation_mode = simulate_ritual_progress(state, schedules, living)
    logs.extend(ritual_logs)

    new_sightings = simulate_night_sightings(state, schedules, living, desperation_mode)
    distribute_sightings(state, new_sightings)

    logs.extend(run_detective_actions(state, schedules, living))
    logs.extend(run_cult_actions(state, living))
    logs.extend(apply_morning_transition(state, living))

    state.phase = "morning_report"
    state.night_log = logs
    return logs
