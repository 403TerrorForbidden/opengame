import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.entities import GameState
from data.asset_loader import AsyncAssetLoader
from data.db_manager import DatabaseManager
from ui.widgets import (
    FONT_BODY,
    FONT_CONDENSED,
    FONT_HEADER,
    FONT_MONO,
    FONT_SANS,
    PALETTE,
    UIButton,
    draw_stamp_oval,
    draw_star,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class StartMenuView(arcade.View):
    """Стартовое меню: папка сельсовета с фактурой архивной бумаги, гриф «СЕКРЕТНО», штамп МВД."""

    def __init__(
        self,
        flow_ctrl: GameFlowController,
        db: DatabaseManager,
        on_game_started,
        loader: AsyncAssetLoader | None = None,
    ):
        super().__init__()
        self.flow_ctrl = flow_ctrl
        self.db = db
        self.on_game_started = on_game_started
        self.paper_tex = loader.get_soviet_paper_texture(SCREEN_WIDTH - 52, SCREEN_HEIGHT - 52, tone="paper") if loader else None

        self.banner_title = arcade.Text(
            "СЕЛЬСКИЙ СОВЕТ НАРОДНЫХ ДЕПУТАТОВ  ·  ОТДЕЛЕНИЕ МИЛИЦИИ  ·  с. «ЗАРЯ-12»",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 44,
            PALETTE["gold"], 14, anchor_x="center", anchor_y="center",
            bold=True, font_name=FONT_CONDENSED,
        )
        self.banner_sub = arcade.Text(
            "РАЙОННЫЙ ОТДЕЛ ВНУТРЕННИХ ДЕЛ  ·  ОСОБОЕ ДЕЛОПРОИЗВОДСТВО  ·  ОКТЯБРЬ 1986",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 74,
            PALETTE["paper"], 12, anchor_x="center", anchor_y="center",
            font_name=FONT_BODY,
        )

        self.grif_lines = [
            arcade.Text("ЭКЗ. № 1", 52, SCREEN_HEIGHT - 128, PALETTE["red_dim"], 12, bold=True, font_name=FONT_HEADER),
            arcade.Text("СТРОГО СЕКРЕТНО", 52, SCREEN_HEIGHT - 152, PALETTE["red_dim"], 13, bold=True, font_name=FONT_CONDENSED),
            arcade.Text("ДЕЛО № 14/1986", 52, SCREEN_HEIGHT - 178, PALETTE["ink_soft"], 11, bold=True, font_name=FONT_MONO),
            arcade.Text("Инв. № 408 · 12.X.86", 52, SCREEN_HEIGHT - 200, PALETTE["ink_soft"], 10, font_name=FONT_MONO),
        ]

        self.title = arcade.Text(
            "СВИДЕТЕЛИ КОЛОБКА",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 158,
            PALETTE["ink"], 34, anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.title_line = arcade.Text(
            "ДЕТЕКТИВНАЯ ХРОНИКА  ·  ПОСЁЛОК «ЗАРЯ-12»",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 196,
            PALETTE["red_dim"], 13, anchor_x="center", bold=True, font_name=FONT_CONDENSED,
        )
        self.subtitle = arcade.Text(
            (
                "Три дня назад участковый лейтенант Пётр Громов ушёл в ночной обход лесной просеки и не вернулся. "
                "Дорога на райцентр размыта, а по ночам над тайгой поднимается дым."
            ),
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 222,
            PALETTE["ink"], 13, anchor_x="center", anchor_y="top", align="center",
            multiline=True, width=700, font_name=FONT_BODY,
        )
        self.epigraph = arcade.Text(
            "«Тишина в тайге обманчива. Особенно в октябре восемьдесят шестого.»",
            SCREEN_WIDTH // 2, 146, PALETTE["ink_soft"], 12,
            anchor_x="center", font_name=FONT_BODY, italic=True,
        )
        self.footer = arcade.Text(
            "СОСТАВЛЕНО: ст. лейтенант __________________       УТВЕРЖДАЮ: __________________",
            SCREEN_WIDTH // 2, 108, PALETTE["ink_soft"], 11,
            anchor_x="center", font_name=FONT_MONO,
        )
        self.info_text = arcade.Text(
            "", SCREEN_WIDTH // 2, 82, PALETTE["red_dim"], 12,
            anchor_x="center", anchor_y="top", align="center", multiline=True, width=1040,
            bold=True, font_name=FONT_BODY,
        )

        # Кнопки строго ниже подзаголовка (subtitle заканчивается ~y=432, первая кнопка верх=400)
        btn_x = SCREEN_WIDTH // 2 - 210
        bw, bh = 420, 44
        self.buttons = [
            UIButton(btn_x, 356, bw, bh, "►  Начать новую смену", "new_game",
                     bg_color=PALETTE["paper"], hover_color=(250, 238, 210),
                     border_color=PALETTE["red_dim"], font_size=13, font_name=FONT_SANS),
            UIButton(btn_x, 302, bw, bh, "►  Продолжить из дела (SQLite)", "load_game",
                     bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
                     font_size=13, font_name=FONT_SANS),
            UIButton(btn_x, 248, bw, bh, "►  Архив грамот и достижений", "show_ach",
                     bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
                     font_size=13, font_name=FONT_SANS),
            UIButton(btn_x, 194, bw, bh, "►  Покинуть кабинет", "quit",
                     bg_color=PALETTE["paper_dark"], hover_color=(215, 185, 160),
                     font_size=13, font_name=FONT_SANS),
        ]

        self.stamp_label = arcade.Text(
            "УТВЕРЖДЕНО", SCREEN_WIDTH - 156, SCREEN_HEIGHT - 154,
            PALETTE["red_dim"], 13, anchor_x="center", bold=True, font_name=FONT_CONDENSED,
        )
        self.stamp_sub = arcade.Text(
            "РОВД // ЗАРЯ-12", SCREEN_WIDTH - 156, SCREEN_HEIGHT - 174,
            PALETTE["red_dim"], 10, anchor_x="center", bold=True, font_name=FONT_MONO,
        )
        self.stamp_date = arcade.Text(
            "12 / X / 1986", SCREEN_WIDTH - 156, SCREEN_HEIGHT - 194,
            PALETTE["red_dim"], 10, anchor_x="center", font_name=FONT_MONO,
        )

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        for b in self.buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        for b in self.buttons:
            if not b.contains(x, y):
                continue
            if b.action_id == "new_game":
                state = self.flow_ctrl.start_new_game()
                self.on_game_started(state)
            elif b.action_id == "load_game":
                state = self.flow_ctrl.load_saved_game(slot_id=1)
                if state:
                    self.on_game_started(state)
                else:
                    self.info_text.text = (
                        "В картотеке SQLite нет сохранённого дела. Начните новую смену — и запись появится в архиве."
                    )
            elif b.action_id == "show_ach":
                achs = self.db.get_achievements()
                if achs:
                    names = ", ".join(a["title"] for a in achs[:3])
                    self.info_text.text = f"Грамоты и поощрения ({len(achs)}): {names}."
                else:
                    self.info_text.text = "Поощрений пока нет. Раскройте культ, завоюйте доверие жителей — и загляните на сеновал."
            elif b.action_id == "quit":
                arcade.exit()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, PALETTE["panel_dark"])

        margin = 26
        arcade.draw_lrbt_rectangle_filled(
            margin + 4, SCREEN_WIDTH - margin + 4,
            margin - 4, SCREEN_HEIGHT - margin - 4,
            (*PALETTE["shadow"], 220),
        )
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex,
                arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, SCREEN_WIDTH - margin * 2, SCREEN_HEIGHT - margin * 2),
            )
        else:
            arcade.draw_lrbt_rectangle_filled(
                margin, SCREEN_WIDTH - margin,
                margin, SCREEN_HEIGHT - margin,
                PALETTE["paper"],
            )

        arcade.draw_lrbt_rectangle_outline(
            margin + 12, SCREEN_WIDTH - margin - 12,
            margin + 12, SCREEN_HEIGHT - margin - 12,
            PALETTE["ink_soft"], 1,
        )
        arcade.draw_lrbt_rectangle_filled(
            margin, margin + 14, margin, SCREEN_HEIGHT - margin,
            PALETTE["ink_soft"],
        )

        arcade.draw_lrbt_rectangle_filled(
            margin, SCREEN_WIDTH - margin,
            SCREEN_HEIGHT - margin - 84, SCREEN_HEIGHT - margin,
            PALETTE["banner_red"],
        )
        arcade.draw_line(
            margin, SCREEN_HEIGHT - margin - 84,
            SCREEN_WIDTH - margin, SCREEN_HEIGHT - margin - 84,
            PALETTE["gold"], 2,
        )
        draw_star(margin + 40, SCREEN_HEIGHT - margin - 42, 16, PALETTE["gold"])
        draw_star(SCREEN_WIDTH - margin - 40, SCREEN_HEIGHT - margin - 42, 16, PALETTE["gold"])

        self.banner_title.draw()
        self.banner_sub.draw()

        for line in self.grif_lines:
            line.draw()
        arcade.draw_line(52, SCREEN_HEIGHT - 214, 290, SCREEN_HEIGHT - 214, PALETTE["ink_soft"], 1)

        self.title.draw()
        self.title_line.draw()
        arcade.draw_line(
            SCREEN_WIDTH // 2 - 260, SCREEN_HEIGHT - 208,
            SCREEN_WIDTH // 2 + 260, SCREEN_HEIGHT - 208,
            PALETTE["red_dim"], 2,
        )
        self.subtitle.draw()

        for b in self.buttons:
            b.draw()

        draw_stamp_oval(SCREEN_WIDTH - 156, SCREEN_HEIGHT - 170, 102, 46, PALETTE["red_dim"])
        self.stamp_label.draw()
        self.stamp_sub.draw()
        self.stamp_date.draw()

        self.epigraph.draw()
        arcade.draw_line(120, 128, SCREEN_WIDTH - 120, 128, PALETTE["ink_soft"], 1)
        self.footer.draw()
        self.info_text.draw()


class EndingView(arcade.View):
    """Финальное постановление с ровными моноширинными колонками и судьбами персонажей."""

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
    }

    def __init__(self, state: GameState, on_return_menu, loader: AsyncAssetLoader | None = None):
        super().__init__()
        self.state = state
        self.on_return_menu = on_return_menu
        self.paper_tex = loader.get_soviet_paper_texture(SCREEN_WIDTH - 52, SCREEN_HEIGHT - 52, tone="paper") if loader else None

        h_str, d_str, h_col = self.ENDING_TITLES.get(
            state.ending_code or "",
            ("СМЕНА ЗАВЕРШЕНА", state.ending_summary or "Итоги расследования.", PALETTE["ink"]),
        )
        self.header = arcade.Text(
            h_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 96, h_col, 17,
            anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.desc = arcade.Text(
            state.ending_summary or d_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 126, PALETTE["ink"], 13,
            anchor_x="center", anchor_y="top", align="center", multiline=True, width=1000,
            font_name=FONT_BODY,
        )

        self.grif = arcade.Text(
            f"ЭКЗ. № 1 · СТРОГО СЕКРЕТНО · ДЕЛО № 14/1986 · ПРОЖИТО СМЕН: {state.day}",
            48, SCREEN_HEIGHT - 46, PALETTE["red_dim"], 12,
            bold=True, font_name=FONT_CONDENSED,
        )
        self.sig = arcade.Text(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____»____________ 1986 г.",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 196, PALETTE["ink_soft"], 11,
            anchor_x="center", font_name=FONT_MONO,
        )

        self.role_lines: list[arcade.Text] = []
        for idx, c in enumerate(state.characters.values()):
            y = SCREEN_HEIGHT - 234 - idx * 30
            status = "Жив" if (c.alive and not c.exiled) else ("Изгнан" if c.exiled else "Погиб")
            line = f"• {c.name:<22} │ {c.layer1_role:<21} │ {c.layer2_role:<18} │ {status}"
            col = PALETTE["red_dim"] if c.layer2_faction == "cult" else PALETTE["ink"]
            self.role_lines.append(arcade.Text(line, 110, y, col, 11, font_name=FONT_MONO))

        self.stamp_txt = arcade.Text(
            "ДЕЛО ЗАКРЫТО", SCREEN_WIDTH - 170, 108, PALETTE["red_dim"], 11,
            anchor_x="center", bold=True, font_name=FONT_CONDENSED,
        )
        self.menu_btn = UIButton(
            SCREEN_WIDTH // 2 - 165, 42, 330, 44, "►  В главное меню",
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
        self.sig.draw()

        for t in self.role_lines:
            t.draw()

        draw_stamp_oval(SCREEN_WIDTH - 170, 110, 95, 44, PALETTE["red_dim"])
        self.stamp_txt.draw()
        self.menu_btn.draw()
