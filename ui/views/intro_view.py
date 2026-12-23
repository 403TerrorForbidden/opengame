"""Сюжетная заставка: 4 слайда с плавным появлением и спокойной типографикой."""

from __future__ import annotations

import arcade

from core.audio_manager import AudioManager
from data.config_loader import get_game_config, get_ui_layout_section
from ui.crisp_text import warm_objects
from ui.texture_loader import TextureLoader
from ui.widgets import FONT_BODY, FONT_HEADER, FONT_MONO, PALETTE, CrispText, UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

INTRO_SLIDES = [
    {
        "file": "desk_ready/intro_1.png",
        "fallback": "raw_props/intro_1.jpg",
        "title": "Октябрь 1986 года · Совхоз «Заря-12»",
        "text": "Затяжные дожди размыли единственную гать до райцентра.\nОтдалённый таёжный посёлок оказался отрезан от большой земли.",
    },
    {
        "file": "desk_ready/intro_2.png",
        "fallback": "raw_props/intro_2.jpg",
        "title": "Пропавший участковый",
        "text": "Три дня назад лейтенант Пётр Громов ушёл в ночной обход и не вернулся.\nМестные прячут глаза, но вполголоса твердят о зловещей старой мельнице.",
    },
    {
        "file": "desk_ready/intro_3.png",
        "fallback": "raw_props/intro_3.jpg",
        "title": "Пепел Первого Хлеба",
        "text": "Каждую ночь над тайгой поднимается горький сладковатый дым.\nТрое сектантов готовят древний обряд — пока их печь не разгорелась в полную силу.",
    },
    {
        "file": "desk_ready/intro_4.png",
        "fallback": "raw_props/intro_4.jpg",
        "title": "Дело № 14/86 принято к производству",
        "text": "На столе лежит табельный наган, потёртый журнал и обрывок рапорта Громова.\nРаспознайте трёх сектантов и завоюйте доверие села, пока обряд не достиг 100%.",
    },
]


class IntroCutsceneView(arcade.View):
    """Вступительная сцена: свободный кадр, чистая карточка текста и точки прогресса."""

    def __init__(self, loader: TextureLoader, audio: AudioManager, on_finish):
        super().__init__()
        self.loader = loader
        self.audio = audio
        self.on_finish = on_finish
        self.slide_idx = 0
        self.alpha = 0.0
        self.tex_loaded_for_slide = False
        self._texts_warm = False

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("intro")

        tp_cfg = lay.get("text_panel_rect")
        if isinstance(tp_cfg, (list, tuple)) and len(tp_cfg) == 4 and self.screen_w == 1280:
            pw = min(1000, max(560, int(tp_cfg[2])))
            ph = max(148, int(tp_cfg[3]))
            px = (self.screen_w - pw) // 2
            self.text_panel_rect = (px, 68, pw, ph)
        else:
            pw = min(1000, max(560, self.screen_w - 240))
            px = (self.screen_w - pw) // 2
            self.text_panel_rect = (px, 68, pw, 152)

        px, py, pw, ph = self.text_panel_rect
        self.audio.play_once("intro_sad", volume=0.55)

        self.bg_list = arcade.SpriteList()
        self.bg_sprite: arcade.Sprite | None = None

        self.title_txt = CrispText(
            "",
            px + pw // 2,
            py + ph - 32,
            PALETTE["amber_dial"],
            18,
            width=max(400, pw - 56),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.body_txt = CrispText(
            "",
            px + pw // 2,
            py + ph - 60,
            PALETTE["paper"],
            15,
            width=max(400, pw - 72),
            multiline=True,
            max_lines=3,
            anchor_x="center",
            anchor_y="top",
            align="center",
            font_name=FONT_BODY,
        )
        self.hint_txt = CrispText(
            "Клик или ПРОБЕЛ — следующий кадр",
            self.screen_w // 2,
            32,
            PALETTE["paper_dark"],
            12,
            anchor_x="center",
            anchor_y="center",
            font_name=FONT_MONO,
        )
        self.skip_btn = UIButton(
            self.screen_w - 188,
            self.screen_h - 56,
            160,
            36,
            "Пропустить",
            "skip",
            bg_color=PALETTE["bakelite"],
            hover_color=PALETTE["bakelite_hi"],
            border_color=PALETTE["slate_border"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self._load_slide(0)

    def _try_bind_slide_texture(self) -> None:
        if self.tex_loaded_for_slide:
            return
        slide = INTRO_SLIDES[self.slide_idx]
        tex = self.loader.get_texture(slide["file"]) or self.loader.get_texture(slide["fallback"])
        if tex:
            sp = arcade.Sprite(tex)
            sp.center_x = self.screen_w // 2
            sp.center_y = self.screen_h // 2
            sp.scale_x = self.screen_w / max(1, tex.width)
            sp.scale_y = self.screen_h / max(1, tex.height)
            self.bg_list.clear()
            self.bg_list.append(sp)
            self.bg_sprite = sp
            self.tex_loaded_for_slide = True

    def _load_slide(self, idx: int) -> None:
        self.slide_idx = idx
        self.alpha = 0.0
        self.tex_loaded_for_slide = False
        self.bg_list.clear()
        self.bg_sprite = None
        slide = INTRO_SLIDES[idx]
        self.title_txt.text = slide["title"]
        self.body_txt.text = slide["text"]
        self._try_bind_slide_texture()

    def _finish(self) -> None:
        self.audio.stop_current()
        self.on_finish()

    def on_update(self, delta_time: float) -> None:
        if not self._texts_warm:
            self._texts_warm = warm_objects(self, budget_ms=5.0)
        self.loader.poll_ready()
        self._try_bind_slide_texture()
        if self.alpha < 255.0:
            self.alpha = min(255.0, self.alpha + 115.0 * delta_time)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.skip_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.skip_btn.contains(x, y):
            self._finish()
            return
        if self.alpha < 140.0:
            self.alpha = 255.0
            return
        if self.slide_idx + 1 < len(INTRO_SLIDES):
            self._load_slide(self.slide_idx + 1)
        else:
            self._finish()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE:
            self._finish()
        elif key in (arcade.key.SPACE, arcade.key.ENTER, arcade.key.RIGHT):
            self.on_mouse_press(0, 0, arcade.MOUSE_BUTTON_LEFT, 0)

    def _draw_slide_dots(self, cx: float, y: float, alpha: int) -> None:
        n = len(INTRO_SLIDES)
        spacing = 18
        start_x = cx - spacing * (n - 1) * 0.5
        for i in range(n):
            dx = start_x + i * spacing
            if i == self.slide_idx:
                arcade.draw_circle_filled(dx, y, 4.5, (*PALETTE["amber_dial"], alpha))
            else:
                arcade.draw_circle_outline(dx, y, 3.5, (*PALETTE["paper_dark"], min(170, alpha)), 1)

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (14, 11, 9))
        if self.bg_sprite is not None:
            self.bg_sprite.alpha = int(self.alpha)
            self.bg_list.draw()

        a = int(self.alpha)
        px, py, pw, ph = self.text_panel_rect
        arcade.draw_lrbt_rectangle_filled(px, px + pw, py, py + ph, (14, 11, 9, min(228, a)))
        arcade.draw_lrbt_rectangle_outline(px, px + pw, py, py + ph, (*PALETTE["gold"], min(195, a)), 1)

        self.title_txt.color = (*PALETTE["amber_dial"], a)
        self.body_txt.color = (*PALETTE["paper"], a)
        self.title_txt.draw()
        self.body_txt.draw()
        self._draw_slide_dots(px + pw // 2, py + 18, a)

        self.hint_txt.draw()
        self.skip_btn.draw()
