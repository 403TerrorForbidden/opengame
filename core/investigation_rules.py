import random
from typing import List, Optional, Tuple
from core.council_rules import clamp, mark_faction_quarrel, shift_faction_relation
from core.entities import Character, GameState, StatementFact


def get_ritual_stage_info(progress: int) -> Tuple[int, str]:
    """Возвращает (номер этапа 1..4, название этапа эскалации культа)."""
    if progress < 25:
        return 1, "Тревожные слухи"
    if progress < 50:
        return 2, "Запах гари по ночам"
    if progress < 75:
        return 3, "Смута и подлоги"
    return 4, "Канун Первого Хлеба"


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

    return bool(is_love or is_friend or same_l1 or same_cult)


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
        if target.is_faction_leader or (
            target.bravery >= 9 and target.resilience >= 9 and clue.category != "explicit_cult"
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
        if target.is_faction_leader or (target.intelligence >= 9 and target.resilience >= 9):
            target.player_relation = clamp(target.player_relation - 25)
            mark_faction_quarrel(state, target, severity=1)
            return False, "bluff_failed_genius"
        roll = random.randint(1, 12)
        if roll > target.intelligence:
            target.player_relation = clamp(target.player_relation - 10)
            return True, "bluff_success"
        target.player_relation = clamp(target.player_relation - 15)
        return False, "bluff_failed"

    return False, "unknown_tactic"


def check_facts_contradiction(f1: StatementFact, f2: StatementFact) -> bool:
    if f1.subject_id != f2.subject_id or f1.day != f2.day or f1.half != f2.half:
        return False
    if f1.location_type != f2.location_type:
        return True
    if f1.ray != 0 and f2.ray != 0 and f1.ray != f2.ray:
        return True
    return False


def find_contradiction_pairs_for_char(
    facts: List[StatementFact],
    char_id: str,
) -> List[Tuple[StatementFact, StatementFact]]:
    """Возвращает пары противоречащих записей по конкретному жителю (без спойлера его фракции)."""
    rel = [f for f in facts if f.subject_id == char_id]
    pairs: List[Tuple[StatementFact, StatementFact]] = []
    seen_keys: set[Tuple[int, int]] = set()
    for i in range(len(rel)):
        for j in range(i + 1, len(rel)):
            f1, f2 = rel[i], rel[j]
            if check_facts_contradiction(f1, f2):
                key = (f1.day, f1.half)
                if key not in seen_keys:
                    seen_keys.add(key)
                    pairs.append((f1, f2))
    return pairs


def get_trust_tier_label(relation: int) -> str:
    if relation >= 60:
        return "Свой человек"
    if relation >= 35:
        return "Доверяет"
    if relation >= 15:
        return "Расположен"
    if relation >= -10:
        return "Настороже"
    return "Враждебен"


def is_raid_ready(state: GameState) -> Tuple[bool, str]:
    """Ночной рейд на капище доступен при знании сектора обряда или достаточных уликах."""
    if state.raid_completed:
        return False, "Рейд уже проведён."
    if state.known_cult_site_ray > 0:
        return True, f"Вычислен сектор капища (луч {state.known_cult_site_ray}). Можно выходить на просеку!"
    if len(state.proven_cult_ids) >= 2:
        return True, "Раскрыто достаточно сектантов — пора брать капище штурмом!"
    if state.gromov_chapter >= 4 or state.ritual_progress >= 65:
        return True, "Медлить больше нельзя — пора идти на мельницу по следам Громова!"
    return False, "Вычислите сектор капища (допросами/слежкой) или доведите дело Громова до 4 главы."


def get_raid_allies(state: GameState) -> List[str]:
    """Список союзников, готовых пойти на ночной рейд к просеке."""
    allies: List[str] = []
    ranger = state.characters.get("ranger")
    if ranger and ranger.alive and not ranger.exiled and not ranger.in_kpz and ranger.layer2_faction != "cult" and ranger.player_relation >= 30:
        allies.append("Егерь Игнат (проводник с карабином)")
    vet = state.detectives.get("veteran")
    if vet and vet.alive:
        allies.append("Оперуполномоченный Илья")
    for c in state.characters.values():
        if c.alive and not c.exiled and c.layer2_faction == "psycho" and c.psycho_revealed and c.player_relation >= 65:
            allies.append(f"{c.name} (тайный боец с обрезом)")
            break
    for c in state.characters.values():
        if c.alive and not c.exiled and c.gender == "F" and c.flirt_count >= 3 and c.player_relation >= 60:
            allies.append(f"{c.name} (подстраховка и фонарь)")
            break
    return allies
