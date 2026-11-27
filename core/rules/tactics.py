"""Тактики допроса: подкуп, подарки, флирт, давление, шантаж и блеф."""

import random

from ..models.entities import Character, GameState
from .relations import clamp, mark_faction_quarrel, shift_composure, shift_faction_relation


def evaluate_tactic(
    state: GameState,
    target: Character,
    tactic: str,
    extra: str | None = None,
) -> tuple[bool, str]:
    nerve = getattr(target, "nerve_state", "calm")
    nerve_bonus = {"calm": 0, "tense": 1, "shaken": 3, "cracked": 5}.get(nerve, 0)

    if tactic == "bribe_vodka":
        if state.vodka <= 0:
            return False, "no_vodka"
        if target.layer1_faction == "moonshiners":
            target.player_relation = clamp(target.player_relation - 12)
            shift_composure(target, -6)
            return False, "bribe_moonshiner_offended"
        if target.last_gift_day == state.day:
            return False, "gift_already_today"
        if target.greed >= 4:
            state.vodka -= 1
            target.last_gift_day = state.day
            gain = 12 + (target.greed // 2)
            target.player_relation = clamp(target.player_relation + gain)
            shift_composure(target, +8)
            shift_faction_relation(state, target.layer1_faction, +4)
            if target.player_relation >= 45 and not target.has_key:
                target.has_key = True
                return True, "bribe_success_with_key"
            return True, "bribe_success"
        target.player_relation = clamp(target.player_relation - 6)
        return False, "bribe_refused"

    if tactic == "gift":
        if not extra or extra not in state.gifts:
            return False, "no_gift"
        if target.last_gift_day == state.day:
            return False, "gift_already_today"
        state.gifts.remove(extra)
        target.last_gift_day = state.day
        gain = 14 + (target.greed // 2)
        target.player_relation = clamp(target.player_relation + gain)
        shift_composure(target, +10)
        shift_faction_relation(state, target.layer1_faction, +5)
        if target.player_relation >= 45 and not target.has_key:
            target.has_key = True
            return True, "gift_success_with_key"
        return True, "gift_success"

    if tactic == "flirt":
        if target.gender != "F":
            target.player_relation = clamp(target.player_relation - 6)
            return False, "flirt_unavailable"
        if target.player_relation < -10:
            target.player_relation = clamp(target.player_relation - 8)
            return False, "flirt_rejected"
        if target.love_id is not None and target.player_relation < 35:
            return False, "flirt_taken"
        if target.last_flirt_day == state.day:
            return False, "flirt_already_today"
        if target.flirtability >= 3:
            target.last_flirt_day = state.day
            target.flirt_count += 1
            target.player_relation = clamp(target.player_relation + 9)
            shift_composure(target, +6)
            if target.flirt_count >= 3 and target.player_relation >= 60:
                return True, "flirt_hayloft_unlocked"
            return True, "flirt_success"
        target.player_relation = clamp(target.player_relation - 6)
        return False, "flirt_rejected"

    if tactic == "force":
        gun_bonus = 3 if state.revolver_drawn else 0
        pressure = 6 + gun_bonus + nerve_bonus + random.randint(1, 4)
        defense = target.bravery + (target.resilience // 3)
        target.player_relation = clamp(target.player_relation - 18)
        target.intimidated_day = state.day
        shift_composure(target, -24 if state.revolver_drawn else -18)
        shift_faction_relation(state, target.layer1_faction, -6)
        mark_faction_quarrel(state, target, severity=1)
        state.village_anger = min(100, state.village_anger + 5)
        if pressure >= defense:
            return True, "force_success"
        return False, "force_failed"

    if tactic == "blackmail":
        clue = state.clues.get(extra or "")
        if not clue or not clue.discovered_by_player or clue.target_id != target.char_id:
            return False, "no_clue"
        target.intimidated_day = state.day
        shift_composure(target, -26 if clue.category == "explicit_cult" else -20)
        if target.is_faction_leader or (
            target.bravery >= 9
            and target.resilience >= 9
            and clue.category != "explicit_cult"
            and nerve not in ("shaken", "cracked")
        ):
            target.player_relation = clamp(target.player_relation - 40)
            shift_faction_relation(state, target.layer1_faction, -12)
            mark_faction_quarrel(state, target, severity=2)
            state.village_anger = min(100, state.village_anger + 12)
            return False, "blackmail_backfired"
        target.player_relation = clamp(target.player_relation - 15)
        mark_faction_quarrel(state, target, severity=1)
        return True, "blackmail_success"

    if tactic == "bluff":
        if target.is_faction_leader or (
            target.intelligence >= 9
            and target.resilience >= 9
            and nerve not in ("shaken", "cracked")
        ):
            target.player_relation = clamp(target.player_relation - 25)
            shift_composure(target, -6)
            mark_faction_quarrel(state, target, severity=1)
            return False, "bluff_failed_genius"
        roll = random.randint(1, 12) + nerve_bonus
        if roll > target.intelligence:
            target.player_relation = clamp(target.player_relation - 10)
            shift_composure(target, -16)
            return True, "bluff_success"
        target.player_relation = clamp(target.player_relation - 15)
        shift_composure(target, -5)
        return False, "bluff_failed"

    return False, "unknown_tactic"
