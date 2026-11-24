import arcade
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


DEFAULT_DESK_LAYOUT = {
    "desk_bg": {"x": 640, "y": 360, "scale": 1.0, "z_index": 0},
    "map": {"x": 340, "y": 420, "scale": 1.0, "z_index": 2},
    "notebook": {"x": 610, "y": 330, "scale": 1.0, "z_index": 3},
    "phone": {"x": 270, "y": 230, "scale": 1.0, "z_index": 4},
    "revolver": {"x": 850, "y": 260, "scale": 1.0, "z_index": 4},
}


class DutyDeskScene:
    """Управляет спрайтами окошка, анимацией выезда жителя и предметами стола."""

    def __init__(self, repo: SceneRepository, loader: AsyncAssetLoader):
        self.repo = repo
        self.loader = loader
        self.win_cfg = repo.get_window_layout()
        self.desk_cfg = repo.get_desk_layout() or dict(DEFAULT_DESK_LAYOUT)

        self.desk_offset_y = -820.0
        self.char_sprites = arcade.SpriteList()
        self.window_sprites = arcade.SpriteList()
        self.desk_sprites = arcade.SpriteList()
        self.interactive_props: list[tuple[str, arcade.Sprite]] = []

        c_cfg = self.win_cfg.get("character", {})
        self.char_x = float(c_cfg.get("x", SCREEN_WIDTH // 2))
        self.char_target_y = float(c_cfg.get("target_y", SCREEN_HEIGHT // 2 + 20))
        self.char_hidden_y = float(c_cfg.get("hidden_y", -300))
        self.char_scale = float(c_cfg.get("scale", 0.95))
        self.visitor_cur_y = self.char_hidden_y
        self.visitor_goal_y = self.char_hidden_y

        blank_tex = arcade.make_soft_square_texture(4, (0, 0, 0, 0), outer_alpha=0)
        self.visitor_sprite = arcade.Sprite(blank_tex)
        self.visitor_sprite.center_x = self.char_x
        self.visitor_sprite.center_y = self.char_hidden_y
        self.visitor_sprite.visible = False
        self.char_sprites.append(self.visitor_sprite)

        self.hovered_prop: str | None = None
        self.hovered_sprite: arcade.Sprite | None = None

        self._setup_window()
        self._setup_desk()

    def _setup_window(self) -> None:
        win_tex = (
            self.loader.get_texture("props_ready/TIcket_WIndow_209.png")
            or self.loader.get_first_prop_texture("props_ready")
        )
        if not win_tex:
            win_tex = self.loader.make_window_fallback_texture(SCREEN_WIDTH, SCREEN_HEIGHT)
            w_sp = arcade.Sprite(win_tex)
            w_sp.center_x = SCREEN_WIDTH // 2
            w_sp.center_y = SCREEN_HEIGHT // 2
            self.window_sprites.append(w_sp)
            return

        w_sp = arcade.Sprite(win_tex)
        w_info = self.win_cfg.get("window", {})
        base_scale = SCREEN_WIDTH / max(1, w_sp.width)
        zoom = float(w_info.get("zoom", 1.05))
        stretch = float(w_info.get("stretch_x", 1.00))
        w_sp.center_x = float(w_info.get("x", SCREEN_WIDTH // 2))
        w_sp.center_y = float(w_info.get("y", SCREEN_HEIGHT // 2 - 20))
        w_sp.scale_x = base_scale * zoom * stretch
        w_sp.scale_y = base_scale * zoom
        self.window_sprites.append(w_sp)

    def _setup_desk(self) -> None:
        def _z_key(kv):
            _, val = kv
            return val.get("z_index", 1) if isinstance(val, dict) else 1

        labels = {
            "desk_bg": "",
            "phone": "ТЕЛЕФОН\nДЕЖУРНОГО",
            "notebook": "ЖУРНАЛ\nУЧЁТА",
            "map": "КАРТА\nЗАРЯ-12",
            "revolver": "НАГАН\nМВД",
        }
        sizes = {
            "desk_bg": (1280, 720, (56, 40, 26, 255)),
            "phone": (180, 140, (34, 32, 30, 255)),
            "notebook": (240, 180, (128, 108, 76, 255)),
            "map": (280, 190, (206, 192, 158, 255)),
            "revolver": (190, 110, (54, 56, 54, 255)),
        }

        for name, cfg in sorted(self.desk_cfg.items(), key=_z_key):
            if not isinstance(cfg, dict):
                continue
            rel_file = cfg.get("file", f"desk_ready/{name}.png")
            tex = self.loader.get_texture(rel_file) or self.loader.get_texture(f"desk_ready/{name}.png")
            if not tex:
                pw, ph, pcol = sizes.get(name, (180, 130, (92, 74, 52, 255)))
                tex = self.loader.make_fallback_card_texture(
                    f"desk_{name}", pw, ph, pcol, label=labels.get(name, name.upper())
                )
            sp = arcade.Sprite(tex)
            sp.center_x = float(cfg.get("x", 640))
            sp.center_y = float(cfg.get("y", 200)) + self.desk_offset_y
            sp.scale = float(cfg.get("scale", 0.5))
            sp.angle = float(cfg.get("angle", 0.0))
            self.desk_sprites.append(sp)
            if "desk" not in name.lower():
                self.interactive_props.append((name, sp))

    def show_visitor(self, char_id: str, emotion: str = "neutral") -> None:
        tex = self.loader.get_character_texture(char_id, emotion)
        if not tex:
            tex = self.loader.make_fallback_card_texture(
                f"char_{char_id}_{emotion}", 260, 320, (70, 62, 52, 255), label=f"{char_id.upper()}\n[{emotion}]"
            )
            self.visitor_sprite.texture = tex
            self.visitor_sprite.scale = 1.0
        else:
            self.visitor_sprite.texture = tex
            self.visitor_sprite.scale = self.char_scale
        self.visitor_sprite.center_x = self.char_x
        self.visitor_cur_y = self.char_hidden_y
        self.visitor_sprite.center_y = self.char_hidden_y
        self.visitor_goal_y = self.char_target_y
        self.visitor_sprite.visible = True

    def set_emotion(self, char_id: str, emotion: str) -> None:
        tex = self.loader.get_character_texture(char_id, emotion)
        if tex:
            self.visitor_sprite.texture = tex
        else:
            self.visitor_sprite.texture = self.loader.make_fallback_card_texture(
                f"char_{char_id}_{emotion}", 260, 320, (70, 62, 52, 255), label=f"{char_id.upper()}\n[{emotion}]"
            )
        self.visitor_sprite.visible = True

    def hide_visitor(self) -> None:
        self.visitor_goal_y = self.char_hidden_y

    def update(self, dt: float) -> None:
        diff = self.visitor_goal_y - self.visitor_cur_y
        if abs(diff) > 0.5:
            self.visitor_cur_y += diff * min(1.0, dt * 7.5)
            self.visitor_sprite.center_y = self.visitor_cur_y
        elif self.visitor_goal_y == self.char_hidden_y:
            self.visitor_cur_y = self.char_hidden_y
            self.visitor_sprite.center_y = self.char_hidden_y
            self.visitor_sprite.visible = False

    def hit_test_desk_prop(self, x: float, world_y: float) -> str | None:
        for name, sp in reversed(self.interactive_props):
            if sp.collides_with_point((x, world_y)):
                return name
        return None

    def update_hover(self, x: float, world_y: float) -> None:
        self.hovered_prop = None
        self.hovered_sprite = None
        for name, sp in reversed(self.interactive_props):
            if sp.collides_with_point((x, world_y)):
                self.hovered_prop = name
                self.hovered_sprite = sp
                break

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(-60, SCREEN_WIDTH + 60, -1500, SCREEN_HEIGHT + 200, (24, 19, 15))
        # Тёмная обшивка подоконника между окошком и рабочим столом, чтобы переход камеры был цельным
        arcade.draw_lrbt_rectangle_filled(-60, SCREEN_WIDTH + 60, -180, 24, (34, 25, 18))
        arcade.draw_line(-60, 0, SCREEN_WIDTH + 60, 0, (62, 46, 32), 2)
        self.char_sprites.draw()
        self.window_sprites.draw()
        self.desk_sprites.draw()
        if self.hovered_sprite is not None:
            sp = self.hovered_sprite
            arcade.draw_lrbt_rectangle_outline(
                round(sp.left - 4), round(sp.right + 4),
                round(sp.bottom - 4), round(sp.top + 4),
                (224, 172, 82, 220), 2,
            )


