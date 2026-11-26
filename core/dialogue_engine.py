"""Движок ветвящихся диалогов, контекстных вопросов, шкалы нервов и личных арок."""

import random
from typing import Dict, List, Optional, Set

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
    can_overcome_intimidation,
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
    """Генерирует живые контекстные темы (слоты 1..3), ветки выбора, память диалога и личные арки."""

    def __init__(self, state: GameState):
        self.state = state
        seed_story_leads(state)
        self._active_branches: Dict[str, dict] = {}
        # Память в рамках текущего визита у окошка: char_id -> состояние беседы
        self._visit_state: Dict[str, dict] = {}

    def _get_visit(self, visitor: Character) -> dict:
        vstate = self._visit_state.get(visitor.char_id)
        if vstate is None:
            vstate = {
                "topics": set(),
                "branches": set(),
                "rewarded": set(),
                "turns": 0,
                "tone": "neutral",
            }
            self._visit_state[visitor.char_id] = vstate
        return vstate

    def start_conversation(self, visitor: Character) -> None:
        """Сбрасывает краткосрочную память беседы при вызове нового посетителя к окошку."""
        self._active_branches.pop(visitor.char_id, None)
        self._visit_state[visitor.char_id] = {
            "topics": set(),
            "branches": set(),
            "rewarded": set(),
            "turns": 0,
            "tone": "neutral",
        }

    def _ensure_memory_flags(self, visitor: Character) -> List[str]:
        if not hasattr(visitor, "memory_flags") or visitor.memory_flags is None:
            visitor.memory_flags = []
        return visitor.memory_flags

    def _has_rewarded(self, visitor: Character, reward_key: str) -> bool:
        vstate = self._get_visit(visitor)
        flags = self._ensure_memory_flags(visitor)
        return (reward_key in vstate["rewarded"]) or (reward_key in flags)

    def _claim_reward(self, visitor: Character, reward_key: str, persist: bool = True) -> bool:
        """Возвращает True только при первом получении бонуса за реплику; защищает от абуза."""
        if self._has_rewarded(visitor, reward_key):
            return False
        vstate = self._get_visit(visitor)
        vstate["rewarded"].add(reward_key)
        if persist:
            flags = self._ensure_memory_flags(visitor)
            if reward_key not in flags:
                flags.append(reward_key)
        return True

    def _probe_branches_left(self, visitor: Character) -> List[dict]:
        spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
        flags = set(self._ensure_memory_flags(visitor))
        vbranches: Set[str] = self._get_visit(visitor)["branches"]
        remaining = []
        for b in spec["slot1_branches"]:
            bkey = f"probe:{visitor.char_id}:{b['id']}"
            if bkey not in flags and bkey not in vbranches:
                remaining.append(b)
        return remaining

    def _close_in_trouble(self, visitor: Character) -> Optional[Character]:
        close_ids = list(visitor.friend_ids) + ([visitor.love_id] if visitor.love_id else [])
        for cid in close_ids:
            peer = self.state.characters.get(cid)
            if peer and (not peer.alive or peer.exiled or peer.in_kpz):
                return peer
        return None

    def get_contextual_topics(self, visitor: Optional[Character]) -> List[DialogueTopic]:
        """Возвращает ровно 3 актуальные живые темы для верхних кнопок допроса у окошка."""
        if not visitor:
            return [
                DialogueTopic("empty_1", "1. Вызовите жителя по Телефону", "Ожидание", "Нет посетителя", cost=0),
                DialogueTopic("empty_2", "2. Осмотрите стол [S]", "Ожидание", "Нет посетителя", cost=0),
                DialogueTopic("empty_3", "3. Личное дело в Журнале", "Ожидание", "Нет посетителя", cost=0),
            ]

        topics: List[DialogueTopic] = []
        base_spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
        asked = set(getattr(visitor, "asked_topics", []))
        vtopics: Set[str] = self._get_visit(visitor)["topics"]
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
        elif self._probe_branches_left(visitor):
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
            f_id = f"followup:{visitor.char_id}:d{self.state.day}"
            trouble_peer = self._close_in_trouble(visitor)
            if trouble_peer:
                lbl = f"О судьбе: {trouble_peer.name.split()[0]}"
            elif visitor.nerve_state in ("shaken", "cracked"):
                lbl = "Поговорить о нервах и срыве"
            elif self.state.act >= 2:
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
                    is_new=(not self._has_rewarded(visitor, f"dlg_reward:{f_id}")),
                )
            )

        # Слот 2: Запугивание -> Специалист -> Зацепка -> Пульс деревни / слухи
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
        elif self.state.gromov_chapter >= 4 and f"gromov_yeast:{visitor.char_id}" not in asked:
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
        elif self.state.gromov_chapter >= 6 and f"gromov_oven:{visitor.char_id}" not in asked:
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
        else:
            t2_id = f"mood:{visitor.char_id}:d{self.state.day}"
            t2_new = not self._has_rewarded(visitor, f"dlg_reward:{t2_id}") and t2_id not in vtopics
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
                lbl = "Доверительный разговор" if visitor.player_relation >= 15 else "Тайна [нужно доверие 15+]"
                title = f"{arc['title']} (Этап 2/3)"
                is_new = (visitor.player_relation >= 15)
            elif stage == 2:
                lbl = "Решить личную дилемму [АРКА]" if visitor.player_relation >= 28 else "Дилемма [нужно доверие 28+]"
                title = f"{arc['title']} — Выбор следователя"
                is_new = (visitor.player_relation >= 28)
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

    def start_topic(self, visitor: Character, topic_id: str) -> DialogueTurn:
        """Запускает выбранный топик и возвращает DialogueTurn с живыми вариантами ответа."""
        if not hasattr(visitor, "asked_topics") or visitor.asked_topics is None:
            visitor.asked_topics = []
        if topic_id not in visitor.asked_topics:
            visitor.asked_topics.append(topic_id)

        vstate = self._get_visit(visitor)
        first_time_this_visit = topic_id not in vstate["topics"]
        vstate["topics"].add(topic_id)
        vstate["turns"] += 1

        update_nerve_state(visitor)
        self._active_branches.pop(visitor.char_id, None)

        # 1. Знакомство ("Кто вы...")
        if topic_id.startswith("intro:"):
            first_bio = visitor.unlocked_bg_stage < 1
            if first_bio:
                visitor.unlocked_bg_stage = 1
                if visitor.bio not in visitor.background_notes:
                    visitor.background_notes.append(visitor.bio)
                if visitor.player_relation >= -15 and self._claim_reward(visitor, "dlg_reward:intro_bio"):
                    visitor.player_relation = clamp(visitor.player_relation + 6)
                intro_text = visitor.bio
            else:
                intro_text = "Мы уже знакомы, товарищ уполномоченный — всю свою анкету я вам уже выложил(а)."

            if not self._has_rewarded(visitor, "dlg_reward:intro_tone"):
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
            else:
                choices = []
            return DialogueTurn(
                speaker_name=visitor.name, text=intro_text, emotion="neutral", choices=choices,
                speaker_id=visitor.char_id, topic_id=topic_id,
            )

        # 2. Предметный вопрос с ветвлением (и защитой от повторного фарма!)
        if topic_id.startswith("probe:"):
            spec = BASE_TOPICS_BY_CHAR.get(visitor.char_id, BASE_TOPICS_BY_CHAR["chairman"])
            rem_branches = self._probe_branches_left(visitor)
            if not rem_branches:
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Мы с вами этот вопрос уже вдоль и поперёк разобрали, начальник. Больше по нему добавить нечего.",
                    emotion="neutral" if visitor.player_relation >= 0 else "angry",
                    speaker_id=visitor.char_id,
                    topic_id=topic_id,
                    completed=True,
                )

            branch_map = {b["id"]: b for b in rem_branches}
            self._active_branches[visitor.char_id] = {"kind": "probe", "branches": branch_map}
            choices = [
                DialogueChoice(
                    choice_id=b["id"],
                    label=b["label"],
                    tone="empathy" if b["id"] == "empathy" else ("press" if b["id"] == "press" else "probe"),
                    cost=b.get("cost", 0),
                )
                for b in rem_branches
            ]
            nerve_note = _nerve_flavor(visitor)
            if not first_time_this_visit and len(rem_branches) < len(spec["slot1_branches"]):
                lead_in = "Я же отвечал(а) уже... Ладно, если смотреть с другой стороны — спрашивай точнее."
            else:
                lead_in = spec["slot1_reply"]
            txt = lead_in + (f"\n{nerve_note}" if nerve_note else "")
            return DialogueTurn(
                speaker_name=visitor.name,
                text=txt,
                emotion="afraid" if visitor.nerve_state in ("shaken", "cracked") else "neutral",
                choices=choices,
                speaker_id=visitor.char_id,
                topic_id=topic_id,
            )

        # 2b. Живой контекстный разговор после проработки основного опроса
        if topic_id.startswith("followup:"):
            return self._handle_followup_topic(visitor, topic_id, first_time_this_visit)

        # 3. Снятие запугивания культа (не снимается в 1 клик при низком доверии/без доказательств силы)
        if topic_id.startswith("reassure:"):
            ok_reassure, reason_or_msg = can_overcome_intimidation(self.state, visitor)
            flags = self._ensure_memory_flags(visitor)
            pledge_key = f"reassure_pledge:{visitor.char_id}"
            if pledge_key not in flags:
                flags.append(pledge_key)
                if self._claim_reward(visitor, f"dlg_reward:reassure_pledge:{visitor.char_id}"):
                    visitor.player_relation = clamp(visitor.player_relation + 5)
                    shift_composure(visitor, +5)

            if ok_reassure:
                visitor.intimidated_by_cult = False
                if self._claim_reward(visitor, f"dlg_reward:reassure:{visitor.char_id}"):
                    visitor.player_relation = clamp(visitor.player_relation + 8)
                    shift_composure(visitor, +12)
                insight = _extract_sighting_fact(self.state, visitor, tag="Запуганный свидетель")
                if insight:
                    txt = f"Раз ты на деле показал(а), что не отступишь... Слушай: {insight}"
                else:
                    txt = "Вижу, за тобой сила и дело, товарищ следователь. Выдохнул(а) — не стану больше молчать!"
                return DialogueTurn(speaker_name=visitor.name, text=txt, emotion="happy", speaker_id=visitor.char_id, topic_id=topic_id)
            return DialogueTurn(
                speaker_name=visitor.name,
                text=reason_or_msg,
                emotion="afraid",
                speaker_id=visitor.char_id,
                topic_id=topic_id,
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
                        speaker_id=visitor.char_id,
                        topic_id=topic_id,
                    )

        # 5. Разбор предметной зацепки (Lead)
        if topic_id.startswith("lead_check:"):
            lead_id = topic_id.split(":", 1)[1]
            return self.present_lead(visitor, lead_id)

        # 5b. Вопросы по открытым главам записок Громова
        if topic_id.startswith("gromov_yeast:"):
            if visitor.layer2_faction == "cult":
                nerve = shift_composure(visitor, -16)
                note = f"[Реакция на закваску — {visitor.name}] Потупил взгляд и резко одёрнул рукав при упоминании живой опары."
                if note not in visitor.background_notes:
                    visitor.background_notes.append(note)
                txt = (
                    "Не повторяй эти слова в конторе! Люди болтают сдуру про старые голодные рецепты, "
                    "а вы всякую ересь в протокол тащите!"
                )
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=txt,
                    emotion="afraid" if nerve in ("shaken", "cracked") else "angry",
                    speaker_id=visitor.char_id,
                    topic_id=topic_id,
                )
            if visitor.char_id in ("paramedic", "geneticist", "librarian") or visitor.player_relation >= 15:
                note = f"[Свидетельство о закваске — {visitor.name}] Сладковатый солод и прогорклое тепло в чуланах начались перед пропажей Громова."
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
                txt = (
                    "Старики шептались, что в тридцать четвёртом хлеб ставили не на хмелю, а на сладком сусле из опарного подклета. "
                    "Когда с просеки тянет тёплой сладостью — значит, чан уже растапливают."
                )
                return DialogueTurn(
                    speaker_name=visitor.name, text=txt, emotion="afraid",
                    speaker_id=visitor.char_id, topic_id=topic_id,
                )
            return DialogueTurn(
                speaker_name=visitor.name,
                text="Закваска... Я про такое только шёпот у колодца слышал(а), но вслух у нас это имя не поминают.",
                emotion="afraid",
                speaker_id=visitor.char_id,
                topic_id=topic_id,
            )

        if topic_id.startswith("gromov_oven:"):
            if visitor.layer2_faction == "cult":
                nerve = shift_composure(visitor, -18)
                note = f"[Реакция на печь 1934 г. — {visitor.name}] Побледнел и сжал кулаки при вопросе о старой мельнице."
                if note not in visitor.background_notes:
                    visitor.background_notes.append(note)
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Старая мельница давно обвалилась, там и досок целых нет! Нечего оперативникам по гнилым балкам лазить!",
                    emotion="afraid" if nerve in ("shaken", "cracked") else "angry",
                    speaker_id=visitor.char_id,
                    topic_id=topic_id,
                )
            ray_hint = (self.state.cult_site_index % 3) + 1
            dir_w = {1: "западной просеке", 2: "северной балке за фермой", 3: "восточному оврагу у болота"}[ray_hint]
            note = f"[Наводка на печь 1934 г. — {visitor.name}] Дым с печным жаром замечали по {dir_w} (луч {ray_hint})."
            if note not in self.state.gromov_notes:
                self.state.gromov_notes.append(note)
            return DialogueTurn(
                speaker_name=visitor.name,
                text=(
                    f"Если и осталась целая топка со старых времён — то по {dir_w} (луч {ray_hint}). "
                    "По ночам там иногда тянет сухим печным паром без всякого ветра."
                ),
                emotion="afraid",
                speaker_id=visitor.char_id,
                topic_id=topic_id,
            )

        # 6. Личная арка персонажа (3 этапа + выбор на 3-м)
        if topic_id.startswith("arc:"):
            return self._handle_arc_topic(visitor)

        # 7. Слухи и обстановка (с памятью — без накрутки при повторных кликах!)
        if topic_id.startswith("mood:"):
            reward_key = f"dlg_reward:mood:{visitor.char_id}:d{self.state.day}"
            if not first_time_this_visit or self._has_rewarded(visitor, reward_key):
                if visitor.player_relation <= -20:
                    repeat_txt = "Я уже сказал(а), что думаю о ваших порядках. Не тяни резину, уполномоченный."
                    repeat_emo = "angry"
                elif visitor.nerve_state in ("shaken", "cracked"):
                    repeat_txt = "Всё в ушах гудит от этих разговоров... Задавай конкретный вопрос, не мучай душу."
                    repeat_emo = "afraid"
                else:
                    repeat_txt = "Да мы только что перебрали все деревенские новости, начальник — за десять минут новых слухов не прибавилось."
                    repeat_emo = "neutral"
                return DialogueTurn(
                    speaker_name=visitor.name, text=repeat_txt, emotion=repeat_emo,
                    speaker_id=visitor.char_id, topic_id=topic_id,
                )

            self._claim_reward(visitor, reward_key, persist=True)
            if visitor.last_quip_day != self.state.day:
                visitor.last_quip_day = self.state.day
                if visitor.player_relation >= -20:
                    visitor.player_relation = clamp(visitor.player_relation + 4)
            dom_f = get_dominant_faction(self.state)
            dom_hostile = bool(dom_f and is_faction_hostile(self.state, dom_f))
            flags = self._ensure_memory_flags(visitor)
            used_quips = {f[5:] for f in flags if f.startswith("quip:")}
            q_text, q_emo = get_contextual_quip(
                visitor.char_id, visitor.player_relation, visitor.layer1_faction,
                dom_f, dom_hostile, self.state.day, len(visitor.background_notes),
                act=getattr(self.state, "act", 1),
                ritual_progress=self.state.ritual_progress,
                used_quips=used_quips,
            )
            q_marker = f"quip:{q_text}"
            if q_marker not in flags:
                flags.append(q_marker)
            return DialogueTurn(
                speaker_name=visitor.name, text=q_text, emotion=q_emo,
                speaker_id=visitor.char_id, topic_id=topic_id,
            )

        # 8. Повторный разговор по душам (после завершения арки)
        insight = _extract_sighting_fact(self.state, visitor, tag="По дружбе")
        if insight:
            return DialogueTurn(
                speaker_name=visitor.name,
                text=f"Раз уж у нас с тобой всё по-честному: {insight}",
                emotion="happy",
                speaker_id=visitor.char_id,
                topic_id=topic_id,
            )
        return DialogueTurn(
            speaker_name=visitor.name,
            text="Спасибо, что не давишь по-пустому, начальник. Держи наган ближе — ночи сейчас глухие.",
            emotion="happy" if visitor.player_relation >= 20 else "neutral",
            speaker_id=visitor.char_id,
            topic_id=topic_id,
        )

    def _handle_followup_topic(self, v: Character, topic_id: str, first_this_visit: bool) -> DialogueTurn:
        """Живой контекстный разговор, реагирующий на нервы, близких в беде и события акта."""
        reward_key = f"dlg_reward:followup:{v.char_id}:d{self.state.day}"
        if self._has_rewarded(v, reward_key) or not first_this_visit:
            return DialogueTurn(
                speaker_name=v.name,
                text="На сегодня мы с вами уже все новости перебрали. Есть конкретная улика или вопрос по ночной смене?",
                emotion="neutral" if v.player_relation >= -10 else "angry",
                speaker_id=v.char_id,
                topic_id=topic_id,
                completed=True,
            )

        trouble_peer = self._close_in_trouble(v)
        if trouble_peer:
            status_word = "под замком в КПЗ" if trouble_peer.in_kpz else ("изгнан(а) из посёлка" if trouble_peer.exiled else "погиб(ла)")
            self._active_branches[v.char_id] = {"kind": "followup_peer", "peer": trouble_peer, "reward_key": reward_key}
            choices = [
                DialogueChoice("fu_peer_soft", f"Объяснить: «Без проверки {trouble_peer.name.split()[0]} нельзя»", tone="empathy", cost=0),
                DialogueChoice("fu_peer_hard", "Отрезать: «Перед законом все равны»", tone="press", cost=0),
            ]
            return DialogueTurn(
                speaker_name=v.name,
                text=f"Слушай, начальник... {trouble_peer.name} сейчас {status_word}. По посёлку уже шепчутся — ты правда думаешь, что бьёшь по тем людям?",
                emotion="angry" if v.player_relation < 15 else "afraid",
                choices=choices,
                speaker_id=v.char_id,
                topic_id=topic_id,
            )

        if v.nerve_state in ("shaken", "cracked"):
            self._active_branches[v.char_id] = {"kind": "followup_nerve", "reward_key": reward_key}
            choices = [
                DialogueChoice("fu_calm", "Налить воды: «Выдохни, я не палач»", tone="empathy", cost=0),
                DialogueChoice("fu_push", "Надавить: «Дрожишь? Значит, есть что скрывать»", tone="press", cost=0),
            ]
            return DialogueTurn(
                speaker_name=v.name,
                text="Да чего ты смотришь так пристально?! У меня и так от этих ночных теней руки не слушаются...",
                emotion="afraid",
                choices=choices,
                speaker_id=v.char_id,
                topic_id=topic_id,
            )

        # Реакция на текущий акт / кризис / расклад
        self._active_branches[v.char_id] = {"kind": "followup_act", "reward_key": reward_key}
        choices = [
            DialogueChoice("fu_act_ally", "«Нужны глаза и уши тех, кто хочет дожить до весны»", tone="empathy", cost=0),
            DialogueChoice("fu_act_order", "«Хватит слухов — называй имена и время»", tone="probe", cost=0),
        ]
        if self.state.act >= 3:
            prompt = (
                "В воздухе над посёлком второй день стоит приторный дух палёного сахара и сырой муки, "
                "а у колодца по утрам люди стоят молча, глядя на просеку. Все понимают, что развязка у мельницы близко."
            )
        elif self.state.act == 2:
            prompt = (
                "После слухов о сладковатом привкусе во рту, пропавшей муке со дна ларей и заученных улыбках "
                "в «Заре-12» никто никому больше на слово не верит."
            )
        else:
            prompt = (
                "Пока дорога на район размыта, посёлок живёт шёпотом. Люди порой повторяют чужие слова слово в слово, "
                "будто их кто-то накрутил с вечера."
            )
        return DialogueTurn(
            speaker_name=v.name,
            text=prompt,
            emotion="afraid" if self.state.act >= 2 else "neutral",
            choices=choices,
            speaker_id=v.char_id,
            topic_id=topic_id,
        )

    def can_advance_arc(self, v: Character) -> tuple[bool, str]:
        """Проверяет, не заблокирована ли личная арка низким доверием или обидой за близких."""
        close_ids = set(v.friend_ids) | ({v.love_id} if v.love_id else set())
        harmed_close = any(
            self.state.characters[cid].name in self.state.unjustified_victims
            for cid in close_ids
            if cid in self.state.characters
        )
        if harmed_close or (v.intimidated_day > 0 and v.intimidated_day >= self.state.day - 1):
            return False, "После вашего нажима и расправ у меня душа к таким беседам не лежит. Спрашивайте по протоколу."
        stage = int(getattr(v, "arc_stage", 0))
        if stage == 1 and v.player_relation < 15:
            return False, "Рано мы с тобой душу выворачиваем, товарищ уполномоченный. Покажи делом, что справедлив — тогда расскажу больше."
        if stage >= 2 and v.player_relation < 28:
            return False, "Я ещё не уверен(а), можно ли доверить тебе свою тайну целиком. Нам нужно сперва больше доверия (от 28)."
        return True, ""

    def _handle_arc_topic(self, v: Character) -> DialogueTurn:
        ok_arc, block_reason = self.can_advance_arc(v)
        if not ok_arc:
            is_angry = "расправ" in block_reason
            return DialogueTurn(
                speaker_name=v.name,
                text=block_reason,
                emotion="angry" if is_angry else "neutral",
                speaker_id=v.char_id,
            )

        arc = PERSONAL_ARCS.get(v.char_id)
        story = PERSONAL_STORIES.get(v.char_id)
        if not arc or not story:
            return DialogueTurn(speaker_name=v.name, text="Не о чем нам сейчас по душам говорить.", emotion="neutral")

        stage = int(getattr(v, "arc_stage", 0))
        if stage == 0:
            v.arc_stage = 1
            v.unlocked_bg_stage = max(v.unlocked_bg_stage, 2)
            if self._claim_reward(v, f"dlg_reward:arc:{v.char_id}:s0"):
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
            return DialogueTurn(speaker_name=v.name, text=txt, emotion="happy", speaker_id=v.char_id)

        if stage == 1:
            v.arc_stage = 2
            if self._claim_reward(v, f"dlg_reward:arc:{v.char_id}:s1"):
                v.player_relation = clamp(v.player_relation + 7)
            txt = arc["stages"][2]
            if txt not in v.background_notes:
                v.background_notes.append(txt)
            lead = discover_lead(self.state, arc["lead_id"])
            if lead:
                txt = f"{txt}\n\n[Открыта зацепка: {lead.title}]"
            if v.layer2_faction == "psycho" and not v.psycho_revealed and v.player_relation >= 45:
                v.psycho_revealed = True
                self.state.psycho_contact_unlocked = True
                psy_txt = (
                    "Говорит совсем тихо, наклонившись к решётке: «Я ведь никому в этой деревне не верю. "
                    "У меня припрятан обрез — если закон не справится, скажи мне вечером, уберу тварь до рассвета»."
                )
                if psy_txt not in v.background_notes:
                    v.background_notes.append(psy_txt)
                txt = f"{txt}\n\n{psy_txt}"
            return DialogueTurn(speaker_name=v.name, text=txt, emotion="happy", speaker_id=v.char_id)

        # stage >= 2 -> Развязка личной арки с моральным/служебным выбором!
        dilemma = arc["dilemma"]
        txt = arc["stages"][3]
        if txt not in v.background_notes:
            v.background_notes.append(txt)
        discover_lead(self.state, arc["lead_id"])
        if v.layer2_faction == "psycho" and not v.psycho_revealed and v.player_relation >= 45:
            v.psycho_revealed = True
            self.state.psycho_contact_unlocked = True
            txt = (
                f"{txt}\n\n(Понизив голос, признаётся про припрятанный обрез — "
                "при необходимости этого человека можно подключить вечером.)"
            )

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
        return DialogueTurn(speaker_name=v.name, text=txt, emotion="afraid", choices=choices, speaker_id=v.char_id)

    def choose_branch(self, visitor: Character, choice_id: str) -> DialogueTurn:
        """Выполняет выбранную ветку диалога и обновляет состояние персонажа (без повторного фарма)."""
        ctx = self._active_branches.pop(visitor.char_id, None)
        if not ctx:
            return DialogueTurn(speaker_name=visitor.name, text="Разговор по этому вопросу уже закончен.", emotion="neutral")

        vstate = self._get_visit(visitor)
        flags = self._ensure_memory_flags(visitor)
        kind = ctx.get("kind")

        if kind == "intro":
            if not self._claim_reward(visitor, "dlg_reward:intro_tone"):
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Мы уже определились с тоном беседы, товарищ уполномоченный.",
                    emotion="neutral",
                )
            if choice_id == "intro_warm":
                vstate["tone"] = "warm"
                visitor.player_relation = clamp(visitor.player_relation + 6)
                shift_composure(visitor, +6)
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Хорошо, что прислали живого человека, а не очередного формалиста. Задавайте вопросы.",
                    emotion="happy",
                )
            vstate["tone"] = "strict"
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
            bkey = f"probe:{visitor.char_id}:{choice_id}"
            vstate["branches"].add(bkey)
            if bkey not in flags:
                flags.append(bkey)

            reward_key = f"dlg_reward:probe:{visitor.char_id}:{choice_id}"
            if not self._claim_reward(visitor, reward_key, persist=True):
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Я вам на этот самый вопрос уже отвечал(а), начальник — ничего нового тут не выжмешь.",
                    emotion="neutral",
                )

            rel_d = branch.get("rel_delta", 0)
            comp_d = branch.get("comp_delta", 0)
            visitor.player_relation = clamp(visitor.player_relation + rel_d)
            nerve = shift_composure(visitor, comp_d)
            text = branch["reply"]
            if nerve in ("shaken", "cracked") and branch.get("nerve_slip"):
                text = f"{text}\n\n(Собеседник сбивается: {branch['nerve_slip']})"
            if text not in visitor.background_notes:
                visitor.background_notes.append(text)
            insight = _extract_sighting_fact(self.state, visitor, tag="Детальный опрос")
            if insight and (rel_d > 0 or nerve in ("shaken", "cracked")):
                text = f"{text}\n\n[В блокнот] {insight}"
            return DialogueTurn(speaker_name=visitor.name, text=text, emotion=branch.get("mood", "neutral"))

        if kind == "followup_peer":
            reward_key = ctx["reward_key"]
            if not self._claim_reward(visitor, reward_key, persist=True):
                return DialogueTurn(speaker_name=visitor.name, text="Мы уже всё выяснили на сегодня.", emotion="neutral")
            peer: Character = ctx["peer"]
            if choice_id == "fu_peer_soft":
                visitor.player_relation = clamp(visitor.player_relation + 5)
                shift_composure(visitor, +6)
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=f"Надеюсь, ты правда разберёшься по совести, а не спустишь всех собак на {peer.name.split()[0]}.",
                    emotion="neutral",
                )
            visitor.player_relation = clamp(visitor.player_relation - 5)
            shift_composure(visitor, -10)
            return DialogueTurn(
                speaker_name=visitor.name,
                text="Значит, бумага тебе дороже людей. Запомни только: в посёлке такое не забывают.",
                emotion="angry",
            )

        if kind == "followup_nerve":
            reward_key = ctx["reward_key"]
            if not self._claim_reward(visitor, reward_key, persist=True):
                return DialogueTurn(speaker_name=visitor.name, text="Хватит уже об этом.", emotion="neutral")
            if choice_id == "fu_calm":
                visitor.player_relation = clamp(visitor.player_relation + 7)
                shift_composure(visitor, +14)
                insight = _extract_sighting_fact(self.state, visitor, tag="После паузы")
                extra = f" Раз ты по-людски: {insight}" if insight else " Спасибо... отпустило чуть-чуть."
                return DialogueTurn(speaker_name=visitor.name, text=f"Сделал(а) глоток...{extra}", emotion="happy")
            visitor.player_relation = clamp(visitor.player_relation - 7)
            nerve = shift_composure(visitor, -14)
            insight = _extract_sighting_fact(self.state, visitor, tag="Срыв при разговоре")
            if insight:
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=f"Отстань от меня! Хочешь знать — держи, только замолчи: {insight}",
                    emotion="afraid",
                )
            return DialogueTurn(
                speaker_name=visitor.name,
                text="Хватит давить! У всех тут нервы на пределе, а не только у меня!" if nerve == "cracked" else "Не на ту струну давишь, начальник...",
                emotion="angry",
            )

        if kind == "followup_act":
            reward_key = ctx["reward_key"]
            if not self._claim_reward(visitor, reward_key, persist=True):
                return DialogueTurn(speaker_name=visitor.name, text="Всё, что знал(а) про текущие дела, уже сказал(а).", emotion="neutral")
            if choice_id == "fu_act_ally":
                visitor.player_relation = clamp(visitor.player_relation + 4)
                insight = _extract_sighting_fact(self.state, visitor, tag="С места")
                if insight:
                    return DialogueTurn(
                        speaker_name=visitor.name,
                        text=f"Если до весны дотянуть надо — слушай, что видел(а): {insight}",
                        emotion="happy",
                    )
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Если заметишь кого с чужим мешком у просеки — я молчать не стану, сразу маякну.",
                    emotion="happy",
                )
            shift_composure(visitor, -8)
            return DialogueTurn(
                speaker_name=visitor.name,
                text="В темноте имена не написаны, начальник. Кому надо — те сами проговорятся, если прижать фактом.",
                emotion="neutral",
            )

        if kind == "arc_dilemma":
            arc = ctx["arc"]
            dilemma = arc["dilemma"]
            v = visitor
            v.arc_stage = 3
            v.unlocked_bg_stage = 3
            v.shared_sin = True
            self.state.revealed_sins.add(v.char_id)
            lead_id = arc.get("lead_id")
            if choice_id == "arc_help":
                v.arc_outcome = "helped"
                if self._claim_reward(v, f"dlg_reward:arc_end:{v.char_id}"):
                    v.player_relation = clamp(v.player_relation + 20)
                    shift_composure(v, +15)
                if not v.has_key:
                    v.has_key = True
                if lead_id and lead_id in self.state.leads:
                    self.state.leads[lead_id].verified = True
                reply_txt = dilemma["help_reply"]
                if v.layer2_faction == "psycho" and not v.psycho_revealed:
                    v.psycho_revealed = True
                    self.state.psycho_contact_unlocked = True
                    reply_txt = (
                        f"{reply_txt}\n\n«И запомни: у меня под лавкой обрез наготове. "
                        "Позовёшь вечером — уберу любую тварь без шума»."
                    )
                sin_entry = f"[Арка завершена — ПОМОЩЬ] {v.name}: {v.secret}"
                if sin_entry not in v.background_notes:
                    v.background_notes.append(sin_entry)
                return DialogueTurn(speaker_name=v.name, text=reply_txt, emotion="happy")
            else:
                v.arc_outcome = "exposed"
                if self._claim_reward(v, f"dlg_reward:arc_end:{v.char_id}"):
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
            was_verified = lead.verified
            lead.verified = True
            if lead.lead_id == "lead_film_paramedic" and self.state.known_cult_site_ray == 0:
                ray = (self.state.cult_site_index % 3) + 1
                if not was_verified:
                    self.state.sector_sightings[ray] = self.state.sector_sightings.get(ray, 0) + 1
                note = f"[Разбор плёнки «Свема-64»] На снимке виден проём с датой 1934 и направление тропы (сектор ~луч {ray})."
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
                if self.state.sector_sightings.get(ray, 0) >= 2:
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

        # Если предъявить зацепку культисту — падает самообладание (строго 1 раз за конкретную зацепку!)
        if visitor.layer2_faction == "cult":
            flags = self._ensure_memory_flags(visitor)
            lead_flag = f"lead_shown:{lead_id}"
            if lead_flag not in flags:
                flags.append(lead_flag)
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
                text="Вы мне уже показывали эту бумажку! Сказал же — ничего о том вечере не знаю!",
                emotion="angry",
            )

        return DialogueTurn(
            speaker_name=visitor.name,
            text=f"Слышал краем уха про «{lead.title}», но подробности лучше уточнить у того, кто с этим связан.",
            emotion="neutral",
        )
