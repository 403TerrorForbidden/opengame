import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from ui.widgets import (
    FONT_CONDENSED,
    FONT_SANS,
    PALETTE,
    UIButton,
)

class RadioSwitchboardOverlay:
    """Радиостанция «Лён-В» / Полевой коммутатор 1986 года."""

    def __init__(self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.agent_id = "veteran"
        self.half = 1
        self.action = "tail"
        self.lethal = False

        cx, cy = screen_w // 2, screen_h // 2
        self.lcd_header = arcade.Text(
            "РАДИОСТАНЦИЯ «ЛЁН-В» // КАНАЛ ОПЕРАТИВНОЙ ГРУППЫ (1986)",
            cx, cy + 205, PALETTE["amber_dial"], 12, anchor_x="center", bold=True, font_name=FONT_CONDENSED
        )
        self.status_lbl = arcade.Text(
            "Задайте позывной, половину ночи, задачу и цель:",
            cx, cy + 168, PALETTE["paper"], 11, anchor_x="center", bold=True, font_name=FONT_SANS
        )

        sw_bg = (58, 72, 52)
        sw_hov = (74, 92, 66)
        sw_fg = PALETTE["paper"]

        self.top_btns = [
            UIButton(cx - 220, cy + 112, 210, 35, "Позывной: Ветеран", "toggle_agent", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=11, font_name=FONT_SANS),
            UIButton(cx + 10, cy + 112, 210, 35, "Смена: I пол. ночи", "toggle_half", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=11, font_name=FONT_SANS),
            UIButton(cx - 220, cy + 70, 210, 35, "Задача: Слежка", "toggle_act", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=11, font_name=FONT_SANS),
            UIButton(cx + 10, cy + 70, 210, 35, "Огонь при угрозе: НЕТ", "toggle_lethal", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=11, font_name=FONT_SANS),
            UIButton(cx - 105, cy - 268, 210, 40, "Отбой связи (ESC)", "close", bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS),
        ]
        self.target_btns: list[UIButton] = []
        living = [c for c in self.state.characters.values() if c.alive and not c.exiled]
        for idx, c in enumerate(living):
            col = idx % 2
            row = idx // 2
            bx = cx - 220 + col * 230
            by = cy + 20 - row * 40
            self.target_btns.append(
                UIButton(bx, by, 210, 34, c.name, f"send:{c.char_id}", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"], font_size=11, font_name=FONT_SANS)
            )

    def on_mouse_motion(self, x: float, y: float) -> None:
        for b in self.top_btns:
            b.on_mouse_motion(x, y)
        for b in self.target_btns:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> bool:
        for b in self.top_btns:
            if not b.contains(x, y):
                continue
            if b.action_id == "close":
                return True
            if b.action_id == "toggle_agent":
                self.agent_id = "rookie" if self.agent_id == "veteran" else "veteran"
                b.set_label("Позывной: Новичок" if self.agent_id == "rookie" else "Позывной: Ветеран")
            elif b.action_id == "toggle_half":
                self.half = 2 if self.half == 1 else 1
                b.set_label(f"Смена: {'II' if self.half == 2 else 'I'} пол. ночи")
            elif b.action_id == "toggle_act":
                self.action = "search" if self.action == "tail" else "tail"
                b.set_label("Задача: Обыск избы" if self.action == "search" else "Задача: Слежка")
            elif b.action_id == "toggle_lethal":
                self.lethal = not self.lethal
                b.set_label(f"Огонь при угрозе: {'ДА' if self.lethal else 'НЕТ'}")
            return False

        for b in self.target_btns:
            if b.contains(x, y):
                _, cid = b.action_id.split(":", 1)
                ok = self.desk_ctrl.set_detective_order(self.agent_id, self.half, self.action, cid, self.lethal)
                if ok:
                    t_name = self.state.characters[cid].name
                    callsign = "ВЕТЕРАН" if self.agent_id == "veteran" else "СТАЖЁР"
                    self.status_lbl.text = f"ПРИНЯТО ({callsign}): {t_name} ({self.half}-я пол.)"
                else:
                    self.status_lbl.text = "КАНАЛ МОЛЧИТ: этот оперативник выбыл из строя!"
                return False
        return False

    def draw(self) -> None:
        cx, cy = self.screen_w // 2, self.screen_h // 2
        arcade.draw_lrbt_rectangle_filled(cx - 260, cx + 260, cy - 285, cy + 250, PALETTE["bakelite"])
        arcade.draw_lrbt_rectangle_outline(cx - 260, cx + 260, cy - 285, cy + 250, PALETTE["ink"], 4)
        arcade.draw_lrbt_rectangle_filled(cx - 235, cx + 235, cy + 154, cy + 230, (28, 24, 18))
        arcade.draw_lrbt_rectangle_outline(cx - 235, cx + 235, cy + 154, cy + 230, PALETTE["amber_dial"], 2)

        self.lcd_header.draw()
        self.status_lbl.draw()
        for b in self.top_btns:
            b.draw()
        for b in self.target_btns:
            b.draw()
