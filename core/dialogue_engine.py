"""Движок ветвящихся диалогов, контекстных вопросов, шкалы нервов и личных арок."""

import random
from typing import Dict, List, Optional, Tuple

from core.models.entities import (
    Character,
    DialogueChoice,
    DialogueTopic,
    DialogueTurn,
    GameState,
    StatementFact,
)
from core.night.story_director import discover_lead, seed_story_leads
from core.rules import (
    clamp,
    get_dominant_faction,
    is_faction_hostile,
    shift_composure,
    update_nerve_state,
    will_cover_for,
)
from data.dialogues import (
    ARC_STAGE_PROMPTS,
    BASE_TOPICS_BY_CHAR,
    CULT_TRAIT_CATALOG,
    NERVE_MODIFIER_LINES,
    PERSONAL_ARCS,
    PERSONAL_STORIES,
    STORY_LEADS,
    format_line,
    get_contextual_quip,
)


def _nerve_flavor(char: Character) -> str:
    nerve = update_nerve_state(char)
    if nerve == "calm":
        return ""
    pool = NERVE_MODIFIER_LINES.get(nerve, [])
    if not pool:
        return ""
    return f"({random.choice(pool)})"


def _extract_sighting_fact(state: GameState, speaker: Character, tag: str) -> Optional[str]:
    for s in reversed(speaker.known_sightings):
        target = state.characters.get(s.target_id)
        if not target or target.char_id == speaker.char_id:
            continue
        if will_cover_for(speaker, target, state.proven_cult_ids):
            continue
        fid = f"dlg_{speaker.char_id}_{target.char_id}_d{s.day}_h{s.half}"
        if any(f.fact_id == fid for f in state.facts):
            continue
        state.facts.append(
            StatementFact(
                fact_id=fid,
                speaker_id=speaker.char_id,
                subject_id=target.char_id,
                day=s.day,
                half=s.half,
                ray=s.ray,
                location_type="sighting",
                summary=f"[{tag}: {speaker.name}] В {s.half}-ю пол. ночи {target.name} {s.location_label}",
            )
        )
        return f"В {s.half}-ю пол. ночи {target.name} {s.location_label}."
    return None


class DialogueEngine:
    """Генерирует контекстные темы (слоты 1..3), ветки выбора и разрешает личные арки."""

    def __init__(self, state: GameState):
        self.state = state
        seed_story_leads(state)
        # Активная ветка диалога привязана к char_id -> dict с контекстом продолжений
        self._active_branches: Dict[str, dict] = {}

    def get_contextual_topics(self, visitor: Optional[Character]) -> List[DialogueTopic]:
        """Возвращает ровно 3 актуальные темы для верхних кнопок допроса у окошка."""
        if not visitor:
            return [
                DialogueTopic("empty_1", "1. Вызовите жителя по Телефону", "Ожидание", "Нет посетителя", cost=0),
                DialogueTopic("empty_2", "2. Осмотрите стол [S]", "Ожидание", "Нет посетителя", cost=0),
                DialogueTopic("empty_3", "3. Личное дело в Журнале", "Ожидание", "Нет посетителя", cost=0),
            ]

        topics: List[DialogueTopic] = []
        base_spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
        asked = set(getattr(visitor, "asked_topics", []))

        # Слот 1: предметный вопрос по профессии/месту жителя (или о личности, если ещё не спрашивали)
        t1_id = f"probe:{visitor.char_id}"
        t1_new = t1_id not in asked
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
        else:
            topics.append(
                DialogueTopic(
                    topic_id=t1_id,
                    button_label=base_spec["slot1_label"],
                    full_title=base_spec["slot1_title"],
                    prompt_text=base_spec["slot1_prompt"],
                    cost=0 if t1_new else 0,
                    is_new=t1_new,
                )
            )

        # Слот 2: специальный контекст (запугивание / наблюдение специалиста / непроверенная зацепка / обстановка)
        spec_traits = [k for k, info in CULT_TRAIT_CATALOG.items() if info["specialist"] == visitor.char_id]
        unfound_spec = any(
            (c.cult_trait == spec_traits[0] or c.false_lead_trait == spec_traits[0])
            and f"spec:{spec_traits[0]}:{c.char_id}" not in self.state.specialist_hints_found
            for c in self.state.characters.values()
            if c.alive and not c.exiled and c.char_id != visitor.char_id
        ) if spec_traits else False

        unverified_leads = [
            ld for ld in self.state.leads.values()
            if ld.discovered and not ld.verified and (visitor.can_verify_clues or ld.owner_id == visitor.char_id)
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
        else:
            t2_id = f"mood:{visitor.char_id}:d{self.state.day}"
            topics.append(
                DialogueTopic(
                    topic_id=t2_id,
                    button_label="Обстановка и слухи в посёлке",
                    full_title="Обсудить слухи в «Заре-12» и расклад в Совете",
                    prompt_text="Что сейчас говорят в очередях и на ферме, пока дорога на район размыта?",
                    cost=0,
                    is_new=(t2_id not in asked),
                )
            )

        # Слот 3: Личная арка персонажа (по доверию, с дилеммой на 3 этапе!)
        arc = PERSONAL_ARCS.get(visitor.char_id)
        stage = int(getattr(visitor, "arc_stage", 0))
        outcome = getattr(visitor, "arc_outcome", "")
        if arc and not outcome:
            if stage == 0:
                lbl = "Разговор о Громове и жизни"
                title = f"{arc['title']} (Этап 1/3)"
                is_new = True
            elif stage == 1:
                lbl = "Доверительный разговор (тайна)"
                title = f"{arc['title']} (Этап 2/3)"
                is_new = (visitor.player_relation >= 15)
            elif stage == 2:
                lbl = "Решить личную дилемму [АРКА]"
                title = f"{arc['title']} — Выбор следователя"
                is_new = (visitor.player_relation >= 30)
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
                    min_relation=15 if stage == 1 else (30 if stage == 2 else -100),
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

    def start_topic(self, visitor: Character, topic_id: str) -> DialogueTurn:
        """Запускает выбранный топик и возвращает DialogueTurn с возможными вариантами ответа игрока."""
        if not hasattr(visitor, "asked_topics") or visitor.asked_topics is None:
            visitor.asked_topics = []
        if topic_id not in visitor.asked_topics:
            visitor.asked_topics.append(topic_id)

        update_nerve_state(visitor)
        self._active_branches.pop(visitor.char_id, None)

        # 1. Знакомство ("Кто вы...")
        if topic_id.startswith("intro:"):
            if visitor.unlocked_bg_stage < 1:
                visitor.unlocked_bg_stage = 1
                if visitor.bio not in visitor.background_notes:
                    visitor.background_notes.append(visitor.bio)
                if visitor.player_relation >= -15:
                    visitor.player_relation = clamp(visitor.player_relation + 6)
            choices = [
                DialogueChoice(
                    choice_id="intro_warm",
                    label="Поблагодарить: «Держитесь, вместе разберёмся»",
                    tone="empathy",
                    cost=0,
                ),
                DialogueChoice(
                    choice_id="intro_strict",
                    label="Сухо: «Относитесь к проверкам серьёзно»",
                    tone="press",
                    cost=0,
                ),
            ]
            self._active_branches[visitor.char_id] = {"kind": "intro"}
            return DialogueTurn(speaker_name=visitor.name, text=visitor.bio, emotion="neutral", choices=choices)

        # 2. Предметный вопрос с ветвлением
        if topic_id.startswith("probe:"):
            spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
            branch_map = {b["id"]: b for b in spec["slot1_branches"]}
            self._active_branches[visitor.char_id] = {"kind": "probe", "branches": branch_map}
            choices = [
                DialogueChoice(
                    choice_id=b["id"],
                    label=b["label"],
                    tone="empathy" if b["id"] == "empathy" else ("press" if b["id"] == "press" else "probe"),
                    cost=b.get("cost", 0),
                )
                for b in spec["slot1_branches"]
            ]
            nerve_note = _nerve_flavor(visitor)
            txt = spec["slot1_reply"] + (f"\n{nerve_note}" if nerve_note else "")
            return DialogueTurn(
                speaker_name=visitor.name,
                text=txt,
                emotion="afraid" if visitor.nerve_state in ("shaken", "cracked") else "neutral",
                choices=choices,
            )

        # 3. Снятие запугивания культа
        if topic_id.startswith("reassure:"):
            if visitor.player_relation >= 10:
                visitor.intimidated_by_cult = False
                visitor.player_relation = clamp(visitor.player_relation + 8)
                shift_composure(visitor, +12)
                insight = _extract_sighting_fact(self.state, visitor, tag="Запуганный свидетель")
                if insight:
                    txt = f"Ладно, начальник, верю — не бросишь нас... Раз поклялся защитить: {insight}"
                else:
                    txt = "Спасибо за твёрдое слово, товарищ следователь. Выдохнул(а) — не стану я перед ними прогибаться!"
                return DialogueTurn(speaker_name=visitor.name, text=txt, emotion="happy")
            return DialogueTurn(
                speaker_name=visitor.name,
                text="Нет, начальник... Пока не уверен(а), что ты реально прикроешь от тех, кто с печью связан, лишнего слова не скажу.",
                emotion="afraid",
            )

        # 4. Наблюдение специалиста
        if topic_id.startswith("specialist:"):
            spec_traits = [k for k, info in CULT_TRAIT_CATALOG.items() if info["specialist"] == visitor.char_id]
            if spec_traits and visitor.player_relation >= 15:
                t_code = spec_traits[0]
                info = CULT_TRAIT_CATALOG[t_code]
                ray_map = {1: "в западной стороне", 2: "в северной стороне", 3: "на восточной окраине"}
                cult_bearer = next(
                    (
                        c for c in self.state.characters.values()
                        if c.alive and not c.exiled and c.cult_trait == t_code and c.char_id != visitor.char_id
                        and f"spec:{t_code}:{c.char_id}" not in self.state.specialist_hints_found
                    ),
                    None,
                )
                decoy_bearer = next(
                    (
                        c for c in self.state.characters.values()
                        if c.alive and not c.exiled and c.false_lead_trait == t_code and c.char_id != visitor.char_id
                        and f"spec:{t_code}:{c.char_id}" not in self.state.specialist_hints_found
                    ),
                    None,
                )
                chosen = cult_bearer or decoy_bearer
                if chosen:
                    is_real = (chosen is cult_bearer)
                    tpl = info["cult_hint"] if is_real else info["decoy_hint"]
                    text = format_line(tpl, target=chosen.name, ray_loc=ray_map.get(chosen.house_ray, "рядом"))
                    self.state.specialist_hints_found.append(f"spec:{t_code}:{chosen.char_id}")
                    note = f"[Наблюдение — {visitor.name}] {text}"
                    if note not in self.state.gromov_notes:
                        self.state.gromov_notes.append(note)
                    fact_id = f"spec_{visitor.char_id}_{chosen.char_id}_d{self.state.day}"
                    if not any(f.fact_id == fact_id for f in self.state.facts):
                        self.state.facts.append(
                            StatementFact(
                                fact_id=fact_id,
                                speaker_id=visitor.char_id,
                                subject_id=chosen.char_id,
                                day=max(0, self.state.day - 1),
                                half=2,
                                ray=chosen.house_ray,
                                location_type="specialist",
                                summary=f"[{visitor.profession}: {visitor.name}] {info['label']} — касается {chosen.name}",
                            )
                        )
                    return DialogueTurn(
                        speaker_name=visitor.name,
                        text=text,
                        emotion="happy" if is_real else "neutral",
                    )

        # 5. Разбор предметной зацепки (Lead)
        if topic_id.startswith("lead_check:"):
            lead_id = topic_id.split(":", 1)[1]
            return self.present_lead(visitor, lead_id)

        # 6. Личная арка персонажа (3 этапа + выбор на 3-м)
        if topic_id.startswith("arc:"):
            return self._handle_arc_topic(visitor)

        # 7. Слухи и обстановка
        if topic_id.startswith("mood:"):
            if visitor.last_quip_day != self.state.day:
                visitor.last_quip_day = self.state.day
                if visitor.player_relation >= -20:
                    visitor.player_relation = clamp(visitor.player_relation + 4)
            dom_f = get_dominant_faction(self.state)
            dom_hostile = bool(dom_f and is_faction_hostile(self.state, dom_f))
            q_text, q_emo = get_contextual_quip(
                visitor.char_id, visitor.player_relation, visitor.layer1_faction,
                dom_f, dom_hostile, self.state.day, len(visitor.background_notes),
            )
            return DialogueTurn(speaker_name=visitor.name, text=q_text, emotion=q_emo)

        # 8. Повторный разговор по душам (после завершения арки)
        insight = _extract_sighting_fact(self.state, visitor, tag="По дружбе")
        if insight:
            return DialogueTurn(
                speaker_name=visitor.name,
                text=f"Раз уж у нас с тобой всё по-честному: {insight}",
                emotion="happy",
            )
        return DialogueTurn(
            speaker_name=visitor.name,
            text="Спасибо, что не давишь по-пустому, начальник. Держи наган ближе — ночи сейчас глухие.",
            emotion="happy" if visitor.player_relation >= 20 else "neutral",
        )

    def _handle_arc_topic(self, v: Character) -> DialogueTurn:
        close_ids = set(v.friend_ids) | ({v.love_id} if v.love_id else set())
        harmed_close = any(
            self.state.characters[cid].name in self.state.unjustified_victims
            for cid in close_ids
            if cid in self.state.characters
        )
        if harmed_close or (v.intimidated_day > 0 and v.intimidated_day >= self.state.day - 1):
            return DialogueTurn(
                speaker_name=v.name,
                text="После вашего нажима и расправ у меня душа к таким беседам не лежит. Спрашивайте по протоколу.",
                emotion="angry",
            )

        arc = PERSONAL_ARCS.get(v.char_id)
        story = PERSONAL_STORIES.get(v.char_id)
        if not arc or not story:
            return DialogueTurn(speaker_name=v.name, text="Не о чем нам сейчас по душам говорить.", emotion="neutral")

        stage = int(getattr(v, "arc_stage", 0))
        if stage == 0:
            v.arc_stage = 1
            v.unlocked_bg_stage = max(v.unlocked_bg_stage, 2)
            v.player_relation = clamp(v.player_relation + 8)
            shift_composure(v, +6)
            txt = arc["stages"][1]
            tip = story.get("gromov_tip", "")
            if txt not in v.background_notes:
                v.background_notes.append(txt)
            if tip:
                note = f"[{v.name}] {tip}"
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
                txt = f"{txt}\n\n{tip}"
            return DialogueTurn(speaker_name=v.name, text=txt, emotion="happy")

        if stage == 1:
            if v.player_relation < 15:
                return DialogueTurn(
                    speaker_name=v.name,
                    text="Рано мы с тобой душу выворачиваем, товарищ уполномоченный. Покажи делом, что справедлив — тогда расскажу больше.",
                    emotion="neutral",
                )
            v.arc_stage = 2
            v.player_relation = clamp(v.player_relation + 7)
            txt = arc["stages"][2]
            if txt not in v.background_notes:
                v.background_notes.append(txt)
            lead = discover_lead(self.state, arc["lead_id"])
            if lead:
                txt = f"{txt}\n\n[Открыта зацепка: {lead.title}]"
            return DialogueTurn(speaker_name=v.name, text=txt, emotion="happy")

        # stage >= 2 -> Развязка личной арки с моральным/служебным выбором!
        if v.player_relation < 28:
            return DialogueTurn(
                speaker_name=v.name,
                text="Я ещё не уверен(а), можно ли доверить тебе свою тайну целиком. Нам нужно сперва больше доверия (от 28).",
                emotion="neutral",
            )

        dilemma = arc["dilemma"]
        txt = arc["stages"][3]
        if txt not in v.background_notes:
            v.background_notes.append(txt)
        v.shared_sin = True
        self.state.revealed_sins.add(v.char_id)
        discover_lead(self.state, arc["lead_id"])

        self._active_branches[v.char_id] = {"kind": "arc_dilemma", "arc": arc}
        choices = [
            DialogueChoice(
                choice_id="arc_help",
                label=dilemma["help_label"],
                tone="deal",
                cost=0,
            ),
            DialogueChoice(
                choice_id="arc_expose",
                label=dilemma["expose_label"],
                tone="press",
                cost=0,
            ),
        ]
        return DialogueTurn(speaker_name=v.name, text=txt, emotion="afraid", choices=choices)

    def choose_branch(self, visitor: Character, choice_id: str) -> DialogueTurn:
        """Выполняет выбранную ветку диалога и обновляет состояние персонажа/дела."""
        ctx = self._active_branches.pop(visitor.char_id, None)
        if not ctx:
            return DialogueTurn(speaker_name=visitor.name, text="Разговор по этому вопросу уже закончен.", emotion="neutral")

        kind = ctx.get("kind")
        if kind == "intro":
            if choice_id == "intro_warm":
                visitor.player_relation = clamp(visitor.player_relation + 6)
                shift_composure(visitor, +6)
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Хорошо, что прислали живого человека, а не очередного формалиста. Задавайте вопросы.",
                    emotion="happy",
                )
            shift_composure(visitor, -8)
            visitor.player_relation = clamp(visitor.player_relation - 3)
            return DialogueTurn(
                speaker_name=visitor.name,
                text="Ясно. Будем строго по форме, товарищ уполномоченный.",
                emotion="neutral",
            )

        if kind == "probe":
            branch = ctx.get("branches", {}).get(choice_id)
            if not branch:
                return DialogueTurn(speaker_name=visitor.name, text="...", emotion="neutral")
            visitor.player_relation = clamp(visitor.player_relation + branch.get("rel_delta", 0))
            nerve = shift_composure(visitor, branch.get("comp_delta", 0))
            text = branch["reply"]
            if nerve in ("shaken", "cracked") and branch.get("nerve_slip"):
                text = f"{text}\n\n(Собеседник сбивается: {branch['nerve_slip']})"
            if text not in visitor.background_notes:
                visitor.background_notes.append(text)
            insight = _extract_sighting_fact(self.state, visitor, tag="Детальный опрос")
            if insight and (branch.get("rel_delta", 0) > 0 or nerve in ("shaken", "cracked")):
                text = f"{text}\n\n[В блокнот] {insight}"
            return DialogueTurn(speaker_name=visitor.name, text=text, emotion=branch.get("mood", "neutral"))

        if kind == "arc_dilemma":
            arc = ctx["arc"]
            dilemma = arc["dilemma"]
            v = visitor
            v.arc_stage = 3
            v.unlocked_bg_stage = 3
            lead_id = arc.get("lead_id")
            if choice_id == "arc_help":
                v.arc_outcome = "helped"
                v.player_relation = clamp(v.player_relation + 20)
                shift_composure(v, +15)
                if not v.has_key:
                    v.has_key = True
                if lead_id and lead_id in self.state.leads:
                    self.state.leads[lead_id].verified = True
                sin_entry = f"[Арка завершена — ПОМОЩЬ] {v.name}: {v.secret}"
                if sin_entry not in v.background_notes:
                    v.background_notes.append(sin_entry)
                return DialogueTurn(speaker_name=v.name, text=dilemma["help_reply"], emotion="happy")
            else:
                v.arc_outcome = "exposed"
                v.player_relation = clamp(v.player_relation - 24)
                shift_composure(v, -18)
                self.state.village_anger = min(100, self.state.village_anger + 4)
                if lead_id and lead_id in self.state.leads:
                    self.state.leads[lead_id].verified = True
                sin_entry = f"[Арка завершена — ПРОТОКОЛ] {v.name}: {v.secret}"
                if sin_entry not in v.background_notes:
                    v.background_notes.append(sin_entry)
                return DialogueTurn(speaker_name=v.name, text=dilemma["expose_reply"], emotion="angry")

        return DialogueTurn(speaker_name=visitor.name, text="...", emotion="neutral")

    def present_lead(self, visitor: Character, lead_id: str) -> DialogueTurn:
        """Предъявление предметной зацепки посетителю для уточнения деталей и проверки алиби/культа."""
        lead = self.state.leads.get(lead_id)
        if not lead or not lead.discovered:
            return DialogueTurn(speaker_name=visitor.name, text="(Такой зацепки в деле пока нет.)", emotion="neutral")

        if visitor.can_verify_clues or lead.owner_id == visitor.char_id:
            lead.verified = True
            if lead.lead_id == "lead_film_paramedic" and self.state.known_cult_site_ray == 0:
                cult_rays = [
                    c.house_ray for c in self.state.characters.values()
                    if c.alive and c.layer2_faction == "cult"
                ]
                ray = (self.state.cult_site_index % 3) + 1
                self.state.sector_sightings[ray] = self.state.sector_sightings.get(ray, 0) + 1
                note = f"[Разбор плёнки «Свема-64»] На снимке виден проём с датой 1934 и направление тропы (сектор ~луч {ray})."
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
                if self.state.sector_sightings[ray] >= 2:
                    self.state.known_cult_site_ray = ray
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=(
                        "Погляди на край негатива: дата «1934» на кирпичном своде и тропа уходит к низине! "
                        "Теперь ясно, куда именно ушёл Громов перед исчезновением."
                    ),
                    emotion="happy",
                )
            if lead.lead_id == "lead_notebooks_1934":
                note = "[Тетради 1934] Под сгоревшей мельницей есть дымоходный лаз в обход засова погреба."
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="По старому плану дымоход идёт вдоль оврага — через него можно зайти в погреб незаметно!",
                    emotion="happy",
                )
            return DialogueTurn(
                speaker_name=visitor.name,
                text=f"Подтверждаю по деталям «{lead.title}»: {lead.description}",
                emotion="happy",
            )

        # Если предъявить зацепку культисту — падает самообладание!
        if visitor.layer2_faction == "cult":
            nerve = shift_composure(visitor, -16)
            visitor.player_relation = clamp(visitor.player_relation - 8)
            extra = " (Заметно побледнел и сжал пальцы на краю окна.)" if nerve in ("shaken", "cracked") else ""
            return DialogueTurn(
                speaker_name=visitor.name,
                text=f"Откуда у вас эта бумага?.. Я к этому отношения не имею и ничего о том вечере не знаю!{extra}",
                emotion="afraid" if nerve in ("shaken", "cracked") else "angry",
            )

        return DialogueTurn(
            speaker_name=visitor.name,
            text=f"Слышал краем уха про «{lead.title}», но подробности лучше уточнить у того, кто с этим связан.",
            emotion="neutral",
        )
