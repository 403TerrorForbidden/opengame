import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.entities import GameState
from core.rules import check_council_standing
from data.asset_loader import AsyncAssetLoader
from data.repositories import SceneRepository
from ui.widgets import UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class CourtView(arcade.View):
    """Утренний Совет Деревни в зале суда — без раскрытия цифр отношений"""

    def __init__(
        self,
        state: GameState,
        repo: SceneRepository,
        loader: AsyncAssetLoader,
        flow_ctrl: GameFlowController,
    ):
        super().__init__()
        self.state = state
        self.repo = repo
        self.loader = loader
        self.flow_ctrl = flow_ctrl

        self.bg_list = arcade.SpriteList()
        bg_tex = self.loader.get_texture("desk_ready/court_bg.png")
        if bg_tex:
            bg = arcade.Sprite(bg_tex)
            bg.scale_x = SCREEN_WIDTH / bg.width
            bg.scale_y = SCREEN_HEIGHT / bg.height
            bg.center_x = SCREEN_WIDTH // 2
            bg.center_y = SCREEN_HEIGHT // 2
            self.bg_list.append(bg)
        else:
            # Fallback: тёмный зал с символической трибуной, чтобы не падать
            print("[CourtView] Не найден court_bg.png — используется fallback-фон.")

        self.char_sprites = arcade.SpriteList()
        self.resident_slots: list[tuple[str, arcade.Sprite]] = []
        self._build_court_residents()

        self.selected_char_id: str | None = None
        self.header_text = arcade.Text("", 20, SCREEN_HEIGHT - 28, (245, 220, 155), 12, bold=True)
        self.standing_text = arcade.Text("", 20, SCREEN_HEIGHT - 54, (215, 210, 195), 11)
        self.log_text = arcade.Text("", 24, 95, (235, 225, 200), 10, width=780, multiline=True)
        self.sel_text = arcade.Text("Кликните по жителю на трибуне для выбора цели", 24, 155, (255, 205, 110), 11, bold=True)

        self.exile_btn = UIButton(
            840, 130, 410, 40, "Изгнать решением Совета (2/3 поддержки)", "exile",
            bg_color=(148, 44, 36), text_color=(245, 235, 220)
        )
        self.present_clue_btn = UIButton(840, 80, 410, 40, "Предъявить прямую улику (лишить голоса)", "clue")
        self.to_duty_btn = UIButton(
            840, 24, 410, 44, "Открыть дежурное окошко (День) →", "start_day",
            bg_color=(45, 95, 62), text_color=(245, 235, 220)
        )

    def _build_court_residents(self) -> None:
        layout = self.repo.get_court_layout()
        if not layout:
            print("[CourtView] court_layout.json пуст или не найден — трибуна пуста.")
            return

        def _z_key(kv):
            _, val = kv
            return val.get("z_index", 2) if isinstance(val, dict) else 2

        ordered_slots = sorted(layout.items(), key=_z_key)
        living_chars = [c for c in self.state.characters.values() if c.alive and not c.exiled]
        used_ids: set[str] = set()

        for slot_key, cfg in ordered_slots:
            if not isinstance(cfg, dict):
                continue

            folder_name = cfg.get("name", slot_key)
            ch = self.state.characters.get(folder_name)

            # Если персонаж явно указан в конфиге, но мёртв/изгнан — слот остаётся пустым.
            if ch is not None and not (ch.alive and not ch.exiled):
                continue

            # Если имя не указано (или такого персонажа нет) — берём первого неиспользованного живого.
            if ch is None:
                candidates = [c for c in living_chars if c.char_id not in used_ids]
                if not candidates:
                    break
                ch = candidates[0]

            if ch.char_id in used_ids:
                continue

            tex = self.loader.get_court_character_texture(
                ch.char_id,
                crop_bottom=float(cfg.get("crop_bottom", 0.0)),
                flip_x=bool(cfg.get("flip_x", False)),
                brightness=float(cfg.get("brightness", 1.0)),
            )
            if not tex:
                print(f"[CourtView] Не найден спрайт neutral.png для '{ch.char_id}' — пропуск слота.")
                used_ids.add(ch.char_id)
                continue

            sp = arcade.Sprite(tex)
            sp.scale = float(cfg.get("scale", 0.42))
            sp.center_x = float(cfg.get("x", 640))
            sp.center_y = float(cfg.get("y", 360))
            self.char_sprites.append(sp)
            self.resident_slots.append((ch.char_id, sp))
            used_ids.add(ch.char_id)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.exile_btn.on_mouse_motion(x, y)
        self.present_clue_btn.on_mouse_motion(x, y)
        self.to_duty_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.to_duty_btn.contains(x, y):
            self.flow_ctrl.proceed_to_day_duty()
            return

        if self.exile_btn.contains(x, y) and self.selected_char_id:
            if self.flow_ctrl.council_exile_resident(self.selected_char_id):
                self.selected_char_id = None
                self.char_sprites = arcade.SpriteList()
                self.resident_slots.clear()
                self._build_court_residents()
            return

        if self.present_clue_btn.contains(x, y) and self.selected_char_id:
            clue = next(
                (
                    c for c in self.state.clues.values()
                    if c.discovered_by_player and c.category == "explicit_cult" and c.target_id == self.selected_char_id
                ),
                None,
            )
            if clue:
                self.flow_ctrl.present_cult_clue_to_council(clue.clue_id)
            return

        for cid, sp in reversed(self.resident_slots):
            if sp.collides_with_point((x, y)):
                self.selected_char_id = cid
                ch = self.state.characters[cid]
                self.sel_text.text = f"Выбран на трибуне: {ch.name} ({ch.profession}) | {ch.house_label}"
                return

    def on_draw(self) -> None:
        self.clear()
        if self.bg_list:
            self.bg_list.draw()
        else:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (30, 24, 18))
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 260, (52, 40, 28))
        self.char_sprites.draw()

        if self.selected_char_id:
            for cid, sp in self.resident_slots:
                if cid == self.selected_char_id:
                    arcade.draw_lrbt_rectangle_outline(sp.left, sp.right, sp.bottom, sp.top, (220, 175, 85), 3)

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 70, SCREEN_HEIGHT, (26, 20, 15, 240))
        standing = check_council_standing(self.state)
        self.header_text.text = (
            f"УТРЕННИЙ СОВЕТ ДЕРЕВНИ — СМЕНА {self.state.day}/{self.state.max_days} | "
            f"Настроение в посёлке: {'напряжённое' if self.state.village_anger >= 30 else 'спокойное'}"
        )
        self.standing_text.text = (
            f"Явка на совете: {standing['total']} жит. (порог большинства 2/3 — {standing['needed']} чел.)"
        )
        self.header_text.draw()
        self.standing_text.draw()

        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, 185, (26, 20, 15, 240))
        arcade.draw_line(0, 185, SCREEN_WIDTH, 185, (135, 42, 34), 2)
        self.sel_text.draw()
        self.log_text.text = "Сводка ночи: " + (
            " | ".join(self.state.night_log[:3]) if self.state.night_log else "Первое утро смены."
        )
        self.log_text.draw()

        self.exile_btn.visible = standing["can_exile"]
        self.exile_btn.draw()
        self.present_clue_btn.draw()
        self.to_duty_btn.draw()