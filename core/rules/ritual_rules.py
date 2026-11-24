"""Этапы эскалации культа."""

from typing import Tuple


def get_ritual_stage_info(progress: int) -> Tuple[int, str]:
    """Возвращает (номер этапа 1..4, название этапа эскалации культа)."""
    if progress < 25:
        return 1, "Тревожные слухи"
    if progress < 50:
        return 2, "Запах гари по ночам"
    if progress < 75:
        return 3, "Смута и подлоги"
    return 4, "Канун Первого Хлеба"
