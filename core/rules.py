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


def get_faction_members(state: GameState, faction: str) -> List[Character]:
    return [c for c in get_living_residents(state) if c.layer1_faction == faction]


def get_dominant_faction(state: GameState) -> Optional[str]:
    """Возвращает фракцию, захватившую доминирование в Совете (влияние >= 30 и отрыв от конкурента)."""
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_inf = inf.get("moonshiners", 0)
    i_inf = inf.get("intelligentsia", 0)
    if m_inf >= 30 and m_inf >= i_inf + 10:
        return "moonshiners"
    if i_inf >= 30 and i_inf >= m_inf + 10:
        return "intelligentsia"
    return None


def is_faction_hostile(state: GameState, faction: str) -> bool:
    if faction not in ("moonshiners", "intelligentsia"):
        return False
    if getattr(state, "faction_betrayed", {}).get(faction, False):
        return True
    members = get_faction_members(state, faction)
    if not members:
        return False
    avg_rel = sum(c.player_relation for c in members) / len(members)
    leader_hostile = any(c.is_faction_leader and c.player_relation <= -20 for c in members)
    return leader_hostile or avg_rel <= -15


def mark_faction_quarrel(state: GameState, target: Character, severity: int = 1) -> None:
    """Фиксирует ссору/удар по члену фракции; если фракция уже возвышена в Совете — она готовит импичмент."""
    f = target.layer1_faction
    if f not in ("moonshiners", "intelligentsia"):
        return
    if not hasattr(state, "faction_betrayed"):
        state.faction_betrayed = {"moonshiners": False, "intelligentsia": False}
    if severity >= 2 or target.is_faction_leader or target.player_relation <= -25:
        if state.faction_influence.get(f, 0) >= 30:
            state.faction_betrayed[f] = True


def get_council_balance(state: GameState) -> Dict[str, object]:
    """Считает расклад сил в Совете с учётом влияния фракций и прижатых уликами голосов."""
    living = get_living_residents(state)
    total = len(living)
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_inf = inf.get("moonshiners", 0)
    i_inf = inf.get("intelligentsia", 0)
    dominant = get_dominant_faction(state)
    coerced = getattr(state, "coerced_ids", set())

    m_members = [c for c in living if c.layer1_faction == "moonshiners"]
    i_members = [c for c in living if c.layer1_faction == "intelligentsia"]
    c_members = [c for c in living if c.layer1_faction == "civilian"]

    m_power = len(m_members) + (m_inf // 20)
    i_power = len(i_members) + (i_inf // 20)
    if dominant == "moonshiners":
        m_power += sum(1 for c in c_members if c.char_id in coerced)
    elif dominant == "intelligentsia":
        i_power += sum(1 for c in c_members if c.char_id in coerced)

    return {
        "total": total,
        "moonshiners_inf": m_inf,
        "intelligentsia_inf": i_inf,
        "moonshiners_power": m_power,
        "intelligentsia_power": i_power,
        "dominant": dominant,
        "dominant_hostile": bool(dominant and is_faction_hostile(state, dominant)),
        "coerced_count": len([cid for cid in coerced if cid in {c.char_id for c in living}]),
    }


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
        return {
            "total": 0, "support": 0, "against": 0, "needed": 1,
            "can_exile": False, "game_over_shame": False,
            "dominant_faction": None, "ousted_by_faction": None,
        }

    needed = (2 * total + 2) // 3
    support_ids = {c.char_id for c in living if c.player_relation >= 35}
    against_ids = {c.char_id for c in living if c.player_relation <= -35}

    dominant = get_dominant_faction(state)
    ousted_by: Optional[str] = None
    coerced = getattr(state, "coerced_ids", set())

    if dominant:
        hostile = is_faction_hostile(state, dominant)
        dom_inf = state.faction_influence.get(dominant, 0)
        # Прижатые уликами голоса + колеблющиеся тянутся за фракцией, захватившей повестку Совета
        swayed_pool = [
            c for c in living
            if c.layer1_faction == dominant
            or c.char_id in coerced
            or (c.layer1_faction == "civilian" and c.player_relation < 45)
        ]
        if hostile:
            for c in living:
                if c.layer1_faction == dominant or c.char_id in coerced:
                    against_ids.add(c.char_id)
                    support_ids.discard(c.char_id)
            extra_sway = max(1, dom_inf // 15)
            for c in swayed_pool:
                if len(against_ids) >= needed:
                    break
                if extra_sway <= 0:
                    break
                if c.char_id not in against_ids:
                    against_ids.add(c.char_id)
                    support_ids.discard(c.char_id)
                    extra_sway -= 1
            if len(against_ids) >= needed:
                ousted_by = dominant
        else:
            # Союзная доминирующая фракция помогает проталкивать решения Совета за вас
            dom_members = [c for c in living if c.layer1_faction == dominant]
            if dom_members and (sum(c.player_relation for c in dom_members) / len(dom_members)) >= 12:
                for c in living:
                    if c.layer1_faction == dominant or c.char_id in coerced:
                        support_ids.add(c.char_id)
                        against_ids.discard(c.char_id)

    support = len(support_ids)
    against = len(against_ids)

    return {
        "total": total,
        "support": support,
        "against": against,
        "needed": needed,
        "can_exile": (support >= needed and not state.council_exile_used),
        "game_over_shame": (against >= needed),
        "dominant_faction": dominant,
        "ousted_by_faction": ousted_by,
    }


def compute_village_epilogue(state: GameState) -> Tuple[str, str]:
    """Определяет судьбу посёлка «Заря-12» после победы над культом в зависимости от расклада в Совете."""
    dom = get_dominant_faction(state)
    inf = getattr(state, "faction_influence", {"moonshiners": 0, "intelligentsia": 0})
    m_alive = len(get_faction_members(state, "moonshiners"))
    i_alive = len(get_faction_members(state, "intelligentsia"))

    if dom == "intelligentsia" or (dom is None and inf.get("intelligentsia", 0) >= inf.get("moonshiners", 0) + 15 and i_alive >= 2):
        return (
            "СУДЬБА ПОСЁЛКА: СОВЕТ ПОД РУКОЙ ИНТЕЛЛИГЕНЦИИ",
            "После разгрома секты большинство в сельсовете взяла местная интеллигенция. "
            "Отчёты привели в порядок, архив и медпункт отстояли перед районом, а «Зарю-12» оформили "
            "как опытный селекционный пункт. В селе сухо и строго, хоть трактористы и ворчат на новые порядки.",
        )
    if dom == "moonshiners" or (dom is None and inf.get("moonshiners", 0) >= inf.get("intelligentsia", 0) + 15 and m_alive >= 2):
        return (
            "СУДЬБА ПОСЁЛКА: ВОЛЬНИЦА САМОГОНЩИКОВ",
            "Культ выжжен, но реальная власть в Совете перешла к подпольной артели самогонщиков. "
            "На складские недостачи в районе закрыли глаза, по зимнику пошли бочки первача, а новый участковый "
            "живёт по негласному уговору с местными воротилами: в посёлке сытно, но закон теперь свой.",
        )
    return (
        "СУДЬБА ПОСЁЛКА: ХРУПКОЕ РАВНОВЕСИЕ",
        "Ни одна группировка не сумела подмять сельсовет под себя. Зима обещает быть тяжёлой, "
        "но совхоз устоял: поля засеяны, люди поглядывают друг на друга с оглядкой, а спорные вопросы "
        "по-прежнему решаются на общем сходе без диктата одной клики.",
    )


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



def check_facts_contradiction(f1: StatementFact, f2: StatementFact) -> bool:
    if f1.subject_id != f2.subject_id or f1.day != f2.day or f1.half != f2.half:
        return False
    if f1.location_type != f2.location_type:
        return True
    if f1.ray != 0 and f2.ray != 0 and f1.ray != f2.ray:
        return True
    return False


def find_contradiction_pairs_for_char(facts: List[StatementFact], char_id: str) -> List[Tuple[StatementFact, StatementFact]]:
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

