import arcade
from core.audio_manager import AudioManager
from core.entities import GameState
from core.rules import get_ritual_stage_info
from core.text_utils import paginate_text
from ui.widgets import FONT_BODY, FONT_CONDENSED, FONT_HEADER, FONT_MONO, FONT_SANS, PALETTE, UIButton, draw_dossier_panel

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class MorningReportView(arcade.View):
    """Утренний отчёт перед Советом: шкала угрозы, блок находок оперативников, постраничная сводка и записки."""

    def __init__(self, state: GameState, audio: AudioManager, on_continue):
        super().__init__()
        self.state = state
        self.audio = audio
        self.on_continue = on_continue

        self.audio.play_music("day_ambient", volume=0.35)

        lines = state.night_log if state.night_log else ["Ночь прошла без происшествий."]
        joined = "\n".join(f"• {ln}" for ln in lines)
        self.pages = paginate_text(joined, max_chars_per_line=70, max_lines_per_page=8)
        self.page_idx = 0
        self.full_report = self.pages[0]
        self.shown_chars = 0.0
        self.type_speed = 64.0
        self.click_sound_acc = 0.0

        stage_num, stage_name = get_ritual_stage_info(state.ritual_progress)
        rem_pct = max(0, state.ritual_max - state.ritual_progress)
        self.danger_title = arcade.Text(
            f"ЭТАП {stage_num}/4 ({stage_name.upper()})  ·  ДО ЗАВЕРШЕНИЯ ОБРЯДА ОСТАЛОСЬ {rem_pct}%",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 46, PALETTE["stamp_red"], 15,
            anchor_x="center", bold=True, font_name=FONT_CONDENSED
        )
        self.sheet_header = arcade.Text(
            f"УТРЕННЯЯ СВОДКА ДЕЖУРНОЙ ЧАСТИ // СМЕНА {state.day}  ·  ГЛАВА ДЕЛА ГРОМОВА: {state.gromov_chapter}/4",
            175, SCREEN_HEIGHT - 144, PALETTE["red_dim"], 13, bold=True, font_name=FONT_HEADER
        )
        self.report_txt = arcade.Text(
            "", 175, SCREEN_HEIGHT - 180, PALETTE["ink"], 13, width=930,
            multiline=True, anchor_y="top", font_name=FONT_BODY
        )
        self.page_info = arcade.Text(
            "", SCREEN_WIDTH - 175, 252, PALETTE["ink_soft"], 11,
            anchor_x="right", bold=True, font_name=FONT_MONO
        )

        # Выделенный блок находок оперативников (никогда не затеряется на 2-й странице!)
        if state.last_night_findings:
            f_title = f"НАХОДКИ ОПЕРАТИВНИКОВ ЗА НОЧЬ ({len(state.last_night_findings)}):"
            f_body = "  |  ".join(state.last_night_findings[:3])
            f_col = PALETTE["stamp_red"]
        else:
            f_title = "ДОКЛАДЫ ОПЕРАТИВНИКОВ:"
            f_body = "Новых вещдоков за ночь не доставлено (назначайте обыски и слежку вечером по рации «Лён-В»)."
            f_col = PALETTE["ink_soft"]
        self.findings_header = arcade.Text(f_title, 175, 224, f_col, 12, bold=True, font_name=FONT_CONDENSED)
        self.findings_txt = arcade.Text(
            f_body, 175, 204, PALETTE["ink"], 12, width=930, multiline=True, anchor_y="top", font_name=FONT_BODY
        )

        inc_count = len([i for i in state.daily_incidents if not i.resolved])
        inc_hint = f" (На смене ждут заявления: {inc_count})" if inc_count else ""
        note_str = (
            f"{state.active_note.text}{inc_hint}"
            if state.active_note
            else f"Утром под дверью дежурной части анонимных записок не обнаружено.{inc_hint}"
        )
        self.note_txt = arcade.Text(
            note_str, 175, 134, PALETTE["red_dim"] if state.active_note else PALETTE["ink_soft"],
            12, width=930, multiline=True, anchor_y="top", bold=bool(state.active_note), font_name=FONT_BODY
        )

        self.page_btn = UIButton(
            155, 20, 260, 42, "След. лист сводки →", "next_page",
            bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"],
            font_size=12, font_name=FONT_SANS
        )
        self.page_btn.visible = len(self.pages) > 1
        self.next_btn = UIButton(
            SCREEN_WIDTH // 2 - 140, 20, 380, 42, "Перейти в зал Совета Деревни →", "next",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"],
            font_size=13, font_name=FONT_SANS
        )
        self._sync_page_label()

    def _sync_page_label(self) -> None:
        if len(self.pages) > 1:
            self.page_info.text = f"ЛИСТ {self.page_idx + 1}/{len(self.pages)}"
        else:
            self.page_info.text = ""

    def _next_report_page(self) -> None:
        if len(self.pages) <= 1:
            return
        self.page_idx = (self.page_idx + 1) % len(self.pages)
        self.full_report = self.pages[self.page_idx]
        self.shown_chars = float(len(self.full_report))
        self.report_txt.text = self.full_report
        self._sync_page_label()

    def on_update(self, delta_time: float) -> None:
        if self.shown_chars < len(self.full_report):
            self.shown_chars = min(float(len(self.full_report)), self.shown_chars + self.type_speed * delta_time)
            self.report_txt.text = self.full_report[: int(self.shown_chars)]
            self.click_sound_acc += delta_time
            if self.click_sound_acc >= 0.09:
                self.click_sound_acc = 0.0
                self.audio.play_sfx("typewriter", volume=0.35)

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        self.next_btn.on_mouse_motion(x, y)
        self.page_btn.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.shown_chars < len(self.full_report):
            self.shown_chars = float(len(self.full_report))
            self.report_txt.text = self.full_report
            return
        if self.page_btn.contains(x, y):
            self._next_report_page()
            return
        if self.next_btn.contains(x, y):
            self.on_continue()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key in (arcade.key.SPACE, arcade.key.ENTER):
            if self.shown_chars < len(self.full_report):
                self.shown_chars = float(len(self.full_report))
                self.report_txt.text = self.full_report
            elif self.page_idx + 1 < len(self.pages):
                self._next_report_page()
            else:
                self.on_continue()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, PALETTE["panel_dark"])

        bar_x0, bar_x1 = 155, SCREEN_WIDTH - 155
        bar_y0, bar_y1 = SCREEN_HEIGHT - 104, SCREEN_HEIGHT - 72
        arcade.draw_lrbt_rectangle_filled(bar_x0, bar_x1, bar_y0, bar_y1, (48, 22, 20))
        fill_w = (bar_x1 - bar_x0) * (self.state.ritual_progress / max(1, self.state.ritual_max))
        arcade.draw_lrbt_rectangle_filled(bar_x0, bar_x0 + fill_w, bar_y0, bar_y1, PALETTE["stamp_red"])
        arcade.draw_lrbt_rectangle_outline(bar_x0, bar_x1, bar_y0, bar_y1, PALETTE["paper_dark"], 1)
        self.danger_title.draw()

        draw_dossier_panel(155, 244, SCREEN_WIDTH - 310, SCREEN_HEIGHT - 364, title_bar=True)
        draw_dossier_panel(155, 152, SCREEN_WIDTH - 310, 84, title_bar=False)
        draw_dossier_panel(155, 74, SCREEN_WIDTH - 310, 70, title_bar=False)

        self.sheet_header.draw()
        self.report_txt.draw()
        if self.page_info.text:
            self.page_info.draw()
        self.findings_header.draw()
        self.findings_txt.draw()
        self.note_txt.draw()
        self.page_btn.draw()
        self.next_btn.draw()
