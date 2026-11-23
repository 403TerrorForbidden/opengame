import random
from collections import defaultdict
from typing import Optional, Tuple
from core.entities import Character, Clue, GameState, StatementFact, WindowIncident
from core.event_bus import EventBus
from core.rules import (
    can_justify_execution,
    clamp,
    check_facts_contradiction,
    evaluate_tactic,
    find_contradiction_pairs_for_char,
    get_dominant_faction,
    hand_over_clue,
    is_faction_hostile,
    mark_faction_quarrel,
    shift_faction_relation,
    will_cover_for,
)
from data.dialogue_db import (
    ARCHIVIST_VERIFY_HINT,
    CLUE_INSPECT_RESPONSES,
    CONFRONTATION_REPLIES,
    CULT_TRAIT_CATALOG,
    FEMALE_FLIRT_REPLIES,
    INTIMIDATED_WITNESS_LINES,
    PERSONAL_STORIES,
    TACTIC_RESPONSES,
    VOICE_PROFILES,
    format_line,
    get_contextual_quip,
    get_tactic_reply,
    get_transfer_clue_reply,
    get_unjustified_reaction,
    pick_greeting,
)


class InterrogationController:
    """Контроллер допроса, входящих заявлений и доверительных бесед."""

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
        """Кто может проверять подлинность улик: генетик, библиотекарь или фельдшер."""
        return v.char_id in ("geneticist", "librarian", "paramedic")

    def get_current_incident(self) -> Optional[WindowIncident]:
        v = self.current_visitor
        if not v:
            return None
        return next(
            (inc for inc in self.state.daily_incidents if inc.visitor_id == v.char_id and not inc.resolved),
            None,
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
                self.state.visitor_actions_left = 3
                self.current_visitor = ch

                greeting, emo = self._pick_greeting_no_repeat(ch)
                incident = self.get_current_incident()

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

                elif ch.intimidated_by_cult:
                    greeting = random.choice(INTIMIDATED_WITNESS_LINES)
                    emo = "afraid"

                elif incident is not None:
                    greeting = f"{incident.text}"
                    emo = "angry" if incident.kind == "enemy_accusation" else "neutral"

                elif (
                    ch.layer1_faction == "moonshiners"
                    and ch.layer2_faction != "cult"
                    and ch.player_relation >= 45
                    and random.random() < 0.50
                ):
                    if random.random() < 0.55:
                        self.state.vodka += 1
                        gift_note = "Держи бутылку первача — от меня лично, по дружбе."
                    else:
                        item = random.choice(["Тушёнка", "Книга"])
                        self.state.gifts.append(item)
                        gift_note = f"Вот тебе {item.lower()} — пригодится."
                    greeting = f"{greeting} {gift_note}"
                    emo = "happy"

                elif (
                    self._can_verify(ch)
                    and ch.player_relation >= 15
                    and random.random() < 0.45
                ):
                    greeting = f"{greeting} {ARCHIVIST_VERIFY_HINT}"

                self.bus.publish(
                    "VISITOR_CALLED",
                    char_id=ch.char_id,
                    name=ch.name,
                    text=greeting,
                    emotion=emo,
                    actions_left=self.state.visitor_actions_left,
                    incident=incident,
                )
                return True

        self.current_visitor = None
        self.bus.publish("VISITOR_DISMISSED", reason="queue_empty")
        self.bus.publish("SYSTEM_MSG", text="Список вызовов пуст. Наберите до 6 свидетелей по Телефону или завершите смену.")
        return False

    def resolve_current_incident(self, accept: bool) -> bool:
        """Разрешает входящую жалобу/заявление посетителя (не тратит очки допроса)."""
        v = self.current_visitor
        inc = self.get_current_incident()
        if not v or not inc:
            return False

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
                self.state.village_anger = max(0, self.state.village_anger - 3)
                reply = "Спасибо, товарищ начальник! Вот запасной ключ от моих сеней — осмотрите, если понадобится, только не молчите."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                reply = "Понятно. Значит, самим придётся засов покрепче закрывать."
                emo = "neutral"

        else:  # theft_report / fuel_dispute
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

    def ask_about_self(self) -> None:
        """Бесплатное действие: личность жителя от 1-го лица; первое знакомство слегка теплит контакт (+6)."""
        v = self.current_visitor
        if not v:
            return
        if v.unlocked_bg_stage < 1:
            v.unlocked_bg_stage = 1
            if v.bio not in v.background_notes:
                v.background_notes.append(v.bio)
            if v.player_relation >= -15:
                v.player_relation = clamp(v.player_relation + 6)
        self.bus.publish("SHOW_DIALOGUE", text=v.bio, emotion="neutral")

    def talk_heart_to_heart(self) -> bool:
        """Беседа по душам с суточным лимитом и проверкой обид — раскрытие не даётся за 1 клик."""
        v = self.current_visitor
        if not v or not self._consume_action():
            return False

        # Блокировка при недавнем давлении или бессудной расправе над близким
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

        # Ступень 2: прошлое + зацепка о пропавшем участковом Громове (relation >= 15)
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

        # Ступень 3: сокровенная боль + добровольное признание в бытовом грехе (relation >= 40)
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

        # Особая ступень для Психа (50% шанс существования): при relation >= 65 раскрывает себя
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

        extracted = self._extract_insight_to_notebook(v, tag="По дружбе")
        if extracted:
            subj_name, half_num, loc_lbl = extracted
            reply = f"Да чего ещё рассказывать... Раз уж по-свойски: в {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
            return True

        reply = "Спасибо, что зашёл поговорить как человек, а не как начальник. Береги себя в этом посёлке."
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="happy")
        return True

    def _consume_action(self) -> bool:
        if not self.current_visitor:
            return False
        if self.state.visitor_actions_left <= 0:
            self.bus.publish("SYSTEM_MSG", text="Лимит действий (3/3) исчерпан. Нажмите «Следующий →».")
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

    def _try_emit_cover_or_slander(self, speaker: Character) -> Optional[str]:
        """Друзья/возлюбленные покрывают своих ложным алиби; враги подкидывают навет для проверки в блокноте."""
        night_day = max(0, self.state.day - 1)

        # 1. Круговая порука друзей/возлюбленных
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

        # 2. Предвзятый навет на врага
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

    def ask_night_whereabouts(self, half: int = 1) -> None:
        """Честная сверка с реальным ночным расписанием: мирный визит при доверии не врёт."""
        v = self.current_visitor
        if not v or not self._consume_action():
            return
        prof = VOICE_PROFILES.get(v.char_id, VOICE_PROFILES["chairman"])
        night_day = max(0, self.state.day - 1)

        actual = v.last_night_schedule.get(half)
        if actual and actual[1] == "visit" and v.player_relation >= 25 and v.layer2_faction != "cult":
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

    def ask_about_sightings(self) -> None:
        v = self.current_visitor
        if not v or not self._consume_action():
            return

        if v.player_relation < 10:
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="Не в тех мы отношениях, чтобы я по соседям доносы собирал. Уважьте сперва по-человечески.",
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

        cover_or_slander = self._try_emit_cover_or_slander(v)
        if cover_or_slander:
            self.bus.publish("SHOW_DIALOGUE", text=cover_or_slander, emotion="neutral")
            return

        self.bus.publish("SHOW_DIALOGUE", text="Ничего подозрительного в ту ночь мимо моего двора не проходило.", emotion="neutral")

    def _crack_real_night_outing(self, speaker: Character, tag: str = "Шантаж") -> Optional[str]:
        """Извлекает конкретную проверку чужого ночного алиби (не просто 'проходил мимо'), записывая факт в блокнот."""
        night_day = max(0, self.state.day - 1)
        candidates = [
            c for c in self.state.characters.values()
            if c.alive and not c.exiled and c.char_id != speaker.char_id
            and not will_cover_for(speaker, c, self.state.proven_cult_ids)
        ]
        # Сначала проверяем тех, кто реально ходил на ночные вылазки
        candidates.sort(key=lambda c: 0 if c.layer2_faction == "cult" else 1)
        for c in candidates:
            for half in (1, 2):
                sched = c.last_night_schedule.get(half)
                if not sched or sched[1] in ("home", "kpz", "dead"):
                    continue
                ray, loc_type, label = sched
                fid = f"bm_crack_{speaker.char_id}_{c.char_id}_d{night_day}_h{half}"
                if any(f.fact_id == fid for f in self.state.facts):
                    continue
                dir_word = {1: "западной", 2: "северной", 3: "восточной"}.get(ray, "дальней")
                if loc_type in ("shrine", "bakery", "glade"):
                    detail = f"уходил(а) на {dir_word} просеку с тяжёлым мешком и воском"
                elif loc_type in ("barn", "cellar", "shed"):
                    detail = f"пробирался(лась) к {dir_word} заимке с бидонами — похоже, гнали спирт"
                else:
                    detail = f"был(а) вне дома ({label.lower()})"
                self.state.facts.append(
                    StatementFact(
                        fact_id=fid,
                        speaker_id=speaker.char_id,
                        subject_id=c.char_id,
                        day=night_day,
                        half=half,
                        ray=ray,
                        location_type=loc_type,
                        summary=f"[{tag}: {speaker.name}] Сдал(а) {c.name}: в {half}-ю пол. ночи {detail}",
                    )
                )
                return f"Если проверишь {c.name} за {half}-ю половину ночи — дома его(её) не было: {detail}!"
        return None

    def _build_blackmail_payload(self, v: Character, clue_id: Optional[str]) -> Tuple[str, str]:
        clue = self.state.clues.get(clue_id or "")
        if not clue:
            return TACTIC_RESPONSES["blackmail_success"]

        # 1. Если шантажируем настоящего сектанта
        if v.layer2_faction == "cult":
            if clue.is_planted:
                return (
                    "Не смеши меня этой бумажкой! Посмотри на свежие чернила — эту дрянь подложили буквально вчера, "
                    "и к делу она не пришьётся!",
                    "angry",
                )
            if clue.category == "explicit_cult":
                self.state.proven_cult_ids.add(v.char_id)

            # Выясняем точку сбора и зацепку по уцелевшим сообщникам
            cult_spot = "лесной просеке"
            cult_ray = 2
            for half in (1, 2):
                sc = v.last_night_schedule.get(half)
                if sc and sc[1] in ("shrine", "bakery", "glade"):
                    cult_ray, _, cult_spot = sc
                    self.state.known_cult_site_ray = cult_ray
                    break

            peers = [
                c for c in self.state.characters.values()
                if c.alive and not c.exiled and c.layer2_faction == "cult" and c.char_id != v.char_id
            ]
            if peers:
                leader = next((p for p in peers if p.is_faction_leader), peers[0])
                faction_rus = {
                    "moonshiners": "связан с компанией самогонщиков",
                    "intelligentsia": "держится кружка местной интеллигенции",
                    "civilian": "ходит тихо, ни к какой компании не прибивался",
                }.get(leader.layer1_faction, "живёт обособленно")
                ray_rus = {1: "в западной части посёлка", 2: "в северной части посёлка", 3: "на восточной окраине"}.get(leader.house_ray, "рядом с центром")
                note_entry = (
                    f"[Показания под нажимом — {v.name}] Собрания ячейки идут здесь: {cult_spot}. "
                    f"Другой участник ({leader.layer2_role}) — {faction_rus}, дом {ray_rus}."
                )
                if note_entry not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note_entry)
                fact_id = f"cult_leak_{v.char_id}_d{self.state.day}"
                if not any(f.fact_id == fact_id for f in self.state.facts):
                    self.state.facts.append(
                        StatementFact(
                            fact_id=fact_id,
                            speaker_id=v.char_id,
                            subject_id=v.char_id,
                            day=max(0, self.state.day - 1),
                            half=1,
                            ray=cult_ray,
                            location_type="shrine",
                            summary=f"[Признание сектанта {v.name}] Точка обряда: {cult_spot}; сообщник {faction_rus} ({ray_rus})",
                        )
                    )
                return (
                    f"Тише, не ори на весь коридор!.. Да, мы собирались ночью — {cult_spot.lower()}. "
                    f"Но главным заправлял не я! Тот, кто держит печь, {faction_rus} и живёт {ray_rus}. Запиши и отпусти!",
                    "afraid",
                )
            return (
                f"Всё, я один остался... Наша точка — {cult_spot.lower()}. Больше в посёлке из наших никого не осталось.",
                "afraid",
            )

        # 2. Если шантажируем мирного жителя или Психа — раскрываем бытовой секрет + конкретную пользу
        v.shared_sin = True
        self.state.revealed_sins.add(v.char_id)
        sin_entry = f"Признание ({v.name}): {v.secret}"
        if sin_entry not in v.background_notes:
            v.background_notes.append(sin_entry)

        if clue.category == "ambiguous_flour":
            prefix = f"Убери бумагу, не губи! Это не обрядовая мука: {v.secret}"
        elif clue.category == "clan_secret":
            prefix = f"Чёрт с тобой, знаешь уже... Да, у нас свои дела: {v.secret}"
        else:
            prefix = f"Ладно, только в район рапорт не отправляй! Вот вся правда про меня: {v.secret}"

        outing_leak = self._crack_real_night_outing(v, tag="Выдано при шантаже")
        if outing_leak:
            return f"{prefix}\n\nНо я не зря глазами смотрю: {outing_leak}", "afraid"

        if not v.has_key:
            v.has_key = True
            return (
                f"{prefix}\n\nНа вот запасной ключ от моей избы — посмотри хоть сейчас, "
                f"ничего к лесным обрядам у меня нет!",
                "afraid",
            )

        self.state.vodka += 1
        return (
            f"{prefix}\n\nДержи бутылку чистой — только положи эту бумагу обратно в стол и забудь.",
            "afraid",
        )

    def apply_tactic(self, tactic: str, extra: Optional[str] = None) -> bool:
        v = self.current_visitor
        if not v or not self._consume_action():
            return False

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
            reply, emo = self._build_blackmail_payload(v, extra)
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo, tactic_ok=ok, code=code)
            return True

        if ok:
            extracted = self._extract_insight_to_notebook(v, tag="Допрос")
            if extracted:
                subj_name, half_num, loc_lbl = extracted
                reply = f"{reply} В {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
            elif tactic in ("force", "bluff"):
                outing_leak = self._crack_real_night_outing(v, tag="Допрос")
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

    def show_or_give_clue(self, clue_id: str, transfer: bool = False) -> None:
        v = self.current_visitor
        clue = self.state.clues.get(clue_id)
        if not v or not clue or not self._consume_action():
            return

        if self._can_verify(v) and not transfer:
            verdict = True if v.layer2_faction == "cult" else (not clue.is_planted)
            clue.verified_by_archivist = verdict
            clue.examined = True
            msg = (
                "Я проверил(а) бумагу и следы: материал подлинный, следы давние. Можете приобщать к делу."
                if verdict else
                "Товарищ начальник, это грубая фальшивка! Улику подбросили совсем недавно — не позорьтесь с ней на Совете."
            )
            self.bus.publish("SHOW_DIALOGUE", text=msg, emotion="neutral")
            return

        if transfer:
            victim = self.state.characters.get(clue.target_id)
            v_name = victim.name if victim else "соседа"
            code = hand_over_clue(self.state, v, clue_id)
            reply, emo = get_transfer_clue_reply(v.layer1_faction, v_name, code)
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
            return

        clue.examined = True
        if clue.target_id == v.char_id:
            if clue.category == "explicit_cult":
                if not clue.is_planted:
                    self.state.proven_cult_ids.add(v.char_id)
                reply, emo = CLUE_INSPECT_RESPONSES["self_cult"]
            elif clue.category == "ambiguous_flour":
                reply, emo = CLUE_INSPECT_RESPONSES["self_flour"]
                if v.bravery <= 5 or v.player_relation >= 30:
                    outing = self._crack_real_night_outing(v, tag="Оправдание")
                    if outing:
                        reply = f"{reply} Зато точно знаю: {outing}"
            elif clue.category == "contradiction":
                if v.layer2_faction == "cult":
                    reply = (
                        "Ну перепутал время, с кем не бывает! Вышел на пять минут засов на воротах проверить — "
                        "и сразу в журнал писать?!"
                    )
                    emo = "afraid"
                else:
                    v.shared_sin = True
                    self.state.revealed_sins.add(v.char_id)
                    night_day = max(0, self.state.day - 1)
                    admitted = []
                    for half in (1, 2):
                        sc = v.last_night_schedule.get(half)
                        if sc and sc[1] not in ("home", "kpz", "dead"):
                            ray, ltype, lbl = sc
                            admitted.append(f"в {half}-ю пол. ночи был(а) — {lbl.lower()}")
                            fid = f"confess_{v.char_id}_d{night_day}_h{half}"
                            if not any(f.fact_id == fid for f in self.state.facts):
                                self.state.facts.append(
                                    StatementFact(
                                        fact_id=fid, speaker_id=v.char_id, subject_id=v.char_id,
                                        day=night_day, half=half, ray=ray, location_type=ltype,
                                        summary=f"[Сознался {v.name}] Реально в {half}-ю пол. ночи: {lbl}",
                                    )
                                )
                    where_txt = "; ".join(admitted) if admitted else "выходил по хозяйству"
                    reply = f"Ладно, поймал(а)... На самом деле я {where_txt}. Грех за мной простой: {v.secret}"
                    emo = "afraid"
            else:
                reply, emo = CLUE_INSPECT_RESPONSES["self_other"]
                if clue.category == "ambiguous_book":
                    v.shared_sin = True
                    self.state.revealed_sins.add(v.char_id)
                    reply = f"{reply} Признаюсь только в одном: {v.secret}"
                outing = self._crack_real_night_outing(v, tag="Признание")
                if outing:
                    reply = f"{reply} {outing}"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
            return

        is_close = (v.love_id == clue.target_id) or (clue.target_id in v.friend_ids)
        reply, emo = CLUE_INSPECT_RESPONSES["close_person" if is_close else "outsider"]
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)

    def send_visitor_to_kpz(self) -> None:
        v = self.current_visitor
        if not v:
            return
        v.in_kpz = True
        v.intimidated_day = self.state.day
        v.player_relation = clamp(v.player_relation - 35)
        shift_faction_relation(self.state, v.layer1_faction, -8)
        mark_faction_quarrel(self.state, v, severity=2)
        self.current_visitor = None
        self.bus.publish("VISITOR_DISMISSED", reason="kpz", char_id=v.char_id)

    def shoot_visitor(self) -> bool:
        v = self.current_visitor
        if not v or not self.state.revolver_drawn or self.state.bullets <= 0:
            return False

        self.state.bullets -= 1
        justified, _reason = can_justify_execution(self.state, v)
        was_cult = (v.layer2_faction == "cult")
        v.alive = False
        self.current_visitor = None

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

    def chat_or_specialist(self) -> bool:
        """Живая беседа или профессиональное наблюдение специалиста (без траты хода 1 раз в день, либо обычная реплика)."""
        v = self.current_visitor
        if not v:
            return False

        # Успокоение запуганного культом свидетеля
        if v.intimidated_by_cult:
            if v.player_relation >= 10:
                v.intimidated_by_cult = False
                v.player_relation = clamp(v.player_relation + 8)
                extracted = self._extract_insight_to_notebook(v, tag="Запуганный свидетель")
                if extracted:
                    subj_name, half_num, loc_lbl = extracted
                    msg = (
                        f"Ладно, начальник, верю — не бросишь нас... Раз уж поклялся защитить: "
                        f"в {half_num}-ю пол. ночи {subj_name} {loc_lbl}."
                    )
                else:
                    msg = "Спасибо за твёрдое слово, товарищ следователь. Выдохнул(а) — не стану я перед ними прогибаться!"
                self.bus.publish("SHOW_DIALOGUE", text=msg, emotion="happy")
                return True
            self.bus.publish(
                "SHOW_DIALOGUE",
                text="Нет, начальник... Пока я не уверен(а), что ты нас реально прикроешь, я лишнего слова вслух не скажу.",
                emotion="afraid",
            )
            return True

        # Профессиональная подсказка специалиста по наблюдаемым приметам
        spec_traits = [k for k, info in CULT_TRAIT_CATALOG.items() if info["specialist"] == v.char_id]
        if spec_traits and v.player_relation >= 15:
            t_code = spec_traits[0]
            info = CULT_TRAIT_CATALOG[t_code]
            ray_map = {1: "в западной стороне", 2: "в северной стороне", 3: "на восточной окраине"}
            # Приоритетно проверяем живых носителей культовой приметы, которых ещё не выдавали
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

        # Живая бытовая и политическая реакция персонажа
        if v.last_quip_day != self.state.day:
            v.last_quip_day = self.state.day
            if v.player_relation >= -20:
                v.player_relation = clamp(v.player_relation + 4)
        dom_f = get_dominant_faction(self.state)
        dom_hostile = bool(dom_f and is_faction_hostile(self.state, dom_f))
        q_text, q_emo = get_contextual_quip(
            v.char_id, v.player_relation, v.layer1_faction,
            dom_f, dom_hostile, self.state.day, len(v.background_notes),
        )
        self.bus.publish("SHOW_DIALOGUE", text=q_text, emotion=q_emo)
        return True

    def confront_with_fact(self, fact_id: str) -> bool:
        """Прямая очная ставка прямо у окошка по выбранному факту из дела."""
        v = self.current_visitor
        fact = next((f for f in self.state.facts if f.fact_id == fact_id), None)
        if not v or not fact or not self._consume_action():
            return False

        pairs = find_contradiction_pairs_for_char(self.state.facts, v.char_id)
        matched_pair = next((p for p in pairs if p[0].fact_id == fact_id or p[1].fact_id == fact_id), None)
        if not matched_pair and fact.subject_id == v.char_id:
            # Проверим, противоречит ли выбранный факт любой другой записи по этому жителю
            for other in self.state.facts:
                if other.fact_id != fact.fact_id and check_facts_contradiction(fact, other):
                    matched_pair = (fact, other)
                    break

        if matched_pair:
            f1, f2 = matched_pair
            self.state.contradiction_targets.add(v.char_id)
            clue_id = f"contradiction_{v.char_id}_d{self.state.day}_h{f1.half}"
            if clue_id not in self.state.clues:
                self.state.clues[clue_id] = Clue(
                    clue_id=clue_id,
                    target_id=v.char_id,
                    category="contradiction",
                    title=f"Очная ставка: нестыковка ({v.name})",
                    description=f"«{f1.summary}» против «{f2.summary}».",
                    inspect_detail="Зафиксировано лично у окошка дежурной части.",
                    discovered_by_player=True,
                )

            if v.layer2_faction == "cult":
                v.player_relation = clamp(v.player_relation - 22)
                # При повторной нестыковке или высокой силе доказательств сектант проговаривается о секторе обряда
                cult_ray = 0
                for h in (1, 2):
                    sc = v.last_night_schedule.get(h)
                    if sc and sc[1] in ("shrine", "bakery", "glade"):
                        cult_ray = sc[0]
                        break
                if cult_ray > 0:
                    self.state.known_cult_site_ray = cult_ray
                if v.char_id in self.state.proven_cult_ids or len(pairs) >= 2:
                    reply = random.choice(CONFRONTATION_REPLIES["cult_cracked"])
                    self.state.proven_cult_ids.add(v.char_id)
                else:
                    reply = random.choice(CONFRONTATION_REPLIES["cult_nervous"])
                self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="afraid")
                return True

            # Невиновный раскалывается в своём бытовом секрете, очищает себя и выдаёт реальный ночной выход соседа!
            v.shared_sin = True
            v.cleared_by_alibi = True
            self.state.revealed_sins.add(v.char_id)
            sin_entry = f"Алиби подтверждено ({v.name}): {v.secret}"
            if sin_entry not in v.background_notes:
                v.background_notes.append(sin_entry)
            reply = format_line(random.choice(CONFRONTATION_REPLIES["peaceful_cleared"]), secret=v.secret)
            outing = self._crack_real_night_outing(v, tag="Очная ставка")
            if outing:
                reply = f"{reply}\n\nЗато видел кое-что поважнее: {outing}"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="afraid")
            return True

        # Одиночный факт без готовой пары нестыковки — живая реакция по содержанию
        if fact.subject_id == v.char_id:
            if v.layer2_faction == "cult":
                v.player_relation = clamp(v.player_relation - 10)
                self.bus.publish(
                    "SHOW_DIALOGUE",
                    text="Одной этой записки мало, начальник! Мало ли кто что наговорил в темноте — докажи сначала!",
                    emotion="angry",
                )
            else:
                self.bus.publish(
                    "SHOW_DIALOGUE",
                    text="Да, я этого и не скрываю особо — проверь хоть по времени, хоть по соседям, ничего страшного за мной нет.",
                    emotion="neutral",
                )
            return True

        self.bus.publish(
            "SHOW_DIALOGUE",
            text="Зачем ты мне чужую фамилию в лицо тычешь? Меня в ту сторону не приплетай!",
            emotion="angry",
        )
        return True

