"""Отношения с жителями и расклад фракционных сил.

Модуль отвечает только за базовые операции над отношениями: границы значений,
списки живых жителей и членов фракций, враждебность, ссоры и сдвиг отношений.
"""

from typing import Dict, List, Optional

from ..models.entities import Character, GameState


def clamp(val: int, low: int = -100, high: int = 100) -> int:
    return max(low, min(high, val))


def get_living_residents(state: GameState) -> List[Character]:
    return [c for c in state.characters.values() if c.alive and not c.exiled]


def get_faction_members(state: GameState, faction: str) -> List[Character]:
    return [c for c in get_living_residents(state) if c.layer1_faction == faction]


def get_dominant_faction(state: GameState) -> Optional[str]:
    """Возвращает фракцию, захватившую доминирование в Совете (влияние >= 30 и отрыв от конкурента)."""
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_inf = inf.get("moonshiners", 0)
    i_inf = inf.get("intelligentsia", 0)
    if m_inf >= 30 and m_inf >= i_inf + 10:
        return "moonshiners"
    if i_inf >= 30 and i_inf >= m_inf + 10:
        return "intelligentsia"
    return None


def is_faction_hostile(state: GameState, faction: str) -> bool:
    if faction not in ("moonshiners", "intelligentsia"):
        return False
    if getattr(state, "faction_betrayed", {}).get(faction, False):
        return True
    members = get_faction_members(state, faction)
    if not members:
        return False
    avg_rel = sum(c.player_relation for c in members) / len(members)
    leader_hostile = any(c.is_faction_leader and c.player_relation <= -20 for c in members)
    return leader_hostile or avg_rel <= -15


def mark_faction_quarrel(state: GameState, target: Character, severity: int = 1) -> None:
    """Фиксирует ссору/удар по члену фракции; если фракция уже возвышена в Совете — она готовит импичмент."""
    f = target.layer1_faction
    if f not in ("moonshiners", "intelligentsia"):
        return
    if not hasattr(state, "faction_betrayed"):
        state.faction_betrayed = {"moonshiners": False, "intelligentsia": False}
    if severity >= 2 or target.is_faction_leader or target.player_relation <= -25:
        if state.faction_influence.get(f, 0) >= 30:
            state.faction_betrayed[f] = True


def shift_faction_relation(state: GameState, faction: str, delta: int) -> None:
    """Меняет отношение клана; при росте дружбы с одной фракцией отношения с конкурирующей падают."""
    if faction == "civilian":
        return

    rival = None
    if faction == "moonshiners":
        rival = "intelligentsia"
    elif faction == "intelligentsia":
        rival = "moonshiners"

    for c in get_living_residents(state):
        if c.layer1_faction == faction:
            c.player_relation = clamp(c.player_relation + delta)
        elif rival and c.layer1_faction == rival and delta > 0:
            c.player_relation = clamp(c.player_relation - max(3, delta // 2))


def get_trust_tier_label(relation: int) -> str:
    if relation >= 60:
        return "Свой человек"
    if relation >= 35:
        return "Доверяет"
    if relation >= 15:
        return "Расположен"
    if relation >= -10:
        return "Настороже"
    return "Враждебен"


def update_nerve_state(char: Character) -> str:
    """Обновляет шкалу нервного состояния по уровню самообладания (0..100)."""
    comp = clamp(int(getattr(char, "composure", 100)), 0, 100)
    char.composure = comp
    if comp >= 70:
        char.nerve_state = "calm"
    elif comp >= 40:
        char.nerve_state = "tense"
    elif comp >= 15:
        char.nerve_state = "shaken"
    else:
        char.nerve_state = "cracked"
    return char.nerve_state


def shift_composure(char: Character, delta: int) -> str:
    """Плавно сдвигает самообладание собеседника с учётом его стойкости и обновляет nerve_state."""
    cur = int(getattr(char, "composure", 100))
    if delta < 0:
        # Высокая стойкость смягчает резкое давление, но не делает человека неуязвимым
        res_factor = max(0.55, 1.15 - char.resilience * 0.05)
        eff = min(-2, int(round(delta * res_factor)))
    else:
        eff = delta
    char.composure = clamp(cur + eff, 0, 100)
    return update_nerve_state(char)


def get_nerve_tier_label(nerve_state: str) -> str:
    return {
        "calm": "Спокоен",
        "tense": "Напряжён",
        "shaken": "Дрогнул",
        "cracked": "Надломлен",
    }.get(nerve_state, "Спокоен")


def can_overcome_intimidation(state: GameState, char: Character) -> tuple[bool, str]:
    """Снятие страха перед культом требует доказанной силы следствия или высокого личного доверия."""
    if not getattr(char, "intimidated_by_cult", False):
        return True, ""

    has_proven = len(getattr(state, "proven_cult_ids", set())) >= 1
    has_enforcement = any(
        c.in_kpz or ((not c.alive or c.exiled) and c.layer2_faction == "cult")
        for c in state.characters.values()
    )
    has_gun_force = bool(getattr(state, "revolver_drawn", False) and getattr(state, "bullets", 0) > 0)
    flags = getattr(char, "memory_flags", None) or []
    pledge_given = f"reassure_pledge:{char.char_id}" in flags

    if (has_proven or has_enforcement) and char.player_relation >= 20:
        return True, "proof"
    if char.player_relation >= 45 and pledge_given:
        return True, "deep_trust"
    if char.player_relation >= 35 and has_gun_force and pledge_given:
        return True, "armed_backing"

    if char.player_relation < 20:
        return (
            False,
            "Пока я вам совсем не доверяю... Нам хотя бы нужно человеческое доверие (20+) "
            "и доказательство, что вы умеете зажимать сектантов.",
        )
    if not (has_proven or has_enforcement):
        return (
            False,
            "Одни слова не защитят от топора ночью! Покажите делом — посадите подозреваемого в КПЗ, "
            "предъявите железобетонную улику или закрепите доверие (45+ и повторная встреча).",
        )
    return (
        False,
        "Мне ещё нужно убедиться, что вы не отступите... Приходите ещё раз, когда страсти чуть улягутся.",
    )


