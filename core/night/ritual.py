"""Ночной прогресс лесного обряда и этапы тревоги (баланс на 10+ смен)."""

from typing import Dict, List, Tuple

from ..models.entities import Character, GameState
from ..rules import get_ritual_stage_info


def simulate_ritual_progress(
    state: GameState,
    schedules: Dict[str, Dict[int, Tuple[int, str, str]]],
    living: List[Character],
) -> Tuple[List[str], bool]:
    """Считает вклад ночной сходки (веса 10/6/4 = 20%, снижается по мере устранения культистов)."""
    logs: List[str] = []
    prev_stage, _ = get_ritual_stage_info(state.ritual_progress)

    role_weights: Dict[str, int] = {
        "Глава Культа": 10,
        "Брат Колобок": 6,
        "Младший брат": 4,
    }
    active_cult_walkers = []
    gain = 0
    for c in living:
        if c.layer2_faction != "cult" or c.in_kpz:
            continue
        char_sched = schedules.get(c.char_id, {})
        _, h1_loc, _ = char_sched.get(1, (0, "home", ""))
        _, h2_loc, _ = char_sched.get(2, (0, "home", ""))
        if (h1_loc in ("shrine", "bakery", "glade")) or (h2_loc in ("shrine", "bakery", "glade")):
            active_cult_walkers.append(c)
            gain += role_weights.get(c.layer2_role, 2)

    desperation_mode = False
    if len(active_cult_walkers) == 1 and (state.ritual_progress >= 70 or state.day >= 8):
        gain = max(gain, 6)
        desperation_mode = True
    elif state.day >= 7 and len(active_cult_walkers) >= 2:
        gain = min(20, gain + 2)

    if gain > 0:
        state.ritual_progress = min(state.ritual_max, state.ritual_progress + gain)
        logs.append(
            f"Ночью над тайгой замечен дым и отсвет огня (участников сходки: {len(active_cult_walkers)}). "
            f"Обряд продвинулся (+{gain}%)."
        )
        if desperation_mode:
            logs.append("Оставшийся сектант действует в отчаянии и спешке — замечено яркое зарево!")
    else:
        logs.append("Ночью лесное капище пустовало — обряд не продвинулся ни на процент.")

    new_stage, new_stage_name = get_ritual_stage_info(state.ritual_progress)
    if new_stage > prev_stage:
        logs.append(f"ТРЕВОГА В СЕЛЕ! Наступил новый этап обряда: «{new_stage_name}».")
    return logs, desperation_mode
