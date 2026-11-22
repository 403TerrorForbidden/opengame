import random
from collections import defaultdict
from typing import Optional, Tuple
from core.entities import Character, GameState, StatementFact
from core.event_bus import EventBus
from core.rules import clamp, evaluate_tactic, hand_over_clue, will_cover_for
from data.dialogue_db import (
    ARCHIVIST_VERIFY_HINT,
    CLUE_INSPECT_RESPONSES,
    CULT_SLIPS,
    MOONSHINER_GIFT_HINT,
    TACTIC_RESPONSES,
    VOICE_PROFILES,
    format_line,
    get_unjustified_reaction,
    pick_greeting,
)


class InterrogationController:
    """Контроллер допроса. Диалоги — по личности, не по роли."""

    def __init__(self, bus: EventBus, state: GameState):
        self.bus = bus
        self.state = state
        self.current_visitor: Optional[Character] = None
        self._recent_greetings: dict[str, list[str]] = defaultdict(list)

    def _pick_greeting_no_repeat(self, ch: Character) -> Tuple[str, str]:
        recent = self._recent_greetings[ch.char_id]
        last = ("", "neutral")
        for _ in range(5):
            greeting, emo = pick_greeting(ch.char_id, ch.player_relation)
            last = (greeting, emo)
            if greeting not in recent:
                break
        recent.append(last[0])
        if len(recent) > 2:
            recent.pop(0)
        return last

    def _can_verify(self, v: Character) -> bool:
        """Кто может проверять подлинность улик:
        Глава интеллигенции (role) ИЛИ архивариус (profession)."""
        return (
            v.layer1_role == "Глава интеллигенции"
            or v.profession == "Архивариус и библиотекарь"
        )

    def set_daily_call_queue(self, char_ids: list[str]) -> bool:
        valid = []
        for cid in char_ids[:6]:
            ch = self.state.characters.get(cid)
            if ch and ch.alive and not ch.exiled and not ch.in_kpz and cid not in valid:
                valid.append(cid)
        self.state.call_queue = valid
        self.state.calls_left_today = len(valid)
        self.bus.publish("QUEUE_UPDATED", queue=valid)
        return True

    def call_next_in_queue(self) -> bool:
        if self.state.phase != "day_duty":
            return False

        while self.state.call_queue:
            next_id = self.state.call_queue.pop(0)
            ch = self.state.characters.get(next_id)
            if ch and ch.alive and not ch.exiled and not ch.in_kpz:
                self.state.calls_left_today = len(self.state.call_queue)
                self.state.visitor_actions_left = 2
                self.current_visitor = ch

                greeting, emo = self._pick_greeting_no_repeat(ch)

                # 1. Память о беспределе — ТОЛЬКО по личности и отношению к жертве.
                if self.state.unjustified_victims and not ch.is_faction_leader and ch.player_relation < 55:
                    victim_name = random.choice(self.state.unjustified_victims)
                    victim = next(
                        (c for c in self.state.characters.values() if c.name == victim_name),
                        None,
                    )
                    is_love = bool(victim and victim.char_id == ch.love_id)
                    is_friend = bool(victim and victim.char_id in ch.friend_ids)
                    is_enemy = bool(victim and victim.char_id in ch.enemy_ids)

                    reaction = get_unjustified_reaction(
                        ch.bravery, ch.intelligence, ch.greed,
                        is_love, is_friend, is_enemy,
                        victim_name,
                    )
                    greeting = f"{reaction} {greeting}"
                    emo = "angry"

                # 2. Подарок moonshiner'а — ТРИГГЕР по фракции (механика),
                #    но слова — личные, без клановых отсылок.
                elif (
                    ch.layer1_faction == "moonshiners"
                    and ch.layer2_faction != "cult"
                    and ch.player_relation >= 40
                    and random.random() < 0.65
                ):
                    if random.random() < 0.55:
                        self.state.vodka += 1
                        gift_note = "Держи бутылку хорошего первача — от меня лично, по дружбе."
                    else:
                        item = random.choice(["Тушёнка", "Книга"])
                        self.state.gifts.append(item)
                        gift_note = f"Вот тебе {item.lower()} — пригодится в хозяйстве."
                    greeting = f"{greeting} {gift_note}"
                    emo = "happy"

                # 3. Подсказка-механика: архивариус сообщает о проверке подлинности.
                elif (
                    self._can_verify(ch)
                    and ch.player_relation >= 20
                    and random.random() < 0.5
                ):
                    greeting = f"{greeting} {ARCHIVIST_VERIFY_HINT}"

                self.bus.publish(
                    "VISITOR_CALLED",
                    char_id=ch.char_id,
                    name=ch.name,
                    text=greeting,
                    emotion=emo,
                    actions_left=self.state.visitor_actions_left,
                )
                return True

        self.current_visitor = None
        self.bus.publish("VISITOR_DISMISSED", reason="queue_empty")
        self.bus.publish("SYSTEM_MSG", text="Список вызовов пуст. Наберите до 6 свидетелей по Телефону или завершите смену.")
        return False

    def ask_about_self(self) -> None:
        """Бесплатное действие: житель рассказывает о себе."""
        v = self.current_visitor
        if not v:
            return
        values_hint = []
        if v.greed >= 6:
            values_hint.append("хороший товар и выпивку уважаю")
        elif v.greed <= 3:
            values_hint.append("живу скромно, чужого мне не надо")
        if v.bravery <= 4:
            values_hint.append("лишний раз на рожон не лезу, жизнь дороже")
        elif v.bravery >= 7:
            values_hint.append("в войну всякое видал — меня не запугаешь")
        if v.intelligence >= 8:
            values_hint.append("люблю всё проверять своим умом")

        extra_str = f" Скажу прямо: {', '.join(values_hint)}." if values_hint else ""
        reply = f"{v.bio}{extra_str}"
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="neutral")

    def _consume_action(self) -> bool:
        if not self.current_visitor:
            return False
        if self.state.visitor_actions_left <= 0:
            self.bus.publish("SYSTEM_MSG", text="Лимит действий (2/2) исчерпан. Нажмите «Следующий →».")
            return False
        self.state.visitor_actions_left -= 1
        return True

    def _extract_insight_to_notebook(self, speaker: Character, tag: str = "Инсайд") -> Optional[Tuple[str, int, str]]:
        for s in reversed(speaker.known_sightings):
            target = self.state.characters.get(s.target_id)
            if not target or target.char_id == speaker.char_id:
                continue
            if will_cover_for(speaker, target, self.state.proven_cult_ids):
                continue

            fact_id = f"ins_{speaker.char_id}_{target.char_id}_d{s.day}_h{s.half}"
            if any(f.fact_id == fact_id for f in self.state.facts):
                continue

            fact = StatementFact(
                fact_id=fact_id,
                speaker_id=speaker.char_id,
                subject_id=target.char_id,
                day=s.day,
                half=s.half,
                ray=s.ray,
                location_type="sighting",
                summary=f"[{tag} от {speaker.name}] В {s.half}-ю пол. ночи {target.name} {s.location_label}",
            )
            self.state.facts.append(fact)
            return target.name, s.half, s.location_label
        return None

    def ask_night_whereabouts(self, half: int = 1) -> None:
        v = self.current_visitor
        if not v:
            return
        prof = VOICE_PROFILES.get(v.char_id, VOICE_PROFILES["chairman"])
        night_day = max(0, self.state.day - 1)

        tpl = random.choice(prof["alibi"])
        reply = format_line(tpl, half=half, place=v.house_label, home=v.house_label)

        is_lie = (v.layer2_faction == "cult")
        fact = StatementFact(
            fact_id=f"alibi_{v.char_id}_d{night_day}_h{half}",
            speaker_id=v.char_id,
            subject_id=v.char_id,
            day=night_day,
            half=half,
            ray=v.house_ray,
            location_type="home",
            summary=(
                f"[{v.name}] Утверждает: в {half}-ю пол. ночи был(а) дома ({v.house_label})"
                if is_lie else
                f"[{v.name}] Был(а) в {half}-ю пол. ночи: дома ({v.house_label})"
            ),
            is_lie=is_lie,
        )
        if not any(f.fact_id == fact.fact_id for f in self.state.facts):
            self.state.facts.append(fact)

        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="neutral")

    def ask_about_sightings(self) -> None:
        v = self.current_visitor
        if not v:
            return

        if v.player_relation < 15:
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="Не в тех мы отношениях, чтобы я по соседям сплетни собирал. Уважьте сперва по-человечески.",
                emotion="angry",
            )
            return

        extracted = self._extract_insight_to_notebook(v, tag="Свидетель")
        if extracted:
            subj_name, half_num, loc_lbl = extracted
            prof = VOICE_PROFILES.get(v.char_id, VOICE_PROFILES["chairman"])
            reply = format_line(
                random.choice(prof["witness_intro"]),
                target=subj_name, half=half_num, location=loc_lbl,
            )
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
            return

        self.bus.publish("SHOW_DIALOGUE", text="Ничего подозрительного в ту ночь мимо моего дома не проходило.", emotion="neutral")

    def apply_tactic(self, tactic: str, extra: Optional[str] = None) -> bool:
        v = self.current_visitor
        if not v or not self._consume_action():
            return False

        ok, code = evaluate_tactic(self.state, v, tactic, extra=extra)
        reply, emo = TACTIC_RESPONSES.get(code, ("...", "neutral"))

        if ok:
            extracted = self._extract_insight_to_notebook(v, tag="Инсайд")
            if extracted:
                subj_name, half_num, loc_lbl = extracted
                reply = f"{reply} В {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
            elif tactic in ("force", "blackmail", "bluff"):
                reply = f"{reply} Признаюсь только в одном: {v.secret}"
                if v.layer2_faction == "cult" and not v.is_faction_leader and random.random() < 0.35:
                    reply = f"{reply} {random.choice(CULT_SLIPS)}"

        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo, tactic_ok=ok, code=code)
        return ok

    def show_or_give_clue(self, clue_id: str, transfer: bool = False) -> None:
        v = self.current_visitor
        clue = self.state.clues.get(clue_id)
        if not v or not clue or not self._consume_action():
            return

        # Проверка подлинности — Глава интеллигенции ИЛИ архивариус.
        if self._can_verify(v) and not transfer:
            verdict = True if v.layer2_faction == "cult" else (not clue.is_planted)
            clue.verified_by_archivist = verdict
            msg = (
                "Я провёл анализ чернил и бумаги: документ подлинный, никакой подделки. "
                "Можете смело предъявлять Совету."
                if verdict else
                "Коллега, это грубая фальшивка! Улику подбросили совсем недавно. "
                "Не позорьтесь на Совете — эту бумагу даже не доставайте."
            )
            self.bus.publish("SHOW_DIALOGUE", text=msg, emotion="neutral")
            return

        if transfer:
            code = hand_over_clue(self.state, v, clue_id)
            reply, emo = TACTIC_RESPONSES.get(code, ("...", "neutral"))
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
            return

        if clue.target_id == v.char_id:
            if clue.category == "explicit_cult":
                self.state.proven_cult_ids.add(v.char_id)
                reply, emo = CLUE_INSPECT_RESPONSES["self_cult"]
            else:
                reply, emo = CLUE_INSPECT_RESPONSES["self_other"]
                extracted = self._extract_insight_to_notebook(v, tag="Признание")
                if extracted:
                    subj_name, half_num, loc_lbl = extracted
                    reply = f"{reply} В {half_num}-ю пол. ночи {subj_name} {loc_lbl}!"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
            return

        is_close = (v.love_id == clue.target_id) or (clue.target_id in v.friend_ids)
        if clue.category == "explicit_cult":
            self.state.proven_cult_ids.add(clue.target_id)
        reply, emo = CLUE_INSPECT_RESPONSES["close_person" if is_close else "outsider"]
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)

    def send_visitor_to_kpz(self) -> None:
        v = self.current_visitor
        if not v:
            return
        v.in_kpz = True
        v.player_relation = clamp(v.player_relation - 35)
        self.current_visitor = None
        self.bus.publish("VISITOR_DISMISSED", reason="kpz", char_id=v.char_id)

    def shoot_visitor(self) -> bool:
        v = self.current_visitor
        if not v or not self.state.revolver_drawn or self.state.bullets <= 0:
            return False

        self.state.bullets -= 1
        v.alive = False
        self.current_visitor = None

        has_cult_clue = any(
            cl.discovered_by_player and cl.target_id == v.char_id and cl.category == "explicit_cult"
            for cl in self.state.clues.values()
        )
        was_cult = (
            v.char_id in self.state.proven_cult_ids
            or has_cult_clue
            or v.layer2_faction == "cult"
        )

        if was_cult:
            self.state.village_anger = max(0, self.state.village_anger - 8)
            self.bus.publish("SYSTEM_MSG", text=f"Разоблачённый сектант обезврежен. Патронов осталось: {self.state.bullets}")
        else:
            self.state.village_anger = min(100, self.state.village_anger + 30)
            self.state.unjustified_victims.append(v.name)
            self.bus.publish("SYSTEM_MSG", text=f"Выстрел в невиновного ({v.name})! Деревня помнит беспредел. Патронов: {self.state.bullets}")

        self.bus.publish("REVOLVER_FIRED", target_id=v.char_id, bullets_left=self.state.bullets)
        self.bus.publish("CULTIST_ELIMINATED", char_id=v.char_id, was_cult=was_cult)
        return True