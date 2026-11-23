import arcade
from core.entities import Character, GameState, WindowIncident
from core.rules import (
    find_contradiction_pairs_for_char,
    get_ritual_stage_info,
    get_trust_tier_label,
)
from ui.widgets import (
    FONT_CONDENSED,
    FONT_HEADER,
    FONT_POSTER,
    FONT_SANS,
    PALETTE,
    UIButton,
    draw_dossier_panel,
    draw_ledger_panel,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class DutyHUD:
    """Чистый советский интерфейс дежурной части 1986: без перегруженных полос и с работой через стол."""

    def __init__(self, state: GameState):
        self.state = state
        self.current_visitor: Character | None = None
        self.current_mood: str = "neutral"

        self.hud_top = arcade.Text(
            "", 16, SCREEN_HEIGHT - 24, PALETTE["paper"], 11,
            anchor_y="center", bold=True, font_name=FONT_SANS,
        )
        self.sys_toast = arcade.Text(
            "", SCREEN_WIDTH // 2, SCREEN_HEIGHT - 74, PALETTE["amber_dial"], 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.toast_timer = 0.0

        self.left_header = arcade.Text(
            "ОПРОС И ОЧНАЯ СТАВКА", 117, 616, PALETTE["amber_dial"], 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_CONDENSED,
        )
        self.right_header = arcade.Text(
            "МЕРЫ И ВОЗДЕЙСТВИЕ", SCREEN_WIDTH - 117, 616, PALETTE["amber_dial"], 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_CONDENSED,
        )

        self.desk_hint = arcade.Text(
            "РАБОЧИЙ СТОЛ ДЕЖУРНОГО: выберите Телефон (вызов), Журнал (картотека и Совет), Карту, Наган или Ящик улик справа",
            SCREEN_WIDTH // 2, 22, PALETTE["amber_dial"], 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_SANS,
        )

        # Главная кнопка переключения камеры на рабочий стол (и обратно к окошку)
        self.toggle_cam_btn = UIButton(
            SCREEN_WIDTH - 456, SCREEN_HEIGHT - 41, 220, 34, "[v] Осмотреть стол (S)", "toggle_cam",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )
        self.end_day_btn = UIButton(
            SCREEN_WIDTH - 224, SCREEN_HEIGHT - 41, 210, 34, "Завершить смену >>", "end_day",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )
        self.shoot_btn = UIButton(
            SCREEN_WIDTH - 224, 152, 214, 44, "ВЫСТРЕЛ", "shoot",
            bg_color=PALETTE["stamp_red"], hover_color=(190, 42, 34),
            border_color=PALETTE["gold"], text_color=PALETTE["paper"], font_size=13, font_name=FONT_POSTER,
        )
        self.shoot_btn.visible = False

        # Полоса входящего заявления/жалобы (строго над окном диалога y=166..208)
        self.incident_title = arcade.Text(
            "", 246, 187, PALETTE["amber_dial"], 12,
            anchor_y="center", bold=True, font_name=FONT_CONDENSED,
        )
        self.inc_accept_btn = UIButton(
            564, 172, 232, 30, "Принять", "inc_accept",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["slate_border"], text_color=PALETTE["paper"], font_size=11, font_name=FONT_SANS,
        )
        self.inc_reject_btn = UIButton(
            804, 172, 230, 30, "Отклонить", "inc_reject",
            bg_color=PALETTE["slate_btn"], hover_color=PALETTE["red_dim"],
            border_color=PALETTE["slate_border"], text_color=PALETTE["paper_dark"], font_size=11, font_name=FONT_SANS,
        )
        self.active_incident: WindowIncident | None = None

        self.tactic_buttons: list[UIButton] = []
        self.clue_picker_open = False
        self.clue_picker_mode = "inspect"
        self.clue_picker_page = 0
        self.clue_picker_btns: list[UIButton] = []
        self._build_tactic_buttons()

    def _build_tactic_buttons(self) -> None:
        left = (
            ("ask_self", "О себе (личность)"),
            ("chat_specialist", "Беседа / Наблюдение"),
            ("talk_soul", "По душам (доверие)"),
            ("ask_h1", "Ночь: I половина"),
            ("ask_h2", "Ночь: II половина"),
            ("ask_sightings", "Кто что видел"),
            ("confront", "Очная ставка (факт)"),
            ("show_clue", "Улика / Экспертиза"),
        )
        right = (
            ("bribe_vodka", "Угостить (Водка)"),
            ("gift", "Вручить подарок"),
            ("flirt", "Проявить симпатию"),
            ("force", "Нажим силой"),
            ("blackmail", "Прижать уликой"),
            ("bluff", "Блефовать"),
            ("kpz", "Посадить в КПЗ"),
            ("next_visitor", "Следующий >>"),
        )
        for i, (act, lbl) in enumerate(left):
            if act == "talk_soul":
                bg, hov, fg, brd = PALETTE["baize"], PALETTE["baize_hover"], PALETTE["paper"], PALETTE["slate_border"]
            elif act == "confront":
                bg, hov, fg, brd = (68, 52, 34), (92, 70, 44), PALETTE["amber_dial"], PALETTE["gold"]
            elif act == "chat_specialist":
                bg, hov, fg, brd = (44, 54, 46), (58, 74, 60), PALETTE["paper"], PALETTE["slate_border"]
            else:
                bg, hov, fg, brd = PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"], PALETTE["slate_border"]
            self.tactic_buttons.append(
                UIButton(
                    18, 558 - i * 42, 198, 36, lbl, act,
                    bg_color=bg, hover_color=hov, border_color=brd,
                    text_color=fg, font_size=11, font_name=FONT_SANS,
                )
            )
        for i, (act, lbl) in enumerate(right):
            if act == "next_visitor":
                bg, hov, fg = PALETTE["baize"], PALETTE["baize_hover"], PALETTE["paper"]
            elif act == "kpz":
                bg, hov, fg = PALETTE["red_dim"], PALETTE["stamp_red"], PALETTE["paper"]
            else:
                bg, hov, fg = PALETTE["slate_btn"], PALETTE["slate_hover"], PALETTE["paper"]
            self.tactic_buttons.append(
                UIButton(
                    SCREEN_WIDTH - 216, 558 - i * 42, 198, 36, lbl, act,
                    bg_color=bg, hover_color=hov, border_color=PALETTE["slate_border"],
                    text_color=fg, font_size=11, font_name=FONT_SANS,
                )
            )

    def set_active_incident(self, inc: WindowIncident | None) -> None:
        self.active_incident = inc if (inc and not inc.resolved) else None
        if self.active_incident:
            raw_t = self.active_incident.title.upper()
            short_t = raw_t if len(raw_t) <= 30 else raw_t[:28].rstrip() + "..."
            self.incident_title.text = short_t
            self.inc_accept_btn.set_label(self.active_incident.accept_label[:25])
            self.inc_reject_btn.set_label(self.active_incident.reject_label[:24])
            self.inc_accept_btn.visible = True
            self.inc_reject_btn.visible = True
        else:
            self.inc_accept_btn.visible = False
            self.inc_reject_btn.visible = False

    def open_clue_picker(self, mode: str = "inspect", page: int = 0) -> bool:
        self.clue_picker_btns.clear()
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        if not found:
            self.show_toast("У вас пока нет найденных улик! Обыскивайте дома и сверяйте ящик на столе.")
            return False

        self.clue_picker_open = True
        self.clue_picker_mode = mode
        total_pages = max(1, (len(found) + 4) // 5)
        self.clue_picker_page = max(0, min(page, total_pages - 1))
        chunk = found[self.clue_picker_page * 5 : self.clue_picker_page * 5 + 5]

        for i, cl in enumerate(chunk):
            y = SCREEN_HEIGHT - 190 - i * 48
            t_char = self.state.characters.get(cl.target_id)
            t_name = t_char.name if t_char else cl.target_id
            if mode == "blackmail":
                self.clue_picker_btns.append(
                    UIButton(
                        240, y, 800, 40, f"Прижать ({t_name}): {cl.title[:48]}", f"blackmail:{cl.clue_id}",
                        bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
                        text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
                    )
                )
            else:
                self.clue_picker_btns.append(
                    UIButton(240, y, 395, 40, f"Показать ({t_name}): {cl.title[:22]}", f"show:{cl.clue_id}", font_size=12, font_name=FONT_SANS)
                )
                self.clue_picker_btns.append(
                    UIButton(645, y, 395, 40, f"Отдать ({t_name}): {cl.title[:22]}", f"give:{cl.clue_id}", bg_color=PALETTE["folder"], font_size=12, font_name=FONT_SANS)
                )

        foot_y = SCREEN_HEIGHT - 190 - len(chunk) * 48 - 6
        if total_pages > 1:
            if self.clue_picker_page > 0:
                self.clue_picker_btns.append(UIButton(240, foot_y, 150, 36, "< Пред.", "page_prev", font_size=12, font_name=FONT_SANS))
            if self.clue_picker_page + 1 < total_pages:
                self.clue_picker_btns.append(UIButton(890, foot_y, 150, 36, "След. >", "page_next", font_size=12, font_name=FONT_SANS))

        self.clue_picker_btns.append(
            UIButton(SCREEN_WIDTH // 2 - 95, foot_y, 190, 36, "Закрыть", "cancel", bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS)
        )
        return True

    def open_confront_picker(self, page: int = 0) -> bool:
        """Открывает выбор факта из блокнота для очной ставки прямо у окошка (с подсветкой нестыковок)."""
        v = self.current_visitor
        if not v:
            self.show_toast("Сначала вызовите жителя по Телефону на столе!")
            return False
        if not self.state.facts:
            self.show_toast("В журнале пока нет записей для очной ставки — опросите жителей!")
            return False

        self.clue_picker_btns.clear()
        self.clue_picker_open = True
        self.clue_picker_mode = "confront"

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
            y = SCREEN_HEIGHT - 190 - i * 48
            is_c = f.fact_id in contradict_ids
            prefix = "[НЕСТЫКОВКА!] " if is_c else ""
            bg = PALETTE["red_dim"] if is_c else PALETTE["slate_btn"]
            hov = PALETTE["stamp_red"] if is_c else PALETTE["slate_hover"]
            fg = PALETTE["amber_dial"] if is_c else PALETTE["paper"]
            self.clue_picker_btns.append(
                UIButton(
                    240, y, 800, 40, f"{prefix}{f.summary[:66]}", f"confront:{f.fact_id}",
                    bg_color=bg, hover_color=hov, border_color=PALETTE["gold"] if is_c else PALETTE["slate_border"],
                    text_color=fg, font_size=11, font_name=FONT_SANS, align_left=True,
                )
            )

        foot_y = SCREEN_HEIGHT - 190 - len(chunk) * 48 - 6
        if total_pages > 1:
            if self.clue_picker_page > 0:
                self.clue_picker_btns.append(UIButton(240, foot_y, 150, 36, "< Пред.", "page_prev", font_size=12, font_name=FONT_SANS))
            if self.clue_picker_page + 1 < total_pages:
                self.clue_picker_btns.append(UIButton(890, foot_y, 150, 36, "След. >", "page_next", font_size=12, font_name=FONT_SANS))

        self.clue_picker_btns.append(
            UIButton(SCREEN_WIDTH // 2 - 95, foot_y, 190, 36, "Закрыть", "cancel", bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS)
        )
        return True

    def show_toast(self, text: str) -> None:
        self.sys_toast.text = text
        self.toast_timer = 4.2

    def update(self, dt: float, visitor: Character | None, mood: str = "neutral") -> None:
        self.current_visitor = visitor
        self.current_mood = mood
        if self.toast_timer > 0:
            self.toast_timer = max(0.0, self.toast_timer - dt)
            if self.toast_timer == 0:
                self.sys_toast.text = ""
        if visitor:
            tier = get_trust_tier_label(visitor.player_relation)
            v_str = f"{visitor.name} ({tier})"
        else:
            v_str = "У окошка никого"
        self.hud_top.text = (
            f"СМЕНА {self.state.day} | ОБРЯД: {self.state.ritual_progress}% | "
            f"ХОДЫ: {self.state.visitor_actions_left}/3 | ВОДКА: {self.state.vodka} | "
            f"ПАТР: {self.state.bullets} | {v_str}"
        )
        if self.shoot_btn.visible:
            self.shoot_btn.set_label(f"ВЫСТРЕЛ ({self.state.bullets})")

    def on_mouse_motion(self, x: float, y: float, looking_at_desk: bool) -> None:
        if self.clue_picker_open:
            for b in self.clue_picker_btns:
                b.on_mouse_motion(x, y)
            return
        self.toggle_cam_btn.on_mouse_motion(x, y)
        self.end_day_btn.on_mouse_motion(x, y)
        self.shoot_btn.on_mouse_motion(x, y)
        if not looking_at_desk:
            for b in self.tactic_buttons:
                b.on_mouse_motion(x, y)
            if self.active_incident:
                self.inc_accept_btn.on_mouse_motion(x, y)
                self.inc_reject_btn.on_mouse_motion(x, y)

    def draw(self, looking_at_desk: bool) -> None:
        # Единственная строгая верхняя панель — без громоздкой полосы быстрого доступа
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, SCREEN_HEIGHT - 48, SCREEN_HEIGHT, (18, 19, 17, 246))
        arcade.draw_line(0, SCREEN_HEIGHT - 48, SCREEN_WIDTH, SCREEN_HEIGHT - 48, PALETTE["red_dim"], 2)
        self.hud_top.draw()
        self.toggle_cam_btn.draw()
        self.end_day_btn.draw()

        if looking_at_desk:
            arcade.draw_lrbt_rectangle_filled(120, SCREEN_WIDTH - 120, 6, 38, (18, 19, 17, 224))
            arcade.draw_lrbt_rectangle_outline(120, SCREEN_WIDTH - 120, 6, 38, PALETTE["slate_border"], 1)
            self.desk_hint.draw()
        else:
            # Чистые боковые пульты только для допроса (никакого спама карточек внизу!)
            draw_ledger_panel(10, 246, 214, 392, title_bar=True)
            draw_ledger_panel(SCREEN_WIDTH - 224, 246, 214, 392, title_bar=True)
            self.left_header.draw()
            self.right_header.draw()

            for b in self.tactic_buttons:
                b.draw()
            self.shoot_btn.draw()

            if self.active_incident:
                draw_ledger_panel(236, 166, 808, 42, title_bar=False)
                self.incident_title.draw()
                self.inc_accept_btn.draw()
                self.inc_reject_btn.draw()

        if self.clue_picker_open:
            draw_dossier_panel(215, 160, SCREEN_WIDTH - 430, SCREEN_HEIGHT - 285, title_bar=True)
            for b in self.clue_picker_btns:
                b.draw()

        if self.sys_toast.text:
            arcade.draw_lrbt_rectangle_filled(150, SCREEN_WIDTH - 150, SCREEN_HEIGHT - 92, SCREEN_HEIGHT - 56, (20, 21, 18, 242))
            arcade.draw_lrbt_rectangle_outline(150, SCREEN_WIDTH - 150, SCREEN_HEIGHT - 92, SCREEN_HEIGHT - 56, PALETTE["gold"], 1)
            self.sys_toast.draw()
