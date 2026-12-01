import math

import arcade

from controllers.interrogation_ctrl import InterrogationController
from core.entities import GameState
from core.rules import find_contradiction_pairs_for_char
from data.config_loader import get_game_config, get_ui_layout_section
from ui.crisp_text import warm_objects
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
    draw_bakelite_casing,
    draw_dossier_panel,
    draw_paper_slip,
)


class DayPhoneOverlay:
    """Телефон-коммутатор дежурного «Пост-1»: штекерный планшет абонентов, дисковый ТА-68 и талон вызова."""

    def __init__(
        self, state: GameState, inter_ctrl: InterrogationController, screen_w: int, screen_h: int
    ):
        self.state = state
        self.inter_ctrl = inter_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.tooltip = HoverTooltip(screen_w, screen_h)

        bal = get_game_config().get("balance", {})
        self.daily_call_limit = int(bal.get("daily_call_limit", 6))
        self.lay = get_ui_layout_section("phone_overlay")

        remaining = self._remaining_budget()
        self.draft_queue: list[str] = [
            cid
            for cid in state.call_queue
            if cid in state.characters
            and state.characters[cid].alive
            and not state.characters[cid].exiled
            and not state.characters[cid].in_kpz
        ][:remaining]
        self.warning_note = ""

        cx, cy = screen_w // 2, screen_h // 2
        c_off = self.lay.get("close_btn_offset", [250, 256, 146, 36])
        ok_off = self.lay.get("confirm_btn_offset", [56, -270, 340, 44])
        self.close_btn = UIButton(
            cx + int(c_off[0]),
            cy + int(c_off[1]),
            int(c_off[2]),
            int(c_off[3]),
            "Отбой (ESC)",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.confirm_btn = UIButton(
            cx + int(ok_off[0]),
            cy + int(ok_off[1]),
            int(ok_off[2]),
            int(ok_off[3]),
            "Утвердить и вызвать 1-го >>",
            "confirm",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self.title_text = CrispText(
            "КОММУТАТОР «ПОСТ-1» // ВЫЗОВ СВИДЕТЕЛЕЙ НА СМЕНУ",
            cx - 396,
            cy + 274,
            PALETTE["amber_dial"],
            14,
            width=630,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.budget_text = CrispText(
            "",
            cx + 68,
            cy + 228,
            PALETTE["vfd_green"],
            13,
            width=316,
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.queue_text = CrispText(
            "",
            cx + 72,
            cy + 88,
            PALETTE["ink"],
            13,
            width=308,
            multiline=True,
            max_lines=11,
            anchor_y="top",
            bold=True,
            font_name=FONT_BODY,
        )
        self.char_btns: list[TypewriterActionItem] = []
        self._jack_coords: list[tuple[int, int, bool]] = []
        self.rebuild()

    def _remaining_budget(self) -> int:
        used = max(0, int(getattr(self.state, "calls_used_today", 0)))
        return max(0, self.daily_call_limit - used)

    def rebuild(self) -> None:
        self.char_btns.clear()
        self._jack_coords.clear()
        remaining = self._remaining_budget()
        if len(self.draft_queue) > remaining:
            self.draft_queue = self.draft_queue[:remaining]

        inc_visitors = {inc.visitor_id for inc in self.state.daily_incidents if not inc.resolved}
        night_day = max(0, self.state.day - 1)
        questioned_ids = {f.speaker_id for f in self.state.facts if f.day == night_day} | {
            c.char_id
            for c in self.state.characters.values()
            if c.last_quip_day == self.state.day
            or c.last_soul_talk_day == self.state.day
            or c.intimidated_day == self.state.day
        }
        avail = [
            c for c in self.state.characters.values() if c.alive and not c.exiled and not c.in_kpz
        ]
        cx, cy = self.screen_w // 2, self.screen_h // 2

        list_off = self.lay.get("list_offset", [-358, 196, 388, 32])
        list_step = int(self.lay.get("list_step", 42))
        lx = cx + int(list_off[0])
        ly0 = cy + int(list_off[1])
        lw = int(list_off[2])
        lh = int(list_off[3])

        for idx, c in enumerate(avail[:11]):
            y = ly0 - idx * list_step
            in_q = c.char_id in self.draft_queue
            num_str = f"[{self.draft_queue.index(c.char_id) + 1}] " if in_q else f"{idx + 1:02d}. "
            tags = []
            if c.char_id in inc_visitors:
                tags.append("ЗАЯВЛ.")
            if c.char_id in questioned_ids:
                tags.append("ОПР.")
            if c.intimidated_by_cult:
                tags.append("ЗАПУГАН")
            elif find_contradiction_pairs_for_char(self.state.facts, c.char_id):
                tags.append("НЕСТЫК.")
            elif c.cleared_by_alibi:
                tags.append("ЧИСТ")
            tag_s = f"[{'|'.join(tags)}]" if tags else ""
            can_add = in_q or (len(self.draft_queue) < remaining)
            self._jack_coords.append((lx - 26, y + lh // 2, in_q))
            tip = f"{c.name} — {c.profession}" + (f" {tag_s}" if tag_s else "")
            self.char_btns.append(
                TypewriterActionItem(
                    lx,
                    y,
                    lw,
                    lh,
                    f"{num_str}{c.name}",
                    f"toggle:{c.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=in_q,
                    badge=tag_s,
                    selected=in_q,
                    enabled=can_add,
                    tooltip_text=tip,
                )
            )

        cap = self.daily_call_limit
        used_today = min(cap, max(0, int(getattr(self.state, "calls_used_today", 0))))
        self.budget_text.text = f"ЛИМИТ СМЕНЫ: {remaining}/{cap} (ЗВОНКОВ: {used_today})"

        if remaining <= 0:
            self.queue_text.text = (
                f"Лимит вызовов на сегодня ({cap}/{cap}) полностью исчерпан.\n\n"
                "Больше свидетелей в эту смену вызвать нельзя — завершите смену и переходите к вечеру."
            )
            self.confirm_btn.set_label(f"Лимит вызовов ({cap}/{cap}) исчерпан")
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
                "Утвердить и вызвать 1-го >>"
                if not self.inter_ctrl.current_visitor
                else "Утвердить очередь вызовов"
            )
            self.confirm_btn.set_enabled(True)
        else:
            self.queue_text.text = f"Вставьте штекер до {remaining} жит. слева.\n\nСверх {cap} вызовов в смену линия не пропустит."
            self.confirm_btn.set_label("Очистить очередь вызовов")
            self.confirm_btn.set_enabled(True)

        warm_objects(self, budget_ms=14.0)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.confirm_btn.on_mouse_motion(x, y)
        for b in self.char_btns:
            b.on_mouse_motion(x, y)
        cx, cy = self.screen_w // 2, self.screen_h // 2
        extras = [
            (self.budget_text, (cx + 56, cy + 210, cx + 396, cy + 246)),
            (self.queue_text, (cx + 56, cy - 216, cx + 396, cy + 100)),
        ]
        self.tooltip.update_from_items(
            [self.close_btn, self.confirm_btn, *self.char_btns], x, y, extra_texts=extras
        )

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

    def _draw_rotary_dial(self, dcx: int, dcy: int) -> None:
        """Дисковый номеронабиратель советского телефонного аппарата ТА-68."""
        arcade.draw_circle_filled(dcx, dcy, 44, (24, 21, 18))
        arcade.draw_circle_outline(dcx, dcy, 44, PALETTE["gold"], 2)
        arcade.draw_circle_outline(dcx, dcy, 20, PALETTE["slate_border"], 1)
        for idx in range(10):
            ang = math.radians(-50 + idx * 27)
            hx = dcx + round(31 * math.cos(ang))
            hy = dcy + round(31 * math.sin(ang))
            arcade.draw_circle_filled(hx, hy, 5, (210, 202, 182))
            arcade.draw_circle_outline(hx, hy, 5, PALETTE["ink"], 1)
        arcade.draw_line(dcx + 16, dcy - 18, dcx + 38, dcy - 32, PALETTE["gold"], 3)

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 188))
        cx, cy = self.screen_w // 2, self.screen_h // 2
        draw_bakelite_casing(cx - 426, cy - 308, 852, 616, screen_h=44)

        arcade.draw_lrbt_rectangle_filled(cx - 404, cx + 42, cy - 270, cy + 240, (30, 26, 22))
        arcade.draw_lrbt_rectangle_outline(
            cx - 404, cx + 42, cy - 270, cy + 240, PALETTE["gold"], 1
        )
        draw_dossier_panel(cx - 364, cy - 262, 398, 494, title_bar=False, ruled=True)
        for jx, jy, plugged in self._jack_coords:
            arcade.draw_circle_filled(jx, jy, 8, (22, 18, 14))
            arcade.draw_circle_outline(jx, jy, 8, PALETTE["gold"], 1)
            if plugged:
                arcade.draw_circle_filled(jx, jy, 4, PALETTE["amber_dial"])

        arcade.draw_lrbt_rectangle_filled(cx + 56, cx + 396, cy + 210, cy + 246, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(
            cx + 56, cx + 396, cy + 210, cy + 246, PALETTE["amber_dial"], 1
        )
        self._draw_rotary_dial(cx + 226, cy + 154)
        draw_paper_slip(cx + 56, cy - 216, 340, 316, title_bar=False)

        self.title_text.draw()
        self.budget_text.draw()
        self.queue_text.draw()
        self.close_btn.draw()
        self.confirm_btn.draw()
        for b in self.char_btns:
            b.draw()
        self.tooltip.draw()
