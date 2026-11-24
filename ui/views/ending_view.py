import arcade

from core.entities import GameState
from data.asset_loader import AsyncAssetLoader
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_CONDENSED,
    FONT_MONO,
    FONT_POSTER,
    FONT_SANS,
    PALETTE,
    UIButton,
    draw_stamp_oval,
    draw_star,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

class EndingView(arcade.View):
    """Финальное постановление с судьбой посёлка (эпилогом Совета) и ровными колонками судеб жителей."""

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
        self.seal_tex = loader.get_svg_wax_seal(118) if loader else None

        h_str, d_str, h_col = self.ENDING_TITLES.get(
            state.ending_code or "",
            ("СМЕНА ЗАВЕРШЕНА", state.ending_summary or "Итоги расследования.", PALETTE["ink"]),
        )
        self.header = arcade.Text(
            h_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 104, h_col, 17,
            anchor_x="center", bold=True, font_name=FONT_POSTER,
        )
        self.desc = arcade.Text(
            state.ending_summary or d_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 130, PALETTE["ink"], 12,
            anchor_x="center", anchor_y="top", align="center", multiline=True, width=1040,
            font_name=FONT_BODY,
        )

        self.grif = arcade.Text(
            f"ЭКЗ. № 1 · СТРОГО СЕКРЕТНО · ДЕЛО № 14/1986 · ПРОЖИТО СМЕН: {state.day}",
            48, SCREEN_HEIGHT - 46, PALETTE["red_dim"], 12,
            bold=True, font_name=FONT_CONDENSED,
        )

        has_epilogue = bool(getattr(state, "village_epilogue", "").strip())
        self.has_epilogue = has_epilogue
        self.epilogue_box = (86, 434, SCREEN_WIDTH - 172, 104)
        self.epilogue_text = arcade.Text(
            state.village_epilogue if has_epilogue else "",
            106, 526, PALETTE["ink"], 12,
            width=SCREEN_WIDTH - 212, multiline=True, anchor_y="top", font_name=FONT_BOOK,
        )

        sig_y = 412 if has_epilogue else SCREEN_HEIGHT - 196
        self.sig = arcade.Text(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____»____________ 1986 г.",
            SCREEN_WIDTH // 2, sig_y, PALETTE["ink_soft"], 11,
            anchor_x="center", font_name=FONT_MONO,
        )

        start_row_y = 386 if has_epilogue else SCREEN_HEIGHT - 230
        row_step = 24 if has_epilogue else 29
        self.role_lines: list[arcade.Text] = []
        for idx, c in enumerate(state.characters.values()):
            y = start_row_y - idx * row_step
            status = "Жив" if (c.alive and not c.exiled) else ("Изгнан" if c.exiled else "Погиб")
            line = f"• {c.name:<20} | {c.layer1_role:<26} | {c.layer2_role:<16} | {status}"
            col = PALETTE["red_dim"] if c.layer2_faction == "cult" else PALETTE["ink"]
            self.role_lines.append(arcade.Text(line, 92, y, col, 11, font_name=FONT_MONO))

        self.stamp_txt = arcade.Text(
            "ДЕЛО ЗАКРЫТО", SCREEN_WIDTH - 170, 108, PALETTE["red_dim"], 11,
            anchor_x="center", bold=True, font_name=FONT_CONDENSED,
        )
        self.menu_btn = UIButton(
            SCREEN_WIDTH // 2 - 165, 42, 330, 44, ">>  В главное меню",
            "menu", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            border_color=PALETTE["red_dim"], font_size=13, font_name=FONT_SANS,
        )

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.menu_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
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

        for t in self.role_lines:
            t.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(self.seal_tex, arcade.XYWH(SCREEN_WIDTH - 158, 108, 118, 118))
        else:
            draw_stamp_oval(SCREEN_WIDTH - 170, 110, 95, 44, PALETTE["red_dim"])
            self.stamp_txt.draw()
        self.menu_btn.draw()
