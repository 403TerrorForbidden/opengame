import arcade
from controllers.game_flow_ctrl import GameFlowController
from core.entities import GameState
from data.asset_loader import AsyncAssetLoader
from data.db_manager import DatabaseManager
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_CONDENSED,
    FONT_HAND,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    FONT_SANS,
    PALETTE,
    UIButton,
    draw_dossier_panel,
    draw_stamp_oval,
    draw_star,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class StartMenuView(arcade.View):
    """Стартовое меню: архивная обложка дела № 14/86 с советской типографикой и векторной символикой."""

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
        self.emblem_tex = loader.get_svg_soviet_emblem(76) if loader else None
        self.seal_tex = loader.get_svg_wax_seal(132) if loader else None
        self.divider_tex = loader.get_svg_divider(560, 22) if loader else None
        self.show_brief = False

        self.banner_title = arcade.Text(
            "СЕЛЬСКИЙ СОВЕТ НАРОДНЫХ ДЕПУТАТОВ  ·  ОТДЕЛЕНИЕ МИЛИЦИИ  ·  с. «ЗАРЯ-12»",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 48,
            PALETTE["gold"], 14, anchor_x="center", anchor_y="center",
            bold=True, font_name=FONT_CONDENSED,
        )
        self.banner_sub = arcade.Text(
            "РАЙОННЫЙ ОТДЕЛ ВНУТРЕННИХ ДЕЛ  ·  ОСОБОЕ ДЕЛОПРОИЗВОДСТВО  ·  ОКТЯБРЬ 1986",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 78,
            PALETTE["paper"], 12, anchor_x="center", anchor_y="center",
            font_name=FONT_BOOK,
        )

        self.grif_lines = [
            arcade.Text("ЭКЗ. № 1", 56, SCREEN_HEIGHT - 134, PALETTE["red_dim"], 13, bold=True, font_name=FONT_BOOK),
            arcade.Text("СТРОГО СЕКРЕТНО", 56, SCREEN_HEIGHT - 160, PALETTE["red_dim"], 13, bold=True, font_name=FONT_CONDENSED),
            arcade.Text("ДЕЛО № 14/1986", 56, SCREEN_HEIGHT - 184, PALETTE["ink_soft"], 11, bold=True, font_name=FONT_MONO),
            arcade.Text("Инв. № 408 · 12.X.86", 56, SCREEN_HEIGHT - 205, PALETTE["ink_soft"], 10, font_name=FONT_MONO),
        ]

        self.title = arcade.Text(
            "СВИДЕТЕЛИ КОЛОБКА",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 168,
            PALETTE["ink"], 36, anchor_x="center", bold=True, font_name=FONT_POSTER,
        )
        self.title_line = arcade.Text(
            "ДЕТЕКТИВНАЯ ХРОНИКА  ·  СОВХОЗ «ЗАРЯ-12»",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 210,
            PALETTE["red_dim"], 15, anchor_x="center", bold=True, font_name=FONT_BOOK,
        )

        self.epigraph = arcade.Text(
            "«Тишина в тайге обманчива. Особенно в октябре восемьдесят шестого.»",
            SCREEN_WIDTH // 2, 134, PALETTE["ink_soft"], 16,
            anchor_x="center", font_name=FONT_HAND,
        )
        self.footer = arcade.Text(
            "СОСТАВЛЕНО: ст. лейтенант __________________       УТВЕРЖДАЮ: __________________",
            SCREEN_WIDTH // 2, 98, PALETTE["ink_soft"], 11,
            anchor_x="center", font_name=FONT_MONO,
        )
        self.info_text = arcade.Text(
            "", SCREEN_WIDTH // 2, 74, PALETTE["red_dim"], 12,
            anchor_x="center", anchor_y="top", align="center", multiline=True, width=1040,
            bold=True, font_name=FONT_BODY,
        )

        # Четыре основные кнопки строго в центре обложки + кнопка справки по делу
        btn_x = SCREEN_WIDTH // 2 - 215
        bw, bh = 430, 44
        self.buttons = [
            UIButton(btn_x, 396, bw, bh, ">>  Начать новую смену", "new_game",
                     bg_color=PALETTE["paper"], hover_color=(250, 238, 210),
                     border_color=PALETTE["red_dim"], font_size=14, font_name=FONT_SANS),
            UIButton(btn_x, 342, bw, bh, ">>  Продолжить из дела (SQLite)", "load_game",
                     bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
                     font_size=13, font_name=FONT_SANS),
            UIButton(btn_x, 288, bw, bh, ">>  Архив грамот и достижений", "show_ach",
                     bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"],
                     font_size=13, font_name=FONT_SANS),
            UIButton(btn_x, 234, bw, bh, ">>  Покинуть кабинет", "quit",
                     bg_color=PALETTE["paper_dark"], hover_color=(215, 185, 160),
                     font_size=13, font_name=FONT_SANS),
            UIButton(SCREEN_WIDTH // 2 - 170, 178, 340, 36, ">>  Вводная справка по делу № 14/86", "toggle_brief",
                     bg_color=PALETTE["folder"], hover_color=PALETTE["paper"],
                     border_color=PALETTE["ink_soft"], font_size=12, font_name=FONT_SANS),
        ]

        # Запасные надписи для штемпеля, если CairoSVG недоступен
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

        self.brief_title = arcade.Text(
            "СПРАВКА ПО ДЕЛУ № 14/1986 · ПРОПАЖА ЛЕЙТЕНАНТА ГРОМОВА",
            SCREEN_WIDTH // 2, 514, PALETTE["red_dim"], 14, anchor_x="center", anchor_y="center", bold=True, font_name=FONT_BOOK,
        )
        self.brief_body = arcade.Text(
            (
                "Три дня назад участковый лейтенант Пётр Громов ушёл в ночной обход лесной просеки "
                "и не вернулся. Дорога на райцентр размыта, связь с областью оборвана.\n\n"
                "В совхозе «Заря-12» остались одиннадцать жителей. Трое из них тайно возрождают "
                "голодный обряд 1934 года и жгут ночную печь, а две враждующие группировки — "
                "«Артель самогонщиков» и «Кружок интеллигенции» — рвутся к большинству в Совете.\n\n"
                "Работайте через дежурный стол: вызывайте свидетелей по телефону, сверяйте "
                "показания в блокноте, направляйте оперативников по карте и помните — кому вы "
                "отдаёте чужие улики, тот и продиктует судьбу посёлка."
            ),
            SCREEN_WIDTH // 2 - 340, 482, PALETTE["ink"], 13,
            width=680, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.brief_close_btn = UIButton(
            SCREEN_WIDTH // 2 - 120, 166, 240, 38, "Закрыть справку (ESC)", "close_brief",
            bg_color=PALETTE["red_dim"], hover_color=PALETTE["stamp_red"],
            text_color=PALETTE["paper"], font_size=12, font_name=FONT_SANS,
        )

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        if symbol == arcade.key.ESCAPE and self.show_brief:
            self.show_brief = False

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.show_brief:
            self.brief_close_btn.on_mouse_motion(x, y)
            return
        for b in self.buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.show_brief:
            if self.brief_close_btn.contains(x, y):
                self.show_brief = False
            return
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
            elif b.action_id == "toggle_brief":
                self.show_brief = True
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
        if self.emblem_tex:
            arcade.draw_texture_rect(self.emblem_tex, arcade.XYWH(margin + 56, SCREEN_HEIGHT - margin - 42, 72, 72))
        else:
            draw_star(margin + 44, SCREEN_HEIGHT - margin - 42, 16, PALETTE["gold"])
        draw_star(SCREEN_WIDTH - margin - 44, SCREEN_HEIGHT - margin - 42, 16, PALETTE["gold"])

        self.banner_title.draw()
        self.banner_sub.draw()

        for line in self.grif_lines:
            line.draw()
        arcade.draw_line(56, SCREEN_HEIGHT - 218, 286, SCREEN_HEIGHT - 218, PALETTE["ink_soft"], 1)

        self.title.draw()
        self.title_line.draw()
        if self.divider_tex:
            arcade.draw_texture_rect(self.divider_tex, arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT - 234, 560, 22))
        else:
            arcade.draw_line(
                SCREEN_WIDTH // 2 - 260, SCREEN_HEIGHT - 232,
                SCREEN_WIDTH // 2 + 260, SCREEN_HEIGHT - 232,
                PALETTE["red_dim"], 2,
            )

        for b in self.buttons:
            b.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(self.seal_tex, arcade.XYWH(SCREEN_WIDTH - 152, SCREEN_HEIGHT - 182, 132, 132))
        else:
            draw_stamp_oval(SCREEN_WIDTH - 156, SCREEN_HEIGHT - 170, 102, 46, PALETTE["red_dim"])
            self.stamp_label.draw()
            self.stamp_sub.draw()
            self.stamp_date.draw()

        self.epigraph.draw()
        arcade.draw_line(140, 118, SCREEN_WIDTH - 140, 118, PALETTE["ink_soft"], 1)
        self.footer.draw()
        self.info_text.draw()

        if self.show_brief:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (*PALETTE["shadow"], 185))
            draw_dossier_panel(SCREEN_WIDTH // 2 - 380, 148, 760, 382, title_bar=True)
            self.brief_title.draw()
            self.brief_body.draw()
            self.brief_close_btn.draw()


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
