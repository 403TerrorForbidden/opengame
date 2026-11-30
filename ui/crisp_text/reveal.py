"""
Печать без рендеров: полный текст рендерится PIL+TTF ОДИН раз, при печати
каждый тик лишь обрезается scissor-ом по прямоугольнику текущей строки.

В геймплее ноль перерендеров, ноль загрузок в GPU: текстура полного блока
создаётся заранее (prepare) и дальше только рисуется дважды с scissor-ом.
"""

from __future__ import annotations

from typing import Any

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from .caches import _get_draw_rect_params, _get_pixel_ratio
from .fonts import _load_pil_font, _pt_to_px, resolve_font_path
from .measure import measure_text_width, wrap_text_by_pixel_width
from .render import SS
from .text_pil import CrispTextPil


class RevealText(CrispTextPil):
    """CrispTextPil с посимвольным проявлением обрезкой готовой текстуры."""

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
    ):
        self._full_raw = ""
        self._full_display = ""
        self._reveal_n = 0
        self._char_map: list[tuple[int, float]] = []
        self._line_widths: list[float] = []
        self._block_meta: tuple[float, float, float, float] = (0.0, 0.0, 0.0, 0.0)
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
            ephemeral=False,
        )

    @property
    def reveal_n(self) -> int:
        return self._reveal_n

    @reveal_n.setter
    def reveal_n(self, val: int) -> None:
        self._set_reveal(int(val))

    def _compute_full_display(self, raw: str) -> str:
        """Строки полного текста — тем же переносом, что и в render.py (инвариант scissor)."""
        if not raw:
            return ""
        if self.multiline and self._width > 0:
            lines = wrap_text_by_pixel_width(
                raw,
                max_width=self._width,
                font_name=self.font_name,
                font_size=self.font_size,
                bold=self.bold,
                italic=self.italic,
            )
            return "\n".join(lines)
        return raw

    def set_full(self, new_raw: str) -> None:
        """Задаёт полный текст: один PIL-рендер на страницу, печать стартует с нуля."""
        raw = "" if new_raw is None else str(new_raw)
        if raw == self._full_raw:
            self._set_reveal(0)
            return
        self._full_raw = raw
        self._raw_text = raw
        self.full_text = raw
        self._recompute_layout_text()
        self.was_clipped = False
        self._full_display = self._compute_full_display(raw)
        self._cached_sig = None
        self._cached_entry = None
        self._height_sig = None
        self._height_val = 0
        self._build_char_map()
        self._set_reveal(0)

    def reveal(self, n: int) -> None:
        """Проявляет первые n символов полного текста (без единого рендера)."""
        self._set_reveal(int(n))

    def reveal_all(self) -> None:
        self._set_reveal(len(self._full_display))

    def prepare(self) -> None:
        """Предварительно рендерит полный блок в текстуру (вызывать до печати)."""
        if self._full_display:
            self._get_cached_texture()

    @property
    def text(self) -> str:
        return self._display_text

    @text.setter
    def text(self, val: str) -> None:
        new_raw = "" if val is None else str(val)
        if self._full_raw and new_raw == self._full_raw:
            self._set_reveal(len(self._full_display))
            return
        if new_raw and self._full_display and self._full_display.startswith(new_raw):
            self._raw_text = new_raw
            self._set_reveal(len(new_raw))
            return
        if not new_raw:
            self._raw_text = ""
            self._set_reveal(0)
            return
        self.set_full(new_raw)
        self._set_reveal(len(self._full_display))

    @CrispTextPil.width.setter
    def width(self, val: int) -> None:
        new_w = int(val) if val else 0
        if new_w == self._width:
            return
        self._width = new_w
        if self._full_raw:
            self._raw_text = self._full_raw
            self._recompute_layout_text()
            self.was_clipped = False
            self._full_display = self._compute_full_display(self._full_raw)
            self._cached_sig = None
            self._cached_entry = None
            self._build_char_map()
            self._set_reveal(0)
        else:
            self._recompute_layout_text()

    def _set_reveal(self, n: int) -> None:
        total = len(self._full_display)
        n = max(0, min(int(n), total))
        self._reveal_n = n
        self._display_text = self._full_display[:n]

    def _block_metrics(self) -> tuple[float, float, float, float]:
        """Метрики блока в логических пикселях: (step_y, pad, line_h, scale) — реплика render.py."""
        scale = _get_pixel_ratio()
        px = _pt_to_px(self.font_size)
        hi_scale = scale * SS
        scaled_px = max(24, round(px * hi_scale))
        font = _load_pil_font(resolve_font_path(self.font_name, bold=self.bold, italic=self.italic), scaled_px)
        try:
            ascent, descent = font.getmetrics()
        except Exception:
            ascent, descent = int(scaled_px * 0.8), int(scaled_px * 0.25)
        line_h = max(scaled_px, ascent + descent)
        step_y = max(line_h + max(4, round(3 * hi_scale)), round(scaled_px * 1.36))
        pad = max(4, round(2.5 * hi_scale))
        k = SS * scale if scale > 0 else SS
        return step_y / k, pad / k, line_h / k, scale

    def _build_char_map(self) -> None:
        """Для каждого символа display-текста: (индекс строки, x-конец префикса в логических px)."""
        self._char_map = []
        self._line_widths = []
        self._block_meta = self._block_metrics()
        if not self._full_display:
            return
        _step, _pad, _line_h, scale = self._block_meta
        k = SS * scale if scale > 0 else SS
        px = _pt_to_px(self.font_size)
        scaled_px = max(24, round(px * k))
        font = _load_pil_font(resolve_font_path(self.font_name, bold=self.bold, italic=self.italic), scaled_px)
        lines = self._full_display.split("\n")
        total_lines = len(lines)
        last = total_lines - 1
        for k_idx, ln in enumerate(lines):
            line_w = self._measure_line_width(ln, font, k)
            self._line_widths.append(line_w)
            for j in range(len(ln)):
                self._char_map.append((k_idx, self._prefix_width(ln, j + 1, font, k, line_w)))
            if k_idx < last:
                self._char_map.append((k_idx, line_w))

    def _measure_line_width(self, ln: str, font: Any, k: float) -> float:
        if not ln:
            return 0.0
        if font is not None:
            try:
                return font.getlength(ln) / k
            except Exception:
                pass
        return measure_text_width(
            ln,
            font_name=self.font_name,
            font_size=self.font_size,
            bold=self.bold,
            italic=self.italic,
        )

    def _prefix_width(self, ln: str, n: int, font: Any, k: float, line_w: float) -> float:
        if n >= len(ln):
            return line_w
        if font is not None:
            try:
                return font.getlength(ln[:n]) / k
            except Exception:
                pass
        return measure_text_width(
            ln[:n],
            font_name=self.font_name,
            font_size=self.font_size,
            bold=self.bold,
            italic=self.italic,
        )

    def _get_cached_texture(self) -> tuple[Any, int, int]:
        if not self._full_display:
            return None, 0, 0
        saved = self._display_text
        self._display_text = self._full_display
        try:
            return super()._get_cached_texture()
        finally:
            self._display_text = saved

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

    def _draw_kwargs(self, alpha: int) -> dict[str, Any]:
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        return kwargs

    def draw(self) -> None:
        total = len(self._full_display)
        if total <= 0 or self._reveal_n <= 0 or arcade is None:
            return
        n = self._reveal_n
        if n >= total:
            super().draw()
            return

        ratio = _get_pixel_ratio()
        if self._block_meta[3] <= 0 or abs(self._block_meta[3] - ratio) > 0.02:
            self._build_char_map()
        if n > len(self._char_map):
            super().draw()
            return

        tex, lw, lh = self._get_cached_texture()
        if tex is None or lw <= 0 or lh <= 0:
            return
        alpha = int(self.color[3]) if len(self.color) >= 4 else 255
        if alpha <= 0:
            return

        _step, pad, _line_h, _scale = self._block_meta
        k_idx, x_end = self._char_map[n - 1]
        line_w = self._line_widths[k_idx] if k_idx < len(self._line_widths) else 0.0
        content_w = max(0.0, lw - 2.0 * pad)
        if self.align == "center":
            line_offset = (content_w - line_w) / 2.0
        elif self.align == "right":
            line_offset = content_w - line_w
        else:
            line_offset = 0.0

        left, bottom = self._anchor_left_bottom(lw, lh)
        top_y = bottom + lh
        step, pad, line_h, _scale = self._block_meta
        cut_top = top_y - pad - k_idx * step
        cut_bottom = cut_top - line_h

        ctx = getattr(arcade, "ctx", None)
        if ctx is None or not hasattr(ctx, "scissor"):
            super().draw()
            return

        rect = arcade.XYWH(left + lw / 2.0, bottom + lh / 2.0, lw, lh)
        kwargs = self._draw_kwargs(alpha)
        try:
            if k_idx > 0:
                ctx.scissor = (
                    round(left * ratio) - 1,
                    round(cut_bottom * ratio),
                    round(lw * ratio) + 2,
                    round((top_y - cut_bottom) * ratio) + 1,
                )
                arcade.draw_texture_rect(tex, rect, **kwargs)
            cut_x = pad + line_offset + x_end + 1.0
            ctx.scissor = (
                round(left * ratio) - 1,
                round(cut_bottom * ratio) - 1,
                round(cut_x * ratio) + 2,
                round((cut_top - cut_bottom) * ratio) + 2,
            )
            arcade.draw_texture_rect(tex, rect, **kwargs)
        except Exception:
            ctx.scissor = None
            super().draw()
            return
        finally:
            try:
                ctx.scissor = None
            except Exception:
                pass