"""Работа с уликами: передача фракциям и законность применения силы."""

from typing import Tuple

from ..models.entities import Character, GameState
from .relations import clamp, mark_faction_quarrel, shift_faction_relation


def hand_over_clue(state: GameState, recipient: Character, clue_id: str) -> str:
    clue = state.clues.get(clue_id)
    if not clue or not clue.discovered_by_player:
        return "invalid_clue"

    victim = state.characters.get(clue.target_id)
    if not victim:
        return "invalid_clue"

    del state.clues[clue_id]

    if recipient.char_id == victim.char_id:
        recipient.player_relation = clamp(recipient.player_relation + 22)
        recipient.has_key = True
        return "returned_to_owner"

    faction_names = {
        "moonshiners": "Самогонщики",
        "intelligentsia": "Интеллигенция",
    }

    if recipient.layer1_faction != "civilian":
        rec_f = recipient.layer1_faction
        # Улика НА СВОЕГО ЖЕ соклановца не даёт рычага против других и вызывает раздражение
        if rec_f == victim.layer1_faction:
            recipient.player_relation = clamp(recipient.player_relation - 14)
            shift_faction_relation(state, rec_f, -10)
            state.faction_influence[rec_f] = max(0, state.faction_influence.get(rec_f, 0) - 8)
            mark_faction_quarrel(state, recipient, severity=2)
            return "backfired_own_clan"

        # Улика НА ДРУГОГО (соперника или нейтрала) — фракция использует её как шантаж для захвата Совета!
        rival_f = "intelligentsia" if rec_f == "moonshiners" else "moonshiners"
        gain = 24 if victim.layer1_faction != "civilian" else 18
        state.faction_influence[rec_f] = min(100, state.faction_influence.get(rec_f, 0) + gain)
        if victim.layer1_faction == rival_f:
            state.faction_influence[rival_f] = max(0, state.faction_influence.get(rival_f, 0) - 10)
        state.coerced_ids.add(victim.char_id)
        victim.player_relation = clamp(victim.player_relation - 14)
        recipient.player_relation = clamp(recipient.player_relation + 20)
        shift_faction_relation(state, rec_f, +12)
        fname = faction_names.get(rec_f, rec_f)
        note = f"{fname} прижали {victim.name} переданной уликой ({clue.title[:36]})."
        if note not in state.council_leverage_notes:
            state.council_leverage_notes.append(note)
        return "given_to_rival_clan"

    recipient.player_relation = clamp(recipient.player_relation + 8)
    return "given_to_civilian"


def can_justify_execution(state: GameState, target: Character) -> Tuple[bool, str]:
    """Закрывает эксплойт «отстрела наугад»: выстрел законен только при наличии веских доказательств."""
    if target.char_id in state.proven_cult_ids:
        return True, "proven_cult"

    has_verified_explicit = any(
        cl.discovered_by_player
        and cl.target_id == target.char_id
        and cl.category == "explicit_cult"
        and not cl.is_planted
        and cl.verified_by_archivist is not False
        for cl in state.clues.values()
    )
    if has_verified_explicit:
        return True, "direct_evidence"

    if state.ritual_progress >= 75 and target.char_id in state.contradiction_targets:
        return True, "emergency_contradiction"

    return False, "no_legal_grounds"
