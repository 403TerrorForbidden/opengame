import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.entities import GameState
from data.db_manager import DatabaseManager
from ui.widgets import (
    PALETTE, UIButton, FONT_HEADER, FONT_BODY, FONT_MONO,
    draw_sickle_hammer, draw_stamp_oval, draw_star, draw_wheat_ear,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class StartMenuView(arcade.View):
    """Стартовое меню: папка сельсовета, гриф «СЕКРЕТНО», штампы, красный баннер."""

    def __init__(self, flow_ctrl: GameFlowController, db: DatabaseManager, on_game_started):
        super().__init__()
        self.flow_ctrl = flow_ctrl
        self.db = db
        self.on_game_started = on_game_started

        self.banner_title = arcade.Text(
            "СЕЛЬСКИЙ СОВЕТ НАРОДНЫХ ДЕПУТАТОВ  ·  ОТДЕЛЕНИЕ МИЛИЦИИ  ·  с. «ЗАРЯ-12»",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 40,
            PALETTE["gold"], 12, anchor_x="center", anchor_y="center",
            bold=True, font_name=FONT_HEADER,
        )
        self.banner_sub = arcade.Text(
            "РАЙОННЫЙ ОТДЕЛ ВНУТРЕННИХ ДЕЛ  ·  ОСОБО СЕКРЕТНОЕ ДЕЛОПРОИЗВОДСТВО",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 66,
            (238, 220, 190), 10, anchor_x="center", anchor_y="center",
            font_name=FONT_BODY,
        )

        self.grif_lines = [
            arcade.Text("ЭКЗ. № 1", 40, SCREEN_HEIGHT - 110, PALETTE["red_dim"], 11, bold=True, font_name=FONT_HEADER),
            arcade.Text("СТРОГО СЕКРЕТНО", 40, SCREEN_HEIGHT - 132, PALETTE["red_dim"], 12, bold=True, font_name=FONT_HEADER),
            arcade.Text("ДЕЛО № __/1986", 40, SCREEN_HEIGHT - 156, PALETTE["ink_soft"], 10, bold=True, font_name=FONT_MONO),
            arcade.Text("Инв. № __ от 12.X.1986", 40, SCREEN_HEIGHT - 176, PALETTE["ink_soft"], 9, font_name=FONT_MONO),
        ]

        self.title = arcade.Text(
            "СВИДЕТЕЛИ КОЛОБКА",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 215,
            PALETTE["ink"], 28, anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.title_line = arcade.Text(
            "ДЕТЕКТИВНАЯ ХРОНИКА  ·  ОСЕНЬ 1986 ГОДА",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 250,
            PALETTE["red_dim"], 11, anchor_x="center", font_name=FONT_HEADER,
        )
        self.subtitle = arcade.Text(
            (
                "Три дня назад участковый ушёл в ночной обход лесной просеки и не вернулся. "
                "Жители шепчутся о тайном обряде «Первого Хлеба», а по ночам над тайгой клубится дым."
            ),
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 280,
            PALETTE["ink_soft"], 10, anchor_x="center", align="center",
            multiline=True, width=780, font_name=FONT_BODY,
        )
        self.epigraph = arcade.Text(
            "«Тишина в тайге обманчива. Особенно в октябре 1986-го.»",
            SCREEN_WIDTH // 2, 128, PALETTE["ink_soft"], 10,
            anchor_x="center", font_name=FONT_MONO,
        )
        self.footer = arcade.Text(
            "СОСТАВЛЕНО: ст. лейтенант __________________       УТВЕРЖДАЮ: __________________",
            SCREEN_WIDTH // 2, 92, PALETTE["ink_soft"], 9,
            anchor_x="center", font_name=FONT_MONO,
        )
        self.info_text = arcade.Text(
            "", SCREEN_WIDTH // 2, 66, PALETTE["red_dim"], 9,
            anchor_x="center", align="center", multiline=True, width=1000,
            bold=True, font_name=FONT_BODY,
        )

        btn_x = SCREEN_WIDTH // 2 - 180
        bw, bh = 360, 40
        self.buttons = [
            UIButton(btn_x, 402, bw, bh, "►  Начать новую смену", "new_game",
                     bg_color=PALETTE["paper"], hover_color=(255, 240, 210),
                     border_color=PALETTE["red_dim"]),
            UIButton(btn_x, 354, bw, bh, "►  Продолжить из дела (SQLite)", "load_game",
                     bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"]),
            UIButton(btn_x, 306, bw, bh, "►  Архив грамот и достижений", "show_ach",
                     bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"]),
            UIButton(btn_x, 258, bw, bh, "►  Покинуть кабинет", "quit",
                     bg_color=PALETTE["paper_dark"], hover_color=(215, 185, 160)),
        ]

        self.stamp_label = arcade.Text(
            "УТВЕРЖДЕНО", SCREEN_WIDTH - 160, SCREEN_HEIGHT - 260,
            PALETTE["red_dim"], 11, anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.stamp_date = arcade.Text(
            "12 / X / 1986", SCREEN_WIDTH - 160, SCREEN_HEIGHT - 282,
            PALETTE["red_dim"], 9, anchor_x="center", font_name=FONT_MONO,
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
                        "В картотеке SQLite нет сохранённого дела за подписью дежурного. "
                        "Начните новую смену — и первое же сохранение попадёт в картотеку."
                    )
            elif b.action_id == "show_ach":
                achs = self.db.get_achievements()
                if achs:
                    if len(achs) <= 3:
                        names = ", ".join(a["title"] for a in achs)
                    else:
                        names = "…, " + ", ".join(a["title"] for a in achs[-3:])
                    self.info_text.text = (
                        f"Грамоты и поощрения ({len(achs)}): {names}. "
                        f"Полный архив хранится в личном деле."
                    )
                else:
                    self.info_text.text = (
                        "Поощрений пока нет. Раскройте культ, найдите общий язык с самогонщиками — "
                        "и, может быть, сходите на сеновал."
                    )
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
            margin, margin + 16, margin, SCREEN_HEIGHT - margin,
            PALETTE["ink_soft"],
        )

        arcade.draw_lrbt_rectangle_filled(
            margin, SCREEN_WIDTH - margin,
            SCREEN_HEIGHT - margin - 82, SCREEN_HEIGHT - margin,
            PALETTE["banner_red"],
        )
        arcade.draw_line(
            margin, SCREEN_HEIGHT - margin - 82,
            SCREEN_WIDTH - margin, SCREEN_HEIGHT - margin - 82,
            PALETTE["gold"], 2,
        )
        draw_star(margin + 34, SCREEN_HEIGHT - margin - 41, 18, PALETTE["gold"])
        draw_star(SCREEN_WIDTH - margin - 34, SCREEN_HEIGHT - margin - 41, 18, PALETTE["gold"])

        self.banner_title.draw()
        self.banner_sub.draw()

        for line in self.grif_lines:
            line.draw()
        arcade.draw_line(40, SCREEN_HEIGHT - 195, 340, SCREEN_HEIGHT - 195, PALETTE["ink_soft"], 1)

        draw_sickle_hammer(SCREEN_WIDTH - 130, SCREEN_HEIGHT - 210, 70, PALETTE["red_dim"])
        draw_wheat_ear(SCREEN_WIDTH - 230, SCREEN_HEIGHT - 330, 90, PALETTE["ink_soft"])
        draw_wheat_ear(SCREEN_WIDTH - 60, SCREEN_HEIGHT - 330, 90, PALETTE["ink_soft"])

        self.title.draw()
        self.title_line.draw()
        self.subtitle.draw()
        arcade.draw_line(
            SCREEN_WIDTH // 2 - 240, SCREEN_HEIGHT - 240,
            SCREEN_WIDTH // 2 + 240, SCREEN_HEIGHT - 240,
            PALETTE["red_dim"], 2,
        )

        for b in self.buttons:
            b.draw()

        draw_stamp_oval(SCREEN_WIDTH - 160, SCREEN_HEIGHT - 272, 90, 42, PALETTE["red_dim"])
        self.stamp_label.draw()
        self.stamp_date.draw()

        self.epigraph.draw()
        arcade.draw_line(120, 112, SCREEN_WIDTH - 120, 112, PALETTE["ink_soft"], 1)
        self.footer.draw()
        self.info_text.draw()


class EndingView(arcade.View):
    """Финальное постановление с итогами расследования."""

    ENDING_TITLES = {
        "victory_cult_destroyed": (
            "ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · КУЛЬТ ЛИКВИДИРОВАН",
            "Все три сектанта обезврежены. Тайная печь в лесу потушена. Совхоз «Заря-12» спасён — "
            "по крайней мере, до следующей осени.",
            PALETTE["gold"],
        ),
        "defeat_ritual_complete": (
            "ПОСТАНОВЛЕНИЕ: РИТУАЛ ЗАВЕРШЁН · ДЕЛО ЗАКРЫТО ПО ФАКТУ",
            "Печь разожгли в ночь на солнцестояние. Утром в деревне не осталось ни одной живой души — "
            "только пепел, мука и странный запах свежего хлеба.",
            PALETTE["red_dim"],
        ),
        "defeat_council_shame": (
            "ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
            "Совет деревни двумя третями голосов потребовал вашего немедленного отстранения. "
            "Приказ подшит в дело, печать поставлена, дорога в район — открыта.",
            PALETTE["red_dim"],
        ),
        "defeat_shame_exile": (
            "ПОСТАНОВЛЕНИЕ: ИЗГНАНИЕ С ПОЗОРОМ",
            "Больше двух третей жителей восстали против ваших методов. Вас вывели за КПП под "
            "свист и улюлюканье, а вслед летело пустое ведро и чьё-то проклятие.",
            PALETTE["red_dim"],
        ),
        "defeat_village_revolt": (
            "ПОСТАНОВЛЕНИЕ: БУНТ ПОСЁЛКА",
            "Разъярённая толпа взяла дежурную часть штурмом после ваших расправ. "
            "Табельный наган не помог — как, впрочем, и всё остальное.",
            PALETTE["red_dim"],
        ),
        "defeat_time_expired": (
            "ПОСТАНОВЛЕНИЕ: ВРЕМЯ ВЫШЛО",
            "Пять суток истекли. Прибыла комиссия из района — а культисты так и остались на свободе, "
            "растворившись в тайге вместе с дымом над печью.",
            PALETTE["red_dim"],
        ),
    }

    def __init__(self, state: GameState, on_return_menu):
        super().__init__()
        self.state = state
        self.on_return_menu = on_return_menu

        h_str, d_str, h_col = self.ENDING_TITLES.get(
            state.ending_code or "",
            ("СМЕНА ЗАВЕРШЕНА", "Итоги расследования.", PALETTE["ink"]),
        )
        self.header = arcade.Text(
            h_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 96, h_col, 15,
            anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        self.desc = arcade.Text(
            d_str, SCREEN_WIDTH // 2, SCREEN_HEIGHT - 128, PALETTE["ink"], 10,
            anchor_x="center", align="center", multiline=True, width=960,
            font_name=FONT_BODY,
        )

        self.grif = arcade.Text(
            "ЭКЗ. № 1 · СТРОГО СЕКРЕТНО · ДЕЛО № __/1986",
            40, SCREEN_HEIGHT - 30, PALETTE["red_dim"], 10,
            bold=True, font_name=FONT_HEADER,
        )
        self.sig = arcade.Text(
            "УТВЕРЖДАЮ: РАЙОННЫЙ ОТДЕЛ МИЛИЦИИ        «_____»____________ 1986 г.",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 196, PALETTE["ink_soft"], 9,
            anchor_x="center", font_name=FONT_MONO,
        )

        self.role_lines: list[arcade.Text] = []
        for idx, c in enumerate(state.characters.values()):
            y = SCREEN_HEIGHT - 240 - idx * 30
            status = "Жив" if (c.alive and not c.exiled) else ("Изгнан" if c.exiled else "Погиб")
            line = f"•  {c.name:24}  │  {c.layer1_role:18}  │  {c.layer2_role:22}  │  Статус: {status}"
            col = PALETTE["red_dim"] if c.layer2_faction == "cult" else PALETTE["ink"]
            self.role_lines.append(arcade.Text(line, 120, y, col, 10, font_name=FONT_MONO))

        self.menu_btn = UIButton(
            SCREEN_WIDTH // 2 - 160, 44, 320, 44, "►  В главное меню",
            "menu", bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
            border_color=PALETTE["red_dim"],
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
        draw_star(SCREEN_WIDTH - 60, SCREEN_HEIGHT - 50, 16, PALETTE["red_dim"])

        arcade.draw_line(
            SCREEN_WIDTH // 2 - 340, SCREEN_HEIGHT - 140,
            SCREEN_WIDTH // 2 + 340, SCREEN_HEIGHT - 140,
            PALETTE["red_dim"], 2,
        )

        self.header.draw()
        self.desc.draw()
        self.sig.draw()

        for t in self.role_lines:
            t.draw()

        draw_stamp_oval(SCREEN_WIDTH - 170, 110, 95, 46, PALETTE["red_dim"])
        stamp_txt = arcade.Text(
            "МЕСТО ПЕЧАТИ",
            SCREEN_WIDTH - 170, 104, PALETTE["red_dim"], 9,
            anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        stamp_txt.draw()

        self.menu_btn.draw()