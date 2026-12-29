"""Сегментный переключатель SegmentedControl и полоска вкладок TabStrip."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText
from ui.widgets.palette import FONT_BOOK, FONT_HEADER, PALETTE


class SegmentedControl:
    """Ряд взаимно исключающих кнопок-опций (без «слепого» циклического тумблера)."""

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        options: list[tuple[str, str]],
        selected_value: str,
        *,
        dark: bool = False,
        font_size: int = 12,
        gap: int = 2,
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.options = list(options)
        self.selected_value = selected_value
        self.dark = bool(dark)
        self.font_size = max(10, int(font_size))
        self.gap = int(gap)
        self.hovered_value: str | None = None
        self.visible = True
        self._items: list[tuple[str, int, int, int, int, CrispText]] = []
        self._rebuild_geometry()

    def _rebuild_geometry(self) -> None:
        self._items.clear()
        n = max(1, len(self.options))
        seg_w = (self.w - self.gap * (n - 1)) / n
        for i, (val, label) in enumerate(self.options):
            sx = round(self.x + i * (seg_w + self.gap))
            sw = round(seg_w)
            txt = CrispText(
                label,
                sx + sw // 2,
                self.y + self.h // 2,
                PALETTE["paper"] if self.dark else PALETTE["ink"],
                self.font_size,
                width=max(24, sw - 8),
                anchor_x="center",
                anchor_y="center",
                bold=True,
                font_name=FONT_BOOK,
            )
            self._items.append((val, sx, self.y, sw, self.h, txt))

    def set_selected(self, value: str) -> None:
        self.selected_value = value

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered_value = None
        if not self.visible:
            return
        for val, sx, sy, sw, sh, _txt in self._items:
            if sx <= px <= sx + sw and sy <= py <= sy + sh:
                self.hovered_value = val
                return

    def hit_test(self, px: float, py: float) -> str | None:
        if not self.visible:
            return None
        for val, sx, sy, sw, sh, _txt in self._items:
            if sx <= px <= sx + sw and sy <= py <= sy + sh:
                return val
        return None

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        for val, sx, sy, sw, sh, txt in self._items:
            is_sel = val == self.selected_value
            is_hov = val == self.hovered_value
            if self.dark:
                fill = (
                    PALETTE["baize_hover"]
                    if is_sel
                    else (PALETTE["slate_hover"] if is_hov else PALETTE["slate_card"])
                )
                brd = PALETTE["gold"] if (is_sel or is_hov) else PALETTE["slate_border"]
                txt.color = PALETTE["paper"] if (is_sel or is_hov) else PALETTE["paper_dark"]
            else:
                fill = (
                    PALETTE["paper_soft"]
                    if is_sel
                    else (PALETTE["paper_aged"] if is_hov else PALETTE["paper_dark"])
                )
                brd = PALETTE["stamp_red"] if is_sel else PALETTE["folder_dark"]
                txt.color = PALETTE["red_dim"] if is_sel else PALETTE["ink"]
            arcade.draw_lrbt_rectangle_filled(sx, sx + sw, sy, sy + sh, fill)
            arcade.draw_lrbt_rectangle_outline(sx, sx + sw, sy, sy + sh, brd, 2 if is_sel else 1)
            txt.draw()


class TabStrip:
    """Спокойная полоска текстовых вкладок с нижним подчёркиванием активного раздела."""

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        tabs: list[tuple[str, str]],
        active_key: str,
        *,
        font_size: int = 12,
        gap: int = 14,
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.tabs = list(tabs)
        self.active_key = active_key
        self.hovered_key: str | None = None
        self.badges: dict[str, bool] = {}
        n = max(1, len(self.tabs))
        tw = (self.w - gap * (n - 1)) / n
        self._items: list[tuple[str, int, int, int, int, CrispText]] = []
        for i, (key, label) in enumerate(self.tabs):
            tx = round(self.x + i * (tw + gap))
            rw = round(tw)
            lbl = CrispText(
                label,
                tx + rw // 2,
                self.y + self.h // 2,
                PALETTE["ink"],
                max(10, int(font_size)),
                width=max(24, rw - 10),
                anchor_x="center",
                anchor_y="center",
                bold=True,
                font_name=FONT_HEADER,
            )
            self._items.append((key, tx, self.y, rw, self.h, lbl))

    def set_dot(self, key: str, visible: bool) -> None:
        self.badges[key] = bool(visible)

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered_key = None
        for key, tx, ty, tw, th, _lbl in self._items:
            if tx <= px <= tx + tw and ty <= py <= ty + th:
                self.hovered_key = key
                return

    def hit_test(self, px: float, py: float) -> str | None:
        for key, tx, ty, tw, th, _lbl in self._items:
            if tx <= px <= tx + tw and ty <= py <= ty + th:
                return key
        return None

    def draw(self) -> None:
        if arcade is None:
            return
        arcade.draw_line(self.x, self.y, self.x + self.w, self.y, PALETTE["paper_rule"], 1)
        for key, tx, ty, tw, th, lbl in self._items:
            is_act = key == self.active_key
            is_hov = key == self.hovered_key
            if is_act:
                arcade.draw_lrbt_rectangle_filled(
                    tx, tx + tw, ty + 1, ty + th, (*PALETTE["paper_soft"], 210)
                )
                arcade.draw_line(tx + 4, ty + 1, tx + tw - 4, ty + 1, PALETTE["stamp_red"], 3)
            elif is_hov:
                arcade.draw_lrbt_rectangle_filled(
                    tx, tx + tw, ty + 1, ty + th, (*PALETTE["paper_aged"], 150)
                )
            lbl.color = PALETTE["red_dim"] if is_act else (PALETTE["ink"] if is_hov else PALETTE["ink_soft"])
            lbl.draw()
            if self.badges.get(key):
                arcade.draw_circle_filled(tx + tw - 12, ty + th - 9, 4, PALETTE["stamp_red"])
