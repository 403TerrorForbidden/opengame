import arcade

from controllers.interrogation_ctrl import InterrogationController
from core.entities import GameState
from core.rules import find_contradiction_pairs_for_char
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    clip_text,
    draw_dossier_panel,
)


class DayPhoneOverlay:
    """Дневной телефон-коммутатор: жёсткий лимит до 6 свидетелей на всю дневную смену."""

    def __init__(self, state: GameState, inter_ctrl: InterrogationController, screen_w: int, screen_h: int):
        self.state = state
        self.inter_ctrl = inter_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h

        remaining = self._remaining_budget()
        self.draft_queue: list[str] = [
            cid for cid in state.call_queue
            if cid in state.characters
            and state.characters[cid].alive
            and not state.characters[cid].exiled
            and not state.characters[cid].in_kpz
        ][:remaining]
        self.warning_note = ""

        cx, cy = screen_w // 2, screen_h // 2
        self.close_btn = UIButton(
            cx + 250, cy + 256, 146, 36, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"],
            font_size=12, font_name=FONT_SANS,
        )
        self.confirm_btn = UIButton(
            cx + 56, cy - 270, 340, 44, "Утвердить и вызвать 1-го >>", "confirm",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"],
            font_size=13, font_name=FONT_SANS,
        )
        self.title_text = CrispText(
            "ТЕЛЕФОН ДЕЖУРНОГО: ВЫЗОВ СВИДЕТЕЛЕЙ НА СМЕНУ",
            cx - 396, cy + 274, PALETTE["red_dim"], 14, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.budget_text = CrispText(
            "", cx + 56, cy + 232, PALETTE["red_dim"], 13, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.queue_text = CrispText(
            "", cx + 56, cy + 206, PALETTE["ink"], 13, width=340, multiline=True,
            anchor_y="top", bold=True, font_name=FONT_BODY,
        )
        self.char_btns: list[UIButton] = []
        self.rebuild()

    def _remaining_budget(self) -> int:
        used = max(0, int(getattr(self.state, "calls_used_today", 0)))
        return max(0, 6 - used)

    def rebuild(self) -> None:
        self.char_btns.clear()
        remaining = self._remaining_budget()
        if len(self.draft_queue) > remaining:
            self.draft_queue = self.draft_queue[:remaining]

        inc_visitors = {inc.visitor_id for inc in self.state.daily_incidents if not inc.resolved}
        avail = [c for c in self.state.characters.values() if c.alive and not c.exiled and not c.in_kpz]
        cx, cy = self.screen_w // 2, self.screen_h // 2

        for idx, c in enumerate(avail[:11]):
            y = cy + 206 - idx * 42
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
            can_add = in_q or (len(self.draft_queue) < remaining)
            self.char_btns.append(
                UIButton(
                    cx - 396, y, 430, 35,
                    clip_text(f"{num_str}{c.name}{tag_s}", 38), f"toggle:{c.char_id}",
                    bg_color=bg, font_size=12, font_name=FONT_SANS, align_left=True, enabled=can_add,
                )
            )

        used_today = min(6, max(0, int(getattr(self.state, "calls_used_today", 0))))
        self.budget_text.text = f"ОСТАЛОСЬ ВЫЗОВОВ: {remaining}/6 (ВЫЗВАНО: {used_today})"

        if remaining <= 0:
            self.queue_text.text = (
                "Лимит вызовов на сегодня (6/6) полностью исчерпан.\n\n"
                "Больше свидетелей в эту смену вызвать нельзя — завершите смену и переходите к вечеру."
            )
            self.confirm_btn.set_label("Лимит вызовов (6/6) исчерпан")
            self.confirm_btn.set_enabled(False)
        elif self.draft_queue:
            lines = [
                f"{i + 1}. {self.state.characters[cid].name}"
                for i, cid in enumerate(self.draft_queue)
                if cid in self.state.characters
            ]
            note = f"\n\n{self.warning_note}" if self.warning_note else ""
            self.queue_text.text = f"ОЧЕРЕДЬ (до {remaining} вызов.):\n\n" + "\n".join(lines) + note
            self.confirm_btn.set_label(
                "Утвердить и вызвать 1-го >>" if not self.inter_ctrl.current_visitor else "Утвердить очередь вызовов"
            )
            self.confirm_btn.set_enabled(True)
        else:
            self.queue_text.text = f"Выберите до {remaining} свидетелей слева.\n\nПовторно набирать сверх 6 в день нельзя."
            self.confirm_btn.set_label("Очистить очередь вызовов")
            self.confirm_btn.set_enabled(True)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.confirm_btn.on_mouse_motion(x, y)
        for b in self.char_btns:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> str:
        if self.close_btn.contains(x, y):
            return "close"
        if self.confirm_btn.contains(x, y):
            if self._remaining_budget() <= 0:
                return "close"
            self.inter_ctrl.set_daily_call_queue(self.draft_queue)
            if not self.inter_ctrl.current_visitor and self.draft_queue:
                self.inter_ctrl.call_next_in_queue()
            return "close_and_raise"
        for b in self.char_btns:
            if b.contains(x, y):
                _, cid = b.action_id.split(":", 1)
                self.warning_note = ""
                remaining = self._remaining_budget()
                if cid in self.draft_queue:
                    self.draft_queue.remove(cid)
                elif len(self.draft_queue) < remaining:
                    self.draft_queue.append(cid)
                else:
                    self.warning_note = f"Достигнут дневной предел ({remaining} ост.)!"
                self.rebuild()
                return "stay"
        return "stay"

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (12, 10, 8, 182))
        cx, cy = self.screen_w // 2, self.screen_h // 2
        draw_dossier_panel(cx - 420, cy - 305, 840, 610, title_bar=True)
        self.title_text.draw()
        self.budget_text.draw()
        self.queue_text.draw()
        self.close_btn.draw()
        self.confirm_btn.draw()
        for b in self.char_btns:
            b.draw()
