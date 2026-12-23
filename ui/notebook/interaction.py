"""Обработка мыши и колёсика для раскрытой папки дела № 14/86."""

from __future__ import annotations

from ui.widgets import CrispText


class NotebookInteraction:
    """Миксин ввода: hover-подсказки, колёсико мыши и нажатия по вкладкам."""

    def on_mouse_scroll(self, x: float, y: float, _scroll_x: float, scroll_y: float) -> bool:
        if self.active_tab == "dossier":
            return self.dossier_tab.on_mouse_scroll(x, y, scroll_y)
        if self.active_tab == "facts":
            if self.facts_tab.filter_menu_open:
                return False
            if self.facts_tab.scroll.scroll_by(scroll_y):
                self.scroll_offset = self.facts_tab.scroll.offset
                self._update_scroll()
                return True
        if self.active_tab == "leads":
            if scroll_y > 0 and self.leads_page > 0:
                self.leads_page -= 1
                self._update_pagination()
                return True
            if scroll_y < 0 and self.leads_tab.next_btn.enabled:
                self.leads_page += 1
                self._update_pagination()
                return True
        return False

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.tab_strip.on_mouse_motion(x, y)
        hover_items: list = [self.close_btn]
        extras: list[tuple[CrispText, tuple[float, float, float, float]]] = []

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
        if not self._frame_rect.contains(x, y):
            return True

        hit_tab = self.tab_strip.hit_test(x, y)
        if hit_tab:
            self.active_tab = hit_tab
            self.tab_strip.active_key = hit_tab
            if self.active_tab == "gromov":
                self.state.unseen_gromov = False
            if self._facts_tab is not None:
                self._facts_tab.filter_menu_open = False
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
                return False
            if self.leads_tab.next_btn.contains(x, y):
                self.leads_page += 1
                self._update_pagination()
                return False
            for b in self.leads_tab.lead_btns + self.leads_tab.clue_btns:
                if b.contains(x, y):
                    self.leads_tab.select_item(b.action_id)
                    return False
            return False

        if self.active_tab == "dossier":
            for row in self.dossier_tab.row_items:
                if row.contains(x, y):
                    self.selected_dossier_cid = row.action_id.split(":", 1)[1]
                    self.dos_page = 0
                    self.mark_dirty()
                    return False
            for b in self.dossier_tab.tag_btns:
                if b.contains(x, y) and self.selected_dossier_cid:
                    _, tag_val = b.action_id.split(":", 1)
                    self.desk_ctrl.set_player_tag(self.selected_dossier_cid, tag_val)
                    self.mark_dirty()
                    return False
            hit_sub = self.dossier_tab.sub_control.hit_test(x, y)
            if hit_sub:
                self.dos_sub_mode = hit_sub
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
            return False

        if self.active_tab == "board":
            return False

        # Вкладка «Сверка показаний»
        if self.facts_tab.facts_filter_btn.contains(x, y):
            self.facts_tab.toggle_filter_menu()
            self._update_scroll()
            return False

        if self.facts_tab.filter_menu_open:
            for b in self.facts_tab.filter_btns:
                if b.contains(x, y):
                    self.facts_tab.filter_menu_open = False
                    if b.action_id == "facts_filter_clear":
                        self._update_facts_filter(None)
                    else:
                        cid = b.action_id.split(":", 1)[1]
                        self._update_facts_filter(cid)
                    return False
            self.facts_tab.filter_menu_open = False
            self._update_scroll()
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
                self.verdict_text.text = "Выберите две записи для сравнения."
                self.verdict_text.color = PALETTE_WARN
            else:
                f1, f2 = self.selected_fact_ids
                ok = self.desk_ctrl.compare_notebook_facts(f1, f2)
                if ok:
                    self.verdict_text.text = "Противоречие зафиксировано в деле."
                    self.verdict_text.color = PALETTE_OK
                else:
                    self.verdict_text.text = "Явного противоречия между записями не найдено."
                    self.verdict_text.color = PALETTE_SOFT
                self.selected_fact_ids.clear()
                self.mark_dirty()
            return False

        for row in self.facts_tab.fact_buttons:
            if row.contains(x, y):
                _, fid = row.action_id.split(":", 1)
                self._select_fact(fid)
                return False

        return False


from ui.widgets.palette import PALETTE as _P

PALETTE_OK = _P["ok_green"]
PALETTE_WARN = _P["warn_amber"]
PALETTE_SOFT = _P["ink_soft"]
