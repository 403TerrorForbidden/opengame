import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from core.rules import (
    find_contradiction_pairs_for_char,
    get_council_balance,
    get_trust_tier_label,
    is_raid_ready,
)
from data.dialogues import FACTION_MOTIVES
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_CONDENSED,
    FONT_HEADER,
    FONT_SANS,
    PALETTE,
    UIButton,
    draw_dossier_panel,
    draw_trust_bar,
)

class NotebookOverlay:
    """Папка дела № 14/86: 1) Личные дела подозреваемых, 2) Схема расследования, 3) Общий журнал и сверка."""

    def __init__(self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int):
        self.state = state
        self.desk_ctrl = desk_ctrl
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.active_tab = "dossier"  # "dossier" | "board" | "facts"
        self.selected_fact_ids: list[str] = []
        self.scroll_offset = 0
        self.page_size = 7
        self.selected_dossier_cid: str = next(iter(state.characters.keys()), "")
        self.dos_sub_mode: str = "bio"  # "bio" | "facts"

        self.close_btn = UIButton(
            screen_w - 185, screen_h - 74, 145, 36, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self.tab_btns = [
            UIButton(55, screen_h - 110, 290, 34, "1. Картотека жителей (Досье)", "tab:dossier", font_size=12, font_name=FONT_SANS),
            UIButton(355, screen_h - 110, 290, 34, "2. Совет, фракции и дело", "tab:board", font_size=12, font_name=FONT_SANS),
            UIButton(655, screen_h - 110, 295, 34, "3. Общий протокол и сверка", "tab:facts", font_size=12, font_name=FONT_SANS),
        ]

        self.scroll_up_btn = UIButton(515, screen_h - 152, 135, 32, "[^] Новее", "up", font_size=11, font_name=FONT_SANS)
        self.scroll_down_btn = UIButton(660, screen_h - 152, 135, 32, "[v] Раньше", "down", font_size=11, font_name=FONT_SANS)
        self.compare_btn = UIButton(
            515, 54, 340, 42, "Сверить 2 выделенные записи", "compare",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )

        # Кнопки пометок следователя в карточке подозреваемого
        self.tag_btns = [
            UIButton(460, screen_h - 216, 175, 30, "[?] Подозреваю", "tag:suspect", font_size=11, font_name=FONT_SANS),
            UIButton(643, screen_h - 216, 165, 30, "[+] Чист / Алиби", "tag:cleared", bg_color=PALETTE["baize"], text_color=PALETTE["paper"], font_size=11, font_name=FONT_SANS),
            UIButton(816, screen_h - 216, 175, 30, "[!] Сектант", "tag:cult", bg_color=PALETTE["red_dim"], text_color=PALETTE["paper"], font_size=11, font_name=FONT_SANS),
            UIButton(999, screen_h - 216, 135, 30, "Снять метку", "tag:", font_size=11, font_name=FONT_SANS),
        ]
        self.dos_sub_btns = [
            UIButton(460, screen_h - 254, 280, 28, "Личные заметки и характер", "dos_sub:bio", font_size=11, font_name=FONT_SANS),
            UIButton(748, screen_h - 254, 290, 28, "Показания и факты по жителю", "dos_sub:facts", font_size=11, font_name=FONT_SANS),
        ]
        self.auto_contradict_btn = UIButton(
            460, 56, 440, 38, "[!] Зафиксировать противоречие по карточке", "auto_contradict",
            bg_color=PALETTE["stamp_red"], hover_color=(190, 42, 34), text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS
        )
        self._current_auto_pair: tuple[str, str] | None = None

        self.header_text = arcade.Text(
            "ДЕЛО № 14/86 // ОПЕРАТИВНАЯ КАРТОТЕКА «ЗАРЯ-12»",
            55, screen_h - 62, PALETTE["red_dim"], 15, bold=True, font_name=FONT_BOOK
        )
        self.page_info_text = arcade.Text("", 810, screen_h - 140, PALETTE["ink"], 12, bold=True, font_name=FONT_SANS)
        self.verdict_text = arcade.Text("", 870, 72, PALETTE["red_dim"], 13, bold=True, font_name=FONT_HEADER)

        self.hovered_fact_summary: str | None = None
        self.tooltip_bg = (515, 104, 710, 96)
        self.tooltip_title = arcade.Text("ПОЛНЫЙ ТЕКСТ ЗАПИСИ:", 530, 104 + 96 - 18, PALETTE["red_dim"], 11, bold=True, font_name=FONT_CONDENSED)
        self.tooltip_text = arcade.Text("", 530, 104 + 96 - 36, PALETTE["ink"], 12, width=680, multiline=True, anchor_y="top", font_name=FONT_BODY)

        self.dossier_title = arcade.Text("", 460, screen_h - 150, PALETTE["red_dim"], 14, bold=True, font_name=FONT_BOOK)
        self.dossier_meta = arcade.Text("", 460, screen_h - 176, PALETTE["ink_soft"], 10, bold=True, font_name=FONT_SANS)
        self.dossier_body = arcade.Text("", 460, screen_h - 270, PALETTE["ink"], 12, width=745, multiline=True, anchor_y="top", font_name=FONT_BODY)
        self.dossier_facts_header = arcade.Text("ЗАПИСИ И ПОКАЗАНИЯ ПО ЭТОМУ ЖИТЕЛЮ:", 460, screen_h - 270, PALETTE["red_dim"], 12, bold=True, font_name=FONT_CONDENSED)
        self.dossier_facts_body = arcade.Text("", 460, screen_h - 296, PALETTE["ink"], 12, width=745, multiline=True, anchor_y="top", font_name=FONT_BODY)

        self.council_title = arcade.Text("БАЛАНС СИЛ В СОВЕТЕ ПОСЁЛКА", 62, screen_h - 148, PALETTE["red_dim"], 13, bold=True, font_name=FONT_BOOK)
        self.council_m_lbl = arcade.Text("", 62, screen_h - 178, PALETTE["ink"], 11, bold=True, font_name=FONT_SANS)
        self.council_i_lbl = arcade.Text("", 62, screen_h - 214, PALETTE["ink"], 11, bold=True, font_name=FONT_SANS)
        self.council_status_lbl = arcade.Text("", 62, screen_h - 248, PALETTE["red_dim"], 11, bold=True, font_name=FONT_CONDENSED)
        self.board_left = arcade.Text("", 62, screen_h - 274, PALETTE["ink"], 11, width=548, multiline=True, anchor_y="top", font_name=FONT_BODY)
        self.board_right = arcade.Text("", 646, screen_h - 148, PALETTE["ink"], 11, width=566, multiline=True, anchor_y="top", font_name=FONT_BODY)

        self.char_texts: list[arcade.Text] = []
        self.dossier_char_btns: list[UIButton] = []
        self.fact_buttons: list[UIButton] = []
        self._fact_summary_cache: dict[str, str] = {}
        self.rebuild_items()

    def rebuild_items(self) -> None:
        self._fact_summary_cache = {f.fact_id: f.summary for f in self.state.facts}
        self.char_texts.clear()
        self.dossier_char_btns.clear()
        self.fact_buttons.clear()

        for b in self.tab_btns:
            is_act = b.action_id == f"tab:{self.active_tab}"
            b.bg_color = PALETTE["paper"] if is_act else PALETTE["paper_dark"]

        for idx, c in enumerate(self.state.characters.values()):
            y = self.screen_h - 162 - idx * 42
            status = "выбыл" if (not c.alive or c.exiled) else ("в КПЗ" if c.in_kpz else c.profession)
            key_mark = " [КЛЮЧ]" if c.has_key else ""
            label = f"• {c.name} ({status}){key_mark}"
            self.char_texts.append(arcade.Text(label, 55, y, PALETTE["ink"], 11, bold=True, font_name=FONT_BODY))

            # Метка на левой карточке подозреваемого
            tag_badge = ""
            if c.char_id in self.state.proven_cult_ids:
                tag_badge = " [УЛИЧЁН]"
            elif c.player_tag == "cult":
                tag_badge = " [СЕКТ.]"
            elif c.player_tag == "suspect":
                tag_badge = " [ПОДОЗР.]"
            elif c.player_tag == "cleared" or c.cleared_by_alibi:
                tag_badge = " [ЧИСТ]"

            pairs = find_contradiction_pairs_for_char(self.state.facts, c.char_id)
            mismatch_mark = " [!]" if (pairs and c.char_id not in self.state.contradiction_targets) else ""

            is_sel = (c.char_id == self.selected_dossier_cid)
            self.dossier_char_btns.append(
                UIButton(
                    55, y - 8, 385, 35,
                    f"{c.name}{tag_badge}{mismatch_mark}", f"dos:{c.char_id}",
                    bg_color=PALETTE["paper"] if is_sel else PALETTE["paper_dark"],
                    border_color=PALETTE["stamp_red"] if mismatch_mark else PALETTE["ink_soft"],
                    font_size=11, font_name=FONT_SANS, align_left=True,
                )
            )

        all_facts = list(reversed(self.state.facts))
        total = len(all_facts)
        max_off = max(0, total - self.page_size)
        self.scroll_offset = max(0, min(self.scroll_offset, max_off))
        visible = all_facts[self.scroll_offset : self.scroll_offset + self.page_size]

        self.page_info_text.text = (
            f"Записи {self.scroll_offset + 1}–{self.scroll_offset + len(visible)} из {total}"
            if total else "Записей пока нет"
        )

        for idx, fct in enumerate(visible):
            y = self.screen_h - 196 - idx * 46
            is_sel = fct.fact_id in self.selected_fact_ids
            prefix = "[X] " if is_sel else "[ ] "
            bg = PALETTE["gold"] if is_sel else PALETTE["paper_dark"]
            short = fct.summary if len(fct.summary) <= 68 else fct.summary[:68].rstrip() + "…"
            self.fact_buttons.append(
                UIButton(515, y, 710, 38, prefix + short, f"fact:{fct.fact_id}", bg_color=bg, font_size=11, font_name=FONT_SANS, align_left=True)
            )

        for b in self.dos_sub_btns:
            is_act = b.action_id == f"dos_sub:{self.dos_sub_mode}"
            b.bg_color = PALETTE["gold"] if is_act else PALETTE["paper_dark"]

        # Личное дело выбранного жителя
        d_ch = self.state.characters.get(self.selected_dossier_cid)
        self._current_auto_pair = None
        if d_ch:
            rel_txt = get_trust_tier_label(d_ch.player_relation)
            ray_names = {1: "Запад", 2: "Север", 3: "Восток"}
            ray_str = ray_names.get(d_ch.house_ray, "Центр")
            key_s = "Ключ" if d_ch.has_key else "Без ключа"
            alibi_s = " | АЛИБИ" if d_ch.cleared_by_alibi else ""
            coerced_s = " | ПРИЖАТ" if d_ch.char_id in getattr(self.state, "coerced_ids", set()) else ""
            self.dossier_title.text = f"ЛИЧНОЕ ДЕЛО: {d_ch.name.upper()}"
            self.dossier_meta.text = (
                f"{d_ch.house_label} ({ray_str}) · {d_ch.layer1_role} | "
                f"Доверие: {rel_txt} ({d_ch.player_relation:+d}) | Душа: {d_ch.unlocked_bg_stage}/3 | {key_s}{alibi_s}{coerced_s}"
            )
            notes = d_ch.background_notes if d_ch.background_notes else [
                "Вы ещё не беседовали с этим жителем по душам. Нажмите «О себе» или «По душам» у окошка."
            ]
            self.dossier_body.text = "\n\n".join(f"— {n}" for n in notes[-4:])

            subj_facts = [f for f in reversed(self.state.facts) if f.subject_id == d_ch.char_id]
            if subj_facts:
                self.dossier_facts_body.text = "\n\n".join(f"• {f.summary}" for f in subj_facts[:6])
            else:
                self.dossier_facts_body.text = "Записей ночных наблюдений и показаний по этому жителю пока нет."

            pairs = find_contradiction_pairs_for_char(self.state.facts, d_ch.char_id)
            if pairs:
                f1, f2 = pairs[0]
                self._current_auto_pair = (f1.fact_id, f2.fact_id)
                self.auto_contradict_btn.visible = True
            else:
                self.auto_contradict_btn.visible = False

        # Вкладка 2: Совет, мотивы фракций и дело Громова
        bal = get_council_balance(self.state)
        self._council_bal = bal
        self.council_m_lbl.text = f"Самогонщики: {bal['moonshiners_inf']}% влияния  (силовых голосов: {bal['moonshiners_power']})"
        self.council_i_lbl.text = f"Интеллигенция: {bal['intelligentsia_inf']}% влияния  (силовых голосов: {bal['intelligentsia_power']})"
        dom = bal["dominant"]
        if dom:
            dom_name = "Артель самогонщиков" if dom == "moonshiners" else "Кружок интеллигенции"
            if bal["dominant_hostile"]:
                self.council_status_lbl.text = f"ТРЕВОГА: {dom_name.upper()} ОЗЛОБЛЕНЫ — ГРОЗИТ СМЕЩЕНИЕ 2/3!"
                self.council_status_lbl.color = PALETTE["stamp_red"]
            else:
                self.council_status_lbl.text = f"ДОМИНИРУЕТ В СОВЕТЕ: {dom_name} (прижатых голосов: {bal['coerced_count']})"
                self.council_status_lbl.color = PALETTE["baize"]
        else:
            self.council_status_lbl.text = f"Баланс сил в Совете сохраняется (прижатых уликами: {bal['coerced_count']})"
            self.council_status_lbl.color = PALETTE["ink_soft"]

        left_parts = [
            "МОТИВЫ И РЫЧАГИ ФРАКЦИЙ:",
            f"• {FACTION_MOTIVES['moonshiners']['title']}: {FACTION_MOTIVES['moonshiners']['motive']}",
            f"• {FACTION_MOTIVES['intelligentsia']['title']}: {FACTION_MOTIVES['intelligentsia']['motive']}",
            f"• {FACTION_MOTIVES['civilian']['title']}: {FACTION_MOTIVES['civilian']['leverage_hint']}",
            "",
            "КОМПРОМАТ, ПЕРЕДАННЫЙ В СОВЕТ:",
        ]
        lev_notes = getattr(self.state, "council_leverage_notes", [])
        if lev_notes:
            left_parts.extend(f"• {ln}" for ln in lev_notes[-3:])
        else:
            left_parts.append("   Пока ни одна улика не передана кланам. Отданная на чужака бумага укрепляет их блок.")
        self.board_left.text = "\n".join(left_parts)

        tagged_suspects = [c.name for c in self.state.characters.values() if c.player_tag in ("suspect", "cult")]
        proven_names = [self.state.characters[cid].name for cid in self.state.proven_cult_ids if cid in self.state.characters]
        cleared_names = [c.name for c in self.state.characters.values() if c.player_tag == "cleared" or c.cleared_by_alibi]
        spec_lines = [
            f"• {n}" for n in self.state.gromov_notes
            if n.startswith("[Наблюдение") or n.startswith("[Показания")
        ]
        ray_names_full = {1: "Западная чаща", 2: "Северная просека", 3: "Восточная старая мельница"}
        sector_txt = ray_names_full.get(self.state.known_cult_site_ray, "Не вычислен (нужна слежка или очная ставка)")
        raid_ok, raid_msg = is_raid_ready(self.state)
        gromov_lines = [ln for ln in self.state.gromov_notes if not ln.startswith("[Наблюдение")][:3]
        right_parts = [
            "1. ПОДОЗРЕВАЕМЫЕ В КУЛЬТЕ КОЛОБКА (цель — 3 чел.):",
            f"   Уличены: {', '.join(proven_names) if proven_names else 'пока никого'}",
            f"   Пометки: {', '.join(tagged_suspects) if tagged_suspects else 'не отмечены'}  |  Алиби: {', '.join(cleared_names) if cleared_names else '—'}",
            "",
            "2. НАБЛЮДЕНИЯ СПЕЦИАЛИСТОВ (Фельдшер / Сельпо / Генетик / Егерь / Архив):",
        ]
        if spec_lines:
            right_parts.extend(spec_lines[-3:])
        else:
            right_parts.append("   Расположите специалистов и жмите «Беседа / Наблюдение» у окошка.")
        right_parts.extend([
            "",
            "3. ОЧАГ РИТУАЛА И ДЕЛО ГРОМОВА:",
            f"   Сектор капища: {sector_txt}",
            f"   Глава дела: {self.state.gromov_chapter}/4  |  Рейд: {'ГОТОВ (вечером)' if raid_ok else raid_msg}",
        ])
        right_parts.extend(f"• {n}" for n in gromov_lines)
        self.board_right.text = "\n".join(right_parts)

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        for b in self.tab_btns:
            b.on_mouse_motion(x, y)
        self.hovered_fact_summary = None
        if self.active_tab == "facts":
            self.scroll_up_btn.on_mouse_motion(x, y)
            self.scroll_down_btn.on_mouse_motion(x, y)
            self.compare_btn.on_mouse_motion(x, y)
            for b in self.fact_buttons:
                b.on_mouse_motion(x, y)
                if b.hovered:
                    _, fid = b.action_id.split(":", 1)
                    self.hovered_fact_summary = self._fact_summary_cache.get(fid)
        elif self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                b.on_mouse_motion(x, y)
            for b in self.tag_btns:
                b.on_mouse_motion(x, y)
            for b in self.dos_sub_btns:
                b.on_mouse_motion(x, y)
            if self.auto_contradict_btn.visible:
                self.auto_contradict_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.close_btn.contains(x, y):
            return True
        for b in self.tab_btns:
            if b.contains(x, y):
                self.active_tab = b.action_id.split(":", 1)[1]
                self.rebuild_items()
                return False

        if self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                if b.contains(x, y):
                    self.selected_dossier_cid = b.action_id.split(":", 1)[1]
                    self.rebuild_items()
                    return False
            for b in self.tag_btns:
                if b.contains(x, y) and self.selected_dossier_cid:
                    _, tag_val = b.action_id.split(":", 1)
                    self.desk_ctrl.set_player_tag(self.selected_dossier_cid, tag_val)
                    self.rebuild_items()
                    return False
            for b in self.dos_sub_btns:
                if b.contains(x, y):
                    self.dos_sub_mode = b.action_id.split(":", 1)[1]
                    self.rebuild_items()
                    return False
            if self.auto_contradict_btn.visible and self.auto_contradict_btn.contains(x, y) and self._current_auto_pair:
                ok = self.desk_ctrl.compare_notebook_facts(*self._current_auto_pair)
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ ЗАФИКСИРОВАНО В ДЕЛЕ!" if ok else "Не найдено"
                self.rebuild_items()
                return False
            return False

        if self.active_tab == "board":
            return False

        if self.scroll_up_btn.contains(x, y):
            self.scroll_offset = max(0, self.scroll_offset - 1)
            self.rebuild_items()
            return False
        if self.scroll_down_btn.contains(x, y):
            self.scroll_offset += 1
            self.rebuild_items()
            return False

        if self.compare_btn.contains(x, y):
            if len(self.selected_fact_ids) != 2:
                self.verdict_text.text = "Выделите ровно 2 записи!"
            else:
                f1, f2 = self.selected_fact_ids
                ok = self.desk_ctrl.compare_notebook_facts(f1, f2)
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ ЗАФИКСИРОВАНО!" if ok else "Связи не найдено"
                self.selected_fact_ids.clear()
                self.rebuild_items()
            return False

        for b in self.fact_buttons:
            if b.contains(x, y):
                _, fid = b.action_id.split(":", 1)
                if fid in self.selected_fact_ids:
                    self.selected_fact_ids.remove(fid)
                else:
                    if len(self.selected_fact_ids) >= 2:
                        self.selected_fact_ids.pop(0)
                    self.selected_fact_ids.append(fid)
                self.rebuild_items()
                return False

        return False

    def _draw_influence_bar(self, x: float, y: float, w: float, h: float, val: int, fill_col: tuple) -> None:
        arcade.draw_lrbt_rectangle_filled(x, x + w, y, y + h, (36, 30, 24))
        arcade.draw_lrbt_rectangle_outline(x, x + w, y, y + h, PALETTE["ink_soft"], 1)
        frac = max(0.0, min(1.0, val / 100.0))
        if frac > 0:
            arcade.draw_lrbt_rectangle_filled(x + 2, x + 2 + (w - 4) * frac, y + 2, y + h - 2, fill_col)
        # Порог доминирования (30%)
        mx = x + w * 0.30
        arcade.draw_line(mx, y, mx, y + h, PALETTE["gold"], 2)

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (12, 10, 8, 196))
        draw_dossier_panel(30, 30, self.screen_w - 60, self.screen_h - 60, title_bar=True)
        self.header_text.draw()
        self.close_btn.draw()
        for b in self.tab_btns:
            b.draw()

        if self.active_tab == "facts":
            self.page_info_text.draw()
            self.scroll_up_btn.draw()
            self.scroll_down_btn.draw()
            self.compare_btn.draw()
            self.verdict_text.draw()
            for t in self.char_texts:
                t.draw()
            for b in self.fact_buttons:
                b.draw()
            if self.hovered_fact_summary:
                bx, by, bw, bh = self.tooltip_bg
                draw_dossier_panel(bx, by, bw, bh, title_bar=False)
                self.tooltip_title.draw()
                self.tooltip_text.text = self.hovered_fact_summary
                self.tooltip_text.draw()
        elif self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                b.draw()
            self.dossier_title.draw()
            self.dossier_meta.draw()
            for b in self.tag_btns:
                b.draw()
            for b in self.dos_sub_btns:
                b.draw()
            d_ch = self.state.characters.get(self.selected_dossier_cid)
            if d_ch:
                draw_trust_bar(1020, self.screen_h - 155, 190, 14, d_ch.player_relation)
            if self.dos_sub_mode == "bio":
                self.dossier_body.draw()
            else:
                self.dossier_facts_header.draw()
                self.dossier_facts_body.draw()
            if self.auto_contradict_btn.visible:
                self.auto_contradict_btn.draw()
                if self.verdict_text.text:
                    self.verdict_text.x = 920
                    self.verdict_text.y = 75
                    self.verdict_text.draw()
        elif self.active_tab == "board":
            arcade.draw_line(628, 56, 628, self.screen_h - 132, PALETTE["ink_soft"], 1)
            self.council_title.draw()
            self.council_m_lbl.draw()
            bal = getattr(self, "_council_bal", {"moonshiners_inf": 0, "intelligentsia_inf": 0})
            self._draw_influence_bar(62, self.screen_h - 196, 535, 12, int(bal["moonshiners_inf"]), PALETTE["amber_dial"])
            self.council_i_lbl.draw()
            self._draw_influence_bar(62, self.screen_h - 232, 535, 12, int(bal["intelligentsia_inf"]), PALETTE["baize_hover"])
            self.council_status_lbl.draw()
            self.board_left.draw()
            self.board_right.draw()
