"""Ночная карта посёлка: направления, точки сбора и маршруты."""

from typing import Dict, List, Tuple

DIRECTION_NAMES: Dict[int, str] = {
    1: "на запад",
    2: "на север",
    3: "на восток",
}

CULT_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "shrine", "Капище в чаще на западе"),
    (2, "bakery", "Потайная печь на просеке на севере"),
    (3, "glade", "Сгоревшая мельница у болота на востоке"),
]

MOONSHINE_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "barn", "Старый амбар на западе"),
    (2, "cellar", "Погреб у фермы на севере"),
    (3, "shed", "Заброшенный сарай на востоке"),
]

INTEL_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "lab", "Теплица-лаборатория на западе"),
    (2, "clinic", "Медпункт у площади на севере"),
    (3, "archive", "Читальный зал архива на востоке"),
]

INTEL_SPECIAL_LOC: Tuple[int, str, str] = INTEL_LOCATIONS[2]


def direction_label(ray: int) -> str:
    return DIRECTION_NAMES.get(ray, "по улице")
