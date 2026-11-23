import arcade
from core.audio_manager import AudioManager
from core.text_utils import paginate_text
from data.asset_loader import AsyncAssetLoader
from ui.widgets import FONT_BODY, FONT_CONDENSED, FONT_MONO, FONT_SANS, PALETTE, UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class HayloftView(arcade.View):
    """Тёмная атмосферная сцена на сеновале с безопасной постраничной пагинацией."""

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
        self.pages = paginate_text(scene_text, max_chars_per_line=66, max_lines_per_page=4)
        self.page_idx = 0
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
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 46, PALETTE["amber_dial"], 16,
            anchor_x="center", bold=True, font_name=FONT_CONDENSED
        )
        self.body_txt = arcade.Text(
            self.pages[0],
            SCREEN_WIDTH // 2, 236, PALETTE["paper"], 14, width=920, multiline=True,
            anchor_x="center", anchor_y="top", align="center", font_name=FONT_BODY
        )
        self.page_txt = arcade.Text(
            "", SCREEN_WIDTH - 170, 96, PALETTE["paper_dark"], 11,
            anchor_x="right", font_name=FONT_MONO
        )
        self.back_btn = UIButton(
            SCREEN_WIDTH // 2 - 180, 24, 360, 44, "Далее >>", "next",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"], font_size=13, font_name=FONT_SANS
        )
        self._sync_page()

    def _sync_page(self) -> None:
        self.body_txt.text = self.pages[self.page_idx]
        if len(self.pages) > 1:
            self.page_txt.text = f"СТР. {self.page_idx + 1}/{len(self.pages)}"
        else:
            self.page_txt.text = ""
        if self.page_idx + 1 < len(self.pages):
            self.back_btn.set_label("Читать дальше >>")
        else:
            self.back_btn.set_label("Вернуться в кабинет >>")

    def _advance(self) -> None:
        if self.page_idx + 1 < len(self.pages):
            self.page_idx += 1
            self._sync_page()
        else:
            self.on_finish()

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.back_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.back_btn.contains(x, y):
            self._advance()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE:
            self.on_finish()
        elif key in (arcade.key.SPACE, arcade.key.ENTER):
            self._advance()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (10, 12, 18))
        self.bg_list.draw()

        arcade.draw_lrbt_rectangle_filled(150, SCREEN_WIDTH - 150, 82, 250, (16, 14, 12, 232))
        arcade.draw_lrbt_rectangle_outline(150, SCREEN_WIDTH - 150, 82, 250, PALETTE["gold"], 1)

        self.title_txt.draw()
        self.body_txt.draw()
        if self.page_txt.text:
            self.page_txt.draw()
        self.back_btn.draw()
