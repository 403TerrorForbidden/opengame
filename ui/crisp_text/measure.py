"""Измерение, обрезка и перенос текста по пиксельной ширине (FreeType)."""

from __future__ import annotations

from .caches import _MEASURE_CACHE, _MEASURE_CACHE_MAX, _MEASURE_EVICT_BATCH
from .fonts import _load_pil_font, _pt_to_px, resolve_font_path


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
        _MEASURE_CACHE.move_to_end(key)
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
        for stale_key in list(_MEASURE_CACHE.keys())[:_MEASURE_EVICT_BATCH]:
            _MEASURE_CACHE.pop(stale_key, None)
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
    if "\n" in text:
        lines: list[str] = []
        for paragraph in text.split("\n"):
            lines.extend(
                wrap_text_by_pixel_width(
                    paragraph,
                    max_width=max_width,
                    font_name=font_name,
                    font_size=font_size,
                    bold=bold,
                    italic=italic,
                )
            )
        return lines

    def _measure(sample: str) -> float:
        return measure_text_width(
            sample, font_name=font_name, font_size=font_size, bold=bold, italic=italic
        )

    def _split_word(word: str) -> list[str]:
        parts: list[str] = []
        part = ""
        for ch in word:
            if part and _measure(part + ch) > max_width:
                parts.append(part)
                part = ch
            else:
                part += ch
        if part:
            parts.append(part)
        return parts or [""]

    def _rebalance_orphan(lines: list[str]) -> list[str]:
        if len(lines) < 2 or len(lines[-1].split()) != 1:
            return lines
        previous = lines[-2].split()
        if len(previous) < 3:
            return lines
        left = " ".join(previous[:-1])
        right = f"{previous[-1]} {lines[-1]}"
        if _measure(left) > max_width or _measure(right) > max_width:
            return lines
        return [*lines[:-2], left, right]

    out_lines: list[str] = []
    for raw_para in text.split("\n"):
        if raw_para == "":
            out_lines.append("")
            continue
        words = raw_para.split(" ")
        cur = ""
        for word in words:
            if _measure(word) > max_width:
                if cur:
                    out_lines.append(cur)
                    cur = ""
                parts = _split_word(word)
                out_lines.extend(parts[:-1])
                cur = parts[-1]
                continue
            if not cur:
                cur = word
                continue
            cand = f"{cur} {word}"
            if _measure(cand) <= max_width:
                cur = cand
            else:
                out_lines.append(cur)
                cur = word
        out_lines.append(cur)
    return _rebalance_orphan(out_lines) or [""]
