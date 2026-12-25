"""Радиостанция «Лён-В» (154.2 МГц) в духе Papers, Please: шкала, тумблеры и подтверждение приказа.

Никаких сокращений, никаких клонов телефона, никакой случайной перезаписи одним кликом.
"""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from ui.layout import Rect, centered_rect, inset, split_h, split_v
from ui.presenters.planning_vm import build_radio_agents, build_radio_targets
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
    draw_hairline,
    draw_paper_slip,
)


class _TwoWayToggleSwitch:
    """Физический двухпозиционный тумблер: ОБЕ позиции подписаны, клик щёлкает прямо в нужную."""

    def __init__(
        self,
        rect: Rect,
        caption: str,
        left_label: str,
        right_label: str,
        left_value,
        right_value,
        *,
        danger_right: bool = False,
    ):
        self.rect = rect
        self.left_value = left_value
        self.right_value = right_value
        self.selected_value = left_value
        self.danger_right = danger_right
        self.hovered_side: str | None = None  # "left" | "right" | None

        self.cap_txt = CrispText(
            caption,
            rect.x + 10,
            rect.top - 10,
            PALETTE["paper_dark"],
            12,
            width=max(80, int(rect.w - 20)),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        mid_y = rect.y + 19
        half_w = (rect.w - 58) * 0.5
        self.left_rect = Rect(rect.x + 8, rect.y + 4, half_w, 30)
        self.knob_cx = rect.cx
        self.knob_cy = mid_y
        self.right_rect = Rect(rect.right - 8 - half_w, rect.y + 4, half_w, 30)

        self.left_txt = CrispText(
            left_label,
            self.left_rect.cx,
            self.left_rect.cy,
            PALETTE["paper"],
            12,
            width=max(40, int(self.left_rect.w - 10)),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.right_txt = CrispText(
            right_label,
            self.right_rect.cx,
            self.right_rect.cy,
            PALETTE["paper"],
            12,
            width=max(40, int(self.right_rect.w - 10)),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )

    def set_value(self, value) -> None:
        self.selected_value = value

    def on_mouse_motion(self, px: float, py: float) -> None:
        if self.left_rect.contains(px, py):
            self.hovered_side = "left"
        elif self.right_rect.contains(px, py):
            self.hovered_side = "right"
        else:
            self.hovered_side = None

    def hit_test(self, px: float, py: float):
        if self.left_rect.contains(px, py):
            return self.left_value
        if self.right_rect.contains(px, py):
            return self.right_value
        if self.rect.contains(px, py):
            return self.right_value if px >= self.knob_cx else self.left_value
        return None

    def draw(self) -> None:
        if arcade is None:
            return
        r = self.rect
        arcade.draw_lrbt_rectangle_filled(r.x, r.right, r.y, r.top, (30, 32, 27))
        arcade.draw_lrbt_rectangle_outline(r.x, r.right, r.y, r.top, (86, 80, 66), 1)
        self.cap_txt.draw()

        is_right = self.selected_value == self.right_value
        # Левое плечо
        l_active = not is_right
        l_fill = PALETTE["baize_hover"] if l_active else ((46, 50, 42) if self.hovered_side == "left" else (24, 26, 22))
        l_brd = PALETTE["vfd_green"] if l_active else (74, 70, 58)
        arcade.draw_lrbt_rectangle_filled(self.left_rect.x, self.left_rect.right, self.left_rect.y, self.left_rect.top, l_fill)
        arcade.draw_lrbt_rectangle_outline(self.left_rect.x, self.left_rect.right, self.left_rect.y, self.left_rect.top, l_brd, 1)
        self.left_txt.color = PALETTE["paper"] if l_active else PALETTE["paper_dark"]
        self.left_txt.draw()

        # Правое плечо
        r_active = is_right
        r_base_active = PALETTE["stamp_red"] if self.danger_right else PALETTE["baize_hover"]
        r_brd_active = PALETTE["amber_dial"] if self.danger_right else PALETTE["vfd_green"]
        r_fill = r_base_active if r_active else ((46, 50, 42) if self.hovered_side == "right" else (24, 26, 22))
        r_brd = r_brd_active if r_active else (74, 70, 58)
        arcade.draw_lrbt_rectangle_filled(self.right_rect.x, self.right_rect.right, self.right_rect.y, self.right_rect.top, r_fill)
        arcade.draw_lrbt_rectangle_outline(self.right_rect.x, self.right_rect.right, self.right_rect.y, self.right_rect.top, r_brd, 1)
        self.right_txt.color = PALETTE["paper"] if r_active else PALETTE["paper_dark"]
        self.right_txt.draw()

        # Центральный металлический рычаг тумблера
        kx, ky = round(self.knob_cx), round(self.knob_cy)
        arcade.draw_circle_filled(kx, ky, 10, (54, 52, 46))
        arcade.draw_circle_outline(kx, ky, 10, PALETTE["gold"], 1)
        tip_x = kx + 11 if is_right else kx - 11
        arcade.draw_line(kx, ky, tip_x, ky, (214, 208, 194), 4)
        tip_col = (
            PALETTE["stamp_red"]
            if (is_right and self.danger_right)
            else (PALETTE["amber_dial"] if is_right else PALETTE["vfd_green"])
        )
        arcade.draw_circle_filled(tip_x, ky, 4, tip_col)


class RadioSwitchboardOverlay:
    """Радиостанция «Лён-В»: шкала 154.2 МГц, 4 двухпозиционных тумблера и планшет целей."""

    def __init__(
        self,
        state: GameState,
        desk_ctrl: DeskAndEveningController,
        screen_w: int,
        screen_h: int,
        loader=None,
    ):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.loader = loader
        self.agent_id = "veteran"
        self.half = 1
        self.action = "tail"
        self.lethal = False
        self.selected_target_id: str | None = None
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)

        self.casing_rect: Rect = centered_rect(
            self.screen_w, self.screen_h, 940, 624, margin_x=28, margin_y=28
        )
        inner = inset(self.casing_rect, left=22, right=22, top=16, bottom=18)
        hdr_r, body_r = split_v(inner, [38, -1], gap=12)
        self._hdr_rect = hdr_r

        plate_r, close_r = split_h(hdr_r, [-1, 124], gap=12)
        self.plate_lbl = CrispText(
            "РАДИОСТАНЦИЯ «ЛЁН-В»  ·  КАНАЛ 154.2 МГц",
            plate_r.x + 10,
            plate_r.cy,
            PALETTE["paper_dark"],
            12,
            width=max(200, int(plate_r.w - 20)),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.close_btn = UIButton(
            close_r.x,
            close_r.y + 1,
            close_r.w,
            close_r.h - 2,
            "Отбой",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
            tooltip_text="Закрыть радиостанцию (клавиша Esc)",
        )

        # Слева — частотная шкала, сводка нарядов, 4 тумблера; справа — динамик и планшет позывных
        left_r, right_r = split_h(body_r, [-48, -52], gap=20)
        vfd_r, sw_area_r = split_v(left_r, [242, -1], gap=14)
        self._vfd_rect = vfd_r
        dial_r, lamps_r, orders_r, status_r = split_v(inset(vfd_r, 10), [50, 22, -1, 56], gap=6)
        self._dial_rect = dial_r
        self._lamps_rect = lamps_r
        self._orders_rect = orders_r
        self._status_rect = status_r

        self.freq_lbl = CrispText(
            "150     152     154.2 МГц     156     158",
            dial_r.cx,
            dial_r.top - 12,
            PALETTE["amber_dial"],
            12,
            width=max(160, int(dial_r.w - 16)),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.vfd_title = CrispText(
            "Текущие наряды на ночь",
            orders_r.x + 6,
            orders_r.top - 12,
            PALETTE["vfd_green"],
            12,
            width=max(160, int(orders_r.w - 12)),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.orders_lbl = CrispText(
            "",
            orders_r.x + 6,
            orders_r.top - 30,
            PALETTE["paper"],
            12,
            width=max(160, int(orders_r.w - 12)),
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.status_lbl = CrispText(
            "Задайте параметры тумблерами, выберите цель справа и нажмите «Передать приказ».",
            status_r.x + 8,
            status_r.cy,
            PALETTE["amber_dial"],
            12,
            width=max(160, int(status_r.w - 16)),
            multiline=True,
            max_lines=3,
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )

        # 4 физических двухпозиционных тумблера
        sw_rects = split_v(sw_area_r, [-1, -1, -1, -1], gap=10)
        self.switches = [
            _TwoWayToggleSwitch(sw_rects[0], "ОПЕРАТИВНИК", "Ветеран", "Стажёр", "veteran", "rookie"),
            _TwoWayToggleSwitch(sw_rects[1], "ВРЕМЯ ВЫХОДА", "Первая половина", "Вторая половина", 1, 2),
            _TwoWayToggleSwitch(sw_rects[2], "ПОСТАВЛЕННАЯ ЗАДАЧА", "Скрытая слежка", "Обыск избы", "tail", "search"),
            _TwoWayToggleSwitch(
                sw_rects[3], "ТАБЕЛЬНОЕ ОРУЖИЕ", "Без стрельбы", "Применить оружие", False, True, danger_right=True
            ),
        ]

        # Правая сторона: динамик сверху, планшет целей + кнопка «Передать приказ»
        speaker_r, slip_r, send_r = split_v(right_r, [78, -1, 44], gap=12)
        self._speaker_rect = speaker_r
        self._slip_rect = slip_r

        self.slip_title = CrispText(
            "Список целей (выберите жителя)",
            slip_r.x + 14,
            slip_r.top - 17,
            PALETTE["red_dim"],
            12,
            width=max(120, int(slip_r.w - 28)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.send_btn = UIButton(
            send_r.x,
            send_r.y,
            send_r.w,
            send_r.h,
            "Передать приказ",
            "send_order",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )

        self.target_items: list[TypewriterActionItem] = []
        self._sync_switches()
        self._refresh_orders_summary()
        self._populate_initial_intel()

    def _populate_initial_intel(self) -> None:
        night_day = max(0, self.state.day - 1)
        ray_names = {1: "Запад", 2: "Север", 3: "Восток"}
        sector_counts: dict[int, int] = {}
        for fct in self.state.facts:
            if fct.day == night_day and fct.ray in (1, 2, 3) and fct.location_type != "home":
                sector_counts[fct.ray] = sector_counts.get(fct.ray, 0) + 1
        if sector_counts:
            parts = [f"{ray_names[r]}: {cnt}" for r, cnt in sorted(sector_counts.items())]
            self.status_lbl.text = f"Эфир: вчера замечено движение ({', '.join(parts)})."
        elif int(getattr(self.state, "patrol_boost_ray", 0)) in ray_names:
            r_name = ray_names[int(self.state.patrol_boost_ray)]
            self.status_lbl.text = f"Эфир: усиленный дозор направлен в сектор «{r_name}»."

    def _sync_switches(self) -> None:
        self.switches[0].set_value(self.agent_id)
        self.switches[1].set_value(self.half)
        self.switches[2].set_value(self.action)
        self.switches[3].set_value(self.lethal)

    def _build_target_list(self) -> None:
        self.target_items.clear()
        targets = build_radio_targets(self.state)[:11]
        if self.selected_target_id and not any(t.char_id == self.selected_target_id for t in targets):
            self.selected_target_id = None

        sl = self._slip_rect
        list_top = sl.top - 42
        list_bot = sl.y + 12
        avail_h = max(120.0, list_top - list_bot)
        row_step = min(33.0, avail_h / max(11, len(targets)))
        row_h = max(24.0, row_step - 1.5)

        for idx, t in enumerate(targets):
            ry = list_top - (idx + 1) * row_step
            is_sel = t.char_id == self.selected_target_id
            key_note = " · ключ" if t.has_key else ""
            badge = t.assigned_text
            tip = f"{t.name}" + (" — есть запасной ключ (тихий обыск)" if t.has_key else " — без ключа (шум при обыске)")
            if badge:
                tip += f" · уже назначен: {badge}"
            self.target_items.append(
                TypewriterActionItem(
                    sl.x + 8,
                    ry,
                    sl.w - 16,
                    row_h,
                    f"{t.name}{key_note}",
                    f"select:{t.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=is_sel,
                    badge=badge,
                    badge_color=PALETTE["ok_green"] if badge else PALETTE["ink_muted"],
                    selected=is_sel,
                    tooltip_text=tip,
                    flat_row=True,
                )
            )
        self._sync_send_btn()

    def _sync_send_btn(self) -> None:
        if self.selected_target_id and self.selected_target_id in self.state.characters:
            t_name = self.state.characters[self.selected_target_id].name
            self.send_btn.set_label(f"Передать приказ: {t_name}")
            self.send_btn.set_enabled(True)
        else:
            self.send_btn.set_label("Выберите цель в списке справа")
            self.send_btn.set_enabled(False)

    def _refresh_orders_summary(self) -> None:
        agents = build_radio_agents(self.state)
        lines = [f"{a.title}: {a.order_summary}" for a in agents]
        self.orders_lbl.text = "\n".join(lines)
        self._build_target_list()

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.send_btn.on_mouse_motion(x, y)
        for sw in self.switches:
            sw.on_mouse_motion(x, y)
        for item in self.target_items:
            item.on_mouse_motion(x, y)
        self.tooltip.update_from_items([self.close_btn, self.send_btn, *self.target_items], x, y)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if not self.casing_rect.contains(x, y):
            return True
        if self.close_btn.contains(x, y):
            return True

        for idx, sw in enumerate(self.switches):
            val = sw.hit_test(x, y)
            if val is None:
                continue
            if idx == 0:
                self.agent_id = str(val)
            elif idx == 1:
                self.half = int(val)
            elif idx == 2:
                self.action = str(val)
            elif idx == 3:
                self.lethal = bool(val)
            self._sync_switches()
            return False

        for item in self.target_items:
            if item.contains(x, y):
                _, cid = item.action_id.split(":", 1)
                self.selected_target_id = cid
                self._build_target_list()
                return False

        if self.send_btn.contains(x, y) and self.selected_target_id:
            cid = self.selected_target_id
            ok = self.desk_ctrl.set_detective_order(
                self.agent_id, self.half, self.action, cid, self.lethal
            )
            if ok:
                t_name = self.state.characters[cid].name
                agent_lbl = "Ветеран" if self.agent_id == "veteran" else "Стажёр"
                half_lbl = "первая половина" if self.half == 1 else "вторая половина"
                self.status_lbl.text = f"Приказ передан ({agent_lbl}): {t_name}, {half_lbl}."
                self.selected_target_id = None
                self._refresh_orders_summary()
            else:
                self.status_lbl.text = "Канал молчит: выбранный оперативник выбыл из строя."
            return False

        return False

    def draw(self) -> None:
        if arcade is None:
            return
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 196))
        cr = self.casing_rect
        draw_bakelite_casing(cr.x, cr.y, cr.w, cr.h, screen_h=0)

        # Латунная шильда сверху
        hr = self._hdr_rect
        arcade.draw_lrbt_rectangle_filled(hr.x, hr.right - 134, hr.y + 3, hr.top - 3, (22, 20, 17))
        arcade.draw_lrbt_rectangle_outline(hr.x, hr.right - 134, hr.y + 3, hr.top - 3, PALETTE["gold"], 1)
        self.plate_lbl.draw()
        self.close_btn.draw()

        # ВФД-экран со шкалой МГц, стрелкой и индикаторами
        vr = self._vfd_rect
        arcade.draw_lrbt_rectangle_filled(vr.x, vr.right, vr.y, vr.top, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(vr.x, vr.right, vr.y, vr.top, PALETTE["amber_dial"], 2)

        dr = self._dial_rect
        arcade.draw_lrbt_rectangle_filled(dr.x, dr.right, dr.y, dr.top, (12, 16, 13))
        scale_y = round(dr.y + 16)
        arcade.draw_line(dr.x + 16, scale_y, dr.right - 16, scale_y, (108, 94, 58), 1)
        for tx in range(int(dr.x + 22), int(dr.right - 20), 14):
            tick_h = 10 if ((tx - int(dr.x)) % 42 == 22) else 5
            arcade.draw_line(tx, scale_y - tick_h // 2, tx, scale_y + tick_h, PALETTE["amber_dial"], 1)
        frac = 0.25 if self.agent_id == "veteran" else 0.72
        frac += 0.08 if self.half == 2 else 0.0
        frac += 0.05 if self.action == "search" else 0.0
        needle_x = round(dr.x + 20 + (dr.w - 40) * max(0.05, min(0.95, frac)))
        arcade.draw_line(needle_x, dr.y + 4, needle_x, dr.y + 28, PALETTE["stamp_red"], 3)
        self.freq_lbl.draw()

        # Индикаторы канала и силы сигнала
        lr = self._lamps_rect
        arcade.draw_circle_filled(lr.x + 12, lr.cy, 5, (84, 214, 102))
        arcade.draw_circle_filled(
            lr.x + 30, lr.cy, 5, PALETTE["stamp_red"] if self.lethal else (64, 36, 32)
        )
        for bar_i in range(6):
            bx = lr.right - 72 + bar_i * 10
            bh = 5 + bar_i * 2
            arcade.draw_lrbt_rectangle_filled(bx, bx + 6, lr.cy - 6, lr.cy - 6 + bh, PALETTE["vfd_green"])

        orr = self._orders_rect
        draw_hairline(orr.x, orr.top + 3, orr.right, orr.top + 3, (54, 78, 58), 1)
        self.vfd_title.draw()
        self.orders_lbl.draw()

        sr = self._status_rect
        arcade.draw_lrbt_rectangle_filled(sr.x, sr.right, sr.y, sr.top, (14, 22, 17))
        arcade.draw_lrbt_rectangle_outline(sr.x, sr.right, sr.y, sr.top, (86, 108, 78), 1)
        self.status_lbl.draw()

        # 4 двухпозиционных физических тумблера
        for sw in self.switches:
            sw.draw()

        # Динамик «Лён-В»
        sp = self._speaker_rect
        arcade.draw_lrbt_rectangle_filled(sp.x, sp.right, sp.y, sp.top, (20, 18, 16))
        arcade.draw_lrbt_rectangle_outline(sp.x, sp.right, sp.y, sp.top, (82, 74, 62), 1)
        for row_y in range(int(sp.y + 10), int(sp.top - 8), 9):
            arcade.draw_line(sp.x + 14, row_y, sp.right - 14, row_y, (8, 7, 6), 3)

        # Бумажный планшет целей
        sl = self._slip_rect
        draw_paper_slip(sl.x, sl.y, sl.w, sl.h, title_bar=True)
        self.slip_title.draw()
        for item in self.target_items:
            item.draw()

        self.send_btn.draw()
        self.tooltip.draw()
