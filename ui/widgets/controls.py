"""
Интерактивные элементы управления: HoverTooltip, TypewriterActionItem, UIButton.
"""

from typing import TYPE_CHECKING, TypeAlias

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, measure_text_width, wrap_text_by_pixel_width

if TYPE_CHECKING:
    from ui.crisp_text.text import CrispTextGpu
    from ui.crisp_text.text_pil import CrispTextPil

    CrispTextAny: TypeAlias = CrispTextPil | CrispTextGpu

from ui.widgets.palette import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    _clamp_rgb,
    compute_disabled_button_colors,
)


class HoverTooltip:
    """Всплывающая архивная подсказка для полного текста обрезанных строк, кнопок и улик."""

    def __init__(self, screen_w: int = 1280, screen_h: int = 720):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.visible = False
        self.mouse_x = 0.0
        self.mouse_y = 0.0
        self.max_w = 430
        self.title_txt = CrispText(
            "",
            0,
            0,
            PALETTE["red_dim"],
            12,
            width=self.max_w - 24,
            bold=True,
            anchor_y="top",
            font_name=FONT_HEADER,
        )
        self.body_txt = CrispText(
            "",
            0,
            0,
            PALETTE["ink"],
            12,
            width=self.max_w - 24,
            multiline=True,
            max_lines=7,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        # Кэш габаритов подсказки, чтобы не перемерять текст на каждом кадре
        self._layout_sig: tuple | None = None
        self._layout_box: tuple[int, int, int, int] = (0, 0, 0, 0)
        self._layout_title_h = 0
        self._layout_body_h = 0

    def clear(self) -> None:
        self.visible = False
        self.title_txt.text = ""
        self.body_txt.text = ""
        self._layout_sig = None

    def set_content(self, body: str, x: float, y: float, title: str = "") -> None:
        clean_body = (body or "").strip()
        clean_title = (title or "").strip()
        if not clean_body and not clean_title:
            self.clear()
            return
        self.visible = True
        self.mouse_x = float(x)
        self.mouse_y = float(y)
        self.title_txt.text = clean_title
        self.body_txt.text = clean_body

    def update_from_items(
        self,
        items: list,
        x: float,
        y: float,
        extra_texts: list[tuple["CrispTextAny", tuple[float, float, float, float]]] | None = None,
    ) -> None:
        for item in items:
            if getattr(item, "visible", True) and getattr(item, "hovered", False):
                tip_body = ""
                tip_title = ""
                if hasattr(item, "get_tooltip"):
                    pair = item.get_tooltip()
                    if pair:
                        tip_title, tip_body = pair
                elif getattr(item, "tooltip_text", ""):
                    tip_body = item.tooltip_text
                elif getattr(item, "was_clipped", False):
                    tip_body = getattr(item, "full_label", "")
                if tip_body or tip_title:
                    self.set_content(tip_body, x, y, title=tip_title)
                    return

        if extra_texts:
            for lbl, (x0, y0, x1, y1) in extra_texts:
                if x0 <= x <= x1 and y0 <= y <= y1 and getattr(lbl, "was_clipped", False):
                    self.set_content(lbl.full_text, x, y)
                    return
        self.clear()

    @staticmethod
    def _exact_block_size(txt: "CrispTextAny") -> tuple[float, int]:
        """Фактические размеры отрендеренной текстуры (с запасным fallback на оценку).

        Оценка measure_rendered_height() занижает высоту PIL-рендера (реальные
        ascent/descent шрифта выше шага estimate_line_step), из-за чего текст
        вылезал за нижнюю грань бокса подсказки.
        """
        w_fn = getattr(txt, "measure_rendered_width_exact", None)
        h_fn = getattr(txt, "measure_rendered_height_exact", None)
        if w_fn is not None and h_fn is not None:
            try:
                return float(w_fn()), int(h_fn())
            except Exception:
                pass
        return float(txt.measure_pixel_width()), int(txt.measure_rendered_height())

    def _compute_layout(self) -> None:
        """Пересчитывает габариты подсказки только при смене содержимого (кэш)."""
        has_title = bool(self.title_txt.text)
        has_body = bool(self.body_txt.text)
        sig = (self.title_txt.text, self.body_txt.text, has_title, has_body)
        if sig == self._layout_sig:
            return

        w_title = self.title_txt.measure_pixel_width() if has_title else 0.0
        w_body = 0.0
        if has_body:
            lines = wrap_text_by_pixel_width(
                self.body_txt.text,
                max_width=self.max_w - 24,
                font_name=self.body_txt.font_name,
                font_size=self.body_txt.font_size,
            )
            w_body = max(
                (
                    measure_text_width(ln, self.body_txt.font_name, self.body_txt.font_size)
                    for ln in lines
                ),
                default=0.0,
            )
        ex_w_title, ex_h_title = self._exact_block_size(self.title_txt) if has_title else (0.0, 0)
        ex_w_body, ex_h_body = self._exact_block_size(self.body_txt) if has_body else (0.0, 0)
        box_w = max(180, min(self.max_w, round(max(w_title, w_body, ex_w_title, ex_w_body)) + 26))
        h_title = (int(ex_h_title) + 4) if has_title else 0
        h_body = int(ex_h_body)
        box_h = max(36, 18 + h_title + h_body)

        self._layout_sig = sig
        self._layout_box = (box_w, box_h, h_title, h_body)
        self._layout_title_h = h_title
        self._layout_body_h = h_body

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        has_title = bool(self.title_txt.text)
        has_body = bool(self.body_txt.text)
        if not (has_title or has_body):
            return

        self._compute_layout()
        box_w, box_h, h_title, _h_body = self._layout_box

        bx = round(self.mouse_x + 16)
        by = round(self.mouse_y - box_h - 14)
        if bx + box_w > self.screen_w - 10:
            bx = round(self.mouse_x - box_w - 14)
        bx = max(10, min(self.screen_w - box_w - 10, bx))
        if by < 10:
            by = round(self.mouse_y + 18)
        by = max(10, min(self.screen_h - box_h - 10, by))

        arcade.draw_lrbt_rectangle_filled(
            bx + 3, bx + box_w + 3, by - 3, by + box_h - 3, (*PALETTE["shadow"], 185)
        )
        arcade.draw_lrbt_rectangle_filled(bx, bx + box_w, by, by + box_h, (*PALETTE["paper"], 252))
        arcade.draw_lrbt_rectangle_outline(
            bx, bx + box_w, by, by + box_h, PALETTE["folder_dark"], 2
        )
        arcade.draw_lrbt_rectangle_outline(
            bx + 3, bx + box_w - 3, by + 3, by + box_h - 3, (*PALETTE["ink_soft"], 120), 1
        )

        cur_y = by + box_h - 9
        if has_title:
            self.title_txt.x = bx + 12
            self.title_txt.y = cur_y
            self.title_txt.draw()
            cur_y -= h_title
        if has_body:
            self.body_txt.x = bx + 12
            self.body_txt.y = cur_y
            self.body_txt.draw()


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