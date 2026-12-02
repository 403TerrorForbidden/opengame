"""Ручные связи детектива на топографической карте: узлы, добавление, удаление, попадание.

Чистый модуль (без arcade): overlay карты только рисует и передаёт клики,
вся логика связей живёт здесь и покрыта headless-тестами.
"""

from __future__ import annotations

import math

LINK_HIT_RADIUS = 9.0
NODE_HIT_RADIUS = 24.0


def node_id(obj: dict) -> str:
    """Стабильный идентификатор узла карты (сохраняется в сейве)."""
    loc_key = str(obj.get("loc_key", "")).strip()
    if loc_key:
        return f"loc:{loc_key}"
    label = str(obj.get("label", "")).strip()
    if label:
        return f"obj:{label}"
    return f"pt:{round(float(obj.get('x', 0)))}:{round(float(obj.get('y', 0)))}"


def dist_to_segment(px: float, py: float, ax: float, ay: float, bx: float, by: float) -> float:
    """Расстояние от точки до отрезка AB."""
    abx, aby = bx - ax, by - ay
    apx, apy = px - ax, py - ay
    ab2 = abx * abx + aby * aby
    if ab2 <= 1e-9:
        return math.hypot(apx, apy)
    t = max(0.0, min(1.0, (apx * abx + apy * aby) / ab2))
    return math.hypot(px - (ax + abx * t), py - (ay + aby * t))


def hit_node(
    points: dict[str, tuple[float, float]], x: float, y: float, radius: float = NODE_HIT_RADIUS
) -> str | None:
    """Ближайший узел в пределах radius от точки (или None)."""
    best_id: str | None = None
    best_d = radius
    for nid, (nx, ny) in points.items():
        d = math.hypot(nx - x, ny - y)
        if d <= best_d:
            best_d = d
            best_id = nid
    return best_id


def hit_link(
    links: list[list[str]],
    points: dict[str, tuple[float, float]],
    x: float,
    y: float,
    radius: float = LINK_HIT_RADIUS,
) -> int:
    """Индекс связи под курсором (-1, если мимо)."""
    for i in range(len(links) - 1, -1, -1):
        a = points.get(links[i][0])
        b = points.get(links[i][1])
        if a is None or b is None:
            continue
        if dist_to_segment(x, y, a[0], a[1], b[0], b[1]) <= radius:
            return i
    return -1


def add_link(links: list[list[str]], from_id: str, to_id: str) -> bool:
    """Добавляет стрелку from -> to. True, если добавлена (нет дубликата и петли)."""
    if not from_id or not to_id or from_id == to_id:
        return False
    pair = [from_id, to_id]
    if any(existing[0] == from_id and existing[1] == to_id for existing in links):
        return False
    links.append(pair)
    return True


def remove_link(links: list[list[str]], index: int) -> bool:
    """Удаляет связь по индексу. True, если удалена."""
    if 0 <= index < len(links):
        links.pop(index)
        return True
    return False


def sanitize_links(
    links: list[list[str]], points: dict[str, tuple[float, float]]
) -> list[list[str]]:
    """Оставляет только корректные пары известных узлов (после загрузки сейва)."""
    result: list[list[str]] = []
    for pair in links:
        if (
            isinstance(pair, (list, tuple))
            and len(pair) == 2
            and pair[0] in points
            and pair[1] in points
            and pair[0] != pair[1]
        ):
            result.append([str(pair[0]), str(pair[1])])
    return result
