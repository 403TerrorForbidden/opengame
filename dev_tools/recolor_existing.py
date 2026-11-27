import tkinter as tk
from pathlib import Path
import numpy as np
from PIL import Image, ImageEnhance, ImageTk

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

PRESETS = {
    "Настольная лампа (Тёплый)": (1.10, 0.96, 0.76),
    "Нуарный кабинет (Ч/Б)": (1.00, 1.00, 1.00),
    "Пасмурное окно (Холодный)": (0.86, 0.96, 1.12),
    "Старое досье (Сепия)": (1.16, 0.94, 0.68),
    "Тусклый вольфрам (Охра)": (1.15, 0.88, 0.62),
}


def find_asset_dir():
    root = find_asset_root()
    return root if (root / "game_ready").exists() else None

class RecolorApp:
    def __init__(self, root):
        self.root = root
        self.root.title("Cabinet Lighting & Recolor Tool")
        self.root.geometry("1120x780")
        self.root.configure(bg="#1e1e1e")

        asset_root = find_asset_dir()
        if not asset_root:
            raise RuntimeError("Папка game_ready не найдена!")

        self.src_dir = asset_root / "game_ready"
        self.dst_dir = asset_root / "game_ready_recolored"

        self.files = sorted(self.src_dir.rglob("*.png"))
        if not self.files:
            raise RuntimeError("В game_ready нет PNG файлов!")

        self.idx = 0
        self.current_rgba = None
        self.preview_rgba = None
        self.processed_rgba = None
        self.tk_photo = None
        self._update_job = None

        self.r_var = tk.DoubleVar(value=1.10)
        self.g_var = tk.DoubleVar(value=0.96)
        self.b_var = tk.DoubleVar(value=0.76)
        self.contrast_var = tk.DoubleVar(value=1.0)
        self.bright_var = tk.DoubleVar(value=1.0)
        self.keep_orig_var = tk.BooleanVar(value=False)

        self.build_ui()
        self.load_image()

    def build_ui(self):
        left = tk.Frame(self.root, bg="#141414")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        self.info_lbl = tk.Label(left, text="", fg="#00ffaa", bg="#141414", font=("Consolas", 11, "bold"))
        self.info_lbl.pack(pady=5)

        self.canvas = tk.Canvas(left, bg="#1c1c1c", highlightthickness=1, highlightbackground="#333")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=5, pady=5)
        self.canvas.bind("<Configure>", lambda e: self.render_preview())

        nav = tk.Frame(left, bg="#141414")
        nav.pack(fill=tk.X, pady=8)

        tk.Button(nav, text="⬅ Назад (A)", command=self.prev_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=4)
        tk.Button(nav, text="Пропустить ➡ (D)", command=self.next_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=4)
        tk.Button(nav, text="💾 Сохранить и далее (S)", command=self.save_and_next, bg="#1f7a4c", fg="white", font=("Arial", 10, "bold"), padx=14, pady=6).pack(side=tk.RIGHT, padx=4)

        right = tk.Frame(self.root, bg="#1e1e1e", width=380)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 10), pady=10)
        right.pack_propagate(False)

        tk.Label(right, text="ОСВЕЩЕНИЕ В КАБИНЕТЕ", fg="#00ffaa", bg="#282828", font=("Arial", 10, "bold"), pady=6).pack(fill=tk.X, pady=(0, 8))

        for name, rgb in PRESETS.items():
            tk.Button(
                right, text=name, bg="#2c3540", fg="white", font=("Arial", 9), pady=5,
                command=lambda vals=rgb: self.apply_preset(vals)
            ).pack(fill=tk.X, pady=2)

        tk.Checkbutton(
            right, text="Оставить оригинальный зелёный цвет", variable=self.keep_orig_var,
            command=self.update_image, bg="#1e1e1e", fg="#cccccc", selectcolor="#333"
        ).pack(anchor="w", pady=(10, 6))

        tk.Label(right, text="ТОНКАЯ ПОДСТРОЙКА ЦВЕТА", fg="#00ffaa", bg="#282828", font=("Arial", 10, "bold"), pady=6).pack(fill=tk.X, pady=(8, 6))

        self.add_slider(right, self.r_var, "Красный канал (Теплота)", 0.5, 1.5, 0.02)
        self.add_slider(right, self.g_var, "Зелёный канал", 0.5, 1.5, 0.02)
        self.add_slider(right, self.b_var, "Синий канал (Холод)", 0.5, 1.5, 0.02)
        self.add_slider(right, self.contrast_var, "Доп. контраст", 0.6, 1.6, 0.05)
        self.add_slider(right, self.bright_var, "Яркость", 0.6, 1.5, 0.05)

        tk.Button(
            right, text="📁 Применить ко ВСЕМ фото этого персонажа", command=self.apply_to_character_folder,
            bg="#7a521f", fg="white", font=("Arial", 10, "bold"), pady=10
        ).pack(fill=tk.X, side=tk.BOTTOM, pady=10)

        self.root.bind("<s>", lambda e: self.save_and_next())
        self.root.bind("<S>", lambda e: self.save_and_next())
        self.root.bind("<d>", lambda e: self.next_img())
        self.root.bind("<D>", lambda e: self.next_img())
        self.root.bind("<a>", lambda e: self.prev_img())
        self.root.bind("<A>", lambda e: self.prev_img())

    def add_slider(self, parent, var, label, f_min, f_max, res):
        tk.Label(parent, text=label, fg="#ddd", bg="#1e1e1e", font=("Arial", 9)).pack(anchor="w")
        tk.Scale(
            parent, variable=var, from_=f_min, to=f_max, resolution=res, orient=tk.HORIZONTAL,
            bg="#1e1e1e", fg="white", highlightthickness=0, troughcolor="#333",
            command=lambda v: self._schedule_update()
        ).pack(fill=tk.X, pady=(0, 4))

    def _schedule_update(self):
        if self._update_job is not None:
            self.root.after_cancel(self._update_job)
        self._update_job = self.root.after(35, self.update_image)

    def apply_preset(self, rgb):
        self.keep_orig_var.set(False)
        r_m, g_m, b_m = rgb
        self.r_var.set(r_m)
        self.g_var.set(g_m)
        self.b_var.set(b_m)
        self.update_image()

    def process_pil(self, rgba_img: Image.Image) -> Image.Image:
        r, g, b, a = rgba_img.split()
        rgb_img = Image.merge("RGB", (r, g, b))

        if not self.keep_orig_var.get():
            gray = rgb_img.convert("L")
            gray_arr = np.array(gray, dtype=np.float32)
            nr = np.clip(gray_arr * self.r_var.get(), 0, 255).astype(np.uint8)
            ng = np.clip(gray_arr * self.g_var.get(), 0, 255).astype(np.uint8)
            nb = np.clip(gray_arr * self.b_var.get(), 0, 255).astype(np.uint8)
            rgb_img = Image.merge("RGB", (Image.fromarray(nr), Image.fromarray(ng), Image.fromarray(nb)))

        rgb_img = ImageEnhance.Brightness(rgb_img).enhance(self.bright_var.get())
        rgb_img = ImageEnhance.Contrast(rgb_img).enhance(self.contrast_var.get())
        rr, gg, bb = rgb_img.split()
        return Image.merge("RGBA", (rr, gg, bb, a))

    def load_image(self):
        img_path = self.files[self.idx]
        rel = img_path.relative_to(self.src_dir)
        out_path = self.dst_dir / rel
        self.current_rgba = Image.open(img_path).convert("RGBA")
        w, h = self.current_rgba.size
        m = max(w, h)
        if m > 720:
            sc = 720.0 / m
            self.preview_rgba = self.current_rgba.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.Resampling.LANCZOS)
        else:
            self.preview_rgba = self.current_rgba

        status = "✅ ГОТОВО" if out_path.exists() else "🆕 НОВОЕ"
        self.info_lbl.config(text=f"[{self.idx + 1}/{len(self.files)}] {status} | {rel}")
        self.update_image()

    def update_image(self):
        self._update_job = None
        if self.current_rgba is None:
            return
        self.processed_rgba = self.process_pil(self.preview_rgba or self.current_rgba)
        self.render_preview()

    def render_preview(self):
        if self.processed_rgba is None:
            return
        cw = max(100, self.canvas.winfo_width())
        ch = max(100, self.canvas.winfo_height())
        iw, ih = self.processed_rgba.size

        scale = min(cw / iw, ch / ih, 1.0)
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))

        bg = Image.new("RGBA", (iw, ih), (28, 28, 28, 255))
        comp = Image.alpha_composite(bg, self.processed_rgba).convert("RGB")
        if (dw, dh) != (iw, ih):
            comp = comp.resize((dw, dh), Image.Resampling.NEAREST)

        self.tk_photo = ImageTk.PhotoImage(comp)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self.tk_photo, anchor=tk.CENTER)

    def save_and_next(self):
        if self.current_rgba is None:
            return
        img_path = self.files[self.idx]
        rel = img_path.relative_to(self.src_dir)
        out_path = self.dst_dir / rel
        out_path.parent.mkdir(parents=True, exist_ok=True)
        full_out = self.process_pil(self.current_rgba)
        full_out.save(out_path, format="PNG")
        print(f"💾 Сохранено: {out_path}")
        self.next_img()

    def apply_to_character_folder(self):
        cur_folder = self.files[self.idx].parent
        folder_files = sorted(cur_folder.glob("*.png"))
        for p in folder_files:
            rel = p.relative_to(self.src_dir)
            out_path = self.dst_dir / rel
            out_path.parent.mkdir(parents=True, exist_ok=True)
            res = self.process_pil(Image.open(p).convert("RGBA"))
            res.save(out_path, format="PNG")
        print(f"📁 Перекрашена вся папка ({len(folder_files)} фото): {cur_folder.name}")
        self.load_image()

    def next_img(self):
        self.idx = (self.idx + 1) % len(self.files)
        self.load_image()

    def prev_img(self):
        self.idx = (self.idx - 1) % len(self.files)
        self.load_image()

if __name__ == "__main__":
    root = tk.Tk()
    app = RecolorApp(root)
    root.mainloop()
