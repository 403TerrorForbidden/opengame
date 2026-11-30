import threading

import arcade

from controllers.game_flow_ctrl import GameFlowController
from data.asset_loader import AsyncAssetLoader
from data.config_loader import get_game_config, get_ui_layout_section
from data.db_manager import DatabaseManager
from ui.widgets import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HAND,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
    CrispText,
    UIButton,
    draw_dossier_panel,
    draw_stamp_oval,
    draw_star,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

try:
    from core import voice_recorder

    _VOICE_OK = bool(getattr(voice_recorder, "SD_AVAILABLE", False))
    _reason_fn = getattr(voice_recorder, "availability_error", None)
    if _VOICE_OK:
        _VOICE_REASON = ""
    elif _reason_fn is not None:
        _VOICE_REASON = str(_reason_fn() or "микрофон недоступен")
    else:
        _VOICE_REASON = "микрофон недоступен (sounddevice)"
except Exception as _voice_exc:
    voice_recorder = None  # type: ignore[assignment]
    _VOICE_OK = False
    _VOICE_REASON = f"модуль голоса недоступен: {_voice_exc}"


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

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("start_menu")
        self.margin = int(lay.get("margin", 26))

        bt_pos = lay.get("banner_title_pos", [self.screen_w // 2, self.screen_h - 48])
        bs_pos = lay.get("banner_sub_pos", [self.screen_w // 2, self.screen_h - 78])
        t_pos = lay.get("title_pos", [self.screen_w // 2, self.screen_h - 168])
        tl_pos = lay.get("title_line_pos", [self.screen_w // 2, self.screen_h - 210])
        b_rect = lay.get("btn_rect", [self.screen_w // 2 - 215, 396, 430, 44])
        b_step = int(lay.get("btn_step", 54))
        br_rect = lay.get("brief_btn", [self.screen_w // 2 - 170, 178, 340, 36])
        ep_pos = lay.get("epigraph_pos", [self.screen_w // 2, 134])
        ft_pos = lay.get("footer_pos", [self.screen_w // 2, 98])
        inf_pos = lay.get("info_pos", [self.screen_w // 2, 74])
        st_pos = lay.get("stamp_pos", [self.screen_w - 156, self.screen_h - 154])
        em_pos = lay.get("emblem_pos", [self.screen_w - 152, self.screen_h - 182])
        self.stamp_pos = (int(st_pos[0]), int(st_pos[1]))
        self.emblem_pos = (int(em_pos[0]), int(em_pos[1]))

        self.paper_tex = (
            loader.get_soviet_paper_texture(
                self.screen_w - self.margin * 2, self.screen_h - self.margin * 2, tone="paper"
            )
            if loader
            else None
        )
        self.emblem_tex = loader.get_svg_soviet_emblem(76) if loader else None
        self.seal_tex = loader.get_svg_wax_seal(132) if loader else None
        self.divider_tex = loader.get_svg_divider(560, 22) if loader else None
        self.show_brief = False
        self.show_voice = False
        self._voice_thread: threading.Thread | None = None
        self._voice_result: tuple[object, str | None] | None = None
        self._voice_stop: threading.Event | None = None

        self.banner_title = CrispText(
            "СЕЛЬСКИЙ СОВЕТ НАРОДНЫХ ДЕПУТАТОВ  ·  ОТДЕЛЕНИЕ МИЛИЦИИ  ·  с. «ЗАРЯ-12»",
            int(bt_pos[0]),
            int(bt_pos[1]),
            PALETTE["gold"],
            15,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.banner_sub = CrispText(
            "РАЙОННЫЙ ОТДЕЛ ВНУТРЕННИХ ДЕЛ  ·  ОСОБОЕ ДЕЛОПРОИЗВОДСТВО  ·  ОКТЯБРЬ 1986",
            int(bs_pos[0]),
            int(bs_pos[1]),
            PALETTE["paper"],
            12,
            anchor_x="center",
            anchor_y="center",
            font_name=FONT_BOOK,
        )

        self.grif_lines = [
            CrispText(
                "ЭКЗ. № 1",
                56,
                self.screen_h - 134,
                PALETTE["red_dim"],
                13,
                bold=True,
                font_name=FONT_BOOK,
            ),
            CrispText(
                "СТРОГО СЕКРЕТНО",
                56,
                self.screen_h - 160,
                PALETTE["red_dim"],
                13,
                bold=True,
                font_name=FONT_HEADER,
            ),
            CrispText(
                "ДЕЛО № 14/1986",
                56,
                self.screen_h - 184,
                PALETTE["ink_soft"],
                12,
                bold=True,
                font_name=FONT_MONO,
            ),
            CrispText(
                "Инв. № 408 · 12.X.86",
                56,
                self.screen_h - 206,
                PALETTE["ink_soft"],
                12,
                font_name=FONT_MONO,
            ),
        ]

        self.title = CrispText(
            "СВИДЕТЕЛИ КОЛОБКА",
            int(t_pos[0]),
            int(t_pos[1]),
            PALETTE["ink"],
            36,
            anchor_x="center",
            bold=True,
            font_name=FONT_POSTER,
        )
        self.title_line = CrispText(
            "ДЕТЕКТИВНАЯ ХРОНИКА  ·  СОВХОЗ «ЗАРЯ-12»",
            int(tl_pos[0]),
            int(tl_pos[1]),
            PALETTE["red_dim"],
            15,
            anchor_x="center",
            bold=True,
            font_name=FONT_BOOK,
        )

        self.epigraph = CrispText(
            "«Тишина в тайге обманчива. Особенно в октябре восемьдесят шестого.»",
            int(ep_pos[0]),
            int(ep_pos[1]),
            PALETTE["ink_soft"],
            16,
            anchor_x="center",
            font_name=FONT_HAND,
        )
        self.footer = CrispText(
            "СОСТАВЛЕНО: ст. лейтенант __________________       УТВЕРЖДАЮ: __________________",
            int(ft_pos[0]),
            int(ft_pos[1]),
            PALETTE["ink_soft"],
            12,
            anchor_x="center",
            font_name=FONT_MONO,
        )
        self.info_text = CrispText(
            "",
            int(inf_pos[0]),
            int(inf_pos[1]),
            PALETTE["red_dim"],
            12,
            anchor_x="center",
            anchor_y="top",
            align="center",
            multiline=True,
            width=1040,
            bold=True,
            font_name=FONT_BODY,
        )

        btn_x, btn_y, bw, bh = int(b_rect[0]), int(b_rect[1]), int(b_rect[2]), int(b_rect[3])
        self.buttons = [
            UIButton(
                btn_x,
                btn_y,
                bw,
                bh,
                ">>  Начать новую смену",
                "new_game",
                bg_color=PALETTE["paper"],
                hover_color=(250, 238, 210),
                border_color=PALETTE["red_dim"],
                font_size=14,
                font_name=FONT_HEADER,
            ),
            UIButton(
                btn_x,
                btn_y - b_step,
                bw,
                bh,
                ">>  Продолжить из дела (SQLite)",
                "load_game",
                bg_color=PALETTE["paper_dark"],
                hover_color=PALETTE["paper"],
                font_size=13,
                font_name=FONT_HEADER,
            ),
            UIButton(
                btn_x,
                btn_y - b_step * 2,
                bw,
                bh,
                ">>  Архив грамот и достижений",
                "show_ach",
                bg_color=PALETTE["paper_dark"],
                hover_color=PALETTE["paper"],
                font_size=13,
                font_name=FONT_HEADER,
            ),
            UIButton(
                btn_x,
                btn_y - b_step * 3,
                bw,
                bh,
                ">>  Покинуть кабинет",
                "quit",
                bg_color=PALETTE["paper_dark"],
                hover_color=(215, 185, 160),
                font_size=13,
                font_name=FONT_HEADER,
            ),
        ]
        self.buttons.append(
            UIButton(
                int(br_rect[0]) - 175,
                int(br_rect[1]),
                330,
                int(br_rect[3]),
                ">>  Записать голос «СЛЕДУЮЩИЙ»",
                "voice_setup",
                bg_color=PALETTE["folder"],
                hover_color=PALETTE["paper"],
                border_color=PALETTE["ink_soft"],
                font_size=12,
                font_name=FONT_HEADER,
            )
        )
        br_rect = [float(br_rect[0]) + 185, br_rect[1], 330, br_rect[3]]
        self.buttons.append(
            UIButton(
                int(br_rect[0]),
                int(br_rect[1]),
                int(br_rect[2]),
                int(br_rect[3]),
                ">>  Вводная справка по делу № 14/86",
                "toggle_brief",
                bg_color=PALETTE["folder"],
                hover_color=PALETTE["paper"],
                border_color=PALETTE["ink_soft"],
                font_size=12,
                font_name=FONT_HEADER,
            )
        )

        sx, sy = self.stamp_pos
        self.stamp_label = CrispText(
            "УТВЕРЖДЕНО",
            sx,
            sy,
            PALETTE["red_dim"],
            14,
            anchor_x="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.stamp_sub = CrispText(
            "РОВД // ЗАРЯ-12",
            sx,
            sy - 20,
            PALETTE["red_dim"],
            12,
            anchor_x="center",
            bold=True,
            font_name=FONT_MONO,
        )
        self.stamp_date = CrispText(
            "12 / X / 1986",
            sx,
            sy - 40,
            PALETTE["red_dim"],
            12,
            anchor_x="center",
            font_name=FONT_MONO,
        )

        self.brief_title = CrispText(
            "СПРАВКА ПО ДЕЛУ № 14/1986 · ПРОПАЖА ЛЕЙТЕНАНТА ГРОМОВА",
            self.screen_w // 2,
            514,
            PALETTE["red_dim"],
            14,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.brief_body = CrispText(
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
            self.screen_w // 2 - 340,
            482,
            PALETTE["ink"],
            13,
            width=680,
            multiline=True,
            max_lines=10,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.brief_close_btn = UIButton(
            self.screen_w // 2 - 120,
            166,
            240,
            38,
            "Закрыть справку (ESC)",
            "close_brief",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )

        self.voice_title: CrispText | None = None
        self.voice_hint: CrispText | None = None
        self.voice_status: CrispText | None = None
        self.voice_rec_btn: UIButton | None = None
        self.voice_del_btn: UIButton | None = None
        self.voice_close_btn: UIButton | None = None
        panel_cx = self.screen_w // 2
        self.voice_title = CrispText(
            "ЗАПИСЬ ГОЛОСА ДЕЖУРНОГО",
            panel_cx,
            496,
            PALETTE["red_dim"],
            14,
            anchor_x="center",
            anchor_y="center",
            bold=True,
            font_name=FONT_BOOK,
        )
        self.voice_hint = CrispText(
            (
                "Нажмите «Записать», чётко скажите: СЛЕДУЮЩИЙ, затем нажмите «Остановить».\n"
                "Тишина по краям обрезается автоматически (максимум 6 секунд).\n"
                "Этот голос будет звучать при вызове каждого следующего посетителя."
            ),
            panel_cx - 330,
            466,
            PALETTE["ink"],
            12,
            width=660,
            multiline=True,
            max_lines=4,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self.voice_status = CrispText(
            "",
            panel_cx,
            352,
            PALETTE["ink_soft"],
            13,
            anchor_x="center",
            anchor_y="center",
            multiline=True,
            width=640,
            font_name=FONT_MONO,
        )
        self.voice_rec_btn = UIButton(
            panel_cx - 260,
            262,
            240,
            40,
            ">>  Записать",
            "voice_rec",
            bg_color=PALETTE["red_dim"],
            hover_color=PALETTE["stamp_red"],
            text_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.voice_del_btn = UIButton(
            panel_cx + 20,
            262,
            240,
            40,
            ">>  Удалить запись",
            "voice_del",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self.voice_close_btn = UIButton(
            panel_cx - 120,
            198,
            240,
            38,
            "Закрыть (ESC)",
            "voice_close",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            font_size=12,
            font_name=FONT_HEADER,
        )
        self._refresh_voice_status()

    def _refresh_voice_status(self, note: str = "") -> None:
        if self.voice_status is None:
            return
        if not _VOICE_OK or voice_recorder is None:
            self.voice_status.text = (
                f"Запись невозможна: {_VOICE_REASON}. «Следующий» будет звучать "
                "синтетическим сигналом дверного датчика."
            )
            return
        mic_err = voice_recorder.mic_error()
        if mic_err:
            self.voice_status.text = mic_err
            return
        if voice_recorder.has_user_voice():
            try:
                dur = voice_recorder.voice_length_seconds()
            except Exception:
                dur = 0.0
            base = f"Голос записан ({dur:.1f} с) — «Следующий» будет звучать вашим голосом."
        else:
            base = "Записи нет — будет синтетический сигнал дверного датчика."
        self.voice_status.text = f"{base} {note}" if note else base

    def _toggle_voice_recording(self) -> None:
        if not _VOICE_OK or voice_recorder is None:
            self._refresh_voice_status()
            return
        if self._voice_thread is not None and self._voice_thread.is_alive():
            if self._voice_stop is not None and not self._voice_stop.is_set():
                self._voice_stop.set()
            if self.voice_status is not None:
                self.voice_status.text = "Обработка записи…"
            return
        self._voice_result = None
        self._voice_stop = threading.Event()
        if self.voice_status is not None:
            self.voice_status.text = "ИДЁТ ЗАПИСЬ… скажите: СЛЕДУЮЩИЙ, затем «Остановить»"
        if self.voice_rec_btn is not None:
            self.voice_rec_btn.set_label(">>  Остановить запись")
        self._voice_thread = threading.Thread(target=self._voice_worker, daemon=True)
        self._voice_thread.start()

    def _voice_worker(self) -> None:
        stop = self._voice_stop
        raw = voice_recorder.record_manual(stop)
        self._voice_result = voice_recorder.finalize_voice(raw)

    def on_update(self, dt: float) -> None:
        if self._voice_thread is None or self._voice_thread.is_alive():
            return
        self._voice_thread = None
        self._voice_stop = None
        if self.voice_rec_btn is not None:
            self.voice_rec_btn.set_label(">>  Записать")
        result, self._voice_result = self._voice_result, None
        if not result:
            return
        samples, err = result
        if err or samples is None:
            self._refresh_voice_status(err or "Запись не удалась.")
            return
        try:
            path = voice_recorder.save_voice(samples)
            dur = voice_recorder.voice_length_seconds(path)
        except Exception as exc:
            self._refresh_voice_status(f"Не удалось сохранить запись: {exc}")
            return
        self._refresh_voice_status(f"Готово: {dur:.1f} с. Сохранено в дело.")

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        if symbol == arcade.key.ESCAPE and self.show_voice:
            if self._voice_stop is not None and not self._voice_stop.is_set():
                self._voice_stop.set()
            self.show_voice = False
        elif symbol == arcade.key.ESCAPE and self.show_brief:
            self.show_brief = False

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.show_voice:
            for vb in (self.voice_rec_btn, self.voice_del_btn, self.voice_close_btn):
                if vb is not None:
                    vb.on_mouse_motion(x, y)
            return
        if self.show_brief:
            self.brief_close_btn.on_mouse_motion(x, y)
            return
        for b in self.buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.show_voice:
            if self.voice_rec_btn is not None and self.voice_rec_btn.contains(x, y):
                self._toggle_voice_recording()
            elif self.voice_del_btn is not None and self.voice_del_btn.contains(x, y):
                if voice_recorder is not None:
                    try:
                        voice_recorder.delete_user_voice()
                    except Exception:
                        pass
                self._refresh_voice_status("Запись удалена.")
            elif self.voice_close_btn is not None and self.voice_close_btn.contains(x, y):
                self.show_voice = False
            return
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
                    self.info_text.text = "В картотеке SQLite нет сохранённого дела. Начните новую смену — и запись появится в архиве."
            elif b.action_id == "show_ach":
                achs = self.db.get_achievements()
                if achs:
                    names = ", ".join(a["title"] for a in achs[:3])
                    self.info_text.text = f"Грамоты и поощрения ({len(achs)}): {names}."
                else:
                    self.info_text.text = "Поощрений пока нет. Раскройте культ, завоюйте доверие жителей — и загляните на сеновал."
            elif b.action_id == "toggle_brief":
                self.show_brief = True
            elif b.action_id == "voice_setup":
                self.show_voice = True
                self._refresh_voice_status()
            elif b.action_id == "quit":
                arcade.exit()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"])

        margin = self.margin
        arcade.draw_lrbt_rectangle_filled(
            margin + 4,
            self.screen_w - margin + 4,
            margin - 4,
            self.screen_h - margin - 4,
            (*PALETTE["shadow"], 220),
        )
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
                margin,
                self.screen_w - margin,
                margin,
                self.screen_h - margin,
                PALETTE["paper"],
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
            margin + 14,
            margin,
            self.screen_h - margin,
            PALETTE["ink_soft"],
        )

        arcade.draw_lrbt_rectangle_filled(
            margin,
            self.screen_w - margin,
            self.screen_h - margin - 84,
            self.screen_h - margin,
            PALETTE["banner_red"],
        )
        arcade.draw_line(
            margin,
            self.screen_h - margin - 84,
            self.screen_w - margin,
            self.screen_h - margin - 84,
            PALETTE["gold"],
            2,
        )
        if self.emblem_tex:
            arcade.draw_texture_rect(
                self.emblem_tex, arcade.XYWH(margin + 56, self.screen_h - margin - 42, 72, 72)
            )
        else:
            draw_star(margin + 44, self.screen_h - margin - 42, 16, PALETTE["gold"])
        draw_star(self.screen_w - margin - 44, self.screen_h - margin - 42, 16, PALETTE["gold"])

        self.banner_title.draw()
        self.banner_sub.draw()

        for line in self.grif_lines:
            line.draw()
        arcade.draw_line(56, self.screen_h - 218, 286, self.screen_h - 218, PALETTE["ink_soft"], 1)

        self.title.draw()
        self.title_line.draw()
        if self.divider_tex:
            arcade.draw_texture_rect(
                self.divider_tex, arcade.XYWH(self.screen_w // 2, self.screen_h - 234, 560, 22)
            )
        else:
            arcade.draw_line(
                self.screen_w // 2 - 260,
                self.screen_h - 232,
                self.screen_w // 2 + 260,
                self.screen_h - 232,
                PALETTE["red_dim"],
                2,
            )

        for b in self.buttons:
            b.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(
                self.seal_tex, arcade.XYWH(self.emblem_pos[0], self.emblem_pos[1], 132, 132)
            )
        else:
            draw_stamp_oval(self.stamp_pos[0], self.stamp_pos[1] - 16, 102, 46, PALETTE["red_dim"])
            self.stamp_label.draw()
            self.stamp_sub.draw()
            self.stamp_date.draw()

        self.epigraph.draw()
        arcade.draw_line(140, 118, self.screen_w - 140, 118, PALETTE["ink_soft"], 1)
        self.footer.draw()
        self.info_text.draw()

        if self.show_brief:
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, 0, self.screen_h, (*PALETTE["shadow"], 185)
            )
            draw_dossier_panel(self.screen_w // 2 - 380, 148, 760, 382, title_bar=True)
            self.brief_title.draw()
            self.brief_body.draw()
            self.brief_close_btn.draw()

        if self.show_voice and self.voice_rec_btn is not None:
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, 0, self.screen_h, (*PALETTE["shadow"], 185)
            )
            draw_dossier_panel(self.screen_w // 2 - 380, 148, 760, 382, title_bar=True)
            if self.voice_title is not None:
                self.voice_title.draw()
            if self.voice_hint is not None:
                self.voice_hint.draw()
            if (
                self._voice_thread is not None
                and self._voice_thread.is_alive()
                and self.voice_status is not None
            ):
                arcade.draw_circle_filled(
                    self.screen_w // 2 - 175,
                    352,
                    5,
                    PALETTE["stamp_red"],
                )
            if self.voice_status is not None:
                self.voice_status.draw()
            self.voice_rec_btn.draw()
            self.voice_del_btn.draw()
            self.voice_close_btn.draw()