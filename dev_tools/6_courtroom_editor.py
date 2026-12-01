"""Визуальный drag-and-move редактор зала суда (жители + направляющие интерфейса суда)."""

from __future__ import annotations

from copy import deepcopy
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dev_tools._common import (
        make_fallback_court_bg,
        make_fallback_portrait,
        save_json_file_atomic,
    )
except ImportError:
    from _common import (
        make_fallback_court_bg,
        make_fallback_portrait,
        save_json_file_atomic,
    )

from core.content.config_defaults import DEFAULT_COURT_RESIDENTS, DEFAULT_UI_LAYOUT

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Редактор зала суда (Drag & Move) — court_layout.json"

COURT_GUIDE_RECTS = ("console_rect", "dossier_panel", "exile_btn", "present_clue_btn", "to_duty_btn")
COURT_GUIDE_POINTS = ("header_pos", "standing_pos", "feedback_pos", "calendar_pos", "sel_pos", "log_pos")


def get_project_asset_root() -> Path:
    return Path(__file__).resolve().parent.parent / "assets"


def _read_json_raw(path: Path, fallback: Dict[str, Any]) -> Dict[str, Any]:
    if path.exists():
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return deepcopy(fallback)
class CourtroomDocument:
    """Модель зала суда без принудительного мерджа дефолтов."""

    def __init__(
        self,
        residents: Optional[Dict[str, Any]] = None,
        court_ui: Optional[Dict[str, Any]] = None,
        court_path: Optional[Path] = None,
        ui_path: Optional[Path] = None,
    ):
        root = get_project_asset_root()
        self.court_path = court_path or (root / "court_layout.json")
        self.ui_path = ui_path or (root / "ui_layout.json")

        if residents is None:
            self.residents = deepcopy(_read_json_raw(self.court_path, DEFAULT_COURT_RESIDENTS))
        else:
            self.residents = deepcopy(residents)

        if court_ui is None:
            full_ui = _read_json_raw(self.ui_path, DEFAULT_UI_LAYOUT)
            self._full_ui = full_ui
            if "court" not in full_ui or not isinstance(full_ui["court"], dict):
                full_ui["court"] = deepcopy(DEFAULT_UI_LAYOUT["court"])
            else:
                for k, v in DEFAULT_UI_LAYOUT["court"].items():
                    full_ui["court"].setdefault(k, deepcopy(v))
            self.court_ui = full_ui["court"]
        else:
            self._full_ui = deepcopy(DEFAULT_UI_LAYOUT)
            self.court_ui = deepcopy(court_ui)
            self._full_ui["court"] = self.court_ui

        self._undo_stack: List[tuple] = []

    def push_undo(self) -> None:
        self._undo_stack.append((deepcopy(self.residents), deepcopy(self.court_ui)))
        if len(self._undo_stack) > 50:
            self._undo_stack.pop(0)

    def undo(self) -> bool:
        if not self._undo_stack:
            return False
        res, ui = self._undo_stack.pop()
        self.residents = res
        self.court_ui = ui
        self._full_ui["court"] = self.court_ui
        return True
    def reset_to_defaults(self) -> None:
        self.push_undo()
        self.residents = deepcopy(DEFAULT_COURT_RESIDENTS)
        self.court_ui = deepcopy(DEFAULT_UI_LAYOUT["court"])
        self._full_ui["court"] = self.court_ui

    def add_resident(self, char_id: str, name: Optional[str] = None, x: float = 640.0, y: float = 360.0) -> Dict[str, Any]:
        self.push_undo()
        z_vals = (int(v.get("z_index", 1)) for v in self.residents.values() if isinstance(v, dict))
        max_z = max(z_vals, default=1)
        entry = {
            "name": name or char_id,
            "x": round(x, 1),
            "y": round(y, 1),
            "scale": 0.40,
            "flip_x": False,
            "emotion": "neutral",
            "z_index": max_z + 1,
            "crop_bottom": 0.35,
            "brightness": 1.0,
        }
        self.residents[char_id] = entry
        return entry

    def remove_resident(self, char_id: str) -> bool:
        if char_id not in self.residents:
            return False
        self.push_undo()
        del self.residents[char_id]
        return True

    def set_resident_pos(self, char_id: str, x: float, y: float, record_undo: bool = False) -> None:
        if char_id not in self.residents:
            return
        if record_undo:
            self.push_undo()
        self.residents[char_id]["x"] = round(float(x), 1)
        self.residents[char_id]["y"] = round(float(y), 1)

    def move_resident(self, char_id: str, dx: float, dy: float, record_undo: bool = True) -> None:
        if char_id not in self.residents:
            return
        if record_undo:
            self.push_undo()
        entry = self.residents[char_id]
        entry["x"] = round(float(entry.get("x", 0.0)) + dx, 1)
        entry["y"] = round(float(entry.get("y", 0.0)) + dy, 1)

    def move_ui_guide(self, guide_id: str, dx: float, dy: float, record_undo: bool = True) -> None:
        guide = self.court_ui.get(guide_id)
        if not isinstance(guide, (list, tuple)) or len(guide) < 2:
            return
        if record_undo:
            self.push_undo()
        guide[0] = round(float(guide[0]) + dx, 1)
        guide[1] = round(float(guide[1]) + dy, 1)

    def scale_resident(self, char_id: str, delta: float) -> float:
        if char_id not in self.residents:
            return 0.4
        self.push_undo()
        nxt = max(0.08, round(float(self.residents[char_id].get("scale", 0.4)) + delta, 3))
        self.residents[char_id]["scale"] = nxt
        return nxt
    def flip_resident(self, char_id: str) -> bool:
        if char_id not in self.residents:
            return False
        self.push_undo()
        val = not bool(self.residents[char_id].get("flip_x", False))
        self.residents[char_id]["flip_x"] = val
        return val

    def set_crop_bottom(self, char_id: str, delta: float) -> float:
        if char_id not in self.residents:
            return 0.0
        self.push_undo()
        cur = float(self.residents[char_id].get("crop_bottom", 0.0))
        nxt = max(0.0, min(0.75, round(cur + delta, 2)))
        self.residents[char_id]["crop_bottom"] = nxt
        return nxt

    def set_brightness(self, char_id: str, delta: float) -> float:
        if char_id not in self.residents:
            return 1.0
        self.push_undo()
        cur = float(self.residents[char_id].get("brightness", 1.0))
        nxt = max(0.25, min(1.25, round(cur + delta, 2)))
        self.residents[char_id]["brightness"] = nxt
        return nxt

    def save(self, court_path: Optional[Path] = None, ui_path: Optional[Path] = None) -> Path:
        c_target = court_path or self.court_path
        u_target = ui_path or self.ui_path
        save_json_file_atomic(c_target, self.residents)
        self._full_ui["court"] = deepcopy(self.court_ui)
        save_json_file_atomic(u_target, self._full_ui)
        return c_target


def _run_gui():
    import arcade
    from PIL import Image, ImageEnhance

    try:
        from dev_tools.prop_styler import stylize_prop_with_shadow
    except ImportError:
        from prop_styler import stylize_prop_with_shadow
    class PlacedResident:
        def __init__(self, char_id: str, name: str, emotions_imgs: dict, cfg: dict):
            self.char_id = char_id
            self.name = name
            self.emo_names = list(emotions_imgs.keys())
            default_emo = "neutral" if "neutral" in self.emo_names else next(iter(self.emo_names))

            self.cfg = cfg
            self.cfg.setdefault("name", name)
            self.cfg.setdefault("emotion", default_emo)
            self.cfg.setdefault("crop_bottom", 0.0)
            self.cfg.setdefault("brightness", 1.0)
            self.cfg.setdefault("flip_x", False)
            self.cfg.setdefault("z_index", 2)

            self.raw_pil = {}
            for emo, src in emotions_imgs.items():
                self.raw_pil[emo] = Image.open(src).convert("RGBA") if isinstance(src, Path) else src.convert("RGBA")

            self.sprite = arcade.Sprite()
            self.rebuild_texture()

        def rebuild_texture(self):
            emo = self.cfg["emotion"]
            if emo not in self.raw_pil:
                emo = next(iter(self.emo_names))
                self.cfg["emotion"] = emo

            pil_img = self.raw_pil[emo].copy()
            w, h = pil_img.size

            crop_b = float(self.cfg["crop_bottom"])
            if crop_b > 0.01:
                pil_img = pil_img.crop((0, 0, w, max(20, int(h * (1.0 - crop_b)))))

            if self.cfg["flip_x"]:
                pil_img = pil_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

            bright = float(self.cfg["brightness"])
            if abs(bright - 1.0) > 0.02:
                r, g, b, a = pil_img.split()
                rgb = ImageEnhance.Brightness(Image.merge("RGB", (r, g, b))).enhance(bright)
                rr, gg, bb = rgb.split()
                pil_img = Image.merge("RGBA", (rr, gg, bb, a))

            buf = io.BytesIO()
            pil_img.save(buf, format="PNG")
            buf.seek(0)
            self.sprite.texture = arcade.load_texture(buf)
            self.sprite.center_x = float(self.cfg["x"])
            self.sprite.center_y = float(self.cfg["y"])
            self.sprite.scale = float(self.cfg["scale"])
    class CourtroomEditorView(arcade.View):
        def __init__(self):
            super().__init__()
            self.asset_root = get_project_asset_root()
            self.doc = CourtroomDocument(
                court_path=self.asset_root / "court_layout.json",
                ui_path=self.asset_root / "ui_layout.json",
            )
            self.bg_list = arcade.SpriteList()
            self.load_court_background()
            self.roster = self.scan_roster()
            self.roster_idx = 0
            self.placed: List[PlacedResident] = []
            self.char_sprites = arcade.SpriteList()
            self.hovered = None
            self.selected = None
            self.selected_guide: Optional[str] = None
            self.dragging = None
            self.dragging_guide: Optional[str] = None
            self.drag_offset = (0.0, 0.0)
            self.show_ui_guides = True
            self.status_msg = f"Файл: {self.doc.court_path}"
            self.load_saved_scene()

        def load_court_background(self):
            raw_dir = self.asset_root / "raw_props"
            ready_dir = self.asset_root / "desk_ready"
            ready_dir.mkdir(parents=True, exist_ok=True)
            court_ready = ready_dir / "court_bg.png"
            if not court_ready.exists() and raw_dir.exists():
                for p in sorted(raw_dir.glob("*")):
                    if p.is_file() and "court" in p.stem.lower():
                        cfg = {"style_on": True, "palette": "lamp", "pixel_width": 460, "contrast": 1.75, "brightness": 0.95, "colors": 6, "scanlines": True, "shadow_opacity": 0.0}
                        stylize_prop_with_shadow(Image.open(p).convert("RGBA"), cfg).save(court_ready, format="PNG")
                        break
            bg_sp = arcade.Sprite()
            if court_ready.exists():
                bg_sp = arcade.Sprite(str(court_ready))
            else:
                fb = make_fallback_court_bg(SCREEN_WIDTH, SCREEN_HEIGHT)
                if fb is not None:
                    buf = io.BytesIO()
                    fb.save(buf, format="PNG")
                    buf.seek(0)
                    bg_sp.texture = arcade.load_texture(buf)
            if bg_sp.texture is not None:
                bg_sp.scale_x = SCREEN_WIDTH / max(1, bg_sp.width)
                bg_sp.scale_y = SCREEN_HEIGHT / max(1, bg_sp.height)
                bg_sp.center_x = SCREEN_WIDTH // 2
                bg_sp.center_y = SCREEN_HEIGHT // 2
                self.bg_list.append(bg_sp)
        def scan_roster(self):
            chars_root = self.asset_root / "game_ready"
            if not chars_root.exists() or not any(chars_root.iterdir()):
                chars_root = self.asset_root / "game_ready_recolored"
            result = []
            if chars_root.exists():
                for folder in sorted([d for d in chars_root.iterdir() if d.is_dir()]):
                    emos = {png.stem: png for png in sorted(folder.glob("*.png"))}
                    if emos:
                        result.append({"name": folder.name, "emotions": emos})
            existing = {r["name"] for r in result}
            for cid in DEFAULT_COURT_RESIDENTS:
                if cid not in existing:
                    fb = make_fallback_portrait(cid)
                    if fb is not None:
                        result.append({"name": cid, "emotions": {"neutral": fb}})
            return result

        def get_roster_item(self, idx):
            return self.roster[idx % len(self.roster)] if self.roster else None

        def load_saved_scene(self):
            self.placed.clear()
            roster_map = {r["name"]: r["emotions"] for r in self.roster}
            for cid, cfg in self.doc.residents.items():
                if not isinstance(cfg, dict):
                    continue
                cname = cfg.get("name", cid)
                emos = roster_map.get(cname) or ({"neutral": make_fallback_portrait(cname)} if make_fallback_portrait(cname) else None)
                if emos:
                    self.placed.append(PlacedResident(cid, cname, emos, cfg))
            self.sync_order()

        def spawn_current_from_roster(self):
            if not self.roster:
                return
            item = self.get_roster_item(self.roster_idx)
            base = item["name"]
            cid = base if base not in self.doc.residents else next(f"{base}_{i}" for i in range(2, 99) if f"{base}_{i}" not in self.doc.residents)
            res = PlacedResident(cid, base, item["emotions"], self.doc.add_resident(cid, name=base))
            self.placed.append(res)
            self.selected = res
            self.sync_order()
            self.status_msg = f"Добавлен: {cid}"

        def remove_selected(self):
            if self.selected and self.selected in self.placed:
                rem = self.selected.char_id
                self.doc.remove_resident(rem)
                self.placed.remove(self.selected)
                self.selected = None
                self.sync_order()
                self.status_msg = f"Удалён: {rem}"

        def sync_order(self):
            self.placed.sort(key=lambda r: r.cfg["z_index"])
            self.char_sprites = arcade.SpriteList()
            for r in self.placed:
                r.cfg["x"] = round(r.sprite.center_x, 1)
                r.cfg["y"] = round(r.sprite.center_y, 1)
                r.cfg["scale"] = round(r.sprite.scale_x, 3)
                self.doc.residents[r.char_id] = dict(r.cfg)
                self.char_sprites.append(r.sprite)

        def get_resident_at(self, x, y):
            for r in reversed(self.placed):
                if r.sprite.collides_with_point((x, y)):
                    return r
            return None

        def get_guide_at(self, x, y) -> Optional[str]:
            if not self.show_ui_guides:
                return None
            for k in reversed(COURT_GUIDE_POINTS):
                arr = self.doc.court_ui.get(k)
                if isinstance(arr, list) and len(arr) >= 2:
                    px, py = arr[:2]
                    if abs(x - px) <= 18 and abs(y - py) <= 18:
                        return k
            hits = []
            for k in COURT_GUIDE_RECTS:
                arr = self.doc.court_ui.get(k)
                if isinstance(arr, list) and len(arr) >= 4:
                    rx, ry, rw, rh = arr[:4]
                    if rx <= x <= rx + rw and ry <= y <= ry + rh:
                        hits.append((rw * rh, k))
            if hits:
                _, best_k = min(hits, key=lambda item: item)
                return best_k
            return None
        def change_scale(self, r, delta):
            if r:
                r.cfg["scale"] = self.doc.scale_resident(r.char_id, delta)
                r.sprite.scale = r.cfg["scale"]

        def cycle_emotion(self, r, step=1):
            if r:
                r.cfg["emotion"] = r.emo_names[(r.emo_names.index(r.cfg["emotion"]) + step) % len(r.emo_names)]
                r.rebuild_texture()

        def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
            self.change_scale(self.hovered or self.selected, 0.025 * scroll_y)

        def on_mouse_motion(self, x, y, dx, dy):
            self.hovered = self.get_resident_at(x, y)
            if self.dragging:
                ox, oy = self.drag_offset
                self.dragging.sprite.center_x = x + ox
                self.dragging.sprite.center_y = y + oy
            elif self.dragging_guide:
                ox, oy = self.drag_offset
                arr = self.doc.court_ui[self.dragging_guide]
                arr[:2] = [round(x + ox, 1), round(y + oy, 1)]

        def on_mouse_press(self, x, y, button, modifiers):
            if y >= SCREEN_HEIGHT - 44:
                if 12 <= x <= 48: self.roster_idx = (self.roster_idx - 1) % max(1, len(self.roster))
                elif 285 <= x <= 321: self.roster_idx = (self.roster_idx + 1) % max(1, len(self.roster))
                elif 332 <= x <= 475: self.spawn_current_from_roster()
                elif 485 <= x <= 595: self.remove_selected()
                elif 1030 <= x <= 1140:
                    self.doc.reset_to_defaults(); self.selected = None; self.load_saved_scene()
                    self.status_msg = "Сброс: 11 жителей по умолчанию"
                elif 1150 <= x <= 1268: self.save_layout()
                return
            hit = self.get_resident_at(x, y)
            if hit:
                self.selected, self.selected_guide = hit, None
                self.doc.push_undo(); self.dragging = hit
                self.drag_offset = (hit.sprite.center_x - x, hit.sprite.center_y - y)
                return
            g_hit = self.get_guide_at(x, y)
            if g_hit:
                self.selected, self.selected_guide = None, g_hit
                self.doc.push_undo(); self.dragging_guide = g_hit
                gx, gy = self.doc.court_ui[g_hit][:2]
                self.drag_offset = (gx - x, gy - y)
                return
            self.selected = self.selected_guide = None

        def on_mouse_release(self, x, y, button, modifiers):
            if self.dragging:
                self.doc.set_resident_pos(self.dragging.char_id, self.dragging.sprite.center_x, self.dragging.sprite.center_y)
                self.dragging = None
            self.dragging_guide = None

        def on_key_press(self, key, modifiers):
            target = self.selected or self.hovered
            step = 12 if (modifiers & arcade.key.MOD_SHIFT) else 2
            if key in (arcade.key.N, arcade.key.ENTER): self.spawn_current_from_roster()
            elif key == arcade.key.TAB: self.roster_idx = (self.roster_idx + 1) % max(1, len(self.roster))
            elif key == arcade.key.O: self.show_ui_guides = not self.show_ui_guides
            elif key == arcade.key.S: self.save_layout()
            elif key == arcade.key.Z and self.doc.undo():
                self.selected = None; self.load_saved_scene(); self.status_msg = "Отмена (Undo)"
            elif key in (arcade.key.DELETE, arcade.key.BACKSPACE): self.remove_selected()
            elif target:
                if key == arcade.key.LEFT: target.sprite.center_x -= step; self.sync_order()
                elif key == arcade.key.RIGHT: target.sprite.center_x += step; self.sync_order()
                elif key == arcade.key.E: self.cycle_emotion(target, 1)
                elif key == arcade.key.Q: self.cycle_emotion(target, -1)
                elif key == arcade.key.F: target.cfg["flip_x"] = self.doc.flip_resident(target.char_id); target.rebuild_texture()
                elif key == arcade.key.W: target.cfg["crop_bottom"] = self.doc.set_crop_bottom(target.char_id, 0.04); target.rebuild_texture()
                elif key == arcade.key.X: target.cfg["crop_bottom"] = self.doc.set_crop_bottom(target.char_id, -0.04); target.rebuild_texture()
                elif key == arcade.key.KEY_1: target.cfg["brightness"] = self.doc.set_brightness(target.char_id, -0.08); target.rebuild_texture()
                elif key == arcade.key.KEY_2: target.cfg["brightness"] = self.doc.set_brightness(target.char_id, 0.08); target.rebuild_texture()
                elif key in (arcade.key.EQUAL, arcade.key.NUM_ADD, arcade.key.UP): self.change_scale(target, 0.03)
                elif key in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT, arcade.key.DOWN): self.change_scale(target, -0.03)
                elif key == arcade.key.PAGEUP: target.cfg["z_index"] += 1; self.sync_order()
                elif key == arcade.key.PAGEDOWN: target.cfg["z_index"] -= 1; self.sync_order()

        def save_layout(self):
            self.sync_order()
            saved = self.doc.save()
            self.status_msg = f"Сохранено: {saved.name} + ui_layout.json"

        def on_draw(self):
            self.clear()
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (38, 32, 26))
            self.bg_list.draw()
            self.char_sprites.draw()
            if self.show_ui_guides:
                labels = {"console_rect": "КОНСОЛЬ СУДА", "dossier_panel": "ДОСЬЕ", "exile_btn": "ИЗГНАТЬ", "present_clue_btn": "УЛИКА", "to_duty_btn": "В ДЕЖУРКУ"}
                for gk, title in labels.items():
                    arr = self.doc.court_ui.get(gk)
                    if isinstance(arr, list) and len(arr) >= 4:
                        rx, ry, rw, rh = arr[:4]
                        col = (0, 255, 170) if self.selected_guide == gk else (225, 195, 120, 170)
                        arcade.draw_lrbt_rectangle_filled(rx, rx + rw, ry, ry + rh, (20, 18, 16, 110))
                        arcade.draw_lrbt_rectangle_outline(rx, rx + rw, ry, ry + rh, col, 2)
                        arcade.draw_text(title, rx + 8, ry + rh - 18, col, 9, bold=(self.selected_guide == gk))
                for pk in COURT_GUIDE_POINTS:
                    arr = self.doc.court_ui.get(pk)
                    if isinstance(arr, list) and len(arr) >= 2:
                        px, py = arr[:2]
                        col = (0, 255, 170) if self.selected_guide == pk else (255, 180, 90)
                        arcade.draw_circle_filled(px, py, 6, col)
                        arcade.draw_text(pk, px + 10, py - 5, col, 8)
            if self.hovered:
                sp = self.hovered.sprite
                arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (255, 220, 100, 180), 2)
            if self.selected:
                sp = self.selected.sprite
                arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (0, 255, 170), 2)
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 44, SCREEN_HEIGHT, (18, 18, 22, 235))
            cur_item = self.get_roster_item(self.roster_idx)
            cur_name = cur_item["name"] if cur_item else "Нет папок"
            arcade.draw_lrbt_rectangle_filled(12, 48, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (55, 55, 65))
            arcade.draw_text("<", 25, SCREEN_HEIGHT - 29, (255, 255, 255), 13, bold=True)
            arcade.draw_text(f"[{self.roster_idx + 1}/{max(1, len(self.roster))}] {cur_name}", 58, SCREEN_HEIGHT - 28, (255, 255, 255), 11)
            arcade.draw_lrbt_rectangle_filled(285, 321, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (55, 55, 65))
            arcade.draw_text(">", 298, SCREEN_HEIGHT - 29, (255, 255, 255), 13, bold=True)
            arcade.draw_lrbt_rectangle_filled(332, 475, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (35, 115, 75))
            arcade.draw_text("+ Добавить (N)", 346, SCREEN_HEIGHT - 28, (255, 255, 255), 11, bold=True)
            arcade.draw_lrbt_rectangle_filled(485, 595, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (140, 50, 50) if self.selected else (50, 50, 55))
            arcade.draw_text("Удалить (Del)", 497, SCREEN_HEIGHT - 28, (255, 255, 255), 10)
            arcade.draw_lrbt_rectangle_filled(1030, 1140, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (75, 65, 45))
            arcade.draw_text("Сброс 11 чел.", 1042, SCREEN_HEIGHT - 28, (255, 255, 255), 10)
            arcade.draw_lrbt_rectangle_filled(1150, 1268, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (35, 105, 145))
            arcade.draw_text("Сохранить (S)", 1162, SCREEN_HEIGHT - 28, (255, 255, 255), 10, bold=True)
            info = f"{self.selected.char_id} | Эм:{self.selected.cfg['emotion']} | Обр:{int(self.selected.cfg['crop_bottom']*100)}% | Свет:{int(self.selected.cfg['brightness']*100)}% | Sc:{self.selected.cfg['scale']:.2f}" if self.selected else self.status_msg
            arcade.draw_text(info, 608, SCREEN_HEIGHT - 28, (0, 255, 170) if self.selected else (220, 220, 220), 9)
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 28, (0, 0, 0, 215))
            arcade.draw_text("ЛКМ: двигать | Колёсико: размер | W/X: низ | 1/2: свет | Q/E: эмоция | F: зеркало | PgUp/Dn: слой | O: UI | Z: undo | S: сохр.", 10, 8, (215, 215, 215), 9)

    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(CourtroomEditorView())
    arcade.run()


def main():
    _run_gui()


if __name__ == "__main__":
    main()
