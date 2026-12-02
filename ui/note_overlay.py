import arcade

from core.entities import GameState
from ui.texture_loader import TextureLoader

_STAGE_TIME = 0.24


def _panel_texture(img, box) -> arcade.Texture:
    try:
        return arcade.Texture(img.crop(box))
    except Exception:
        return arcade.Texture(img)


class NoteOverlay:
    """
    Анонимная записка на столе: квадратик разворачивается в пожелтевший лист.

    Стол затемняется (вы открыли записку). Разворачивание идёт в три шага —
    как у бумаги, сложенной вчетверо: сначала правая створка, затем нижняя.
    Подсказок нет: повторный клик по раскрытой записке закрывает её.
    """

    def __init__(
        self,
        state: GameState,
        screen_w: int,
        screen_h: int,
        loader: TextureLoader,
    ):
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.loader = loader
        self._folded_tex = loader.get_folded_note_texture()
        self._panel_texs: list[arcade.Texture] = []
        self._panel_wh: tuple[int, int] = (0, 0)
        self._note_sig: str | None = None
        self._anim_t = 0.0
        self._open = False

    def reset_animation(self) -> None:
        self._anim_t = 0.0
        self._open = False

    def _refresh_note(self) -> None:
        note = self.state.active_note
        sig = note.text if note else None
        if sig == self._note_sig:
            return
        self._note_sig = sig
        self._panel_texs = []
        self.reset_animation()
        if note is None:
            return
        tex = self.loader.get_unfolded_note_texture(note.text)
        w, h = tex.image.size
        mx, my = w // 2, h // 2
        self._panel_wh = (mx, my)
        boxes = [(0, my, mx, h), (mx, my, w, h), (0, 0, mx, my), (mx, 0, w, my)]
        self._panel_texs = [_panel_texture(tex.image, box) for box in boxes]

    def update(self, dt: float) -> None:
        if self._panel_texs and not self._open:
            self._anim_t += dt
            if self._anim_t >= _STAGE_TIME * 2:
                self._open = True

    def skip_to_open(self) -> None:
        self._anim_t = _STAGE_TIME * 2
        self._open = True

    def on_mouse_press(self, x: float, y: float):
        if not self._panel_texs:
            return "close"
        if self._open:
            return "close"
        self.skip_to_open()
        return True

    def _sheet_rect(self) -> tuple[float, float, int, int]:
        pw, ph = self._panel_wh
        left = self.screen_w / 2.0 - pw
        bottom = self.screen_h / 2.0 - ph
        return left, bottom, pw * 2, ph * 2

    def draw(self) -> None:
        self._refresh_note()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 8, 6, 186))
        if not self._panel_texs:
            return
        left, bottom, sheet_w, sheet_h = self._sheet_rect()
        pw, ph = self._panel_wh

        arcade.draw_lrbt_rectangle_filled(
            left + 6, left + sheet_w + 6, bottom - 8, bottom + sheet_h - 8, (0, 0, 0, 110)
        )

        if self._open:
            draw_count = 4
        elif self._anim_t < _STAGE_TIME:
            draw_count = 1
        elif self._anim_t < _STAGE_TIME * 2:
            draw_count = 3
        else:
            draw_count = 4

        centers = [
            (left + pw / 2.0, bottom + sheet_h - ph / 2.0),
            (left + sheet_w - pw / 2.0, bottom + sheet_h - ph / 2.0),
            (left + pw / 2.0, bottom + ph / 2.0),
            (left + sheet_w - pw / 2.0, bottom + ph / 2.0),
        ]
        for idx in range(draw_count):
            arcade.draw_texture_rect(
                self._panel_texs[idx], arcade.XYWH(centers[idx][0], centers[idx][1], pw, ph)
            )
