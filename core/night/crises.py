"""П3 — кризисы акта с выбором и последствиями.

Каждое кризисное событие акта (ACT_EVENTS) при срабатывании ставит
``state.pending_crisis_id``. Утром в утренней сводке игрок обязан выбрать
один из вариантов ответа; последствия применяются сразу и попадают в
заметки Громова. Если игрок ушёл в ночь, не решив кризис, срабатывает
строгий вариант бездействия (``ignore_pending_crisis``).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from core.entities import GameState

FACTIONS = ("moonshiners", "intelligentsia")

CRISIS_CHOICES: dict[str, list[dict]] = {
    "act1_bridge_out": [
        {
            "key": "council",
            "label": "Созвать Совет: распределить работы",
            "result": "Совет назначил бригады на ремонт сорок второго километра — люди заняты делом, страх отступил.",
            "effects": {"village_anger": -5, "influence": {"intelligentsia": 5}},
        },
        {
            "key": "posts",
            "label": "Выставить посты на дороге",
            "result": "Посты на размытой дороге держали сутки: люди устали и ропщут, но ритуал сорвать не удалось.",
            "effects": {"village_anger": 4, "ritual_progress": -4},
        },
        {
            "key": "lockdown",
            "label": "Запереть часть до прояснения",
            "result": "Часть заперта на трое суток — в посёлке зреет глухое озлобление на управление.",
            "effects": {"village_anger": 8},
        },
    ],
    "act1_radio_storm": [
        {
            "key": "guard",
            "label": "Ночной караул у линии",
            "result": "Караул застукал сезонного работника с кусачками: его отколотили, обряд этой ночью сорвался.",
            "effects": {"ritual_progress": -4, "village_anger": 2},
        },
        {
            "key": "wait",
            "label": "Ничего не предпринимать",
            "result": "Линию оставили в покое. Интеллигенция оценила выдержку управления — без погони за тенью.",
            "effects": {"influence": {"intelligentsia": 4}},
        },
    ],
    "act2_bread_scare": [
        {
            "key": "vodka",
            "label": "Выдать водку из резерва под обеззараживание",
            "result": "Водка ушла на «дезинфекцию»: паника улеглась, самогонщики довольны, но обряд продвинулся в суматохе.",
            "effects": {"vodka": -1, "village_anger": -6, "ritual_progress": 2},
        },
        {
            "key": "flour",
            "label": "Публично показать муку и анализ",
            "result": "Открытая проверка муки у колодца успокоила людей и подняла авторитет управления.",
            "effects": {"influence": {"intelligentsia": 6}, "village_anger": -2},
        },
    ],
    "act2_commission_rumor": [
        {
            "key": "neutral",
            "label": "Держать нейтралитет до приезда комиссии",
            "result": "Управление промолчало на Совете — обе фракции считают его удобным, но села горечь от бездействия.",
            "effects": {"village_anger": 2},
        },
        {
            "key": "intelligentsia",
            "label": "Опереться на интеллигенцию",
            "result": "Учительница и фельдшер повели голоса: управление получило надёжный тыл, самогонщики затаили злобу.",
            "effects": {"influence": {"intelligentsia": 8, "moonshiners": -6}},
        },
        {
            "key": "moonshiners",
            "label": "Договориться с самогонщиками",
            "result": "Ключ голосов куплен у самогонщиков — деревня видит сделку, интеллигенция в ярости.",
            "effects": {"influence": {"moonshiners": 8, "intelligentsia": -6}},
        },
    ],
    "act3_arson_attempt": [
        {
            "key": "curfew",
            "label": "Ввести комендантский час с патрулями",
            "result": "Патрули поймали поджигателя с канистрой: обряд задержан, но у посёлка отбита охота гулять.",
            "effects": {"bullets": -1, "ritual_progress": -5, "village_anger": 3},
        },
        {
            "key": "interrogations",
            "label": "Массовые допросы по списку милиции",
            "result": "Допросы прошли жёстко: следы замело, но от управления шарахаются встречные.",
            "effects": {"ritual_progress": -3, "village_anger": 5},
        },
    ],
    "act3_final_ultimatum": [
        {
            "key": "detachment",
            "label": "Отправить личный состав к печи",
            "result": "Люди управления встали живой цепью у северной просеки — обряд сорван, доверия в посёлке больше не прибавилось.",
            "effects": {"ritual_progress": -6, "village_anger": 2},
        },
        {
            "key": "safe",
            "label": "Спрятать каравай в сейф как вещдок",
            "result": "Каравай с пуговицей Громова — первый настоящий вещдок по делу, теперь он под замком.",
            "effects": {},
        },
    ],
}

# Бездействие всегда хуже самого неудачного выбора.
CRISIS_INACTION: dict[str, tuple[str, dict]] = {
    "act1_bridge_out": (
        "Кризис прошёл без управления: люди сами ладили переправу и потеряли двух мужиков под настилом.",
        {"village_anger": 8},
    ),
    "act1_radio_storm": (
        "Связь так и не восстановили: за ночь обряд шёл без помех, посёлок поверил в безнаказанность.",
        {"village_anger": 6, "ritual_progress": 6},
    ),
    "act2_bread_scare": (
        "Панику не гасили: толпа разгромила ларёк и побила стёкла в сельпо.",
        {"village_anger": 7},
    ),
    "act2_commission_rumor": (
        "Пока управление молчало, голоса на Совете поделили самогонщики.",
        {"influence": {"moonshiners": 6}},
    ),
    "act3_arson_attempt": (
        "Пожарную ночь никто не дежурил: сгорел амбар и полдома Председателя.",
        {"village_anger": 7, "ritual_progress": 4},
    ),
    "act3_final_ultimatum": (
        "Ультиматум остался без ответа: ночью у части трижды жгли огни, обряд близок к финалу.",
        {"ritual_progress": 6, "village_anger": 6},
    ),
}


def get_crisis_choices(crisis_id: str) -> list[dict]:
    """Варианты ответа для кризиса (пусто, если кризис неизвестен)."""
    return CRISIS_CHOICES.get(crisis_id, [])


def _clamp_state(state) -> None:
    state.village_anger = max(0, min(100, int(state.village_anger)))
    state.ritual_progress = max(0, min(state.ritual_max, int(state.ritual_progress)))
    state.vodka = max(0, int(state.vodka))
    state.bullets = max(0, int(state.bullets))


def _apply_effects(state, effects: dict) -> None:
    if not effects:
        return
    if "village_anger" in effects:
        state.village_anger += effects["village_anger"]
    if "ritual_progress" in effects:
        state.ritual_progress += effects["ritual_progress"]
    if "vodka" in effects:
        state.vodka += effects["vodka"]
    if "bullets" in effects:
        state.bullets += effects["bullets"]
    for faction, delta in (effects.get("influence") or {}).items():
        if faction in FACTIONS:
            infl = state.faction_influence
            infl[faction] = max(0, infl.get(faction, 0) + delta)
    _clamp_state(state)


def resolve_crisis(state, crisis_id: str, choice_key: str) -> str | None:
    """Применяет выбор игрока и снимает кризис. Возвращает текст результата."""
    choices = CRISIS_CHOICES.get(crisis_id, [])
    if getattr(state, "pending_crisis_id", "") != crisis_id:
        return None
    choice = next((c for c in choices if c["key"] == choice_key), None)
    if choice is None:
        return None
    _apply_effects(state, choice.get("effects") or {})
    result = choice.get("result", "")
    state.gromov_notes.append(f"[Кризис] {result}")
    state.pending_crisis_id = ""
    state.pending_crisis_text = ""
    return result


def ignore_pending_crisis(state) -> str | None:
    """Строгие последствия бездействия. Возвращает строку для ночного лога."""
    crisis_id = getattr(state, "pending_crisis_id", "")
    if not crisis_id:
        return None
    result, effects = CRISIS_INACTION.get(crisis_id, ("Кризис прошёл без участия управления.", {"village_anger": 6}))
    _apply_effects(state, effects)
    state.gromov_notes.append(f"[Кризис — бездействие] {result}")
    state.pending_crisis_id = ""
    state.pending_crisis_text = ""
    return result
