"""Графический редактор постельной сцены (Tkinter + image_processor).

Для каждой жительницы: выбрать файл фото, наложить фильтр (те же пресеты и
инструменты, что у редактора концовок), отредактировать кадрирование, а затем
расположить голову на фоне сеновала и вручную настроить покачивание
(амплитуда, период, позиция, масштаб, текст «ах ах»). Результат сохраняется в
``assets/desk_ready/bed/<char_id>.png`` и ``assets/bed_scenes.json``.

Запуск: ``python3 -m dev_tools.bed_scene_editor`` или через ``dev_tools.launcher``.
"""

from __future__ import annotations

import math
from pathlib import Path
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
from typing import Optional

try:
    from dev_tools._common import find_asset_root
    from dev_tools.image_processor import PALETTE_PRESETS, ImageEditParams, compute_crop_box, process_image
    from data.bed_scenes import (
        BED_DEFAULTS,
        bed_image_rel_path,
        load_bed_config,
        save_bed_entry,
    )
    from core.content.roster_db import ROSTER_BLUEPRINTS
except ImportError:
    from _common import find_asset_root
    from image_processor import PALETTE_PRESETS, ImageEditParams, compute_crop_box, process_image
    from bed_scenes import BED_DEFAULTS, bed_image_rel_path, load_bed_config, save_bed_entry
    from roster_db import ROSTER_BLUEPRINTS


CANVAS_BG_SCALE = 0.5  # фон сеновала 1280x720 показывается как 640x360


class BedSceneEditorApp:
    def __init__(self, root: tk.Tk):
        from PIL import Image, ImageTk

        self._Image = Image
        self._ImageTk = ImageTk
        self.root = root
        self.root.title("Редактор постельной сцены (сеновал) — «Заря-12»")
        self.root.geometry("1340x820")
        self.root.configure(bg="#1d1a16")

        self.asset_root = find_asset_root()
        self.config = load_bed_config(self.asset_root)

        females = [b for b in ROSTER_BLUEPRINTS if b.get("gender") == "F"]
        self.chars = [(b["char_id"], b.get("name", b["char_id"])) for b in females]

        self.src_image = None
        self.processed_image = None
        self.params = ImageEditParams(aspect_mode="square", archive_border=False, vignette=0.18, grain=0.08)
        self.preview_job = None
        self._tk_head = None
        self._tk_bg = None
        self._drag_origin = None
        self._anim_t = 0.0
        self._show_processed = False

        self._build_ui()
        if self.chars:
            self._on_char_selected()
        self._animate()

    # ------------------------------------------------------------- UI

    def _build_ui(self) -> None:
        top = ttk.Frame(self.root)
        top.pack(side=tk.TOP, fill=tk.X, padx=8, pady=6)

        ttk.Label(top, text="Жительница:").pack(side=tk.LEFT)
        self.char_var = tk.StringVar(value=self.chars[0][0] if self.chars else "")
        self.char_cb = ttk.Combobox(
            top, textvariable=self.char_var, values=[f"{cid} — {name}" for cid, name in self.chars],
            state="readonly", width=28,
        )
        if self.chars:
            self.char_cb.current(0)
        self.char_cb.pack(side=tk.LEFT, padx=4)
        self.char_cb.bind("<<ComboboxSelect>>", lambda _e: self._on_char_selected())

        ttk.Label(top, text="Фильтр:").pack(side=tk.LEFT, padx=(16, 0))
        self.palette_var = tk.StringVar(value="original")
        palette_cb = ttk.Combobox(
            top, textvariable=self.palette_var,
            values=[f"{k} — {v['label']}" for k, v in PALETTE_PRESETS.items()],
            state="readonly", width=30,
        )
        palette_cb.current(0)
        palette_cb.pack(side=tk.LEFT, padx=4)
        palette_cb.bind("<<ComboboxSelect>>", lambda _e: self._on_palette_selected())

        ttk.Button(top, text="Загрузить фото…", command=self._load_photo).pack(side=tk.LEFT, padx=(16, 4))
        ttk.Button(top, text="Сохранить сцену", command=self._save).pack(side=tk.LEFT, padx=4)

        main = ttk.Frame(self.root)
        main.pack(side=tk.TOP, fill=tk.BOTH, expand=True)

        self.left = tk.Canvas(main, width=480, height=560, bg="#12100d", highlightthickness=1, highlightbackground="#5a4a2e")
        self.left.pack(side=tk.LEFT, padx=8, pady=6)
        self.left.bind("<ButtonPress-1>", self._src_press)
        self.left.bind("<B1-Motion>", self._src_drag)
        self.left.bind("<MouseWheel>", self._src_wheel)
        self.left.bind("<Button-4>", self._src_wheel)
        self.left.bind("<Button-5>", self._src_wheel)

        right = ttk.Frame(main)
        right.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        self.bed_canvas = tk.Canvas(right, width=640, height=360, bg="#0b0d12", highlightthickness=1, highlightbackground="#5a4a2e")
        self.bed_canvas.pack(padx=8, pady=6)
        self.bed_canvas.bind("<ButtonPress-1>", self._bed_press)
        self.bed_canvas.bind("<B1-Motion>", self._bed_drag)
        self.bed_canvas.bind("<MouseWheel>", self._bed_wheel)
        self.bed_canvas.bind("<Button-4>", self._bed_wheel)
        self.bed_canvas.bind("<Button-5>", self._bed_wheel)

        ctr = ttk.Frame(right)
        ctr.pack(fill=tk.X, padx=8)
        self.amp_var = tk.DoubleVar(value=BED_DEFAULTS["amp"])
        self.period_var = tk.DoubleVar(value=BED_DEFAULTS["period"])
        self.scale_var = tk.DoubleVar(value=BED_DEFAULTS["scale"])
        self.text_var = tk.StringVar(value=BED_DEFAULTS["text"])
        for label, var, frm, to, res in (
            ("Амплитуда, px", self.amp_var, 0, 40, 0.5),
            ("Период, с", self.period_var, 0.2, 3.0, 0.05),
            ("Масштаб головы", self.scale_var, 0.2, 3.0, 0.05),
        ):
            col = ttk.Frame(ctr)
            col.pack(side=tk.LEFT, padx=8)
            ttk.Label(col, text=label).pack()
            ttk.Scale(col, from_=frm, to=to, variable=var, length=170).pack()
        ttk.Label(ctr, text="Текст («ах ах»)").pack(side=tk.LEFT, padx=8)
        ttk.Entry(ctr, textvariable=self.text_var, width=24).pack(side=tk.LEFT)

        self.hint = ttk.Label(
            right,
            text="Слева: фото — колесо зум, ЛКМ перетаскивание. Справа: раскладка на сеновале — "
                 "ЛКМ двигает голову, колесо масштабирует. Анимация покачивания идёт вживую.",
            wraplength=620, justify=tk.LEFT,
        )
        self.hint.pack(fill=tk.X, padx=8, pady=4)

    # ------------------------------------------------------------- фото

    def _current_char_id(self) -> str:
        idx = self.char_cb.current()
        return self.chars[idx][0] if 0 <= idx < len(self.chars) else ""

    def _on_char_selected(self) -> None:
        cid = self._current_char_id()
        entry = self.config.get("characters", {}).get(cid) or {}
        self.amp_var.set(float(entry.get("amp", BED_DEFAULTS["amp"])))
        self.period_var.set(float(entry.get("period", BED_DEFAULTS["period"])))
        self.scale_var.set(float(entry.get("scale", BED_DEFAULTS["scale"])))
        self.text_var.set(str(entry.get("text", BED_DEFAULTS["text"])))
        existing = self.asset_root / bed_image_rel_path(cid)
        if existing.exists():
            self.processed_image = self._Image.open(existing).convert("RGBA")
            self._show_processed = True
            self._render_src_panel()
        elif self.src_image is not None:
            self._reprocess()

    def _on_palette_selected(self) -> None:
        self._reprocess()

    def _load_photo(self) -> None:
        path = filedialog.askopenfilename(filetypes=[("Изображения", "*.png *.jpg *.jpeg *.webp *.bmp")])
        if not path:
            return
        self.src_image = self._Image.open(path).convert("RGB")
        self.params = ImageEditParams(
            aspect_mode="square", palette=self.palette_var.get().split(" — ")[0],
            archive_border=False, vignette=0.18, grain=0.08,
        )
        self._reprocess()

    def _reprocess(self) -> None:
        if self.src_image is None:
            return
        self.params.palette = self.palette_var.get().split(" — ")[0]
        self.processed_image = process_image(self.src_image, self.params, target_size=(420, 420)).convert("RGBA")
        self._show_processed = True
        self._render_src_panel()

    def _src_press(self, e) -> None:
        self._drag_origin = (e.x, e.y, self.params.pan_x, self.params.pan_y)

    def _src_drag(self, e) -> None:
        if self._drag_origin is None or self.src_image is None:
            return
        ox, oy, px, py = self._drag_origin
        self.params.pan_x = px + (e.x - ox)
        self.params.pan_y = py - (e.y - oy)
        if self.preview_job:
            self.root.after_cancel(self.preview_job)
        self.preview_job = self.root.after(60, self._reprocess)

    def _src_wheel(self, e) -> None:
        if self.src_image is None:
            return
        step = 1.1 if getattr(e, "delta", 0) > 0 or e.num == 4 else 0.9
        self.params.zoom = max(1.0, min(8.0, self.params.zoom * step))
        self._reprocess()

    def _render_src_panel(self) -> None:
        self.left.delete("all")
        if self.processed_image is None:
            self.left.create_text(240, 280, text="Загрузите фото…", fill="#8a7a5a", font=("TkDefaultFont", 12))
            return
        img = self.processed_image.copy()
        img.thumbnail((460, 540))
        self._tk_head = self._ImageTk.PhotoImage(img)
        self.left.create_image(240, 280, image=self._tk_head)

    # ------------------------------------------------------------- сеновал

    def _bed_press(self, e) -> None:
        scene = self._entry_dict()
        self._drag_origin = (e.x, e.y, scene["x"], scene["y"])

    def _bed_drag(self, e) -> None:
        if self._drag_origin is None:
            return
        ox, oy, sx, sy = self._drag_origin
        self.amp_pos_x = sx + (e.x - ox) / CANVAS_BG_SCALE
        self.amp_pos_y = sy - (e.y - oy) / CANVAS_BG_SCALE
        self._drag_origin = (e.x, e.y, self.amp_pos_x, self.amp_pos_y)

    def _bed_wheel(self, e) -> None:
        step = 1.05 if getattr(e, "delta", 0) > 0 or e.num == 4 else 0.95
        self.scale_var.set(max(0.2, min(3.0, self.scale_var.get() * step)))

    def _entry_dict(self) -> dict:
        if not hasattr(self, "amp_pos_x"):
            self.amp_pos_x = float(self.config.get("x", 640))
            self.amp_pos_y = float(self.config.get("y", 350))
        return {
            "x": float(getattr(self, "amp_pos_x", 640.0)),
            "y": float(getattr(self, "amp_pos_y", 350.0)),
        }

    def _animate(self) -> None:
        self._anim_t += 0.033
        self._render_bed_panel()
        self.root.after(33, self._animate)

    def _render_bed_panel(self) -> None:
        if self._tk_bg is None:
            bg_path = self.asset_root / "desk_ready" / "hayloft_bg.png"
            if not bg_path.exists():
                return
            bg = self._Image.open(bg_path).convert("RGB")
            bg = bg.resize((640, 360))
            self._tk_bg = self._ImageTk.PhotoImage(bg)
        c = self.bed_canvas
        c.delete("all")
        c.create_image(0, 0, image=self._tk_bg, anchor=tk.NW)

        if self.processed_image is None:
            c.create_text(320, 180, text="Нет обработанного фото", fill="#8a7a5a")
            return

        entry = self._entry_dict()
        scale = float(self.scale_var.get()) * CANVAS_BG_SCALE
        amp = float(self.amp_var.get()) * CANVAS_BG_SCALE
        period = max(0.2, float(self.period_var.get()))
        offset = amp * math.sin(2.0 * math.pi * self._anim_t / period)
        head = self.processed_image.copy()
        w, h = head.size
        head = head.resize((max(8, int(w * scale)), max(8, int(h * scale))), self._Image.LANCZOS)
        self._tk_head_bed = self._ImageTk.PhotoImage(head)
        cx = entry["x"] * CANVAS_BG_SCALE
        cy = (entry["y"] + offset) * CANVAS_BG_SCALE
        c.create_image(cx, cy, image=self._tk_head_bed, anchor=tk.CENTER)
        c.create_text(
            8, 344, anchor=tk.W, fill="#c8b890",
            text=f"x={entry['x']:.0f} y={entry['y']:.0f} amp={self.amp_var.get():.1f}px период={period:.2f}с",
        )

    # ------------------------------------------------------------- save

    def _save(self) -> None:
        cid = self._current_char_id()
        if not cid:
            messagebox.showerror("Ошибка", "Не выбрана жительница.")
            return
        if self.processed_image is None:
            messagebox.showerror("Ошибка", "Нет обработанного фото — загрузите файл.")
            return
        out_dir = self.asset_root / "desk_ready" / "bed"
        out_dir.mkdir(parents=True, exist_ok=True)
        self.processed_image.save(out_dir / f"{cid}.png")
        entry = {
            **self._entry_dict(),
            "scale": round(float(self.scale_var.get()), 3),
            "amp": round(float(self.amp_var.get()), 2),
            "period": round(float(self.period_var.get()), 3),
            "text": self.text_var.get() or "ах ах...",
        }
        save_bed_entry(self.asset_root, cid, entry)
        messagebox.showinfo("Готово", f"Сцена сохранена:\n{out_dir / f'{cid}.png'}\nassets/bed_scenes.json [{cid}]")


def main() -> int:
    root = tk.Tk()
    BedSceneEditorApp(root)
    root.mainloop()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
