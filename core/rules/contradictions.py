"""Противоречия в показаниях: проверка пары фактов и поиск нестыковок по жителю."""

from typing import List, Tuple

from ..models.entities import StatementFact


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
