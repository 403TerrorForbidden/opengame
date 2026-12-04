"""Вкладка 1 Журнала дела: Досье жителей, пометки следователя и автопроверка противоречий."""

from core.entities import GameState
from core.rules import (
    find_contradiction_pairs_for_char,
    get_nerve_tier_label,
    get_trust_tier_label,
    update_nerve_state,
)
from core.content.dialogues import PERSONAL_ARCS
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_composure_bar,
    draw_trust_bar,
)


class DossierTabView:
    """Карточка личного дела жителя с заметками, показаниями и кнопками пометок."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        auto_contradict_rect: tuple[int, int, int, int] = (474, 48, 412, 36),
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self._dos_divider_y = screen_h - 224
        self.current_auto_pair: tuple[str, str] | None = None
        self.dos_total_pages = 1

        self.tag_btns = [
            TypewriterActionItem(
                474,
                screen_h - 254,
                168,
                26,
                "[?] Подозреваю",
                "tag:suspect",
                font_size=12,
                font_name=FONT_MONO,
            ),
            TypewriterActionItem(
                648,
                screen_h - 254,
                168,
                26,
                "[+] Чист / Алиби",
                "tag:cleared",
                font_size=12,
                font_name=FONT_MONO,
            ),
            TypewriterActionItem(
                824,
                screen_h - 254,
                152,
                26,
                "СЕКТАНТ",
                "tag:cult",
                danger=True,
                font_size=12,
                font_name=FONT_MONO,
                align="center",
            ),
            TypewriterActionItem(
                986,
                screen_h - 254,
                146,
                26,
                "Снять метку",
                "tag:",
                font_size=12,
                font_name=FONT_MONO,
            ),
        ]
        self.dos_sub_btns = [
            TypewriterActionItem(
                474,
                screen_h - 290,
                250,
                26,
                "Личные заметки и арка",
                "dos_sub:bio",
                font_size=12,
                font_name=FONT_HEADER,
            ),
            TypewriterActionItem(
                736,
                screen_h - 290,
                244,
                26,
                "Показания по жителю",
                "dos_sub:facts",
                font_size=12,
                font_name=FONT_HEADER,
            ),
        ]
        self.dos_prev_btn = TypewriterActionItem(
            996,
            screen_h - 290,
            98,
            26,
            "< Пред.",
            "dos_prev",
            font_size=12,
            font_name=FONT_MONO,
            align="center",
        )
        self.dos_next_btn = TypewriterActionItem(
            1102,
            screen_h - 290,
            98,
            26,
            "След. >",
            "dos_next",
            font_size=12,
            font_name=FONT_MONO,
            align="center",
        )

        self.auto_contradict_btn = UIButton(
            *auto_contradict_rect,
            "[→] К ручной сверке показаний",
            "auto_contradict",
            bg_color=PALETTE["stamp_red"],
            hover_color=(190, 42, 34),
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )

        self.contradict_howto_text = CrispText(
            "ПОРЯДОК: Протокол ночи → выделить 2 записи об одном жителе → «Сверить» → очная ставка → сомнение → Совет",
            902,
            48 + 18,
            PALETTE["ink"],
            11,
            width=356,
            multiline=True,
            max_lines=2,
            anchor_y="middle",
            font_name=FONT_BODY,
        )

        self.dossier_title = CrispText(
            "",
            474,
            screen_h - 144,
            PALETTE["red_dim"],
            15,
            width=740,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.dossier_bars_lbl = CrispText(
            "",
            474,
            screen_h - 172,
            PALETTE["ink_soft"],
            12,
            width=462,
            bold=True,
            font_name=FONT_MONO,
        )
        self.dossier_meta = CrispText(
            "",
            474,
            screen_h - 196,
            PALETTE["ink_soft"],
            12,
            width=738,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_BOOK,
        )
        self.dossier_body = CrispText(
            "",
            474,
            screen_h - 322,
            PALETTE["ink"],
            13,
            width=738,
            multiline=True,
            max_lines=9,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.dossier_facts_header = CrispText(
            "",
            474,
            screen_h - 322,
            PALETTE["red_dim"],
            13,
            width=738,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.dossier_facts_body = CrispText(
            "",
            474,
            screen_h - 348,
            PALETTE["ink"],
            13,
            width=738,
            multiline=True,
            max_lines=8,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def rebuild(self, state: GameState, selected_cid: str, dos_sub_mode: str, dos_page: int) -> int:
        for b in self.dos_sub_btns:
            b.selected = b.action_id == f"dos_sub:{dos_sub_mode}"

        d_ch = state.characters.get(selected_cid)
        self.current_auto_pair = None
        if not d_ch:
            return 0

        update_nerve_state(d_ch)
        rel_txt = get_trust_tier_label(d_ch.player_relation)
        nerve_txt = get_nerve_tier_label(d_ch.nerve_state)
        ray_names = {1: "Запад", 2: "Север", 3: "Восток"}
        ray_str = ray_names.get(d_ch.house_ray, "Центр")
        key_s = "Ключ" if d_ch.has_key else "Без ключа"
        alibi_s = " · АЛИБИ" if d_ch.cleared_by_alibi else ""
        coerced_s = " · ПРИЖАТ" if d_ch.char_id in getattr(state, "coerced_ids", set()) else ""
        arc_info = PERSONAL_ARCS.get(d_ch.char_id, {})
        arc_outcome = getattr(d_ch, "arc_outcome", "")
        arc_tag = (
            "помощь"
            if arc_outcome == "helped"
            else (
                "протокол"
                if arc_outcome == "exposed"
                else f"{int(getattr(d_ch, 'arc_stage', 0))}/3"
            )
        )

        self.dossier_title.text = f"ДЕЛО: {d_ch.name.upper()} — {d_ch.profession}"
        self.dossier_bars_lbl.text = (
            f"Доверие: {rel_txt} ({d_ch.player_relation:+d})  |  Нервы: {nerve_txt}"
        )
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

        notes = (
            d_ch.background_notes
            if d_ch.background_notes
            else [
                "Вы ещё не беседовали с этим жителем по душам. Выберите контекстные вопросы у окошка."
            ]
        )
        subj_facts = [f for f in reversed(state.facts) if f.subject_id == d_ch.char_id]

        if dos_sub_mode == "bio":
            per_page = 2
            self.dos_total_pages = max(1, (len(notes) + per_page - 1) // per_page)
            clamped_page = max(0, min(dos_page, self.dos_total_pages - 1))
            chunk = notes[clamped_page * per_page : (clamped_page + 1) * per_page]
            self.dossier_body.text = (
                f"[Лист {clamped_page + 1}/{self.dos_total_pages}]\n\n"
                + "\n\n".join(f"— {n}" for n in chunk)
            )
        else:
            per_page = 3
            self.dos_total_pages = max(1, (len(subj_facts) + per_page - 1) // per_page)
            clamped_page = max(0, min(dos_page, self.dos_total_pages - 1))
            chunk = subj_facts[clamped_page * per_page : (clamped_page + 1) * per_page]
            self.dossier_facts_header.text = f"ПОКАЗАНИЯ ПО ЖИТЕЛЮ ({len(subj_facts)}) — СТР. {clamped_page + 1}/{self.dos_total_pages}:"
            if chunk:
                self.dossier_facts_body.text = "\n\n".join(f"• {f.summary}" for f in chunk)
            else:
                self.dossier_facts_body.text = (
                    "Записей ночных наблюдений и показаний по этому жителю пока нет."
                )

        self.dos_prev_btn.set_enabled(clamped_page > 0)
        self.dos_next_btn.set_enabled(clamped_page + 1 < self.dos_total_pages)

        pairs = find_contradiction_pairs_for_char(state.facts, d_ch.char_id)
        if pairs:
            f1, f2 = pairs[0]
            self.current_auto_pair = (f1.fact_id, f2.fact_id)
            self.auto_contradict_btn.visible = True
        else:
            self.auto_contradict_btn.visible = False
        return clamped_page

    def on_mouse_motion(self, x: float, y: float, char_btns: list) -> tuple[list, list]:
        hover_items: list = (
            list(char_btns)
            + list(self.tag_btns)
            + list(self.dos_sub_btns)
            + [self.dos_prev_btn, self.dos_next_btn]
        )
        for b in hover_items:
            b.on_mouse_motion(x, y)
        if self.auto_contradict_btn.visible:
            self.auto_contradict_btn.on_mouse_motion(x, y)
            hover_items.append(self.auto_contradict_btn)
        extras = [
            (self.dossier_title, (470, self.screen_h - 160, 1220, self.screen_h - 126)),
            (self.dossier_meta, (470, self._dos_divider_y, 1220, self.screen_h - 182)),
            (self.dossier_body, (470, 92, 1220, self.dossier_body.y)),
            (self.dossier_facts_body, (470, 92, 1220, self.dossier_facts_body.y)),
        ]
        return hover_items, extras

    def draw(
        self,
        arcade_mod,
        state: GameState,
        selected_cid: str,
        dos_sub_mode: str,
        char_btns: list,
        verdict_text: CrispText,
    ) -> None:
        arcade_mod.draw_line(458, 44, 458, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
        for b in char_btns:
            b.draw()
        self.dossier_title.draw()
        self.dossier_bars_lbl.draw()
        self.dossier_meta.draw()
        arcade_mod.draw_line(
            474, self._dos_divider_y, 1214, self._dos_divider_y, (*PALETTE["paper_rule"], 170), 1
        )
        for b in self.tag_btns:
            b.draw()
        for b in self.dos_sub_btns:
            b.draw()
        self.dos_prev_btn.draw()
        self.dos_next_btn.draw()
        d_ch = state.characters.get(selected_cid)
        if d_ch:
            draw_trust_bar(950, self.screen_h - 178, 128, 14, d_ch.player_relation)
            draw_composure_bar(
                1092,
                self.screen_h - 178,
                128,
                14,
                getattr(d_ch, "composure", 100),
                getattr(d_ch, "nerve_state", "calm"),
            )
        if dos_sub_mode == "bio":
            self.dossier_body.draw()
        else:
            self.dossier_facts_header.draw()
            self.dossier_facts_body.draw()
        if self.auto_contradict_btn.visible:
            self.auto_contradict_btn.draw()
            if not verdict_text.text:
                self.contradict_howto_text.draw()
            if verdict_text.text:
                verdict_text.x = 898
                verdict_text.y = 66
                verdict_text.draw()
