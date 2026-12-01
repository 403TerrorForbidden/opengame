"""Вкладка 3 Журнала дела: Совет посёлка, баланс влияния фракций и готовность рейда."""

from core.entities import GameState
from core.rules import get_council_balance, is_raid_ready
from core.content.dialogues import FACTION_MOTIVES
from ui.widgets import FONT_BODY, FONT_BOOK, FONT_HEADER, PALETTE, CrispText


class BoardTabView:
    """Аналитическая сводка Совета, компромата и оперативной обстановки."""

    def __init__(self, screen_w: int, screen_h: int):
        self.screen_w = screen_w
        self.screen_h = screen_h
        self.council_bal: dict = {"moonshiners_inf": 0, "intelligentsia_inf": 0}
        self.council_title = CrispText(
            "БАЛАНС СИЛ В СОВЕТЕ ПОСЁЛКА",
            62,
            screen_h - 142,
            PALETTE["red_dim"],
            14,
            width=548,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.council_m_lbl = CrispText(
            "", 62, screen_h - 174, PALETTE["ink"], 12, width=548, bold=True, font_name=FONT_BOOK
        )
        self.council_i_lbl = CrispText(
            "", 62, screen_h - 214, PALETTE["ink"], 12, width=548, bold=True, font_name=FONT_BOOK
        )
        self.council_status_lbl = CrispText(
            "",
            62,
            screen_h - 252,
            PALETTE["red_dim"],
            12,
            width=548,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.board_left = CrispText(
            "",
            62,
            screen_h - 294,
            PALETTE["ink"],
            12,
            width=548,
            multiline=True,
            max_lines=10,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.board_right = CrispText(
            "",
            646,
            screen_h - 142,
            PALETTE["ink"],
            12,
            width=566,
            multiline=True,
            max_lines=17,
            anchor_y="top",
            font_name=FONT_BODY,
        )

    def rebuild(self, state: GameState) -> None:
        bal = get_council_balance(state)
        self.council_bal = bal
        self.council_m_lbl.text = (
            f"Самогонщики: {bal['moonshiners_inf']}% влияния  (голосов: {bal['moonshiners_power']})"
        )
        self.council_i_lbl.text = f"Интеллигенция: {bal['intelligentsia_inf']}% влияния  (голосов: {bal['intelligentsia_power']})"
        dom = bal["dominant"]
        if dom:
            dom_name = "Артель самогонщиков" if dom == "moonshiners" else "Кружок интеллигенции"
            if bal["dominant_hostile"]:
                self.council_status_lbl.text = (
                    f"ТРЕВОГА: {dom_name.upper()} ОЗЛОБЛЕНЫ — ГРОЗИТ СМЕЩЕНИЕ 2/3!"
                )
                self.council_status_lbl.color = PALETTE["stamp_red"]
            else:
                self.council_status_lbl.text = (
                    f"ДОМИНИРУЕТ В СОВЕТЕ: {dom_name} (прижатых: {bal['coerced_count']})"
                )
                self.council_status_lbl.color = PALETTE["baize"]
        else:
            self.council_status_lbl.text = (
                f"Баланс сил в Совете сохраняется (прижатых уликами: {bal['coerced_count']})"
            )
            self.council_status_lbl.color = PALETTE["ink_soft"]

        left_parts = [
            "МОТИВЫ И РЫЧАГИ ФРАКЦИЙ:",
            f"• {FACTION_MOTIVES['moonshiners']['title']}: {FACTION_MOTIVES['moonshiners']['motive']}",
            f"• {FACTION_MOTIVES['intelligentsia']['title']}: {FACTION_MOTIVES['intelligentsia']['motive']}",
            f"• {FACTION_MOTIVES['civilian']['title']}: {FACTION_MOTIVES['civilian']['leverage_hint']}",
            "",
            "КОМПРОМАТ, ПЕРЕДАННЫЙ В СОВЕТ:",
        ]
        lev_notes = getattr(state, "council_leverage_notes", [])
        if lev_notes:
            left_parts.extend(f"• {ln}" for ln in lev_notes[-2:])
        else:
            left_parts.append(
                "   Пока ни одна улика не передана кланам. Отданная на чужака бумага укрепляет их блок."
            )
        self.board_left.text = "\n".join(left_parts)

        tagged_suspects = [
            c.name for c in state.characters.values() if c.player_tag in ("suspect", "cult")
        ]
        proven_names = [
            state.characters[cid].name for cid in state.proven_cult_ids if cid in state.characters
        ]
        cleared_names = [
            c.name
            for c in state.characters.values()
            if c.player_tag == "cleared" or c.cleared_by_alibi
        ]
        ray_names_full = {1: "Западная чаща", 2: "Северная просека", 3: "Восточная старая мельница"}
        sector_txt = ray_names_full.get(
            state.known_cult_site_ray, "Не подтверждён (нужны 2 наводки / разбор)"
        )
        raid_ok, raid_msg = is_raid_ready(state)
        act_num = int(getattr(state, "act", 1))
        right_parts = [
            f"АКТ {act_num}/3 · ПОДОЗРЕВАЕМЫЕ В КУЛЬТЕ КОЛОБКА (цель — 3 чел.):",
            f"   Уличены: {', '.join(proven_names) if proven_names else 'пока никого'}",
            f"   Пометки: {', '.join(tagged_suspects) if tagged_suspects else '—'}",
            f"   Алиби: {', '.join(cleared_names) if cleared_names else '—'}",
            "",
            "ОПЕРАТИВНАЯ ОБСТАНОВКА И РЕЙД:",
            f"   Сектор капища: {sector_txt}",
            f"   Дело Громова: открыто {state.gromov_chapter}/8 глав (см. вкладку 4)",
            f"   Готовность рейда: {'ГОТОВ К ВЫЕЗДУ' if raid_ok else raid_msg}",
        ]
        self.board_right.text = "\n".join(right_parts)

    def _draw_influence_bar(
        self, arcade_mod, x: float, y: float, w: float, h: float, val: int, fill_col: tuple
    ) -> None:
        ix, iy, iw, ih = round(x), round(y), round(w), round(h)
        arcade_mod.draw_lrbt_rectangle_filled(ix, ix + iw, iy, iy + ih, (36, 30, 24))
        arcade_mod.draw_lrbt_rectangle_outline(ix, ix + iw, iy, iy + ih, PALETTE["folder_dark"], 1)
        frac = max(0.0, min(1.0, val / 100.0))
        if frac > 0:
            arcade_mod.draw_lrbt_rectangle_filled(
                ix + 2, ix + 2 + round((iw - 4) * frac), iy + 2, iy + ih - 2, fill_col
            )
        mx = ix + round(iw * 0.30)
        arcade_mod.draw_line(mx, iy, mx, iy + ih, PALETTE["gold"], 2)

    def get_hover_extras(self) -> list:
        return [
            (self.council_status_lbl, (58, self.screen_h - 292, 612, self.screen_h - 246)),
            (self.board_left, (58, 56, 612, self.screen_h - 294)),
            (self.board_right, (642, 56, 1220, self.screen_h - 138)),
        ]

    def draw(self, arcade_mod) -> None:
        arcade_mod.draw_line(628, 46, 628, self.screen_h - 122, (*PALETTE["folder_dark"], 140), 1)
        self.council_title.draw()
        self.council_m_lbl.draw()
        self._draw_influence_bar(
            arcade_mod,
            62,
            self.screen_h - 196,
            535,
            12,
            int(self.council_bal["moonshiners_inf"]),
            PALETTE["amber_dial"],
        )
        self.council_i_lbl.draw()
        self._draw_influence_bar(
            arcade_mod,
            62,
            self.screen_h - 236,
            535,
            12,
            int(self.council_bal["intelligentsia_inf"]),
            PALETTE["baize_hover"],
        )
        self.council_status_lbl.draw()
        self.board_left.draw()
        self.board_right.draw()
