"""Тёмная атмосферная сцена на сеновале с безопасной постраничной пагинацией."""

from __future__ import annotations

import math

import arcade

from core.audio_manager import AudioManager
from core.text_utils import paginate_text
from data.bed_scenes import bed_image_rel_path, get_bed_scene, load_bed_config
from data.config_loader import get_game_config, get_ui_layout_section
from ui.crisp_text import wrap_text_by_pixel_width
from ui.layout import centered_rect
from ui.texture_loader import TextureLoader
from ui.widgets import FONT_BODY, FONT_HEADER, FONT_MONO, PALETTE, CrispText, UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


def _paginate_hayloft(text: str, width: int = 920, max_lines: int = 4) -> list[str]:
    return paginate_text(
        text,
        max_lines_per_page=max_lines,
        preserve_sentences=False,
        wrap_fn=lambda block: wrap_text_by_pixel_width(
            block, max_width=width, font_name=FONT_BODY, font_size=15
        ),
    )


class HayloftView(arcade.View):
    """Атмосферная сцена на сеновале: только CrispText, чистый лист и плавная пагинация."""

    def __init__(
        self,
        partner_name: str,
        scene_text: str,
        loader: TextureLoader,
        audio: AudioManager,
        on_finish,
        char_id: str = "",
    ):
        super().__init__()
        self.partner_name = partner_name
        self.audio = audio
        self.on_finish = on_finish

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("hayloft")

        panel_cfg = lay.get("text_panel")
        if isinstance(panel_cfg, (list, tuple)) and len(panel_cfg) == 4 and self.screen_w == 1280:
            panel_rect = centered_rect(
                self.screen_w,
                self.screen_h,
                max(560, int(panel_cfg[2])),
                max(176, int(panel_cfg[3])),
                margin_x=80,
                margin_y=28,
            )
            px, _py, pw, ph = panel_rect.as_int_tuple()
            self.text_panel = (px, 84, pw, ph)
        else:
            pw = min(980, max(560, self.screen_w - 220))
            px = (self.screen_w - pw) // 2
            self.text_panel = (px, 84, pw, 180)

        px, py, pw, ph = self.text_panel
        text_w = max(320, pw - 72)
        self.pages = _paginate_hayloft(scene_text, width=text_w, max_lines=4)
        self.page_idx = 0

        self.audio.play_music("night_ambient", volume=0.45)

        self.bg_list = arcade.SpriteList()
        bg_tex = loader.get_texture("desk_ready/hayloft_bg.png")
        if bg_tex:
            sp = arcade.Sprite(bg_tex)
            sp.center_x = self.screen_w // 2
            sp.center_y = self.screen_h // 2
            sp.scale_x = self.screen_w / max(1, sp.width)
            sp.scale_y = self.screen_h / max(1, sp.height)
            self.bg_list.append(sp)

        self.phase = "pages"
        self._bed_sprite: arcade.Sprite | None = None
        self._bed_list = arcade.SpriteList()
        self._bed_t = 0.0
        self._bed_base_y = 0.0
        self._bed_amp = 0.0
        self._bed_period = 0.8
        self._bed_wave = "sine"
        bed_scene = None
        if char_id:
            try:
                cfg = load_bed_config(loader.source.asset_dir)
                bed_scene = get_bed_scene(cfg, char_id, loader.source.asset_dir)
            except Exception:
                bed_scene = None
        if bed_scene:
            head_tex = loader.get_texture(bed_image_rel_path(char_id))
            if head_tex is not None:
                self._bed_sprite = arcade.Sprite(head_tex)
                self._bed_sprite.center_x = float(bed_scene["x"])
                self._bed_sprite.center_y = self.screen_h - float(bed_scene["y"])
                self._bed_sprite.scale = float(bed_scene.get("scale", 1.0))
                self._bed_list.append(self._bed_sprite)
                self._bed_base_y = self._bed_sprite.center_y
                self._bed_amp = float(bed_scene.get("amp", 9.0))
                self._bed_period = max(0.2, float(bed_scene.get("period", 0.8)))
                self._bed_wave = str(bed_scene.get("wave", "sine")).split()[0]
                self.phase = "bed"

                self._bed_moan_full = str(bed_scene.get("text", "ах ах..."))
                self.bed_moan = CrispText(
                    "",
                    self.screen_w // 2,
                    self.screen_h // 2,
                    PALETTE["paper"],
                    17,
                    anchor_x="center",
                    anchor_y="center",
                    bold=True,
                    font_name=FONT_HEADER,
                )
                self._bed_side = 1
                self._bed_side_t = 0.0
                self._bed_side_period = 1.2
                self._bed_shown = 0.0
                self._bed_moan_last_int = -1

        self.bed_hint_txt = CrispText(
            "ПРОБЕЛ или клик — продолжить",
            self.screen_w // 2,
            26,
            (*PALETTE["paper_dark"], 205),
            12,
            anchor_x="center",
            anchor_y="center",
            font_name=FONT_MONO,
        )
        self.title_txt = CrispText(
            f"Ночной сеновал  ·  {partner_name}",
            self.screen_w // 2,
            self.screen_h - 46,
            PALETTE["amber_dial"],
            18,
            width=max(400, self.screen_w - 160),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.body_txt = CrispText(
            self.pages[0],
            px + pw // 2,
            py + ph - 26,
            PALETTE["paper"],
            15,
            width=text_w,
            multiline=True,
            max_lines=5,
            anchor_x="center",
            anchor_y="top",
            align="center",
            font_name=FONT_BODY,
        )
        self.page_txt = CrispText(
            "",
            px + pw - 22,
            py + 16,
            PALETTE["paper_dark"],
            12,
            anchor_x="right",
            anchor_y="center",
            font_name=FONT_MONO,
        )
        btn_w = 320
        self.back_btn = UIButton(
            (self.screen_w - btn_w) // 2,
            24,
            btn_w,
            42,
            "Далее",
            "next",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self._sync_page()

    def _sync_page(self) -> None:
        self.body_txt.text = self.pages[self.page_idx]
        if len(self.pages) > 1:
            current = self.pages[self.page_idx].rstrip()
            continues = self.page_idx + 1 < len(self.pages) and not current.endswith(
                (".", "!", "?", "…", "»", "\"", "'")
            )
            prefix = "Продолжение · " if continues else ""
            self.page_txt.text = f"{prefix}Страница {self.page_idx + 1} из {len(self.pages)}"
        else:
            self.page_txt.text = ""
        if self.page_idx + 1 < len(self.pages):
            self.back_btn.set_label("Читать дальше")
        else:
            self.back_btn.set_label("Вернуться в кабинет")

    def _advance(self) -> None:
        if self.phase == "bed":
            self.phase = "pages"
            return
        if self.page_idx + 1 < len(self.pages):
            self.page_idx += 1
            self._sync_page()
        else:
            self.on_finish()

    def _calc_bob_offset(self, phase: float) -> float:
        amp = self._bed_amp
        wave = getattr(self, "_bed_wave", "sine")
        if wave == "bounce":
            return -amp * abs(math.sin(math.pi * phase))
        if wave == "pulse":
            return -amp * (math.sin(math.pi * phase) ** 4)
        if wave == "sawtooth":
            return -amp * (2.0 * phase - 1.0)
        if wave == "triangle":
            return -amp * (1.0 - 4.0 * abs(round(phase - 0.25) - (phase - 0.25)))
        return -amp * math.sin(2.0 * math.pi * phase)

    def on_update(self, dt: float) -> None:
        if self.phase != "bed" or self._bed_sprite is None:
            return
        self._bed_t += dt
        phase = (self._bed_t / self._bed_period) % 1.0
        self._bed_sprite.center_y = self._bed_base_y + self._calc_bob_offset(phase)

        self._bed_side_t += dt
        if self._bed_side_t >= self._bed_side_period:
            self._bed_side_t = 0.0
            self._bed_side = -self._bed_side
            self._bed_shown = 0.0
            self._bed_moan_last_int = -1

        margin = 90
        moan_x = self._bed_sprite.center_x + self._bed_side * 150
        self.bed_moan.x = max(margin, min(self.screen_w - margin, moan_x))
        self.bed_moan.y = min(self.screen_h - 60, self._bed_sprite.center_y + 60)

        full = self._bed_moan_full
        if self._bed_shown < len(full):
            self._bed_shown = min(float(len(full)), self._bed_shown + 9.0 * dt)
            n = int(self._bed_shown)
            if n != self._bed_moan_last_int:
                self._bed_moan_last_int = n
                self.bed_moan.text = full[:n]

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.back_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.phase == "bed":
            self._advance()
            return
        if self.back_btn.contains(x, y):
            self._advance()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE:
            self.on_finish()
        elif key in (arcade.key.SPACE, arcade.key.ENTER):
            self._advance()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 12, 18))
        self.bg_list.draw()

        if self.phase == "bed":
            self._bed_list.draw()
            self.bed_moan.draw()
            self.bed_hint_txt.draw()
            return

        px, py, pw, ph = self.text_panel
        arcade.draw_lrbt_rectangle_filled(px, px + pw, py, py + ph, (16, 14, 12, 230))
        arcade.draw_lrbt_rectangle_outline(px, px + pw, py, py + ph, PALETTE["gold"], 1)

        self.title_txt.draw()
        self.body_txt.draw()
        if self.page_txt.text:
            self.page_txt.draw()
        self.back_btn.draw()
