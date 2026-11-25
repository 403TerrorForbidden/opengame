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
    FONT_HEADER,
    FONT_POSTER,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    clip_text,
    draw_composure_bar,
    draw_dossier_panel,
    draw_ledger_panel,
    draw_trust_bar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class DutyHUD:
    """Минималистичный HUD дежурной части: невысокая нижняя стенограмма и боковая панель действий — лицо собеседника полностью открыто."""

    dialogue_rect = (18, 10, 764, 144)

    def __init__(self, state: GameState):
        self.state = state
        self.current_visitor: Character | None = None
        self.current_mood: str = "neutral"
        self.active_tab: str = "ask"  # "ask" | "evidence" | "pressure"

        # Минимальная угловая строка состояния (верхний левый угол)
        self.hud_top = CrispText(
            "", 28, SCREEN_HEIGHT - 33, PALETTE["paper"], 12,
            anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.hud_ritual = CrispText(
            "", 528, SCREEN_HEIGHT - 33, PALETTE["amber_dial"], 12,
            anchor_x="right", anchor_y="center", bold=True, font_name=FONT_SANS,
        )

        self.sys_toast = CrispText(
            "", SCREEN_WIDTH // 2, 643, PALETTE["amber_dial"], 13,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.toast_timer = 0.0

        # Компактные шкалы доверия и нервов в правой половине шапки стенограммы (y=124..152)
        self.trust_lbl = CrispText(
            "", 426, 136, PALETTE["paper_dark"], 12,
            anchor_x="left", anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.nerve_lbl = CrispText(
            "", 598, 136, PALETTE["paper_dark"], 12,
            anchor_x="left", anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.empty_calls_lbl = CrispText(
            "", 32, 22, PALETTE["paper_dark"], 12,
            anchor_x="left", anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.choice_header_lbl = CrispText(
            "ВАШ ОТВЕТ ПО ТЕМЕ:",
            804, 171, PALETTE["amber_dial"], 12,
            anchor_x="left", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.pressure_hint_lbl = CrispText(
            "Мера воздействия расходует 1 ход допроса",
            1029, 62, PALETTE["paper_dark"], 12,
            anchor_x="center", anchor_y="center", font_name=FONT_SANS,
        )

        # Кнопки в правом верхнем углу
        self.toggle_cam_btn = UIButton(
            SCREEN_WIDTH - 346, SCREEN_HEIGHT - 46, 158, 34, "Стол [S]", "toggle_cam",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )
        self.end_day_btn = UIButton(
            SCREEN_WIDTH - 180, SCREEN_HEIGHT - 46, 164, 34, "Конец смены >>", "end_day",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )
        self.shoot_btn = UIButton(
            1046, 234, 218, 34, "ВЫСТРЕЛ", "shoot",
            bg_color=PALETTE["stamp_red"], hover_color=(190, 42, 34),
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=14, font_name=FONT_POSTER,
        )
        self.shoot_btn.visible = False

        # Входящее заявление / жалоба — аккуратная боковая карточка слева (не перекрывает собеседника!)
        self.incident_header = CrispText(
            "ЗАЯВЛЕНИЕ У ОКОШКА", 30, 258, PALETTE["amber_dial"], 12,
            anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.incident_title = CrispText(
            "", 30, 240, PALETTE["paper"], 12,
            width=312, multiline=True, anchor_y="top", font_name=FONT_SANS,
        )
        self.inc_accept_btn = UIButton(
            30, 174, 152, 28, "Принять", "inc_accept",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["slate_border"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )
        self.inc_reject_btn = UIButton(
            190, 174, 152, 28, "Отклонить", "inc_reject",
            bg_color=PALETTE["slate_btn"], hover_color=PALETTE["red_dim"],
            border_color=PALETTE["slate_border"], text_color=PALETTE["paper_dark"], font_size=12, font_name=FONT_SANS,
        )
        self.active_incident: WindowIncident | None = None

        self.topic_slots: list[DialogueTopic] = []
        self.choice_buttons: list[UIButton] = []
        self._choice_full_labels: dict[str, str] = {}

        # Вкладки правой панели (x=794..1264, y=10..226)
        self.tab_buttons: list[UIButton] = [
            UIButton(804, 192, 146, 28, "1. Опрос", "hud_tab:ask", font_size=12, font_name=FONT_SANS),
            UIButton(956, 192, 146, 28, "2. Улики", "hud_tab:evidence", font_size=12, font_name=FONT_SANS),
            UIButton(1108, 192, 146, 28, "3. Меры", "hud_tab:pressure", font_size=12, font_name=FONT_SANS),
        ]

        self.tactic_buttons: list[UIButton] = []
        self._btn_by_action: dict[str, UIButton] = {}
        self._btn_tab: dict[str, str] = {}
        self._topic_btns: list[UIButton] = []

        self.clue_picker_open = False
        self.clue_picker_mode = "inspect"
        self.clue_picker_page = 0
        self.clue_picker_btns: list[UIButton] = []
        self.picker_title_txt = CrispText(
            "", 204, 602, PALETTE["red_dim"], 14, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.picker_preview_txt = CrispText(
            "", 216, 260, PALETTE["ink"], 13, width=848, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self._picker_previews: dict[str, str] = {}
        self.hovered_picker_preview: str = ""

        self._build_tactic_buttons()
        self.set_active_tab("ask")

    def _add_tactic_btn(
        self,
        tab: str,
        x: int,
        y: int,
        w: int,
        h: int,
        label: str,
        act: str,
        bg: tuple,
        hov: tuple,
        fg: tuple,
        brd: tuple = PALETTE["slate_border"],
        align_left: bool = False,
    ) -> UIButton:
        btn = UIButton(
            x, y, w, h, label, act,
            bg_color=bg, hover_color=hov, border_color=brd,
            text_color=fg, font_size=12, font_name=FONT_SANS, align_left=align_left,
        )
        self.tactic_buttons.append(btn)
        self._btn_by_action[act] = btn
        self._btn_tab[act] = tab
        return btn

    def _build_tactic_buttons(self) -> None:
        # Вкладка 1: Опрос (3 реальные контекстные темы + 3 вопроса о ночи)
        for i, (act, lbl) in enumerate((
            ("topic_slot:0", "1. Контекстный вопрос"),
            ("topic_slot:1", "2. Примета / деталь"),
            ("topic_slot:2", "3. Личный разговор"),
        )):
            bg, hov = ((PALETTE["baize"], PALETTE["baize_hover"]) if i == 2 else ((38, 46, 40), (54, 66, 56)))
            btn = self._add_tactic_btn(
                "ask", 804, 152 - i * 34, 450, 30, lbl, act,
                bg, hov, PALETTE["paper"], PALETTE["slate_border"], align_left=True,
            )
            self._topic_btns.append(btn)

        self._add_tactic_btn("ask", 804, 48, 146, 30, "I пол. ночи", "ask_h1", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])
        self._add_tactic_btn("ask", 956, 48, 146, 30, "II пол. ночи", "ask_h2", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])
        self._add_tactic_btn("ask", 1108, 48, 146, 30, "Кто видел", "ask_sightings", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])

        # Вкладка 2: Улики и факты
        self._add_tactic_btn("evidence", 804, 152, 450, 30, "Очная ставка по протоколу", "confront", (62, 48, 32), (86, 66, 42), PALETTE["amber_dial"], PALETTE["gold"], align_left=True)
        self._add_tactic_btn("evidence", 804, 118, 450, 30, "Вещдок: показать на экспертизу / отдать", "show_clue", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"], align_left=True)
        self._add_tactic_btn("evidence", 804, 84, 450, 30, "Предъявить сюжетную зацепку по делу", "show_lead", (46, 42, 34), (68, 60, 46), PALETTE["amber_dial"], align_left=True)
        self._add_tactic_btn("evidence", 804, 48, 450, 30, "Прижать уликой (шантаж)", "blackmail", (78, 28, 24), PALETTE["stamp_red"], PALETTE["paper"], align_left=True)

        # Вкладка 3: Меры и воздействие
        self._add_tactic_btn("pressure", 804, 152, 221, 30, "Водка", "bribe_vodka", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])
        self._add_tactic_btn("pressure", 1033, 152, 221, 30, "Подарок", "gift", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])
        self._add_tactic_btn("pressure", 804, 118, 221, 30, "Симпатия", "flirt", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])
        self._add_tactic_btn("pressure", 1033, 118, 221, 30, "Блефовать", "bluff", PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"])
        self._add_tactic_btn("pressure", 804, 84, 221, 30, "Нажим силой", "force", (64, 40, 32), (88, 52, 40), PALETTE["paper"])
        self._add_tactic_btn("pressure", 1033, 84, 221, 30, "В КПЗ", "kpz", PALETTE["red_dim"], PALETTE["stamp_red"], PALETTE["paper"])

        # Всегда доступная кнопка смены посетителя внизу правой консоли
        self._add_tactic_btn(
            "always", 804, 14, 450, 28, "Следующий свидетель >>", "next_visitor",
            PALETTE["baize"], PALETTE["baize_hover"], PALETTE["paper"], PALETTE["gold"],
        )

    def set_active_tab(self, tab: str) -> None:
        if tab not in ("ask", "evidence", "pressure"):
            return
        self.active_tab = tab
        for b in self.tab_buttons:
            t_name = b.action_id.split(":", 1)[1]
            is_act = (t_name == tab)
            b.bg_color = PALETTE["baize"] if is_act else (28, 30, 27)
            b.hover_color = PALETTE["baize_hover"] if is_act else PALETTE["slate_hover"]
            b.border_color = PALETTE["gold"] if is_act else PALETTE["slate_border"]
            b.text_color = PALETTE["paper"] if is_act else PALETTE["paper_dark"]
        self._sync_tab_visibility()

    def _sync_tab_visibility(self) -> None:
        has_choices = bool(self.choice_buttons)
        for b in self.tactic_buttons:
            tab = self._btn_tab.get(b.action_id, "ask")
            if tab == "always":
                b.visible = True
            elif tab == "ask" and has_choices:
                # Когда в правой панели открыты ветки ответа — темы «Опроса» временно уступают им место
                b.visible = False
            else:
                b.visible = (tab == self.active_tab)

    def sync_topics(self, topics: list[DialogueTopic]) -> None:
        """Обновляет 3 контекстные кнопки во вкладке «Опрос» под текущего жителя."""
        self.topic_slots = list(topics[:3])
        for idx, btn in enumerate(self._topic_btns):
            if idx < len(self.topic_slots):
                t = self.topic_slots[idx]
                btn.action_id = f"topic:{t.topic_id}"
                self._btn_tab[btn.action_id] = "ask"
                max_ch = 38 if t.is_new else 44
                btn.set_label(clip_text(t.button_label, max_ch))
                btn.set_badge("НОВ" if t.is_new else "", PALETTE["amber_dial"])
            else:
                btn.action_id = f"topic_slot:{idx}"
                self._btn_tab[btn.action_id] = "ask"
                btn.set_label("—")
                btn.set_badge("")
        self._sync_tab_visibility()

    def set_dialogue_choices(self, choices: list[DialogueChoice] | None) -> None:
        """Размещает 2–3 ветвящиеся реплики внутри правой панели управления (не перекрывая портрет!)."""
        self.choice_buttons.clear()
        self._choice_full_labels.clear()
        if not choices:
            self._sync_tab_visibility()
            return
        self.set_active_tab("ask")
        for i, ch in enumerate(choices[:3]):
            by = 124 - i * 36
            tone_cols = {
                "empathy": (PALETTE["baize"], PALETTE["baize_hover"], PALETTE["paper"]),
                "press": (PALETTE["red_dim"], PALETTE["stamp_red"], PALETTE["paper"]),
                "deal": ((76, 58, 34), (102, 76, 42), PALETTE["amber_dial"]),
                "probe": (PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"]),
            }
            bg, hov, fg = tone_cols.get(ch.tone, (PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"]))
            act_id = f"choice:{ch.choice_id}"
            self._choice_full_labels[act_id] = ch.label
            self.choice_buttons.append(
                UIButton(
                    804, by, 450, 32, clip_text(ch.label, 52), act_id,
                    bg_color=bg, hover_color=hov, border_color=PALETTE["gold"],
                    text_color=fg, font_size=12, font_name=FONT_SANS, align_left=True,
                )
            )
        self._sync_tab_visibility()

    def set_active_incident(self, inc: WindowIncident | None) -> None:
        self.active_incident = inc if (inc and not inc.resolved) else None
        if self.active_incident:
            self.incident_title.text = clip_text(self.active_incident.title, 44)
            self.inc_accept_btn.set_label(clip_text(self.active_incident.accept_label, 17))
            self.inc_reject_btn.set_label(clip_text(self.active_incident.reject_label, 17))
            self.inc_accept_btn.visible = True
            self.inc_reject_btn.visible = True
        else:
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
            y = 532 - i * 48
            t_char = self.state.characters.get(cl.target_id)
            t_name = t_char.name.split()[0] if t_char else cl.target_id
            ver = " [ПОДЛИННИК]" if cl.verified_by_archivist is True else (" [ФАЛЬШИВКА]" if cl.verified_by_archivist is False else "")
            preview = f"{cl.title}{ver} — {cl.description}"
            if mode == "blackmail":
                aid = f"blackmail:{cl.clue_id}"
                self._picker_previews[aid] = preview
                self.clue_picker_btns.append(
                    UIButton(
                        204, y, 872, 40, clip_text(f"Прижать ({t_name}): {cl.title}{ver}", 68), aid,
                        bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
                        text_color=PALETTE["paper"], font_size=13, font_name=FONT_SANS, align_left=True,
                    )
                )
            else:
                aid_s = f"show:{cl.clue_id}"
                aid_g = f"give:{cl.clue_id}"
                self._picker_previews[aid_s] = preview
                self._picker_previews[aid_g] = f"ОТДАТЬ БЕЗВОЗВРАТНО: {preview}"
                self.clue_picker_btns.append(
                    UIButton(
                        204, y, 428, 40, clip_text(f"Показать ({t_name}): {cl.title}", 34), aid_s,
                        font_size=12, font_name=FONT_SANS, align_left=True,
                    )
                )
                self.clue_picker_btns.append(
                    UIButton(
                        648, y, 428, 40, clip_text(f"Отдать ({t_name}): {cl.title}", 34), aid_g,
                        bg_color=PALETTE["folder"], font_size=12, font_name=FONT_SANS, align_left=True,
                    )
                )

        self._append_picker_footer(total_pages)
        return True

    def open_lead_picker(self, page: int = 0) -> bool:
        """Открывает выбор сюжетной зацепки из дела для предъявления свидетелю."""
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
            y = 532 - i * 48
            tag = " [РАЗОБРАНО]" if ld.verified else " [НОВОЕ]"
            aid = f"lead:{ld.lead_id}"
            self._picker_previews[aid] = f"{ld.title}{tag}: {ld.description}"
            bg = PALETTE["paper_dark"] if ld.verified else PALETTE["baize"]
            fg = PALETTE["ink"] if ld.verified else PALETTE["paper"]
            self.clue_picker_btns.append(
                UIButton(
                    204, y, 872, 40, clip_text(f"{ld.title}{tag}", 68), aid,
                    bg_color=bg, hover_color=PALETTE["baize_hover"],
                    text_color=fg, font_size=13, font_name=FONT_SANS, align_left=True,
                )
            )
        self._append_picker_footer(total_pages)
        return True

    def open_confront_picker(self, page: int = 0) -> bool:
        """Открывает выбор факта из блокнота для очной ставки прямо у окошка (с подсветкой нестыковок)."""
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
            y = 532 - i * 48
            is_c = f.fact_id in contradict_ids
            prefix = "[НЕСТЫКОВКА!] " if is_c else ""
            bg = PALETTE["red_dim"] if is_c else PALETTE["slate_btn"]
            hov = PALETTE["stamp_red"] if is_c else PALETTE["slate_hover"]
            fg = PALETTE["amber_dial"] if is_c else PALETTE["paper"]
            aid = f"confront:{f.fact_id}"
            self._picker_previews[aid] = f.summary
            self.clue_picker_btns.append(
                UIButton(
                    204, y, 872, 40, clip_text(f"{prefix}{f.summary}", 68), aid,
                    bg_color=bg, hover_color=hov, border_color=PALETTE["gold"] if is_c else PALETTE["slate_border"],
                    text_color=fg, font_size=12, font_name=FONT_SANS, align_left=True,
                )
            )

        self._append_picker_footer(total_pages)
        return True

    def _append_picker_footer(self, total_pages: int) -> None:
        foot_y = 286
        if total_pages > 1:
            if self.clue_picker_page > 0:
                self.clue_picker_btns.append(UIButton(204, foot_y, 150, 36, "< Пред.", "page_prev", font_size=12, font_name=FONT_SANS))
            if self.clue_picker_page + 1 < total_pages:
                self.clue_picker_btns.append(UIButton(926, foot_y, 150, 36, "След. >", "page_next", font_size=12, font_name=FONT_SANS))

        self.clue_picker_btns.append(
            UIButton(SCREEN_WIDTH // 2 - 95, foot_y, 190, 36, "Закрыть (ESC)", "cancel", bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS)
        )

    def show_toast(self, text: str) -> None:
        self.sys_toast.text = clip_text(text, 78)
        self.toast_timer = 4.2

    def _sync_button_states(self, visitor: Character | None) -> None:
        has_v = visitor is not None
        actions_left = int(self.state.visitor_actions_left)
        has_clues = any(c.discovered_by_player for c in self.state.clues.values())
        has_leads = any(ld.discovered for ld in self.state.leads.values())

        for idx, btn in enumerate(self._topic_btns):
            topic = self.topic_slots[idx] if idx < len(self.topic_slots) else None
            cost = topic.cost if topic else 0
            # Арковые этапы с недостаточным доверием можно нажать бесплатно (показывают отказ) или при наличии хода
            if topic and topic.topic_id.startswith("arc:") and visitor and visitor.player_relation < topic.min_relation:
                btn.set_enabled(has_v)
            else:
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
        next_btn.set_label("Следующий свидетель >>" if has_v else "Позвать из очереди >>")
        next_btn.set_enabled(True)
        self.shoot_btn.set_enabled(has_v and self.state.bullets > 0)

    def update(self, dt: float, visitor: Character | None, mood: str = "neutral") -> None:
        self.current_visitor = visitor
        self.current_mood = mood
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer == 0:
                self.sys_toast.text = ""
        if visitor:
            update_nerve_state(visitor)
            tier = get_trust_tier_label(visitor.player_relation)
            nerve_lbl = get_nerve_tier_label(visitor.nerve_state)
            self.trust_lbl.text = f"Дов.: {tier[:10]}"
            self.nerve_lbl.text = f"Нервы: {nerve_lbl[:9]}"
        act_num = int(getattr(self.state, "act", 1))
        calls_rem = max(0, 6 - int(getattr(self.state, "calls_used_today", 0)))
        self.hud_top.text = (
            f"АКТ {act_num}/3 · СМЕНА {self.state.day}  |  "
            f"Вызовы: {calls_rem}/6  |  Ходы: {self.state.visitor_actions_left}/3  |  "
            f"Водка: {self.state.vodka} · Патр: {self.state.bullets}"
        )
        self.hud_ritual.text = f"Обряд {self.state.ritual_progress}%"
        self.empty_calls_lbl.text = f"Вызовов осталось на смену: {calls_rem}/6"
        if self.shoot_btn.visible:
            self.shoot_btn.set_label(f"ВЫСТРЕЛ ({self.state.bullets})")
        self._sync_button_states(visitor)

    def handle_mouse_press(self, x: float, y: float, looking_at_desk: bool) -> bool:
        """Обрабатывает переключение вкладок консоли. Возвращает True, если клик обработан."""
        if looking_at_desk or self.clue_picker_open:
            return False
        for b in self.tab_buttons:
            if b.contains(x, y):
                self.set_active_tab(b.action_id.split(":", 1)[1])
                return True
        return False

    def on_mouse_motion(self, x: float, y: float, looking_at_desk: bool) -> None:
        if self.clue_picker_open:
            self.hovered_picker_preview = ""
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
                if b.hovered and b.action_id in self._picker_previews:
                    self.hovered_picker_preview = self._picker_previews[b.action_id]
            return
        self.toggle_cam_btn.on_mouse_motion(x, y)
        self.end_day_btn.on_mouse_motion(x, y)
        self.shoot_btn.on_mouse_motion(x, y)
        if not looking_at_desk:
            for b in self.tab_buttons:
                b.on_mouse_motion(x, y)
            for b in self.tactic_buttons:
                b.on_mouse_motion(x, y)
            if self.active_tab == "ask":
                for b in self.choice_buttons:
                    b.on_mouse_motion(x, y)
            if self.active_incident:
                self.inc_accept_btn.on_mouse_motion(x, y)
                self.inc_reject_btn.on_mouse_motion(x, y)

    def draw_modals(self) -> None:
        if self.clue_picker_open:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (10, 9, 8, 182))
            draw_dossier_panel(180, 110, SCREEN_WIDTH - 360, 510, title_bar=True)
            self.picker_title_txt.draw()
            for b in self.clue_picker_btns:
                b.draw()
            draw_ledger_panel(204, 126, SCREEN_WIDTH - 408, 148, title_bar=False)
            if self.hovered_picker_preview:
                self.picker_preview_txt.color = PALETTE["paper"]
                self.picker_preview_txt.text = clip_text(self.hovered_picker_preview, 240)
            else:
                self.picker_preview_txt.color = PALETTE["paper_dark"]
                self.picker_preview_txt.text = "Наведите курсор на строку выше, чтобы прочитать полное описание."
            self.picker_preview_txt.x = 216
            self.picker_preview_txt.y = 260
            self.picker_preview_txt.draw()

        if self.sys_toast.text:
            arcade.draw_lrbt_rectangle_filled(320, SCREEN_WIDTH - 320, 626, 660, (16, 17, 15, 236))
            arcade.draw_lrbt_rectangle_outline(320, SCREEN_WIDTH - 320, 626, 660, PALETTE["gold"], 1)
            self.sys_toast.draw()

    def draw(self, looking_at_desk: bool, draw_modals: bool = True) -> None:
        # Угловая карточка статуса (верхний левый угол, без загромождения центра)
        arcade.draw_lrbt_rectangle_filled(16, 540, SCREEN_HEIGHT - 50, SCREEN_HEIGHT - 12, (14, 15, 13, 214))
        arcade.draw_lrbt_rectangle_outline(16, 540, SCREEN_HEIGHT - 50, SCREEN_HEIGHT - 12, PALETTE["slate_border"], 1)
        rit_frac = max(0.0, min(1.0, self.state.ritual_progress / max(1, self.state.ritual_max)))
        if rit_frac > 0:
            r_col = PALETTE["baize_hover"] if self.state.ritual_progress < 35 else (PALETTE["gold"] if self.state.ritual_progress < 70 else PALETTE["stamp_red"])
            arcade.draw_lrbt_rectangle_filled(17, 17 + round(522 * rit_frac), SCREEN_HEIGHT - 50, SCREEN_HEIGHT - 47, r_col)
        self.hud_top.draw()
        self.hud_ritual.draw()

        self.toggle_cam_btn.draw()
        self.end_day_btn.draw()

        if not looking_at_desk:
            # Индикаторы доверия и нервов внутри правой половины шапки стенограммы (не перекрывают окошко!)
            if self.current_visitor:
                self.trust_lbl.draw()
                draw_trust_bar(502, 131, 86, 10, self.current_visitor.player_relation)
                self.nerve_lbl.draw()
                draw_composure_bar(
                    686, 131, 82, 10,
                    getattr(self.current_visitor, "composure", 100),
                    getattr(self.current_visitor, "nerve_state", "calm"),
                )
            else:
                self.empty_calls_lbl.draw()

            # Компактная боковая панель действий строго справа (x=794..1264, центр экрана 100% открыт)
            arcade.draw_lrbt_rectangle_filled(794, 1264, 10, 226, (14, 15, 14, 238))
            arcade.draw_lrbt_rectangle_outline(794, 1264, 10, 226, PALETTE["slate_border"], 1)
            arcade.draw_line(796, 186, 1262, 186, (58, 56, 48), 1)

            for b in self.tab_buttons:
                b.draw()
            for b in self.tactic_buttons:
                b.draw()

            if self.choice_buttons and self.active_tab == "ask":
                self.choice_header_lbl.draw()
                for b in self.choice_buttons:
                    b.draw()
            elif self.active_tab == "pressure":
                self.pressure_hint_lbl.draw()

            self.shoot_btn.draw()

            # Входящее заявление — сбоку слева, вне центрального портрета
            if self.active_incident:
                draw_ledger_panel(18, 164, 336, 110, title_bar=False)
                self.incident_header.draw()
                self.incident_title.draw()
                self.inc_accept_btn.draw()
                self.inc_reject_btn.draw()

        if draw_modals:
            self.draw_modals()
