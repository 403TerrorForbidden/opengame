"""
Прежний PIL-рендер CrispText (2x суперсэмплинг + Ланцош) — запасной бэкенд.

Включается строкой ``TEXT_BACKEND = "pil"`` в ui/crisp_text/backend.py.
Класс переименован в CrispTextPil; публичный API идентичен GPU-версии.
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

from .caches import (
    _EPHEMERAL_LAYOUT_CACHE,
    _EPHEMERAL_TEXTURE_CACHE,
    _LAYOUT_CACHE,
    _MAX_CACHED_LAYOUTS,
    _MAX_EPHEMERAL_LAYOUTS,
    _TEXTURE_CACHE,
    _get_draw_rect_params,
    _get_pixel_ratio,
)
from .fonts import _pt_to_px, resolve_font_path
from .measure import (
    clip_text_to_width,
    estimate_line_step,
    measure_text_width,
    wrap_text_by_pixel_width,
)
from .render import _render_rgba_text_image


class CrispTextPil:
    """Резкий FreeType-рендер советской типографики с жёсткими границами и трекингом обрезки."""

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
        ephemeral: bool = False,
    ):
        self.x = float(x)
        self.y = float(y)
        self.color = tuple(color)
        self.font_size = max(12, int(font_size))
        self._width = int(width) if width else 0
        self.align = align
        self.font_name = font_name
        self.bold = bool(bold)
        self.italic = bool(italic)
        self.anchor_x = anchor_x
        self.anchor_y = anchor_y
        self.multiline = bool(multiline)
        self.shadow = bool(shadow)
        self.max_lines = max(0, int(max_lines))
        self.max_height = max(0, int(max_height))
        # Эфемерный текст (печатная машинка): кэшируется в изолированных малых пулах
        self.ephemeral = bool(ephemeral)

        self._raw_text = ""
        self._display_text = ""
        self.full_text = ""
        self.was_clipped = False
        # Кэш последней текстуры на уровне экземпляра
        self._cached_sig: tuple | None = None
        self._cached_entry: tuple[Any, int, int] | None = None
        # Кэш измеренной высоты блока
        self._height_sig: tuple | None = None
        self._height_val = 0
        self.text = "" if text is None else str(text)

    @property
    def width(self) -> int:
        return self._width

    @width.setter
    def width(self, val: int) -> None:
        new_w = int(val) if val else 0
        if new_w == self._width:
            return
        self._width = new_w
        self._recompute_layout_text()

    @property
    def text(self) -> str:
        return self._display_text

    @text.setter
    def text(self, val: str) -> None:
        new_raw = "" if val is None else str(val)
        if new_raw == self._raw_text:
            return
        self._raw_text = new_raw
        self.full_text = self._raw_text
        self._recompute_layout_text()

    def _allowed_lines(self) -> int:
        by_h = 0
        if self.max_height > 0:
            by_h = max(1, self.max_height // estimate_line_step(self.font_size))
        if self.max_lines > 0 and by_h > 0:
            return min(self.max_lines, by_h)
        return max(self.max_lines, by_h)

    def _layout_cache_key(self) -> tuple:
        font_key = (
            tuple(self.font_name) if isinstance(self.font_name, (list, tuple)) else self.font_name
        )
        return (
            self._raw_text,
            self._width,
            self.multiline,
            self.max_lines,
            self.max_height,
            font_key,
            self.font_size,
            self.bold,
            self.italic,
        )

    def _recompute_layout_text(self) -> None:
        raw = self._raw_text
        if not raw:
            self._display_text = ""
            self.was_clipped = False
            return

        key = self._layout_cache_key()
        cache = _EPHEMERAL_LAYOUT_CACHE if self.ephemeral else _LAYOUT_CACHE
        cached = cache.get(key)
        if cached is not None:
            cache.move_to_end(key)
            self._display_text, self.was_clipped = cached
            return

        display, clipped = self._compute_layout_text(raw)
        cache[key] = (display, clipped)
        if self.ephemeral:
            if len(_EPHEMERAL_LAYOUT_CACHE) > _MAX_EPHEMERAL_LAYOUTS:
                _EPHEMERAL_LAYOUT_CACHE.popitem(last=False)
        elif len(_LAYOUT_CACHE) > _MAX_CACHED_LAYOUTS:
            _LAYOUT_CACHE.popitem(last=False)
        self._display_text = display
        self.was_clipped = clipped

    def _compute_layout_text(self, raw: str) -> tuple[str, bool]:
        if not self.multiline:
            single = raw.replace("\n", " ")
            if self._width > 0:
                return clip_text_to_width(
                    single,
                    self._width,
                    font_name=self.font_name,
                    font_size=self.font_size,
                    bold=self.bold,
                    italic=self.italic,
                )
            return raw, False

        # Многострочный текст: проверяем ограничение по строкам / высоте
        allowed = self._allowed_lines()
        if self._width > 0:
            lines = wrap_text_by_pixel_width(
                raw,
                max_width=self._width,
                font_name=self.font_name,
                font_size=self.font_size,
                bold=self.bold,
                italic=self.italic,
            )
        else:
            lines = raw.split("\n")

        if allowed > 0 and len(lines) > allowed:
            kept = lines[:allowed]
            last = kept[-1].rstrip()
            if self._width > 0:
                last_clipped, _ = clip_text_to_width(
                    last + "…",
                    self._width,
                    font_name=self.font_name,
                    font_size=self.font_size,
                    bold=self.bold,
                    italic=self.italic,
                )
                kept[-1] = last_clipped
            else:
                kept[-1] = (last[:-1].rstrip() + "…") if last else "…"
            return "\n".join(kept), True
        return raw, False

    def wrap_text(self, raw_text: str) -> str:
        """Возвращает текст с предрассчитанными переносами под текущую ширину."""
        if not self._width or self._width <= 0:
            return raw_text
        lines = wrap_text_by_pixel_width(
            raw_text,
            max_width=self._width,
            font_name=self.font_name,
            font_size=self.font_size,
            bold=self.bold,
            italic=self.italic,
        )
        return "\n".join(lines)

    def measure_pixel_width(self) -> float:
        return measure_text_width(
            self._display_text,
            font_name=self.font_name,
            font_size=self.font_size,
            bold=self.bold,
            italic=self.italic,
        )

    def measure_rendered_height(self) -> int:
        if not self._display_text:
            return 0
        font_key = (
            tuple(self.font_name) if isinstance(self.font_name, (list, tuple)) else self.font_name
        )
        sig = (
            self._display_text,
            self._width,
            self.multiline,
            self.font_size,
            self.bold,
            self.italic,
            font_key,
            self.max_lines,
            self.max_height,
        )
        if sig == self._height_sig:
            return self._height_val
        if self.multiline and self._width > 0:
            lines = wrap_text_by_pixel_width(
                self._display_text,
                max_width=self._width,
                font_name=self.font_name,
                font_size=self.font_size,
                bold=self.bold,
                italic=self.italic,
            )
        else:
            lines = self._display_text.split("\n")
        height = max(1, len(lines)) * estimate_line_step(self.font_size)
        self._height_sig = sig
        self._height_val = height
        return height

    def measure_rendered_width_exact(self) -> int:
        """Фактическая логическая ширина отрендеренной текстуры (не оценка)."""
        if not self._display_text:
            return 0
        _tex, lw, _lh = self._get_cached_texture()
        if lw <= 0:
            return int(round(self.measure_pixel_width()))
        return int(lw)

    def measure_rendered_height_exact(self) -> int:
        """Фактическая логическая высота отрендеренной текстуры (не оценка)."""
        if not self._display_text:
            return 0
        _tex, _lw, lh = self._get_cached_texture()
        if lh <= 0:
            return self.measure_rendered_height()
        return int(lh)

    def _anchor_left_bottom(self, lw: int, lh: int) -> tuple[int, int]:
        if self.anchor_x == "center":
            left = round(self.x - lw / 2.0)
        elif self.anchor_x == "right":
            left = round(self.x - lw)
        else:
            left = round(self.x)

        if self.anchor_y == "center":
            bottom = round(self.y - lh / 2.0)
        elif self.anchor_y == "top":
            bottom = round(self.y - lh)
        elif self.anchor_y == "bottom":
            bottom = round(self.y)
        else:
            bottom = round(self.y - max(3, round(self.font_size * 0.25)))
        return left, bottom

    def _build_texture_sig(self) -> tuple[tuple, tuple]:
        """Сигнатура текстуры + контекст рендера (font_path, px_size, scale, wrap_w)."""
        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        px_size = _pt_to_px(self.font_size)
        scale = _get_pixel_ratio()
        font_path = resolve_font_path(self.font_name, bold=self.bold, italic=self.italic)
        wrap_w = self._width if (self.multiline and self._width > 0) else 0
        sig = (
            self._display_text,
            font_path,
            px_size,
            rgb,
            wrap_w,
            self.align,
            self.multiline,
            round(scale, 2),
        )
        return sig, (font_path, px_size, scale, wrap_w)

    def _render_texture_entry(self) -> tuple[tuple[Any, int, int], Any, list[tuple[int, int]]]:
        """Рендерит текущий display-текст в RGBA + arcade.Texture (мимо кэшей)."""
        _sig, (font_path, px_size, scale, wrap_w) = self._build_texture_sig()
        img, lw, lh, rows = _render_rgba_text_image(
            text=self._display_text,
            font_path=font_path,
            font_size=self.font_size,
            px_size=px_size,
            rgb=(int(self.color[0]), int(self.color[1]), int(self.color[2])),
            wrap_width=wrap_w if wrap_w > 0 else None,
            align=self.align,
            multiline=self.multiline,
            scale=scale,
            font_name=self.font_name,
            bold=self.bold,
            italic=self.italic,
        )
        if img is None:
            return (None, 0, 0), None, []
        tex = None
        try:
            tex = arcade.Texture(img)
        except Exception:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            tex = arcade.load_texture(buf)
        return (tex, lw, lh), img, rows

    def warm(self) -> bool:
        """Заранее рендерит текстуру текущего текста. True — текстура была холодной."""
        if not self._display_text or arcade is None or Image is None:
            return False
        sig, _ctx = self._build_texture_sig()
        if self._cached_sig == sig and self._cached_entry is not None:
            return False
        cache = _EPHEMERAL_TEXTURE_CACHE if self.ephemeral else _TEXTURE_CACHE
        if cache.get(sig) is not None:
            return False
        self._get_cached_texture()
        return True

    def cached_texture(self):
        """Готовая arcade.Texture текущего текста (для GPU-прогрева) или None."""
        entry = self._cached_entry
        if entry and entry[0] is not None:
            return entry[0]
        return None

    def draw_with_alpha(self, alpha: int) -> None:
        """Рисует кэшированную текстуру с заданной альфой (draw-параметр), без перерендера.

        В отличие от установки self.color = (..., изменяющаяся_альфа) каждый кадр —
        здесь сигнатура текстуры не меняется, поэтому нет полного PIL-перерендера
        и новой заливки в атлас на каждый кадр.
        """
        if not self._display_text or arcade is None:
            return
        alpha = int(alpha)
        if alpha <= 0:
            return
        tex, lw, lh = self._get_cached_texture()
        if tex is None or lw <= 0 or lh <= 0:
            return
        left, bottom = self._anchor_left_bottom(lw, lh)
        rect = arcade.XYWH(left + lw / 2.0, bottom + lh / 2.0, lw, lh)
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        arcade.draw_texture_rect(tex, rect, **kwargs)

    def _get_cached_texture(self) -> tuple[Any, int, int]:
        if not self._display_text or arcade is None or Image is None:
            return None, 0, 0

        sig, _ctx = self._build_texture_sig()
        if self._cached_sig == sig and self._cached_entry is not None:
            return self._cached_entry

        cache = _EPHEMERAL_TEXTURE_CACHE if self.ephemeral else _TEXTURE_CACHE
        cached = cache.get(sig)
        if cached is not None:
            self._cached_sig = sig
            self._cached_entry = cached
            return cached

        entry, _img, _rows = self._render_texture_entry()
        if entry[0] is None:
            return None, 0, 0

        cache.put(sig, entry)
        self._cached_sig = sig
        self._cached_entry = entry
        return entry

    def draw(self) -> None:
        if not self._display_text or arcade is None:
            return
        alpha = int(self.color[3]) if len(self.color) >= 4 else 255
        if alpha <= 0:
            return

        tex, lw, lh = self._get_cached_texture()
        if tex is None or lw <= 0 or lh <= 0:
            return

        left, bottom = self._anchor_left_bottom(lw, lh)
        rect = arcade.XYWH(left + lw / 2.0, bottom + lh / 2.0, lw, lh)
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        arcade.draw_texture_rect(tex, rect, **kwargs)