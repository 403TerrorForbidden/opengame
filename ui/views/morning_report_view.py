import arcade

from core.audio_manager import AudioManager
from core.entities import GameState
from core.night.crises import get_crisis_choices, resolve_crisis
from core.rules import get_ritual_stage_info
from ui.texture_loader import TextureLoader
from data.config_loader import get_game_config, get_ui_layout_section
from ui.crisp_text import CrispText, RevealText, warm_objects, wrap_text_by_pixel_width
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
    HoverTooltip,
    UIButton,
    draw_dossier_panel,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720

# Атмосферные строки тревоги без цифр, процентов и сказочных штампов
STAGE_ATMOSPHERE_TEXT = {
    1: "В лесу пока тихо — по просекам стелется лишь сырой октябрьский туман.",
    2: "С просеки тянет сладкой сусловитой гарью; у мельницы по ночам скрипит колесо.",
    3: "Мельники скупают мешками солод и сахар, по избам шепчутся о пропавших, а люди прячут глаза.",
    4: "День Первого Хлеба вот-вот наступит. Поторопись — печь уже растоплена!",
}

_REPORT_FONT_SIZE = 14


def _get_stage_atmosphere_map() -> dict[int, str]:
    raw = get_game_config().get("ritual_stages", {}).get("atmosphere_text", {})
    out = dict(STAGE_ATMOSPHERE_TEXT)
    if isinstance(raw, dict):
        for k, v in raw.items():
            try:
                out[int(k)] = str(v)
            except (TypeError, ValueError):
                pass
    return out


def paginate_report_by_pixels(
    text: str, max_width: int = 904, max_lines_per_page: int = 7
) -> list[str]:
    """Разбивает текст утренней сводки на страницы по точной ширине строки в пикселях."""
    clean = (text or "").strip()
    if not clean:
        return [""]
    wrapped = wrap_text_by_pixel_width(
        clean,
        max_width=max_width,
        font_name=FONT_BODY,
        font_size=_REPORT_FONT_SIZE,
    )
    pages: list[str] = []
    for i in range(0, len(wrapped), max_lines_per_page):
        chunk = wrapped[i : i + max_lines_per_page]
        page_str = "\n".join(chunk).strip()
        if page_str:
            pages.append(page_str)
    return pages or [""]


class MorningReportView(arcade.View):
    """Утренний отчёт перед Советом: состаренная бумага, засечковая типографика, без технических цифр обряда.

    Печать без дрожи: страница рендерится PIL+TTF один раз, каждый шаг машинки
    лишь проявляет готовый блок обрезкой (RevealText) — вёрстка не пересчитывается.
    """

    def __init__(
        self,
        state: GameState,
        audio: AudioManager,
        on_continue,
        loader: TextureLoader | None = None,
    ):
        super().__init__()
        self.state = state
        self.audio = audio
        self.on_continue = on_continue
        self.loader = loader

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        lay = get_ui_layout_section("morning_report")

        pr = lay.get("paper_rect", [155, 274, self.screen_w - 310, 322])
        self.paper_rect = (int(pr[0]), int(pr[1]), int(pr[2]), int(pr[3]))
        cal_p = lay.get("calendar_pos", [34, self.screen_h - 122])
        self.calendar_pos = (int(cal_p[0]), int(cal_p[1]))
        dt_pos = lay.get("danger_title_pos", [698, self.screen_h - 68])
        sh_pos = lay.get("sheet_header_pos", [188, 579])
        rp_pos = lay.get("report_pos", [188, 544])
        pi_pos = lay.get("page_info_pos", [self.screen_w - 178, 286])
        fb = lay.get("findings_box", [155, 166, self.screen_w - 310, 98])
        self.findings_box = (int(fb[0]), int(fb[1]), int(fb[2]), int(fb[3]))
        fh_pos = lay.get("findings_header_pos", [188, 244])
        fp_pos = lay.get("findings_pos", [188, 222])
        nb = lay.get("note_box", [155, 76, self.screen_w - 310, 80])
        self.note_box = (int(nb[0]), int(nb[1]), int(nb[2]), int(nb[3]))
        np_pos = lay.get("note_pos", [188, 144])
        p_btn = lay.get("page_btn", [155, 20, 270, 42])
        n_btn = lay.get("next_btn", [460, 20, 390, 42])

        # Виньетка: только из кэша; если ещё не готова — фоновой рендер.
        # Синхронная генерация 1280x720 здесь давала фриз при переходе в Совет.
        self.lamp_tex = (
            loader.get_cached_lamp_vignette_texture(self.screen_w, self.screen_h)
            if loader
            else None
        )
        if loader and self.lamp_tex is None:
            loader.request_lamp_vignette_texture(self.screen_w, self.screen_h)
        self.paper_tex = (
            loader.get_cached_soviet_paper_texture(
                self.paper_rect[2], self.paper_rect[3], "paper"
            )
            if loader
            else None
        )
        if loader and self.paper_tex is None:
            loader.request_soviet_paper_texture(self.paper_rect[2], self.paper_rect[3], "paper")

        self.audio.play_music("day_ambient", volume=0.35)

        text_w = max(400, self.paper_rect[2] - 66)
        self.report_pos = (int(rp_pos[0]), int(rp_pos[1]))
        self.report_txt = RevealText(
            "",
            self.report_pos[0],
            self.report_pos[1],
            PALETTE["ink"],
            _REPORT_FONT_SIZE,
            width=text_w,
            multiline=True,
            anchor_y="top",
            font_name=FONT_BODY,
        )
        self._page_display_len = 0
        self._last_shown_int = -1
        self._texts_warm = False

        lines = state.night_log if state.night_log else ["Ночь прошла без происшествий."]
        joined = "\n".join(f"• {ln}" for ln in lines)
        self.pages = paginate_report_by_pixels(joined, max_width=text_w, max_lines_per_page=7)
        self.page_idx = 0
        self.full_report = self.pages[0]
        self.shown_chars = 0.0
        self.type_speed = 64.0
        self.click_sound_acc = 0.0

        atmo_map = _get_stage_atmosphere_map()
        stage_num, _stage_name = get_ritual_stage_info(state.ritual_progress)
        omen_str = atmo_map.get(stage_num, atmo_map[1])
        omen_col = PALETTE["stamp_red"] if stage_num >= 3 else PALETTE["red_dim"]
        self.danger_title = CrispText(
            omen_str,
            int(dt_pos[0]),
            int(dt_pos[1]),
            omen_col,
            15,
            width=max(400, self.paper_rect[2] - 46),
            anchor_x="center",
            anchor_y="center",
            bold=True,
            italic=True,
            font_name=FONT_BODY,
        )

        act_num = getattr(state, "act", 1)
        self.sheet_header = CrispText(
            f"УТРЕННЯЯ СВОДКА // АКТ {act_num}/3 · СМЕНА {state.day}  ·  ДЕЛО ГРОМОВА: ГЛАВА {state.gromov_chapter}/8",
            int(sh_pos[0]),
            int(sh_pos[1]),
            PALETTE["red_dim"],
            13,
            width=text_w,
            anchor_y="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.page_info = CrispText(
            "",
            int(pi_pos[0]),
            int(pi_pos[1]),
            PALETTE["ink_soft"],
            12,
            anchor_x="right",
            bold=True,
            font_name=FONT_MONO,
        )

        if state.last_night_findings:
            f_title = f"НАХОДКИ ОПЕРАТИВНИКОВ ЗА НОЧЬ ({len(state.last_night_findings)}):"
            f_body = "  |  ".join(state.last_night_findings)
            f_col = PALETTE["stamp_red"]
        else:
            f_title = "ДОКЛАДЫ ОПЕРАТИВНИКОВ:"
            f_body = "Новых вещдоков за ночь не доставлено (назначайте обыски и слежку вечером по рации «Лён-В»)."
            f_col = PALETTE["ink_soft"]
        self.findings_header = CrispText(
            f_title,
            int(fh_pos[0]),
            int(fh_pos[1]),
            f_col,
            13,
            width=text_w,
            bold=True,
            font_name=FONT_HEADER,
        )
        self.findings_txt = CrispText(
            f_body,
            int(fp_pos[0]),
            int(fp_pos[1]),
            PALETTE["ink"],
            13,
            width=text_w,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            font_name=FONT_BODY,
        )

        inc_count = len([i for i in state.daily_incidents if not i.resolved])
        inc_hint = f" (На смене ждут заявления: {inc_count})" if inc_count else ""
        crisis = getattr(state, "pending_crisis_text", "").strip()
        self.pending_crisis_id = (getattr(state, "pending_crisis_id", "") or "").strip()
        self.crisis_choices = (
            get_crisis_choices(self.pending_crisis_id) if self.pending_crisis_id else []
        )
        if crisis and self.crisis_choices:
            note_str = f"[СОБЫТИЕ АКТА {act_num}] {crisis} Выберите решение.{inc_hint}"
            note_col = PALETTE["stamp_red"]
            note_bold = True
        elif crisis:
            # Информационное событие акта без вариантов решения (например, новая зацепка):
            # раньше к нему приписывалось «Выберите решение», но кнопок не было — игрок
            # искал несуществующий выбор.
            note_str = f"[СОБЫТИЕ АКТА {act_num}] {crisis}{inc_hint}"
            note_col = PALETTE["amber_dial"]
            note_bold = True
        elif state.active_note:
            if state.active_note.completed:
                note_str = f"Вчерашняя записка исполнена (✗) — анонимы своё слово сдержали.{inc_hint}"
            else:
                note_str = f"На столе появилась неизвестная записка.{inc_hint}"
            note_col = PALETTE["red_dim"]
            note_bold = True
        else:
            note_str = f"Утром под дверью дежурной части анонимных записок не обнаружено.{inc_hint}"
            note_col = PALETTE["ink_soft"]
            note_bold = False
        self.crisis_btns: list[UIButton] = []
        crisis_btn_w = 300
        # при активном кризисе текст записки сужаем: справа вертикальный стек
        # кнопок решения — раньше горизонтальный ряд наползал на 2-ю строку
        bx0, by0, bw0, bh0 = self.note_box
        note_w = (
            max(360, text_w - crisis_btn_w - 60) if self.crisis_choices else text_w
        )
        self.note_txt = CrispText(
            note_str,
            int(np_pos[0]),
            int(np_pos[1]),
            note_col,
            13,
            width=note_w,
            multiline=True,
            max_lines=2,
            anchor_y="top",
            bold=note_bold,
            font_name=FONT_BODY,
        )

        self.page_btn = UIButton(
            int(p_btn[0]),
            int(p_btn[1]),
            int(p_btn[2]),
            int(p_btn[3]),
            "След. лист сводки >>",
            "next_page",
            bg_color=PALETTE["paper_dark"],
            hover_color=PALETTE["paper"],
            text_color=PALETTE["ink"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self.page_btn.visible = len(self.pages) > 1

        if self.crisis_choices:
            btn_h = 22
            x0 = bx0 + bw0 - crisis_btn_w - 14
            y0 = by0 + bh0 - btn_h - 6
            for i, choice in enumerate(self.crisis_choices):
                btn = UIButton(
                    x0,
                    y0 - i * 26,
                    crisis_btn_w,
                    btn_h,
                    choice["label"],
                    f"crisis:{choice['key']}",
                    bg_color=PALETTE["paper_dark"],
                    hover_color=PALETTE["paper"],
                    text_color=PALETTE["stamp_red"],
                    font_size=12,
                    font_name=FONT_HEADER,
                )
                self.crisis_btns.append(btn)

        self.next_btn = UIButton(
            int(n_btn[0]),
            int(n_btn[1]),
            int(n_btn[2]),
            int(n_btn[3]),
            "Перейти в зал Совета Деревни >>",
            "next",
            bg_color=PALETTE["baize"],
            hover_color=PALETTE["baize_hover"],
            text_color=PALETTE["paper"],
            font_size=13,
            font_name=FONT_HEADER,
        )
        self.tooltip = HoverTooltip(self.screen_w, self.screen_h)
        self.next_btn.visible = not self.crisis_btns

        self._start_report_page(self.full_report)
        self._apply_reveal(0)
        self._sync_page_label()

    def _start_report_page(self, page_text: str) -> None:
        self._page_display_len = len(page_text)
        self.shown_chars = 0.0
        self._last_shown_int = -1
        self.report_txt.set_full(page_text)
        self.report_txt.prepare()

    def _apply_reveal(self, n: int) -> None:
        self.report_txt.reveal(int(n))

    def _reveal_all(self) -> None:
        self.shown_chars = float(self._page_display_len)
        self._last_shown_int = self._page_display_len
        self._apply_reveal(self._page_display_len)

    @property
    def _is_typing(self) -> bool:
        return self.shown_chars < self._page_display_len

    def _sync_page_label(self) -> None:
        if len(self.pages) > 1:
            self.page_info.text = f"ЛИСТ {self.page_idx + 1}/{len(self.pages)}"
        else:
            self.page_info.text = ""

    def _next_report_page(self) -> None:
        if len(self.pages) <= 1:
            return
        self.audio.play_sfx("paper", volume=0.45)
        self.page_idx = (self.page_idx + 1) % len(self.pages)
        self.full_report = self.pages[self.page_idx]
        self._start_report_page(self.full_report)
        self._reveal_all()
        self._sync_page_label()

    def on_update(self, delta_time: float) -> None:
        if self.loader:
            if self.paper_tex is None:
                self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                    self.paper_rect[2], self.paper_rect[3], "paper"
                )
            if self.lamp_tex is None:
                self.lamp_tex = self.loader.get_cached_lamp_vignette_texture(
                    self.screen_w, self.screen_h
                )
            self.loader.drain_deferred(max_items=2)
        if not self._texts_warm:
            self._texts_warm = warm_objects(self, budget_ms=4.0)
        if self._is_typing:
            self.shown_chars = min(
                float(self._page_display_len),
                self.shown_chars + self.type_speed * delta_time,
            )
            n = int(self.shown_chars)
            if n != self._last_shown_int:
                self._last_shown_int = n
                self._apply_reveal(n)
            self.click_sound_acc += delta_time
            if self.click_sound_acc >= 0.09:
                self.click_sound_acc = 0.0
                self.audio.play_sfx("typewriter", volume=0.35)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.next_btn.on_mouse_motion(x, y)
        self.page_btn.on_mouse_motion(x, y)
        for btn in self.crisis_btns:
            if btn.visible:
                btn.on_mouse_motion(x, y)
        px, py, pw, ph = self.paper_rect
        fx, fy, fw, fh = self.findings_box
        nx, ny, nw, nh = self.note_box
        self.tooltip.update_from_items(
            [self.page_btn, self.next_btn, *self.crisis_btns],
            x,
            y,
            extra_texts=[
                (self.danger_title, (px, self.screen_h - 98, px + pw, self.screen_h - 42)),
                (self.sheet_header, (px, py + ph - 36, px + pw, py + ph)),
                (self.findings_txt, (fx, fy, fx + fw, fy + fh)),
                (self.note_txt, (nx, ny, nx + nw, ny + nh)),
            ],
        )

    def _handle_crisis_press(self, x: float, y: float) -> bool:
        if not self.crisis_btns:
            return False
        for btn, choice in zip(self.crisis_btns, self.crisis_choices):
            if btn.visible and btn.contains(x, y):
                result = resolve_crisis(self.state, self.pending_crisis_id, choice["key"])
                if result:
                    self.audio.play_sfx("stamp", volume=0.5)
                    for b in self.crisis_btns:
                        b.visible = False
                    self.crisis_btns = []
                    self.note_txt.text = f"[РЕШЕНИЕ ПРИНЯТО] {result}"
                    self.note_txt.color = PALETTE["ink"]
                    self.next_btn.visible = True
                return True
        return False

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self._is_typing:
            self._reveal_all()
            return
        if self._handle_crisis_press(x, y):
            return
        if self.page_btn.contains(x, y):
            self._next_report_page()
            return
        if self.next_btn.contains(x, y) and self.next_btn.visible:
            self.audio.play_sfx("paper", volume=0.5)
            self.on_continue()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key in (arcade.key.SPACE, arcade.key.ENTER):
            if self._is_typing:
                self._reveal_all()
            elif self.page_idx + 1 < len(self.pages):
                self._next_report_page()
            elif not self.crisis_btns:
                self.audio.play_sfx("paper", volume=0.5)
                self.on_continue()

    def on_draw(self) -> None:
        self.clear()
        if self.lamp_tex:
            arcade.draw_texture_rect(
                self.lamp_tex,
                arcade.XYWH(self.screen_w // 2, self.screen_h // 2, self.screen_w, self.screen_h),
            )
        else:
            arcade.draw_lrbt_rectangle_filled(
                0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"]
            )

        draw_soviet_calendar(self.calendar_pos[0], self.calendar_pos[1], self.state.day)
        px, py, pw, ph = self.paper_rect
        draw_dossier_panel(px, self.screen_h - 98, pw, 56, title_bar=False, ruled=False)
        self.danger_title.draw()

        draw_dossier_panel(px, py, pw, ph, title_bar=True, ruled=True, margin_line=True)
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex,
                arcade.XYWH(px + pw / 2, py + ph / 2 - 14, max(100, pw - 18), max(100, ph - 44)),
                alpha=70,
            )
        fx, fy, fw, fh = self.findings_box
        nx, ny, nw, nh = self.note_box
        draw_dossier_panel(fx, fy, fw, fh, title_bar=False, margin_line=True)
        draw_dossier_panel(nx, ny, nw, nh, title_bar=False, margin_line=True)

        self.sheet_header.draw()
        self.report_txt.draw()
        if self.page_info.text:
            self.page_info.draw()
        self.findings_header.draw()
        self.findings_txt.draw()
        self.note_txt.draw()
        for btn in self.crisis_btns:
            btn.draw()
        self.page_btn.draw()
        self.next_btn.draw()
        self.tooltip.draw()