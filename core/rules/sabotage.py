"""
Саботаж культистов: «выжигание» записей блокнота после ночи на сеновале
и целенаправленный саботаж последнего культиста-гения ближе к концу игры.
"""

import random

from core.gender import gender_form
from core.models.entities import Character, GameState, StatementFact


def burn_random_facts(state: GameState, count: int, exclude_subject: str = "") -> list[str]:
    """
    Помечает до count обычных записей протокола как «выжженные» (compromised).
    Выжженные записи больше не сверяются и не участвуют в очных ставках.
    Возвращает строки для утреннего отчёта.
    """
    candidates = [
        f
        for f in state.facts
        if not getattr(f, "compromised", False)
        and f.doubt != 2
        and (not exclude_subject or f.subject_id != exclude_subject)
    ]
    if not candidates:
        return []
    random.shuffle(candidates)
    burned: list[str] = []
    for fact in candidates[:count]:
        fact.compromised = True
        burned.append(f"Запись протокола испорчена: «{fact.summary}»")
    return burned


def bed_partner_night_effects(state: GameState) -> list[str]:
    """
    Итоги ночи на сеновале: если партнёрша — неразоблачённая культистка,
    часть записей блокнота за ночь «выгорает» (перечёркнута/обожжена).
    """
    partner: Character | None = state.characters.get(getattr(state, "last_hayloft_partner_id", ""))
    if partner is None or partner.layer2_faction != "cult":
        return []
    if partner.char_id in state.proven_cult_ids:
        return []
    lines = burn_random_facts(state, count=random.choice((1, 2)), exclude_subject=partner.char_id)
    if lines:
        lines.insert(
            0,
            f"Утром ты находишь страницы блокнота обожжёнными — кто-то держал их у печи. "
            f"{partner.name} нынче на рассвете "
            f"{gender_form(partner, 'был', 'была')} не в духе...",
        )
    return lines


def last_cultist_sabotage(state: GameState) -> list[str]:
    """
    Саботаж последнего культиста-гения: если из культа остался один разумный (глава,
    intelligence 7+), он активнее работает против следствия ближе к концу игры —
    портит записи и подбрасывает ложный след.
    """
    alive_cult = [
        c
        for c in state.characters.values()
        if c.alive and not c.exiled and c.layer2_faction == "cult"
    ]
    if len(alive_cult) != 1:
        return []
    genius = alive_cult[0]
    if int(getattr(genius, "intelligence", 5) or 5) < 7:
        return []
    if genius.char_id in state.proven_cult_ids:
        return []
    if state.day < 5 and state.ritual_progress < 55:
        return []
    if random.random() > 0.65:
        return []

    lines: list[str] = []
    burned = burn_random_facts(state, count=1)
    if burned:
        lines.append("[Саботаж] " + burned[0])

    # ложный след: невиновный жилец «замечен» у сарая
    innocents = [
        c
        for c in state.characters.values()
        if c.alive
        and not c.exiled
        and c.char_id != genius.char_id
        and c.layer2_faction != "cult"
        and c.char_id not in state.proven_cult_ids
    ]
    if innocents and random.random() < 0.45:
        victim = random.choice(innocents)
        half = random.choice((1, 2))
        fid = f"false_lead_{victim.char_id}_d{state.day}"
        if not any(f.fact_id == fid for f in state.facts):
            state.facts.append(
                StatementFact(
                    fact_id=fid,
                    speaker_id="anonymous",
                    subject_id=victim.char_id,
                    day=state.day,
                    half=half,
                    ray=victim.house_ray,
                    location_type="shed",
                    summary=(
                        f"[Чей-то шёпот у стола] В {half}-ю пол. ночи у дальнего сарая "
                        f"зафиксирована подозрительная активность; дом {victim.name} "
                        "в это время пустовал"
                    ),
                    is_lie=True,
                )
            )
            lines.append(
                f"[Саботаж] В участке кто-то растрёпал слух: {victim.name} видели ночью у сарая. "
                "Пахнет подставой — или удачной находкой."
            )
    if lines:
        lines.insert(
            0,
            f"Кажется, враг не сидит сложа руки: в кабинете что-то сдвинуто, "
            "пахнет печной золой.",
        )
    return lines
