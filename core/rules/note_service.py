"""
Анонимные записки: честная проверка исполнения и награда от фракции.

Общая логика для вечерней проверки (DeskAndEveningController) и утреннего
перехода (core/night/morning.py): требование записки, закрытое ночной
операцией (обыск избы), должно быть засчитано утром с уведомлением.
"""

from ..models.entities import AnonymousNote, GameState
from .relations import shift_faction_relation

FACTION_NAMES = {
    "moonshiners": "Самогонщики",
    "intelligentsia": "Кружок интеллигенции",
    "cult": "Тайные доброжелатели",
}


def note_satisfied(state: GameState, note: AnonymousNote) -> bool:
    """
    Проверяет, исполнено ли требование записки.

    Для «обыска избы» честный подсчёт по дням: учитываются только улики,
    найденные ИГРОКОМ в день получения записки или позже (ночной обыск
    исполняет записку той же ночью). Улики с day == 0 (старые сейвы до
    введения поля) считаются, чтобы чужие сохранения не «обрезались».
    """
    target = state.characters.get(note.target_id)
    if not target:
        return False

    if note.action_type == "arrest_kpz":
        return bool(target.in_kpz)
    if note.action_type == "search_home":
        return any(
            c.discovered_by_player and (c.day == 0 or c.day >= note.day)
            for c in target.home_clues
        )
    return False


def apply_note_rewards(state: GameState, note: AnonymousNote, target_name: str) -> str:
    """
    Применяет награду фракции за исполненную записку и возвращает текст ответа.
    Текст ответа намеренно не менялся (единый для всех фракций стиль записок).
    """
    shift_faction_relation(state, note.sender_faction, +18)
    if note.sender_faction in ("moonshiners", "intelligentsia"):
        cur_inf = state.faction_influence.get(note.sender_faction, 0)
        state.faction_influence[note.sender_faction] = min(100, cur_inf + 15)
    state.vodka += 1
    fname = FACTION_NAMES.get(note.sender_faction, "Доброжелатели")
    if note.sender_faction in ("moonshiners", "intelligentsia"):
        lev = f"{fname} усилились в Совете после вашего содействия по {target_name}."
        if lev not in state.council_leverage_notes:
            state.council_leverage_notes.append(lev)
    reward_msg = (
        f"ОТВЕТ НА ЗАПИСКУ ({fname}): «Слово держишь, начальник! "
        f"Оставили у порога бутылку первача и замолвим за тебя словечко на Совете»."
    )
    return reward_msg
