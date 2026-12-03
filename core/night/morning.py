"""Утренний переход: выпуск из КПЗ, анонимка, новые заявления и дело Громова."""

import random

from ..models.entities import AnonymousNote, Character, GameState
from ..rules.relations import shift_faction_relation
from .gromov_story import advance_gromov_story
from .incidents import generate_daily_incidents
from .story_director import advance_story_director



def _generate_faction_note(state: GameState, living: list[Character]) -> None:
    """
    Максимум одна записка за ночь; у всех фракций стиль текста одинаковый.

    Простые фракции (самогонщики/интеллигенция) двигают свои цели — просят
    убрать чужака своей прослойки; культисты мешают расследованию — норовят
    убрать ключевого свидетеля (по нему игрок уже добыл улики), не раскрывая
    себя. Текст анонимный, без примет отправителя.
    """
    if not living:
        return
    senders = ["moonshiners", "intelligentsia", "cult"]
    weights = [35, 35, 30]
    # Не дублируем вчерашнюю записку: та же фракция/цель подряд сбивает игрока
    # с толку («я уже исполнил, а записка та же»). Исключаем прошлого отправителя.
    prev_sender = (getattr(state, "last_note_key", "") or "").split(":", 1)[0]
    if prev_sender in senders:
        idx = senders.index(prev_sender)
        senders.pop(idx)
        weights.pop(idx)
    sender = random.choices(senders, weights=weights, k=1)[0]
    if sender == "moonshiners":
        pool = [c for c in living if c.layer1_faction == "intelligentsia"]
    elif sender == "intelligentsia":
        pool = [c for c in living if c.layer1_faction == "moonshiners"]
    else:
        discovered_targets = {
            cl.target_id
            for cl in state.clues.values()
            if cl.discovered_by_player and cl.target_id
        }
        pool = [
            c
            for c in living
            if c.layer2_faction != "cult" and c.char_id in discovered_targets
        ]
    if not pool:
        pool = [
            c
            for c in living
            if c.layer1_faction != sender and c.layer2_faction != sender
        ]
    if not pool:
        return
    prev_key = getattr(state, "last_note_key", "") or ""
    t_char = random.choice(pool)
    for _ in range(3):
        if f"{sender}:{t_char.char_id}" != prev_key:
            break
        t_char = random.choice(pool)
    act_type = random.choice(["arrest_kpz", "search_home"])
    # Нельзя просить обыск, если улики избы уже вскрыты — записка была бы
    # выполнена мгновенно и бессмысленно; переводим на посадку в КПЗ.
    if (
        act_type == "search_home"
        and any(c.discovered_by_player for c in t_char.home_clues)
    ):
        act_type = "arrest_kpz"
    action_hint = (
        "посади в КПЗ до конца сегодняшней смены"
        if act_type == "arrest_kpz"
        else "обыщи его(её) избу сегодня ночью"
    )
    state.last_note_key = f"{sender}:{t_char.char_id}"
    state.active_note = AnonymousNote(
        sender_faction=sender,
        target_id=t_char.char_id,
        action_type=act_type,
        text=f"Анонимная записка под дверью: «Убери с дороги {t_char.name} — {action_hint}. Мы в долгу не останемся».",
    )


def evaluate_note_completion(state: GameState) -> str | None:
    """
    Проверяет, исполнил ли игрок требование активной анонимной записки.

    Вызывается и вечером (при уходе спать), и УТРОМ — до перехода на новый день:
    требование «обыски избы» исполняется ночью, поэтому только утренняя проверка
    ловит его выполнение. При успехе начисляет награду, помечает записку
    исполненной и возвращает текст ответа фракции (None — если не исполнена).
    """
    note = state.active_note
    if not note or note.completed:
        return None
    target = state.characters.get(note.target_id)
    if not target:
        return None

    done = False
    if (
        note.action_type == "arrest_kpz"
        and target.in_kpz
        or note.action_type == "search_home"
        and any(c.discovered_by_player for c in target.home_clues)
    ):
        done = True
    if not done:
        return None

    note.completed = True
    shift_faction_relation(state, note.sender_faction, +18)
    if note.sender_faction in ("moonshiners", "intelligentsia"):
        cur_inf = state.faction_influence.get(note.sender_faction, 0)
        state.faction_influence[note.sender_faction] = min(100, cur_inf + 15)
    state.vodka += 1
    faction_names = {
        "moonshiners": "Самогонщики",
        "intelligentsia": "Кружок интеллигенции",
        "cult": "Тайные доброжелатели",
    }
    fname = faction_names.get(note.sender_faction, "Доброжелатели")
    if note.sender_faction in ("moonshiners", "intelligentsia"):
        lev = f"{fname} усилились в Совете после вашего содействия по {target.name}."
        if lev not in state.council_leverage_notes:
            state.council_leverage_notes.append(lev)
    reward_msg = (
        f"ОТВЕТ НА ЗАПИСКУ ({fname}): «Слово держишь, начальник! "
        f"Оставили у порога бутылку первача и замолвим за тебя словечко на Совете»."
    )
    state.night_log.insert(0, reward_msg)
    # Ответ должен дожить до утренней сводки: вечернюю запись в night_log
    # ночная симуляция затирает полной заменой списка (см. phase.py).
    state.note_reply = reward_msg
    return reward_msg


def apply_morning_transition(state: GameState, living: list[Character]) -> list[str]:
    """Завершает ночь, готовит новый день и возвращает утренние записи."""
    logs: list[str] = []
    # Сначала закрываем вчерашнюю записку: требование «обыска избы» исполняется
    # ночью, и если не проверить его здесь, выполнение игрока пропадёт зря.
    note_reward = evaluate_note_completion(state)
    if note_reward:
        logs.append(note_reward)
    # 5. Освобождение из КПЗ и генерация утренней анонимной записки + дневных заявлений
    for c in state.characters.values():
        if c.in_kpz:
            c.in_kpz = False
            logs.append(f"{c.name} выпущен(а) из КПЗ наутро.")

    state.active_note = None
    _generate_faction_note(state, living)

    state.day += 1
    state.calls_used_today = 0
    state.calls_left_today = 6
    state.call_queue.clear()
    state.revolver_drawn = False
    state.hayloft_visited_tonight = False
    state.ammo_bought_tonight = False
    state.council_feedback = ""
    if int(getattr(state, "psycho_blackmail_stage", 0)) >= 1:
        logs.append(
            "НЕГЛАСНЫЙ ШЁПОТ: Ваш тайный ночной исполнитель напоминает о себе — «мы теперь в одной связке, начальник»."
        )
    generate_daily_incidents(state)
    advance_gromov_story(state, logs)
    advance_story_director(state, logs)
    return logs
