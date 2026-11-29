"""
Ночной прогресс лесного обряда и этапы тревоги (баланс на 10+ смен).

Паника посёлка питает обряд: запуганные культом свидетели и надломленные
нервы мирных ускоряют его. Игрок гасит страх гарантией защиты и спокойными
допросами — так давление на посёлок становится обратной связью.
"""

from ..models.entities import Character, GameState
from ..rules import get_ritual_stage_info


def _village_fear_bonus(state: GameState) -> tuple[int, str | None]:
    """Уровень страха посёлка (0..2) и прибавка к обряду; без имён и фракций."""
    residents = [c for c in state.characters.values() if c.alive and not c.exiled]
    intimidated = sum(1 for c in residents if getattr(c, "intimidated_by_cult", False))
    broken = sum(1 for c in residents if c.nerve_state in ("shaken", "cracked"))

    level = 0
    if intimidated >= 1 or broken >= 2:
        level = 1
    if intimidated >= 3 or broken >= 4 or (state.act >= 3 and intimidated >= 2):
        level = 2

    if level == 0:
        return 0, None
    note = (
        "Страх ходит по дворам, и обряд пьёт его жадно (+4%)."
        if level == 2
        else "Страх шепчется по дворам — обряд ускоряется (+2%)."
    )
    return 2 * level, note


def simulate_ritual_progress(
    state: GameState,
    schedules: dict[str, dict[int, tuple[int, str, str]]],
    living: list[Character],
) -> tuple[list[str], bool]:
    """Считает вклад ночной сходки (веса 10/6/4 = 20%, снижается по мере устранения культистов)."""
    logs: list[str] = []
    prev_stage, _ = get_ritual_stage_info(state.ritual_progress)

    role_weights: dict[str, int] = {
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

    fear_bonus, fear_note = _village_fear_bonus(state)
    if gain > 0:
        gain = min(20, gain + fear_bonus)
        state.ritual_progress = min(state.ritual_max, state.ritual_progress + gain)
        logs.append(
            f"Ночью над тайгой замечен дым и отсвет огня (участников сходки: {len(active_cult_walkers)}). "
            f"Обряд продвинулся (+{gain}%)."
        )
        if desperation_mode:
            logs.append("Оставшийся сектант действует в отчаянии и спешке — замечено яркое зарево!")
        if fear_note:
            logs.append(fear_note)
    else:
        logs.append("Ночью лесное капище пустовало — обряд не продвинулся ни на процент.")

    new_stage, new_stage_name = get_ritual_stage_info(state.ritual_progress)
    if new_stage > prev_stage:
        logs.append(f"ТРЕВОГА В СЕЛЕ! Наступил новый этап обряда: «{new_stage_name}».")
    return logs, desperation_mode