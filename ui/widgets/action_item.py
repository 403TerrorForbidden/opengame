"""
Машинописная строка действия TypewriterActionItem: строка-кнопка на листе папки.
"""

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width
from ui.widgets.palette import FONT_MONO, PALETTE


class TypewriterActionItem:
    """Машинописная строка действия на листе папки: без коробки-кнопки, с подчёркиванием или штампом опасности."""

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
        font_name: tuple = FONT_MONO,
        align: str = "left",
        bold: bool = False,
        enabled: bool = True,
        badge: str = "",
        selected: bool = False,
        text_color: tuple | None = None,
        tooltip_text: str = "",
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
        self.font_size = max(12, int(font_size))
        self.full_label = str(label or "")
        self.tooltip_text = str(tooltip_text or "")
        self.base_color = text_color or (PALETTE["stamp_red"] if self.danger else PALETTE["ink"])
        self.disabled_color = (146, 132, 106)

        pad_x = 12 if self.danger else 14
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
            PALETTE["stamp_red"],
            12,
            anchor_x="right",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.lbl = self.text_obj
        self.badge_lbl = self.badge_obj

    def _compute_label_width(self, pad_x: int | None = None) -> int:
        px = (12 if self.danger else 14) if pad_x is None else pad_x
        badge_w = (
            measure_text_width(self.badge, FONT_MONO, 12, bold=True) + 18.0 if self.badge else 8.0
        )
        if self.align == "center":
            return max(40, int(self.w - 2 * px - (badge_w if self.badge else 0)))
        return max(40, int(self.w - px - 10 - badge_w))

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
        pad_x = 12 if self.danger else 14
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
        if not self.visible:
            return
        bx, by, bw, bh = self.x, self.y, self.w, self.h

        if not self.enabled:
            self.text_obj.color = (164, 118, 108) if self.danger else self.disabled_color
            if self.danger:
                arcade.draw_lrbt_rectangle_outline(
                    bx, bx + bw, by + 1, by + bh - 1, (164, 118, 108, 150), 1
                )
            self.text_obj.draw()
            if self.badge:
                self.badge_obj.draw()
            return

        if self.selected:
            arcade.draw_lrbt_rectangle_filled(
                bx, bx + bw, by + 1, by + bh - 1, (*PALETTE["paper_dark"], 180)
            )
            arcade.draw_line(bx + 2, by + 3, bx + 2, by + bh - 3, PALETTE["stamp_red"], 3)

        if self.danger:
            if self.hovered:
                arcade.draw_lrbt_rectangle_filled(
                    bx, bx + bw, by + 1, by + bh - 1, (158, 34, 28, 32)
                )
            stamp_col = PALETTE["stamp_red"]
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by + 1, by + bh - 1, stamp_col, 2)
            arcade.draw_lrbt_rectangle_outline(
                bx + 2, bx + bw - 2, by + 3, by + bh - 3, (*stamp_col, 155), 1
            )
            self.text_obj.color = stamp_col
        elif self.hovered:
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + 1, by + bh - 1, (176, 152, 108, 72))
            self.text_obj.color = PALETTE["red_dim"]
            tw = min(float(bw - 18), max(40.0, self.text_obj.measure_pixel_width()))
            if self.align == "center":
                ux0 = round(bx + bw / 2 - tw / 2)
                ux1 = round(bx + bw / 2 + tw / 2)
            else:
                ux0 = bx + 14
                ux1 = round(ux0 + tw)
            arcade.draw_line(ux0, by + 3, ux1, by + 3, PALETTE["stamp_red"], 2)
        else:
            self.text_obj.color = self.base_color

        if self.hovered and not self.danger and self.align == "left":
            arcade.draw_triangle_filled(
                bx + 4,
                by + bh // 2 + 4,
                bx + 4,
                by + bh // 2 - 4,
                bx + 10,
                by + bh // 2,
                PALETTE["stamp_red"],
            )

        self.text_obj.draw()
        if self.badge:
            self.badge_obj.color = PALETTE["stamp_red"] if self.hovered else PALETTE["red_dim"]
            self.badge_obj.draw()
