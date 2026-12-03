from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageEnhance
import mediapipe as mp
from mediapipe.tasks import python
from mediapipe.tasks.python import vision

BASE_DIR = Path(__file__).resolve().parent
# Модель ищем рядом с dev_tools/ и в корне репозитория.
def _find_landmarker_model() -> Path:
    for cand in (BASE_DIR / "face_landmarker.task", BASE_DIR.parent / "face_landmarker.task", Path.cwd() / "face_landmarker.task"):
        if cand.exists():
            return cand
    return BASE_DIR / "face_landmarker.task"

MODEL_PATH = _find_landmarker_model()
_DETECTOR = None

ROOM_PALETTES = {
    "Настольная лампа (Тёплый)": (1.08, 0.95, 0.78),
    "Нуарный кабинет (Ч/Б)": (1.00, 1.00, 1.00),
    "Пасмурное окно (Холодный)": (0.86, 0.96, 1.10),
    "Старое досье (Сепия)": (1.14, 0.94, 0.70),
    "Камера / Архив (Зелёный)": (0.82, 1.05, 0.62),
}

def get_detector():
    global _DETECTOR
    if _DETECTOR is None and MODEL_PATH.exists():
        model_bytes = MODEL_PATH.read_bytes()
        base_options = python.BaseOptions(model_asset_buffer=model_bytes)
        options = vision.FaceLandmarkerOptions(
            base_options=base_options,
            running_mode=vision.RunningMode.IMAGE,
            num_faces=1
        )
        _DETECTOR = vision.FaceLandmarker.create_from_options(options)
    return _DETECTOR

def detect_landmarks_live(img_bgra):
    detector = get_detector()
    if detector is None:
        return []
    h, w = img_bgra.shape[:2]
    rgb = cv2.cvtColor(img_bgra[:, :, :3], cv2.COLOR_BGR2RGB)
    mp_image = mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb)
    res = detector.detect(mp_image)
    if not res.face_landmarks:
        return []
    first_face = next(iter(res.face_landmarks))
    return [[int(lm.x * w), int(lm.y * h)] for lm in first_face]

def build_smooth_field(h, w, strokes, grid_step=6):
    gh = max(4, h // grid_step)
    gw = max(4, w // grid_step)
    gy, gx = np.mgrid[0:gh, 0:gw].astype(np.float32)
    px = gx * (w / max(1, gw - 1))
    py = gy * (h / max(1, gh - 1))

    disp_x = np.zeros_like(px)
    disp_y = np.zeros_like(py)

    for st in strokes:
        cx, cy = st["center"]
        rad = max(8.0, float(st["radius"]))
        mode = st["mode"]
        strength = float(st["strength"])
        sx, sy = st.get("shift", (0.0, 0.0))

        dx = (px + disp_x) - cx
        dy = (py + disp_y) - cy
        dist = np.sqrt(dx * dx + dy * dy)
        mask = dist < rad
        if not np.any(mask):
            continue

        t = dist[mask] / rad
        falloff = 0.5 * (1.0 + np.cos(np.pi * t))

        if mode == "move":
            disp_x[mask] -= sx * falloff * strength
            disp_y[mask] -= sy * falloff * strength
        elif mode == "bulge":
            factor = -strength * falloff
            disp_x[mask] += dx[mask] * factor
            disp_y[mask] += dy[mask] * factor
        elif mode == "pinch":
            factor = strength * falloff
            disp_x[mask] += dx[mask] * factor
            disp_y[mask] += dy[mask] * factor

    full_dx = cv2.resize(disp_x, (w, h), interpolation=cv2.INTER_CUBIC)
    full_dy = cv2.resize(disp_y, (w, h), interpolation=cv2.INTER_CUBIC)

    base_y, base_x = np.mgrid[0:h, 0:w].astype(np.float32)
    return base_x + full_dx, base_y + full_dy
def collect_param_strokes(landmarks, params):
    if not landmarks or len(landmarks) < 468:
        return []

    pts = {i: np.array(pt, dtype=np.float32) for i, pt in enumerate(landmarks)}
    pt_cheek_l, pt_cheek_r = pts.get(234), pts.get(454)
    pt_hollow_l, pt_hollow_r = pts.get(205), pts.get(425)
    pt_eye_out_l, pt_eye_out_r = pts.get(33), pts.get(263)
    pt_eye_in_l, pt_eye_in_r = pts.get(133), pts.get(362)
    pt_eye_l = pts.get(468) if 468 in pts else pts.get(159)
    pt_eye_r = pts.get(473) if 473 in pts else pts.get(386)
    pt_brow_l, pt_brow_r = pts.get(105), pts.get(334)
    pt_brow_in_l, pt_brow_in_r = pts.get(55), pts.get(285)
    pt_nose_l, pt_nose_r = pts.get(129), pts.get(358)
    pt_nose_tip = pts.get(1)
    pt_mouth_l, pt_mouth_r = pts.get(61), pts.get(291)
    pt_mouth_c = pts.get(13)
    pt_chin = pts.get(152)
    pt_jaw_l, pt_jaw_r = pts.get(148), pts.get(377)
    pt_forehead_l, pt_forehead_r = pts.get(21), pts.get(251)
    pt_crown = pts.get(10)

    face_w = float(np.linalg.norm(pt_cheek_l - pt_cheek_r))
    eye_dist = float(np.linalg.norm(pt_eye_in_l - pt_eye_in_r))
    eye_r = max(14.0, eye_dist * 0.62)
    mouth_r = max(18.0, face_w * 0.36)
    strokes = []

    def add_move(pt, rad, sx, sy):
        if pt is not None and (abs(sx) > 0.2 or abs(sy) > 0.2):
            strokes.append({"center": pt, "radius": rad, "mode": "move", "strength": 1.0, "shift": (sx, sy)})

    def add_bulge(pt, rad, val):
        if pt is not None and abs(val) > 0.01:
            strokes.append({"center": pt, "radius": rad, "mode": "bulge", "strength": val * 0.65})

    fasym = params.get("face_asym", 0.0)
    add_move(pt_cheek_l, face_w * 0.75, 0, -face_w * 0.30 * fasym)
    add_move(pt_cheek_r, face_w * 0.75, 0, face_w * 0.30 * fasym)

    stretch = params.get("skull_stretch", 0.0)
    if pt_crown is not None:
        top_skull = pt_crown - np.array([0.0, face_w * 0.35], dtype=np.float32)
        add_move(top_skull, face_w * 0.65, 0, -face_w * 0.42 * stretch)
    add_move(pt_chin, face_w * 0.68, 0, face_w * 0.42 * stretch)

    crown_lift = params.get("crown_lift", 0.0)
    if pt_crown is not None and abs(crown_lift) > 0.01:
        hair_anchor = pt_crown - np.array([0.0, face_w * 0.38], dtype=np.float32)
        add_move(hair_anchor, face_w * 0.58, 0, -face_w * 0.48 * crown_lift)

    eshift = params.get("eye_shift", 0.0)
    add_move(pt_eye_l, eye_r * 1.6, face_w * 0.25 * eshift, 0)
    add_move(pt_eye_r, eye_r * 1.6, -face_w * 0.25 * eshift, 0)

    ey = params.get("eye_y", 0.0)
    add_move(pt_eye_l, eye_r * 1.6, 0, -face_w * 0.24 * ey)
    add_move(pt_eye_r, eye_r * 1.6, 0, -face_w * 0.24 * ey)

    eslant = params.get("eye_slant", 0.0)
    add_move(pt_eye_out_l, eye_r * 1.0, 0, -eye_r * 0.85 * eslant)
    add_move(pt_eye_out_r, eye_r * 1.0, 0, -eye_r * 0.85 * eslant)

    add_bulge(pt_eye_l, eye_r, params.get("left_eye_size", 0.0))
    add_bulge(pt_eye_r, eye_r, params.get("right_eye_size", 0.0))
    add_bulge(pt_eye_l, eye_r * 0.52, params.get("pupil_size", 0.0))
    add_bulge(pt_eye_r, eye_r * 0.52, params.get("pupil_size", 0.0))

    brow = params.get("brow_y", 0.0)
    add_move(pt_brow_l, eye_r * 1.5, 0, -face_w * 0.22 * brow)
    add_move(pt_brow_r, eye_r * 1.5, 0, -face_w * 0.22 * brow)

    bpinch = params.get("brow_pinch", 0.0)
    add_move(pt_brow_in_l, eye_r * 1.3, eye_r * 0.85 * bpinch, eye_r * 0.65 * bpinch)
    add_move(pt_brow_in_r, eye_r * 1.3, -eye_r * 0.85 * bpinch, eye_r * 0.65 * bpinch)

    nw = params.get("nose_width", 0.0)
    add_move(pt_nose_l, mouth_r * 0.9, -face_w * 0.20 * nw, 0)
    add_move(pt_nose_r, mouth_r * 0.9, face_w * 0.20 * nw, 0)
    add_move(pt_nose_tip, mouth_r * 1.0, 0, face_w * 0.28 * params.get("nose_len", 0.0))

    mw = params.get("mouth_width", 0.0)
    mc = params.get("mouth_curve", 0.0)
    masym = params.get("mouth_asym", 0.0)
    add_move(pt_mouth_l, mouth_r, -face_w * 0.32 * mw, -face_w * 0.28 * (mc + masym))
    add_move(pt_mouth_r, mouth_r, face_w * 0.32 * mw, -face_w * 0.28 * (mc - masym))
    add_bulge(pt_mouth_c, mouth_r * 1.25, params.get("mouth_size", 0.0))

    hollow = params.get("hollow_cheeks", 0.0)
    add_move(pt_hollow_l, face_w * 0.38, face_w * 0.24 * hollow, 0)
    add_move(pt_hollow_r, face_w * 0.38, -face_w * 0.24 * hollow, 0)

    add_move(pt_chin, face_w * 0.55, 0, face_w * 0.50 * params.get("jaw_pull", 0.0))

    cpoint = params.get("chin_point", 0.0)
    add_move(pt_jaw_l, face_w * 0.42, face_w * 0.28 * cpoint, 0)
    add_move(pt_jaw_r, face_w * 0.42, -face_w * 0.28 * cpoint, 0)

    cheek = params.get("cheek_width", 0.0)
    add_move(pt_cheek_l, face_w * 0.58, -face_w * 0.34 * cheek, 0)
    add_move(pt_cheek_r, face_w * 0.58, face_w * 0.34 * cheek, 0)

    forehead = params.get("forehead_width", 0.0)
    if pt_forehead_l is not None and pt_forehead_r is not None:
        fh_l = pt_forehead_l - np.array([0.0, face_w * 0.18], dtype=np.float32)
        fh_r = pt_forehead_r - np.array([0.0, face_w * 0.18], dtype=np.float32)
        add_move(fh_l, face_w * 0.48, -face_w * 0.34 * forehead, 0)
        add_move(fh_r, face_w * 0.48, face_w * 0.34 * forehead, 0)
    if pt_chin is not None:
        cx_chin, cy_chin = pt_chin
        neck_w = params.get("neck_width", 0.0)
        add_move(np.array([cx_chin - face_w * 0.25, cy_chin + face_w * 0.45]), face_w * 0.48, -face_w * 0.26 * neck_w, 0)
        add_move(np.array([cx_chin + face_w * 0.25, cy_chin + face_w * 0.45]), face_w * 0.48, face_w * 0.26 * neck_w, 0)

        sh_w = params.get("shoulder_width", 0.0)
        add_move(np.array([cx_chin - face_w * 0.75, cy_chin + face_w * 0.85]), face_w * 0.75, -face_w * 0.42 * sh_w, 0)
        add_move(np.array([cx_chin + face_w * 0.75, cy_chin + face_w * 0.85]), face_w * 0.75, face_w * 0.42 * sh_w, 0)

    return strokes

def draw_nerd_glasses(img_bgra, landmarks, params):
    if not landmarks or len(landmarks) < 468:
        return img_bgra
    pts = {i: np.array(pt, dtype=np.float32) for i, pt in enumerate(landmarks)}
    p_l = pts.get(468) if 468 in pts else pts.get(159)
    p_r = pts.get(473) if 473 in pts else pts.get(386)
    p_cheek_l, p_cheek_r = pts.get(234), pts.get(454)
    if p_l is None or p_r is None or p_cheek_l is None or p_cheek_r is None:
        return img_bgra

    face_w = float(np.linalg.norm(p_cheek_l - p_cheek_r))
    eshift = params.get("eye_shift", 0.0)
    ey = params.get("eye_y", 0.0)
    dx_eye = face_w * 0.25 * eshift
    dy_eye = -face_w * 0.24 * ey

    lx_f, ly_f = p_l
    rx_f, ry_f = p_r
    lx, ly = int(lx_f - dx_eye), int(ly_f - dy_eye)
    rx, ry = int(rx_f + dx_eye), int(ry_f - dy_eye)

    eye_dist = max(20.0, float(abs(rx - lx)))
    rw = max(16, int(eye_dist * 0.42))
    rh = max(12, int(eye_dist * 0.30))
    thick = max(3, int(eye_dist * 0.065))

    out = img_bgra.copy()
    frame_col = (12, 12, 12, 255)
    lens_tint = (255, 255, 255, 35)

    overlay = out.copy()
    cv2.rectangle(overlay, (lx - rw, ly - rh), (lx + rw, ly + rh), lens_tint, -1)
    cv2.rectangle(overlay, (rx - rw, ry - rh), (rx + rw, ry + rh), lens_tint, -1)
    cv2.addWeighted(overlay, 0.25, out, 0.75, 0, out)

    cv2.rectangle(out, (lx - rw, ly - rh), (lx + rw, ly + rh), frame_col, thick)
    cv2.rectangle(out, (rx - rw, ry - rh), (rx + rw, ry + rh), frame_col, thick)
    bridge_y = int((ly + ry) * 0.5 - rh * 0.25)
    cv2.line(out, (lx + rw, bridge_y), (rx - rw, bridge_y), frame_col, thick)
    cv2.line(out, (lx - rw, bridge_y), (max(0, lx - rw - int(rw * 0.65)), bridge_y + 3), frame_col, max(2, thick - 1))
    cv2.line(out, (rx + rw, bridge_y), (min(out.shape - 1, rx + rw + int(rw * 0.65)), bridge_y + 3), frame_col, max(2, thick - 1))
    return out

def apply_all_morphs_v2(img_bgra, landmarks, params, manual_strokes=None):
    if not landmarks or len(landmarks) < 468:
        landmarks = detect_landmarks_live(img_bgra)

    strokes = collect_param_strokes(landmarks, params)
    if manual_strokes:
        strokes.extend(manual_strokes)

    work = img_bgra
    if strokes:
        h, w = img_bgra.shape[:2]
        map_x, map_y = build_smooth_field(h, w, strokes, grid_step=6)
        work = cv2.remap(img_bgra, map_x, map_y, interpolation=cv2.INTER_LINEAR, borderMode=cv2.BORDER_CONSTANT, borderValue=(0, 0, 0, 0))

    if params.get("glasses", False):
        work = draw_nerd_glasses(work, landmarks, params)

    return work, landmarks

def apply_cabinet_style(img_bgra, params):
    if not params.get("style_on", True):
        return img_bgra

    h, w = img_bgra.shape[:2]
    alpha = img_bgra[:, :, 3]

    rgb = cv2.cvtColor(img_bgra[:, :, :3], cv2.COLOR_BGR2RGB)
    pil_gray = Image.fromarray(rgb).convert("L")

    pil_gray = ImageEnhance.Brightness(pil_gray).enhance(params.get("brightness", 1.0))
    pil_gray = ImageEnhance.Contrast(pil_gray).enhance(params.get("contrast", 2.2))

    arr = np.array(pil_gray, dtype=np.float32) / 255.0

    shadow = params.get("shadow_crush", 1.15)
    if abs(shadow - 1.0) > 0.02:
        arr = np.power(np.clip(arr, 0, 1), shadow)

    vig = params.get("vignette", 0.25)
    if vig > 0.01:
        yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
        nx = (xx / w - 0.5) * 2.0
        ny = (yy / h - 0.42) * 2.0
        rad = np.sqrt(nx * nx + ny * ny)
        vig_mask = np.clip(1.0 - vig * (rad ** 1.8) * 0.55, 0.15, 1.0)
        arr *= vig_mask

    pil_gray = Image.fromarray((np.clip(arr, 0, 1) * 255.0).astype(np.uint8))

    aspect = h / w
    new_w = max(48, int(params.get("pixel_width", 200)))
    new_h = max(48, int(new_w * aspect))
    small = pil_gray.resize((new_w, new_h), Image.Resampling.BILINEAR)
    small_alpha = Image.fromarray(alpha).resize((new_w, new_h), Image.Resampling.NEAREST)

    noise = params.get("noise", 0.12)
    if noise > 0:
        s_arr = np.array(small, dtype=np.float32)
        rng = np.random.default_rng(42)
        s_arr += rng.normal(0, noise * 32.0, s_arr.shape)
        small = Image.fromarray(np.clip(s_arr, 0, 255).astype(np.uint8))

    colors = max(2, int(params.get("dither_colors", 5)))
    dithered = small.convert("P", palette=Image.Palette.ADAPTIVE, colors=colors).convert("RGB")
    dithered = dithered.resize((w, h), Image.Resampling.NEAREST)
    final_alpha = small_alpha.resize((w, h), Image.Resampling.NEAREST)

    res_arr = np.array(dithered, dtype=np.float32)
    pal_name = params.get("palette", "Настольная лампа (Тёплый)")
    r_mul, g_mul, b_mul = ROOM_PALETTES.get(pal_name, (1.0, 1.0, 1.0))

    res_arr[:, :, 0] = np.clip(res_arr[:, :, 0] * r_mul, 0, 255)
    res_arr[:, :, 1] = np.clip(res_arr[:, :, 1] * g_mul, 0, 255)
    res_arr[:, :, 2] = np.clip(res_arr[:, :, 2] * b_mul, 0, 255)

    res_bgr = cv2.cvtColor(res_arr.astype(np.uint8), cv2.COLOR_RGB2BGR)

    if params.get("scanlines", False):
        res_bgr[::3, :, :] = (res_bgr[::3, :, :] * 0.72).astype(np.uint8)

    return np.dstack([res_bgr, np.array(final_alpha)])
