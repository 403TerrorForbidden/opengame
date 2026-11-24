import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from ui.widgets import (
    FONT_HEADER,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    clip_text,
)


class RadioSwitchboardOverlay:
    """Радиостанция «Лён-В» / Полевой коммутатор 1986 года (1 ночной наряд на оперативника)."""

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
        self.lcd_header = CrispText(
            "РАДИОСТАНЦИЯ «ЛЁН-В» // 1 НАРЯД НА ОПЕРАТИВНИКА ЗА НОЧЬ",
            cx, cy + 224, PALETTE["amber_dial"], 13, anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.status_lbl = CrispText(
            "Выберите позывной, половину ночи (I или II), задачу и цель:",
            cx, cy + 194, PALETTE["paper"], 12, anchor_x="center", bold=True, font_name=FONT_SANS,
        )
        self.orders_lbl = CrispText(
            "", cx, cy + 162, PALETTE["paper_dark"], 12, anchor_x="center", font_name=FONT_SANS,
        )

        sw_bg = (58, 72, 52)
        sw_hov = (74, 92, 66)
        sw_fg = PALETTE["paper"]

        self.top_btns = [
            UIButton(cx - 252, cy + 106, 244, 36, "Позывной: Ветеран", "toggle_agent", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=12, font_name=FONT_SANS),
            UIButton(cx + 8, cy + 106, 244, 36, "Смена: I пол. ночи", "toggle_half", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=12, font_name=FONT_SANS),
            UIButton(cx - 252, cy + 64, 244, 36, "Задача: Слежка", "toggle_act", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=12, font_name=FONT_SANS),
            UIButton(cx + 8, cy + 64, 244, 36, "Огонь при угрозе: НЕТ", "toggle_lethal", bg_color=sw_bg, hover_color=sw_hov, text_color=sw_fg, font_size=12, font_name=FONT_SANS),
            UIButton(cx - 115, cy - 278, 230, 40, "Отбой связи (ESC)", "close", bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS),
        ]
        self.target_btns: list[UIButton] = []
        living = [c for c in self.state.characters.values() if c.alive and not c.exiled]
        for idx, c in enumerate(living):
            col = idx % 2
            row = idx // 2
            bx = cx - 252 + col * 260
            by = cy + 14 - row * 40
            self.target_btns.append(
                UIButton(bx, by, 244, 34, c.name, f"send:{c.char_id}", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"], font_size=12, font_name=FONT_SANS)
            )
        self._refresh_orders_summary()

    def _refresh_orders_summary(self) -> None:
        chunks = []
        for aid, short_name in (("veteran", "Вет."), ("rookie", "Стаж.")):
            ag = self.state.detectives.get(aid)
            if not ag or not ag.alive:
                chunks.append(f"{short_name}: выбыл")
                continue
            assigned = None
            for h in (1, 2):
                o = ag.orders.get(h)
                if o and o.get("target_id") in self.state.characters:
                    t_name = self.state.characters[o["target_id"]].name.split()[0]
                    act = "Об" if o["action"] == "search" else "Сл"
                    roman = "I" if h == 1 else "II"
                    assigned = f"{short_name}: {roman} пол. {act}({t_name})"
                    break
            chunks.append(assigned or f"{short_name}: без наряда")
        self.orders_lbl.text = clip_text("  |  ".join(chunks), 66)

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
                b.set_label("Позывной: Стажёр" if self.agent_id == "rookie" else "Позывной: Ветеран")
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
                    roman = "I" if self.half == 1 else "II"
                    self.status_lbl.text = clip_text(f"НАРЯД ({callsign}): {t_name} ({roman} пол. ночи)", 56)
                    self._refresh_orders_summary()
                else:
                    self.status_lbl.text = "КАНАЛ МОЛЧИТ: этот оперативник выбыл из строя!"
                return False
        return False

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 185))
        cx, cy = self.screen_w // 2, self.screen_h // 2
        arcade.draw_lrbt_rectangle_filled(cx - 285, cx + 285, cy - 295, cy + 265, PALETTE["bakelite"])
        arcade.draw_lrbt_rectangle_outline(cx - 285, cx + 285, cy - 295, cy + 265, PALETTE["ink"], 4)
        arcade.draw_lrbt_rectangle_filled(cx - 260, cx + 260, cy + 148, cy + 246, (28, 24, 18))
        arcade.draw_lrbt_rectangle_outline(cx - 260, cx + 260, cy + 148, cy + 246, PALETTE["amber_dial"], 2)

        self.lcd_header.draw()
        self.status_lbl.draw()
        self.orders_lbl.draw()
        for b in self.top_btns:
            b.draw()
        for b in self.target_btns:
            b.draw()
