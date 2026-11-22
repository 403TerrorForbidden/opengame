import io
import json
import arcade
from pathlib import Path
from PIL import Image, ImageEnhance
try:
    import pillow_avif
except ImportError:
    pass
from prop_styler import stylize_prop_with_shadow

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Редактор зала суда — Обрезка туловища, тень и расстановка"

BASE_DIR = Path(__file__).resolve().parent

def find_asset_root():
    for name in ["asset", "assets"]:
        p = BASE_DIR / name
        if p.exists():
            return p
    return BASE_DIR / "assets"

class PlacedResident:
    def __init__(self, char_id: str, name: str, emotions_paths: dict, cfg: dict = None):
        self.char_id = char_id
        self.name = name
        self.emo_names = list(emotions_paths.keys())

        default_emo = "neutral" if "neutral" in self.emo_names else next(iter(self.emo_names))
        self.cfg = cfg or {
            "name": name,
            "x": SCREEN_WIDTH // 2,
            "y": SCREEN_HEIGHT // 2,
            "scale": 0.42,
            "flip_x": False,
            "emotion": default_emo,
            "z_index": 2,
            "crop_bottom": 0.0,  # Доля обрезки туловища снизу (от 0.0 до 0.75)
            "brightness": 1.0    # Затемнение (от 0.25 до 1.2)
        }
        self.cfg.setdefault("crop_bottom", 0.0)
        self.cfg.setdefault("brightness", 1.0)

        # Храним исходные PIL-картинки всех эмоций, чтобы на лету обрезать и затемнять
        self.raw_pil = {}
        for emo, p in emotions_paths.items():
            self.raw_pil[emo] = Image.open(p).convert("RGBA")

        self.sprite = arcade.Sprite()
        self.rebuild_texture()

    def rebuild_texture(self):
        emo = self.cfg["emotion"]
        if emo not in self.raw_pil:
            emo = next(iter(self.emo_names))
            self.cfg["emotion"] = emo

        pil_img = self.raw_pil[emo].copy()
        w, h = pil_img.size

        # 1. Обрезка туловища снизу (чтобы посадить за стойку/трибуну)
        crop_b = float(self.cfg["crop_bottom"])
        if crop_b > 0.01:
            new_h = max(20, int(h * (1.0 - crop_b)))
            pil_img = pil_img.crop((0, 0, w, new_h))

        # 2. Зеркальный поворот
        if self.cfg["flip_x"]:
            pil_img = pil_img.transpose(Image.Transpose.FLIP_LEFT_RIGHT)

        # 3. Затемнение персонажа (под свет и глубину ряда)
        bright = float(self.cfg["brightness"])
        if abs(bright - 1.0) > 0.02:
            r, g, b, a = pil_img.split()
            rgb = Image.merge("RGB", (r, g, b))
            rgb = ImageEnhance.Brightness(rgb).enhance(bright)
            rr, gg, bb = rgb.split()
            pil_img = Image.merge("RGBA", (rr, gg, bb, a))

        buf = io.BytesIO()
        pil_img.save(buf, format="PNG")
        buf.seek(0)
        self.sprite.texture = arcade.load_texture(buf)
        self.sprite.center_x = self.cfg["x"]
        self.sprite.center_y = self.cfg["y"]
        self.sprite.scale = self.cfg["scale"]

class CourtroomEditorView(arcade.View):
    def __init__(self):
        super().__init__()
        self.asset_root = find_asset_root()
        self.layout_file = self.asset_root / "court_layout.json"

        self.bg_list = arcade.SpriteList()
        self.load_court_background()

        self.roster = self.scan_roster()
        self.roster_idx = 0

        self.placed = []
        self.char_sprites = arcade.SpriteList()

        self.hovered = None
        self.selected = None
        self.dragging = None
        self.drag_offset = (0.0, 0.0)

        self.load_saved_scene()

    def load_court_background(self):
        raw_dir = self.asset_root / "raw_props"
        ready_dir = self.asset_root / "desk_ready"
        ready_dir.mkdir(parents=True, exist_ok=True)

        court_ready = ready_dir / "court_bg.png"
        if not court_ready.exists() and raw_dir.exists():
            for p in sorted(raw_dir.glob("*")):
                if p.is_file() and "court" in p.stem.lower():
                    pil_bg = Image.open(p).convert("RGBA")
                    cfg = {
                        "style_on": True, "palette": "lamp", "pixel_width": 460,
                        "contrast": 1.75, "brightness": 0.95, "colors": 6,
                        "scanlines": True, "shadow_opacity": 0.0
                    }
                    styled = stylize_prop_with_shadow(pil_bg, cfg)
                    styled.save(court_ready, format="PNG")
                    break

        if court_ready.exists():
            bg_sp = arcade.Sprite(str(court_ready))
            bg_sp.scale_x = SCREEN_WIDTH / bg_sp.width
            bg_sp.scale_y = SCREEN_HEIGHT / bg_sp.height
            bg_sp.center_x = SCREEN_WIDTH // 2
            bg_sp.center_y = SCREEN_HEIGHT // 2
            self.bg_list.append(bg_sp)

    def scan_roster(self):
        chars_root = self.asset_root / "game_ready"
        if not chars_root.exists() or not any(chars_root.iterdir()):
            chars_root = self.asset_root / "game_ready_recolored"
        if not chars_root.exists():
            return []

        result = []
        for folder in sorted([d for d in chars_root.iterdir() if d.is_dir()]):
            emos = {png.stem: png for png in sorted(folder.glob("*.png"))}
            if emos:
                result.append({"name": folder.name, "emotions": emos})
        return result
    def get_roster_item(self, idx):
        for i, item in enumerate(self.roster):
            if i == idx:
                return item
        return next(iter(self.roster)) if self.roster else None

    def load_saved_scene(self):
        if not self.layout_file.exists() or not self.roster:
            return
        with open(self.layout_file, "r", encoding="utf-8") as f:
            saved = json.load(f)

        roster_map = {r["name"]: r["emotions"] for r in self.roster}
        for cid, cfg in saved.items():
            cname = cfg.get("name", cid)
            if cname in roster_map:
                res = PlacedResident(cid, cname, roster_map[cname], cfg)
                self.placed.append(res)
        self.sync_order()

    def spawn_current_from_roster(self):
        if not self.roster:
            return
        item = self.get_roster_item(self.roster_idx)
        cid = f"{item['name']}_{len(self.placed) + 1}"
        res = PlacedResident(cid, item["name"], item["emotions"])
        res.cfg["z_index"] = len(self.placed) + 1
        self.placed.append(res)
        self.selected = res
        self.sync_order()

    def remove_selected(self):
        if self.selected and self.selected in self.placed:
            self.placed.remove(self.selected)
            self.selected = None
            self.sync_order()

    def sync_order(self):
        self.placed.sort(key=lambda r: r.cfg["z_index"])
        self.char_sprites = arcade.SpriteList()
        for r in self.placed:
            r.cfg["x"] = r.sprite.center_x
            r.cfg["y"] = r.sprite.center_y
            r.cfg["scale"] = r.sprite.scale_x
            self.char_sprites.append(r.sprite)

    def get_resident_at(self, x, y):
        for r in reversed(self.placed):
            if r.sprite.collides_with_point((x, y)):
                return r
        return None

    def change_scale(self, r, delta):
        if r is None:
            return
        new_sc = max(0.08, round(r.cfg["scale"] + delta, 3))
        r.cfg["scale"] = new_sc
        r.sprite.scale = new_sc

    def cycle_emotion(self, r, step=1):
        if r is None:
            return
        idx = r.emo_names.index(r.cfg["emotion"])
        r.cfg["emotion"] = r.emo_names[(idx + step) % len(r.emo_names)]
        r.rebuild_texture()

    def on_mouse_scroll(self, x, y, scroll_x, scroll_y):
        target = self.hovered or self.selected
        if target:
            self.change_scale(target, 0.025 * scroll_y)

    def on_mouse_motion(self, x, y, dx, dy):
        self.hovered = self.get_resident_at(x, y)
        if self.dragging is not None:
            ox, oy = self.drag_offset
            self.dragging.sprite.center_x = x + ox
            self.dragging.sprite.center_y = y + oy

    def on_mouse_press(self, x, y, button, modifiers):
        if y >= SCREEN_HEIGHT - 44:
            if 15 <= x <= 55:
                self.roster_idx = (self.roster_idx - 1) % max(1, len(self.roster))
            elif 330 <= x <= 370:
                self.roster_idx = (self.roster_idx + 1) % max(1, len(self.roster))
            elif 385 <= x <= 565:
                self.spawn_current_from_roster()
            return

        hit = self.get_resident_at(x, y)
        if hit is None:
            self.selected = None
            return

        self.selected = hit
        if button in (arcade.MOUSE_BUTTON_LEFT, arcade.MOUSE_BUTTON_RIGHT):
            self.dragging = hit
            self.drag_offset = (hit.sprite.center_x - x, hit.sprite.center_y - y)

    def on_mouse_release(self, x, y, button, modifiers):
        if self.dragging is not None:
            self.dragging.cfg["x"] = self.dragging.sprite.center_x
            self.dragging.cfg["y"] = self.dragging.sprite.center_y
            self.dragging = None

    def on_key_press(self, key, modifiers):
        target = self.selected or self.hovered
        if key == arcade.key.N or key == arcade.key.ENTER:
            self.spawn_current_from_roster()
        elif key == arcade.key.TAB:
            self.roster_idx = (self.roster_idx + 1) % max(1, len(self.roster))
        elif key == arcade.key.S:
            self.save_layout()
        elif key in (arcade.key.DELETE, arcade.key.BACKSPACE):
            self.remove_selected()
        elif target:
            if key == arcade.key.E:
                self.cycle_emotion(target, 1)
            elif key == arcade.key.Q:
                self.cycle_emotion(target, -1)
            elif key == arcade.key.F:
                target.cfg["flip_x"] = not target.cfg["flip_x"]
                target.rebuild_texture()
            elif key == arcade.key.W:
                # Обрезать туловище снизу (больше)
                target.cfg["crop_bottom"] = min(0.75, round(target.cfg["crop_bottom"] + 0.04, 2))
                target.rebuild_texture()
            elif key == arcade.key.X:
                # Вернуть туловище снизу (меньше обрезки)
                target.cfg["crop_bottom"] = max(0.0, round(target.cfg["crop_bottom"] - 0.04, 2))
                target.rebuild_texture()
            elif key == arcade.key.KEY_1:
                # Затемнить персонажа
                target.cfg["brightness"] = max(0.25, round(target.cfg["brightness"] - 0.08, 2))
                target.rebuild_texture()
            elif key == arcade.key.KEY_2:
                # Осветлить персонажа
                target.cfg["brightness"] = min(1.25, round(target.cfg["brightness"] + 0.08, 2))
                target.rebuild_texture()
            elif key in (arcade.key.EQUAL, arcade.key.NUM_ADD, arcade.key.UP):
                self.change_scale(target, 0.03)
            elif key in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT, arcade.key.DOWN):
                self.change_scale(target, -0.03)
            elif key == arcade.key.PAGEUP:
                target.cfg["z_index"] += 1
                self.sync_order()
            elif key == arcade.key.PAGEDOWN:
                target.cfg["z_index"] -= 1
                self.sync_order()

    def save_layout(self):
        self.sync_order()
        out_data = {}
        for r in self.placed:
            out_data[r.char_id] = {
                "name": r.name,
                "x": round(r.sprite.center_x, 1),
                "y": round(r.sprite.center_y, 1),
                "scale": round(r.sprite.scale_x, 3),
                "flip_x": r.cfg["flip_x"],
                "emotion": r.cfg["emotion"],
                "z_index": r.cfg["z_index"],
                "crop_bottom": r.cfg["crop_bottom"],
                "brightness": r.cfg["brightness"],
            }
        with open(self.layout_file, "w", encoding="utf-8") as f:
            json.dump(out_data, f, ensure_ascii=False, indent=2)
        print(f"💾 Сохранено {len(self.placed)} персонажей в {self.layout_file}")

    def on_draw(self):
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (38, 32, 26))
        self.bg_list.draw()
        self.char_sprites.draw()

        if self.hovered:
            sp = self.hovered.sprite
            arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (255, 220, 100, 180), 2)
        if self.selected:
            sp = self.selected.sprite
            arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (0, 255, 170), 2)

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 44, SCREEN_HEIGHT, (18, 18, 22, 230))
        cur_item = self.get_roster_item(self.roster_idx)
        cur_name = cur_item["name"] if cur_item else "Нет папок"

        arcade.draw_lrbt_rectangle_filled(15, 55, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (55, 55, 65))
        arcade.draw_text("<", 30, SCREEN_HEIGHT - 29, (255, 255, 255), 13, bold=True)

        arcade.draw_text(f"[{self.roster_idx + 1}/{len(self.roster)}] {cur_name}", 68, SCREEN_HEIGHT - 28, (255, 255, 255), 12)

        arcade.draw_lrbt_rectangle_filled(330, 370, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (55, 55, 65))
        arcade.draw_text(">", 345, SCREEN_HEIGHT - 29, (255, 255, 255), 13, bold=True)

        arcade.draw_lrbt_rectangle_filled(385, 565, SCREEN_HEIGHT - 38, SCREEN_HEIGHT - 6, (35, 115, 75))
        arcade.draw_text("+ Добавить (N / Enter)", 398, SCREEN_HEIGHT - 28, (255, 255, 255), 11, bold=True)

        if self.selected:
            c = self.selected.cfg
            info = (
                f"{self.selected.name} | Эмоция: {c['emotion']} (Q/E) | "
                f"Обрезка: {int(c['crop_bottom']*100)}% (W/X) | Свет: {int(c['brightness']*100)}% (1/2) | Scale: {c['scale']:.2f}"
            )
            arcade.draw_text(info, 580, SCREEN_HEIGHT - 28, (0, 255, 170), 10)

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 28, (0, 0, 0, 210))
        arcade.draw_text(
            "TAB: выбор | N: добавить | ЛКМ: двигать | Колёсико: размер | W/X: обрезать низ | 1/2: затемнить | Q/E: эмоция | F: зеркало | S: сохранить",
            12, 8, (215, 215, 215), 10
        )

def main():
    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(CourtroomEditorView())
    arcade.run()

if __name__ == "__main__":
    main()
