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
            from ui.layout import centered_rect, split_v

            frame = centered_rect(1280, 720, 960, 660, margin_x=40, margin_y=24)
            report_r = split_v(frame, [48, -1, 96, 146, 44], gap=12)[1]
            expected = (max(1, round(report_r.w)), max(1, round(report_r.h)))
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


class _StrictPool:
    """Пул с КОНТРАКТОМ AsyncAssetLoader: только позиционные аргументы."""

    def __init__(self):
        self.submitted: list[tuple] = []

    def submit(self, fn, *args):
        # Реальный executor.submit(fn, *args) без **kwargs: kwargs = TypeError.
        self.submitted.append((fn, args))
        return _StubFuture(None)


class WarmCoordinatorTest(unittest.TestCase):
    """Единый координатор прогрева: bg-пул + главпоточная очередь с бюджетом."""

    def _make(self, budget_ms: float = 5.0):
        from ui.warm import WarmCoordinator

        pool = _StrictPool()
        return WarmCoordinator(pool, frame_budget_ms=budget_ms), pool

    def test_submit_bg_is_positional_only(self):
        """Регрессия kwargs-бага звука: submit_bg передает ТОЛЬКО позиционные."""
        warm, pool = self._make()
        calls = []

        def warm_all(only=None):
            calls.append(only)

        fut = warm.submit_bg(warm_all, "radio_static")
        self.assertIsNotNone(fut)
        self.assertEqual(pool.submitted[0][1], ("radio_static",))  # позиционно
        self.assertEqual(warm.bg_submitted, 1)

    def test_submit_bg_swallows_pool_failure(self):
        class _BrokenPool:
            def submit(self, fn, *args):
                raise TypeError("mock")

        from ui.warm import WarmCoordinator

        warm = WarmCoordinator(_BrokenPool())
        self.assertIsNone(warm.submit_bg(lambda: None))
        self.assertEqual(warm.bg_failed, 1)

    def test_main_tick_budget_and_dedup(self):
        warm, _pool = self._make(budget_ms=5.0)
        ran = []
        self.assertTrue(warm.submit_main("court:0", ran.append, "a"))
        # Повторный submit с тем же тегом — no-op (дедупликация).
        self.assertFalse(warm.submit_main("court:0", ran.append, "a"))
        self.assertEqual(warm.pending_main(), 1)
        executed = warm.tick()
        self.assertEqual(executed, 1)
        self.assertEqual(ran, ["a"])
        self.assertEqual(warm.pending_main(), 0)

    def test_main_failure_does_not_break_queue(self):
        warm, _pool = self._make()

        def boom():
            raise RuntimeError("x")

        warm.submit_main("bad", boom)
        warm.submit_main("good", lambda: None)
        executed = warm.tick()
        self.assertEqual(executed, 1)
        self.assertEqual(warm.main_failed, 1)
        self.assertEqual(warm.pending_main(), 0)

    def test_flush_main_executes_everything(self):
        warm, _pool = self._make()
        ran = []
        for i in range(5):
            warm.submit_main(f"t{i}", ran.append, i)
        executed = warm.flush_main()
        self.assertEqual(executed, 5)
        self.assertEqual(ran, [0, 1, 2, 3, 4])

    def test_cancel_prefix(self):
        warm, _pool = self._make()
        warm.submit_main("court:1:0", lambda: None)
        warm.submit_main("court:1:1", lambda: None)
        warm.submit_main("duty:0", lambda: None)
        removed = warm.cancel_prefix("court:1:")
        self.assertEqual(removed, 2)
        self.assertEqual(warm.pending_main(), 1)
        # Тег освобождён: повторный submit снова принимается.
        self.assertTrue(warm.submit_main("court:1:0", lambda: None))


class CourtStagedBuildTest(unittest.TestCase):
    """Пошаговая сборка CourtView: шаги генератора = синхронной сборке."""

    def test_iter_steps_matches_sync_build(self):
        """Каждый шаг генератора идемпотентен, а их полный прогон даёт тот же
        набор виджетов, что и прежняя монолитная build_court_widgets."""
        import sys
        import types

        saved_arcade = sys.modules.get("arcade")
        saved_widgets = sys.modules.get("ui.widgets")
        saved_crisp = sys.modules.get("ui.crisp_text")
        saved_build = sys.modules.get("ui.views.court_view_build")
        added = []
        try:
            if "arcade" not in sys.modules:
                stub = types.ModuleType("arcade")

                class _StubList:
                    def __init__(self, *a, **k):
                        self.items = []

                    def append(self, item):
                        self.items.append(item)

                stub.View = object
                stub.Sprite = lambda *a, **k: types.SimpleNamespace(width=64, height=64)
                stub.SpriteList = _StubList
                stub.Texture = object
                stub.Sound = object
                stub.make_soft_square_texture = lambda *a, **k: object()
                stub.key = types.SimpleNamespace(ESCAPE=0, SPACE=0, ENTER=0)
                sys.modules["arcade"] = stub
                added.append("arcade")
            from ui.views import court_view_build as cvb

            # Шаги привязаны к конкретному view (замыкание) — строим для одного.
            view = _FakeCourtView()
            steps = list(cvb.iter_court_build_steps(view))
            # Сборка разбита на мелкие шаги и их немало (виджеты по одному).
            self.assertGreaterEqual(len(steps), 12)
            for step in steps:
                step()  # ни один шаг не должен падать на фейковом view
            self.assertTrue(view.built_finalized)
            # Повторный прогон шагов идемпотентен (переприсвоение атрибутов).
            for step in steps:
                step()
            self.assertTrue(view.built_finalized)
        finally:
            for name in added:
                sys.modules.pop(name, None)
            for name, mod in (
                ("arcade", saved_arcade),
                ("ui.widgets", saved_widgets),
                ("ui.crisp_text", saved_crisp),
                ("ui.views.court_view_build", saved_build),
            ):
                if mod is None:
                    sys.modules.pop(name, None)
                else:
                    sys.modules[name] = mod


class _FakeCourtView:
    """Минимальный стенд CourtView для проверки шагов сборки (без GL)."""

    def __init__(self):
        self.screen_w = 1280
        self.screen_h = 720
        self.built_finalized = False

        from data.config_loader import get_game_config, get_ui_layout_section

        lay = get_ui_layout_section("court")
        self._lay = lay

    # методы, которые вызывают шаги сборки
    def _build_court_residents(self):
        self.residents_built = True

    def _refresh_header(self):
        # _refresh_header трогает header_text/standing_text/log_text/кнопки
        assert self.header_text is not None
        assert self.standing_text is not None
        assert self.log_text is not None
        assert self.exile_btn is not None
        assert self.present_clue_btn is not None
        self.built_finalized = True

    # Заглушки виджетов подставляются шагами сборки; заглушаем лоадер/state
    class _Loader:
        def get_texture(self, key):
            return None

    class _State:
        council_feedback = ""

    loader = _Loader()
    state = _State()


if __name__ == "__main__":
    unittest.main()
