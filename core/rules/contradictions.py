"""
Противоречия в показаниях: проверка пары фактов и поиск нестыковок по жителю.

Показания cult-гения (layer2_role "Глава Культа") исключены из очных ставок:
его дезинформация вскрывается только экспертизой (fact.doubt == 2).
"""

from ..models.entities import Character, StatementFact

GENIUS_ROLE = "Глава Культа"


def is_cult_genius(char: Character) -> bool:
    return char.layer2_faction == "cult" and char.layer2_role == GENIUS_ROLE


def genius_speaker_ids(characters: dict[str, Character]) -> set[str]:
    return {cid for cid, c in characters.items() if is_cult_genius(c)}


def check_facts_contradiction(f1: StatementFact, f2: StatementFact) -> bool:
    if f1.subject_id != f2.subject_id or f1.day != f2.day or f1.half != f2.half:
        return False
    if f1.location_type != f2.location_type:
        return True
    if f1.ray != 0 and f2.ray != 0 and f1.ray != f2.ray:
        return True
    return False


def find_contradiction_pairs_for_char(
    facts: list[StatementFact],
    char_id: str,
    characters: dict[str, Character] | None = None,
) -> list[tuple[StatementFact, StatementFact]]:
    """
    Возвращает пары противоречащих записей по конкретному жителю (без спойлера его фракции).

    characters — опционально; если передан, показания cult-гения не участвуют
    в очных ставках (поймать его можно только экспертизой).
    """
    rel = [f for f in facts if f.subject_id == char_id]
    if characters:
        immune = genius_speaker_ids(characters)
        rel = [f for f in rel if f.speaker_id not in immune]
    pairs: list[tuple[StatementFact, StatementFact]] = []
    seen_keys: set[tuple[int, int]] = set()
    for i in range(len(rel)):
        for j in range(i + 1, len(rel)):
            f1, f2 = rel[i], rel[j]
            if check_facts_contradiction(f1, f2):
                key = (f1.day, f1.half)
                if key not in seen_keys:
                    seen_keys.add(key)
                    pairs.append((f1, f2))
    return pairs