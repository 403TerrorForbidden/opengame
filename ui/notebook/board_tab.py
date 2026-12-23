"""Вкладка 3 раскрытой папки: Совет посёлка, три штампа культа и готовность рейда."""

from __future__ import annotations

try:
    import arcade
except ImportError:  # pragma: no cover
    arcade = None  # type: ignore

from core.content.dialogues import FACTION_MOTIVES
from core.entities import GameState
from core.rules import get_council_balance, is_raid_ready
from ui.layout import Rect, split_h, split_v
from ui.presenters.dossier_vm import build_board_summary
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    PALETTE,
    CrispText,
    draw_hairline,
    draw_stamp_rect,
)


class BoardTabView:
    """Баланс сил на левой странице и три штампа культа / рейд на правой странице."""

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
        self.council_bal: dict = {"moonshiners_inf": 0, "intelligentsia_inf": 0}
        self._proven_names: list[str] = []

        if left_page_rect is not None and right_page_rect is not None:
            left_r, right_r = left_page_rect, right_page_rect
        else:
            left_r, right_r = split_h(self.content, [-46, -54], gap=46)
        self._left_card = left_r
        self._right_card = right_r

        lt_r, m_r, i_r, status_r, motives_r = split_v(left_r, [26, 46, 46, 42, -1], gap=10)
        self._m_bar_rect = Rect(m_r.x, m_r.y + 4, m_r.w, 12)
        self._i_bar_rect = Rect(i_r.x, i_r.y + 4, i_r.w, 12)

        self.council_title = CrispText(
            "БАЛАНС СИЛ В СОВЕТЕ",
            lt_r.x,
            lt_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(lt_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.council_m_lbl = CrispText(
            "",
            m_r.x,
            m_r.top - 10,
            PALETTE["ink"],
            12,
            width=max(80, int(m_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.council_i_lbl = CrispText(
            "",
            i_r.x,
            i_r.top - 10,
            PALETTE["ink"],
            12,
            width=max(80, int(i_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.council_status_lbl = CrispText(
            "",
            status_r.x,
            status_r.top - 2,
            PALETTE["red_dim"],
            12,
            width=max(80, int(status_r.w)),
            multiline=True,
            max_lines=2,
            anchor_y="top",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.board_left = CrispText(
            "",
            motives_r.x,
            motives_r.top - 2,
            PALETTE["ink"],
            12,
            width=max(80, int(motives_r.w)),
            multiline=True,
            max_lines=12,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        rt_r, slots_r, raid_hdr_r, raid_body_r, notes_r = split_v(
            right_r, [26, 80, 26, 102, -1], gap=10
        )
        self._slot_rects = split_h(slots_r, [-1, -1, -1], gap=12)
        self._raid_rule_y = raid_hdr_r.top + 5

        self.cult_hdr = CrispText(
            "СЛЕД КУЛЬТА (ТРИ УЧАСТНИКА)",
            rt_r.x,
            rt_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(rt_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self._slot_texts = [
            CrispText(
                "",
                sr.cx,
                sr.cy,
                PALETTE["ink"],
                12,
                width=max(40, int(sr.w - 12)),
                anchor_x="center",
                anchor_y="center",
                bold=True,
                font_name=FONT_BOOK,
                multiline=True,
                max_lines=2,
            )
            for sr in self._slot_rects
        ]
        self.raid_hdr = CrispText(
            "ГОТОВНОСТЬ К ВЫЕЗДУ НА РЕЙД",
            raid_hdr_r.x,
            raid_hdr_r.cy,
            PALETTE["red_dim"],
            12,
            width=max(80, int(raid_hdr_r.w)),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.raid_body = CrispText(
            "",
            raid_body_r.x,
            raid_body_r.top - 4,
            PALETTE["ink"],
            12,
            width=max(80, int(raid_body_r.w)),
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.board_right = CrispText(
            "",
            notes_r.x,
            notes_r.top - 2,
            PALETTE["ink"],
            12,
            width=max(80, int(notes_r.w)),
            multiline=True,
            max_lines=8,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._raid_ok = False

    def rebuild(self, state: GameState) -> None:
        bal = get_council_balance(state)
        self.council_bal = bal
        self.council_m_lbl.text = f"Самогонщики: {bal['moonshiners_inf']}% (голосов: {bal['moonshiners_power']})"
        self.council_i_lbl.text = f"Интеллигенция: {bal['intelligentsia_inf']}% (голосов: {bal['intelligentsia_power']})"

        dom = bal["dominant"]
        if dom:
            dom_name = "Артель самогонщиков" if dom == "moonshiners" else "Кружок интеллигенции"
            if bal["dominant_hostile"]:
                self.council_status_lbl.text = f"Тревога: {dom_name} настроены враждебно."
                self.council_status_lbl.color = PALETTE["stamp_red"]
            else:
                self.council_status_lbl.text = f"Перевес: {dom_name} (прижатых: {bal['coerced_count']})."
                self.council_status_lbl.color = PALETTE["ok_green"]
        else:
            self.council_status_lbl.text = f"Равновесие в Совете (прижатых уликами: {bal['coerced_count']})."
            self.council_status_lbl.color = PALETTE["ink_soft"]

        summary = build_board_summary(state)
        left_lines = [
            f"— {FACTION_MOTIVES['moonshiners']['title']}: {FACTION_MOTIVES['moonshiners']['motive']}",
            f"— {FACTION_MOTIVES['intelligentsia']['title']}: {FACTION_MOTIVES['intelligentsia']['motive']}",
            f"— {FACTION_MOTIVES['civilian']['title']}: {FACTION_MOTIVES['civilian']['leverage_hint']}",
            "",
            "Переданный компромат:",
        ]
        lev_notes = summary["leverage_notes"]
        if lev_notes:
            left_lines.extend(f"— {n}" for n in lev_notes[-3:])
        else:
            left_lines.append("Пока ни одной улики не передано в Совет.")
        self.board_left.text = "\n".join(left_lines)

        self._proven_names = list(summary["proven_names"])
        slot_names = ("Первое место", "Второе место", "Третье место")
        for i, txt in enumerate(self._slot_texts):
            if i < len(self._proven_names):
                txt.text = self._proven_names[i]
                txt.color = PALETTE["red_dim"]
            else:
                txt.text = f"{slot_names[i]}\nсвободно"
                txt.color = PALETTE["ink_muted"]

        raid_ok, raid_msg = is_raid_ready(state)
        self._raid_ok = bool(raid_ok)
        self.raid_body.text = (
            f"Акт {summary['act']} из 3 · Записки Громова: {summary['gromov_unlocked']} из 8\n"
            f"Сектор капища: {summary['sector']}\n"
            f"Состояние: {'Готов к выезду' if raid_ok else raid_msg}\n"
            "Выезд на рейд — кнопка «Ночной рейд» внизу вечернего экрана."
        )

        sus_str = ", ".join(summary["tagged_suspects"]) if summary["tagged_suspects"] else "нет"
        clr_str = ", ".join(summary["cleared_names"]) if summary["cleared_names"] else "нет"
        self.board_right.text = (
            "Ваши карандашные пометки:\n"
            f"— Под подозрением: {sus_str}\n"
            f"— Алиби или чисты: {clr_str}"
        )

    def _draw_influence_bar(self, arcade_mod, r: Rect, val: int, fill_col: tuple) -> None:
        arcade_mod.draw_lrbt_rectangle_filled(r.x, r.right, r.y, r.top, (206, 194, 162))
        arcade_mod.draw_lrbt_rectangle_outline(r.x, r.right, r.y, r.top, PALETTE["folder_dark"], 1)
        frac = max(0.0, min(1.0, val / 100.0))
        if frac > 0:
            arcade_mod.draw_lrbt_rectangle_filled(
                r.x + 1, r.x + 1 + round((r.w - 2) * frac), r.y + 1, r.top - 1, fill_col
            )
        mx = r.x + round(r.w * 0.30)
        arcade_mod.draw_line(mx, r.y - 2, mx, r.top + 2, PALETTE["gold"], 2)

    def get_hover_extras(self) -> list:
        return [
            (
                self.board_left,
                (self._left_card.x, self._left_card.y, self._left_card.right, self._left_card.top),
            ),
            (
                self.board_right,
                (self._right_card.x, self._right_card.y, self._right_card.right, self._right_card.top),
            ),
        ]

    def draw(self, arcade_mod) -> None:
        self.council_title.draw()
        draw_hairline(
            self._left_card.x,
            self.council_title.y - 12,
            self._left_card.right,
            self.council_title.y - 12,
            PALETTE["folder_dark"],
            1,
        )
        self.council_m_lbl.draw()
        self._draw_influence_bar(
            arcade_mod, self._m_bar_rect, int(self.council_bal["moonshiners_inf"]), PALETTE["amber_dial"]
        )
        self.council_i_lbl.draw()
        self._draw_influence_bar(
            arcade_mod,
            self._i_bar_rect,
            int(self.council_bal["intelligentsia_inf"]),
            PALETTE["baize_hover"],
        )
        self.council_status_lbl.draw()
        draw_hairline(
            self._left_card.x,
            self.board_left.y + 8,
            self._left_card.right,
            self.board_left.y + 8,
            PALETTE["paper_rule"],
            1,
        )
        self.board_left.draw()

        self.cult_hdr.draw()
        for i, sr in enumerate(self._slot_rects):
            filled = i < len(self._proven_names)
            if filled:
                draw_stamp_rect(sr.x, sr.y, sr.w, sr.h, PALETTE["stamp_red"], fill=(248, 232, 220))
            else:
                arcade_mod.draw_lrbt_rectangle_filled(
                    sr.x, sr.right, sr.y, sr.top, PALETTE["paper_aged"]
                )
                arcade_mod.draw_lrbt_rectangle_outline(
                    sr.x, sr.right, sr.y, sr.top, PALETTE["paper_rule"], 1
                )
            self._slot_texts[i].draw()

        draw_hairline(
            self._right_card.x,
            self._raid_rule_y,
            self._right_card.right,
            self._raid_rule_y,
            PALETTE["paper_rule"],
            1,
        )
        self.raid_hdr.draw()
        self.raid_body.draw()
        draw_hairline(
            self._right_card.x,
            self.board_right.y + 8,
            self._right_card.right,
            self.board_right.y + 8,
            PALETTE["paper_rule"],
            1,
        )
        self.board_right.draw()
