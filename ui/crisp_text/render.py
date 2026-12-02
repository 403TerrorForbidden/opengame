"""
Низкоуровневый рендер текста: 2x суперсэмплинг FreeType + Ланцош-даунсэмплинг.

Помимо готового RGBA здесь живёт чистая геометрия блока (compute_reveal_geometry):
строки, их hi-res отступы и диапазоны строк в пикселях цели. Её использует
печатная машинка (RevealText), чтобы scissor-клипом открывать область уже
напечатанных символов того же самого блока — раскладка клипа гарантированно
совпадает с отрисованным кадром, потому что обе стороны считаются из одного
и того же _prepare_hi_layout.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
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


@dataclass(frozen=True)
class RevealGeometry:
    """Чистая (PIL-only) геометрия отрисованного текстового блока.

    lines       — строки ровно в том виде, в каком их отрисовал рендер;
    tx_hi       — x начала каждой строки на hi-res холсте (пиксели холста);
    rows        — (y0, y1) каждой строки в пикселях целевого изображения;
    target_w/h  — размер целевого изображения (после даунсэмплинга);
    logical_w/h — размер, которым блок рисуется на экране (логические пиксели).
    """

    font: Any
    scaled_px: int
    lines: tuple[str, ...]
    tx_hi: tuple[int, ...]
    rows: tuple[tuple[int, int], ...]
    target_w: int
    target_h: int
    logical_w: int
    logical_h: int
    hi_w: int
    hi_h: int
    pad_y: int
    step_y: int
    line_h: int
    ascent: int


@dataclass
class _HiLayout:
    """Промежуточная hi-res раскладка блока (общая для рендера и геометрии)."""

    font: Any
    scaled_px: int
    hi_scale: float
    pad_x: int
    pad_y: int
    lines: list[str]
    line_widths: list[int]
    tx: list[int]
    hi_w: int
    hi_h: int
    ascent: int
    descent: int
    line_h: int
    step_y: int


def _prepare_hi_layout(
    text: str,
    font_path: Path | None,
    font_size: int,
    px_size: int,
    scale: float,
    wrap_width: int | None,
    align: str,
    multiline: bool,
    font_name: str | tuple[str, ...] | list[str] | None,
    bold: bool,
    italic: bool,
) -> _HiLayout | None:
    """Считает раскладку строк на hi-res холсте (единственный источник правды)."""
    if Image is None or ImageDraw is None or not hasattr(Image, "new"):
        return None

    hi_scale = scale * SS
    scaled_px = max(24, round(px_size * hi_scale))
    font = _load_pil_font(font_path, scaled_px)
    if font is None:
        return None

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

    # Холст всегда ЧЁТНЫЙ по обеим осям: тогда даунсэмпл /2 ложится на целую сетку
    # (без дробного масштаба 0.5004) — это исключает «плавающую» фазу Ланцоша,
    # из-за которой напечатанные буквы дрожали от кадра к кадру.
    hi_w = max(8, base_img_w + pad_x * 2)
    hi_h = max(8, pad_y * 2 + ascent + descent + max(0, len(lines) - 1) * step_y)
    if hi_w % 2:
        hi_w += 1
    if hi_h % 2:
        hi_h += 1

    tx: list[int] = []
    for idx in range(len(lines)):
        lw = line_widths[idx]
        if align == "center":
            tx.append(max(pad_x, (hi_w - lw) // 2))
        elif align == "right":
            tx.append(max(pad_x, hi_w - pad_x - lw))
        else:
            tx.append(pad_x)

    return _HiLayout(
        font=font,
        scaled_px=scaled_px,
        hi_scale=hi_scale,
        pad_x=pad_x,
        pad_y=pad_y,
        lines=lines,
        line_widths=line_widths,
        tx=tx,
        hi_w=hi_w,
        hi_h=hi_h,
        ascent=ascent,
        descent=descent,
        line_h=line_h,
        step_y=step_y,
    )


def _dims_and_rows(
    layout: _HiLayout, scale: float
) -> tuple[int, int, int, int, list[tuple[int, int]]]:
    """Целевые и логические размеры холста + диапазоны строк (сверху вниз)."""
    hi_w, hi_h = layout.hi_w, layout.hi_h
    target_w = max(4, math.ceil(hi_w / SS))
    target_h = max(4, math.ceil(hi_h / SS))
    logical_w = max(2, math.ceil(target_w / scale))
    logical_h = max(2, math.ceil(target_h / scale))

    rows: list[tuple[int, int]] = []
    for idx in range(len(layout.lines)):
        top_hi = layout.pad_y + idx * layout.step_y
        bottom_hi = min(hi_h, top_hi + layout.line_h)
        y0 = max(0, min(target_h, int(top_hi // SS)))
        y1 = max(y0 + 1, min(target_h, int(-(-bottom_hi // SS))))
        rows.append((y0, y1))
    return target_w, target_h, logical_w, logical_h, rows


def compute_reveal_geometry(
    text: str,
    font_path: Path | None,
    font_size: int,
    px_size: int,
    scale: float,
    wrap_width: int | None,
    align: str,
    multiline: bool,
    font_name: str | tuple[str, ...] | list[str] | None,
    bold: bool,
    italic: bool,
) -> RevealGeometry | None:
    """Чистая геометрия блока — та же раскладка, по которой рендер рисует кадр."""
    layout = _prepare_hi_layout(
        text,
        font_path,
        font_size,
        px_size,
        scale,
        wrap_width,
        align,
        multiline,
        font_name,
        bold,
        italic,
    )
    if layout is None:
        return None
    target_w, target_h, logical_w, logical_h, rows = _dims_and_rows(layout, scale)
    return RevealGeometry(
        font=layout.font,
        scaled_px=layout.scaled_px,
        lines=tuple(layout.lines),
        tx_hi=tuple(layout.tx),
        rows=tuple(rows),
        target_w=target_w,
        target_h=target_h,
        logical_w=logical_w,
        logical_h=logical_h,
        hi_w=layout.hi_w,
        hi_h=layout.hi_h,
        pad_y=layout.pad_y,
        step_y=layout.step_y,
        line_h=layout.line_h,
        ascent=layout.ascent,
    )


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
    """
    Рендерит советский шрифт с 2x суперсэмплингом в L-маску FreeType и чистый RGBA.

    Возвращает (RGBA-картинка, логическая ширина, логическая высота, диапазоны строк):
    диапазоны строк — пары (y0, y1) в пикселях цели для каждой строки (сверху вниз).
    """
    layout = _prepare_hi_layout(
        text,
        font_path,
        font_size,
        px_size,
        scale,
        wrap_width,
        align,
        multiline,
        font_name,
        bold,
        italic,
    )
    if layout is None:
        return None, 0, 0, []

    target_w, target_h, logical_w, logical_h, line_rows = _dims_and_rows(layout, scale)
    font = layout.font
    hi_w, hi_h = layout.hi_w, layout.hi_h
    pad_x, pad_y = layout.pad_x, layout.pad_y
    step_y = layout.step_y
    lines = layout.lines

    mask = Image.new("L", (hi_w, hi_h), 0)
    draw = ImageDraw.Draw(mask)
    for idx, ln in enumerate(lines):
        if not ln:
            continue
        tx = layout.tx[idx]
        baseline_y = pad_y + layout.ascent + idx * step_y
        try:
            draw.text((tx, baseline_y), ln, fill=255, font=font, anchor="ls")
        except Exception:
            draw.text((tx, pad_y + idx * step_y), ln, fill=255, font=font)

    # Ланцош-даунсэмплинг маски сохраняет чёткие засечки без тёмных ореолов по контуру
    mask_final = mask.resize((target_w, target_h), Image.Resampling.LANCZOS)
    rgba = Image.new("RGBA", (target_w, target_h), (int(rgb[0]), int(rgb[1]), int(rgb[2]), 0))
    rgba.putalpha(mask_final)

    return rgba, logical_w, logical_h, line_rows
