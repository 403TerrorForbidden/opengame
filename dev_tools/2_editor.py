import json
import tkinter as tk
from tkinter import ttk
from pathlib import Path
import cv2
import numpy as np
from PIL import Image, ImageTk
from dev_tools.morph_engine import apply_all_morphs_v2, apply_cabinet_style, ROOM_PALETTES

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root


def find_asset_dir():
    root = find_asset_root()
    return root if (root / "clean_photo").exists() else None

class AdvancedFaceEditorV2:
    def __init__(self, root):
        self.root = root
        self.root.title("Cabinet Interrogation — Face Sculptor & Style Editor v2.0")
        self.root.geometry("1300x900")
        self.root.configure(bg="#1b1b1b")

        asset_root = find_asset_dir()
        if not asset_root:
            raise RuntimeError("Папка clean_photo не найдена!")

        self.clean_dir = asset_root / "clean_photo"
        self.game_ready_dir = asset_root / "game_ready"
        self.recolored_dir = asset_root / "game_ready_recolored"
        self.game_ready_dir.mkdir(parents=True, exist_ok=True)

        self.files = sorted(self.clean_dir.rglob("*.png"))
        if not self.files:
            raise RuntimeError("В clean_photo нет PNG файлов!")

        self.idx = 0
        self.current_bgra = None
        self.current_landmarks = []
        self.last_processed = None
        self.display_bgra = None
        self.tk_photo = None

        self.manual_strokes = []
        self.drag_start_img = None
        self.disp_scale = 1.0
        self.disp_offset = (0, 0)

        self.vars = {}
        self.build_ui()
        self.load_image()

    def build_ui(self):
        left = tk.Frame(self.root, bg="#121212")
        left.pack(side=tk.LEFT, fill=tk.BOTH, expand=True, padx=10, pady=10)

        top_bar = tk.Frame(left, bg="#121212")
        top_bar.pack(fill=tk.X, pady=(2, 6))

        self.info_lbl = tk.Label(top_bar, text="", fg="#00ffaa", bg="#121212", font=("Consolas", 11, "bold"))
        self.info_lbl.pack(side=tk.LEFT)

        tk.Button(top_bar, text="⏭ К первому новому", command=self.jump_to_unprocessed,
                  bg="#3a3a52", fg="white", font=("Arial", 9), padx=10).pack(side=tk.RIGHT)

        self.canvas = tk.Canvas(left, bg="#1a1a1a", highlightthickness=1, highlightbackground="#333", cursor="crosshair")
        self.canvas.pack(fill=tk.BOTH, expand=True, padx=4, pady=4)
        self.canvas.bind("<Configure>", lambda e: self.render_preview())
        self.canvas.bind("<ButtonPress-1>", self.on_mouse_down)
        self.canvas.bind("<ButtonRelease-1>", self.on_mouse_up)

        nav = tk.Frame(left, bg="#121212")
        nav.pack(fill=tk.X, pady=6)

        tk.Button(nav, text="⬅ Назад (A)", command=self.prev_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=3)
        tk.Button(nav, text="Пропустить ➡ (D)", command=self.next_img, bg="#333", fg="white", padx=12, pady=6).pack(side=tk.LEFT, padx=3)
        tk.Button(nav, text="Сброс (R)", command=self.reset_all, bg="#444", fg="white", padx=10, pady=6).pack(side=tk.LEFT, padx=6)

        tk.Button(nav, text="💾 Сохранить и далее (S)", command=self.save_and_next,
                  bg="#1f7a4c", fg="white", font=("Arial", 10, "bold"), padx=14, pady=6).pack(side=tk.RIGHT, padx=3)

        right = tk.Frame(self.root, bg="#1e1e1e", width=450)
        right.pack(side=tk.RIGHT, fill=tk.Y, padx=(0, 10), pady=10)
        right.pack_propagate(False)

        style = ttk.Style()
        style.theme_use("default")
        style.configure("TNotebook", background="#1e1e1e", borderwidth=0)
        style.configure("TNotebook.Tab", background="#2d2d2d", foreground="white", padding=(10, 5))
        style.map("TNotebook.Tab", background=[("selected", "#007a55")])

        nb = ttk.Notebook(right)
        nb.pack(fill=tk.BOTH, expand=True)

        tab_brush = self.make_scrollable_tab(nb, "Кисть Liquify")
        tab_eyes = self.make_scrollable_tab(nb, "Глаза и Брови")
        tab_skull = self.make_scrollable_tab(nb, "Рот и Череп")
        tab_style = self.make_scrollable_tab(nb, "Кабинет и Свет")
        tk.Label(tab_brush, text="Тяни мышкой прямо по лицу на холсте!", fg="#00ffaa", bg="#282828", pady=6, font=("Arial", 9, "bold")).pack(fill=tk.X, pady=(4, 8))

        self.vars["brush_mode"] = tk.StringVar(value="move")
        modes_f = tk.Frame(tab_brush, bg="#1e1e1e")
        modes_f.pack(fill=tk.X, pady=4)
        for text, val in [("Тянуть (Move)", "move"), ("Раздуть (Bulge)", "bulge"), ("Сжать (Pinch)", "pinch")]:
            tk.Radiobutton(modes_f, text=text, variable=self.vars["brush_mode"], value=val,
                           bg="#1e1e1e", fg="white", selectcolor="#333").pack(side=tk.LEFT, padx=6)

        self.vars["symmetry"] = tk.BooleanVar(value=True)
        tk.Checkbutton(tab_brush, text="Зеркальная симметрия мазков (лево/право)", variable=self.vars["symmetry"],
                       bg="#1e1e1e", fg="#00ffaa", selectcolor="#333").pack(anchor="w", pady=4)

        self.add_slider(tab_brush, "brush_radius", "Радиус кисти (пиксели)", 15, 220, 65, 5, live=False)
        self.add_slider(tab_brush, "brush_strength", "Сила кисти (для раздутия/сжатия)", 0.1, 1.5, 0.55, 0.05, live=False)

        b_btns = tk.Frame(tab_brush, bg="#1e1e1e")
        b_btns.pack(fill=tk.X, pady=8)
        tk.Button(b_btns, text="↩ Отменить мазок (Ctrl+Z)", command=self.undo_stroke, bg="#3b3b3b", fg="white", padx=10, pady=5).pack(side=tk.LEFT, padx=3)
        tk.Button(b_btns, text="🗑 Очистить мазки", command=self.clear_strokes, bg="#5a2d2d", fg="white", padx=10, pady=5).pack(side=tk.LEFT, padx=3)

        tk.Label(tab_brush, text="БЫСТРЫЕ ПРЕСЕТЫ ОБРАЗОВ", fg="#00ffaa", bg="#282828", pady=5, font=("Arial", 9, "bold")).pack(fill=tk.X, pady=(14, 6))
        presets_list = [
            (1, "1: Обычный гражданин"),
            (2, "2: Нервная кривая ухмылка"),
            (3, "3: Вытянутый странный тип"),
            (4, "4: Измождённый свидетель"),
            (5, "5: Интеллигент / Ботаник в очках"),
        ]
        for p_num, p_title in presets_list:
            tk.Button(tab_brush, text=p_title, command=lambda n=p_num: self.apply_preset(n), bg="#2c3540", fg="white", pady=5).pack(fill=tk.X, pady=2)

        tk.Button(right, text="📁 Применить на ВСЮ папку персонажа (все эмоции)", command=self.apply_to_whole_folder,
                  bg="#7a521f", fg="white", font=("Arial", 10, "bold"), pady=10).pack(fill=tk.X, side=tk.BOTTOM, pady=(6, 0))

        self.add_slider(tab_eyes, "left_eye_size", "Размер левого глаза", -0.85, 0.95, 0.0, 0.02)
        self.add_slider(tab_eyes, "right_eye_size", "Размер правого глаза", -0.85, 0.95, 0.0, 0.02)
        self.add_slider(tab_eyes, "pupil_size", "Зрачки (в точку / расширить)", -0.95, 0.90, 0.0, 0.02)
        self.add_slider(tab_eyes, "eye_shift", "Посадка глаз (свести / развести)", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_eyes, "eye_y", "Высота глаз", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_eyes, "eye_slant", "Наклон уголков глаз", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_eyes, "brow_y", "Высота бровей", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_eyes, "brow_pinch", "Сведение бровей к переносице", -1.5, 1.5, 0.0, 0.05)

        self.add_slider(tab_skull, "mouth_width", "Ширина рта", -1.2, 1.6, 0.0, 0.05)
        self.add_slider(tab_skull, "mouth_curve", "Уголки губ (гримаса / ухмылка)", -1.5, 1.6, 0.0, 0.05)
        self.add_slider(tab_skull, "mouth_asym", "Перекос улыбки (лево/право)", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "mouth_size", "Пухлость / размер рта", -0.8, 0.95, 0.0, 0.02)
        self.add_slider(tab_skull, "nose_width", "Ширина крыльев носа", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "nose_len", "Длина кончика носа", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "face_asym", "Общий перекос половин лица", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "crown_lift", "Высота лба / макушки", -0.6, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "skull_stretch", "Вытягивание всего черепа", -0.8, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "jaw_pull", "Вытягивание подбородка", -0.8, 1.6, 0.0, 0.05)
        self.add_slider(tab_skull, "chin_point", "Заострение челюсти", -1.2, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "hollow_cheeks", "Впалые щеки", -1.0, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "cheek_width", "Ширина скул", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "forehead_width", "Ширина лба / висков", -1.5, 1.5, 0.0, 0.05)
        self.add_slider(tab_skull, "neck_width", "Толщина шеи", -1.2, 1.2, 0.0, 0.05)
        self.add_slider(tab_skull, "shoulder_width", "Ширина плеч (хрупкий / массивный)", -1.2, 1.2, 0.0, 0.05)

        self.vars["palette"] = tk.StringVar(value="Настольная лампа (Тёплый)")
        tk.Label(tab_style, text="Палитра освещения в кабинете:", fg="#00ffaa", bg="#1e1e1e", font=("Arial", 9, "bold")).pack(anchor="w", pady=(6, 2))
        for pal_name in ROOM_PALETTES.keys():
            tk.Radiobutton(tab_style, text=pal_name, variable=self.vars["palette"], value=pal_name,
                           command=self.update_image, bg="#1e1e1e", fg="white", selectcolor="#333").pack(anchor="w")

        self.vars["glasses"] = tk.BooleanVar(value=False)
        tk.Checkbutton(tab_style, text="Надеть очки ботаника / интеллигента", variable=self.vars["glasses"],
                       command=self.update_image, bg="#1e1e1e", fg="#00ffaa", selectcolor="#333").pack(anchor="w", pady=(8, 2))

        self.vars["style_on"] = tk.BooleanVar(value=True)
        tk.Checkbutton(tab_style, text="Включить дизеринг и контраст", variable=self.vars["style_on"],
                       command=self.update_image, bg="#1e1e1e", fg="white", selectcolor="#333").pack(anchor="w", pady=2)

        self.vars["scanlines"] = tk.BooleanVar(value=False)
        tk.Checkbutton(tab_style, text="Горизонтальные полосы (Scanlines)", variable=self.vars["scanlines"],
                       command=self.update_image, bg="#1e1e1e", fg="white", selectcolor="#333").pack(anchor="w", pady=2)

        self.vars["show_points"] = tk.BooleanVar(value=False)
        tk.Checkbutton(tab_style, text="Показать сетку 478 точек", variable=self.vars["show_points"],
                       command=self.update_image, bg="#1e1e1e", fg="#00ff88", selectcolor="#333").pack(anchor="w", pady=2)

        self.add_slider(tab_style, "pixel_width", "Разрешение пикселей (ширина)", 80, 420, 200, 4)
        self.add_slider(tab_style, "contrast", "Контраст теней", 0.5, 4.5, 2.2, 0.1)
        self.add_slider(tab_style, "shadow_crush", "Глубина теней под глазами", 0.6, 2.8, 1.15, 0.05)
        self.add_slider(tab_style, "brightness", "Яркость", 0.4, 2.0, 1.0, 0.05)
        self.add_slider(tab_style, "dither_colors", "Цветов дизеринга", 2, 16, 5, 1)
        self.add_slider(tab_style, "vignette", "Затемнение краёв (виньетка)", 0.0, 1.0, 0.25, 0.05)
        self.add_slider(tab_style, "noise", "Зерно плёнки / камеры", 0.0, 1.0, 0.12, 0.05)

        self.root.bind("<s>", lambda e: self.save_and_next())
        self.root.bind("<S>", lambda e: self.save_and_next())
        self.root.bind("<d>", lambda e: self.next_img())
        self.root.bind("<D>", lambda e: self.next_img())
        self.root.bind("<a>", lambda e: self.prev_img())
        self.root.bind("<A>", lambda e: self.prev_img())
        self.root.bind("<r>", lambda e: self.reset_all())
        self.root.bind("<R>", lambda e: self.reset_all())
        self.root.bind("<Control-z>", lambda e: self.undo_stroke())
    def make_scrollable_tab(self, nb, title):
        frame = tk.Frame(nb, bg="#1e1e1e")
        nb.add(frame, text=title)
        canvas = tk.Canvas(frame, bg="#1e1e1e", highlightthickness=0)
        sb = ttk.Scrollbar(frame, orient="vertical", command=canvas.yview)
        inner = tk.Frame(canvas, bg="#1e1e1e")
        inner.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.create_window((0, 0), window=inner, anchor="nw", width=420)
        canvas.configure(yscrollcommand=sb.set)
        canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        sb.pack(side=tk.RIGHT, fill=tk.Y)
        return inner

    def add_slider(self, parent, key, label, f_min, f_max, default, res, live=True):
        var = tk.DoubleVar(value=default)
        self.vars[key] = var
        tk.Label(parent, text=label, fg="#ddd", bg="#1e1e1e", font=("Arial", 9)).pack(anchor="w", pady=(3, 0))
        cmd = (lambda v: self.update_image()) if live else None
        tk.Scale(parent, variable=var, from_=f_min, to=f_max, resolution=res, orient=tk.HORIZONTAL,
                 bg="#1e1e1e", fg="white", highlightthickness=0, troughcolor="#333", command=cmd).pack(fill=tk.X)

    def get_params(self):
        return {k: v.get() for k, v in self.vars.items()}

    def canvas_to_img_coords(self, cx, cy):
        ox, oy = self.disp_offset
        ix = (cx - ox) / max(1e-5, self.disp_scale)
        iy = (cy - oy) / max(1e-5, self.disp_scale)
        return float(ix), float(iy)

    def on_mouse_down(self, event):
        if self.current_bgra is None:
            return
        self.drag_start_img = self.canvas_to_img_coords(event.x, event.y)

    def on_mouse_up(self, event):
        if self.drag_start_img is None or self.current_bgra is None:
            return
        end_x, end_y = self.canvas_to_img_coords(event.x, event.y)
        start_x, start_y = self.drag_start_img
        self.drag_start_img = None

        mode = self.vars["brush_mode"].get()
        rad = float(self.vars["brush_radius"].get())
        strength = float(self.vars["brush_strength"].get())
        h, w = self.current_bgra.shape[:2]

        if mode == "move":
            sx, sy = end_x - start_x, end_y - start_y
            if abs(sx) < 1 and abs(sy) < 1:
                return
            self.manual_strokes.append({"center": (start_x, start_y), "radius": rad, "mode": "move", "strength": 1.0, "shift": (sx, sy)})
            if self.vars["symmetry"].get():
                mir_x = w - start_x
                self.manual_strokes.append({"center": (mir_x, start_y), "radius": rad, "mode": "move", "strength": 1.0, "shift": (-sx, sy)})
        else:
            self.manual_strokes.append({"center": (end_x, end_y), "radius": rad, "mode": mode, "strength": strength})
            if self.vars["symmetry"].get():
                mir_x = w - end_x
                self.manual_strokes.append({"center": (mir_x, end_y), "radius": rad, "mode": mode, "strength": strength})

        self.update_image()

    def undo_stroke(self):
        if self.manual_strokes:
            self.manual_strokes.pop()
            self.update_image()

    def clear_strokes(self):
        self.manual_strokes.clear()
        self.update_image()

    def is_already_done(self, rel_path):
        return (self.game_ready_dir / rel_path).exists() or (self.recolored_dir / rel_path).exists()

    def jump_to_unprocessed(self):
        for i, p in enumerate(self.files):
            if not self.is_already_done(p.relative_to(self.clean_dir)):
                self.idx = i
                self.load_image()
                return
        print("✅ Все файлы уже обработаны!")

    def load_image(self):
        img_path = self.files[self.idx]
        rel_path = img_path.relative_to(self.clean_dir)
        json_path = img_path.with_suffix(".json")

        pil_img = Image.open(img_path).convert("RGBA")
        self.current_bgra = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGBA2BGRA)
        self.current_landmarks = []
        if json_path.exists():
            with open(json_path, "r", encoding="utf-8") as f:
                self.current_landmarks = json.load(f).get("landmarks", [])

        status = "✅ ГОТОВО (в game_ready)" if self.is_already_done(rel_path) else "🆕 НОВОЕ"
        h, w = self.current_bgra.shape[:2]
        self.info_lbl.config(text=f"[{self.idx + 1}/{len(self.files)}] {status} | {rel_path} ({w}x{h})")
        self.update_image()

    def update_image(self):
        if self.current_bgra is None:
            return
        params = self.get_params()
        morphed, lms = apply_all_morphs_v2(self.current_bgra, self.current_landmarks, params, self.manual_strokes)
        self.current_landmarks = lms
        styled = apply_cabinet_style(morphed, params)
        self.last_processed = styled.copy()

        if params["show_points"] and self.current_landmarks:
            for pt in self.current_landmarks:
                px, py = pt
                cv2.circle(styled, (int(px), int(py)), 2, (0, 255, 100, 255), -1)

        self.display_bgra = styled
        self.render_preview()

    def render_preview(self):
        if self.display_bgra is None:
            return
        cw = max(100, self.canvas.winfo_width())
        ch = max(100, self.canvas.winfo_height())
        img_h, img_w = self.display_bgra.shape[:2]

        scale = min(cw / img_w, ch / img_h, 1.0)
        disp_w, disp_h = max(1, int(img_w * scale)), max(1, int(img_h * scale))
        self.disp_scale = scale
        self.disp_offset = ((cw - disp_w) // 2, (ch - disp_h) // 2)

        alpha = self.display_bgra[:, :, 3:4] / 255.0
        bg = np.full_like(self.display_bgra[:, :, :3], 26)
        comp = (self.display_bgra[:, :, :3] * alpha + bg * (1 - alpha)).astype(np.uint8)
        rgb = cv2.cvtColor(comp, cv2.COLOR_BGR2RGB)

        pil_disp = Image.fromarray(rgb)
        if (disp_w, disp_h) != (img_w, img_h):
            pil_disp = pil_disp.resize((disp_w, disp_h), Image.Resampling.NEAREST)

        self.tk_photo = ImageTk.PhotoImage(pil_disp)
        self.canvas.delete("all")
        self.canvas.create_image(cw // 2, ch // 2, image=self.tk_photo, anchor=tk.CENTER)

    def save_single(self, src_path):
        rel_path = src_path.relative_to(self.clean_dir)
        out_path = self.game_ready_dir / rel_path
        out_path.parent.mkdir(parents=True, exist_ok=True)

        pil_img = Image.open(src_path).convert("RGBA")
        bgra = cv2.cvtColor(np.array(pil_img), cv2.COLOR_RGBA2BGRA)
        params = self.get_params()
        morphed, _ = apply_all_morphs_v2(bgra, [], params, self.manual_strokes)
        styled = apply_cabinet_style(morphed, params)

        Image.fromarray(cv2.cvtColor(styled, cv2.COLOR_BGRA2RGBA)).save(out_path, format="PNG")
        return out_path

    def save_and_next(self):
        out_path = self.save_single(self.files[self.idx])
        print(f"💾 Сохранено: {out_path}")
        self.next_img()

    def apply_to_whole_folder(self):
        cur_folder = self.files[self.idx].parent
        folder_files = sorted(cur_folder.glob("*.png"))
        for p in folder_files:
            self.save_single(p)
        print(f"📁 Обработана вся папка персонажа ({len(folder_files)} эмоций): {cur_folder.name}")
        self.load_image()

    def next_img(self):
        self.idx = (self.idx + 1) % len(self.files)
        self.load_image()

    def prev_img(self):
        self.idx = (self.idx - 1) % len(self.files)
        self.load_image()

    def reset_all(self):
        self.manual_strokes.clear()
        self.vars["glasses"].set(False)
        for k, var in self.vars.items():
            if isinstance(var, (tk.BooleanVar, tk.StringVar)):
                continue
            var.set(0.0)
        self.vars["brush_radius"].set(65)
        self.vars["brush_strength"].set(0.55)
        self.vars["pixel_width"].set(200)
        self.vars["contrast"].set(2.2)
        self.vars["shadow_crush"].set(1.15)
        self.vars["brightness"].set(1.0)
        self.vars["dither_colors"].set(5)
        self.vars["vignette"].set(0.25)
        self.vars["noise"].set(0.12)
        self.update_image()

    def apply_preset(self, num):
        self.reset_all()
        if num == 1:
            self.vars["pixel_width"].set(210)
            self.vars["contrast"].set(1.9)
            self.vars["dither_colors"].set(6)
        elif num == 2:
            self.vars["left_eye_size"].set(0.55)
            self.vars["right_eye_size"].set(-0.30)
            self.vars["pupil_size"].set(-0.80)
            self.vars["mouth_width"].set(1.05)
            self.vars["mouth_curve"].set(1.15)
            self.vars["mouth_asym"].set(0.60)
            self.vars["contrast"].set(2.7)
        elif num == 3:
            self.vars["skull_stretch"].set(1.05)
            self.vars["jaw_pull"].set(1.15)
            self.vars["cheek_width"].set(-0.85)
            self.vars["eye_slant"].set(0.95)
            self.vars["neck_width"].set(-0.55)
            self.vars["contrast"].set(2.9)
            self.vars["dither_colors"].set(4)
        elif num == 4:
            self.vars["hollow_cheeks"].set(1.25)
            self.vars["chin_point"].set(1.10)
            self.vars["eye_y"].set(-0.65)
            self.vars["shadow_crush"].set(2.15)
            self.vars["contrast"].set(3.1)
            self.vars["dither_colors"].set(4)
        elif num == 5:
            self.vars["glasses"].set(True)
            self.vars["crown_lift"].set(0.45)
            self.vars["cheek_width"].set(-0.35)
            self.vars["eye_shift"].set(-0.25)
            self.vars["left_eye_size"].set(0.22)
            self.vars["right_eye_size"].set(0.22)
            self.vars["neck_width"].set(-0.35)
            self.vars["shoulder_width"].set(-0.40)
        self.update_image()

if __name__ == "__main__":
    root = tk.Tk()
    app = AdvancedFaceEditorV2(root)
    root.mainloop()
