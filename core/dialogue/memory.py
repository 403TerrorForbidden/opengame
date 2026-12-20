"""
Вспомогательные функции памяти визита, нервного тона и извлечения свидетельств.

Сценарные механики и психология ролей:
- Гений культа: абсолютно хладнокровен, выглядит как рассудительный помощник
  следствия и аккуратно подбрасывает правдоподобную дезинформацию на мирных
  (fact.is_lie=True, fact.doubt=1 — метка скрыта до экспертизы);
- Брат Колобок: держится как нормальный, прагматичный житель;
- Младший брат: тревожный и ведомый — при слабом контакте молчит, но при
  нажиме быстрее остальных теряет выдержку;
- Псих-шёпот: сломанный Псих на нервах выдаёт полунамёк на рядового культиста
  (никогда — на Главу Культа).
"""

import random

from core.models.entities import Character, GameState, StatementFact
from core.rules import shift_composure, update_nerve_state, will_cover_for
from core.content.dialogues import NERVE_MODIFIER_LINES
from core.content.dialogues.topics import pick_silence_line

GENIUS_ROLE = "Глава Культа"
MIDDLE_ROLE = "Брат Колобок"
JUNIOR_ROLE = "Младший брат"

_DIRECTIONS = {1: "на запад", 2: "на север", 3: "на восток"}
_DISINFO_CHANCE = 0.55

_DISINFO_TEMPLATES = [
    ("крутился у колхозного амбара", "крутилась у колхозного амбара"),
    ("нёс тяжёлый мешок в сторону просеки", "несла тяжёлый мешок в сторону просеки"),
    ("стоял у колодца без ведра и оглядывался", "стояла у колодца без ведра и оглядывалась"),
    ("выходил со двора {dir}", "выходила со двора {dir}"),
    ("спешил от конторы в сторону оврага", "спешила от конторы в сторону оврага"),
    ("возился у поленницы уже после отбоя", "возилась у поленницы уже после отбоя"),
]


def is_female(char: Character) -> bool:
    """Безопасно определяет женский пол персонажа по доступным атрибутам модели."""
    if getattr(char, "is_female", False):
        return True
    gender = str(getattr(char, "gender", getattr(char, "sex", ""))).lower().strip()
    return gender in ("f", "female", "ж", "жен", "woman")


def g(char: Character, male: str, female: str) -> str:
    """Возвращает словоформу в нужном роде."""
    return female if is_female(char) else male


def is_cult_genius(char: Character) -> bool:
    return char.layer2_faction == "cult" and char.layer2_role == GENIUS_ROLE


def is_cult_junior(char: Character) -> bool:
    return char.layer2_faction == "cult" and char.layer2_role == JUNIOR_ROLE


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
    Стадии нажима: повторные жёсткие допросы давят на любого жителя.

    Ремарки зависят от выдержки и состояния нервов, а не от метки культа:
    - Младший брат теряет выдержку быстрее обычного жителя;
    - Средний брат и Гений держат удар наравне с крепкими мирными.
    """
    n = _bump_pressure(visitor)
    if n < 3:
        return None

    # Младший брат — не истеричка с порога, но при затяжном прессинге сдаёт быстрее
    if is_cult_junior(visitor) and n >= 4:
        shift_composure(visitor, -5)

    nerve = update_nerve_state(visitor)
    if nerve in ("shaken", "cracked"):
        if n >= 5:
            shift_composure(visitor, -4)
            return "(Собеседник осекается на полуслове и зачем-то вытирает взмокшие ладони о колени.)"
        return pick_silence_line(nerve)

    if n >= 6:
        return "(Ответ идёт слишком ровно — словно слова заранее обдуманы.)"
    if getattr(visitor, "composure", 50) >= 75:
        return "(Короткая пауза — и ровный, сдержанный ответ без лишних эмоций.)"
    return None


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
    direction = _DIRECTIONS.get(ray, "в сторону леса")
    male_tpl, female_tpl = random.choice(_DISINFO_TEMPLATES)
    label = g(target, male_tpl, female_tpl).format(dir=direction)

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
        f"«{target.name}... От {g(target, 'него', 'неё')} воском, горелой мукой и сырой землёй тянет. "
        f"Вы разве не чуете? Будто у печи всю ночь {g(target, 'стоял', 'стояла')}.»"
    )


def mark_fact_debunked(state: GameState, fact_id: str) -> bool:
    for f in state.facts:
        if f.fact_id == fact_id:
            f.doubt = 2
            f.is_lie = True
            return True
    return False
