"""Локальная Windows-сборка игры через Nuitka (standalone-папка).

Использование (из корня репозитория, на Windows):
    python build\\windows\\build_windows.py            # standalone-папка в dist/
    python build\\windows\\build_windows.py --onefile  # один exe (медленный старт)
    python build\\windows\\build_windows.py --console  # с консолью (для отладки)

Тот же набор флагов, что и в CI (.github/workflows/build.yml), плюс:
- ИСКЛЮЧЕНИЕ dev-ассетов (assets/clean_photo, raw_photo, raw_props, back —
  ~85 МБ мусора, игрой не используются: только dev_tools);
- --include-package-data для arcade/pyglet (шрифты и шейдеры движка — без них
  игра падает на поиске встроенных ресурсов);
- метаданные продукта и (опционально) иконка, если build/windows/icon.ico есть.

Nuitka outputs dist/main.dist/; the CI/local installer packaging step renames it
to dist/DetectiveGame/ (launch DetectiveGame.exe).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
EXE_NAME = "DetectiveGame"
ICON_SVG_PATH = Path(__file__).resolve().parent / "icon.svg"
ICON_PATH = REPO_ROOT / "dist" / "icon.ico"

# Dev-ассеты: исходники фото/пропсов для dev_tools, игрой не используются.
# (assets/back — фотки участников, решение пользователя: в репо оставить,
#  в сборку не включать.)
ASSET_EXCLUDES = (
    "assets/clean_photo/*",
    "assets/raw_photo/*",
    "assets/raw_props/*",
    "assets/back/*",
)


def build_args(*, onefile: bool, console: bool) -> list[str]:
    args = [
        "--assume-yes-for-downloads",
        "--lto=no",  # LTO сильно удлиняет сборку без заметного выигрыша
        "--output-dir=dist",
        f"--output-filename={EXE_NAME}.exe",
        # Данные игры
        "--include-data-dir=assets=assets",
        # Движок: модули + данные (встроенные шрифты/шейдеры/ресурсы arcade)
        "--include-package=arcade",
        "--include-package-data=arcade",
        "--include-package=pyglet",
        "--include-package-data=pyglet",
        "--include-package=resvg_py",
        # Байт-кодные манипуляции/самопроверки numpy не нужны
        "--nofollow-import-to=numpy.tests",
        "--nofollow-import-to=numpy.testing",
        "--nofollow-import-to=numpy.f2py",
        "--nofollow-import-to=numpy.distutils",
        # Dev-инструменты и опциональные зависимости редакторов не нужны в игре
        "--nofollow-import-to=dev_tools",
        "--nofollow-import-to=tests",
        "--nofollow-import-to=tkinter",
        "--nofollow-import-to=rembg",
        "--nofollow-import-to=cv2",
        "--nofollow-import-to=mediapipe",
        # Метаданные продукта
        "--company-name=Zarya-12",
        "--product-name=Первый хлеб",
        "--file-version=1.0.5.0",
        "--product-version=1.0.5.0",
        "--file-description=Первый хлеб",
        # Запись голоса с микрофона (sounddevice + нативная DLL PortAudio)
        "--include-package=sounddevice",
        "--include-package=_sounddevice_data",
        "--include-package-data=_sounddevice_data",
        "--include-package=cffi",

    ]
    for pattern in ASSET_EXCLUDES:
        args.append(f"--noinclude-data-files={pattern}")
    if onefile:
        args.append("--onefile")
    else:
        args.append("--standalone")
    if not console:
        args.append("--windows-console-mode=disable")
    if ICON_PATH.exists():
        args.append(f"--windows-icon-from-ico={ICON_PATH}")
    args.append("main.py")
    return args


def create_app_icon() -> None:
    from io import BytesIO

    import resvg_py
    from PIL import Image

    png_data = resvg_py.svg_to_bytes(
        svg_string=ICON_SVG_PATH.read_text(encoding="utf-8"),
        width=256,
        height=256,
    )
    ICON_PATH.parent.mkdir(parents=True, exist_ok=True)
    with Image.open(BytesIO(png_data)) as image:
        image.convert("RGBA").save(
            ICON_PATH,
            format="ICO",
            sizes=[(16, 16), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)],
        )


def main() -> int:
    parser = argparse.ArgumentParser(description="Windows Nuitka build")
    parser.add_argument("--onefile", action="store_true", help="один exe вместо папки")
    parser.add_argument("--console", action="store_true", help="не отключать консоль")
    parser.add_argument("--clean", action="store_true", help="удалить dist/ перед сборкой")
    ns = parser.parse_args()

    os.chdir(REPO_ROOT)
    try:
        import nuitka  # noqa: F401
    except ImportError:
        print("Nuitka не установлен: pip install nuitka ordered-set", file=sys.stderr)
        return 1

    if ns.clean and Path("dist").exists():
        shutil.rmtree("dist")
    Path("dist").mkdir(parents=True, exist_ok=True)
    create_app_icon()

    cmd = [sys.executable, "-m", "nuitka", *build_args(onefile=ns.onefile, console=ns.console)]
    print("Starting Nuitka build")
    result = subprocess.run(cmd)
    if result.returncode != 0:
        return result.returncode

    dist_name = "main.dist" if not ns.onefile else f"{EXE_NAME}.exe"
    dist_path = REPO_ROOT / "dist" / dist_name
    print(f"\nBuild completed: {dist_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
