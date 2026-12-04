"""Проверка конфигов сборки: Nuitka (Windows) и buildozer/p4a (Android).

Лёгкие тесты — только читают файлы и проверяют согласованность путей/флагов
с реальной структурой репозитория, ничего не компилируя.
"""

from __future__ import annotations

import re
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]

# Дев-ассеты, которые игра не использует (только dev_tools) — их НЕТ в сборках.
DEV_ASSET_DIRS = ("clean_photo", "raw_photo", "raw_props", "back")
# Рантайм-ассеты, без которых игра не работает — они ОБЯЗАНЫ быть в сборках.
RUNTIME_ASSET_DIRS = ("fonts", "audio", "game_ready", "desk_ready", "endings")


class WindowsNuitkaBuildTest(unittest.TestCase):
    def setUp(self):
        self.script = (REPO / "build/windows/build_windows.py").read_text(encoding="utf-8")

    def test_entry_and_assets_exist(self):
        self.assertTrue((REPO / "main.py").is_file(), "main.py — точка входа сборки")
        for d in RUNTIME_ASSET_DIRS:
            self.assertTrue((REPO / "assets" / d).is_dir(), f"assets/{d} нужен игре")

    def test_includes_runtime_assets_and_engine_data(self):
        self.assertIn("--include-data-dir=assets=assets", self.script)
        self.assertIn("--include-package=arcade", self.script)
        # Данные движка (встроенные шрифты/шейдеры) — без них игра не стартует.
        self.assertIn("--include-package-data=arcade", self.script)
        self.assertIn("--include-package-data=pyglet", self.script)

    def test_excludes_dev_assets(self):
        for d in DEV_ASSET_DIRS:
            self.assertIn(f"assets/{d}/*", self.script)

    def test_nofollow_dev_only_imports(self):
        for pkg in ("dev_tools", "tkinter", "rembg", "cv2", "mediapipe"):
            self.assertIn(f"--nofollow-import-to={pkg}", self.script)

    def test_ci_workflow_in_sync_with_local_script(self):
        """CI-флаги не должны отставать от локального скрипта."""
        wf = (REPO / ".github/workflows/build.yml").read_text(encoding="utf-8")
        for flag in (
            "--include-data-dir=assets=assets",
            "--include-package-data=arcade",
            "--include-package-data=pyglet",
            "--windows-console-mode=disable",
        ):
            self.assertIn(flag, wf)
        for d in DEV_ASSET_DIRS:
            self.assertIn(f"assets/{d}/*", wf)

    def test_ci_nuitka_args_have_no_unquoted_spaces(self):
        """Регрессия v1.0.2: PowerShell рвёт '--flag=значение с пробелами' на
        несколько токенов -> Nuitka видит много позиционных аргументов и падает
        (FATAL: specify only one positional argument). В CI допустимы только
        аргументы без пробелов вне кавычек; значения с пробелами — только в
        локальном скрипте (subprocess-список).
        """
        wf_text = (REPO / ".github/workflows/build.yml").read_text(encoding="utf-8")
        in_compile = False
        for line in wf_text.splitlines():
            if "python -m nuitka" in line:
                in_compile = True
                continue
            if not in_compile:
                continue
            stripped = line.strip().rstrip("`").strip()
            if stripped == "main.py":
                break
            for token in stripped.split():
                if token.startswith("--"):
                    self.assertNotIn(
                        " ", token, f"аргумент с пробелом без кавычек в CI: {token!r}"
                    )


class AndroidCIWorkflowTest(unittest.TestCase):
    def setUp(self):
        self.wf = (REPO / ".github/workflows/build-android.yml").read_text(encoding="utf-8")

    def test_manual_and_tag_triggers(self):
        self.assertIn("workflow_dispatch:", self.wf)
        self.assertIn('tags:\n      - "v*"', self.wf)

    def test_pipeline_stages_present(self):
        for needle in (
            "prepare_bundle.py --clean",
            "buildozer -v android debug",
            "build/android/bin/*.apk",
        ):
            self.assertIn(needle, self.wf)

    def test_uses_spec_from_repo(self):
        self.assertIn("working-directory: build/android", self.wf)


class AndroidBuildTest(unittest.TestCase):
    def setUp(self):
        self.spec = (REPO / "build/android/buildozer.spec").read_text(encoding="utf-8")

    def test_spec_basics(self):
        self.assertIn("package.name = zarya12", self.spec)
        self.assertIn("source.main = main.py", self.spec)
        self.assertIn("orientation = landscape", self.spec)

    def test_sdk_licenses_auto_accepted(self):
        """Регрессия v1.0.2: без accept_license buildozer не ставит build-tools
        (aidl) и падает с 'Aidl not found'."""
        self.assertIn("android.accept_license = True", self.spec)

    def test_immersive_game_mode(self):
        """Полноэкранный игровой режим: без статус-бара и без микро-окна."""
        self.assertIn("android.immersion_mode = True", self.spec)
        self.assertIn("android.resizeable_activity = False", self.spec)
        self.assertIn("android.wakelock = True", self.spec)

    def test_requirements_cover_runtime_deps_without_resvg(self):
        reqs_line = next(l for l in self.spec.splitlines() if l.startswith("requirements"))
        for pkg in ("python3", "numpy", "pillow", "pyglet", "arcade"):
            self.assertIn(pkg, reqs_line)
        # resvg_py — скомпилированный Rust-модуль, fallback в render_svg_image.
        self.assertNotIn("resvg_py", reqs_line)

    def test_source_dir_is_bundle(self):
        self.assertIn("source.dir = bundle", self.spec)

    def test_prepare_bundle_covers_runtime_and_excludes_dev(self):
        from importlib.util import spec_from_file_location, module_from_spec

        spec = spec_from_file_location("prepare_bundle", REPO / "build/android/prepare_bundle.py")
        mod = module_from_spec(spec)
        spec.loader.exec_module(mod)

        self.assertIn("main.py", mod.CODE_FILES)
        for d in ("core", "ui", "controllers", "data"):
            self.assertIn(d, mod.CODE_DIRS)
            self.assertTrue((REPO / d).is_dir())
        for d in DEV_ASSET_DIRS:
            self.assertIn(d, mod.ASSET_EXCLUDE_DIRS)
        for d in RUNTIME_ASSET_DIRS:
            self.assertNotIn(d, mod.ASSET_EXCLUDE_DIRS)

    def test_version_consistency(self):
        win = (REPO / "build/windows/build_windows.py").read_text(encoding="utf-8")
        m_win = re.search(r"--file-version=([\d.]+)", win)
        m_spec = re.search(r"^version\s*=\s*(.+)$", self.spec, re.MULTILINE)
        self.assertTrue(m_win and m_spec)
        # 1.0.0.0 (Nuitka, 4 компонента) == 1.0.0 (buildozer, 3 компонента)
        self.assertEqual(
            tuple(int(x) for x in m_win.group(1).split(".")),
            tuple(int(x) for x in m_spec.group(1).split(".")) + (0,),
        )


if __name__ == "__main__":
    unittest.main()
