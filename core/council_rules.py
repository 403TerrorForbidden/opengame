from typing import Dict, List, Optional, Tuple
from core.entities import Character, GameState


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


def get_council_balance(state: GameState) -> Dict[str, object]:
    """Считает расклад сил в Совете с учётом влияния фракций и прижатых уликами голосов."""
    living = get_living_residents(state)
    total = len(living)
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_inf = inf.get("moonshiners", 0)
    i_inf = inf.get("intelligentsia", 0)
    dominant = get_dominant_faction(state)
    coerced = getattr(state, "coerced_ids", set())

    m_members = [c for c in living if c.layer1_faction == "moonshiners"]
    i_members = [c for c in living if c.layer1_faction == "intelligentsia"]
    c_members = [c for c in living if c.layer1_faction == "civilian"]

    m_power = len(m_members) + (m_inf // 20)
    i_power = len(i_members) + (i_inf // 20)
    if dominant == "moonshiners":
        m_power += sum(1 for c in c_members if c.char_id in coerced)
    elif dominant == "intelligentsia":
        i_power += sum(1 for c in c_members if c.char_id in coerced)

    return {
        "total": total,
        "moonshiners_inf": m_inf,
        "intelligentsia_inf": i_inf,
        "moonshiners_power": m_power,
        "intelligentsia_power": i_power,
        "dominant": dominant,
        "dominant_hostile": bool(dominant and is_faction_hostile(state, dominant)),
        "coerced_count": len([cid for cid in coerced if cid in {c.char_id for c in living}]),
    }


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


def check_council_standing(state: GameState) -> Dict[str, object]:
    living = get_living_residents(state)
    total = len(living)
    if total == 0:
        return {
            "total": 0, "support": 0, "against": 0, "needed": 1,
            "can_exile": False, "game_over_shame": False,
            "dominant_faction": None, "ousted_by_faction": None,
        }

    needed = (2 * total + 2) // 3
    support_ids = {c.char_id for c in living if c.player_relation >= 35}
    against_ids = {c.char_id for c in living if c.player_relation <= -35}

    dominant = get_dominant_faction(state)
    ousted_by: Optional[str] = None
    coerced = getattr(state, "coerced_ids", set())

    if dominant:
        hostile = is_faction_hostile(state, dominant)
        dom_inf = state.faction_influence.get(dominant, 0)
        swayed_pool = [
            c for c in living
            if c.layer1_faction == dominant
            or c.char_id in coerced
            or (c.layer1_faction == "civilian" and c.player_relation < 45)
        ]
        if hostile:
            for c in living:
                if c.layer1_faction == dominant or c.char_id in coerced:
                    against_ids.add(c.char_id)
                    support_ids.discard(c.char_id)
            extra_sway = max(1, dom_inf // 15)
            for c in swayed_pool:
                if len(against_ids) >= needed or extra_sway <= 0:
                    break
                if c.char_id not in against_ids:
                    against_ids.add(c.char_id)
                    support_ids.discard(c.char_id)
                    extra_sway -= 1
            if len(against_ids) >= needed:
                ousted_by = dominant
        else:
            dom_members = [c for c in living if c.layer1_faction == dominant]
            if dom_members and (sum(c.player_relation for c in dom_members) / len(dom_members)) >= 12:
                for c in living:
                    if c.layer1_faction == dominant or c.char_id in coerced:
                        support_ids.add(c.char_id)
                        against_ids.discard(c.char_id)

    return {
        "total": total,
        "support": len(support_ids),
        "against": len(against_ids),
        "needed": needed,
        "can_exile": (len(support_ids) >= needed and not state.council_exile_used),
        "game_over_shame": (len(against_ids) >= needed),
        "dominant_faction": dominant,
        "ousted_by_faction": ousted_by,
    }


def compute_village_epilogue(state: GameState) -> Tuple[str, str]:
    """Определяет судьбу посёлка «Заря-12» после победы над культом в зависимости от расклада в Совете."""
    dom = get_dominant_faction(state)
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_alive = len(get_faction_members(state, "moonshiners"))
    i_alive = len(get_faction_members(state, "intelligentsia"))

    if dom == "intelligentsia" or (dom is None and inf.get("intelligentsia", 0) >= inf.get("moonshiners", 0) + 15 and i_alive >= 2):
        return (
            "СУДЬБА ПОСЁЛКА: СОВЕТ ПОД РУКОЙ ИНТЕЛЛИГЕНЦИИ",
            "После разгрома секты большинство в сельсовете взяла местная интеллигенция. "
            "Отчёты привели в порядок, архив и медпункт отстояли перед районом, а «Зарю-12» оформили "
            "как опытный селекционный пункт. В селе сухо и строго, хоть трактористы и ворчат на новые порядки.",
        )
    if dom == "moonshiners" or (dom is None and inf.get("moonshiners", 0) >= inf.get("intelligentsia", 0) + 15 and m_alive >= 2):
        return (
            "СУДЬБА ПОСЁЛКА: ВОЛЬНИЦА САМОГОНЩИКОВ",
            "Культ выжжен, но реальная власть в Совете перешла к подпольной артели самогонщиков. "
            "На складские недостачи в районе закрыли глаза, по зимнику пошли бочки первача, а новый участковый "
            "живёт по негласному уговору с местными воротилами: в посёлке сытно, но закон теперь свой.",
        )
    return (
        "СУДЬБА ПОСЁЛКА: ХРУПКОЕ РАВНОВЕСИЕ",
        "Ни одна группировка не сумела подмять сельсовет под себя. Зима обещает быть тяжёлой, "
        "но совхоз устоял: поля засеяны, люди поглядывают друг на друга с оглядкой, а спорные вопросы "
        "по-прежнему решаются на общем сходе без диктата одной клики.",
    )


def hand_over_clue(state: GameState, recipient: Character, clue_id: str) -> str:
    clue = state.clues.get(clue_id)
    if not clue or not clue.discovered_by_player:
        return "invalid_clue"

    victim = state.characters.get(clue.target_id)
    if not victim:
        return "invalid_clue"

    del state.clues[clue_id]

    if recipient.char_id == victim.char_id:
        recipient.player_relation = clamp(recipient.player_relation + 22)
        recipient.has_key = True
        return "returned_to_owner"

    faction_names = {
        "moonshiners": "Самогонщики",
        "intelligentsia": "Интеллигенция",
    }

    if recipient.layer1_faction != "civilian":
        rec_f = recipient.layer1_faction
        if rec_f == victim.layer1_faction:
            recipient.player_relation = clamp(recipient.player_relation - 14)
            shift_faction_relation(state, rec_f, -10)
            state.faction_influence[rec_f] = max(0, state.faction_influence.get(rec_f, 0) - 8)
            mark_faction_quarrel(state, recipient, severity=2)
            return "backfired_own_clan"

        rival_f = "intelligentsia" if rec_f == "moonshiners" else "moonshiners"
        gain = 24 if victim.layer1_faction != "civilian" else 18
        state.faction_influence[rec_f] = min(100, state.faction_influence.get(rec_f, 0) + gain)
        if victim.layer1_faction == rival_f:
            state.faction_influence[rival_f] = max(0, state.faction_influence.get(rival_f, 0) - 10)
        state.coerced_ids.add(victim.char_id)
        victim.player_relation = clamp(victim.player_relation - 14)
        recipient.player_relation = clamp(recipient.player_relation + 20)
        shift_faction_relation(state, rec_f, +12)
        fname = faction_names.get(rec_f, rec_f)
        note = f"{fname} прижали {victim.name} переданной уликой ({clue.title[:36]})."
        if note not in state.council_leverage_notes:
            state.council_leverage_notes.append(note)
        return "given_to_rival_clan"

    recipient.player_relation = clamp(recipient.player_relation + 8)
    return "given_to_civilian"
