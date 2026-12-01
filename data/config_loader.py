"""Загрузка, глубокое слияние и атомарное сохранение JSON-конфигураций игры."""

import json
import os
from copy import deepcopy
from pathlib import Path
from typing import Any

from core.content.config_defaults import (
    DEFAULT_COURT_RESIDENTS,
    DEFAULT_DESK_LAYOUT,
    DEFAULT_DRAWER_LAYOUT,
    DEFAULT_ENDINGS_CONFIG,
    DEFAULT_GAME_CONFIG,
    DEFAULT_UI_LAYOUT,
    DEFAULT_VILLAGE_MAP,
    DEFAULT_WINDOW_LAYOUT,
)

ASSET_MEDIA_SUBDIRS = (
    "game_ready",
    "game_ready_recolored",
    "clean_photo",
    "raw_photo",
    "desk_ready",
    "props_ready",
    "raw_props",
    "props_cutout",
    "endings",
    "fonts",
)

DESK_PROP_ALIASES: dict[str, tuple[str, ...]] = {
    "desk_bg": ("desk_bg", "desk", "table", "desk_surface"),
    "desk": ("desk", "desk_bg", "table", "desk_surface"),
    "revolver": ("revolver", "gun", "pistol", "nagan"),
    "gun": ("gun", "revolver", "pistol", "nagan"),
    "pistol": ("pistol", "gun", "revolver", "nagan"),
    "notebook": ("notebook", "book", "journal", "notes"),
    "book": ("book", "notebook", "journal", "notes"),
    "map": ("map", "map_final", "village_map"),
    "map_final": ("map_final", "map", "village_map"),
    "phone": ("phone", "telephone", "tel"),
    "bullets": ("bullets", "ammo", "patr", "cartridges"),
    "ammo": ("ammo", "bullets", "patr", "cartridges"),
}

_DESK_CATEGORY_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("desk", ("desk", "table")),
    ("gun", ("gun", "revolver", "pistol", "nagan")),
    ("book", ("book", "notebook", "journal")),
    ("map", ("map",)),
    ("phone", ("phone", "tel")),
    ("bullets", ("bullet", "ammo", "patr")),
)

_ASSET_DIR_CACHE: Path | None = None
_JSON_CACHE: dict[tuple[str, int | None], Any] = {}


def reset_config_cache() -> None:
    """Сбрасывает кэш каталога ассетов и загруженных JSON-конфигов."""
    global _ASSET_DIR_CACHE
    _ASSET_DIR_CACHE = None
    _JSON_CACHE.clear()


def deep_merge(base: Any, override: Any) -> Any:
    """Рекурсивно объединяет override поверх копии base (словари сливаются, остальное заменяется)."""
    if isinstance(base, dict) and isinstance(override, dict):
        result = deepcopy(base)
        for key, val in override.items():
            if key in result and isinstance(result[key], dict) and isinstance(val, dict):
                result[key] = deep_merge(result[key], val)
            else:
                result[key] = deepcopy(val)
        return result
    return deepcopy(override) if override is not None else deepcopy(base)


def get_project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def _score_asset_dir(candidate: Path, preferred: Path) -> int:
    if not candidate.exists() or not candidate.is_dir():
        return -1
    score = 1 if candidate.resolve() == preferred.resolve() else 0
    for sub_name in ASSET_MEDIA_SUBDIRS:
        sub = candidate / sub_name
        if sub.is_dir():
            score += 4
            try:
                if next(sub.iterdir(), None) is not None:
                    score += 25
            except OSError:
                pass
    try:
        json_count = sum(1 for p in candidate.glob("*.json") if p.is_file())
        score += json_count * 2
    except OSError:
        pass
    return score


def get_asset_dir(root_dir: Path | None = None) -> Path:
    global _ASSET_DIR_CACHE

    env_dir = os.environ.get("KOLOBOK_ASSET_DIR")
    use_cache = root_dir is None and not env_dir
    if use_cache and _ASSET_DIR_CACHE is not None:
        return _ASSET_DIR_CACHE

    base = Path(root_dir).resolve() if root_dir is not None else get_project_root().resolve()
    preferred = base / "assets"
    cwd = Path.cwd().resolve()

    search_roots = [base, cwd, base.parent, cwd.parent, base.parent.parent]
    candidates: list[Path] = []
    seen: set[str] = set()
    for sr in search_roots:
        for name in ("assets", "asset"):
            cand = sr / name
            key = str(cand)
            if key not in seen:
                seen.add(key)
                candidates.append(cand)

    best_cand: Path | None = None
    best_score = -1
    for cand in candidates:
        sc = _score_asset_dir(cand, preferred)
        if sc > best_score:
            best_score = sc
            best_cand = cand

    result = best_cand if best_cand is not None else preferred
    if use_cache:
        _ASSET_DIR_CACHE = result
    return result


def resolve_desk_prop_path(
    asset_dir: Path,
    prop_name: str,
    rel_file: str = "",
) -> Path | None:
    """Ищет реальный PNG/изображение предмета стола по явному пути, имени, алиасам и ключевым словам."""
    candidates: list[Path] = []
    if rel_file:
        p = Path(rel_file)
        candidates.append(p if p.is_absolute() else (asset_dir / p))
        if len(p.parts) == 1:
            candidates.append(asset_dir / "desk_ready" / p.name)
            candidates.append(asset_dir / "props_cutout" / p.name)

    low = prop_name.lower()
    stems: list[str] = [prop_name]
    for alias in DESK_PROP_ALIASES.get(low, ()):
        if alias not in stems:
            stems.append(alias)

    for folder in ("desk_ready", "props_cutout", "props_ready"):
        for st in stems:
            candidates.append(asset_dir / folder / f"{st}.png")

    for cand in candidates:
        if cand.exists() and cand.is_file():
            return cand

    matched_kws: tuple[str, ...] = ()
    for _, kws in _DESK_CATEGORY_KEYWORDS:
        if any(kw in low for kw in kws):
            matched_kws = kws
            break
    if matched_kws:
        for folder in ("desk_ready", "props_cutout"):
            d = asset_dir / folder
            if d.is_dir():
                for png in sorted(d.glob("*.png")):
                    stem_l = png.stem.lower()
                    if any(kw in stem_l for kw in matched_kws):
                        return png
    return None


def normalize_desk_layout_dict(loaded: dict[str, Any] | None) -> dict[str, Any]:
    """Сохраняет пользовательский список предметов стола без подмешивания чужих квадратов из DEFAULT_DESK_LAYOUT."""
    if not isinstance(loaded, dict):
        return deepcopy(DEFAULT_DESK_LAYOUT)
    prop_keys = [k for k, v in loaded.items() if not str(k).startswith("_") and isinstance(v, dict)]
    if not prop_keys:
        merged = deepcopy(DEFAULT_DESK_LAYOUT)
        if isinstance(loaded.get("_meta"), dict):
            merged["_meta"] = deep_merge(DEFAULT_DESK_LAYOUT["_meta"], loaded["_meta"])
        return merged

    out: dict[str, Any] = {}
    for k, v in loaded.items():
        if k == "_meta":
            continue
        out[k] = deepcopy(v)
    out["_meta"] = deep_merge(
        DEFAULT_DESK_LAYOUT.get("_meta", {}),
        loaded.get("_meta") if isinstance(loaded.get("_meta"), dict) else {},
    )
    return out


def _cached_json(path: Path, producer) -> Any:
    try:
        mtime: int | None = path.stat().st_mtime_ns
    except OSError:
        mtime = None
    cache_key = (str(path), mtime)
    cached = _JSON_CACHE.get(cache_key)
    if cached is not None:
        return deepcopy(cached)
    result = producer()
    _JSON_CACHE[cache_key] = result
    return deepcopy(result)


def load_json_with_defaults(
    filename: str,
    defaults: Any,
    *,
    root_dir: Path | None = None,
    asset_dir: Path | None = None,
) -> Any:
    """Читает JSON из папки assets и дополняет отсутствующие ключи из defaults (с кэшем по mtime)."""
    target_dir = asset_dir if asset_dir is not None else get_asset_dir(root_dir)
    path = target_dir / filename

    def _produce() -> Any:
        if not path.exists():
            return deepcopy(defaults)
        try:
            with open(path, encoding="utf-8") as f:
                loaded = json.load(f)
        except Exception:
            return deepcopy(defaults)
        if loaded is None:
            return deepcopy(defaults)
        if isinstance(defaults, dict) and isinstance(loaded, dict):
            return deep_merge(defaults, loaded)
        return loaded

    return _cached_json(path, _produce)


def save_json_atomic(
    filename: str,
    data: Any,
    *,
    root_dir: Path | None = None,
    asset_dir: Path | None = None,
) -> Path:
    """Атомарно записывает JSON в папку assets."""
    target_dir = asset_dir if asset_dir is not None else get_asset_dir(root_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    path = target_dir / filename
    tmp_path = path.with_suffix(path.suffix + ".tmp")
    with open(tmp_path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp_path.replace(path)
    return path


def get_game_config(root_dir: Path | None = None) -> dict[str, Any]:
    return load_json_with_defaults("game_config.json", DEFAULT_GAME_CONFIG, root_dir=root_dir)


def get_ui_layout(root_dir: Path | None = None) -> dict[str, Any]:
    return load_json_with_defaults("ui_layout.json", DEFAULT_UI_LAYOUT, root_dir=root_dir)


def get_ui_layout_section(section: str, root_dir: Path | None = None) -> dict[str, Any]:
    layout = get_ui_layout(root_dir=root_dir)
    sec = layout.get(section)
    if isinstance(sec, dict):
        return sec
    default_sec = DEFAULT_UI_LAYOUT.get(section, {})
    return deepcopy(default_sec) if isinstance(default_sec, dict) else {}


def get_window_layout(root_dir: Path | None = None) -> dict[str, Any]:
    return load_json_with_defaults("window_layout.json", DEFAULT_WINDOW_LAYOUT, root_dir=root_dir)


def get_desk_layout(root_dir: Path | None = None) -> dict[str, Any]:
    target_dir = get_asset_dir(root_dir)
    path = target_dir / "desk_layout.json"

    def _produce() -> Any:
        if not path.exists():
            return deepcopy(DEFAULT_DESK_LAYOUT)
        try:
            with open(path, encoding="utf-8") as f:
                loaded = json.load(f)
        except Exception:
            return deepcopy(DEFAULT_DESK_LAYOUT)
        return normalize_desk_layout_dict(loaded)

    return _cached_json(path, _produce)


def get_drawer_layout(root_dir: Path | None = None) -> dict[str, Any]:
    return load_json_with_defaults("drawer_layout.json", DEFAULT_DRAWER_LAYOUT, root_dir=root_dir)


def get_court_layout(root_dir: Path | None = None) -> dict[str, Any]:
    return load_json_with_defaults("court_layout.json", DEFAULT_COURT_RESIDENTS, root_dir=root_dir)


def get_village_map(root_dir: Path | None = None) -> dict[str, Any]:
    data = load_json_with_defaults("village_map.json", DEFAULT_VILLAGE_MAP, root_dir=root_dir)
    if not data.get("objects"):
        data["objects"] = deepcopy(DEFAULT_VILLAGE_MAP["objects"])
    return data


def get_endings_config(root_dir: Path | None = None) -> dict[str, Any]:
    return load_json_with_defaults("endings_config.json", DEFAULT_ENDINGS_CONFIG, root_dir=root_dir)


def ensure_default_configs(
    root_dir: Path | None = None, overwrite: bool = False
) -> dict[str, Path]:
    """Создаёт отсутствующие JSON-конфиги в assets/ на основе значений по умолчанию."""
    target_dir = get_asset_dir(root_dir)
    mapping = {
        "game_config.json": DEFAULT_GAME_CONFIG,
        "window_layout.json": DEFAULT_WINDOW_LAYOUT,
        "desk_layout.json": DEFAULT_DESK_LAYOUT,
        "drawer_layout.json": DEFAULT_DRAWER_LAYOUT,
        "court_layout.json": DEFAULT_COURT_RESIDENTS,
        "village_map.json": DEFAULT_VILLAGE_MAP,
        "ui_layout.json": DEFAULT_UI_LAYOUT,
        "endings_config.json": DEFAULT_ENDINGS_CONFIG,
    }
    written: dict[str, Path] = {}
    for fname, payload in mapping.items():
        p = target_dir / fname
        if overwrite or not p.exists():
            written[fname] = save_json_atomic(fname, payload, asset_dir=target_dir)
    return written


from core import config_access

config_access.register_providers(
    game_config=get_game_config,
    endings_config=get_endings_config,
    project_root=get_project_root,
)
