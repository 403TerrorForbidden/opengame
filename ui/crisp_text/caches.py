"""Кэши текстового движка: измерения, раскладки, текстуры и pixel ratio."""

from __future__ import annotations

import inspect
import time
from collections import OrderedDict
from typing import Any

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

# LRU-кэш измерений ширины текста (text, font_path, px_size) -> ширина.
# При переполнении вытесняется старейшая пачка, а не весь кэш целиком.
_MEASURE_CACHE: OrderedDict[tuple[str, str, int], float] = OrderedDict()
_MEASURE_CACHE_MAX = 8192
_MEASURE_EVICT_BATCH = 2048

# Кэш готовой раскладки (обрезка/перенос) -> (display_text, was_clipped)
_LAYOUT_CACHE: OrderedDict[tuple, tuple[str, bool]] = OrderedDict()
_MAX_CACHED_LAYOUTS = 2048

# Отдельный малый пул раскладки для "эфемерных" текстов (префиксы печатной машинки),
# чтобы они не вытесняли раскладки постоянного UI.
_EPHEMERAL_LAYOUT_CACHE: OrderedDict[tuple, tuple[str, bool]] = OrderedDict()
_MAX_EPHEMERAL_LAYOUTS = 512


class _TextureLru:
    """LRU-хранилище текстур с лимитом по числу записей и по суммарной памяти."""

    def __init__(self, max_entries: int, budget_bytes: int):
        self._data: OrderedDict[tuple, tuple[Any, int, int]] = OrderedDict()
        self._bytes = 0
        self._max_entries = max_entries
        self._budget = budget_bytes

    def __len__(self) -> int:
        return len(self._data)

    @property
    def bytes_used(self) -> int:
        return self._bytes

    def get(self, sig: tuple) -> tuple[Any, int, int] | None:
        entry = self._data.get(sig)
        if entry is not None:
            self._data.move_to_end(sig)
        return entry

    def put(self, sig: tuple, entry: tuple[Any, int, int]) -> None:
        old = self._data.pop(sig, None)
        if old is not None:
            self._bytes -= _texture_mem(old[0])
        self._data[sig] = entry
        self._bytes += _texture_mem(entry[0])
        while self._data and (
            len(self._data) > self._max_entries or self._bytes > self._budget
        ):
            _old_sig, _old_entry = self._data.popitem(last=False)
            self._bytes -= _texture_mem(_old_entry[0])
        self._bytes = max(self._bytes, 0)

    def clear(self) -> None:
        self._data.clear()
        self._bytes = 0


def _texture_mem(tex: Any) -> int:
    """Приблизительный размер RGBA-текстуры в байтах."""
    try:
        return int(getattr(tex, "width", 0)) * int(getattr(tex, "height", 0)) * 4
    except Exception:
        return 0


# Основной кэш текстур: постоянные надписи UI. Печатная машинка сюда не попадает.
_TEXTURE_CACHE = _TextureLru(max_entries=4096, budget_bytes=192 * 1024 * 1024)
# Малый отдельный пул для эфемерных кадров печати: до ~350 префиксов живут
# изолированно и не вытесняют статические текстуры основного UI.
_EPHEMERAL_TEXTURE_CACHE = _TextureLru(max_entries=384, budget_bytes=12 * 1024 * 1024)

_DRAW_RECT_PARAMS: set[str] | None = None

# Кэш pixel ratio (обновляется раз в секунду, а не на каждый текст каждый кадр)
_PIXEL_RATIO_CACHE = 1.0
_PIXEL_RATIO_TS = 0.0
_PIXEL_RATIO_TTL = 1.0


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