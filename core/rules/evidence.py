"""
Работа с уликами: передача фракциям, законность применения силы и экспертиза показаний.

Экспертиза — ночной кросс-чек: авторитетные рапорты (следователи, ночной дозор)
сталкиваются со скрытой ложью cult-гения (fact.doubt == 1). Если рапорт не
стыкуется с показанием, показание помечается как опровергнутое (doubt == 2) —
после этого лжец теряет иммунитет к очным ставкам, а запись в блокноте можно
использовать против него.
"""

from ..models.entities import Character, GameState, StatementFact
from .relations import clamp, mark_faction_quarrel, shift_faction_relation
from .key_access import grant_key_if_trusted


def _fact_contradicts_hidden_lie(fact: StatementFact, lie: StatementFact) -> bool:
    """Рапорт (авторитетный факт) против скрытой лжи по тому же субъекту/половине ночи."""
    if (fact.subject_id, fact.day, fact.half) != (lie.subject_id, lie.day, lie.half):
        return False
    if fact.location_type in ("home", "kpz", "dead"):
        return True
    if fact.ray != 0 and lie.ray != 0 and fact.ray != lie.ray:
        return True
    return False


def sweep_false_statements(state: GameState) -> list[str]:
    """
    Вечерний кросс-чек показаний: сверяет авторитетные рапорты со скрытой ложью гения.

    Вызывается один раз за ночь (в начале ночной симуляции). Обрабатываются только
    непроверенные лживые записи (doubt == 1) cult-гения; опровергнутые (doubt == 2)
    пропускаются, чтобы журнал не дублировался.
    """
    from ..dialogue.memory import is_cult_genius, mark_fact_debunked

    logs: list[str] = []
    authorities = set(state.detectives.keys()) | {"patrol"}
    for lie in state.facts:
        if not lie.is_lie or lie.doubt != 1 or lie.location_type != "sighting":
            continue
        speaker = state.characters.get(lie.speaker_id)
        if speaker is None or not is_cult_genius(speaker):
            continue
        contradicted = any(
            _fact_contradicts_hidden_lie(fact, lie)
            for fact in state.facts
            if fact.speaker_id in authorities
        )
        if contradicted and mark_fact_debunked(state, lie.fact_id):
            subject = state.characters.get(lie.subject_id)
            subj_name = subject.name if subject else "житель"
            logs.append(
                f"ЭКСПЕРТИЗА ПОКАЗАНИЙ: рапорты опровергают слова {speaker.name} "
                f"про {subj_name} ({lie.half}-я пол. ночи дня {lie.day}) — показание признано ложным."
            )
    return logs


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
        grant_key_if_trusted(recipient)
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


def can_justify_execution(state: GameState, target: Character) -> tuple[bool, str]:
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