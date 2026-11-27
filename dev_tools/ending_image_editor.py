"""Графический редактор картинок для концовок и сцен игры (Tkinter + image_processor)."""

from __future__ import annotations

from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

try:
    from dev_tools._common import find_asset_root
    from dev_tools.image_processor import (
        ASPECT_PRESETS,
        IMAGE_SLOTS,
        PALETTE_PRESETS,
        ImageEditParams,
        compute_crop_box,
        get_slot_by_id,
        load_endings_metadata,
        make_sample_scene_image,
        process_image,
        render_ending_dossier_preview,
        save_to_slot,
    )
except ImportError:
    from _common import find_asset_root
    from image_processor import (
        ASPECT_PRESETS,
        IMAGE_SLOTS,
        PALETTE_PRESETS,
        ImageEditParams,
        compute_crop_box,
        get_slot_by_id,
        load_endings_metadata,
        make_sample_scene_image,
        process_image,
        render_ending_dossier_preview,
        save_to_slot,
    )


class EndingImageEditorApp:
    def __init__(self, root: tk.Tk):
        from PIL import Image, ImageTk

        self._Image = Image
        self._ImageTk = ImageTk
        self.root = root
        self.root.title("Редактор картинок концовок и сцен — «Заря-12»")
        self.root.geometry("1260x780")
        self.root.configure(bg="#201d19")

        self.asset_root = find_asset_root()
        self.endings_cfg = load_endings_metadata(self.asset_root / "endings_config.json")

        self.current_slot_id: str = IMAGE_SLOTS[0]["slot_id"]
        self.src_image: Optional[Image.Image] = None
        self.src_preview_image: Optional[Image.Image] = None
        self.processed_image: Optional[Image.Image] = None
        self.preview_mode = tk.StringVar(value="after")  # after | split | dossier
        self.params = ImageEditParams()

        self._tk_src_preview = None
        self._tk_out_preview = None
        self._drag_origin = None
        self._drag_start_pan = (0.0, 0.0)
        self._preview_job = None

        self._build_ui()
        self._load_slot(self.current_slot_id)

    def _build_ui(self):
        top = tk.Frame(self.root, bg="#2b2620", pady=6, padx=10)
        top.pack(fill=tk.X)

        tk.Label(top, text="Слот:", fg="#eadbb8", bg="#2b2620", font=("Arial", 10, "bold")).pack(side=tk.LEFT)
        self.slot_combo = ttk.Combobox(
            top,
            values=[f"{s['slot_id']} — {s['label']}" for s in IMAGE_SLOTS],
            width=58,
            state="readonly",
        )
        self.slot_combo.current(0)
        self.slot_combo.pack(side=tk.LEFT, padx=8)
        self.slot_combo.bind("<<ComboboxSelected>>", self._on_slot_selected)

        tk.Button(top, text="Открыть файл...", command=self._open_file, bg="#4d4438", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="Сгенерировать макет", command=self._generate_sample, bg="#4d4438", fg="#fff").pack(side=tk.LEFT, padx=4)
        tk.Button(top, text="Сохранить в слот", command=self._save_current, bg="#2f6b47", fg="#fff", font=("Arial", 10, "bold")).pack(side=tk.RIGHT, padx=4)

        body = tk.Frame(self.root, bg="#201d19")
        body.pack(fill=tk.BOTH, expand=True, padx=10, pady=8)

        # Левый холст: исходник и рамка кадрирования (перетаскивается ЛКМ)
        left_frame = tk.LabelFrame(body, text="Исходник и кадрирование (ЛКМ: двигать область, колесо: зум)", fg="#eadbb8", bg="#26221d")
        left_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=(0, 6))
        self.src_canvas = tk.Canvas(left_frame, bg="#171411", highlightthickness=0, width=440, height=420)
        self.src_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)
        self.src_canvas.bind("<ButtonPress-1>", self._on_src_press)
        self.src_canvas.bind("<B1-Motion>", self._on_src_drag)
        self.src_canvas.bind("<MouseWheel>", self._on_src_wheel)
        self.src_canvas.bind("<Button-4>", lambda e: self._nudge_zoom(0.1))
        self.src_canvas.bind("<Button-5>", lambda e: self._nudge_zoom(-0.1))

        # Центральный холст: результат / превью постановления
        mid_frame = tk.LabelFrame(body, text="Предпросмотр результата", fg="#eadbb8", bg="#26221d")
        mid_frame.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=6)
        mode_bar = tk.Frame(mid_frame, bg="#26221d")
        mode_bar.pack(fill=tk.X, padx=6, pady=2)
        for val, txt in (("after", "Готовая картинка"), ("split", "До / После"), ("dossier", "На бланке концовки")):
            tk.Radiobutton(
                mode_bar,
                text=txt,
                variable=self.preview_mode,
                value=val,
                command=self._refresh_preview,
                bg="#26221d",
                fg="#eadbb8",
                selectcolor="#3a332b",
            ).pack(side=tk.LEFT, padx=6)
        self.out_canvas = tk.Canvas(mid_frame, bg="#171411", highlightthickness=0, width=460, height=420)
        self.out_canvas.pack(fill=tk.BOTH, expand=True, padx=6, pady=6)

        # Правая панель настроек
        ctrl = tk.LabelFrame(body, text="Параметры стиля и метаданных", fg="#eadbb8", bg="#26221d", width=310)
        ctrl.pack(side=tk.RIGHT, fill=tk.Y, padx=(6, 0))
        ctrl.pack_propagate(False)

        self.var_aspect = tk.StringVar(value=self.params.aspect_mode)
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

        self._add_combo(ctrl, "Пропорция:", self.var_aspect, list(ASPECT_PRESETS.keys()))
        self._add_combo(ctrl, "Палитра:", self.var_palette, list(PALETTE_PRESETS.keys()))
        self._add_slider(ctrl, "Зум:", self.var_zoom, 1.0, 3.5, 0.05)
        self._add_slider(ctrl, "Яркость:", self.var_bright, 0.4, 1.6, 0.05)
        self._add_slider(ctrl, "Контраст:", self.var_contrast, 0.5, 2.2, 0.05)
        self._add_slider(ctrl, "Резкость:", self.var_sharp, 0.2, 2.5, 0.1)
        self._add_slider(ctrl, "Виньетка:", self.var_vignette, 0.0, 1.0, 0.05)
        self._add_slider(ctrl, "Зерно плёнки:", self.var_grain, 0.0, 0.5, 0.02)
        self._add_slider(ctrl, "Квантование (0=выкл):", self.var_colors, 0, 24, 1)
        self._add_slider(ctrl, "Пиксель-ширина (0=выкл):", self.var_pixel_w, 0, 640, 20)

        chk_frame = tk.Frame(ctrl, bg="#26221d")
        chk_frame.pack(fill=tk.X, padx=8, pady=4)
        for text, var in (
            ("Сканлайны печати", self.var_scanlines),
            ("Архивная фото-рамка", self.var_border),
            ("Отразить по X", self.var_flip_x),
        ):
            tk.Checkbutton(
                chk_frame,
                text=text,
                variable=var,
                command=self._on_param_change,
                bg="#26221d",
                fg="#eadbb8",
                selectcolor="#3a332b",
                anchor="w",
            ).pack(fill=tk.X)

        tk.Label(ctrl, text="Заголовок постановления:", fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X, padx=8, pady=(8, 0))
        self.entry_title = tk.Entry(ctrl, bg="#171411", fg="#f3e6c8", insertbackground="#fff")
        self.entry_title.pack(fill=tk.X, padx=8, pady=2)

        tk.Label(ctrl, text="Подпись под фото (caption):", fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X, padx=8, pady=(4, 0))
        self.entry_caption = tk.Entry(ctrl, bg="#171411", fg="#f3e6c8", insertbackground="#fff")
        self.entry_caption.pack(fill=tk.X, padx=8, pady=2)

        self.status_lbl = tk.Label(self.root, text="Готов", fg="#9fd9ad", bg="#201d19", anchor="w", padx=12)
        self.status_lbl.pack(fill=tk.X, pady=(0, 6))

    def _add_combo(self, parent, label: str, var: tk.StringVar, values: list):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=3)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", width=12, anchor="w").pack(side=tk.LEFT)
        cb = ttk.Combobox(row, textvariable=var, values=values, state="readonly", width=18)
        cb.pack(side=tk.RIGHT, fill=tk.X, expand=True)
        cb.bind("<<ComboboxSelected>>", lambda _e: self._on_param_change())

    def _add_slider(self, parent, label: str, var, lo: float, hi: float, res: float):
        row = tk.Frame(parent, bg="#26221d")
        row.pack(fill=tk.X, padx=8, pady=1)
        tk.Label(row, text=label, fg="#cbb892", bg="#26221d", anchor="w").pack(fill=tk.X)
        sc = tk.Scale(
            row,
            variable=var,
            from_=lo,
            to=hi,
            resolution=res,
            orient=tk.HORIZONTAL,
            command=lambda _v: self._on_param_change(debounced=True),
            bg="#26221d",
            fg="#eadbb8",
            troughcolor="#171411",
            highlightthickness=0,
        )
        sc.pack(fill=tk.X)

    def _on_slot_selected(self, _evt=None):
        idx = self.slot_combo.current()
        if 0 <= idx < len(IMAGE_SLOTS):
            self._load_slot(IMAGE_SLOTS[idx]["slot_id"])

    def _rebuild_src_preview(self):
        if self.src_image is None:
            self.src_preview_image = None
            return
        w, h = self.src_image.size
        m = max(w, h)
        if m > 680:
            sc = 680.0 / m
            self.src_preview_image = self.src_image.resize((max(1, int(w * sc)), max(1, int(h * sc))), self._Image.Resampling.BILINEAR)
        else:
            self.src_preview_image = self.src_image

    def _load_slot(self, slot_id: str):
        self.current_slot_id = slot_id
        slot = get_slot_by_id(slot_id)
        if slot is None:
            return
        self.var_aspect.set(slot["default_aspect"])
        self.params.aspect_mode = slot["default_aspect"]

        target_file = self.asset_root / slot["rel_path"]
        if target_file.exists():
            self.src_image = self._Image.open(target_file).convert("RGB")
            self.status_lbl.config(text=f"Загружен существующий файл: {slot['rel_path']}")
        else:
            self.src_image = make_sample_scene_image(slot_id)
            self.status_lbl.config(text=f"Файл {slot['rel_path']} не найден — показан макет")
        self._rebuild_src_preview()

        if slot["category"] == "ending" and slot["ending_code"]:
            edef = self.endings_cfg.get("endings", {}).get(slot["ending_code"], {})
            self.entry_title.config(state=tk.NORMAL)
            self.entry_caption.config(state=tk.NORMAL)
            self.entry_title.delete(0, tk.END)
            self.entry_title.insert(0, edef.get("title", ""))
            self.entry_caption.delete(0, tk.END)
            self.entry_caption.insert(0, edef.get("image_caption", ""))
        else:
            self.entry_title.delete(0, tk.END)
            self.entry_caption.delete(0, tk.END)
            self.entry_title.config(state=tk.DISABLED)
            self.entry_caption.config(state=tk.DISABLED)

        self._refresh_preview()

    def _open_file(self):
        chosen = filedialog.askopenfilename(
            title="Выберите изображение",
            filetypes=[("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp *.avif"), ("Все файлы", "*.*")],
        )
        if not chosen:
            return
        self.src_image = self._Image.open(chosen).convert("RGB")
        self._rebuild_src_preview()
        self.params.pan_x = 0.0
        self.params.pan_y = 0.0
        self.var_zoom.set(1.0)
        self.status_lbl.config(text=f"Открыт исходник: {Path(chosen).name}")
        self._refresh_preview()

    def _generate_sample(self):
        self.src_image = make_sample_scene_image(self.current_slot_id)
        self._rebuild_src_preview()
        self.status_lbl.config(text=f"Создан макет для {self.current_slot_id}")
        self._refresh_preview()

    def _on_param_change(self, debounced: bool = False):
        self.params.aspect_mode = self.var_aspect.get()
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
        if debounced:
            if self._preview_job is not None:
                self.root.after_cancel(self._preview_job)
            self._preview_job = self.root.after(30, self._refresh_preview)
        else:
            self._refresh_preview()

    def _on_src_press(self, event):
        self._drag_origin = (event.x, event.y)
        self._drag_start_pan = (self.params.pan_x, self.params.pan_y)

    def _on_src_drag(self, event):
        if self._drag_origin is None:
            return
        dx = event.x - self._drag_origin[0]
        dy = event.y - self._drag_origin[1]
        self.params.pan_x = max(-1.0, min(1.0, self._drag_start_pan[0] - dx / 140.0))
        self.params.pan_y = max(-1.0, min(1.0, self._drag_start_pan[1] - dy / 140.0))
        if self._preview_job is not None:
            self.root.after_cancel(self._preview_job)
        self._preview_job = self.root.after(20, self._refresh_preview)

    def _on_src_wheel(self, event):
        delta = 0.1 if event.delta > 0 else -0.1
        self._nudge_zoom(delta)

    def _nudge_zoom(self, delta: float):
        nz = max(1.0, min(3.5, round(float(self.var_zoom.get()) + delta, 2)))
        self.var_zoom.set(nz)
        self._on_param_change()

    def _refresh_preview(self):
        self._preview_job = None
        if self.src_image is None:
            return
        slot = get_slot_by_id(self.current_slot_id)
        raw_target = slot["target_size"] if slot else (918, 582)
        # Интерактивное превью в ~480px ширины для мгновенного отклика; при сохранении всегда full-res
        prev_w = min(520, raw_target[0])
        prev_h = max(64, round(prev_w * raw_target[1] / max(1, raw_target[0])))
        src_prev = self.src_preview_image or self.src_image
        self.processed_image = process_image(src_prev, self.params, target_size=(prev_w, prev_h))

        # 1. Левый холст (исходник + рамка crop)
        cw = max(320, self.src_canvas.winfo_width() or 420)
        ch = max(260, self.src_canvas.winfo_height() or 400)
        scale = min((cw - 20) / src_prev.width, (ch - 20) / src_prev.height)
        dw = max(1, int(src_prev.width * scale))
        dh = max(1, int(src_prev.height * scale))
        ox = (cw - dw) // 2
        oy = (ch - dh) // 2

        src_thumb = src_prev.resize((dw, dh), self._Image.Resampling.BILINEAR)
        self._tk_src_preview = self._ImageTk.PhotoImage(src_thumb)
        self.src_canvas.delete("all")
        self.src_canvas.create_image(ox, oy, anchor=tk.NW, image=self._tk_src_preview)

        preset_sz = ASPECT_PRESETS.get(self.params.aspect_mode)
        ratio = (preset_sz[0] / float(preset_sz[1])) if preset_sz else None
        l, t, r, b = compute_crop_box(
            src_prev.width,
            src_prev.height,
            ratio,
            self.params.zoom,
            self.params.pan_x,
            self.params.pan_y,
        )
        self.src_canvas.create_rectangle(
            ox + l * scale,
            oy + t * scale,
            ox + r * scale,
            oy + b * scale,
            outline="#38f29e",
            width=2,
        )

        # 2. Правый холст (Готовая / До-После / На бланке концовки)
        mw = max(340, self.out_canvas.winfo_width() or 440)
        mh = max(260, self.out_canvas.winfo_height() or 400)
        mode = self.preview_mode.get()
        if mode == "dossier":
            show_img = render_ending_dossier_preview(
                self.processed_image,
                self.entry_title.get(),
                self.entry_caption.get(),
            )
        elif mode == "split":
            out_rgb = self.processed_image.convert("RGB")
            cropped_orig = src_prev.crop((l, t, r, b)).resize(out_rgb.size, self._Image.Resampling.BILINEAR)
            half = out_rgb.width // 2
            show_img = out_rgb.copy()
            show_img.paste(cropped_orig.crop((0, 0, half, out_rgb.height)), (0, 0))
        else:
            show_img = self.processed_image

        mscale = min((mw - 20) / show_img.width, (mh - 20) / show_img.height)
        mdw = max(1, int(show_img.width * mscale))
        mdh = max(1, int(show_img.height * mscale))
        out_thumb = show_img.resize((mdw, mdh), self._Image.Resampling.BILINEAR)
        self._tk_out_preview = self._ImageTk.PhotoImage(out_thumb)
        self.out_canvas.delete("all")
        self.out_canvas.create_image(mw // 2, mh // 2, anchor=tk.CENTER, image=self._tk_out_preview)

    def _save_current(self):
        if self.src_image is None:
            return
        slot = get_slot_by_id(self.current_slot_id)
        if slot is None:
            return
        title = self.entry_title.get() if slot["category"] == "ending" else None
        caption = self.entry_caption.get() if slot["category"] == "ending" else None
        out = save_to_slot(
            self.src_image,
            self.current_slot_id,
            params=self.params,
            title=title,
            image_caption=caption,
            asset_root=self.asset_root,
        )
        self.endings_cfg = load_endings_metadata(self.asset_root / "endings_config.json")
        self.status_lbl.config(text=f"Сохранено: {out}")
        messagebox.showinfo("Сохранено", f"Изображение сохранено:\n{out}")


def main():
    root = tk.Tk()
    EndingImageEditorApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
