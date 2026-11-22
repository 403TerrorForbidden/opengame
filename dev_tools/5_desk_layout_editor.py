import io
import json
import arcade
import cv2
import numpy as np
from pathlib import Path
from PIL import Image
try:
    import pillow_avif
except ImportError:
    pass
from rembg import remove, new_session
from prop_styler import stylize_prop_with_shadow

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Редактор стола и предметов — Arcade"

BASE_DIR = Path(__file__).resolve().parent

# Разрешённые ключевые слова для предметов на столе (остальное игнорируется)
ALLOWED_DESK_KEYWORDS = ("desk", "revolver", "pistol", "gun", "book", "notebook", "map", "phone")

def find_asset_root():
    for name in ["asset", "assets"]:
        p = BASE_DIR / name
        if p.exists():
            return p
    return BASE_DIR / "assets"

def refine_prop_alpha(rgba_pil: Image.Image, src_rgb_pil: Image.Image = None) -> Image.Image:
    arr = np.array(rgba_pil)
    alpha = arr[:, :, 3]
    _, mask = cv2.threshold(alpha, 135, 255, cv2.THRESH_BINARY)

    if src_rgb_pil is not None:
        rgb = np.array(src_rgb_pil, dtype=np.float32)
        h, w = rgb.shape[:2]
        corners = np.vstack([
            rgb[:10, :10].reshape(-1, 3),
            rgb[:10, w-10:].reshape(-1, 3),
            rgb[h-10:, :10].reshape(-1, 3),
            rgb[h-10:, w-10:].reshape(-1, 3),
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

class PropItem:
    def __init__(self, cutout_png_path: Path, x: float, y: float, saved_cfg: dict = None, is_desk: bool = False, keep_bg: bool = False):
        self.path = cutout_png_path
        self.name = cutout_png_path.stem
        self.raw_rgba = Image.open(cutout_png_path).convert("RGBA")
        w, _ = self.raw_rgba.size
        default_scale = (SCREEN_WIDTH / max(1, w)) if is_desk else (0.35 if keep_bg else 0.50)

        # Полный словарь настроек по умолчанию + поверх накатываем сохранённые из desk_layout.json
        self.cfg = {
            "x": x,
            "y": 160.0 if is_desk else y,
            "scale": round(default_scale, 3),
            "angle": 0.0,
            "z_index": 0 if is_desk else (1 if keep_bg else 2),
            "style_on": True,
            "palette": "lamp",
            "pixel_width": 440 if is_desk else 260,
            "contrast": 1.75,
            "brightness": 1.0,
            "colors": 6,
            "scanlines": True,
            "shadow_opacity": 0.0 if is_desk else 0.75
        }
        if saved_cfg:
            self.cfg.update(saved_cfg)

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
        tex = arcade.load_texture(buf)
        self.sprite.texture = tex
        self.sprite.scale = self.cfg["scale"]
        self.sprite.angle = self.cfg["angle"]

class DeskEditorView(arcade.View):
    def __init__(self):
        super().__init__()
        self.asset_root = find_asset_root()
        self.raw_props_dir = self.asset_root / "raw_props"
        self.cutout_dir = self.asset_root / "props_cutout"
        self.ready_props_dir = self.asset_root / "desk_ready"
        self.layout_file = self.asset_root / "desk_layout.json"

        self.raw_props_dir.mkdir(parents=True, exist_ok=True)
        self.cutout_dir.mkdir(parents=True, exist_ok=True)
        self.ready_props_dir.mkdir(parents=True, exist_ok=True)

        self.rembg_session = None
        self.keys_held = set()
        self.hovered_item = None
        self.selected_item = None
        self.dragging_item = None
        self.drag_offset = (0.0, 0.0)
        self.card_open = False

        self.items = []
        self.prop_sprites = arcade.SpriteList()
        self.prepare_and_load_props()

    def prepare_and_load_props(self):
        saved_cfg = {}
        if self.layout_file.exists():
            with open(self.layout_file, "r", encoding="utf-8") as f:
                saved_cfg = json.load(f)

        exts = {".png", ".jpg", ".jpeg", ".webp", ".bmp", ".avif"}
        raw_files = sorted([p for p in self.raw_props_dir.glob("*") if p.is_file() and p.suffix.lower() in exts])

        item_idx = 0
        for raw_p in raw_files:
            stem_low = raw_p.stem.lower()
            # Берём ТОЛЬКО стол, револьвер, книгу, карту и телефон
            if not any(kw in stem_low for kw in ALLOWED_DESK_KEYWORDS):
                continue

            is_desk = "desk" in stem_low
            is_map = "map" in stem_low
            keep_bg = is_desk or is_map

            cutout_png = self.cutout_dir / f"{raw_p.stem}.png"

            if not cutout_png.exists():
                if keep_bg:
                    Image.open(raw_p).convert("RGBA").save(cutout_png, format="PNG")
                else:
                    if self.rembg_session is None:
                        self.rembg_session = new_session("u2net")
                    src_rgb = Image.open(raw_p).convert("RGB")
                    cut_rgba = remove(src_rgb, session=self.rembg_session)
                    clean_rgba = refine_prop_alpha(cut_rgba, src_rgb)
                    clean_rgba.save(cutout_png, format="PNG")

            cfg = saved_cfg.get(raw_p.stem)
            start_x = SCREEN_WIDTH // 2 if is_desk else 260 + (item_idx % 5) * 190
            start_y = 160 if is_desk else 320 + (item_idx // 5) * 110
            if not is_desk:
                item_idx += 1

            item = PropItem(cutout_png, start_x, start_y, cfg, is_desk=is_desk, keep_bg=keep_bg)
            self.items.append(item)

        self.sync_sprite_order()

    def sync_sprite_order(self):
        self.items.sort(key=lambda it: it.cfg["z_index"])
        self.prop_sprites = arcade.SpriteList()
        for it in self.items:
            it.cfg["x"] = it.sprite.center_x
            it.cfg["y"] = it.sprite.center_y
            it.cfg["scale"] = it.sprite.scale_x
            it.cfg["angle"] = it.sprite.angle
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
        if button == arcade.MOUSE_BUTTON_RIGHT or arcade.key.M in self.keys_held or arcade.key.SPACE in self.keys_held:
            self.dragging_item = hit
            self.drag_offset = (hit.sprite.center_x - x, hit.sprite.center_y - y)
        elif button == arcade.MOUSE_BUTTON_LEFT:
            self.card_open = True

    def on_mouse_release(self, x, y, button, modifiers):
        if self.dragging_item is not None:
            self.dragging_item.cfg["x"] = self.dragging_item.sprite.center_x
            self.dragging_item.cfg["y"] = self.dragging_item.sprite.center_y
            self.dragging_item = None

    def handle_card_click(self, x, y):
        if x >= SCREEN_WIDTH - 48 and y >= 615:
            self.card_open = False
            return

        it = self.selected_item
        cfg = it.cfg
        if 560 <= y <= 592:
            if self.rembg_session is None:
                self.rembg_session = new_session("u2net")
            orig_candidates = list(self.raw_props_dir.glob(f"{it.name}.*"))
            if orig_candidates:
                src = Image.open(next(iter(orig_candidates))).convert("RGB")
                it.raw_rgba = refine_prop_alpha(remove(src, session=self.rembg_session), src)
                it.raw_rgba.save(it.path, format="PNG")
                it.rebuild_texture()
        elif 515 <= y <= 547:
            cfg["style_on"] = not cfg["style_on"]
            it.rebuild_texture()
        elif 470 <= y <= 502:
            order = ["lamp", "dark_wood", "noir", "sepia"]
            cfg["palette"] = order[(order.index(cfg["palette"]) + 1) % len(order)]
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
        if key == arcade.key.ESCAPE:
            self.card_open = False
            self.selected_item = None
        elif key == arcade.key.S:
            self.save_layout()
        elif target:
            if key in (arcade.key.EQUAL, arcade.key.NUM_ADD, arcade.key.UP):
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
        out_json = {}
        for it in self.items:
            png_out = self.ready_props_dir / f"{it.name}.png"
            styled = stylize_prop_with_shadow(it.raw_rgba, it.cfg)
            styled.save(png_out, format="PNG")
            # Сохраняем и координаты, и все настройки стиля
            item_record = dict(it.cfg)
            item_record["file"] = f"desk_ready/{it.name}.png"
            out_json[it.name] = item_record
        with open(self.layout_file, "w", encoding="utf-8") as f:
            json.dump(out_json, f, ensure_ascii=False, indent=2)
        print(f"💾 Готово! Раскладка стола и настройки сохранены в {self.layout_file}")

    def on_draw(self):
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (55, 58, 62))
        self.prop_sprites.draw()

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
            "ЛКМ: карточка | ПКМ или M+ЛКМ: двигать | Колёсико: размер | ESC: закрыть меню | S: сохранить",
            15, SCREEN_HEIGHT - 23, (0, 255, 170), 11
        )

def main():
    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(DeskEditorView())
    arcade.run()

if __name__ == "__main__":
    main()
