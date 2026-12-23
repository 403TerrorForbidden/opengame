"""Совместимая панель инструментов ToolDock с точным измерением ширины подписей."""

from __future__ import annotations

from dataclasses import dataclass

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width
from ui.widgets.palette import FONT_HEADER, FONT_MONO, PALETTE


@dataclass
class DockItem:
    item_id: str
    label: str
    hotkey: str = ""
    badge: str = ""
    dot: bool = False
    active: bool = False
    tooltip: str = ""


class ToolDock:
    """Горизонтальная планка инструментов (ширина каждой кнопки считается по FreeType)."""

    def __init__(
        self,
        x: float,
        y: float,
        items: list[DockItem],
        *,
        item_h: int = 34,
        gap: int = 6,
    ):
        self.x = round(x)
        self.y = round(y)
        self.item_h = int(item_h)
        self.gap = int(gap)
        self.items: list[DockItem] = list(items)
        self.hovered_id: str | None = None
        self._slots: list[tuple[DockItem, int, int, int, int, CrispText, CrispText, CrispText]] = []
        self.total_w = 0
        self._rebuild_slots()

    def _rebuild_slots(self) -> None:
        self._slots.clear()
        cx = self.x
        for item in self.items:
            lbl_w = measure_text_width(item.label, font_name=FONT_HEADER, font_size=12, bold=True)
            hk_w = (
                measure_text_width(item.hotkey, font_name=FONT_MONO, font_size=12, bold=True) + 12.0
                if item.hotkey
                else 0.0
            )
            bg_w = (
                measure_text_width(item.badge, font_name=FONT_MONO, font_size=12, bold=True) + 12.0
                if item.badge
                else 0.0
            )
            w = max(84, round(lbl_w + hk_w + bg_w + 26.0))
            lbl = CrispText(
                item.label,
                cx + 12,
                self.y + self.item_h // 2,
                PALETTE["paper"],
                12,
                anchor_x="left",
                anchor_y="center",
                bold=True,
                font_name=FONT_HEADER,
            )
            hk = CrispText(
                item.hotkey,
                cx + w - 10 - (bg_w if item.badge else 0.0),
                self.y + self.item_h // 2,
                PALETTE["amber_dial"],
                12,
                anchor_x="right",
                anchor_y="center",
                bold=True,
                font_name=FONT_MONO,
            )
            badge = CrispText(
                item.badge,
                cx + w - 8,
                self.y + self.item_h // 2,
                PALETTE["paper"],
                12,
                anchor_x="right",
                anchor_y="center",
                bold=True,
                font_name=FONT_MONO,
            )
            self._slots.append((item, cx, self.y, w, self.item_h, lbl, hk, badge))
            cx += w + self.gap
        self.total_w = max(0, cx - self.x - self.gap)

    def set_state(
        self,
        item_id: str,
        *,
        label: str | None = None,
        badge: str | None = None,
        dot: bool | None = None,
        active: bool | None = None,
    ) -> None:
        changed = False
        for item in self.items:
            if item.item_id != item_id:
                continue
            if label is not None and item.label != label:
                item.label = label
                changed = True
            if badge is not None and item.badge != badge:
                item.badge = badge
                changed = True
            if dot is not None:
                item.dot = bool(dot)
            if active is not None:
                item.active = bool(active)
        if changed:
            self._rebuild_slots()

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered_id = None
        for item, sx, sy, sw, sh, *_ in self._slots:
            if sx <= px <= sx + sw and sy <= py <= sy + sh:
                self.hovered_id = item.item_id
                return

    def hit_test(self, px: float, py: float) -> str | None:
        for item, sx, sy, sw, sh, *_ in self._slots:
            if sx <= px <= sx + sw and sy <= py <= sy + sh:
                return item.item_id
        return None

    def get_tooltip_at(self, px: float, py: float) -> str:
        for item, sx, sy, sw, sh, *_ in self._slots:
            if sx <= px <= sx + sw and sy <= py <= sy + sh:
                return item.tooltip or item.label
        return ""

    def draw(self) -> None:
        if arcade is None:
            return
        for item, sx, sy, sw, sh, lbl, hk, badge in self._slots:
            is_hov = item.item_id == self.hovered_id
            if item.active:
                fill = PALETTE["baize_hover"]
                brd = PALETTE["gold"]
            elif is_hov:
                fill = PALETTE["slate_hover"]
                brd = PALETTE["gold"]
            else:
                fill = PALETTE["slate_card"]
                brd = PALETTE["slate_border"]
            arcade.draw_lrbt_rectangle_filled(sx, sx + sw, sy, sy + sh, fill)
            arcade.draw_lrbt_rectangle_outline(sx, sx + sw, sy, sy + sh, brd, 2 if item.active else 1)
            lbl.draw()
            if item.hotkey:
                hk.draw()
            if item.badge:
                badge.draw()
            if item.dot:
                arcade.draw_circle_filled(sx + sw - 7, sy + sh - 7, 4, PALETTE["stamp_red"])
