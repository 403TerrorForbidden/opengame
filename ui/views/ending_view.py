"""Финальное постановление: архивный лист с фотодокументом, эпилогом, двумя листами судеб и сургучом."""

from __future__ import annotations

import arcade

from core.entities import GameState
from core.rules import compute_character_epilogues
from core.rules.endings import get_ending_definition, get_ending_image_candidates
from data.config_loader import get_game_config, get_ui_layout_section
from ui.layout import Rect, split_h
from ui.texture_loader import TextureLoader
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


def resolve_ending_texture(loader: TextureLoader | None, ending_code: str | None):
    """Ищет первую доступную кастомную или запасную текстуру концовки через TextureLoader."""
    if loader is None:
        return None
    for rel_path in get_ending_image_candidates(ending_code):
        tex = loader.get_texture(rel_path)
        if tex is not None:
            return tex
    return None


def _measure_h(txt: CrispText) -> float:
    exact = getattr(txt, "measure_rendered_height_exact", None)
    if callable(exact):
        try:
            return float(exact())
        except Exception:
            pass
    return float(txt.measure_rendered_height())


class EndingView(arcade.View):
    """Спокойное итоговое постановление с чёткой иерархией и аккуратной карточкой ролей/арок."""

    def __init__(self, state: GameState, on_return_menu, loader: TextureLoader | None = None):
        super().__init__()
        self.state = state
        self.on_return_menu = on_return_menu
        self.loader = loader

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("ending")
        self.margin = int(lay.get("margin", 28))

        m = self.margin
        w, h = self.screen_w, self.screen_h
        inner = Rect(m + 36, m + 74, w - (m + 36) * 2, h - m * 2 - 126)

        # Фотодокумент справа, текстовая шапка слева
        pf_w = min(320, max(240, int(inner.w * 0.28)))
        pf_h = 200
        pf_x = round(inner.right - pf_w)
        pf_y = round(inner.top - pf_h - 10)
        self.photo_frame = (pf_x, pf_y, pf_w, pf_h)

        left_col_w = max(360, round(pf_x - inner.x - 32))
        self._left_x = round(inner.x)
        self._inner_right = round(inner.right)
        self._inner_bottom = round(inner.y)
        self.seal_pos = (w - m - 118, m + 72)

        self._paper_size = (w - m * 2, h - m * 2)
        self.paper_tex = (
            loader.get_cached_soviet_paper_texture(*self._paper_size, tone="paper")
            if loader
            else None
        )
        if loader and self.paper_tex is None:
            loader.request_soviet_paper_texture(*self._paper_size, tone="paper")
        self.seal_tex = loader.get_svg_wax_seal(102) if loader else None
        self.ending_tex = resolve_ending_texture(loader, state.ending_code)
        self.sheet_mode = "roles"  # "roles" | "arcs"
        self.arcs_page = 0
        self.tooltip = HoverTooltip(w, h)

        defn = get_ending_definition(state.ending_code)
        if defn is not None:
            h_str = defn.title
            d_str = defn.default_summary
            h_col = PALETTE.get(defn.accent_key, PALETTE["ink"])
            cap_str = defn.image_caption
        else:
            h_str = "СМЕНА ЗАВЕРШЕНА"
            d_str = state.ending_summary or "Итоги расследования."
            h_col = PALETTE["ink"]
            cap_str = "ФОТОДОКУМЕНТ К ДЕЛУ № 14/86"

        self.grif = CrispText(
            f"ЭКЗЕМПЛЯР № 1  ·  СЕКРЕТНО  ·  ДЕЛО № 14/1986  ·  ПРОЖИТО СМЕН: {state.day}",
            m + 22,
            h - m - 24,
            PALETTE["red_dim"],
            12,
            width=max(420, w - m * 2 - 110),
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

        self.header = CrispText(
            h_str,
            self._left_x,
            round(inner.top - 12),
            h_col,
            20,
            width=left_col_w,
            anchor_x="left",
            anchor_y="top",
            bold=True,
            font_name=FONT_POSTER,
        )
        hdr_h = _measure_h(self.header)
        desc_y = round(self.header.y - hdr_h - 10)
        self.desc = CrispText(
            state.ending_summary or d_str,
            self._left_x,
            desc_y,
            PALETTE["ink"],
            13,
            anchor_x="left",
            anchor_y="top",
            align="left",
            multiline=True,
            width=left_col_w,
            max_lines=4,
            font_name=FONT_BODY,
        )

        desc_bottom = desc_y - _measure_h(self.desc)
        ep_raw = getattr(state, "village_epilogue", "").strip()
        self.has_epilogue = bool(ep_raw)
        self.epilogue_text = CrispText(
            ep_raw,
            self._left_x + 16,
            round(desc_bottom - 22),
            PALETTE["ink"],
            13,
            width=max(300, left_col_w - 32),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BOOK,
        )
        if self.has_epilogue:
            ep_h = round(_measure_h(self.epilogue_text) + 22)
            ep_top = round(desc_bottom - 12)
            ep_bottom = ep_top - ep_h
            self.epilogue_box = (self._left_x, ep_bottom, left_col_w, ep_h)
            self.epilogue_text.y = ep_top - 10
            sig_y = min(ep_bottom - 22, pf_y - 20)
        else:
            self.epilogue_box = (self._left_x, round(desc_bottom - 10), left_col_w, 0)
            sig_y = min(round(desc_bottom - 26), pf_y - 20)

        self._divider_y = round(sig_y - 16)
        self.sig = CrispText(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____» ____________ 1986 г.",
            self._left_x,
            sig_y,
            PALETTE["ink_soft"],
            11,
            width=max(360, round(inner.w)),
            anchor_y="center",
            font_name=FONT_MONO,
        )

        self.photo_caption = CrispText(
            cap_str,
            pf_x + pf_w // 2,
            pf_y + 13,
            PALETTE["ink_soft"],
            11,
            width=max(120, pf_w - 16),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.photo_placeholder = CrispText(
            "ФОТО НЕ ПРИЛОЖЕНО",
            pf_x + pf_w // 2,
            pf_y + pf_h // 2 + 10,
            PALETTE["ink_soft"],
            11,
            width=max(120, pf_w - 24),
            anchor_x="center",
            anchor_y="center",
            align="center",
            multiline=True,
            max_lines=2,
            font_name=FONT_MONO,
        )

        # Две колонки для ролей и личных арок
        table_top = self._divider_y - 14
        avail_h = max(140, table_top - (m + 82))
        cols = split_h(Rect(self._left_x, m + 82, inner.w - 138, avail_h), [-1, -1], gap=28)
        col0_x, col1_x = round(cols[0].x), round(cols[1].x)
        col_w = max(240, round(cols[0].w))

        row_step = max(32, min(46, int(avail_h // 6)))
        self.role_lines: list[CrispText] = []
        self._role_boxes: list[tuple[CrispText, tuple[float, float, float, float]]] = []
        for idx, c in enumerate(state.characters.values()):
            col_i = 0 if idx < 6 else 1
            row_i = idx if idx < 6 else idx - 6
            rx = col0_x if col_i == 0 else col1_x
            ry = table_top - row_i * row_step
            status = "Жив" if (c.alive and not c.exiled) else ("Изгнан" if c.exiled else "Погиб")
            line = f"{c.name}  —  {c.layer1_role} / {c.layer2_role}  ({status})"
            col = PALETTE["red_dim"] if c.layer2_faction == "cult" else PALETTE["ink"]
            lbl = CrispText(
                line,
                rx,
                ry,
                col,
                12,
                width=col_w,
                multiline=True,
                max_lines=2,
                anchor_y="top",
                font_name=FONT_BOOK,
            )
            self.role_lines.append(lbl)
            self._role_boxes.append((lbl, (rx, ry - row_step, rx + col_w, ry)))

        arc_eps = compute_character_epilogues(state)
        self.arc_pages: list[list[CrispText]] = []
        self._arc_boxes: list[list[tuple[CrispText, tuple[float, float, float, float]]]] = []
        arc_step = max(68, min(96, int(avail_h // 3)))
        for p_start in range(0, len(arc_eps), 6):
            chunk = arc_eps[p_start : p_start + 6]
            page_texts: list[CrispText] = []
            page_boxes: list[tuple[CrispText, tuple[float, float, float, float]]] = []
            for idx, line in enumerate(chunk):
                col_i = 0 if idx < 3 else 1
                row_i = idx if idx < 3 else idx - 3
                rx = col0_x if col_i == 0 else col1_x
                ry = table_top - row_i * arc_step
                lbl = CrispText(
                    line,
                    rx,
                    ry,
                    PALETTE["ink"],
                    12,
                    width=col_w,
                    multiline=True,
                    max_lines=3,
                    anchor_y="top",
                    font_name=FONT_BODY,
                )
                page_texts.append(lbl)
                page_boxes.append((lbl, (rx, ry - arc_step, rx + col_w, ry)))
            self.arc_pages.append(page_texts)
            self._arc_boxes.append(page_boxes)

        self.stamp_txt = CrispText(
            "ДЕЛО ЗАКРЫТО",
            self.seal_pos[0] - 8,
            self.seal_pos[1],
            PALETTE["red_dim"],
            11,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )

        btn_y = m + 18
        self.sheet_btn = UIButton(
            self._left_x,
            btn_y,
            290,
            40,
            "Лист 2: Личные арки",
            "toggle_sheet",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            border_color=PALETTE["gold"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.arcs_page_btn = UIButton(
            self._left_x + 306,
            btn_y,
            196,
            40,
            "Арки: страница 1 из 2",
            "next_arc_page",
            bg_color=PALETTE["paper_soft"],
            hover_color=PALETTE["paper"],
            border_color=PALETTE["folder_dark"],
            text_color=PALETTE["ink"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.arcs_page_btn.visible = False
        self.menu_btn = UIButton(
            self._left_x + 518,
            btn_y,
            240,
            40,
            "В главное меню",
            "menu",
            bg_color=PALETTE["paper_aged"],
            hover_color=PALETTE["paper_soft"],
            border_color=PALETTE["red_dim"],
            text_color=PALETTE["ink"],
            font_size=13,
            font_name=FONT_HEADER,
        )

    def _sync_arc_btn(self) -> None:
        total = max(1, len(self.arc_pages))
        self.arcs_page_btn.visible = self.sheet_mode == "arcs" and total > 1
        self.arcs_page_btn.set_label(f"Арки: страница {self.arcs_page + 1} из {total}")

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.sheet_btn.on_mouse_motion(x, y)
        if self.arcs_page_btn.visible:
            self.arcs_page_btn.on_mouse_motion(x, y)
        self.menu_btn.on_mouse_motion(x, y)

        pf_x, pf_y, pf_w, pf_h = self.photo_frame
        extras: list[tuple[CrispText, tuple[float, float, float, float]]] = [
            (self.header, (self._left_x, self.header.y - 40, pf_x - 16, self.header.y + 4)),
            (self.desc, (self._left_x, max(pf_y, self.desc.y - 96), pf_x - 16, self.desc.y + 4)),
            (self.photo_caption, (pf_x, pf_y, pf_x + pf_w, pf_y + pf_h)),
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
                self.sheet_btn.set_label("Лист 1: Роли и статусы")
            else:
                self.sheet_mode = "roles"
                self.sheet_btn.set_label("Лист 2: Личные арки")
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

    def _draw_photo_frame(self) -> None:
        pf_x, pf_y, pf_w, pf_h = self.photo_frame
        arcade.draw_lrbt_rectangle_filled(
            pf_x + 4, pf_x + pf_w + 4, pf_y - 4, pf_y + pf_h - 4, (*PALETTE["shadow"], 110)
        )
        arcade.draw_lrbt_rectangle_filled(
            pf_x, pf_x + pf_w, pf_y, pf_y + pf_h, PALETTE["photo_frame"]
        )
        arcade.draw_lrbt_rectangle_outline(
            pf_x, pf_x + pf_w, pf_y, pf_y + pf_h, PALETTE["photo_border"], 1
        )

        img_x = pf_x + 8
        img_y = pf_y + 28
        img_w = max(40, pf_w - 16)
        img_h = max(40, pf_h - 36)
        arcade.draw_lrbt_rectangle_filled(img_x, img_x + img_w, img_y, img_y + img_h, (24, 21, 18))
        if self.ending_tex is not None:
            tw = max(1, getattr(self.ending_tex, "width", img_w))
            th = max(1, getattr(self.ending_tex, "height", img_h))
            scale = min(img_w / tw, img_h / th)
            dw = max(10, tw * scale)
            dh = max(10, th * scale)
            arcade.draw_texture_rect(
                self.ending_tex,
                arcade.XYWH(img_x + img_w / 2, img_y + img_h / 2, dw, dh),
            )
        else:
            self.photo_placeholder.draw()
        arcade.draw_lrbt_rectangle_outline(
            img_x, img_x + img_w, img_y, img_y + img_h, PALETTE["folder_dark"], 1
        )
        self.photo_caption.draw()

    def on_draw(self) -> None:
        self.clear()
        if self.paper_tex is None and self.loader is not None:
            self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                *self._paper_size, tone="paper"
            )
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"])

        m = self.margin
        w, h = self.screen_w, self.screen_h
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex, arcade.XYWH(w // 2, h // 2, w - m * 2, h - m * 2)
            )
        else:
            arcade.draw_lrbt_rectangle_filled(m, w - m, m, h - m, PALETTE["paper"])

        arcade.draw_lrbt_rectangle_outline(
            m + 14, w - m - 14, m + 14, h - m - 14, PALETTE["paper_rule"], 1
        )
        arcade.draw_lrbt_rectangle_filled(
            m, w - m, h - m - 48, h - m, PALETTE["paper_dark"]
        )
        arcade.draw_line(m, h - m - 48, w - m, h - m - 48, PALETTE["red_dim"], 2)
        self.grif.draw()
        draw_star(w - m - 36, h - m - 24, 13, PALETTE["red_dim"])

        self.header.draw()
        self.desc.draw()

        if self.has_epilogue:
            ex, ey, ew, eh = self.epilogue_box
            arcade.draw_lrbt_rectangle_filled(
                ex, ex + ew, ey, ey + eh, (*PALETTE["paper_soft"], 235)
            )
            arcade.draw_lrbt_rectangle_outline(ex, ex + ew, ey, ey + eh, PALETTE["gold"], 1)
            arcade.draw_lrbt_rectangle_filled(ex, ex + 4, ey, ey + eh, PALETTE["gold"])
            self.epilogue_text.draw()

        self._draw_photo_frame()
        self.sig.draw()
        arcade.draw_line(self._left_x, self._divider_y, self._inner_right, self._divider_y, PALETTE["paper_rule"], 1)

        if self.sheet_mode == "roles":
            lines = self.role_lines
        else:
            lines = self.arc_pages[self.arcs_page] if self.arc_pages else []
        for t in lines:
            t.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(
                self.seal_tex, arcade.XYWH(self.seal_pos[0], self.seal_pos[1], 102, 102)
            )
        else:
            draw_stamp_oval(self.seal_pos[0] - 8, self.seal_pos[1], 92, 42, PALETTE["red_dim"])
            self.stamp_txt.draw()

        self.sheet_btn.draw()
        if self.arcs_page_btn.visible:
            self.arcs_page_btn.draw()
        self.menu_btn.draw()
        self.tooltip.draw()
