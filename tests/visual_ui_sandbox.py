import json
import sys
from pathlib import Path
import arcade

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import StatementFact
from core.event_bus import EventBus
from data.asset_loader import AsyncAssetLoader
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository
from ui.texture_loader import TextureLoader
from ui.views.court_view import CourtView
from ui.views.duty_view import DutyView
from ui.views.evening_view import EveningView
from ui.views.menu_and_ending_view import EndingView, StartMenuView

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class VisualSandboxWindow(arcade.Window):
    """Визуальная песочница UI + Редактор диалог-бокса (I/J/K/L, U/O, Enter=сохранить)"""

    def __init__(self):
        super().__init__(SCREEN_WIDTH, SCREEN_HEIGHT, "UI Песочница — [1..7] сцены | [I/J/K/L] диалог | [Enter] сохр.")
        self.bus = EventBus()
        self.repo = SceneRepository(ROOT_DIR)
        self.db = DatabaseManager(ROOT_DIR / "tests" / "sandbox.db")
        self.loader = TextureLoader(AsyncAssetLoader(self.repo.asset_dir))
        self.loader.queue_all_assets()

        self.flow = GameFlowController(self.bus, self.repo, self.db)
        self.state = self.flow.start_new_game()
        self.inter = InterrogationController(self.bus, self.state)
        self.desk = DeskAndEveningController(self.bus, self.state, self.db)

        for cl in self.state.clues.values():
            cl.discovered_by_player = True
        self.state.facts.extend([
            StatementFact("f1", "postman", "tractor", 1, 1, 1, "home", "[Степан] Был дома в 1-ю пол. ночи (Луч 1)"),
            StatementFact("f2", "milkmaid", "tractor", 1, 1, 3, "mill", "[Глаша] Видела Степана у Мельницы в 1-ю пол. ночи (Луч 3)"),
        ])
        self.state.ending_code = "victory_cult_destroyed"
        self.duty_view: DutyView | None = None

        self.banner = arcade.Text(
            "Сцены: Меню | Суд | Окошко | Стол | Выстрел | Вечер | Финал || Диалог: I/J/K/L двигать, U/O ширина, ENTER сохр.",
            10, SCREEN_HEIGHT - 16, (240, 210, 120), 9, bold=True
        )
        self.switch_scene(3)

    def switch_scene(self, num: int) -> None:
        self.duty_view = None
        if num == 1:
            self.show_view(StartMenuView(self.flow, self.db, lambda _s: self.switch_scene(2)))
        elif num == 2:
            self.state.phase = "morning_council"
            self.show_view(CourtView(self.state, self.repo, self.loader, self.flow))
        elif num in (3, 4, 5):
            self.state.phase = "day_duty"
            dv = DutyView(self.bus, self.state, self.repo, self.loader, self.flow, self.inter, self.desk)
            self.duty_view = dv
            self.show_view(dv)
            if not self.inter.current_visitor:
                all_ids = list(self.state.characters.keys())
                self.inter.set_daily_call_queue(all_ids[:6])
                self.inter.call_next_in_queue()
            if num == 4:
                dv._set_camera_to_desk(True)
            elif num == 5:
                self.state.revolver_drawn = True
                dv.hud.shoot_btn.visible = True
                dv._set_camera_to_desk(False)
                self.inter.shoot_visitor()
        elif num == 6:
            self.state.phase = "evening"
            self.show_view(EveningView(self.state, self.flow, self.desk))
        elif num == 7:
            self.state.phase = "ending"
            self.show_view(EndingView(self.state, lambda: self.switch_scene(1)))

    def _save_dialogue_box_layout(self) -> None:
        if not self.duty_view:
            return
        db = self.duty_view.dialogue_box
        layout = self.repo.get_window_layout()
        layout["dialogue_box"] = {
            "x": round(db.x, 1),
            "y": round(db.y, 1),
            "w": round(db.w, 1),
            "h": round(db.h, 1),
        }
        out_path = self.repo.asset_dir / "window_layout.json"
        with open(out_path, "w", encoding="utf-8") as f:
            json.dump(layout, f, ensure_ascii=False, indent=2)
        print(f"💾 Позиция диалог-бокса сохранена в {out_path}: {layout['dialogue_box']}")

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        mapping = {
            arcade.key.KEY_1: 1, arcade.key.KEY_2: 2, arcade.key.KEY_3: 3,
            arcade.key.KEY_4: 4, arcade.key.KEY_5: 5, arcade.key.KEY_6: 6, arcade.key.KEY_7: 7,
        }
        if symbol in mapping:
            self.switch_scene(mapping[symbol])
            return

        if self.duty_view:
            db = self.duty_view.dialogue_box
            step = 15 if (modifiers & arcade.key.MOD_SHIFT) else 5
            moved = False
            if symbol == arcade.key.I:
                db.y += step
                moved = True
            elif symbol == arcade.key.K:
                db.y -= step
                moved = True
            elif symbol == arcade.key.J:
                db.x -= step
                moved = True
            elif symbol == arcade.key.L:
                db.x += step
                moved = True
            elif symbol == arcade.key.U:
                db.w = max(320.0, db.w - step * 2)
                moved = True
            elif symbol == arcade.key.O:
                db.w = min(1100.0, db.w + step * 2)
                moved = True
            elif symbol == arcade.key.ENTER:
                self._save_dialogue_box_layout()
                return

            if moved:
                db.speaker_text.x, db.speaker_text.y = db.x + 18, db.y + db.h - 25
                db.stamp_text.x, db.stamp_text.y = db.x + db.w - 18, db.y + db.h - 22
                db.body_text.x, db.body_text.y = db.x + 18, db.y + db.h - 52
                db.body_text.width = int(db.w - 36)
                return

        super().on_key_press(symbol, modifiers)

    def on_draw(self) -> None:
        super().on_draw()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 20, SCREEN_HEIGHT, (0, 0, 0, 215))
        self.banner.draw()

    def on_close(self) -> None:
        self.loader.shutdown()
        db_f = ROOT_DIR / "tests" / "sandbox.db"
        if db_f.exists():
            try:
                db_f.unlink()
            except OSError:
                pass
        super().on_close()


def main() -> None:
    VisualSandboxWindow()
    arcade.run()


if __name__ == "__main__":
    main()
