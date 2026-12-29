"""Анонимная записка на столе: плавное разворачивание, on_mouse_motion и явная кнопка «Закрыть»."""

from __future__ import annotations

import arcade

from core.entities import GameState
from ui.texture_loader import TextureLoader
from ui.widgets.button import UIButton
from ui.widgets.palette import FONT_HEADER, PALETTE

_STAGE_TIME = 0.30


def _panel_texture(img, box) -> arcade.Texture:
    try:
        return arcade.Texture(img.crop(box))
    except Exception:
        return arcade.Texture(img)


def _ease_out(p: float) -> float:
    if p >= 1.0:
        return 1.0
    return 1.0 - (1.0 - p) * (1.0 - p)


class NoteOverlay:
    """Анонимная записка: разворачивается вчетверо, закрывается кликом или кнопкой."""

    def __init__(
        self,
        state: GameState,
        screen_w: int,
        screen_h: int,
        loader: TextureLoader,
        audio=None,
    ):
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.loader = loader
        self.audio = audio
        self._folded_tex = loader.get_folded_note_texture()
        self._panel_texs: list[arcade.Texture] = []
        self._panel_wh: tuple[int, int] = (0, 0)
        self._note_sig: str | None = None
        self._build_future = None
        self._anim_t = 0.0
        self._open = False
        self._stages_played = 0

        self.close_btn = UIButton(
            screen_w - 156,
            screen_h - 54,
            126,
            34,
            "Закрыть",
            "close",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper_soft"],
            border_color=PALETTE["folder_dark"],
            text_color=PALETTE["ink"],
            font_size=12,
            font_name=FONT_HEADER,
        )

    def reset_animation(self) -> None:
        self._anim_t = 0.0
        self._open = False
        self._stages_played = 0

    def _refresh_note(self) -> None:
        note = self.state.active_note
        sig = note.text if note else None
        if sig == self._note_sig:
            return
        self._note_sig = sig
        self._panel_texs = []
        self._build_future = None
        self.reset_animation()
        if note is None:
            return
        font_dir = self.loader.source.asset_dir / "fonts"
        self._build_future = self.loader.source.submit(
            _build_note_image, note.text, str(font_dir)
        )

    def _collect_built_image(self) -> None:
        if self._build_future is None or not self._build_future.done():
            return
        img = None
        try:
            img = self._build_future.result()
        except Exception:
            img = None
        self._build_future = None
        if img is None:
            return
        w, h = img.size
        mx, my = w // 2, h // 2
        self._panel_wh = (mx, my)
        boxes = [(0, 0, mx, my), (mx, 0, w, my), (0, my, mx, h), (mx, my, w, h)]
        self._panel_texs = [_panel_texture(img, box) for box in boxes]
        self.reset_animation()

    def update(self, dt: float) -> None:
        self._refresh_note()
        self._collect_built_image()
        if not self._panel_texs:
            return
        if not self._open:
            self._anim_t += dt
            total = _STAGE_TIME * 2
            stage = min(2, int(self._anim_t / _STAGE_TIME)) if self._anim_t < total else 2
            while self._stages_played <= stage and self._stages_played < 3:
                if self.audio is not None:
                    self.audio.play_sfx("paper", volume=0.4)
                self._stages_played += 1
            if self._anim_t >= total:
                self._open = True

    def skip_to_open(self) -> None:
        self._anim_t = _STAGE_TIME * 2
        self._open = True
        self._stages_played = 3

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float):
        if self.close_btn.contains(x, y):
            return "close"
        if not self._panel_texs:
            return True
        if self._open:
            return "close"
        self.skip_to_open()
        return True

    def _sheet_rect(self) -> tuple[float, float, int, int]:
        pw, ph = self._panel_wh
        left = self.screen_w / 2.0 - pw
        bottom = self.screen_h / 2.0 - ph
        return left, bottom, pw * 2, ph * 2

    def _draw_rect(self, tex, cx, cy, w, h) -> None:
        arcade.draw_texture_rect(tex, arcade.XYWH(cx, cy, w, h))

    def draw(self) -> None:
        self._refresh_note()
        self._collect_built_image()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 8, 6, 186))
        if not self._panel_texs:
            if self._folded_tex is not None:
                ftex = self._folded_tex
                size = min(self.screen_w, self.screen_h) * 0.22
                ratio = ftex.image.size[1] / max(1, ftex.image.size[0])
                self._draw_rect(
                    ftex, self.screen_w / 2.0, self.screen_h / 2.0, size, size * ratio
                )
            self.close_btn.draw()
            return
        left, bottom, sheet_w, sheet_h = self._sheet_rect()
        pw, ph = self._panel_wh
        tl_cx, tl_cy = left + pw / 2.0, bottom + sheet_h - ph / 2.0
        tr_cx = left + sheet_w - pw / 2.0
        bl_cy = bottom + ph / 2.0

        arcade.draw_lrbt_rectangle_filled(
            left + 6, left + sheet_w + 6, bottom - 8, bottom + sheet_h - 8, (0, 0, 0, 110)
        )

        if self._open:
            p_flap, p_bottom = 1.0, 1.0
        else:
            p_flap = _ease_out(max(0.0, min(1.0, self._anim_t / _STAGE_TIME)))
            p_bottom = _ease_out(
                max(0.0, min(1.0, (self._anim_t - _STAGE_TIME) / _STAGE_TIME))
            )

        self._draw_rect(self._panel_texs[0], tl_cx, tl_cy, pw, ph)
        if p_flap > 0.0:
            cx = tl_cx + (tr_cx - tl_cx) * p_flap
            self._draw_rect(self._panel_texs[1], cx, tl_cy, pw, ph)
        if p_bottom > 0.0:
            cy = tl_cy + (bl_cy - tl_cy) * p_bottom
            self._draw_rect(self._panel_texs[2], tl_cx, cy, pw, ph)
            self._draw_rect(self._panel_texs[3], tr_cx, cy, pw, ph)
        self.close_btn.draw()


def _build_note_image(text: str, font_dir: str):
    from data import procedural_assets as proc

    return proc.build_unfolded_note_image(text, font_dir)
