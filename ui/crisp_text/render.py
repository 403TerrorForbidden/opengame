"""
Низкоуровневый рендер текста: 2x суперсэмплинг FreeType + Ланцош-даунсэмплинг."""

from __future__ import annotations

import math
from pathlib import Path
from typing import Any

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

from .fonts import _load_pil_font
from .measure import wrap_text_by_pixel_width

SS = 2.0


def _render_rgba_text_image(
    text: str,
    font_path: Path | None,
    font_size: int,
    px_size: int,
    rgb: tuple[int, int, int],
    wrap_width: int | None,
    align: str,
    multiline: bool,
    scale: float,
    font_name: str | tuple[str, ...] | list[str] | None,
    bold: bool,
    italic: bool,
) -> tuple[Any, int, int, list[tuple[int, int]]]:
    """Рендерит советский шрифт с 2x суперсэмплингом в L-маску FreeType и чистый RGBA.

    Возвращает (RGBA-картинка, логическая ширина, логическая высота, диапазоны строк):
    диапазоны строк — пары (y0, y1) в пикселях цели для каждой строки (сверху вниз),
    используются для покадровой обрезки готового блока без перерендера (печатающая машинка).
    """
    if Image is None or ImageDraw is None or not hasattr(Image, "new"):
        return None, 0, 0, []

    ss = SS
    hi_scale = scale * ss
    scaled_px = max(24, round(px_size * hi_scale))
    font = _load_pil_font(font_path, scaled_px)
    if font is None:
        return None, 0, 0, []

    if multiline and wrap_width and wrap_width > 0:
        lines = wrap_text_by_pixel_width(
            text,
            max_width=wrap_width,
            font_name=font_name,
            font_size=font_size,
            bold=bold,
            italic=italic,
        )
    else:
        lines = text.split("\n")

    try:
        ascent, descent = font.getmetrics()
    except Exception:
        ascent, descent = int(scaled_px * 0.8), int(scaled_px * 0.25)

    line_h = max(scaled_px, ascent + descent)
    step_y = max(line_h + max(4, round(3 * hi_scale)), round(scaled_px * 1.36))

    line_widths: list[int] = []
    for ln in lines:
        try:
            w = math.ceil(font.getlength(ln))
        except Exception:
            bbox = font.getbbox(ln or " ")
            w = max(0, bbox[2] - bbox[0])
        line_widths.append(w)

    content_w = max(line_widths) if line_widths else 1
    pad_x = max(4, round(2.5 * hi_scale))
    pad_y = max(4, round(2.5 * hi_scale))
    if multiline and wrap_width and wrap_width > 0 and align in ("center", "right"):
        base_img_w = max(math.ceil(wrap_width * hi_scale), content_w)
    else:
        base_img_w = content_w

    hi_w = max(8, base_img_w + pad_x * 2)
    hi_h = max(8, pad_y * 2 + ascent + descent + max(0, len(lines) - 1) * step_y)

    target_w = max(4, math.ceil(hi_w / ss))
    target_h = max(4, math.ceil(hi_h / ss))
    logical_w = max(2, math.ceil(target_w / scale))
    logical_h = max(2, math.ceil(target_h / scale))

    mask = Image.new("L", (hi_w, hi_h), 0)
    draw = ImageDraw.Draw(mask)
    for idx, ln in enumerate(lines):
        if not ln:
            continue
        lw = line_widths[idx]
        if align == "center":
            tx = max(pad_x, (hi_w - lw) // 2)
        elif align == "right":
            tx = max(pad_x, hi_w - pad_x - lw)
        else:
            tx = pad_x
        baseline_y = pad_y + ascent + idx * step_y
        try:
            draw.text((tx, baseline_y), ln, fill=255, font=font, anchor="ls")
        except Exception:
            draw.text((tx, pad_y + idx * step_y), ln, fill=255, font=font)

    # Ланцош-даунсэмплинг маски сохраняет чёткие засечки без тёмных ореолов по контуру
    mask_final = mask.resize((target_w, target_h), Image.Resampling.LANCZOS)
    rgba = Image.new("RGBA", (target_w, target_h), (int(rgb[0]), int(rgb[1]), int(rgb[2]), 0))
    rgba.putalpha(mask_final)

    line_rows: list[tuple[int, int]] = []
    for idx in range(len(lines)):
        top_hi = pad_y + idx * step_y
        bottom_hi = min(hi_h, top_hi + line_h)
        y0 = max(0, min(target_h, int(top_hi // ss)))
        y1 = max(y0 + 1, min(target_h, int(-(-bottom_hi // ss))))
        line_rows.append((y0, y1))
    return rgba, logical_w, logical_h, line_rows