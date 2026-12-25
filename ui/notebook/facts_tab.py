"""Вкладка 5 раскрытой папки: стол сверки показаний (без подсказок).

Левая страница: плоская хронологическая тетрадь записей и компактный фильтр по жителю.
Правая страница: два открытых слота сверки и одна сургучная кнопка проверки.
Никаких авто-подсказок, звёздочек, рамки-вокруг-рамки или fake-ширин len*7.
"""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.entities import GameState
from ui.crisp_text import measure_text_width
from ui.kit import ScrollState
from ui.layout import Rect, inset, split_h, split_v
from ui.presenters.investigation_vm import ClipFactVM, build_comparison_facts
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    CrispText,
    TypewriterActionItem,
    UIButton,
    draw_hairline,
    draw_measured_tag,
    draw_stamp_rect,
)


class _FactLedgerRow:
    """Одна плоская строка показания в тетради без внешней коробки."""

    def __init__(self, x: float, y: float, w: float, h: float, vm: ClipFactVM):
        self.x = round(x)
        self.y = round(y)
        self.w = round(w)
        self.h = round(h)
        self.vm = vm
        self.action_id = f"fact:{vm.fact_id}"
        self.enabled = not vm.compromised
        self.hovered = False
        self.visible = True
        self.tooltip_text = vm.summary
        self.full_label = vm.summary

        hdr_text = f"{vm.subject_name} · День {vm.day}" if vm.day > 0 else vm.subject_name
        tag_reserve = 0.0
        if vm.player_verified_tag:
            tag_reserve = (
                measure_text_width(
                    vm.player_verified_tag, font_name=FONT_MONO, font_size=12, bold=True
                )
                + 24
            )
        self._hdr = CrispText(
            hdr_text,
            self.x + 12,
            self.y + self.h - 13,
            PALETTE["charred_fg"] if vm.compromised else PALETTE["red_dim"],
            12,
            width=max(60, int(self.w - 22 - tag_reserve)),
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self._body = CrispText(
            vm.summary,
            self.x + 12,
            self.y + self.h - 27,
            PALETTE["charred_fg"] if vm.compromised else PALETTE["ink"],
            12,
            width=max(80, self.w - 22),
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    @property
    def was_clipped(self) -> bool:
        return bool(self._body.was_clipped)

    def get_tooltip(self) -> tuple[str, str] | None:
        if self._body.was_clipped or self.vm.compromised:
            return ("", self.vm.summary)
        return None

    def contains(self, px: float, py: float) -> bool:
        return (
            self.visible
            and self.x <= px <= self.x + self.w
            and self.y <= py <= self.y + self.h
        )

    def on_mouse_motion(self, px: float, py: float) -> None:
        self.hovered = self.contains(px, py)

    def draw(self) -> None:
        if not self.visible or arcade is None:
            return
        if self.vm.compromised:
            arcade.draw_lrbt_rectangle_filled(
                self.x, self.x + self.w, self.y, self.y + self.h, PALETTE["charred_bg"]
            )
        elif self.vm.selected:
            arcade.draw_lrbt_rectangle_filled(
                self.x, self.x + self.w, self.y, self.y + self.h, (246, 232, 210)
            )
            arcade.draw_lrbt_rectangle_filled(
                self.x, self.x + 4, self.y + 2, self.y + self.h - 2, PALETTE["stamp_red"]
            )
        elif self.hovered:
            arcade.draw_lrbt_rectangle_filled(
                self.x, self.x + self.w, self.y, self.y + self.h, (238, 226, 198)
            )

        draw_hairline(
            self.x, self.y, self.x + self.w, self.y, PALETTE["paper_rule"], 1
        )
        self._hdr.draw()
        if self.vm.player_verified_tag:
            t_fill = (
                (96, 72, 54)
                if self.vm.compromised
                else (
                    PALETTE["ok_green"]
                    if self.vm.player_verified_tag == "Сверено"
                    else PALETTE["stamp_red"]
                )
            )
            t_fg = PALETTE["charred_fg"] if self.vm.compromised else PALETTE["paper"]
            draw_measured_tag(
                self.vm.player_verified_tag,
                self.x + self.w - 8,
                self.y + self.h - 13,
                bg_color=t_fill,
                text_color=t_fg,
                font_name=FONT_MONO,
                font_size=12,
                pad_x=7,
                height=16,
            )
        self._body.draw()


class FactsTabView:
    """Левая страница: тетрадь показаний + фильтр; правая: две вырезки и сверка."""

    def __init__(
        self,
        screen_w: int,
        screen_h: int,
        *,
        content_rect: Rect | None = None,
        left_page_rect: Rect | None = None,
        right_page_rect: Rect | None = None,
        compare_btn_rect: tuple[int, int, int, int] = (0, 0, 220, 38),
        tooltip_bg_rect: tuple[int, int, int, int] = (0, 0, 320, 80),
    ):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.content = content_rect or Rect(48, 42, screen_w - 96, screen_h - 170)
        self.page_size = 6
        self.scroll = ScrollState(visible_count=self.page_size)
        self.tooltip_bg = tuple(tooltip_bg_rect)

        if left_page_rect is not None and right_page_rect is not None:
            left_col, right_col = left_page_rect, right_page_rect
        else:
            left_col, right_col = split_h(self.content, [-48, -52], gap=46)
        self._left_rect = left_col
        self._right_rect = right_col

        # Левая страница: заголовок + компактный выпадающий отбор + тетрадь + навигация
        lh_r, filter_r, list_r, nav_r = split_v(left_col, [24, 30, -1, 28], gap=8)
        self._list_rect = list_r
        self.filter_hdr = CrispText(
            "ЖУРНАЛ ПОКАЗАНИЙ",
            lh_r.x,
            lh_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(lh_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.facts_filter_btn = TypewriterActionItem(
            filter_r.x,
            filter_r.y,
            filter_r.w,
            filter_r.h,
            "Отбор: все жители",
            "facts_filter_toggle",
            font_size=12,
            font_name=FONT_BOOK,
        )
        self.filter_menu_open = False
        self.filter_btns: list[TypewriterActionItem] = []

        up_r, down_r, info_r = split_h(nav_r, [94, 94, -1], gap=8)
        self.scroll_up_btn = TypewriterActionItem(
            up_r.x,
            up_r.y,
            up_r.w,
            up_r.h,
            "Новее",
            "up",
            font_size=12,
            font_name=FONT_BOOK,
            align="center",
        )
        self.scroll_down_btn = TypewriterActionItem(
            down_r.x,
            down_r.y,
            down_r.w,
            down_r.h,
            "Раньше",
            "down",
            font_size=12,
            font_name=FONT_BOOK,
            align="center",
        )
        self.page_info_text = CrispText(
            "",
            info_r.right,
            info_r.cy,
            PALETTE["ink_soft"],
            12,
            width=max(60, int(info_r.w)),
            anchor_x="right",
            anchor_y="center",
            font_name=FONT_BOOK,
        )

        # Правая страница: две спокойные вырезки, одна сургучная кнопка, вердикт
        rh_r, slot_a_r, slot_b_r, cmp_r, verdict_r = split_v(
            right_col, [26, 138, 138, 44, -1], gap=14
        )
        self._slot_a_rect = slot_a_r
        self._slot_b_rect = slot_b_r
        self._verdict_rect = verdict_r

        self.right_hdr = CrispText(
            "СТОЛ СВЕРКИ",
            rh_r.x,
            rh_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(rh_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self._slot_a_lbl = CrispText(
            "ПЕРВАЯ ЗАПИСЬ",
            slot_a_r.x + 12,
            slot_a_r.top - 14,
            PALETTE["red_dim"],
            12,
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self._slot_b_lbl = CrispText(
            "ВТОРАЯ ЗАПИСЬ",
            slot_b_r.x + 12,
            slot_b_r.top - 14,
            PALETTE["red_dim"],
            12,
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self._slot_a_body = CrispText(
            "",
            slot_a_r.x + 12,
            slot_a_r.top - 30,
            PALETTE["ink"],
            13,
            width=max(80, int(slot_a_r.w - 24)),
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._slot_b_body = CrispText(
            "",
            slot_b_r.x + 12,
            slot_b_r.top - 30,
            PALETTE["ink"],
            13,
            width=max(80, int(slot_b_r.w - 24)),
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.compare_btn = UIButton(
            cmp_r.x,
            cmp_r.y,
            cmp_r.w,
            cmp_r.h,
            "Сверить две записи",
            "compare",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self.howto_text = CrispText(
            "Выберите любые две записи на левой странице и нажмите «Сверить две записи». Подсказок о противоречиях журнал не даёт.",
            verdict_r.x,
            verdict_r.top - 4,
            PALETTE["ink_soft"],
            12,
            width=max(80, int(verdict_r.w)),
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        self.fact_buttons: list[_FactLedgerRow] = []
        self._fact_map: dict[str, ClipFactVM] = {}
        self.hovered_fact_summary: str | None = None
        self._selected_ids: list[str] = []

    def toggle_filter_menu(self) -> None:
        self.filter_menu_open = not self.filter_menu_open

    def _rebuild_filter_dropdown(self, state: GameState, filter_cid: str | None) -> None:
        self.filter_btns.clear()
        if filter_cid and filter_cid in state.characters:
            cur_name = state.characters[filter_cid].name
            self.facts_filter_btn.set_label(
                f"Отбор: {cur_name}",
                tooltip_text="Нажмите, чтобы выбрать другого жителя или показать всех",
            )
            self.facts_filter_btn.selected = True
        else:
            self.facts_filter_btn.set_label(
                "Отбор: все жители",
                tooltip_text="Нажмите, чтобы отобрать показания одного жителя",
            )
            self.facts_filter_btn.selected = False

        if not self.filter_menu_open:
            return

        entries: list[tuple[str | None, str]] = [(None, "Все жители")]
        for c in state.characters.values():
            entries.append((c.char_id, c.name))
        row_h = min(28.0, max(22.0, (self._list_rect.h - 4.0) / max(1, len(entries))))
        for idx, (cid, name) in enumerate(entries):
            ry = self._list_rect.top - row_h - idx * row_h
            if ry < self._list_rect.y - 2:
                break
            aid = "facts_filter_clear" if cid is None else f"dos:{cid}"
            self.filter_btns.append(
                TypewriterActionItem(
                    self._list_rect.x,
                    ry,
                    self._list_rect.w,
                    row_h,
                    name,
                    aid,
                    font_size=12,
                    font_name=FONT_BOOK,
                    bold=(cid == filter_cid),
                    selected=(cid == filter_cid),
                    flat_row=True,
                )
            )

    def rebuild(
        self,
        state: GameState,
        facts_filter_cid: str | None,
        scroll_offset: int,
        selected_fact_ids: list[str],
    ) -> tuple[str | None, int]:
        if facts_filter_cid and facts_filter_cid not in state.characters:
            facts_filter_cid = None
        self._selected_ids = list(selected_fact_ids)
        self._rebuild_filter_dropdown(state, facts_filter_cid)

        all_vms = build_comparison_facts(state, filter_cid=None, selected_ids=selected_fact_ids)
        self._fact_map = {vm.fact_id: vm for vm in all_vms}

        filtered = build_comparison_facts(
            state, filter_cid=facts_filter_cid, selected_ids=selected_fact_ids
        )
        self.scroll.set_total(len(filtered))
        self.scroll.offset = max(0, min(scroll_offset, self.scroll.max_offset))
        clamped_offset = self.scroll.offset
        visible = filtered[clamped_offset : clamped_offset + self.page_size]

        self.fact_buttons.clear()
        avail_w = max(120.0, self._list_rect.w - 12.0)
        row_h = max(56.0, self._list_rect.h / max(1, self.page_size))
        for i, vm in enumerate(visible):
            ry = self._list_rect.top - row_h - i * row_h
            self.fact_buttons.append(_FactLedgerRow(self._list_rect.x, ry, avail_w, row_h, vm))

        if filtered:
            self.page_info_text.text = (
                f"Записи {clamped_offset + 1}–{clamped_offset + len(visible)} из {len(filtered)}"
            )
        else:
            self.page_info_text.text = "Записей пока нет"

        self.scroll_up_btn.set_enabled(clamped_offset > 0)
        self.scroll_down_btn.set_enabled(clamped_offset < self.scroll.max_offset)

        slot_a = self._fact_map.get(selected_fact_ids[0]) if len(selected_fact_ids) >= 1 else None
        slot_b = self._fact_map.get(selected_fact_ids[1]) if len(selected_fact_ids) >= 2 else None
        if slot_a is not None:
            self._slot_a_body.text = f"{slot_a.subject_name}: {slot_a.summary}"
            self._slot_a_body.color = PALETTE["ink"]
        else:
            self._slot_a_body.text = "Нажмите на первую запись в журнале слева."
            self._slot_a_body.color = PALETTE["ink_muted"]
        if slot_b is not None:
            self._slot_b_body.text = f"{slot_b.subject_name}: {slot_b.summary}"
            self._slot_b_body.color = PALETTE["ink"]
        else:
            self._slot_b_body.text = "Нажмите на вторую запись для сравнения."
            self._slot_b_body.color = PALETTE["ink_muted"]

        self.compare_btn.set_enabled(len(selected_fact_ids) == 2)
        return facts_filter_cid, clamped_offset

    def on_mouse_motion(self, x: float, y: float, _char_btns: list) -> list:
        self.hovered_fact_summary = None
        if self.filter_menu_open:
            hover_items: list = [self.facts_filter_btn] + list(self.filter_btns)
            for b in hover_items:
                b.on_mouse_motion(x, y)
            return hover_items
        hover_items = (
            [self.scroll_up_btn, self.scroll_down_btn, self.facts_filter_btn, self.compare_btn]
            + list(self.fact_buttons)
        )
        for b in hover_items:
            b.on_mouse_motion(x, y)
        for row in self.fact_buttons:
            if row.hovered:
                self.hovered_fact_summary = row.vm.summary
        return hover_items

    def _draw_slot(self, rect: Rect, lbl: CrispText, body: CrispText, filled: bool) -> None:
        if arcade is None:
            return
        if filled:
            draw_stamp_rect(
                rect.x,
                rect.y,
                rect.w,
                rect.h,
                PALETTE["stamp_red"],
                fill=(250, 242, 224),
            )
        else:
            arcade.draw_lrbt_rectangle_filled(
                rect.x, rect.right, rect.y, rect.top, PALETTE["paper_aged"]
            )
            arcade.draw_lrbt_rectangle_outline(
                rect.x, rect.right, rect.y, rect.top, PALETTE["paper_rule"], 1
            )
        lbl.draw()
        body.draw()

    def draw(self, _arcade_mod, _char_btns: list, verdict_text: CrispText) -> None:
        self.filter_hdr.draw()
        self.facts_filter_btn.draw()

        if self.filter_menu_open:
            if arcade is not None:
                arcade.draw_lrbt_rectangle_filled(
                    self._list_rect.x,
                    self._list_rect.right,
                    self._list_rect.y,
                    self._list_rect.top,
                    PALETTE["paper_soft"],
                )
                arcade.draw_lrbt_rectangle_outline(
                    self._list_rect.x,
                    self._list_rect.right,
                    self._list_rect.y,
                    self._list_rect.top,
                    PALETTE["folder_dark"],
                    1,
                )
            for b in self.filter_btns:
                b.draw()
        else:
            draw_hairline(
                self._list_rect.x,
                self._list_rect.top,
                self._list_rect.right,
                self._list_rect.top,
                PALETTE["folder_dark"],
                1,
            )
            for row in self.fact_buttons:
                row.draw()
            self.scroll.draw_bar(self._list_rect.right - 5, self._list_rect.y, self._list_rect.h)

        self.scroll_up_btn.draw()
        self.scroll_down_btn.draw()
        self.page_info_text.draw()

        self.right_hdr.draw()
        self._draw_slot(
            self._slot_a_rect, self._slot_a_lbl, self._slot_a_body, len(self._selected_ids) >= 1
        )
        self._draw_slot(
            self._slot_b_rect, self._slot_b_lbl, self._slot_b_body, len(self._selected_ids) >= 2
        )
        self.compare_btn.draw()
        if verdict_text.text:
            verdict_text.x = self._verdict_rect.x
            verdict_text.y = self._verdict_rect.top - 4
            verdict_text.width = max(80, int(self._verdict_rect.w))
            verdict_text.draw()
        else:
            self.howto_text.draw()
