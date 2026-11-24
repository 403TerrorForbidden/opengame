from __future__ import annotations

from collections import OrderedDict
import inspect
import io
import math
from pathlib import Path
from typing import Any

try:
    import arcade
except ImportError:  # pragma: no cover - допускаем unit-тесты без установленного arcade
    arcade = None  # type: ignore

try:
    from PIL import Image, ImageDraw, ImageFont
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore
    ImageFont = None  # type: ignore


FONT_DIR = Path(__file__).resolve().parent.parent / "assets" / "fonts"

# Карта локальных TTF-файлов (обычный, жирный, курсив)
FONT_FILE_MAP: dict[str, tuple[str, str, str]] = {
    "PT Sans": ("PTSans-Regular.ttf", "PTSans-Bold.ttf", "PTSans-Regular.ttf"),
    "PT Serif": ("PTSerif-Regular.ttf", "PTSerif-Bold.ttf", "PTSerif-Italic.ttf"),
    "PT Mono": ("PTMono-Regular.ttf", "PTMono-Regular.ttf", "PTMono-Regular.ttf"),
    "Russo One": ("RussoOne-Regular.ttf", "RussoOne-Regular.ttf", "RussoOne-Regular.ttf"),
    "Oranienbaum": ("Oranienbaum-Regular.ttf", "Oranienbaum-Regular.ttf", "Oranienbaum-Regular.ttf"),
    "Marck Script": ("MarckScript-Regular.ttf", "MarckScript-Regular.ttf", "MarckScript-Regular.ttf"),
    "PT Sans Narrow": ("PTSansNarrow-Bold.ttf", "PTSansNarrow-Bold.ttf", "PTSansNarrow-Bold.ttf"),
}

_FONT_OBJ_CACHE: dict[tuple[str, int], Any] = {}
_TEXTURE_CACHE: OrderedDict[tuple, tuple[Any, int, int]] = OrderedDict()
_MAX_CACHED_TEXTURES = 640
_DRAW_RECT_PARAMS: set[str] | None = None


def _get_draw_rect_params() -> set[str]:
    global _DRAW_RECT_PARAMS
    if _DRAW_RECT_PARAMS is None:
        if arcade is not None and hasattr(arcade, "draw_texture_rect"):
            try:
                _DRAW_RECT_PARAMS = set(inspect.signature(arcade.draw_texture_rect).parameters.keys())
            except Exception:
                _DRAW_RECT_PARAMS = set()
        else:
            _DRAW_RECT_PARAMS = set()
    return _DRAW_RECT_PARAMS


def _get_pixel_ratio() -> float:
    if arcade is None:
        return 1.0
    try:
        win = arcade.get_window()
        if win is not None:
            ratio = float(win.get_pixel_ratio())
            if 1.0 <= ratio <= 3.0:
                return ratio
    except Exception:
        pass
    return 1.0


def resolve_font_path(font_name: str | tuple[str, ...] | list[str] | None, bold: bool = False, italic: bool = False) -> Path | None:
    """Подбирает локальный TTF из assets/fonts/ с учётом семейства и начертания."""
    names: list[str] = []
    if isinstance(font_name, str):
        names = [font_name]
    elif isinstance(font_name, (tuple, list)):
        names = [str(n) for n in font_name]

    idx = 2 if italic else (1 if bold else 0)
    for name in names:
        triple = FONT_FILE_MAP.get(name)
        if triple:
            candidate = FONT_DIR / triple[idx]
            if candidate.exists():
                return candidate
            fallback = FONT_DIR / triple[0]
            if fallback.exists():
                return fallback

    default_name = "PTSans-Bold.ttf" if bold else "PTSans-Regular.ttf"
    default_path = FONT_DIR / default_name
    if default_path.exists():
        return default_path
    return None


def _load_pil_font(font_path: Path | None, px_size: int) -> Any:
    if ImageFont is None:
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
    if font is None:
        try:
            font = ImageFont.load_default(size=px_size)
        except TypeError:
            font = ImageFont.load_default()
    _FONT_OBJ_CACHE[key] = font
    return font


def _pt_to_px(font_size: int) -> int:
    """Переводит пункты (как в pyglet 96 DPI) в чёткие пиксели FreeType."""
    return max(14, round(int(font_size) * 1.28))


def wrap_text_by_pixel_width(
    text: str,
    max_width: int | float | None,
    font_name: str | tuple[str, ...] | list[str] | None = None,
    font_size: int = 13,
    bold: bool = False,
    italic: bool = False,
) -> list[str]:
    """Разбивает текст по строкам с точным измерением ширины глифов через FreeType (или эвристику в headless)."""
    if not text:
        return [""]
    if not max_width or max_width <= 0:
        return text.split("\n")

    px_size = _pt_to_px(font_size)
    font = _load_pil_font(resolve_font_path(font_name, bold=bold, italic=italic), px_size)

    def _measure(sample: str) -> float:
        if font is not None:
            try:
                return float(font.getlength(sample))
            except Exception:
                bbox = font.getbbox(sample)
                return float(max(0, bbox[2] - bbox[0]))
        return len(sample) * (px_size * 0.54)

    out_lines: list[str] = []
    for raw_para in text.split("\n"):
        if raw_para == "":
            out_lines.append("")
            continue
        words = raw_para.split(" ")
        cur = ""
        for word in words:
            if not cur:
                if _measure(word) <= max_width:
                    cur = word
                else:
                    # Разбиваем сверхдлинное слово посимвольно
                    part = ""
                    for ch in word:
                        if part and _measure(part + ch) > max_width:
                            out_lines.append(part)
                            part = ch
                        else:
                            part += ch
                    cur = part
            else:
                cand = f"{cur} {word}"
                if _measure(cand) <= max_width:
                    cur = cand
                else:
                    out_lines.append(cur)
                    if _measure(word) <= max_width:
                        cur = word
                    else:
                        part = ""
                        for ch in word:
                            if part and _measure(part + ch) > max_width:
                                out_lines.append(part)
                                part = ch
                            else:
                                part += ch
                        cur = part
        out_lines.append(cur)
    return out_lines or [""]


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
) -> tuple[Any, int, int]:
    """Рендерит текст в L-маску FreeType и переносит её в чистый RGBA без тёмных ореолов по краям."""
    if Image is None or ImageDraw is None:
        return None, 0, 0

    scaled_px = max(12, round(px_size * scale))
    font = _load_pil_font(font_path, scaled_px)
    if font is None:
        return None, 0, 0

    if multiline and wrap_width and wrap_width > 0:
        lines = wrap_text_by_pixel_width(
            text, max_width=wrap_width, font_name=font_name,
            font_size=font_size, bold=bold, italic=italic,
        )
    else:
        lines = text.split("\n")

    try:
        ascent, descent = font.getmetrics()
    except Exception:
        ascent, descent = int(scaled_px * 0.8), int(scaled_px * 0.25)

    line_h = max(scaled_px, ascent + descent)
    step_y = max(line_h + max(2, round(2 * scale)), round(scaled_px * 1.34))

    line_widths: list[int] = []
    for ln in lines:
        try:
            w = math.ceil(font.getlength(ln))
        except Exception:
            bbox = font.getbbox(ln or " ")
            w = max(0, bbox[2] - bbox[0])
        line_widths.append(w)

    content_w = max(line_widths) if line_widths else 1
    pad_x = max(2, round(2 * scale))
    pad_y = max(2, round(2 * scale))
    if multiline and wrap_width and wrap_width > 0 and align in ("center", "right"):
        base_img_w = max(math.ceil(wrap_width * scale), content_w)
    else:
        base_img_w = content_w

    img_w = max(4, base_img_w + pad_x * 2)
    img_h = max(4, pad_y * 2 + ascent + descent + max(0, len(lines) - 1) * step_y)
    logical_w = max(2, math.ceil(img_w / scale))
    logical_h = max(2, math.ceil(img_h / scale))

    mask = Image.new("L", (img_w, img_h), 0)
    draw = ImageDraw.Draw(mask)
    for idx, ln in enumerate(lines):
        if not ln:
            continue
        lw = line_widths[idx]
        if align == "center":
            tx = max(pad_x, (img_w - lw) // 2)
        elif align == "right":
            tx = max(pad_x, img_w - pad_x - lw)
        else:
            tx = pad_x
        baseline_y = pad_y + ascent + idx * step_y
        try:
            draw.text((tx, baseline_y), ln, fill=255, font=font, anchor="ls")
        except Exception:
            draw.text((tx, pad_y + idx * step_y), ln, fill=255, font=font)

    rgba = Image.new("RGBA", (img_w, img_h), (int(rgb[0]), int(rgb[1]), int(rgb[2]), 0))
    rgba.putalpha(mask)
    return rgba, logical_w, logical_h


def clear_text_cache() -> None:
    _TEXTURE_CACHE.clear()


class CrispText:
    """Резкий FreeType-рендерер текста поверх кэшированных RGBA-текстур (совместим с API arcade.Text)."""

    def __init__(
        self,
        text: str,
        x: float,
        y: float,
        color: tuple[int, ...] = (230, 218, 190),
        font_size: int = 13,
        width: int = 0,
        align: str = "left",
        font_name: str | tuple[str, ...] | list[str] = ("PT Sans",),
        bold: bool = False,
        italic: bool = False,
        anchor_x: str = "left",
        anchor_y: str = "baseline",
        multiline: bool = False,
        shadow: bool = False,
    ):
        self.text = "" if text is None else str(text)
        self.x = float(x)
        self.y = float(y)
        self.color = tuple(color)
        self.font_size = max(12, int(font_size))
        self.width = int(width) if width else 0
        self.align = align
        self.font_name = font_name
        self.bold = bool(bold)
        self.italic = bool(italic)
        self.anchor_x = anchor_x
        self.anchor_y = anchor_y
        self.multiline = bool(multiline)
        self.shadow = bool(shadow)

    def wrap_text(self, raw_text: str) -> str:
        """Возвращает текст с предрасставленными переносами под текущую ширину, исключая скачки слов."""
        if not self.width or self.width <= 0:
            return raw_text
        lines = wrap_text_by_pixel_width(
            raw_text,
            max_width=self.width,
            font_name=self.font_name,
            font_size=self.font_size,
            bold=self.bold,
            italic=self.italic,
        )
        return "\n".join(lines)

    def _get_cached_texture(self) -> tuple[Any, int, int]:
        if not self.text or arcade is None or Image is None:
            return None, 0, 0

        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        px_size = _pt_to_px(self.font_size)
        scale = _get_pixel_ratio()
        font_path = resolve_font_path(self.font_name, bold=self.bold, italic=self.italic)
        wrap_w = self.width if (self.multiline and self.width > 0) else 0
        key = (
            self.text,
            str(font_path) if font_path else "",
            px_size,
            rgb,
            wrap_w,
            self.align,
            self.multiline,
            round(scale, 2),
        )
        cached = _TEXTURE_CACHE.get(key)
        if cached is not None:
            _TEXTURE_CACHE.move_to_end(key)
            return cached

        img, lw, lh = _render_rgba_text_image(
            text=self.text,
            font_path=font_path,
            font_size=self.font_size,
            px_size=px_size,
            rgb=rgb,
            wrap_width=wrap_w if wrap_w > 0 else None,
            align=self.align,
            multiline=self.multiline,
            scale=scale,
            font_name=self.font_name,
            bold=self.bold,
            italic=self.italic,
        )
        if img is None:
            return None, 0, 0

        tex = None
        try:
            tex = arcade.Texture(img)
        except Exception:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            tex = arcade.load_texture(buf)

        entry = (tex, lw, lh)
        _TEXTURE_CACHE[key] = entry
        if len(_TEXTURE_CACHE) > _MAX_CACHED_TEXTURES:
            _TEXTURE_CACHE.popitem(last=False)
        return entry

    def draw(self) -> None:
        if not self.text or arcade is None:
            return
        alpha = int(self.color[3]) if len(self.color) >= 4 else 255
        if alpha <= 0:
            return

        tex, lw, lh = self._get_cached_texture()
        if tex is None or lw <= 0 or lh <= 0:
            return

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
            # baseline: смещаем чуть вниз под выносные элементы
            bottom = round(self.y - max(3, round(self.font_size * 0.25)))

        rect = arcade.XYWH(left + lw / 2.0, bottom + lh / 2.0, lw, lh)
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        arcade.draw_texture_rect(tex, rect, **kwargs)
