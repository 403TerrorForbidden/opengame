"""Единая система раскладки UI.

Позволяет отказаться от жёстких пиксельных координат в коде:
все размеры и позиции задаются в JSON (assets/ui_layout.json и смежных),
а этот модуль пересчитывает их под текущее разрешение окна и управляет
авто-раскладкой групп элементов (стек, сетка, привязка к краям).
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass


@dataclass
class LayoutConfig:
    """Одна точка истины для размеров экрана и коэффициента масштабирования.

    Базовое разрешение проекта — 1280×720. Все координаты в JSON хранятся
    для этого базового разрешения; при запуске на другом экране они
    пересчитываются пропорционально.
    """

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
        """Единый коэффициент (по меньшей стороне), чтобы nothing не выезжал за край."""
        return min(self.scale_x, self.scale_y)

    def px(self, value: float, axis: str = "x") -> float:
        """Пересчёт «базовой» координаты под текущее разрешение."""
        if axis == "y":
            return float(value) * self.scale_y
        return float(value) * self.scale_x

    def size(self, w: float, h: float) -> tuple[float, float]:
        return self.px(w, "x"), self.px(h, "y")

    def rect(self, x: float, y: float, w: float, h: float) -> tuple[float, float, float, float]:
        return self.px(x, "x"), self.px(y, "y"), self.px(w, "x"), self.px(h, "y")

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
    # Якорь элемента (0..1): 0 = лево/низ, 0.5 = центр, 1 = право/верх.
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
        """Абсолютный прямоугольник элемента с учётом якоря и контейнера."""
        left = self.x + item.x - item.w * item.anchor_x
        top = self.y + item.y - item.h * item.anchor_y
        return left, top, item.w, item.h

    def contains_point(self, px: float, py: float) -> bool:
        if not self.visible:
            return False
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    def hit_test(self, px: float, py: float) -> LayoutItem | None:
        """Возвращает верхний видимый элемент, содержащий точку (обратный порядок)."""
        for item in reversed(self.items):
            if item.visible and item.contains(px, py):
                return item
        return None

    def draw_bounds(self, draw_rect) -> None:  # pragma: no cover - отладочная отрисовка
        pass


class AnchorPanel(Container):
    """Панель с привязкой дочерних элементов к краям / центру родителя.

    Каждый item задаёт anchor_x / anchor_y (0..1):
        (0, 0) — левый нижний угол
        (1, 1) — правый верхний угол
        (0.5, 0.5) — центр
    """

    def place(self, item: LayoutItem, anchor_x: float = 0.0, anchor_y: float = 0.0) -> LayoutItem:
        item.anchor_x = anchor_x
        item.anchor_y = anchor_y
        return self.add(item)


class VStack(Container):
    """Вертикальный стек: элементы располагаются один под другим с зазором gap.

    direction="down" — от верхнего края вниз (по умолчанию).
    direction="up"   — от нижнего края вверх.
    """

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
        """Пересчитать позиции всех детей от актуального y контейнера."""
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
