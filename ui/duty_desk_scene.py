import arcade
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class DutyDeskScene:
    """Управляет спрайтами окошка, анимацией выезда жителя и предметами стола"""

    def __init__(self, repo: SceneRepository, loader: AsyncAssetLoader):
        self.repo = repo
        self.loader = loader
        self.win_cfg = repo.get_window_layout()
        self.desk_cfg = repo.get_desk_layout()
        if not self.desk_cfg:
            raise ValueError(f"Файл desk_layout.json пустой или не найден в {repo.asset_dir}!")

        self.desk_offset_y = -820.0
        self.char_sprites = arcade.SpriteList()
        self.window_sprites = arcade.SpriteList()
        self.desk_sprites = arcade.SpriteList()
        self.interactive_props: list[tuple[str, arcade.Sprite]] = []

        self.visitor_sprite = arcade.Sprite()
        c_cfg = self.win_cfg.get("character", {})
        self.char_x = float(c_cfg.get("x", SCREEN_WIDTH // 2))
        self.char_target_y = float(c_cfg.get("target_y", SCREEN_HEIGHT // 2 + 20))
        self.char_hidden_y = float(c_cfg.get("hidden_y", -300))
        self.char_scale = float(c_cfg.get("scale", 0.95))
        self.visitor_cur_y = self.char_hidden_y
        self.visitor_goal_y = self.char_hidden_y
        self.char_sprites.append(self.visitor_sprite)

        self._setup_window()
        self._setup_desk()

    def _setup_window(self) -> None:
        win_tex = (
            self.loader.get_texture("props_ready/TIcket_WIndow_209.png")
            or self.loader.get_first_prop_texture("props_ready")
        )
        if not win_tex:
            raise FileNotFoundError(f"Не найдено окошко в {self.repo.asset_dir / 'props_ready'}!")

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

        for name, cfg in sorted(self.desk_cfg.items(), key=_z_key):
            if not isinstance(cfg, dict):
                continue
            rel_file = cfg.get("file", f"desk_ready/{name}.png")
            tex = self.loader.get_texture(rel_file) or self.loader.get_texture(f"desk_ready/{name}.png")
            if not tex:
                raise FileNotFoundError(f"Не найдена текстура '{rel_file}' для '{name}'!")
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
            raise FileNotFoundError(f"Не найден спрайт '{char_id}' ({emotion})!")
        self.visitor_sprite.texture = tex
        self.visitor_sprite.scale = self.char_scale
        self.visitor_sprite.center_x = self.char_x
        self.visitor_cur_y = self.char_hidden_y
        self.visitor_goal_y = self.char_target_y

    def set_emotion(self, char_id: str, emotion: str) -> None:
        tex = self.loader.get_character_texture(char_id, emotion)
        if tex:
            self.visitor_sprite.texture = tex

    def hide_visitor(self) -> None:
        self.visitor_goal_y = self.char_hidden_y

    def update(self, dt: float) -> None:
        diff = self.visitor_goal_y - self.visitor_cur_y
        if abs(diff) > 0.5:
            self.visitor_cur_y += diff * min(1.0, dt * 7.5)
            self.visitor_sprite.center_y = self.visitor_cur_y

    def hit_test_desk_prop(self, x: float, world_y: float) -> str | None:
        for name, sp in reversed(self.interactive_props):
            if sp.collides_with_point((x, world_y)):
                return name
        return None

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(-60, SCREEN_WIDTH + 60, -1500, SCREEN_HEIGHT + 200, (24, 19, 15))
        self.char_sprites.draw()
        self.window_sprites.draw()
        self.desk_sprites.draw()
