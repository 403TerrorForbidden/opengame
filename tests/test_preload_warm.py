"""Тесты предзагрузки и прогрева: точные ключи вьюх, async-виньетка, аудио-прогрев.

Регрессия "'int' object has no attribute '_textures'": _view_exact_warm_jobs()
раньше возвращал НЕСВЯЗАННЫЕ методы (TextureLoader.get_...), из-за чего при
вызове fn(*args) первый аргумент становился self, каждый точный прогрев падал,
и вьюхи генерировали виньетки/бумаги синхронно в конструкторе (фриз переходов).
"""

from __future__ import annotations

import importlib
import sys
import types
import unittest
from pathlib import Path


class _StubPilImage:
    size = (64, 64)


class _StubTexture:
    def __init__(self, image=None):
        self.image = image if image is not None else _StubPilImage()


class _StubFuture:
    def __init__(self, result):
        self._result = result

    def done(self):
        return True

    def result(self):
        return self._result


class _StubSource:
    """Стенд-ин AsyncAssetLoader: помнит отправленные задачи, возвращает готовый результат."""

    def __init__(self, result=None):
        self.submitted: list[tuple] = []
        self._result = result

    def submit(self, fn, *args, **kwargs):
        self.submitted.append((fn, args, kwargs))
        return _StubFuture(self._result)

    def resolve_path(self, folder):
        return Path(folder)

    def read_image(self, p):
        return None


def _make_loader():
    saved = {k: sys.modules.get(k) for k in ("arcade", "ui.texture_loader")}

    stub = types.ModuleType("arcade")

    class _Texture:
        def __init__(self, image=None, **kw):
            self.image = image

    stub.Texture = _Texture
    stub.load_texture = lambda *a, **kw: None
    sys.modules["arcade"] = stub

    import ui.texture_loader as tl

    mod = importlib.reload(tl)
    # Процедурная генерация не нужна — подменяем весь модуль proc.
    mod.proc = types.SimpleNamespace(
        build_soviet_paper_image=lambda *a, **k: _StubPilImage(),
        build_lamp_vignette_image=lambda *a, **k: _StubPilImage(),
        build_oak_desk_image=lambda *a, **k: _StubPilImage(),
        build_baize_image=lambda *a, **k: _StubPilImage(),
        build_contour_outline_image=lambda *a, **k: _StubPilImage(),
        render_svg_image=lambda *a, **k: _StubPilImage(),
        SVG_SOVIET_EMBLEM="<svg/>",
        SVG_WAX_SEAL="<svg/>",
        SVG_DIVIDER="<svg/>",
        process_portrait_image=lambda *a, **k: _StubPilImage(),
    )
    loader = mod.TextureLoader(_StubSource(result=_StubPilImage()))
    return mod, loader, saved


class ViewExactWarmJobsTest(unittest.TestCase):
    """Точные ключи вьюх обязаны греться связанными методами с правильными аргументами."""

    @classmethod
    def setUpClass(cls):
        cls._tl, cls._loader, cls._saved = _make_loader()

    @classmethod
    def tearDownClass(cls):
        for key, mod in cls._saved.items():
            if mod is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = mod

    def test_jobs_are_bound_methods(self):
        jobs = self._loader._view_exact_warm_jobs()
        self.assertGreater(len(jobs), 0)
        for fn, args in jobs:
            self.assertTrue(
                hasattr(fn, "__self__"),
                f"{getattr(fn, '__name__', fn)} — несвязанный метод: "
                f"первый аргумент {args[:1]} станет self ('int' object has no attribute ...)",
            )
            self.assertIs(fn.__self__, self._loader)

    def test_jobs_callable_without_int_self_regression(self):
        # Прямая проверка старого бага: fn(*args) не должен падать с TypeError.
        calls: list[tuple] = []
        loader = self._loader
        for name in (
            "get_lamp_vignette_texture",
            "get_soviet_paper_texture",
            "get_svg_wax_seal",
            "get_svg_soviet_emblem",
            "get_svg_divider",
        ):
            orig = getattr(loader, name)

            def recorder(*a, _orig=orig, _name=name, **k):
                calls.append(_name)
                return _orig(*a, **k)

            setattr(loader, name, recorder)
        try:
            for fn, args in loader._view_exact_warm_jobs():
                fn(*args)
        finally:
            for name in (
                "get_lamp_vignette_texture",
                "get_soviet_paper_texture",
                "get_svg_wax_seal",
                "get_svg_soviet_emblem",
                "get_svg_divider",
            ):
                delattr(loader, name)  # снимаем рекордеры, возвращаем исходные методы
        self.assertIn("get_lamp_vignette_texture", calls)
        self.assertIn("get_soviet_paper_texture", calls)

    def test_morning_report_paper_key_warmed(self):
        """Бумага утреннего доклада (paper_rect из layout morning_report) должна греться."""
        try:
            from data.config_loader import get_ui_layout_section

            mr = get_ui_layout_section("morning_report").get(
                "paper_rect", [155, 274, 1280 - 310, 322]
            )
            expected = (int(mr[2]), int(mr[3]))
        except Exception:
            expected = (970, 322)
        jobs = self._loader._view_exact_warm_jobs()
        paper_args = [args for fn, args in jobs if "paper" in getattr(fn, "__name__", "")]
        self.assertTrue(
            any(args[:2] == expected for args in paper_args),
            f"ключ {expected} отсутствует в точном прогреве; есть {paper_args}",
        )


class LampVignetteAsyncTest(unittest.TestCase):
    """Async-паттерн виньетки: request → drain → cached; без синхронной генерации."""

    @classmethod
    def setUpClass(cls):
        cls._tl, cls._loader, cls._saved = _make_loader()
        cls._tl.Image = types.SimpleNamespace()  # _pil_to_texture не нужен: подменяем ниже

    @classmethod
    def tearDownClass(cls):
        for key, mod in cls._saved.items():
            if mod is None:
                sys.modules.pop(key, None)
            else:
                sys.modules[key] = mod

    def test_request_then_drain_then_cached(self):
        loader = self._loader
        loader._textures.clear()
        loader._paper_futures.clear()
        stub_tex = _StubTexture()
        loader._pil_to_texture = lambda img: stub_tex

        self.assertIsNone(loader.get_cached_lamp_vignette_texture(1280, 720))
        self.assertTrue(loader.request_lamp_vignette_texture(1280, 720))
        # Повторный request — не дублирует фьючерс.
        self.assertFalse(loader.request_lamp_vignette_texture(1280, 720))
        self.assertEqual(len(loader._paper_futures), 1)

        loader.drain_deferred(max_items=4)
        self.assertEqual(loader.get_cached_lamp_vignette_texture(1280, 720), stub_tex)
        # После дрейна sync-getter тоже попадает в кэш без генерации.
        self.assertIs(loader.get_lamp_vignette_texture(1280, 720), stub_tex)

    def test_sync_getter_generates_and_caches(self):
        loader = self._loader
        loader._textures.clear()
        stub_tex = _StubTexture()
        loader._pil_to_texture = lambda img: stub_tex
        tex = loader.get_lamp_vignette_texture(800, 600)
        self.assertIs(tex, stub_tex)
        self.assertIn("proc_lamp_v2:800x600", loader._textures)


class AudioWarmPolicyTest(unittest.TestCase):
    """Прогрев звука: pending_warm_sounds()/warm_all(only=...) совместимы с фоновым пулом."""

    def test_warm_all_only_accepts_kwargs(self):
        from core.audio.manager import AudioManager

        calls: list[str] = []

        class _Mgr(AudioManager):
            def __init__(self):  # не вызываем родительский __init__ — стенд
                self._cache = {}
                self.audio_dir = Path(".nonexistent")

            def _get_sound(self, name):
                self._cache[name] = object()
                return self._cache[name]

        mgr = _Mgr()
        warmed = mgr.warm_all(only="bell")
        self.assertEqual(warmed, 1)
        self.assertNotIn("bell", mgr.pending_warm_sounds())
        # Имя из кэша (даже как None-заглушка) не возвращается в pending.
        mgr._cache["stamp"] = None
        self.assertNotIn("stamp", mgr.pending_warm_sounds())


if __name__ == "__main__":
    unittest.main()
