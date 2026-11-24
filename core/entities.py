"""Совместимый фасад над моделями данных.

Реальный код живёт в ``core.models.entities``. Файл сохранён как стабильная
точка входа для существующих импортов ``from core.entities import ...``.
"""

from core.models.entities import *  # noqa: F401, F403

__all__ = [
    "AnonymousNote",
    "Character",
    "Clue",
    "DetectiveAgent",
    "DialogueChoice",
    "DialogueTopic",
    "DialogueTurn",
    "GameState",
    "Lead",
    "Sighting",
    "StatementFact",
    "WindowIncident",
]
