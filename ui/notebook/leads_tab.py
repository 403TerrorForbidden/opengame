"""Вкладка 2 раскрытой папки: опись зацепок и вещественных улик слева, чтение справа."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.entities import GameState
from ui.kit import ScrollState
from ui.layout import Rect, split_h, split_v
from ui.presenters.dossier_vm import format_clue_expertise, format_clue_verdict
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_hairline,
)


class LeadsTabView:
    """Левая страница: плоская опись зацепок и улик; правая: чистый лист описания."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        *,
        content_rect: Rect | None = None,
        left_page_rect: Rect | None = None,
        right_page_rect: Rect | None = None,
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.content = content_rect or Rect(48, 42, screen_w - 96, screen_h - 170)

        if left_page_rect is not None and right_page_rect is not None:
            left_col, right_col = left_page_rect, right_page_rect
        else:
            left_col, right_col = split_h(self.content, [-46, -54], gap=46)
        self._left_rect = left_col
        self._right_rect = right_col
        self._detail_rect = right_col

        lh_r, l_list_r, rh_r, r_list_r, nav_r = split_v(
            left_col, [24, -1, 24, -1, 32], gap=8
        )
        self._left_list_r = l_list_r
        self._right_list_r = r_list_r

        self.left_hdr = CrispText(
            "СЮЖЕТНЫЕ ЗАЦЕПКИ",
            lh_r.x,
            lh_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(60, int(lh_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.right_hdr = CrispText(
            "ВЕЩЕСТВЕННЫЕ УЛИКИ",
            rh_r.x,
            rh_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(60, int(rh_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

        # Правая страница: чистый лист чтения без лишних коробок
        dt_r, dm_r, db_r = split_v(right_col, [30, 22, -1], gap=8)
        self.detail_title = CrispText(
            "",
            dt_r.x,
            dt_r.cy,
            PALETTE["red_dim"],
            16,
            width=max(80, int(dt_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.detail_meta = CrispText(
            "",
            dm_r.x,
            dm_r.cy,
            PALETTE["ink_soft"],
            12,
            width=max(80, int(dm_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.detail_body = CrispText(
            "",
            db_r.x,
            db_r.top - 4,
            PALETTE["ink"],
            13,
            width=max(80, int(db_r.w)),
            multiline=True,
            max_lines=16,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.left_body = self.detail_body
        self.right_body = self.detail_body

        prev_r, next_r, page_r = split_h(nav_r, [96, 96, -1], gap=8)
        self.prev_btn = UIButton(
            prev_r.x,
            prev_r.y,
            prev_r.w,
            prev_r.h,
            "Назад",
            "leads_prev",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.next_btn = UIButton(
            next_r.x,
            next_r.y,
            next_r.w,
            next_r.h,
            "Далее",
            "leads_next",
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.page_lbl = CrispText(
            "",
            page_r.right,
            page_r.cy,
            PALETTE["ink_soft"],
            12,
            width=max(60, int(page_r.w)),
            anchor_x="right",
            anchor_y="center",
            font_name=FONT_BOOK,
        )

        self.empty_left = CrispText(
            "Зацепки открываются в личных беседах и после ночных событий.",
            self._left_list_r.x,
            self._left_list_r.top - 8,
            PALETTE["ink_muted"],
            12,
            width=max(80, int(self._left_list_r.w)),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.empty_right = CrispText(
            "Вещдоков пока нет. Назначайте обыски по радиостанции вечером.",
            self._right_list_r.x,
            self._right_list_r.top - 8,
            PALETTE["ink_muted"],
            12,
            width=max(80, int(self._right_list_r.w)),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.per_page = 5
        self.lead_btns: list[TypewriterActionItem] = []
        self.clue_btns: list[TypewriterActionItem] = []
        self._item_details: dict[str, tuple[str, str, str]] = {}
        self.selected_item_key: str = ""
        self.scroll = ScrollState(visible_count=self.per_page)

    def select_item(self, key: str) -> None:
        self.selected_item_key = key
        if key in self._item_details:
            title, meta, body = self._item_details[key]
            self.detail_title.text = title
            self.detail_meta.text = meta
            self.detail_body.text = body
        for b in self.lead_btns + self.clue_btns:
            b.selected = b.action_id == key

    def rebuild(self, state: GameState, leads_page: int) -> int:
        disc_leads = [
            ld
            for ld in sorted(state.leads.values(), key=lambda l: (0 if l.discovered else 1, l.lead_id))
            if ld.discovered
        ]
        found_clues = [cl for cl in state.clues.values() if cl.discovered_by_player]
        total_lp = max(
            1,
            max(
                (len(disc_leads) + self.per_page - 1) // self.per_page,
                (len(found_clues) + self.per_page - 1) // self.per_page,
            ),
        )
        clamped_page = max(0, min(leads_page, total_lp - 1))
        self.prev_btn.set_enabled(clamped_page > 0)
        self.next_btn.set_enabled(clamped_page + 1 < total_lp)
        self.page_lbl.text = f"Лист {clamped_page + 1} из {total_lp}"

        self.lead_btns.clear()
        self.clue_btns.clear()
        self._item_details.clear()

        l_row_h = max(32.0, self._left_list_r.h / self.per_page)
        l_chunk = disc_leads[clamped_page * self.per_page : (clamped_page + 1) * self.per_page]
        for i, ld in enumerate(l_chunk):
            key = f"lead_sel:{ld.lead_id}"
            badge = "Разобрана" if ld.verified else "В работе"
            y = self._left_list_r.top - l_row_h - i * l_row_h
            self.lead_btns.append(
                TypewriterActionItem(
                    self._left_list_r.x,
                    y,
                    self._left_list_r.w,
                    l_row_h,
                    ld.title,
                    key,
                    font_size=12,
                    font_name=FONT_BOOK,
                    badge=badge,
                    flat_row=True,
                    tooltip_text=ld.description,
                )
            )
            self._item_details[key] = (ld.title, f"Сюжетная зацепка · {badge}", ld.description)

        c_row_h = max(32.0, self._right_list_r.h / self.per_page)
        c_chunk = found_clues[clamped_page * self.per_page : (clamped_page + 1) * self.per_page]
        for i, cl in enumerate(c_chunk):
            key = f"clue_sel:{cl.clue_id}"
            t_ch = state.characters.get(cl.target_id)
            t_name = t_ch.name.split()[-1] if t_ch else cl.target_id
            ver = format_clue_verdict(cl, include_expert=False)
            expertise = format_clue_expertise(cl)
            y = self._right_list_r.top - c_row_h - i * c_row_h
            self.clue_btns.append(
                TypewriterActionItem(
                    self._right_list_r.x,
                    y,
                    self._right_list_r.w,
                    c_row_h,
                    f"{cl.title} ({t_name})",
                    key,
                    font_size=12,
                    font_name=FONT_BOOK,
                    badge=ver,
                    flat_row=True,
                    tooltip_text=cl.description,
                )
            )
            meta = f"Вещественная улика · {t_name} · {ver}"
            body = cl.description
            if expertise:
                meta += f" · {expertise}"
                body += f"\n\n{expertise}"
            self._item_details[key] = (cl.title, meta, body)

        if self.selected_item_key not in self._item_details:
            self.selected_item_key = next(iter(self._item_details.keys()), "")
        if self.selected_item_key and self.selected_item_key in self._item_details:
            self.select_item(self.selected_item_key)
        else:
            self.detail_title.text = "Запись не выбрана"
            self.detail_meta.text = "Пустой лист описи"
            self.detail_body.text = (
                "Когда в деле появятся зацепки или вещдоки, нажмите на строку слева, "
                "чтобы прочитать её полностью."
            )
        return clamped_page

    def on_mouse_motion(self, x: float, y: float) -> tuple[list, list]:
        hover = [self.prev_btn, self.next_btn] + self.lead_btns + self.clue_btns
        for b in hover:
            b.on_mouse_motion(x, y)
        return hover, [
            (
                self.detail_body,
                (self._right_rect.x, self._right_rect.y, self._right_rect.right, self._right_rect.top),
            )
        ]

    def draw(self, _arcade_mod) -> None:
        self.left_hdr.draw()
        draw_hairline(
            self._left_list_r.x,
            self._left_list_r.top,
            self._left_list_r.right,
            self._left_list_r.top,
            PALETTE["folder_dark"],
            1,
        )
        if self.lead_btns:
            for b in self.lead_btns:
                b.draw()
        else:
            self.empty_left.draw()

        self.right_hdr.draw()
        draw_hairline(
            self._right_list_r.x,
            self._right_list_r.top,
            self._right_list_r.right,
            self._right_list_r.top,
            PALETTE["folder_dark"],
            1,
        )
        if self.clue_btns:
            for b in self.clue_btns:
                b.draw()
        else:
            self.empty_right.draw()

        self.prev_btn.draw()
        self.next_btn.draw()
        self.page_lbl.draw()

        self.detail_title.draw()
        self.detail_meta.draw()
        draw_hairline(
            self._right_rect.x,
            self.detail_meta.y - 12,
            self._right_rect.right,
            self.detail_meta.y - 12,
            PALETTE["paper_rule"],
            1,
        )
        self.detail_body.draw()
