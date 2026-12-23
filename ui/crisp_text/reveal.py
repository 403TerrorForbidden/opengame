"""
Печатающая машинка поверх PIL-рендера: префиксы на фиксированном холсте.

Полный блок рендерится один раз (prepare) и запоминается его геометрия. Во время
печати каждый кадр — это такая же PIL-отрисовка, как и раньше, но на холсте
ФИКСИРОВАННОГО размера (ширина и позиции строк взяты из финального кадра), поэтому
сетка Ланцош-даунсэмплинга не «плавает» и уже напечатанные буквы стоят как влитые —
дрожание исключено по построению.

Чтобы не платить за весь блок, рендерится только полоса текущей строки (её холст
фиксирован), завершённые строки берутся из кэша готовых полос, и всё собирается
НА МЕСТЕ в постоянный RGBA-холст. Текстура кадра тоже постоянная: объект
arcade.Texture создаётся один раз на страницу, а пиксели каждого кадра заливаются
в уже выделенный слот дефолтного атласа (atlas.write_image). Новых текстурных
объектов на символ не появляется — именно их массовое добавление в атлас
вызывало периодические rebuild()/resize() атласа (фризы ~0.5 с). Допечатка —
тот же путь, что у CrispTextPil: последний кадр печатной машинки попиксельно
совпадает с финальным.

Если блок ещё не подготовлен (prepare не вызывался), шаг печати падает обратно
на штатный путь CrispTextPil с эфемерным кэшем префиксов.
"""

from __future__ import annotations

import io
import math
import re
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


_WORD_TOKEN_RE = re.compile(r"\S+\s*")


def word_prefix_end(text: str, current: int, desired: int) -> int:
    """Возвращает границу префикса, не обрывающего слово."""
    total = len(text)
    current = max(0, min(int(current), total))
    desired = max(current, min(int(desired), total))
    if desired >= total:
        return total
    end = current
    for match in _WORD_TOKEN_RE.finditer(text):
        if match.end() <= current:
            continue
        if match.start() >= desired:
            break
        end = match.end()
        if end >= desired:
            break
    return end if end > current else desired


def word_prefix_floor(text: str, desired: int) -> int:
    """Возвращает последнюю границу целого слова, не превышающую desired."""
    total = len(text)
    desired = max(0, min(int(desired), total))
    if desired >= total:
        return total
    end = 0
    for match in _WORD_TOKEN_RE.finditer(text):
        if match.end() > desired:
            break
        end = match.end()
    return end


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
        self._alpha_canvas: Any = None
        self._rgba_canvas: Any = None
        self._frame_n = -1
        self._frame_uploaded = False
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
        self._reset_frame_state()

    def _reset_frame_state(self) -> None:
        self._alpha_canvas = None
        self._rgba_canvas = None
        self._frame_n = -1
        self._frame_uploaded = False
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
        n = word_prefix_floor(self._full_display, int(self._progress))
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
        self._reset_frame_state()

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
        """Референсный кадр печати, обрезанный снизу до конца текущей строки.

        В отрисовке больше не участвует (см. _frame_rgba), но остаётся как
        эталон для тестов: пиксели — ровно верхняя часть полного холста
        (та же сетка), верхний край совпадает с финальным кадром.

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
        """Текстура кадра печати (кэш на текущий n).

        Возвращает (текстура, высота полного холста в target-px) или None.
        """
        geo = self._geo
        if geo is None or arcade is None or Image is None:
            return None
        line_idx, _chars = self._locate_reveal(n)
        if line_idx >= len(geo.rows):
            return None
        rgba = self._frame_rgba(n)
        if rgba is None:
            return None
        tex = self._frame_texture(rgba)
        if tex is None:
            return None
        return tex, geo.target_h

    def _frame_rgba(self, n: int) -> Any:
        """RGBA-холст кадра печати, собираемый НА МЕСТЕ в постоянных буферах.

        Ни одного нового изображения на символ не создаётся: шапка завершённых
        строк кладётся сверху, область ниже активной строки очищается, префикс
        активной строки кладётся на своё место. Прошлый кадр перезаписывается
        полностью: префикс строки монотонно растёт, а при смене строки всё
        ниже y0 очищается — пиксели всегда равны верхней части референсной
        _compose_prefix_image, в том числе при откате n назад.
        """
        geo = self._geo
        if geo is None or Image is None:
            return None
        if self._frame_n == n and self._rgba_canvas is not None:
            return self._rgba_canvas
        line_idx, chars = self._locate_reveal(n)
        if line_idx >= len(geo.rows):
            return None
        ac = self._alpha_canvas
        if ac is None or ac.size != (geo.target_w, geo.target_h):
            ac = Image.new("L", (geo.target_w, geo.target_h), 0)
            self._alpha_canvas = ac
            self._rgba_canvas = None
        head = self._head_image(line_idx)
        if head is not None:
            ac.paste(head, (0, 0))
            below = head.height
        else:
            below = geo.rows[line_idx][0]
        if below < ac.height:
            ac.paste(0, (0, below, geo.target_w, ac.height))
        if chars > 0:
            strip = self._line_prefix_crop(line_idx, chars)
            if strip is not None:
                ac.paste(strip, (0, geo.rows[line_idx][0]))
        rgba = self._rgba_canvas
        rgb = (int(self.color[0]), int(self.color[1]), int(self.color[2]))
        if rgba is None or rgba.size != ac.size:
            rgba = Image.new("RGBA", ac.size, (rgb[0], rgb[1], rgb[2], 0))
            self._rgba_canvas = rgba
        rgba.putalpha(ac)
        self._frame_n = n
        self._frame_uploaded = False
        return rgba

    def _frame_texture(self, rgba: Any) -> Any:
        """Постоянная текстура кадра: пиксели обновляются в атласе на месте.

        Объект arcade.Texture создаётся один раз на страницу текста. Далее
        atlas.add() каждый кадр проходит по быстрому пути (текстура уже
        зарегистрирована), а пиксели заливаются atlas.write_image() в уже
        выделенный слот — атлас не растёт, rebuild()/resize() не запускаются.
        Если окна/атласа нет (тесты, headless), обновление тихо пропускается:
        пиксели зальёт сам draw_texture_rect при первом реальном draw.
        """
        tex = self._frame_tex
        if tex is None:
            tex = self._make_texture(rgba)
            if tex is None:
                return None
            self._frame_tex = tex
            return tex
        if self._frame_uploaded:
            return tex
        try:
            atlas = arcade.get_window().ctx.default_atlas
            _slot, region = atlas.add(tex)
            atlas.write_image(rgba, region.x, region.y)
            try:
                tex.image = rgba
            except Exception:
                pass
            self._frame_uploaded = True
        except Exception:
            pass
        return tex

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

    def _safe_draw_texture(self, tex: Any, rect: Any, kwargs: dict[str, Any]) -> bool | None:
        try:
            arcade.draw_texture_rect(tex, rect, **kwargs)
        except Exception:
            return None
        return True

    def _draw_prefix_frame(self) -> bool | None:
        """Рисует печать ОДНИМ прямоугольником в геометрии финального кадра.

        Кадр собирается на месте в постоянных буферах (_frame_rgba) и заливается
        в постоянную текстуру (_frame_texture): на каждый символ не создаётся ни
        изображений, ни объектов arcade.Texture — их массовое добавление в
        дефолтный атлас вызывало периодические rebuild()/resize() атласа
        (фризы ~0.5 с). Прямоугольник отрисовки в точности равен прямоугольнику
        финального кадра, поэтому вертикальное хождение и расхождение с финалом
        исключены по построению.
        """
        geo = self._geo
        if arcade is None or geo is None or Image is None:
            return False
        alpha = int(self.color[3]) if len(self.color) >= 4 else 255
        if alpha <= 0:
            return True
        rgba = self._frame_rgba(self._reveal_n)
        if rgba is None:
            return False
        tex = self._frame_texture(rgba)
        if tex is None:
            return False
        params = _get_draw_rect_params()
        kwargs: dict[str, Any] = {}
        if "alpha" in params:
            kwargs["alpha"] = alpha
        if "pixelated" in params and _get_pixel_ratio() <= 1.05:
            kwargs["pixelated"] = True
        left, bottom = self._anchor_left_bottom(geo.logical_w, geo.logical_h)
        rect = arcade.XYWH(
            left + geo.logical_w / 2.0,
            bottom + geo.logical_h / 2.0,
            geo.logical_w,
            geo.logical_h,
        )
        draw_result = self._safe_draw_texture(tex, rect, kwargs)
        if draw_result is None:
            return None
        if not draw_result:
            return False
        line_idx, _chars = self._locate_reveal(self._reveal_n)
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
        if self._geo is not None and self._geo_sig == self._full_texture_sig():
            prefix_draw = self._draw_prefix_frame()
            if prefix_draw is True or prefix_draw is None:
                return
        self._display_text = self._full_display[: self._reveal_n]
        if self._reveal_n >= total:
            self._display_text = self._full_display
        super().draw()
