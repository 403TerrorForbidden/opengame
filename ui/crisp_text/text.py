"""
Виджет CrispText: тонкий адаптер над arcade.Text.

Интерфейс полностью совпадает с прежним PIL-рендером (text_pil.CrispTextPil),
поэтому все views и виджеты работают без правок. Каждая строка собирается из
глифов, уже лежащих в GPU-атласе: смена текста/цвета/альфы почти бесплатна.
Обрезка по ширине, перенос и ограничение по строкам считаются средствами
measure-утилит и задаются до передачи в arcade.Text.
"""

from __future__ import annotations

from typing import Any

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from .measure import (
    clip_text_to_width,
    estimate_line_step,
    measure_text_width,
    wrap_text_by_pixel_width,
)


class CrispTextGpu:
    """Резкий текст на GPU-атласе глифов с интерфейсом прежнего PIL-рендера."""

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
        # Оставлено для совместимости: в GPU-пути изолированные кэши не нужны
        self.ephemeral = bool(ephemeral)

        self._raw_text = ""
        self._display_text = ""
        self.full_text = ""
        self.was_clipped = False
        self._color: tuple[int, ...] = tuple(color)
        # Кэш измеренной высоты блока
        self._height_sig: tuple | None = None
        self._height_val = 0

        if arcade is None:
            self._arc = None
        else:
            family = (
                font_name
                if isinstance(font_name, str)
                else tuple(font_name) if font_name else "PT Serif"
            )
            self._arc = arcade.Text(
                "",
                round(self.x),
                round(self.y),
                self._color,
                self.font_size,
                font_name=family,
                anchor_x=anchor_x,
                anchor_y=anchor_y,
                align=align,
                width=self._width if (multiline and self._width > 0) else None,
                multiline=self.multiline,
                bold=self.bold,
                italic=self.italic,
            )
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
        if self._arc is not None and self.multiline and new_w > 0:
            self._arc.width = new_w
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
        if self._arc is not None:
            self._arc.value = self._display_text

    @property
    def color(self) -> tuple[int, ...]:
        return self._color

    @color.setter
    def color(self, val: tuple[int, ...]) -> None:
        self._color = tuple(val)
        if self._arc is not None:
            self._arc.color = self._color

    def _allowed_lines(self) -> int:
        by_h = 0
        if self.max_height > 0:
            by_h = max(1, self.max_height // estimate_line_step(self.font_size))
        if self.max_lines > 0 and by_h > 0:
            return min(self.max_lines, by_h)
        return max(self.max_lines, by_h)

    def _recompute_layout_text(self) -> None:
        raw = self._raw_text
        if not raw:
            self._display_text = ""
            self.was_clipped = False
            if self._arc is not None:
                self._arc.value = ""
            return

        display, clipped = self._compute_layout_text(raw)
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

        # Многострочный текст: перенос делает pyglet, здесь только ограничение по строкам/высоте
        allowed = self._allowed_lines()
        if allowed > 0:
            lines = (
                wrap_text_by_pixel_width(
                    raw,
                    max_width=self._width,
                    font_name=self.font_name,
                    font_size=self.font_size,
                    bold=self.bold,
                    italic=self.italic,
                )
                if self._width > 0
                else raw.split("\n")
            )
            if len(lines) > allowed:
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

    def warm(self) -> bool:
        """Совместимость с warm_objects: GPU-текст создаётся заранее, греть нечего."""
        return False

    def draw(self) -> None:
        if not self._display_text or self._arc is None:
            return
        self._arc.x = round(self.x)
        self._arc.y = round(self.y)
        self._arc.draw()


# Псевдоним для совместимости со старыми импортами
CrispText = CrispTextGpu