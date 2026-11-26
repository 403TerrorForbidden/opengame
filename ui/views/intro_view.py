import arcade
from core.audio_manager import AudioManager
from data.asset_loader import AsyncAssetLoader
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

    def __init__(self, loader: AsyncAssetLoader, audio: AudioManager, on_finish):
        super().__init__()
        self.loader = loader
        self.audio = audio
        self.on_finish = on_finish
        self.slide_idx = 0
        self.alpha = 0.0
        self.tex_loaded_for_slide = False

        self.audio.play_once("intro_sad", volume=0.55)

        self.bg_list = arcade.SpriteList()
        self.bg_sprite: arcade.Sprite | None = None

        self.title_txt = CrispText(
            "", SCREEN_WIDTH // 2, 192, PALETTE["amber_dial"], 19,
            width=960, anchor_x="center", bold=True, font_name=FONT_HEADER
        )
        self.body_txt = CrispText(
            "", SCREEN_WIDTH // 2, 162, PALETTE["paper"], 15, width=940, multiline=True, max_lines=3,
            anchor_x="center", anchor_y="top", align="center", font_name=FONT_BODY
        )
        self.hint_txt = CrispText(
            "Кликните мышью или нажмите ПРОБЕЛ для следующего кадра...",
            SCREEN_WIDTH // 2, 32, PALETTE["paper_dark"], 12, anchor_x="center", font_name=FONT_MONO
        )
        self.skip_btn = UIButton(
            SCREEN_WIDTH - 195, SCREEN_HEIGHT - 56, 170, 36, "Пропустить >>", "skip",
            bg_color=PALETTE["bakelite"], hover_color=PALETTE["panel_dark"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_HEADER
        )
        self._load_slide(0)

    def _try_bind_slide_texture(self) -> None:
        if self.tex_loaded_for_slide:
            return
        slide = INTRO_SLIDES[self.slide_idx]
        tex = self.loader.get_texture(slide["file"]) or self.loader.get_texture(slide["fallback"])
        if tex:
            sp = arcade.Sprite(tex)
            sp.center_x = SCREEN_WIDTH // 2
            sp.center_y = SCREEN_HEIGHT // 2
            sp.scale_x = SCREEN_WIDTH / max(1, tex.width)
            sp.scale_y = SCREEN_HEIGHT / max(1, tex.height)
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
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (14, 11, 9))
        if self.bg_sprite is not None:
            self.bg_sprite.alpha = int(self.alpha)
            self.bg_list.draw()

        a = int(self.alpha)
        arcade.draw_lrbt_rectangle_filled(140, SCREEN_WIDTH - 140, 68, 218, (14, 11, 9, min(232, a)))
        arcade.draw_lrbt_rectangle_outline(140, SCREEN_WIDTH - 140, 68, 218, (165, 130, 80, a), 2)

        self.title_txt.color = (*PALETTE["amber_dial"], a)
        self.body_txt.color = (*PALETTE["paper"], a)
        self.title_txt.draw()
        self.body_txt.draw()

        self.hint_txt.draw()
        self.skip_btn.draw()
