"""Сервис приветствий посетителей у окошка и обработки входящих заявлений/жалоб."""

import random
from collections import defaultdict

from controllers.clue_interrogation_service import ClueInterrogationService
from core.entities import Character, GameState, StatementFact, WindowIncident
from core.event_bus import EventBus
from core.gender import gender_form
from core.rules import clamp
from core.rules.key_access import grant_key_if_trusted
from data.dialogue_db import (
    ARCHIVIST_VERIFY_HINT,
    INTIMIDATED_WITNESS_LINES,
    get_unjustified_reaction,
    pick_greeting,
)


class IncidentService:
    """Формирует приветствия у окошка с учётом контекста и разрешает входящие инциденты."""

    def __init__(self, bus: EventBus, state: GameState, clue_service: ClueInterrogationService):
        self.bus = bus
        self.state = state
        self.clue_service = clue_service
        self._recent_greetings: dict[str, list[str]] = defaultdict(list)

    def pick_greeting_no_repeat(self, ch: Character) -> tuple[str, str]:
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
        self, ch: Character, incident: WindowIncident | None
    ) -> tuple[str, str]:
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
                ch.bravery,
                ch.intelligence,
                ch.greed,
                is_love,
                is_friend,
                is_enemy,
                victim_name,
                speaker=ch,
            )
            return f"{reaction} {greeting}", "angry"

        if ch.intimidated_by_cult:
            return random.choice(INTIMIDATED_WITNESS_LINES), "afraid"

        if incident is not None:
            return f"{incident.text}", (
                "angry" if incident.kind == "enemy_accusation" else "neutral"
            )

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

        if (
            ch.layer2_faction == "psycho"
            and ch.psycho_revealed
            and int(getattr(self.state, "psycho_blackmail_stage", 0)) >= 1
        ):
            return (
                f"{greeting} Помнишь наше ночное дело, начальник? Кровь не смывается... теперь мы в одной упряжке.",
                "afraid" if ch.player_relation < 80 else "neutral",
            )

        ritual = int(getattr(self.state, "ritual_progress", 0))
        if ritual >= 75 and ch.layer2_faction == "cult":
            return (
                f"{greeting} Слышишь, как печь на просеке гудит? Закваска вот-вот поднимется...",
                "happy",
            )
        if ritual >= 55 and ch.layer2_faction != "cult" and random.random() < 0.35:
            return (
                f"{greeting} У коровы утром молоко с кислинкой пошло, и из леса сладким дымом тянет...",
                "afraid",
            )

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
                    half=1,  # было half=2 (в тексте сказано «в сумерках»)
                    ray=1,
                    location_type="sighting",
                    summary=(
                        f"[Заявление: {v.name}] Утверждает, что {subj.name} "
                        f"{gender_form(subj, 'ходил', 'ходила')} с мешком на запад к просеке"
                    ),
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
                got_key = grant_key_if_trusted(v)
                self.state.patrol_boost_ray = inc.target_ray or (v.house_ray or 2)
                self.state.village_anger = max(0, self.state.village_anger - 3)
                reply = f"Спасибо, товарищ начальник! Дозор в секторе {self.state.patrol_boost_ray} лишним не будет."
                if got_key:
                    reply += " Вот запасной ключ от моих сеней — осмотрите, если понадобится."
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
                reply = (
                    f"Ордер оформлен. Ночью загляните в "
                    f"{gender_form(subj, 'его', 'её')} кладовую — посмотрите, что там припрятано."
                )
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                if subj:
                    subj.player_relation = clamp(subj.player_relation + 4)
                reply = "Ну и ладно, будем сами за своим хозяйством глядеть."
                emo = "neutral"

        elif inc.kind == "strange_books":
            if accept and subj:
                v.player_relation = clamp(v.player_relation + 7)
                subj.player_relation = clamp(subj.player_relation - 6)
                fact = StatementFact(
                    fact_id=f"inc_books_{inc.incident_id}",
                    speaker_id=v.char_id,
                    subject_id=subj.char_id,
                    day=night_day,
                    half=2,
                    ray=subj.house_ray,
                    location_type="specialist",  # было "errand" (жалоба про вещи в избе, а не прогулку ночью)
                    summary=(
                        f"[Донос: {v.name}] "
                        f"{gender_form(v, 'Видел', 'Видела')} у {subj.name} старые "
                        "тетрадки 1934 года и восковые свечи в избе"
                    ),
                    is_lie=(subj.layer2_faction != "cult"),
                )

                if not any(f.fact_id == fact.fact_id for f in self.state.facts):
                    self.state.facts.append(fact)
                reply = (
                    f"{gender_form(v, 'Записал', 'Записала')}, товарищ. "
                    "Проверим избу и тетрадки — ночью, тихо."
                )
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                reply = "Как хотите. Только свечи сами себя не зажигают."
                emo = "neutral"

        elif inc.kind == "sweet_taste":
            if accept:
                v.player_relation = clamp(v.player_relation + 6)
                if subj:
                    subj.player_relation = clamp(subj.player_relation - 4)
                self.state.village_anger = max(0, self.state.village_anger - 3)
                reply = "Проверим муку и припасы. А пока — не пейте из чужого ковша."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 4)
                reply = "Привкус, говорите... Ладно, значит, сами разбирались."
                emo = "neutral"

        elif inc.kind == "ash_hands":
            if accept and subj:
                v.player_relation = clamp(v.player_relation + 7)
                subj.player_relation = clamp(subj.player_relation - 8)
                fact = StatementFact(
                    fact_id=f"inc_ash_{inc.incident_id}",
                    speaker_id=v.char_id,
                    subject_id=subj.char_id,
                    day=night_day,
                    half=1,
                    ray=subj.house_ray,
                    location_type="sighting",
                    summary=f"[Заявление: {v.name}] У {subj.name} утром рукава в печёной золе, под ногтями чёрно",
                    is_lie=(subj.layer2_faction != "cult"),
                )
                if not any(f.fact_id == fact.fact_id for f in self.state.facts):
                    self.state.facts.append(fact)
                reply = "Заявление в журнале. Зола золой, а проверим всех, у кого печь не топлена."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 6)
                reply = "Не верите — ваше дело. Когда печь загудит, вспомните мои слова."
                emo = "angry"

        elif inc.kind == "night_baking":
            if accept:
                v.player_relation = clamp(v.player_relation + 7)
                self.state.patrol_boost_ray = inc.target_ray or 2
                self.state.village_anger = max(0, self.state.village_anger - 3)
                reply = f"Дозор у старой мельницы выставлен (луч {self.state.patrol_boost_ray}). Пусть только сунутся."
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                reply = "Значит, гуденье нам не мерещится. Спокойной ночи, начальник."
                emo = "neutral"

        elif inc.kind == "lead_tip":
            from core.night.story_director import discover_lead

            if accept:
                lead = discover_lead(self.state, inc.target_lead_id)
                v.player_relation = clamp(v.player_relation + 6)
                if lead is not None:
                    reply = f"Спасибо на добром слове. Про «{lead.title}» теперь в деле — читайте журнал, товарищ."
                else:
                    reply = (
                        "Спасибо на добром слове. "
                        f"{gender_form(v, 'Записал', 'Записала')} всё, что "
                        f"{gender_form(v, 'знал', 'знала')}."
                    )
                emo = "happy"
            else:
                v.player_relation = clamp(v.player_relation - 5)
                reply = "Слухи так слухи. Только потом не спрашивайте, почему молчали."
                emo = "neutral"

        elif accept and subj:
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
                summary=(
                    f"[Жалоба: {v.name}] "
                    f"{gender_form(v, 'Заметил', 'Заметила')} {subj.name} "
                    "возле сараев в 1-ю пол. ночи"
                ),
                is_lie=False,
            )
            if not any(f.fact_id == fact.fact_id for f in self.state.facts):
                self.state.facts.append(fact)
            reply = (
                f"{gender_form(v, 'Расписку поставил', 'Расписку поставила')}. "
                "Надеюсь, найдёте, куда добро из посёлка уплывает."
            )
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
