"""Универсальный drag-and-move редактор элементов интерфейса по экранам (assets/ui_layout.json)."""

from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from dev_tools._common import find_asset_root, load_json_file, save_json_file_atomic
except ImportError:
    from _common import find_asset_root, load_json_file, save_json_file_atomic

from core.content.config_defaults import DEFAULT_UI_LAYOUT

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Универсальный редактор UI экранов (Drag & Move) — ui_layout.json"

EDITABLE_SECTIONS = (
    "start_menu",
    "intro",
    "morning_report",
    "court",
    "evening",
    "raid",
    "hayloft",
    "ending",
    "notebook_overlay",
    "phone_overlay",
    "radio_overlay",
    "map_overlay",
)


def _is_num_list(val: Any, length: int) -> bool:
    return (
        isinstance(val, list)
        and len(val) == length
        and all(isinstance(v, (int, float)) for v in val)
    )


class UILayoutDocument:
    """Headless-совместимая модель разметки ui_layout.json с Undo, привязкой к сетке и сохранением."""

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        self.path = path or (find_asset_root() / "ui_layout.json")
        if data is None:
            self.data = load_json_file(self.path, DEFAULT_UI_LAYOUT)
        else:
            merged = deepcopy(DEFAULT_UI_LAYOUT)
            for k, v in data.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(deepcopy(v))
                else:
                    merged[k] = deepcopy(v)
            self.data = merged
        self._undo_stack: List[Dict[str, Any]] = []
        self.grid_size: int = 8
        self.snap_enabled: bool = False

    def list_sections(self) -> List[str]:
        return [s for s in EDITABLE_SECTIONS if isinstance(self.data.get(s), dict)]

    def list_elements(self, section: str) -> List[Tuple[str, str, List[float]]]:
        sec = self.data.get(section, {})
        out: List[Tuple[str, str, List[float]]] = []
        for k, v in sec.items():
            if _is_num_list(v, 4):
                out.append((k, "rect", [float(c) for c in v]))
            elif _is_num_list(v, 2):
                out.append((k, "pos", [float(c) for c in v]))
        return out

    def push_undo(self) -> None:
        self._undo_stack.append(deepcopy(self.data))
        if len(self._undo_stack) > 60:
            self._undo_stack.pop(0)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self.data = self._undo_stack.pop()
        return True

    def reset_section(self, section: str) -> None:
        if section not in DEFAULT_UI_LAYOUT:
            return
        self.push_undo()
        self.data[section] = deepcopy(DEFAULT_UI_LAYOUT[section])

    def _snap(self, val: float) -> float:
        if not self.snap_enabled or self.grid_size <= 1:
            return round(val, 1)
        return float(round(val / self.grid_size) * self.grid_size)

    def move_element(self, section: str, key: str, dx: float, dy: float, record_undo: bool = True) -> None:
        sec = self.data.get(section)
        if not isinstance(sec, dict) or key not in sec:
            return
        val = sec[key]
        if not (_is_num_list(val, 2) or _is_num_list(val, 4)):
            return
        if record_undo:
            self.push_undo()
        val[0] = self._snap(float(val[0]) + dx)
        val[1] = self._snap(float(val[1]) + dy)

    def set_element_pos(self, section: str, key: str, x: float, y: float, record_undo: bool = False) -> None:
        sec = self.data.get(section)
        if not isinstance(sec, dict) or key not in sec:
            return
        val = sec[key]
        if not (_is_num_list(val, 2) or _is_num_list(val, 4)):
            return
        if record_undo:
            self.push_undo()
        val[0] = self._snap(float(x))
        val[1] = self._snap(float(y))

    def resize_element(self, section: str, key: str, dw: float, dh: float, record_undo: bool = True) -> None:
        sec = self.data.get(section)
        if not isinstance(sec, dict) or key not in sec:
            return
        val = sec[key]
        if not _is_num_list(val, 4):
            return
        if record_undo:
            self.push_undo()
        val[2] = max(24.0, self._snap(float(val[2]) + dw))
        val[3] = max(20.0, self._snap(float(val[3]) + dh))

    def to_dict(self) -> Dict[str, Any]:
        return deepcopy(self.data)

    def save(self, path: Optional[Path] = None) -> Path:
        target = path or self.path
        return save_json_file_atomic(target, self.data)


def _run_gui():
    import arcade

    class UILayoutEditorView(arcade.View):
        def __init__(self):
            super().__init__()
            self.doc = UILayoutDocument(path=find_asset_root() / "ui_layout.json")
            self.sections = self.doc.list_sections()
            self.sec_idx = 0
            self.selected_key: Optional[str] = None
            self.dragging_mode: Optional[str] = None  # "move" | "resize"
            self.drag_offset = (0.0, 0.0)
            self.drag_start_size = (0.0, 0.0)
            self.drag_start_mouse = (0.0, 0.0)
            self.status_msg = "ЛКМ: двигать | Угол: размер"
            self._select_first_in_section()

        @property
        def current_section(self) -> str:
            return self.sections[self.sec_idx % len(self.sections)]

        def _select_first_in_section(self):
            elems = self.doc.list_elements(self.current_section)
            self.selected_key = elems[0][0] if elems else None

        def _to_screen_coords(self, section: str, kind: str, vals: List[float]) -> List[float]:
            if section == "phone_overlay":
                cx, cy = SCREEN_WIDTH / 2.0, SCREEN_HEIGHT / 2.0
                if kind == "rect":
                    return [cx + vals[0], cy + vals[1], vals[2], vals[3]]
                return [cx + vals[0], cy + vals[1]]
            if section == "radio_overlay":
                sec = self.doc.data["radio_overlay"]
                bx = (SCREEN_WIDTH - float(sec.get("box_w", 880))) / 2.0
                by = (SCREEN_HEIGHT - float(sec.get("box_h", 592))) / 2.0
                if kind == "rect":
                    return [bx + vals[0], by + vals[1], vals[2], vals[3]]
                return [bx + vals[0], by + vals[1]]
            return list(vals)

        def _from_screen_xy(self, section: str, sx: float, sy: float) -> Tuple[float, float]:
            if section == "phone_overlay":
                return sx - SCREEN_WIDTH / 2.0, sy - SCREEN_HEIGHT / 2.0
            if section == "radio_overlay":
                sec = self.doc.data["radio_overlay"]
                bx = (SCREEN_WIDTH - float(sec.get("box_w", 880))) / 2.0
                by = (SCREEN_HEIGHT - float(sec.get("box_h", 592))) / 2.0
                return sx - bx, sy - by
            return sx, sy

        def _hit_test(self, x: float, y: float) -> Tuple[Optional[str], str]:
            sec = self.current_section
            elems = self.doc.list_elements(sec)
            # 1. Resize handle у rect
            for key, kind, vals in reversed(elems):
                if kind == "rect":
                    rx, ry, rw, rh = self._to_screen_coords(sec, kind, vals)
                    if rx + rw - 14 <= x <= rx + rw + 6 and ry - 6 <= y <= ry + 14:
                        return key, "resize"
            # 2. Точки (pos)
            for key, kind, vals in reversed(elems):
                if kind == "pos":
                    px, py = self._to_screen_coords(sec, kind, vals)
                    if abs(x - px) <= 18 and abs(y - py) <= 18:
                        return key, "move"
            # 3. Прямоугольники (сначала самые маленькие)
            rect_hits = []
            for key, kind, vals in elems:
                if kind == "rect":
                    rx, ry, rw, rh = self._to_screen_coords(sec, kind, vals)
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        rect_hits.append((rw * rh, key))
            if rect_hits:
                rect_hits.sort(key=lambda item: item[0])
                return rect_hits[0][1], "move"
            return None, "move"

        def on_mouse_press(self, x: float, y: float, button: int, modifiers: int):
            if y >= SCREEN_HEIGHT - 54:
                return
            hit_key, mode = self._hit_test(x, y)
            if hit_key is None:
                return
            self.selected_key = hit_key
            self.doc.push_undo()
            self.dragging_mode = mode
            vals = self.doc.data[self.current_section][hit_key]
            kind = "rect" if len(vals) == 4 else "pos"
            sc = self._to_screen_coords(self.current_section, kind, vals)
            if mode == "resize":
                self.drag_start_size = (sc[2], sc[3])
                self.drag_start_mouse = (x, y)
            else:
                self.drag_offset = (sc[0] - x, sc[1] - y)

        def on_mouse_motion(self, x: float, y: float, dx: float, dy: float):
            if not self.dragging_mode or not self.selected_key:
                return
            sec = self.current_section
            if self.dragging_mode == "move":
                ox, oy = self.drag_offset
                lx, ly = self._from_screen_xy(sec, x + ox, y + oy)
                self.doc.set_element_pos(sec, self.selected_key, lx, ly, record_undo=False)
            elif self.dragging_mode == "resize":
                sw, sh = self.drag_start_size
                mx0, my0 = self.drag_start_mouse
                nw = max(24.0, round(sw + (x - mx0)))
                nh = max(20.0, round(sh - (y - my0)))
                if self.doc.snap_enabled:
                    g = self.doc.grid_size
                    nw = float(max(24, round(nw / g) * g))
                    nh = float(max(20, round(nh / g) * g))
                arr = self.doc.data[sec][self.selected_key]
                arr[2] = nw
                arr[3] = nh

        def on_mouse_release(self, x: float, y: float, button: int, modifiers: int):
            self.dragging_mode = None

        def on_key_press(self, key: int, modifiers: int):
            step = 16 if (modifiers & arcade.key.MOD_SHIFT) else 2
            sec = self.current_section
            if key == arcade.key.TAB:
                d = -1 if (modifiers & arcade.key.MOD_SHIFT) else 1
                self.sec_idx = (self.sec_idx + d) % len(self.sections)
                self._select_first_in_section()
            elif arcade.key.KEY_1 <= key <= arcade.key.KEY_9:
                idx = key - arcade.key.KEY_1
                if idx < len(self.sections):
                    self.sec_idx = idx
                    self._select_first_in_section()
            elif key == arcade.key.G:
                self.doc.snap_enabled = not self.doc.snap_enabled
                self.status_msg = f"Сетка {self.doc.grid_size}px: {'ВКЛ' if self.doc.snap_enabled else 'ВЫКЛ'}"
            elif key == arcade.key.Z:
                if self.doc.undo():
                    self.status_msg = "Отмена (Undo)"
            elif key == arcade.key.BACKSPACE:
                self.doc.reset_section(sec)
                self.status_msg = f"Сброс секции {sec}"
            elif key == arcade.key.S:
                out = self.doc.save()
                self.status_msg = f"Сохранено: {out.name}"
                print(f"💾 UI разметка сохранена в {out}")
            elif self.selected_key:
                if key == arcade.key.LEFT:
                    self.doc.move_element(sec, self.selected_key, -step, 0)
                elif key == arcade.key.RIGHT:
                    self.doc.move_element(sec, self.selected_key, step, 0)
                elif key == arcade.key.UP:
                    self.doc.move_element(sec, self.selected_key, 0, step)
                elif key == arcade.key.DOWN:
                    self.doc.move_element(sec, self.selected_key, 0, -step)
                elif key == arcade.key.N:
                    elems = [e[0] for e in self.doc.list_elements(sec)]
                    if elems:
                        cur = elems.index(self.selected_key) if self.selected_key in elems else 0
                        self.selected_key = elems[(cur + 1) % len(elems)]

        def on_draw(self):
            self.clear()
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (36, 33, 29))

            # Сетка
            grid_step = 32 if not self.doc.snap_enabled else self.doc.grid_size * 4
            for gx in range(0, SCREEN_WIDTH, grid_step):
                arcade.draw_line(gx, 0, gx, SCREEN_HEIGHT, (52, 48, 42, 120), 1)
            for gy in range(0, SCREEN_HEIGHT, grid_step):
                arcade.draw_line(0, gy, SCREEN_WIDTH, gy, (52, 48, 42, 120), 1)

            sec = self.current_section
            if sec in ("phone_overlay", "radio_overlay"):
                box_w = float(self.doc.data[sec].get("box_w", 840))
                box_h = float(self.doc.data[sec].get("box_h", 600))
                bx = (SCREEN_WIDTH - box_w) / 2.0
                by = (SCREEN_HEIGHT - box_h) / 2.0
                arcade.draw_lrbt_rectangle_outline(bx, bx + box_w, by, by + box_h, (160, 140, 100), 2)

            for key, kind, vals in self.doc.list_elements(sec):
                is_sel = (key == self.selected_key)
                sc = self._to_screen_coords(sec, kind, vals)
                if kind == "rect":
                    rx, ry, rw, rh = sc
                    col = (0, 255, 170) if is_sel else (218, 194, 138)
                    fill = (35, 65, 50, 165) if is_sel else (24, 24, 28, 135)
                    arcade.draw_lrbt_rectangle_filled(rx, rx + rw, ry, ry + rh, fill)
                    arcade.draw_lrbt_rectangle_outline(rx, rx + rw, ry, ry + rh, col, 2)
                    arcade.draw_lrbt_rectangle_filled(rx + rw - 11, rx + rw, ry, ry + 11, col)
                    arcade.draw_text(f"{key} [{int(vals[0])},{int(vals[1])} {int(vals[2])}x{int(vals[3])}]", rx + 6, ry + rh - 18, col, 9, bold=is_sel)
                else:
                    px, py = sc
                    col = (0, 255, 170) if is_sel else (255, 185, 95)
                    arcade.draw_circle_filled(px, py, 7, col)
                    arcade.draw_circle_outline(px, py, 13, col, 2)
                    arcade.draw_text(f"{key} [{int(vals[0])},{int(vals[1])}]", px + 14, py - 5, col, 9, bold=is_sel)

            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 54, SCREEN_HEIGHT, (14, 14, 18, 230))
            arcade.draw_text(
                f"Экран [{self.sec_idx + 1}/{len(self.sections)}]: {sec} | Элемент: {self.selected_key or '-'} | {self.status_msg}",
                14,
                SCREEN_HEIGHT - 22,
                (0, 255, 170),
                11,
                bold=True,
            )
            arcade.draw_text(
                "TAB/1-9: экран | ЛКМ: двигать / угол-размер | N: след. элемент | Стрелки: сдвиг | G: сетка | Z: undo | Backspace: сброс | S: сохранить",
                14,
                SCREEN_HEIGHT - 44,
                (220, 220, 220),
                10,
            )

    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(UILayoutEditorView())
    arcade.run()


def main():
    _run_gui()


if __name__ == "__main__":
    main()
