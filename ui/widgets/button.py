"""
Выпуклая тактильная кнопка UIButton (ГОСТ / МВД 1986).
"""

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width
from ui.widgets.palette import (
    FONT_BOOK,
    FONT_MONO,
    PALETTE,
    _clamp_rgb,
    compute_disabled_button_colors,
)


class UIButton:
    """Выпуклый тактильный элемент управления с фаской и мягким откликом (ГОСТ / МВД 1986)."""

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str,
        action_id: str,
        bg_color: tuple = PALETTE["paper_dark"],
        hover_color: tuple = PALETTE["paper"],
        border_color: tuple = PALETTE["folder_dark"],
        text_color: tuple = PALETTE["ink"],
        font_size: int = 13,
        font_name: tuple = FONT_BOOK,
        align_left: bool = False,
        bold: bool = True,
        enabled: bool = True,
        badge: str = "",
        tooltip_text: str = "",
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.action_id = action_id
        self.bg_color = bg_color
        self.hover_color = hover_color
        self.border_color = border_color
        self.text_color = text_color
        self.hovered = False
        self.visible = True
        self.enabled = enabled
        self.align_left = align_left
        self.bold = bool(bold)
        self.font_name = font_name
        self.font_size = max(12, int(font_size))
        self.badge = str(badge or "")
        self.full_label = str(label or "")
        self.tooltip_text = str(tooltip_text or "")

        tx = round(self.x + 12) if align_left else round(self.x + self.w / 2)
        ty = round(self.y + self.h / 2)
        anchor_x = "left" if align_left else "center"
        avail_w = self._compute_label_width()
        self.text_obj = CrispText(
            self.full_label,
            tx,
            ty,
            text_color,
            self.font_size,
            width=avail_w,
            anchor_x=anchor_x,
            anchor_y="center",
            bold=self.bold,
            font_name=font_name,
        )
        self.badge_obj = CrispText(
            self.badge,
            round(self.x + self.w - 10),
            ty,
            PALETTE["amber_dial"],
            12,
            anchor_x="right",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.lbl = self.text_obj
        self.badge_lbl = self.badge_obj

    def _compute_label_width(self) -> int:
        badge_w = (
            measure_text_width(self.badge, FONT_MONO, 12, bold=True) + 18.0 if self.badge else 8.0
        )
        if self.align_left:
            return max(36, int(self.w - 22 - badge_w))
        return max(36, int(self.w - 18 - (badge_w if self.badge else 0)))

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
        self.text_obj.x = round(self.x + 12) if self.align_left else round(self.x + self.w / 2)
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
        if not self.visible:
            return
        if not self.enabled:
            col, b_col, txt_col = compute_disabled_button_colors(self.bg_color)
            self.text_obj.color = txt_col
        else:
            col = self.hover_color if self.hovered else self.bg_color
            b_col = PALETTE["gold"] if self.hovered else self.border_color
            self.text_obj.color = self.text_color

        bx, by, bw, bh = self.x, self.y, self.w, self.h
        if self.enabled:
            lift = 1 if self.hovered else 0
            arcade.draw_lrbt_rectangle_filled(
                bx + 2, bx + bw + 2, by - 2, by + bh - 2, (*PALETTE["shadow"], 125)
            )
            draw_y = by + lift
            hi = _clamp_rgb(col[0] + 34, col[1] + 30, col[2] + 24)
            lo = _clamp_rgb(col[0] - 36, col[1] - 34, col[2] - 28)
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, draw_y, draw_y + bh, col)
            arcade.draw_line(bx + 1, draw_y + bh - 1, bx + bw - 1, draw_y + bh - 1, (*hi, 220), 2)
            arcade.draw_line(bx + 1, draw_y + 1, bx + 1, draw_y + bh - 1, (*hi, 200), 2)
            arcade.draw_line(bx + 1, draw_y + 1, bx + bw - 1, draw_y + 1, (*lo, 235), 2)
            arcade.draw_line(bx + bw - 1, draw_y + 1, bx + bw - 1, draw_y + bh - 1, (*lo, 220), 2)
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, draw_y, draw_y + bh, b_col, 1)
            self.text_obj.y = round(draw_y + bh / 2)
            self.badge_obj.y = round(draw_y + bh / 2)
        else:
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, col)
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by, by + bh, b_col, 1)
            self.text_obj.y = round(by + bh / 2)

        self.text_obj.draw()
        if self.badge and self.enabled:
            self.badge_obj.draw()