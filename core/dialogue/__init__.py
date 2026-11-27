"""Пакет модульного диалогового движка (разбит по ответственности)."""

from core.dialogue.engine import DialogueEngine
from core.dialogue.memory import extract_sighting_fact, nerve_flavor

__all__ = ["DialogueEngine", "extract_sighting_fact", "nerve_flavor"]
