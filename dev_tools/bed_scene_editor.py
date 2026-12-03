"""Графический редактор постельной сцены (П8) — «Заря-12».

Раздельные режимы работы (вкладки):
  1. «Область»  — свободное кадрирование: прямоугольник с 8 ручками прямо
     на исходнике (тяни/двигай/меняй размер), применение и откат к оригиналу.
  2. «Лицо»     — умное распознавание 468 точек (MediaPipe, morph_engine):
     кисть Liquify (Тянуть/Раздуть/Сжать), 24 морфа, очки, точки лица.
  3. «Эффекты»  — полный пайплайн image_processor: палитры, тон, зерно,
     виньетка, сканлайны + АВТОВЫРЕЗАНИЕ фона (rembg + refine как в
     1_prepare_clean) с кнопками «Отменить вырезание фона» / «Вырезать заново».
  4. «Сцена»    — раскладка головы на сеновале, покачивание, текст.

Результат: ``assets/desk_ready/bed/<char_id>.png`` и запись в
``assets/bed_scenes.json``.
"""

from __future__ import annotations

from pathlib import Path
import threading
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
        process_image,
    )
    from data.bed_scenes import BED_DEFAULTS, bed_image_rel_path, load_bed_config, save_bed_entry
    from core.content.roster_db import ROSTER_BLUEPRINTS

BG_GAME_W, BG_GAME_H = 1280, 720
PREVIEW_MAX = 420
PREVIEW_WORK_MAX = 900  # макс. сторона копии, на которой считаем превью (полный размер — при сохранении)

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
    ("hollow_cheeks", "Впалые щёки", -1.0, 1.5, 0.0, 0.05),
    ("cheek_width", "Ширина скул", -1.5, 1.5, 0.0, 0.05),
    ("forehead_width", "Ширина лба / висков", -1.5, 1.5, 0.0, 0.05),
    ("neck_width", "Толщина шеи", -1.2, 1.2, 0.0, 0.05),
    ("shoulder_width", "Ширина плеч", -1.2, 1.2, 0.0, 0.05),
)

HANDLE_HIT_PX = 7


def _female_roster() -> list[tuple[str, str]]:
    return [(b["char_id"], b.get("name", b["char_id"])) for b in ROSTER_BLUEPRINTS if b.get("gender") == "F"]


class BedSceneEditorApp:
    def __init__(self, root: tk.Tk):
        from PIL import Image, ImageTk

        self._Image = Image
        self._ImageTk = ImageTk
        self.root = root
        self.root.title("Постельная сцена на сеновале — «Заря-12»")
        self.root.geometry("1280x860")
        self.root.minsize(1180, 760)
        self.root.configure(bg="#201d19")
        self.root.option_add("*TNotebook.Tab*padding", (14, 4))

        self.asset_root = find_asset_root()
        self.chars = _female_roster()
        self.char_id = self.chars[0][0] if self.chars else ""

        self.orig_image = None
        self.src_image = None
        self.processed_rgba = None
        self.cutout_on = tk.BooleanVar(value=False)  # Не вырезать фон повторно по умолчанию
        self.raw_mode = tk.BooleanVar(value=True)    # Брать оригинал без фильтров и перекраски
        self.cut_tolerance = tk.IntVar(value=40)
        self._cut_cache_key: Optional[tuple] = None
        self._cut_cache_img = None
        self._cut_gen = 0
        self._cut_busy = False

        self.edit_mode = "crop"
        self.crop_rect: Optional[tuple[float, float, float, float]] = None
        self._crop_drag = None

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
        self._src_view = (0, 0, 1.0)

        self.params = ImageEditParams(aspect_mode="free", archive_border=False, vignette=0.0, grain=0.0)

        self.entry = dict(BED_DEFAULTS)
        self.entry.update({
            "x": 640.0,
            "y": 350.0,
            "scale": 1.0,
            "amp": 9.0,
            "period": 0.8,
            "wave": "sine",
            "text": "ах ах...",
        })

        self._tk_src = None
        self._tk_out = None
        self._drag_origin = None
        self._drag_start_pan = (0.0, 0.0)
        self._preview_job = None
        self._anim_t = 0.0
        self._anim_running = False
        self._bg_cache = None

        self._build_ui()
        self._on_char_selected()
        self._start_anim()

    # ------------------------------------------------------------------ UI

    def _build_ui(self):
        top = tk.Frame(self.root, bg="#2b2620", pady=6, padx=10)
        top.pack(fill=tk.X)

        tk.Label(top, text="Персонаж:", fg="#eadbb8", bg="#2b2620", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.char_combo = ttk.Combobox(
            top, values=[f"{cid} — {name}" for cid, name in self.chars], width=30, state="readonly"
        )
        if self.chars:
            self.char_combo.current(0)
        self.char_combo.pack(side=tk.LEFT, padx=8)
        self.char_combo.bind("<<ComboboxSelected>>", lambda _e: self._on_char_selected())

        tk.Button(top, text="Открыть файл...", command=self._open_file, bg="#4d4438", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="Вернуть оригинал", command=self._reset_crop, bg="#3b3b3b", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(
            top, text="Сохранить сцену", command=self._save, bg="#2f6b47", fg="#fff", font=("Arial", 10, "bold")
        ).pack(side=tk.RIGHT, padx=4)

        canvases = tk.Frame(self.root, bg="#201d19")
        canvases.pack(fill=tk.BOTH, expand=True, padx=10, pady=(8, 2))

        left_frame = tk.LabelFrame(canvases, text="Исходник", fg="#eadbb8", bg="#26221d")
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        self.src_canvas = tk.Canvas(left_frame, bg="#171411", highlightthickness=0, width=440, height=420, cursor="crosshair")
        self.src_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.src_canvas.bind("<ButtonPress-1>", self._on_src_press)
        self.src_canvas.bind("<B1-Motion>", self._on_src_drag)
        self.src_canvas.bind("<ButtonRelease-1>", self._on_src_release)
        self.src_canvas.bind("<MouseWheel>", self._on_src_wheel)
        self.src_canvas.bind("<Button-4>", lambda e: self._on_src_wheel(-1))
        self.src_canvas.bind("<Button-5>", lambda e: self._on_src_wheel(1))

        mid_frame = tk.LabelFrame(
            canvases, text="Сцена на сеновале (ЛКМ: двигать голову, колесо: масштаб, анимация вживую)",
            fg="#eadbb8", bg="#26221d",
        )
        mid_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
        self.out_canvas = tk.Canvas(mid_frame, bg="#0d0f14", highlightthickness=0, width=520, height=420)
        self.out_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.out_canvas.bind("<ButtonPress-1>", self._on_out_press)
        self.out_canvas.bind("<B1-Motion>", self._on_out_drag)
        self.out_canvas.bind("<MouseWheel>", self._on_out_wheel)
        self.out_canvas.bind("<Button-4>", lambda e: self._nudge_scale(0.04))
        self.out_canvas.bind("<Button-5>", lambda e: self._nudge_scale(-0.04))

        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill=tk.X, padx=10, pady=(4, 2))
        self.notebook.bind("<<NotebookTabSelected>>", lambda _e: self._on_tab_change())

        self._build_crop_tab()
        self._build_face_tab()
        self._build_effects_tab()
        self._build_scene_tab()

        self.status_lbl = tk.Label(self.root, text=self.MODE_HINTS["crop"], fg="#9fd9ad", bg="#201d19", anchor="w", padx=12)
        self.status_lbl.pack(fill=tk.X, pady=(0, 6))

    def _make_scrollable(self, notebook, title: str):
        outer = tk.Frame(notebook, bg="#26221d")
        notebook.add(outer, text=title)
        canvas = tk.Canvas(outer, bg="#26221d", highlightthickness=0, height=300)
        scroll = tk.Scrollbar(outer, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#26221d")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        win = canvas.create_window((0, 0), window=inner, anchor="nw")
        canvas.bind("<Configure>", lambda e: canvas.itemconfig(win, width=e.width))
        canvas.configure(yscrollcommand=scroll.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        return inner

    def _build_crop_tab(self):
        tab = tk.Frame(self.notebook, bg="#26221d")
        self.notebook.add(tab, text=" 1 Область (кадр) ")
        tk.Label(
            tab,
            text="Тяни мышкой на исходнике — новый прямоугольник. Внутри прямоугольника — перетащить его, за ручки — изменить размер.",
            fg="#cbb892", bg="#26221d", anchor="w", wraplength=900, justify=tk.LEFT,
        ).pack(fill=tk.X, padx=10, pady=(8, 2))
        row = tk.Frame(tab, bg="#26221d")
        row.pack(fill=tk.X, padx=10, pady=6)
        tk.Button(row, text="Применить кадр (обрезать)", command=self._apply_crop, bg="#2f6b47", fg="#fff", font=("Arial", 10, "bold")).pack(side=tk.LEFT, padx=4)
        tk.Button(row, text="Убрать выделение", command=self._clear_crop, bg="#3b3b3b", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(row, text="Вернуть оригинал", command=self._reset_crop, bg="#5a2d2d", fg="#fff").pack(side=tk.LEFT, padx=4)
        self.crop_info_lbl = tk.Label(row, text="Кадр: весь оригинал", fg="#9fd9ad", bg="#26221d", anchor="w")
        self.crop_info_lbl.pack(side=tk.LEFT, padx=14)

    def _build_face_tab(self):
        tab = self._make_scrollable(self.notebook, " 2 Лицо (468 точек) ")
        if not FACE_AVAILABLE:
            tk.Label(
                tab,
                text="Face-морфы выключены: нужны mediapipe + opencv (pip install -r requirements-dev.txt)\nи файл модели dev_tools/face_landmarker.task.",
                fg="#b8aa8f", bg="#26221d", anchor="w", justify=tk.LEFT,
            ).pack(fill=tk.X, padx=10, pady=8)
            return

        brush = tk.LabelFrame(tab, text="Кисть Liquify (тяни мышкой по лицу на исходнике)", fg="#eadbb8", bg="#26221d")
        brush.pack(fill=tk.X, padx=10, pady=6)
        row1 = tk.Frame(brush, bg="#26221d")
        row1.pack(fill=tk.X, padx=8, pady=3)
        for val, txt in (("move", "Тянуть"), ("bulge", "Раздуть"), ("pinch", "Сжать")):
            tk.Radiobutton(
                row1, text=txt, variable=self.brush_mode, value=val,
                bg="#26221d", fg="#eadbb8", selectcolor="#3a332b",
            ).pack(side=tk.LEFT, padx=6)
        tk.Button(row1, text="Отменить мазок", command=self._undo_stroke, bg="#3b3b3b", fg="#fff").pack(side=tk.RIGHT, padx=3)
        tk.Button(row1, text="Очистить мазки", command=self._clear_strokes, bg="#5a2d2d", fg="#fff").pack(side=tk.RIGHT, padx=3)
        row2 = tk.Frame(brush, bg="#26221d")
        row2.pack(fill=tk.X, padx=8, pady=3)
        tk.Label(row2, text="Радиус:", fg="#cbb892", bg="#26221d").pack(side=tk.LEFT)
        tk.Scale(row2, variable=self.brush_radius, from_=15.0, to=220.0, resolution=1.0, orient="horizontal", bg="#26221d", fg="#eadbb8", highlightthickness=0, length=180).pack(side=tk.LEFT, padx=6)
        tk.Label(row2, text="Сила:", fg="#cbb892", bg="#26221d").pack(side=tk.LEFT, padx=(14, 0))
        tk.Scale(row2, variable=self.brush_strength, from_=0.1, to=1.5, resolution=0.05, orient="horizontal", bg="#26221d", fg="#eadbb8", highlightthickness=0, length=160).pack(side=tk.LEFT, padx=6)
        tk.Checkbutton(
            row2, text="Симметрия", variable=self.symmetry_on,
            bg="#26221d", fg="#eadbb8", selectcolor="#3a332b",
        ).pack(side=tk.LEFT, padx=14)

        opts = tk.Frame(tab, bg="#26221d")
        opts.pack(fill=tk.X, padx=10, pady=2)
        tk.Checkbutton(
            opts, text="Показать точки лица (468)", variable=self.show_points,
            command=self._refresh_preview, bg="#26221d", fg="#eadbb8", selectcolor="#3a332b",
        ).pack(side=tk.LEFT, padx=4)
        tk.Checkbutton(
            opts, text="Очки ботаника / интеллигента", variable=self.glasses_on,
            command=self._refresh_preview, bg="#26221d", fg="#eadbb8", selectcolor="#3a332b",
        ).pack(side=tk.LEFT, padx=12)
        tk.Button(opts, text="Сбросить морфы лица", command=self._reset_face, bg="#5a2d2d", fg="#fff").pack(side=tk.LEFT, padx=12)

        tk.Label(
            tab, text="── МОРФЫ (слайдеры) ──",
            fg="#38f29e", bg="#26221d", font=("Arial", 9, "bold"), anchor="w",
        ).pack(fill=tk.X, padx=10, pady=(8, 2))
        grid = tk.Frame(tab, bg="#26221d")
        grid.pack(fill=tk.X, padx=10, pady=2)
        for i, (key, label, lo, hi, default, res) in enumerate(FACE_PARAM_DEFS):
            cell = tk.Frame(grid, bg="#26221d")
            cell.grid(row=i // 2, column=i % 2, sticky="ew", padx=6, pady=1)
            grid.columnconfigure(i % 2, weight=1)
            tk.Label(cell, text=label, fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X)
            var = tk.DoubleVar(value=default)
            self.face_vars[key] = var
            tk.Scale(
                cell, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
                bg="#26221d", fg="#eadbb8", highlightthickness=0, troughcolor="#3a332b",
                command=lambda _v: self._refresh_preview_debounced(),
            ).pack(fill=tk.X)
        self.face_vars["glasses"] = self.glasses_on

    def _build_effects_tab(self):
        tab = self._make_scrollable(self.notebook, " 3 Эффекты и вырезание фона ")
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

        self._add_combo(tab, "Палитра:", self.var_palette, list(PALETTE_PRESETS.keys()))
        self._add_slider(tab, "Зум:", self.var_zoom, 1.0, 3.5, 0.05)
        self._add_slider(tab, "Яркость:", self.var_bright, 0.4, 1.6, 0.05)
        self._add_slider(tab, "Контраст:", self.var_contrast, 0.5, 2.2, 0.05)
        self._add_slider(tab, "Резкость:", self.var_sharp, 0.2, 2.5, 0.1)
        self._add_slider(tab, "Виньетка:", self.var_vignette, 0.0, 1.0, 0.05)
        self._add_slider(tab, "Зерно плёнки:", self.var_grain, 0.0, 0.5, 0.02)
        self._add_slider(tab, "Квантование (0=выкл):", self.var_colors, 0, 24, 1)
        self._add_slider(tab, "Пиксель-ширина (0=выкл):", self.var_pixel_w, 0, 420, 20)
        self._add_slider(tab, "Поворот (°):", self.var_rotate, 0, 270, 90)

        chk = tk.Frame(tab, bg="#26221d")
        chk.pack(fill=tk.X, padx=8, pady=4)
        for text, var in (
            ("Сканлайны печати", self.var_scanlines),
            ("Архивная фото-рамка", self.var_border),
            ("Отразить по X", self.var_flip_x),
        ):
            tk.Checkbutton(
                chk, text=text, variable=var, command=self._on_param_change,
                bg="#26221d", fg="#eadbb8", selectcolor="#3a332b", anchor="w",
            ).pack(side=tk.LEFT, padx=8)

        cut_row = tk.Frame(tab, bg="#26221d")
        cut_row.pack(fill=tk.X, padx=8, pady=(4, 2))
        tk.Checkbutton(
            cut_row, text="Вырезать фон (авто, rembg)", variable=self.cutout_on,
            command=self._on_cut_change,
            bg="#26221d", fg="#eadbb8", selectcolor="#3a332b", anchor="w",
        ).pack(side=tk.LEFT, padx=8)
        tk.Button(
            cut_row, text="Отменить вырезание фона (вернуть фон)", command=self._cancel_cutout,
            bg="#4a3b2a", fg="#f3e6c8", activebackground="#5a4832", activeforeground="#fff",
            relief="flat", padx=10,
        ).pack(side=tk.LEFT, padx=8)
        tk.Button(
            cut_row, text="Вырезать заново", command=self._redo_cutout,
            bg="#4a3b2a", fg="#f3e6c8", activebackground="#5a4832", activeforeground="#fff",
            relief="flat", padx=10,
        ).pack(side=tk.LEFT, padx=8)

        self._add_slider(tab, "Допуск вырезания (фолбэк):", self.cut_tolerance, 5, 120, 1, on_change=self._on_cut_change)

    def _build_scene_tab(self):
        tab = tk.Frame(self.notebook, bg="#26221d")
        self.notebook.add(tab, text=" 4 Сцена (сеновал) ")
        tk.Label(
            tab,
            text="На правом холсте: ЛКМ — двигать картинку, колесо — масштаб. Ниже — закон движения, скорость и размер.",
            fg="#cbb892", bg="#26221d", anchor="w", wraplength=900, justify=tk.LEFT,
        ).pack(fill=tk.X, padx=10, pady=(8, 2))

        self.var_amp = tk.DoubleVar(value=self.entry["amp"])
        # Скорость в циклах/сек (Гц): чем больше, тем быстрее (period = 1 / speed)
        init_speed = round(1.0 / max(0.05, float(self.entry["period"])), 2)
        self.var_speed = tk.DoubleVar(value=init_speed)
        self.var_scale = tk.DoubleVar(value=self.entry["scale"])
        self.var_wave = tk.StringVar(value=self._wave_label_from_id(self.entry.get("wave", "sine")))

        row = tk.Frame(tab, bg="#26221d")
        row.pack(fill=tk.X, padx=10, pady=4)
        for label, var, lo, hi, res in (
            ("Амплитуда (px):", self.var_amp, 0.0, 150.0, 1.0),
            ("Скорость (Гц):", self.var_speed, 0.1, 5.0, 0.05),
            ("Масштаб:", self.var_scale, 0.05, 4.0, 0.01),
        ):
            cell = tk.Frame(row, bg="#26221d")
            cell.pack(side=tk.LEFT, padx=8)
            tk.Label(cell, text=label, fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X)
            tk.Scale(
                cell, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
                bg="#26221d", fg="#eadbb8", highlightthickness=0, troughcolor="#3a332b", length=180,
                command=lambda _v: self._on_scene_change(),
            ).pack(fill=tk.X)

        wrow = tk.Frame(tab, bg="#26221d")
        wrow.pack(fill=tk.X, padx=10, pady=4)
        tk.Label(wrow, text="Закон покачивания:", fg="#cbb892", bg="#26221d").pack(side=tk.LEFT)
        wave_cb = ttk.Combobox(
            wrow,
            textvariable=self.var_wave,
            values=[
                "sine — Плавный синус",
                "bounce — Удар вниз и мягкий отскок",
                "pulse — Резкий толчок и пауза",
                "sawtooth — Плавный подъём, резкий сброс",
                "triangle — Равномерно вверх-вниз",
            ],
            state="readonly",
            width=36,
        )
        wave_cb.pack(side=tk.LEFT, padx=8)
        wave_cb.bind("<<ComboboxSelected>>", lambda _e: self._on_scene_change())

        tk.Checkbutton(
            wrow, text="Без цветокоррекции (исходник 1 в 1)", variable=self.raw_mode,
            command=self._refresh_preview, bg="#26221d", fg="#9fd9ad", selectcolor="#3a332b",
        ).pack(side=tk.LEFT, padx=14)

        trow = tk.Frame(tab, bg="#26221d")
        trow.pack(fill=tk.X, padx=10, pady=(2, 8))
        tk.Label(trow, text="Текст сцены:", fg="#cbb892", bg="#26221d").pack(side=tk.LEFT)
        self.entry_text = tk.Entry(trow, bg="#171411", fg="#f3e6c8", insertbackground="#fff", width=48)
        self.entry_text.insert(0, self.entry["text"])
        self.entry_text.pack(side=tk.LEFT, padx=8)
        self.entry_text.bind("<KeyRelease>", lambda _e: self._on_scene_change())

    def _add_combo(self, parent, label: str, var, values: list):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=3)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", width=16, anchor="w").pack(side=tk.LEFT)
        cb = ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=24)
        cb.pack(side=tk.LEFT, fill=tk.X, expand=True)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._on_param_change())

    def _add_slider(self, parent, label: str, var, lo: float, hi: float, res: float, on_change=None):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=2)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", width=18, anchor="w").pack(side=tk.LEFT)
        cmd = on_change or (lambda: self._on_param_change(debounced=True))
        tk.Scale(
            row, variable=var, from_=lo, to=hi, resolution=res, orient="horizontal",
            bg="#26221d", fg="#eadbb8", highlightthickness=0, troughcolor="#3a332b",
            command=lambda _v: cmd(),
        ).pack(side=tk.LEFT, fill=tk.X, expand=True)

    def _refresh_preview_debounced(self):
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(60, self._refresh_preview)

    # ------------------------------------------------------------- режимы

    MODE_HINTS = {
        "crop": "Режим «Область»: тяни прямоугольник кадра, за ручки меняй размер, кнопкой примени обрезку",
        "face": "Режим «Лицо»: тяни мышкой по лицу (кисть Liquify), точки — чекбоксом во вкладке",
        "effects": "Режим «Эффекты»: ЛКМ — двигать кадр внутри зума, колесо — зум",
        "scene": "Режим «Сцена»: правь раскладку на правом холсте (ЛКМ — голова, колесо — масштаб)",
    }

    def _on_tab_change(self):
        idx = self.notebook.index(self.notebook.select())
        self.edit_mode = ("crop", "face", "effects", "scene")[idx]
        if self.edit_mode == "face" and FACE_AVAILABLE and self.src_image is not None and not self.landmarks:
            self._detect_landmarks(self.src_image)
        hint = self.MODE_HINTS[self.edit_mode]
        if self.edit_mode == "face" and FACE_AVAILABLE and self.landmarks:
            hint += f" (точек: {len(self.landmarks)})"
        self.status_lbl.config(text=hint)
        self.src_canvas.configure(cursor="crosshair" if self.edit_mode in ("crop", "face") else "fleur")
        self._refresh_preview()

    # ------------------------------------------------- лицо (morph_engine)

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

    def _src_to_img(self, cx, cy):
        ox, oy, scale = self._src_view
        return (cx - ox) / max(1e-5, scale), (cy - oy) / max(1e-5, scale)

    # ------------------------------------------------- свободное кадрирование

    def _clear_crop(self):
        self.crop_rect = None
        self._crop_drag = None
        self._update_crop_info()
        self._refresh_preview()

    def _apply_crop(self):
        if self.src_image is None:
            return
        if self.crop_rect is None:
            self.status_lbl.config(text="Сначала выдели прямоугольник на исходнике")
            return
        l, t, r, b = self.crop_rect
        left, top = max(0, int(round(min(l, r)))), max(0, int(round(min(t, b))))
        right, bottom = min(self.src_image.width, int(round(max(l, r)))), min(self.src_image.height, int(round(max(t, b))))
        if right - left < 8 or bottom - top < 8:
            self.status_lbl.config(text="Кадр слишком мал — растяни прямоугольник")
            return
        self.src_image = self.src_image.crop((left, top, right, bottom))
        self.crop_rect = None
        self._crop_drag = None
        self.var_zoom.set(1.0)
        self.params.pan_x = 0.0
        self.params.pan_y = 0.0
        self._reset_cut_cache()
        self.manual_strokes.clear()
        self.landmarks = []
        if FACE_AVAILABLE and self.edit_mode == "face":
            self._detect_landmarks(self.src_image)
        self._update_crop_info()
        self.status_lbl.config(text=f"Кадр применён: {self.src_image.width}×{self.src_image.height}")
        self._refresh_preview()

    def _reset_crop(self):
        if self.orig_image is None:
            return
        self.src_image = self.orig_image.copy()
        self.crop_rect = None
        self._crop_drag = None
        self.var_zoom.set(1.0)
        self.params.pan_x = 0.0
        self.params.pan_y = 0.0
        self._reset_cut_cache()
        self.manual_strokes.clear()
        self.landmarks = []
        if FACE_AVAILABLE:
            self._detect_landmarks(self.src_image)
        self._update_crop_info()
        self.status_lbl.config(text=f"Возвращён оригинал: {self.src_image.width}×{self.src_image.height}")
        self._refresh_preview()

    def _reset_cut_cache(self):
        self._cut_cache_key = None
        self._cut_cache_img = None
        self._cut_gen += 1  # сбрасываем ожидающие фоновые вырезания
        self._cut_busy = False

    def _update_crop_info(self):
        if self.src_image is None:
            self.crop_info_lbl.config(text="Нет изображения")
        elif self.crop_rect:
            l, t, r, b = self.crop_rect
            self.crop_info_lbl.config(text=f"Выделено: {int(abs(r - l))}×{int(abs(b - t))} → «Применить кадр»")
        else:
            self.crop_info_lbl.config(text=f"Кадр: весь оригинал ({self.src_image.width}×{self.src_image.height})")

    def _crop_handle_points(self):
        l, t, r, b = self.crop_rect
        return {
            "nw": (l, t), "n": ((l + r) / 2, t), "ne": (r, t),
            "w": (l, (t + b) / 2), "e": (r, (t + b) / 2),
            "sw": (l, b), "s": ((l + r) / 2, b), "se": (r, b),
        }

    def _draw_crop_overlay(self):
        if self.crop_rect is None or self.src_image is None:
            return
        ox, oy, scale = self._src_view
        l, t, r, b = self.crop_rect
        x0, y0 = ox + l * scale, oy + t * scale
        x1, y1 = ox + r * scale, oy + b * scale
        self.src_canvas.create_rectangle(x0, y0, x1, y1, outline="#38f29e", width=2)
        for hx, hy in self._crop_handle_points().values():
            cx, cy = ox + hx * scale, oy + hy * scale
            self.src_canvas.create_rectangle(cx - 4, cy - 4, cx + 4, cy + 4, fill="#38f29e", outline="#0d3a24")
        self.src_canvas.create_text(
            (x0 + x1) / 2, max(10, y0 - 10), text=f"{int(abs(r - l))}×{int(abs(b - t))}",
            fill="#38f29e", font=("Arial", 9, "bold"),
        )

    # ------------------------------------------------------------ данные

    def _current_char_id(self) -> str:
        idx = self.char_combo.current()
        return self.chars[idx][0] if 0 <= idx < len(self.chars) else ""

    def _on_char_selected(self):
        self.char_id = self._current_char_id()
        cfg = load_bed_config(self.asset_root)
        chars = cfg.get("characters", {})
        saved = chars.get(self.char_id)
        self.entry = dict(BED_DEFAULTS)
        self.entry.update({"x": 640.0, "y": 350.0, "scale": 1.0, "amp": 9.0, "period": 0.8, "wave": "sine", "text": "ах ах..."})
        if saved:
            for key in ("x", "y", "scale", "amp", "period", "wave", "text"):
                if key in saved:
                    self.entry[key] = saved[key]
        self.var_amp.set(float(self.entry["amp"]))
        self.var_speed.set(round(1.0 / max(0.05, float(self.entry["period"])), 2))
        self.var_scale.set(float(self.entry["scale"]))
        self.var_wave.set(self._wave_label_from_id(self.entry.get("wave", "sine")))
        self.entry_text.delete(0, tk.END)
        self.entry_text.insert(0, str(self.entry["text"]))

        rel = bed_image_rel_path(self.char_id) if self.char_id else ""
        path = self.asset_root / rel if rel else None
        self.orig_image = None
        self.src_image = None
        if path and path.exists():
            try:
                self.orig_image = self._Image.open(path).convert("RGBA")
                self.src_image = self.orig_image.copy()
                self.status_lbl.config(text=f"Загружено существующее фото (RGBA): {rel}")
            except Exception as exc:
                self.status_lbl.config(text=f"Не удалось открыть {rel}: {exc}")
        else:
            self.status_lbl.config(text="Фото не задано — откройте готовый PNG без фона")
        self._reset_cut_cache()
        self.crop_rect = None
        self._crop_drag = None
        self.manual_strokes.clear()
        self.landmarks = []
        if FACE_AVAILABLE and self.src_image is not None:
            self._detect_landmarks(self.src_image)
        self._update_crop_info()
        self._refresh_preview()

    def _open_file(self):
        path = filedialog.askopenfilename(filetypes=[("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if not path:
            return
        try:
            self.orig_image = self._Image.open(path).convert("RGBA")
            self.src_image = self.orig_image.copy()
        except Exception as exc:
            messagebox.showerror("Ошибка", f"Не удалось открыть файл:\n{exc}")
            return
        self._reset_cut_cache()
        self.crop_rect = None
        self._crop_drag = None
        self.var_zoom.set(1.0)
        self.params.pan_x = 0.0
        self.params.pan_y = 0.0
        self.manual_strokes.clear()
        self.landmarks = []
        if FACE_AVAILABLE:
            self._detect_landmarks(self.src_image)
        self._update_crop_info()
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
        if debounced:
            self._refresh_preview_debounced()
        else:
            self._refresh_preview()

    def _on_scene_change(self):
        self._entry_from_fields()
        self._draw_out_canvas()

    def _on_cut_change(self):
        self._reset_cut_cache()
        self._refresh_preview_debounced()

    def _apply_cutout(self, img):
        if not bool(self.cutout_on.get()):
            return img
        key = (int(self.cut_tolerance.get()), hash(img.tobytes()))
        if self._cut_cache_key == key and self._cut_cache_img is not None:
            return self._cut_cache_img
        out = auto_cutout_background(img, tolerance=int(self.cut_tolerance.get()))
        self._cut_cache_img = out
        self._cut_cache_key = key
        return out

    def _cancel_cutout(self):
        """Кнопка «Отменить вырезание фона»: выключает вырез и возвращает фон."""
        self.cutout_on.set(False)
        self._reset_cut_cache()
        self._refresh_preview()
        self.status_lbl.config(text="Вырезание фона отключено — фон полностью возвращён.")

    def _redo_cutout(self):
        self.cutout_on.set(True)
        self._on_cut_change()

    def _apply_cutout_async(self, preview):
        """Вырезание фона без блокировки UI: тяжёлый rembg (и первый запуск
        скачивает модель ~170 МБ) гоняется в фоновом потоке; пока он работает,
        показывается превью без выреза. Возвращает картинку для отрисовки."""
        if not bool(self.cutout_on.get()):
            return preview
        key = (int(self.cut_tolerance.get()), hash(preview.tobytes()))
        if self._cut_cache_key == key and self._cut_cache_img is not None:
            return self._cut_cache_img
        if not self._cut_busy:
            self._start_cut_worker(preview, key)
        return preview

    def _start_cut_worker(self, preview, key):
        self._cut_busy = True
        gen = self._cut_gen
        tol = int(self.cut_tolerance.get())
        self.status_lbl.config(text="Вырезаю фон… (первый запуск скачивает модель rembg ~170 МБ — окно ответит сразу после)")

        def worker():
            try:
                out = auto_cutout_background(preview, tolerance=tol)
            except Exception:
                out = None
            self.root.after(0, lambda: self._cut_worker_done(gen, key, out))

        threading.Thread(target=worker, daemon=True).start()

    def _cut_worker_done(self, gen, key, out):
        self._cut_busy = False
        if out is None or gen != self._cut_gen:
            return
        self._cut_cache_img = out
        self._cut_cache_key = key
        if self.src_image is not None:
            self.status_lbl.config(text="Фон вырезан (rembg).")
            self._draw_out_canvas()

    def _refresh_preview(self):
        self._preview_job = None
        if self.src_image is None:
            return

        base_img = self._apply_face_morph(self.src_image)
        work = base_img
        if max(base_img.size) > PREVIEW_WORK_MAX:
            k = PREVIEW_WORK_MAX / max(base_img.size)
            work = base_img.resize(
                (max(1, int(base_img.width * k)), max(1, int(base_img.height * k))),
                self._Image.Resampling.BILINEAR,
            )

        if bool(self.raw_mode.get()):
            self.processed_rgba = work.convert("RGBA")
        else:
            self.processed_rgba = process_image(work, self.params, target_size=None)

        pw, ph = self.processed_rgba.size
        fit = min(PREVIEW_MAX / pw, PREVIEW_MAX / ph, 1.0)
        if fit < 1.0:
            preview = self.processed_rgba.resize(
                (max(1, int(pw * fit)), max(1, int(ph * fit))), self._Image.Resampling.LANCZOS
            )
        else:
            preview = self.processed_rgba
        cut = self._apply_cutout_async(preview)

        cw = max(320, self.src_canvas.winfo_width() or 440)
        ch = max(260, self.src_canvas.winfo_height() or 420)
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

        if self.edit_mode == "face" and bool(self.show_points.get()) and self.landmarks:
            for px, py in self.landmarks:
                cx = ox + px * scale
                cy = oy + py * scale
                self.src_canvas.create_oval(cx - 1, cy - 1, cx + 1, cy + 1, fill="#00ff88", outline="")

        self._draw_crop_overlay()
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

    def _wave_label_from_id(self, wave_id: str) -> str:
        mapping = {
            "sine": "sine — Плавный синус",
            "bounce": "bounce — Удар вниз и мягкий отскок",
            "pulse": "pulse — Резкий толчок и пауза",
            "sawtooth": "sawtooth — Плавный подъём, резкий сброс",
            "triangle": "triangle — Равномерно вверх-вниз",
        }
        return mapping.get(str(wave_id).split()[0], "sine — Плавный синус")

    def _calc_bob_offset(self, t: float) -> float:
        import math

        amp = float(self.entry["amp"])
        period = max(0.05, float(self.entry["period"]))
        phase = (t / period) % 1.0
        wave = str(self.entry.get("wave", "sine")).split()[0]

        if wave == "bounce":
            return amp * abs(math.sin(math.pi * phase))
        if wave == "pulse":
            return amp * (math.sin(math.pi * phase) ** 4)
        if wave == "sawtooth":
            return amp * (2.0 * phase - 1.0)
        if wave == "triangle":
            return amp * (1.0 - 4.0 * abs(round(phase - 0.25) - (phase - 0.25)))
        return amp * math.sin(2.0 * math.pi * phase)

    def _draw_out_canvas(self, cut_img=None):
        if self.src_image is None:
            return
        if cut_img is None:
            cut_img = self._cut_cache_img or self.processed_rgba
            if cut_img is None:
                return

        bob = self._calc_bob_offset(self._anim_t)
        scene = self._compose_scene(cut_img, bob)

        mw = max(340, self.out_canvas.winfo_width() or 520)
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
        if self.src_image is None:
            return
        if self.edit_mode == "crop":
            ix, iy = self._src_to_img(event.x, event.y)
            ox, oy, scale = self._src_view
            self._crop_drag = self._crop_press_state(event, ix, iy, ox, oy, scale)
            return
        if self.edit_mode == "face" and FACE_AVAILABLE:
            self._drag_origin = self._src_to_img(event.x, event.y)
            return
        self._drag_origin = (event.x, event.y)
        self._drag_start_pan = (self.params.pan_x, self.params.pan_y)

    def _crop_press_state(self, event, ix, iy, ox, oy, scale):
        if self.crop_rect is not None:
            for name, (hx, hy) in self._crop_handle_points().items():
                sx, sy = ox + hx * scale, oy + hy * scale
                if abs(event.x - sx) <= HANDLE_HIT_PX and abs(event.y - sy) <= HANDLE_HIT_PX:
                    return ("resize", name, dict(zip("ltrb", self.crop_rect)))
            l, t, r, b = self.crop_rect
            if min(l, r) <= ix <= max(l, r) and min(t, b) <= iy <= max(t, b):
                return ("move", ix, iy, self.crop_rect)
        return ("new", ix, iy)

    def _on_src_drag(self, event):
        if self._drag_origin is None and self._crop_drag is None:
            return
        if self.edit_mode == "crop":
            self._crop_drag_move(event)
            return
        if self.edit_mode == "face" and FACE_AVAILABLE:
            return
        dx = event.x - self._drag_origin[0]
        dy = event.y - self._drag_origin[1]
        self.params.pan_x = max(-1.0, min(1.0, self._drag_start_pan[0] - dx / 140.0))
        self.params.pan_y = max(-1.0, min(1.0, self._drag_start_pan[1] - dy / 140.0))
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(20, self._refresh_preview)

    def _crop_drag_move(self, event):
        if self._crop_drag is None or self.src_image is None:
            return
        ix, iy = self._src_to_img(event.x, event.y)
        w, h = self.src_image.size
        kind = self._crop_drag[0]
        if kind == "new":
            _, sx, sy = self._crop_drag
            self.crop_rect = (min(sx, ix), min(sy, iy), max(sx, ix), max(sy, iy))
        elif kind == "move":
            _, px, py, (l, t, r, b) = self._crop_drag
            dx, dy = ix - px, iy - py
            rw, rh = r - l, b - t
            nl = max(0.0, min(w - rw, l + dx))
            nt = max(0.0, min(h - rh, t + dy))
            self.crop_rect = (nl, nt, nl + rw, nt + rh)
        elif kind == "resize":
            _, name, (ol, ot, orr, ob) = self._crop_drag
            l, t, r, b = ol, ot, orr, ob
            if "w" in name:
                l = max(0.0, min(ix, orr - 8))
            if "e" in name:
                r = min(float(w), max(ix, ol + 8))
            if "n" in name:
                t = max(0.0, min(iy, ob - 8))
            if "s" in name:
                b = min(float(h), max(iy, ot + 8))
            self.crop_rect = (l, t, r, b)
        self._update_crop_info()
        self._refresh_preview()

    def _on_src_release(self, event):
        if self.edit_mode == "crop":
            self._crop_drag = None
            return
        self._crop_drag = None
        if self.edit_mode != "face" or not FACE_AVAILABLE or self._drag_origin is None:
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
            self.status_lbl.config(text="Лицо не найдено — нужен dev_tools/face_landmarker.task (мазок применится после распознавания)")
        self._refresh_preview()

    def _on_src_wheel(self, event):
        if self.edit_mode != "effects":
            return
        if isinstance(event, int):
            self._nudge_zoom(0.1 if event > 0 else -0.1)
        else:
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

    def _entry_from_fields(self):
        self.entry["amp"] = float(self.var_amp.get())
        speed = max(0.05, float(self.var_speed.get()))
        self.entry["period"] = round(1.0 / speed, 4)
        self.entry["scale"] = float(self.var_scale.get())
        self.entry["wave"] = self.var_wave.get().split()[0]
        self.entry["text"] = self.entry_text.get()

    def _save(self):
        if self.src_image is None:
            messagebox.showwarning("Нет фото", "Сначала откройте файл изображения.")
            return
        if not self.char_id:
            messagebox.showwarning("Нет персонажа", "Персонаж не выбран.")
            return
        self._entry_from_fields()
        self.root.configure(cursor="watch")
        self.status_lbl.config(text="Сохраняю сцену…")
        self.root.update_idletasks()
        try:
            base_img = self._apply_face_morph(self.src_image)
            if bool(self.raw_mode.get()):
                processed = base_img.convert("RGBA")
            else:
                processed = process_image(base_img, self.params, target_size=None)
            final_img = self._apply_cutout(processed) if bool(self.cutout_on.get()) else processed.convert("RGBA")
        finally:
            self.root.configure(cursor="")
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
                "wave": str(self.entry["wave"]),
                "text": str(self.entry["text"]),
            },
        )
        self.status_lbl.config(text=f"Сохранено: {out_path.name} + запись в bed_scenes.json")
        messagebox.showinfo("Готово", f"Сцена сохранена:\n{out_path}")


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
