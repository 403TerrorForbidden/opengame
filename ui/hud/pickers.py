"""Модальные списки выбора вещдоков, зацепок и показаний для очной ставки у окошка."""

from core.entities import Character, GameState
from core.rules import find_contradiction_pairs_for_char
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_dossier_panel,
)


class DutyPickerModal:
    """Модальное окно выбора улики, зацепки или записи протокола на допросе."""

    def __init__(self, state: GameState, screen_w: int = 1280, screen_h: int = 720):
        self.state = state
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.open = False
        self.mode = "inspect"
        self.page = 0
        self.btns: list[TypewriterActionItem | UIButton] = []
        self.title_txt = CrispText(
            "",
            204,
            602,
            PALETTE["red_dim"],
            14,
            width=870,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.preview_txt = CrispText(
            "",
            220,
            248,
            PALETTE["ink"],
            13,
            width=832,
            multiline=True,
            max_lines=5,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.previews: dict[str, str] = {}
        self.hovered_preview: str = ""

    def open_clue_picker(self, mode: str, page: int, show_toast_fn) -> bool:
        self.btns.clear()
        self.previews.clear()
        self.hovered_preview = ""
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        if not found:
            show_toast_fn("В ящике пока нет найденных улик.")
            return False

        self.open = True
        self.mode = mode
        self.title_txt.text = (
            "ПРИЖАТЬ ПОСЕТИТЕЛЯ УЛИКОЙ (ШАНТАЖ / НАЖИМ)"
            if mode == "blackmail"
            else "ВЕЩДОКИ — ПОКАЗАТЬ НА ЭКСПЕРТИЗУ ИЛИ ОТДАТЬ"
        )
        total_pages = max(1, (len(found) + 4) // 5)
        self.page = max(0, min(page, total_pages - 1))
        chunk = found[self.page * 5 : self.page * 5 + 5]

        for i, cl in enumerate(chunk):
            y = 532 - i * 46
            t_char = self.state.characters.get(cl.target_id)
            t_name = t_char.name.split()[0] if t_char else cl.target_id
            ver = (
                " [ПОДЛИННИК]"
                if cl.verified_by_archivist is True
                else (" [ФАЛЬШИВКА]" if cl.verified_by_archivist is False else "")
            )
            preview = f"{cl.title}{ver} — {cl.description}"
            if mode == "blackmail":
                aid = f"blackmail:{cl.clue_id}"
                self.previews[aid] = preview
                self.btns.append(
                    TypewriterActionItem(
                        208,
                        y,
                        864,
                        38,
                        f"Прижать ({t_name}): {cl.title}{ver}",
                        aid,
                        danger=True,
                        font_size=13,
                        font_name=FONT_MONO,
                        tooltip_text=preview,
                    )
                )
            else:
                aid_s = f"show:{cl.clue_id}"
                aid_g = f"give:{cl.clue_id}"
                self.previews[aid_s] = preview
                self.previews[aid_g] = f"ОТДАТЬ БЕЗВОЗВРАТНО: {preview}"
                self.btns.append(
                    TypewriterActionItem(
                        208,
                        y,
                        424,
                        38,
                        f"Показать ({t_name}): {cl.title}",
                        aid_s,
                        font_size=12,
                        font_name=FONT_BOOK,
                        tooltip_text=preview,
                    )
                )
                self.btns.append(
                    TypewriterActionItem(
                        648,
                        y,
                        424,
                        38,
                        f"Отдать ({t_name}): {cl.title}",
                        aid_g,
                        danger=True,
                        font_size=12,
                        font_name=FONT_BOOK,
                        tooltip_text=f"ОТДАТЬ БЕЗВОЗВРАТНО: {preview}",
                    )
                )

        self._append_footer(total_pages)
        return True

    def open_lead_picker(self, visitor: Character | None, page: int, show_toast_fn) -> bool:
        if not visitor:
            show_toast_fn("Сначала вызовите жителя по телефону.")
            return False
        discovered = [ld for ld in self.state.leads.values() if ld.discovered]
        if not discovered:
            show_toast_fn("Зацепок по делу пока нет.")
            return False

        self.btns.clear()
        self.previews.clear()
        self.hovered_preview = ""
        self.open = True
        self.mode = "lead"
        self.title_txt.text = f"ПРЕДЪЯВИТЬ ЗАЦЕПКУ ПО ДЕЛУ ({visitor.name.upper()})"

        total_pages = max(1, (len(discovered) + 4) // 5)
        self.page = max(0, min(page, total_pages - 1))
        chunk = discovered[self.page * 5 : self.page * 5 + 5]
        for i, ld in enumerate(chunk):
            y = 532 - i * 46
            tag = " [разобрано]" if ld.verified else " [НОВОЕ]"
            aid = f"lead:{ld.lead_id}"
            full_desc = f"{ld.title}{tag}: {ld.description}"
            self.previews[aid] = full_desc
            self.btns.append(
                TypewriterActionItem(
                    208,
                    y,
                    864,
                    38,
                    f"• {ld.title}{tag}",
                    aid,
                    font_size=13,
                    font_name=FONT_BOOK,
                    selected=not ld.verified,
                    tooltip_text=full_desc,
                )
            )
        self._append_footer(total_pages)
        return True

    def open_confront_picker(self, visitor: Character | None, page: int, show_toast_fn) -> bool:
        if not visitor:
            show_toast_fn("Сначала вызовите жителя по телефону.")
            return False
        if not self.state.facts:
            show_toast_fn("В журнале пока нет записей для очной ставки.")
            return False

        self.btns.clear()
        self.previews.clear()
        self.hovered_preview = ""
        self.open = True
        self.mode = "confront"
        self.title_txt.text = f"ОЧНАЯ СТАВКА ПО ПРОТОКОЛУ ({visitor.name.upper()})"

        pairs = find_contradiction_pairs_for_char(self.state.facts, visitor.char_id)
        contradict_ids = {f.fact_id for p in pairs for f in p}

        ordered = sorted(
            self.state.facts,
            key=lambda f: (
                0 if f.fact_id in contradict_ids else (1 if f.subject_id == visitor.char_id else 2),
                -f.day,
            ),
        )
        total_pages = max(1, (len(ordered) + 4) // 5)
        self.page = max(0, min(page, total_pages - 1))
        chunk = ordered[self.page * 5 : self.page * 5 + 5]

        for i, f in enumerate(chunk):
            y = 532 - i * 46
            is_c = f.fact_id in contradict_ids
            prefix = "[НЕСТЫКОВКА!] " if is_c else "• "
            aid = f"confront:{f.fact_id}"
            self.previews[aid] = f.summary
            self.btns.append(
                TypewriterActionItem(
                    208,
                    y,
                    864,
                    38,
                    f"{prefix}{f.summary}",
                    aid,
                    danger=is_c,
                    font_size=12,
                    font_name=FONT_MONO,
                    tooltip_text=f.summary,
                )
            )

        self._append_footer(total_pages)
        return True

    def _append_footer(self, total_pages: int) -> None:
        foot_y = 282
        if total_pages > 1:
            if self.page > 0:
                self.btns.append(
                    UIButton(
                        208,
                        foot_y,
                        150,
                        36,
                        "< Пред.",
                        "page_prev",
                        font_size=12,
                        font_name=FONT_HEADER,
                    )
                )
            if self.page + 1 < total_pages:
                self.btns.append(
                    UIButton(
                        922,
                        foot_y,
                        150,
                        36,
                        "След. >",
                        "page_next",
                        font_size=12,
                        font_name=FONT_HEADER,
                    )
                )

        self.btns.append(
            UIButton(
                self.screen_w // 2 - 95,
                foot_y,
                190,
                36,
                "Закрыть (ESC)",
                "cancel",
                bg_color=PALETTE["red_dim"],
                text_color=PALETTE["paper"],
                font_size=12,
                font_name=FONT_HEADER,
            )
        )

    def on_mouse_motion(self, x: float, y: float) -> list[tuple]:
        self.hovered_preview = ""
        for b in self.btns:
            b.on_mouse_motion(x, y)
            if b.hovered and b.action_id in self.previews:
                self.hovered_preview = self.previews[b.action_id]
        return [
            (self.title_txt, (190, 584, 1080, 618)),
            (self.preview_txt, (204, 126, 1076, 264)),
        ]

    def draw(self, arcade_mod) -> None:
        arcade_mod.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 182))
        draw_dossier_panel(
            180, 110, self.screen_w - 360, 510, title_bar=True, ruled=True, margin_line=True
        )
        self.title_txt.draw()
        for b in self.btns:
            b.draw()
        draw_dossier_panel(204, 126, self.screen_w - 408, 138, title_bar=False, ruled=False)
        if self.hovered_preview:
            self.preview_txt.color = PALETTE["ink"]
            self.preview_txt.text = self.hovered_preview
        else:
            self.preview_txt.color = PALETTE["ink_soft"]
            self.preview_txt.text = (
                "Наведите курсор на строчку выше, чтобы прочитать полное описание."
            )
        self.preview_txt.x = 220
        self.preview_txt.y = 248
        self.preview_txt.draw()
