import arcade
from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.rules import get_living_residents
from data.asset_loader import AsyncAssetLoader
from ui.overlays import NokiaNightPhoneOverlay
from ui.views.hayloft_view import HayloftView
from ui.widgets import UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class EveningView(arcade.View):
    """Вечернее планирование: сеновал (1 раз за ночь), телефон 'Нокиа', сельпо и киллер"""

    def __init__(
        self,
        state: GameState,
        loader: AsyncAssetLoader,
        audio: AudioManager,
        flow_ctrl: GameFlowController,
        ev_ctrl: DeskAndEveningController,
    ):
        super().__init__()
        self.state = state
        self.loader = loader
        self.audio = audio
        self.flow_ctrl = flow_ctrl
        self.ev_ctrl = ev_ctrl

        self.audio.play_music("night_ambient", volume=0.4)

        self.living_ids = [c.char_id for c in get_living_residents(self.state)]
        self.target_idx = 0
        self.nokia_overlay: NokiaNightPhoneOverlay | None = None

        self.title_text = arcade.Text(
            f"ВЕЧЕР СМЕНЫ {self.state.day} — ПЛАНИРОВАНИЕ НОЧИ", 30, SCREEN_HEIGHT - 36, (232, 214, 178), 14, bold=True
        )
        self.note_text = arcade.Text("", 30, SCREEN_HEIGHT - 84, (235, 220, 190), 11, width=1200, multiline=True)
        self.target_text = arcade.Text("", 30, SCREEN_HEIGHT - 145, (235, 195, 115), 12, bold=True)
        self.status_text = arcade.Text("", 30, 85, (240, 200, 115), 11, bold=True)

        self.buttons = [
            UIButton(30, SCREEN_HEIGHT - 195, 50, 34, "<", "prev_t"),
            UIButton(90, SCREEN_HEIGHT - 195, 50, 34, ">", "next_t"),
            UIButton(30, 420, 420, 46, "Открыть телефон NOKIA (Приказы следакам)", "open_nokia", bg_color=(45, 78, 52), text_color=(235, 245, 225), font_size=11),
            UIButton(30, 360, 420, 40, "Сходить на сеновал с выбранной целью", "hayloft", font_size=10),
            UIButton(30, 310, 420, 40, "Заказать ночное устранение (Псих-киллер)", "psycho_kill", bg_color=(148, 44, 36), text_color=(245, 235, 220), font_size=10),
            UIButton(500, 420, 420, 40, "Сельпо: Обменять водку на Книгу", "shop_book", font_size=10),
            UIButton(500, 370, 420, 40, "Сельпо: Обменять водку на Тушёнку", "shop_stew", font_size=10),
            UIButton(500, 320, 420, 40, "Сельпо: Обменять водку на Патроны (+2)", "shop_ammo", font_size=10),
            UIButton(SCREEN_WIDTH - 340, 24, 310, 46, "Начать ночь и симуляцию →", "start_night", bg_color=(45, 95, 62), text_color=(245, 235, 220)),
        ]

    def _current_target(self):
        if not self.living_ids:
            return None
        cid = self.living_ids[self.target_idx % len(self.living_ids)]
        return self.state.characters.get(cid)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.nokia_overlay:
            self.nokia_overlay.on_mouse_motion(x, y)
            return
        for b in self.buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.nokia_overlay:
            if self.nokia_overlay.on_mouse_press(x, y):
                self.nokia_overlay = None
            return
        for b in self.buttons:
            if b.contains(x, y):
                self._handle_action(b.action_id)
                return

    def _handle_action(self, act: str) -> None:
        target = self._current_target()
        if act == "prev_t" and self.living_ids:
            self.target_idx = (self.target_idx - 1) % len(self.living_ids)
        elif act == "next_t" and self.living_ids:
            self.target_idx = (self.target_idx + 1) % len(self.living_ids)
        elif act == "open_nokia":
            self.nokia_overlay = NokiaNightPhoneOverlay(self.state, self.ev_ctrl, SCREEN_WIDTH, SCREEN_HEIGHT)
        elif act == "shop_book":
            ok = self.ev_ctrl.buy_in_shop("Книга")
            self.status_text.text = "Куплена подарочная книга в сельпо." if ok else "Нет водки для обмена в сельпо!"
        elif act == "shop_stew":
            ok = self.ev_ctrl.buy_in_shop("Тушёнка")
            self.status_text.text = "Куплена банка тушёнки в сельпо." if ok else "Нет водки для обмена в сельпо!"
        elif act == "shop_ammo":
            ok = self.ev_ctrl.buy_in_shop("Патроны")
            self.status_text.text = "Получено +2 патрона к револьверу." if ok else "Нет водки для обмена!"
        elif act == "hayloft" and target:
            if self.state.hayloft_visited_tonight:
                self.status_text.text = "За одну ночь на два сеновала не успеешь — скоро рассвет!"
                return
            scene_text = self.ev_ctrl.go_to_hayloft(target.char_id)
            if scene_text:
                self.state.hayloft_visited_tonight = True
                self.window.show_view(
                    HayloftView(target.name, scene_text, self.loader, self.audio, lambda: self.window.show_view(self))
                )
            else:
                self.status_text.text = "Жительница ещё не готова к тайной встрече (нужно 3 успешных флирта)."
        elif act == "psycho_kill" and target:
            ok = self.ev_ctrl.hire_psycho_killer(target.char_id)
            if ok:
                self.living_ids = [c.char_id for c in get_living_residents(self.state)]
                self.status_text.text = f"Верный сообщник тайно устранил {target.name} в сумерках!"
            else:
                self.status_text.text = "В деревне нет человека, готового пойти на убийство ради вас."
        elif act == "start_night":
            self.ev_ctrl.check_anonymous_note_completion()
            self.flow_ctrl.run_night_and_next_morning()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key == arcade.key.ESCAPE and self.nokia_overlay:
            self.nokia_overlay = None

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (26, 20, 15))
        self.title_text.draw()

        note_str = self.state.active_note.text if self.state.active_note else "Сегодня анонимных записок под дверь не подбрасывали."
        self.note_text.text = note_str
        self.note_text.draw()

        t = self._current_target()
        if t:
            key_info = "Есть ключ (тихий обыск)" if t.has_key else "Нет ключа (будет взлом!)"
            self.target_text.text = f"Выбранный житель: {t.name} | {t.house_label} | {key_info}"
        self.target_text.draw()
        self.status_text.draw()

        for b in self.buttons:
            b.draw()

        if self.nokia_overlay:
            self.nokia_overlay.draw()
