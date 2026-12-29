"""Раскрытая папка-скоросшиватель дела № 14/86 в духе Papers, Please.

5 верхних закладок, два бумажных листа на металлических кольцах,
никаких вложенных коробок, сокращений и авто-подсказок о противоречиях.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from ui.kit import TabStrip
from ui.layout import Rect, centered_rect, inset, split_h, split_v
from ui.notebook.interaction import NotebookInteraction
from ui.notebook.tabs_access import NotebookTabAccess
from ui.widgets import (
    FONT_BOOK,
    FONT_HEADER,
    PALETTE,
    CrispText,
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
    draw_binder_spread,
    draw_hairline,
)

if TYPE_CHECKING:
    from ui.notebook.board_tab import BoardTabView
    from ui.notebook.dossier_tab import DossierTabView
    from ui.notebook.facts_tab import FactsTabView
    from ui.notebook.gromov_tab import GromovTabView
    from ui.notebook.leads_tab import LeadsTabView


class NotebookOverlay(NotebookTabAccess, NotebookInteraction):
    """Раскрытая папка дела: Досье · Улики · Совет · Громов · Сверка."""

    def __init__(
        self,
        state: GameState,
        desk_ctrl: DeskAndEveningController,
        screen_w: int,
        screen_h: int,
        *,
        loader=None,
    ):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self._loader = loader

        self.active_tab = "dossier"
        self.selected_fact_ids: list[str] = []
        self.facts_filter_cid: str | None = None
        self.scroll_offset = 0
        self.page_size = 6
        self.selected_dossier_cid: str = next(iter(state.characters.keys()), "")
        self.dos_sub_mode: str = "bio"
        self.dos_page = 0
        self.leads_page = 0
        self.selected_gromov_chapter: int = max(
            1, min(8, int(getattr(state, "gromov_chapter", 1) or 1))
        )
        self.tooltip = HoverTooltip(screen_w, screen_h)
        self._dirty = True
        self._dirty_all = True

        # Адаптивная раскрытая папка на столе
        self._frame_rect = centered_rect(
            screen_w, screen_h, 1180, 668, margin_x=22, margin_y=18
        )
        self._header_h = 84
        self._spine_ratio = 0.44
        fr = self._frame_rect
        self._spine_x = int(fr.x + round(fr.w * self._spine_ratio))
        page_top = fr.top - self._header_h
        page_bottom = fr.y + 14

        # Чистая геометрия двух страниц с безопасным отступом от металлических колец
        self._left_page_rect = Rect(
            fr.x + 28,
            page_bottom + 14,
            max(120, self._spine_x - fr.x - 54),
            max(120, page_top - page_bottom - 28),
        )
        self._right_page_rect = Rect(
            self._spine_x + 26,
            page_bottom + 14,
            max(120, fr.right - self._spine_x - 54),
            max(120, page_top - page_bottom - 28),
        )
        self._content_rect = Rect(
            self._left_page_rect.x,
            self._left_page_rect.y,
            self._right_page_rect.right - self._left_page_rect.x,
            self._left_page_rect.h,
        )

        # Заголовок папки и 5 закладок сверху
        top_strip = inset(
            Rect(fr.x, fr.top - self._header_h + 6, fr.w, self._header_h - 6),
            left=20,
            right=20,
            top=4,
            bottom=4,
        )
        hdr_r, tabs_r = split_v(top_strip, [34, 34], gap=4)
        title_r, close_r = split_h(hdr_r, [-1, 128], gap=12)

        self.header_text = CrispText(
            "ДЕЛО № 14/86 · СОВХОЗ «ЗАРЯ-12»",
            title_r.x,
            title_r.cy,
            PALETTE["paper"],
            15,
            width=max(160, int(title_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.close_btn = UIButton(
            close_r.x,
            close_r.y + 1,
            close_r.w,
            32,
            "Закрыть",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["folder_dark"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.tab_strip = TabStrip(
            tabs_r.x,
            tabs_r.y,
            tabs_r.w,
            tabs_r.h,
            [
                ("dossier", "Досье жителей"),
                ("leads", "Улики и зацепки"),
                ("board", "Совет посёлка"),
                ("gromov", "Записки Громова"),
                ("facts", "Сверка показаний"),
            ],
            self.active_tab,
            font_size=12,
            gap=10,
        )

        self._auto_rect = (0, 0, 120, 32)
        self._compare_rect = (0, 0, 220, 38)
        self._tooltip_rect = (0, 0, 320, 80)

        self.verdict_text = CrispText(
            "",
            0,
            0,
            PALETTE["ok_green"],
            12,
            width=360,
            multiline=True,
            max_lines=3,
            anchor_y="top",
            bold=True,
            font_name=FONT_HEADER,
        )

        self._dossier_tab: DossierTabView | None = None
        self._leads_tab: LeadsTabView | None = None
        self._board_tab: BoardTabView | None = None
        self._gromov_tab: GromovTabView | None = None
        self._facts_tab: FactsTabView | None = None

        self.char_texts: list[CrispText] = []
        self.dossier_char_btns: list[TypewriterActionItem] = []

    def mark_dirty(self) -> None:
        self._dirty = True

    def _sync_compat_char_btns(self) -> None:
        self.dossier_char_btns.clear()
        for idx, c in enumerate(self.state.characters.values()):
            is_sel = c.char_id == self.selected_dossier_cid
            self.dossier_char_btns.append(
                TypewriterActionItem(
                    0,
                    0,
                    180,
                    28,
                    f"{idx + 1:02d}. {c.name}",
                    f"dos:{c.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    selected=is_sel,
                    flat_row=True,
                )
            )

    def _rebuild_active_tab(self) -> None:
        self._dirty = False
        self.tab_strip.active_key = self.active_tab
        self.tab_strip.set_dot("gromov", bool(getattr(self.state, "unseen_gromov", False)))
        if self.active_tab == "dossier":
            self.dos_page = self.dossier_tab.rebuild(
                self.state, self.selected_dossier_cid, self.dos_sub_mode, self.dos_page
            )
        elif self.active_tab == "leads":
            self.leads_page = self.leads_tab.rebuild(self.state, self.leads_page)
        elif self.active_tab == "board":
            self.board_tab.rebuild(self.state)
        elif self.active_tab == "gromov":
            self.state.unseen_gromov = False
            self.tab_strip.set_dot("gromov", False)
            self.selected_gromov_chapter = self.gromov_tab.rebuild(
                self.state, self.selected_gromov_chapter
            )
        elif self.active_tab == "facts":
            self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
                self.state, self.facts_filter_cid, self.scroll_offset, self.selected_fact_ids
            )

    def rebuild_items(self) -> None:
        self._dirty = False
        self._dirty_all = False
        self._sync_compat_char_btns()
        self.tab_strip.active_key = self.active_tab
        self.tab_strip.set_dot("gromov", bool(getattr(self.state, "unseen_gromov", False)))

        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state, self.facts_filter_cid, self.scroll_offset, self.selected_fact_ids
        )
        self.dos_page = self.dossier_tab.rebuild(
            self.state, self.selected_dossier_cid, self.dos_sub_mode, self.dos_page
        )
        self.leads_page = self.leads_tab.rebuild(self.state, self.leads_page)
        self.board_tab.rebuild(self.state)
        if self.active_tab == "gromov":
            self.state.unseen_gromov = False
            self.tab_strip.set_dot("gromov", False)
        self.selected_gromov_chapter = self.gromov_tab.rebuild(
            self.state, self.selected_gromov_chapter
        )

    def _update_pagination(self) -> None:
        if self.active_tab == "leads":
            self.leads_page = self.leads_tab.rebuild(self.state, self.leads_page)
        elif self.active_tab == "dossier":
            self.dos_page = self.dossier_tab.rebuild(
                self.state, self.selected_dossier_cid, self.dos_sub_mode, self.dos_page
            )

    def _update_scroll(self) -> None:
        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state, self.facts_filter_cid, self.scroll_offset, self.selected_fact_ids
        )

    def _update_facts_filter(self, cid: str | None) -> None:
        self.facts_filter_cid = cid
        self.scroll_offset = 0
        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state, self.facts_filter_cid, self.scroll_offset, self.selected_fact_ids
        )

    def _select_fact(self, fid: str) -> None:
        fact = next((f for f in self.state.facts if f.fact_id == fid), None)
        if fact is not None and getattr(fact, "compromised", False):
            return
        if fid in self.selected_fact_ids:
            self.selected_fact_ids.remove(fid)
        else:
            if len(self.selected_fact_ids) >= 2:
                self.selected_fact_ids.pop(0)
            self.selected_fact_ids.append(fid)
        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state, self.facts_filter_cid, self.scroll_offset, self.selected_fact_ids
        )

    def draw(self) -> None:
        if self._dirty:
            if self._dirty_all:
                self.rebuild_items()
            else:
                self._rebuild_active_tab()
        if arcade is None:
            return

        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (12, 10, 8, 204))
        fr = self._frame_rect
        draw_binder_spread(
            fr.x,
            fr.y,
            fr.w,
            fr.h,
            spine_ratio=self._spine_ratio,
            header_h=self._header_h,
            show_rings=True,
        )
        # Тёмный корешок заголовка папки
        arcade.draw_lrbt_rectangle_filled(
            fr.x + 2, fr.right - 2, fr.top - 42, fr.top - 2, PALETTE["folder_dark"]
        )
        draw_hairline(
            fr.x + 12, fr.top - 42, fr.right - 12, fr.top - 42, PALETTE["gold"], 1
        )
        self.header_text.draw()
        self.close_btn.draw()
        self.tab_strip.draw()

        if self.active_tab == "dossier":
            self.dossier_tab.draw(
                arcade,
                self.state,
                self.selected_dossier_cid,
                self.dos_sub_mode,
                self.dossier_char_btns,
                self.verdict_text,
            )
        elif self.active_tab == "leads":
            self.leads_tab.draw(arcade)
        elif self.active_tab == "board":
            self.board_tab.draw(arcade)
        elif self.active_tab == "gromov":
            self.gromov_tab.draw(arcade)
        elif self.active_tab == "facts":
            self.facts_tab.draw(arcade, self.dossier_char_btns, self.verdict_text)

        self.tooltip.draw()
