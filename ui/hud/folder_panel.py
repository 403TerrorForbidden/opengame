"""Правая картонная папка допроса с ярлычками вкладок (Опрос / Улики / Меры) и ветвями ответов."""

from core.entities import Character, DialogueChoice, DialogueTopic, GameState
from ui.widgets import (
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    draw_folder_with_tabs,
)


class DutyFolderPanel:
    """Панель действий дежурного в виде папки с выступающими ярлычками."""

    def __init__(
        self,
        folder_rect: tuple[int, int, int, int],
        tab_h: int = 24,
        tab_labels: list[str] | None = None,
    ):
        self.folder_rect = tuple(folder_rect)
        fx, fy, fw, fh = self.folder_rect
        f_top = fy + fh

        self.active_tab: str = "ask"  # "ask" | "evidence" | "pressure"
        self.topic_slots: list[DialogueTopic] = []
        self.choice_buttons: list[TypewriterActionItem] = []
        self._choice_full_labels: dict[str, str] = {}

        self.choice_header_lbl = CrispText(
            "ОТВЕТ СЛЕДОВАТЕЛЯ (ВЫБЕРИТЕ РЕПЛИКУ):",
            fx + 20,
            f_top - 14,
            PALETTE["red_dim"],
            12,
            width=fw - 40,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.choice_back_btn = TypewriterActionItem(
            fx + 20,
            fy + 10,
            230,
            22,
            "<< Вернуться к вопросам",
            "clear_choices",
            font_size=12,
            font_name=FONT_MONO,
        )

        labels = (
            tab_labels
            if (tab_labels and len(tab_labels) >= 3)
            else ["1. Опрос", "2. Улики", "3. Меры"]
        )
        self._tab_h = int(tab_h)
        tab_w = (fw - 42) // 3
        self._tab_specs: list[tuple[str, int, int, str]] = [
            ("hud_tab:ask", fx + 18, tab_w, labels[0]),
            ("hud_tab:evidence", fx + 18 + tab_w + 3, tab_w, labels[1]),
            ("hud_tab:pressure", fx + 18 + (tab_w + 3) * 2, tab_w, labels[2]),
        ]
        self.tab_rects: list[tuple[str, int, int, int, int]] = [
            (aid, tx, f_top, tw, self._tab_h) for aid, tx, tw, _ in self._tab_specs
        ]
        self._tab_labels: list[tuple[str, CrispText]] = [
            (
                aid,
                CrispText(
                    lbl,
                    tx + tw // 2,
                    f_top + self._tab_h // 2 - 1,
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
        font_name: tuple = FONT_MONO,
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
        )
        self.tactic_buttons.append(item)
        self._btn_by_action[act] = item
        self._btn_tab[act] = tab
        return item

    def _build_tactic_buttons(self) -> None:
        fx, fy, fw, fh = self.folder_rect
        f_top = fy + fh
        pad_x = fx + 20
        inner_w = fw - 40

        bottom_btn_y = fy + 10
        bottom_btn_h = 22
        mid_row_y = fy + 40
        mid_row_h = 23

        top_area_top = f_top - 8
        top_area_bottom = mid_row_y + mid_row_h + 6
        row_step = max(20, (top_area_top - top_area_bottom) // 3)
        row_h = max(19, row_step - 2)
        r0 = top_area_top - row_h
        r1 = r0 - row_step
        r2 = r1 - row_step

        for i, (act, lbl) in enumerate(
            (
                ("topic_slot:0", "1. Контекстный вопрос по делу"),
                ("topic_slot:1", "2. Примета / деталь показаний"),
                ("topic_slot:2", "3. Личный разговор"),
            )
        ):
            item = self._add_tactic_item(
                "ask",
                pad_x,
                r0 - i * row_step,
                inner_w,
                row_h,
                lbl,
                act,
                font_name=FONT_BOOK,
            )
            self._topic_btns.append(item)

        col3_w = (inner_w - 12) // 3
        self._add_tactic_item(
            "ask", pad_x, mid_row_y, col3_w, mid_row_h, "I пол. ночи", "ask_h1", font_name=FONT_MONO
        )
        self._add_tactic_item(
            "ask",
            pad_x + col3_w + 6,
            mid_row_y,
            col3_w,
            mid_row_h,
            "II пол. ночи",
            "ask_h2",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "ask",
            pad_x + (col3_w + 6) * 2,
            mid_row_y,
            inner_w - (col3_w + 6) * 2,
            mid_row_h,
            "Кто видел",
            "ask_sightings",
            font_name=FONT_MONO,
        )

        self._add_tactic_item(
            "evidence",
            pad_x,
            r0,
            inner_w,
            row_h,
            "1. Очная ставка по протоколу",
            "confront",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "evidence",
            pad_x,
            r1,
            inner_w,
            row_h,
            "2. Вещдок: показать на экспертизу / отдать",
            "show_clue",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "evidence",
            pad_x,
            r2,
            inner_w,
            row_h,
            "3. Предъявить сюжетную зацепку по делу",
            "show_lead",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "evidence",
            pad_x,
            mid_row_y,
            inner_w,
            mid_row_h + 1,
            "ПРИЖАТЬ УЛИКОЙ (ШАНТАЖ)",
            "blackmail",
            danger=True,
            font_name=FONT_MONO,
        )

        col2_w = (inner_w - 12) // 2
        self._add_tactic_item(
            "pressure",
            pad_x,
            r0,
            col2_w,
            row_h,
            "Предложить водку",
            "bribe_vodka",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "pressure",
            pad_x + col2_w + 12,
            r0,
            col2_w,
            row_h,
            "Вручить подарок",
            "gift",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "pressure", pad_x, r1, col2_w, row_h, "Проявить симпатию", "flirt", font_name=FONT_MONO
        )
        self._add_tactic_item(
            "pressure",
            pad_x + col2_w + 12,
            r1,
            col2_w,
            row_h,
            "Блефовать",
            "bluff",
            font_name=FONT_MONO,
        )
        self._add_tactic_item(
            "pressure",
            pad_x,
            mid_row_y,
            col2_w,
            mid_row_h + 1,
            "НАЖИМ СИЛОЙ",
            "force",
            danger=True,
            font_name=FONT_MONO,
            align="center",
        )
        self._add_tactic_item(
            "pressure",
            pad_x + col2_w + 12,
            mid_row_y,
            col2_w,
            mid_row_h + 1,
            "ОТПРАВИТЬ В КПЗ",
            "kpz",
            danger=True,
            font_name=FONT_MONO,
            align="center",
        )

        self._add_tactic_item(
            "always",
            pad_x,
            bottom_btn_y,
            inner_w,
            bottom_btn_h,
            "Следующий свидетель в окошко >>",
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
        if self.choice_buttons:
            self.choice_buttons.clear()
            self._choice_full_labels.clear()
        self.sync_tab_visibility()

    def sync_tab_visibility(self) -> None:
        showing_choices = bool(self.choice_buttons)
        for b in self.tactic_buttons:
            if showing_choices:
                b.visible = False
                continue
            tab = self._btn_tab.get(b.action_id, "ask")
            b.visible = tab in ("always", self.active_tab)

    def sync_topics(self, topics: list[DialogueTopic]) -> None:
        self.topic_slots = list(topics[:3])
        for idx, btn in enumerate(self._topic_btns):
            if idx < len(self.topic_slots):
                t = self.topic_slots[idx]
                btn.action_id = f"topic:{t.topic_id}"
                self._btn_tab[btn.action_id] = "ask"
                btn.set_badge("НОВ" if t.is_new else "", PALETTE["stamp_red"])
                btn.set_label(
                    t.button_label, tooltip_text=t.button_label if len(t.button_label) > 36 else ""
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
        fx, fy, fw, fh = self.folder_rect
        f_top = fy + fh
        pad_x = fx + 20
        inner_w = fw - 40
        avail_h = max(66, fh - 60)
        step = avail_h // 3
        btn_h = max(20, step - 3)
        start_y = f_top - 26 - btn_h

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
            btn.set_enabled(has_v and (cost == 0 or actions_left > 0))

        for act in ("ask_h1", "ask_h2", "ask_sightings"):
            self._btn_by_action[act].set_enabled(has_v and actions_left > 0)

        self._btn_by_action["confront"].set_enabled(
            has_v and actions_left > 0 and bool(state.facts)
        )
        self._btn_by_action["show_clue"].set_enabled(has_v and actions_left > 0 and has_clues)
        self._btn_by_action["show_lead"].set_enabled(has_v and actions_left > 0 and has_leads)

        vodka_btn = self._btn_by_action["bribe_vodka"]
        vodka_btn.set_label(f"Водка ({state.vodka})")
        vodka_btn.set_enabled(has_v and actions_left > 0 and state.vodka > 0)

        gift_btn = self._btn_by_action["gift"]
        gift_btn.set_label(f"Подарок ({len(state.gifts)})")
        gift_btn.set_enabled(has_v and actions_left > 0 and len(state.gifts) > 0)

        self._btn_by_action["flirt"].set_enabled(
            has_v and actions_left > 0 and visitor.gender == "F"
        )
        self._btn_by_action["force"].set_enabled(has_v and actions_left > 0)
        self._btn_by_action["blackmail"].set_enabled(has_v and actions_left > 0 and has_clues)
        self._btn_by_action["bluff"].set_enabled(has_v and actions_left > 0)
        self._btn_by_action["kpz"].set_enabled(has_v)

        next_btn = self._btn_by_action["next_visitor"]
        next_btn.set_label("Следующий свидетель в окошко >>" if has_v else "Позвать из очереди >>")
        next_btn.set_enabled(True)

    def handle_mouse_press(self, x: float, y: float) -> bool:
        for aid, tx, ty, tw, th in self.tab_rects:
            if tx <= x <= tx + tw and ty <= y <= ty + th:
                self.set_active_tab(aid.split(":", 1)[1])
                return True
        if self.choice_buttons and self.choice_back_btn.contains(x, y):
            self.set_dialogue_choices([])
            return True
        return False

    def draw(self, arcade_mod) -> None:
        fx, fy, fw, fh = self.folder_rect
        tabs_draw = [
            (tx, tw, lbl, aid.split(":", 1)[1] == self.active_tab)
            for aid, tx, tw, lbl in self._tab_specs
        ]
        draw_folder_with_tabs(fx, fy, fw, fh, tabs_draw, tab_h=self._tab_h, ruled=True)
        for aid, lbl_txt in self._tab_labels:
            is_act = aid.split(":", 1)[1] == self.active_tab
            lbl_txt.color = PALETTE["red_dim"] if is_act else PALETTE["ink_soft"]
            lbl_txt.draw()

        if self.choice_buttons:
            self.choice_header_lbl.draw()
            for b in self.choice_buttons:
                b.draw()
            self.choice_back_btn.draw()
        else:
            if self.active_tab == "ask":
                arcade_mod.draw_line(
                    fx + 20, fy + 68, fx + fw - 20, fy + 68, (*PALETTE["folder_dark"], 130), 1
                )
            arcade_mod.draw_line(
                fx + 20, fy + 36, fx + fw - 20, fy + 36, (*PALETTE["folder_dark"], 110), 1
            )
            for b in self.tactic_buttons:
                b.draw()
