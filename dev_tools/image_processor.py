"""Headless-безопасный движок обработки изображений для концовок и сцен игры (PIL + опц. numpy)."""

from __future__ import annotations

from dataclasses import asdict, dataclass
import math
from pathlib import Path
import random
from typing import Any, Dict, List, Optional, Tuple

try:
    from dev_tools._common import find_asset_root, load_json_file, save_json_file_atomic
except ImportError:
    from _common import find_asset_root, load_json_file, save_json_file_atomic

from core.content.config_defaults import DEFAULT_ENDINGS_CONFIG

ASPECT_PRESETS: Dict[str, Optional[Tuple[int, int]]] = {
    "ending_archive": (918, 582),  # 306:194 * 3 — пропорция photo_frame на экране концовки
    "fullscreen": (1280, 720),     # 16:9 для полноэкранных сцен (intro / court / raid / hayloft)
    "square": (640, 640),          # 1:1
    "free": None,
}

PALETTE_PRESETS: Dict[str, Dict[str, Any]] = {
    "original": {"label": "Оригинал (без тонировки)", "dark": (0, 0, 0), "light": (255, 255, 255), "mix": 0.0},
    "sepia": {"label": "Советский архив (Сепия)", "dark": (26, 16, 10), "light": (236, 212, 166), "mix": 0.85},
    "lamp": {"label": "Настольная лампа 1986", "dark": (18, 12, 8), "light": (235, 200, 145), "mix": 0.90},
    "dossier": {"label": "Ч/Б фотоплёнка «Свема»", "dark": (16, 16, 18), "light": (228, 224, 214), "mix": 0.95},
    "noir": {"label": "Жёсткий нуар", "dark": (10, 10, 12), "light": (240, 240, 240), "mix": 1.0},
    "night_hayloft": {"label": "Ночной сеновал (синева)", "dark": (12, 18, 28), "light": (176, 198, 214), "mix": 0.90},
    "blood_moon": {"label": "Печь Первого Хлеба (багрец)", "dark": (24, 8, 8), "light": (228, 148, 112), "mix": 0.85},
}


def _build_image_slots() -> List[Dict[str, Any]]:
    slots: List[Dict[str, Any]] = []
    for code, edef in DEFAULT_ENDINGS_CONFIG["endings"].items():
        first_rel = next(iter(edef.get("image_files", [])), f"endings/{code}.png")
        slots.append(
            {
                "slot_id": f"ending:{code}",
                "category": "ending",
                "ending_code": code,
                "label": f"[Концовка] {edef.get('title', code)}",
                "rel_path": first_rel,
                "default_aspect": "ending_archive",
                "target_size": (918, 582),
            }
        )
    scene_defs = (
        ("scene:intro_1", "[Сцена] Вступление — кадр 1 (Шоссе в тайгу)", "desk_ready/intro_1.png"),
        ("scene:intro_2", "[Сцена] Вступление — кадр 2 (Совхоз Заря-12)", "desk_ready/intro_2.png"),
        ("scene:intro_3", "[Сцена] Вступление — кадр 3 (Опустевшая дежурка)", "desk_ready/intro_3.png"),
        ("scene:intro_4", "[Сцена] Вступление — кадр 4 (Записка Громова)", "desk_ready/intro_4.png"),
        ("scene:court_bg", "[Сцена] Зал Совета (трибуна)", "desk_ready/court_bg.png"),
        ("scene:hayloft_bg", "[Сцена] Ночной сеновал", "desk_ready/hayloft_bg.png"),
        ("scene:raid_bg", "[Сцена] Подготовка к рейду", "desk_ready/raid_bg.png"),
        ("scene:raid_mill", "[Сцена] Мельница и тайная печь", "desk_ready/raid_mill.png"),
    )
    for sid, lbl, rel in scene_defs:
        slots.append(
            {
                "slot_id": sid,
                "category": "scene",
                "ending_code": None,
                "label": lbl,
                "rel_path": rel,
                "default_aspect": "fullscreen",
                "target_size": (1280, 720),
            }
        )
    return slots


IMAGE_SLOTS: List[Dict[str, Any]] = _build_image_slots()


def get_slot_by_id(slot_id: str) -> Optional[Dict[str, Any]]:
    for slot in IMAGE_SLOTS:
        if slot["slot_id"] == slot_id:
            return slot
    return None


@dataclass
class ImageEditParams:
    zoom: float = 1.0
    pan_x: float = 0.0
    pan_y: float = 0.0
    aspect_mode: str = "ending_archive"
    palette: str = "sepia"
    brightness: float = 1.0
    contrast: float = 1.25
    sharpness: float = 1.1
    colors: int = 0
    pixel_width: int = 0
    scanlines: bool = False
    vignette: float = 0.25
    grain: float = 0.10
    archive_border: bool = True
    flip_x: bool = False
    rotate_deg: int = 0

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)


def compute_crop_box(
    img_w: int,
    img_h: int,
    target_ratio: Optional[float],
    zoom: float = 1.0,
    pan_x: float = 0.0,
    pan_y: float = 0.0,
) -> Tuple[int, int, int, int]:
    """Вычисляет целочисленный прямоугольник кадрирования (left, top, right, bottom) без выхода за границы."""
    w = max(1, int(img_w))
    h = max(1, int(img_h))
    z = max(1.0, float(zoom))
    px = max(-1.0, min(1.0, float(pan_x)))
    py = max(-1.0, min(1.0, float(pan_y)))

    if target_ratio is None or target_ratio <= 0:
        crop_w = w / z
        crop_h = h / z
    else:
        src_ratio = w / float(h)
        if src_ratio >= target_ratio:
            base_h = float(h)
            base_w = base_h * target_ratio
        else:
            base_w = float(w)
            base_h = base_w / target_ratio
        crop_w = base_w / z
        crop_h = base_h / z

    crop_w = max(1.0, min(float(w), crop_w))
    crop_h = max(1.0, min(float(h), crop_h))

    max_dx = max(0.0, (w - crop_w) * 0.5)
    max_dy = max(0.0, (h - crop_h) * 0.5)

    cx = (w * 0.5) + px * max_dx
    cy = (h * 0.5) + py * max_dy

    left = int(round(max(0.0, min(w - crop_w, cx - crop_w * 0.5))))
    top = int(round(max(0.0, min(h - crop_h, cy - crop_h * 0.5))))
    right = int(round(min(float(w), left + crop_w)))
    bottom = int(round(min(float(h), top + crop_h)))
    if right <= left:
        right = min(w, left + 1)
    if bottom <= top:
        bottom = min(h, top + 1)
    return left, top, right, bottom


def load_endings_metadata(path: Optional[Path] = None) -> Dict[str, Any]:
    target = path or (find_asset_root() / "endings_config.json")
    return load_json_file(target, DEFAULT_ENDINGS_CONFIG)


def update_ending_metadata(
    ending_code: str,
    title: Optional[str] = None,
    image_caption: Optional[str] = None,
    primary_image: Optional[str] = None,
    path: Optional[Path] = None,
) -> Dict[str, Any]:
    """Обновляет title / image_caption / image_files[0] для выбранной концовки в endings_config.json."""
    target = path or (find_asset_root() / "endings_config.json")
    cfg = load_endings_metadata(target)
    endings = cfg.setdefault("endings", {})
    entry = endings.setdefault(ending_code, {})
    if title is not None and title.strip():
        entry["title"] = title.strip()
    if image_caption is not None:
        entry["image_caption"] = image_caption.strip()
    if primary_image is not None and primary_image.strip():
        imgs = [p for p in entry.get("image_files", []) if p != primary_image]
        entry["image_files"] = [primary_image] + imgs
    save_json_file_atomic(target, cfg)
    return cfg


def process_image(
    src_img: Any,
    params: ImageEditParams,
    target_size: Optional[Tuple[int, int]] = None,
):
    """Применяет кадрирование, тонировку, зернистость, виньетку, сканлайны и архивную рамку."""
    from PIL import Image, ImageDraw, ImageEnhance, ImageOps

    img = src_img.convert("RGB")
    if params.flip_x:
        img = ImageOps.mirror(img)
    if params.rotate_deg % 360 != 0:
        img = img.rotate(params.rotate_deg % 360, expand=True)

    preset_size = ASPECT_PRESETS.get(params.aspect_mode)
    effective_target = target_size or preset_size
    ratio: Optional[float] = None
    if preset_size is not None:
        ratio = preset_size[0] / float(preset_size[1])
    elif effective_target is not None:
        ratio = effective_target[0] / float(effective_target[1])

    box = compute_crop_box(img.width, img.height, ratio, params.zoom, params.pan_x, params.pan_y)
    img = img.crop(box)

    if effective_target is not None:
        img = img.resize(effective_target, Image.Resampling.LANCZOS)

    # Пикселизация (если включена)
    if params.pixel_width and params.pixel_width >= 64 and params.pixel_width < img.width:
        pw = int(params.pixel_width)
        ph = max(48, int(pw * img.height / max(1, img.width)))
        small = img.resize((pw, ph), Image.Resampling.BILINEAR)
        img = small.resize(img.size, Image.Resampling.NEAREST)

    # Коррекция яркости / контраста / резкости
    if abs(params.brightness - 1.0) > 0.01:
        img = ImageEnhance.Brightness(img).enhance(params.brightness)
    if abs(params.contrast - 1.0) > 0.01:
        img = ImageEnhance.Contrast(img).enhance(params.contrast)
    if abs(params.sharpness - 1.0) > 0.01:
        img = ImageEnhance.Sharpness(img).enhance(params.sharpness)

    # Палитра и квантование
    pal = PALETTE_PRESETS.get(params.palette, PALETTE_PRESETS["original"])
    mix = float(pal.get("mix", 0.0))
    if mix > 0.01:
        gray = img.convert("L")
        if params.colors and params.colors >= 2:
            gray = gray.convert("P", palette=Image.Palette.ADAPTIVE, colors=int(params.colors)).convert("L")
        toned = ImageOps.colorize(gray, black=pal["dark"], white=pal["light"])
        if mix < 0.99:
            img = Image.blend(img, toned, mix)
        else:
            img = toned
    elif params.colors and params.colors >= 2:
        img = img.convert("P", palette=Image.Palette.ADAPTIVE, colors=int(params.colors)).convert("RGB")

    # Сканлайны, виньетка, зерно плёнки
    try:
        import numpy as np

        arr = np.array(img, dtype=np.float32)
        h, w = arr.shape[:2]
        if params.scanlines:
            arr[::3, :, :] *= 0.80
        if params.vignette > 0.01:
            yy, xx = np.mgrid[0:h, 0:w]
            nx = (xx - w * 0.5) / max(1.0, w * 0.5)
            ny = (yy - h * 0.5) / max(1.0, h * 0.5)
            dist = np.sqrt(nx * nx + ny * ny)
            mask = np.clip(1.0 - (dist ** 1.7) * float(params.vignette) * 0.85, 0.22, 1.0)
            arr *= mask[:, :, None]
        if params.grain > 0.01:
            rng = np.random.default_rng(1986)
            noise = rng.normal(0.0, float(params.grain) * 28.0, size=(h, w, 1))
            arr = np.clip(arr + noise, 0.0, 255.0)
        img = Image.fromarray(arr.astype(np.uint8), mode="RGB")
    except ImportError:
        # Чистый PIL-fallback без numpy
        if params.scanlines:
            overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
            d = ImageDraw.Draw(overlay)
            for y in range(0, img.height, 3):
                d.line([(0, y), (img.width, y)], fill=(0, 0, 0, 48))
            img = Image.alpha_composite(img.convert("RGBA"), overlay).convert("RGB")

    # Архивная фото-рамка по краям
    if params.archive_border:
        d = ImageDraw.Draw(img)
        d.rectangle([0, 0, img.width - 1, img.height - 1], outline=(228, 212, 176), width=5)
        d.rectangle([6, 6, img.width - 7, img.height - 7], outline=(46, 36, 26), width=2)

    return img.convert("RGBA")


SENTINEL_BG = (255, 0, 255)

_REMBG_SESSIONS: Dict[str, Any] = {}


def _get_rembg_session(name: str):
    cached = _REMBG_SESSIONS.get(name)
    if cached is not None:
        return cached or None
    try:
        from rembg import new_session

        session = new_session(name)
        _REMBG_SESSIONS[name] = session
        return session
    except Exception:
        _REMBG_SESSIONS[name] = False
        return None


def _refine_cut_alpha(cut_rgba, src_rgba_pil=None):
    """Чистка альфы — точный порт ``refine_human_alpha`` из dev_tools/1_prepare_clean.py:
    низкий порог 90 (сохраняем края одежды/волос), закрытие мелких дыр MORPH_CLOSE
    9×9 (без «прозрачных пятен» внутри силуэта), только самый крупный связный
    объект (сам человек), лёгкое размытие краёв. ВАЖНО: никакого вычитания цвета
    фона — оно пробивало дырки по коже лица, совпадающей по тону с фоном."""
    import numpy as np
    from PIL import Image, ImageFilter

    arr = np.array(cut_rgba)
    alpha = arr[:, :, 3]

    try:
        import cv2

        _, mask = cv2.threshold(alpha, 90, 255, cv2.THRESH_BINARY)
        kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
        mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)
        num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
        if num_labels > 1:
            largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            mask = np.where(labels == largest, 255, 0).astype(np.uint8)
        mask = cv2.GaussianBlur(mask, (3, 3), 0)
    except ImportError:
        # Pillow-фолбэк без cv2: порог + закрытие дыр Max/Min-фильтрами
        mask_img = Image.fromarray(alpha, mode="L").point(lambda v: 255 if v > 90 else 0)
        mask_img = mask_img.filter(ImageFilter.MaxFilter(9)).filter(ImageFilter.MinFilter(5))
        mask = np.array(mask_img.filter(ImageFilter.GaussianBlur(1.0)), dtype=np.uint8)

    arr[:, :, 3] = mask
    return Image.fromarray(arr, mode="RGBA")


def auto_cutout_background(src_img: Any, tolerance: int = 40, feather: float = 1.2):
    """
    Автовырезание фона как в 1_prepare_clean.py (портреты людей): нейросеть
    rembg (u2net_human_seg, фолбэк u2net) + чистка альфы refine_human_alpha
    (порог 90, закрытие дыр 9×9, крупнейший связный объект). Без rembg —
    фолбэк на заливку от краёв (floodfill).
    Возвращает RGBA; если объект не найден, возвращает источник непрозрачным.
    """
    rgba = src_img.convert("RGBA")
    w, h = rgba.size
    if w < 3 or h < 3:
        return rgba

    for model in ("u2net_human_seg", "u2net"):
        session = _get_rembg_session(model)
        if session is None:
            break
        try:
            from rembg import remove

            cut = remove(rgba, session=session)
            refined = _refine_cut_alpha(cut)
            import numpy as np

            if float(np.array(refined)[:, :, 3].mean()) > 0.02:
                return refined
        except Exception:
            continue

    return _floodfill_cutout(rgba, tolerance, feather)


def _floodfill_cutout(rgba, tolerance: int, feather: float):
    """Фолбэк без rembg: заливка однотонного фона от краёв кадра."""
    from PIL import Image, ImageDraw, ImageFilter

    w, h = rgba.size
    work = rgba.convert("RGB")
    thresh = max(0, int(tolerance))
    seeds = (
        (0, 0), (w - 1, 0), (0, h - 1), (w - 1, h - 1),
        (w // 2, 0), (w // 2, h - 1), (0, h // 2), (w - 1, h // 2),
    )
    for seed in seeds:
        if work.getpixel(seed) != SENTINEL_BG:
            ImageDraw.floodfill(work, seed, SENTINEL_BG, thresh=thresh)

    try:
        import numpy as np

        arr = np.array(work, dtype=np.uint8)
        bg = (
            (arr[:, :, 0] == SENTINEL_BG[0])
            & (arr[:, :, 1] == SENTINEL_BG[1])
            & (arr[:, :, 2] == SENTINEL_BG[2])
        )
        if float(bg.mean()) > 0.985:
            return rgba
        alpha = np.where(bg, 0, 255).astype(np.uint8)
    except ImportError:
        px = work.load()
        removed = 0
        alpha_img = Image.new("L", (w, h), 255)
        apx = alpha_img.load()
        for yy in range(h):
            for xx in range(w):
                if px[xx, yy] == SENTINEL_BG:
                    apx[xx, yy] = 0
                    removed += 1
        if removed > 0.985 * w * h:
            return rgba
        alpha_img = alpha_img.filter(ImageFilter.MinFilter(3)).filter(
            ImageFilter.GaussianBlur(feather)
        )
        rgba.putalpha(alpha_img)
        return rgba

    alpha_img = Image.fromarray(alpha, mode="L")
    alpha_img = alpha_img.filter(ImageFilter.MinFilter(3)).filter(
        ImageFilter.GaussianBlur(max(0.0, float(feather)))
    )
    rgba.putalpha(alpha_img)
    return rgba
def render_ending_dossier_preview(processed_img: Any, title: str, caption: str):
    """Собирает мини-превью карточки концовки (как фото смотрится на бланке постановления)."""
    from PIL import Image, ImageDraw

    w, h = 640, 360
    card = Image.new("RGBA", (w, h), (222, 208, 178, 255))
    d = ImageDraw.Draw(card)
    d.rectangle([10, 10, w - 10, h - 10], outline=(68, 48, 32, 255), width=3)
    d.text((24, 22), "СОВЕРШЕННО СЕКРЕТНО · ДЕЛО №86-З", fill=(140, 32, 24, 255))
    d.text((24, 46), (title or "")[:58], fill=(32, 24, 18, 255))
    d.line([(24, 72), (w - 24, 72)], fill=(96, 74, 52, 255), width=2)

    # Вклейка фото справа (как photo_frame в EndingView)
    fx, fy, fw, fh = 384, 96, 224, 142
    d.rectangle([fx - 4, fy - 4, fx + fw + 4, fy + fh + 4], fill=(42, 34, 26, 255))
    thumb = processed_img.convert("RGBA").resize((fw, fh), Image.Resampling.LANCZOS)
    card.alpha_composite(thumb, (fx, fy))
    d.text((fx, fy + fh + 10), (caption or "")[:34], fill=(64, 50, 38, 255))

    # Имитация строк постановления слева
    for row in range(6):
        ry = 98 + row * 28
        d.line([(24, ry), (354, ry)], fill=(158, 142, 114, 255), width=2)
    return card


def make_sample_scene_image(slot_id: str, width: int = 1024, height: int = 640):
    """Генерирует выразительную заготовку-сцену, если на диске ещё нет PNG для слота."""
    from PIL import Image, ImageDraw

    img = Image.new("RGB", (width, height), (34, 28, 24))
    d = ImageDraw.Draw(img)

    # Небо / лесной фон и силуэт мельницы/изб
    for y in range(height // 2):
        shade = int(24 + 40 * (y / max(1, height // 2)))
        d.line([(0, y), (width, y)], fill=(shade + 12, shade + 6, shade))
    d.rectangle([0, height // 2, width, height], fill=(42, 34, 26))

    # Силуэты ёлок
    rng = random.Random(hash(slot_id) & 0xFFFF)
    for tx in range(20, width, 68):
        th = rng.randint(120, 210)
        by = height // 2 + 12
        d.polygon([(tx - 26, by), (tx + 26, by), (tx, by - th)], fill=(20, 26, 20))

    # Центральный объект: изба / печь / мельница
    cx, cy = width // 2, height // 2 + 20
    if "mill" in slot_id or "ritual" in slot_id or "cult" in slot_id:
        d.polygon([(cx - 80, cy + 90), (cx + 80, cy + 90), (cx + 48, cy - 110), (cx - 48, cy - 110)], fill=(54, 42, 34), outline=(18, 14, 10))
        d.line([(cx - 125, cy - 165), (cx + 125, cy + 5)], fill=(28, 22, 18), width=10)
        d.line([(cx - 125, cy + 5), (cx + 125, cy - 165)], fill=(28, 22, 18), width=10)
        d.ellipse([cx - 26, cy + 28, cx + 26, cy + 84], fill=(220, 108, 38))
    else:
        d.rectangle([cx - 140, cy - 40, cx + 140, cy + 90], fill=(64, 48, 36), outline=(22, 16, 12), width=4)
        d.polygon([(cx - 165, cy - 40), (cx + 165, cy - 40), (cx, cy - 145)], fill=(46, 30, 22))
        d.rectangle([cx - 45, cy - 8, cx - 10, cy + 28], fill=(232, 188, 96))
        d.rectangle([cx + 15, cy - 8, cx + 50, cy + 28], fill=(232, 188, 96))

    d.text((28, height - 42), f"ARCHIVE PREVIEW · {slot_id}", fill=(224, 206, 168))
    return img


def save_to_slot(
    src_img: Any,
    slot_id: str,
    params: Optional[ImageEditParams] = None,
    title: Optional[str] = None,
    image_caption: Optional[str] = None,
    asset_root: Optional[Path] = None,
) -> Path:
    """Сохраняет готовый PNG в слот и обновляет метаданные концовки (если это ending-слот)."""
    slot = get_slot_by_id(slot_id)
    if slot is None:
        raise ValueError(f"Неизвестный slot_id: {slot_id}")

    root = asset_root or find_asset_root()
    out_path = root / slot["rel_path"]
    out_path.parent.mkdir(parents=True, exist_ok=True)

    result_img = process_image(src_img, params, target_size=slot["target_size"]) if params is not None else src_img
    result_img.save(out_path, format="PNG")

    if slot["category"] == "ending" and slot["ending_code"]:
        update_ending_metadata(
            ending_code=slot["ending_code"],
            title=title,
            image_caption=image_caption,
            primary_image=slot["rel_path"],
            path=root / "endings_config.json",
        )
    return out_path
