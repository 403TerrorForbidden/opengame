import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from core.entities import GameState
from core.rules import (
    find_contradiction_pairs_for_char,
    get_council_balance,
    get_nerve_tier_label,
    get_trust_tier_label,
    is_raid_ready,
    update_nerve_state,
)
from data.dialogues import FACTION_MOTIVES, GROMOV_CHAPTERS, PERSONAL_ARCS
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
    draw_composure_bar,
    draw_dossier_panel,
    draw_stamp_oval,
    draw_trust_bar,
)


class NotebookOverlay:
    """Единый журнал дела № 14/86: 5 вкладок с ярлычками, досье, записки Громова, печать РОВД и подсказки."""

    def __init__(self, state: GameState, desk_ctrl: DeskAndEveningController, screen_w: int, screen_h: int):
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
        self.dos_total_pages = 1
        self.leads_page = 0
        self.selected_gromov_chapter: int = max(1, min(8, int(getattr(state, "gromov_chapter", 1) or 1)))
        self.tooltip = HoverTooltip(screen_w, screen_h)

        self.close_btn = UIButton(
            screen_w - 196, screen_h - 68, 148, 34, "Закрыть (ESC)", "close",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"], text_color=PALETTE["paper"],
            font_size=12, font_name=FONT_HEADER,
        )

        # 5 выступающих ярлычков строго в пределах x=56..1230 без перекрытий
        self._tab_specs: list[tuple[str, int, int, str]] = [
            ("tab:dossier", 56, 224, "1. Досье жителей"),
            ("tab:leads", 288, 224, "2. Улики и зацепки"),
            ("tab:board", 520, 232, "3. Совет посёлка"),
            ("tab:gromov", 760, 232, "4. Записки Громова"),
            ("tab:facts", 1000, 230, "5. Протокол и сверка"),
        ]
        self._tab_labels: list[tuple[str, CrispText]] = [
            (
                aid,
                CrispText(
                    lbl, tx + tw // 2, screen_h - 97, PALETTE["ink"], 12,
                    width=tw - 14, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_HEADER,
                ),
            )
            for aid, tx, tw, lbl in self._tab_specs
        ]

        self.scroll_up_btn = TypewriterActionItem(
            492, screen_h - 156, 122, 26, "[^] Новее", "up", font_size=12, font_name=FONT_MONO, align="center",
        )
        self.scroll_down_btn = TypewriterActionItem(
            620, screen_h - 156, 122, 26, "[v] Раньше", "down", font_size=12, font_name=FONT_MONO, align="center",
        )
        self.facts_filter_btn = TypewriterActionItem(
            750, screen_h - 156, 224, 26, "Фильтр: ВСЕ", "facts_filter_clear", font_size=12, font_name=FONT_MONO, align="center",
            tooltip_text="Кликните по жителю слева для отбора его показаний или нажмите здесь для сброса.",
        )
        self.compare_btn = UIButton(
            492, 48, 340, 38, "Сверить 2 выделенные записи", "compare",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"],
            font_size=12, font_name=FONT_HEADER,
        )

        self._dos_divider_y = screen_h - 224
        self.tag_btns = [
            TypewriterActionItem(474, screen_h - 254, 168, 26, "[?] Подозреваю", "tag:suspect", font_size=12, font_name=FONT_MONO),
            TypewriterActionItem(648, screen_h - 254, 168, 26, "[+] Чист / Алиби", "tag:cleared", font_size=12, font_name=FONT_MONO),
            TypewriterActionItem(824, screen_h - 254, 152, 26, "СЕКТАНТ", "tag:cult", danger=True, font_size=12, font_name=FONT_MONO, align="center"),
            TypewriterActionItem(986, screen_h - 254, 146, 26, "Снять метку", "tag:", font_size=12, font_name=FONT_MONO),
        ]
        self.dos_sub_btns = [
            TypewriterActionItem(474, screen_h - 290, 250, 26, "Личные заметки и арка", "dos_sub:bio", font_size=12, font_name=FONT_HEADER),
            TypewriterActionItem(736, screen_h - 290, 244, 26, "Показания по жителю", "dos_sub:facts", font_size=12, font_name=FONT_HEADER),
        ]
        self.dos_prev_btn = TypewriterActionItem(996, screen_h - 290, 98, 26, "< Пред.", "dos_prev", font_size=12, font_name=FONT_MONO, align="center")
        self.dos_next_btn = TypewriterActionItem(1102, screen_h - 290, 98, 26, "След. >", "dos_next", font_size=12, font_name=FONT_MONO, align="center")

        self.auto_contradict_btn = UIButton(
            474, 48, 412, 36, "[!] Зафиксировать противоречие по карточке", "auto_contradict",
            bg_color=PALETTE["stamp_red"], hover_color=(190, 42, 34), text_color=PALETTE["paper"],
            font_size=12, font_name=FONT_HEADER,
        )
        self._current_auto_pair: tuple[str, str] | None = None

        self.leads_prev_btn = UIButton(58, 48, 150, 36, "< Пред.", "leads_prev", font_size=12, font_name=FONT_HEADER)
        self.leads_next_btn = UIButton(220, 48, 150, 36, "След. >", "leads_next", font_size=12, font_name=FONT_HEADER)
        self.leads_page_lbl = CrispText("", 390, 66, PALETTE["ink_soft"], 12, width=220, anchor_y="center", bold=True, font_name=FONT_MONO)
        self.leads_left_hdr = CrispText(
            "СЮЖЕТНЫЕ ЗАЦЕПКИ И СЛЕДЫ ПО ДЕЛУ", 58, screen_h - 142, PALETTE["red_dim"], 14, width=548, bold=True, font_name=FONT_HEADER,
        )
        self.leads_right_hdr = CrispText(
            "ВЕЩЕСТВЕННЫЕ УЛИКИ (ЯЩИК СТОЛА)", 648, screen_h - 142, PALETTE["red_dim"], 14, width=565, bold=True, font_name=FONT_HEADER,
        )
        self.leads_left_body = CrispText(
            "", 58, screen_h - 174, PALETTE["ink"], 13, width=548, multiline=True, max_lines=16, anchor_y="top", font_name=FONT_BODY,
        )
        self.leads_right_body = CrispText(
            "", 648, screen_h - 174, PALETTE["ink"], 13, width=565, multiline=True, max_lines=16, anchor_y="top", font_name=FONT_BODY,
        )

        self.header_text = CrispText(
            "ДЕЛО № 14/86 // УГОЛОВНО-РОЗЫСКНОЕ ПРОИЗВОДСТВО «ЗАРЯ-12»",
            66, screen_h - 52, PALETTE["red_dim"], 16, width=screen_w - 390, bold=True, font_name=FONT_HEADER,
        )
        self.seal_lbl = CrispText(
            "РОВД\nЗАРЯ-12", screen_w - 246, screen_h - 52, (*PALETTE["stamp_red"], 195), 12,
            anchor_x="center", anchor_y="center", bold=True, font_name=FONT_MONO, multiline=True, width=76,
        )
        self.page_info_text = CrispText("", 984, screen_h - 144, PALETTE["ink"], 13, width=240, bold=True, font_name=FONT_MONO)
        self.verdict_text = CrispText(
            "", 898, 66, PALETTE["red_dim"], 12,
            width=318, multiline=True, max_lines=2, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )

        self.hovered_fact_summary: str | None = None
        self.tooltip_bg = (492, 98, 728, 102)
        self.tooltip_title = CrispText("ПОЛНЫЙ ТЕКСТ ЗАПИСИ:", 510, 184, PALETTE["red_dim"], 12, width=690, bold=True, font_name=FONT_HEADER)
        self.tooltip_text = CrispText("", 510, 164, PALETTE["ink"], 13, width=690, multiline=True, max_lines=3, anchor_y="top", font_name=FONT_BODY)

        self.dossier_title = CrispText("", 474, screen_h - 144, PALETTE["red_dim"], 15, width=740, bold=True, font_name=FONT_HEADER)
        self.dossier_bars_lbl = CrispText("", 474, screen_h - 172, PALETTE["ink_soft"], 12, width=462, bold=True, font_name=FONT_MONO)
        self.dossier_meta = CrispText("", 474, screen_h - 196, PALETTE["ink_soft"], 12, width=738, multiline=True, max_lines=2, anchor_y="top", font_name=FONT_BOOK)
        self.dossier_body = CrispText("", 474, screen_h - 322, PALETTE["ink"], 13, width=738, multiline=True, max_lines=9, anchor_y="top", font_name=FONT_BODY)
        self.dossier_facts_header = CrispText("", 474, screen_h - 322, PALETTE["red_dim"], 13, width=738, bold=True, font_name=FONT_HEADER)
        self.dossier_facts_body = CrispText("", 474, screen_h - 348, PALETTE["ink"], 13, width=738, multiline=True, max_lines=8, anchor_y="top", font_name=FONT_BODY)

        self.council_title = CrispText("БАЛАНС СИЛ В СОВЕТЕ ПОСЁЛКА", 62, screen_h - 142, PALETTE["red_dim"], 14, width=548, bold=True, font_name=FONT_HEADER)
        self.council_m_lbl = CrispText("", 62, screen_h - 174, PALETTE["ink"], 12, width=548, bold=True, font_name=FONT_BOOK)
        self.council_i_lbl = CrispText("", 62, screen_h - 214, PALETTE["ink"], 12, width=548, bold=True, font_name=FONT_BOOK)
        self.council_status_lbl = CrispText("", 62, screen_h - 252, PALETTE["red_dim"], 12, width=548, multiline=True, max_lines=2, anchor_y="top", bold=True, font_name=FONT_HEADER)
        self.board_left = CrispText("", 62, screen_h - 294, PALETTE["ink"], 12, width=548, multiline=True, max_lines=10, anchor_y="top", font_name=FONT_BODY)
        self.board_right = CrispText("", 646, screen_h - 142, PALETTE["ink"], 12, width=566, multiline=True, max_lines=17, anchor_y="top", font_name=FONT_BODY)

        # Вкладка 4: Архив записок лейтенанта Громова (все 8 глав)
        self.gromov_list_hdr = CrispText(
            "АРХИВ ЛЕЙТЕНАНТА ГРОМОВА (8 ГЛАВ)",
            58, screen_h - 142, PALETTE["red_dim"], 13, width=386, bold=True, font_name=FONT_HEADER,
        )
        self.gromov_ch_btns: list[TypewriterActionItem] = []
        self.gromov_ch_title = CrispText(
            "", 468, screen_h - 144, PALETTE["red_dim"], 15, width=746, bold=True, font_name=FONT_HEADER,
        )
        self.gromov_ch_meta = CrispText(
            "", 468, screen_h - 170, PALETTE["ink_soft"], 12, width=746, bold=True, font_name=FONT_MONO,
        )
        self.gromov_ch_body = CrispText(
            "", 468, screen_h - 204, PALETTE["ink"], 13, width=746, multiline=True, max_lines=10, anchor_y="top", font_name=FONT_BODY,
        )
        self.gromov_obs_hdr = CrispText(
            "СПЕЦИАЛЬНЫЕ НАБЛЮДЕНИЯ И РАЗБОР ЗАЦЕПОК:",
            468, 224, PALETTE["red_dim"], 12, width=746, bold=True, font_name=FONT_HEADER,
        )
        self.gromov_obs_body = CrispText(
            "", 468, 198, PALETTE["ink_soft"], 12, width=746, multiline=True, max_lines=5, anchor_y="top", font_name=FONT_BODY,
        )

        self.char_texts: list[CrispText] = []
        self.dossier_char_btns: list[TypewriterActionItem] = []
        self.fact_buttons: list[TypewriterActionItem] = []
        self._fact_summary_cache: dict[str, str] = {}
        self.rebuild_items()

    def rebuild_items(self) -> None:
        self._fact_summary_cache = {f.fact_id: f.summary for f in self.state.facts}
        self.char_texts.clear()
        self.dossier_char_btns.clear()
        self.fact_buttons.clear()
        self.gromov_ch_btns.clear()

        for idx, c in enumerate(self.state.characters.values()):
            y = self.screen_h - 166 - idx * 42
            status = "выбыл" if (not c.alive or c.exiled) else ("в КПЗ" if c.in_kpz else c.profession)
            key_mark = " [КЛЮЧ]" if c.has_key else ""
            full_side = f"• {c.name} ({status}){key_mark}"
            self.char_texts.append(
                CrispText(full_side, 58, y, PALETTE["ink"], 12, width=398, bold=True, font_name=FONT_BODY)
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
            mismatch_mark = " [!]" if (pairs and c.char_id not in self.state.contradiction_targets) else ""
            is_sel = (c.char_id == self.selected_dossier_cid)
            full_btn = f"{idx + 1:02d}. {c.name}{mismatch_mark}"
            self.dossier_char_btns.append(
                TypewriterActionItem(
                    56, y - 8, 392, 32,
                    full_btn, f"dos:{c.char_id}",
                    font_size=12, font_name=FONT_BOOK, bold=is_sel, badge=tag_badge, selected=is_sel,
                    tooltip_text=f"{c.name} ({status}){key_mark} {tag_badge}".strip(),
                )
            )

        if self.facts_filter_cid and self.facts_filter_cid in self.state.characters:
            fname = self.state.characters[self.facts_filter_cid].name.split()[-1]
            self.facts_filter_btn.set_label(f"Фильтр: {fname} (сброс)")
            all_facts = [f for f in reversed(self.state.facts) if f.subject_id == self.facts_filter_cid]
        else:
            self.facts_filter_cid = None
            self.facts_filter_btn.set_label("Фильтр: ВСЕ (выберите слева)")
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
            y = self.screen_h - 204 - idx * 46
            is_sel = fct.fact_id in self.selected_fact_ids
            prefix = "[×] " if is_sel else "[ ] "
            done_badge = "СВЕРЕНО" if fct.subject_id in self.state.contradiction_targets else ""
            self.fact_buttons.append(
                TypewriterActionItem(
                    492, y, 728, 38, prefix + fct.summary, f"fact:{fct.fact_id}",
                    font_size=12, font_name=FONT_MONO, badge=done_badge, selected=is_sel, tooltip_text=fct.summary,
                )
            )

        for b in self.dos_sub_btns:
            b.selected = (b.action_id == f"dos_sub:{self.dos_sub_mode}")

        # Личное дело выбранного жителя
        d_ch = self.state.characters.get(self.selected_dossier_cid)
        self._current_auto_pair = None
        if d_ch:
            update_nerve_state(d_ch)
            rel_txt = get_trust_tier_label(d_ch.player_relation)
            nerve_txt = get_nerve_tier_label(d_ch.nerve_state)
            ray_names = {1: "Запад", 2: "Север", 3: "Восток"}
            ray_str = ray_names.get(d_ch.house_ray, "Центр")
            key_s = "Ключ" if d_ch.has_key else "Без ключа"
            alibi_s = " · АЛИБИ" if d_ch.cleared_by_alibi else ""
            coerced_s = " · ПРИЖАТ" if d_ch.char_id in getattr(self.state, "coerced_ids", set()) else ""
            arc_info = PERSONAL_ARCS.get(d_ch.char_id, {})
            arc_outcome = getattr(d_ch, "arc_outcome", "")
            arc_tag = "помощь" if arc_outcome == "helped" else ("протокол" if arc_outcome == "exposed" else f"{int(getattr(d_ch, 'arc_stage', 0))}/3")

            self.dossier_title.text = f"ДЕЛО: {d_ch.name.upper()} — {d_ch.profession}"
            self.dossier_bars_lbl.text = f"Доверие: {rel_txt} ({d_ch.player_relation:+d})  |  Нервы: {nerve_txt}"
            self.dossier_meta.text = (
                f"{d_ch.house_label} ({ray_str}) · {d_ch.layer1_role} · "
                f"Арка «{arc_info.get('title', '—')}»: {arc_tag} · {key_s}{alibi_s}{coerced_s}"
            )

            meta_h = self.dossier_meta.measure_rendered_height()
            div_y = self.screen_h - 196 - max(22, meta_h) - 8
            self._dos_divider_y = div_y
            tag_y = div_y - 32
            sub_y = tag_y - 36
            body_top = sub_y - 12
            for tb in self.tag_btns:
                tb.set_position(tb.x, tag_y)
            for sb in self.dos_sub_btns:
                sb.set_position(sb.x, sub_y)
            self.dos_prev_btn.set_position(self.dos_prev_btn.x, sub_y)
            self.dos_next_btn.set_position(self.dos_next_btn.x, sub_y)
            self.dossier_body.y = body_top
            self.dossier_facts_header.y = body_top
            self.dossier_facts_body.y = body_top - 26

            notes = d_ch.background_notes if d_ch.background_notes else [
                "Вы ещё не беседовали с этим жителем по душам. Выберите контекстные вопросы у окошка."
            ]
            subj_facts = [f for f in reversed(self.state.facts) if f.subject_id == d_ch.char_id]

            if self.dos_sub_mode == "bio":
                per_page = 2
                self.dos_total_pages = max(1, (len(notes) + per_page - 1) // per_page)
                self.dos_page = max(0, min(self.dos_page, self.dos_total_pages - 1))
                chunk = notes[self.dos_page * per_page : (self.dos_page + 1) * per_page]
                self.dossier_body.text = (
                    f"[Лист {self.dos_page + 1}/{self.dos_total_pages}]\n\n"
                    + "\n\n".join(f"— {n}" for n in chunk)
                )
            else:
                per_page = 3
                self.dos_total_pages = max(1, (len(subj_facts) + per_page - 1) // per_page)
                self.dos_page = max(0, min(self.dos_page, self.dos_total_pages - 1))
                chunk = subj_facts[self.dos_page * per_page : (self.dos_page + 1) * per_page]
                self.dossier_facts_header.text = (
                    f"ПОКАЗАНИЯ ПО ЖИТЕЛЮ ({len(subj_facts)}) — СТР. {self.dos_page + 1}/{self.dos_total_pages}:"
                )
                if chunk:
                    self.dossier_facts_body.text = "\n\n".join(f"• {f.summary}" for f in chunk)
                else:
                    self.dossier_facts_body.text = "Записей ночных наблюдений и показаний по этому жителю пока нет."

            self.dos_prev_btn.set_enabled(self.dos_page > 0)
            self.dos_next_btn.set_enabled(self.dos_page + 1 < self.dos_total_pages)

            pairs = find_contradiction_pairs_for_char(self.state.facts, d_ch.char_id)
            if pairs:
                f1, f2 = pairs[0]
                self._current_auto_pair = (f1.fact_id, f2.fact_id)
                self.auto_contradict_btn.visible = True
            else:
                self.auto_contradict_btn.visible = False

        # Вкладка 2: Единый реестр зацепок и вещественных улик
        all_leads = sorted(self.state.leads.values(), key=lambda l: (0 if l.discovered else 1, l.lead_id))
        disc_leads = [ld for ld in all_leads if ld.discovered]
        found_clues = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        total_lp = max(1, max((len(disc_leads) + 2) // 3, (len(found_clues) + 2) // 3))
        self.leads_page = max(0, min(self.leads_page, total_lp - 1))
        self.leads_prev_btn.set_enabled(self.leads_page > 0)
        self.leads_next_btn.set_enabled(self.leads_page + 1 < total_lp)
        self.leads_page_lbl.text = f"Лист {self.leads_page + 1} / {total_lp}"

        l_chunk = disc_leads[self.leads_page * 3 : (self.leads_page + 1) * 3]
        if l_chunk:
            lead_lines = []
            for ld in l_chunk:
                st = "[РАЗОБРАНА]" if ld.verified else "[РАЗБОР У ОКОШКА]"
                lead_lines.append(f"• {ld.title} {st}\n  {ld.description}")
            self.leads_left_body.text = "\n\n".join(lead_lines)
        else:
            self.leads_left_body.text = "Зацепки открываются в личных разговорах с жителями, после обысков и кризисных событий."

        c_chunk = found_clues[self.leads_page * 3 : (self.leads_page + 1) * 3]
        if c_chunk:
            clue_lines = []
            for cl in c_chunk:
                t_ch = self.state.characters.get(cl.target_id)
                t_name = t_ch.name if t_ch else cl.target_id
                ver = "ПОДЛИННИК" if cl.verified_by_archivist is True else ("ФАЛЬШИВКА" if cl.verified_by_archivist is False else "не проверена")
                clue_lines.append(f"• {cl.title} ({t_name} · {ver})\n  {cl.description}")
            self.leads_right_body.text = "\n\n".join(clue_lines)
        else:
            self.leads_right_body.text = "Вещдоков в ящике пока нет. Назначайте ночные обыски по рации и сверяйте нестыковки."

        # Вкладка 3: Совет и мотивы фракций
        bal = get_council_balance(self.state)
        self._council_bal = bal
        self.council_m_lbl.text = f"Самогонщики: {bal['moonshiners_inf']}% влияния  (голосов: {bal['moonshiners_power']})"
        self.council_i_lbl.text = f"Интеллигенция: {bal['intelligentsia_inf']}% влияния  (голосов: {bal['intelligentsia_power']})"
        dom = bal["dominant"]
        if dom:
            dom_name = "Артель самогонщиков" if dom == "moonshiners" else "Кружок интеллигенции"
            if bal["dominant_hostile"]:
                self.council_status_lbl.text = f"ТРЕВОГА: {dom_name.upper()} ОЗЛОБЛЕНЫ — ГРОЗИТ СМЕЩЕНИЕ 2/3!"
                self.council_status_lbl.color = PALETTE["stamp_red"]
            else:
                self.council_status_lbl.text = f"ДОМИНИРУЕТ В СОВЕТЕ: {dom_name} (прижатых: {bal['coerced_count']})"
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
            left_parts.extend(f"• {ln}" for ln in lev_notes[-2:])
        else:
            left_parts.append("   Пока ни одна улика не передана кланам. Отданная на чужака бумага укрепляет их блок.")
        self.board_left.text = "\n".join(left_parts)

        tagged_suspects = [c.name for c in self.state.characters.values() if c.player_tag in ("suspect", "cult")]
        proven_names = [self.state.characters[cid].name for cid in self.state.proven_cult_ids if cid in self.state.characters]
        cleared_names = [c.name for c in self.state.characters.values() if c.player_tag == "cleared" or c.cleared_by_alibi]
        ray_names_full = {1: "Западная чаща", 2: "Северная просека", 3: "Восточная старая мельница"}
        sector_txt = ray_names_full.get(self.state.known_cult_site_ray, "Не подтверждён (нужны 2 наводки / разбор)")
        raid_ok, raid_msg = is_raid_ready(self.state)
        act_num = int(getattr(self.state, "act", 1))
        right_parts = [
            f"АКТ {act_num}/3 · ПОДОЗРЕВАЕМЫЕ В КУЛЬТЕ КОЛОБКА (цель — 3 чел.):",
            f"   Уличены: {', '.join(proven_names) if proven_names else 'пока никого'}",
            f"   Пометки: {', '.join(tagged_suspects) if tagged_suspects else '—'}",
            f"   Алиби: {', '.join(cleared_names) if cleared_names else '—'}",
            "",
            "ОПЕРАТИВНАЯ ОБСТАНОВКА И РЕЙД:",
            f"   Сектор капища: {sector_txt}",
            f"   Дело Громова: открыто {self.state.gromov_chapter}/8 глав (см. вкладку 4)",
            f"   Готовность рейда: {'ГОТОВ К ВЫЕЗДУ' if raid_ok else raid_msg}",
        ]
        self.board_right.text = "\n".join(right_parts)

        # Вкладка 4: Записки Громова (все 8 глав)
        unlocked = max(0, min(8, int(getattr(self.state, "gromov_chapter", 0))))
        if unlocked > 0 and self.selected_gromov_chapter > unlocked:
            self.selected_gromov_chapter = unlocked
        self.selected_gromov_chapter = max(1, min(8, self.selected_gromov_chapter))

        for ch_num in range(1, 9):
            ch_data = GROMOV_CHAPTERS.get(ch_num, {"title": f"Глава {ch_num}", "note": ""})
            is_open = (ch_num <= unlocked)
            is_sel = (ch_num == self.selected_gromov_chapter)
            btn_y = self.screen_h - 204 - (ch_num - 1) * 48
            lbl = f"{ch_num:02d}. {ch_data['title']}" if is_open else f"{ch_num:02d}. [ЗАСЕКРЕЧЕНО]"
            badge = "ОТКР." if is_open else "ЗАКР."
            tip = ch_data["title"] if is_open else "Откроется по мере расследования и ночных смен"
            self.gromov_ch_btns.append(
                TypewriterActionItem(
                    56, btn_y, 384, 38, lbl, f"gromov_ch:{ch_num}",
                    font_size=12, font_name=FONT_BOOK, bold=is_sel, badge=badge, selected=is_sel,
                    tooltip_text=tip,
                )
            )

        sel_ch = self.selected_gromov_chapter
        sel_data = GROMOV_CHAPTERS.get(sel_ch, {"title": "", "note": ""})
        if sel_ch <= unlocked:
            self.gromov_ch_title.text = f"ЗАПИСЬ № {sel_ch}/8 — {sel_data['title'].upper()}"
            self.gromov_ch_meta.text = f"СТАТУС: ПОДШИТА В ДЕЛО  |  ОТКРЫТО ГЛАВ: {unlocked}/8"
            self.gromov_ch_body.text = sel_data["note"]
        else:
            self.gromov_ch_title.text = f"ЗАПИСЬ № {sel_ch}/8 — МАТЕРИАЛ НЕ НАЙДЕН"
            self.gromov_ch_meta.text = f"СТАТУС: ОЖИДАЕТ ПОИСКА  |  ОТКРЫТО ГЛАВ: {unlocked}/8"
            self.gromov_ch_body.text = (
                "Эти листы полевого журнала лейтенанта П. Громова ещё не попали в дело. "
                "Проводите ночные обыски, сопоставляйте показания и допрашивайте свидетелей."
            )

        extra_obs = [
            f"• {n}" for n in self.state.gromov_notes
            if n.startswith(("[Наблюдение", "[Показания", "[Разбор", "[Экспертиза", "[Тайная", "[Свидетельство", "[Наводка"))
        ]
        if extra_obs:
            self.gromov_obs_body.text = "\n".join(extra_obs[-4:])
        else:
            self.gromov_obs_body.text = "Дополнительные заключения специалистов (врач, охотник, библиотекарь) появятся здесь после разбора улик и зацепок."

    def on_mouse_motion(self, x: float, y: float) -> None:
        self.close_btn.on_mouse_motion(x, y)
        self.hovered_fact_summary = None
        hover_items: list = [self.close_btn]
        extras: list[tuple[CrispText, tuple[float, float, float, float]]] = [
            (self.header_text, (56, self.screen_h - 68, self.screen_w - 290, self.screen_h - 36)),
        ]
        if self.active_tab == "facts":
            self.scroll_up_btn.on_mouse_motion(x, y)
            self.scroll_down_btn.on_mouse_motion(x, y)
            self.facts_filter_btn.on_mouse_motion(x, y)
            self.compare_btn.on_mouse_motion(x, y)
            hover_items.extend([self.scroll_up_btn, self.scroll_down_btn, self.facts_filter_btn, self.compare_btn])
            for b in self.dossier_char_btns:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            for b in self.fact_buttons:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
                if b.hovered:
                    _, fid = b.action_id.split(":", 1)
                    self.hovered_fact_summary = self._fact_summary_cache.get(fid)
        elif self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            for b in self.tag_btns:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            for b in self.dos_sub_btns:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            self.dos_prev_btn.on_mouse_motion(x, y)
            self.dos_next_btn.on_mouse_motion(x, y)
            hover_items.extend([self.dos_prev_btn, self.dos_next_btn])
            if self.auto_contradict_btn.visible:
                self.auto_contradict_btn.on_mouse_motion(x, y)
                hover_items.append(self.auto_contradict_btn)
            extras.extend([
                (self.dossier_title, (470, self.screen_h - 160, 1220, self.screen_h - 126)),
                (self.dossier_meta, (470, self._dos_divider_y, 1220, self.screen_h - 182)),
                (self.dossier_body, (470, 92, 1220, self.dossier_body.y)),
                (self.dossier_facts_body, (470, 92, 1220, self.dossier_facts_body.y)),
            ])
        elif self.active_tab == "leads":
            self.leads_prev_btn.on_mouse_motion(x, y)
            self.leads_next_btn.on_mouse_motion(x, y)
            hover_items.extend([self.leads_prev_btn, self.leads_next_btn])
            extras.extend([
                (self.leads_left_body, (54, 92, 610, self.screen_h - 170)),
                (self.leads_right_body, (644, 92, 1220, self.screen_h - 170)),
            ])
        elif self.active_tab == "board":
            extras.extend([
                (self.council_status_lbl, (58, self.screen_h - 292, 612, self.screen_h - 246)),
                (self.board_left, (58, 56, 612, self.screen_h - 294)),
                (self.board_right, (642, 56, 1220, self.screen_h - 138)),
            ])
        elif self.active_tab == "gromov":
            for b in self.gromov_ch_btns:
                b.on_mouse_motion(x, y)
                hover_items.append(b)
            extras.extend([
                (self.gromov_ch_title, (464, self.screen_h - 162, 1220, self.screen_h - 126)),
                (self.gromov_ch_body, (464, 240, 1220, self.screen_h - 200)),
                (self.gromov_obs_body, (464, 52, 1220, 202)),
            ])

        self.tooltip.update_from_items(hover_items, x, y, extra_texts=extras)

    def on_mouse_press(self, x: float, y: float) -> bool:
        if self.close_btn.contains(x, y):
            return True
        tab_y0, tab_y1 = self.screen_h - 112, self.screen_h - 80
        if tab_y0 <= y <= tab_y1:
            for aid, tx, tw, _lbl in self._tab_specs:
                if tx <= x <= tx + tw:
                    self.active_tab = aid.split(":", 1)[1]
                    if self.active_tab == "gromov":
                        self.state.unseen_gromov = False
                    self.tooltip.clear()
                    self.rebuild_items()
                    return False

        if self.active_tab == "gromov":
            for b in self.gromov_ch_btns:
                if b.contains(x, y):
                    self.selected_gromov_chapter = int(b.action_id.split(":", 1)[1])
                    self.rebuild_items()
                    return False
            return False

        if self.active_tab == "leads":
            if self.leads_prev_btn.contains(x, y):
                self.leads_page = max(0, self.leads_page - 1)
                self.rebuild_items()
            elif self.leads_next_btn.contains(x, y):
                self.leads_page += 1
                self.rebuild_items()
            return False

        if self.active_tab == "dossier":
            for b in self.dossier_char_btns:
                if b.contains(x, y):
                    self.selected_dossier_cid = b.action_id.split(":", 1)[1]
                    self.dos_page = 0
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
                    self.dos_page = 0
                    self.rebuild_items()
                    return False
            if self.dos_prev_btn.contains(x, y):
                self.dos_page = max(0, self.dos_page - 1)
                self.rebuild_items()
                return False
            if self.dos_next_btn.contains(x, y):
                self.dos_page += 1
                self.rebuild_items()
                return False
            if self.auto_contradict_btn.visible and self.auto_contradict_btn.contains(x, y) and self._current_auto_pair:
                ok = self.desk_ctrl.compare_notebook_facts(*self._current_auto_pair)
                self.verdict_text.text = "ПРОТИВОРЕЧИЕ ЗАФИКСИРОВАНО!" if ok else "Не найдено"
                self.rebuild_items()
                return False
            return False

        if self.active_tab == "board":
            return False

        if self.facts_filter_btn.contains(x, y):
            self.facts_filter_cid = None
            self.scroll_offset = 0
            self.rebuild_items()
            return False
        for b in self.dossier_char_btns:
            if b.contains(x, y):
                cid = b.action_id.split(":", 1)[1]
                self.facts_filter_cid = None if self.facts_filter_cid == cid else cid
                self.scroll_offset = 0
                self.rebuild_items()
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
        ix, iy, iw, ih = round(x), round(y), round(w), round(h)
        arcade.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (36, 30, 24))
        arcade.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
        frac = max(0.0, min(1.0, val / 100.0))
        if frac > 0:
            arcade.draw_lrbt_rectangle_filled(ix + 2, ix + 2 + round((iw - 4) * frac), iy + 2, iy + ih - 2, fill_col)
        mx = ix + round(iw * 0.30)
        arcade.draw_line(mx, iy, mx, iy + ih, PALETTE["gold"], 2)

    def _draw_folder_tabs(self) -> None:
        base_y = self.screen_h - 112
        tab_h = 28
        brd = PALETTE["folder_dark"]
        arcade.draw_line(46, base_y, self.screen_w - 46, base_y, brd, 2)
        for aid, tx, tw, _lbl in self._tab_specs:
            is_act = (aid.split(":", 1)[1] == self.active_tab)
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
            is_act = (tab_key == self.active_tab)
            txt_obj.color = PALETTE["red_dim"] if is_act else PALETTE["ink_soft"]
            txt_obj.draw()
            if tab_key == "gromov" and getattr(self.state, "unseen_gromov", False):
                tx_spec = next(tx for a, tx, _tw, _l in self._tab_specs if a == aid)
                arcade.draw_circle_filled(tx_spec + 18, self.screen_h - 97, 4, PALETTE["stamp_red"])

    def draw(self) -> None:
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (12, 10, 8, 200))
        arcade.draw_lrbt_rectangle_filled(18, self.screen_w - 18, 18, self.screen_h - 18, PALETTE["folder"])
        arcade.draw_lrbt_rectangle_outline(18, self.screen_w - 18, 18, self.screen_h - 18, PALETTE["folder_dark"], 2)
        arcade.draw_lrbt_rectangle_filled(18, 42, 18, self.screen_h - 18, (148, 126, 88))
        arcade.draw_line(42, 18, 42, self.screen_h - 18, PALETTE["folder_dark"], 1)

        draw_dossier_panel(34, 30, self.screen_w - 64, self.screen_h - 60, title_bar=True, ruled=True, margin_line=True)
        for ry in (140, 290, 440, 590):
            arcade.draw_circle_filled(40, ry, 7, PALETTE["ink_soft"])
            arcade.draw_circle_filled(40, ry, 3, PALETTE["shadow"])
            arcade.draw_line(30, ry, 46, ry, PALETTE["paper_dark"], 2)

        draw_stamp_oval(self.screen_w - 246, self.screen_h - 52, 32, 17, (*PALETTE["stamp_red"], 175))
        self.seal_lbl.draw()

        self.header_text.draw()
        self.close_btn.draw()
        self._draw_folder_tabs()

        if self.active_tab == "facts":
            arcade.draw_line(470, 44, 470, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
            self.page_info_text.draw()
            self.scroll_up_btn.draw()
            self.scroll_down_btn.draw()
            self.facts_filter_btn.draw()
            self.compare_btn.draw()
            self.verdict_text.x, self.verdict_text.y = 852, 66
            self.verdict_text.draw()
            for b in self.dossier_char_btns:
                b.draw()
            for b in self.fact_buttons:
                b.draw()
            if self.hovered_fact_summary:
                bx, by, bw, bh = self.tooltip_bg
                draw_dossier_panel(bx, by, bw, bh, title_bar=False)
                self.tooltip_title.draw()
                self.tooltip_text.text = self.hovered_fact_summary
                self.tooltip_text.draw()
        elif self.active_tab == "leads":
            arcade.draw_line(628, 46, 628, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
            self.leads_left_hdr.draw()
            self.leads_right_hdr.draw()
            self.leads_left_body.draw()
            self.leads_right_body.draw()
            self.leads_prev_btn.draw()
            self.leads_next_btn.draw()
            self.leads_page_lbl.draw()
        elif self.active_tab == "dossier":
            arcade.draw_line(458, 44, 458, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
            for b in self.dossier_char_btns:
                b.draw()
            self.dossier_title.draw()
            self.dossier_bars_lbl.draw()
            self.dossier_meta.draw()
            arcade.draw_line(474, self._dos_divider_y, 1214, self._dos_divider_y, (*PALETTE["paper_rule"], 170), 1)
            for b in self.tag_btns:
                b.draw()
            for b in self.dos_sub_btns:
                b.draw()
            self.dos_prev_btn.draw()
            self.dos_next_btn.draw()
            d_ch = self.state.characters.get(self.selected_dossier_cid)
            if d_ch:
                draw_trust_bar(950, self.screen_h - 178, 128, 14, d_ch.player_relation)
                draw_composure_bar(
                    1092, self.screen_h - 178, 128, 14,
                    getattr(d_ch, "composure", 100),
                    getattr(d_ch, "nerve_state", "calm"),
                )
            if self.dos_sub_mode == "bio":
                self.dossier_body.draw()
            else:
                self.dossier_facts_header.draw()
                self.dossier_facts_body.draw()
            if self.auto_contradict_btn.visible:
                self.auto_contradict_btn.draw()
                if self.verdict_text.text:
                    self.verdict_text.x = 898
                    self.verdict_text.y = 66
                    self.verdict_text.draw()
        elif self.active_tab == "board":
            arcade.draw_line(628, 46, 628, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
            self.council_title.draw()
            self.council_m_lbl.draw()
            bal = getattr(self, "_council_bal", {"moonshiners_inf": 0, "intelligentsia_inf": 0})
            self._draw_influence_bar(62, self.screen_h - 196, 535, 12, int(bal["moonshiners_inf"]), PALETTE["amber_dial"])
            self.council_i_lbl.draw()
            self._draw_influence_bar(62, self.screen_h - 236, 535, 12, int(bal["intelligentsia_inf"]), PALETTE["baize_hover"])
            self.council_status_lbl.draw()
            self.board_left.draw()
            self.board_right.draw()
        elif self.active_tab == "gromov":
            arcade.draw_line(452, 44, 452, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
            self.gromov_list_hdr.draw()
            for b in self.gromov_ch_btns:
                b.draw()
            self.gromov_ch_title.draw()
            self.gromov_ch_meta.draw()
            arcade.draw_line(468, self.screen_h - 190, 1214, self.screen_h - 190, (*PALETTE["paper_rule"], 170), 1)
            self.gromov_ch_body.draw()
            arcade.draw_line(468, 240, 1214, 240, (*PALETTE["folder_dark"], 120), 1)
            self.gromov_obs_hdr.draw()
            self.gromov_obs_body.draw()

        self.tooltip.draw()
