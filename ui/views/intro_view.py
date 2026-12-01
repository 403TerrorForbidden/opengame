import arcade

from core.audio_manager import AudioManager
from ui.crisp_text import warm_objects
from ui.texture_loader import TextureLoader
from data.config_loader import get_game_config, get_ui_layout_section
from ui.widgets import FONT_BODY, FONT_HEADER, FONT_MONO, PALETTE, CrispText, UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

INTRO_SLIDES = [
    {
        "file": "desk_ready/intro_1.png",
        "fallback": "raw_props/intro_1.jpg",
        "title": "ОКТЯБРЬ 1986 ГОДА. СОВХОЗ «ЗАРЯ-12»",
        "text": "Затяжные дожди размыли единственную гать до райцентра.\nОтдалённый таёжный посёлок оказался отрезан от большой земли.",
    },
    {
        "file": "desk_ready/intro_2.png",
        "fallback": "raw_props/intro_2.jpg",
        "title": "ПРОПАВШИЙ УЧАСТКОВЫЙ",
        "text": "Три дня назад лейтенант Пётр Громов ушёл в ночной обход и не вернулся.\nМестные прячут глаза, но вполголоса твердят о зловещей старой мельнице.",
    },
    {
        "file": "desk_ready/intro_3.png",
        "fallback": "raw_props/intro_3.jpg",
        "title": "ПЕПЕЛ ПЕРВОГО ХЛЕБА",
        "text": "Каждую ночь над тайгой поднимается горький сладковатый дым.\nТрое сектантов готовят древний обряд — пока их печь не разгорелась в полную силу.",
    },
    {
        "file": "desk_ready/intro_4.png",
        "fallback": "raw_props/intro_4.jpg",
        "title": "ДЕЛО № 14/86 ПРИНЯТО К ПРОИЗВОДСТВУ",
        "text": "На столе лежит табельный наган, потёртый журнал и обрывок рапорта Громова.\nРаспознайте трёх сектантов и завоюйте доверие села, пока обряд не достиг 100%.",
    },
]


class IntroCutsceneView(arcade.View):
    """Сюжетная заставка: 4 слайда без устаревшего упоминания о 5 сутках."""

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
        tp = lay.get("text_panel_rect", [140, 68, self.screen_w - 280, 150])
        self.text_panel_rect = (int(tp[0]), int(tp[1]), int(tp[2]), int(tp[3]))
        t_pos = lay.get("title_pos", [self.screen_w // 2, 192])
        b_pos = lay.get("text_pos", [self.screen_w // 2, 162])
        h_pos = lay.get("hint_pos", [self.screen_w // 2, 32])
        sb = lay.get("skip_btn", [self.screen_w - 195, self.screen_h - 56, 170, 36])

        self.audio.play_once("intro_sad", volume=0.55)

        self.bg_list = arcade.SpriteList()
        self.bg_sprite: arcade.Sprite | None = None

        self.title_txt = CrispText(
            "",
            int(t_pos[0]),
            int(t_pos[1]),
            PALETTE["amber_dial"],
            19,
            width=max(400, self.text_panel_rect[2] - 40),
            anchor_x="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.body_txt = CrispText(
            "",
            int(b_pos[0]),
            int(b_pos[1]),
            PALETTE["paper"],
            15,
            width=max(400, self.text_panel_rect[2] - 60),
            multiline=True,
            max_lines=3,
            anchor_x="center",
            anchor_y="top",
            align="center",
            font_name=FONT_BODY,
        )
        self.hint_txt = CrispText(
            "Кликните мышью или нажмите ПРОБЕЛ для следующего кадра...",
            int(h_pos[0]),
            int(h_pos[1]),
            PALETTE["paper_dark"],
            12,
            anchor_x="center",
            font_name=FONT_MONO,
        )
        self.skip_btn = UIButton(
            int(sb[0]),
            int(sb[1]),
            int(sb[2]),
            int(sb[3]),
            "Пропустить >>",
            "skip",
            bg_color=PALETTE["bakelite"],
            hover_color=PALETTE["panel_dark"],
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
        self.title_txt.text = f"[{idx + 1}/{len(INTRO_SLIDES)}]  {slide['title']}"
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

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (14, 11, 9))
        if self.bg_sprite is not None:
            self.bg_sprite.alpha = int(self.alpha)
            self.bg_list.draw()

        a = int(self.alpha)
        px, py, pw, ph = self.text_panel_rect
        arcade.draw_lrbt_rectangle_filled(px, px + pw, py, py + ph, (14, 11, 9, min(232, a)))
        arcade.draw_lrbt_rectangle_outline(px, px + pw, py, py + ph, (165, 130, 80, a), 2)

        self.title_txt.color = (*PALETTE["amber_dial"], a)
        self.body_txt.color = (*PALETTE["paper"], a)
        self.title_txt.draw()
        self.body_txt.draw()

        self.hint_txt.draw()
        self.skip_btn.draw()
