"""Headless-проверка печатной машинки RevealText (Вариант B: полосы на фиксированном холсте).

GL-контекст здесь недоступен, поэтому проверяется чистая PIL-механика compose-кадров —
ровно та, что потом превращается в текстуру кадра печати:

- геометрия (compute_reveal_geometry) совпадает с тем, что реально рендерит render;
- кадр с полным n попиксельно равен финальному рендеру (нет растяжения/фазового сдвига);
- уже напечатанные пиксели не меняются от кадра к кадру (нет дрожания);
- завершённые строки присутствуют, нижние — прозрачны;
- граница печати идёт ровно по последнему напечатанному символу;
- draw() не падает без GL и уходит в fallback на штатный путь CrispTextPil.
"""

from __future__ import annotations

import sys
import types
import unittest
import unittest.mock

import numpy as np
from PIL import Image, ImageChops, ImageDraw

from ui.crisp_text.fonts import _pt_to_px, resolve_font_path
from ui.crisp_text.render import _render_rgba_text_image, compute_reveal_geometry
from ui.crisp_text.reveal import RevealText, word_prefix_end

FONT = ("PT Serif", "Oranienbaum", "DejaVu Serif")
COLOR = (234, 224, 184, 255)
TEXT = (
    "«Заря-12», ответьте. Ночь прошла спокойно,\n"
    "но датчик на восточной стене снова мигнул трижды.\n"
    "Проверьте щиток и доложите о состоянии."
)
WRAPPED_TEXT = TEXT.replace("\n", " ") * 2


def _render_full(text: str, scale: float, align: str = "left", width: int = 560, font_size: int = 14):
    font_path = resolve_font_path(FONT)
    img, lw, lh, rows = _render_rgba_text_image(
        text,
        font_path,
        font_size,
        _pt_to_px(font_size),
        COLOR[:3],
        width if width > 0 else None,
        align,
        True,
        scale,
        FONT,
        False,
        False,
    )
    geo = compute_reveal_geometry(
        text,
        font_path,
        font_size,
        _pt_to_px(font_size),
        scale,
        width if width > 0 else None,
        align,
        True,
        FONT,
        False,
        False,
    )
    return img, lw, lh, rows, geo


def _make_reveal(
    text: str,
    scale: float = 1.0,
    align: str = "left",
    width: int = 560,
    font_size: int = 14,
    x: float = 100.0,
    y: float = 400.0,
) -> RevealText:
    t = RevealText(
        "",
        x,
        y,
        COLOR,
        font_size,
        width=width,
        align=align,
        multiline=True,
        anchor_y="top",
        font_name=FONT,
    )
    t.set_full(text)
    _img, _lw, _lh, _rows, geo = _render_full(t._full_display, scale, align, width, font_size)
    t._geo = geo
    t._geo_sig = t._full_texture_sig()
    return t


def _frame_alpha(t: RevealText, n: int) -> Image.Image:
    return t._compose_prefix_image(n).split()[3]


class RevealGeometryTest(unittest.TestCase):
    def test_geometry_matches_render(self):
        for scale in (1.0, 1.25, 1.5, 2.0):
            for align in ("left", "center"):
                img, lw, lh, rows, geo = _render_full(TEXT, scale, align)
                self.assertEqual(list(geo.rows), rows, f"scale={scale} align={align}")
                self.assertEqual(geo.logical_w, lw)
                self.assertEqual(geo.logical_h, lh)
                self.assertEqual(geo.target_w, img.width)
                self.assertEqual(geo.target_h, img.height)
                self.assertEqual(len(geo.lines), len(rows))
                self.assertEqual(len(geo.tx_hi), len(rows))
                self.assertEqual(geo.hi_w % 2, 0, "hi-холст должен быть чётным по ширине")
                self.assertEqual(geo.hi_h % 2, 0, "hi-холст должен быть чётным по высоте")
                for y0, y1 in geo.rows:
                    self.assertGreaterEqual(y0, 0)
                    self.assertLessEqual(y1, img.height)
                    self.assertGreater(y1, y0)


class RevealFrameTest(unittest.TestCase):
    def test_full_frame_matches_final_render_pixels(self):
        for scale in (1.0, 1.25):
            for text, width in ((TEXT, 560), (WRAPPED_TEXT, 420)):
                t = _make_reveal(text, scale=scale, width=width)
                geo = t._geo
                total = t.reveal_total
                final = _render_full(
                    t._full_display, scale, t.align, width, t.font_size
                )[0].split()[3]
                frame = _frame_alpha(t, total)
                self.assertEqual(frame.size, final.size, f"scale={scale}")
                diff = ImageChops.difference(final, frame)
                self.assertLessEqual(
                    diff.getextrema()[1],
                    8,
                    f"кадр печати (n=total) обязан совпадать с финалом, scale={scale}",
                )
                self.assertEqual(geo.hi_w % 2, 0)

    def test_lines_below_current_are_transparent(self):
        t = _make_reveal(TEXT)
        geo = t._geo
        total = t.reveal_total
        for n in (1, total // 3, total // 2, total - 1):
            alpha = _frame_alpha(t, n)
            line_idx, _chars = t._locate_reveal(n)
            if line_idx >= len(geo.rows) - 1:
                continue
            y0 = geo.rows[line_idx][1]
            below = alpha.crop((0, y0, geo.target_w, geo.target_h))
            self.assertEqual(below.getextrema()[1], 0, f"n={n}: ниже текущей строки просвет")

    def test_completed_lines_present(self):
        t = _make_reveal(TEXT)
        geo = t._geo
        total = t.reveal_total
        line_idx, _chars = t._locate_reveal(total - 2)
        alpha = _frame_alpha(t, total - 2)
        for idx in range(line_idx):
            y0, y1 = geo.rows[idx]
            seg = np.asarray(alpha.crop((0, y0, geo.target_w, y1)))
            self.assertGreaterEqual(int(seg.max()), 128, f"строка {idx} пропала")

    def test_no_jitter_between_frames(self):
        """Уже напечатанные пиксели не меняются от кадра к кадру (анти-дрожание)."""
        for text, width in ((TEXT, 560), (WRAPPED_TEXT, 420)):
            t = _make_reveal(text, width=width)
            geo = t._geo
            total = t.reveal_total
            prev = np.asarray(_frame_alpha(t, 0), dtype=int)
            for n in range(1, total + 1):
                cur = np.asarray(_frame_alpha(t, n), dtype=int)
                line_idx, _chars = t._locate_reveal(n)
                # Завершённые строки — попиксельно идентичны
                if line_idx > 0:
                    y0, y1 = geo.rows[line_idx - 1]
                    top = cur[:y0] - prev[:y0]
                    self.assertEqual(int(np.abs(top).max()), 0, f"n={n}: завершённые строки дрожат")
                # В полосе текущей строки alpha может только добавляться
                y0c, y1c = geo.rows[line_idx]
                band_prev = prev[y0c:y1c]
                band_cur = cur[y0c:y1c]
                lost = band_prev - band_cur
                self.assertLessEqual(int(lost.max()), 2, f"n={n}: напечатанные пиксели теряются")
                prev = cur

    def test_typed_edge_follows_prefix_width(self):
        t = _make_reveal(TEXT)
        geo = t._geo
        font = geo.font
        for line_idx, line in enumerate(geo.lines):
            offset = sum(len(l) + 1 for l in geo.lines[:line_idx])
            for k in (1, max(2, len(line) // 2), len(line)):
                alpha = _frame_alpha(t, offset + k)
                y0, y1 = geo.rows[line_idx]
                seg = np.asarray(alpha.crop((0, y0, geo.target_w, y1)))
                cols = np.where(seg.max(axis=0) > 0)[0]
                self.assertTrue(len(cols) > 0, f"line={line_idx} k={k}: полоса пуста")
                hi_mask = Image.new("L", (geo.hi_w, geo.hi_h), 0)
                ImageDraw.Draw(hi_mask).text(
                    (geo.tx_hi[line_idx], geo.ascent),
                    line[:k],
                    fill=255,
                    font=font,
                    anchor="ls",
                )
                hbb = hi_mask.getbbox()
                expect = round(hbb[2] / 2) if hbb else 0
                # Допуск 8 px: ink-край глифа зависит от версии FreeType на машине
                # (±1-2 hi-px), а реальные баги («печатает кусками», целая строка)
                # дают расхождение в десятки и сотни px.
                self.assertLessEqual(abs(int(cols.max()) - expect), 8,
                                     f"line={line_idx} k={k}: граница не по последнему символу")

    def test_frame_deterministic(self):
        t = _make_reveal(TEXT)
        total = t.reveal_total
        a = t._compose_prefix_image(total)
        b = t._compose_prefix_image(total)
        self.assertIsNone(ImageChops.difference(a, b).getbbox())
        self.assertIsNot(t._line_strip(0), None)
        self.assertIs(t._line_strip(0), t._line_strip(0))
        crop_a = t._line_prefix_crop(0, 3)
        crop_b = t._line_prefix_crop(0, 3)
        self.assertIsNone(ImageChops.difference(crop_a, crop_b).getbbox())

    def test_frame_empty_without_geometry(self):
        t = _make_reveal(TEXT)
        t._geo = None
        self.assertIsNone(t._compose_prefix_image(5))
        self.assertIsNone(t._prefix_texture(5))

    def test_draw_falls_back_without_gl(self):
        t = _make_reveal(TEXT)
        t.reveal(10)
        try:
            t.draw()
        except Exception as exc:
            self.fail(f"draw() без GL упал: {exc}")
        t.reveal_all()
        try:
            t.draw()
        except Exception as exc:
            self.fail(f"draw() полного текста упал: {exc}")
        self.assertEqual(t._display_text, t._full_display)


class FakeTexture:
    def __init__(self, img):
        self.image = img


class FakeArcade:
    Texture = FakeTexture

    drawn_calls: list = []

    @staticmethod
    def load_texture(buf):
        return FakeTexture(None)

    @staticmethod
    def XYWH(x, y, w, h):
        return (x, y, w, h)

    @staticmethod
    def draw_texture_rect(tex, rect, **kwargs):
        FakeArcade.drawn_calls.append((tex, rect, kwargs))


class RevealPrepareCacheTest(unittest.TestCase):
    def test_prepare_adopts_warm_texture_cache(self):
        import time as _time

        page2 = "Второй лист протокола. Датчик мигнул.\nЕщё строка, ещё строка."
        warmer = RevealText("", 0, 0, font_size=14, font_name=FONT, multiline=True, width=560)
        warmer.set_full(page2)

        # Тестовые наборы могут выгружать ui.* из sys.modules, из-за чего класс
        # остаётся от "старого" экземпляра модуля. Патчим arcade в globals самого
        # класса — так стаб видят методы независимо от дублей модулей.
        g_reveal = RevealText.prepare.__globals__
        g_text_pil = RevealText.__mro__[1]._render_texture_entry.__globals__
        cache = g_reveal["_TEXTURE_CACHE"]
        old_reveal_arcade = g_reveal["arcade"]
        old_tp_arcade = g_text_pil["arcade"]
        g_reveal["arcade"] = FakeArcade
        g_text_pil["arcade"] = FakeArcade
        try:
            warmer.prepare()
            sig2 = warmer._full_texture_sig()
            self.assertIsNotNone(cache.get(sig2), "прогрев должен положить текстуру в кэш")

            body = RevealText("", 0, 0, font_size=14, font_name=FONT, multiline=True, width=560)
            body.set_full("Первый лист. Всё спокойно.")
            body.prepare()
            body.set_full(page2)
            t0 = _time.perf_counter()
            body.prepare()
            warm_ms = (_time.perf_counter() - t0) * 1000.0
            self.assertIsNotNone(body._geo)
            self.assertEqual(body._geo_sig, sig2, "геометрия должна быть принята из кэша")
            self.assertLess(warm_ms, 15.0, f"тёплое перелистывание не должно рендерить ({warm_ms:.1f} ms)")
        finally:
            g_reveal["arcade"] = old_reveal_arcade
            g_text_pil["arcade"] = old_tp_arcade


class RevealPartialFrameTest(unittest.TestCase):
    def test_partial_is_top_crop_of_full_compose(self):
        for scale in (1.0, 1.25):
            t = _make_reveal(TEXT, scale=scale, width=560)
            geo = t._geo
            total = t.reveal_total
            for n in (1, total // 3, total // 2, total - 1, total):
                line_idx, _ = t._locate_reveal(n)
                part_h = geo.rows[line_idx][1]
                pt = t._partial_prefix_image(n)
                self.assertIsNotNone(pt)
                rgba, ph = pt
                self.assertEqual(ph, part_h, f"scale={scale} n={n}")
                full = t._compose_prefix_image(n)
                self.assertEqual(rgba.width, full.width)
                self.assertLessEqual(rgba.height, full.height)
                self.assertEqual(
                    rgba.tobytes(),
                    full.crop((0, 0, full.width, rgba.height)).tobytes(),
                    f"scale={scale} n={n}",
                )

    def test_partial_keeps_completed_lines(self):
        t = _make_reveal(TEXT, scale=1.0, width=560)
        geo = t._geo
        total = t.reveal_total
        line_idx, _ = t._locate_reveal(total - 1)
        rgba, part_h = t._partial_prefix_image(total - 1)
        self.assertGreaterEqual(part_h, geo.rows[line_idx - 1][1] if line_idx else 1)
        alpha = rgba.split()[3]
        y0, y1 = geo.rows[0]
        band = alpha.crop((0, y0, alpha.width, y1))
        self.assertGreater(band.getbbox() is not None, False)




class RevealHeadCacheTest(unittest.TestCase):
    def test_head_matches_compose_region(self):
        t = _make_reveal(TEXT, scale=1.0, width=560)
        total = t.reveal_total
        n = max(1, total - 2)
        line_idx, _ = t._locate_reveal(n)
        if line_idx <= 0:
            self.skipTest("single-line text")
        head = t._head_image(line_idx)
        self.assertIsNotNone(head)
        full = t._compose_prefix_image(n).split()[3]
        region = full.crop((0, 0, full.width, head.height))
        self.assertEqual(head.height, region.height)
        self.assertEqual(head.tobytes(), region.tobytes())

    def test_head_is_cached_per_line(self):
        t = _make_reveal(TEXT, scale=1.25, width=560)
        total = t.reveal_total
        line_idx, _ = t._locate_reveal(total - 1)
        if line_idx <= 0:
            self.skipTest("single-line text")
        first = t._head_image(line_idx)
        again = t._head_image(line_idx)
        self.assertIs(first, again)

    def test_partial_independent_of_head_cache_order(self):
        t = _make_reveal(TEXT, scale=1.0, width=560)
        total = t.reveal_total
        n = max(1, total // 2)
        cold = t._partial_prefix_image(n)
        self.assertIsNotNone(cold)
        line_idx, _ = t._locate_reveal(n)
        t._head_image(line_idx)
        warm = t._partial_prefix_image(n)
        self.assertEqual(cold[0].tobytes(), warm[0].tobytes())
        self.assertEqual(cold[1], warm[1])


class RevealFrameStateTest(unittest.TestCase):
    def test_frame_rgba_matches_full_compose(self):
        t = _make_reveal(TEXT, width=560)
        total = t.reveal_total
        for n in (1, total // 4, total // 2, total - 1, total):
            t.reveal(n)
            frame = t._frame_rgba(n)
            ref = t._compose_prefix_image(n)
            self.assertIsNotNone(frame)
            self.assertIsNone(ImageChops.difference(frame, ref).getbbox())

    def test_frame_rgba_no_new_images_while_typing(self):
        t = _make_reveal(TEXT, width=560)
        t.reveal(1)
        t._frame_rgba(1)
        counter = {"n": 0}
        real_new = Image.new

        def counting_new(*a, **kw):
            counter["n"] += 1
            return real_new(*a, **kw)

        ui_reveal = RevealText._frame_rgba.__globals__
        old_img = ui_reveal["Image"]
        ui_reveal["Image"] = types.SimpleNamespace(
            new=counting_new,
            Resampling=Image.Resampling,
            Image=Image.Image,
        )
        try:
            line_idx, _ = t._locate_reveal(1)
            t._head_image(line_idx)
            t._line_strip(line_idx)
            counter["n"] = 0
            for k in range(2, 30):
                t.reveal(k)
                t._frame_rgba(k)
            self.assertEqual(counter["n"], 0,
                             "внутри строки не должно создаваться новых изображений")
        finally:
            ui_reveal["Image"] = old_img

    def test_frame_texture_persistent_object(self):
        g = RevealText._frame_texture.__globals__
        old_arcade = g["arcade"]
        g["arcade"] = FakeArcade
        try:
            t = _make_reveal(TEXT, width=560)
            t.reveal(3)
            rgba = t._frame_rgba(3)
            tex1 = t._frame_texture(rgba)
            self.assertIsNotNone(tex1)
            t.reveal(6)
            rgba2 = t._frame_rgba(6)
            tex2 = t._frame_texture(rgba2)
            self.assertIs(tex1, tex2, "объект текстуры должен быть постоянным")
        finally:
            g["arcade"] = old_arcade


class RevealCompleteFrameTest(unittest.TestCase):
    def test_completion_draw_keeps_prefix_texture_no_switch(self):
        """\u041f\u043e\u0441\u043b\u0435\u0434\u043d\u0438\u0439 \u043a\u0430\u0434\u0440 \u043f\u0435\u0447\u0430\u0442\u0438 \u0438 \u0444\u0438\u043d\u0430\u043b \u0440\u0438\u0441\u0443\u044e\u0442\u0441\u044f \u043e\u0434\u043d\u043e\u0439 \u043f\u043e\u0441\u0442\u043e\u044f\u043d\u043d\u043e\u0439 \u0442\u0435\u043a\u0441\u0442\u0443\u0440\u043e\u0439 \u0432 \u043e\u0434\u0438\u043d\u0430\u043a\u043e\u0432\u043e\u043c \u043f\u0440\u044f\u043c\u043e\u0443\u0433\u043e\u043b\u044c\u043d\u0438\u043a\u0435."""
        g = RevealText.draw.__globals__
        old_arcade = g["arcade"]
        FakeArcade.drawn_calls = []
        g["arcade"] = FakeArcade
        try:
            t = _make_reveal(TEXT, width=560)
            total = len(t._full_display)
            t.reveal(total - 1)
            t.draw()
            self.assertEqual(len(FakeArcade.drawn_calls), 1)
            tex_before, rect_before, _kw = FakeArcade.drawn_calls[0]
            t.reveal(total)
            t.draw()
            self.assertEqual(len(FakeArcade.drawn_calls), 2)
            tex_after, rect_after, _kw2 = FakeArcade.drawn_calls[1]
            self.assertIs(tex_after, tex_before, "\u0444\u0438\u043d\u0430\u043b \u0434\u043e\u043b\u0436\u0435\u043d \u0440\u0438\u0441\u043e\u0432\u0430\u0442\u044c\u0441\u044f \u0442\u043e\u0439 \u0436\u0435 \u0442\u0435\u043a\u0441\u0442\u0443\u0440\u043e\u0439 \u0431\u0435\u0437 \u043f\u0435\u0440\u0435\u043a\u043b\u044e\u0447\u0435\u043d\u0438\u044f")
            self.assertEqual(rect_after, rect_before, "\u043f\u0440\u044f\u043c\u043e\u0443\u0433\u043e\u043b\u044c\u043d\u0438\u043a \u043d\u0435 \u0434\u043e\u043b\u0436\u0435\u043d \u0441\u0434\u0432\u0438\u0433\u0430\u0442\u044c\u0441\u044f \u043d\u0430 \u0437\u0430\u0432\u0435\u0440\u0448\u0435\u043d\u0438\u0438")
        finally:
            g["arcade"] = old_arcade


class RevealDrawFallbackTest(unittest.TestCase):
    def test_failed_prefix_draw_does_not_fallback_and_draw_twice(self):
        draw_globals = RevealText.draw.__globals__
        base_draw_globals = RevealText.__mro__[1].draw.__globals__
        old_reveal_arcade = draw_globals["arcade"]
        old_base_arcade = base_draw_globals["arcade"]
        calls = []

        class FlakyArcade(FakeArcade):
            @staticmethod
            def draw_texture_rect(tex, rect, **kwargs):
                calls.append((tex, rect, kwargs))
                if len(calls) == 1:
                    raise RuntimeError("draw failed after submission")

        draw_globals["arcade"] = FlakyArcade
        base_draw_globals["arcade"] = FlakyArcade
        try:
            t = _make_reveal(TEXT, width=560)
            t.reveal(10)
            t.draw()
            self.assertEqual(len(calls), 1, "один draw не должен пытаться рисовать повторно")
        finally:
            draw_globals["arcade"] = old_reveal_arcade
            base_draw_globals["arcade"] = old_base_arcade


class WordPrefixTest(unittest.TestCase):
    def test_prefix_never_ends_inside_a_word(self):
        text = "Одно слово два"
        first = word_prefix_end(text, 0, 2)
        second = word_prefix_end(text, first, first + 3)

        self.assertEqual(text[:first].strip(), "Одно")
        self.assertEqual(text[:second].strip(), "Одно слово")
        self.assertEqual(word_prefix_end(text, second, len(text)), len(text))


if __name__ == "__main__":
    unittest.main()
