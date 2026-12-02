"""Конфиг постельной сцены (П8) на фоне сеновала.

Файл ``assets/bed_scenes.json`` описывает для каждой жительницы фото головы
(``desk_ready/bed/<char_id>.png``), её позицию/масштаб на фоне сеновала и
параметры покачивания (амплитуда и период по синусоиде). Заполняется
графическим редактором ``dev_tools/bed_scene_editor.py``. Если для жительницы
записи нет (или фото отсутствует) — сцена сеновала идёт по-старому, без
постельной фазы.
"""

from __future__ import annotations

import json
import os
from pathlib import Path

BED_CONFIG_REL = "bed_scenes.json"
BED_IMAGE_DIR = "desk_ready/bed"

BED_DEFAULTS: dict = {
    "x": 640.0,
    "y": 350.0,
    "scale": 1.0,
    "amp": 9.0,
    "period": 0.8,
    "text": "ах ах...",
}


def bed_image_rel_path(char_id: str) -> str:
    return f"{BED_IMAGE_DIR}/{char_id}.png"


def load_bed_config(asset_dir: Path | str) -> dict:
    """Читает bed_scenes.json; при любой ошибке возвращает дефолт без персонажей."""
    path = Path(asset_dir) / BED_CONFIG_REL
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    cfg = dict(BED_DEFAULTS)
    default = data.get("default")
    if isinstance(default, dict):
        for key in BED_DEFAULTS:
            if key in default:
                cfg[key] = default[key]
    characters = data.get("characters")
    cfg["characters"] = dict(characters) if isinstance(characters, dict) else {}
    return cfg


def get_bed_scene(cfg: dict, char_id: str, asset_dir: Path | str | None = None) -> dict | None:
    """Настройки постельной фазы для жительницы или None (фаза пропускается)."""
    if not char_id:
        return None
    entry = cfg.get("characters", {}).get(char_id)
    if not isinstance(entry, dict):
        return None
    scene = {k: v for k, v in cfg.items() if k != "characters"}
    scene.update(entry)
    if asset_dir is not None and not (Path(asset_dir) / bed_image_rel_path(char_id)).exists():
        return None
    return scene


def save_bed_entry(asset_dir: Path | str, char_id: str, entry: dict) -> None:
    """Обновляет запись жительницы в bed_scenes.json (используется dev-редактором)."""
    path = Path(asset_dir) / BED_CONFIG_REL
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except Exception:
        data = {}
    if not isinstance(data, dict):
        data = {}
    characters = data.get("characters")
    if not isinstance(characters, dict):
        characters = {}
    clean = {k: entry[k] for k in ("x", "y", "scale", "amp", "period", "text") if k in entry}
    characters[char_id] = clean
    data["characters"] = characters
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, path)
