import math
import arcade
from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import GameState
from ui.widgets import UIButton, PALETTE


class MapOverlay:
    """Топографическая карта посёлка со справками при наведении."""

    def __init__(self, map_texture: arcade.Texture | None, map_data: dict, state: GameState, screen_w: int, screen_h: int):
        self.texture = map_texture
        self.objects = map_data.get("objects", [])
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.hovered_obj: dict | None = None

        self.close_btn = UIButton(
            screen_w - 165, screen_h - 52, 140, 36, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"]
        )
        self.tip_title = arcade.Text("", 0, 0, PALETTE["red_dim"], 11, bold=True)
        self.tip_desc = arcade.Text("", 0, 0, PALETTE["ink"], 10, multiline=True, width=500)

        self.house_resident_map = {}
        house_objs = [o for o in self.objects if o.get("type") == "house"]
        chars = list(self.state.characters.values())
        for idx, h_obj in enumerate(house_objs):
            if idx < len(chars):
                self.house_resident_map[id(h_obj)] = chars[idx]

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.hovered_obj = None
        for obj in reversed(self.objects):
            if math.hypot(obj.get("x", 0) - x, obj.get("y", 0) - y) <= 24:
                self.hovered_obj = obj
                break

    def on_mouse_press(self, x: float, y: float) -> bool:
        return self.close_btn.contains(x, y)

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (*PALETTE["panel_dark"], 225))
        if self.texture:
            arcade.draw_texture_rect(
                self.texture,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w - 40, self.screen_h - 40),
            )

        if self.hovered_obj:
            hx, hy = self.hovered_obj.get("x", 0), self.hovered_obj.get("y", 0)
            arcade.draw_circle_outline(hx, hy, 22, PALETTE["red_dim"], 3)

            res_char = self.house_resident_map.get(id(self.hovered_obj))
            if res_char:
                status = "В КПЗ" if res_char.in_kpz else (
                    "Выбыл" if not res_char.alive or res_char.exiled else res_char.profession
                )
                title_str = f"{self.hovered_obj.get('label', 'Изба')} — {res_char.name} ({status})"
                # Полный bio без обрезки; multiline сам перенесёт.
                desc_str = res_char.bio
            else:
                title_str = f"{self.hovered_obj.get('label', 'Объект')} — {self.hovered_obj.get('resident', '')}"
                desc_str = self.hovered_obj.get("desc", "")

            bw, bh = 520, 112
            bx = min(self.screen_w - bw - 30, max(30, hx - bw // 2))
            # Не вылезаем за экран
            if hy < self.screen_h - (bh + 50):
                by = hy + 28
            else:
                by = hy - bh - 22
            by = max(30, min(by, self.screen_h - bh - 30))

            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, (*PALETTE["paper_dark"], 245))
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by, by + bh, PALETTE["ink"], 2)

            self.tip_title.text = title_str
            self.tip_title.x, self.tip_title.y = bx + 12, by + bh - 26
            self.tip_title.draw()

            arcade.draw_line(bx + 12, by + bh - 34, bx + bw - 12, by + bh - 34, PALETTE["ink_soft"], 1)

            self.tip_desc.text = desc_str
            self.tip_desc.x, self.tip_desc.y = bx + 12, by + bh - 48
            self.tip_desc.width = bw - 24
            self.tip_desc.draw()

        self.close_btn.draw()


class NotebookOverlay:
    """Блокнот следователя: досье, полный лог с прокруткой и сверка 2 записей.
    Полный текст записи показывается в tooltip при наведении."""

    def __init__(self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.selected_fact_ids: list[str] = []
        self.scroll_offset = 0
        self.page_size = 8

        self.close_btn = UIButton(
            screen_w - 175, screen_h - 72, 130, 34, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"]
        )
        self.scroll_up_btn = UIButton(515, screen_h - 96, 130, 30, "▲ Новее", "up", font_size=9)
        self.scroll_down_btn = UIButton(655, screen_h - 96, 130, 30, "▼ Раньше", "down", font_size=9)
        self.compare_btn = UIButton(
            515, 72, 310, 40, "Сверить 2 выделенные записи", "compare",
            bg_color=(45, 95, 62), hover_color=(58, 118, 78), text_color=PALETTE["paper"]
        )

        self.header_text = arcade.Text(
            "ДЕЖУРНЫЙ ЖУРНАЛ: ДОСЬЕ ЖИТЕЛЕЙ И ПОЛНЫЙ ПРОТОКОЛ ПОКАЗАНИЙ",
            55, screen_h - 64, PALETTE["red_dim"], 12, bold=True
        )
        self.page_info_text = arcade.Text("", 805, screen_h - 88, PALETTE["ink"], 10, bold=True)
        self.verdict_text = arcade.Text("", 840, 84, PALETTE["red_dim"], 11, bold=True)

        # Tooltip для полного текста записи
        self.hovered_fact_summary: str | None = None
        self.tooltip_bg = (515, 122, 710, 86)
        self.tooltip_title = arcade.Text("", 530, 122 + 86 - 22, PALETTE["red_dim"], 9, bold=True)
        self.tooltip_text = arcade.Text("", 530, 122 + 86 - 40, PALETTE["ink"], 9, width=680, multiline=True)

        self.char_texts: list[arcade.Text] = []
        self.fact_buttons: list[UIButton] = []
        self._char_text_pool: dict[str, arcade.Text] = {}
        self._fact_btn_pool: dict[str, UIButton] = {}
        self._fact_summary_cache: dict[str, str] = {}
        self._rebuild_cache()

        self.rebuild_items()

    def _rebuild_cache(self) -> None:
        self._fact_summary_cache = {f.fact_id: f.summary for f in self.state.facts}

    def rebuild_items(self) -> None:
        self._rebuild_cache()
        self.char_texts.clear()
        self.fact_buttons.clear()

        for idx, c in enumerate(self.state.characters.values()):
            y = self.screen_h - 115 - idx * 46
            status = "выбыл" if (not c.alive or c.exiled) else ("в КПЗ" if c.in_kpz else c.profession)
            key_mark = " [КЛЮЧ]" if c.has_key else ""
            label = f"• {c.name} ({status}){key_mark}"

            txt = self._char_text_pool.get(c.char_id)
            if txt is None:
                txt = arcade.Text(label, 55, y, PALETTE["ink"], 10, bold=True)
                self._char_text_pool[c.char_id] = txt
            else:
                txt.text = label
                txt.x = 55
                txt.y = y
            self.char_texts.append(txt)

        all_facts = list(reversed(self.state.facts))
        total = len(all_facts)
        max_off = max(0, total - self.page_size)
        self.scroll_offset = max(0, min(self.scroll_offset, max_off))
        visible = all_facts[self.scroll_offset : self.scroll_offset + self.page_size]

        self.page_info_text.text = (
            f"Записи {self.scroll_offset + 1}–{self.scroll_offset + len(visible)} из {total}"
            if total else "Записей пока нет"
        )

        for idx, fct in enumerate(visible):
            y = self.screen_h - 142 - idx * 48
            is_sel = fct.fact_id in self.selected_fact_ids
            prefix = "[✓] " if is_sel else "[  ] "
            bg = (235, 185, 115) if is_sel else (202, 184, 152)
            # Полное summary в tooltip; на кнопке — начало + многоточие
            short = fct.summary if len(fct.summary) <= 84 else fct.summary[:84].rstrip() + "…"
            label = prefix + short

            btn = self._fact_btn_pool.get(fct.fact_id)
            if btn is None:
                btn = UIButton(
                    515, y, 710, 40, label, f"fact:{fct.fact_id}",
                    bg_color=bg, font_size=9,
                )
                self._fact_btn_pool[fct.fact_id] = btn
            else:
                btn.set_position(515, y)
                btn.bg_color = bg
                btn.action_id = f"fact:{fct.fact_id}"
                btn.set_label(label)
            self.fact_buttons.append(btn)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.scroll_up_btn.on_mouse_motion(x, y)
        self.scroll_down_btn.on_mouse_motion(x, y)
        self.compare_btn.on_mouse_motion(x, y)

        self.hovered_fact_summary = None
        for b in self.fact_buttons:
            b.on_mouse_motion(x, y)
            if b.hovered:
                _, fid = b.action_id.split(":", 1)
                self.hovered_fact_summary = self._fact_summary_cache.get(fid)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.close_btn.contains(x, y):
            return True
        if self.scroll_up_btn.contains(x, y):
            self.scroll_offset = max(0, self.scroll_offset - 1)
            self.rebuild_items()
            return False
        if self.scroll_down_btn.contains(x, y):
            self.scroll_offset += 1
            self.rebuild_items()
            return False

        if self.compare_btn.contains(x, y):
            if len(self.selected_fact_ids) != 2:
                self.verdict_text.text = "Выделите ровно 2 записи!"
            else:
                f1, f2 = self.selected_fact_ids
                ok = self.desk_ctrl.compare_notebook_facts(f1, f2)
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ НАЙДЕНО!" if ok else "Связи нет"
                self.selected_fact_ids.clear()
                self.rebuild_items()
            return False

        for b in self.fact_buttons:
            if b.contains(x, y):
                _, fid = b.action_id.split(":", 1)
                if fid in self.selected_fact_ids:
                    self.selected_fact_ids.remove(fid)
                else:
                    if len(self.selected_fact_ids) >= 2:
                        self.selected_fact_ids.pop(0)
                    self.selected_fact_ids.append(fid)
                self.rebuild_items()
                return False

        return False

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(30, self.screen_w - 30, 30, self.screen_h - 30, (*PALETTE["paper_dark"], 248))
        arcade.draw_lrbt_rectangle_outline(30, self.screen_w - 30, 30, self.screen_h - 30, PALETTE["ink"], 3)
        self.header_text.draw()
        self.page_info_text.draw()
        self.close_btn.draw()
        self.scroll_up_btn.draw()
        self.scroll_down_btn.draw()
        self.compare_btn.draw()
        self.verdict_text.draw()

        for t in self.char_texts:
            t.draw()
        for b in self.fact_buttons:
            b.draw()

        # Tooltip с полным текстом записи
        if self.hovered_fact_summary:
            bx, by, bw, bh = self.tooltip_bg
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by, by + bh, (*PALETTE["paper"], 250))
            arcade.draw_lrbt_rectangle_outline(bx, bx + bw, by, by + bh, PALETTE["ink"], 2)
            arcade.draw_lrbt_rectangle_filled(bx, bx + bw, by + bh - 20, by + bh, PALETTE["paper_dark"])

            self.tooltip_title.text = "ПОЛНЫЙ ТЕКСТ ЗАПИСИ:"
            self.tooltip_title.x, self.tooltip_title.y = bx + 12, by + bh - 18
            self.tooltip_title.draw()

            self.tooltip_text.text = self.hovered_fact_summary
            self.tooltip_text.x, self.tooltip_text.y = bx + 14, by + bh - 36
            self.tooltip_text.width = bw - 28
            self.tooltip_text.draw()


class DayPhoneOverlay:
    """Дневной телефон: выбор до 6 свидетелей и порядка их вызова на смену"""

    def __init__(self, state: GameState, inter_ctrl: InterrogationController, screen_w: int, screen_h: int):
        self.state = state
        self.inter_ctrl = inter_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.draft_queue: list[str] = list(state.call_queue)

        self.close_btn = UIButton(
            screen_w // 2 + 230, screen_h - 90, 140, 34, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"]
        )
        self.confirm_btn = UIButton(
            screen_w // 2 + 60, 85, 310, 42, "Утвердить список и вызвать 1-го →", "confirm",
            bg_color=(45, 95, 62), hover_color=(58, 118, 78), text_color=PALETTE["paper"]
        )
        self.title_text = arcade.Text(
            "ТЕЛЕФОН ДЕЖУРНОГО: НАЗНАЧИТЬ ДО 6 СВИДЕТЕЛЕЙ НА ДЕНЬ",
            screen_w // 2 - 370, screen_h - 82, PALETTE["red_dim"], 12, bold=True
        )
        self.queue_text = arcade.Text("", screen_w // 2 + 60, screen_h - 140, PALETTE["ink"], 10, width=320, multiline=True, bold=True)
        self.char_btns: list[UIButton] = []
        self.rebuild()

    def rebuild(self) -> None:
        self.char_btns.clear()
        for idx, c in enumerate(self.state.characters.values()):
            if not c.alive or c.exiled or c.in_kpz:
                continue
            y = self.screen_h - 150 - idx * 44
            in_q = c.char_id in self.draft_queue
            num_str = f"[{self.draft_queue.index(c.char_id) + 1}] " if in_q else "+ "
            bg = (235, 190, 120) if in_q else (205, 188, 156)
            self.char_btns.append(
                UIButton(self.screen_w // 2 - 370, y, 400, 36, num_str + c.name, f"toggle:{c.char_id}", bg_color=bg, font_size=10)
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
        arcade.draw_lrbt_rectangle_filled(cx - 400, cx + 400, cy - 300, cy + 310, (*PALETTE["paper_dark"], 248))
        arcade.draw_lrbt_rectangle_outline(cx - 400, cx + 400, cy - 300, cy + 310, PALETTE["ink"], 3)
        self.title_text.draw()
        self.queue_text.draw()
        self.close_btn.draw()
        self.confirm_btn.draw()
        for b in self.char_btns:
            b.draw()


class NokiaNightPhoneOverlay:
    """Ночной экран старой «Нокиа» для приказов Ветерану и Новичку"""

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
        self.lcd_header = arcade.Text("NOKIA 3310 // СВЯЗЬ СО СЛЕДАКАМИ", cx, cy + 175, (22, 34, 16), 11, anchor_x="center", bold=True)
        self.status_lbl = arcade.Text("Выберите следака, половину ночи и цель:", cx, cy + 145, (22, 34, 16), 10, anchor_x="center", bold=True)

        lcd_bg = (124, 156, 98)
        lcd_hov = (146, 178, 118)
        lcd_fg = (20, 32, 14)

        self.top_btns = [
            UIButton(cx - 175, cy + 95, 170, 32, "Следак: Ветеран", "toggle_agent", bg_color=lcd_bg, hover_color=lcd_hov, text_color=lcd_fg, font_size=9),
            UIButton(cx + 5, cy + 95, 170, 32, "Время: I пол. ночи", "toggle_half", bg_color=lcd_bg, hover_color=lcd_hov, text_color=lcd_fg, font_size=9),
            UIButton(cx - 175, cy + 56, 170, 32, "Задача: Слежка", "toggle_act", bg_color=lcd_bg, hover_color=lcd_hov, text_color=lcd_fg, font_size=9),
            UIButton(cx + 5, cy + 56, 170, 32, "Огонь: ВЫКЛ", "toggle_lethal", bg_color=lcd_bg, hover_color=lcd_hov, text_color=lcd_fg, font_size=9),
            UIButton(cx - 90, cy - 265, 180, 36, "Положить трубку", "close", bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"], font_size=10),
        ]
        self.target_btns: list[UIButton] = []
        living = [c for c in self.state.characters.values() if c.alive and not c.exiled]
        for idx, c in enumerate(living[:11]):
            col = idx % 2
            row = idx // 2
            bx = cx - 175 + col * 180
            by = cy + 16 - row * 34
            self.target_btns.append(
                UIButton(bx, by, 170, 28, c.name[:18], f"send:{c.char_id}", bg_color=lcd_bg, hover_color=lcd_hov, text_color=lcd_fg, font_size=8)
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
                b.set_label("Следак: Новичок" if self.agent_id == "rookie" else "Следак: Ветеран")
            elif b.action_id == "toggle_half":
                self.half = 2 if self.half == 1 else 1
                b.set_label(f"Время: {'II' if self.half == 2 else 'I'} пол. ночи")
            elif b.action_id == "toggle_act":
                self.action = "search" if self.action == "tail" else "tail"
                b.set_label("Задача: Обыск избы" if self.action == "search" else "Задача: Слежка")
            elif b.action_id == "toggle_lethal":
                self.lethal = not self.lethal
                b.set_label(f"Огонь: {'ВКЛ' if self.lethal else 'ВЫКЛ'}")
            return False

        for b in self.target_btns:
            if b.contains(x, y):
                _, cid = b.action_id.split(":", 1)
                self.desk_ctrl.set_detective_order(self.agent_id, self.half, self.action, cid, self.lethal)
                t_name = self.state.characters[cid].name
                self.status_lbl.text = f"ОТПРАВЛЕНО: {self.agent_id.upper()} -> {t_name} ({self.half} пол.)"
                return False
        return False

    def draw(self) -> None:
        cx, cy = self.screen_w // 2, self.screen_h // 2
        arcade.draw_lrbt_rectangle_filled(cx - 210, cx + 210, cy - 290, cy + 250, (42, 48, 58))
        arcade.draw_lrbt_rectangle_outline(cx - 210, cx + 210, cy - 290, cy + 250, (20, 24, 30), 4)
        arcade.draw_lrbt_rectangle_filled(cx - 188, cx + 188, cy - 210, cy + 205, (148, 182, 118))
        arcade.draw_lrbt_rectangle_outline(cx - 188, cx + 188, cy - 210, cy + 205, (32, 44, 24), 3)

        self.lcd_header.draw()
        self.status_lbl.draw()
        for b in self.top_btns:
            b.draw()
        for b in self.target_btns:
            b.draw()