"""Состояние прокрутки колёсиком мыши и отрисовка аккуратного скроллбара."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.widgets.palette import PALETTE


class ScrollState:
    """Минимальный контроллер прокрутки списка или сетки."""

    def __init__(self, visible_count: int = 5):
        self.visible_count = max(1, int(visible_count))
        self.total_count = 0
        self.offset = 0

    def set_total(self, total: int) -> None:
        self.total_count = max(0, int(total))
        self.clamp()

    @property
    def max_offset(self) -> int:
        return max(0, self.total_count - self.visible_count)

    def clamp(self) -> int:
        self.offset = max(0, min(self.offset, self.max_offset))
        return self.offset

    def scroll_by(self, delta: float) -> bool:
        """delta > 0 (колёсико вверх) уменьшает offset; < 0 — листает ниже."""
        step = -1 if delta > 0 else (1 if delta < 0 else 0)
        if step == 0:
            return False
        prev = self.offset
        self.offset += step
        self.clamp()
        return self.offset != prev

    def draw_bar(self, x: float, y: float, h: float, w: float = 5.0) -> None:
        if arcade is None or self.max_offset <= 0:
            return
        ix, iy, iw, ih = round(x), round(y), max(3, round(w)), round(h)
        arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (*PALETTE["paper_rule"], 95))
        frac_vis = min(1.0, self.visible_count / max(1, self.total_count))
        thumb_h = max(24, round(ih * frac_vis))
        frac_pos = self.offset / max(1, self.max_offset)
        ty = iy + ih - thumb_h - round((ih - thumb_h) * frac_pos)
        arcade.draw_lrbt_rectangle_filled(ix, ix + iw, ty, ty + thumb_h, PALETTE["folder_dark"])
