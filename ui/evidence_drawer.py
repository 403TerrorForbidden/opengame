import arcade
from core.entities import Clue, GameState
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository
from ui.widgets import PALETTE


class EvidenceDrawerWidget:
    """Выдвижной ящик вещдоков на рабочем столе (читает drawer_layout.json).
    При наведении — полный title и полное description без обрезки."""

    def __init__(self, state: GameState, repo: SceneRepository, loader: AsyncAssetLoader):
        self.state = state
        self.repo = repo
        self.loader = loader
        self.cfg = repo.get_drawer_layout()

        self.closed_x = float(self.cfg.get("closed_x", 1340.0))
        self.open_x = float(self.cfg.get("open_x", 1040.0))
        self.y = float(self.cfg.get("y", 340.0))
        self.scale = float(self.cfg.get("scale", 0.65))
        self.clue_scale = float(self.cfg.get("clue_scale", 0.34))
        self.offsets = self.cfg.get(
            "clue_offsets",
            [[-55.0, 80.0], [55.0, 80.0], [-55.0, 0.0], [55.0, 0.0], [-55.0, -80.0], [55.0, -80.0]],
        )

        self.is_open = False
        self.cur_x = self.closed_x

        self.drawer_list = arcade.SpriteList()
        self.drawer_sp = arcade.Sprite()
        tex = loader.get_texture("desk_ready/evidence_drawer.png")
        if tex:
            self.drawer_sp.texture = tex
        else:
            self.drawer_sp.texture = arcade.make_soft_square_texture(360, (110, 76, 46, 255), outer_alpha=255)
        self.drawer_sp.scale = self.scale
        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = self.y
        self.drawer_list.append(self.drawer_sp)

        self.clue_sprites = arcade.SpriteList()
        self.clue_map: list[tuple[Clue, arcade.Sprite]] = []
        self.hovered_clue: Clue | None = None

        # Tooltip — увеличенная область, полные тексты
        self.tip_title = arcade.Text("", 0, 0, PALETTE["red_dim"], 11, bold=True)
        self.tip_desc = arcade.Text(
            "", 0, 0, PALETTE["ink"], 10, width=480, multiline=True
        )
        self.rebuild_clues()

    def rebuild_clues(self) -> None:
        self.clue_sprites = arcade.SpriteList()
        self.clue_map.clear()
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        for idx, cl in enumerate(found[:6]):
            rel = self.repo.get_clue_texture_rel_path(cl)
            tex = self.loader.get_texture(rel)
            sp = arcade.Sprite()
            if tex:
                sp.texture = tex
            else:
                sp.texture = arcade.make_soft_square_texture(84, (215, 195, 155, 255), outer_alpha=255)
            sp.scale = self.clue_scale
            self.clue_sprites.append(sp)
            self.clue_map.append((cl, sp))
        self._sync_positions()

    def _sync_positions(self) -> None:
        self.drawer_sp.center_x = self.cur_x
        self.drawer_sp.center_y = self.y
        for idx, (_, sp) in enumerate(self.clue_map):
            pair = self.offsets[idx] if idx < len(self.offsets) else [0.0, 0.0]
            if isinstance(pair, (list, tuple)) and len(pair) >= 2:
                dx, dy = float(pair[0]), float(pair[1])
            else:
                dx, dy = 0.0, 0.0
            sp.center_x = self.cur_x + dx
            sp.center_y = self.y + dy

    def toggle(self) -> None:
        self.is_open = not self.is_open
        if self.is_open:
            self.rebuild_clues()

    def update(self, dt: float) -> None:
        goal_x = self.open_x if self.is_open else self.closed_x
        if abs(goal_x - self.cur_x) > 0.3:
            self.cur_x += (goal_x - self.cur_x) * min(1.0, dt * 10.0)
            self._sync_positions()

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.hovered_clue = None
        if not self.is_open:
            return
        for cl, sp in reversed(self.clue_map):
            if sp.collides_with_point((x, y)):
                self.hovered_clue = cl
                break

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.drawer_sp.collides_with_point((x, y)):
            self.toggle()
            return True
        return False

    def draw(self) -> None:
        self.drawer_list.draw()
        self.clue_sprites.draw()

        if self.is_open and self.hovered_clue:
            cl = self.hovered_clue
            ver = ""
            if cl.verified_by_archivist is True:
                ver = "   [ЭКСПЕРТИЗА: ПОДЛИННИК]"
            elif cl.verified_by_archivist is False:
                ver = "   [ЭКСПЕРТИЗА: ФАЛЬШИВКА!]"

            # Увеличенная панель под полный текст
            bx, by, bw, bh = 370, 480, 530, 190
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, (*PALETTE["paper_dark"], 250))
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by, by + bh, PALETTE["ink"], 2)
            # Плашка заголовка
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + bh - 26, by + bh, PALETTE["paper"])
            arcade.draw_line(bx, by + bh - 26, bx + bw, by + bh - 26, PALETTE["red_dim"], 2)

            # Полный title — одна строка, без обрезки (если длинный — растянется/вылезет минимально)
            self.tip_title.text = f"ВЕЩДОК: {cl.title}{ver}"
            self.tip_title.x, self.tip_title.y = bx + 14, by + bh - 22
            self.tip_title.draw()

            # Полное description — multiline без обрезки
            self.tip_desc.text = cl.description
            self.tip_desc.x, self.tip_desc.y = bx + 14, by + bh - 46
            self.tip_desc.width = bw - 28
            self.tip_desc.draw()