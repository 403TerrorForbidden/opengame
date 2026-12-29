"""Модальные списки выбора вещдоков, зацепок и показаний в духе Papers, Please.

КРИТИЧНО: никаких подсказок нестыковок и никаких сокращений.
"""

from __future__ import annotations

from core.entities import Character, GameState
from core.rules.verification import DOMAIN_LABELS, clue_domain
from ui.kit.scroll_strip import ScrollState
from ui.layout import Rect, centered_rect, inset, split_h, split_v
from ui.presenters.dossier_vm import format_clue_expertise, format_clue_verdict
from ui.presenters.investigation_vm import build_fact_rows_for_confront
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_binder_spread,
    draw_hairline,
)


class DutyPickerModal:
    """Раскрытый двухстраничный лист выбора улики, зацепки или показания."""

    def __init__(self, state: GameState, screen_w: int = 1280, screen_h: int = 720):
        self.state = state
        self.screen_w = int(screen_w)
        self.screen_h = int(screen_h)
        self.open = False
        self.mode = "inspect"
        self.page = 0
        self.page_size = 6
        self.scroll = ScrollState(self.page_size)
        self.btns: list[TypewriterActionItem | UIButton] = []
        self.previews: dict[str, str] = {}
        self.hovered_preview: str = ""
        self._last_visitor: Character | None = None

        self.frame_rect: Rect = centered_rect(self.screen_w, self.screen_h, 960, 520, margin_x=28, margin_y=28)
        inner = inset(self.frame_rect, left=22, right=22, top=12, bottom=16)
        hdr_r, body_r = split_v(inner, [38, -1], gap=10)
        title_r, close_r = split_h(hdr_r, [-1, 120], gap=12)

        self._title_str = ""
        self.title_txt = CrispText(
            "",
            title_r.x + 4,
            title_r.cy,
            PALETTE["red_dim"],
            15,
            width=max(160, int(title_r.w - 8)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self._close_btn_rect = close_r
        left_r, right_r = split_h(body_r, [-58, -42], gap=24)
        self._left_rect = left_r
        self._right_rect = right_r
        self._list_x = int(left_r.x + 8)
        self._list_w = int(left_r.w - 16)
        self._body_y = int(left_r.y + 42)
        self._body_h = int(left_r.h - 48)

        self.detail_hdr = CrispText(
            "Текст целиком",
            right_r.x + 12,
            right_r.top - 16,
            PALETTE["red_dim"],
            12,
            width=int(right_r.w - 24),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.preview_txt = CrispText(
            "",
            right_r.x + 12,
            right_r.top - 42,
            PALETTE["ink"],
            13,
            width=int(right_r.w - 24),
            multiline=True,
            max_lines=14,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def _set_title(self, title: str) -> None:
        self._title_str = title
        self.title_txt.text = title

    def open_clue_picker(self, mode: str, page: int, show_toast_fn) -> bool:
        if mode == "inspect":
            mode = "show"
        if mode not in {"show", "verify", "give", "blackmail"}:
            mode = "show"
        self.btns.clear()
        self.previews.clear()
        self.hovered_preview = ""
        found = [cl for cl in self.state.clues.values() if cl.discovered_by_player]
        if not found:
            show_toast_fn("В ящике пока нет найденных улик.")
            return False

        self.open = True
        self.mode = mode
        titles = {
            "show": "Показать вещдок",
            "verify": "Проверить вещдок экспертом",
            "give": "Отдать вещдок безвозвратно",
            "blackmail": "Прижать посетителя уликой",
        }
        self._set_title(titles[mode])
        self.scroll.set_total(len(found))
        total_pages = max(1, (len(found) + self.page_size - 1) // self.page_size)
        self.page = max(0, min(page, total_pages - 1))
        self.scroll.offset = self.page * self.page_size
        chunk = found[self.scroll.offset : self.scroll.offset + self.page_size]

        row_h = 46
        gap = 6
        start_y = self._body_y + self._body_h - row_h
        for i, cl in enumerate(chunk):
            y = start_y - i * (row_h + gap)
            t_char = self.state.characters.get(cl.target_id)
            t_name = t_char.name if t_char else cl.target_id
            ver = format_clue_verdict(cl, include_expert=False)
            expertise = format_clue_expertise(cl)
            check_text = f"Проверка: {ver}"
            if expertise:
                check_text += f"\n{expertise}"
            if mode == "verify":
                required = DOMAIN_LABELS.get(clue_domain(cl), "специалист")
                preview = (
                    f"{cl.title}\nОтносится к: {t_name}\n"
                    f"Требуется эксперт: {required}\n{check_text}\n\n{cl.description}"
                )
                action, label, danger = "verify", f"Проверить: {cl.title}", False
            elif mode == "give":
                preview = (
                    f"Отдать безвозвратно:\nПолучатель: {t_name}\n"
                    f"{check_text}\n\n{cl.description}"
                )
                action, label, danger = "give", f"Отдать: {cl.title}", True
            elif mode == "blackmail":
                preview = f"{cl.title}\nОтносится к: {t_name}\n{check_text}\n\n{cl.description}"
                action, label, danger = "blackmail", cl.title, True
            else:
                preview = f"{cl.title}\nОтносится к: {t_name}\n{check_text}\n\n{cl.description}"
                action, label, danger = "show", f"Показать: {cl.title}", False
            aid = f"{action}:{cl.clue_id}"
            self.previews[aid] = preview
            self.btns.append(
                TypewriterActionItem(
                    self._list_x,
                    y,
                    self._list_w,
                    row_h,
                    label,
                    aid,
                    danger=danger,
                    badge=ver,
                    font_size=12,
                    font_name=FONT_BOOK,
                    flat_row=True,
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

        self._last_visitor = visitor
        self.btns.clear()
        self.previews.clear()
        self.hovered_preview = ""
        self.open = True
        self.mode = "lead"
        self._set_title(f"Зацепки по делу — {visitor.name}")

        self.scroll.set_total(len(discovered))
        total_pages = max(1, (len(discovered) + self.page_size - 1) // self.page_size)
        self.page = max(0, min(page, total_pages - 1))
        self.scroll.offset = self.page * self.page_size
        chunk = discovered[self.scroll.offset : self.scroll.offset + self.page_size]

        row_h = 46
        gap = 6
        start_y = self._body_y + self._body_h - row_h
        for i, ld in enumerate(chunk):
            y = start_y - i * (row_h + gap)
            badge = "Разобрана" if ld.verified else "Новая"
            aid = f"lead:{ld.lead_id}"
            self.previews[aid] = f"{ld.title}\n\n{ld.description}"
            self.btns.append(
                TypewriterActionItem(
                    self._list_x,
                    y,
                    self._list_w,
                    row_h,
                    ld.title,
                    aid,
                    badge=badge,
                    selected=not ld.verified,
                    font_size=12,
                    font_name=FONT_BOOK,
                    flat_row=True,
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

        self._last_visitor = visitor
        self.btns.clear()
        self.previews.clear()
        self.hovered_preview = ""
        self.open = True
        self.mode = "confront"
        self._set_title(f"Очная ставка — {visitor.name}")

        rows = build_fact_rows_for_confront(self.state, visitor)
        self.scroll.set_total(len(rows))
        total_pages = max(1, (len(rows) + self.page_size - 1) // self.page_size)
        self.page = max(0, min(page, total_pages - 1))
        self.scroll.offset = self.page * self.page_size
        chunk = rows[self.scroll.offset : self.scroll.offset + self.page_size]

        row_h = 46
        gap = 6
        start_y = self._body_y + self._body_h - row_h
        for i, row in enumerate(chunk):
            y = start_y - i * (row_h + gap)
            aid = f"confront:{row['fact_id']}"
            day_tag = f"Ночь {row['day']}" if row["day"] > 0 else ""
            self.previews[aid] = row["summary"]
            self.btns.append(
                TypewriterActionItem(
                    self._list_x,
                    y,
                    self._list_w,
                    row_h,
                    row["summary"],
                    aid,
                    badge=day_tag,
                    font_size=12,
                    font_name=FONT_BOOK,
                    enabled=not row["compromised"],
                    flat_row=True,
                )
            )
        self._append_footer(total_pages)
        return True

    def _append_footer(self, total_pages: int) -> None:
        foot_y = int(self._left_rect.y)
        if total_pages > 1:
            if self.page > 0:
                self.btns.append(
                    UIButton(
                        self._list_x,
                        foot_y,
                        136,
                        32,
                        "Назад",
                        "page_prev",
                        font_size=12,
                        font_name=FONT_HEADER,
                    )
                )
            if self.page + 1 < total_pages:
                self.btns.append(
                    UIButton(
                        self._list_x + 148,
                        foot_y,
                        136,
                        32,
                        "Далее",
                        "page_next",
                        font_size=12,
                        font_name=FONT_HEADER,
                    )
                )
        cr = self._close_btn_rect
        self.btns.append(
            UIButton(
                cr.x,
                cr.y + 2,
                cr.w,
                cr.h - 4,
                "Закрыть",
                "cancel",
                bg_color=PALETTE["red_dim"],
                hover_color=PALETTE["stamp_red"],
                border_color=PALETTE["folder_dark"],
                text_color=PALETTE["paper"],
                font_size=12,
                font_name=FONT_HEADER,
            )
        )

    def on_mouse_scroll(self, *args) -> bool:
        if not self.open:
            return False
        scroll_y = args[-1] if args else 0.0
        total_pages = max(1, (self.scroll.total_count + self.page_size - 1) // self.page_size)
        if scroll_y < 0 and self.page + 1 < total_pages:
            nxt = self.page + 1
        elif scroll_y > 0 and self.page > 0:
            nxt = self.page - 1
        else:
            return False
        if self.mode == "confront":
            return self.open_confront_picker(self._last_visitor, nxt, lambda _m: None)
        if self.mode == "lead":
            return self.open_lead_picker(self._last_visitor, nxt, lambda _m: None)
        return self.open_clue_picker(self.mode, nxt, lambda _m: None)

    def on_mouse_motion(self, x: float, y: float) -> list[tuple]:
        self.hovered_preview = ""
        for b in self.btns:
            b.on_mouse_motion(x, y)
            if b.hovered and b.action_id in self.previews:
                self.hovered_preview = self.previews[b.action_id]
        rr = self._right_rect
        return [(self.preview_txt, (rr.x, rr.y, rr.right, rr.top))]

    def draw(self, arcade_mod) -> None:
        if arcade_mod is None:
            return
        arcade_mod.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, (10, 9, 8, 192))
        fr = self.frame_rect
        draw_binder_spread(fr.x, fr.y, fr.w, fr.h, spine_ratio=0.58, header_h=54)
        self.title_txt.draw()
        self.detail_hdr.draw()
        draw_hairline(
            self._right_rect.x + 12,
            self._right_rect.top - 30,
            self._right_rect.right - 12,
            self._right_rect.top - 30,
            PALETTE["paper_rule"],
            1,
        )
        if self.hovered_preview:
            self.preview_txt.color = PALETTE["ink"]
            self.preview_txt.text = self.hovered_preview
        else:
            self.preview_txt.color = PALETTE["ink_soft"]
            self.preview_txt.text = "Наведите на строку слева, чтобы прочитать запись целиком."
        self.preview_txt.draw()
        for b in self.btns:
            b.draw()
        self.scroll.draw_bar(self._left_rect.right - 4, self._body_y, self._body_h)
