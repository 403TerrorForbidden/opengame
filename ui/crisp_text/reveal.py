"""
Печатающая машинка поверх PIL-рендера.

Страница рендерится целиком один раз (prepare): каждый шаг печати лишь вырезает
горизонтальную полосу текущей строки из готового блока (PIL crop + маленькая
GPU-текстура). Вёрстка, позиции и переносы символов всегда совпадают с финальным
кадром — дрожание исключено по построению, а стоимость шага на порядки ниже
полного PIL-рендера (2x суперсэмплинг + Ланцош). Никаких scissor-ножниц и карт символов.

Если блок ещё не подготовлен (prepare не вызывался), шаг печати падает обратно
на штатный путь CrispTextPil: префиксы кэшируются в изолированном эфемерном пуле,
чтобы не вытеснять текстуры постоянного UI.
"""

from __future__ import annotations

import io
from typing import Any

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore

from .caches import _TEXTURE_CACHE, _get_draw_rect_params, _get_pixel_ratio
from .text_pil import CrispTextPil


class RevealText(CrispTextPil):
    """CrispTextPil с посимвольным появлением текста (эффект печатающей машинки)."""

    _PIECE_CACHE_MAX = 320

    def __init__(
        self,
        text: str,
        x: float,
        y: float,
        color: tuple[int, ...] = (234, 224, 184),
        font_size: int = 13,
        width: int = 0,
        align: str = "left",
        font_name: str | tuple[str, ...] | list[str] = ("PT Serif", "Oranienbaum", "DejaVu Serif"),
        bold: bool = False,
        italic: bool = False,
        anchor_x: str = "left",
        anchor_y: str = "baseline",
        multiline: bool = False,
        shadow: bool = False,
        max_lines: int = 0,
        max_height: int = 0,
        chars_per_sec: float = 55.0,
    ):
        self._full_raw = ""
        self._full_display = ""
        self._reveal_n = 0
        self._progress = 0.0
        self._chars_per_sec = max(1.0, float(chars_per_sec))
        self._full_img: Any = None
        self._full_lw = 0
        self._full_lh = 0
        self._full_rows: list[tuple[int, int]] = []
        self._piece_cache: dict[int, tuple[Any, int, int]] = {}
        super().__init__(
            text,
            x,
            y,
            color,
            font_size,
            width,
            align,
            font_name,
            bold,
            italic,
            anchor_x,
            anchor_y,
            multiline,
            shadow,
            max_lines,
            max_height,
            ephemeral=True,
        )

    @property
    def reveal_n(self) -> int:
        return self._reveal_n

    @reveal_n.setter
    def reveal_n(self, val: int) -> None:
        self.reveal(int(val))

    @property
    def reveal_total(self) -> int:
        return len(self._full_display)

    @property
    def is_typing(self) -> bool:
        return 0 < self._reveal_n < len(self._full_display)

    def set_full(self, new_raw: str) -> None:
        """Задаёт полный текст и запускает печать с нуля."""
        raw = "" if new_raw is None else str(new_raw)
        self._full_raw = raw
        self._raw_text = raw
        self.full_text = raw
        self._recompute_layout_text()
        self._full_display = self._display_text
        self._reset_full_render()
        self._restart_reveal()

    def _reset_full_render(self) -> None:
        self._full_img = None
        self._full_lw = 0
        self._full_lh = 0
        self._full_rows = []
        self._piece_cache.clear()

    def _restart_reveal(self) -> None:
        self._progress = 0.0
        self._reveal_n = 0
        self._display_text = ""

    def reveal(self, n: int) -> None:
        """Показывает первые n символов полного текста."""
        total = len(self._full_display)
        n = max(0, min(int(n), total))
        if n == self._reveal_n:
            return
        self._reveal_n = n
        self._display_text = self._full_display[:n]

    def reveal_all(self) -> None:
        """Мгновенно допечатывает текст."""
        self._progress = float(len(self._full_display))
        self.reveal(len(self._full_display))

    def update(self, delta_time: float) -> None:
        """Продвигает печать на delta_time секунд (вызывать из on_update сцены)."""
        total = len(self._full_display)
        if self._reveal_n >= total:
            return
        self._progress = min(
            float(total), self._progress + self._chars_per_sec * max(0.0, float(delta_time))
        )
        n = int(self._progress)
        if n > self._reveal_n:
            self.reveal(n)

    def prepare(self) -> None:
        """Рендерит полный блок заранее: текстура в общий кэш, картинка — для обрезки."""
        if not self._full_display:
            return
        if self._full_img is not None:
            return
        if arcade is None or Image is None:
            return
        saved_display = self._display_text
        self._display_text = self._full_display
        try:
            entry, img, rows = self._render_texture_entry()
            if entry[0] is None or img is None:
                return
            sig, _ctx = self._build_texture_sig()
        finally:
            self._display_text = saved_display
        self._full_img = img
        self._full_lw = entry[1]
        self._full_lh = entry[2]
        self._full_rows = rows
        if _TEXTURE_CACHE.get(sig) is None:
            _TEXTURE_CACHE.put(sig, entry)

    def warm(self) -> bool:
        """Прогрев для warm_objects: готовит полный блок один раз. True — был холодным."""
        if not self._full_display or self._full_img is not None:
            return False
        self.prepare()
        return True

    def _locate_reveal(self, n: int) -> tuple[int, int]:
        remaining = n
        lines = self._full_display.split("\n")
        for idx, ln in enumerate(lines):
            if remaining <= len(ln):
                return idx, remaining
            remaining -= len(ln) + 1
        return max(0, len(lines) - 1), max(0, len(lines[-1]) if lines else 0)

    def _piece_texture(self, n: int) -> tuple[Any, int, int] | None:
        if arcade is None or Image is None:
            return None
        line_idx, _chars = self._locate_reveal(n)
        if line_idx >= len(self._full_rows):
            return None
        y0, y1 = self._full_rows[line_idx]
        piece = self._piece_cache.get(n)
        if piece is not None:
            return piece
        try:
            img = self._full_img.crop((0, y0, self._full_img.width, y1))
        except Exception:
            return None
        tex = None
        try:
            tex = arcade.Texture(img)
        except Exception:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            tex = arcade.load_texture(buf)
        piece = (tex, y1 - y0, y1)
        if len(self._piece_cache) >= self._PIECE_CACHE_MAX:
            self._piece_cache.clear()
        self._piece_cache[n] = piece
        return piece

    def _draw_revealed_piece(self) -> bool:
        piece = self._piece_texture(self._reveal_n)
        if piece is None:
            return False
        tex, ph, y1 = piece
        if tex is None or ph <= 0 or self._full_lw <= 0 or self._full_lh <= 0:
            return False
        alpha = int(self.color[3]) if len(self.color) >= 4 else 255
        if alpha <= 0:
            return True
        left, bottom = self._anchor_left_bottom(self._full_lw, self._full_lh)
        piece_bottom = bottom + (self._full_lh - y1)
        rect = arcade.XYWH(
            left + self._full_lw / 2.0, piece_bottom + ph / 2.0, self._full_lw, ph
        )
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        arcade.draw_texture_rect(tex, rect, **kwargs)
        return True

    @property
    def text(self) -> str:
        return self._display_text

    @text.setter
    def text(self, val: str) -> None:
        new_raw = "" if val is None else str(val)
        if not new_raw:
            self.set_full("")
            return
        if new_raw == self._full_raw:
            self.reveal_all()
            return
        self.set_full(new_raw)

    @CrispTextPil.width.setter
    def width(self, val: int) -> None:
        new_w = int(val) if val else 0
        if new_w == self._width:
            return
        self._width = new_w
        if self._full_raw:
            self._raw_text = self._full_raw
            self._recompute_layout_text()
            self._full_display = self._display_text
            self._reset_full_render()
            total = len(self._full_display)
            self._progress = min(self._progress, float(total))
            self._reveal_n = min(self._reveal_n, total)
            self._display_text = self._full_display[: self._reveal_n]
        else:
            self._recompute_layout_text()

    def draw(self) -> None:
        total = len(self._full_display)
        if total <= 0 or self._reveal_n <= 0:
            return
        self.ephemeral = self._reveal_n < total
        if self._reveal_n < total and self._full_img is not None and self._full_rows:
            if self._draw_revealed_piece():
                return
        super().draw()
