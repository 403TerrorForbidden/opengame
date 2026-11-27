import json
import re
from pathlib import Path
import numpy as np

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

# Стандартные коды эмоций базы KDEF (символы на 5-6 позиции, например AM33AFS -> AF)
KDEF_CODES = {
    "NE": "neutral",
    "HA": "happy",
    "SA": "sad",
    "AN": "angry",
    "AF": "afraid",
    "DI": "disgusted",
    "SU": "surprised",
}


def find_clean_dir():
    p = find_asset_root() / "clean_photo"
    return p if p.exists() else None

def detect_from_kdef_name(stem: str):
    """Ищет стандартный код KDEF в имени файла (например, AM33AFS -> AF -> afraid)"""
    upper = stem.upper()
    match = re.match(r"^[AB][FM]\d{2}([A-Z]{2})", upper)
    if match:
        code = match.group(1)
        if code in KDEF_CODES:
            return KDEF_CODES[code]
    return None

def detect_from_landmarks(landmarks):
    """Резервное определение эмоции по 478 точкам MediaPipe, если имя файла не KDEF"""
    if len(landmarks) < 468:
        return "unknown"

    pts = np.array(landmarks, dtype=np.float32)
    face_h = np.linalg.norm(pts[10] - pts[152]) + 1e-5
    face_w = np.linalg.norm(pts[234] - pts[454]) + 1e-5

    # Открытость рта (верхняя губа 13, нижняя 14)
    mouth_open = np.linalg.norm(pts[13] - pts[14]) / face_h
    # Ширина рта (61 и 291)
    mouth_w = np.linalg.norm(pts[61] - pts[291]) / face_w
    # Изгиб уголков губ относительно центра рта
    corners_y = (pts[61][1] + pts[291][1]) / 2.0
    center_y = (pts[13][1] + pts[14][1]) / 2.0
    smile_lift = (center_y - corners_y) / face_h

    # Высота бровей (105 и 334 относительно глаз 159 и 386)
    brow_dist = ((pts[159][1] - pts[105][1]) + (pts[386][1] - pts[334][1])) / (2.0 * face_h)

    if mouth_open > 0.09 and brow_dist > 0.085:
        return "surprised"
    if smile_lift > 0.015 or mouth_w > 0.44:
        return "happy"
    if brow_dist < 0.062:
        return "angry"
    if smile_lift < -0.025:
        return "sad"
    return "neutral"

def rename_all():
    clean_dir = find_clean_dir()
    if not clean_dir:
        print("❌ Папка clean_photo не найдена!")
        return

    png_files = sorted(clean_dir.rglob("*.png"))
    print(f"🔎 Найдено файлов в clean_photo: {len(png_files)}")

    renamed_count = 0
    for png_path in png_files:
        json_path = png_path.with_suffix(".json")
        stem = png_path.stem

        # Пропускаем, если файл уже назван по эмоции
        if any(stem == emo or stem.startswith(f"{emo}_") for emo in list(KDEF_CODES.values()) + ["unknown"]):
            continue

        # 1. Пробуем достать эмоцию из кода KDEF
        emotion = detect_from_kdef_name(stem)

        # 2. Если не KDEF — вычисляем по 478 точкам из JSON
        if not emotion and json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                landmarks = json.load(f).get("landmarks", [])
            emotion = detect_from_landmarks(landmarks)

        if not emotion:
            emotion = "unknown"

        # Подбираем свободное имя в той же подпапке (например, happy.png или happy_2.png)
        target_png = png_path.parent / f"{emotion}.png"
        counter = 2
        while target_png.exists() and target_png != png_path:
            target_png = png_path.parent / f"{emotion}_{counter}.png"
            counter += 1

        target_json = target_png.with_suffix(".json")

        png_path.rename(target_png)
        if json_path.exists():
            json_path.rename(target_json)

        print(f"  {png_path.parent.name}/{png_path.name}  -->  {target_png.name}")
        renamed_count += 1

    print(f"✅ Готово! Переименовано пар файлов: {renamed_count}")

if __name__ == "__main__":
    rename_all()
