import arcade
from core.entities import Character, DialogueChoice, DialogueTopic, GameState, WindowIncident
from core.rules import (
    find_contradiction_pairs_for_char,
    get_nerve_tier_label,
    get_trust_tier_label,
    update_nerve_state,
)
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    HoverTooltip,
    TypewriterActionItem,
    UIButton,
    draw_composure_bar,
    draw_dossier_panel,
    draw_folder_with_tabs,
    draw_paper_slip,
    draw_trust_bar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class DutyHUD:
    """Интерфейс дежурной части: бумажный протокол слева, картонная папка с ярлычками справа, 100% обзор лица."""

    # Левый бумажный протокол держится ниже уровня лица собеседника (y=12..186)
    dialogue_rect = (24, 12, 704, 174)
    # Правая картонная папка действий (y=12..186, ярлычки вкладок y=186..212)
    folder_rect = (746, 12, 510, 174)

    def __init__(self, state: GameState):
        self.state = state
        self.current_visitor: Character | None = None
        self.current_mood: str = "neutral"
        self.active_tab: str = "ask"  # "ask" | "evidence" | "pressure"
        self.tooltip = HoverTooltip(SCREEN_WIDTH, SCREEN_HEIGHT)

        # Верхняя левая архивная плашка статуса
        self.hud_top = CrispText(
            "", 28, SCREEN_HEIGHT - 30, PALETTE["ink"], 12,
            width=410, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )

        self.sys_toast = CrispText(
            "", SCREEN_WIDTH // 2, SCREEN_HEIGHT - 30, PALETTE["red_dim"], 13,
            width=442, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.toast_timer = 0.0

        # Заголовок карточки текущего посетителя строго ВНУТРИ верхней полосы левого бланка (y=152..186)
        self.visitor_name_lbl = CrispText(
            "", 44, 169, PALETTE["red_dim"], 13,
            width=342, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.trust_lbl = CrispText(
            "", 392, 175, PALETTE["ink_soft"], 12,
            width=160, anchor_x="left", anchor_y="center", bold=True, font_name=FONT_BOOK,
        )
        self.nerve_lbl = CrispText(
            "", 558, 175, PALETTE["ink_soft"], 12,
            width=154, anchor_x="left", anchor_y="center", bold=True, font_name=FONT_BOOK,
        )
        self.empty_window_lbl = CrispText(
            "ОКОШКО ДЕЖУРНОЙ ЧАСТИ", 44, 169, PALETTE["red_dim"], 13,
            width=342, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.empty_calls_lbl = CrispText(
            "", 714, 169, PALETTE["ink_soft"], 12,
            width=260, anchor_x="right", anchor_y="center", bold=True, font_name=FONT_MONO,
        )

        # Кнопки в правом верхнем углу и кнопка спуска справа от окошка (не заслоняя лицо)
        self.toggle_cam_btn = UIButton(
            SCREEN_WIDTH - 346, SCREEN_HEIGHT - 46, 158, 34, "Стол [S]", "toggle_cam",
            bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            border_color=PALETTE["folder_dark"], text_color=PALETTE["ink"], font_size=12, font_name=FONT_HEADER,
        )
        self.end_day_btn = UIButton(
            SCREEN_WIDTH - 180, SCREEN_HEIGHT - 46, 164, 34, "Конец смены >>", "end_day",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_HEADER,
        )
        self.shoot_btn = UIButton(
            1048, 230, 208, 38, "ВЫСТРЕЛ", "shoot",
            bg_color=PALETTE["stamp_red"], hover_color=(190, 42, 34),
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=14, font_name=FONT_POSTER,
        )
        self.shoot_btn.visible = False

        # Входящее заявление: приколото на левую кромку стены (x=24..344), динамическая высота над строкой кнопок
        self._incident_box = (24, 202, 320, 128)
        self.incident_hdr = CrispText(
            "ЗАЯВЛЕНИЕ ДЕЖУРНОМУ", 38, 312, PALETTE["red_dim"], 12,
            width=292, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.incident_title = CrispText(
            "", 38, 290, PALETTE["ink"], 12, width=292, multiline=True, max_lines=4,
            anchor_y="top", bold=True, font_name=FONT_BODY,
        )
        self.inc_accept_btn = TypewriterActionItem(
            36, 214, 140, 26, "Принять в дело", "inc_accept",
            font_size=12, font_name=FONT_MONO, align="center", bold=True,
        )
        self.inc_reject_btn = TypewriterActionItem(
            188, 214, 140, 26, "Отклонить", "inc_reject",
            danger=True, font_size=12, font_name=FONT_MONO, align="center",
        )
        self.active_incident: WindowIncident | None = None

        self.topic_slots: list[DialogueTopic] = []
        self.choice_buttons: list[TypewriterActionItem] = []
        self.choice_header_lbl = CrispText(
            "ОТВЕТ СЛЕДОВАТЕЛЯ (ВЫБЕРИТЕ РЕПЛИКУ):", 766, 168, PALETTE["red_dim"], 12,
            width=470, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.choice_back_btn = TypewriterActionItem(
            766, 20, 230, 24, "<< Вернуться к вопросам", "clear_choices",
            font_size=12, font_name=FONT_MONO,
        )
        self._choice_full_labels: dict[str, str] = {}

        # Выступающие сверху картонной папки бумажные ярлычки вкладок (y=186..212)
        self._tab_specs: list[tuple[str, int, int, str]] = [
            ("hud_tab:ask", 764, 152, "1. Опрос"),
            ("hud_tab:evidence", 922, 152, "2. Улики"),
            ("hud_tab:pressure", 1080, 152, "3. Меры"),
        ]
        self.tab_rects: list[tuple[str, int, int, int, int]] = [
            (aid, tx, 186, tw, 26) for aid, tx, tw, _ in self._tab_specs
        ]
        self._tab_labels: list[tuple[str, CrispText]] = [
            (
                aid,
                CrispText(
                    lbl, tx + tw // 2, 198, PALETTE["ink"], 12,
                    width=tw - 14, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
                ),
            )
            for aid, tx, tw, lbl in self._tab_specs
        ]

        self.tactic_buttons: list[TypewriterActionItem] = []
        self._btn_by_action: dict[str, TypewriterActionItem] = {}
        self._btn_tab: dict[str, str] = {}
        self._topic_btns: list[TypewriterActionItem] = []

        self.clue_picker_open = False
        self.clue_picker_mode = "inspect"
        self.clue_picker_page = 0
        self.clue_picker_btns: list[TypewriterActionItem | UIButton] = []
        self.picker_title_txt = CrispText(
            "", 204, 602, PALETTE["red_dim"], 14, width=870, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.picker_preview_txt = CrispText(
            "", 220, 248, PALETTE["ink"], 13, width=832, multiline=True, max_lines=5, anchor_y="top", font_name=FONT_BODY,
        )
        self._picker_previews: dict[str, str] = {}
        self.hovered_picker_preview: str = ""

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
            x, y, w, h, label, act,
            danger=danger, font_size=12, font_name=font_name, align=align, bold=bold, text_color=text_color,
        )
        self.tactic_buttons.append(item)
        self._btn_by_action[act] = item
        self._btn_tab[act] = tab
        return item

    def _build_tactic_buttons(self) -> None:
        # Внутри папки x=746..1256 (padding 20px -> x=766..1236, ширина 470px), y=12..186
        pad_x = 766
        inner_w = 470

        # Вкладка 1: Опрос (3 машинописные строчки вопросов + ряд о ночи через разделитель)
        for i, (act, lbl) in enumerate((
            ("topic_slot:0", "1. Контекстный вопрос по делу"),
            ("topic_slot:1", "2. Примета / деталь показаний"),
            ("topic_slot:2", "3. Личный разговор"),
        )):
            item = self._add_tactic_item(
                "ask", pad_x, 146 - i * 25, inner_w, 24, lbl, act, font_name=FONT_BOOK,
            )
            self._topic_btns.append(item)

        self._add_tactic_item("ask", pad_x, 54, 152, 26, "I пол. ночи", "ask_h1", font_name=FONT_MONO)
        self._add_tactic_item("ask", pad_x + 158, 54, 152, 26, "II пол. ночи", "ask_h2", font_name=FONT_MONO)
        self._add_tactic_item("ask", pad_x + 316, 54, 154, 26, "Кто видел", "ask_sightings", font_name=FONT_MONO)

        # Вкладка 2: Улики и факты
        self._add_tactic_item("evidence", pad_x, 146, inner_w, 24, "1. Очная ставка по протоколу", "confront", font_name=FONT_MONO)
        self._add_tactic_item("evidence", pad_x, 119, inner_w, 24, "2. Вещдок: показать на экспертизу / отдать", "show_clue", font_name=FONT_MONO)
        self._add_tactic_item("evidence", pad_x, 92, inner_w, 24, "3. Предъявить сюжетную зацепку по делу", "show_lead", font_name=FONT_MONO)
        self._add_tactic_item("evidence", pad_x, 55, inner_w, 28, "ПРИЖАТЬ УЛИКОЙ (ШАНТАЖ)", "blackmail", danger=True, font_name=FONT_MONO)

        # Вкладка 3: Меры воздействия (мирные строчки + опасные в красной рамке штампа)
        col_w = 228
        self._add_tactic_item("pressure", pad_x, 145, col_w, 25, "Предложить водку", "bribe_vodka", font_name=FONT_MONO)
        self._add_tactic_item("pressure", pad_x + 240, 145, col_w, 25, "Вручить подарок", "gift", font_name=FONT_MONO)
        self._add_tactic_item("pressure", pad_x, 116, col_w, 25, "Проявить симпатию", "flirt", font_name=FONT_MONO)
        self._add_tactic_item("pressure", pad_x + 240, 116, col_w, 25, "Блефовать", "bluff", font_name=FONT_MONO)
        self._add_tactic_item("pressure", pad_x, 60, col_w, 28, "НАЖИМ СИЛОЙ", "force", danger=True, font_name=FONT_MONO, align="center")
        self._add_tactic_item("pressure", pad_x + 240, 60, col_w, 28, "ОТПРАВИТЬ В КПЗ", "kpz", danger=True, font_name=FONT_MONO, align="center")

        # Нижняя строчка папки (всегда видна, кроме режима выбора реплик)
        self._add_tactic_item(
            "always", pad_x, 20, inner_w, 25, "Следующий свидетель в окошко >>", "next_visitor",
            font_name=FONT_HEADER, align="center", bold=True, text_color=PALETTE["red_dim"],
        )

    def set_active_tab(self, tab: str) -> None:
        if tab not in ("ask", "evidence", "pressure"):
            return
        self.active_tab = tab
        if self.choice_buttons:
            self.choice_buttons.clear()
            self._choice_full_labels.clear()
        self._sync_tab_visibility()

    def _sync_tab_visibility(self) -> None:
        showing_choices = bool(self.choice_buttons)
        for b in self.tactic_buttons:
            if showing_choices:
                b.visible = False
                continue
            tab = self._btn_tab.get(b.action_id)
            if tab is None:
                tab = "ask"
            b.visible = (tab in ("always", self.active_tab))

    def sync_topics(self, topics: list[DialogueTopic]) -> None:
        """Обновляет 3 контекстные строчки во вкладке «Опрос» под текущего жителя."""
        self.topic_slots = list(topics[:3])
        for idx, btn in enumerate(self._topic_btns):
            if idx < len(self.topic_slots):
                t = self.topic_slots[idx]
                btn.action_id = f"topic:{t.topic_id}"
                self._btn_tab[btn.action_id] = "ask"
                btn.set_badge("НОВ" if t.is_new else "", PALETTE["stamp_red"])
                btn.set_label(t.button_label, tooltip_text=t.button_label if len(t.button_label) > 36 else "")
            else:
                btn.action_id = f"topic_slot:{idx}"
                self._btn_tab[btn.action_id] = "ask"
                btn.set_badge("")
                btn.set_label("—", tooltip_text="")
        self._sync_tab_visibility()

    def set_dialogue_choices(self, choices: list[DialogueChoice] | None) -> None:
        """Размещает 2–3 ветвящиеся реплики внутри правой бумажной папки, не заслоняя лицо жителя."""
        self.choice_buttons.clear()
        self._choice_full_labels.clear()
        if not choices:
            self._sync_tab_visibility()
            return
        pad_x = 766
        inner_w = 470
        for i, ch in enumerate(choices[:3]):
            by = 128 - i * 33
            is_press = (ch.tone == "press")
            act_id = f"choice:{ch.choice_id}"
            self._choice_full_labels[act_id] = ch.label
            self.choice_buttons.append(
                TypewriterActionItem(
                    pad_x, by, inner_w, 29,
                    f"{i + 1}. {ch.label}", act_id,
                    danger=is_press, font_size=12, font_name=FONT_BOOK, align="left",
                    tooltip_text=ch.label,
                )
            )
        self._sync_tab_visibility()

    def set_active_incident(self, inc: WindowIncident | None) -> None:
        self.active_incident = inc if (inc and not inc.resolved) else None
        if self.active_incident:
            self.incident_title.text = self.active_incident.title
            body_h = self.incident_title.measure_rendered_height()
            slip_h = max(124, 78 + body_h)
            slip_y = 202
            self._incident_box = (24, slip_y, 320, slip_h)
            self.incident_hdr.y = slip_y + slip_h - 18
            self.incident_title.y = slip_y + slip_h - 36
            self.inc_accept_btn.set_position(36, slip_y + 12)
            self.inc_reject_btn.set_position(188, slip_y + 12)
            self.inc_accept_btn.set_label(self.active_incident.accept_label)
            self.inc_reject_btn.set_label(self.active_incident.reject_label)
            self.inc_accept_btn.visible = True
            self.inc_reject_btn.visible = True
        else:
            self.incident_title.text = ""
            self.inc_accept_btn.visible = False
            self.inc_reject_btn.visible = False

    def open_clue_picker(self, mode: str = "inspect", page: int = 0) -> bool:
        self.clue_picker_btns.clear()
        self._picker_previews.clear()
        self.hovered_picker_preview = ""
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        if not found:
            self.show_toast("В ящике пока нет найденных улик.")
            return False

        self.clue_picker_open = True
        self.clue_picker_mode = mode
        self.picker_title_txt.text = (
            "ПРИЖАТЬ ПОСЕТИТЕЛЯ УЛИКОЙ (ШАНТАЖ / НАЖИМ)"
            if mode == "blackmail"
            else "ВЕЩДОКИ — ПОКАЗАТЬ НА ЭКСПЕРТИЗУ ИЛИ ОТДАТЬ"
        )
        total_pages = max(1, (len(found) + 4) // 5)
        self.clue_picker_page = max(0, min(page, total_pages - 1))
        chunk = found[self.clue_picker_page * 5 : self.clue_picker_page * 5 + 5]

        for i, cl in enumerate(chunk):
            y = 532 - i * 46
            t_char = self.state.characters.get(cl.target_id)
            t_name = t_char.name.split()[0] if t_char else cl.target_id
            ver = " [ПОДЛИННИК]" if cl.verified_by_archivist is True else (" [ФАЛЬШИВКА]" if cl.verified_by_archivist is False else "")
            preview = f"{cl.title}{ver} — {cl.description}"
            if mode == "blackmail":
                aid = f"blackmail:{cl.clue_id}"
                self._picker_previews[aid] = preview
                self.clue_picker_btns.append(
                    TypewriterActionItem(
                        208, y, 864, 38, f"Прижать ({t_name}): {cl.title}{ver}", aid,
                        danger=True, font_size=13, font_name=FONT_MONO, tooltip_text=preview,
                    )
                )
            else:
                aid_s = f"show:{cl.clue_id}"
                aid_g = f"give:{cl.clue_id}"
                self._picker_previews[aid_s] = preview
                self._picker_previews[aid_g] = f"ОТДАТЬ БЕЗВОЗВРАТНО: {preview}"
                self.clue_picker_btns.append(
                    TypewriterActionItem(
                        208, y, 424, 38, f"Показать ({t_name}): {cl.title}", aid_s,
                        font_size=12, font_name=FONT_BOOK, tooltip_text=preview,
                    )
                )
                self.clue_picker_btns.append(
                    TypewriterActionItem(
                        648, y, 424, 38, f"Отдать ({t_name}): {cl.title}", aid_g,
                        danger=True, font_size=12, font_name=FONT_BOOK, tooltip_text=f"ОТДАТЬ БЕЗВОЗВРАТНО: {preview}",
                    )
                )

        self._append_picker_footer(total_pages)
        return True

    def open_lead_picker(self, page: int = 0) -> bool:
        v = self.current_visitor
        if not v:
            self.show_toast("Сначала вызовите жителя по телефону.")
            return False
        discovered = [ld for ld in self.state.leads.values() if ld.discovered]
        if not discovered:
            self.show_toast("Зацепок по делу пока нет.")
            return False

        self.clue_picker_btns.clear()
        self._picker_previews.clear()
        self.hovered_picker_preview = ""
        self.clue_picker_open = True
        self.clue_picker_mode = "lead"
        self.picker_title_txt.text = f"ПРЕДЪЯВИТЬ ЗАЦЕПКУ ПО ДЕЛУ ({v.name.upper()})"

        total_pages = max(1, (len(discovered) + 4) // 5)
        self.clue_picker_page = max(0, min(page, total_pages - 1))
        chunk = discovered[self.clue_picker_page * 5 : self.clue_picker_page * 5 + 5]
        for i, ld in enumerate(chunk):
            y = 532 - i * 46
            tag = " [разобрано]" if ld.verified else " [НОВОЕ]"
            aid = f"lead:{ld.lead_id}"
            full_desc = f"{ld.title}{tag}: {ld.description}"
            self._picker_previews[aid] = full_desc
            self.clue_picker_btns.append(
                TypewriterActionItem(
                    208, y, 864, 38, f"• {ld.title}{tag}", aid,
                    font_size=13, font_name=FONT_BOOK, selected=not ld.verified, tooltip_text=full_desc,
                )
            )
        self._append_picker_footer(total_pages)
        return True

    def open_confront_picker(self, page: int = 0) -> bool:
        v = self.current_visitor
        if not v:
            self.show_toast("Сначала вызовите жителя по телефону.")
            return False
        if not self.state.facts:
            self.show_toast("В журнале пока нет записей для очной ставки.")
            return False

        self.clue_picker_btns.clear()
        self._picker_previews.clear()
        self.hovered_picker_preview = ""
        self.clue_picker_open = True
        self.clue_picker_mode = "confront"
        self.picker_title_txt.text = f"ОЧНАЯ СТАВКА ПО ПРОТОКОЛУ ({v.name.upper()})"

        pairs = find_contradiction_pairs_for_char(self.state.facts, v.char_id)
        contradict_ids = {f.fact_id for p in pairs for f in p}

        ordered = sorted(
            self.state.facts,
            key=lambda f: (
                0 if f.fact_id in contradict_ids else (1 if f.subject_id == v.char_id else 2),
                -f.day,
            ),
        )
        total_pages = max(1, (len(ordered) + 4) // 5)
        self.clue_picker_page = max(0, min(page, total_pages - 1))
        chunk = ordered[self.clue_picker_page * 5 : self.clue_picker_page * 5 + 5]

        for i, f in enumerate(chunk):
            y = 532 - i * 46
            is_c = f.fact_id in contradict_ids
            prefix = "[НЕСТЫКОВКА!] " if is_c else "• "
            aid = f"confront:{f.fact_id}"
            self._picker_previews[aid] = f.summary
            self.clue_picker_btns.append(
                TypewriterActionItem(
                    208, y, 864, 38, f"{prefix}{f.summary}", aid,
                    danger=is_c, font_size=12, font_name=FONT_MONO, tooltip_text=f.summary,
                )
            )

        self._append_picker_footer(total_pages)
        return True

    def _append_picker_footer(self, total_pages: int) -> None:
        foot_y = 282
        if total_pages > 1:
            if self.clue_picker_page > 0:
                self.clue_picker_btns.append(
                    UIButton(208, foot_y, 150, 36, "< Пред.", "page_prev", font_size=12, font_name=FONT_HEADER)
                )
            if self.clue_picker_page + 1 < total_pages:
                self.clue_picker_btns.append(
                    UIButton(922, foot_y, 150, 36, "След. >", "page_next", font_size=12, font_name=FONT_HEADER)
                )

        self.clue_picker_btns.append(
            UIButton(
                SCREEN_WIDTH // 2 - 95, foot_y, 190, 36, "Закрыть (ESC)", "cancel",
                bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_HEADER,
            )
        )

    def show_toast(self, text: str) -> None:
        self.sys_toast.text = text
        self.toast_timer = 4.2

    def set_visitor(self, visitor: Character | None, mood: str = "neutral") -> None:
        self.current_visitor = visitor
        self.current_mood = mood
        if visitor:
            update_nerve_state(visitor)
            tier = get_trust_tier_label(visitor.player_relation)
            nerve_lbl = get_nerve_tier_label(visitor.nerve_state)
            self.visitor_name_lbl.text = f"{visitor.name} · {visitor.profession}"
            self.trust_lbl.text = f"Доверие: {tier}"
            self.nerve_lbl.text = f"Нервы: {nerve_lbl}"
        else:
            self.visitor_name_lbl.text = ""
            self.trust_lbl.text = ""
            self.nerve_lbl.text = ""

    def _sync_button_states(self, visitor: Character | None) -> None:
        has_v = visitor is not None
        actions_left = int(self.state.visitor_actions_left)
        has_clues = any(c.discovered_by_player for c in self.state.clues.values())
        has_leads = any(ld.discovered for ld in self.state.leads.values())

        for idx, btn in enumerate(self._topic_btns):
            cost = self.topic_slots[idx].cost if idx < len(self.topic_slots) else 0
            btn.set_enabled(has_v and (cost == 0 or actions_left > 0))

        for act in ("ask_h1", "ask_h2", "ask_sightings"):
            self._btn_by_action[act].set_enabled(has_v and actions_left > 0)

        self._btn_by_action["confront"].set_enabled(has_v and actions_left > 0 and bool(self.state.facts))
        self._btn_by_action["show_clue"].set_enabled(has_v and actions_left > 0 and has_clues)
        self._btn_by_action["show_lead"].set_enabled(has_v and actions_left > 0 and has_leads)

        vodka_btn = self._btn_by_action["bribe_vodka"]
        vodka_btn.set_label(f"Водка ({self.state.vodka})")
        vodka_btn.set_enabled(has_v and actions_left > 0 and self.state.vodka > 0)

        gift_btn = self._btn_by_action["gift"]
        gift_btn.set_label(f"Подарок ({len(self.state.gifts)})")
        gift_btn.set_enabled(has_v and actions_left > 0 and len(self.state.gifts) > 0)

        self._btn_by_action["flirt"].set_enabled(has_v and actions_left > 0 and visitor.gender == "F")
        self._btn_by_action["force"].set_enabled(has_v and actions_left > 0)
        self._btn_by_action["blackmail"].set_enabled(has_v and actions_left > 0 and has_clues)
        self._btn_by_action["bluff"].set_enabled(has_v and actions_left > 0)
        self._btn_by_action["kpz"].set_enabled(has_v)

        next_btn = self._btn_by_action["next_visitor"]
        next_btn.set_label("Следующий свидетель в окошко >>" if has_v else "Позвать из очереди >>")
        next_btn.set_enabled(True)
        self.shoot_btn.set_enabled(has_v and self.state.bullets > 0)

    def update(self, dt: float, visitor: Character | None, mood: str = "neutral") -> None:
        self.set_visitor(visitor, mood=mood)
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer == 0:
                self.sys_toast.text = ""
        act_num = int(getattr(self.state, "act", 1))
        calls_rem = max(0, 6 - int(getattr(self.state, "calls_used_today", 0)))
        self.hud_top.text = (
            f"АКТ {act_num}/3 · СМЕНА {self.state.day}  |  "
            f"Вызовы: {calls_rem}/6  |  Ходы: {self.state.visitor_actions_left}/3  |  "
            f"Водка: {self.state.vodka}"
        )
        self.empty_calls_lbl.text = f"Вызовов осталось: {calls_rem}/6"
        if self.shoot_btn.visible:
            self.shoot_btn.set_label(f"ВЫСТРЕЛ ({self.state.bullets})")
        self._sync_button_states(visitor)

    def handle_mouse_press(self, x: float, y: float, looking_at_desk: bool) -> bool:
        """Обрабатывает клики по выступающим ярлычкам вкладок папки и кнопке возврата к вопросам."""
        if looking_at_desk or self.clue_picker_open:
            return False
        for aid, tx, ty, tw, th in self.tab_rects:
            if tx <= x <= tx + tw and ty <= y <= ty + th:
                self.set_active_tab(aid.split(":", 1)[1])
                return True
        if self.choice_buttons and self.choice_back_btn.contains(x, y):
            self.set_dialogue_choices([])
            return True
        return False

    def on_mouse_motion(self, x: float, y: float, looking_at_desk: bool) -> None:
        if self.clue_picker_open:
            self.hovered_picker_preview = ""
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
                if b.hovered and b.action_id in self._picker_previews:
                    self.hovered_picker_preview = self._picker_previews[b.action_id]
            extras = [
                (self.picker_title_txt, (190, 584, 1080, 618)),
                (self.picker_preview_txt, (204, 126, 1076, 264)),
            ]
            self.tooltip.update_from_items(self.clue_picker_btns, x, y, extra_texts=extras)
            return

        self.toggle_cam_btn.on_mouse_motion(x, y)
        self.end_day_btn.on_mouse_motion(x, y)
        self.shoot_btn.on_mouse_motion(x, y)
        hover_items: list = [self.toggle_cam_btn, self.end_day_btn, self.shoot_btn]
        extras = [
            (self.hud_top, (16, SCREEN_HEIGHT - 48, 450, SCREEN_HEIGHT - 12)),
            (self.sys_toast, (462, SCREEN_HEIGHT - 48, 924, SCREEN_HEIGHT - 12)),
        ]
        if not looking_at_desk:
            for b in self.tactic_buttons:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            for b in self.choice_buttons:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            if self.choice_buttons:
                self.choice_back_btn.on_mouse_motion(x, y)
                hover_items.append(self.choice_back_btn)
            if self.active_incident:
                self.inc_accept_btn.on_mouse_motion(x, y)
                self.inc_reject_btn.on_mouse_motion(x, y)
                hover_items.extend([self.inc_accept_btn, self.inc_reject_btn])
                ix, iy, iw, ih = self._incident_box
                extras.append((self.incident_title, (ix, iy + 40, ix + iw, iy + ih - 24)))
            if self.current_visitor:
                extras.append((self.visitor_name_lbl, (36, 154, 390, 186)))
                extras.append((self.trust_lbl, (392, 160, 554, 186)))
                extras.append((self.nerve_lbl, (558, 160, 720, 186)))
        self.tooltip.update_from_items(hover_items, x, y, extra_texts=extras)

    def draw_visitor_header_strip(self) -> None:
        """Рисует шапку карточки посетителя строго поверх верхней полосы левого бумажного протокола."""
        if self.current_visitor:
            self.visitor_name_lbl.draw()
            self.trust_lbl.draw()
            draw_trust_bar(392, 157, 146, 8, self.current_visitor.player_relation)
            self.nerve_lbl.draw()
            draw_composure_bar(
                558, 157, 150, 8,
                getattr(self.current_visitor, "composure", 100),
                getattr(self.current_visitor, "nerve_state", "calm"),
            )
        else:
            self.empty_window_lbl.draw()
            self.empty_calls_lbl.draw()

    def draw_modals(self) -> None:
        if self.clue_picker_open:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (10, 9, 8, 182))
            draw_dossier_panel(180, 110, SCREEN_WIDTH - 360, 510, title_bar=True, ruled=True, margin_line=True)
            self.picker_title_txt.draw()
            for b in self.clue_picker_btns:
                b.draw()
            draw_dossier_panel(204, 126, SCREEN_WIDTH - 408, 138, title_bar=False, ruled=False)
            if self.hovered_picker_preview:
                self.picker_preview_txt.color = PALETTE["ink"]
                self.picker_preview_txt.text = self.hovered_picker_preview
            else:
                self.picker_preview_txt.color = PALETTE["ink_soft"]
                self.picker_preview_txt.text = "Наведите курсор на строчку выше, чтобы прочитать полное описание."
            self.picker_preview_txt.x = 220
            self.picker_preview_txt.y = 248
            self.picker_preview_txt.draw()

        if self.sys_toast.text:
            draw_dossier_panel(462, SCREEN_HEIGHT - 48, 462, 36, title_bar=False)
            self.sys_toast.x = 693
            self.sys_toast.y = SCREEN_HEIGHT - 30
            self.sys_toast.draw()

        self.tooltip.draw()

    def draw(self, looking_at_desk: bool, draw_modals: bool = True) -> None:
        # Верхняя левая плашка смены (тёплая бумага с тёмно-коричневой рамкой)
        draw_dossier_panel(16, SCREEN_HEIGHT - 48, 434, 36, title_bar=False)
        self.hud_top.draw()

        self.toggle_cam_btn.draw()
        self.end_day_btn.draw()

        if not looking_at_desk:
            # Правая папка действий: состаренная бумага + тёмно-коричневая рамка + выступающие ярлычки сверху
            fx, fy, fw, fh = self.folder_rect
            tabs_draw = [
                (tx, tw, lbl, aid.split(":", 1)[1] == self.active_tab)
                for aid, tx, tw, lbl in self._tab_specs
            ]
            draw_folder_with_tabs(fx, fy, fw, fh, tabs_draw, tab_h=26, ruled=True)
            for aid, lbl_txt in self._tab_labels:
                is_act = (aid.split(":", 1)[1] == self.active_tab)
                lbl_txt.color = PALETTE["red_dim"] if is_act else PALETTE["ink_soft"]
                lbl_txt.draw()

            if self.choice_buttons:
                self.choice_header_lbl.draw()
                for b in self.choice_buttons:
                    b.draw()
                self.choice_back_btn.draw()
            else:
                if self.active_tab == "ask":
                    arcade.draw_line(fx + 20, 86, fx + fw - 20, 86, (*PALETTE["folder_dark"], 130), 1)
                arcade.draw_line(fx + 20, 49, fx + fw - 20, 49, (*PALETTE["folder_dark"], 110), 1)
                for b in self.tactic_buttons:
                    b.draw()

            self.shoot_btn.draw()

            if self.active_incident:
                ix, iy, iw, ih = self._incident_box
                draw_paper_slip(ix, iy, iw, ih, title_bar=False)
                self.incident_hdr.draw()
                self.incident_title.draw()
                self.inc_accept_btn.draw()
                self.inc_reject_btn.draw()

        if draw_modals:
            self.draw_modals()
