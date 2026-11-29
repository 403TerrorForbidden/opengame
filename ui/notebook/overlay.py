"""
Единый журнал дела № 14/86: координатор 5 вкладок с ярлычками и JSON-настройкой геометрии."""

import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from core.rules import find_contradiction_pairs_for_char
from data.config_loader import get_ui_layout_section
from ui.notebook.board_tab import BoardTabView
from ui.notebook.dossier_tab import DossierTabView
from ui.notebook.facts_tab import FactsTabView
from ui.notebook.gromov_tab import GromovTabView
from ui.notebook.leads_tab import LeadsTabView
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
    draw_dossier_panel,
    draw_stamp_oval,
)


def _rect4(val, default: tuple[int, int, int, int]) -> tuple[int, int, int, int]:
    if isinstance(val, (list, tuple)) and len(val) >= 4:
        return (int(val[0]), int(val[1]), int(val[2]), int(val[3]))
    return default


class NotebookOverlay:
    """Единый журнал дела № 14/86: 5 вкладок с ярлычками, досье, записки Громова, печать РОВД и подсказки."""

    def __init__(
        self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int
    ):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.active_tab = "dossier"  # "dossier" | "leads" | "board" | "gromov" | "facts"
        self.selected_fact_ids: list[str] = []
        self.facts_filter_cid: str | None = None
        self.scroll_offset = 0
        self.page_size = 6
        self.selected_dossier_cid: str = next(iter(state.characters.keys()), "")
        self.dos_sub_mode: str = "bio"  # "bio" | "facts"
        self.dos_page = 0
        self.leads_page = 0
        self.selected_gromov_chapter: int = max(
            1, min(8, int(getattr(state, "gromov_chapter", 1) or 1))
        )
        self.tooltip = HoverTooltip(screen_w, screen_h)

        # Флаг необходимости полной пересборки: выставляется при изменении данных,
        # а сама пересборка выполняется один раз в draw().
        self._dirty = True

        cfg = get_ui_layout_section("notebook_overlay")
        close_rect = _rect4(cfg.get("close_btn"), (screen_w - 196, screen_h - 68, 148, 34))
        compare_rect = _rect4(cfg.get("compare_btn"), (492, 48, 340, 38))
        auto_rect = _rect4(cfg.get("auto_contradict_btn"), (474, 48, 412, 36))
        tooltip_rect = _rect4(cfg.get("tooltip_bg"), (492, 98, 728, 102))
        self._auto_rect = auto_rect
        self._compare_rect = compare_rect
        self._tooltip_rect = tooltip_rect

        self.close_btn = UIButton(
            *close_rect,
            "Закрыть (ESC)",
            "close",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )

        default_tabs = [
            ("tab:dossier", 56, 224, "1. Досье жителей"),
            ("tab:leads", 288, 224, "2. Улики и зацепки"),
            ("tab:board", 520, 232, "3. Совет посёлка"),
            ("tab:gromov", 760, 232, "4. Записки Громова"),
            ("tab:facts", 1000, 230, "5. Протокол и сверка"),
        ]
        raw_tabs = cfg.get("tab_specs", default_tabs)
        self._tab_specs: list[tuple[str, int, int, str]] = [
            (str(t[0]), int(t[1]), int(t[2]), str(t[3])) for t in raw_tabs if len(t) >= 4
        ] or default_tabs
        self._tabs_y = int(cfg.get("tabs_y", screen_h - 112))
        self._tab_h = int(cfg.get("tab_h", 28))

        self._tab_labels: list[tuple[str, CrispText]] = [
            (
                aid,
                CrispText(
                    lbl,
                    tx + tw // 2,
                    self._tabs_y + self._tab_h // 2 + 1,
                    PALETTE["ink"],
                    12,
                    width=tw - 14,
                    anchor_x="center",
                    anchor_y="center",
                    bold=True,
                    font_name=FONT_HEADER,
                ),
            )
            for aid, tx, tw, lbl in self._tab_specs
        ]

        self.header_text = CrispText(
            "ДЕЛО № 14/86 // УГОЛОВНО-РОЗЫСКНОЕ ПРОИЗВОДСТВО «ЗАРЯ-12»",
            66,
            screen_h - 52,
            PALETTE["red_dim"],
            16,
            width=screen_w - 390,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.seal_lbl = CrispText(
            "РОВД\nЗАРЯ-12",
            screen_w - 246,
            screen_h - 52,
            (*PALETTE["stamp_red"], 195),
            12,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
            multiline=True,
            width=76,
        )
        self.verdict_text = CrispText(
            "",
            898,
            66,
            PALETTE["red_dim"],
            12,
            width=318,
            multiline=True,
            max_lines=2,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

        # Вкладки создаются лениво — при первом обращении к свойству
        self._dossier_tab: DossierTabView | None = None
        self._leads_tab: LeadsTabView | None = None
        self._board_tab: BoardTabView | None = None
        self._gromov_tab: GromovTabView | None = None
        self._facts_tab: FactsTabView | None = None

        self.char_texts: list[CrispText] = []
        self.dossier_char_btns: list[TypewriterActionItem] = []

    # --- Ленивые вкладки --------------------------------------------------
    @property
    def dossier_tab(self) -> DossierTabView:
        if self._dossier_tab is None:
            self._dossier_tab = DossierTabView(
                self.screen_w, self.screen_h, auto_contradict_rect=self._auto_rect
            )
        return self._dossier_tab

    @property
    def leads_tab(self) -> LeadsTabView:
        if self._leads_tab is None:
            self._leads_tab = LeadsTabView(self.screen_w, self.screen_h)
        return self._leads_tab

    @property
    def board_tab(self) -> BoardTabView:
        if self._board_tab is None:
            self._board_tab = BoardTabView(self.screen_w, self.screen_h)
        return self._board_tab

    @property
    def gromov_tab(self) -> GromovTabView:
        if self._gromov_tab is None:
            self._gromov_tab = GromovTabView(self.screen_w, self.screen_h)
        return self._gromov_tab

    @property
    def facts_tab(self) -> FactsTabView:
        if self._facts_tab is None:
            self._facts_tab = FactsTabView(
                self.screen_w,
                self.screen_h,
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

    def mark_dirty(self) -> None:
        """Отметить изменение данных — полная пересборка произойдёт в draw()."""
        self._dirty = True

    def rebuild_items(self) -> None:
        """Полная пересборка вкладок. Явный вызов всегда пересобирает (публичный API),
        а draw() вызывает её только при выставленном флаге _dirty."""
        self._dirty = False

        self.char_texts.clear()
        self.dossier_char_btns.clear()

        for idx, c in enumerate(self.state.characters.values()):
            y = self.screen_h - 166 - idx * 42
            status = (
                "выбыл" if (not c.alive or c.exiled) else ("в КПЗ" if c.in_kpz else c.profession)
            )
            key_mark = " [КЛЮЧ]" if c.has_key else ""
            full_side = f"• {c.name} ({status}){key_mark}"
            self.char_texts.append(
                CrispText(
                    full_side, 58, y, PALETTE["ink"], 12, width=398, bold=True, font_name=FONT_BODY
                )
            )

            tag_badge = ""
            if c.char_id in self.state.proven_cult_ids:
                tag_badge = "[УЛИЧЁН]"
            elif c.player_tag == "cult":
                tag_badge = "[СЕКТ.]"
            elif c.player_tag == "suspect":
                tag_badge = "[ПОДОЗР.]"
            elif c.player_tag == "cleared" or c.cleared_by_alibi:
                tag_badge = "[ЧИСТ]"

            pairs = find_contradiction_pairs_for_char(self.state.facts, c.char_id)
            mismatch_mark = (
                " [!]" if (pairs and c.char_id not in self.state.contradiction_targets) else ""
            )
            is_sel = c.char_id == self.selected_dossier_cid
            full_btn = f"{idx + 1:02d}. {c.name}{mismatch_mark}"
            self.dossier_char_btns.append(
                TypewriterActionItem(
                    56,
                    y - 8,
                    392,
                    32,
                    full_btn,
                    f"dos:{c.char_id}",
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=is_sel,
                    badge=tag_badge,
                    selected=is_sel,
                    tooltip_text=f"{c.name} ({status}){key_mark} {tag_badge}".strip(),
                )
            )

        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state,
            self.facts_filter_cid,
            self.scroll_offset,
            self.selected_fact_ids,
        )
        self.dos_page = self.dossier_tab.rebuild(
            self.state,
            self.selected_dossier_cid,
            self.dos_sub_mode,
            self.dos_page,
        )
        self.leads_page = self.leads_tab.rebuild(self.state, self.leads_page)
        self.board_tab.rebuild(self.state)
        if self.active_tab == "gromov":
            self.state.unseen_gromov = False
        self.selected_gromov_chapter = self.gromov_tab.rebuild(
            self.state, self.selected_gromov_chapter
        )

    # --- Легковесные обновления (без полной пересборки) ---

    def _update_pagination(self) -> None:
        """Обновить только пагинацию — не пересоздавать кнопки персонажей."""
        self.leads_page = self.leads_tab.rebuild(self.state, self.leads_page)
        self.dos_page = self.dossier_tab.rebuild(
            self.state,
            self.selected_dossier_cid,
            self.dos_sub_mode,
            self.dos_page,
        )

    def _update_scroll(self) -> None:
        """Обновить только прокрутку фактов."""
        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state,
            self.facts_filter_cid,
            self.scroll_offset,
            self.selected_fact_ids,
        )

    def _update_facts_filter(self, cid: str | None) -> None:
        """Сменить фильтр фактов — обновить только вкладку протокола."""
        self.facts_filter_cid = cid
        self.scroll_offset = 0
        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state,
            self.facts_filter_cid,
            self.scroll_offset,
            self.selected_fact_ids,
        )

    def _select_fact(self, fid: str) -> None:
        """Переключить выделение факта — обновить только вкладку протокола."""
        if fid in self.selected_fact_ids:
            self.selected_fact_ids.remove(fid)
        else:
            if len(self.selected_fact_ids) >= 2:
                self.selected_fact_ids.pop(0)
            self.selected_fact_ids.append(fid)
        self.facts_filter_cid, self.scroll_offset = self.facts_tab.rebuild(
            self.state,
            self.facts_filter_cid,
            self.scroll_offset,
            self.selected_fact_ids,
        )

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
            if (
                self.dossier_tab.auto_contradict_btn.visible
                and self.dossier_tab.auto_contradict_btn.contains(x, y)
                and self.dossier_tab.current_auto_pair
            ):
                ok = self.desk_ctrl.compare_notebook_facts(*self.dossier_tab.current_auto_pair)
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ ЗАФИКСИРОВАНО!" if ok else "Не найдено"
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

    def _draw_folder_tabs(self) -> None:
        base_y = self._tabs_y
        tab_h = self._tab_h
        brd = PALETTE["folder_dark"]
        arcade.draw_line(46, base_y, self.screen_w - 46, base_y, brd, 2)
        for aid, tx, tw, _lbl in self._tab_specs:
            is_act = aid.split(":", 1)[1] == self.active_tab
            fill = PALETTE["paper"] if is_act else PALETTE["paper_dark"]
            y_top = base_y + tab_h + (2 if is_act else 0)
            y_bot = base_y - (2 if is_act else 0)
            poly = [(tx, y_bot), (tx + 6, y_top), (tx + tw - 6, y_top), (tx + tw, y_bot)]
            arcade.draw_polygon_filled(poly, fill)
            arcade.draw_line(tx, base_y, tx + 6, y_top, brd, 2)
            arcade.draw_line(tx + 6, y_top, tx + tw - 6, y_top, brd, 2)
            arcade.draw_line(tx + tw - 6, y_top, tx + tw, base_y, brd, 2)
            if is_act:
                arcade.draw_line(tx + 8, y_top - 2, tx + tw - 8, y_top - 2, PALETTE["stamp_red"], 2)
        for aid, txt_obj in self._tab_labels:
            tab_key = aid.split(":", 1)[1]
            is_act = tab_key == self.active_tab
            txt_obj.color = PALETTE["red_dim"] if is_act else PALETTE["ink_soft"]
            txt_obj.draw()
            if tab_key == "gromov" and getattr(self.state, "unseen_gromov", False):
                tx_spec = next(tx for a, tx, _tw, _l in self._tab_specs if a == aid)
                arcade.draw_circle_filled(
                    tx_spec + 18, self._tabs_y + tab_h // 2 + 1, 4, PALETTE["stamp_red"]
                )

    def draw(self) -> None:
        if self._dirty:
            self.rebuild_items()

        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (12, 10, 8, 200))
        arcade.draw_lrbt_rectangle_filled(
            18, self.screen_w - 18, 18, self.screen_h - 18, PALETTE["folder"]
        )
        arcade.draw_lrbt_rectangle_outline(
            18, self.screen_w - 18, 18, self.screen_h - 18, PALETTE["folder_dark"], 2
        )
        arcade.draw_lrbt_rectangle_filled(18, 42, 18, self.screen_h - 18, (148, 126, 88))
        arcade.draw_line(42, 18, 42, self.screen_h - 18, PALETTE["folder_dark"], 1)

        draw_dossier_panel(
            34,
            30,
            self.screen_w - 64,
            self.screen_h - 60,
            title_bar=True,
            ruled=True,
            margin_line=True,
        )
        for ry in (140, 290, 440, 590):
            arcade.draw_circle_filled(40, ry, 7, PALETTE["ink_soft"])
            arcade.draw_circle_filled(40, ry, 3, PALETTE["shadow"])
            arcade.draw_line(30, ry, 46, ry, PALETTE["paper_dark"], 2)

        draw_stamp_oval(
            self.screen_w - 246, self.screen_h - 52, 32, 17, (*PALETTE["stamp_red"], 175)
        )
        self.seal_lbl.draw()

        self.header_text.draw()
        self.close_btn.draw()
        self._draw_folder_tabs()

        if self.active_tab == "facts":
            self.facts_tab.draw(arcade, self.dossier_char_btns, self.verdict_text)
        elif self.active_tab == "leads":
            self.leads_tab.draw(arcade)
        elif self.active_tab == "dossier":
            self.dossier_tab.draw(
                arcade,
                self.state,
                self.selected_dossier_cid,
                self.dos_sub_mode,
                self.dossier_char_btns,
                self.verdict_text,
            )
        elif self.active_tab == "board":
            self.board_tab.draw(arcade)
        elif self.active_tab == "gromov":
            self.gromov_tab.draw(arcade)

        self.tooltip.draw()