from __future__ import annotations

import inspect
import io
import math
import time
from collections import OrderedDict
from pathlib import Path
from typing import Any, Iterable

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

# Фильтр даунсемплинга маски при суперсэмплинге: LANCZOS держит чёткие засечки.
# Можно заменить на Image.Resampling.BILINEAR — рендер дешевле, текст чуть мягче.
DOWNSCALE_FILTER = Image.Resampling.LANCZOS if Image is not None else None

# Шаг квантования печатной машинки (в символах): текстура текста перерисовывается
# не каждый кадр, а раз в N символов. 1 = прежний посимвольный режим.
TYPEWRITER_REVEAL_STEP = 3


def _get_font_dir() -> Path:
    try:
        from data.config_loader import get_asset_dir

        cand = get_asset_dir() / "fonts"
        if cand.exists():
            return cand
    except Exception:
        pass
    return Path(__file__).resolve().parent.parent / "assets" / "fonts"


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
# Кэш измерений ширины текста (text, font_path, px_size) -> ширина
_MEASURE_CACHE: dict[tuple[str, str, int], float] = {}
_MEASURE_CACHE_MAX = 8192

# Кэш готовой раскладки (обрезка/перенос) -> (display_text, was_clipped)
_LAYOUT_CACHE: OrderedDict[tuple, tuple[str, bool]] = OrderedDict()
_MAX_CACHED_LAYOUTS = 2048

# Увеличенный кэш текстур: 4096 записей + ограничение по памяти
_TEXTURE_CACHE: OrderedDict[tuple, tuple[Any, int, int]] = OrderedDict()
_MAX_CACHED_TEXTURES = 4096
_TEXTURE_CACHE_BUDGET = 192 * 1024 * 1024
_texture_cache_bytes = 0
# Закреплённые сигнатуры (пре-рендер через warm_texts) не вымываются LRU-кэшем
_PINNED_SIGS: set[tuple] = set()
_DRAW_RECT_PARAMS: set[str] | None = None

# Кэш pixel ratio (обновляется раз в секунду, а не на каждый текст каждый кадр)
_PIXEL_RATIO_CACHE = 1.0
_PIXEL_RATIO_TS = 0.0
_PIXEL_RATIO_TTL = 1.0


def _texture_mem(tex: Any) -> int:
    """Приблизительный размер RGBA-текстуры в байтах."""
    try:
        return int(getattr(tex, "width", 0)) * int(getattr(tex, "height", 0)) * 4
    except Exception:
        return 0


def _cache_put_texture(sig: tuple, entry: tuple[Any, int, int]) -> None:
    """Кладёт текстуру в LRU-кэш с контролем числа записей, памяти и закреплённых записей."""
    global _texture_cache_bytes
    old = _TEXTURE_CACHE.pop(sig, None)
    if old is not None:
        _texture_cache_bytes -= _texture_mem(old[0])
    _TEXTURE_CACHE[sig] = entry
    _texture_cache_bytes += _texture_mem(entry[0])
    while _TEXTURE_CACHE and (
        len(_TEXTURE_CACHE) > _MAX_CACHED_TEXTURES or _texture_cache_bytes > _TEXTURE_CACHE_BUDGET
    ):
        victim_sig = None
        for cand_sig in _TEXTURE_CACHE:
            if cand_sig not in _PINNED_SIGS:
                victim_sig = cand_sig
                break
        if victim_sig is None:
            break
        _old_entry = _TEXTURE_CACHE.pop(victim_sig)
        _texture_cache_bytes -= _texture_mem(_old_entry[0])
    _texture_cache_bytes = max(_texture_cache_bytes, 0)


def _get_draw_rect_params() -> set[str]:
    global _DRAW_RECT_PARAMS
    if _DRAW_RECT_PARAMS is None:
        if arcade is not None and hasattr(arcade, "draw_texture_rect"):
            try:
                _DRAW_RECT_PARAMS = set(
                    inspect.signature(arcade.draw_texture_rect).parameters.keys()
                )
            except Exception:
                _DRAW_RECT_PARAMS = set()
        else:
            _DRAW_RECT_PARAMS = set()
    return _DRAW_RECT_PARAMS


def _get_pixel_ratio() -> float:
    global _PIXEL_RATIO_CACHE, _PIXEL_RATIO_TS
    now = time.monotonic()
    if now - _PIXEL_RATIO_TS < _PIXEL_RATIO_TTL:
        return _PIXEL_RATIO_CACHE
    ratio = 1.0
    if arcade is not None:
        try:
            win = arcade.get_window()
            if win is not None:
                cand = float(win.get_pixel_ratio())
                if 1.0 <= cand <= 3.0:
                    ratio = cand
        except Exception:
            ratio = _PIXEL_RATIO_CACHE
    _PIXEL_RATIO_CACHE = ratio
    _PIXEL_RATIO_TS = now
    return ratio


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


def measure_text_width(
    text: str,
    font_name: str | tuple[str, ...] | list[str] | None = (
        "PT Serif",
        "Oranienbaum",
        "DejaVu Serif",
    ),
    font_size: int = 13,
    bold: bool = False,
    italic: bool = False,
) -> float:
    """Измеряет точную ширину строки в логических пикселях (FreeType + кэш измерений)."""
    if not text:
        return 0.0
    if "\n" in text:
        return max(
            measure_text_width(
                line, font_name=font_name, font_size=font_size, bold=bold, italic=italic
            )
            for line in text.split("\n")
        )
    px_size = _pt_to_px(font_size)
    font_path = resolve_font_path(font_name, bold=bold, italic=italic)
    key = (text, str(font_path) if font_path else "", px_size)
    cached = _MEASURE_CACHE.get(key)
    if cached is not None:
        return cached

    font = _load_pil_font(font_path, px_size)
    if font is not None:
        try:
            width = float(font.getlength(text))
        except Exception:
            try:
                bbox = font.getbbox(text)
                width = float(max(0, bbox[2] - bbox[0]))
            except Exception:
                coeff = 0.60 if bold else 0.56
                width = float(len(text) * (px_size * coeff))
    else:
        coeff = 0.60 if bold else 0.56
        width = float(len(text) * (px_size * coeff))

    if len(_MEASURE_CACHE) >= _MEASURE_CACHE_MAX:
        _MEASURE_CACHE.clear()
    _MEASURE_CACHE[key] = width
    return width


def clip_text_to_width(
    text: str,
    max_width: float,
    font_name: str | tuple[str, ...] | list[str] | None = (
        "PT Serif",
        "Oranienbaum",
        "DejaVu Serif",
    ),
    font_size: int = 13,
    bold: bool = False,
    italic: bool = False,
    ellipsis: str = "…",
) -> tuple[str, bool]:
    """Обрезает однострочный текст строго по ширине в пикселях с многоточием."""
    raw = "" if text is None else str(text)
    if not raw or not max_width or max_width <= 0:
        return raw, False
    if (
        measure_text_width(raw, font_name=font_name, font_size=font_size, bold=bold, italic=italic)
        <= max_width
    ):
        return raw, False

    ell_w = measure_text_width(
        ellipsis, font_name=font_name, font_size=font_size, bold=bold, italic=italic
    )
    if ell_w >= max_width:
        # Крайне узкое поле — оставляем хотя бы один символ или пустую строку
        for n in range(len(raw), 0, -1):
            sub = raw[:n]
            if (
                measure_text_width(
                    sub, font_name=font_name, font_size=font_size, bold=bold, italic=italic
                )
                <= max_width
            ):
                return sub, True
        return "", True

    lo, hi = 0, len(raw)
    best = ellipsis
    while lo <= hi:
        mid = (lo + hi) // 2
        cand = raw[:mid].rstrip() + ellipsis
        cw = measure_text_width(
            cand, font_name=font_name, font_size=font_size, bold=bold, italic=italic
        )
        if cw <= max_width:
            best = cand
            lo = mid + 1
        else:
            hi = mid - 1
    return best, True


def estimate_line_step(font_size: int) -> int:
    """Возвращает шаг строки в логических пикселях для оценки высоты текстового блока."""
    px_size = _pt_to_px(font_size)
    return max(18, round(px_size * 1.36))


def wrap_text_by_pixel_width(
    text: str,
    max_width: int | float | None,
    font_name: str | tuple[str, ...] | list[str] | None = None,
    font_size: int = 13,
    bold: bool = False,
    italic: bool = False,
) -> list[str]:
    """Разбивает текст по строкам с точным измерением ширины глифов через FreeType (измерения кэшируются)."""
    if not text:
        return [""]
    if not max_width or max_width <= 0:
        return text.split("\n")

    def _measure(sample: str) -> float:
        return measure_text_width(
            sample, font_name=font_name, font_size=font_size, bold=bold, italic=italic
        )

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
    """Рендерит советский шрифт с 2x суперсэмплингом в L-маску FreeType и чистый RGBA."""
    if Image is None or ImageDraw is None or not hasattr(Image, "new"):
        return None, 0, 0

    ss = 2.0
    hi_scale = scale * ss
    scaled_px = max(24, round(px_size * hi_scale))
    font = _load_pil_font(font_path, scaled_px)
    if font is None:
        return None, 0, 0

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

    # Даунсемплинг маски сохраняет чёткие засечки без тёмных ореолов по контуру
    resize_filter = DOWNSCALE_FILTER if DOWNSCALE_FILTER is not None else Image.Resampling.LANCZOS
    mask_final = mask.resize((target_w, target_h), resize_filter)
    rgba = Image.new("RGBA", (target_w, target_h), (int(rgb[0]), int(rgb[1]), int(rgb[2]), 0))
    rgba.putalpha(mask_final)
    return rgba, logical_w, logical_h


def clear_text_cache() -> None:
    global _texture_cache_bytes
    _TEXTURE_CACHE.clear()
    _texture_cache_bytes = 0
    _MEASURE_CACHE.clear()
    _LAYOUT_CACHE.clear()
    _FONT_PATH_CACHE.clear()
    _PINNED_SIGS.clear()


def warm_texts(specs: Iterable[dict]) -> int:
    """
    Пре-рендер часто используемых надписей в кэш текстур (вызывать на экране загрузки).

    Каждый элемент specs — dict с ключами:
        text (обязателен), font_size, font_name, color, bold, italic,
        width, multiline, align
    Закреплённые записи не вымываются LRU-кэшем до clear_text_cache().
    Возвращает число реально отрендеренных текстур.
    """
    if arcade is None or Image is None:
        return 0
    rendered = 0
    for spec in specs:
        text = "" if spec.get("text") is None else str(spec["text"])
        if not text:
            continue
        color = tuple(spec.get("color", (234, 224, 184)))
        font_size = int(spec.get("font_size", 13))
        bold = bool(spec.get("bold", False))
        italic = bool(spec.get("italic", False))
        font_name = spec.get("font_name", ("PT Serif", "Oranienbaum", "DejaVu Serif"))
        multiline = bool(spec.get("multiline", False))
        align = str(spec.get("align", "left"))
        width = int(spec.get("width", 0) or 0)

        px_size = _pt_to_px(font_size)
        scale = _get_pixel_ratio()
        font_path = resolve_font_path(font_name, bold=bold, italic=italic)
        wrap_w = width if (multiline and width > 0) else 0
        rgb = (int(color[0]), int(color[1]), int(color[2]))
        sig = (text, font_path, px_size, rgb, wrap_w, align, multiline, round(scale, 2))

        if sig in _TEXTURE_CACHE:
            _TEXTURE_CACHE.move_to_end(sig)
            _PINNED_SIGS.add(sig)
            continue

        img, lw, lh = _render_rgba_text_image(
            text=text,
            font_path=font_path,
            font_size=font_size,
            px_size=px_size,
            rgb=rgb,
            wrap_width=wrap_w if wrap_w > 0 else None,
            align=align,
            multiline=multiline,
            scale=scale,
            font_name=font_name,
            bold=bold,
            italic=italic,
        )
        if img is None:
            continue
        try:
            tex = arcade.Texture(img)
        except Exception:
            buf = io.BytesIO()
            img.save(buf, format="PNG")
            buf.seek(0)
            tex = arcade.load_texture(buf)
        _cache_put_texture(sig, (tex, lw, lh))
        _PINNED_SIGS.add(sig)
        rendered += 1
    return rendered


class CrispText:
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
        cached = _LAYOUT_CACHE.get(key)
        if cached is not None:
            _LAYOUT_CACHE.move_to_end(key)
            self._display_text, self.was_clipped = cached
            return

        display, clipped = self._compute_layout_text(raw)
        _LAYOUT_CACHE[key] = (display, clipped)
        if len(_LAYOUT_CACHE) > _MAX_CACHED_LAYOUTS:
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

    def _get_cached_texture(self) -> tuple[Any, int, int]:
        if not self._display_text or arcade is None or Image is None:
            return None, 0, 0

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
        if self._cached_sig == sig and self._cached_entry is not None:
            return self._cached_entry

        cached = _TEXTURE_CACHE.get(sig)
        if cached is not None:
            _TEXTURE_CACHE.move_to_end(sig)
            self._cached_sig = sig
            self._cached_entry = cached
            return cached

        img, lw, lh = _render_rgba_text_image(
            text=self._display_text,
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
        _cache_put_texture(sig, entry)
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

        rect = arcade.XYWH(left + lw / 2.0, bottom + lh / 2.0, lw, lh)
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        arcade.draw_texture_rect(tex, rect, **kwargs)