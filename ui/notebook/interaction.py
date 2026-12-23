"""
Обработка мыши журнала дела № 14/86 (вынесено из ui/notebook/overlay.py).
"""

from ui.widgets import CrispText


class NotebookInteraction:
    """Миксин ввода: hover-подсказки и обработка нажатий по вкладкам."""

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        hover_items: list = [self.close_btn]
        extras: list[tuple[CrispText, tuple[float, float, float, float]]] = [
            (self.header_text, (56, self.screen_h - 68, self.screen_w - 290, self.screen_h - 36)),
        ]
        if self.active_tab == "facts":
            hover_items.extend(self.facts_tab.on_mouse_motion(x, y, self.dossier_char_btns))
        elif self.active_tab == "dossier":
            h_items, h_extras = self.dossier_tab.on_mouse_motion(x, y, self.dossier_char_btns)
            hover_items.extend(h_items)
            extras.extend(h_extras)
        elif self.active_tab == "leads":
            h_items, h_extras = self.leads_tab.on_mouse_motion(x, y)
            hover_items.extend(h_items)
            extras.extend(h_extras)
        elif self.active_tab == "board":
            extras.extend(self.board_tab.get_hover_extras())
        elif self.active_tab == "gromov":
            h_items, h_extras = self.gromov_tab.on_mouse_motion(x, y)
            hover_items.extend(h_items)
            extras.extend(h_extras)

        self.tooltip.update_from_items(hover_items, x, y, extra_texts=extras)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.close_btn.contains(x, y):
            return True
        tab_y0, tab_y1 = self._tabs_y, self._tabs_y + self._tab_h + 4
        if tab_y0 <= y <= tab_y1:
            for aid, tx, tw, _lbl in self._tab_specs:
                if tx <= x <= tx + tw:
                    self.active_tab = aid.split(":", 1)[1]
                    if self.active_tab == "gromov":
                        self.state.unseen_gromov = False
                    self.verdict_text.text = ""
                    self.tooltip.clear()
                    self.mark_dirty()
                    return False



        if self.active_tab == "gromov":
            for b in self.gromov_tab.ch_btns:
                if b.contains(x, y):
                    self.selected_gromov_chapter = int(b.action_id.split(":", 1)[1])
                    self.mark_dirty()
                    return False
            return False

        if self.active_tab == "leads":
            if self.leads_tab.prev_btn.contains(x, y):
                self.leads_page = max(0, self.leads_page - 1)
                self._update_pagination()
            elif self.leads_tab.next_btn.contains(x, y):
                self.leads_page += 1
                self._update_pagination()
            return False

        if self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                if b.contains(x, y):
                    self.selected_dossier_cid = b.action_id.split(":", 1)[1]
                    self.dos_page = 0
                    self.mark_dirty()
                    return False
            for b in self.dossier_tab.tag_btns:
                if b.contains(x, y) and self.selected_dossier_cid:
                    _, tag_val = b.action_id.split(":", 1)
                    self.desk_ctrl.set_player_tag(self.selected_dossier_cid, tag_val)
                    self.mark_dirty()
                    return False
            for b in self.dossier_tab.dos_sub_btns:
                if b.contains(x, y):
                    self.dos_sub_mode = b.action_id.split(":", 1)[1]
                    self.dos_page = 0
                    self._update_pagination()
                    return False
            if self.dossier_tab.dos_prev_btn.contains(x, y):
                self.dos_page = max(0, self.dos_page - 1)
                self._update_pagination()
                return False
            if self.dossier_tab.dos_next_btn.contains(x, y):
                self.dos_page += 1
                self._update_pagination()
                return False
            if self.dossier_tab.auto_contradict_btn.visible and self.dossier_tab.auto_contradict_btn.contains(x, y):
                # Ручная сверка: игрок сам выбирает две записи во вкладке «Протокол ночи».
                self.active_tab = "facts"
                self._update_facts_filter(self.selected_dossier_cid or None)
                self.verdict_text.text = "Выделите 2 записи об одном жителе и нажмите «Сверить»."
                self.mark_dirty()
                return False
            return False

        if self.active_tab == "board":
            return False

        if self.facts_tab.facts_filter_btn.contains(x, y):
            self._update_facts_filter(None)
            return False
        for b in self.dossier_char_btns:
            if b.contains(x, y):
                cid = b.action_id.split(":", 1)[1]
                self._update_facts_filter(None if self.facts_filter_cid == cid else cid)
                return False
        if self.facts_tab.scroll_up_btn.contains(x, y):
            self.scroll_offset = max(0, self.scroll_offset - 1)
            self._update_scroll()
            return False
        if self.facts_tab.scroll_down_btn.contains(x, y):
            self.scroll_offset += 1
            self._update_scroll()
            return False

        if self.facts_tab.compare_btn.contains(x, y):
            if len(self.selected_fact_ids) != 2:
                self.verdict_text.text = "Выделите ровно 2 записи!"
            else:
                f1, f2 = self.selected_fact_ids
                ok = self.desk_ctrl.compare_notebook_facts(f1, f2)
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ ЗАФИКСИРОВАНО!" if ok else "Связи не найдено"
                self.selected_fact_ids.clear()
                self.mark_dirty()
            return False

        for b in self.facts_tab.fact_buttons:
            if b.contains(x, y):
                _, fid = b.action_id.split(":", 1)
                self._select_fact(fid)
                return False

        return False

