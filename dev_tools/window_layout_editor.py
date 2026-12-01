"""Визуальный drag-and-move редактор окошка дежурного, посетителя и панелей допроса (window_layout.json)."""

from __future__ import annotations

from copy import deepcopy
import io
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

try:
    from dev_tools._common import (
        find_asset_root,
        load_json_file,
        make_fallback_portrait,
        make_fallback_window_cutout,
        save_json_file_atomic,
    )
except ImportError:
    from _common import (
        find_asset_root,
        load_json_file,
        make_fallback_portrait,
        make_fallback_window_cutout,
        save_json_file_atomic,
    )

from core.content.config_defaults import DEFAULT_WINDOW_LAYOUT

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Редактор окошка дежурного (Drag & Move) — window_layout.json"

RECT_ELEMENTS = ("dialogue_box", "folder_rect", "incident_box")
HUD_RECT_KEYS = ("toggle_cam_btn", "end_day_btn", "shoot_btn")
ALL_ELEMENTS = (
    "character",
    "window",
    "dialogue_box",
    "folder_rect",
    "incident_box",
    "hud_controls.toggle_cam_btn",
    "hud_controls.end_day_btn",
    "hud_controls.shoot_btn",
)


class WindowLayoutDocument:
    """Headless-совместимая модель разметки окошка дежурного с историей Undo и сохранением в JSON."""

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        self.path = path or (find_asset_root() / "window_layout.json")
        if data is None:
            self.data = load_json_file(self.path, DEFAULT_WINDOW_LAYOUT)
        else:
            merged = deepcopy(DEFAULT_WINDOW_LAYOUT)
            for k, v in data.items():
                if isinstance(v, dict) and isinstance(merged.get(k), dict):
                    merged[k].update(deepcopy(v))
                else:
                    merged[k] = deepcopy(v)
            self.data = merged
        self._undo_stack: List[Dict[str, Any]] = []

    def push_undo(self) -> None:
        self._undo_stack.append(deepcopy(self.data))
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        self.data = self._undo_stack.pop()
        return True

    def reset(self) -> None:
        self.push_undo()
        self.data = deepcopy(DEFAULT_WINDOW_LAYOUT)

    def get_rect(self, element_id: str) -> Optional[List[float]]:
        if element_id in RECT_ELEMENTS:
            d = self.data[element_id]
            return [float(d["x"]), float(d["y"]), float(d["w"]), float(d["h"])]
        if element_id.startswith("hud_controls."):
            key = element_id.split(".", 1)[1]
            arr = self.data["hud_controls"].get(key)
            if isinstance(arr, list) and len(arr) >= 4:
                return [float(arr[0]), float(arr[1]), float(arr[2]), float(arr[3])]
        return None

    def get_pos(self, element_id: str) -> Tuple[float, float]:
        if element_id == "character":
            c = self.data["character"]
            return float(c["x"]), float(c["target_y"])
        if element_id == "window":
            w = self.data["window"]
            return float(w["x"]), float(w["y"])
        rect = self.get_rect(element_id)
        if rect is not None:
            return rect[0], rect[1]
        return 0.0, 0.0

    def move_element(self, element_id: str, dx: float, dy: float, record_undo: bool = True) -> None:
        if record_undo:
            self.push_undo()
        if element_id == "character":
            self.data["character"]["x"] = round(float(self.data["character"]["x"]) + dx, 1)
            self.data["character"]["target_y"] = round(float(self.data["character"]["target_y"]) + dy, 1)
        elif element_id == "window":
            self.data["window"]["x"] = round(float(self.data["window"]["x"]) + dx, 1)
            self.data["window"]["y"] = round(float(self.data["window"]["y"]) + dy, 1)
        elif element_id in RECT_ELEMENTS:
            self.data[element_id]["x"] = round(float(self.data[element_id]["x"]) + dx, 1)
            self.data[element_id]["y"] = round(float(self.data[element_id]["y"]) + dy, 1)
        elif element_id.startswith("hud_controls."):
            key = element_id.split(".", 1)[1]
            arr = self.data["hud_controls"][key]
            arr[0] = round(float(arr[0]) + dx, 1)
            arr[1] = round(float(arr[1]) + dy, 1)

    def set_element_pos(self, element_id: str, x: float, y: float, record_undo: bool = False) -> None:
        if record_undo:
            self.push_undo()
        if element_id == "character":
            self.data["character"]["x"] = round(float(x), 1)
            self.data["character"]["target_y"] = round(float(y), 1)
        elif element_id == "window":
            self.data["window"]["x"] = round(float(x), 1)
            self.data["window"]["y"] = round(float(y), 1)
        elif element_id in RECT_ELEMENTS:
            self.data[element_id]["x"] = round(float(x), 1)
            self.data[element_id]["y"] = round(float(y), 1)
        elif element_id.startswith("hud_controls."):
            key = element_id.split(".", 1)[1]
            arr = self.data["hud_controls"][key]
            arr[0] = round(float(x), 1)
            arr[1] = round(float(y), 1)

    def resize_rect(self, element_id: str, dw: float, dh: float, record_undo: bool = True) -> None:
        if record_undo:
            self.push_undo()
        if element_id in RECT_ELEMENTS:
            d = self.data[element_id]
            d["w"] = max(80, round(float(d["w"]) + dw))
            d["h"] = max(48, round(float(d["h"]) + dh))
        elif element_id.startswith("hud_controls."):
            key = element_id.split(".", 1)[1]
            arr = self.data["hud_controls"][key]
            if len(arr) >= 4:
                arr[2] = max(60, round(float(arr[2]) + dw))
                arr[3] = max(24, round(float(arr[3]) + dh))

    def adjust_zoom(self, delta: float) -> float:
        self.push_undo()
        val = max(0.3, min(2.5, round(float(self.data["window"]["zoom"]) + delta, 3)))
        self.data["window"]["zoom"] = val
        return val

    def adjust_stretch_x(self, delta: float) -> float:
        self.push_undo()
        val = max(0.3, min(2.5, round(float(self.data["window"]["stretch_x"]) + delta, 3)))
        self.data["window"]["stretch_x"] = val
        return val

    def adjust_char_scale(self, delta: float) -> float:
        self.push_undo()
        val = max(0.2, min(2.0, round(float(self.data["character"]["scale"]) + delta, 3)))
        self.data["character"]["scale"] = val
        return val

    def to_dict(self) -> Dict[str, Any]:
        return deepcopy(self.data)

    def save(self, path: Optional[Path] = None) -> Path:
        target = path or self.path
        return save_json_file_atomic(target, self.data)


def _run_gui():
    import arcade

    def _pil_to_texture(pil_img):
        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        buf.seek(0)
        return arcade.load_texture(buf)

    class WindowLayoutEditorView(arcade.View):
        def __init__(self):
            super().__init__()
            self.asset_root = find_asset_root()
            self.doc = WindowLayoutDocument(path=self.asset_root / "window_layout.json")

            # Окно дежурного
            self.window_list = arcade.SpriteList()
            props_dir = self.asset_root / "props_ready"
            win_files = sorted(props_dir.glob("*.png")) if props_dir.exists() else []
            self.window_sprite = None
            if win_files:
                self.window_sprite = arcade.Sprite(str(win_files[0]))
            else:
                fb_win = make_fallback_window_cutout(SCREEN_WIDTH, SCREEN_HEIGHT)
                if fb_win is not None:
                    self.window_sprite = arcade.Sprite()
                    self.window_sprite.texture = _pil_to_texture(fb_win)
            if self.window_sprite is not None:
                self.base_win_scale = SCREEN_WIDTH / max(1, self.window_sprite.width)
                self.window_list.append(self.window_sprite)
            else:
                self.base_win_scale = 1.0

            # Персонажи
            chars_root = self.asset_root / "game_ready"
            if not chars_root.exists() or not any(chars_root.iterdir()):
                chars_root = self.asset_root / "game_ready_recolored"
            folders = sorted([d for d in chars_root.iterdir() if d.is_dir()]) if chars_root.exists() else []
            self.characters = []
            for folder in folders:
                emos = {png.stem: arcade.load_texture(str(png)) for png in sorted(folder.glob("*.png"))}
                if emos:
                    self.characters.append({"name": folder.name, "emotions": emos})
            if not self.characters:
                for cid in ("chairman", "seller", "milkmaid", "ranger", "geneticist"):
                    fb = make_fallback_portrait(cid)
                    if fb is not None:
                        self.characters.append({"name": cid, "emotions": {"neutral": _pil_to_texture(fb)}})

            self.char_idx = 0
            self.emo_names = []
            self.emo_idx = 0
            self.suspect_list = arcade.SpriteList()
            self.suspect = arcade.Sprite()
            self.suspect_list.append(self.suspect)
            self.is_entering = False
            self.anim_y = float(self.doc.data["character"]["target_y"])
            if self.characters:
                self._load_char(0, animate=False)

            self.selected_id: str = "character"
            self.dragging_mode: Optional[str] = None  # "move" | "resize"
            self.drag_offset = (0.0, 0.0)
            self.drag_start_size = (0.0, 0.0)
            self.drag_start_mouse = (0.0, 0.0)
            self.status_msg = "Готов к правке"

        def _load_char(self, idx: int, animate: bool = False):
            self.char_idx = idx % len(self.characters)
            cdata = self.characters[self.char_idx]
            self.emo_names = list(cdata["emotions"].keys())
            self.emo_idx = self.emo_names.index("neutral") if "neutral" in self.emo_names else 0
            self.suspect.texture = cdata["emotions"][self.emo_names[self.emo_idx]]
            if animate:
                self.anim_y = float(self.doc.data["character"]["hidden_y"])
                self.is_entering = True
            else:
                self.anim_y = float(self.doc.data["character"]["target_y"])
                self.is_entering = False

        def _sync_sprites(self):
            c = self.doc.data["character"]
            w = self.doc.data["window"]
            self.suspect.center_x = float(c["x"])
            self.suspect.center_y = self.anim_y if self.is_entering else float(c["target_y"])
            self.suspect.scale = float(c["scale"])
            if self.window_sprite:
                self.window_sprite.center_x = float(w["x"])
                self.window_sprite.center_y = float(w["y"])
                self.window_sprite.scale_x = self.base_win_scale * float(w["zoom"]) * float(w["stretch_x"])
                self.window_sprite.scale_y = self.base_win_scale * float(w["zoom"])

        def _hit_test(self, x: float, y: float) -> Tuple[Optional[str], str]:
            # 1. Сначала проверяем маркер resize у прямоугольников
            for eid in (*RECT_ELEMENTS, *(f"hud_controls.{k}" for k in HUD_RECT_KEYS)):
                r = self.doc.get_rect(eid)
                if r:
                    rx, ry, rw, rh = r
                    if rx + rw - 14 <= x <= rx + rw + 6 and ry - 6 <= y <= ry + 14:
                        return eid, "resize"
            # 2. Проверяем попадание внутрь кнопок HUD и панелей
            for eid in (*(f"hud_controls.{k}" for k in HUD_RECT_KEYS), *RECT_ELEMENTS):
                r = self.doc.get_rect(eid)
                if r:
                    rx, ry, rw, rh = r
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        return eid, "move"
            # 3. Персонаж
            if self.suspect.collides_with_point((x, y)):
                return "character", "move"
            # 4. Окошко
            if self.window_sprite and self.window_sprite.collides_with_point((x, y)):
                return "window", "move"
            return None, "move"

        def on_update(self, delta_time: float):
            target_y = float(self.doc.data["character"]["target_y"])
            if self.is_entering:
                diff = target_y - self.anim_y
                if abs(diff) > 1.0:
                    self.anim_y += diff * min(1.0, delta_time * 5.5)
                else:
                    self.anim_y = target_y
                    self.is_entering = False
            self._sync_sprites()

        def on_mouse_press(self, x: float, y: float, button: int, modifiers: int):
            self._sync_sprites()
            hit_id, mode = self._hit_test(x, y)
            if hit_id is None:
                return
            self.selected_id = hit_id
            self.doc.push_undo()
            self.dragging_mode = mode
            if mode == "resize":
                r = self.doc.get_rect(hit_id)
                self.drag_start_size = (r[2], r[3]) if r else (100.0, 60.0)
                self.drag_start_mouse = (x, y)
            else:
                px, py = self.doc.get_pos(hit_id)
                self.drag_offset = (px - x, py - y)

        def on_mouse_motion(self, x: float, y: float, dx: float, dy: float):
            if self.dragging_mode == "move" and self.selected_id:
                ox, oy = self.drag_offset
                self.doc.set_element_pos(self.selected_id, x + ox, y + oy, record_undo=False)
                self._sync_sprites()
            elif self.dragging_mode == "resize" and self.selected_id:
                sw, sh = self.drag_start_size
                mx0, my0 = self.drag_start_mouse
                nw = max(80, round(sw + (x - mx0)))
                nh = max(40, round(sh - (y - my0)))
                if self.selected_id in RECT_ELEMENTS:
                    self.doc.data[self.selected_id]["w"] = nw
                    self.doc.data[self.selected_id]["h"] = nh
                elif self.selected_id.startswith("hud_controls."):
                    k = self.selected_id.split(".", 1)[1]
                    self.doc.data["hud_controls"][k][2] = nw
                    self.doc.data["hud_controls"][k][3] = nh

        def on_mouse_release(self, x: float, y: float, button: int, modifiers: int):
            self.dragging_mode = None

        def on_mouse_scroll(self, x: float, y: float, scroll_x: float, scroll_y: float):
            if self.selected_id == "window":
                self.doc.adjust_zoom(0.03 * scroll_y)
            elif self.selected_id == "character":
                self.doc.adjust_char_scale(0.03 * scroll_y)

        def on_key_press(self, key: int, modifiers: int):
            step = 15 if (modifiers & arcade.key.MOD_SHIFT) else 3
            if key == arcade.key.TAB:
                idx = ALL_ELEMENTS.index(self.selected_id) if self.selected_id in ALL_ELEMENTS else 0
                self.selected_id = ALL_ELEMENTS[(idx + 1) % len(ALL_ELEMENTS)]
            elif key == arcade.key.SPACE and self.characters:
                self._load_char(self.char_idx + 1, animate=True)
            elif key == arcade.key.E and self.characters:
                self.emo_idx = (self.emo_idx + 1) % len(self.emo_names)
                self.suspect.texture = self.characters[self.char_idx]["emotions"][self.emo_names[self.emo_idx]]
            elif key == arcade.key.R:
                self.anim_y = float(self.doc.data["character"]["hidden_y"])
                self.is_entering = True
            elif key == arcade.key.LEFT:
                self.doc.move_element(self.selected_id, -step, 0)
            elif key == arcade.key.RIGHT:
                self.doc.move_element(self.selected_id, step, 0)
            elif key == arcade.key.UP:
                self.doc.move_element(self.selected_id, 0, step)
            elif key == arcade.key.DOWN:
                self.doc.move_element(self.selected_id, 0, -step)
            elif key in (arcade.key.EQUAL, arcade.key.NUM_ADD):
                self.doc.adjust_char_scale(0.02)
            elif key in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT):
                self.doc.adjust_char_scale(-0.02)
            elif key == arcade.key.BRACKETRIGHT:
                self.doc.adjust_zoom(0.03)
            elif key == arcade.key.BRACKETLEFT:
                self.doc.adjust_zoom(-0.03)
            elif key == arcade.key.D:
                self.doc.adjust_stretch_x(0.03)
            elif key == arcade.key.A:
                self.doc.adjust_stretch_x(-0.03)
            elif key == arcade.key.Z and (modifiers & arcade.key.MOD_CTRL or True):
                if self.doc.undo():
                    self.status_msg = "Отмена (Undo)"
            elif key == arcade.key.BACKSPACE:
                self.doc.reset()
                self.status_msg = "Сброс к стандарту"
            elif key == arcade.key.S:
                saved_to = self.doc.save()
                self.status_msg = f"Сохранено: {saved_to.name}"
                print(f"💾 {self.status_msg}")

        def on_draw(self):
            self.clear()
            self._sync_sprites()
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (74, 72, 68))

            self.suspect_list.draw()
            if self.window_sprite:
                self.window_list.draw()

            # Прямоугольники интерфейса допроса поверх сцены
            labels = {
                "dialogue_box": "ДИАЛОГ (dialogue_box)",
                "folder_rect": "ПАПКА (folder_rect)",
                "incident_box": "ПРОИСШЕСТВИЕ (incident_box)",
                "hud_controls.toggle_cam_btn": "КАМЕРА",
                "hud_controls.end_day_btn": "КОНЕЦ ДНЯ",
                "hud_controls.shoot_btn": "ВЫСТРЕЛ",
            }
            for eid, title in labels.items():
                r = self.doc.get_rect(eid)
                if not r:
                    continue
                rx, ry, rw, rh = r
                is_sel = (self.selected_id == eid)
                fill_col = (34, 48, 38, 175) if is_sel else (24, 24, 28, 150)
                line_col = (0, 255, 170) if is_sel else (210, 188, 130)
                arcade.draw_lrbt_rectangle_filled(rx, rx + rw, ry, ry + rh, fill_col)
                arcade.draw_lrbt_rectangle_outline(rx, rx + rw, ry, ry + rh, line_col, 2)
                arcade.draw_text(f"{title} [{int(rx)},{int(ry)} {int(rw)}x{int(rh)}]", rx + 8, ry + rh - 20, line_col, 10, bold=is_sel)
                # Ручка resize в правом нижнем углу
                arcade.draw_lrbt_rectangle_filled(rx + rw - 12, rx + rw, ry, ry + 12, line_col)

            # Подсветка выбранного спрайта (character/window)
            if self.selected_id == "character":
                sp = self.suspect
                arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (0, 255, 170), 2)
            elif self.selected_id == "window" and self.window_sprite:
                sp = self.window_sprite
                arcade.draw_lrbt_rectangle_outline(sp.left + 8, sp.right - 8, sp.bottom + 8, sp.top - 8, (255, 210, 80), 2)

            c = self.doc.data["character"]
            w = self.doc.data["window"]
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 54, SCREEN_HEIGHT, (12, 12, 16, 225))
            info = (
                f"Выбрано: {self.selected_id} | Чел: ({c['x']:.0f}, {c['target_y']:.0f}) scale={c['scale']:.2f} | "
                f"Окно: ({w['x']:.0f}, {w['y']:.0f}) zoom={w['zoom']:.2f} stretchX={w['stretch_x']:.2f} | {self.status_msg}"
            )
            help_line = "ЛКМ-тянуть: двигать/угол-размер | TAB: след. элемент | Колёсико/+/-: масштаб | A/D: ширина окна | [/]: зум | R: вход | Z: undo | S: сохранить"
            arcade.draw_text(info, 14, SCREEN_HEIGHT - 22, (0, 255, 170), 11, bold=True)
            arcade.draw_text(help_line, 14, SCREEN_HEIGHT - 44, (220, 220, 220), 10)

    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(WindowLayoutEditorView())
    arcade.run()


def main():
    _run_gui()


if __name__ == "__main__":
    main()
