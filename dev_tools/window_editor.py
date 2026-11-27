import tkinter as tk
from pathlib import Path
import numpy as np
from PIL import Image, ImageEnhance, ImageOps, ImageTk

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

PALETTES = {
    "Настольная лампа (Тёплый)": ((18, 12, 8), (235, 200, 145)),
    "Тёмный кабинет (Приглушённый)": ((12, 9, 6), (175, 148, 108)),
    "Нуарный кабинет (Ч/Б)": ((12, 12, 12), (225, 225, 225)),
    "Старое досье (Сепия)": ((28, 16, 8), (240, 210, 155)),
}


def find_asset_dir():
    return find_asset_root()

class WindowCutoutEditor:
    def __init__(self, root):
        self.root = root
        self.root.title("Окошко дежурного — Вырезание стекла и стиль")
        self.root.geometry("1240x840")
        self.root.configure(bg="#1b1b1b")

        asset_root = find_asset_dir()
        self.raw_dir = asset_root / "raw_props"
        self.out_dir = asset_root / "props_ready"

        self.files = self.scan_files()
        self.idx = 0
        self.orig_rgba = None
        self.work_rgba = None
        self.work_preview_rgba = None
        self.final_rgba = None
        self.tk_photo = None
        self._update_job = None

        self.drag_start = None
        self.temp_rect_id = None
        self.disp_scale = 1.0
        self.disp_offset = (0, 0)

        self.pal_var = tk.StringVar(value="Настольная лампа (Тёплый)")
        self.style_on = tk.BooleanVar(value=True)
        self.scanlines = tk.BooleanVar(value=True)
        self.pix_w = tk.IntVar(value=360)
        self.contrast = tk.DoubleVar(value=1.7)
        self.brightness = tk.DoubleVar(value=1.0)
        self.colors = tk.IntVar(value=6)

        self.build_ui()
        if self.files:
            self.load_image()
        else:
            self.info_lbl.config(text=f"Кинь фото окошка в папку: {self.raw_dir}")

    def scan_files(self):
        if not self.raw_dir.exists():
            return []
        exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        return sorted([p for p in self.raw_dir.rglob("*") if p.is_file() and p.suffix.lower() in exts])

    def build_ui(self):
        left = tk.Frame(self.root, bg="#121212")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        top = tk.Frame(left, bg="#121212")
        top.pack(fill=tk.X, pady=4)
        self.info_lbl = tk.Label(top, text="", fg="#00ffaa", bg="#121212", font=("Consolas", 10, "bold"))
        self.info_lbl.pack(side=tk.LEFT)

        tk.Button(top, text="🔄 Обновить папку", command=self.refresh_files, bg="#333", fg="white", padx=8).pack(side=tk.RIGHT)

        self.canvas = tk.Canvas(left, bg="#181c20", highlightthickness=1, highlightbackground="#333", cursor="crosshair")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.canvas.bind("<Configure>", lambda e: self.render_preview())
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<B1-Motion>", self.on_mouse_drag)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

        nav = tk.Frame(left, bg="#121212")
        nav.pack(fill=tk.X, pady=6)
        tk.Button(nav, text="⬅ Назад", command=self.prev_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=3)
        tk.Button(nav, text="Далее ➡", command=self.next_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=3)
        tk.Button(nav, text="💾 Сохранить PNG (S)", command=self.save_image, bg="#1f7a4c", fg="white", font=("Arial", 10, "bold"), padx=14, pady=6).pack(side=tk.RIGHT, padx=3)

        right = tk.Frame(self.root, bg="#1e1e1e", width=400)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 10), pady=10)
        right.pack_propagate(False)

        tk.Label(right, text="1. ВЫРЕЗАНИЕ СТЕКЛА", fg="#00ffaa", bg="#282828", font=("Arial", 9, "bold"), pady=6).pack(fill=tk.X)
        tk.Label(right, text="Зажми ЛКМ на фото и растяни рамку по стеклу.\nВыделенная область станет прозрачной.", fg="#ccc", bg="#1e1e1e", font=("Arial", 9)).pack(pady=6)
        tk.Button(right, text="↩ Вернуть стекло (Сброс выреза)", command=self.reset_cutout, bg="#5a2d2d", fg="white", pady=6).pack(fill=tk.X, pady=4)

        tk.Label(right, text="2. СТИЛЬ И ЦВЕТ КАБИНЕТА", fg="#00ffaa", bg="#282828", font=("Arial", 9, "bold"), pady=6).pack(fill=tk.X, pady=(12, 6))
        for p_name in PALETTES.keys():
            tk.Radiobutton(right, text=p_name, variable=self.pal_var, value=p_name, command=self.update_image,
                           bg="#1e1e1e", fg="white", selectcolor="#333").pack(anchor="w")

        tk.Checkbutton(right, text="Включить дизеринг и свет", variable=self.style_on, command=self.update_image,
                       bg="#1e1e1e", fg="white", selectcolor="#333").pack(anchor="w", pady=(8, 2))
        tk.Checkbutton(right, text="Горизонтальные полосы (как на лицах)", variable=self.scanlines, command=self.update_image,
                       bg="#1e1e1e", fg="#00ffaa", selectcolor="#333").pack(anchor="w", pady=2)

        self.add_slider(right, self.pix_w, "Чёткость пикселей", 160, 640, 10)
        self.add_slider(right, self.contrast, "Контраст", 0.6, 3.5, 0.1)
        self.add_slider(right, self.brightness, "Яркость", 0.4, 1.8, 0.05)
        self.add_slider(right, self.colors, "Цветов дизеринга", 2, 16, 1)

        self.root.bind("<s>", lambda e: self.save_image())
        self.root.bind("<S>", lambda e: self.save_image())

    def add_slider(self, parent, var, label, f_min, f_max, res):
        tk.Label(parent, text=label, fg="#ddd", bg="#1e1e1e", font=("Arial", 9)).pack(anchor="w", pady=(4, 0))
        tk.Scale(parent, variable=var, from_=f_min, to=f_max, resolution=res, orient=tk.HORIZONTAL,
                 bg="#1e1e1e", fg="white", highlightthickness=0, troughcolor="#333", command=lambda v: self._schedule_update()).pack(fill=tk.X)

    def _schedule_update(self):
        if self._update_job is not None:
            self.root.after_cancel(self._update_job)
        self._update_job = self.root.after(35, self.update_image)

    def _rebuild_work_preview(self):
        if self.work_rgba is None:
            self.work_preview_rgba = None
            return
        w, h = self.work_rgba.size
        m = max(w, h)
        if m > 720:
            sc = 720.0 / m
            self.work_preview_rgba = self.work_rgba.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.Resampling.LANCZOS)
        else:
            self.work_preview_rgba = self.work_rgba

    def refresh_files(self):
        self.files = self.scan_files()
        if self.files:
            self.idx = min(self.idx, len(self.files) - 1)
            self.load_image()

    def load_image(self):
        if not self.files:
            return
        p = self.files[self.idx]
        self.orig_rgba = Image.open(p).convert("RGBA")
        self.work_rgba = self.orig_rgba.copy()
        self._rebuild_work_preview()
        self.update_image()

    def reset_cutout(self):
        if self.orig_rgba is not None:
            self.work_rgba = self.orig_rgba.copy()
            self._rebuild_work_preview()
            self.update_image()

    def on_mouse_down(self, event):
        if self.work_rgba is None:
            return
        self.drag_start = (event.x, event.y)
        if self.temp_rect_id:
            self.canvas.delete(self.temp_rect_id)
            self.temp_rect_id = None

    def on_mouse_drag(self, event):
        if self.drag_start is None:
            return
        if self.temp_rect_id:
            self.canvas.delete(self.temp_rect_id)
        x0, y0 = self.drag_start
        self.temp_rect_id = self.canvas.create_rectangle(x0, y0, event.x, event.y, outline="#ff3355", width=2, dash=(4, 4))

    def on_mouse_up(self, event):
        if self.drag_start is None or self.work_rgba is None:
            return
        x0, y0 = self.drag_start
        x1, y1 = event.x, event.y
        self.drag_start = None
        if self.temp_rect_id:
            self.canvas.delete(self.temp_rect_id)
            self.temp_rect_id = None

        ox, oy = self.disp_offset
        sc = max(1e-5, self.disp_scale)
        # пересчитываем координаты из preview в full work_rgba
        pw, ph = (self.final_rgba.size if self.final_rgba is not None else self.work_rgba.size)
        fw, fh = self.work_rgba.size
        kx = fw / max(1, pw)
        ky = fh / max(1, ph)

        ix0, iy0 = ((x0 - ox) / sc) * kx, ((y0 - oy) / sc) * ky
        ix1, iy1 = ((x1 - ox) / sc) * kx, ((y1 - oy) / sc) * ky

        left = max(0, int(min(ix0, ix1)))
        right = min(fw, int(max(ix0, ix1)))
        top = max(0, int(min(iy0, iy1)))
        bottom = min(fh, int(max(iy0, iy1)))

        if (right - left) < 10 or (bottom - top) < 10:
            return

        arr = np.array(self.work_rgba)
        arr[top:bottom, left:right, 3] = 0
        self.work_rgba = Image.fromarray(arr, mode="RGBA")
        self._rebuild_work_preview()
        self.update_image()

    def _process_rgba(self, src_img: Image.Image) -> Image.Image:
        w, h = src_img.size
        if not self.style_on.get():
            return src_img.copy()

        r, g, b, a = src_img.split()
        gray = Image.merge("RGB", (r, g, b)).convert("L")
        gray = ImageEnhance.Brightness(gray).enhance(self.brightness.get())
        gray = ImageEnhance.Contrast(gray).enhance(self.contrast.get())

        nw = max(80, int(self.pix_w.get()))
        nh = max(80, int(nw * (h / w)))
        small = gray.resize((nw, nh), Image.Resampling.BILINEAR)
        small_a = a.resize((nw, nh), Image.Resampling.NEAREST)

        dith = small.convert("P", palette=Image.Palette.ADAPTIVE, colors=max(2, int(self.colors.get()))).convert("L")
        dark_c, light_c = PALETTES.get(self.pal_var.get(), ((18, 12, 8), (235, 200, 145)))
        colored = ImageOps.colorize(dith, black=dark_c, white=light_c)

        colored = colored.resize((w, h), Image.Resampling.NEAREST)
        final_a = small_a.resize((w, h), Image.Resampling.NEAREST)

        if self.scanlines.get():
            c_arr = np.array(colored, dtype=np.float32)
            c_arr[::3, :, :] *= 0.72
            colored = Image.fromarray(c_arr.astype(np.uint8))

        rr, gg, bb = colored.split()
        return Image.merge("RGBA", (rr, gg, bb, final_a))

    def update_image(self):
        self._update_job = None
        if self.work_rgba is None:
            return
        p = self.files[self.idx]
        w, h = self.work_rgba.size
        self.info_lbl.config(text=f"[{self.idx + 1}/{len(self.files)}] {p.name} ({w}x{h})")
        self.final_rgba = self._process_rgba(self.work_preview_rgba or self.work_rgba)
        self.render_preview()

    def render_preview(self):
        if self.final_rgba is None:
            return
        cw = max(100, self.canvas.winfo_width())
        ch = max(100, self.canvas.winfo_height())
        iw, ih = self.final_rgba.size
        scale = min(cw / iw, ch / ih, 1.0)
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))
        self.disp_scale = scale
        self.disp_offset = ((cw - dw) // 2, (ch - dh) // 2)

        bg = Image.new("RGBA", (iw, ih), (45, 75, 95, 255))
        comp = Image.alpha_composite(bg, self.final_rgba).convert("RGB")
        if (dw, dh) != (iw, ih):
            comp = comp.resize((dw, dh), Image.Resampling.NEAREST)

        self.tk_photo = ImageTk.PhotoImage(comp)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self.tk_photo, anchor=tk.CENTER)

    def save_image(self):
        if self.work_rgba is None or not self.files:
            return
        p = self.files[self.idx]
        self.out_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.out_dir / p.with_suffix(".png").name
        full_out = self._process_rgba(self.work_rgba)
        full_out.save(out_path, format="PNG")
        print(f"💾 Окошко сохранено: {out_path}")

    def next_img(self):
        if self.files:
            self.idx = (self.idx + 1) % len(self.files)
            self.load_image()

    def prev_img(self):
        if self.files:
            self.idx = (self.idx - 1) % len(self.files)
            self.load_image()

if __name__ == "__main__":
    root = tk.Tk()
    app = WindowCutoutEditor(root)
    root.mainloop()
