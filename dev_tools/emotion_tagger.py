import tkinter as tk
from pathlib import Path
from PIL import Image, ImageTk

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

ASSET_DIR = find_asset_root()
CHARS_DIR = ASSET_DIR / "game_ready"

EMOTIONS = [
    ("neutral", "NEUTRAL (Спокойный)", "#4a6b82"),
    ("happy", "HAPPY (Ухмылка / Довольный)", "#3d7a4c"),
    ("angry", "ANGRY (Злой / Агрессия)", "#9e3b33"),
    ("afraid", "AFRAID (Испуг / Паника)", "#8c6d32"),
]


class EmotionTaggerApp:
    def __init__(self, root: tk.Tk):
        self.root = root
        self.root.title("Разметка эмоций — Прокрутка фоток и перетаскивание лейблов")
        self.root.geometry("1240x820")
        self.root.configure(bg="#1b1815")

        if not CHARS_DIR.exists():
            raise FileNotFoundError(f"Папка {CHARS_DIR} не найдена!")

        self.folders = sorted([d for d in CHARS_DIR.iterdir() if d.is_dir()])
        self.folder_idx = 0

        self.photo_cards: list[dict] = []
        self.assigned: dict[Path, str] = {}
        self.drag_emo: str | None = None
        self.drag_title: str = ""
        self.drag_color: str = "#444"
        self.ghost_lbl: tk.Label | None = None

        self._build_ui()
        if self.folders:
            self.load_character(0)

    def _build_ui(self) -> None:
        top = tk.Frame(self.root, bg="#14110e", pady=8)
        top.pack(fill=tk.X)

        self.title_lbl = tk.Label(top, text="", fg="#f0d59b", bg="#14110e", font=("Consolas", 13, "bold"))
        self.title_lbl.pack(side=tk.LEFT, padx=16)

        tk.Button(top, text="◀ Пред. перс", command=self.prev_char, bg="#3a322a", fg="white", padx=10).pack(side=tk.RIGHT, padx=6)
        tk.Button(top, text="След. перс ▶", command=self.next_char, bg="#3a322a", fg="white", padx=10).pack(side=tk.RIGHT, padx=6)

        # Центральная область со скроллбаром и прокруткой колёсиком
        mid = tk.Frame(self.root, bg="#221d18")
        mid.pack(fill=tk.BOTH, expand=True, padx=14, pady=8)

        self.vbar = tk.Scrollbar(mid, orient=tk.VERTICAL)
        self.vbar.pack(side=tk.RIGHT, fill=tk.Y)

        self.canvas = tk.Canvas(mid, bg="#221d18", highlightthickness=0, yscrollcommand=self.vbar.set)
        self.canvas.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        self.vbar.config(command=self.canvas.yview)

        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

        # Закреплённая нижняя панель со стикерами-лейблами и кнопкой сохранения
        bottom = tk.Frame(self.root, bg="#14110e", pady=10)
        bottom.pack(fill=tk.X)

        pills_row = tk.Frame(bottom, bg="#14110e")
        pills_row.pack(fill=tk.X, padx=16, pady=(0, 8))

        for code, title, hex_c in EMOTIONS:
            lbl = tk.Label(
                pills_row, text=f"☰ {title}", bg=hex_c, fg="white",
                font=("Arial", 10, "bold"), padx=14, pady=8, relief=tk.RAISED, bd=2, cursor="hand2"
            )
            lbl.pack(side=tk.LEFT, padx=8)
            lbl.bind("<ButtonPress-1>", lambda e, c=code, t=title, col=hex_c: self.start_drag(e, c, t, col))
            lbl.bind("<B1-Motion>", self.on_drag_motion)
            lbl.bind("<ButtonRelease-1>", self.on_drag_release)

        tk.Button(
            pills_row, text="💾 Сохранить и далее (Enter)", command=self.save_and_next,
            bg="#2d6b43", fg="white", font=("Arial", 11, "bold"), padx=16, pady=6
        ).pack(side=tk.RIGHT, padx=8)

        tk.Label(
            bottom,
            text="Колёсико мыши: листать фотки вверх/вниз | Зажми ЛКМ на цветном лейбле и перетащи на фотку | При совпадении старому файлу добавится индекс _old_N",
            fg="#b8ad9a", bg="#14110e", font=("Arial", 9)
        ).pack(anchor="w", padx=24)

        self.root.bind("<Return>", lambda _e: self.save_and_next())
    def _on_mousewheel(self, event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")

    def load_character(self, idx: int) -> None:
        self.folder_idx = idx % len(self.folders)
        folder = self.folders[self.folder_idx]
        pngs = sorted(folder.glob("*.png"))

        self.assigned.clear()
        for p in pngs:
            stem_low = p.stem.lower()
            for emo_code, _, _ in EMOTIONS:
                if stem_low == emo_code:
                    self.assigned[p] = emo_code

        self.title_lbl.config(
            text=f"[{self.folder_idx + 1}/{len(self.folders)}] Персонаж: {folder.name}  (фоток: {len(pngs)})"
        )
        self.canvas.yview_moveto(0.0)
        self._render_canvas(pngs)

    def _render_canvas(self, pngs: list[Path]) -> None:
        self.canvas.delete("all")
        self.photo_cards.clear()

        cols = 4
        card_w, card_h = 260, 340
        pad_x, pad_y = 24, 24
        start_x = 175

        max_y = 400
        for i, p in enumerate(pngs):
            col = i % cols
            row = i // cols
            cx = start_x + col * (card_w + pad_x)
            cy = 190 + row * (card_h + pad_y)

            img = Image.open(p).convert("RGBA")
            img.thumbnail((225, 255), Image.Resampling.LANCZOS)
            tk_img = ImageTk.PhotoImage(img)

            x0, y0 = cx - card_w // 2, cy - card_h // 2
            x1, y1 = cx + card_w // 2, cy + card_h // 2
            max_y = max(max_y, y1 + 30)

            self.canvas.create_rectangle(x0, y0, x1, y1, fill="#2e2720", outline="#7a6852", width=2)
            self.canvas.create_image(cx, cy - 22, image=tk_img)
            self.canvas.create_text(cx, y1 - 46, text=p.name[:32], fill="#d8cbb8", font=("Consolas", 9))

            emo = self.assigned.get(p)
            badge_col = "#3a332c"
            badge_txt = "НЕТ ЛЕЙБЛА"
            for code, title, hex_c in EMOTIONS:
                if code == emo:
                    badge_col = hex_c
                    badge_txt = title
                    break

            self.canvas.create_rectangle(x0 + 12, y1 - 34, x1 - 12, y1 - 8, fill=badge_col, outline="#e6d6b8")
            self.canvas.create_text(cx, y1 - 21, text=badge_txt, fill="white", font=("Arial", 9, "bold"))

            self.photo_cards.append({"path": p, "tk_img": tk_img, "bbox": (x0, y0, x1, y1)})

        self.canvas.config(scrollregion=(0, 0, 1200, max_y))

    def start_drag(self, event, code: str, title: str, color: str) -> None:
        self.drag_emo = code
        self.drag_title = title
        self.drag_color = color
        self.ghost_lbl = tk.Label(self.root, text=title, bg=color, fg="white", font=("Arial", 10, "bold"), padx=10, pady=5, bd=2, relief=tk.SOLID)
        self.on_drag_motion(event)

    def on_drag_motion(self, event) -> None:
        if self.ghost_lbl:
            rx = event.x_root - self.root.winfo_rootx()
            ry = event.y_root - self.root.winfo_rooty()
            self.ghost_lbl.place(x=rx - 90, y=ry - 15)

    def on_drag_release(self, event) -> None:
        if self.ghost_lbl:
            self.ghost_lbl.destroy()
            self.ghost_lbl = None
        if not self.drag_emo:
            return

        emo = self.drag_emo
        self.drag_emo = None

        # Переводим экранные координаты мыши в координаты прокрученного Canvas
        cx = self.canvas.canvasx(event.x_root - self.canvas.winfo_rootx())
        cy = self.canvas.canvasy(event.y_root - self.canvas.winfo_rooty())

        for card in self.photo_cards:
            x0, y0, x1, y1 = card["bbox"]
            if x0 <= cx <= x1 and y0 <= cy <= y1:
                for k, v in list(self.assigned.items()):
                    if v == emo:
                        del self.assigned[k]
                self.assigned[card["path"]] = emo
                folder = self.folders[self.folder_idx]
                self._render_canvas(sorted(folder.glob("*.png")))
                break

    @staticmethod
    def _backup_existing_with_index(target_path: Path) -> None:
        """Если файл target_path уже занят, сдвигает его в target_old_1.png, target_old_2.png и т.д."""
        if not target_path.exists():
            return
        idx = 1
        while True:
            backup = target_path.with_name(f"{target_path.stem}_old_{idx}{target_path.suffix}")
            if not backup.exists():
                target_path.rename(backup)
                return
            idx += 1

    def save_and_next(self) -> None:
        folder = self.folders[self.folder_idx]
        if not self.assigned:
            self.next_char()
            return

        # 1. Сначала уводим выбранные файлы во временные имена
        temp_moves: list[tuple[Path, Path]] = []
        for idx, (src_path, emo_code) in enumerate(self.assigned.items()):
            if src_path.exists():
                tmp_path = folder / f"__tmp_{idx}_{emo_code}.png"
                src_path.rename(tmp_path)
                temp_moves.append((tmp_path, folder / f"{emo_code}.png"))

        # 2. Если целевое имя (например neutral.png) занято старым невыбранным файлом — добавляем ему индекс _old_N
        for tmp_path, final_path in temp_moves:
            self._backup_existing_with_index(final_path)
            tmp_path.rename(final_path)

        print(f"💾 Готово для {folder.name}: {[f.name for _, f in temp_moves]}")
        self.next_char()

    def next_char(self) -> None:
        self.load_character(self.folder_idx + 1)

    def prev_char(self) -> None:
        self.load_character(self.folder_idx - 1)


def main() -> None:
    root = tk.Tk()
    EmotionTaggerApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
