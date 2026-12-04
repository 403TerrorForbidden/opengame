"""Готовит минимальный бандл игры для Android-сборки (python-for-android/buildozer).

Что делает:
  - копирует в build/android/bundle только нужный рантайм:
    main.py, пакеты core/ ui/ controllers/ data/ и assets/ БЕЗ dev-исходников
    (clean_photo, raw_photo, raw_props, back — игрой не используются);
  - не копирует dev_tools/, tests/, benchmarks/, saves/, .git.

Зачем бандл, а не source.dir=. :
  - в APK попадает ~25 МБ вместо ~120 МБ;
  - p4a распаковывает private-каталог в доступное на запись хранилище, поэтому
    SQLite (data/game.db) и saves/ создаются рядом с кодом без изменений кода.

Использование:
    python build/android/prepare_bundle.py          # собрать bundle/
    python build/android/prepare_bundle.py --clean  # пересобрать с нуля
"""

from __future__ import annotations

import argparse
import shutil
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
BUNDLE = Path(__file__).resolve().parent / "bundle"

# Каталоги-пакеты рантайма (импортятся из main.py транзитивно).
CODE_DIRS = ("core", "ui", "controllers", "data")
# Top-level модули рантайма.
CODE_FILES = ("main.py",)
# Дев-ассеты, которые в APK не нужны (~85 МБ экономии).
ASSET_EXCLUDE_DIRS = {"clean_photo", "raw_photo", "raw_props", "back"}


def _copytree(src: Path, dst: Path) -> None:
    shutil.copytree(
        src,
        dst,
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", ".pytest_cache"),
        dirs_exist_ok=True,
    )


def prepare(clean: bool = False) -> Path:
    if clean and BUNDLE.exists():
        shutil.rmtree(BUNDLE)

    BUNDLE.mkdir(parents=True, exist_ok=True)
    for name in CODE_FILES:
        shutil.copy2(REPO_ROOT / name, BUNDLE / name)

    for name in CODE_DIRS:
        src = REPO_ROOT / name
        if not src.is_dir():
            raise SystemExit(f"Ожидался каталог рантайма: {src}")
        _copytree(src, BUNDLE / name)

    assets_src = REPO_ROOT / "assets"
    if not assets_src.is_dir():
        raise SystemExit(f"Ожидался каталог ассетов: {assets_src}")
    assets_dst = BUNDLE / "assets"
    for child in sorted(assets_src.iterdir()):
        if child.is_dir() and child.name in ASSET_EXCLUDE_DIRS:
            continue
        if child.is_dir():
            _copytree(child, assets_dst / child.name)
        else:
            shutil.copy2(child, assets_dst / child.name)

    # Контроль: рантайм-ассеты обязаны попасть в бандл.
    required = ("fonts", "audio", "game_ready", "desk_ready", "endings")
    missing = [r for r in required if not (assets_dst / r).is_dir()]
    if missing:
        raise SystemExit(f"В бандле нет обязательных ассетов: {missing}")

    size_mb = sum(f.stat().st_size for f in BUNDLE.rglob("*") if f.is_file()) / 1e6
    print(f"Бандл готов: {BUNDLE} ({size_mb:.1f} МБ)")
    return BUNDLE


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Android bundle preparation")
    parser.add_argument("--clean", action="store_true", help="пересобрать bundle с нуля")
    prepare(clean=parser.parse_args().clean)
