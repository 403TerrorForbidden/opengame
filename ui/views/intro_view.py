import arcade
from core.audio_manager import AudioManager
from data.asset_loader import AsyncAssetLoader
from ui.widgets import UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

INTRO_SLIDES = [
    {
        "file": "desk_ready/intro_1.png",
        "fallback": "raw_props/intro_1.jpg",
        "title": "ОСЕНЬ 1986 ГОДА. СОВХОЗ «ЗАРЯ-12»",
        "text": "Затяжные дожди размыли единственную дорогу до райцентра.\nОтдалённый таёжный посёлок оказался отрезан от большой земли.",
    },
    {
        "file": "desk_ready/intro_2.png",
        "fallback": "raw_props/intro_2.jpg",
        "title": "ПУСТАЯ УЛИЦА И ПОСТ МИЛИЦИИ",
        "text": "Три дня назад участковый ушёл в ночной обход и не вернулся.\nМестные шепчутся, но в глаза смотреть боятся.",
    },
    {
        "file": "desk_ready/intro_3.png",
        "fallback": "raw_props/intro_3.jpg",
        "title": "ДЫМ НАД ТЁМНОЙ ЧАЩЕЙ",
        "text": "Каждую ночь из глубины тайги поднимается странный дым,\nа в деревне говорят о тайном обряде «Первого Хлеба».",
    },
    {
        "file": "desk_ready/intro_4.png",
        "fallback": "raw_props/intro_4.jpg",
        "title": "ВАША СМЕНА НАЧИНАЕТСЯ",
        "text": "На столе лежит табельный наган, потёртый журнал и обрывок рапорта.\nУ вас есть пять суток, чтобы разоблачить Культ Колобка.",
    },
]


class IntroCutsceneView(arcade.View):
    """Сюжетная заставка: 4 слайда с плавным проявлением и однократным звуком при старте"""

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

        self.title_txt = arcade.Text(
            "", SCREEN_WIDTH // 2, 185, (235, 190, 105), 16, anchor_x="center", bold=True
        )
        self.body_txt = arcade.Text(
            "", SCREEN_WIDTH // 2, 135, (238, 230, 215), 12, width=920, multiline=True, anchor_x="center", align="center"
        )
        self.hint_txt = arcade.Text(
            "Кликните мышью или нажмите ПРОБЕЛ для следующего кадра...",
            SCREEN_WIDTH // 2, 34, (175, 165, 148), 10, anchor_x="center"
        )
        self.skip_btn = UIButton(
            SCREEN_WIDTH - 190, SCREEN_HEIGHT - 54, 165, 34, "Пропустить →", "skip",
            bg_color=(52, 44, 36), hover_color=(78, 66, 54), text_color=(220, 210, 190), font_size=10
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
        arcade.draw_lrbt_rectangle_filled(140, SCREEN_WIDTH - 140, 68, 215, (14, 11, 9, min(230, a)))
        arcade.draw_lrbt_rectangle_outline(140, SCREEN_WIDTH - 140, 68, 215, (125, 100, 68, a), 2)

        self.title_txt.color = (235, 190, 105, a)
        self.body_txt.color = (238, 230, 215, a)
        self.title_txt.draw()
        self.body_txt.draw()

        self.hint_txt.draw()
        self.skip_btn.draw()
