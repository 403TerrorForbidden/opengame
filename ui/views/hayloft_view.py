import arcade
from core.audio_manager import AudioManager
from data.asset_loader import AsyncAssetLoader
from ui.widgets import UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class HayloftView(arcade.View):
    """Тёмная атмосферная сцена на сеновале (доступна 1 раз за ночь после 3 флиртов)"""

    def __init__(
        self,
        partner_name: str,
        scene_text: str,
        loader: AsyncAssetLoader,
        audio: AudioManager,
        on_finish,
    ):
        super().__init__()
        self.partner_name = partner_name
        self.scene_text = scene_text
        self.audio = audio
        self.on_finish = on_finish

        self.audio.play_music("night_ambient", volume=0.45)

        self.bg_list = arcade.SpriteList()
        bg_tex = loader.get_texture("desk_ready/hayloft_bg.png")
        if bg_tex:
            sp = arcade.Sprite(bg_tex)
            sp.center_x = SCREEN_WIDTH // 2
            sp.center_y = SCREEN_HEIGHT // 2
            sp.scale_x = SCREEN_WIDTH / max(1, sp.width)
            sp.scale_y = SCREEN_HEIGHT / max(1, sp.height)
            self.bg_list.append(sp)

        self.title_txt = arcade.Text(
            f"НОЧНОЙ СЕНОВАЛ // СВИДАНИЕ: {partner_name.upper()}",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 55, (235, 195, 115), 14, anchor_x="center", bold=True
        )
        self.body_txt = arcade.Text(
            scene_text,
            SCREEN_WIDTH // 2, 165, (240, 232, 215), 12, width=880, multiline=True, anchor_x="center", align="center", bold=True
        )
        self.back_btn = UIButton(
            SCREEN_WIDTH // 2 - 160, 28, 320, 42, "Вернуться в дежурную часть →", "back",
            bg_color=(45, 78, 52), hover_color=(58, 98, 66), text_color=(245, 235, 220), font_size=11
        )

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.back_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.back_btn.contains(x, y):
            self.on_finish()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key in (arcade.key.ESCAPE, arcade.key.SPACE, arcade.key.ENTER):
            self.on_finish()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (10, 12, 18))
        self.bg_list.draw()

        # Тёмная подложка под субтитры свидания внизу экрана
        arcade.draw_lrbt_rectangle_filled(160, SCREEN_WIDTH - 160, 82, 215, (14, 12, 10, 225))
        arcade.draw_lrbt_rectangle_outline(160, SCREEN_WIDTH - 160, 82, 215, (145, 115, 75), 2)

        self.title_txt.draw()
        self.body_txt.draw()
        self.back_btn.draw()
