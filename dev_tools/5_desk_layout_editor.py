"""Визуальный редактор оперативного стола и предметов (drag-and-move, desk_layout.json)."""

from __future__ import annotations

from copy import deepcopy
import io
import json
from pathlib import Path
from typing import Any, Dict, List, Optional

try:
    from dev_tools._common import (
        make_fallback_desk_bg,
        make_fallback_prop,
        save_json_file_atomic,
    )
except ImportError:
    from _common import (
        make_fallback_desk_bg,
        make_fallback_prop,
        save_json_file_atomic,
    )

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Редактор стола и предметов (Drag & Move) — desk_layout.json"


def get_project_asset_root() -> Path:
    """Всегда возвращает параллельную папку assets в корне проекта."""
    return Path(__file__).resolve().parent.parent / "assets"


def _normalize_desk_data(raw: Optional[Dict[str, Any]]) -> Dict[str, Any]:
    if not isinstance(raw, dict):
        return {}
    return deepcopy(raw)


class DeskLayoutDocument:
    """Headless-совместимая модель раскладки стола строго по desk_layout.json."""

    def __init__(self, data: Optional[Dict[str, Any]] = None, path: Optional[Path] = None):
        self.path = path or (get_project_asset_root() / "desk_layout.json")
        if data is None:
            if self.path.exists():
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
            else:
                loaded = {}
            self.data = _normalize_desk_data(loaded)
        else:
            self.data = _normalize_desk_data(data)
        self._undo_stack: List[Dict[str, Any]] = []

    @property
    def meta(self) -> Dict[str, Any]:
        return self.data.get("_meta", {})

    def prop_names(self) -> List[str]:
        return [k for k, v in self.data.items() if k != "_meta" and isinstance(v, dict)]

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
        if self.path.exists():
            self.data = _normalize_desk_data(json.loads(self.path.read_text(encoding="utf-8")))
        else:
            self.data = {}

    def ensure_prop(self, name: str, x: float = 640.0, y: float = 360.0, is_desk: bool = False) -> Dict[str, Any]:
        if name not in self.data or not isinstance(self.data[name], dict):
            self.data[name] = {
                "x": round(x, 1),
                "y": 160.0 if is_desk else round(y, 1),
                "scale": 1.0 if is_desk else 0.5,
                "angle": 0.0,
                "z_index": 0 if is_desk else 2,
            }
        return self.data[name]

    def move_prop(self, name: str, dx: float, dy: float, record_undo: bool = True) -> None:
        if name not in self.data or name == "_meta":
            return
        if record_undo:
            self.push_undo()
        self.data[name]["x"] = round(float(self.data[name].get("x", 0.0)) + dx, 1)
        self.data[name]["y"] = round(float(self.data[name].get("y", 0.0)) + dy, 1)

    def set_prop_pos(self, name: str, x: float, y: float, record_undo: bool = False) -> None:
        if name not in self.data or name == "_meta":
            return
        if record_undo:
            self.push_undo()
        self.data[name]["x"] = round(float(x), 1)
        self.data[name]["y"] = round(float(y), 1)

    def scale_prop(self, name: str, delta: float) -> float:
        if name not in self.data or name == "_meta":
            return 1.0
        self.push_undo()
        cur = float(self.data[name].get("scale", 1.0))
        nxt = max(0.05, round(cur + delta, 3))
        self.data[name]["scale"] = nxt
        return nxt

    def rotate_prop(self, name: str, delta_deg: float) -> float:
        if name not in self.data or name == "_meta":
            return 0.0
        self.push_undo()
        nxt = round(float(self.data[name].get("angle", 0.0)) + delta_deg, 1)
        self.data[name]["angle"] = nxt
        return nxt

    def change_z(self, name: str, delta: int) -> int:
        if name not in self.data or name == "_meta":
            return 0
        self.push_undo()
        nxt = int(self.data[name].get("z_index", 0)) + delta
        self.data[name]["z_index"] = nxt
        return nxt

    def to_dict(self) -> Dict[str, Any]:
        return deepcopy(self.data)

    def save(self, path: Optional[Path] = None) -> Path:
        target = path or self.path
        return save_json_file_atomic(target, self.data)


def refine_prop_alpha(rgba_pil, src_rgb_pil=None):
    import cv2
    import numpy as np
    from PIL import Image

    arr = np.array(rgba_pil)
    alpha = arr[:, :, 3]
    _, mask = cv2.threshold(alpha, 135, 255, cv2.THRESH_BINARY)

    if src_rgb_pil is not None:
        rgb = np.array(src_rgb_pil, dtype=np.float32)
        h, w = rgb.shape[:2]
        corners = np.vstack([
            rgb[:10, :10].reshape(-1, 3),
            rgb[:10, w - 10 :].reshape(-1, 3),
            rgb[h - 10 :, :10].reshape(-1, 3),
            rgb[h - 10 :, w - 10 :].reshape(-1, 3),
        ])
        bg_color = np.median(corners, axis=0)
        color_dist = np.linalg.norm(rgb - bg_color, axis=2)
        mask[color_dist < 38.0] = 0

    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    clean_mask = np.zeros_like(mask)
    min_area = mask.size * 0.004
    for lbl in range(1, num_labels):
        if stats[lbl, cv2.CC_STAT_AREA] >= min_area:
            clean_mask[labels == lbl] = 255

    clean_mask = cv2.GaussianBlur(clean_mask, (3, 3), 0)
    arr[:, :, 3] = clean_mask
    return Image.fromarray(arr, mode="RGBA")


def _run_gui():
    import arcade
    from PIL import Image

    try:
        from dev_tools.prop_styler import stylize_prop_with_shadow
    except ImportError:
        from prop_styler import stylize_prop_with_shadow

    class PropItem:
        def __init__(
            self,
            name: str,
            raw_rgba: Image.Image,
            cutout_png_path: Optional[Path],
            saved_cfg: dict,
            is_desk: bool = False,
            keep_bg: bool = False,
            is_fallback: bool = False,
        ):
            self.path = cutout_png_path
            self.name = name
            self.raw_rgba = raw_rgba
            self.is_fallback = is_fallback
            w, _ = self.raw_rgba.size
            default_scale = (SCREEN_WIDTH / max(1, w)) if is_desk else (0.35 if keep_bg else 0.50)

            self.cfg = {
                "x": saved_cfg.get("x", 640.0),
                "y": saved_cfg.get("y", 160.0 if is_desk else 320.0),
                "scale": saved_cfg.get("scale", round(default_scale, 3)),
                "angle": saved_cfg.get("angle", 0.0),
                "z_index": saved_cfg.get("z_index", 0 if is_desk else (1 if keep_bg else 2)),
                "style_on": saved_cfg.get("style_on", False if is_fallback else True),
                "palette": saved_cfg.get("palette", "lamp"),
                "pixel_width": saved_cfg.get("pixel_width", 440 if is_desk else 260),
                "contrast": saved_cfg.get("contrast", 1.75),
                "brightness": saved_cfg.get("brightness", 1.0),
                "colors": saved_cfg.get("colors", 6),
                "scanlines": saved_cfg.get("scanlines", True),
                "shadow_opacity": saved_cfg.get("shadow_opacity", 0.0 if is_desk else 0.75),
            }

            self.sprite = arcade.Sprite()
            self.sprite.center_x = self.cfg["x"]
            self.sprite.center_y = self.cfg["y"]
            self.sprite.angle = self.cfg["angle"]
            self.rebuild_texture()

        def rebuild_texture(self):
            styled = stylize_prop_with_shadow(self.raw_rgba, self.cfg)
            buf = io.BytesIO()
            styled.save(buf, format="PNG")
            buf.seek(0)
            self.sprite.texture = arcade.load_texture(buf)
            self.sprite.scale = self.cfg["scale"]
            self.sprite.angle = self.cfg["angle"]

    class DeskEditorView(arcade.View):
        def __init__(self):
            super().__init__()
            self.asset_root = get_project_asset_root()
            self.raw_props_dir = self.asset_root / "raw_props"
            self.cutout_dir = self.asset_root / "props_cutout"
            self.ready_props_dir = self.asset_root / "desk_ready"
            self.layout_file = self.asset_root / "desk_layout.json"

            self.raw_props_dir.mkdir(parents=True, exist_ok=True)
            self.cutout_dir.mkdir(parents=True, exist_ok=True)
            self.ready_props_dir.mkdir(parents=True, exist_ok=True)

            self.doc = DeskLayoutDocument(path=self.layout_file)
            self.rembg_session = None
            self.keys_held = set()
            self.hovered_item = None
            self.selected_item = None
            self.dragging_item = None
            self.drag_offset = (0.0, 0.0)
            self.card_open = False
            self.show_meta = False
            self.status_msg = f"Загружено из {self.layout_file}"

            self.items: List[PropItem] = []
            self.prop_sprites = arcade.SpriteList()
            self.prepare_and_load_props()

        def prepare_and_load_props(self):
            exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".avif"}
            raw_files = sorted([p for p in self.raw_props_dir.glob("*") if p.is_file() and p.suffix.lower() in exts])

            # Берём только те ключи, которые реально записаны в desk_layout.json
            allowed_names = set(self.doc.prop_names())
            loaded_names = set()
            item_idx = 0

            for raw_p in raw_files:
                if raw_p.stem not in allowed_names:
                    continue

                stem_low = raw_p.stem.lower()
                is_desk = "desk" in stem_low
                is_map = "map" in stem_low
                keep_bg = is_desk or is_map

                cutout_png = self.cutout_dir / f"{raw_p.stem}.png"
                if not cutout_png.exists():
                    if keep_bg:
                        Image.open(raw_p).convert("RGBA").save(cutout_png, format="PNG")
                    else:
                        from rembg import new_session, remove

                        if self.rembg_session is None:
                            self.rembg_session = new_session("u2net")
                        src_rgb = Image.open(raw_p).convert("RGB")
                        cut_rgba = remove(src_rgb, session=self.rembg_session)
                        clean_rgba = refine_prop_alpha(cut_rgba, src_rgb)
                        clean_rgba.save(cutout_png, format="PNG")

                raw_rgba = Image.open(cutout_png).convert("RGBA")
                start_x = SCREEN_WIDTH // 2 if is_desk else 260 + (item_idx % 5) * 190
                start_y = 160 if is_desk else 320 + (item_idx // 5) * 110
                if not is_desk:
                    item_idx += 1

                cfg = self.doc.ensure_prop(raw_p.stem, start_x, start_y, is_desk=is_desk)
                self.items.append(
                    PropItem(raw_p.stem, raw_rgba, cutout_png, cfg, is_desk=is_desk, keep_bg=keep_bg)
                )
                loaded_names.add(raw_p.stem)

            # Подгружаем готовые PNG из desk_ready (или путь из поля "file" в JSON) для остальных ключей
            for prop_name in self.doc.prop_names():
                if prop_name in loaded_names:
                    continue
                cfg = self.doc.data[prop_name]
                rel_file = cfg.get("file")
                ready_p = (self.asset_root / rel_file) if rel_file else (self.ready_props_dir / f"{prop_name}.png")
                is_desk = "desk" in prop_name.lower()
                is_map = "map" in prop_name.lower()
                if ready_p.exists():
                    raw_rgba = Image.open(ready_p).convert("RGBA")
                    is_fb = False
                else:
                    raw_rgba = make_fallback_desk_bg() if is_desk else make_fallback_prop(prop_name)
                    is_fb = True
                if raw_rgba is not None:
                    self.items.append(
                        PropItem(
                            prop_name,
                            raw_rgba,
                            ready_p if ready_p.exists() else None,
                            cfg,
                            is_desk=is_desk,
                            keep_bg=(is_desk or is_map),
                            is_fallback=is_fb,
                        )
                    )

            self.sync_sprite_order()

        def sync_sprite_order(self):
            self.items.sort(key=lambda it: it.cfg["z_index"])
            self.prop_sprites = arcade.SpriteList()
            for it in self.items:
                it.cfg["x"] = round(it.sprite.center_x, 1)
                it.cfg["y"] = round(it.sprite.center_y, 1)
                it.cfg["scale"] = round(it.sprite.scale_x, 3)
                it.cfg["angle"] = round(it.sprite.angle, 1)
                self.doc.data[it.name] = dict(it.cfg)
                self.prop_sprites.append(it.sprite)

        def get_item_at(self, x, y):
            for it in reversed(self.items):
                if it.sprite.collides_with_point((x, y)):
                    return it
            return None

        def change_scale(self, it, delta):
            if it is None:
                return
            new_sc = max(0.05, round(it.cfg["scale"] + delta, 3))
            it.cfg["scale"] = new_sc
            it.sprite.scale = new_sc
            self.doc.data[it.name]["scale"] = new_sc

        def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
            target = self.hovered_item or self.selected_item
            if target:
                self.change_scale(target, 0.03 * scroll_y)

        def on_mouse_motion(self, x, y, dx, dy):
            self.hovered_item = self.get_item_at(x, y)
            if self.dragging_item is not None:
                ox, oy = self.drag_offset
                self.dragging_item.sprite.center_x = x + ox
                self.dragging_item.sprite.center_y = y + oy

        def on_mouse_press(self, x, y, button, modifiers):
            if self.card_open and self.selected_item and x > SCREEN_WIDTH - 340 and 240 <= y <= 655:
                self.handle_card_click(x, y)
                return

            hit = self.get_item_at(x, y)
            if hit is None:
                self.selected_item = None
                self.card_open = False
                return

            self.selected_item = hit
            if button == arcade.MOUSE_BUTTON_RIGHT:
                self.card_open = not self.card_open
            elif button == arcade.MOUSE_BUTTON_LEFT:
                self.doc.push_undo()
                self.dragging_item = hit
                self.drag_offset = (hit.sprite.center_x - x, hit.sprite.center_y - y)

        def on_mouse_release(self, x, y, button, modifiers):
            if self.dragging_item is not None:
                self.dragging_item.cfg["x"] = round(self.dragging_item.sprite.center_x, 1)
                self.dragging_item.cfg["y"] = round(self.dragging_item.sprite.center_y, 1)
                self.doc.set_prop_pos(
                    self.dragging_item.name,
                    self.dragging_item.cfg["x"],
                    self.dragging_item.cfg["y"],
                    record_undo=False,
                )
                self.dragging_item = None

        def handle_card_click(self, x, y):
            if x >= SCREEN_WIDTH - 48 and y >= 615:
                self.card_open = False
                return

            it = self.selected_item
            cfg = it.cfg
            if 560 <= y <= 592:
                orig_candidates = list(self.raw_props_dir.glob(f"{it.name}.*"))
                if orig_candidates and it.path:
                    from rembg import new_session, remove

                    if self.rembg_session is None:
                        self.rembg_session = new_session("u2net")
                    src = Image.open(next(iter(orig_candidates))).convert("RGB")
                    it.raw_rgba = refine_prop_alpha(remove(src, session=self.rembg_session), src)
                    it.raw_rgba.save(it.path, format="PNG")
                    it.rebuild_texture()
            elif 515 <= y <= 547:
                cfg["style_on"] = not cfg["style_on"]
                it.rebuild_texture()
            elif 470 <= y <= 502:
                order = ["lamp", "dark_wood", "noir", "sepia"]
                cur = cfg.get("palette", "lamp")
                cfg["palette"] = order[(order.index(cur) + 1) % len(order)] if cur in order else "lamp"
                it.rebuild_texture()
            elif 425 <= y <= 457:
                cfg["scanlines"] = not cfg["scanlines"]
                it.rebuild_texture()
            elif 380 <= y <= 412:
                sh_steps = (0.0, 0.45, 0.75, 1.0)
                cur = min(sh_steps, key=lambda v: abs(v - cfg["shadow_opacity"]))
                cfg["shadow_opacity"] = sh_steps[(sh_steps.index(cur) + 1) % len(sh_steps)]
                it.rebuild_texture()
            elif 335 <= y <= 367:
                px_steps = (180, 260, 360, 480)
                cur = min(px_steps, key=lambda v: abs(v - cfg["pixel_width"]))
                cfg["pixel_width"] = px_steps[(px_steps.index(cur) + 1) % len(px_steps)]
                it.rebuild_texture()
            elif 290 <= y <= 322:
                if x < SCREEN_WIDTH - 175:
                    self.change_scale(it, -0.05)
                else:
                    self.change_scale(it, 0.05)

        def on_key_press(self, key, modifiers):
            self.keys_held.add(key)
            target = self.selected_item or self.hovered_item
            step = 15 if (modifiers & arcade.key.MOD_SHIFT) else 3
            if key == arcade.key.ESCAPE:
                self.card_open = False
                self.selected_item = None
            elif key == arcade.key.I:
                if self.selected_item:
                    self.card_open = not self.card_open
            elif key == arcade.key.M:
                self.show_meta = not self.show_meta
            elif key == arcade.key.S:
                self.save_layout()
            elif key == arcade.key.Z and self.doc.undo():
                for it in self.items:
                    if it.name in self.doc.data:
                        it.cfg.update(self.doc.data[it.name])
                        it.sprite.center_x = it.cfg["x"]
                        it.sprite.center_y = it.cfg["y"]
                        it.sprite.scale = it.cfg["scale"]
                        it.sprite.angle = it.cfg["angle"]
                self.sync_sprite_order()
                self.status_msg = "Отмена (Undo)"
            elif target:
                if key == arcade.key.LEFT:
                    target.sprite.center_x -= step
                    self.sync_sprite_order()
                elif key == arcade.key.RIGHT:
                    target.sprite.center_x += step
                    self.sync_sprite_order()
                elif key in (arcade.key.EQUAL, arcade.key.NUM_ADD, arcade.key.UP):
                    self.change_scale(target, 0.04)
                elif key in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT, arcade.key.DOWN):
                    self.change_scale(target, -0.04)
                elif key == arcade.key.Q:
                    target.cfg["angle"] += 5
                    target.sprite.angle = target.cfg["angle"]
                elif key == arcade.key.E:
                    target.cfg["angle"] -= 5
                    target.sprite.angle = target.cfg["angle"]
                elif key == arcade.key.PAGEUP:
                    target.cfg["z_index"] += 1
                    self.sync_sprite_order()
                elif key == arcade.key.PAGEDOWN:
                    target.cfg["z_index"] -= 1
                    self.sync_sprite_order()

        def on_key_release(self, key, modifiers):
            self.keys_held.discard(key)

        def save_layout(self):
            self.sync_sprite_order()
            for it in self.items:
                if not it.is_fallback:
                    png_out = self.ready_props_dir / f"{it.name}.png"
                    styled = stylize_prop_with_shadow(it.raw_rgba, it.cfg)
                    styled.save(png_out, format="PNG")
                item_record = dict(it.cfg)
                if not it.is_fallback:
                    item_record["file"] = f"desk_ready/{it.name}.png"
                self.doc.data[it.name] = item_record
            saved_path = self.doc.save()
            self.status_msg = f"Сохранено в {saved_path.name} (_meta сохранено)"
            print(f"💾 Готово! Раскладка стола и настройки сохранены в {saved_path}")

        def on_draw(self):
            self.clear()
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (55, 58, 62))
            self.prop_sprites.draw()

            if self.show_meta:
                meta = self.doc.meta
                dz = meta.get("drawer_handle_zone", [1150, 1300, 220, 440])
                bs = meta.get("bullet_safe_bounds", [26, 1140, 72, 570])
                arcade.draw_lrbt_rectangle_outline(bs[0], bs[1], bs[2], bs[3], (110, 200, 255, 160), 2)
                arcade.draw_lrbt_rectangle_outline(dz[0], min(SCREEN_WIDTH, dz[1]), dz[2], dz[3], (255, 190, 90, 200), 2)

            if self.hovered_item:
                sp = self.hovered_item.sprite
                arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (255, 220, 100, 180), 2)
            if self.selected_item:
                sp = self.selected_item.sprite
                arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (0, 255, 170), 2)

            if self.card_open and self.selected_item:
                it = self.selected_item
                cfg = it.cfg
                panel_x = SCREEN_WIDTH - 330
                arcade.draw_lrbt_rectangle_filled(panel_x, SCREEN_WIDTH - 10, 240, 650, (20, 20, 24, 235))
                arcade.draw_lrbt_rectangle_outline(panel_x, SCREEN_WIDTH - 10, 240, 650, (0, 255, 170), 2)
                arcade.draw_text(f"ОБЪЕКТ: {it.name}", panel_x + 15, 622, (0, 255, 170), 13, bold=True)

                arcade.draw_lrbt_rectangle_filled(SCREEN_WIDTH - 48, SCREEN_WIDTH - 16, 616, 644, (140, 45, 45))
                arcade.draw_text("X", SCREEN_WIDTH - 37, 623, (255, 255, 255), 12, bold=True)

                btns = [
                    (560, "✂ Перевырезать фон (AI)", (45, 75, 110)),
                    (515, f"Стиль: {'ВКЛ' if cfg['style_on'] else 'ВЫКЛ'}", (55, 55, 65)),
                    (470, f"Палитра: {cfg['palette']}", (55, 55, 65)),
                    (425, f"Полосы: {'ВКЛ' if cfg['scanlines'] else 'ВЫКЛ'}", (55, 55, 65)),
                    (380, f"Тень на столе: {int(cfg['shadow_opacity']*100)}%", (55, 55, 65)),
                    (335, f"Чёткость пикселей: {cfg['pixel_width']}", (55, 55, 65)),
                    (290, f"Масштаб: {cfg['scale']:.2f}  [- / +]", (55, 75, 65)),
                ]
                for by, label, col in btns:
                    arcade.draw_lrbt_rectangle_filled(panel_x + 15, SCREEN_WIDTH - 25, by, by + 32, col)
                    arcade.draw_text(label, panel_x + 25, by + 9, (255, 255, 255), 11)

                arcade.draw_text("Колёсико: размер | Q/E: поворот | PgUp/PgDn: слой", panel_x + 15, 258, (190, 190, 190), 9)

            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 34, SCREEN_HEIGHT, (0, 0, 0, 200))
            arcade.draw_text(
                f"ЛКМ: двигать | ПКМ/I: карточка | Колёсико: размер | Q/E: поворот | M: границы _meta | Z: undo | S: сохранить | {self.status_msg}",
                12,
                SCREEN_HEIGHT - 23,
                (0, 255, 170),
                10,
            )

    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(DeskEditorView())
    arcade.run()


def main():
    _run_gui()


if __name__ == "__main__":
    main()
