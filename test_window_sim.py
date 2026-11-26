import arcade
from pathlib import Path

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720
SCREEN_TITLE = "Симуляция окошка дежурного — Настройка ширины и персонажей"

BASE_DIR = Path(__file__).resolve().parent

def find_asset_root():
    for name in ["asset", "assets"]:
        p = BASE_DIR / name
        if p.exists():
            return p
    return BASE_DIR / "assets"

class WindowSimView(arcade.View):
    def __init__(self):
        super().__init__()
        self.asset_root = find_asset_root()

        # 1. Загружаем окошко из props_ready
        self.window_list = arcade.SpriteList()
        props_dir = self.asset_root / "props_ready"
        win_files = sorted(props_dir.glob("*.png")) if props_dir.exists() else []
        self.window_sprite = None
        self.win_zoom = 1.05       # Общий масштаб окна
        self.win_stretch_x = 1.00  # Отдельный множитель ширины окна (не трогает высоту!)
        self.win_y = SCREEN_HEIGHT // 2 - 20

        if win_files:
            first_win = next(iter(win_files))
            self.window_sprite = arcade.Sprite(str(first_win))
            self.base_win_scale = SCREEN_WIDTH / self.window_sprite.width
            self.window_sprite.center_x = SCREEN_WIDTH // 2
            self.window_sprite.center_y = self.win_y
            self.window_list.append(self.window_sprite)

        # 2. Загружаем ВСЕ папки персонажей
        chars_root = self.asset_root / "game_ready"
        if not chars_root.exists() or not any(chars_root.iterdir()):
            chars_root = self.asset_root / "game_ready_recolored"

        folders = sorted([d for d in chars_root.iterdir() if d.is_dir()])
        if not folders:
            raise RuntimeError(f"Не найдены папки персонажей в {chars_root}")

        self.characters = []
        for folder in folders:
            emos = {}
            for png in sorted(folder.glob("*.png")):
                emos[png.stem] = arcade.load_texture(str(png))
            if emos:
                self.characters.append({"name": folder.name, "emotions": emos})

        self.char_idx = 0
        self.emo_names = []
        self.emo_idx = 0

        self.char_x = SCREEN_WIDTH // 2
        self.target_y = SCREEN_HEIGHT // 2 - 30
        self.hidden_y = -300
        self.char_scale = 0.95
        self.is_entering = True

        self.suspect_list = arcade.SpriteList()
        self.suspect = arcade.Sprite()
        self.suspect_list.append(self.suspect)

        self.load_character(0)

    def get_char_data(self, idx):
        for i, item in enumerate(self.characters):
            if i == idx:
                return item
        return next(iter(self.characters))

    def get_emo_name(self, idx):
        for i, name in enumerate(self.emo_names):
            if i == idx:
                return name
        return next(iter(self.emo_names))

    def load_character(self, idx):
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
            # Раздельный масштаб: ширина меняется от win_stretch_x, высота остаётся прежней
            self.window_sprite.scale_x = self.base_win_scale * self.win_zoom * self.win_stretch_x
            self.window_sprite.scale_y = self.base_win_scale * self.win_zoom
            self.window_sprite.center_y = self.win_y

    def on_draw(self):
        self.clear()

        # 1. Серый фон за окошком
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (85, 85, 85))

        # 2. Персонаж
        self.suspect_list.draw()

        # 3. Приближенное окно поверх персонажа
        if self.window_sprite:
            self.window_list.draw()

        # 4. Панель отладки
        cur_char = self.get_char_data(self.char_idx)["name"]
        cur_emo = self.get_emo_name(self.emo_idx)
        hud = (
            f"[{self.char_idx + 1}/{len(self.characters)}] {cur_char} ({cur_emo}) | "
            f"Чел: X={int(self.char_x)}, Y={int(self.target_y)}, Scale={self.char_scale:.2f} | "
            f"Окно: Y={int(self.win_y)}, Zoom={self.win_zoom:.2f}, ШиринаX={self.win_stretch_x:.2f}"
        )
        controls = "ПРОБЕЛ/B: чел | E/Q: эмоция | Стрелки: двигать чел | +/-: размер чел | A/D: ШИРИНА окна | W/S: окно верх/низ | [/]: зум окна"
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 55, SCREEN_HEIGHT, (0, 0, 0, 190))
        arcade.draw_text(hud, 15, SCREEN_HEIGHT - 24, (0, 255, 170), 12, bold=True)
        arcade.draw_text(controls, 15, SCREEN_HEIGHT - 46, (220, 220, 220), 10)

    def on_key_press(self, key, modifiers):
        step = 15 if (modifiers & arcade.key.MOD_SHIFT) else 5
        char_data = self.get_char_data(self.char_idx)

        if key == arcade.key.SPACE:
            self.load_character(self.char_idx + 1)
        elif key == arcade.key.B:
            self.load_character(self.char_idx - 1)
        elif key == arcade.key.R:
            self.suspect.center_y = self.hidden_y
            self.is_entering = True
        elif key == arcade.key.E:
            self.emo_idx = (self.emo_idx + 1) % len(self.emo_names)
            self.suspect.texture = char_data["emotions"][self.get_emo_name(self.emo_idx)]
        elif key == arcade.key.Q:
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
        elif key == arcade.key.S:
            self.win_y -= step
        elif key == arcade.key.D:
            self.win_stretch_x = round(self.win_stretch_x + 0.04, 2)
        elif key == arcade.key.A:
            self.win_stretch_x = max(0.2, round(self.win_stretch_x - 0.04, 2))
        elif key == arcade.key.BRACKETRIGHT:
            self.win_zoom = round(self.win_zoom + 0.05, 2)
        elif key == arcade.key.BRACKETLEFT:
            self.win_zoom = max(0.3, round(self.win_zoom - 0.05, 2))
        elif key == arcade.key.ENTER:
            print(f"CHAR_POS = ({int(self.char_x)}, {int(self.target_y)}), CHAR_SCALE = {self.char_scale}")
            if self.window_sprite:
                print(f"WIN_Y = {int(self.win_y)}, WIN_SCALE_X = {self.window_sprite.scale_x:.4f}, WIN_SCALE_Y = {self.window_sprite.scale_y:.4f}")

def main():
    window = arcade.Window(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
    window.show_view(WindowSimView())
    arcade.run()

if __name__ == "__main__":
    main()
