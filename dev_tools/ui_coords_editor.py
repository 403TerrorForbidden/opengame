"""Редактор координат UI-элементов (drag-and-drop).

Позволяет визуально расставить кнопки, текстовые блоки и панели на экране,
перетаскивая их мышкой, и сохраняет полученные координаты в
assets/ui_layout.json для базового разрешения 1280x720.

Запуск:
    python dev_tools/ui_coords_editor.py
"""

from __future__ import annotations

import json
from pathlib import Path

import arcade

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Редактор координат UI — перетаскивание объектов и сохранение в JSON"

BASE_DIR = Path(__file__).resolve().parent

UI_LAYOUT_PATH = BASE_DIR / ".." / "assets" / "ui_layout.json"
WINDOW_LAYOUT_PATH = BASE_DIR / ".." / "assets" / "window_layout.json"

PALETTE = {
    "paper": (234, 224, 184),
    "paper_dark": (216, 199, 148),
    "folder_dark": (102, 74, 48),
    "ink": (28, 22, 17),
    "ink_soft": (82, 68, 52),
    "stamp_red": (158, 34, 28),
    "red_dim": (124, 30, 24),
    "gold": (192, 152, 68),
    "shadow": (14, 12, 10),
    "baize": (36, 64, 47),
    "bakelite": (34, 29, 25),
}


def find_asset_root() -> Path:
    for name in ["asset", "assets"]:
        p = BASE_DIR / name
        if p.exists():
            return p
    return BASE_DIR / "assets"


class UIElement:
    """Один редактируемый UI-элемент с прямоугольной зоной и текстовой меткой."""

    def __init__(
        self,
        section: str,
        key: str,
        x: float,
        y: float,
        w: float,
        h: float,
        label: str = "",
        anchor_x: float = 0.0,
        anchor_y: float = 0.0,
    ):
        self.section = section
        self.key = key
        self.x = float(x)
        self.y = float(y)
        self.w = float(w)
        self.h = float(h)
        self.label = label
        self.anchor_x = float(anchor_x)
        self.anchor_y = float(anchor_y)
        self.visible = True
        self.enabled = True

    @property
    def left(self) -> float:
        return self.x - self.w * self.anchor_x

    @property
    def right(self) -> float:
        return self.left + self.w

    @property
    def bottom(self) -> float:
        return self.y - self.h * self.anchor_y

    @property
    def top(self) -> float:
        return self.bottom + self.h

    def contains(self, px: float, py: float) -> bool:
        return self.left <= px <= self.right and self.bottom <= py <= self.top

    def to_dict(self) -> dict:
        return {
            "x": round(self.x, 2),
            "y": round(self.y, 2),
            "w": round(self.w, 2),
            "h": round(self.h, 2),
            "anchor_x": round(self.anchor_x, 3),
            "anchor_y": round(self.anchor_y, 3),
            "label": self.label,
        }


class UICoordsEditorView(arcade.View):
    """Главное окно редактора: холст с перетаскиваемыми объектами и панель управления."""

    def __init__(self):
        super().__init__()
        self.asset_root = find_asset_root()
        self.ui_layout_path = self.asset_root / "ui_layout.json"
        self.window_layout_path = self.asset_root / "window_layout.json"

        self.ui_layout: dict = {}
        self.window_layout: dict = {}
        self.elements: list[UIElement] = []

        self.hovered: UIElement | None = None
        self.selected: UIElement | None = None
        self.dragging: UIElement | None = None
        self.drag_offset = (0.0, 0.0)
        self.resizing: UIElement | None = None
        self.resize_corner = ""  # "tl", "tr", "bl", "br"

        self.show_grid = True
        self.grid_step = 40.0
        self.snap = True

        self.message = ""
        self.message_timer = 0.0

        self._load_layout()
        self._build_elements()

    # ------------------------------------------------------------------ load / build

    def _load_layout(self) -> None:
        if self.ui_layout_path.exists():
            with open(self.ui_layout_path, "r", encoding="utf-8") as f:
                self.ui_layout = json.load(f)
        if self.window_layout_path.exists():
            with open(self.window_layout_path, "r", encoding="utf-8") as f:
                self.window_layout = json.load(f)

    def _build_elements(self) -> None:
        self.elements.clear()
        hud = self.ui_layout.get("hud", {})

        def add(section: str, key: str, values: list, label: str = ""):
            if not values or len(values) < 4:
                return
            x, y, w, h = values[:4]
            ax = values[4] if len(values) > 4 else 0.0
            ay = values[5] if len(values) > 5 else 0.0
            self.elements.append(
                UIElement(section, key, x, y, w, h, label, ax, ay)
            )

        # Кнопки и панели HUD
        add("hud", "dialogue_box", hud.get("dialogue_box", [24, 5, 704, 174]), "Диалоговый бланк")
        add("hud", "folder", hud.get("folder", [746, 5, 510, 174]), "Папка действий")
        add("hud", "hud_top", hud.get("hud_top", [28, 690, 410, 14]), "Плашка акта/смены")
        add("hud", "sys_toast", hud.get("sys_toast", [640, 690, 442, 14]), "Тост/уведомление")
        add("hud", "visitor_name_lbl", hud.get("visitor_name_lbl", [44, 164, 342, 13]), "Имя посетителя")
        add("hud", "trust_lbl", hud.get("trust_lbl", [412, 166, 160, 12]), "Доверие")
        add("hud", "nerve_lbl", hud.get("nerve_lbl", [578, 166, 154, 12]), "Нервы")
        add("hud", "empty_window_lbl", hud.get("empty_window_lbl", [44, 164, 342, 13]), "Пустое окошко")
        add("hud", "empty_calls_lbl", hud.get("empty_calls_lbl", [920, 164, 260, 12]), "Вызовов осталось")
        add("hud", "toggle_cam_btn", hud.get("toggle_cam_btn", [934, 674, 158, 34]), "Кнопка Стол/Окошко")
        add("hud", "end_day_btn", hud.get("end_day_btn", [1100, 674, 164, 34]), "Конец смены")
        add("hud", "shoot_btn", hud.get("shoot_btn", [1048, 228, 208, 38]), "Выстрел")
        add("hud", "incident_box", hud.get("incident_box", [24, 190, 320, 128]), "Блок заявления")
        add("hud", "incident_hdr", hud.get("incident_hdr", [38, 300, 292, 12]), "Заголовок заявления")
        add("hud", "incident_title", hud.get("incident_title", [38, 278, 292, 48]), "Текст заявления")
        add("hud", "inc_accept_btn", hud.get("inc_accept_btn", [36, 202, 140, 26]), "Принять заявление")
        add("hud", "inc_reject_btn", hud.get("inc_reject_btn", [188, 202, 140, 26]), "Отклонить заявление")
        add("hud", "choice_header_lbl", hud.get("choice_header_lbl", [766, 160, 470, 12]), "Заголовок реплик")
        add("hud", "choice_back_btn", hud.get("choice_back_btn", [766, 15, 230, 22]), "Назад к вопросам")

        # Вкладки
        tabs_cfg = hud.get("tabs", {})
        tab_h = tabs_cfg.get("h", 24)
        for tab_key in ("ask", "evidence", "pressure"):
            tab = tabs_cfg.get(tab_key, {})
            add("hud", f"tab:{tab_key}", [tab.get("x", 764), 720 - 190 - tab_h, tab.get("w", 152), tab_h], f"Вкладка {tab_key}")

        # Пикер улик
        pc = hud.get("picker", {})
        add("hud", "picker:title", pc.get("title_txt", [204, 602, 870, 14]), "Заголовок пикера")
        add("hud", "picker:preview", pc.get("preview_txt", [220, 248, 832, 65]), "Превью улики")
        add("hud", "picker:panel", pc.get("panel", [180, 110, 1100, 510]), "Панель пикера")
        add("hud", "picker:prev_panel", pc.get("preview_panel", [204, 126, 868, 138]), "Панель превью")

        # Оконный макет
        wl = self.window_layout
        win = wl.get("window", {})
        char = wl.get("character", {})
        add("window", "window", [win.get("x", 640), win.get("y", 405), 200, 120], "Окошко дежурного")
        add("window", "character", [char.get("x", 640), char.get("target_y", 395), 220, 300], "Персонаж в окошке")

    # ------------------------------------------------------------------ helpers

    def _save(self) -> None:
        """Записывает текущие позиции элементов обратно в ui_layout.json (базовое разрешение)."""
        hud = self.ui_layout.setdefault("hud", {})

        def put(section_key: str, key: str, values: list):
            if section_key == "hud":
                hud[key] = values
            elif section_key == "window":
                self.window_layout.setdefault("window", {}).update({"x": values[0], "y": values[1]})
            elif section_key == "character":
                self.window_layout.setdefault("character", {}).update({"x": values[0], "target_y": values[1]})

        for el in self.elements:
            vals = [el.x, el.y, el.w, el.h, el.anchor_x, el.anchor_y]
            put(el.section, el.key, vals)

        # Вкладки — обновить h
        tabs_cfg = hud.setdefault("tabs", {})
        for el in self.elements:
            if el.key.startswith("tab:"):
                tab_key = el.key.split(":", 1)[1]
                tabs_cfg[tab_key] = {
                    "x": el.x,
                    "w": el.w,
                    "h": el.h,
                }

        with open(self.ui_layout_path, "w", encoding="utf-8") as f:
            json.dump(self.ui_layout, f, ensure_ascii=False, indent=2)
        with open(self.window_layout_path, "w", encoding="utf-8") as f:
            json.dump(self.window_layout, f, ensure_ascii=False, indent=2)

        self.message = f"✅ Сохранено в {self.ui_layout_path.name} и {self.window_layout_path.name}"
        self.message_timer = 4.0

    def _get_element_at(self, x: float, y: float) -> UIElement | None:
        for el in reversed(self.elements):
            if el.visible and el.contains(x, y):
                return el
        return None

    def _resize_handle_at(self, el: UIElement, x: float, y: float) -> str | None:
        """Определяет, за quale угол схватили элемент для ресайза (8 пикселей вокруг углов)."""
        tol = 8.0
        corners = {
            "tl": (el.left, el.bottom),
            "tr": (el.right, el.bottom),
            "bl": (el.left, el.top),
            "br": (el.right, el.top),
        }
        for name, (cx, cy) in corners.items():
            if abs(x - cx) <= tol and abs(y - cy) <= tol:
                return name
        return None

    # ------------------------------------------------------------------ arcade events

    def on_show_view(self) -> None:
        pass

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if button == arcade.MOUSE_BUTTON_LEFT:
            hit = self._get_element_at(x, y)
            self.selected = hit
            self.dragging = None
            self.resizing = None
            self.resize_corner = ""
            if hit is None:
                return
            corner = self._resize_handle_at(hit, x, y)
            if corner:
                # Ресайз по правому нижу угла
                self.resizing = hit
                self.resize_corner = corner
            else:
                self.dragging = hit
                self.drag_offset = (hit.x - x, hit.y - y)
        elif button == arcade.MOUSE_BUTTON_RIGHT:
            hit = self._get_element_at(x, y)
            self.selected = hit
            self.dragging = None
            self.resizing = None
            self.resize_corner = ""

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.hovered = self._get_element_at(x, y)
        if self.dragging is not None:
            nx = x + self.drag_offset[0]
            ny = y + self.drag_offset[1]
            if self.snap:
                nx = round(nx / self.grid_step) * self.grid_step
                ny = round(ny / self.grid_step) * self.grid_step
            self.dragging.x = nx
            self.dragging.y = ny
        elif self.resizing is not None:
            if self.resize_corner == "br":
                self.resizing.w = max(20.0, x - self.resizing.left)
                self.resizing.h = max(20.0, self.resizing.top - y)
            elif self.resize_corner == "bl":
                new_left = x
                self.resizing.w = max(20.0, self.resizing.right - new_left)
                self.resizing.x = new_left + self.resizing.w * self.resizing.anchor_x
                self.resizing.h = max(20.0, self.resizing.top - y)
            elif self.resize_corner == "tr":
                self.resizing.w = max(20.0, x - self.resizing.left)
                new_top = y
                self.resizing.h = max(20.0, new_top - self.resizing.bottom)
                self.resizing.y = self.resizing.bottom + self.resizing.h * self.resizing.anchor_y
            elif self.resize_corner == "tl":
                new_left = x
                new_top = y
                self.resizing.w = max(20.0, self.resizing.right - new_left)
                self.resizing.x = new_left + self.resizing.w * self.resizing.anchor_x
                self.resizing.h = max(20.0, new_top - self.resizing.bottom)
                self.resizing.y = self.resizing.bottom + self.resizing.h * self.resizing.anchor_y

    def on_mouse_release(self, x: float, y: float, button: int, modifiers: int) -> None:
        self.dragging = None
        self.resizing = None
        self.resize_corner = ""

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE:
            self.selected = None
            self.dragging = None
            self.resizing = None
        elif key == arcade.key.S:
            self._save()
        elif key == arcade.key.G:
            self.show_grid = not self.show_grid
        elif key == arcade.key.N:
            self.snap = not self.snap
        elif key == arcade.key.DELETE and self.selected is not None:
            self.selected.visible = False
            self.selected = None
        elif self.selected is not None:
            step = 2.0 if (modifiers & arcade.key.MOD_SHIFT) else 0.5
            if key == arcade.key.LEFT:
                self.selected.x -= step
            elif key == arcade.key.RIGHT:
                self.selected.x += step
            elif key == arcade.key.UP:
                self.selected.y += step
            elif key == arcade.key.DOWN:
                self.selected.y -= step
            elif key in (arcade.key.EQUAL, arcade.key.NUM_ADD):
                self.selected.w += step
                self.selected.h += step
            elif key in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT):
                self.selected.w = max(20.0, self.selected.w - step)
                self.selected.h = max(20.0, self.selected.h - step)

    def on_update(self, dt: float) -> None:
        if self.message_timer > 0:
            self.message_timer = max(0.0, self.message_timer - dt)
            if self.message_timer == 0:
                self.message = ""

    # ------------------------------------------------------------------ draw

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (26, 28, 30))

        if self.show_grid:
            for gx in range(0, SCREEN_WIDTH, int(self.grid_step)):
                arcade.draw_line(gx, 0, gx, SCREEN_HEIGHT, (45, 48, 52), 1)
            for gy in range(0, SCREEN_HEIGHT, int(self.grid_step)):
                arcade.draw_line(0, gy, SCREEN_WIDTH, gy, (45, 48, 52), 1)

        # Рисуем все элементы
        for el in self.elements:
            if not el.visible:
                continue
            col = PALETTE["paper_dark"] if el is not self.selected and el is not self.hovered else PALETTE["gold"]
            if el is self.selected:
                col = (0, 255, 170)
            elif el is self.hovered:
                col = (255, 220, 100)

            arcade.draw_lrbt_rectangle_outline(el.left, el.right, el.bottom, el.top, col, 2)
            arcade.draw_lrbt_rectangle_filled(el.left + 1, el.right - 1, el.bottom + 1, el.top - 1, (*col, 30))

            # Углы ресайза
            if el is self.selected:
                tol = 6.0
                for cx, cy in ((el.left, el.bottom), (el.right, el.bottom), (el.left, el.top), (el.right, el.top)):
                    arcade.draw_circle_filled(cx, cy, tol, PALETTE["gold"])

            # Подпись
            lbl = el.label or f"{el.section}:{el.key}"
            arcade.draw_text(
                lbl, el.left + 4, el.top + 4, PALETTE["paper"], 10, bold=True,
                anchor_x="left", anchor_y="bottom",
            )
            # Координаты
            arcade.draw_text(
                f"{el.x:.0f},{el.y:.0f}  {el.w:.0f}x{el.h:.0f}",
                el.left + 4, el.bottom - 14, PALETTE["ink_soft"], 9,
                anchor_x="left", anchor_y="top",
            )

        # Панель управления снизу
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 34, (18, 18, 20, 240))
        arcade.draw_text(
            "ЛКМ: перетащить | ПКМ: выделить | Колёсико (в игре): — | Стрелки: сдвиг выделенного (±Shift) | "
            "+/-: размер выделенного | ЛКМ на угол: ресайз | G: сетка | N: привязка | DEL: скрыть | S: СОХРАНИТЬ JSON | ESC: сброс",
            12, 10, PALETTE["paper"], 10, anchor_x="left", anchor_y="bottom",
        )

        if self.message:
            arcade.draw_text(self.message, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 30, (0, 255, 170), 14,
                             anchor_x="center", anchor_y="center", bold=True)

        if self.selected:
            arcade.draw_text(
                f"Выделено: {self.selected.section}:{self.selected.key}  "
                f"x={self.selected.x:.0f} y={self.selected.y:.0f} w={self.selected.w:.0f} h={self.selected.h:.0f}",
                SCREEN_WIDTH // 2, SCREEN_HEIGHT - 56, PALETTE["gold"], 12, anchor_x="center", anchor_y="center",
            )


def main():
    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE, resizable=True)
    window.show_view(UICoordsEditorView())
    arcade.run()


if __name__ == "__main__":
    main()
