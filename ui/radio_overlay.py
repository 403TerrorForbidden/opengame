import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from data.config_loader import get_ui_layout_section
from ui.widgets import (
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
    draw_bakelite_casing,
    draw_paper_slip,
)


class _RadioToggleSwitch:
    """Физический тумблер / переключатель на передней панели радиостанции «Лён-В»."""

    def __init__(self, x: int, y: int, w: int, h: int, caption: str, action_id: str):
        self.x = x
        self.y = y
        self.w = w
        self.h = h
        self.action_id = action_id
        self.hovered = False
        self.is_on = False
        text_w = max(80, w - 58)
        self.cap_txt = CrispText(
            caption,
            x + 46,
            y + h - 13,
            PALETTE["paper_dark"],
            12,
            width=text_w,
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.val_txt = CrispText(
            "",
            x + 46,
            y + 13,
            PALETTE["vfd_green"],
            12,
            width=text_w,
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )

    def set_value(self, text: str, is_on: bool = False, alert: bool = False) -> None:
        self.val_txt.text = text
        self.is_on = bool(is_on)
        self.val_txt.color = (242, 114, 96) if alert else PALETTE["vfd_green"]

    def contains(self, px: float, py: float) -> bool:
        return self.x <= px <= self.x + self.w and self.y <= py <= self.y + self.h

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.contains(px, py)

    def draw(self) -> None:
        bx, by, bw, bh = self.x, self.y, self.w, self.h
        bg = (42, 46, 38) if self.hovered else (30, 32, 27)
        brd = PALETTE["gold"] if self.hovered else (86, 80, 66)
        arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, bg)
        arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by, by + bh, brd, 1)

        kx = bx + 22
        ky = by + bh // 2
        arcade.draw_circle_filled(kx, ky, 10, (56, 54, 48))
        arcade.draw_circle_outline(kx, ky, 10, PALETTE["gold"], 1)
        tip_y = ky + 12 if self.is_on else ky - 12
        arcade.draw_line(kx, ky, kx, tip_y, (208, 202, 188), 4)
        arcade.draw_circle_filled(
            kx, tip_y, 4, PALETTE["amber_dial"] if self.is_on else (164, 160, 148)
        )

        self.cap_txt.draw()
        self.val_txt.draw()


class RadioSwitchboardOverlay:
    """Радиостанция «Лён-В» (154.2 МГц): люминофорный экран эфира, частотная шкала, тумблеры и журнал позывных."""

    def __init__(
        self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int
    ):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.agent_id = "veteran"
        self.half = 1
        self.action = "tail"
        self.lethal = False
        self.tooltip = HoverTooltip(screen_w, screen_h)

        self.lay = get_ui_layout_section("radio_overlay")
        cx, cy = screen_w // 2, screen_h // 2
        self.box_w = int(self.lay.get("box_w", 880))
        self.box_h = int(self.lay.get("box_h", 592))
        self.box_x = cx - self.box_w // 2
        self.box_y = cy - self.box_h // 2

        # Геометрия VFD-экрана и строго разделённых внутренних секций
        vp = self.lay.get("vfd_padding", [32, 436, 290, 48])
        sx0, sx1 = self.box_x + int(vp[0]), self.box_x + int(vp[1])
        sy0, sy1 = self.box_y + int(vp[2]), self.box_y + self.box_h - int(vp[3])
        self._vfd_rect = (sx0, sy0, sx1, sy1)
        self._orders_box = (sx0 + 10, sy0 + 78, sx1 - 10, sy1 - 106)
        self._status_box = (sx0 + 10, sy0 + 8, sx1 - 10, sy0 + 70)

        self.plate_lbl = CrispText(
            "РАДИОСТАНЦИЯ «ЛЁН-В» · МИНСВЯЗИ СССР · КАНАЛ 154.2 МГц",
            self.box_x + 30,
            self.box_y + self.box_h - 25,
            PALETTE["paper_dark"],
            12,
            width=self.box_w - 60,
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.freq_lbl = CrispText(
            "150       152       154.2 МГц       156       158",
            (sx0 + sx1) // 2,
            sy1 - 16,
            PALETTE["amber_dial"],
            12,
            width=(sx1 - sx0 - 24),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.vfd_title = CrispText(
            "ПРИЁМО-ПЕРЕДАТЧИК В СЕТИ  ·  1 НАРЯД НА СЫЩИКА",
            sx0 + 12,
            sy1 - 92,
            PALETTE["vfd_green"],
            12,
            width=(sx1 - sx0 - 24),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.orders_lbl = CrispText(
            "",
            self._orders_box[0] + 4,
            self._orders_box[3] - 4,
            PALETTE["paper"],
            12,
            width=(self._orders_box[2] - self._orders_box[0] - 8),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_MONO,
        )
        self.status_lbl = CrispText(
            "Выберите параметры тумблерами и укажите цель в списке позывных.",
            self._status_box[0] + 4,
            self._status_box[3] - 4,
            PALETTE["amber_dial"],
            12,
            width=(self._status_box[2] - self._status_box[0] - 8),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            bold=True,
            font_name=FONT_BOOK,
        )

        # 4 физических тумблера строго ниже нижней границы VFD-экрана
        sw_x = self.box_x + int(vp[0])
        sw_y0 = self.box_y + int(self.lay.get("switch_start_offset_y", 230))
        sw_step = int(self.lay.get("switch_step", 56))
        sw_w = max(240, int(vp[1]) - int(vp[0]))
        self.switches = [
            _RadioToggleSwitch(sw_x, sw_y0, sw_w, 50, "ПОЗЫВНОЙ ОПЕРАТИВНИКА", "toggle_agent"),
            _RadioToggleSwitch(
                sw_x, sw_y0 - sw_step, sw_w, 50, "ВРЕМЯ ВЫХОДА В СЕКТОР", "toggle_half"
            ),
            _RadioToggleSwitch(
                sw_x, sw_y0 - sw_step * 2, sw_w, 50, "ПОСТАВЛЕННАЯ ЗАДАЧА", "toggle_act"
            ),
            _RadioToggleSwitch(
                sw_x, sw_y0 - sw_step * 3, sw_w, 50, "ПРИМЕНЕНИЕ ТАБЕЛЬНОГО", "toggle_lethal"
            ),
        ]
        self._sync_switches()

        cb = self.lay.get("close_btn_offset", [32, 14, 404, 38])
        self.close_btn = UIButton(
            self.box_x + int(cb[0]),
            self.box_y + int(cb[1]),
            int(cb[2]),
            int(cb[3]),
            "Отбой связи · Закрыть рацию (ESC)",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )

        # Правая сторона: решётка динамика сверху + бумажный планшет позывных снизу
        self.slip_title = CrispText(
            "ПЛАНШЕТ ПОЗЫВНЫХ (НАЗНАЧИТЬ ЦЕЛЬ)",
            self.box_x + int(self.lay.get("target_x_offset", 464)) + 4,
            self.box_y + 448,
            PALETTE["red_dim"],
            12,
            width=372,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.target_items: list[TypewriterActionItem] = []
        self._build_target_list()
        self._refresh_orders_summary()
        self._populate_initial_intel()

    def _populate_initial_intel(self) -> None:
        night_day = max(0, self.state.day - 1)
        sector_counts: dict[int, int] = {}
        for fct in self.state.facts:
            if fct.day == night_day and fct.ray in (1, 2, 3) and fct.location_type != "home":
                sector_counts[fct.ray] = sector_counts.get(fct.ray, 0) + 1
        if sector_counts:
            parts = [f"луч {r}: {cnt}" for r, cnt in sorted(sector_counts.items())]
            self.status_lbl.text = (
                f"ЭФИР: вчера замечено движение ({', '.join(parts)}). Задайте наряд."
            )
        elif int(getattr(self.state, "patrol_boost_ray", 0)) in (1, 2, 3):
            self.status_lbl.text = f"ЭФИР: сегодня на луче {self.state.patrol_boost_ray} работает усиленный дозор по сигналу."

    def _sync_switches(self) -> None:
        self.switches[0].set_value(
            "Ветеран (опытный)" if self.agent_id == "veteran" else "Стажёр",
            is_on=(self.agent_id == "rookie"),
        )
        self.switches[1].set_value(
            "II половина ночи" if self.half == 2 else "I половина ночи", is_on=(self.half == 2)
        )
        self.switches[2].set_value(
            "Обыск избы" if self.action == "search" else "Скрытая слежка",
            is_on=(self.action == "search"),
        )
        self.switches[3].set_value(
            "ОГОНЬ ПРИ УГРОЗЕ: ДА" if self.lethal else "Без стрельбы (тихо)",
            is_on=self.lethal,
            alert=self.lethal,
        )

    def _build_target_list(self) -> None:
        self.target_items.clear()
        living = [c for c in self.state.characters.values() if c.alive and not c.exiled]
        rx = self.box_x + int(self.lay.get("target_x_offset", 464))
        rw = int(self.lay.get("target_w", 376))
        ry0 = self.box_y + int(self.lay.get("target_start_y_offset", 394))
        r_step = int(self.lay.get("target_step", 33))
        for idx, c in enumerate(living[:11]):
            ry = ry0 - idx * r_step
            assigned_badge = self._assigned_badge_for(c.char_id)
            key_hint = " [КЛ]" if c.has_key else ""
            full_lbl = f"{idx + 1:02d}. {c.name}{key_hint}"
            tip = f"{c.name} ({c.profession})" + (
                " — есть запасной ключ" if c.has_key else " — без ключа (риск шума при обыске)"
            )
            if assigned_badge:
                tip += f" | Назначено: {assigned_badge}"
            self.target_items.append(
                TypewriterActionItem(
                    rx,
                    ry,
                    rw,
                    30,
                    full_lbl,
                    f"send:{c.char_id}",
                    font_size=12,
                    font_name=FONT_MONO,
                    badge=assigned_badge,
                    selected=bool(assigned_badge),
                    tooltip_text=tip,
                )
            )

    def _assigned_badge_for(self, cid: str) -> str:
        marks = []
        for aid, short in (("veteran", "В"), ("rookie", "С")):
            ag = self.state.detectives.get(aid)
            if ag and ag.alive:
                for h in (1, 2):
                    o = ag.orders.get(h)
                    if o and o.get("target_id") == cid:
                        marks.append(f"{short}:{'I' if h == 1 else 'II'}")
        return " ".join(marks)

    def _refresh_orders_summary(self) -> None:
        lines = []
        for aid, short_name in (("veteran", "ВЕТЕРАН"), ("rookie", "СТАЖЁР ")):
            ag = self.state.detectives.get(aid)
            if not ag or not ag.alive:
                lines.append(f"[{short_name}] ВЫБЫЛ ИЗ СТРОЯ")
                continue
            assigned = None
            for h in (1, 2):
                o = ag.orders.get(h)
                if o and o.get("target_id") in self.state.characters:
                    t_name = self.state.characters[o["target_id"]].name.split()[-1]
                    act = "ОБЫСК" if o["action"] == "search" else "СЛЕЖКА"
                    roman = "I" if h == 1 else "II"
                    fire = " +ОГОНЬ" if o.get("lethal") else ""
                    assigned = f"{roman} пол. · {act} -> {t_name}{fire}"
                    break
            lines.append(f"[{short_name}] {assigned or 'свободен (наряд не задан)'}")
        self.orders_lbl.text = "\n".join(lines)
        self._build_target_list()

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        for sw in self.switches:
            sw.on_mouse_motion(x, y)
        for item in self.target_items:
            item.on_mouse_motion(x, y)
        extras = [
            (self.orders_lbl, self._orders_box),
            (self.status_lbl, self._status_box),
            (
                self.vfd_title,
                (
                    self._vfd_rect[0],
                    self._vfd_rect[3] - 106,
                    self._vfd_rect[2],
                    self._vfd_rect[3] - 78,
                ),
            ),
        ]
        self.tooltip.update_from_items(
            [self.close_btn, *self.target_items], x, y, extra_texts=extras
        )

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.close_btn.contains(x, y):
            return True
        for sw in self.switches:
            if sw.contains(x, y):
                if sw.action_id == "toggle_agent":
                    self.agent_id = "rookie" if self.agent_id == "veteran" else "veteran"
                elif sw.action_id == "toggle_half":
                    self.half = 2 if self.half == 1 else 1
                elif sw.action_id == "toggle_act":
                    self.action = "search" if self.action == "tail" else "tail"
                elif sw.action_id == "toggle_lethal":
                    self.lethal = not self.lethal
                self._sync_switches()
                return False

        for item in self.target_items:
            if item.contains(x, y):
                _, cid = item.action_id.split(":", 1)
                ok = self.desk_ctrl.set_detective_order(
                    self.agent_id, self.half, self.action, cid, self.lethal
                )
                if ok:
                    t_name = self.state.characters[cid].name
                    callsign = "ВЕТЕРАН" if self.agent_id == "veteran" else "СТАЖЁР"
                    roman = "I" if self.half == 1 else "II"
                    self.status_lbl.text = f"ПРИНЯТО ({callsign}): {t_name}, {roman} пол. ночи."
                    self._refresh_orders_summary()
                else:
                    self.status_lbl.text = "КАНАЛ МОЛЧИТ: этот оперативник выбыл из строя!"
                return False
        return False

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 195))
        bx, by, bw, bh = self.box_x, self.box_y, self.box_w, self.box_h
        draw_bakelite_casing(bx, by, bw, bh, screen_h=0)

        arcade.draw_lrbt_rectangle_filled(
            bx + 22, bx + bw - 22, by + bh - 38, by + bh - 12, (24, 21, 18)
        )
        arcade.draw_lrbt_rectangle_outline(
            bx + 22, bx + bw - 22, by + bh - 38, by + bh - 12, PALETTE["gold"], 1
        )
        self.plate_lbl.draw()

        sx0, sy0, sx1, sy1 = self._vfd_rect
        arcade.draw_lrbt_rectangle_filled(sx0, sx1, sy0, sy1, PALETTE["vfd_bg"])
        arcade.draw_lrbt_rectangle_outline(sx0, sx1, sy0, sy1, PALETTE["amber_dial"], 2)
        arcade.draw_lrbt_rectangle_outline(sx0 - 3, sx1 + 3, sy0 - 3, sy1 + 3, (78, 72, 58), 1)

        dial_y0 = sy1 - 54
        arcade.draw_lrbt_rectangle_filled(sx0 + 6, sx1 - 6, dial_y0, sy1 - 6, (14, 18, 15))
        arcade.draw_line(sx0 + 16, dial_y0 + 16, sx1 - 16, dial_y0 + 16, (110, 96, 56), 1)
        for tx in range(sx0 + 22, sx1 - 20, 14):
            h_tick = 10 if ((tx - sx0) % 42 == 22) else 5
            arcade.draw_line(
                tx, dial_y0 + 16 - h_tick // 2, tx, dial_y0 + 16 + h_tick, PALETTE["amber_dial"], 1
            )
        needle_x = (
            sx0 + 202 + (24 if self.half == 2 else 0) + (14 if self.action == "search" else 0)
        )
        arcade.draw_line(needle_x, dial_y0 + 4, needle_x, dial_y0 + 28, PALETTE["stamp_red"], 3)

        arcade.draw_circle_filled(sx0 + 18, dial_y0 - 14, 5, (84, 214, 102))
        arcade.draw_circle_filled(
            sx1 - 22, dial_y0 - 14, 5, (218, 52, 42) if self.lethal else (64, 36, 32)
        )
        for bar_i in range(6):
            bar_x = sx1 - 92 + bar_i * 10
            bar_h = 6 + bar_i * 2
            arcade.draw_lrbt_rectangle_filled(
                bar_x, bar_x + 6, dial_y0 - 18, dial_y0 - 18 + bar_h, PALETTE["vfd_green"]
            )

        arcade.draw_line(sx0 + 8, dial_y0 - 26, sx1 - 8, dial_y0 - 26, (54, 78, 58), 1)
        ox0, oy0, ox1, oy1 = self._orders_box
        sx_b0, sy_b0, sx_b1, sy_b1 = self._status_box
        arcade.draw_lrbt_rectangle_outline(ox0, ox1, oy0, oy1, (48, 72, 54), 1)
        arcade.draw_lrbt_rectangle_filled(sx_b0, sx_b1, sy_b0, sy_b1, (14, 22, 17))
        arcade.draw_lrbt_rectangle_outline(sx_b0, sx_b1, sy_b0, sy_b1, (86, 108, 78), 1)

        sp_x0, sp_x1 = bx + 454, bx + bw - 28
        sp_y0, sp_y1 = by + 474, by + bh - 48
        arcade.draw_lrbt_rectangle_filled(sp_x0, sp_x1, sp_y0, sp_y1, (22, 20, 18))
        arcade.draw_lrbt_rectangle_outline(sp_x0, sp_x1, sp_y0, sp_y1, (82, 74, 62), 1)
        for row_y in range(sp_y0 + 10, sp_y1 - 8, 10):
            arcade.draw_line(sp_x0 + 12, row_y, sp_x1 - 12, row_y, (10, 9, 8), 3)

        draw_paper_slip(bx + 454, by + 14, 398, 450, title_bar=True)

        self.freq_lbl.draw()
        self.vfd_title.draw()
        self.orders_lbl.draw()
        self.status_lbl.draw()
        for sw in self.switches:
            sw.draw()
        self.close_btn.draw()

        self.slip_title.draw()
        for item in self.target_items:
            item.draw()
        self.tooltip.draw()
