import tkinter as tk
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageEnhance, ImageOps, ImageTk

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

PALETTES = {
    "Настольная лампа (Тёплый)": ((18, 12, 8), (235, 200, 145)),
    "Тёмный кабинет (Приглушённый)": ((12, 9, 6), (175, 148, 108)),
    "Ночной двор / Сеновал (Холодный)": ((10, 14, 22), (170, 195, 220)),
    "Старое досье (Сепия)": ((28, 16, 8), (240, 210, 155)),
}

TARGET_PREFIXES = ("intro_", "hayloft", "evidence_drawer", "clue_")


def _stylize_rgba(img: Image.Image, style_on: bool, pal_name: str, brightness: float, contrast: float, pix_w: int, colors: int, scanlines: bool, fit_16_9: bool) -> Image.Image:
    if fit_16_9:
        img = ImageOps.fit(img, (1280, 720), method=Image.Resampling.LANCZOS)
    w, h = img.size
    if not style_on:
        return img
    r, g, b, a = img.split()
    gray = Image.merge("RGB", (r, g, b)).convert("L")
    gray = ImageEnhance.Brightness(gray).enhance(brightness)
    gray = ImageEnhance.Contrast(gray).enhance(contrast)

    nw = max(80, int(pix_w))
    nh = max(60, int(nw * (h / max(1, w))))
    small = gray.resize((nw, nh), Image.Resampling.BILINEAR)
    small_a = a.resize((nw, nh), Image.Resampling.NEAREST)

    dith = small.convert("P", palette=Image.Palette.ADAPTIVE, colors=max(2, int(colors))).convert("L")
    dark_c, light_c = PALETTES.get(pal_name, ((18, 12, 8), (235, 200, 145)))
    colored = ImageOps.colorize(dith, black=dark_c, white=light_c)

    colored = colored.resize((w, h), Image.Resampling.NEAREST)
    final_a = small_a.resize((w, h), Image.Resampling.NEAREST)

    if scanlines:
        c_arr = np.array(colored, dtype=np.float32)
        c_arr[::3, :, :] *= 0.72
        colored = Image.fromarray(c_arr.astype(np.uint8))

    rr, gg, bb = colored.split()
    return Image.merge("RGBA", (rr, gg, bb, final_a))


def cut_background_rgba(src_rgb: Image.Image, session) -> Image.Image:
    from rembg import remove
    cut_rgba = remove(src_rgb, session=session)
    arr = np.array(cut_rgba)
    alpha = arr[:, :, 3]
    _, mask = cv2.threshold(alpha, 135, 255, cv2.THRESH_BINARY)

    rgb = np.array(src_rgb, dtype=np.float32)
    h, w = rgb.shape[:2]
    corners = np.vstack([
        rgb[:10, :10].reshape(-1, 3),
        rgb[:10, w - 10:].reshape(-1, 3),
        rgb[h - 10:, :10].reshape(-1, 3),
        rgb[h - 10:, w - 10:].reshape(-1, 3),
    ])
    bg_color = np.median(corners, axis=0)
    color_dist = np.linalg.norm(rgb - bg_color, axis=2)
    mask[color_dist < 35.0] = 0

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    clean_mask = np.zeros_like(mask)
    min_area = mask.size * 0.004
    for lbl in range(1, num_labels):
        if stats[lbl, cv2.CC_STAT_AREA] >= min_area:
            clean_mask[labels == lbl] = 255

    arr[:, :, 3] = clean_mask
    res = Image.fromarray(arr, mode="RGBA")
    bbox = res.getbbox()
    return res.crop(bbox) if bbox else res


class MediaStylizerEditor:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Редактор улик, ящика и заставки — Вырезание фона и стиль")
        self.root.geometry("1260x850")
        self.root.configure(bg="#1b1815")

        asset_dir = find_asset_root()
        self.raw_dir = asset_dir / "raw_props"
        self.out_dir = asset_dir / "desk_ready"

        self.rembg_session = None
        self.files = self.scan_files()
        self.idx = 0
        self.orig_rgba: Image.Image | None = None
        self.work_rgba: Image.Image | None = None
        self.work_preview_rgba: Image.Image | None = None
        self.final_rgba: Image.Image | None = None
        self.tk_photo = None
        self._update_job = None

        self.pal_var = tk.StringVar(value="Настольная лампа (Тёплый)")
        self.style_on = tk.BooleanVar(value=True)
        self.scanlines = tk.BooleanVar(value=True)
        self.fit_16_9 = tk.BooleanVar(value=False)
        self.pix_w = tk.IntVar(value=260)
        self.contrast = tk.DoubleVar(value=1.75)
        self.brightness = tk.DoubleVar(value=1.0)
        self.colors = tk.IntVar(value=6)

        self.build_ui()
        if self.files:
            self.load_image()
        else:
            self.info_lbl.config(text=f"Положи файлы ({', '.join(TARGET_PREFIXES)}*) в {self.raw_dir}")

    def scan_files(self) -> list[Path]:
        if not self.raw_dir.exists():
            return []
        exts = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}
        res = []
        for p in sorted(self.raw_dir.glob("*")):
            if p.is_file() and p.suffix.lower() in exts:
                if any(p.stem.lower().startswith(pref) for pref in TARGET_PREFIXES):
                    res.append(p)
        return res

    def build_ui(self) -> None:
        left = tk.Frame(self.root, bg="#12100e")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        top = tk.Frame(left, bg="#12100e")
        top.pack(fill=tk.X, pady=4)
        self.info_lbl = tk.Label(top, text="", fg="#f0d59b", bg="#12100e", font=("Consolas", 10, "bold"))
        self.info_lbl.pack(side=tk.LEFT)
        tk.Button(top, text="🔄 Обновить папку", command=self.refresh_files, bg="#333", fg="white", padx=8).pack(side=tk.RIGHT)

        self.canvas = tk.Canvas(left, bg="#1c2228", highlightthickness=1, highlightbackground="#3a322a")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.canvas.bind("<Configure>", lambda _e: self.render_preview())

        nav = tk.Frame(left, bg="#12100e")
        nav.pack(fill=tk.X, pady=6)
        tk.Button(nav, text="⬅ Назад", command=self.prev_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=3)
        tk.Button(nav, text="Далее ➡", command=self.next_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=3)
        tk.Button(
            nav, text="💾 Сохранить PNG в desk_ready (S)", command=self.save_image,
            bg="#1f7a4c", fg="white", font=("Arial", 10, "bold"), padx=14, pady=6
        ).pack(side=tk.RIGHT, padx=3)

        right = tk.Frame(self.root, bg="#1e1b18", width=410)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 10), pady=10)
        right.pack_propagate(False)

        tk.Label(right, text="1. ВЫРЕЗАНИЕ ФОНА (ДЛЯ УЛИК И ЯЩИКА)", fg="#f0d59b", bg="#2a241e", font=("Arial", 9, "bold"), pady=6).pack(fill=tk.X)
        tk.Button(right, text="✂ Убрать фон (AI)", command=self.remove_bg_ai, bg="#2c5d8a", fg="white", font=("Arial", 10, "bold"), pady=6).pack(fill=tk.X, pady=(6, 3))
        tk.Button(right, text="↩ Вернуть исходный фон", command=self.reset_bg, bg="#5a2d2d", fg="white", pady=5).pack(fill=tk.X, pady=3)

        tk.Label(right, text="2. РАЗМЕР И СТИЛЬ ОБРАБОТКИ", fg="#f0d59b", bg="#2a241e", font=("Arial", 9, "bold"), pady=6).pack(fill=tk.X, pady=(10, 6))
        tk.Checkbutton(
            right, text="Подогнать под фон 1280x720 (для заставки/сеновала)", variable=self.fit_16_9,
            command=self.update_image, bg="#1e1b18", fg="#9be0b5", selectcolor="#333"
        ).pack(anchor="w", pady=2)

        for p_name in PALETTES.keys():
            tk.Radiobutton(
                right, text=p_name, variable=self.pal_var, value=p_name,
                command=self.update_image, bg="#1e1b18", fg="white", selectcolor="#333"
            ).pack(anchor="w")

        tk.Checkbutton(right, text="Включить дизеринг и палитру", variable=self.style_on, command=self.update_image, bg="#1e1b18", fg="white", selectcolor="#333").pack(anchor="w", pady=(6, 2))
        tk.Checkbutton(right, text="Горизонтальные полосы (scanlines)", variable=self.scanlines, command=self.update_image, bg="#1e1b18", fg="#f0d59b", selectcolor="#333").pack(anchor="w", pady=2)

        self.add_slider(right, self.pix_w, "Чёткость пикселей", 100, 640, 10)
        self.add_slider(right, self.contrast, "Контраст", 0.6, 3.5, 0.1)
        self.add_slider(right, self.brightness, "Яркость", 0.4, 1.8, 0.05)
        self.add_slider(right, self.colors, "Цветов дизеринга", 2, 16, 1)

        self.root.bind("<s>", lambda _e: self.save_image())
        self.root.bind("<S>", lambda _e: self.save_image())

    def add_slider(self, parent, var, label, f_min, f_max, res) -> None:
        tk.Label(parent, text=label, fg="#ddd", bg="#1e1b18", font=("Arial", 9)).pack(anchor="w", pady=(4, 0))
        tk.Scale(
            parent, variable=var, from_=f_min, to=f_max, resolution=res, orient=tk.HORIZONTAL,
            bg="#1e1b18", fg="white", highlightthickness=0, troughcolor="#333", command=lambda _v: self._schedule_update()
        ).pack(fill=tk.X)

    def _schedule_update(self) -> None:
        if self._update_job is not None:
            self.root.after_cancel(self._update_job)
        self._update_job = self.root.after(35, self.update_image)

    def _rebuild_work_preview(self) -> None:
        if self.work_rgba is None:
            self.work_preview_rgba = None
            return
        w, h = self.work_rgba.size
        max_dim = max(w, h)
        if max_dim > 720:
            sc = 720.0 / max_dim
            self.work_preview_rgba = self.work_rgba.resize((max(1, int(w * sc)), max(1, int(h * sc))), Image.Resampling.LANCZOS)
        else:
            self.work_preview_rgba = self.work_rgba

    def refresh_files(self) -> None:
        self.files = self.scan_files()
        if self.files:
            self.idx = min(self.idx, len(self.files) - 1)
            self.load_image()

    def load_image(self) -> None:
        if not self.files:
            return
        p = self.files[self.idx]
        self.orig_rgba = Image.open(p).convert("RGBA")
        self.work_rgba = self.orig_rgba.copy()
        self._rebuild_work_preview()

        stem = p.stem.lower()
        is_bg = stem.startswith("intro_") or stem.startswith("hayloft")
        self.fit_16_9.set(is_bg)
        self.pix_w.set(460 if is_bg else (360 if "drawer" in stem else 190))
        self.update_image()

    def remove_bg_ai(self) -> None:
        if self.orig_rgba is None:
            return
        if self.rembg_session is None:
            from rembg import new_session
            self.rembg_session = new_session("u2net")
        src_rgb = self.orig_rgba.convert("RGB")
        self.work_rgba = cut_background_rgba(src_rgb, self.rembg_session)
        self._rebuild_work_preview()
        self.update_image()

    def reset_bg(self) -> None:
        if self.orig_rgba is not None:
            self.work_rgba = self.orig_rgba.copy()
            self._rebuild_work_preview()
            self.update_image()

    def update_image(self) -> None:
        self._update_job = None
        if self.work_rgba is None:
            return
        p = self.files[self.idx]
        w, h = self.work_rgba.size
        self.info_lbl.config(text=f"[{self.idx + 1}/{len(self.files)}] {p.name} ({w}x{h})")
        src_prev = self.work_preview_rgba or self.work_rgba
        self.final_rgba = _stylize_rgba(
            src_prev,
            style_on=bool(self.style_on.get()),
            pal_name=self.pal_var.get(),
            brightness=float(self.brightness.get()),
            contrast=float(self.contrast.get()),
            pix_w=int(self.pix_w.get()),
            colors=int(self.colors.get()),
            scanlines=bool(self.scanlines.get()),
            fit_16_9=bool(self.fit_16_9.get()),
        )
        self.render_preview()

    def render_preview(self) -> None:
        if self.final_rgba is None:
            return
        cw = max(100, self.canvas.winfo_width())
        ch = max(100, self.canvas.winfo_height())
        iw, ih = self.final_rgba.size
        scale = min(cw / iw, ch / ih, 1.0)
        dw, dh = max(1, int(iw * scale)), max(1, int(ih * scale))

        bg = Image.new("RGBA", (iw, ih), (38, 62, 82, 255))
        comp = Image.alpha_composite(bg, self.final_rgba).convert("RGB")
        if (dw, dh) != (iw, ih):
            comp = comp.resize((dw, dh), Image.Resampling.NEAREST)

        self.tk_photo = ImageTk.PhotoImage(comp)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self.tk_photo, anchor=tk.CENTER)

    def save_image(self) -> None:
        if self.work_rgba is None or not self.files:
            return
        p = self.files[self.idx]
        self.out_dir.mkdir(parents=True, exist_ok=True)
        out_path = self.out_dir / f"{p.stem}.png"
        full_out = _stylize_rgba(
            self.work_rgba,
            style_on=bool(self.style_on.get()),
            pal_name=self.pal_var.get(),
            brightness=float(self.brightness.get()),
            contrast=float(self.contrast.get()),
            pix_w=int(self.pix_w.get()),
            colors=int(self.colors.get()),
            scanlines=bool(self.scanlines.get()),
            fit_16_9=bool(self.fit_16_9.get()),
        )
        full_out.save(out_path, format="PNG")
        print(f"💾 Сохранено в {out_path}")

    def next_img(self) -> None:
        if self.files:
            self.idx = (self.idx + 1) % len(self.files)
            self.load_image()

    def prev_img(self) -> None:
        if self.files:
            self.idx = (self.idx - 1) % len(self.files)
            self.load_image()


if __name__ == "__main__":
    root = tk.Tk()
    MediaStylizerEditor(root)
    root.mainloop()
