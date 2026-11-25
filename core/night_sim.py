"""Ночная симуляция: стабильный фасад над тематическими модулями.

Публичные имена сохранены для контроллеров, UI и тестов. Детали разложены по
``core.night.world``, ``core.night.incidents``, ``core.night.phase`` и другим
модулям ночного цикла.
"""

from core.night.incidents import generate_daily_incidents
from core.night.phase import resolve_night_phase
from core.night.world import (
    CULT_LOCATIONS,
    DIRECTION_NAMES,
    INTEL_LOCATIONS,
    INTEL_SPECIAL_LOC,
    MOONSHINE_LOCATIONS,
)

__all__ = [
    "CULT_LOCATIONS",
    "DIRECTION_NAMES",
    "INTEL_LOCATIONS",
    "INTEL_SPECIAL_LOC",
    "MOONSHINE_LOCATIONS",
    "generate_daily_incidents",
    "resolve_night_phase",
]
