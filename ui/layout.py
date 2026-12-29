"""Единая система раскладки UI.

Отказ от жёстких пиксельных координат: экраны и оверлеи строятся через
`Rect`, `split_h`, `split_v`, `inset` и контейнеры `AnchorPanel`, `VStack`,
`HStack`, `GridLayout` от фактического размера окна.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class Rect:
    """Прямоугольник (левый нижний угол + ширина/высота) в координатах Arcade."""

    x: float
    y: float
    w: float
    h: float

    @property
    def left(self) -> float:
        return self.x

    @property
    def right(self) -> float:
        return self.x + self.w

    @property
    def bottom(self) -> float:
        return self.y

    @property
    def top(self) -> float:
        return self.y + self.h

    @property
    def cx(self) -> float:
        return self.x + self.w * 0.5

    @property
    def cy(self) -> float:
        return self.y + self.h * 0.5

    def as_tuple(self) -> tuple[float, float, float, float]:
        return (self.x, self.y, self.w, self.h)

    def as_int_tuple(self) -> tuple[int, int, int, int]:
        return (round(self.x), round(self.y), round(self.w), round(self.h))

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    def inset(
        self,
        pad: float | None = None,
        *,
        left: float | None = None,
        right: float | None = None,
        bottom: float | None = None,
        top: float | None = None,
    ) -> "Rect":
        base = 0.0 if pad is None else float(pad)
        pl = base if left is None else float(left)
        pr = base if right is None else float(right)
        pb = base if bottom is None else float(bottom)
        pt = base if top is None else float(top)
        return Rect(
            self.x + pl,
            self.y + pb,
            max(0.0, self.w - pl - pr),
            max(0.0, self.h - pb - pt),
        )


def inset(
    rect: Rect,
    pad: float = 0.0,
    *,
    left: float | None = None,
    right: float | None = None,
    bottom: float | None = None,
    top: float | None = None,
) -> Rect:
    """Внутренний отступ от краёв прямоугольника."""
    return rect.inset(pad, left=left, right=right, bottom=bottom, top=top)


def split_h(rect: Rect, sizes: list[float], gap: float = 0.0) -> list[Rect]:
    """Делит прямоугольник по горизонтали (слева направо).

    Положительные числа — фиксированные пиксели, отрицательные — веса
    свободного пространства (например, `[-1, 320]` отдаст остаток левому блоку).
    """
    if not sizes:
        return []
    n = len(sizes)
    total_gap = max(0.0, float(gap)) * max(0, n - 1)
    avail = max(0.0, rect.w - total_gap)
    fixed = sum(s for s in sizes if s >= 0)
    flex_weight = sum(-s for s in sizes if s < 0)
    rem = max(0.0, avail - fixed)

    out: list[Rect] = []
    cursor = rect.x
    for s in sizes:
        w = float(s) if s >= 0 else (rem * (-float(s)) / flex_weight if flex_weight > 0 else 0.0)
        out.append(Rect(cursor, rect.y, w, rect.h))
        cursor += w + gap
    return out


def split_v(rect: Rect, sizes: list[float], gap: float = 0.0, from_top: bool = True) -> list[Rect]:
    """Делит прямоугольник по вертикали.

    `from_top=True` (по умолчанию) — полосы перечисляются сверху вниз.
    Положительные числа — фиксированные пиксели, отрицательные — веса.
    """
    if not sizes:
        return []
    n = len(sizes)
    total_gap = max(0.0, float(gap)) * max(0, n - 1)
    avail = max(0.0, rect.h - total_gap)
    fixed = sum(s for s in sizes if s >= 0)
    flex_weight = sum(-s for s in sizes if s < 0)
    rem = max(0.0, avail - fixed)

    heights = [
        float(s) if s >= 0 else (rem * (-float(s)) / flex_weight if flex_weight > 0 else 0.0)
        for s in sizes
    ]
    out: list[Rect] = []
    if from_top:
        cursor = rect.top
        for h in heights:
            cursor -= h
            out.append(Rect(rect.x, cursor, rect.w, h))
            cursor -= gap
    else:
        cursor = rect.bottom
        for h in heights:
            out.append(Rect(rect.x, cursor, rect.w, h))
            cursor += h + gap
    return out


def centered_rect(
    screen_w: float,
    screen_h: float,
    w: float,
    h: float,
    *,
    margin_x: float = 20.0,
    margin_y: float = 20.0,
    offset_y: float = 0.0,
) -> Rect:
    """Центрирует панель в экране с мягким ограничением по полям."""
    rw = min(float(w), max(120.0, float(screen_w) - margin_x * 2))
    rh = min(float(h), max(120.0, float(screen_h) - margin_y * 2))
    rx = round((float(screen_w) - rw) * 0.5)
    ry = round((float(screen_h) - rh) * 0.5 + offset_y)
    ry = max(margin_y, min(float(screen_h) - rh - margin_y, ry))
    return Rect(rx, ry, round(rw), round(rh))


def screen_rect(screen_w: float, screen_h: float) -> Rect:
    return Rect(0.0, 0.0, float(screen_w), float(screen_h))


@dataclass
class LayoutConfig:
    """Одна точка истины для размеров экрана и коэффициента масштабирования."""

    base_width: int = 1280
    base_height: int = 720
    width: int = 1280
    height: int = 720

    def __post_init__(self) -> None:
        self.width = max(1, int(self.width))
        self.height = max(1, int(self.height))
        self.base_width = max(1, int(self.base_width))
        self.base_height = max(1, int(self.base_height))

    @property
    def scale_x(self) -> float:
        return self.width / self.base_width

    @property
    def scale_y(self) -> float:
        return self.height / self.base_height

    @property
    def scale(self) -> float:
        return min(self.scale_x, self.scale_y)

    @property
    def bounds(self) -> Rect:
        return Rect(0.0, 0.0, float(self.width), float(self.height))

    def px(self, value: float, axis: str = "x") -> float:
        if axis == "y":
            return float(value) * self.scale_y
        if axis == "uniform":
            return float(value) * self.scale
        return float(value) * self.scale_x

    def size(self, w: float, h: float) -> tuple[float, float]:
        return self.px(w, "x"), self.px(h, "y")

    def rect(self, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        return self.px(x, "x"), self.px(y, "y"), self.px(w, "x"), self.px(h, "y")

    def modal(self, w: float, h: float, margin: float = 24.0) -> Rect:
        return centered_rect(
            self.width,
            self.height,
            self.px(w, "uniform"),
            self.px(h, "uniform"),
            margin_x=margin,
            margin_y=margin,
        )

    def resize(self, width: int, height: int) -> None:
        self.width = max(1, int(width))
        self.height = max(1, int(height))


@dataclass
class LayoutItem:
    """Один элемент раскладки с измерениями и якорем."""

    x: float = 0.0
    y: float = 0.0
    w: float = 0.0
    h: float = 0.0
    anchor_x: float = 0.0
    anchor_y: float = 0.0
    visible: bool = True
    enabled: bool = True
    on_click: Callable[[], None] | None = None
    tag: str = ""

    def contains(self, px: float, py: float) -> bool:
        if not self.visible:
            return False
        left = self.x - self.w * self.anchor_x
        right = left + self.w
        top = self.y - self.h * self.anchor_y
        bottom = top + self.h
        return left <= px <= right and top <= py <= bottom

    def center(self) -> tuple[float, float]:
        return (
            self.x - self.w * self.anchor_x + self.w * 0.5,
            self.y - self.h * self.anchor_y + self.h * 0.5,
        )

    def as_rect(self) -> Rect:
        return Rect(
            self.x - self.w * self.anchor_x,
            self.y - self.h * self.anchor_y,
            self.w,
            self.h,
        )


class Container:
    """Базовый контейнер: владеет позицией, размером и списком дочерних элементов."""

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        w: float = 0.0,
        h: float = 0.0,
        layout: LayoutConfig | None = None,
    ):
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.layout = layout or LayoutConfig()
        self.items: list[LayoutItem] = []
        self.visible = True

    def add(self, item: LayoutItem) -> LayoutItem:
        self.items.append(item)
        return item

    def clear(self) -> None:
        self.items.clear()

    def resolve(self, item: LayoutItem) -> tuple[float, float, float, float]:
        left = self.x + item.x - item.w * item.anchor_x
        top = self.y + item.y - item.h * item.anchor_y
        return left, top, item.w, item.h

    def contains_point(self, px: float, py: float) -> bool:
        if not self.visible:
            return False
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    def hit_test(self, px: float, py: float) -> LayoutItem | None:
        for item in reversed(self.items):
            if item.visible and item.contains(px, py):
                return item
        return None

    def draw_bounds(self, draw_rect) -> None:  # pragma: no cover
        pass


class AnchorPanel(Container):
    """Панель с привязкой дочерних элементов к краям / центру родителя."""

    def place(self, item: LayoutItem, anchor_x: float = 0.0, anchor_y: float = 0.0) -> LayoutItem:
        item.anchor_x = anchor_x
        item.anchor_y = anchor_y
        return self.add(item)


class VStack(Container):
    """Вертикальный стек: элементы располагаются один под другим с зазором gap."""

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        w: float = 0.0,
        h: float = 0.0,
        gap: float = 8.0,
        padding: float = 8.0,
        direction: str = "down",
        layout: LayoutConfig | None = None,
        align_x: float = 0.5,
    ):
        super().__init__(x, y, w, h, layout=layout)
        self.gap = float(gap)
        self.padding = float(padding)
        self.direction = direction
        self.align_x = align_x

    def rebuild(self) -> None:
        if not self.items:
            return
        if self.direction == "up":
            cursor = self.y + self.h - self.padding
            for item in self.items:
                item.y = cursor - item.h
                item.x = self.x + (self.w - item.w) * self.align_x
                item.anchor_x = 0.0
                item.anchor_y = 0.0
                cursor = item.y - self.gap
        else:
            cursor = self.y + self.padding
            for item in self.items:
                item.y = cursor
                item.x = self.x + (self.w - item.w) * self.align_x
                item.anchor_x = 0.0
                item.anchor_y = 0.0
                cursor = cursor + item.h + self.gap

    def add(self, item: LayoutItem) -> LayoutItem:
        self.items.append(item)
        self.rebuild()
        return item


class HStack(Container):
    """Горизонтальный стек: элементы в ряд с зазором gap."""

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        w: float = 0.0,
        h: float = 0.0,
        gap: float = 8.0,
        padding: float = 8.0,
        align_y: float = 0.5,
        layout: LayoutConfig | None = None,
    ):
        super().__init__(x, y, w, h, layout=layout)
        self.gap = float(gap)
        self.padding = float(padding)
        self.align_y = align_y

    def rebuild(self) -> None:
        if not self.items:
            return
        cursor = self.x + self.padding
        for item in self.items:
            item.x = cursor
            item.y = self.y + (self.h - item.h) * self.align_y
            item.anchor_x = 0.0
            item.anchor_y = 0.0
            cursor = cursor + item.w + self.gap

    def add(self, item: LayoutItem) -> LayoutItem:
        self.items.append(item)
        self.rebuild()
        return item


class GridLayout(Container):
    """Сетка cols×rows с автоматическим распределением ячеек."""

    def __init__(
        self,
        x: float = 0.0,
        y: float = 0.0,
        w: float = 0.0,
        h: float = 0.0,
        cols: int = 1,
        rows: int = 1,
        gap_x: float = 8.0,
        gap_y: float = 8.0,
        padding: float = 8.0,
        layout: LayoutConfig | None = None,
    ):
        super().__init__(x, y, w, h, layout=layout)
        self.cols = max(1, int(cols))
        self.rows = max(1, int(rows))
        self.gap_x = float(gap_x)
        self.gap_y = float(gap_y)
        self.padding = float(padding)

    def rebuild(self) -> None:
        if not self.items:
            return
        cell_w = (self.w - 2 * self.padding - (self.cols - 1) * self.gap_x) / self.cols
        cell_h = (self.h - 2 * self.padding - (self.rows - 1) * self.gap_y) / self.rows
        for idx, item in enumerate(self.items):
            col = idx % self.cols
            row = idx // self.cols
            item.w = cell_w
            item.h = cell_h
            item.x = self.x + self.padding + col * (cell_w + self.gap_x)
            item.y = self.y + self.padding + row * (cell_h + self.gap_y)
            item.anchor_x = 0.0
            item.anchor_y = 0.0

    def add(self, item: LayoutItem) -> LayoutItem:
        self.items.append(item)
        self.rebuild()
        return item
