"""Регрессионные тесты глубокого разбора лагов (после PR #22).

Полная причинно-следственная цепочка, которую фиксируют эти тесты:

1. В arcade 3.3.3 у МОДУЛЯ arcade НЕТ атрибута ``ctx`` (проверено по исходникам
   arcade 3.3.3: в arcade/__init__.py ни одного упоминания ctx). Корректный
   доступ — ``arcade.get_window().ctx``. Три места в коде игры использовали
   сломанный аксессор:
     - main.py: ``arcade.ctx.atlas_size = (4096, 4096)`` в try/except -> тихий
       AttributeError -> атлас оставался 512x512 с auto_resize -> периодические
       фризы-передвоения атласа (512->1024->2048->4096, каждый = полная
       перевыделение всех текстур) прямо в геймплее;
     - ui/texture_loader.py (gpu_warm_step / gpu_warm_textures):
       ``getattr(arcade, "ctx", None)`` всегда возвращал None -> GPU-прогрев был
       ПОЛНЫМ no-op: каждая первая отрисовка любой текстуры в геймплее делала
       загрузку в видеопамять прямо в кадре (микрофризы везде).
2. InkStampEffect каждый кадр ставил ``self._text.color = (..., alpha)`` с
   кадрозависимой альфой -> сигнатура текстуры менялась КАЖДЫЙ кадр (~81 кадр
   на штамп) -> полный PIL-перерендер + новая текстура + заливка в атлас каждый
   кадр, плюс ускоренный рост атласа и его авто-ресайзы.

Эти тесты не дают аксессору и кадровому перерендеру вернуться.
"""

from __future__ import annotations

import importlib
import sys
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

ROOT = Path(__file__).resolve().parent.parent


class BrokenAccessorRegressionTest(unittest.TestCase):
    """Аксессор arcade.ctx не должен вернуться в код игры."""

    def test_no_broken_arcade_ctx_accessor_in_sources(self):
        broken_patterns = (
            "arcade.ctx",
            'getattr(arcade, "ctx"',
            "getattr(arcade, 'ctx'",
        )
        for rel in ("main.py", "ui/texture_loader.py"):
            # Сравниваем только код, не комментарии (в комментариях упоминание легитимно).
            code = "\n".join(
                line for line in (ROOT / rel).read_text(encoding="utf-8").splitlines()
                if not line.lstrip().startswith("#")
            )
            for pat in broken_patterns:
                self.assertNotIn(
                    pat,
                    code,
                    f"{rel}: сломанный аксессор {pat!r} вернулся "
                    "(в arcade 3.3.3 у модуля arcade нет ctx)",
                )

    def test_texture_loader_uses_correct_atlas_accessor(self):
        src = (ROOT / "ui" / "texture_loader.py").read_text(encoding="utf-8")
        self.assertIn(
            "arcade.get_window().ctx.default_atlas",
            src,
            "texture_loader должен получать атлас через arcade.get_window().ctx.default_atlas",
        )

    def test_main_presizes_atlas_via_window_ctx(self):
        src = (ROOT / "main.py").read_text(encoding="utf-8")
        self.assertIn("self.ctx.atlas_size", src, "main.py должен задавать атлас через self.ctx")


class DrawWithAlphaHeadlessTest(unittest.TestCase):
    """draw_with_alpha безопасен без GL/arcade (headless-набор)."""

    def test_draw_with_alpha_silent_without_arcade(self):
        from ui.crisp_text.text_pil import CrispTextPil

        t = CrispTextPil("ПРОВЕРКА", 100, 100, (200, 40, 40, 255), 16, bold=True)
        # В headless arcade is None / текстуры нет — метод обязан молча выйти.
        t.draw_with_alpha(120)
        t.draw_with_alpha(0)
        t.draw_with_alpha(-5)

    def test_no_color_mutation_needed_for_fade(self):
        """Альфа появления/затухания передаётся параметром draw, а не правкой color.

        Правка color каждый кадр меняла сигнатуру текстуры -> перерендер.
        """
        from ui.crisp_text.text_pil import CrispTextPil

        t = CrispTextPil("ШТАМП", 100, 100, (200, 40, 40, 255), 16, bold=True)
        sig_before = t._build_texture_sig()[0]
        t.draw_with_alpha(200)
        t.draw_with_alpha(90)
        sig_after = t._build_texture_sig()[0]
        self.assertEqual(sig_before, sig_after)


class _StubXYWH:
    def __init__(self, x, y, width, height):
        self.x = x
        self.y = y
        self.width = width
        self.height = height


class StubArcadeDrawTest(unittest.TestCase):
    """Со stub-arcade: draw_with_alpha идёт в draw_texture_rect с alpha=,
    текстура переиспользуется между кадрами с разной альфой."""

    def setUp(self):
        self._saved_arcade = sys.modules.get("arcade")
        self._saved_tpil = {k: v for k, v in sys.modules.items() if k.startswith("ui.crisp_text")}
        self.calls: list[dict] = []

        stub = types.ModuleType("arcade")
        stub.XYWH = _StubXYWH

        class _StubTexture:
            def __init__(self, image=None, *args, **kwargs):
                self.image = image

        stub.Texture = _StubTexture
        stub.load_texture = lambda *a, **kw: _StubTexture()

        def _draw_texture_rect(tex, rect, *, alpha=None, pixelated=None, color=None):
            self.calls.append({"tex": tex, "kwargs": dict(kwargs_rec(alpha, pixelated, color))})

        def kwargs_rec(alpha, pixelated, color):
            kw = {}
            if alpha is not None:
                kw["alpha"] = alpha
            if pixelated is not None:
                kw["pixelated"] = pixelated
            return kw

        stub.draw_texture_rect = _draw_texture_rect

        def _get_window():
            raise RuntimeError("no window in stub")

        stub.get_window = _get_window
        sys.modules["arcade"] = stub
        # В headless-наборе caches уже импортирован с arcade=None (пустой набор
        # параметров draw_texture_rect). Подменяем резолверы параметров и ratio,
        # затем перезагружаем text_pil, чтобы он взял подменённые функции.
        import ui.crisp_text.caches as caches

        caches._get_draw_rect_params = lambda: {"alpha", "pixelated"}
        caches._get_pixel_ratio = lambda: 1.0
        caches._DRAW_RECT_PARAMS = None
        caches._PIXEL_RATIO_TS = 0.0
        import ui.crisp_text.text_pil as tpil

        self._tpil = importlib.reload(tpil)
        self._caches = caches

    def tearDown(self):
        # Чистим глобальные кэши перезагруженного модуля и восстанавливаем arcade=None.
        try:
            self._tpil._TEXTURE_CACHE.clear()
            self._tpil._EPHEMERAL_TEXTURE_CACHE.clear()
            self._tpil._LAYOUT_CACHE.clear()
            self._tpil._EPHEMERAL_LAYOUT_CACHE.clear()
        except Exception:
            pass
        sys.modules.pop("arcade", None)
        for k in [k for k in sys.modules if k.startswith("ui.crisp_text")]:
            del sys.modules[k]
        for k, v in self._saved_tpil.items():
            sys.modules[k] = v
        if self._saved_arcade is not None:
            sys.modules["arcade"] = self._saved_arcade
        import ui.crisp_text.caches as caches
        import ui.crisp_text.text_pil as tpil

        importlib.reload(caches)  # восстанавливает оригинальные резолверы (arcade=None)
        caches._DRAW_RECT_PARAMS = None
        caches._PIXEL_RATIO_TS = 0.0
        importlib.reload(tpil)

    def test_draw_with_alpha_uses_draw_param_and_reuses_texture(self):
        from ui.crisp_text.fonts import resolve_font_path

        t = self._tpil.CrispTextPil(
            "ОТКАЗ", 100, 100, (200, 40, 40, 255), 16, bold=True, font_name=resolve_font_path(None)
        )
        t.draw_with_alpha(255)
        t.draw_with_alpha(140)
        t.draw_with_alpha(30)
        self.assertEqual(len(self.calls), 3, "каждый вызов draw_with_alpha -> один draw_texture_rect")
        alphas = [c["kwargs"].get("alpha") for c in self.calls]
        self.assertEqual(alphas, [255, 140, 30], "альфа должна передаваться draw-параметром")
        # Ключевое: одна и та же текстура (сигнатура стабильна) во всех кадрах.
        tex_ids = {id(c["tex"]) for c in self.calls}
        self.assertEqual(len(tex_ids), 1, "текстура не должна пересоздаваться при изменении альфы")

    def test_plain_draw_still_uses_color_alpha(self):
        t = self._tpil.CrispTextPil("ТЕКСТ", 100, 100, (234, 224, 184, 200), 16, bold=True)
        t.draw()
        self.assertEqual(len(self.calls), 1)
        self.assertEqual(self.calls[0]["kwargs"].get("alpha"), 200)


class InkStampStabilityTest(unittest.TestCase):
    """InkStampEffect: стабильная текстура, альфа — draw-параметром."""

    def test_stamp_alpha_via_draw_with_alpha(self):
        import unittest.mock

        import ui.widgets.dialogue_box as dlg
        from ui.widgets.dialogue_box import InkStampEffect

        stamp = InkStampEffect(800, 600)
        stamp.trigger("ОТКАЗАНО", False)
        # Цвет зафиксирован на ПОЛНОЙ альфе один раз при trigger...
        self.assertEqual(stamp._text.color[3], 255)
        sig_before = stamp._text._build_texture_sig()[0]
        alphas: list[int] = []
        rect_stub = types.SimpleNamespace(
            draw_lrbt_rectangle_filled=lambda *a, **kw: None,
            draw_lrbt_rectangle_outline=lambda *a, **kw: None,
        )
        with unittest.mock.patch.object(
            type(stamp._text), "draw_with_alpha", side_effect=lambda a: alphas.append(int(a))
        ), unittest.mock.patch.object(dlg, "arcade", rect_stub):
            for i in range(6):
                stamp.update(0.3)  # duration 1.35 -> затухание начинается после 0.9 с
                stamp.draw()
        # ...а кадрозависимая альфа уходит в draw_with_alpha, не в color.
        self.assertGreater(len(alphas), 0, "draw() должен идти через draw_with_alpha")
        self.assertTrue(all(0 <= a <= 255 for a in alphas))
        self.assertGreater(alphas[0], alphas[-1], "затухание должно быть видно по альфе")
        sig_after = stamp._text._build_texture_sig()[0]
        self.assertEqual(sig_before, sig_after, "сигнатура текстуры штампа не должна меняться по кадрам")

    def test_stamp_headless_draw_does_not_crash(self):
        import unittest.mock

        import ui.widgets.dialogue_box as dlg
        from ui.widgets.dialogue_box import InkStampEffect

        rect_stub = types.SimpleNamespace(
            draw_lrbt_rectangle_filled=lambda *a, **kw: None,
            draw_lrbt_rectangle_outline=lambda *a, **kw: None,
        )
        stamp = InkStampEffect(800, 600)
        stamp.trigger("ПРИНЯТО", True)
        with unittest.mock.patch.object(dlg, "arcade", rect_stub):
            for _ in range(3):
                stamp.update(1.0 / 60.0)
                stamp.draw()  # без GL — ранние выходы draw_with_alpha, без исключений


class _StubImageTex:
    """Минимальный стенд-ин texture: нужен только .image.size."""

    def __init__(self, size):
        self.image = types.SimpleNamespace(size=size)


class DownscaleAndWarmPolicyTest(unittest.TestCase):
    """Вторая волна: даунскейл ассетов и политика массового/точечного прогрева."""

    def setUp(self):
        self._saved = {k: sys.modules.get(k) for k in ("arcade", "ui.texture_loader")}

        stub = types.ModuleType("arcade")

        class _Texture:  # noqa: D401
            def __init__(self, image=None, **kw):
                self.image = image

        stub.Texture = _Texture
        stub.load_texture = lambda *a, **kw: None
        sys.modules["arcade"] = stub

        import ui.texture_loader as tl

        self._tl = importlib.reload(tl)
        self.loader = self._tl.TextureLoader(types.SimpleNamespace(asset_dir=Path(".")))

    def tearDown(self):
        for key, mod in self._saved.items():
            if mod is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = mod

    def test_downscale_char_portrait(self):
        img = self._tl.Image.new("RGBA", (562, 762), (0, 0, 0, 255))
        out = self._tl.TextureLoader._downscale_for_gpu(img, "game_ready/postman/neutral")
        self.assertEqual(max(out.size), self._tl._CHAR_MAX_SIDE)

    def test_downscale_generic_big_asset(self):
        img = self._tl.Image.new("RGBA", (4608, 3072), (0, 0, 0, 255))
        out = self._tl.TextureLoader._downscale_for_gpu(img, "props_ready/TIcket_WIndow_209")
        self.assertEqual(max(out.size), self._tl._GENERIC_MAX_SIDE)

    def test_downscale_small_untouched(self):
        img = self._tl.Image.new("RGBA", (300, 200), (0, 0, 0, 255))
        out = self._tl.TextureLoader._downscale_for_gpu(img, "props_ready/small")
        self.assertEqual(out.size, (300, 200))

    def test_texture_area(self):
        tex = _StubImageTex((562, 762))
        self.assertEqual(self.loader._texture_area(tex), 562 * 762)
        self.assertEqual(self.loader._texture_area(None), 0)

    def test_mass_warm_skips_big_allows_small(self):
        big = _StubImageTex((4608, 3072))
        small = _StubImageTex((300, 200))
        self.loader.queue_gpu_warm(big, allow_big=False)
        self.assertEqual(len(self.loader._gpu_warm_queue), 0)
        self.loader.queue_gpu_warm(small, allow_big=False)
        self.assertEqual(len(self.loader._gpu_warm_queue), 1)
        self.loader.queue_gpu_warm(big)  # точечный прогрев — большие допускаются
        self.assertEqual(len(self.loader._gpu_warm_queue), 2)

    def test_mass_warm_dedup(self):
        tex = _StubImageTex((300, 200))
        self.loader.queue_gpu_warm(tex, allow_big=False)
        self.loader.queue_gpu_warm(tex, allow_big=False)
        self.assertEqual(len(self.loader._gpu_warm_queue), 1)


if __name__ == "__main__":
    unittest.main()
