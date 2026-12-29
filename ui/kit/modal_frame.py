"""Единый каркас модальных окон: затемнение, заголовок, явная кнопка «Закрыть», ESC."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from ui.crisp_text import CrispText
from ui.layout import Rect, centered_rect
from ui.widgets.button import UIButton
from ui.widgets.palette import FONT_HEADER, PALETTE
from ui.widgets.primitives import draw_bakelite_casing, draw_dossier_panel


class ModalFrame:
    """Общая оболочка для модалок с чистыми отступами и кнопкой закрытия."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        w: int,
        h: int,
        title: str,
        *,
        theme: str = "paper",  # "paper" | "dark"
        subtitle: str = "",
        close_label: str = "Закрыть",
    ):
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.theme = theme
        self.rect: Rect = centered_rect(screen_w, screen_h, w, h, margin_x=24, margin_y=24)

        rx, ry, rw, rh = self.rect.as_int_tuple()
        self.header_h = 46
        self.content_rect = Rect(rx + 20, ry + 18, rw - 40, rh - self.header_h - 30)

        t_col = PALETTE["amber_dial"] if theme == "dark" else PALETTE["red_dim"]
        s_col = PALETTE["paper_dark"] if theme == "dark" else PALETTE["ink_soft"]
        self.title_txt = CrispText(
            title,
            rx + 22,
            ry + rh - self.header_h // 2 + (5 if subtitle else 0),
            t_col,
            15,
            width=max(120, rw - 170),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.subtitle_txt = CrispText(
            subtitle,
            rx + 22,
            ry + rh - self.header_h + 10,
            s_col,
            12,
            width=max(120, rw - 170),
            anchor_y="center",
            font_name=FONT_HEADER,
        )
        self.close_btn = UIButton(
            rx + rw - 126,
            ry + rh - 38,
            106,
            30,
            close_label,
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"] if theme == "dark" else PALETTE["folder_dark"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )

    def set_title(self, title: str, subtitle: str | None = None) -> None:
        self.title_txt.text = str(title or "")
        if subtitle is not None:
            self.subtitle_txt.text = str(subtitle)

    def is_outside(self, px: float, py: float) -> bool:
        return not self.rect.contains(px, py)

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.close_btn.on_mouse_motion(px, py)

    def draw_backdrop_and_frame(self) -> None:
        if arcade is None:
            return
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 184))
        rx, ry, rw, rh = self.rect.as_int_tuple()
        if self.theme == "dark":
            draw_bakelite_casing(rx, ry, rw, rh, screen_h=0)
            arcade.draw_line(
                rx + 18,
                ry + rh - self.header_h,
                rx + rw - 18,
                ry + rh - self.header_h,
                PALETTE["slate_border"],
                1,
            )
        else:
            draw_dossier_panel(rx, ry, rw, rh, title_bar=False, ruled=False, margin_line=False)
            arcade.draw_line(
                rx + 18,
                ry + rh - self.header_h,
                rx + rw - 18,
                ry + rh - self.header_h,
                PALETTE["paper_rule"],
                1,
            )
        self.title_txt.draw()
        if self.subtitle_txt.text:
            self.subtitle_txt.draw()
        self.close_btn.draw()
