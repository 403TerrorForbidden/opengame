"""Headless-проверка печатной машинки RevealText.

GL-контекст здесь недоступен, поэтому scissor-клип симулируется точно так же,
как его исполняет GPU: текстура растягивается в физический прямоугольник,
регионы клипа переводятся в физические пиксели теми же формулами, что в
_draw_clipped, и вырезаются из растянутой текстуры. Проверяется:

- геометрия клипа совпадает с тем, что реально отрисовал рендер;
- раскрытая область попиксельно равна финальному кадру (нет растяжения/сдвига);
- верхние (завершённые) строки присутствуют, нижние — прозрачны;
- граница открытия проходит ровно по последнему напечатанному символу.
"""

from __future__ import annotations

import math
import unittest

from PIL import Image

from ui.crisp_text.fonts import _pt_to_px, resolve_font_path
from ui.crisp_text.render import SS, _render_rgba_text_image, compute_reveal_geometry
from ui.crisp_text.reveal import RevealText

FONT = ("PT Serif", "Oranienbaum", "DejaVu Serif")
COLOR = (234, 224, 184, 255)
TEXT = (
    "«Заря-12», ответьте. Ночь прошла спокойно,\n"
    "но датчик на восточной стене снова мигнул трижды.\n"
    "Проверьте щиток и доложите о состоянии."
)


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


def _to_phys_region(
    region: tuple[float, float, float, float],
    left: float,
    bottom: float,
    ratio: float,
) -> tuple[int, int, int, int]:
    """Тот же перевод логических координат в физические, что в _draw_clipped."""
    rx, ry, rw, rh = region
    px = int(math.floor((left + rx) * ratio)) - int(round(left * ratio))
    py = int(math.floor((bottom + ry) * ratio)) - int(round(bottom * ratio))
    pw = int(math.ceil(rw * ratio))
    ph = int(math.ceil(rh * ratio))
    return px, py, pw, ph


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
                for y0, y1 in geo.rows:
                    self.assertGreaterEqual(y0, 0)
                    self.assertLessEqual(y1, img.height)
                    self.assertGreater(y1, y0)

    def test_clip_regions_tile_from_block_top_to_current_line(self):
        t = _make_reveal(TEXT)
        geo = t._geo
        lw, lh = geo.logical_w, geo.logical_h
        self.assertEqual(t._compute_clip_regions(0), [])

        for n in range(1, t.reveal_total + 1):
            regions = t._compute_clip_regions(n)
            self.assertTrue(regions, f"n={n}")
            line_idx, chars = t._locate_reveal(n)
            y0t, y1t = geo.rows[line_idx]
            top_covered = max(y + h for _x, y, _w, h in regions)
            bot_covered = min(y for _x, y, _w, _h in regions)
            self.assertAlmostEqual(top_covered, lh, delta=0.01)
            open_bottom_t = y1t if chars > 0 else y0t
            self.assertAlmostEqual(
                bot_covered, lh - open_bottom_t * lh / geo.target_h, delta=0.01
            )

            line_bottom = lh - y1t * lh / geo.target_h
            line_top = lh - y0t * lh / geo.target_h
            cur_strip = [
                r
                for r in regions
                if abs(r[1] - line_bottom) < 0.01 and abs(r[1] + r[3] - line_top) < 0.01
            ]
            above = [r for r in regions if r[1] + r[3] <= line_bottom + 0.01 and r not in cur_strip]
            if chars > 0:
                self.assertEqual(len(cur_strip), 1, f"n={n}")
                narrow_r = cur_strip[0]
            else:
                self.assertEqual(len(cur_strip), 0, f"n={n}")
            for r in above:
                self.assertGreater(r[2], lw * 0.9, f"n={n}")
                self.assertAlmostEqual(narrow_r[1], lh - y1t * lh / geo.target_h, delta=0.01, msg=f"n={n}")
                self.assertAlmostEqual(
                    narrow_r[1] + narrow_r[3], lh - y0t * lh / geo.target_h, delta=0.01, msg=f"n={n}"
                )
                self.assertGreater(narrow_r[2], 0, f"n={n}")

    def test_clip_right_edge_follows_typed_prefix_per_line(self):
        t = _make_reveal(TEXT)
        geo = t._geo
        tw = geo.target_w
        prev_line_idx, prev_right_t = -1, 0.0
        for n in range(1, t.reveal_total + 1):
            regions = t._compute_clip_regions(n)
            line_idx, chars = t._locate_reveal(n)
            if chars <= 0:
                continue
            line = geo.lines[line_idx]
            prefix_end_t = (geo.tx_hi[line_idx] + geo.font.getlength(line[:chars])) / SS
            y1t = geo.rows[line_idx][1]
            line_bottom = geo.logical_h - y1t * geo.logical_h / geo.target_h
            strip = [
                r
                for r in regions
                if abs(r[1] - line_bottom) < 0.01
            ]
            self.assertEqual(len(strip), 1, f"n={n}")
            right_t = (strip[0][0] + strip[0][2]) * tw / geo.logical_w
            if chars < len(line):
                self.assertLessEqual(right_t, prefix_end_t + 1.5, f"n={n}")
            else:
                self.assertGreaterEqual(right_t, tw - 1.5, f"n={n}")
            if line_idx == prev_line_idx:
                self.assertGreaterEqual(right_t, prev_right_t - 0.01, f"n={n}")
            else:
                self.assertGreaterEqual(right_t, prefix_end_t - 2.0, f"n={n}")
            prev_line_idx, prev_right_t = line_idx, right_t
            if chars >= len(line):
                self.assertGreaterEqual(right_t, geo.target_w - 1.5, f"n={n}")


class RevealPixelSimulationTest(unittest.TestCase):
    def _simulate(self, n: int, scale: float, t: RevealText, img: Image.Image, lw: int, lh: int):
        """Точная симуляция scissor-кадра: физический канвас + вырезки из текстуры."""
        ratio = scale
        left, bottom = t._anchor_left_bottom(lw, lh)
        phys_w = int(round(lw * ratio))
        phys_h = int(round(lh * ratio))
        tex_phys = img.resize((phys_w, phys_h), Image.Resampling.LANCZOS)
        canvas = Image.new("RGBA", (phys_w, phys_h), (0, 0, 0, 0))
        for region in t._compute_clip_regions(n):
            px, py, pw, ph = _to_phys_region(region, left, bottom, ratio)
            px = max(0, min(phys_w, px))
            py = max(0, min(phys_h, py))
            pw = max(0, min(pw, phys_w - px))
            ph = max(0, min(ph, phys_h - py))
            if pw <= 0 or ph <= 0:
                continue
            piece = tex_phys.crop((px, phys_h - (py + ph), px + pw, phys_h - py))
            canvas.paste(piece, (px, phys_h - (py + ph)))
        return canvas, tex_phys, phys_w, phys_h

    def _assert_same_pixels(self, a: Image.Image, b: Image.Image, msg: str) -> None:
        self.assertEqual(a.size, b.size, msg)
        self.assertEqual(list(a.getdata()), list(b.getdata()), msg)

    def _assert_transparent(self, img: Image.Image, msg: str) -> None:
        if img.width <= 0 or img.height <= 0:
            return
        self.assertTrue(all(a == 0 for a in img.getchannel("A").getdata()), msg)

    def test_typed_frame_matches_final_frame_pixels(self):
        for scale in (1.0, 1.25):
            t = _make_reveal(TEXT, scale=scale)
            geo = t._geo
            img, lw, lh, _rows, _ = _render_full(t._full_display, scale)
            total = t.reveal_total
            for n in (1, 12, 44, 70, total - 1):
                t.reveal(n)
                canvas, tex_phys, phys_w, phys_h = self._simulate(n, scale, t, img, lw, lh)
                line_idx, chars = t._locate_reveal(n)
                y0t, y1t = geo.rows[line_idx]
                row_top_phys = int(math.floor(y0t * lh / geo.target_h * scale))
                row_bot_phys = int(math.ceil(y1t * lh / geo.target_h * scale))

                if line_idx > 0:
                    above_canvas = canvas.crop((0, 0, phys_w, max(1, row_top_phys - 1)))
                    above_full = tex_phys.crop((0, 0, phys_w, max(1, row_top_phys - 1)))
                    self._assert_same_pixels(
                        above_canvas, above_full, f"завершённые строки искажены, n={n}, s={scale}"
                    )

                below = canvas.crop((0, row_bot_phys + 1, phys_w, phys_h))
                self._assert_transparent(below, f"строки ниже текущей видимы, n={n}, s={scale}")

                line = geo.lines[line_idx]
                if chars > 0:
                    prefix_end_l = (
                        (geo.tx_hi[line_idx] + geo.font.getlength(line[:chars]))
                        / SS
                        * lw
                        / geo.target_w
                    )
                    col0 = int(math.ceil((prefix_end_l + 2.0) * scale))
                    strip = canvas.crop((col0, row_top_phys + 1, phys_w, row_bot_phys))
                    self._assert_transparent(
                        strip, f"напечатанные символы видны раньше времени, n={n}, s={scale}"
                    )
                    col1 = max(col0, int(math.floor((prefix_end_l - 6.0) * scale)))
                    ink = canvas.crop((0, row_top_phys + 1, col1, row_bot_phys))
                    if line[:chars].strip():
                        self.assertGreater(
                            max(ink.getchannel("A").getdata()), 0, f"печатаемый текст невидим, n={n}"
                        )

    def test_near_full_reveal_covers_whole_block(self):
        t = _make_reveal(TEXT)
        img, lw, lh, _rows, _ = _render_full(t._full_display, 1.0)
        n = t.reveal_total - 1
        t.reveal(n)
        canvas, _tex, _pw, _ph = self._simulate(n, 1.0, t, img, lw, lh)
        regions = t._compute_clip_regions(n)
        covered_area = sum(w * h for _x, _y, w, h in regions)
        self.assertGreater(covered_area, 0.90 * lw * lh)
        self.assertEqual(t._display_text, t._full_display[:n])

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

    def test_regions_empty_without_geometry(self):
        t = _make_reveal(TEXT)
        t._geo = None
        t.reveal(5)
        self.assertEqual(t._compute_clip_regions(5), [])


if __name__ == "__main__":
    unittest.main()
