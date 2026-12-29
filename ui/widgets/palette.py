"""Цветовая палитра (СССР 1986), типографика и загрузка советских шрифтов.

Реэкспортирует единые токены из `ui.theme.tokens` для обратной совместимости.
"""

from __future__ import annotations

import logging
from pathlib import Path

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

try:
    from core.logging_config import get_logger

    logger = get_logger(__name__)
except ImportError:  # pragma: no cover
    logger = logging.getLogger(__name__)

from ui.theme.tokens import (
    FONT_BODY,
    FONT_BOOK,
    FONT_CONDENSED,
    FONT_DISPLAY,
    FONT_HAND,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    FONT_SANS,
    PALETTE,
    RADIUS,
    SPACE,
    SURFACES,
    TYPE_SCALE,
    line_step_for,
)


def clip_text(text: str, max_chars: int) -> str:
    """Аккуратная обрезка текста с многоточием по целым символам."""
    if len(text) <= max_chars:
        return text
    if max_chars <= 3:
        return text[:max_chars]
    return text[: max_chars - 1].rstrip() + "…"


def _clamp_rgb(r: float, g: float, b: float) -> tuple[int, int, int]:
    return (max(0, min(255, round(r))), max(0, min(255, round(g))), max(0, min(255, round(b))))


def color_luminance(rgb: tuple[int, ...]) -> float:
    return 0.299 * rgb[0] + 0.587 * rgb[1] + 0.114 * rgb[2]


def compute_disabled_button_colors(
    bg_color: tuple[int, ...],
) -> tuple[tuple[int, int, int], tuple[int, int, int], tuple[int, int, int]]:
    """Подбирает контрастные (bg, border, text) для неактивной кнопки в зависимости от её светлоты."""
    base_luma = color_luminance(bg_color)
    if base_luma >= 135:
        bg = _clamp_rgb(bg_color[0] * 0.80, bg_color[1] * 0.79, bg_color[2] * 0.76)
        border = (128, 116, 94)
        text = (86, 74, 58)
    else:
        bg = _clamp_rgb(bg_color[0] * 0.68 + 14, bg_color[1] * 0.68 + 14, bg_color[2] * 0.68 + 12)
        border = (90, 84, 74)
        text = (192, 184, 162)
    return bg, border, text


def register_soviet_fonts(font_dir: Path) -> None:
    """Подгружает локальные TTF-шрифты из assets/fonts/."""
    if arcade is None or not font_dir.exists():
        return
    loaded = []
    for ttf in sorted(font_dir.glob("*.ttf")):
        try:
            arcade.load_font(str(ttf))
            loaded.append(ttf.name)
        except Exception as exc:
            logger.warning("Ошибка загрузки %s: %s", ttf.name, exc)
    if loaded:
        logger.info("Загружены советские шрифты: %s", ", ".join(loaded))


__all__ = [
    "FONT_BODY",
    "FONT_BOOK",
    "FONT_CONDENSED",
    "FONT_DISPLAY",
    "FONT_HAND",
    "FONT_HEADER",
    "FONT_MONO",
    "FONT_POSTER",
    "FONT_SANS",
    "PALETTE",
    "RADIUS",
    "SPACE",
    "SURFACES",
    "TYPE_SCALE",
    "clip_text",
    "color_luminance",
    "compute_disabled_button_colors",
    "line_step_for",
    "register_soviet_fonts",
]
