"""
Графический редактор постельной сцены (П8) — «Заря-12».

Полный пайплайн как в редакторе концовок (image_processor): кадрирование,
тонировка, зерно, виньетка, плюс АВТОВЫРЕЗАНИЕ фона и ручная раскладка
головы на фоне сеновала с живой настройкой покачивания.

Результат: ``assets/desk_ready/bed/<char_id>.png`` и запись в ``assets/bed_scenes.json``.
"""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

try:
    from data.bed_scenes import BED_DEFAULTS, bed_image_rel_path, load_bed_config, save_bed_entry
    from core.content.roster_db import ROSTER_BLUEPRINTS
    from dev_tools._common import find_asset_root
    from dev_tools.image_processor import (
        PALETTE_PRESETS,
        ImageEditParams,
        auto_cutout_background,
        compute_crop_box,
        process_image,
    )
except ImportError:
    import sys

    sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
    from _common import find_asset_root
    from image_processor import (
        PALETTE_PRESETS,
        ImageEditParams,
        auto_cutout_background,
        compute_crop_box,
        process_image,
    )

    from data.bed_scenes import BED_DEFAULTS, bed_image_rel_path, load_bed_config, save_bed_entry
    from core.content.roster_db import ROSTER_BLUEPRINTS

BG_GAME_W, BG_GAME_H = 1280, 720
TARGET_SIZE = (420, 420)

try:
    import cv2
    import numpy as np

    try:
        from dev_tools.morph_engine import apply_all_morphs_v2, detect_landmarks_live
    except ImportError:
        from morph_engine import apply_all_morphs_v2, detect_landmarks_live

    FACE_AVAILABLE = True
except ImportError:
    FACE_AVAILABLE = False

FACE_PARAM_DEFS: tuple[tuple[str, str, float, float, float, float], ...] = (
    ("left_eye_size", "Размер левого глаза", -0.85, 0.95, 0.0, 0.02),
    ("right_eye_size", "Размер правого глаза", -0.85, 0.95, 0.0, 0.02),
    ("pupil_size", "Зрачки (в точку / расширить)", -0.95, 0.90, 0.0, 0.02),
    ("eye_shift", "Посадка глаз (свести/развести)", -1.5, 1.5, 0.0, 0.05),
    ("eye_y", "Высота глаз", -1.5, 1.5, 0.0, 0.05),
    ("eye_slant", "Наклон уголков глаз", -1.5, 1.5, 0.0, 0.05),
    ("brow_y", "Высота бровей", -1.5, 1.5, 0.0, 0.05),
    ("brow_pinch", "Сведение бровей к переносице", -1.5, 1.5, 0.0, 0.05),
    ("mouth_width", "Ширина рта", -1.2, 1.6, 0.0, 0.05),
    ("mouth_curve", "Уголки губ (гримаса / улыбка)", -1.5, 1.6, 0.0, 0.05),
    ("mouth_asym", "Перекос улыбки (лево/право)", -1.5, 1.5, 0.0, 0.05),
    ("mouth_size", "Пухлость / размер рта", -0.8, 0.95, 0.0, 0.02),
    ("nose_width", "Ширина крыльев носа", -1.5, 1.5, 0.0, 0.05),
    ("nose_len", "Длина кончика носа", -1.5, 1.5, 0.0, 0.05),
    ("face_asym", "Общий перекос половин лица", -1.5, 1.5, 0.0, 0.05),
    ("crown_lift", "Высота лба / макушки", -0.6, 1.5, 0.0, 0.05),
    ("skull_stretch", "Вытягивание всего черепа", -0.8, 1.5, 0.0, 0.05),
    ("jaw_pull", "Вытягивание подбородка", -0.8, 1.6, 0.0, 0.05),
    ("chin_point", "Заострение челюсти", -1.2, 1.5, 0.0, 0.05),
    ("hollow_cheeks", "Впалые щеки", -1.0, 1.5, 0.0, 0.05),
    ("cheek_width", "Ширина скул", -1.5, 1.5, 0.0, 0.05),
    ("forehead_width", "Ширина лба / висков", -1.5, 1.5, 0.0, 0.05),
    ("neck_width", "Толщина шеи", -1.2, 1.2, 0.0, 0.05),
    ("shoulder_width", "Ширина плеч", -1.2, 1.2, 0.0, 0.05),
)


def _female_roster() -> list[tuple[str, str]]:
    return [(b["char_id"], b.get("name", b["char_id"])) for b in ROSTER_BLUEPRINTS if b.get("gender") == "F"]


class BedSceneEditorApp:
    def __init__(self, root: tk.Tk):
        from PIL import Image, ImageTk

        self._Image = Image
        self._ImageTk = ImageTk
        self.root = root
        self.root.title("Постельная сцена на сеновале — «Заря-12»")
        self.root.geometry("1280x800")
        self.root.minsize(1180, 720)
        self.root.configure(bg="#201d19")

        self.asset_root = find_asset_root()
        self.chars = _female_roster()
        self.char_id = self.chars[0][0] if self.chars else ""

        self.src_image: Optional[Image.Image] = None
        self.processed_rgba: Optional[Image.Image] = None
        self.cut_rgba: Optional[Image.Image] = None
        self.cutout_on = tk.BooleanVar(value=True)
        self.cut_tolerance = tk.IntVar(value=40)
        self._last_cut_key: Optional[tuple] = None

        self.face_vars: dict[str, tk.Variable] = {}
        self.manual_strokes: list[dict] = []
        self.landmarks: list = []
        self.face_enabled = tk.BooleanVar(value=True)
        self.show_points = tk.BooleanVar(value=False)
        self.glasses_on = tk.BooleanVar(value=False)
        self.brush_mode = tk.StringVar(value="move")
        self.brush_radius = tk.DoubleVar(value=65.0)
        self.brush_strength = tk.DoubleVar(value=0.55)
        self.symmetry_on = tk.BooleanVar(value=True)
        self.left_mode = tk.StringVar(value="crop")
        self._src_view = (0, 0, 1.0)

        self.params = ImageEditParams(aspect_mode="square", archive_border=False, vignette=0.15, grain=0.06)

        self.entry = dict(BED_DEFAULTS)
        self.entry.update({"x": 640.0, "y": 350.0, "scale": 1.0, "amp": 9.0, "period": 0.8, "text": "ах ах..."})

        self._tk_src = None
        self._tk_out = None
        self._drag_origin = None
        self._drag_start_pan = (0.0, 0.0)
        self._preview_job = None
        self._anim_t = 0.0
        self._anim_running = False
        self._bg_cache: Optional[Image.Image] = None

        self._build_ui()
        self._on_char_selected()
        self._start_anim()

    # ------------------------------------------------------------------ UI

    def _build_ui(self):
        top = tk.Frame(self.root, bg="#2b2620", pady=6, padx=10)
        top.pack(fill=tk.X)

        tk.Label(top, text="Персонаж:", fg="#eadbb8", bg="#2b2620", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.char_combo = ttk.Combobox(
            top, values=[f"{cid} — {name}" for cid, name in self.chars], width=34, state="readonly"
        )
        if self.chars:
            self.char_combo.current(0)
        self.char_combo.pack(side=tk.LEFT, padx=8)
        self.char_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_char_selected())

        tk.Button(top, text="Открыть файл...", command=self._open_file, bg="#4d4438", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="Вырезать фон (авто)", command=self._toggle_cutout, bg="#6b4d35", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(
            top, text="Сохранить сцену", command=self._save, bg="#2f6b47", fg="#fff", font=("Arial", 10, "bold")
        ).pack(side=tk.RIGHT, padx=4)

        body = tk.Frame(self.root, bg="#201d19")
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        left_frame = tk.LabelFrame(
            body, text="Исходник и кадрирование (колесо: зум)", fg="#eadbb8", bg="#26221d"
        )
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))

        mode_bar = tk.Frame(left_frame, bg="#26221d")
        mode_bar.pack(fill=tk.X, padx=6, pady=(4, 0))
        for val, txt in (("crop", "Режим: кадр"), ("brush", "Режим: кисть-лицо")):
            tk.Radiobutton(
                mode_bar, text=txt, variable=self.left_mode, value=val,
                command=self._on_left_mode_change, bg="#26221d", fg="#eadbb8", selectcolor="#3a332b",
            ).pack(side=tk.LEFT, padx=6)
        if FACE_AVAILABLE:
            tk.Button(mode_bar, text="⌫ Отменить мазок", command=self._undo_stroke, bg="#3b3b3b", fg="#fff").pack(side=tk.RIGHT, padx=3)
            tk.Button(mode_bar, text="Очистить мазки", command=self._clear_strokes, bg="#5a2d2d", fg="#fff").pack(side=tk.RIGHT, padx=3)
        else:
            tk.Label(mode_bar, text="(mediapipe/cv2 не установлены — лицо недоступно)", fg="#b8aa8f", bg="#26221d").pack(side=tk.RIGHT)

        self.src_canvas = tk.Canvas(left_frame, bg="#171411", highlightthickness=0, width=420, height=420, cursor="crosshair")
        self.src_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.src_canvas.bind("<ButtonPress-1>", self._on_src_press)
        self.src_canvas.bind("<B1-Motion>", self._on_src_drag)
        self.src_canvas.bind("<ButtonRelease-1>", self._on_src_release)
        self.src_canvas.bind("<MouseWheel>", self._on_src_wheel)
        self.src_canvas.bind("<Button-4>", lambda e: self._nudge_zoom(0.1))
        self.src_canvas.bind("<Button-5>", lambda e: self._nudge_zoom(-0.1))

        mid_frame = tk.LabelFrame(
            body, text="Раскладка на сеновале (ЛКМ: двигать голову, колесо: масштаб, анимация вживую)",
            fg="#eadbb8", bg="#26221d",
        )
        mid_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
        self.out_canvas = tk.Canvas(mid_frame, bg="#0d0f14", highlightthickness=0, width=480, height=420)
        self.out_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.out_canvas.bind("<ButtonPress-1>", self._on_out_press)
        self.out_canvas.bind("<B1-Motion>", self._on_out_drag)
        self.out_canvas.bind("<MouseWheel>", self._on_out_wheel)
        self.out_canvas.bind("<Button-4>", lambda e: self._nudge_scale(0.04))
        self.out_canvas.bind("<Button-5>", lambda e: self._nudge_scale(-0.04))

        ctrl_wrap = tk.LabelFrame(body, text="Параметры стиля и покачивания", fg="#eadbb8", bg="#26221d", width=330)
        ctrl_wrap.pack(side=tk.RIGHT, fill=tk.Y, padx=(6, 0))
        ctrl_wrap.pack_propagate(False)

        ctrl_canvas = tk.Canvas(ctrl_wrap, bg="#26221d", highlightthickness=0, width=316)
        ctrl_scroll = tk.Scrollbar(ctrl_wrap, orient="vertical", command=ctrl_canvas.yview)
        self.ctrl = tk.Frame(ctrl_canvas, bg="#26221d")
        self.ctrl.bind("<Configure>", lambda e: ctrl_canvas.configure(scrollregion=ctrl_canvas.bbox("all")))
        ctrl_win = ctrl_canvas.create_window((0, 0), window=self.ctrl, anchor="nw")
        ctrl_canvas.bind("<Configure>", lambda e: ctrl_canvas.itemconfig(ctrl_win, width=e.width))
        ctrl_canvas.configure(yscrollcommand=ctrl_scroll.set)
        ctrl_canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        ctrl_scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self._ctrl_canvas = ctrl_canvas

        self.var_palette = tk.StringVar(value=self.params.palette)
        self.var_zoom = tk.DoubleVar(value=self.params.zoom)
        self.var_bright = tk.DoubleVar(value=self.params.brightness)
        self.var_contrast = tk.DoubleVar(value=self.params.contrast)
        self.var_sharp = tk.DoubleVar(value=self.params.sharpness)
        self.var_vignette = tk.DoubleVar(value=self.params.vignette)
        self.var_grain = tk.DoubleVar(value=self.params.grain)
        self.var_colors = tk.IntVar(value=self.params.colors)
        self.var_pixel_w = tk.IntVar(value=self.params.pixel_width)
        self.var_scanlines = tk.BooleanVar(value=self.params.scanlines)
        self.var_border = tk.BooleanVar(value=self.params.archive_border)
        self.var_flip_x = tk.BooleanVar(value=self.params.flip_x)
        self.var_rotate = tk.IntVar(value=self.params.rotate_deg)
        self.var_amp = tk.DoubleVar(value=self.entry["amp"])
        self.var_period = tk.DoubleVar(value=self.entry["period"])
        self.var_scale = tk.DoubleVar(value=self.entry["scale"])

        self._add_combo(self.ctrl, "Палитра:", self.var_palette, list(PALETTE_PRESETS.keys()))
        self._add_slider(self.ctrl, "Зум:", self.var_zoom, 1.0, 3.5, 0.05)
        self._add_slider(self.ctrl, "Яркость:", self.var_bright, 0.4, 1.6, 0.05)
        self._add_slider(self.ctrl, "Контраст:", self.var_contrast, 0.5, 2.2, 0.05)
        self._add_slider(self.ctrl, "Резкость:", self.var_sharp, 0.2, 2.5, 0.1)
        self._add_slider(self.ctrl, "Виньетка:", self.var_vignette, 0.0, 1.0, 0.05)
        self._add_slider(self.ctrl, "Зерно плёнки:", self.var_grain, 0.0, 0.5, 0.02)
        self._add_slider(self.ctrl, "Квантование (0=выкл):", self.var_colors, 0, 24, 1)
        self._add_slider(self.ctrl, "Пиксель-ширина (0=выкл):", self.var_pixel_w, 0, 420, 20)
        self._add_slider(self.ctrl, "Поворот (°):", self.var_rotate, 0, 270, 90)

        chk_frame = tk.Frame(self.ctrl, bg="#26221d")
        chk_frame.pack(fill=tk.X, padx=8, pady=4)
        for text, var in (
            ("Сканлайны печати", self.var_scanlines),
            ("Архивная фото-рамка", self.var_border),
            ("Отразить по X", self.var_flip_x),
            ("Вырезать фон (авто)", self.cutout_on),
        ):
            tk.Checkbutton(
                chk_frame, text=text, variable=var, command=self._on_param_change,
                bg="#26221d", fg="#eadbb8", selectcolor="#3a332b", anchor="w",
            ).pack(fill=tk.X)

        self._add_slider(self.ctrl, "Допуск вырезания:", self.cut_tolerance, 5, 120, 1, on_change=self._on_cut_change)
        self._add_slider(self.ctrl, "Амплитуда покачивания:", self.var_amp, 0.0, 40.0, 0.5)
        self._add_slider(self.ctrl, "Период (сек):", self.var_period, 0.2, 3.0, 0.05)
        self._add_slider(self.ctrl, "Масштаб головы:", self.var_scale, 0.2, 3.0, 0.05)

        if FACE_AVAILABLE:
            tk.Label(
                self.ctrl, text="── ЛИЦО (468 точек, MediaPipe) ──",
                fg="#38f29e", bg="#26221d", font=("Arial", 9, "bold"), anchor="w",
            ).pack(fill=tk.X, padx=8, pady=(10, 2))
            tk.Checkbutton(
                self.ctrl, text="Показать точки лица", variable=self.show_points,
                command=self._refresh_preview, bg="#26221d", fg="#eadbb8", selectcolor="#3a332b", anchor="w",
            ).pack(fill=tk.X, padx=8)
            tk.Checkbutton(
                self.ctrl, text="Очки ботаника / интеллигента", variable=self.glasses_on,
                command=self._refresh_preview, bg="#26221d", fg="#eadbb8", selectcolor="#3a332b", anchor="w",
            ).pack(fill=tk.X, padx=8)
            tk.Button(self.ctrl, text="Сбросить морфы лица", command=self._reset_face, bg="#5a2d2d", fg="#fff").pack(
                fill=tk.X, padx=8, pady=4
            )

            tk.Label(
                self.ctrl, text="Кисть Liquify (режим «кисть-лицо» слева)",
                fg="#cbb892", bg="#26221d", font=("Arial", 9, "bold"), anchor="w",
            ).pack(fill=tk.X, padx=8, pady=(6, 2))
            brush_row = tk.Frame(self.ctrl, bg="#26221d")
            brush_row.pack(fill=tk.X, padx=8)
            for val, txt in (("move", "Тянуть"), ("bulge", "Раздуть"), ("pinch", "Сжать")):
                tk.Radiobutton(
                    brush_row, text=txt, variable=self.brush_mode, value=val,
                    bg="#26221d", fg="#eadbb8", selectcolor="#3a332b",
                ).pack(side=tk.LEFT, padx=2)
            self._add_slider(self.ctrl, "Радиус кисти:", self.brush_radius, 15.0, 220.0, 1.0)
            self._add_slider(self.ctrl, "Сила кисти:", self.brush_strength, 0.1, 1.5, 0.05)
            tk.Checkbutton(
                self.ctrl, text="Симметрия (зеркалить мазок)", variable=self.symmetry_on,
                bg="#26221d", fg="#eadbb8", selectcolor="#3a332b", anchor="w",
            ).pack(fill=tk.X, padx=8)

            for key, label, lo, hi, default, res in FACE_PARAM_DEFS:
                var = tk.DoubleVar(value=default)
                self.face_vars[key] = var
                self._add_var_slider(self.ctrl, label, var, lo, hi, res)

            self.face_vars["glasses"] = self.glasses_on
        elif self.char_id:
            tk.Label(
                self.ctrl, text="(Face-морфы выключены: поставь requirements-dev)",
                fg="#b8aa8f", bg="#26221d", anchor="w", wraplength=280,
            ).pack(fill=tk.X, padx=8, pady=(10, 2))

        tk.Label(self.ctrl, text="Текст сцены:", fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X, padx=8, pady=(8, 0))
        self.entry_text = tk.Entry(self.ctrl, bg="#171411", fg="#f3e6c8", insertbackground="#fff")
        self.entry_text.pack(fill=tk.X, padx=8, pady=2)
        self.entry_text.insert(0, self.entry["text"])
        self.entry_text.bind("<KeyRelease>", lambda _e: self._entry_from_fields())

        self.status_lbl = tk.Label(self.root, text="Готов", fg="#9fd9ad", bg="#201d19", anchor="w", padx=12)
        self.status_lbl.pack(fill=tk.X, pady=(0, 6))

    def _add_combo(self, parent, label: str, var: tk.StringVar, values: list):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=3)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", width=14, anchor="w").pack(side=tk.LEFT)
        cb = ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=18)
        cb.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._on_param_change())

    def _add_slider(self, parent, label: str, var, lo: float, hi: float, res: float, on_change=None):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", width=14, anchor="w").pack(side=tk.LEFT)
        cmd = on_change or (lambda: self._on_param_change(debounced=True))
        slider = tk.Scale(
            row, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
            bg="#26221d", fg="#eadbb8", highlightthickness=0, length=150, showvalue=False, command=lambda _v: cmd(),
        )
        slider.pack(side=tk.RIGHT, fill=tk.X, expand=True)

    def _add_var_slider(self, parent, label: str, var, lo: float, hi: float, res: float):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X)
        tk.Scale(
            row, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
            bg="#26221d", fg="#eadbb8", highlightthickness=0, troughcolor="#3a332b",
            command=lambda _v: self._refresh_preview_debounced(),
        ).pack(fill=tk.X)

    def _refresh_preview_debounced(self):
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(60, self._refresh_preview)

    # ------------------------------------------------------- лицо (morph_engine)

    def _pil_to_bgra(self, img):
        arr = np.array(img.convert("RGBA"))
        return cv2.cvtColor(arr, cv2.COLOR_RGBA2BGRA)

    def _bgra_to_pil(self, bgra):
        arr = cv2.cvtColor(bgra, cv2.COLOR_BGRA2RGBA)
        return self._Image.fromarray(arr, mode="RGBA")

    def _detect_landmarks(self, pil_img) -> None:
        if not FACE_AVAILABLE:
            return
        try:
            self.landmarks = detect_landmarks_live(self._pil_to_bgra(pil_img)) or []
        except Exception as exc:
            self.landmarks = []
            self.status_lbl.config(text=f"Не удалось найти лицо: {exc}")

    def _face_params(self) -> dict:
        params = {k: float(v.get()) for k, v in self.face_vars.items() if k != "glasses"}
        params["glasses"] = bool(self.glasses_on.get())
        return params

    def _face_active(self) -> bool:
        if not FACE_AVAILABLE or not bool(self.face_enabled.get()):
            return False
        if self.manual_strokes or bool(self.glasses_on.get()):
            return True
        return any(abs(v) > 1e-6 for v in self._face_params().values() if isinstance(v, float))

    def _apply_face_morph(self, pil_img):
        if not self._face_active():
            return pil_img
        bgra = self._pil_to_bgra(pil_img)
        morphed, self.landmarks = apply_all_morphs_v2(bgra, self.landmarks, self._face_params(), self.manual_strokes)
        return self._bgra_to_pil(morphed)

    def _reset_face(self):
        for key, _label, _lo, _hi, default, _res in FACE_PARAM_DEFS:
            self.face_vars[key].set(default)
        self.glasses_on.set(False)
        self.manual_strokes.clear()
        self._refresh_preview()

    def _undo_stroke(self):
        if self.manual_strokes:
            self.manual_strokes.pop()
            self._refresh_preview()

    def _clear_strokes(self):
        if self.manual_strokes:
            self.manual_strokes.clear()
            self._refresh_preview()

    def _on_left_mode_change(self):
        if self.left_mode.get() == "brush" and FACE_AVAILABLE and self.src_image is not None and not self.landmarks:
            self._detect_landmarks(self.src_image)
        if self.left_mode.get() != "brush":
            self.status_lbl.config(text="Режим кадра")
        elif self.landmarks:
            self.status_lbl.config(
                text=f"Кисть: тяни мышкой по лицу ({self.brush_mode.get().capitalize()}), режим/радиус/сила — в панели лица, точек: {len(self.landmarks)}"
            )
        else:
            self.status_lbl.config(text="Лицо не найдено — нужен dev_tools/face_landmarker.task; мазок применится после распознавания")

    def _src_to_img(self, cx, cy):
        ox, oy, scale = self._src_view
        return (cx - ox) / max(1e-5, scale), (cy - oy) / max(1e-5, scale)

    # ------------------------------------------------------------- данные

    def _current_char_id(self) -> str:
        idx = self.char_combo.current()
        return self.chars[idx][0] if 0 <= idx < len(self.chars) else ""

    def _on_char_selected(self):
        self.char_id = self._current_char_id()
        cfg = load_bed_config(self.asset_root)
        chars = cfg.get("characters", {})
        saved = chars.get(self.char_id)
        self.entry = dict(BED_DEFAULTS)
        self.entry.update({"x": 640.0, "y": 350.0, "scale": 1.0, "amp": 9.0, "period": 0.8, "text": "ах ах..."})
        if saved:
            for key in ("x", "y", "scale", "amp", "period", "text"):
                if key in saved:
                    self.entry[key] = saved[key]
        self.var_amp.set(float(self.entry["amp"]))
        self.var_period.set(float(self.entry["period"]))
        self.var_scale.set(float(self.entry["scale"]))
        self.entry_text.delete(0, tk.END)
        self.entry_text.insert(0, str(self.entry["text"]))
        self._entry_from_fields()

        rel = bed_image_rel_path(self.char_id) if self.char_id else ""
        path = self.asset_root / rel if rel else None
        if path and path.exists():
            try:
                self.src_image = self._Image.open(path).convert("RGB")
                self.status_lbl.config(text=f"Загружено существующее фото: {rel}")
            except Exception as exc:
                self.src_image = None
                self.status_lbl.config(text=f"Не удалось открыть {rel}: {exc}")
        else:
            self.src_image = None
            self.status_lbl.config(text="Фото не задано — откройте файл или загрузите изображение")
        self._last_cut_key = None
        self.manual_strokes.clear()
        self.landmarks = []
        if FACE_AVAILABLE and self.src_image is not None:
            self._detect_landmarks(self.src_image)
        self._refresh_preview()

    def _entry_from_fields(self):
        self.entry["amp"] = float(self.var_amp.get())
        self.entry["period"] = float(self.var_period.get())
        self.entry["scale"] = float(self.var_scale.get())
        self.entry["text"] = self.entry_text.get()

    def _open_file(self):
        path = filedialog.askopenfilename(filetypes=[("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if not path:
            return
        try:
            self.src_image = self._Image.open(path).convert("RGB")
        except Exception as exc:
            messagebox.showerror("Ошибка", f"Не удалось открыть файл:\n{exc}")
            return
        self._last_cut_key = None
        self.status_lbl.config(text=f"Загружен файл: {Path(path).name}")
        self._refresh_preview()

    # ------------------------------------------------------------ обработка

    def _on_param_change(self, debounced: bool = False):
        self.params.palette = self.var_palette.get()
        self.params.zoom = float(self.var_zoom.get())
        self.params.brightness = float(self.var_bright.get())
        self.params.contrast = float(self.var_contrast.get())
        self.params.sharpness = float(self.var_sharp.get())
        self.params.vignette = float(self.var_vignette.get())
        self.params.grain = float(self.var_grain.get())
        self.params.colors = int(self.var_colors.get())
        self.params.pixel_width = int(self.var_pixel_w.get())
        self.params.scanlines = bool(self.var_scanlines.get())
        self.params.archive_border = bool(self.var_border.get())
        self.params.flip_x = bool(self.var_flip_x.get())
        self.params.rotate_deg = int(self.var_rotate.get())
        self._entry_from_fields()
        if debounced:
            if self._preview_job is not None:
                self.root.after_cancel(self._preview_job)
            self._preview_job = self.root.after(30, self._refresh_preview)
        else:
            self._refresh_preview()

    def _on_cut_change(self):
        self._last_cut_key = None
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(60, self._refresh_preview)

    def _apply_cutout(self, img):
        if not bool(self.cutout_on.get()):
            return img
        key = (id(img), int(self.cut_tolerance.get()))
        if self._last_cut_key == key and self.cut_rgba is not None:
            return self.cut_rgba
        out = auto_cutout_background(img, tolerance=int(self.cut_tolerance.get()))
        self.cut_rgba = out
        self._last_cut_key = key
        return out

    def _refresh_preview(self):
        self._preview_job = None
        if self.src_image is None:
            return

        base_img = self._apply_face_morph(self.src_image)
        self.processed_rgba = process_image(base_img, self.params, target_size=TARGET_SIZE)
        cut = self._apply_cutout(self.processed_rgba)

        cw = max(320, self.src_canvas.winfo_width() or 420)
        ch = max(260, self.src_canvas.winfo_height() or 400)
        scale = min((cw - 20) / self.src_image.width, (ch - 20) / self.src_image.height)
        dw = max(1, int(self.src_image.width * scale))
        dh = max(1, int(self.src_image.height * scale))
        ox = (cw - dw) // 2
        oy = (ch - dh) // 2
        src_thumb = self.src_image.resize((dw, dh), self._Image.Resampling.BILINEAR)
        self._tk_src = self._ImageTk.PhotoImage(src_thumb)
        self.src_canvas.delete("all")
        self.src_canvas.create_image(ox, oy, anchor=tk.NW, image=self._tk_src)
        self._src_view = (ox, oy, scale)
        l, t, r, b = compute_crop_box(
            self.src_image.width, self.src_image.height, 1.0, self.params.zoom, self.params.pan_x, self.params.pan_y
        )
        self.src_canvas.create_rectangle(
            ox + l * scale, oy + t * scale, ox + r * scale, oy + b * scale, outline="#38f29e", width=2
        )
        if bool(self.show_points.get()) and self.landmarks:
            for px, py in self.landmarks:
                cx = ox + px * scale
                cy = oy + py * scale
                self.src_canvas.create_oval(cx - 1, cy - 1, cx + 1, cy + 1, fill="#00ff88", outline="")

        self._draw_out_canvas(cut)

    def _load_bg(self):
        if self._bg_cache is not None:
            return self._bg_cache
        path = self.asset_root / "desk_ready" / "hayloft_bg.png"
        if not path.exists():
            return None
        try:
            self._bg_cache = self._Image.open(path).convert("RGBA")
        except Exception:
            self._bg_cache = None
        return self._bg_cache

    def _compose_scene(self, cut_img, bob_offset: float):
        bg = self._load_bg()
        if bg is None:
            scene = self._Image.new("RGBA", (BG_GAME_W, BG_GAME_H), (14, 18, 22, 255))
        else:
            scene = bg.copy()
        head = cut_img if cut_img.mode == "RGBA" else cut_img.convert("RGBA")
        if abs(self.entry["scale"] - 1.0) > 0.001:
            nw = max(8, int(head.width * float(self.entry["scale"])))
            nh = max(8, int(head.height * float(self.entry["scale"])))
            head = head.resize((nw, nh), self._Image.Resampling.BILINEAR)
        px = int(round(float(self.entry["x"]) - head.width / 2))
        py = int(round(float(self.entry["y"]) - head.height / 2 + bob_offset))
        scene.alpha_composite(head, (px, py))
        return scene

    def _draw_out_canvas(self, cut_img=None):
        if self.src_image is None:
            return
        if cut_img is None:
            cut_img = self.cut_rgba or self.processed_rgba
            if cut_img is None:
                return
        bob = float(self.entry["amp"]) * self._sin01(self._anim_t / max(0.05, float(self.entry["period"])))
        scene = self._compose_scene(cut_img, bob)

        mw = max(340, self.out_canvas.winfo_width() or 480)
        mh = max(260, self.out_canvas.winfo_height() or 420)
        ms = min((mw - 16) / BG_GAME_W, (mh - 16) / BG_GAME_H)
        dw = max(1, int(BG_GAME_W * ms))
        dh = max(1, int(BG_GAME_H * ms))
        self._out_ms = ms
        self._out_ox = (mw - dw) // 2
        self._out_oy = (mh - dh) // 2
        thumb = scene.resize((dw, dh), self._Image.Resampling.BILINEAR)
        self._tk_out = self._ImageTk.PhotoImage(thumb)
        self.out_canvas.delete("all")
        self.out_canvas.create_image(mw // 2, mh // 2, anchor=tk.CENTER, image=self._tk_out)
        hx = self._out_ox + float(self.entry["x"]) * ms
        hy = self._out_oy + float(self.entry["y"]) * ms
        self.out_canvas.create_oval(hx - 4, hy - 4, hx + 4, hy + 4, outline="#38f29e", width=2)

    @staticmethod
    def _sin01(x: float) -> float:
        import math

        return math.sin(2.0 * math.pi * x)

    def _start_anim(self):
        if self._anim_running:
            return
        self._anim_running = True

        def _tick():
            if not self._anim_running:
                return
            self._anim_t += 0.04
            if self.src_image is not None:
                self._draw_out_canvas()
            self.root.after(40, _tick)

        self.root.after(40, _tick)

    # --------------------------------------------------------- взаимодействие

    def _on_src_press(self, event):
        if self.left_mode.get() == "brush" and FACE_AVAILABLE:
            self._drag_origin = self._src_to_img(event.x, event.y)
            return
        self._drag_origin = (event.x, event.y)
        self._drag_start_pan = (self.params.pan_x, self.params.pan_y)

    def _on_src_drag(self, event):
        if self._drag_origin is None:
            return
        if self.left_mode.get() == "brush" and FACE_AVAILABLE:
            return
        dx = event.x - self._drag_origin[0]
        dy = event.y - self._drag_origin[1]
        self.params.pan_x = max(-1.0, min(1.0, self._drag_start_pan[0] - dx / 140.0))
        self.params.pan_y = max(-1.0, min(1.0, self._drag_start_pan[1] - dy / 140.0))
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(20, self._refresh_preview)

    def _on_src_release(self, event):
        if self.left_mode.get() != "brush" or not FACE_AVAILABLE or self._drag_origin is None:
            self._drag_origin = None
            return
        start_x, start_y = self._drag_origin
        self._drag_origin = None
        end_x, end_y = self._src_to_img(event.x, event.y)
        mode = self.brush_mode.get()
        rad = float(self.brush_radius.get())
        strength = float(self.brush_strength.get())
        sym = bool(self.symmetry_on.get())
        w = self.src_image.width

        if mode == "move":
            sx, sy = end_x - start_x, end_y - start_y
            if abs(sx) < 1 and abs(sy) < 1:
                return
            self.manual_strokes.append(
                {"center": (start_x, start_y), "radius": rad, "mode": "move", "strength": 1.0, "shift": (sx, sy)}
            )
            if sym:
                self.manual_strokes.append(
                    {"center": (w - start_x, start_y), "radius": rad, "mode": "move", "strength": 1.0, "shift": (-sx, sy)}
                )
        else:
            self.manual_strokes.append({"center": (end_x, end_y), "radius": rad, "mode": mode, "strength": strength})
            if sym:
                self.manual_strokes.append(
                    {"center": (w - end_x, end_y), "radius": rad, "mode": mode, "strength": strength}
                )
        if not self.landmarks:
            self.status_lbl.config(text="Лицо не найдено — нужен dev_tools/face_landmarker.task (мазок применится, как только лицо распознается)")
        self._refresh_preview()

    def _on_src_wheel(self, event):
        self._nudge_zoom(0.1 if event.delta > 0 else -0.1)

    def _nudge_zoom(self, delta: float):
        nz = max(1.0, min(3.5, round(float(self.var_zoom.get()) + delta, 2)))
        self.var_zoom.set(nz)
        self._on_param_change()

    def _out_to_game(self, event) -> tuple[float, float]:
        ms = getattr(self, "_out_ms", 0.36)
        gx = (event.x - getattr(self, "_out_ox", 0)) / max(0.0001, ms)
        gy = (event.y - getattr(self, "_out_oy", 0)) / max(0.0001, ms)
        return gx, gy

    def _on_out_press(self, event):
        self._out_drag_origin = self._out_to_game(event)
        self._out_start = (float(self.entry["x"]), float(self.entry["y"]))

    def _on_out_drag(self, event):
        if getattr(self, "_out_drag_origin", None) is None:
            return
        gx, gy = self._out_to_game(event)
        self.entry["x"] = max(0.0, min(BG_GAME_W, self._out_start[0] + (gx - self._out_drag_origin[0])))
        self.entry["y"] = max(0.0, min(BG_GAME_H, self._out_start[1] + (gy - self._out_drag_origin[1])))
        self._draw_out_canvas()

    def _on_out_wheel(self, event):
        self._nudge_scale(0.04 if event.delta > 0 else -0.04)

    def _nudge_scale(self, delta: float):
        ns = max(0.2, min(3.0, round(float(self.var_scale.get()) + delta, 2)))
        self.var_scale.set(ns)
        self._entry_from_fields()

    # -------------------------------------------------------------- save

    def _save(self):
        if self.src_image is None:
            messagebox.showwarning("Нет фото", "Сначала откройте файл изображения.")
            return
        if not self.char_id:
            messagebox.showwarning("Нет персонажа", "Персонаж не выбран.")
            return
        self._entry_from_fields()
        base_img = self._apply_face_morph(self.src_image)
        processed = process_image(base_img, self.params, target_size=TARGET_SIZE)
        final_img = self._apply_cutout(processed) if bool(self.cutout_on.get()) else processed.convert("RGBA")
        out_dir = self.asset_root / "desk_ready" / "bed"
        out_dir.mkdir(parents=True, exist_ok=True)
        out_path = out_dir / f"{self.char_id}.png"
        final_img.save(out_path, format="PNG")
        save_bed_entry(
            self.asset_root,
            self.char_id,
            {
                "x": float(self.entry["x"]),
                "y": float(self.entry["y"]),
                "scale": float(self.entry["scale"]),
                "amp": float(self.entry["amp"]),
                "period": float(self.entry["period"]),
                "text": str(self.entry["text"]),
            },
        )
        self.status_lbl.config(text=f"Сохранено: {out_path.name} + запись в bed_scenes.json")
        messagebox.showinfo("Готово", f"Сцена сохранена:\n{out_path}")

    def _toggle_cutout(self):
        self.cutout_on.set(not bool(self.cutout_on.get()))
        self._on_param_change()


def main() -> int:
    root = tk.Tk()
    try:
        BedSceneEditorApp(root)
        root.mainloop()
        return 0
    except Exception as exc:
        messagebox.showerror("Ошибка запуска", str(exc))
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
