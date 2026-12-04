"""
Прогрев текстового движка и управление кэшами.
"""

from __future__ import annotations

import io
import time

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore

from .backend import TEXT_BACKEND
from .caches import (
    _EPHEMERAL_LAYOUT_CACHE,
    _EPHEMERAL_TEXTURE_CACHE,
    _LAYOUT_CACHE,
    _MEASURE_CACHE,
    _TEXTURE_CACHE,
    _get_pixel_ratio,
)
from .fonts import (
    _FONT_PATH_CACHE,
    _load_pil_font,
    _pt_to_px,
    resolve_font_path,
)
from .measure import measure_text_width
from .render import _render_rgba_text_image
from .text import CrispTextGpu
from .text_pil import CrispTextPil


def clear_text_cache() -> None:
    _TEXTURE_CACHE.clear()
    _EPHEMERAL_TEXTURE_CACHE.clear()
    _MEASURE_CACHE.clear()
    _LAYOUT_CACHE.clear()
    _EPHEMERAL_LAYOUT_CACHE.clear()
    _FONT_PATH_CACHE.clear()


def prewarm_text(
    text: str,
    font_name: str | tuple[str, ...] | list[str] = ("PT Serif", "Oranienbaum", "DejaVu Serif"),
    font_size: int = 13,
    bold: bool = False,
    italic: bool = False,
    color: tuple[int, ...] = (234, 224, 184),
    width: int = 0,
    align: str = "left",
    multiline: bool = False,
    scale: float | None = None,
) -> bool:
    """
    Прогревает рендер конкретной строки: FreeType, раскладка и RGBA-текстура в основном кэше.

    Вызывается на этапе загрузки (до создания окна): arcade.Texture собирается из PIL-образа
    без обращения к GPU, поэтому прогрев безопасен и переносится в игру без перерендера.
    scale=None означает взять текущий pixel ratio (без окна — 1.0).
    """
    if TEXT_BACKEND != "pil":
        return False
    if not text or arcade is None or Image is None:
        return False
    display = str(text)
    rgb = (int(color[0]), int(color[1]), int(color[2]))
    px_size = _pt_to_px(font_size)
    eff_scale = float(scale) if scale is not None else _get_pixel_ratio()
    font_path = resolve_font_path(font_name, bold=bold, italic=italic)
    wrap_w = int(width) if (multiline and width and width > 0) else 0

    sig = (
        display,
        font_path,
        px_size,
        rgb,
        wrap_w,
        align,
        bool(multiline),
        round(eff_scale, 2),
    )
    if _TEXTURE_CACHE.get(sig) is not None:
        return False

    img, lw, lh, _rows = _render_rgba_text_image(
        text=display,
        font_path=font_path,
        font_size=font_size,
        px_size=px_size,
        rgb=rgb,
        wrap_width=wrap_w if wrap_w > 0 else None,
        align=align,
        multiline=bool(multiline),
        scale=eff_scale,
        font_name=font_name,
        bold=bold,
        italic=italic,
    )
    if img is None:
        return False
    try:
        tex = arcade.Texture(img)
    except Exception:
        buf = io.BytesIO()
        img.save(buf, format="PNG")
        buf.seek(0)
        tex = arcade.load_texture(buf)
    _TEXTURE_CACHE.put(sig, (tex, lw, lh))
    return True


def warm_texts(specs: list[dict]) -> int:
    """Прогревает пачку строк по словарям-спецификациям (text, font_size, font_name, ...).

    Используется экраном загрузки (ui/views/loading_view.py): за кадр прогревается
    несколько строк, чтобы не блокировать отрисовку.
    """
    warmed = 0
    for spec in specs:
        if not isinstance(spec, dict):
            continue
        text = spec.get("text")
        if not text:
            continue
        if prewarm_text(
            text=str(text),
            font_name=spec.get("font_name", ("PT Serif", "Oranienbaum", "DejaVu Serif")),
            font_size=int(spec.get("font_size", 13)),
            bold=bool(spec.get("bold", False)),
            italic=bool(spec.get("italic", False)),
            color=tuple(spec.get("color", (234, 224, 184))),
            width=int(spec.get("width", 0) or 0),
            align=str(spec.get("align", "left")),
            multiline=bool(spec.get("multiline", False)),
        ):
            warmed += 1
    return warmed


def prewarm_font(
    font_name: str | tuple[str, ...] | list[str],
    font_sizes: range | list[int] | tuple[int, ...] = range(10, 27, 2),
    bold: bool = False,
    italic: bool = False,
) -> int:
    """Прогревает PIL-объекты шрифта по всем рабочим размерам + измерительный путь."""
    warmed = 0
    for size in font_sizes:
        px = _pt_to_px(size)
        path = resolve_font_path(font_name, bold=bold, italic=italic)
        if _load_pil_font(path, px) is not None:
            warmed += 1
        for hi in (px * 2,):
            if _load_pil_font(path, max(24, hi)) is not None:
                warmed += 1
        measure_text_width(
            "ЁЖШЗъь0123 ", font_name=font_name, font_size=size, bold=bold, italic=italic
        )
    return warmed


def _iter_crisp_texts(node: Any, seen: set[int], depth: int, out: list[Any]) -> None:
    if depth > 8 or len(out) >= 512 or node is None:
        return
    if isinstance(node, (CrispTextPil, CrispTextGpu)):
        out.append(node)
        return
    if isinstance(node, (str, bytes, bytearray, int, float, bool)):
        return
    t = type(node)
    if getattr(t, "__module__", "").startswith(("arcade", "pyglet")):
        return
    if isinstance(node, dict):
        children = node.values()
    elif isinstance(node, (list, tuple, set, frozenset)):
        children = node
    else:
        node_dict = getattr(node, "__dict__", None)
        if not isinstance(node_dict, dict):
            return
        if id(node) in seen:
            return
        seen.add(id(node))
        children = node_dict.values()
    for child in children:
        _iter_crisp_texts(child, seen, depth + 1, out)


def collect_cached_gpu_textures(root: Any) -> list[Any]:
    """Собирает уже отрендеренные arcade.Texture у CrispText-текстов под root.

    Используется для постановки в очередь GPU-прогрева (atlas.add), чтобы первый
    показ оверлея/панели не собирал десятки загрузок в видеопамять в один кадр.
    """
    texts: list[Any] = []
    _iter_crisp_texts(root, set(), 0, texts)
    out: list[Any] = []
    for t in texts:
        getter = getattr(t, "cached_texture", None)
        if getter is None:
            continue
        try:
            tex = getter()
        except Exception:
            continue
        if tex is not None:
            out.append(tex)
    return out


def warm_objects(root: Any, budget_ms: float = 6.0) -> bool:
    """Прогревает все CrispText-тексты, доступные по ссылкам от root, с бюджетом времени.

    Возвращает True, когда холодных текстов не осталось. Вызывайте из on_update или
    конвейеров прогрева: за кадр рендерится столько текстов, сколько влезает в бюджет,
    вместо разового шторма PIL-рендеров в первом кадре (фризы на кликах/переходах).
    """
    texts: list[Any] = []
    _iter_crisp_texts(root, set(), 0, texts)
    if not texts:
        return True
    deadline = time.perf_counter() + max(0.0, budget_ms) / 1000.0
    for t in texts:
        try:
            cold = t.warm()
        except Exception:
            cold = False
        if cold and time.perf_counter() > deadline:
            return False
    return True
