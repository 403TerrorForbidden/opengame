import arcade

from controllers.interrogation_ctrl import InterrogationController
from core.entities import GameState
from core.rules import find_contradiction_pairs_for_char
from ui.widgets import (
    FONT_BODY,
    FONT_CONDENSED,
    FONT_SANS,
    PALETTE,
    UIButton,
    draw_dossier_panel,
)

class DayPhoneOverlay:
    """Дневной телефон-коммутатор: выбор до 6 свидетелей на смену с метками статуса и заявлений."""

    def __init__(self, state: GameState, inter_ctrl: InterrogationController, screen_w: int, screen_h: int):
        self.state = state
        self.inter_ctrl = inter_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.draft_queue: list[str] = list(state.call_queue)

        self.close_btn = UIButton(
            screen_w // 2 + 230, screen_h - 92, 145, 36, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.confirm_btn = UIButton(
            screen_w // 2 + 50, 82, 325, 44, "Утвердить и вызвать 1-го >>", "confirm",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.title_text = arcade.Text(
            "ТЕЛЕФОН ДЕЖУРНОГО: НАЗНАЧИТЬ ДО 6 СВИДЕТЕЛЕЙ НА ДЕНЬ",
            screen_w // 2 - 375, screen_h - 82, PALETTE["red_dim"], 13, bold=True, font_name=FONT_CONDENSED
        )
        self.queue_text = arcade.Text("", screen_w // 2 + 55, screen_h - 140, PALETTE["ink"], 13, width=320, multiline=True, anchor_y="top", bold=True, font_name=FONT_BODY)
        self.char_btns: list[UIButton] = []
        self.rebuild()

    def rebuild(self) -> None:
        self.char_btns.clear()
        inc_visitors = {inc.visitor_id for inc in self.state.daily_incidents if not inc.resolved}
        avail = [c for c in self.state.characters.values() if c.alive and not c.exiled and not c.in_kpz]
        for idx, c in enumerate(avail):
            y = self.screen_h - 148 - idx * 43
            in_q = c.char_id in self.draft_queue
            num_str = f"[{self.draft_queue.index(c.char_id) + 1}] " if in_q else "+ "
            tags = []
            if c.char_id in inc_visitors:
                tags.append("ЗАЯВЛ.")
            if c.intimidated_by_cult:
                tags.append("ЗАПУГАН")
            elif find_contradiction_pairs_for_char(self.state.facts, c.char_id):
                tags.append("НЕСТЫК.")
            elif c.cleared_by_alibi:
                tags.append("ЧИСТ")
            tag_s = f" [{' | '.join(tags)}]" if tags else ""
            bg = PALETTE["gold"] if in_q else PALETTE["paper_dark"]
            self.char_btns.append(
                UIButton(
                    self.screen_w // 2 - 375, y, 420, 36,
                    f"{num_str}{c.name}{tag_s}", f"toggle:{c.char_id}",
                    bg_color=bg, font_size=11, font_name=FONT_SANS, align_left=True,
                )
            )

        if self.draft_queue:
            lines = [f"{i + 1}. {self.state.characters[cid].name}" for i, cid in enumerate(self.draft_queue)]
            self.queue_text.text = "ПОРЯДОК ВЫЗОВА (до 6):\n\n" + "\n".join(lines)
        else:
            self.queue_text.text = "Список пуст.\nВыберите до 6 жителей слева."

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.confirm_btn.on_mouse_motion(x, y)
        for b in self.char_btns:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> str:
        if self.close_btn.contains(x, y):
            return "close"
        if self.confirm_btn.contains(x, y):
            self.inter_ctrl.set_daily_call_queue(self.draft_queue)
            if not self.inter_ctrl.current_visitor:
                self.inter_ctrl.call_next_in_queue()
            return "close_and_raise"
        for b in self.char_btns:
            if b.contains(x, y):
                _, cid = b.action_id.split(":", 1)
                if cid in self.draft_queue:
                    self.draft_queue.remove(cid)
                elif len(self.draft_queue) < 6:
                    self.draft_queue.append(cid)
                self.rebuild()
                return "stay"
        return "stay"

    def draw(self) -> None:
        cx, cy = self.screen_w // 2, self.screen_h // 2
        draw_dossier_panel(cx - 400, cy - 300, 800, 610, title_bar=True)
        self.title_text.draw()
        self.queue_text.draw()
        self.close_btn.draw()
        self.confirm_btn.draw()
        for b in self.char_btns:
            b.draw()
