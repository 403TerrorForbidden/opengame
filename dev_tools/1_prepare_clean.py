import re
from pathlib import Path
import cv2
import numpy as np
from PIL import Image
from rembg import remove, new_session

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

KDEF_CODES = {
    "NE": "neutral",
    "HA": "happy",
    "SA": "sad",
    "AN": "angry",
    "AF": "afraid",
    "DI": "disgusted",
    "SU": "surprised",
}


def find_asset_dir():
    root = find_asset_root()
    return root if (root / "raw_photo").exists() else None

def get_emotion_name(stem: str):
    match = re.match(r"^[AB][FM]\d{2}([A-Z]{2})", stem.upper())
    if match and match.group(1) in KDEF_CODES:
        return KDEF_CODES[match.group(1)]
    return stem

def refine_human_alpha(rgba_pil: Image.Image) -> Image.Image:
    """Убирает полупрозрачный ореол и заполняет случайные дыры внутри тела/одежды"""
    arr = np.array(rgba_pil)
    alpha = arr[:, :, 3]

    # 1. Отсекаем полупрозрачный мусор по краям (пониже порог, чтобы сохранить края одежды)
    _, mask = cv2.threshold(alpha, 90, 255, cv2.THRESH_BINARY)

    # 2. Заполняем мелкие дыры внутри силуэта (одежды)
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (9, 9))
    mask = cv2.morphologyEx(mask, cv2.MORPH_CLOSE, kernel)

    # 3. Оставляем только самый крупный связный объект (самого человека)
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    if num_labels > 1:
        largest_label = 1 + np.argmax(stats[1:, cv2.CC_STAT_AREA])
        mask = np.where(labels == largest_label, 255, 0).astype(np.uint8)

    # 4. Легкое сглаживание краев
    mask = cv2.GaussianBlur(mask, (3, 3), 0)
    arr[:, :, 3] = mask
    return Image.fromarray(arr, mode="RGBA")

def run_clean_bg():
    asset_root = find_asset_dir()
    if not asset_root:
        print("❌ Папка raw_photo не найдена!")
        return

    raw_dir = asset_root / "raw_photo"
    clean_dir = asset_root / "clean_photo"

    print("⏳ Загрузка портретной модели (u2net_human_seg, ~170 МБ)...")
    session = new_session("u2net_human_seg")
    print("✅ Модель u2net_human_seg готова!")

    supported_ext = {".jpg", ".jpeg", ".png", ".bmp", ".webp"}
    files = sorted([p for p in raw_dir.rglob("*") if p.is_file() and p.suffix.lower() in supported_ext])
    print(f"🔎 Найдено исходников: {len(files)}")

    used_paths = set()

    for idx, img_path in enumerate(files, 1):
        folder_name = img_path.parent.name
        emo_name = get_emotion_name(img_path.stem)

        target_dir = clean_dir / folder_name
        target_dir.mkdir(parents=True, exist_ok=True)

        out_path = target_dir / f"{emo_name}.png"
        counter = 2
        while out_path in used_paths:
            out_path = target_dir / f"{emo_name}_{counter}.png"
            counter += 1
        used_paths.add(out_path)

        print(f"[{idx}/{len(files)}] Вырезаем фон: {folder_name}/{img_path.name} -> {out_path.name}")

        pil_img = Image.open(img_path).convert("RGB")
        cutout = remove(pil_img, session=session)
        refined = refine_human_alpha(cutout)
        refined.save(out_path, format="PNG")

    print("🎉 Готово! Все фоны в clean_photo обновлены с сохранением плеч и имен эмоций.")

if __name__ == "__main__":
    run_clean_bg()
