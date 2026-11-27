"""Ночная карта посёлка: направления, точки сбора и маршруты."""

DIRECTION_NAMES: dict[int, str] = {
    1: "на запад",
    2: "на север",
    3: "на восток",
}

CULT_LOCATIONS: list[tuple[int, str, str]] = [
    (1, "shrine", "Капище в чаще на западе"),
    (2, "bakery", "Потайная печь на просеке на севере"),
    (3, "glade", "Сгоревшая мельница у болота на востоке"),
]

MOONSHINE_LOCATIONS: list[tuple[int, str, str]] = [
    (1, "barn", "Старый амбар на западе"),
    (2, "cellar", "Погреб у фермы на севере"),
    (3, "shed", "Заброшенный сарай на востоке"),
]

INTEL_LOCATIONS: list[tuple[int, str, str]] = [
    (1, "lab", "Теплица-лаборатория на западе"),
    (2, "clinic", "Медпункт у площади на севере"),
    (3, "archive", "Читальный зал архива на востоке"),
]

INTEL_SPECIAL_LOC: tuple[int, str, str] = INTEL_LOCATIONS[2]


def direction_label(ray: int) -> str:
    return DIRECTION_NAMES.get(ray, "по улице")
