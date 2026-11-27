"""Вспомогательные функции памяти визита, нервного тона и извлечения свидетельств."""

import random
from typing import List, Optional

from core.models.entities import Character, GameState, StatementFact
from core.rules import update_nerve_state, will_cover_for
from data.dialogues import NERVE_MODIFIER_LINES


def nerve_flavor(char: Character) -> str:
    nerve = update_nerve_state(char)
    if nerve == "calm":
        return ""
    pool = NERVE_MODIFIER_LINES.get(nerve, [])
    if not pool:
        return ""
    return f"({random.choice(pool)})"


def extract_sighting_fact(state: GameState, speaker: Character, tag: str) -> Optional[str]:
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


def ensure_memory_flags(visitor: Character) -> List[str]:
    if not hasattr(visitor, "memory_flags") or visitor.memory_flags is None:
        visitor.memory_flags = []
    return visitor.memory_flags


def find_close_in_trouble(state: GameState, visitor: Character) -> Optional[Character]:
    close_ids = list(visitor.friend_ids) + ([visitor.love_id] if visitor.love_id else [])
    for cid in close_ids:
        peer = state.characters.get(cid)
        if peer and (not peer.alive or peer.exiled or peer.in_kpz):
            return peer
    return None
