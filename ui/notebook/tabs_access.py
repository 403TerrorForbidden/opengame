"""Ленивые вкладки раскрытой папки и совместимые прокси-свойства."""

from __future__ import annotations

from ui.notebook.board_tab import BoardTabView
from ui.notebook.dossier_tab import DossierTabView
from ui.notebook.facts_tab import FactsTabView
from ui.notebook.gromov_tab import GromovTabView
from ui.notebook.leads_tab import LeadsTabView


class NotebookTabAccess:
    """Миксин доступа к вкладкам: передаёт точные границы левой и правой страниц."""

    @property
    def dossier_tab(self) -> DossierTabView:
        if self._dossier_tab is None:
            self._dossier_tab = DossierTabView(
                self.screen_w,
                self.screen_h,
                content_rect=self._content_rect,
                left_page_rect=self._left_page_rect,
                right_page_rect=self._right_page_rect,
                loader=self._loader,
                auto_contradict_rect=self._auto_rect,
            )
        return self._dossier_tab

    @property
    def leads_tab(self) -> LeadsTabView:
        if self._leads_tab is None:
            self._leads_tab = LeadsTabView(
                self.screen_w,
                self.screen_h,
                content_rect=self._content_rect,
                left_page_rect=self._left_page_rect,
                right_page_rect=self._right_page_rect,
            )
        return self._leads_tab

    @property
    def board_tab(self) -> BoardTabView:
        if self._board_tab is None:
            self._board_tab = BoardTabView(
                self.screen_w,
                self.screen_h,
                content_rect=self._content_rect,
                left_page_rect=self._left_page_rect,
                right_page_rect=self._right_page_rect,
            )
        return self._board_tab

    @property
    def gromov_tab(self) -> GromovTabView:
        if self._gromov_tab is None:
            self._gromov_tab = GromovTabView(
                self.screen_w,
                self.screen_h,
                content_rect=self._content_rect,
                left_page_rect=self._left_page_rect,
                right_page_rect=self._right_page_rect,
            )
        return self._gromov_tab

    @property
    def facts_tab(self) -> FactsTabView:
        if self._facts_tab is None:
            self._facts_tab = FactsTabView(
                self.screen_w,
                self.screen_h,
                content_rect=self._content_rect,
                left_page_rect=self._left_page_rect,
                right_page_rect=self._right_page_rect,
                compare_btn_rect=self._compare_rect,
                tooltip_bg_rect=self._tooltip_rect,
            )
        return self._facts_tab

    # --- Совместимые прокси для существующих тестов и контроллеров ---
    @property
    def fact_buttons(self):
        return self.facts_tab.fact_buttons

    @property
    def scroll_up_btn(self):
        return self.facts_tab.scroll_up_btn

    @property
    def scroll_down_btn(self):
        return self.facts_tab.scroll_down_btn

    @property
    def facts_filter_btn(self):
        return self.facts_tab.facts_filter_btn

    @property
    def compare_btn(self):
        return self.facts_tab.compare_btn

    @property
    def tag_btns(self):
        return self.dossier_tab.tag_btns

    @property
    def dos_sub_btns(self):
        return self.dossier_tab.dos_sub_btns

    @property
    def auto_contradict_btn(self):
        return self.dossier_tab.auto_contradict_btn

    @property
    def gromov_ch_btns(self):
        return self.gromov_tab.ch_btns

    @property
    def gromov_ch_title(self):
        return self.gromov_tab.ch_title

    @property
    def gromov_ch_body(self):
        return self.gromov_tab.ch_body

    @property
    def dossier_body(self):
        return self.dossier_tab.dossier_body

    @property
    def dossier_facts_body(self):
        return self.dossier_tab.dossier_facts_body

    @property
    def dossier_facts_header(self):
        return self.dossier_tab.dossier_facts_header
