import json
from pathlib import Path
import arcade

try:
    from dev_tools._common import find_asset_root
except ImportError:
    from _common import find_asset_root

ASSET_DIR = find_asset_root()
DESK_READY = ASSET_DIR / "desk_ready"

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

CLUE_FILES = (
    "clue_cult_direct.png",
    "clue_ambiguous_flour.png",
    "clue_ambiguous_book.png",
    "clue_moonshine.png",
    "clue_intel.png",
    "clue_report.png",
)


class DrawerTunerWindow(arcade.Window):
    """Конструктор ящика (выезд справа налево): 1. Вещдоки -> 2. Выехал -> 3. Закрыт -> SPACE Тест -> ENTER Сейв"""

    def __init__(self):
        super().__init__(SCREEN_WIDTH, SCREEN_HEIGHT, "Конструктор ящика — Вещи | Выехал | Закрыт | [SPACE] Тест | [Enter] Сейв")
        self.cfg_path = ASSET_DIR / "drawer_layout.json"
        if self.cfg_path.exists():
            with open(self.cfg_path, "r", encoding="utf-8") as f:
                self.cfg = json.load(f)
        else:
            self.cfg = {}

        self.cfg.setdefault("closed_x", 1340.0)
        self.cfg.setdefault("open_x", 1040.0)
        self.cfg.setdefault("y", 340.0)
        self.cfg.setdefault("scale", 0.65)
        self.cfg.setdefault("clue_scale", 0.34)
        self.cfg.setdefault(
            "clue_offsets",
            [
                [-55.0, 80.0],
                [55.0, 80.0],
                [-55.0, 0.0],
                [55.0, 0.0],
                [-55.0, -80.0],
                [55.0, -80.0],
            ],
        )

        self.step_mode = "pack"
        self.test_is_open = True
        self.cur_x = float(self.cfg["open_x"])
        self.drag_target: str | int | None = None

        self.desk_list = arcade.SpriteList()
        desk_cfg_path = ASSET_DIR / "desk_layout.json"
        if desk_cfg_path.exists():
            with open(desk_cfg_path, "r", encoding="utf-8") as f:
                desk_cfg = json.load(f)

            def _z_key(kv):
                _, val = kv
                return val.get("z_index", 1) if isinstance(val, dict) else 1

            for name, item in sorted(desk_cfg.items(), key=_z_key):
                if not isinstance(item, dict):
                    continue
                rel = item.get("file", f"desk_ready/{name}.png")
                p = ASSET_DIR / rel
                if not p.exists():
                    p = DESK_READY / f"{name}.png"
                if p.exists():
                    sp = arcade.Sprite(str(p))
                    sp.center_x = float(item.get("x", 640))
                    sp.center_y = float(item.get("y", 200))
                    sp.scale = float(item.get("scale", 0.5))
                    sp.angle = float(item.get("angle", 0.0))
                    self.desk_list.append(sp)

        self.drawer_list = arcade.SpriteList()
        drawer_p = DESK_READY / "evidence_drawer.png"
        self.drawer_sp = arcade.Sprite()
        if drawer_p.exists():
            self.drawer_sp.texture = arcade.load_texture(str(drawer_p))
        else:
            self.drawer_sp.texture = arcade.make_soft_square_texture(360, (110, 76, 46, 255), outer_alpha=255)
        self.drawer_list.append(self.drawer_sp)

        self.clue_sprites = arcade.SpriteList()
        for cname in CLUE_FILES:
            cp = DESK_READY / cname
            sp = arcade.Sprite()
            if cp.exists():
                sp.texture = arcade.load_texture(str(cp))
            else:
                sp.texture = arcade.make_soft_square_texture(90, (215, 195, 155, 255), outer_alpha=255)
            self.clue_sprites.append(sp)

        self.hud = arcade.Text("", 14, SCREEN_HEIGHT - 24, (245, 220, 140), 10, bold=True)
        self.sub_hud = arcade.Text("", 14, SCREEN_HEIGHT - 44, (215, 210, 195), 9)
        self._sync_sprites()
    def _sync_sprites(self) -> None:
        if self.step_mode in ("pack", "open"):
            self.cur_x = float(self.cfg["open_x"])
        elif self.step_mode == "closed":
            self.cur_x = float(self.cfg["closed_x"])

        cy = float(self.cfg["y"])
        sc = float(self.cfg["scale"])
        c_sc = float(self.cfg["clue_scale"])

        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = cy
        self.drawer_sp.scale = sc

        offsets = self.cfg["clue_offsets"]
        for idx, sp in enumerate(self.clue_sprites):
            pair = offsets[idx] if idx < len(offsets) else [0.0, 0.0]
            sp.center_x = self.cur_x + float(pair[0])
            sp.center_y = cy + float(pair[1])
            sp.scale = c_sc

        titles = {
            "pack": "ШАГ 1 [Клавиша 1]: РАЗМЕЩЕНИЕ ВЕЩДОКОВ ВНУТРИ ЯЩИКА",
            "open": "ШАГ 2 [Клавиша 2]: ПОЛОЖЕНИЕ «ВЫЕХАЛ» (слева)",
            "closed": "ШАГ 3 [Клавиша 3]: ПОЛОЖЕНИЕ «ЗАКРЫТ» (торчит край справа)",
            "test": f"ШАГ 4 [ПРОБЕЛ]: ТЕСТ ВЫЕЗДА СПРАВА НАЛЕВО ({'ОТКРЫТ' if self.test_is_open else 'ЗАКРЫТ'})",
        }
        hints = {
            "pack": "Тащи вещдоки мышкой внутри ящика | [/]: размер вещдоков | R: автосетка | Далее жми",
            "open": "Тащи ящик влево/вправо или вверх/вниз | +/-: размер ящика | Далее жми",
            "closed": "Сдвинь ящик вправо так, чтобы торчал только край | Далее жми [ПРОБЕЛ] для теста",
            "test": "Кликни по ящику или нажми [ПРОБЕЛ], чтобы открыть/закрыть | [ENTER] — сохранить в JSON",
        }
        self.hud.text = (
            f"{titles[self.step_mode]}  |  open_x={self.cfg['open_x']:.0f}, closed_x={self.cfg['closed_x']:.0f}, y={cy:.0f}"
        )
        self.sub_hud.text = hints[self.step_mode]

    def on_update(self, delta_time: float) -> None:
        if self.step_mode == "test":
            goal_x = float(self.cfg["open_x"] if self.test_is_open else self.cfg["closed_x"])
            if abs(goal_x - self.cur_x) > 0.3:
                self.cur_x += (goal_x - self.cur_x) * min(1.0, delta_time * 9.5)
                self._sync_sprites()

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.step_mode == "test":
            if self.drawer_sp.collides_with_point((x, y)):
                self.test_is_open = not self.test_is_open
            return

        if self.step_mode == "pack":
            for idx in range(len(self.clue_sprites) - 1, -1, -1):
                if self.clue_sprites[idx].collides_with_point((x, y)):
                    self.drag_target = idx
                    return

        if self.drawer_sp.collides_with_point((x, y)):
            self.drag_target = "drawer"

    def on_mouse_release(self, x: float, y: float, button: int, modifiers: int) -> None:
        self.drag_target = None

    def on_mouse_drag(self, x: float, y: float, dx: float, dy: float, buttons: int, modifiers: int) -> None:
        if self.drag_target is None or self.step_mode == "test":
            return

        if isinstance(self.drag_target, int) and self.step_mode == "pack":
            idx = self.drag_target
            pair = self.cfg["clue_offsets"][idx]
            self.cfg["clue_offsets"][idx] = [round(float(pair[0]) + dx, 1), round(float(pair[1]) + dy, 1)]
        elif self.drag_target == "drawer":
            if self.step_mode == "closed":
                self.cfg["closed_x"] = round(float(self.cfg["closed_x"]) + dx, 1)
            else:
                self.cfg["open_x"] = round(float(self.cfg["open_x"]) + dx, 1)
            self.cfg["y"] = round(float(self.cfg["y"]) + dy, 1)

        self._sync_sprites()

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        step = 15 if (modifiers & arcade.key.MOD_SHIFT) else 4

        if symbol == arcade.key.KEY_1:
            self.step_mode = "pack"
        elif symbol == arcade.key.KEY_2:
            self.step_mode = "open"
        elif symbol == arcade.key.KEY_3:
            self.step_mode = "closed"
        elif symbol == arcade.key.SPACE:
            if self.step_mode != "test":
                self.step_mode = "test"
                self.test_is_open = False
            else:
                self.test_is_open = not self.test_is_open
        elif symbol == arcade.key.R:
            self.cfg["clue_offsets"] = [[-55.0, 80.0], [55.0, 80.0], [-55.0, 0.0], [55.0, 0.0], [-55.0, -80.0], [55.0, -80.0]]
        elif symbol in (arcade.key.LEFT, arcade.key.RIGHT, arcade.key.UP, arcade.key.DOWN) and self.step_mode in ("open", "closed"):
            x_key = "closed_x" if self.step_mode == "closed" else "open_x"
            if symbol == arcade.key.LEFT:
                self.cfg[x_key] -= step
            elif symbol == arcade.key.RIGHT:
                self.cfg[x_key] += step
            elif symbol == arcade.key.UP:
                self.cfg["y"] += step
            elif symbol == arcade.key.DOWN:
                self.cfg["y"] -= step
        elif symbol in (arcade.key.EQUAL, arcade.key.NUM_ADD):
            self.cfg["scale"] = round(min(2.0, float(self.cfg["scale"]) + 0.03), 2)
        elif symbol in (arcade.key.MINUS, arcade.key.NUM_SUBTRACT):
            self.cfg["scale"] = round(max(0.15, float(self.cfg["scale"]) - 0.03), 2)
        elif symbol == arcade.key.BRACKETRIGHT:
            self.cfg["clue_scale"] = round(min(1.5, float(self.cfg["clue_scale"]) + 0.02), 2)
        elif symbol == arcade.key.BRACKETLEFT:
            self.cfg["clue_scale"] = round(max(0.1, float(self.cfg["clue_scale"]) - 0.02), 2)
        elif symbol == arcade.key.ENTER:
            with open(self.cfg_path, "w", encoding="utf-8") as f:
                json.dump(self.cfg, f, ensure_ascii=False, indent=2)
            print(f"💾 Сохранено в {self.cfg_path}: {self.cfg}")
            return

        self._sync_sprites()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (36, 30, 24))
        self.desk_list.draw()
        self.drawer_list.draw()
        self.clue_sprites.draw()

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 56, SCREEN_HEIGHT, (18, 14, 10, 230))
        self.hud.draw()
        self.sub_hud.draw()


if __name__ == "__main__":
    DrawerTunerWindow()
    arcade.run()
