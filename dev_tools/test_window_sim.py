"""Симуляция окошка дежурного: предпросмотр и быстрая проверка параметров из assets/window_layout.json."""

from __future__ import annotations

import io
from pathlib import Path
import arcade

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
SCREEN_TITLE = "Симуляция окошка дежурного — Настройка ширины и персонажей"


def _pil_to_texture(pil_img):
    buf = io.BytesIO()
    pil_img.save(buf, format="PNG")
    buf.seek(0)
    return arcade.load_texture(buf)


class WindowSimView(arcade.View):
    def __init__(self):
        super().__init__()
        self.asset_root = find_asset_root()
        self.layout_file = self.asset_root / "window_layout.json"
        self.layout = load_json_file(self.layout_file, DEFAULT_WINDOW_LAYOUT)

        # 1. Загружаем окошко из props_ready (или процедурную раму)
        self.window_list = arcade.SpriteList()
        props_dir = self.asset_root / "props_ready"
        win_files = sorted(props_dir.glob("*.png")) if props_dir.exists() else []
        self.window_sprite = None

        win_cfg = self.layout["window"]
        self.win_zoom = float(win_cfg.get("zoom", 1.12))
        self.win_stretch_x = float(win_cfg.get("stretch_x", 1.0))
        self.win_x = float(win_cfg.get("x", SCREEN_WIDTH // 2))
        self.win_y = float(win_cfg.get("y", 410.0))

        if win_files:
            first_win = next(iter(win_files))
            self.window_sprite = arcade.Sprite(str(first_win))
        else:
            fallback_win = make_fallback_window_cutout(SCREEN_WIDTH, SCREEN_HEIGHT)
            if fallback_win is not None:
                self.window_sprite = arcade.Sprite()
                self.window_sprite.texture = _pil_to_texture(fallback_win)

        if self.window_sprite is not None:
            self.base_win_scale = SCREEN_WIDTH / max(1, self.window_sprite.width)
            self.window_sprite.center_x = self.win_x
            self.window_sprite.center_y = self.win_y
            self.window_list.append(self.window_sprite)
        else:
            self.base_win_scale = 1.0

        # 2. Загружаем ВСЕ папки персонажей (или процедурные портреты)
        chars_root = self.asset_root / "game_ready"
        if not chars_root.exists() or not any(chars_root.iterdir()):
            chars_root = self.asset_root / "game_ready_recolored"

        folders = sorted([d for d in chars_root.iterdir() if d.is_dir()]) if chars_root.exists() else []
        self.characters = []
        for folder in folders:
            emos = {}
            for png in sorted(folder.glob("*.png")):
                emos[png.stem] = arcade.load_texture(str(png))
            if emos:
                self.characters.append({"name": folder.name, "emotions": emos})

        if not self.characters:
            for char_id in ("chairman", "seller", "milkmaid", "ranger", "geneticist"):
                fb = make_fallback_portrait(char_id)
                if fb is not None:
                    self.characters.append({"name": char_id, "emotions": {"neutral": _pil_to_texture(fb)}})

        self.char_idx = 0
        self.emo_names = []
        self.emo_idx = 0

        char_cfg = self.layout["character"]
        self.char_x = float(char_cfg.get("x", SCREEN_WIDTH // 2))
        self.target_y = float(char_cfg.get("target_y", 410.0))
        self.hidden_y = float(char_cfg.get("hidden_y", -300.0))
        self.char_scale = float(char_cfg.get("scale", 0.80))
        self.is_entering = True

        self.suspect_list = arcade.SpriteList()
        self.suspect = arcade.Sprite()
        self.suspect_list.append(self.suspect)

        if self.characters:
            self.load_character(0)

    def get_char_data(self, idx):
        return self.characters[idx % len(self.characters)]

    def get_emo_name(self, idx):
        return self.emo_names[idx % len(self.emo_names)]

    def load_character(self, idx):
        if not self.characters:
            return
        self.char_idx = idx % len(self.characters)
        char_data = self.get_char_data(self.char_idx)
        self.emo_names = list(char_data["emotions"].keys())
        self.emo_idx = self.emo_names.index("neutral") if "neutral" in self.emo_names else 0

        emo_key = self.get_emo_name(self.emo_idx)
        self.suspect.texture = char_data["emotions"][emo_key]
        self.suspect.scale = self.char_scale
        self.suspect.center_x = self.char_x
        self.suspect.center_y = self.hidden_y
        self.is_entering = True

    def save_to_json(self):
        self.layout["window"]["x"] = round(self.win_x, 1)
        self.layout["window"]["y"] = round(self.win_y, 1)
        self.layout["window"]["zoom"] = round(self.win_zoom, 3)
        self.layout["window"]["stretch_x"] = round(self.win_stretch_x, 3)
        self.layout["character"]["x"] = round(self.char_x, 1)
        self.layout["character"]["target_y"] = round(self.target_y, 1)
        self.layout["character"]["scale"] = round(self.char_scale, 3)
        save_json_file_atomic(self.layout_file, self.layout)
        print(f"Сохранено в {self.layout_file}")

    def on_update(self, delta_time: float):
        if self.is_entering:
            diff = self.target_y - self.suspect.center_y
            if abs(diff) > 1.0:
                self.suspect.center_y += diff * min(1.0, delta_time * 5.5)
            else:
                self.suspect.center_y = self.target_y
                self.is_entering = False
        else:
            self.suspect.center_y = self.target_y

        self.suspect.center_x = self.char_x
        self.suspect.scale = self.char_scale

        if self.window_sprite:
            self.window_sprite.scale_x = self.base_win_scale * self.win_zoom * self.win_stretch_x
            self.window_sprite.scale_y = self.base_win_scale * self.win_zoom
            self.window_sprite.center_x = self.win_x
            self.window_sprite.center_y = self.win_y

    def on_draw(self):
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (85, 85, 85))

        self.suspect_list.draw()
        if self.window_sprite:
            self.window_list.draw()

        cur_char = self.get_char_data(self.char_idx)["name"] if self.characters else "none"
        cur_emo = self.get_emo_name(self.emo_idx) if self.emo_names else "none"
        hud = (
            f"[{self.char_idx + 1}/{max(1, len(self.characters))}] {cur_char} ({cur_emo}) | "
            f"Чел: X={int(self.char_x)}, Y={int(self.target_y)}, Scale={self.char_scale:.2f} | "
            f"Окно: Y={int(self.win_y)}, Zoom={self.win_zoom:.2f}, ШиринаX={self.win_stretch_x:.2f}"
        )
        controls = "ПРОБЕЛ/B: чел | E/Q: эмоция | Стрелки: чел | +/-: размер | A/D: ширина окна | W/S: окно | [/]: зум | Enter/F5: сохранить JSON"
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 55, SCREEN_HEIGHT, (0, 0, 0, 190))
        arcade.draw_text(hud, 15, SCREEN_HEIGHT - 24, (0, 255, 170), 12, bold=True)
        arcade.draw_text(controls, 15, SCREEN_HEIGHT - 46, (220, 220, 220), 10)

    def on_key_press(self, key, modifiers):
        step = 15 if (modifiers & arcade.key.MOD_SHIFT) else 5
        char_data = self.get_char_data(self.char_idx) if self.characters else None

        if key == arcade.key.SPACE:
            self.load_character(self.char_idx + 1)
        elif key == arcade.key.B:
            self.load_character(self.char_idx - 1)
        elif key == arcade.key.R:
            self.suspect.center_y = self.hidden_y
            self.is_entering = True
        elif key == arcade.key.E and char_data:
            self.emo_idx = (self.emo_idx + 1) % len(self.emo_names)
            self.suspect.texture = char_data["emotions"][self.get_emo_name(self.emo_idx)]
        elif key == arcade.key.Q and char_data:
            self.emo_idx = (self.emo_idx - 1) % len(self.emo_names)
            self.suspect.texture = char_data["emotions"][self.get_emo_name(self.emo_idx)]
        elif key == arcade.key.LEFT:
            self.char_x -= step
        elif key == arcade.key.RIGHT:
            self.char_x += step
        elif key == arcade.key.UP:
            self.target_y += step
        elif key == arcade.key.DOWN:
            self.target_y -= step
        elif key in (arcade.key.EQUAL, arcade.key.NUM_ADD):
            self.char_scale = round(self.char_scale + 0.03, 2)
        elif key in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT):
            self.char_scale = max(0.1, round(self.char_scale - 0.03, 2))
        elif key == arcade.key.W:
            self.win_y += step
        elif key == arcade.key.S and not (modifiers & arcade.key.MOD_CTRL):
            self.win_y -= step
        elif (key == arcade.key.S and (modifiers & arcade.key.MOD_CTRL)) or key in (arcade.key.ENTER, arcade.key.F5):
            self.save_to_json()
        elif key == arcade.key.D:
            self.win_stretch_x = round(self.win_stretch_x + 0.04, 2)
        elif key == arcade.key.A:
            self.win_stretch_x = max(0.2, round(self.win_stretch_x - 0.04, 2))
        elif key == arcade.key.BRACKETRIGHT:
            self.win_zoom = round(self.win_zoom + 0.05, 2)
        elif key == arcade.key.BRACKETLEFT:
            self.win_zoom = max(0.3, round(self.win_zoom - 0.05, 2))


def main():
    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(WindowSimView())
    arcade.run()


if __name__ == "__main__":
    main()
