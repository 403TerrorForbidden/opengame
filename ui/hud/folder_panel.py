"""Правая картонная папка допроса в духе Papers, Please: 3 закладки и чистые строки без рамок."""

from __future__ import annotations

from core.entities import Character, DialogueChoice, DialogueTopic, GameState
from ui.presenters.investigation_vm import build_tactic_disabled_reason
from ui.widgets import (
    FONT_BOOK,
    FONT_HEADER,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    draw_folder_with_tabs,
    draw_hairline,
)


class DutyFolderPanel:
    """Физическая папка дела с тремя закладками («Вопросы», «Улики», «Воздействие»)."""

    def __init__(
        self,
        folder_rect: tuple[int, int, int, int],
        tab_h: int = 28,
        tab_labels: list[str] | None = None,
    ):
        self.folder_rect = tuple(folder_rect)
        fx, fy, fw, fh = self.folder_rect
        f_top = fy + fh

        self.active_tab: str = "ask"
        self.topic_slots: list[DialogueTopic] = []
        self.choice_buttons: list[TypewriterActionItem] = []
        self._choice_full_labels: dict[str, str] = {}

        self.choice_header_lbl = CrispText(
            "Выберите ваш ответ",
            fx + 18,
            f_top - 16,
            PALETTE["red_dim"],
            12,
            width=fw - 36,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.choice_back_btn = TypewriterActionItem(
            fx + 18,
            fy + 8,
            fw - 36,
            26,
            "Вернуться к вопросам",
            "clear_choices",
            font_size=12,
            font_name=FONT_HEADER,
            align="center",
            flat_row=True,
        )

        labels = (
            tab_labels
            if (tab_labels and len(tab_labels) >= 3)
            else ["Вопросы", "Улики", "Воздействие"]
        )
        self._tab_h = max(26, int(tab_h))
        tab_w = (fw - 36) // 3
        self._tab_specs: list[tuple[str, int, int, str]] = [
            ("hud_tab:ask", fx + 14, tab_w, labels[0]),
            ("hud_tab:evidence", fx + 14 + tab_w + 4, tab_w, labels[1]),
            ("hud_tab:pressure", fx + 14 + (tab_w + 4) * 2, tab_w, labels[2]),
        ]
        self.tab_rects: list[tuple[str, int, int, int, int]] = [
            (aid, tx, f_top, tw, self._tab_h) for aid, tx, tw, _ in self._tab_specs
        ]
        self._tab_labels = [
            (
                aid,
                CrispText(
                    lbl,
                    tx + tw // 2,
                    f_top + self._tab_h // 2 - 1,
                    PALETTE["ink"],
                    12,
                    width=tw - 10,
                    anchor_x="center",
                    anchor_y="center",
                    bold=True,
                    font_name=FONT_HEADER,
                ),
            )
            for aid, tx, tw, lbl in self._tab_specs
        ]

        self.tactic_buttons: list[TypewriterActionItem] = []
        self._btn_by_action: dict[str, TypewriterActionItem] = {}
        self._btn_tab: dict[str, str] = {}
        self._topic_btns: list[TypewriterActionItem] = []

        self._build_tactic_buttons()
        self.set_active_tab("ask")

    def _add_tactic_item(
        self,
        tab: str,
        x: int,
        y: int,
        w: int,
        h: int,
        label: str,
        act: str,
        danger: bool = False,
        font_name: tuple = FONT_BOOK,
        align: str = "left",
        bold: bool = False,
        text_color: tuple | None = None,
    ) -> TypewriterActionItem:
        item = TypewriterActionItem(
            x,
            y,
            w,
            h,
            label,
            act,
            danger=danger,
            font_size=12,
            font_name=font_name,
            align=align,
            bold=bold,
            text_color=text_color,
            flat_row=True,
        )
        self.tactic_buttons.append(item)
        self._btn_by_action[act] = item
        self._btn_tab[act] = tab
        return item

    def _build_tactic_buttons(self) -> None:
        fx, fy, fw, fh = self.folder_rect
        f_top = fy + fh
        pad_x = fx + 16
        inner_w = fw - 32

        bottom_btn_y = fy + 8
        bottom_btn_h = 26
        mid_row_y = fy + 40
        mid_row_h = 27

        top_area_top = f_top - 10
        top_area_bottom = mid_row_y + mid_row_h + 6
        row_step = max(24, (top_area_top - top_area_bottom) // 3)
        row_h = max(22, row_step - 1)
        r0 = top_area_top - row_h
        r1 = r0 - row_step
        r2 = r1 - row_step

        # Вкладка «Вопросы»
        for i, (act, lbl) in enumerate(
            (
                ("topic_slot:0", "Вопрос по делу"),
                ("topic_slot:1", "Деталь показаний"),
                ("topic_slot:2", "Личный разговор"),
            )
        ):
            item = self._add_tactic_item("ask", pad_x, r0 - i * row_step, inner_w, row_h, lbl, act)
            self._topic_btns.append(item)

        col3_w = (inner_w - 16) // 3
        self._add_tactic_item(
            "ask", pad_x, mid_row_y, col3_w, mid_row_h, "Первая половина", "ask_h1", align="center"
        )
        self._add_tactic_item(
            "ask",
            pad_x + col3_w + 8,
            mid_row_y,
            col3_w,
            mid_row_h,
            "Вторая половина",
            "ask_h2",
            align="center",
        )
        self._add_tactic_item(
            "ask",
            pad_x + (col3_w + 8) * 2,
            mid_row_y,
            inner_w - (col3_w + 8) * 2,
            mid_row_h,
            "Кого видели",
            "ask_sightings",
            align="center",
        )

        # Вкладка «Улики»
        self._add_tactic_item("evidence", pad_x, r0, inner_w, row_h, "Очная ставка по записи", "confront")
        self._add_tactic_item("evidence", pad_x, r1, col3_w, row_h, "Показать", "show_clue", align="center")
        self._add_tactic_item(
            "evidence",
            pad_x + col3_w + 8,
            r1,
            col3_w,
            row_h,
            "Проверить",
            "verify_clue",
            align="center",
        )
        self._add_tactic_item(
            "evidence",
            pad_x + (col3_w + 8) * 2,
            r1,
            inner_w - (col3_w + 8) * 2,
            row_h,
            "Отдать",
            "give_clue",
            danger=True,
            align="center",
        )
        self._add_tactic_item("evidence", pad_x, r2, inner_w, row_h, "Предъявить зацепку", "show_lead")
        self._add_tactic_item(
            "evidence",
            pad_x,
            mid_row_y,
            inner_w,
            mid_row_h,
            "Прижать уликой",
            "blackmail",
            danger=True,
            align="center",
        )

        # Вкладка «Воздействие»
        col2_w = (inner_w - 14) // 2
        self._add_tactic_item("pressure", pad_x, r0, col2_w, row_h, "Предложить водку", "bribe_vodka")
        self._add_tactic_item("pressure", pad_x + col2_w + 14, r0, col2_w, row_h, "Вручить подарок", "gift")
        self._add_tactic_item("pressure", pad_x, r1, col2_w, row_h, "Проявить симпатию", "flirt")
        self._add_tactic_item("pressure", pad_x + col2_w + 14, r1, col2_w, row_h, "Блефовать", "bluff")
        self._add_tactic_item(
            "pressure", pad_x, mid_row_y, col2_w, mid_row_h, "Нажим силой", "force", danger=True, align="center"
        )
        self._add_tactic_item(
            "pressure",
            pad_x + col2_w + 14,
            mid_row_y,
            col2_w,
            mid_row_h,
            "Отправить в КПЗ",
            "kpz",
            danger=True,
            align="center",
        )

        # Нижняя строка смены свидетеля
        self._add_tactic_item(
            "always",
            pad_x,
            bottom_btn_y,
            inner_w,
            bottom_btn_h,
            "Следующий свидетель",
            "next_visitor",
            font_name=FONT_HEADER,
            align="center",
            bold=True,
            text_color=PALETTE["red_dim"],
        )

    def set_active_tab(self, tab: str) -> None:
        if tab not in ("ask", "evidence", "pressure"):
            return
        self.active_tab = tab
        self.sync_tab_visibility()

    def sync_tab_visibility(self) -> None:
        showing_choices = bool(self.choice_buttons) and self.active_tab == "ask"
        for b in self.tactic_buttons:
            tab = self._btn_tab.get(b.action_id, "ask")
            b.visible = not showing_choices and tab in ("always", self.active_tab)
        for b in self.choice_buttons:
            b.visible = showing_choices
        self.choice_back_btn.visible = showing_choices

    def sync_topics(self, topics: list[DialogueTopic]) -> None:
        self.topic_slots = list(topics[:3])
        for idx, btn in enumerate(self._topic_btns):
            if idx < len(self.topic_slots):
                t = self.topic_slots[idx]
                btn.action_id = f"topic:{t.topic_id}"
                self._btn_tab[btn.action_id] = "ask"
                btn.set_badge("Новое" if t.is_new else "", PALETTE["stamp_red"])
                btn.set_label(
                    t.button_label,
                    tooltip_text=t.button_label if len(t.button_label) > 36 else "",
                )
            else:
                btn.action_id = f"topic_slot:{idx}"
                self._btn_tab[btn.action_id] = "ask"
                btn.set_badge("")
                btn.set_label("—", tooltip_text="")
        self.sync_tab_visibility()

    def set_dialogue_choices(self, choices: list[DialogueChoice] | None) -> None:
        self.choice_buttons.clear()
        self._choice_full_labels.clear()
        if not choices:
            self.sync_tab_visibility()
            return
        self.active_tab = "ask"
        fx, fy, fw, fh = self.folder_rect
        f_top = fy + fh
        pad_x = fx + 16
        inner_w = fw - 32
        avail_h = max(78, fh - 68)
        step = avail_h // 3
        btn_h = max(24, step - 2)
        start_y = f_top - 30 - btn_h

        for i, ch in enumerate(choices[:3]):
            by = start_y - i * step
            is_press = ch.tone == "press"
            act_id = f"choice:{ch.choice_id}"
            self._choice_full_labels[act_id] = ch.label
            self.choice_buttons.append(
                TypewriterActionItem(
                    pad_x,
                    by,
                    inner_w,
                    btn_h,
                    f"{i + 1}. {ch.label}",
                    act_id,
                    danger=is_press,
                    font_size=12,
                    font_name=FONT_BOOK,
                    align="left",
                    tooltip_text=ch.label,
                    flat_row=True,
                )
            )
        self.sync_tab_visibility()

    def sync_button_states(self, state: GameState, visitor: Character | None) -> None:
        has_v = visitor is not None
        actions_left = int(state.visitor_actions_left)
        has_clues = any(c.discovered_by_player for c in state.clues.values())
        has_leads = any(ld.discovered for ld in state.leads.values())

        for idx, btn in enumerate(self._topic_btns):
            cost = self.topic_slots[idx].cost if idx < len(self.topic_slots) else 0
            ok = has_v and (cost == 0 or actions_left > 0)
            btn.set_enabled(ok)
            btn.tooltip_text = "" if ok else build_tactic_disabled_reason("topic", state, visitor)

        for act in ("ask_h1", "ask_h2", "ask_sightings"):
            ok = has_v and actions_left > 0
            btn = self._btn_by_action[act]
            btn.set_enabled(ok)
            btn.tooltip_text = "" if ok else build_tactic_disabled_reason(act, state, visitor)

        self._sync_btn("confront", has_v and actions_left > 0 and bool(state.facts), state, visitor)
        self._sync_btn("show_clue", has_v and actions_left > 0 and has_clues, state, visitor)
        self._sync_btn("verify_clue", has_v and actions_left > 0 and has_clues, state, visitor)
        self._sync_btn("give_clue", has_v and actions_left > 0 and has_clues, state, visitor)
        self._sync_btn("show_lead", has_v and actions_left > 0 and has_leads, state, visitor)
        self._sync_btn("blackmail", has_v and actions_left > 0 and has_clues, state, visitor)

        vodka_btn = self._btn_by_action["bribe_vodka"]
        vodka_btn.set_label(f"Водка ({state.vodka})")
        self._sync_btn("bribe_vodka", has_v and actions_left > 0 and state.vodka > 0, state, visitor)

        gift_btn = self._btn_by_action["gift"]
        gift_btn.set_label(f"Подарок ({len(state.gifts)})")
        self._sync_btn("gift", has_v and actions_left > 0 and len(state.gifts) > 0, state, visitor)

        self._sync_btn(
            "flirt",
            has_v and actions_left > 0 and visitor is not None and visitor.gender == "F",
            state,
            visitor,
        )
        self._sync_btn("force", has_v and actions_left > 0, state, visitor)
        self._sync_btn("bluff", has_v and actions_left > 0, state, visitor)
        self._sync_btn("kpz", has_v, state, visitor)

        next_btn = self._btn_by_action["next_visitor"]
        next_btn.set_label("Следующий свидетель" if has_v else "Пригласить из очереди")
        next_btn.set_enabled(has_v or bool(state.call_queue))
        next_btn.tooltip_text = (
            ""
            if next_btn.enabled
            else "В очереди нет доступных посетителей"
        )

    def _sync_btn(self, act: str, enabled: bool, state: GameState, visitor: Character | None) -> None:
        btn = self._btn_by_action[act]
        btn.set_enabled(enabled)
        btn.tooltip_text = "" if enabled else build_tactic_disabled_reason(act, state, visitor)

    def handle_mouse_press(self, x: float, y: float) -> bool:
        for aid, tx, ty, tw, th in self.tab_rects:
            if tx <= x <= tx + tw and ty <= y <= ty + th:
                self.set_active_tab(aid.split(":", 1)[1])
                return True
        if self.choice_buttons and self.choice_back_btn.contains(x, y):
            self.set_dialogue_choices([])
            return True
        return False

    def draw(self, _arcade_mod) -> None:
        fx, fy, fw, fh = self.folder_rect
        tabs_draw = [
            (tx, tw, lbl, aid.split(":", 1)[1] == self.active_tab)
            for aid, tx, tw, lbl in self._tab_specs
        ]
        draw_folder_with_tabs(fx, fy, fw, fh, tabs_draw, tab_h=self._tab_h, ruled=False)
        for aid, lbl_txt in self._tab_labels:
            is_act = aid.split(":", 1)[1] == self.active_tab
            lbl_txt.color = PALETTE["red_dim"] if is_act else PALETTE["ink_soft"]
            lbl_txt.draw()

        if self.choice_buttons and self.active_tab == "ask":
            self.choice_header_lbl.draw()
            draw_hairline(fx + 16, fy + fh - 28, fx + fw - 16, fy + fh - 28, PALETTE["paper_rule"], 1)
            for b in self.choice_buttons:
                b.draw()
            draw_hairline(fx + 16, fy + 36, fx + fw - 16, fy + 36, PALETTE["folder_dark"], 1)
            self.choice_back_btn.draw()
        else:
            if self.active_tab == "ask":
                draw_hairline(fx + 16, fy + 70, fx + fw - 16, fy + 70, (*PALETTE["folder_dark"], 130), 1)
            draw_hairline(fx + 16, fy + 36, fx + fw - 16, fy + 36, (*PALETTE["folder_dark"], 130), 1)
            for b in self.tactic_buttons:
                b.draw()
