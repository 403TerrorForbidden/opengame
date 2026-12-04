import arcade

from core.entities import GameState
from core.rules import compute_character_epilogues
from core.rules.endings import get_ending_definition, get_ending_image_candidates
from ui.texture_loader import TextureLoader
from data.config_loader import get_game_config, get_ui_layout_section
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


class EndingView(arcade.View):
    """Финальное постановление с архивной фотографией финала, эпилогом посёлка, двумя листами судеб и сургучом."""

    def __init__(self, state: GameState, on_return_menu, loader: TextureLoader | None = None):
        super().__init__()
        self.state = state
        self.on_return_menu = on_return_menu
        self.loader = loader  # нужен для подхвата фоновых текстур в on_draw

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("ending")
        self.margin = int(lay.get("margin", 26))
        h_pos = lay.get("header_pos", [self.screen_w // 2, self.screen_h - 102])
        d_pos = lay.get("desc_pos", [482, self.screen_h - 130])
        g_pos = lay.get("grif_pos", [48, self.screen_h - 46])
        pf = lay.get("photo_frame", [918, 408, 306, 194])
        se_pos = lay.get("seal_pos", [self.screen_w - 148, 96])
        sh_btn = lay.get("sheet_btn", [72, 42, 330, 44])
        ap_btn = lay.get("arcs_page_btn", [416, 42, 224, 44])
        mn_btn = lay.get("menu_btn", [654, 42, 276, 44])

        self.photo_frame = (int(pf[0]), int(pf[1]), int(pf[2]), int(pf[3]))
        self.seal_pos = (int(se_pos[0]), int(se_pos[1]))

        # Бумага только из кэша; если не готова — фоновым рендером (без фриза перехода).
        self._paper_size = (self.screen_w - self.margin * 2, self.screen_h - self.margin * 2)
        self.paper_tex = (
            loader.get_cached_soviet_paper_texture(*self._paper_size, tone="paper")
            if loader
            else None
        )
        if loader and self.paper_tex is None:
            loader.request_soviet_paper_texture(*self._paper_size, tone="paper")
        self.seal_tex = loader.get_svg_wax_seal(106) if loader else None
        self.ending_tex = resolve_ending_texture(loader, state.ending_code)
        self.sheet_mode = "roles"  # "roles" | "arcs"
        self.arcs_page = 0
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)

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

        pf_x, pf_y, pf_w, pf_h = self.photo_frame
        left_col_right = max(480, pf_x - 22)
        left_col_w = max(360, left_col_right - 72)

        self.header = CrispText(
            h_str,
            int(h_pos[0]),
            int(h_pos[1]),
            h_col,
            18,
            width=max(500, self.screen_w - 140),
            anchor_x="center",
            bold=True,
            font_name=FONT_POSTER,
        )
        self.desc = CrispText(
            state.ending_summary or d_str,
            int(d_pos[0]),
            int(d_pos[1]),
            PALETTE["ink"],
            13,
            anchor_x="center",
            anchor_y="top",
            align="center",
            multiline=True,
            width=left_col_w,
            max_lines=4,
            font_name=FONT_BODY,
        )

        self.grif = CrispText(
            f"ЭКЗ. № 1 · СТРОГО СЕКРЕТНО · ДЕЛО № 14/1986 · ПРОЖИТО СМЕН: {state.day}",
            int(g_pos[0]),
            int(g_pos[1]),
            PALETTE["red_dim"],
            13,
            width=max(500, self.screen_w - 180),
            bold=True,
            font_name=FONT_HEADER,
        )

        self.photo_caption = CrispText(
            cap_str,
            pf_x + pf_w // 2,
            pf_y + 12,
            PALETTE["ink_soft"],
            10,
            width=max(120, pf_w - 16),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.photo_placeholder = CrispText(
            "ФОТО НЕ ПРИЛОЖЕНО\n(dev_tools/ending_image_editor.py)",
            pf_x + pf_w // 2,
            pf_y + pf_h // 2 + 8,
            PALETTE["ink_soft"],
            11,
            width=max(120, pf_w - 24),
            anchor_x="center",
            anchor_y="center",
            align="center",
            multiline=True,
            max_lines=3,
            font_name=FONT_MONO,
        )

        desc_bottom = int(d_pos[1]) - self.desc.measure_rendered_height()
        ep_raw = getattr(state, "village_epilogue", "").strip()
        self.has_epilogue = bool(ep_raw)
        self.epilogue_text = CrispText(
            ep_raw,
            88,
            max(396, round(desc_bottom - 18)),
            PALETTE["ink"],
            13,
            width=max(320, left_col_w - 32),
            multiline=True,
            max_lines=3,
            anchor_y="top",
            font_name=FONT_BOOK,
        )
        if self.has_epilogue:
            ep_h = self.epilogue_text.measure_rendered_height() + 18
            ep_top = round(desc_bottom - 10)
            ep_bottom = ep_top - ep_h
            self.epilogue_box = (72, ep_bottom, left_col_w, ep_h)
            self.epilogue_text.y = ep_top - 8
            sig_y = min(ep_bottom - 20, pf_y - 20)
        else:
            self.epilogue_box = (72, 434, left_col_w, 0)
            sig_y = min(round(desc_bottom - 24), pf_y - 20)

        self.sig = CrispText(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____»____________ 1986 г.",
            self.screen_w // 2,
            sig_y,
            PALETTE["ink_soft"],
            12,
            anchor_x="center",
            font_name=FONT_MONO,
        )

        start_row_y = min(366, sig_y - 24)
        avail_h = max(160, start_row_y - 98)
        row_step = max(30, min(48, avail_h // 6))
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
            lbl = CrispText(
                line,
                x,
                y,
                col,
                12,
                width=556,
                multiline=True,
                max_lines=2,
                anchor_y="top",
                font_name=FONT_BOOK,
            )
            self.role_lines.append(lbl)
            self._role_boxes.append((lbl, (x, y - row_step, x + 556, y)))

        arc_eps = compute_character_epilogues(state)
        self.arc_pages: list[list[CrispText]] = []
        self._arc_boxes: list[list[tuple[CrispText, tuple[float, float, float, float]]]] = []
        arc_step = max(68, min(100, avail_h // 3))
        for p_start in range(0, len(arc_eps), 6):
            chunk = arc_eps[p_start : p_start + 6]
            page_texts: list[CrispText] = []
            page_boxes: list[tuple[CrispText, tuple[float, float, float, float]]] = []
            for idx, line in enumerate(chunk):
                col_i = 0 if idx < 3 else 1
                row_i = idx if idx < 3 else idx - 3
                x = 72 if col_i == 0 else 652
                y = start_row_y - row_i * arc_step
                lbl = CrispText(
                    line,
                    x,
                    y,
                    PALETTE["ink"],
                    12,
                    width=556,
                    multiline=True,
                    max_lines=3,
                    anchor_y="top",
                    font_name=FONT_BODY,
                )
                page_texts.append(lbl)
                page_boxes.append((lbl, (x, y - arc_step, x + 556, y)))
            self.arc_pages.append(page_texts)
            self._arc_boxes.append(page_boxes)

        self.stamp_txt = CrispText(
            "ДЕЛО ЗАКРЫТО",
            self.seal_pos[0] - 8,
            self.seal_pos[1],
            PALETTE["red_dim"],
            12,
            anchor_x="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.sheet_btn = UIButton(
            int(sh_btn[0]),
            int(sh_btn[1]),
            int(sh_btn[2]),
            int(sh_btn[3]),
            "Лист 2: Личные арки жителей >>",
            "toggle_sheet",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.arcs_page_btn = UIButton(
            int(ap_btn[0]),
            int(ap_btn[1]),
            int(ap_btn[2]),
            int(ap_btn[3]),
            "Арки: лист 1/2 >>",
            "next_arc_page",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            text_color=PALETTE["ink"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.arcs_page_btn.visible = False
        self.menu_btn = UIButton(
            int(mn_btn[0]),
            int(mn_btn[1]),
            int(mn_btn[2]),
            int(mn_btn[3]),
            ">>  В главное меню",
            "menu",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            border_color=PALETTE["red_dim"],
            font_size=13,
            font_name=FONT_HEADER,
        )

    def _sync_arc_btn(self) -> None:
        total = max(1, len(self.arc_pages))
        self.arcs_page_btn.visible = self.sheet_mode == "arcs" and total > 1
        self.arcs_page_btn.set_label(f"Арки: лист {self.arcs_page + 1}/{total} >>")

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.sheet_btn.on_mouse_motion(x, y)
        if self.arcs_page_btn.visible:
            self.arcs_page_btn.on_mouse_motion(x, y)
        self.menu_btn.on_mouse_motion(x, y)

        pf_x, pf_y, pf_w, pf_h = self.photo_frame
        extras: list[tuple[CrispText, tuple[float, float, float, float]]] = [
            (self.header, (60, self.screen_h - 120, self.screen_w - 60, self.screen_h - 84)),
            (self.desc, (72, max(pf_y, self.screen_h - 210), pf_x - 16, self.screen_h - 124)),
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

    def _draw_photo_frame(self) -> None:
        pf_x, pf_y, pf_w, pf_h = self.photo_frame
        arcade.draw_lrbt_rectangle_filled(
            pf_x + 4, pf_x + pf_w + 4, pf_y - 4, pf_y + pf_h - 4, (*PALETTE["shadow"], 120)
        )
        arcade.draw_lrbt_rectangle_filled(
            pf_x, pf_x + pf_w, pf_y, pf_y + pf_h, PALETTE["paper_dark"]
        )
        arcade.draw_lrbt_rectangle_outline(
            pf_x, pf_x + pf_w, pf_y, pf_y + pf_h, PALETTE["ink_soft"], 2
        )

        img_x = pf_x + 8
        img_y = pf_y + 26
        img_w = max(40, pf_w - 16)
        img_h = max(40, pf_h - 34)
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
            # Фоновый рендер бумаги мог завершиться — подхватываем без генерации в кадре.
            self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                *self._paper_size, tone="paper"
            )
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"])

        margin = self.margin
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex,
                arcade.XYWH(
                    self.screen_w // 2,
                    self.screen_h // 2,
                    self.screen_w - margin * 2,
                    self.screen_h - margin * 2,
                ),
            )
        else:
            arcade.draw_lrbt_rectangle_filled(
                margin, self.screen_w - margin, margin, self.screen_h - margin, PALETTE["paper"]
            )

        arcade.draw_lrbt_rectangle_outline(
            margin + 12,
            self.screen_w - margin - 12,
            margin + 12,
            self.screen_h - margin - 12,
            PALETTE["ink_soft"],
            1,
        )
        arcade.draw_lrbt_rectangle_filled(
            margin,
            self.screen_w - margin,
            self.screen_h - margin - 46,
            self.screen_h - margin,
            PALETTE["paper_dark"],
        )
        arcade.draw_line(
            margin,
            self.screen_h - margin - 46,
            self.screen_w - margin,
            self.screen_h - margin - 46,
            PALETTE["red_dim"],
            2,
        )
        self.grif.draw()
        draw_star(self.screen_w - 64, self.screen_h - 49, 15, PALETTE["red_dim"])

        self.header.draw()
        self.desc.draw()

        if self.has_epilogue:
            ex, ey, ew, eh = self.epilogue_box
            arcade.draw_lrbt_rectangle_filled(
                ex, ex + ew, ey, ey + eh, (*PALETTE["paper_dark"], 220)
            )
            arcade.draw_lrbt_rectangle_outline(ex, ex + ew, ey, ey + eh, PALETTE["gold"], 2)
            self.epilogue_text.draw()

        self._draw_photo_frame()
        self.sig.draw()

        if self.sheet_mode == "roles":
            lines = self.role_lines
        else:
            lines = self.arc_pages[self.arcs_page] if self.arc_pages else []
        for t in lines:
            t.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(
                self.seal_tex, arcade.XYWH(self.seal_pos[0], self.seal_pos[1], 106, 106)
            )
        else:
            draw_stamp_oval(self.seal_pos[0] - 8, self.seal_pos[1], 92, 42, PALETTE["red_dim"])
            self.stamp_txt.draw()
        self.sheet_btn.draw()
        if self.arcs_page_btn.visible:
            self.arcs_page_btn.draw()
        self.menu_btn.draw()
        self.tooltip.draw()
