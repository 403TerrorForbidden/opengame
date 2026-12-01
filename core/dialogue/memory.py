"""
Вспомогательные функции памяти визита, нервного тона и извлечения свидетельств.

Здесь же живут три сценарные механики:
- дезинформация cult-гения: когда ему нечего доложить, он с вероятностью
  подбрасывает правдоподобно ложное показание против мирного жителя
  (fact.is_lie=True, fact.doubt=1 — метка скрыта от игрока до экспертизы);
- псих-шёпот: сломанный Псих на нервах выдаёт полунамёк на культиста
  (никогда — на Главу Культа);
- стадии нажима: чем чаще давишь на культиста, тем заметнее его сдержанность
  (гений непроницаем, младший может обмолвиться).
"""

import random

from core.models.entities import Character, GameState, StatementFact
from core.rules import shift_composure, update_nerve_state, will_cover_for
from core.content.dialogues import NERVE_MODIFIER_LINES
from core.content.dialogues.topics import pick_silence_line

GENIUS_ROLE = "Глава Культа"
_DIRECTIONS = {1: "на запад", 2: "на север", 3: "на восток"}
_DISINFO_CHANCE = 0.45


def is_cult_genius(char: Character) -> bool:
    return char.layer2_faction == "cult" and char.layer2_role == GENIUS_ROLE


def nerve_flavor(char: Character) -> str:
    nerve = update_nerve_state(char)
    if nerve == "calm":
        return ""
    if nerve == "cracked" and random.random() < 0.25:
        return pick_silence_line(nerve)
    pool = NERVE_MODIFIER_LINES.get(nerve, [])
    if not pool:
        return ""
    return f"({random.choice(pool)})"


def _bump_pressure(visitor: Character) -> int:
    flags = ensure_memory_flags(visitor)
    for i, flag in enumerate(flags):
        if flag.startswith("press_total="):
            try:
                n = int(flag.split("=", 1)[1]) + 1
            except ValueError:
                n = 1
            flags[i] = f"press_total={n}"
            return n
    flags.append("press_total=1")
    return 1


def register_pressure(visitor: Character) -> str | None:
    """
    Стадии нажима: повторные жёсткие допросы давят на культиста, сдержанность трещит.

    Гений непроницаем на любой стадии (механика роли). Средний брат отвечает
    с паузами, младший на высоких стадиях может осечься. Возвращает атмосферную
    строку или None; имён и фракций не раскрывает.
    """
    if visitor.layer2_faction != "cult":
        return None
    n = _bump_pressure(visitor)
    if n < 3:
        return None
    if is_cult_genius(visitor):
        return "(Пауза — и безупречный, почти скучающий ответ.)"
    if visitor.layer2_role == "Младший брат" and n >= 5:
        nerve = update_nerve_state(visitor)
        if nerve in ("shaken", "cracked"):
            shift_composure(visitor, -4)
            return "(Собеседник осекается на полуслове и зачем-то вытирает лад о фартук.)"
    if n >= 6:
        return "(Ответ идёт слишком гладко — как заученный наизусть.)"
    return pick_silence_line(update_nerve_state(visitor))


def ensure_memory_flags(visitor: Character) -> list[str]:
    if not hasattr(visitor, "memory_flags") or visitor.memory_flags is None:
        visitor.memory_flags = []
    return visitor.memory_flags


def find_close_in_trouble(state: GameState, visitor: Character) -> Character | None:
    close_ids = list(visitor.friend_ids) + ([visitor.love_id] if visitor.love_id else [])
    for cid in close_ids:
        peer = state.characters.get(cid)
        if peer and (not peer.alive or peer.exiled or peer.in_kpz):
            return peer
    return None


def extract_sighting_fact(state: GameState, speaker: Character, tag: str) -> str | None:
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
    if is_cult_genius(speaker):
        return _genius_disinfo_fact(state, speaker, tag)
    return None


def _genius_disinfo_fact(state: GameState, speaker: Character, tag: str) -> str | None:
    if random.random() >= _DISINFO_CHANCE:
        return None
    day = max(0, state.day - 1)
    half = random.randint(1, 2)
    suspects = [
        c
        for c in state.characters.values()
        if c.layer2_faction != "cult"
        and c.char_id != speaker.char_id
        and c.alive
        and not c.exiled
        and not c.in_kpz
    ]
    if not suspects:
        return None
    target = random.choice(suspects)
    ray = target.house_ray or random.randint(1, 3)
    label = f"выходил(а) со двора {_DIRECTIONS.get(ray, 'в сторону леса')}"
    fid = f"disinfo_{speaker.char_id}_{target.char_id}_d{day}_h{half}"
    if any(f.fact_id == fid for f in state.facts):
        return None
    state.facts.append(
        StatementFact(
            fact_id=fid,
            speaker_id=speaker.char_id,
            subject_id=target.char_id,
            day=day,
            half=half,
            ray=ray,
            location_type="sighting",
            summary=f"[{tag}: {speaker.name}] В {half}-ю пол. ночи {target.name} {label}",
            is_lie=True,
            doubt=1,
        )
    )
    return f"В {half}-ю пол. ночи {target.name} {label}."


def psycho_whisper(state: GameState, psycho: Character) -> str | None:
    if psycho.layer2_faction != "psycho" or not psycho.alive:
        return None
    if psycho.composure > 70 and psycho.nerve_state == "calm":
        return None
    flags = ensure_memory_flags(psycho)
    key = f"psycho_whisper_d{state.day}"
    if key in flags:
        return None
    cultists = [
        c
        for c in state.characters.values()
        if c.layer2_faction == "cult" and c.alive and not is_cult_genius(c)
    ]
    if not cultists:
        return None
    flags.append(key)
    psycho.psychic_visits = getattr(psycho, "psychic_visits", 0) + 1
    shift_composure(psycho, -8)
    target = random.choice(cultists)
    return (
        f"«{target.name}... {target.name} пахнет свечками и сырой землёй. "
        "Вы чувствуете? Оно у него из-под ногтей печёт.»"
    )


def mark_fact_debunked(state: GameState, fact_id: str) -> bool:
    for f in state.facts:
        if f.fact_id == fact_id:
            f.doubt = 2
            f.is_lie = True
            return True
    return False