import arcade

from core.entities import GameState
from core.rules import compute_character_epilogues
from core.rules.endings import get_ending_definition
from data.asset_loader import AsyncAssetLoader
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    HoverTooltip,
    UIButton,
    draw_stamp_oval,
    draw_star,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class EndingView(arcade.View):
    """Финальное постановление с эпилогом посёлка, двумя листами судеб (роли и пагинация арок) и сургучом."""

    def __init__(self, state: GameState, on_return_menu, loader: AsyncAssetLoader | None = None):
        super().__init__()
        self.state = state
        self.on_return_menu = on_return_menu
        self.paper_tex = loader.get_soviet_paper_texture(SCREEN_WIDTH - 52, SCREEN_HEIGHT - 52, tone="paper") if loader else None
        self.seal_tex = loader.get_svg_wax_seal(106) if loader else None
        self.sheet_mode = "roles"  # "roles" | "arcs"
        self.arcs_page = 0
        self.tooltip = HoverTooltip(SCREEN_WIDTH, SCREEN_HEIGHT)

        defn = get_ending_definition(state.ending_code)
        if defn is not None:
            h_str = defn.title
            d_str = defn.default_summary
            h_col = PALETTE.get(defn.accent_key, PALETTE["ink"])
        else:
            h_str = "СМЕНА ЗАВЕРШЕНА"
            d_str = state.ending_summary or "Итоги расследования."
            h_col = PALETTE["ink"]

        self.header = CrispText(
            h_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 102, h_col, 18,
            width=1140, anchor_x="center", bold=True, font_name=FONT_POSTER,
        )
        self.desc = CrispText(
            state.ending_summary or d_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 130, PALETTE["ink"], 13,
            anchor_x="center", anchor_y="top", align="center", multiline=True, width=1060, max_lines=3,
            font_name=FONT_BODY,
        )

        self.grif = CrispText(
            f"ЭКЗ. № 1 · СТРОГО СЕКРЕТНО · ДЕЛО № 14/1986 · ПРОЖИТО СМЕН: {state.day}",
            48, SCREEN_HEIGHT - 46, PALETTE["red_dim"], 13,
            width=1100, bold=True, font_name=FONT_HEADER,
        )

        desc_bottom = SCREEN_HEIGHT - 130 - self.desc.measure_rendered_height()
        ep_raw = getattr(state, "village_epilogue", "").strip()
        self.has_epilogue = bool(ep_raw)
        self.epilogue_text = CrispText(
            ep_raw,
            92, max(420, round(desc_bottom - 18)), PALETTE["ink"], 13,
            width=SCREEN_WIDTH - 184, multiline=True, max_lines=3, anchor_y="top", font_name=FONT_BOOK,
        )
        if self.has_epilogue:
            ep_h = self.epilogue_text.measure_rendered_height() + 18
            ep_top = round(desc_bottom - 10)
            ep_bottom = ep_top - ep_h
            self.epilogue_box = (72, ep_bottom, SCREEN_WIDTH - 144, ep_h)
            self.epilogue_text.y = ep_top - 8
            sig_y = ep_bottom - 22
        else:
            self.epilogue_box = (72, 434, SCREEN_WIDTH - 144, 0)
            sig_y = round(desc_bottom - 24)

        self.sig = CrispText(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____»____________ 1986 г.",
            SCREEN_WIDTH // 2, sig_y, PALETTE["ink_soft"], 12,
            anchor_x="center", font_name=FONT_MONO,
        )

        # Лист 1: 2 колонки ролей и статусов (6 слева, 5 справа)
        start_row_y = min(474, sig_y - 26)
        avail_h = max(180, start_row_y - 98)
        row_step = max(32, min(52, avail_h // 6))
        self.role_lines: list[CrispText] = []
        self._role_boxes: list[tuple[CrispText, tuple[float, float, float, float]]] = []
        for idx, c in enumerate(state.characters.values()):
            col_i = 0 if idx < 6 else 1
            row_i = idx if idx < 6 else idx - 6
            x = 72 if col_i == 0 else 652
            y = start_row_y - row_i * row_step
            status = "Жив" if (c.alive and not c.exiled) else ("Изгнан" if c.exiled else "Погиб")
            line = f"• {c.name}: {c.layer1_role} / {c.layer2_role} — {status}"
            col = PALETTE["red_dim"] if c.layer2_faction == "cult" else PALETTE["ink"]
            lbl = CrispText(line, x, y, col, 12, width=556, multiline=True, max_lines=2, anchor_y="top", font_name=FONT_BOOK)
            self.role_lines.append(lbl)
            self._role_boxes.append((lbl, (x, y - row_step, x + 556, y)))

        # Лист 2: персональные эпилоги разбиты на листы по 6 карточек (2x3)
        arc_eps = compute_character_epilogues(state)
        self.arc_pages: list[list[CrispText]] = []
        self._arc_boxes: list[list[tuple[CrispText, tuple[float, float, float, float]]]] = []
        arc_step = max(72, min(110, avail_h // 3))
        for p_start in range(0, len(arc_eps), 6):
            chunk = arc_eps[p_start : p_start + 6]
            page_texts: list[CrispText] = []
            page_boxes: list[tuple[CrispText, tuple[float, float, float, float]]] = []
            for idx, line in enumerate(chunk):
                col_i = 0 if idx < 3 else 1
                row_i = idx if idx < 3 else idx - 3
                x = 72 if col_i == 0 else 652
                y = start_row_y - row_i * arc_step
                lbl = CrispText(line, x, y, PALETTE["ink"], 12, width=556, multiline=True, max_lines=3, anchor_y="top", font_name=FONT_BODY)
                page_texts.append(lbl)
                page_boxes.append((lbl, (x, y - arc_step, x + 556, y)))
            self.arc_pages.append(page_texts)
            self._arc_boxes.append(page_boxes)

        self.stamp_txt = CrispText(
            "ДЕЛО ЗАКРЫТО", SCREEN_WIDTH - 156, 98, PALETTE["red_dim"], 12,
            anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.sheet_btn = UIButton(
            72, 42, 330, 44, "Лист 2: Личные арки жителей >>",
            "toggle_sheet", bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            text_color=PALETTE["paper"], font_size=12, font_name=FONT_HEADER,
        )
        self.arcs_page_btn = UIButton(
            416, 42, 224, 44, "Арки: лист 1/2 >>",
            "next_arc_page", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            text_color=PALETTE["ink"], font_size=12, font_name=FONT_HEADER,
        )
        self.arcs_page_btn.visible = False
        self.menu_btn = UIButton(
            654, 42, 276, 44, ">>  В главное меню",
            "menu", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            border_color=PALETTE["red_dim"], font_size=13, font_name=FONT_HEADER,
        )

    def _sync_arc_btn(self) -> None:
        total = max(1, len(self.arc_pages))
        self.arcs_page_btn.visible = (self.sheet_mode == "arcs" and total > 1)
        self.arcs_page_btn.set_label(f"Арки: лист {self.arcs_page + 1}/{total} >>")

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.sheet_btn.on_mouse_motion(x, y)
        if self.arcs_page_btn.visible:
            self.arcs_page_btn.on_mouse_motion(x, y)
        self.menu_btn.on_mouse_motion(x, y)

        extras: list[tuple[CrispText, tuple[float, float, float, float]]] = [
            (self.header, (60, SCREEN_HEIGHT - 120, SCREEN_WIDTH - 60, SCREEN_HEIGHT - 84)),
            (self.desc, (100, SCREEN_HEIGHT - 210, SCREEN_WIDTH - 100, SCREEN_HEIGHT - 124)),
        ]
        if self.has_epilogue:
            ex, ey, ew, eh = self.epilogue_box
            extras.append((self.epilogue_text, (ex, ey, ex + ew, ey + eh)))
        if self.sheet_mode == "roles":
            extras.extend(self._role_boxes)
        elif self._arc_boxes and self.arcs_page < len(self._arc_boxes):
            extras.extend(self._arc_boxes[self.arcs_page])

        self.tooltip.update_from_items(
            [self.sheet_btn, self.arcs_page_btn, self.menu_btn],
            x,
            y,
            extra_texts=extras,
        )

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.sheet_btn.contains(x, y):
            if self.sheet_mode == "roles":
                self.sheet_mode = "arcs"
                self.arcs_page = 0
                self.sheet_btn.set_label("<< Лист 1: Роли и статусы")
            else:
                self.sheet_mode = "roles"
                self.sheet_btn.set_label("Лист 2: Личные арки жителей >>")
            self._sync_arc_btn()
            self.tooltip.clear()
            return
        if self.arcs_page_btn.visible and self.arcs_page_btn.contains(x, y):
            self.arcs_page = (self.arcs_page + 1) % max(1, len(self.arc_pages))
            self._sync_arc_btn()
            self.tooltip.clear()
            return
        if self.menu_btn.contains(x, y):
            self.on_return_menu()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, PALETTE["panel_dark"])

        margin = 26
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex,
                arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, SCREEN_WIDTH - margin * 2, SCREEN_HEIGHT - margin * 2),
            )
        else:
            arcade.draw_lrbt_rectangle_filled(margin, SCREEN_WIDTH - margin, margin, SCREEN_HEIGHT - margin, PALETTE["paper"])

        arcade.draw_lrbt_rectangle_outline(
            margin + 12, SCREEN_WIDTH - margin - 12,
            margin + 12, SCREEN_HEIGHT - margin - 12,
            PALETTE["ink_soft"], 1,
        )
        arcade.draw_lrbt_rectangle_filled(
            margin, SCREEN_WIDTH - margin,
            SCREEN_HEIGHT - margin - 46, SCREEN_HEIGHT - margin,
            PALETTE["paper_dark"],
        )
        arcade.draw_line(
            margin, SCREEN_HEIGHT - margin - 46,
            SCREEN_WIDTH - margin, SCREEN_HEIGHT - margin - 46,
            PALETTE["red_dim"], 2,
        )
        self.grif.draw()
        draw_star(SCREEN_WIDTH - 64, SCREEN_HEIGHT - 49, 15, PALETTE["red_dim"])

        self.header.draw()
        self.desc.draw()

        if self.has_epilogue:
            ex, ey, ew, eh = self.epilogue_box
            arcade.draw_lrbt_rectangle_filled(ex, ex + ew, ey, ey + eh, (*PALETTE["paper_dark"], 220))
            arcade.draw_lrbt_rectangle_outline(ex, ex + ew, ey, ey + eh, PALETTE["gold"], 2)
            self.epilogue_text.draw()

        self.sig.draw()

        if self.sheet_mode == "roles":
            lines = self.role_lines
        else:
            lines = self.arc_pages[self.arcs_page] if self.arc_pages else []
        for t in lines:
            t.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(self.seal_tex, arcade.XYWH(SCREEN_WIDTH - 148, 96, 106, 106))
        else:
            draw_stamp_oval(SCREEN_WIDTH - 156, 98, 92, 42, PALETTE["red_dim"])
            self.stamp_txt.draw()
        self.sheet_btn.draw()
        if self.arcs_page_btn.visible:
            self.arcs_page_btn.draw()
        self.menu_btn.draw()
        self.tooltip.draw()

