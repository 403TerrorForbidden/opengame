"""Единая точка разрешения путей к проекту, assets/, JSON-конфигов и процедурных заглушек для dev_tools."""

from __future__ import annotations

from copy import deepcopy
import json
from pathlib import Path
import sys
from typing import Any, Optional

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def ensure_project_on_path() -> Path:
    root_str = str(PROJECT_ROOT)
    if root_str not in sys.path:
        sys.path.insert(0, root_str)
    return PROJECT_ROOT


ensure_project_on_path()

from data.config_loader import (  # noqa: E402
    deep_merge,
    get_asset_dir,
    normalize_desk_layout_dict,
    resolve_desk_prop_path,
)


def find_asset_root(root_dir: Optional[Path] = None) -> Path:
    """Возвращает реальную папку ресурсов игры (kolobok_src/assets или внешняя папка с ресурсами)."""
    return get_asset_dir(root_dir)


ASSET_DIR = find_asset_root()


def load_json_file(path: Path, defaults: Any = None) -> Any:
    """Читает JSON-файл с глубоким слиянием поверх defaults (если указан dict)."""
    if not path.exists():
        return deepcopy(defaults) if defaults is not None else {}
    try:
        with open(path, "r", encoding="utf-8") as f:
            loaded = json.load(f)
    except Exception:
        return deepcopy(defaults) if defaults is not None else {}
    if loaded is None:
        return deepcopy(defaults) if defaults is not None else {}
    if isinstance(defaults, dict) and isinstance(loaded, dict):
        return deep_merge(defaults, loaded)
    return loaded


def save_json_file_atomic(path: Path, data: Any) -> Path:
    """Атомарно записывает JSON-файл с форматированием UTF-8."""
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    tmp.replace(path)
    return path


def _try_pil():
    try:
        from PIL import Image, ImageDraw
        return Image, ImageDraw
    except ImportError:
        return None, None


def make_fallback_portrait(char_id: str, width: int = 240, height: int = 340):
    """Создаёт условный портрет-силуэт жителя для редакторов при отсутствии PNG на диске."""
    Image, ImageDraw = _try_pil()
    if Image is None:
        return None
    seed = sum(ord(ch) for ch in char_id)
    coat_col = (58 + (seed * 13) % 70, 48 + (seed * 7) % 60, 40 + (seed * 11) % 55, 255)
    skin_col = (212, 184, 152, 255)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    cx = width // 2
    # Плечи и пальто
    draw.polygon(
        [(28, height), (width - 28, height), (cx + 62, 154), (cx - 62, 154)],
        fill=coat_col,
        outline=(24, 18, 14, 255),
    )
    # Воротник
    draw.polygon([(cx - 26, 154), (cx + 26, 154), (cx, 198)], fill=(195, 186, 168, 255))
    # Голова
    draw.ellipse([cx - 42, 46, cx + 42, 148], fill=skin_col, outline=(28, 20, 15, 255), width=3)
    # Шапка / причёска
    draw.pieslice([cx - 46, 36, cx + 46, 98], 180, 360, fill=(46 + seed % 40, 34, 26, 255))
    # Глаза и брови
    draw.ellipse([cx - 22, 88, cx - 10, 96], fill=(28, 22, 18, 255))
    draw.ellipse([cx + 10, 88, cx + 22, 96], fill=(28, 22, 18, 255))
    draw.line([(cx - 14, 122), (cx + 14, 122)], fill=(90, 50, 40, 255), width=3)
    draw.text((14, height - 24), char_id[:16], fill=(242, 226, 186, 255))
    return img


def make_fallback_window_cutout(width: int = 1280, height: int = 720):
    """Создаёт деревянную раму дежурного окошка с прозрачным проёмом в центре."""
    Image, ImageDraw = _try_pil()
    if Image is None:
        return None
    img = Image.new("RGBA", (width, height), (54, 42, 30, 255))
    draw = ImageDraw.Draw(img)
    # Проём окошка в центре
    win_l, win_t, win_r, win_b = 340, 90, width - 340, height - 180
    draw.rectangle([win_l, win_t, win_r, win_b], fill=(0, 0, 0, 0), outline=(28, 20, 14, 255), width=12)
    # Подоконник
    draw.rectangle([win_l - 40, win_b, win_r + 40, win_b + 26], fill=(82, 60, 40, 255), outline=(24, 16, 10, 255), width=3)
    # Вертикальные решётки / стойки переплёта
    draw.line([(win_l + 44, win_t), (win_l + 44, win_b)], fill=(38, 28, 20, 255), width=6)
    draw.line([(win_r - 44, win_t), (win_r - 44, win_b)], fill=(38, 28, 20, 255), width=6)
    return img


def make_fallback_desk_bg(width: int = 1280, height: int = 720):
    """Создаёт текстуру деревянного оперстола с зелёным сукном."""
    Image, ImageDraw = _try_pil()
    if Image is None:
        return None
    img = Image.new("RGBA", (width, height), (62, 42, 26, 255))
    draw = ImageDraw.Draw(img)
    draw.rectangle([48, 48, width - 48, height - 48], fill=(38, 66, 48, 255), outline=(140, 112, 66, 255), width=4)
    return img


def make_fallback_prop(name: str, width: int = 180, height: int = 120):
    """Создаёт условный спрайт предмета на столе, если PNG отсутствует."""
    Image, ImageDraw = _try_pil()
    if Image is None:
        return None
    low = name.lower()
    if "bullet" in low or "ammo" in low or "patr" in low:
        img = Image.new("RGBA", (110, 80), (0, 0, 0, 0))
        d = ImageDraw.Draw(img)
        for i in range(4):
            bx = 16 + i * 20
            d.rectangle([bx, 22, bx + 12, 66], fill=(185, 146, 72, 255), outline=(42, 30, 18, 255), width=2)
            d.polygon([(bx, 22), (bx + 12, 22), (bx + 6, 8)], fill=(120, 120, 128, 255))
        return img
    if "gun" in low or "revolver" in low:
        col = (72, 74, 80, 255)
    elif "map" in low:
        col = (214, 194, 152, 255)
    elif "phone" in low:
        col = (34, 32, 30, 255)
    elif "notebook" in low or "book" in low:
        col = (128, 92, 58, 255)
    else:
        col = (120, 110, 90, 255)
    img = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    d.rectangle([8, 8, width - 8, height - 8], fill=col, outline=(24, 18, 12, 255), width=3)
    d.text((16, height // 2 - 8), name[:16], fill=(242, 228, 192, 255))
    return img


def make_fallback_court_bg(width: int = 1280, height: int = 720):
    """Создаёт деревянную трибуну зала Совета для редактора суда."""
    Image, ImageDraw = _try_pil()
    if Image is None:
        return None
    img = Image.new("RGBA", (width, height), (36, 26, 20, 255))
    d = ImageDraw.Draw(img)
    d.rectangle([0, height - 290, width, height], fill=(56, 40, 28, 255), outline=(146, 114, 68, 255), width=3)
    d.rectangle([0, 72, width, 160], fill=(78, 26, 24, 255))
    return img
