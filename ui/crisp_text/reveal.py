"""
Печатающая машинка поверх PIL-рендера: префиксы на фиксированном холсте.

Полный блок рендерится один раз (prepare) и запоминается его геометрия. Во время
печати каждый кадр — это такая же PIL-отрисовка, как и раньше, но на холсте
ФИКСИРОВАННОГО размера (ширина и позиции строк взяты из финального кадра), поэтому
сетка Ланцош-даунсэмплинга не «плавает» и уже напечатанные буквы стоят как влитые —
дрожание исключено по построению.

Чтобы не платить за весь блок, рендерится только полоса текущей строки (её холст
фиксирован), завершённые строки берутся из кэша готовых полос, и всё склеивается
в одну текстуру размером с финальный кадр. Допечатка — тот же путь, что у
CrispTextPil: последний кадр печатной машинки попиксельно совпадает с финальным.

Если блок ещё не подготовлен (prepare не вызывался), шаг печати падает обратно
на штатный путь CrispTextPil с эфемерным кэшем префиксов.
"""

from __future__ import annotations

import io
import math
from typing import Any

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

try:
    from PIL import Image, ImageDraw
except ImportError:  # pragma: no cover
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

from .caches import _TEXTURE_CACHE, _get_draw_rect_params, _get_pixel_ratio
from .render import SS, compute_reveal_geometry
from .text_pil import CrispTextPil


class RevealText(CrispTextPil):
    """CrispTextPil с посимвольным появлением текста (эффект печатной машинки)."""

    _STRIP_CACHE_MAX = 640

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
        chars_per_sec: float = 55.0,
    ):
        self._full_raw = ""
        self._full_display = ""
        self._reveal_n = 0
        self._progress = 0.0
        self._chars_per_sec = max(1.0, float(chars_per_sec))
        self._geo = None
        self._geo_sig: tuple | None = None
        self._full_entry: tuple[Any, int, int] | None = None
        self._strip_cache: dict[tuple[int, int], Any] = {}
        self._head_cache: dict[int, Any] = {}
        self._head_tex_cache: dict[int, Any] = {}
        self._strip_tex: Any = None
        self._frame_n = -1
        self._frame_h = -1
        self._frame_tex: Any = None
        super().__init__(
            text,
            x,
            y,
            color,
            font_size,
            width,
            align,
            font_name,
            bold,
            italic,
            anchor_x,
            anchor_y,
            multiline,
            shadow,
            max_lines,
            max_height,
            ephemeral=True,
        )

    @property
    def reveal_n(self) -> int:
        return self._reveal_n

    @reveal_n.setter
    def reveal_n(self, val: int) -> None:
        self.reveal(int(val))

    @property
    def reveal_total(self) -> int:
        return len(self._full_display)

    @property
    def is_typing(self) -> bool:
        return 0 < self._reveal_n < len(self._full_display)

    def set_full(self, new_raw: str) -> None:
        """Задаёт полный текст и запускает печать с нуля."""
        raw = "" if new_raw is None else str(new_raw)
        self._full_raw = raw
        self._raw_text = raw
        self.full_text = raw
        self._recompute_layout_text()
        self._full_display = self._display_text
        self._reset_full_render()
        self._restart_reveal()

    def _reset_full_render(self) -> None:
        self._geo = None
        self._geo_sig = None
        self._full_entry = None
        self._strip_cache.clear()
        self._head_cache.clear()
        self._head_tex_cache.clear()
        self._strip_tex = None
        self._frame_n = -1
        self._frame_h = -1
        self._frame_tex = None

    def _restart_reveal(self) -> None:
        self._progress = 0.0
        self._reveal_n = 0
        self._display_text = ""

    def reveal(self, n: int) -> None:
        """Показывает первые n символов полного текста."""
        total = len(self._full_display)
        n = max(0, min(int(n), total))
        if n == self._reveal_n:
            return
        self._reveal_n = n
        self._display_text = self._full_display[:n]

    def reveal_all(self) -> None:
        """Мгновенно допечатывает текст."""
        self._progress = float(len(self._full_display))
        self.reveal(len(self._full_display))

    def update(self, delta_time: float) -> None:
        """Продвигает печать на delta_time секунд (вызывать из on_update сцены)."""
        total = len(self._full_display)
        if self._reveal_n >= total:
            return
        self._progress = min(
            float(total), self._progress + self._chars_per_sec * max(0.0, float(delta_time))
        )
        n = int(self._progress)
        if n > self._reveal_n:
            self.reveal(n)

    def _full_texture_sig(self) -> tuple:
        """Сигнатура текстуры полного блока (независимо от текущего префикса)."""
        saved = self._display_text
        self._display_text = self._full_display
        try:
            return self._build_texture_sig()[0]
        finally:
            self._display_text = saved

    def prepare(self) -> None:
        """Готовит полный блок заранее: текстура — в общий кэш, геометрия — для печати.

        Прогретый кэш (страница отрендерена заранее) не рендерится повторно:
        перелистывание страницы стоит доли миллисекунды вместо полного рендера.
        """
        if not self._full_display or arcade is None or Image is None:
            return
        saved = self._display_text
        self._display_text = self._full_display
        try:
            sig, _ctx = self._build_texture_sig()
            if self._geo is not None and self._geo_sig == sig:
                return
            entry = _TEXTURE_CACHE.get(sig)
            if entry is not None:
                geo = self._compute_geometry()
            else:
                entry, _img, _rows = self._render_texture_entry()
                if entry[0] is None:
                    return
                geo = self._compute_geometry()
                _TEXTURE_CACHE.put(sig, entry)
        finally:
            self._display_text = saved
        if geo is None:
            return
        self._geo = geo
        self._geo_sig = sig
        self._full_entry = entry
        self._strip_cache.clear()
        self._frame_n = -1
        self._frame_h = -1
        self._frame_tex = None

    def _compute_geometry(self) -> Any:
        """Геометрия финального кадра из той же раскладки, которой рисуется блок."""
        try:
            _sig, (font_path, px_size, scale, wrap_w) = self._build_texture_sig()
            return compute_reveal_geometry(
                text=self._full_display,
                font_path=font_path,
                font_size=self.font_size,
                px_size=px_size,
                scale=scale,
                wrap_width=wrap_w if wrap_w > 0 else None,
                align=self.align,
                multiline=self.multiline,
                font_name=self.font_name,
                bold=self.bold,
                italic=self.italic,
            )
        except Exception:
            return None

    def warm(self) -> bool:
        """Прогрев для warm_objects: готовит полный блок один раз. True — был холодным."""
        if not self._full_display or arcade is None or Image is None:
            return False
        if self._geo is not None and self._geo_sig == self._full_texture_sig():
            return False
        self.prepare()
        return True

    def _locate_reveal(self, n: int) -> tuple[int, int]:
        lines = self._geo.lines if self._geo is not None else tuple(self._full_display.split("\n"))
        remaining = n
        for idx, ln in enumerate(lines):
            if remaining <= len(ln):
                return idx, remaining
            remaining -= len(ln) + 1
        return max(0, len(lines) - 1), max(0, len(lines[-1]) if lines else 0)

    def _line_strip(self, line_idx: int) -> Any:
        """Полная полоса строки в пикселях цели, рендерится один раз и кэшируется.

        Границы полосы выровнены по ЧЁТНЫМ hi-строкам: масштаб полосы ровно 0.5
        и совпадает с сеткой полного кадра, поэтому полоса попиксельно ложится
        в финальный рендер (без вертикального растяжения и фазового сдвига).
        """
        cached = self._strip_cache.get(line_idx)
        if cached is not None:
            return cached
        geo = self._geo
        if geo is None or Image is None or ImageDraw is None:
            return None
        y0, y1 = geo.rows[line_idx]
        top_hi = geo.pad_y + line_idx * geo.step_y
        top_even = max(0, top_hi - (top_hi & 1))
        raw_bottom = min(geo.hi_h, top_hi + geo.line_h)
        bottom_even = min(geo.hi_h, raw_bottom + (raw_bottom & 1))
        band_hi = max(2, bottom_even - top_even)
        band_dest_h = max(1, (y1 - y0))
        mask = Image.new("L", (geo.hi_w, band_hi), 0)
        sub = geo.lines[line_idx]
        baseline_local = geo.ascent + (top_hi - top_even)
        if sub:
            draw = ImageDraw.Draw(mask)
            try:
                draw.text((geo.tx_hi[line_idx], baseline_local), sub, fill=255, font=geo.font, anchor="ls")
            except Exception:
                draw.text((geo.tx_hi[line_idx], 0), sub, fill=255, font=geo.font)
        try:
            strip = mask.resize((geo.target_w, band_dest_h), Image.Resampling.LANCZOS)
        except Exception:
            return None
        if len(self._strip_cache) >= self._STRIP_CACHE_MAX:
            self._strip_cache.clear()
        self._strip_cache[line_idx] = strip
        return strip

    def _line_prefix_crop(self, line_idx: int, chars: int) -> Any:
        """Префикс строки — crop готовой полосы по границе префикса.

        Строка никогда не растеризуется заново: напечатанные буквы — это
        буквально те же пиксели, что и в финальном кадре, поэтому дрожание
        исключена и внутри активной строки. Полная строка берётся без crop,
        чтобы завершённая печать совпадала с финалом включительно в свесах глифов.
        """
        strip = self._line_strip(line_idx)
        if strip is None:
            return None
        geo = self._geo
        line = geo.lines[line_idx]
        if chars >= len(line):
            return strip
        try:
            advance_hi = geo.font.getlength(line[:chars])
        except Exception:
            advance_hi = float(chars * geo.scaled_px)
        crop_w = min(strip.width, max(0, int(math.ceil((geo.tx_hi[line_idx] + advance_hi) / SS))))
        if crop_w <= 0:
            return None
        return strip.crop((0, 0, crop_w, strip.height))

    def _head_image(self, line_idx: int) -> Any:
        """Alpha-маска завершённых строк, ровно до начала активной строки.

        Строится один раз на смену строки и кэшируется: на каждый символ печать
        переиспользует готовую шапку вместо переклейки всех завершённых полос.
        """
        geo = self._geo
        if geo is None or Image is None or line_idx <= 0:
            return None
        cached = self._head_cache.get(line_idx)
        if cached is not None:
            return cached
        head_h = max(1, geo.rows[line_idx][0])
        img = Image.new("L", (geo.target_w, head_h), 0)
        for idx in range(line_idx):
            strip = self._line_strip(idx)
            if strip is not None:
                img.paste(strip, (0, geo.rows[idx][0]))
        if len(self._head_cache) >= 16:
            self._head_cache.clear()
        self._head_cache[line_idx] = img
        return img

    def _compose_prefix_image(self, n: int) -> Any:
        """Собирает кадр печати (RGBA цели) из полос завершённых строк и префикса текущей."""
        geo = self._geo
        if geo is None or Image is None:
            return None
        line_idx, chars = self._locate_reveal(n)
        if line_idx >= len(geo.rows):
            return None
        alpha = Image.new("L", (geo.target_w, geo.target_h), 0)
        head = self._head_image(line_idx)
        if head is not None:
            alpha.paste(head, (0, 0))
        if chars > 0:
            strip = self._line_prefix_crop(line_idx, chars)
            if strip is not None:
                alpha.paste(strip, (0, geo.rows[line_idx][0]))
        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        rgba = Image.new("RGBA", (geo.target_w, geo.target_h), (rgb[0], rgb[1], rgb[2], 0))
        rgba.putalpha(alpha)
        return rgba

    def _partial_prefix_image(self, n: int) -> tuple[Any, int] | None:
        """Кадр печати, обрезанный снизу до конца текущей строки.

        Ниже активной строки холст прозрачен и до конца страницы не меняется,
        поэтому в текстуру уходит только напечатанная часть: загрузка GPU
        на каждый символ падает в 4-5 раз. Пиксели — ровно верхняя часть
        полного холста (та же сетка), верхний край совпадает с финальным кадром.

        Возвращает (RGBA-изображение, высота обрезки в target-px) или None.
        """
        geo = self._geo
        if geo is None or Image is None:
            return None
        line_idx, chars = self._locate_reveal(n)
        if line_idx >= len(geo.rows):
            return None
        part_h = max(1, geo.rows[line_idx][1])
        canvas = Image.new("L", (geo.target_w, part_h), 0)
        head = self._head_image(line_idx)
        if head is not None:
            canvas.paste(head, (0, 0))
        if chars > 0:
            strip = self._line_prefix_crop(line_idx, chars)
            if strip is not None:
                canvas.paste(strip, (0, geo.rows[line_idx][0]))
        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        rgba = Image.new("RGBA", (geo.target_w, part_h), (rgb[0], rgb[1], rgb[2], 0))
        rgba.putalpha(canvas)
        return rgba, part_h

    def _prefix_texture(self, n: int) -> tuple[Any, int] | None:
        """Текстура частичного кадра печати (кэш на текущий n).

        Возвращает (текстура, высота обрезки в target-px) или None.
        """
        geo = self._geo
        if geo is None or arcade is None or Image is None:
            return None
        line_idx, _chars = self._locate_reveal(n)
        if line_idx >= len(geo.rows):
            return None
        part_h = max(1, geo.rows[line_idx][1])
        if self._frame_n == n and self._frame_h == part_h and self._frame_tex is not None:
            return self._frame_tex, part_h
        pt = self._partial_prefix_image(n)
        if pt is None:
            return None
        rgba, part_h = pt
        try:
            tex = arcade.Texture(rgba)
        except Exception:
            try:
                buf = io.BytesIO()
                rgba.save(buf, format="PNG")
                buf.seek(0)
                tex = arcade.load_texture(buf)
            except Exception:
                return None
        self._frame_n = n
        self._frame_h = part_h
        self._frame_tex = tex
        return tex, part_h

    def _make_texture(self, img: Any) -> Any:
        try:
            return arcade.Texture(img)
        except Exception:
            try:
                buf = io.BytesIO()
                img.save(buf, format="PNG")
                buf.seek(0)
                return arcade.load_texture(buf)
            except Exception:
                return None

    def _head_texture(self, line_idx: int) -> Any:
        """Текстура шапки завершённых строк (один upload на смену строки)."""
        cached = self._head_tex_cache.get(line_idx)
        if cached is not None:
            return cached
        head = self._head_image(line_idx)
        if head is None:
            return None
        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        rgba = Image.new("RGBA", head.size, (rgb[0], rgb[1], rgb[2], 0))
        rgba.putalpha(head)
        tex = self._make_texture(rgba)
        if tex is None:
            return None
        if len(self._head_tex_cache) >= 8:
            self._head_tex_cache.clear()
        self._head_tex_cache[line_idx] = tex
        return tex

    def _safe_draw_texture(self, tex: Any, rect: Any, kwargs: dict[str, Any]) -> bool:
        try:
            arcade.draw_texture_rect(tex, rect, **kwargs)
        except Exception:
            return False
        return True

    def _draw_prefix_frame(self) -> bool:
        """Рисует печать двумя слоями в float-геометрии без округлений.

        Слой 1 — «шапка» завершённых строк (текстура меняется только на смене
        строки), слой 2 — узкий префикс активной строки (обновляется каждый
        символ). Высоты и позиции считаются в долях логического холста БЕЗ
        round: масштаб текселей обоих слоёв в точности равен масштабу полного
        холста, поэтому блок не «ходит» вверх-вниз на смене строки, а за кадр
        загружается лишь полоска шириной в напечатанный префикс.
        """
        geo = self._geo
        if arcade is None or geo is None or Image is None:
            return False
        line_idx, chars = self._locate_reveal(self._reveal_n)
        if line_idx >= len(geo.rows):
            return False
        alpha = int(self.color[3]) if len(self.color) >= 4 else 255
        if alpha <= 0:
            return True
        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        scale_y = geo.logical_h / geo.target_h
        scale_x = geo.logical_w / geo.target_w
        left, bottom = self._anchor_left_bottom(geo.logical_w, geo.logical_h)
        canvas_top = bottom + geo.logical_h
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        y0, y1 = geo.rows[line_idx]
        if y0 > 0:
            tex = self._head_texture(line_idx)
            if tex is not None:
                head_lh = y0 * scale_y
                rect = arcade.XYWH(
                    left + geo.logical_w / 2.0, canvas_top - head_lh / 2.0, geo.logical_w, head_lh
                )
                if not self._safe_draw_texture(tex, rect, kwargs):
                    return False
        if chars > 0:
            strip = self._line_prefix_crop(line_idx, chars)
            if strip is not None:
                rgba = Image.new("RGBA", strip.size, (rgb[0], rgb[1], rgb[2], 0))
                rgba.putalpha(strip)
                self._strip_tex = self._make_texture(rgba)
                if self._strip_tex is None:
                    return False
                strip_lh = (y1 - y0) * scale_y
                strip_lw = strip.width * scale_x
                top = canvas_top - y0 * scale_y
                rect = arcade.XYWH(left + strip_lw / 2.0, top - strip_lh / 2.0, strip_lw, strip_lh)
                if not self._safe_draw_texture(self._strip_tex, rect, kwargs):
                    return False
        nxt = line_idx + 1
        if nxt < len(geo.rows):
            self._line_strip(nxt)
        return True

    @property
    def text(self) -> str:
        return self._display_text

    @text.setter
    def text(self, val: str) -> None:
        new_raw = "" if val is None else str(val)
        if not new_raw:
            self.set_full("")
            return
        if new_raw == self._full_raw:
            self.reveal_all()
            return
        self.set_full(new_raw)

    @CrispTextPil.width.setter
    def width(self, val: int) -> None:
        new_w = int(val) if val else 0
        if new_w == self._width:
            return
        self._width = new_w
        if self._full_raw:
            self._raw_text = self._full_raw
            self._recompute_layout_text()
            self._full_display = self._display_text
            self._reset_full_render()
            total = len(self._full_display)
            self._progress = min(self._progress, float(total))
            self._reveal_n = min(self._reveal_n, total)
            self._display_text = self._full_display[: self._reveal_n]
        else:
            self._recompute_layout_text()

    def draw(self) -> None:
        total = len(self._full_display)
        if total <= 0 or self._reveal_n <= 0:
            return
        self.ephemeral = self._reveal_n < total
        if self._reveal_n >= total:
            self._display_text = self._full_display
            super().draw()
            return
        if self._geo is not None and self._geo_sig == self._full_texture_sig():
            if self._draw_prefix_frame():
                return
        self._display_text = self._full_display[: self._reveal_n]
        super().draw()
