import arcade
from core.entities import GameState
from ui.widgets import UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class DutyHUD:
    """Интерфейс дежурной части: кнопки тактик, выбор улик (показ/передача и шантаж), верхняя сводка"""

    def __init__(self, state: GameState):
        self.state = state
        self.hud_top = arcade.Text("", 18, SCREEN_HEIGHT - 28, (232, 214, 178), 11, bold=True)
        self.sys_toast = arcade.Text("", SCREEN_WIDTH // 2, SCREEN_HEIGHT - 64, (240, 185, 95), 11, anchor_x="center", bold=True)
        self.toast_timer = 0.0

        self.toggle_cam_btn = UIButton(
            SCREEN_WIDTH // 2 - 125, SCREEN_HEIGHT - 92, 250, 34, "▼ Осмотреть стол (S)", "toggle_cam",
            bg_color=(212, 194, 162), hover_color=(232, 216, 186), text_color=(32, 23, 15)
        )
        self.end_day_btn = UIButton(
            SCREEN_WIDTH - 205, SCREEN_HEIGHT - 44, 185, 32, "Завершить смену →", "end_day",
            bg_color=(148, 44, 36), hover_color=(175, 56, 46), text_color=(245, 235, 220)
        )
        self.shoot_btn = UIButton(
            SCREEN_WIDTH - 210, 132, 190, 40, "ВЫСТРЕЛ", "shoot",
            bg_color=(155, 34, 28), hover_color=(185, 45, 38), text_color=(245, 235, 220)
        )
        self.shoot_btn.visible = False

        self.tactic_buttons: list[UIButton] = []
        self.clue_picker_open = False
        self.clue_picker_btns: list[UIButton] = []
        self._build_tactic_buttons()

    def _build_tactic_buttons(self) -> None:
        left = (
            ("ask_self", "Расскажи о себе"),
            ("ask_h1", "Ночь: I половина"),
            ("ask_h2", "Ночь: II половина"),
            ("ask_sightings", "Ночные слухи"),
            ("bribe_vodka", "Подкуп (Водка)"),
            ("gift", "Подарить вещь"),
            ("flirt", "Флиртовать"),
        )
        right = (
            ("force", "Давить силой"),
            ("blackmail", "Шантаж уликой"),
            ("bluff", "Блефовать"),
            ("show_clue", "Показать / Отдать улику"),
            ("kpz", "Посадить в КПЗ"),
            ("next_visitor", "Следующий →"),
        )
        for i, (act, lbl) in enumerate(left):
            self.tactic_buttons.append(UIButton(20, SCREEN_HEIGHT - 130 - i * 41, 195, 34, lbl, act, font_size=10))
        for i, (act, lbl) in enumerate(right):
            bg = (45, 95, 62) if act == "next_visitor" else (212, 194, 162)
            fg = (245, 235, 220) if act == "next_visitor" else (32, 23, 15)
            self.tactic_buttons.append(UIButton(SCREEN_WIDTH - 215, SCREEN_HEIGHT - 130 - i * 41, 195, 34, lbl, act, bg_color=bg, text_color=fg, font_size=9))

    def open_clue_picker(self, mode: str = "inspect") -> bool:
        self.clue_picker_btns.clear()
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        if not found:
            self.show_toast("У вас пока нет найденных улик!")
            return False
        self.clue_picker_open = True
        for i, cl in enumerate(found[:5]):
            y = SCREEN_HEIGHT - 180 - i * 46
            t_char = self.state.characters.get(cl.target_id)
            t_name = t_char.name if t_char else cl.target_id
            if mode == "blackmail":
                self.clue_picker_btns.append(
                    UIButton(240, y, 795, 38, f"Шантажировать ({t_name}): {cl.title[:48]}", f"blackmail:{cl.clue_id}", bg_color=(155, 55, 45), text_color=(245, 235, 220), font_size=9)
                )
            else:
                self.clue_picker_btns.append(
                    UIButton(240, y, 390, 38, f"Показать ({t_name}): {cl.title[:26]}", f"show:{cl.clue_id}", font_size=9)
                )
                self.clue_picker_btns.append(
                    UIButton(645, y, 390, 38, f"Отдать: {cl.title[:32]}", f"give:{cl.clue_id}", bg_color=(195, 165, 120), font_size=9)
                )
        self.clue_picker_btns.append(
            UIButton(SCREEN_WIDTH // 2 - 90, SCREEN_HEIGHT - 180 - len(found[:5]) * 46, 180, 34, "Отмена", "cancel", bg_color=(148, 44, 36), text_color=(245, 235, 220))
        )
        return True

    def show_toast(self, text: str) -> None:
        self.sys_toast.text = text
        self.toast_timer = 3.5

    def update(self, dt: float, visitor_name: str) -> None:
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer == 0:
                self.sys_toast.text = ""
        self.hud_top.text = (
            f"СМЕНА {self.state.day}/{self.state.max_days} | В очереди: {len(self.state.call_queue)} | "
            f"Действий: {self.state.visitor_actions_left}/2 | Водка: {self.state.vodka} | Патроны: {self.state.bullets} | У окошка: {visitor_name}"
        )

    def on_mouse_motion(self, x: float, y: float, looking_at_desk: bool) -> None:
        if self.clue_picker_open:
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
            return
        self.toggle_cam_btn.on_mouse_motion(x, y)
        self.end_day_btn.on_mouse_motion(x, y)
        self.shoot_btn.on_mouse_motion(x, y)
        if not looking_at_desk:
            for b in self.tactic_buttons:
                b.on_mouse_motion(x, y)

    def draw(self, looking_at_desk: bool) -> None:
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 48, SCREEN_HEIGHT, (26, 20, 15, 240))
        arcade.draw_line(0, SCREEN_HEIGHT - 48, SCREEN_WIDTH, SCREEN_HEIGHT - 48, (135, 42, 34), 2)
        self.hud_top.draw()
        self.end_day_btn.draw()
        self.toggle_cam_btn.draw()

        if not looking_at_desk:
            for b in self.tactic_buttons:
                b.draw()
            self.shoot_btn.draw()

        if self.clue_picker_open:
            arcade.draw_lrbt_rectangle_filled(220, SCREEN_WIDTH - 220, 180, SCREEN_HEIGHT - 120, (216, 198, 166, 245))
            arcade.draw_lrbt_rectangle_outline(220, SCREEN_WIDTH - 220, 180, SCREEN_HEIGHT - 120, (46, 34, 22), 3)
            for b in self.clue_picker_btns:
                b.draw()

        if self.sys_toast.text:
            arcade.draw_lrbt_rectangle_filled(180, SCREEN_WIDTH - 180, SCREEN_HEIGHT - 122, SCREEN_HEIGHT - 96, (24, 18, 14, 230))
            self.sys_toast.draw()
