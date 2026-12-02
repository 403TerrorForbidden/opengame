"""Правило доступа к запасному ключу от дома жителя.

Ключ — многоразовый (bool-флаг) и выдаётся только при очень высоком доверии
жителя к следователю. Все точки выдачи в игре обязаны идти через
``grant_key_if_trusted``: одна улыбка или принятая заявка ключ больше не дают.
"""

from __future__ import annotations

from ..models.entities import Character

KEY_RELATION_THRESHOLD = 80


def grant_key_if_trusted(target: Character) -> bool:
    """Выдаёт запасной ключ, если доверие >= KEY_RELATION_THRESHOLD. Idempotent."""
    if target.has_key:
        return False
    if target.player_relation < KEY_RELATION_THRESHOLD:
        return False
    target.has_key = True
    return True
