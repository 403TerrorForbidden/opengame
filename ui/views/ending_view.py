import arcade

from core.entities import GameState
from core.rules import compute_character_epilogues
from data.asset_loader import AsyncAssetLoader
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    clip_text,
    draw_stamp_oval,
    draw_star,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class EndingView(arcade.View):
    """Финальное постановление с эпилогом посёлка, двумя листами судеб (роли и пагинация арок) и сургучом."""

    ENDING_TITLES = {
        "victory_cult_destroyed_gromov_saved": (
            "ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · ЛЕЙТЕНАНТ ГРОМОВ СПАСЁН",
            "Все трое сектантов обезврежены. Тайная печь потушена вовремя — участковый Пётр Громов "
            "найден живым в погребе при мельнице. Посёлок «Заря-12» спасён без единой лишней крови.",
            PALETTE["baize"],
        ),
        "victory_cult_destroyed": (
            "ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · КУЛЬТ ЛИКВИДИРОВАН",
            "Все трое фанатиков обезврежены. Тайная печь на лесной просеке потушена. "
            "Последний рапорт Громова помог спасти совхоз «Заря-12» перед самыми морозами.",
            PALETTE["baize"],
        ),
        "victory_bloody_purge": (
            "ПОСТАНОВЛЕНИЕ: КУЛЬТ СЛОМЛЕН · НАЗНАЧЕНО СЛУЖЕБНОЕ РАЗБИРАТЕЛЬСТВО",
            "Ячейка Культа уничтожена, но бессудная стрельба в дежурке не осталась незамеченной. "
            "Районная прокуратура открыла проверку ваших методов.",
            PALETTE["red_dim"],
        ),
        "defeat_ritual_complete": (
            "ПОСТАНОВЛЕНИЕ: РИТУАЛ ЗАВЕРШЁН · СВЯЗЬ С «ЗАРЁЙ-12» ПОТЕРЯНА",
            "Печь разожгли перед первыми заморозками. Над тайгой поднялся чёрный дым, "
            "а прибывший утром патруль нашёл лишь пустые избы и тёплый каравай на столе сельсовета.",
            PALETTE["red_dim"],
        ),
        "defeat_council_shame": (
            "ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
            "Совет деревни двумя третями голосов потребовал вашего немедленного отстранения. "
            "Приказ подшит в дело, печать поставлена.",
            PALETTE["red_dim"],
        ),
        "defeat_shame_exile": (
            "ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
            "Больше двух третей жителей выступили против ваших методов.",
            PALETTE["red_dim"],
        ),
        "defeat_village_revolt": (
            "ПОСТАНОВЛЕНИЕ: БУНТ ПОСЁЛКА",
            "Разъярённая толпа взяла дежурную часть штурмом после ваших расправ.",
            PALETTE["red_dim"],
        ),
        "defeat_raid_failed": (
            "ПОСТАНОВЛЕНИЕ: НОЧНОЙ РЕЙД СОРВАН · ОБРЯД ЗАВЕРШЁН",
            "На лесной просеке группе не хватило огневой мощи и поддержки. Печь разгорелась в полную силу до рассвета.",
            PALETTE["red_dim"],
        ),
    }

    def __init__(self, state: GameState, on_return_menu, loader: AsyncAssetLoader | None = None):
        super().__init__()
        self.state = state
        self.on_return_menu = on_return_menu
        self.paper_tex = loader.get_soviet_paper_texture(SCREEN_WIDTH - 52, SCREEN_HEIGHT - 52, tone="paper") if loader else None
        self.seal_tex = loader.get_svg_wax_seal(106) if loader else None
        self.sheet_mode = "roles"  # "roles" | "arcs"
        self.arcs_page = 0

        h_str, d_str, h_col = self.ENDING_TITLES.get(
            state.ending_code or "",
            ("СМЕНА ЗАВЕРШЕНА", state.ending_summary or "Итоги расследования.", PALETTE["ink"]),
        )
        self.header = CrispText(
            h_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 102, h_col, 18,
            anchor_x="center", bold=True, font_name=FONT_POSTER,
        )
        self.desc = CrispText(
            clip_text(state.ending_summary or d_str, 240), SCREEN_WIDTH // 2, SCREEN_HEIGHT - 130, PALETTE["ink"], 13,
            anchor_x="center", anchor_y="top", align="center", multiline=True, width=1060,
            font_name=FONT_BODY,
        )

        self.grif = CrispText(
            f"ЭКЗ. № 1 · СТРОГО СЕКРЕТНО · ДЕЛО № 14/1986 · ПРОЖИТО СМЕН: {state.day}",
            48, SCREEN_HEIGHT - 46, PALETTE["red_dim"], 13,
            bold=True, font_name=FONT_HEADER,
        )

        ep_raw = getattr(state, "village_epilogue", "").strip()
        ep_short = "\n".join(ep_raw.splitlines()[:2]) if ep_raw else ""
        self.has_epilogue = bool(ep_short)
        self.epilogue_box = (72, 434, SCREEN_WIDTH - 144, 88)
        self.epilogue_text = CrispText(
            clip_text(ep_short, 240) if ep_short else "",
            92, 512, PALETTE["ink"], 13,
            width=SCREEN_WIDTH - 184, multiline=True, anchor_y="top", font_name=FONT_BOOK,
        )

        sig_y = 408 if self.has_epilogue else 512
        self.sig = CrispText(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____»____________ 1986 г.",
            SCREEN_WIDTH // 2, sig_y, PALETTE["ink_soft"], 12,
            anchor_x="center", font_name=FONT_MONO,
        )

        # Лист 1: 2 колонки ролей и статусов (6 слева, 5 справа)
        start_row_y = 382 if self.has_epilogue else 474
        row_step = 42 if self.has_epilogue else 52
        self.role_lines: list[CrispText] = []
        for idx, c in enumerate(state.characters.values()):
            col_i = 0 if idx < 6 else 1
            row_i = idx if idx < 6 else idx - 6
            x = 72 if col_i == 0 else 652
            y = start_row_y - row_i * row_step
            status = "Жив" if (c.alive and not c.exiled) else ("Изгнан" if c.exiled else "Погиб")
            line = f"• {c.name}: {c.layer1_role} / {c.layer2_role} — {status}"
            col = PALETTE["red_dim"] if c.layer2_faction == "cult" else PALETTE["ink"]
            self.role_lines.append(
                CrispText(clip_text(line, 56), x, y, col, 12, width=556, multiline=True, anchor_y="top", font_name=FONT_SANS)
            )

        # Лист 2: персональные эпилоги разбиты на 2 листа по 6 карточек (2x3, шаг 92px — ноль пересечений)
        arc_eps = compute_character_epilogues(state)
        self.arc_pages: list[list[CrispText]] = []
        arc_step = 90 if self.has_epilogue else 110
        for p_start in range(0, len(arc_eps), 6):
            chunk = arc_eps[p_start : p_start + 6]
            page_texts: list[CrispText] = []
            for idx, line in enumerate(chunk):
                col_i = 0 if idx < 3 else 1
                row_i = idx if idx < 3 else idx - 3
                x = 72 if col_i == 0 else 652
                y = start_row_y - row_i * arc_step
                page_texts.append(
                    CrispText(clip_text(line, 145), x, y, PALETTE["ink"], 12, width=556, multiline=True, anchor_y="top", font_name=FONT_BODY)
                )
            self.arc_pages.append(page_texts)

        self.stamp_txt = CrispText(
            "ДЕЛО ЗАКРЫТО", SCREEN_WIDTH - 156, 98, PALETTE["red_dim"], 12,
            anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.sheet_btn = UIButton(
            72, 42, 330, 44, "Лист 2: Личные арки жителей >>",
            "toggle_sheet", bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"],
            text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )
        self.arcs_page_btn = UIButton(
            416, 42, 224, 44, "Арки: лист 1/2 >>",
            "next_arc_page", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            text_color=PALETTE["ink"], font_size=12, font_name=FONT_SANS,
        )
        self.arcs_page_btn.visible = False
        self.menu_btn = UIButton(
            654, 42, 276, 44, ">>  В главное меню",
            "menu", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            border_color=PALETTE["red_dim"], font_size=13, font_name=FONT_SANS,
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
            return
        if self.arcs_page_btn.visible and self.arcs_page_btn.contains(x, y):
            self.arcs_page = (self.arcs_page + 1) % max(1, len(self.arc_pages))
            self._sync_arc_btn()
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
