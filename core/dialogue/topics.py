"""Формирование 3 актуальных контекстных тем диалога для панели у окошка."""

from collections.abc import Callable

from core.dialogue.memory import find_close_in_trouble
from core.models.entities import Character, DialogueTopic, GameState
from core.rules import update_nerve_state
from core.content.dialogues import (
    ARC_STAGE_PROMPTS,
    BASE_TOPICS_BY_CHAR,
    CULT_TRAIT_CATALOG,
    PERSONAL_ARCS,
)


def _can_confront_cult(state: GameState, visitor: Character) -> bool:
    """
    Открывает тему очной ставки (cult_dossier) только при реальной доказательной базе,
    чтобы наличие кнопки не работало как бесплатный радар на сектантов.
    """
    if visitor.layer2_faction != "cult":
        return False
    if visitor.char_id in getattr(state, "proven_cult_ids", set()):
        return True
    active_facts = [
        f
        for f in getattr(state, "facts", [])
        if f.subject_id == visitor.char_id
        and not getattr(f, "is_lie", False)
        and getattr(f, "doubt", 0) < 2
    ]
    return visitor.nerve_state == "cracked" and len(active_facts) >= 2


def get_probe_branches_left(
    visitor: Character,
    visit_state: dict,
    ensure_flags_fn: Callable[[Character], list[str]],
) -> list[dict]:
    spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
    flags = set(ensure_flags_fn(visitor))
    vbranches: set[str] = visit_state["branches"]
    remaining = []
    for b in spec["slot1_branches"]:
        bkey = f"probe:{visitor.char_id}:{b['id']}"
        if bkey not in flags and bkey not in vbranches:
            remaining.append(b)
    return remaining


def build_contextual_topics(
    state: GameState,
    visitor: Character | None,
    *,
    visit_state: dict | None,
    has_rewarded_fn: Callable[[Character, str], bool],
    ensure_flags_fn: Callable[[Character], list[str]],
) -> list[DialogueTopic]:
    """Возвращает ровно 3 актуальные живые темы для верхних кнопок допроса у окошка."""
    if not visitor:
        return [
            DialogueTopic(
                "empty_1", "1. Вызовите жителя по Телефону", "Ожидание", "Нет посетителя", cost=0
            ),
            DialogueTopic("empty_2", "2. Осмотрите стол [S]", "Ожидание", "Нет посетителя", cost=0),
            DialogueTopic(
                "empty_3", "3. Личное дело в Журнале", "Ожидание", "Нет посетителя", cost=0
            ),
        ]

    vstate = visit_state or {"topics": set(), "branches": set()}
    topics: list[DialogueTopic] = []
    base_spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
    asked = set(getattr(visitor, "asked_topics", []))
    vtopics: set[str] = vstate["topics"]
    update_nerve_state(visitor)

    # Слот 1: Знакомство -> Предметный опрос по делу -> Живой контекстный разбор обстановки/состояния
    if visitor.unlocked_bg_stage < 1:
        topics.append(
            DialogueTopic(
                topic_id=f"intro:{visitor.char_id}",
                button_label="Кто вы и как оказались здесь?",
                full_title="Личное знакомство и положение в «Заре-12»",
                prompt_text=f"{visitor.name}, расскажите прямо: как давно вы в посёлке и чем занимались до октября?",
                cost=0,
                is_new=True,
            )
        )
    elif get_probe_branches_left(visitor, vstate, ensure_flags_fn):
        t1_id = f"probe:{visitor.char_id}"
        t1_new = t1_id not in asked and t1_id not in vtopics
        topics.append(
            DialogueTopic(
                topic_id=t1_id,
                button_label=base_spec["slot1_label"],
                full_title=base_spec["slot1_title"],
                prompt_text=base_spec["slot1_prompt"],
                cost=0,
                is_new=t1_new,
            )
        )
    else:
        f_id = f"followup:{visitor.char_id}:d{state.day}"
        trouble_peer = find_close_in_trouble(state, visitor)
        if trouble_peer:
            lbl = f"О судьбе: {trouble_peer.name.split()[0]}"
        elif visitor.nerve_state in ("shaken", "cracked"):
            lbl = "Поговорить о нервах и срыве"
        elif state.act >= 2:
            lbl = "Обсудить кризис в посёлке"
        else:
            lbl = "Уточнить детали по делу"
        topics.append(
            DialogueTopic(
                topic_id=f_id,
                button_label=lbl,
                full_title="Живой разговор по текущей обстановке",
                prompt_text="Посмотрим на вещи трезво, с учётом того, что уже творится в «Заре-12».",
                cost=0,
                is_new=(not has_rewarded_fn(visitor, f"dlg_reward:{f_id}")),
            )
        )
    # Слот 2: Запугивание -> Специалист -> Зацепка -> Громов -> Очная ставка (по уликам) -> Слухи
    spec_traits = [
        k for k, info in CULT_TRAIT_CATALOG.items() if info["specialist"] == visitor.char_id
    ]
    unfound_spec = (
        any(
            (c.cult_trait == spec_traits[0] or c.false_lead_trait == spec_traits[0])
            and f"spec:{spec_traits[0]}:{c.char_id}" not in state.specialist_hints_found
            for c in state.characters.values()
            if c.alive and not c.exiled and c.char_id != visitor.char_id
        )
        if spec_traits
        else False
    )

    unverified_leads = [
        ld
        for ld in state.leads.values()
        if ld.discovered
        and not ld.verified
        and (visitor.can_verify_clues or ld.owner_id == visitor.char_id)
    ]

    if visitor.intimidated_by_cult:
        topics.append(
            DialogueTopic(
                topic_id=f"reassure:{visitor.char_id}",
                button_label="Гарантировать защиту от угроз",
                full_title="Разговор о ночной угрозе и подброшенной щепке",
                prompt_text="Я вижу, тебя напугали ночью. Расскажи без протокола, кто давит — я прикрою.",
                cost=0,
                is_new=True,
            )
        )
    elif spec_traits and unfound_spec and visitor.player_relation >= 15:
        topics.append(
            DialogueTopic(
                topic_id=f"specialist:{visitor.char_id}",
                button_label="Попросить о профессиональной примете",
                full_title="Оценка улик и примет по профилю специалиста",
                prompt_text=f"Как {visitor.profession.lower()}, вы замечаете то, мимо чего проходят другие. Что бросилось в глаза?",
                cost=0,
                is_new=True,
            )
        )
    elif unverified_leads:
        ld = unverified_leads[0]
        topics.append(
            DialogueTopic(
                topic_id=f"lead_check:{ld.lead_id}",
                button_label=f"Разобрать зацепку: {ld.title[:16]}..",
                full_title=f"Детальный разбор: {ld.title}",
                prompt_text=f"Посмотрите на это: «{ld.title}». Что вы можете сказать по деталям?",
                cost=0,
                is_new=True,
            )
        )
    elif state.gromov_chapter >= 4 and f"gromov_yeast:{visitor.char_id}" not in asked:
        topics.append(
            DialogueTopic(
                topic_id=f"gromov_yeast:{visitor.char_id}",
                button_label="О «живой закваске» Громова",
                full_title="Вопрос по гл. 4 архива Громова: сладкая опара и закваска",
                prompt_text="Громов в записках писал про «живую закваску» и сладкий привкус дыма. Что вы знаете об этом?",
                cost=0,
                is_new=True,
            )
        )
    elif state.gromov_chapter >= 6 and f"gromov_oven:{visitor.char_id}" not in asked:
        topics.append(
            DialogueTopic(
                topic_id=f"gromov_oven:{visitor.char_id}",
                button_label="О старой печи 1934 года",
                full_title="Вопрос по гл. 6 архива Громова: сгоревшая мельница и подклет",
                prompt_text="В деле всплыла сгоревшая мельница и замурованная печь 1934 года. Кто туда ходит ночами?",
                cost=0,
                is_new=True,
            )
        )
    elif _can_confront_cult(state, visitor) and f"cult_dossier:{visitor.char_id}" not in (
        getattr(visitor, "memory_flags", []) or []
    ):
        topics.append(
            DialogueTopic(
                topic_id=f"cult_dossier:{visitor.char_id}",
                button_label="Прижать фактами (очная ставка)",
                full_title="Прямой разговор по собранным уликам",
                prompt_text="Улик против вас достаточно, запираться поздно. Говорите начистоту — что происходит у старой мельницы?",
                cost=0,
                is_new=True,
            )
        )
    else:
        t2_id = f"mood:{visitor.char_id}:d{state.day}"
        t2_new = not has_rewarded_fn(visitor, f"dlg_reward:{t2_id}") and t2_id not in vtopics
        topics.append(
            DialogueTopic(
                topic_id=t2_id,
                button_label="Обстановка и слухи в посёлке",
                full_title="Обсудить слухи в «Заре-12» и расклад в Совете",
                prompt_text="Что сейчас говорят в очередях и на ферме, пока дорога на район размыта?",
                cost=0,
                is_new=t2_new,
            )
        )

    # Слот 3: Личная арка персонажа (по доверию, с дилеммой на 3-м этапе!)
    arc = PERSONAL_ARCS.get(visitor.char_id)
    stage = int(getattr(visitor, "arc_stage", 0))
    outcome = getattr(visitor, "arc_outcome", "")
    if arc and not outcome:
        min_rel = 15 if stage == 1 else (28 if stage == 2 else -100)
        if stage == 0:
            lbl = "Разговор о Громове и жизни"
            title = f"{arc['title']} (Этап 1/3)"
            is_new = True
        elif stage == 1:
            lbl = (
                "Доверительный разговор"
                if visitor.player_relation >= 15
                else "Тайна [нужно доверие 15+]"
            )
            title = f"{arc['title']} (Этап 2/3)"
            is_new = visitor.player_relation >= 15
        elif stage == 2:
            lbl = (
                "Решить личную дилемму [АРКА]"
                if visitor.player_relation >= 28
                else "Дилемма [нужно доверие 28+]"
            )
            title = f"{arc['title']} — Выбор следователя"
            is_new = visitor.player_relation >= 28
        else:
            lbl = "Поговорить по душам"
            title = "Откровенный разговор"
            is_new = False
        topics.append(
            DialogueTopic(
                topic_id=f"arc:{visitor.char_id}:{stage}",
                button_label=lbl,
                full_title=title,
                prompt_text=ARC_STAGE_PROMPTS.get(stage, ARC_STAGE_PROMPTS[0])["prompt"],
                cost=1,
                min_relation=min_rel,
                is_new=is_new,
            )
        )
    else:
        topics.append(
            DialogueTopic(
                topic_id=f"soul:{visitor.char_id}",
                button_label="По душам (доп. свидетельство)",
                full_title="Поговорить начистоту и выведать наблюдение",
                prompt_text="Между нами — может, вспомнилось что-то ещё за эти ночи?",
                cost=1,
                is_new=False,
            )
        )

    return topics
