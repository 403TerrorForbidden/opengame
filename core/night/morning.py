"""Утренний переход: выпуск из КПЗ, анонимка, новые заявления и дело Громова."""

import random

from ..models.entities import AnonymousNote, Character, GameState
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
    sender = random.choices(
        ["moonshiners", "intelligentsia", "cult"], weights=(35, 35, 30), k=1
    )[0]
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
    t_char = random.choice(pool)
    act_type = random.choice(["arrest_kpz", "search_home"])
    action_hint = (
        "посади в КПЗ до конца сегодняшней смены"
        if act_type == "arrest_kpz"
        else "обыщи его(её) избу сегодня ночью"
    )
    state.active_note = AnonymousNote(
        sender_faction=sender,
        target_id=t_char.char_id,
        action_type=act_type,
        text=f"Анонимная записка под дверью: «Убери с дороги {t_char.name} — {action_hint}. Мы в долгу не останемся».",
    )


def apply_morning_transition(state: GameState, living: list[Character]) -> list[str]:
    """Завершает ночь, готовит новый день и возвращает утренние записи."""
    logs: list[str] = []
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
