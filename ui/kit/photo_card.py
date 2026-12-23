"""Совместимая карточка с портретом: точная ширина бирок, безопасный рендер и нормальный ритм строк."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText, estimate_line_step, measure_text_width
from ui.widgets.palette import FONT_BOOK, FONT_HEADER, FONT_MONO, PALETTE
from ui.widgets.primitives import draw_texture_safe


def _initials(name: str) -> str:
    parts = [p for p in str(name or "").split() if p]
    if not parts:
        return "?"
    if len(parts) == 1:
        return parts[0][:2].upper()
    return (parts[0][0] + parts[-1][0]).upper()


class PhotoCard:
    """Фотокарточка архивного дела с непересекающимися бейджем, номером и двухстрочной подписью."""

    def __init__(
        self,
        x: float,
        y: float,
        w: float,
        h: float,
        char_id: str,
        name: str,
        action_id: str,
        *,
        sublabel: str = "",
        badge: str = "",
        badge_tone: str = "",
        corner_num: int = 0,
        selected: bool = False,
        enabled: bool = True,
        tooltip_text: str = "",
        loader=None,
    ):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.char_id = char_id
        self.name = str(name or "")
        self.action_id = action_id
        self.sublabel = str(sublabel or "")
        self.badge = str(badge or "")
        self.badge_tone = badge_tone
        self.corner_num = int(corner_num or 0)
        self.selected = bool(selected)
        self.enabled = bool(enabled)
        self.hovered = False
        self.visible = True
        self.tooltip_text = str(tooltip_text or self.name)
        self.loader = loader

        # Реальный вертикальный ритм для 1 или 2 строк подписи
        name_step = estimate_line_step(11)
        sub_step = estimate_line_step(10) if self.sublabel else 0
        self.caption_h = max(28, name_step + sub_step + (8 if self.sublabel else 4))
        photo_pad = 6
        self._photo_box = (
            self.x + photo_pad,
            self.y + self.caption_h,
            max(16, self.w - photo_pad * 2),
            max(16, self.h - self.caption_h - photo_pad),
        )

        if self.sublabel:
            name_y = self.y + self.caption_h - name_step * 0.5 - 2
            sub_y = self.y + sub_step * 0.5 + 2
        else:
            name_y = self.y + self.caption_h * 0.5
            sub_y = self.y + 8

        self._name_txt = CrispText(
            self.name,
            self.x + self.w * 0.5,
            name_y,
            PALETTE["ink"],
            11,
            width=max(24, self.w - 10),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self._sub_txt = CrispText(
            self.sublabel,
            self.x + self.w * 0.5,
            sub_y,
            PALETTE["ink_soft"],
            10,
            width=max(24, self.w - 10),
            anchor_x="center",
            anchor_y="center",
            font_name=FONT_MONO,
        )
        self._initials_txt = CrispText(
            _initials(self.name),
            self._photo_box[0] + self._photo_box[2] * 0.5,
            self._photo_box[1] + self._photo_box[3] * 0.5,
            PALETTE["paper"],
            18,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self._badge_txt = CrispText(
            self.badge,
            0,
            0,
            PALETTE["paper"],
            10,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self._num_txt = CrispText(
            str(self.corner_num) if self.corner_num > 0 else "",
            0,
            0,
            PALETTE["paper"],
            10,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )

    def get_tooltip(self) -> tuple[str, str] | None:
        return ("", self.tooltip_text) if self.tooltip_text else None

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

    def _badge_colors(self) -> tuple[tuple[int, int, int], tuple[int, int, int]]:
        tone = self.badge_tone
        if tone == "red":
            return PALETTE["stamp_red"], PALETTE["paper"]
        if tone == "green":
            return PALETTE["ok_green"], PALETTE["paper"]
        if tone == "amber":
            return PALETTE["warn_amber"], PALETTE["paper"]
        return PALETTE["bakelite"], PALETTE["paper"]

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        lift = 0
        x0, y0 = self.x, self.y + lift
        x1, y1 = x0 + self.w, y0 + self.h

        arcade.draw_lrbt_rectangle_filled(
            x0 + 2, x1 + 2, self.y - 2, self.y + self.h - 2, (*PALETTE["shadow"], 120)
        )
        fill = PALETTE["paper_soft"] if self.enabled else PALETTE["paper_aged"]
        brd = (
            PALETTE["stamp_red"]
            if self.selected
            else (PALETTE["gold"] if (self.hovered and self.enabled) else PALETTE["photo_border"])
        )
        arcade.draw_lrbt_rectangle_filled(x0, x1, y0, y1, fill)
        arcade.draw_lrbt_rectangle_outline(x0, x1, y0, y1, brd, 2 if (self.selected or self.hovered) else 1)

        bx, by, bw, bh = self._photo_box[0], self._photo_box[1] + lift, self._photo_box[2], self._photo_box[3]
        arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, PALETTE["slate_card"])

        tex = None
        if self.loader is not None:
            try:
                tex = self.loader.get_character_texture(self.char_id, "neutral")
            except Exception:
                tex = None

        drawn = False
        if tex is not None:
            tw = max(1.0, float(getattr(tex, "width", 1) or 1))
            th = max(1.0, float(getattr(tex, "height", 1) or 1))
            scale = min((bw - 2) / tw, (bh - 2) / th)
            dw, dh = tw * scale, th * scale
            drawn = draw_texture_safe(tex, bx + bw * 0.5, by + bh * 0.5, dw, dh)
        if not drawn:
            self._initials_txt.x = bx + bw * 0.5
            self._initials_txt.y = by + bh * 0.5
            self._initials_txt.draw()

        # Номер в верхнем левом углу, бирка строго в нижнем правом углу фото — НЕ сталкиваются!
        if self.corner_num > 0:
            ncx, ncy = bx + 12, by + bh - 12
            arcade.draw_circle_filled(ncx, ncy, 10, PALETTE["stamp_red"])
            arcade.draw_circle_outline(ncx, ncy, 10, PALETTE["paper"], 1)
            self._num_txt.x = ncx
            self._num_txt.y = ncy
            self._num_txt.draw()

        if self.badge:
            bg, fg = self._badge_colors()
            text_w = measure_text_width(self.badge, font_name=FONT_MONO, font_size=10, bold=True)
            pill_w = min(bw - 6, round(text_w + 12))
            pill_h = 18
            px1 = bx + bw - 3
            px0 = px1 - pill_w
            py0 = by + 3
            py1 = py0 + pill_h
            arcade.draw_lrbt_rectangle_filled(px0, px1, py0, py1, bg)
            self._badge_txt.color = fg
            self._badge_txt.width = max(16, int(pill_w - 6))
            self._badge_txt.x = px0 + pill_w * 0.5
            self._badge_txt.y = py0 + pill_h * 0.5
            self._badge_txt.draw()

        name_base_y = (
            self.y + self.caption_h - estimate_line_step(11) * 0.5 - 2
            if self.sublabel
            else self.y + self.caption_h * 0.5
        )
        self._name_txt.y = name_base_y + lift
        self._name_txt.color = PALETTE["red_dim"] if self.selected else (
            PALETTE["ink"] if self.enabled else PALETTE["ink_muted"]
        )
        self._name_txt.draw()
        if self.sublabel:
            self._sub_txt.y = self.y + estimate_line_step(10) * 0.5 + 2 + lift
            self._sub_txt.draw()
