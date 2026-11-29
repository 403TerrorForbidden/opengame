"""Шрифты: карта TTF-файлов, разрешение путей и кэш PIL-объектов FreeType."""

from __future__ import annotations

from pathlib import Path
from typing import Any

try:
    from PIL import ImageFont
except ImportError:  # pragma: no cover
    ImageFont = None  # type: ignore


def _get_font_dir() -> Path:
    try:
        from data.config_loader import get_asset_dir

        cand = get_asset_dir() / "fonts"
        if cand.exists():
            return cand
    except Exception:
        pass
    return Path(__file__).resolve().parent.parent.parent / "assets" / "fonts"


FONT_DIR = _get_font_dir()

# Карта локальных TTF-файлов (обычный, жирный, курсив)
FONT_FILE_MAP: dict[str, tuple[str, str, str]] = {
    "PT Serif": ("PTSerif-Regular.ttf", "PTSerif-Bold.ttf", "PTSerif-Italic.ttf"),
    "PT Mono": ("PTMono-Regular.ttf", "PTMono-Regular.ttf", "PTMono-Regular.ttf"),
    "Oranienbaum": (
        "Oranienbaum-Regular.ttf",
        "Oranienbaum-Regular.ttf",
        "Oranienbaum-Regular.ttf",
    ),
    "Russo One": ("RussoOne-Regular.ttf", "RussoOne-Regular.ttf", "RussoOne-Regular.ttf"),
    "Marck Script": (
        "MarckScript-Regular.ttf",
        "MarckScript-Regular.ttf",
        "MarckScript-Regular.ttf",
    ),
    "PT Sans": ("PTSans-Regular.ttf", "PTSans-Bold.ttf", "PTSans-Regular.ttf"),
    "PT Sans Narrow": ("PTSansNarrow-Bold.ttf", "PTSansNarrow-Bold.ttf", "PTSansNarrow-Bold.ttf"),
}

_FONT_OBJ_CACHE: dict[tuple[str, int], Any] = {}
_FONT_PATH_CACHE: dict[tuple[tuple[str, ...], bool, bool], Path | None] = {}


def resolve_font_path(
    font_name: str | tuple[str, ...] | list[str] | None,
    bold: bool = False,
    italic: bool = False,
) -> Path | None:
    """Подбирает локальный TTF из assets/fonts/ с учётом семейства и начертания (с кэшем)."""
    if isinstance(font_name, str):
        names: tuple[str, ...] = (font_name,)
    elif isinstance(font_name, (tuple, list)):
        names = tuple(str(n) for n in font_name)
    else:
        names = ()

    cache_key = (names, bool(bold), bool(italic))
    cached = _FONT_PATH_CACHE.get(cache_key)
    if cached is not None or cache_key in _FONT_PATH_CACHE:
        return cached

    font_dir = FONT_DIR
    idx = 2 if italic else (1 if bold else 0)
    result: Path | None = None
    for name in names:
        triple = FONT_FILE_MAP.get(name)
        if triple:
            candidate = font_dir / triple[idx]
            if candidate.exists():
                result = candidate
                break
            fallback = font_dir / triple[0]
            if fallback.exists():
                result = fallback
                break

    if result is None:
        default_name = (
            "PTSerif-Bold.ttf"
            if bold
            else ("PTSerif-Italic.ttf" if italic else "PTSerif-Regular.ttf")
        )
        default_path = font_dir / default_name
        if default_path.exists():
            result = default_path

    _FONT_PATH_CACHE[cache_key] = result
    return result


def _load_pil_font(font_path: Path | None, px_size: int) -> Any:
    if ImageFont is None or not hasattr(ImageFont, "truetype"):
        return None
    key = (str(font_path) if font_path else "<default>", px_size)
    cached = _FONT_OBJ_CACHE.get(key)
    if cached is not None:
        return cached
    font = None
    if font_path is not None and font_path.exists():
        try:
            font = ImageFont.truetype(str(font_path), size=px_size)
        except Exception:
            font = None
    if font is None and hasattr(ImageFont, "load_default"):
        try:
            font = ImageFont.load_default(size=px_size)
        except TypeError:
            font = ImageFont.load_default()
        except Exception:
            font = None
    if font is not None:
        _FONT_OBJ_CACHE[key] = font
    return font


def _pt_to_px(font_size: int) -> int:
    """Переводит пункты в чёткие пиксели FreeType для засечковой типографики."""
    return max(15, round(int(font_size) * 1.32))