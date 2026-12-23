"""Коммутатор дежурного «Пост-1» (ТА-68) в духе Papers, Please: штекеры, диск и талон вызова.

Без сеток карточек, без кнопок-крестиков, без сокращений и без спойлеров нестыковок.
"""

from __future__ import annotations

import math

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from controllers.interrogation_ctrl import InterrogationController
from core.entities import GameState
from data.config_loader import get_game_config
from ui.crisp_text import warm_objects
from ui.layout import Rect, centered_rect, inset, split_h, split_v
from ui.presenters.planning_vm import PhoneResidentVM, build_phone_residents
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
    draw_hairline,
    draw_paper_slip,
)


class DayPhoneOverlay:
    """Телефон-коммутатор «Пост-1»: гнёзда со штекерами, дисковый ТА-68 и отрывной талон."""

    def __init__(
        self,
        state: GameState,
        inter_ctrl: InterrogationController,
        screen_w: int,
        screen_h: int,
        loader=None,
    ):
        self.state = state
        self.inter_ctrl = inter_ctrl
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.loader = loader
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)

        bal = get_game_config().get("balance", {})
        self.daily_call_limit = int(bal.get("daily_call_limit", 6))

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

        # Единая геометрия бакелитового корпуса без ручных magic-чисел
        self.casing_rect: Rect = centered_rect(
            self.screen_w, self.screen_h, 940, 624, margin_x=28, margin_y=28
        )
        inner = inset(self.casing_rect, left=22, right=22, top=18, bottom=20)
        hdr_r, body_r = split_v(inner, [40, -1], gap=14)
        self._hdr_rect = hdr_r

        # Шапка: латунная табличка + кнопка «Отбой»
        title_r, close_r = split_h(hdr_r, [-1, 128], gap=12)
        self.title_text = CrispText(
            "КОММУТАТОР «ПОСТ-1»  ·  ВЫЗОВ СВИДЕТЕЛЕЙ",
            title_r.x + 8,
            title_r.cy,
            PALETTE["amber_dial"],
            14,
            width=max(200, int(title_r.w - 16)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.close_btn = UIButton(
            close_r.x,
            close_r.y + 2,
            close_r.w,
            close_r.h - 4,
            "Отбой",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
            tooltip_text="Закрыть коммутатор (клавиша Esc)",
        )

        # Тело: слева штекерный планшет (57%), справа ВФД + диск ТА-68 + талон вызова (43%)
        left_r, right_r = split_h(body_r, [-57, -43], gap=20)
        self._left_panel = left_r
        self._jack_col_w = 42
        self._sheet_rect = Rect(left_r.x + self._jack_col_w, left_r.y + 8, left_r.w - self._jack_col_w - 8, left_r.h - 16)

        vfd_r, dial_r, slip_r, btn_r = split_v(right_r, [40, 120, -1, 44], gap=12)
        self._vfd_rect = vfd_r
        self._dial_rect = dial_r
        self._slip_rect = slip_r
        self._confirm_rect = btn_r

        self.budget_text = CrispText(
            "",
            vfd_r.cx,
            vfd_r.cy,
            PALETTE["vfd_green"],
            12,
            width=max(120, int(vfd_r.w - 20)),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.dial_plate_txt = CrispText(
            "ТА-68",
            dial_r.cx,
            dial_r.cy,
            PALETTE["amber_dial"],
            10,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.dial_note_txt = CrispText(
            "Нажмите на строку\nили гнездо слева,\nчтобы вставить штекер",
            dial_r.x + 122,
            dial_r.cy,
            PALETTE["paper_dark"],
            11,
            width=max(90, int(dial_r.w - 126)),
            multiline=True,
            max_lines=4,
            anchor_y="center",
            font_name=FONT_BODY,
        )
        self.dir_title = CrispText(
            "Справочник жителей",
            self._sheet_rect.x + 14,
            self._sheet_rect.top - 18,
            PALETTE["red_dim"],
            12,
            width=max(120, int(self._sheet_rect.w - 28)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.slip_title = CrispText(
            "Талон вызова",
            slip_r.x + 14,
            slip_r.top - 17,
            PALETTE["red_dim"],
            12,
            width=max(120, int(slip_r.w - 28)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.slip_hint = CrispText(
            "",
            slip_r.x + 14,
            slip_r.top - 46,
            PALETTE["ink_soft"],
            12,
            width=max(120, int(slip_r.w - 28)),
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.slip_foot = CrispText(
            "",
            slip_r.x + 14,
            slip_r.y + 16,
            PALETTE["ink_muted"],
            10,
            width=max(120, int(slip_r.w - 28)),
            anchor_y="bottom",
            font_name=FONT_BODY,
        )
        self.confirm_btn = UIButton(
            btn_r.x,
            btn_r.y,
            btn_r.w,
            btn_r.h,
            "Вызвать свидетелей",
            "confirm",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )

        # Совместимые поля
        self.queue_text = self.slip_hint
        self.char_btns: list[TypewriterActionItem] = []
        self.queue_rows: list[TypewriterActionItem] = []
        self._jack_coords: list[tuple[str, int, int, bool, int]] = []
        self._residents: list[PhoneResidentVM] = []
        self._dial_digits = [
            CrispText(
                str((i + 1) % 10),
                0,
                0,
                PALETTE["ink"],
                8,
                anchor_x="center",
                anchor_y="center",
                bold=True,
                font_name=FONT_MONO,
            )
            for i in range(10)
        ]
        self.rebuild()

    def _remaining_budget(self) -> int:
        used = max(0, int(getattr(self.state, "calls_used_today", 0)))
        return max(0, self.daily_call_limit - used)

    def _badge_color(self, vm: PhoneResidentVM) -> tuple[int, int, int]:
        if vm.has_incident:
            return PALETTE["warn_amber"]
        if vm.intimidated:
            return PALETTE["stamp_red"]
        if vm.cleared:
            return PALETTE["ok_green"]
        return PALETTE["ink_muted"]

    def _toggle_char(self, cid: str) -> None:
        self.warning_note = ""
        remaining = self._remaining_budget()
        if cid in self.draft_queue:
            self.draft_queue.remove(cid)
        elif len(self.draft_queue) < remaining:
            self.draft_queue.append(cid)
        else:
            self.warning_note = f"На эту смену больше {remaining} вызовов не помещается."
        self.rebuild()

    def rebuild(self) -> None:
        self.char_btns.clear()
        self.queue_rows.clear()
        self._jack_coords.clear()

        remaining = self._remaining_budget()
        if len(self.draft_queue) > remaining:
            self.draft_queue = self.draft_queue[:remaining]

        self._residents = build_phone_residents(self.state, self.draft_queue)
        sr = self._sheet_rect
        list_top = sr.top - 42
        list_bot = sr.y + 12
        avail_h = max(120.0, list_top - list_bot)
        count = max(1, min(11, len(self._residents)))
        row_step = min(40.0, avail_h / max(11, count))
        row_h = max(28.0, row_step - 2.0)

        for idx, vm in enumerate(self._residents[:11]):
            ry = list_top - (idx + 1) * row_step
            can_add = vm.in_queue or (len(self.draft_queue) < remaining)
            prefix = f"{vm.queue_pos}. " if vm.in_queue else ""
            tip = f"{vm.name} — {vm.profession}"
            if vm.badge_text:
                tip += f" ({vm.badge_text})"

            self._jack_coords.append(
                (
                    vm.char_id,
                    round(self._left_panel.x + self._jack_col_w * 0.5),
                    round(ry + row_h * 0.5),
                    vm.in_queue,
                    vm.queue_pos,
                )
            )
            self.char_btns.append(
                TypewriterActionItem(
                    sr.x + 6,
                    ry,
                    sr.w - 12,
                    row_h,
                    f"{prefix}{vm.name}",
                    f"toggle:{vm.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=vm.in_queue,
                    badge=vm.badge_text,
                    badge_color=self._badge_color(vm),
                    selected=vm.in_queue,
                    enabled=can_add,
                    tooltip_text=tip,
                    flat_row=True,
                )
            )

        # Бумажный талон вызова справа: клик по строке сразу снимает жителя (никаких крестиков!)
        cap = self.daily_call_limit
        self.budget_text.text = f"Осталось звонков: {remaining} из {cap}"

        sl = self._slip_rect
        q_top = sl.top - 40
        q_bot = sl.y + 38
        q_step = min(34.0, max(24.0, (q_top - q_bot) / max(1, min(6, max(1, len(self.draft_queue))))))
        for i, cid in enumerate(self.draft_queue[:6]):
            ch = self.state.characters.get(cid)
            if not ch:
                continue
            qy = q_top - (i + 1) * q_step
            self.queue_rows.append(
                TypewriterActionItem(
                    sl.x + 8,
                    qy,
                    sl.w - 16,
                    max(22.0, q_step - 2.0),
                    f"{i + 1}. {ch.name}",
                    f"remove:{cid}",
                    font_size=12,
                    font_name=FONT_BODY,
                    bold=True,
                    badge="Убрать",
                    badge_color=PALETTE["ink_muted"],
                    tooltip_text="Нажмите, чтобы вычеркнуть из очереди вызова",
                    flat_row=True,
                )
            )

        if remaining <= 0:
            self.slip_hint.text = (
                f"Дневной предел вызовов ({cap} из {cap}) полностью исчерпан.\n\n"
                "Завершите смену и переходите к вечернему дежурству."
            )
            self.slip_foot.text = ""
            self.confirm_btn.set_label("Лимит звонков исчерпан")
            self.confirm_btn.set_enabled(False)
        elif self.draft_queue:
            self.slip_hint.text = ""
            self.slip_foot.text = self.warning_note or "Нажмите на строку выше, чтобы вычеркнуть."
            self.confirm_btn.set_label(
                "Вызвать первого свидетеля"
                if not self.inter_ctrl.current_visitor
                else "Утвердить очередь вызовов"
            )
            self.confirm_btn.set_enabled(True)
        else:
            self.slip_hint.text = (
                f"Очередь пуста.\n\nВыберите до {remaining} человек слева — "
                "в гнезде загорится лампа и появится запись в талоне."
            )
            self.slip_foot.text = ""
            self.confirm_btn.set_label("Очистить очередь")
            self.confirm_btn.set_enabled(True)

        warm_objects(self, budget_ms=14.0)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.confirm_btn.on_mouse_motion(x, y)
        for b in self.char_btns:
            b.on_mouse_motion(x, y)
        for q in self.queue_rows:
            q.on_mouse_motion(x, y)
        self.tooltip.update_from_items(
            [self.close_btn, self.confirm_btn, *self.char_btns, *self.queue_rows], x, y
        )

    def on_mouse_press(self, x: float, y: float) -> str:
        if not self.casing_rect.contains(x, y):
            return "close"
        if self.close_btn.contains(x, y):
            return "close"
        if self.confirm_btn.contains(x, y):
            if self._remaining_budget() <= 0:
                return "close"
            self.inter_ctrl.set_daily_call_queue(self.draft_queue)
            if not self.inter_ctrl.current_visitor and self.draft_queue:
                self.inter_ctrl.call_next_in_queue()
            return "close_and_raise"

        # Клик по самому гнезду-штекеру
        for cid, jx, jy, _plugged, _pos in self._jack_coords:
            if math.hypot(x - jx, y - jy) <= 14:
                self._toggle_char(cid)
                return "stay"

        # Клик по строке справочника
        for b in self.char_btns:
            if b.contains(x, y):
                _, cid = b.action_id.split(":", 1)
                self._toggle_char(cid)
                return "stay"

        # Клик по строке талона снимает жителя
        for q in self.queue_rows:
            if q.contains(x, y):
                _, cid = q.action_id.split(":", 1)
                self._toggle_char(cid)
                return "stay"

        return "stay"

    def _draw_rotary_dial(self, dcx: int, dcy: int) -> None:
        """Дисковый номеронабиратель ТА-68 с цифрами и латунным упором."""
        arcade.draw_circle_filled(dcx + 2, dcy - 2, 50, (*PALETTE["shadow"], 150))
        arcade.draw_circle_filled(dcx, dcy, 50, (24, 20, 17))
        arcade.draw_circle_outline(dcx, dcy, 50, PALETTE["gold"], 2)
        arcade.draw_circle_outline(dcx, dcy, 22, PALETTE["slate_border"], 1)
        arcade.draw_circle_filled(dcx, dcy, 21, (38, 32, 26))
        for idx in range(10):
            ang = math.radians(-52 + idx * 27)
            hx = dcx + round(36 * math.cos(ang))
            hy = dcy + round(36 * math.sin(ang))
            arcade.draw_circle_filled(hx, hy, 7, PALETTE["paper_soft"])
            arcade.draw_circle_outline(hx, hy, 7, PALETTE["ink"], 1)
            dt = self._dial_digits[idx]
            dt.x = hx
            dt.y = hy
            dt.draw()
        # Латунный упор для пальца
        arcade.draw_line(dcx + 18, dcy - 20, dcx + 44, dcy - 36, PALETTE["gold"], 3)
        self.dial_plate_txt.x = dcx
        self.dial_plate_txt.y = dcy
        self.dial_plate_txt.draw()

    def draw(self) -> None:
        if arcade is None:
            return
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 192))
        cr = self.casing_rect
        draw_bakelite_casing(cr.x, cr.y, cr.w, cr.h, screen_h=0)

        # Верхняя разделительная черта и латунная полоса под заголовком
        draw_hairline(cr.x + 18, self._hdr_rect.y - 6, cr.right - 18, self._hdr_rect.y - 6, PALETTE["gold"], 1)

        # Левая штекерная панель
        lp = self._left_panel
        arcade.draw_lrbt_rectangle_filled(lp.x, lp.right, lp.y, lp.top, (26, 22, 18))
        arcade.draw_lrbt_rectangle_outline(lp.x, lp.right, lp.y, lp.top, PALETTE["gold"], 1)

        sr = self._sheet_rect
        draw_dossier_panel(sr.x, sr.y, sr.w, sr.h, title_bar=True, ruled=False)
        self.dir_title.draw()

        # Гнёзда со штекерами и провода к активным абонентам
        slip_target_x = self._slip_rect.x + 4
        for _cid, jx, jy, plugged, _pos in self._jack_coords:
            arcade.draw_circle_filled(jx, jy, 9, (18, 15, 12))
            arcade.draw_circle_outline(jx, jy, 9, PALETTE["gold"] if plugged else PALETTE["slate_border"], 1.5 if plugged else 1)
            if plugged:
                arcade.draw_circle_filled(jx, jy, 5, PALETTE["amber_dial"])
                # Короткая сигнальная перемычка к справочнику
                arcade.draw_line(jx + 9, jy, sr.x, jy, PALETTE["amber_dial"], 2)
            else:
                arcade.draw_circle_filled(jx, jy, 3, (8, 7, 6))

        for b in self.char_btns:
            b.draw()

        # Правый ВФД-индикатор лимита
        vr = self._vfd_rect
        arcade.draw_lrbt_rectangle_filled(vr.x, vr.right, vr.y, vr.top, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(vr.x, vr.right, vr.y, vr.top, PALETTE["amber_dial"], 1)
        self.budget_text.draw()

        # Дисковый номеронабиратель ТА-68
        dr = self._dial_rect
        self._draw_rotary_dial(round(dr.x + 60), round(dr.cy))
        self.dial_note_txt.draw()

        # Талон вызова (отрывная бумага)
        sl = self._slip_rect
        draw_paper_slip(sl.x, sl.y, sl.w, sl.h, title_bar=True)
        self.slip_title.draw()
        if self.queue_rows:
            for q in self.queue_rows:
                q.draw()
            # Скромный контактный кабель между левой и правой секциями, если очередь не пуста
            arcade.draw_line(lp.right, sl.top - 52, slip_target_x, sl.top - 52, (*PALETTE["amber_dial"], 110), 1)
        if self.slip_hint.text:
            self.slip_hint.draw()
        if self.slip_foot.text:
            self.slip_foot.draw()

        self.title_text.draw()
        self.close_btn.draw()
        self.confirm_btn.draw()
        self.tooltip.draw()
