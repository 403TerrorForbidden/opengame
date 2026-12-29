"""Утренний переход: выпуск из КПЗ, анонимка, новые заявления и дело Громова."""

import random

from ..gender import gender_form
from ..models.entities import AnonymousNote, Character, GameState
from .gromov_story import advance_gromov_story
from .incidents import generate_daily_incidents
from .story_director import advance_story_director
from ..rules.note_service import apply_note_rewards, note_satisfied
from ..rules.sabotage import bed_partner_night_effects, last_cultist_sabotage



def _note_sender_weights(state: GameState) -> tuple[float, float, float]:
    """
    Кто сегодня подкинул записку: случайное чередование фракций, зависящее
    от коэффициентов влияния (faction_influence) и близости ритуала.
    Вчерашний отправитель получает штраф — записки приходят от разных фракций.
    """
    inf = getattr(state, "faction_influence", None) or {}
    w_moon = 25.0 + 0.5 * inf.get("moonshiners", 0)
    w_int = 25.0 + 0.5 * inf.get("intelligentsia", 0)
    w_cult = 20.0 + 0.35 * state.ritual_progress
    prev = state.active_note.sender_faction if state.active_note else None
    if prev == "moonshiners":
        w_moon *= 0.4
    elif prev == "intelligentsia":
        w_int *= 0.4
    elif prev == "cult":
        w_cult *= 0.4
    return (w_moon, w_int, w_cult)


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
        ["moonshiners", "intelligentsia", "cult"], weights=_note_sender_weights(state), k=1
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
        else (
            f"обыщи {gender_form(t_char, 'его', 'её')} избу сегодня ночью "
            "(засчитывай улики, найденные после этой записки)"
        )
    )
    state.last_note_key = f"{sender}:{t_char.char_id}"
    state.active_note = AnonymousNote(
        sender_faction=sender,
        day=state.day,
        target_id=t_char.char_id,
        action_type=act_type,
        text=f"Анонимная записка под дверью: «Убери с дороги {t_char.name} — {action_hint}. Мы в долгу не останемся».",
    )


_BULLETIN_CALM = [
    "На волне всё спокойно, товарищи: надой сдан, сепаратор работает, вечерний концерт хора отменён по погоде.",
    "Передаём сводку погоды: ночью около нуля, туман с низин. Гражданам просим не гулять у мельницы без нужды.",
]

_BULLETIN_UNJUSTIFIED = [
    "Слышим недовольные голоса трудящихся: у некоторых есть вопросы к новому начальнику смены. Спокойствие, только спокойствие.",
    "В районе ходят разговоры о произволе при дознании. Редакция напоминает: ложный донос карается.",
]

_BULLETIN_PROVEN_CULT = [
    "По нашим данным, ряд работников предприятия уличён в антиобщественной деятельности. Проверяйте печати и не принимайте подарков.",
    "Поступали сигналы о странных собраниях. Граждане, сообщайте о вечерних гуденьях в дежурную часть — не молчите.",
]

_BULLETIN_LATE_RITUAL = [
    "…пш-ш… …если вы слышите гуденье со стороны мельницы — это… пш-ш… это не трансформаторная… пш-ш…",
    "Аварийная вставка: радиоточка в третьем десятом самопроизвольно включилась ночью. Соседи слышали гуденье и пение. Не выходите.",
]


def build_radio_bulletin(state: GameState) -> str | None:
    """П1: утренний радиобюллетень «Лён-В» — мир комментирует поведение следователя.

    Приоритет: поздний ритуал > неоправданные жертвы > доказанный культ > накал > спокойный фон.
    Возвращает None в первый день (сводки ещё нет).
    """
    if state.day <= 1:
        return None
    if state.ritual_progress >= 70:
        text = _BULLETIN_LATE_RITUAL[state.day % len(_BULLETIN_LATE_RITUAL)]
    elif len(getattr(state, "unjustified_victims", ()) or ()) >= 1 and state.village_anger >= 45:
        text = _BULLETIN_UNJUSTIFIED[state.day % len(_BULLETIN_UNJUSTIFIED)]
    elif len(getattr(state, "proven_cult_ids", ()) or ()) >= 2:
        text = _BULLETIN_PROVEN_CULT[state.day % len(_BULLETIN_PROVEN_CULT)]
    elif state.village_anger >= 65:
        text = "Радиоточка просит граждан сохранять бдительность: настроение в коллективе накалено, как кипятильник в красном уголке."
    else:
        text = _BULLETIN_CALM[state.day % len(_BULLETIN_CALM)]
    return f"РАДИО «ЛЁН-В»: {text}"


def evaluate_note_completion(state: GameState) -> str | None:
    """
    Проверяет, исполнил ли игрок требование активной анонимной записки.

    Вызывается и вечером (при уходе спать), и УТРОМ — до перехода на новый день:
    требование «обыскай избу» исполняется ночью, поэтому только утренняя проверка
    ловит его выполнение. При успехе начисляет награду (note_service), помечает
    записку исполненной и возвращает текст ответа фракции (None — если не исполнена).
    """
    note = state.active_note
    if not note or note.completed:
        return None
    target = state.characters.get(note.target_id)
    if not target:
        return None
    if not note_satisfied(state, note):
        return None

    note.completed = True
    reward_msg = apply_note_rewards(state, note, target.name)
    state.night_log.insert(0, reward_msg)
    state.last_note_reply = reward_msg
    state.last_note_reply_day = state.day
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
    # Саботаж: ночь на сеновале с культисткой «выжигает» записи; последний
    # культист-гений ближе к концу игры портит протокол и подбрасывает ложный след.
    logs.extend(bed_partner_night_effects(state))
    logs.extend(last_cultist_sabotage(state))
    state.last_hayloft_partner_id = ""
    for c in state.characters.values():
        if c.in_kpz:
            c.in_kpz = False
            logs.append(
                f"{c.name} {gender_form(c, 'выпущен', 'выпущена')} из КПЗ наутро."
            )

    # День инкрементируем до генерации записки: записка и ответ на прошлую
    # должны быть датированы новым утром, а не вчерашним днём.
    state.day += 1
    state.active_note = None
    _generate_faction_note(state, living)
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
    bulletin = build_radio_bulletin(state)
    if bulletin:
        logs.append(bulletin)
    return logs
