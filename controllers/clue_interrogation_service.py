import random

from core.entities import Character, Clue, GameState, StatementFact
from core.event_bus import EventBus
from core.rules import (
    check_facts_contradiction,
    clamp,
    find_contradiction_pairs_for_char,
    hand_over_clue,
    shift_composure,
    will_cover_for,
)
from data.dialogue_db import (
    CLUE_INSPECT_RESPONSES,
    CONFRONTATION_REPLIES,
    TACTIC_RESPONSES,
    format_line,
    get_transfer_clue_reply,
)


class ClueInterrogationService:
    """Сервис работы с вещдоками, шантажом, экспертизой и очной ставкой у окошка."""

    def __init__(self, bus: EventBus, state: GameState):
        self.bus = bus
        self.state = state

    @staticmethod
    def can_verify(v: Character) -> bool:
        """Кто может проверять подлинность улик по флагу способности персонажа."""
        return bool(v.can_verify_clues)

    def crack_real_night_outing(self, speaker: Character, tag: str = "Шантаж") -> str | None:
        """Извлекает конкретную проверку чужого ночного алиби, записывая факт в блокнот."""
        night_day = max(0, self.state.day - 1)
        candidates = [
            c
            for c in self.state.characters.values()
            if c.alive
            and not c.exiled
            and c.char_id != speaker.char_id
            and not will_cover_for(speaker, c, self.state.proven_cult_ids)
        ]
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
                    detail = (
                        f"пробирался(лась) к {dir_word} заимке с бидонами — похоже, гнали спирт"
                    )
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

    def build_blackmail_payload(self, v: Character, clue_id: str | None) -> tuple[str, str]:
        clue = self.state.clues.get(clue_id or "")
        if not clue:
            return TACTIC_RESPONSES["blackmail_success"]

        if not hasattr(v, "memory_flags") or v.memory_flags is None:
            v.memory_flags = []
        bm_flag = f"blackmailed_clue:{clue.clue_id}"
        if bm_flag in v.memory_flags:
            return (
                "Вы эту бумагу уже досуха выжали, начальник! Больше мне ни добавить, ни откупиться нечем.",
                "angry" if v.player_relation < 0 else "afraid",
            )
        v.memory_flags.append(bm_flag)

        if v.layer2_faction == "cult":
            if clue.is_planted:
                return (
                    "Не смеши меня этой бумажкой! Посмотри на свежие чернила — эту дрянь подложили буквально вчера, "
                    "и к делу она не пришьётся!",
                    "angry",
                )
            if clue.category != "explicit_cult":
                return (
                    "Косвенной бумагой ты меня не прижмёшь, начальник! Без прямого доказательства я по просекам "
                    "не сознаюсь — мало ли у кого в сарае мешок муки или тетрадь завалялась.",
                    "angry",
                )
            self.state.proven_cult_ids.add(v.char_id)

            cult_spot = "лесной просеке"
            cult_ray = 2
            for half in (1, 2):
                sc = v.last_night_schedule.get(half)
                if sc and sc[1] in ("shrine", "bakery", "glade"):
                    cult_ray, _, cult_spot = sc
                    self.state.known_cult_site_ray = cult_ray
                    break

            peers = [
                c
                for c in self.state.characters.values()
                if c.alive
                and not c.exiled
                and c.layer2_faction == "cult"
                and c.char_id != v.char_id
            ]
            if peers:
                leader = next((p for p in peers if p.is_faction_leader), peers[0])
                faction_rus = {
                    "moonshiners": "связан с компанией самогонщиков",
                    "intelligentsia": "держится кружка местной интеллигенции",
                    "civilian": "ходит тихо, ни к какой компании не прибивался",
                }.get(leader.layer1_faction, "живёт обособленно")
                ray_rus = {
                    1: "в западной части посёлка",
                    2: "в северной части посёлка",
                    3: "на восточной окраине",
                }.get(leader.house_ray, "рядом с центром")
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
            prefix = (
                f"Ладно, только в район рапорт не отправляй! Вот вся правда про меня: {v.secret}"
            )

        outing_leak = self.crack_real_night_outing(v, tag="Выдано при шантаже")
        if outing_leak:
            return f"{prefix}\n\nНо я не зря глазами смотрю: {outing_leak}", "afraid"

        if not v.has_key:
            v.has_key = True
            return (
                f"{prefix}\n\nНа вот запасной ключ от моей избы — посмотри хоть сейчас, "
                f"ничего к лесным обрядам у меня нет!",
                "afraid",
            )

        if "blackmail_vodka_given" not in v.memory_flags:
            v.memory_flags.append("blackmail_vodka_given")
            self.state.vodka += 1
            return (
                f"{prefix}\n\nДержи бутылку чистой — только положи эту бумагу обратно в стол и забудь.",
                "afraid",
            )
        return (
            f"{prefix}\n\nБольше мне отдать нечего, начальник — и так уже всё выложил(а).",
            "afraid",
        )

    def show_or_give_clue(self, v: Character, clue_id: str, transfer: bool = False) -> None:
        clue = self.state.clues.get(clue_id)
        if not clue:
            return

        if self.can_verify(v) and not transfer:
            verdict = True if v.layer2_faction == "cult" else (not clue.is_planted)
            clue.verified_by_archivist = verdict
            clue.examined = True
            if not verdict:
                victim = self.state.characters.get(clue.target_id)
                v_name = victim.name if victim else "жителя"
                note = f"[Экспертиза подброса] Улика против {v_name} ({clue.title}) — подделка со свежими чернилами; подкинул Глава Культа."
                if note not in self.state.gromov_notes:
                    self.state.gromov_notes.append(note)
            msg = (
                "Я проверил(а) бумагу и следы: материал подлинный, следы давние. Можете приобщать к делу."
                if verdict
                else "Товарищ начальник, это грубая фальшивка! Улику подбросили совсем недавно — почерк и свежие чернила выдают инсценировку."
            )
            self.bus.publish("SHOW_DIALOGUE", text=msg, emotion="neutral" if verdict else "afraid")
            return

        if transfer:
            victim = self.state.characters.get(clue.target_id)
            v_name = victim.name if victim else "соседа"
            code = hand_over_clue(self.state, v, clue_id)
            reply, emo = get_transfer_clue_reply(v.layer1_faction, v_name, code)
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
            return

        clue.examined = True
        if not hasattr(v, "memory_flags") or v.memory_flags is None:
            v.memory_flags = []
        shown_flag = f"shown_clue:{clue_id}"
        already_shown = shown_flag in v.memory_flags
        if not already_shown:
            v.memory_flags.append(shown_flag)

        if clue.target_id == v.char_id:
            if already_shown:
                self.bus.publish(
                    "SHOW_DIALOGUE",
                    text="Вы мне эту же бумагу уже тыкали в лицо, начальник. Нового к сказанному не добавлю.",
                    emotion="angry",
                )
                return
            if clue.category == "explicit_cult":
                shift_composure(v, -28)
                if not clue.is_planted:
                    self.state.proven_cult_ids.add(v.char_id)
                reply, emo = CLUE_INSPECT_RESPONSES["self_cult"]
            elif clue.category == "ambiguous_flour":
                shift_composure(v, -12)
                reply, emo = CLUE_INSPECT_RESPONSES["self_flour"]
                if v.bravery <= 5 or v.player_relation >= 30:
                    outing = self.crack_real_night_outing(v, tag="Оправдание")
                    if outing:
                        reply = f"{reply} Зато точно знаю: {outing}"
            elif clue.category == "contradiction":
                shift_composure(v, -22)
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
                                        fact_id=fid,
                                        speaker_id=v.char_id,
                                        subject_id=v.char_id,
                                        day=night_day,
                                        half=half,
                                        ray=ray,
                                        location_type=ltype,
                                        summary=f"[Сознался {v.name}] Реально в {half}-ю пол. ночи: {lbl}",
                                    )
                                )
                    where_txt = "; ".join(admitted) if admitted else "выходил по хозяйству"
                    reply = f"Ладно, поймал(а)... На самом деле я {where_txt}. Грех за мной простой: {v.secret}"
                    emo = "afraid"
            else:
                shift_composure(v, -10)
                reply, emo = CLUE_INSPECT_RESPONSES["self_other"]
                if clue.category == "ambiguous_book":
                    v.shared_sin = True
                    self.state.revealed_sins.add(v.char_id)
                    reply = f"{reply} Признаюсь только в одном: {v.secret}"
                outing = self.crack_real_night_outing(v, tag="Признание")
                if outing:
                    reply = f"{reply} {outing}"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)
            return

        if (
            clue.is_planted
            and clue.verified_by_archivist is False
            and v.layer2_role == "Глава Культа"
            and not already_shown
        ):
            shift_composure(v, -22)
            self.bus.publish(
                "SHOW_DIALOGUE",
                text=(
                    "Откуда у вас эта экспертиза?! Я... понятия не имею, кто таскает по избам свежие чернила! "
                    "Уберите это со стола, вы тратите время следствия!"
                ),
                emotion="afraid",
            )
            return

        is_close = (v.love_id == clue.target_id) or (clue.target_id in v.friend_ids)
        reply, emo = CLUE_INSPECT_RESPONSES["close_person" if is_close else "outsider"]
        self.bus.publish("SHOW_DIALOGUE", text=reply, emotion=emo)

    def confront_with_fact(self, v: Character, fact_id: str) -> bool:
        fact = next((f for f in self.state.facts if f.fact_id == fact_id), None)
        if not fact:
            return False

        pairs = find_contradiction_pairs_for_char(self.state.facts, v.char_id, self.state.characters)
        matched_pair = next(
            (p for p in pairs if p[0].fact_id == fact_id or p[1].fact_id == fact_id), None
        )
        if not matched_pair and fact.subject_id == v.char_id:
            for other in self.state.facts:
                if other.fact_id != fact.fact_id and check_facts_contradiction(fact, other):
                    matched_pair = (fact, other)
                    break

        if matched_pair:
            f1, f2 = matched_pair
            if not hasattr(v, "memory_flags") or v.memory_flags is None:
                v.memory_flags = []
            conf_flag = f"confronted:{f1.day}:{f1.half}"
            already_confronted = conf_flag in v.memory_flags
            if not already_confronted:
                v.memory_flags.append(conf_flag)
                shift_composure(v, -26)
            else:
                self.bus.publish(
                    "SHOW_DIALOGUE",
                    text="Мы эту нестыковку по ночному времени уже разбирали! Не надо гонять одно и то же по кругу.",
                    emotion="angry" if v.layer2_faction == "cult" else "afraid",
                )
                return True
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
                    day=self.state.day,
                )

            if v.layer2_faction == "cult":
                v.player_relation = clamp(v.player_relation - 22)
                cult_ray = 0
                for h in (1, 2):
                    sc = v.last_night_schedule.get(h)
                    if sc and sc[1] in ("shrine", "bakery", "glade"):
                        cult_ray = sc[0]
                        break
                if (
                    v.char_id in self.state.proven_cult_ids
                    or len(pairs) >= 2
                    or v.nerve_state == "cracked"
                ):
                    if cult_ray > 0:
                        self.state.known_cult_site_ray = cult_ray
                    reply = random.choice(CONFRONTATION_REPLIES["cult_cracked"])
                    self.state.proven_cult_ids.add(v.char_id)
                else:
                    reply = random.choice(CONFRONTATION_REPLIES["cult_nervous"])
                self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="afraid")
                return True

            v.shared_sin = True
            v.cleared_by_alibi = True
            self.state.revealed_sins.add(v.char_id)
            sin_entry = f"Алиби подтверждено ({v.name}): {v.secret}"
            if sin_entry not in v.background_notes:
                v.background_notes.append(sin_entry)
            reply = format_line(
                random.choice(CONFRONTATION_REPLIES["peaceful_cleared"]), secret=v.secret
            )
            outing = self.crack_real_night_outing(v, tag="Очная ставка")
            if outing:
                reply = f"{reply}\n\nЗато видел кое-что поважнее: {outing}"
            self.bus.publish("SHOW_DIALOGUE", text=reply, emotion="afraid")
            return True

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
