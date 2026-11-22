import random
from typing import Dict, List, Optional, Tuple
from core.entities import Character, GameState, StatementFact


def clamp(val: int, low: int = -100, high: int = 100) -> int:
    return max(low, min(high, val))


def get_living_residents(state: GameState) -> List[Character]:
    return [c for c in state.characters.values() if c.alive and not c.exiled]


def get_ritual_stage_info(progress: int) -> Tuple[int, str]:
    """Возвращает (номер этапа 1..4, название этапа эскалации культа)."""
    if progress < 25:
        return 1, "Тревожные слухи"
    if progress < 50:
        return 2, "Запах гари по ночам"
    if progress < 75:
        return 3, "Смута и подлоги"
    return 4, "Канун Первого Хлеба"


def shift_faction_relation(state: GameState, faction: str, delta: int) -> None:
    """Меняет отношение клана; при росте дружбы с одной фракцией отношения с конкурирующей падают."""
    if faction == "civilian":
        return

    rival = None
    if faction == "moonshiners":
        rival = "intelligentsia"
    elif faction == "intelligentsia":
        rival = "moonshiners"

    for c in get_living_residents(state):
        if c.layer1_faction == faction:
            c.player_relation = clamp(c.player_relation + delta)
        elif rival and c.layer1_faction == rival and delta > 0:
            c.player_relation = clamp(c.player_relation - max(3, delta // 2))


def will_cover_for(speaker: Character, subject: Character, proven_cult_ids: set[str]) -> bool:
    if speaker.char_id == subject.char_id:
        return True
    if subject.char_id in speaker.enemy_ids:
        return False

    is_love = (speaker.love_id == subject.char_id)
    is_friend = (subject.char_id in speaker.friend_ids)
    same_l1 = (speaker.layer1_faction != "civilian" and speaker.layer1_faction == subject.layer1_faction)
    same_cult = (speaker.layer2_faction == "cult" and subject.layer2_faction == "cult")

    if subject.char_id in proven_cult_ids:
        if is_love and speaker.player_relation < 80:
            return True
        return False

    if is_love or is_friend or same_l1 or same_cult:
        return True
    return False


def check_council_standing(state: GameState) -> Dict[str, object]:
    living = get_living_residents(state)
    total = len(living)
    if total == 0:
        return {"total": 0, "support": 0, "against": 0, "needed": 1, "can_exile": False, "game_over_shame": False}

    needed = (2 * total + 2) // 3
    support = sum(1 for c in living if c.player_relation >= 35)
    against = sum(1 for c in living if c.player_relation <= -35)

    return {
        "total": total,
        "support": support,
        "against": against,
        "needed": needed,
        "can_exile": (support >= needed and not state.council_exile_used),
        "game_over_shame": (against >= needed),
    }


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


def evaluate_tactic(
    state: GameState,
    target: Character,
    tactic: str,
    extra: Optional[str] = None,
) -> Tuple[bool, str]:
    if tactic == "bribe_vodka":
        if state.vodka <= 0:
            return False, "no_vodka"
        if target.layer1_faction == "moonshiners":
            target.player_relation = clamp(target.player_relation - 12)
            return False, "bribe_moonshiner_offended"
        if target.last_gift_day == state.day:
            return False, "gift_already_today"
        if target.greed >= 4:
            state.vodka -= 1
            target.last_gift_day = state.day
            gain = 12 + (target.greed // 2)
            target.player_relation = clamp(target.player_relation + gain)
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
            if target.flirt_count >= 3 and target.player_relation >= 60:
                return True, "flirt_hayloft_unlocked"
            return True, "flirt_success"
        target.player_relation = clamp(target.player_relation - 6)
        return False, "flirt_rejected"

    if tactic == "force":
        gun_bonus = 3 if state.revolver_drawn else 0
        pressure = 6 + gun_bonus + random.randint(1, 4)
        defense = target.bravery + (target.resilience // 3)
        target.player_relation = clamp(target.player_relation - 18)
        target.intimidated_day = state.day
        shift_faction_relation(state, target.layer1_faction, -5)
        state.village_anger = min(100, state.village_anger + 5)
        if pressure >= defense:
            return True, "force_success"
        return False, "force_failed"

    if tactic == "blackmail":
        clue = state.clues.get(extra or "")
        if not clue or not clue.discovered_by_player or clue.target_id != target.char_id:
            return False, "no_clue"
        target.intimidated_day = state.day
        if target.is_faction_leader or (
            target.bravery >= 9 and target.resilience >= 9 and clue.category != "explicit_cult"
        ):
            target.player_relation = clamp(target.player_relation - 40)
            shift_faction_relation(state, target.layer1_faction, -10)
            state.village_anger = min(100, state.village_anger + 12)
            return False, "blackmail_backfired"
        target.player_relation = clamp(target.player_relation - 15)
        return True, "blackmail_success"

    if tactic == "bluff":
        if target.is_faction_leader or (target.intelligence >= 9 and target.resilience >= 9):
            target.player_relation = clamp(target.player_relation - 25)
            return False, "bluff_failed_genius"
        roll = random.randint(1, 12)
        if roll > target.intelligence:
            target.player_relation = clamp(target.player_relation - 10)
            return True, "bluff_success"
        target.player_relation = clamp(target.player_relation - 15)
        return False, "bluff_failed"

    return False, "unknown_tactic"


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

    if recipient.layer1_faction != "civilian" and recipient.layer1_faction == victim.layer1_faction:
        recipient.player_relation = clamp(recipient.player_relation + 18)
        shift_faction_relation(state, recipient.layer1_faction, +10)
        return "helped_victim_clan"

    if recipient.layer1_faction != "civilian" and victim.layer1_faction != "civilian":
        recipient.player_relation = clamp(recipient.player_relation + 20)
        shift_faction_relation(state, recipient.layer1_faction, +12)
        return "given_to_rival_clan"

    recipient.player_relation = clamp(recipient.player_relation + 8)
    return "given_to_civilian"


def check_facts_contradiction(f1: StatementFact, f2: StatementFact) -> bool:
    if f1.subject_id != f2.subject_id or f1.day != f2.day or f1.half != f2.half:
        return False
    if f1.location_type != f2.location_type:
        return True
    if f1.ray != 0 and f2.ray != 0 and f1.ray != f2.ray:
        return True
    return False
