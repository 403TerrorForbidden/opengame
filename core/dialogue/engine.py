"""
Двигатель ветвящихся диалогов, контекстных вопросов, шкалы нервов и личных арок.
"""

from core.dialogue.arc_handler import (
    can_advance_arc as _can_advance_arc,
)
from core.dialogue.arc_handler import (
    handle_arc_dilemma_choice,
    handle_arc_topic,
)
from core.dialogue.memory import (
    ensure_memory_flags,
    extract_sighting_fact,
    find_close_in_trouble,
    nerve_flavor,
    register_pressure,
)
from core.gender import gender_form
from core.dialogue.special_topics import (
    handle_followup_topic,
    handle_gromov_oven_topic,
    handle_gromov_yeast_topic,
    handle_mood_topic,
    handle_cult_dossier_topic,
    handle_reassure_topic,
    handle_specialist_topic,
    present_lead_to_visitor,
)
from core.dialogue.topics import build_contextual_topics, get_probe_branches_left
from core.models.entities import (
    Character,
    DialogueChoice,
    DialogueTopic,
    DialogueTurn,
    GameState,
)
from core.night.story_director import seed_story_leads
from core.rules import clamp, shift_composure, update_nerve_state
from core.content.dialogues import BASE_TOPICS_BY_CHAR


class DialogueEngine:
    """Генерирует живые контекстные темы (слоты 1..3), ветки выбора, память диалога и личные арки."""

    def __init__(self, state: GameState):
        self.state = state
        seed_story_leads(state)
        self._active_branches: dict[str, dict] = {}
        self._visit_state: dict[str, dict] = {}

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

    def export_state(self) -> dict:
        visits = {}
        for char_id, visit in self._visit_state.items():
            visits[char_id] = {
                key: sorted(value) if isinstance(value, set) else value
                for key, value in visit.items()
            }
        branches = {}
        for char_id, context in self._active_branches.items():
            saved = dict(context)
            peer = saved.pop("peer", None)
            if peer is not None:
                saved["peer_id"] = peer.char_id
            branches[char_id] = saved
        return {"visits": visits, "branches": branches}

    def restore_state(self, data: dict) -> None:
        if not isinstance(data, dict):
            return
        for char_id, visit in data.get("visits", {}).items():
            if not isinstance(visit, dict):
                continue
            restored = {
                "topics": set(),
                "branches": set(),
                "rewarded": set(),
                "turns": 0,
                "tone": "neutral",
            }
            for key, value in visit.items():
                restored[key] = set(value) if key in {"topics", "branches", "rewarded"} else value
            self._visit_state[char_id] = restored
        for char_id, context in data.get("branches", {}).items():
            if not isinstance(context, dict):
                continue
            restored = dict(context)
            peer_id = restored.pop("peer_id", None)
            if peer_id:
                peer = self.state.characters.get(peer_id)
                if peer is not None:
                    restored["peer"] = peer
            self._active_branches[char_id] = restored

    def end_conversation(self, visitor: Character) -> None:
        self._active_branches.pop(visitor.char_id, None)

    def _ensure_memory_flags(self, visitor: Character) -> list[str]:
        return ensure_memory_flags(visitor)

    def _has_rewarded(self, visitor: Character, reward_key: str) -> bool:
        vstate = self._get_visit(visitor)
        flags = ensure_memory_flags(visitor)
        return (reward_key in vstate["rewarded"]) or (reward_key in flags)

    def _claim_reward(self, visitor: Character, reward_key: str, persist: bool = True) -> bool:
        """Возвращает True только при первом получении бонуса за реплику; защищает от абуса."""
        if self._has_rewarded(visitor, reward_key):
            return False
        vstate = self._get_visit(visitor)
        vstate["rewarded"].add(reward_key)
        if persist:
            flags = ensure_memory_flags(visitor)
            if reward_key not in flags:
                flags.append(reward_key)
        return True

    def _probe_branches_left(self, visitor: Character) -> list[dict]:
        return get_probe_branches_left(visitor, self._get_visit(visitor), ensure_memory_flags)

    def _close_in_trouble(self, visitor: Character) -> Character | None:
        return find_close_in_trouble(self.state, visitor)

    def get_contextual_topics(self, visitor: Character | None) -> list[DialogueTopic]:
        return build_contextual_topics(
            self.state,
            visitor,
            visit_state=self._get_visit(visitor) if visitor else None,
            has_rewarded_fn=self._has_rewarded,
            ensure_flags_fn=ensure_memory_flags,
        )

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

        if topic_id.startswith("intro:"):
            first_bio = visitor.unlocked_bg_stage < 1
            if first_bio:
                visitor.unlocked_bg_stage = 1
                if visitor.bio not in visitor.background_notes:
                    visitor.background_notes.append(visitor.bio)
                if visitor.player_relation >= -15 and self._claim_reward(
                    visitor, "dlg_reward:intro_bio"
                ):
                    visitor.player_relation = clamp(visitor.player_relation + 6)
                intro_text = visitor.bio
            else:
                intro_text = (
                    "Мы уже знакомы, товарищ уполномоченный — вся моя подноготная у вас уже есть."
                )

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
                        label="Сухо: «Относитесь к проверкам серьезно»",
                        tone="press",
                        cost=0,
                    ),
                ]
                self._active_branches[visitor.char_id] = {"kind": "intro"}
            else:
                choices = []
            return DialogueTurn(
                speaker_name=visitor.name,
                text=intro_text,
                emotion="neutral",
                choices=choices,
                speaker_id=visitor.char_id,
                topic_id=topic_id,
            )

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
                    tone="empathy"
                    if b["id"] == "empathy"
                    else ("press" if b["id"] == "press" else "probe"),
                    cost=b.get("cost", 0),
                )
                for b in rem_branches
            ]
            nerve_note = nerve_flavor(visitor)
            if not first_time_this_visit and len(rem_branches) < len(spec["slot1_branches"]):
                lead_in = (
                    f"Я же {gender_form(visitor, 'отвечал', 'отвечала')} уже... "
                    "Ладно, если смотреть с другой стороны — спрашивай точнее."
                )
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

        if topic_id.startswith("followup:"):
            return handle_followup_topic(
                self.state,
                visitor,
                topic_id,
                first_time_this_visit,
                has_rewarded_fn=self._has_rewarded,
                active_branches=self._active_branches,
            )

        if topic_id.startswith("reassure:"):
            return handle_reassure_topic(
                self.state,
                visitor,
                topic_id,
                claim_reward_fn=self._claim_reward,
            )

        if topic_id.startswith("specialist:"):
            res = handle_specialist_topic(self.state, visitor, topic_id)
            if res is not None:
                return res

        if topic_id.startswith("cult_dossier:"):
            res = handle_cult_dossier_topic(self.state, visitor, topic_id)
            if res is not None:
                return res

        if topic_id.startswith("lead_check:"):
            lead_id = topic_id.split(":", 1)[1]
            return self.present_lead(visitor, lead_id)

        if topic_id.startswith("gromov_yeast:"):
            return handle_gromov_yeast_topic(self.state, visitor, topic_id)

        if topic_id.startswith("gromov_oven:"):
            return handle_gromov_oven_topic(self.state, visitor, topic_id)

        if topic_id.startswith("arc:"):
            return self._handle_arc_topic(visitor)

        if topic_id.startswith("mood:"):
            return handle_mood_topic(
                self.state,
                visitor,
                topic_id,
                first_time_this_visit,
                has_rewarded_fn=self._has_rewarded,
                claim_reward_fn=self._claim_reward,
            )

        insight = extract_sighting_fact(self.state, visitor, tag="По дружбе")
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

    def _handle_followup_topic(
        self, v: Character, topic_id: str, first_this_visit: bool
    ) -> DialogueTurn:
        return handle_followup_topic(
            self.state,
            v,
            topic_id,
            first_this_visit,
            has_rewarded_fn=self._has_rewarded,
            active_branches=self._active_branches,
        )

    def can_advance_arc(self, v: Character) -> tuple[bool, str]:
        return _can_advance_arc(self.state, v)

    def _handle_arc_topic(self, v: Character) -> DialogueTurn:
        return handle_arc_topic(
            self.state,
            v,
            claim_reward_fn=self._claim_reward,
            active_branches=self._active_branches,
        )

    def choose_branch(self, visitor: Character, choice_id: str) -> DialogueTurn:
        """Выполняет выбранную ветку диалога и обновляет состояние персонажа (без повторного фарма)."""
        ctx = self._active_branches.pop(visitor.char_id, None)
        if not ctx:
            return DialogueTurn(
                speaker_name=visitor.name,
                text="Разговор по этому вопросу уже закончен.",
                emotion="neutral",
            )

        vstate = self._get_visit(visitor)
        flags = ensure_memory_flags(visitor)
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
                text = (
                    f"Я вам на этот самый вопрос уже {gender_form(visitor, 'отвечал', 'отвечала')}, "
                    "начальник — ничего нового тут не выжмешь."
                )
                pressure_note = register_pressure(visitor)
                if pressure_note:
                    text = f"{text}\n\n{pressure_note}"
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=text,
                    emotion="neutral",
                )

            rel_d = branch.get("rel_delta", 0)
            comp_d = branch.get("comp_delta", 0)
            visitor.player_relation = clamp(visitor.player_relation + rel_d)
            nerve = shift_composure(visitor, comp_d)
            text = branch["reply"]
            pressure_note = register_pressure(visitor)
            if pressure_note:
                text = f"{text}\n\n{pressure_note}"
            if nerve in ("shaken", "cracked") and branch.get("nerve_slip"):
                text = f"{text}\n\n(Собеседник сбивается: {branch['nerve_slip']})"
            if text not in visitor.background_notes:
                visitor.background_notes.append(text)
            insight = extract_sighting_fact(self.state, visitor, tag="Детальный опрос")
            if insight and (rel_d > 0 or nerve in ("shaken", "cracked")):
                text = f"{text}\n\n[В блокнот] {insight}"
            return DialogueTurn(
                speaker_name=visitor.name, text=text, emotion=branch.get("mood", "neutral")
            )

        if kind == "followup_peer":
            reward_key = ctx["reward_key"]
            if not self._claim_reward(visitor, reward_key, persist=True):
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text="Мы уже всё выяснили на сегодня.",
                    emotion="neutral",
                )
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
                return DialogueTurn(
                    speaker_name=visitor.name, text="Хватит уже об этом.", emotion="neutral"
                )
            if choice_id == "fu_calm":
                visitor.player_relation = clamp(visitor.player_relation + 7)
                shift_composure(visitor, +14)
                insight = extract_sighting_fact(self.state, visitor, tag="После паузы")
                extra = (
                    f" Раз ты по-людски: {insight}"
                    if insight
                    else " Спасибо... отпустило чуть-чуть."
                )
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=f"{gender_form(visitor, 'Сделал', 'Сделала')} глоток...{extra}",
                    emotion="happy",
                )
            visitor.player_relation = clamp(visitor.player_relation - 7)
            nerve = shift_composure(visitor, -14)
            insight = extract_sighting_fact(self.state, visitor, tag="Срыв при разговоре")
            if insight:
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=f"Отстань от меня! Хочешь знать — держи, только замолчи: {insight}",
                    emotion="afraid",
                )
            base = (
                "Хватит давить! У всех тут нервы на пределе, а не только у меня!"
                if nerve == "cracked"
                else "Не на ту струну давишь, начальник..."
            )
            pressure_note = register_pressure(visitor)
            if pressure_note:
                base = f"{base}\n\n{pressure_note}"
            return DialogueTurn(
                speaker_name=visitor.name,
                text=base,
                emotion="angry",
            )

        if kind == "followup_act":
            reward_key = ctx["reward_key"]
            if not self._claim_reward(visitor, reward_key, persist=True):
                return DialogueTurn(
                    speaker_name=visitor.name,
                    text=(
                        f"Всё, что {gender_form(visitor, 'знал', 'знала')} про текущие дела, "
                        f"уже {gender_form(visitor, 'сказал', 'сказала')}."
                    ),
                    emotion="neutral",
                )
            if choice_id == "fu_act_ally":
                visitor.player_relation = clamp(visitor.player_relation + 4)
                insight = extract_sighting_fact(self.state, visitor, tag="С места")
                if insight:
                    return DialogueTurn(
                        speaker_name=visitor.name,
                        text=(
                            "Если до весны дотянуть надо — слушай, что "
                            f"{gender_form(visitor, 'видел', 'видела')}: {insight}"
                        ),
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
            return handle_arc_dilemma_choice(
                self.state,
                visitor,
                choice_id,
                ctx["arc"],
                claim_reward_fn=self._claim_reward,
            )

        return DialogueTurn(speaker_name=visitor.name, text="...", emotion="neutral")

    def present_lead(self, visitor: Character, lead_id: str) -> DialogueTurn:
        return present_lead_to_visitor(self.state, visitor, lead_id)