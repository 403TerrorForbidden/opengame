import math
import arcade
from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import GameState
from ui.widgets import FONT_BODY, FONT_CONDENSED, FONT_HEADER, FONT_MONO, FONT_SANS, PALETTE, UIButton, draw_dossier_panel


class MapOverlay:
    """Топографическая карта посёлка со справками и схемой ночных передвижений."""

    def __init__(self, map_texture: arcade.Texture | None, map_data: dict, state: GameState, screen_w: int, screen_h: int):
        self.texture = map_texture
        self.objects = map_data.get("objects", [])
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.hovered_obj: dict | None = None
        self.show_tracks = True

        self.close_btn = UIButton(
            screen_w - 175, screen_h - 54, 150, 38, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.tracks_btn = UIButton(
            26, screen_h - 54, 290, 38, "Следы по блокноту: ВКЛ", "toggle_tracks",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.tip_title = arcade.Text("", 0, 0, PALETTE["red_dim"], 13, bold=True, font_name=FONT_HEADER)
        self.tip_desc = arcade.Text("", 0, 0, PALETTE["ink"], 12, multiline=True, width=540, anchor_y="top", font_name=FONT_BODY)

        self.house_resident_map = {}
        house_objs = [o for o in self.objects if o.get("type") == "house"]
        chars = list(self.state.characters.values())
        for idx, h_obj in enumerate(house_objs):
            if idx < len(chars):
                self.house_resident_map[id(h_obj)] = chars[idx]

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.tracks_btn.on_mouse_motion(x, y)
        self.hovered_obj = None
        for obj in reversed(self.objects):
            if math.hypot(obj.get("x", 0) - x, obj.get("y", 0) - y) <= 24:
                self.hovered_obj = obj
                break

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.tracks_btn.contains(x, y):
            self.show_tracks = not self.show_tracks
            self.tracks_btn.set_label(f"Следы по блокноту: {'ВКЛ' if self.show_tracks else 'ВЫКЛ'}")
            return False
        return self.close_btn.contains(x, y)

    def _draw_recorded_tracks(self) -> None:
        if not self.show_tracks:
            return
        ray_targets = {
            1: (180, self.screen_h - 140),   # Запад
            2: (self.screen_w // 2, self.screen_h - 90),  # Север
            3: (self.screen_w - 180, self.screen_h - 140), # Восток
        }
        seen_pairs = set()
        for f in self.state.facts[-12:]:
            if f.location_type not in ("sighting", "shrine", "bakery", "glade", "barn", "cellar", "shed", "archive"):
                continue
            ch = self.state.characters.get(f.subject_id)
            if not ch or ch.house_x <= 0 or f.ray not in ray_targets:
                continue
            key = (ch.char_id, f.ray)
            if key in seen_pairs:
                continue
            seen_pairs.add(key)
            tx, ty = ray_targets[f.ray]
            arcade.draw_line(ch.house_x, ch.house_y, tx, ty, (*PALETTE["stamp_red"], 175), 3)
            arcade.draw_circle_filled(tx, ty, 7, PALETTE["stamp_red"])

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (*PALETTE["panel_dark"], 230))
        if self.texture:
            arcade.draw_texture_rect(
                self.texture,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w - 40, self.screen_h - 40),
            )

        self._draw_recorded_tracks()

        if self.hovered_obj:
            hx, hy = self.hovered_obj.get("x", 0), self.hovered_obj.get("y", 0)
            arcade.draw_circle_outline(hx, hy, 22, PALETTE["red_dim"], 3)

            res_char = self.house_resident_map.get(id(self.hovered_obj))
            if res_char:
                status = "В КПЗ" if res_char.in_kpz else (
                    "Выбыл" if not res_char.alive or res_char.exiled else res_char.profession
                )
                title_str = f"{self.hovered_obj.get('label', 'Изба')} — {res_char.name} ({status})"
                desc_str = res_char.bio
            else:
                title_str = f"{self.hovered_obj.get('label', 'Объект')} — {self.hovered_obj.get('resident', '')}"
                desc_str = self.hovered_obj.get("desc", "")

            bw, bh = 580, 174
            bx = min(self.screen_w - bw - 30, max(30, hx - bw // 2))
            by = hy + 28 if hy < self.screen_h - (bh + 50) else hy - bh - 22
            by = max(30, min(by, self.screen_h - bh - 30))

            draw_dossier_panel(bx, by, bw, bh, title_bar=True)
            self.tip_title.text = title_str
            self.tip_title.x, self.tip_title.y = bx + 14, by + bh - 22
            self.tip_title.draw()

            self.tip_desc.text = desc_str
            self.tip_desc.x, self.tip_desc.y = bx + 14, by + bh - 44
            self.tip_desc.width = bw - 28
            self.tip_desc.draw()

        self.tracks_btn.draw()
        self.close_btn.draw()


class NotebookOverlay:
    """Блокнот следователя: 3 вкладки — Протокол и сверка, Личные дела (бэкграунд), Дело л-та Громова."""

    def __init__(self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.active_tab = "facts"  # "facts" | "dossier" | "gromov"
        self.selected_fact_ids: list[str] = []
        self.scroll_offset = 0
        self.page_size = 7
        self.selected_dossier_cid: str = next(iter(state.characters.keys()), "")

        self.close_btn = UIButton(
            screen_w - 185, screen_h - 74, 145, 36, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.tab_btns = [
            UIButton(55, screen_h - 110, 240, 34, "1. Протокол и сверка", "tab:facts", font_size=12, font_name=FONT_SANS),
            UIButton(305, screen_h - 110, 270, 34, "2. Личные дела (Бэкграунд)", "tab:dossier", font_size=12, font_name=FONT_SANS),
            UIButton(585, screen_h - 110, 250, 34, "3. Дело л-та Громова", "tab:gromov", font_size=12, font_name=FONT_SANS),
        ]

        self.scroll_up_btn = UIButton(515, screen_h - 152, 135, 32, "▲ Новее", "up", font_size=11, font_name=FONT_SANS)
        self.scroll_down_btn = UIButton(660, screen_h - 152, 135, 32, "▼ Раньше", "down", font_size=11, font_name=FONT_SANS)
        self.compare_btn = UIButton(
            515, 54, 340, 42, "Сверить 2 выделенные записи", "compare",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )

        self.header_text = arcade.Text(
            "СЛУЖЕБНЫЙ ЖУРНАЛ ОПЕРАТИВНИКА // СОВХОЗ «ЗАРЯ-12»",
            55, screen_h - 62, PALETTE["red_dim"], 15, bold=True, font_name=FONT_CONDENSED
        )
        self.page_info_text = arcade.Text("", 810, screen_h - 140, PALETTE["ink"], 12, bold=True, font_name=FONT_SANS)
        self.verdict_text = arcade.Text("", 870, 72, PALETTE["red_dim"], 13, bold=True, font_name=FONT_HEADER)

        self.hovered_fact_summary: str | None = None
        self.tooltip_bg = (515, 104, 710, 96)
        self.tooltip_title = arcade.Text("ПОЛНЫЙ ТЕКСТ ЗАПИСИ:", 530, 104 + 96 - 18, PALETTE["red_dim"], 11, bold=True, font_name=FONT_CONDENSED)
        self.tooltip_text = arcade.Text("", 530, 104 + 96 - 36, PALETTE["ink"], 12, width=680, multiline=True, anchor_y="top", font_name=FONT_BODY)

        self.dossier_title = arcade.Text("", 460, screen_h - 165, PALETTE["red_dim"], 14, bold=True, font_name=FONT_HEADER)
        self.dossier_body = arcade.Text("", 460, screen_h - 198, PALETTE["ink"], 12, width=745, multiline=True, anchor_y="top", font_name=FONT_BODY)
        self.gromov_body = arcade.Text("", 75, screen_h - 165, PALETTE["ink"], 12, width=1110, multiline=True, anchor_y="top", font_name=FONT_BODY)

        self.char_texts: list[arcade.Text] = []
        self.dossier_char_btns: list[UIButton] = []
        self.fact_buttons: list[UIButton] = []
        self._fact_summary_cache: dict[str, str] = {}
        self.rebuild_items()

    def rebuild_items(self) -> None:
        self._fact_summary_cache = {f.fact_id: f.summary for f in self.state.facts}
        self.char_texts.clear()
        self.dossier_char_btns.clear()
        self.fact_buttons.clear()

        for b in self.tab_btns:
            is_act = b.action_id == f"tab:{self.active_tab}"
            b.bg_color = PALETTE["paper"] if is_act else PALETTE["paper_dark"]

        for idx, c in enumerate(self.state.characters.values()):
            y = self.screen_h - 162 - idx * 42
            status = "выбыл" if (not c.alive or c.exiled) else ("в КПЗ" if c.in_kpz else c.profession)
            key_mark = " [КЛЮЧ]" if c.has_key else ""
            label = f"• {c.name} ({status}){key_mark}"
            self.char_texts.append(arcade.Text(label, 55, y, PALETTE["ink"], 11, bold=True, font_name=FONT_BODY))

            is_sel = (c.char_id == self.selected_dossier_cid)
            self.dossier_char_btns.append(
                UIButton(
                    55, y - 8, 385, 35, f"{c.name} — глубина {c.unlocked_bg_stage}/3", f"dos:{c.char_id}",
                    bg_color=PALETTE["paper"] if is_sel else PALETTE["paper_dark"], font_size=11, font_name=FONT_SANS
                )
            )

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
            y = self.screen_h - 196 - idx * 46
            is_sel = fct.fact_id in self.selected_fact_ids
            prefix = "[✓] " if is_sel else "[  ] "
            bg = PALETTE["gold"] if is_sel else PALETTE["paper_dark"]
            short = fct.summary if len(fct.summary) <= 68 else fct.summary[:68].rstrip() + "…"
            self.fact_buttons.append(
                UIButton(515, y, 710, 38, prefix + short, f"fact:{fct.fact_id}", bg_color=bg, font_size=11, font_name=FONT_SANS, align_left=True)
            )

        # Обновление текста выбранного личного дела
        d_ch = self.state.characters.get(self.selected_dossier_cid)
        if d_ch:
            rel_txt = "Доверяет" if d_ch.player_relation >= 50 else ("Расположен" if d_ch.player_relation >= 20 else ("Настороже" if d_ch.player_relation >= -10 else "Враждебен"))
            self.dossier_title.text = f"ЛИЧНОЕ ДЕЛО: {d_ch.name.upper()} ({d_ch.profession})  |  Отношение: {rel_txt}"
            notes = d_ch.background_notes if d_ch.background_notes else [
                "Вы ещё не беседовали с этим жителем по душам. Нажмите «О себе» или «По душам» в окошке."
            ]
            self.dossier_body.text = "\n\n".join(f"— {n}" for n in notes)

        self.gromov_body.text = "\n\n".join(f"• {n}" for n in self.state.gromov_notes) if self.state.gromov_notes else "Материалов пока нет."

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        for b in self.tab_btns:
            b.on_mouse_motion(x, y)
        self.hovered_fact_summary = None
        if self.active_tab == "facts":
            self.scroll_up_btn.on_mouse_motion(x, y)
            self.scroll_down_btn.on_mouse_motion(x, y)
            self.compare_btn.on_mouse_motion(x, y)
            for b in self.fact_buttons:
                b.on_mouse_motion(x, y)
                if b.hovered:
                    _, fid = b.action_id.split(":", 1)
                    self.hovered_fact_summary = self._fact_summary_cache.get(fid)
        elif self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.close_btn.contains(x, y):
            return True
        for b in self.tab_btns:
            if b.contains(x, y):
                self.active_tab = b.action_id.split(":", 1)[1]
                self.rebuild_items()
                return False

        if self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                if b.contains(x, y):
                    self.selected_dossier_cid = b.action_id.split(":", 1)[1]
                    self.rebuild_items()
                    return False
            return False

        if self.active_tab == "gromov":
            return False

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
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ ЗАФИКСИРОВАНО!" if ok else "Связи не найдено"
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
        draw_dossier_panel(30, 30, self.screen_w - 60, self.screen_h - 60, title_bar=True)
        self.header_text.draw()
        self.close_btn.draw()
        for b in self.tab_btns:
            b.draw()

        if self.active_tab == "facts":
            self.page_info_text.draw()
            self.scroll_up_btn.draw()
            self.scroll_down_btn.draw()
            self.compare_btn.draw()
            self.verdict_text.draw()
            for t in self.char_texts:
                t.draw()
            for b in self.fact_buttons:
                b.draw()
            if self.hovered_fact_summary:
                bx, by, bw, bh = self.tooltip_bg
                draw_dossier_panel(bx, by, bw, bh, title_bar=False)
                self.tooltip_title.draw()
                self.tooltip_text.text = self.hovered_fact_summary
                self.tooltip_text.draw()
        elif self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                b.draw()
            self.dossier_title.draw()
            self.dossier_body.draw()
        elif self.active_tab == "gromov":
            self.gromov_body.draw()


class DayPhoneOverlay:
    """Дневной телефон-коммутатор: выбор до 6 свидетелей на смену."""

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
            screen_w // 2 + 50, 82, 325, 44, "Утвердить и вызвать 1-го →", "confirm",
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
            inc_tag = " [ЗАЯВЛ.]" if c.char_id in inc_visitors else ""
            bg = PALETTE["gold"] if in_q else PALETTE["paper_dark"]
            self.char_btns.append(
                UIButton(
                    self.screen_w // 2 - 375, y, 410, 36,
                    f"{num_str}{c.name}{inc_tag}", f"toggle:{c.char_id}",
                    bg_color=bg, font_size=12, font_name=FONT_SANS, align_left=True,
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


class RadioSwitchboardOverlay:
    """Радиостанция «Лён-В» / Полевой коммутатор 1986 года вместо анахроничной Nokia 3310."""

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
        # Бакелитовый / хаки корпус радиостанции 1986 года
        arcade.draw_lrbt_rectangle_filled(cx - 260, cx + 260, cy - 285, cy + 250, PALETTE["bakelite"])
        arcade.draw_lrbt_rectangle_outline(cx - 260, cx + 260, cy - 285, cy + 250, PALETTE["ink"], 4)
        # Янтарная шкала частот сверху
        arcade.draw_lrbt_rectangle_filled(cx - 235, cx + 235, cy + 154, cy + 230, (28, 24, 18))
        arcade.draw_lrbt_rectangle_outline(cx - 235, cx + 235, cy + 154, cy + 230, PALETTE["amber_dial"], 2)

        self.lcd_header.draw()
        self.status_lbl.draw()
        for b in self.top_btns:
            b.draw()
        for b in self.target_btns:
            b.draw()


# Псевдоним совместимости
NokiaNightPhoneOverlay = RadioSwitchboardOverlay
