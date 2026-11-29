"""
Пакет чёткого текста: два бэкенда рендера с общим публичным API.

По умолчанию — GPU (arcade.Text, атлас глифов). Прежний PIL-рендер с 2x
суперсэмплингом сохранён и включается строкой ``TEXT_BACKEND = "pil"`` в
ui/crisp_text/backend.py. Импорты по проекту не меняются:
``from ui.crisp_text import CrispText, measure_text_width, ...``.
"""

from __future__ import annotations

from typing import TypeAlias

from .backend import TEXT_BACKEND
from .caches import (
    _EPHEMERAL_LAYOUT_CACHE,
    _EPHEMERAL_TEXTURE_CACHE,
    _LAYOUT_CACHE,
    _MEASURE_CACHE,
    _TEXTURE_CACHE,
    _get_draw_rect_params,
    _get_pixel_ratio,
)
from .fonts import (
    FONT_DIR,
    FONT_FILE_MAP,
    _load_pil_font,
    _pt_to_px,
    resolve_font_path,
)
from .measure import (
    clip_text_to_width,
    estimate_line_step,
    measure_text_width,
    wrap_text_by_pixel_width,
)
from .prewarm import clear_text_cache, prewarm_font, prewarm_text, warm_texts
from .text import CrispTextGpu
from .text_pil import CrispTextPil
from .typewriter import TYPEWRITER_REVEAL_STEP

if TEXT_BACKEND == "pil":
    CrispText: TypeAlias = CrispTextPil
else:
    CrispText: TypeAlias = CrispTextGpu

__all__ = [
    "FONT_DIR",
    "FONT_FILE_MAP",
    "TEXT_BACKEND",
    "TYPEWRITER_REVEAL_STEP",
    "CrispText",
    "CrispTextGpu",
    "CrispTextPil",
    "clear_text_cache",
    "clip_text_to_width",
    "estimate_line_step",
    "measure_text_width",
    "prewarm_font",
    "prewarm_text",
    "resolve_font_path",
    "warm_texts",
    "wrap_text_by_pixel_width",
    "_EPHEMERAL_LAYOUT_CACHE",
    "_EPHEMERAL_TEXTURE_CACHE",
    "_LAYOUT_CACHE",
    "_MEASURE_CACHE",
    "_TEXTURE_CACHE",
    "_get_draw_rect_params",
    "_get_pixel_ratio",
]