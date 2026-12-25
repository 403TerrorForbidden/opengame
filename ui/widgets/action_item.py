"""Интерактивная строка-запись в стиле Papers, Please: разлинованная строка или карточка."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width
from ui.widgets.palette import FONT_BOOK, FONT_MONO, PALETTE


class TypewriterActionItem:
    """Строка действия на бумаге.

    В режиме ``flat_row=True`` рисуется как чистая разлинованная строка без
    четырёхсторонней рамки (подходит для списков в папке, талоне и блокноте).
    """

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        action_id: str,
        danger: bool = False,
        font_size: int = 12,
        font_name: tuple = FONT_BOOK,
        align: str = "left",
        bold: bool = False,
        enabled: bool = True,
        badge: str = "",
        selected: bool = False,
        text_color: tuple | None = None,
        tooltip_text: str = "",
        flat_row: bool = False,
        badge_color: tuple | None = None,
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.action_id = action_id
        self.danger = bool(danger)
        self.hovered = False
        self.visible = True
        self.enabled = enabled
        self.selected = bool(selected)
        self.badge = str(badge or "")
        self.align = align
        self.bold = bool(bold or self.danger)
        self.font_name = font_name
        self.font_size = max(10, int(font_size))
        self.full_label = str(label or "")
        self.tooltip_text = str(tooltip_text or "")
        self.flat_row = bool(flat_row)
        self.base_color = text_color or (PALETTE["stamp_red"] if self.danger else PALETTE["ink"])
        self.disabled_color = PALETTE["ink_muted"]
        self._badge_color = badge_color

        pad_x = 12
        if align == "center":
            tx = round(self.x + self.w / 2)
            ax = "center"
        else:
            tx = round(self.x + pad_x)
            ax = "left"
        ty = round(self.y + self.h / 2)

        avail_w = self._compute_label_width(pad_x)
        self.text_obj = CrispText(
            self.full_label,
            tx,
            ty,
            self.base_color,
            self.font_size,
            width=avail_w,
            anchor_x=ax,
            anchor_y="center",
            bold=self.bold,
            font_name=font_name,
        )
        self.badge_obj = CrispText(
            self.badge,
            round(self.x + self.w - 10),
            ty,
            self._badge_color or (PALETTE["stamp_red"] if self.danger else PALETTE["ink_soft"]),
            12,
            anchor_x="right",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.lbl = self.text_obj
        self.badge_lbl = self.badge_obj

    def _compute_label_width(self, pad_x: int = 12) -> int:
        badge_w = (
            measure_text_width(self.badge, FONT_MONO, 10, bold=True) + 18.0 if self.badge else 8.0
        )
        if self.align == "center":
            return max(28, int(self.w - 2 * pad_x - (badge_w if self.badge else 0)))
        return max(28, int(self.w - pad_x - 8 - badge_w))

    @property
    def was_clipped(self) -> bool:
        return bool(self.text_obj.was_clipped)

    def get_tooltip(self) -> tuple[str, str] | None:
        if self.tooltip_text:
            return ("", self.tooltip_text)
        if self.text_obj.was_clipped:
            return ("", self.full_label)
        return None

    def set_label(self, new_label: str, tooltip_text: str | None = None) -> None:
        new_label_s = "" if new_label is None else str(new_label)
        if tooltip_text is None and new_label_s == self.full_label:
            return
        self.full_label = new_label_s
        if tooltip_text is not None:
            self.tooltip_text = str(tooltip_text)
        new_width = self._compute_label_width()
        if new_width != self.text_obj.width:
            self.text_obj.width = new_width
        self.text_obj.text = self.full_label

    def set_badge(self, badge: str, color: tuple | None = None) -> None:
        new_badge = "" if badge is None else str(badge)
        if new_badge == self.badge and color is None:
            return
        self.badge = new_badge
        self.badge_obj.text = self.badge
        if color is not None:
            self._badge_color = color
            self.badge_obj.color = color
        self.text_obj.width = self._compute_label_width()
        self.text_obj.text = self.full_label

    def set_enabled(self, enabled: bool) -> None:
        new_enabled = bool(enabled)
        if new_enabled == self.enabled:
            return
        self.enabled = new_enabled
        if not self.enabled:
            self.hovered = False

    def set_position(self, x: float, y: float) -> None:
        self.x = round(x)
        self.y = round(y)
        ty = round(self.y + self.h / 2)
        pad_x = 12
        self.text_obj.x = (
            round(self.x + self.w / 2) if self.align == "center" else round(self.x + pad_x)
        )
        self.text_obj.y = ty
        self.badge_obj.x = round(self.x + self.w - 10)
        self.badge_obj.y = ty

    def contains(self, px: float, py: float) -> bool:
        return (
            self.visible
            and self.enabled
            and (self.x <= px <= self.x + self.w)
            and (self.y <= py <= self.y + self.h)
        )

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = (
            self.visible and (self.x <= px <= self.x + self.w) and (self.y <= py <= self.y + self.h)
        )

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        bx, by, bw, bh = self.x, self.y, self.w, self.h

        if self.flat_row:
            if self.selected:
                arcade.draw_lrbt_rectangle_filled(
                    bx, bx + bw, by + 1, by + bh - 1, (*PALETTE["paper_dark"], 185)
                )
                arcade.draw_line(bx + 2, by + 4, bx + 2, by + bh - 4, PALETTE["stamp_red"], 3)
            elif self.hovered and self.enabled:
                arcade.draw_lrbt_rectangle_filled(
                    bx, bx + bw, by + 1, by + bh - 1, (*PALETTE["paper_dark"], 115)
                )
            elif self.danger and self.enabled:
                arcade.draw_lrbt_rectangle_filled(
                    bx, bx + bw, by + 1, by + bh - 1, (238, 222, 206, 95)
                )
            arcade.draw_line(bx + 4, by, bx + bw - 4, by, (*PALETTE["paper_rule"], 165), 1)
        elif not self.enabled:
            arcade.draw_lrbt_rectangle_filled(
                bx, bx + bw, by + 1, by + bh - 1, (*PALETTE["paper_aged"], 145)
            )
            arcade.draw_lrbt_rectangle_outline(
                bx, bx + bw, by + 1, by + bh - 1, (*PALETTE["paper_rule"], 150), 1
            )
        else:
            if self.selected:
                fill = (*PALETTE["paper_dark"], 235)
                brd = PALETTE["stamp_red"] if self.danger else PALETTE["folder_dark"]
            elif self.danger:
                fill = (242, 224, 214, 235) if self.hovered else (238, 226, 206, 195)
                brd = PALETTE["stamp_red"]
            elif self.hovered:
                fill = (*PALETTE["paper_dark"], 205)
                brd = PALETTE["folder_dark"]
            else:
                fill = (*PALETTE["paper_soft"], 220)
                brd = (*PALETTE["paper_rule"], 205)
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + 1, by + bh - 1, fill)
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by + 1, by + bh - 1, brd, 1)
            if self.selected:
                arcade.draw_line(bx + 2, by + 3, bx + 2, by + bh - 3, PALETTE["stamp_red"], 3)

        if not self.enabled:
            self.text_obj.color = (156, 118, 108) if self.danger else self.disabled_color
            self.badge_obj.color = self.disabled_color
        else:
            if self.danger:
                self.text_obj.color = PALETTE["stamp_red"]
            elif self.hovered:
                self.text_obj.color = PALETTE["red_dim"]
            else:
                self.text_obj.color = self.base_color
            self.badge_obj.color = self._badge_color or (
                PALETTE["stamp_red"] if self.danger else PALETTE["ink_soft"]
            )

        self.text_obj.draw()
        if self.badge:
            self.badge_obj.draw()
