import random
from collections import defaultdict
from typing import Optional, Tuple
from controllers.clue_interrogation_service import ClueInterrogationService
from core.entities import Character, GameState, StatementFact, WindowIncident
from core.event_bus import EventBus
from core.rules import (
    can_justify_execution,
    can_overcome_intimidation,
    clamp,
    evaluate_tactic,
    get_dominant_faction,
    is_faction_hostile,
    mark_faction_quarrel,
    shift_composure,
    shift_faction_relation,
    will_cover_for,
)
from data.dialogue_db import (
    ARCHIVIST_VERIFY_HINT,
    CULT_TRAIT_CATALOG,
    FEMALE_FLIRT_REPLIES,
    INTIMIDATED_WITNESS_LINES,
    PERSONAL_STORIES,
    TACTIC_RESPONSES,
    VOICE_PROFILES,
    format_line,
    get_contextual_quip,
    get_tactic_reply,
    get_unjustified_reaction,
    pick_greeting,
)


class TacticService:
    """Сервис диалогов, тактик допроса, входящих заявлений и силовых мер у окошка."""

    def __init__(self, bus: EventBus, state: GameState, clue_service: ClueInterrogationService):
        self.bus = bus
        self.state = state
        self.clue_service = clue_service
        self._recent_greetings: dict[str, list[str]] = defaultdict(list)

    def pick_greeting_no_repeat(self, ch: Character) -> Tuple[str, str]:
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

    def build_opening_greeting(
        self, ch: Character, incident: Optional[WindowIncident]
    ) -> Tuple[str, str]:
        greeting, emo = self.pick_greeting_no_repeat(ch)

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
            return f"{reaction} {greeting}", "angry"

        if ch.intimidated_by_cult:
            return random.choice(INTIMIDATED_WITNESS_LINES), "afraid"

        if incident is not None:
            return f"{incident.text}", ("angry" if incident.kind == "enemy_accusation" else "neutral")

        gift_flag = f"moon_gift_d{self.state.day}"
        if not hasattr(ch, "memory_flags") or ch.memory_flags is None:
            ch.memory_flags = []
        if (
            ch.layer1_faction == "moonshiners"
            and ch.layer2_faction != "cult"
            and ch.player_relation >= 45
            and gift_flag not in ch.memory_flags
            and random.random() < 0.50
        ):
            ch.memory_flags.append(gift_flag)
            if random.random() < 0.55:
                self.state.vodka += 1
                gift_note = "Держи бутылку первача — от меня лично, по дружбе."
            else:
                item = random.choice(["Тушёнка", "Книга"])
                self.state.gifts.append(item)
                gift_note = f"Вот тебе {item.lower()} — пригодится."
            return f"{greeting} {gift_note}", "happy"

        if self.clue_service.can_verify(ch) and ch.player_relation >= 15 and random.random() < 0.45:
            return f"{greeting} {ARCHIVIST_VERIFY_HINT}", emo

        if ch.layer2_faction == "psycho" and ch.psycho_revealed and int(getattr(self.state, "psycho_blackmail_stage", 0)) >= 1:
            return (
                f"{greeting} Помнишь наше ночное дело, начальник? Кровь не смывается... теперь мы в одной упряжке.",
                "afraid" if ch.player_relation < 80 else "neutral",
            )

        ritual = int(getattr(self.state, "ritual_progress", 0))
        if ritual >= 75 and ch.layer2_faction == "cult":
            return f"{greeting} Слышишь, как печь на просеке гудит? Закваска вот-вот поднимется...", "happy"
        if ritual >= 55 and ch.layer2_faction != "cult" and random.random() < 0.35:
            return f"{greeting} У коровы утром молоко с кислинкой пошло, и из леса сладким дымом тянет...", "afraid"

        return greeting, emo

    def resolve_incident(self, v: Character, inc: WindowIncident, accept: bool) -> bool:
        inc.resolved = True
        subj = self.state.characters.get(inc.subject_id)
        night_day = max(0, self.state.day - 1)

        if inc.kind == "enemy_accusation":
            if accept and subj:
                v.player_relation = clamp(v.player_relation + 6)
                subj.player_relation = clamp(subj.player_relation - 8)
                fact = StatementFact(
                    fact_id=f"inc_acc_{inc.incident_id}",
                    speaker_id=v.char_id,
                    subject_id=subj.char_id,
                    day=night_day,
                    half=2,
                    ray=1,
                    location_type="sighting",
                    summary=f"[Заявление: {v.name}] Утверждает, что {subj.name} ходил с мешком на запад к просеке",
                    is_lie=(subj.layer2_faction != "cult"),
                )
                if not any(f.fact_id == fact.fact_id for f in self.state.facts):
                    self.state.facts.append(fact)
                reply = "Хорошо, что записали в журнал! Проверьте его, товарищ начальник, не спускайте на тормозах."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 6)
                if subj:
                    subj.player_relation = clamp(subj.player_relation + 4)
                reply = "Не верите мне — дело ваше. Только когда беда грянет, вспомните мои слова."
                emo = "angry"

        elif inc.kind == "noise_complaint":
            if accept:
                v.player_relation = clamp(v.player_relation + 8)
                v.has_key = True
                self.state.patrol_boost_ray = inc.target_ray or (v.house_ray or 2)
                self.state.village_anger = max(0, self.state.village_anger - 3)
                reply = (
                    f"Спасибо, товарищ начальник! Дозор в секторе {self.state.patrol_boost_ray} лишним не будет. "
                    "Вот запасной ключ от моих сеней — осмотрите, если понадобится."
                )
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                reply = "Понятно. Значит, самим придётся засов покрепче закрывать."
                emo = "neutral"

        elif inc.kind == "theft_report":
            if accept and subj:
                v.player_relation = clamp(v.player_relation + 7)
                subj.player_relation = clamp(subj.player_relation - 6)
                self.state.pending_theft_check = subj.char_id
                self.state.village_anger = max(0, self.state.village_anger - 2)
                fact = StatementFact(
                    fact_id=f"inc_sig_{inc.incident_id}",
                    speaker_id=v.char_id,
                    subject_id=subj.char_id,
                    day=night_day,
                    half=1,
                    ray=subj.house_ray,
                    location_type="errand",
                    summary=f"[Заявление: {v.name}] Подозревает {subj.name} в пропаже свечей; назначена проверка кладовой",
                    is_lie=False,
                )
                if not any(f.fact_id == fact.fact_id for f in self.state.facts):
                    self.state.facts.append(fact)
                reply = "Ордер оформлен. Ночью загляните в его кладовую — посмотрите, что там припрятано."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                if subj:
                    subj.player_relation = clamp(subj.player_relation + 4)
                reply = "Ну и ладно, будем сами за своим хозяйством глядеть."
                emo = "neutral"

        else:
            if accept and subj:
                v.player_relation = clamp(v.player_relation + 7)
                subj.player_relation = clamp(subj.player_relation - 6)
                self.state.village_anger = max(0, self.state.village_anger - 2)
                fact = StatementFact(
                    fact_id=f"inc_sig_{inc.incident_id}",
                    speaker_id=v.char_id,
                    subject_id=subj.char_id,
                    day=night_day,
                    half=1,
                    ray=subj.house_ray,
                    location_type="errand",
                    summary=f"[Жалоба: {v.name}] Заметил(а) {subj.name} возле сараев в 1-ю пол. ночи",
                    is_lie=False,
                )
                if not any(f.fact_id == fact.fact_id for f in self.state.facts):
                    self.state.facts.append(fact)
                reply = "Расписку поставил(а). Надеюсь, найдёте, куда добро из посёлка уплывает."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                if subj:
                    subj.player_relation = clamp(subj.player_relation + 4)
                reply = "Ну и ладно, будем сами за своим хозяйством глядеть."
                emo = "neutral"

        self.bus.publish("INCIDENT_RESOLVED", incident_id=inc.incident_id, accepted=accept)
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
        return True

    def ask_about_self(self, v: Character) -> None:
        if v.unlocked_bg_stage < 1:
            v.unlocked_bg_stage = 1
            if v.bio not in v.background_notes:
                v.background_notes.append(v.bio)
            if v.player_relation >= -15:
                v.player_relation = clamp(v.player_relation + 6)
            self.bus.publish("SHOW_DIALOGUE", text=v.bio, emotion="neutral")
            return
        if v.player_relation >= 25:
            reply = "Я про свою жизнь уже всё рассказал(а) в прошлый раз, начальник. Спрашивай по делу."
            emo = "happy"
        elif v.player_relation <= -15:
            reply = "Анкету мою ты уже знаешь. Задавай вопросы по протоколу и не тяни время."
            emo = "angry"
        else:
            reply = "Мы уже знакомились, товарищ уполномоченный. Моя биография в деле давно подшита."
            emo = "neutral"
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)

    def talk_heart_to_heart(self, v: Character) -> bool:
        close_ids = set(v.friend_ids) | ({v.love_id} if v.love_id else set())
        harmed_close = any(
            self.state.characters[cid].name in self.state.unjustified_victims
            for cid in close_ids
            if cid in self.state.characters
        )
        if harmed_close or (v.intimidated_day > 0 and v.intimidated_day >= self.state.day - 1):
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="После вашего нажима и расправ у меня душа к таким беседам не лежит. Спрашивайте по протоколу.",
                emotion="angry",
            )
            return True

        story = PERSONAL_STORIES.get(v.char_id)
        if not story:
            self.bus.publish("SHOW_DIALOGUE", text="Не о чем мне с тобой по душам говорить, начальник.", emotion="neutral")
            return False

        if v.last_soul_talk_day == self.state.day:
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="Мы уже сегодня поговорили по-человечески. Служба ждёт — продолжим в следующую смену.",
                emotion="neutral",
            )
            return True

        v.last_soul_talk_day = self.state.day
        if v.player_relation >= -10:
            v.player_relation = clamp(v.player_relation + 8)

        if v.player_relation < 15:
            reply = (
                "Рано мы с тобой душу нараспашку выворачиваем, товарищ уполномоченный. "
                "Делом докажи, что человек справедливый — тогда и поговорим по-человечески."
            )
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="neutral")
            return True

        if v.unlocked_bg_stage < 2:
            v.unlocked_bg_stage = 2
            stage2_txt = story["stage_2"]
            tip_txt = story["gromov_tip"]
            if stage2_txt not in v.background_notes:
                v.background_notes.append(stage2_txt)
            note_entry = f"[{v.name}] {tip_txt}"
            if note_entry not in self.state.gromov_notes:
                self.state.gromov_notes.append(note_entry)
            reply = f"{stage2_txt}\n\n{tip_txt}"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
            return True

        if v.player_relation >= 40 and v.unlocked_bg_stage < 3:
            v.unlocked_bg_stage = 3
            stage3_txt = story["stage_3"]
            if stage3_txt not in v.background_notes:
                v.background_notes.append(stage3_txt)
            v.shared_sin = True
            self.state.revealed_sins.add(v.char_id)
            sin_entry = f"Личная тайна ({v.name}): {v.secret}"
            if sin_entry not in v.background_notes:
                v.background_notes.append(sin_entry)
            self.bus.publish("SHOW_DIALOGUE", text=stage3_txt, emotion="happy")
            return True

        if v.layer2_faction == "psycho" and v.player_relation >= 65 and not v.psycho_revealed:
            v.psycho_revealed = True
            self.state.psycho_contact_unlocked = True
            reply = (
                "Послушай меня, начальник... я ведь никому в этой деревне не верю. "
                "Но ты — другой. У меня под половицей обрез припрятан. Если поймёшь, кто здесь "
                "людей травит, а закон бессилен — скажи мне вечером, я уберу тварь до рассвета."
            )
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="afraid")
            return True

        extracted = self.extract_insight_to_notebook(v, tag="По дружбе")
        if extracted:
            subj_name, half_num, loc_lbl = extracted
            reply = f"Да чего ещё рассказывать... Раз уж по-свойски: в {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
            return True

        reply = "Спасибо, что зашёл поговорить как человек, а не как начальник. Береги себя в этом посёлке."
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
        return True

    def extract_insight_to_notebook(
        self, speaker: Character, tag: str = "Инсайд"
    ) -> Optional[Tuple[str, int, str]]:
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

    def try_emit_cover_or_slander(self, speaker: Character) -> Optional[str]:
        night_day = max(0, self.state.day - 1)

        close_ids = ([speaker.love_id] if speaker.love_id else []) + list(speaker.friend_ids)
        for cid in close_ids:
            peer = self.state.characters.get(cid)
            if not peer or not peer.alive or peer.exiled or peer.in_kpz:
                continue
            if peer.char_id in self.state.proven_cult_ids:
                continue
            for half in (1, 2):
                sched = peer.last_night_schedule.get(half)
                if sched and sched[1] not in ("home", "kpz", "dead"):
                    fid = f"cover_{speaker.char_id}_{peer.char_id}_d{night_day}_h{half}"
                    if any(f.fact_id == fid for f in self.state.facts):
                        continue
                    self.state.facts.append(
                        StatementFact(
                            fact_id=fid,
                            speaker_id=speaker.char_id,
                            subject_id=peer.char_id,
                            day=night_day,
                            half=half,
                            ray=peer.house_ray,
                            location_type="home",
                            summary=f"[Порука: {speaker.name}] Уверяет, что в {half}-ю пол. ночи {peer.name} сидел(а) дома",
                            is_lie=True,
                        )
                    )
                    return f"Ручаюсь за своего человека: в {half}-ю пол. ночи {peer.name} точно никуда со двора не выходил(а)."

        for eid in speaker.enemy_ids:
            enemy = self.state.characters.get(eid)
            if not enemy or not enemy.alive or enemy.exiled or enemy.in_kpz:
                continue
            fid = f"slander_{speaker.char_id}_{enemy.char_id}_d{night_day}_h1"
            if any(f.fact_id == fid for f in self.state.facts):
                continue
            self.state.facts.append(
                StatementFact(
                    fact_id=fid,
                    speaker_id=speaker.char_id,
                    subject_id=enemy.char_id,
                    day=night_day,
                    half=1,
                    ray=1 if enemy.house_ray != 1 else 3,
                    location_type="sighting",
                    summary=f"[Навет: {speaker.name}] Твердит, что в 1-ю пол. ночи {enemy.name} шёл в сторону лесной просеки",
                    is_lie=(enemy.layer2_faction != "cult"),
                )
            )
            return f"Не верьте вы этому типу — {enemy.name} по ночам точно к лесной просеке шляется, я сам(а) силуэт видел(а)!"

        return None

    def ask_night_whereabouts(self, v: Character, half: int = 1) -> None:
        prof = VOICE_PROFILES.get(v.char_id, VOICE_PROFILES["chairman"])
        night_day = max(0, self.state.day - 1)

        actual = v.last_night_schedule.get(half)
        if actual and actual[1] in ("visit", "errand") and v.player_relation >= 25 and v.layer2_faction != "cult":
            ray, loc_type, label = actual
            reply = f"Скрывать нечего: в {half}-ю половину ночи я был(а) — {label.lower()}."
            is_lie = False
            fact_summary = f"[{v.name}] Показания за {half}-ю пол. ночи: {label}"
        else:
            tpl = random.choice(prof["alibi"])
            reply = format_line(tpl, half=half, place_loc=v.home_locative)
            ray = v.house_ray
            loc_type = "home"
            is_lie = bool(actual and actual[1] != "home")
            fact_summary = f"[{v.name}] Утверждает: в {half}-ю пол. ночи был(а) {v.home_locative}"

        fact = StatementFact(
            fact_id=f"alibi_{v.char_id}_d{night_day}_h{half}",
            speaker_id=v.char_id,
            subject_id=v.char_id,
            day=night_day,
            half=half,
            ray=ray,
            location_type=loc_type,
            summary=fact_summary,
            is_lie=is_lie,
        )
        if not any(f.fact_id == fact.fact_id for f in self.state.facts):
            self.state.facts.append(fact)

        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="neutral")

    def ask_about_sightings(self, v: Character) -> None:
        dom_f = get_dominant_faction(self.state)
        if dom_f and is_faction_hostile(self.state, dom_f) and v.layer1_faction == dom_f and v.player_relation < 25:
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="После того как вы пошли против наших на Совете, помогать вам по-соседски я не стану. Сперва сгладьте конфликт.",
                emotion="angry",
            )
            return
        if v.player_relation < 10:
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="Не в тех мы отношениях, чтобы я по соседям доносы собирал. Уважьте сперва по-человечески.",
                emotion="angry",
            )
            return

        extracted = self.extract_insight_to_notebook(v, tag="Свидетель")
        if extracted:
            subj_name, half_num, loc_lbl = extracted
            prof = VOICE_PROFILES.get(v.char_id, VOICE_PROFILES["chairman"])
            reply = format_line(
                random.choice(prof["witness_intro"]),
                target=subj_name, half=half_num, location=loc_lbl,
            )
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
            return

        cover_or_slander = self.try_emit_cover_or_slander(v)
        if cover_or_slander:
            self.bus.publish("SHOW_DIALOGUE", text=cover_or_slander, emotion="neutral")
            return

        self.bus.publish("SHOW_DIALOGUE", text="Ничего подозрительного в ту ночь мимо моего двора не проходило.", emotion="neutral")

    def apply_tactic(self, v: Character, tactic: str, extra: Optional[str] = None) -> bool:
        ok, code = evaluate_tactic(self.state, v, tactic, extra=extra)
        base_reply, base_emo = TACTIC_RESPONSES.get(code, ("...", "neutral"))
        reply, emo = get_tactic_reply(v.char_id, code, base_reply, base_emo)

        if tactic == "flirt" and ok:
            if code == "flirt_success":
                pool = FEMALE_FLIRT_REPLIES.get(v.char_id)
                if pool:
                    reply = random.choice(pool)
                    emo = "happy"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo, tactic_ok=ok, code=code)
            return ok

        if ok and tactic == "blackmail":
            reply, emo = self.clue_service.build_blackmail_payload(v, extra)
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo, tactic_ok=ok, code=code)
            return True

        if ok:
            extracted = self.extract_insight_to_notebook(v, tag="Допрос")
            if extracted:
                subj_name, half_num, loc_lbl = extracted
                reply = f"{reply} В {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
            elif tactic in ("force", "bluff"):
                outing_leak = self.clue_service.crack_real_night_outing(v, tag="Допрос")
                if outing_leak:
                    reply = f"{reply} {outing_leak}"
                elif not v.has_key and v.bravery <= 5:
                    v.has_key = True
                    reply = f"{reply} Забирай запасной ключ от моего дома — проверь сам, мне скрывать нечего!"
                else:
                    v.shared_sin = True
                    self.state.revealed_sins.add(v.char_id)
                    sin_entry = f"Признание ({v.name}): {v.secret}"
                    if sin_entry not in v.background_notes:
                        v.background_notes.append(sin_entry)
                    reply = f"{reply} Ладно, каюсь — вот мой грех: {v.secret}"

        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo, tactic_ok=ok, code=code)
        return ok

    def chat_or_specialist(self, v: Character) -> bool:
        if v.intimidated_by_cult:
            if not hasattr(v, "memory_flags") or v.memory_flags is None:
                v.memory_flags = []
            ok_reassure, reason_or_msg = can_overcome_intimidation(self.state, v)
            pledge_key = f"reassure_pledge:{v.char_id}"
            if pledge_key not in v.memory_flags:
                v.memory_flags.append(pledge_key)
                v.player_relation = clamp(v.player_relation + 5)
                shift_composure(v, +5)

            if ok_reassure:
                v.intimidated_by_cult = False
                v.player_relation = clamp(v.player_relation + 8)
                shift_composure(v, +12)
                extracted = self.extract_insight_to_notebook(v, tag="Запуганный свидетель")
                if extracted:
                    subj_name, half_num, loc_lbl = extracted
                    msg = (
                        f"Раз ты на деле показал(а), что не отступишь... Слушай: "
                        f"в {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
                    )
                else:
                    msg = "Вижу, за тобой сила и дело, товарищ следователь. Выдохнул(а) — не стану больше молчать!"
                self.bus.publish("SHOW_DIALOGUE", text=msg, emotion="happy")
                return True
            self.bus.publish("SHOW_DIALOGUE", text=reason_or_msg, emotion="afraid")
            return True

        spec_traits = [k for k, info in CULT_TRAIT_CATALOG.items() if info["specialist"] == v.char_id]
        if spec_traits and v.player_relation >= 15:
            t_code = spec_traits[0]
            info = CULT_TRAIT_CATALOG[t_code]
            ray_map = {1: "в западной стороне", 2: "в северной стороне", 3: "на восточной окраине"}
            cult_bearer = next(
                (
                    c for c in self.state.characters.values()
                    if c.alive and not c.exiled and c.cult_trait == t_code and c.char_id != v.char_id
                    and f"spec:{t_code}:{c.char_id}" not in self.state.specialist_hints_found
                ),
                None,
            )
            decoy_bearer = next(
                (
                    c for c in self.state.characters.values()
                    if c.alive and not c.exiled and c.false_lead_trait == t_code and c.char_id != v.char_id
                    and f"spec:{t_code}:{c.char_id}" not in self.state.specialist_hints_found
                ),
                None,
            )
            chosen = cult_bearer or decoy_bearer
            if chosen:
                is_real = (chosen is cult_bearer)
                tpl = info["cult_hint"] if is_real else info["decoy_hint"]
                text = format_line(tpl, target=chosen.name, ray_loc=ray_map.get(chosen.house_ray, "рядом"))
                marker = f"spec:{t_code}:{chosen.char_id}"
                self.state.specialist_hints_found.append(marker)
                note = f"[Наблюдение — {v.name}] {text}"
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
                fact_id = f"spec_{v.char_id}_{chosen.char_id}_d{self.state.day}"
                if not any(f.fact_id == fact_id for f in self.state.facts):
                    self.state.facts.append(
                        StatementFact(
                            fact_id=fact_id,
                            speaker_id=v.char_id,
                            subject_id=chosen.char_id,
                            day=max(0, self.state.day - 1),
                            half=2,
                            ray=chosen.house_ray,
                            location_type="specialist",
                            summary=f"[{v.profession}: {v.name}] {info['label']} — касается {chosen.name}",
                        )
                    )
                self.bus.publish("SHOW_DIALOGUE", text=text, emotion="happy" if is_real else "neutral")
                return True

        if v.last_quip_day != self.state.day:
            v.last_quip_day = self.state.day
            if v.player_relation >= -20:
                v.player_relation = clamp(v.player_relation + 4)
        if not hasattr(v, "memory_flags") or v.memory_flags is None:
            v.memory_flags = []
        used_quips = {f[5:] for f in v.memory_flags if f.startswith("quip:")}
        dom_f = get_dominant_faction(self.state)
        dom_hostile = bool(dom_f and is_faction_hostile(self.state, dom_f))
        q_text, q_emo = get_contextual_quip(
            v.char_id, v.player_relation, v.layer1_faction,
            dom_f, dom_hostile, self.state.day, len(v.background_notes),
            act=getattr(self.state, "act", 1),
            ritual_progress=self.state.ritual_progress,
            used_quips=used_quips,
        )
        q_marker = f"quip:{q_text}"
        if q_marker not in v.memory_flags:
            v.memory_flags.append(q_marker)
        self.bus.publish("SHOW_DIALOGUE", text=q_text, emotion=q_emo)
        return True

    def send_visitor_to_kpz(self, v: Character) -> None:
        v.in_kpz = True
        v.intimidated_day = self.state.day
        v.player_relation = clamp(v.player_relation - 35)
        shift_faction_relation(self.state, v.layer1_faction, -8)
        mark_faction_quarrel(self.state, v, severity=2)
        self.bus.publish("VISITOR_DISMISSED", reason="kpz", char_id=v.char_id)

    def shoot_visitor(self, v: Character) -> bool:
        if not self.state.revolver_drawn or self.state.bullets <= 0:
            return False

        self.state.bullets -= 1
        justified, _reason = can_justify_execution(self.state, v)
        was_cult = (v.layer2_faction == "cult")
        v.alive = False

        if justified and was_cult:
            self.state.village_anger = max(0, self.state.village_anger - 6)
            self.bus.publish(
                "SYSTEM_MSG",
                text=f"Разоблачённый сектант ({v.name}) обезврежен по уликам дела. Патронов: {self.state.bullets}",
            )
        elif not justified:
            self.state.village_anger = min(100, self.state.village_anger + 30)
            self.state.unjustified_victims.append(v.name)
            shift_faction_relation(self.state, v.layer1_faction, -12)
            mark_faction_quarrel(self.state, v, severity=2)
            self.bus.publish(
                "SYSTEM_MSG",
                text=f"Выстрел без улик и суда ({v.name})! Деревня кипит от беспредела. Патронов: {self.state.bullets}",
            )
        else:
            self.state.village_anger = min(100, self.state.village_anger + 25)
            self.state.unjustified_victims.append(v.name)
            shift_faction_relation(self.state, v.layer1_faction, -12)
            mark_faction_quarrel(self.state, v, severity=2)
            self.bus.publish(
                "SYSTEM_MSG",
                text=f"Трагическая ошибка: {v.name} не был(а) в культе! Патронов: {self.state.bullets}",
            )

        self.bus.publish("REVOLVER_FIRED", target_id=v.char_id, bullets_left=self.state.bullets)
        self.bus.publish("CULTIST_ELIMINATED", char_id=v.char_id, was_cult=was_cult)
        return True
