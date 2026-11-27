"""Правила Совета деревни: баланс сил, вотум доверия и судьба посёлка."""

from ..models.entities import GameState
from .relations import (
    get_dominant_faction,
    get_faction_members,
    get_living_residents,
    is_faction_hostile,
)


def get_council_balance(state: GameState) -> dict[str, object]:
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


def check_council_standing(state: GameState) -> dict[str, object]:
    living = get_living_residents(state)
    total = len(living)
    if total == 0:
        return {
            "total": 0,
            "support": 0,
            "against": 0,
            "needed": 1,
            "can_exile": False,
            "game_over_shame": False,
            "dominant_faction": None,
            "ousted_by_faction": None,
        }

    needed = (2 * total + 2) // 3
    support_ids = {
        c.char_id for c in living if c.player_relation >= (55 if c.intimidated_by_cult else 35)
    }
    against_ids = {c.char_id for c in living if c.player_relation <= -35}

    dominant = get_dominant_faction(state)
    ousted_by: str | None = None
    coerced = getattr(state, "coerced_ids", set())

    if dominant:
        hostile = is_faction_hostile(state, dominant)
        dom_inf = state.faction_influence.get(dominant, 0)
        swayed_pool = sorted(
            [
                c
                for c in living
                if c.layer1_faction == dominant
                or c.char_id in coerced
                or (c.layer1_faction == "civilian" and c.player_relation < 45)
                or (c.player_relation < 25)
            ],
            key=lambda c: (0 if c.layer1_faction == "civilian" else 1, c.player_relation),
        )
        if hostile:
            for c in living:
                if c.layer1_faction == dominant or c.char_id in coerced:
                    against_ids.add(c.char_id)
                    support_ids.discard(c.char_id)
            extra_sway = max(2, (dom_inf + 9) // 10)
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
            if (
                dom_members
                and (sum(c.player_relation for c in dom_members) / len(dom_members)) >= 12
            ):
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


def compute_village_epilogue(state: GameState) -> tuple[str, str]:
    """Определяет судьбу посёлка «Заря-12» после победы над культом в зависимости от расклада в Совете."""
    dom = get_dominant_faction(state)
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_alive = len(get_faction_members(state, "moonshiners"))
    i_alive = len(get_faction_members(state, "intelligentsia"))

    if dom == "intelligentsia" or (
        dom is None
        and inf.get("intelligentsia", 0) >= inf.get("moonshiners", 0) + 15
        and i_alive >= 2
    ):
        return (
            "СУДЬБА ПОСЁЛКА: СОВЕТ ПОД РУКОЙ ИНТЕЛЛИГЕНЦИИ",
            "После разгрома секты большинство в сельсовете взяла местная интеллигенция. "
            "Отчёты привели в порядок, архив и медпункт отстояли перед районом, а «Зарю-12» оформили "
            "как опытный селекционный пункт. В селе сухо и строго, хоть трактористы и ворчат на новые порядки.",
        )
    if dom == "moonshiners" or (
        dom is None
        and inf.get("moonshiners", 0) >= inf.get("intelligentsia", 0) + 15
        and m_alive >= 2
    ):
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
