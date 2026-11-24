import arcade
from core.audio_manager import AudioManager
from core.entities import GameState
from core.rules import get_ritual_stage_info
from core.text_utils import paginate_text
from data.asset_loader import AsyncAssetLoader
from ui.widgets import (
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    FONT_SANS,
    PALETTE,
    CrispText,
    UIButton,
    clip_text,
    draw_dossier_panel,
    draw_ritual_gauge,
    draw_soviet_calendar,
)

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class MorningReportView(arcade.View):
    """Утренний отчёт перед Советом: чистые блоки без переполнения и с крупной типографикой."""

    def __init__(
        self,
        state: GameState,
        audio: AudioManager,
        on_continue,
        loader: AsyncAssetLoader | None = None,
    ):
        super().__init__()
        self.state = state
        self.audio = audio
        self.on_continue = on_continue
        self.lamp_tex = loader.get_lamp_vignette_texture(SCREEN_WIDTH, SCREEN_HEIGHT) if loader else None
        self.paper_tex = loader.get_soviet_paper_texture(SCREEN_WIDTH - 310, 324, tone="paper") if loader else None

        self.audio.play_music("day_ambient", volume=0.35)

        lines = state.night_log if state.night_log else ["Ночь прошла без происшествий."]
        joined = "\n".join(f"• {ln}" for ln in lines)
        self.pages = paginate_text(joined, max_chars_per_line=66, max_lines_per_page=7)
        self.page_idx = 0
        self.full_report = self.pages[0]
        self.shown_chars = 0.0
        self.type_speed = 64.0
        self.click_sound_acc = 0.0

        stage_num, stage_name = get_ritual_stage_info(state.ritual_progress)
        rem_pct = max(0, state.ritual_max - state.ritual_progress)
        self.danger_title = CrispText(
            f"ЭТАП {stage_num}/4 ({stage_name.upper()})  ·  ДО ЗАВЕРШЕНИЯ ОБРЯДА ОСТАЛОСЬ {rem_pct}%",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 46, PALETTE["amber_dial"], 16,
            anchor_x="center", bold=True, font_name=FONT_HEADER,
        )
        act_num = getattr(state, "act", 1)
        self.sheet_header = CrispText(
            f"УТРЕННЯЯ СВОДКА // АКТ {act_num}/3 · СМЕНА {state.day}  ·  ДЕЛО ГРОМОВА: ГЛАВА {state.gromov_chapter}/8",
            175, 584, PALETTE["red_dim"], 14, anchor_y="center", bold=True, font_name=FONT_HEADER,
        )
        self.report_txt = CrispText(
            "", 175, 554, PALETTE["ink"], 14, width=930,
            multiline=True, anchor_y="top", font_name=FONT_BODY,
        )
        self.page_info = CrispText(
            "", SCREEN_WIDTH - 175, 286, PALETTE["ink_soft"], 12,
            anchor_x="right", bold=True, font_name=FONT_MONO,
        )

        if state.last_night_findings:
            f_title = f"НАХОДКИ ОПЕРАТИВНИКОВ ЗА НОЧЬ ({len(state.last_night_findings)}):"
            f_body = clip_text("  |  ".join(state.last_night_findings[:3]), 152)
            f_col = PALETTE["stamp_red"]
        else:
            f_title = "ДОКЛАДЫ ОПЕРАТИВНИКОВ:"
            f_body = "Новых вещдоков за ночь не доставлено (назначайте обыски и слежку вечером по рации «Лён-В»)."
            f_col = PALETTE["ink_soft"]
        self.findings_header = CrispText(f_title, 175, 246, f_col, 13, bold=True, font_name=FONT_HEADER)
        self.findings_txt = CrispText(
            f_body, 175, 224, PALETTE["ink"], 13, width=930, multiline=True, anchor_y="top", font_name=FONT_BODY,
        )

        inc_count = len([i for i in state.daily_incidents if not i.resolved])
        inc_hint = f" (На смене ждут заявления: {inc_count})" if inc_count else ""
        crisis = getattr(state, "pending_crisis_text", "").strip()
        if crisis:
            note_str = clip_text(f"[СОБЫТИЕ АКТА {act_num}] {crisis}{inc_hint}", 165)
            note_col = PALETTE["stamp_red"]
            note_bold = True
        elif state.active_note:
            note_str = clip_text(f"{state.active_note.text}{inc_hint}", 165)
            note_col = PALETTE["red_dim"]
            note_bold = True
        else:
            note_str = clip_text(f"Утром под дверью дежурной части анонимных записок не обнаружено.{inc_hint}", 165)
            note_col = PALETTE["ink_soft"]
            note_bold = False
        self.note_txt = CrispText(
            note_str, 175, 144, note_col,
            13, width=930, multiline=True, anchor_y="top", bold=note_bold, font_name=FONT_BODY,
        )

        self.page_btn = UIButton(
            155, 20, 270, 42, "След. лист сводки >>", "next_page",
            bg_color=PALETTE["paper_dark"], hover_color=PALETTE["paper"], text_color=PALETTE["ink"],
            font_size=13, font_name=FONT_SANS,
        )
        self.page_btn.visible = len(self.pages) > 1
        self.next_btn = UIButton(
            460, 20, 390, 42, "Перейти в зал Совета Деревни >>", "next",
            bg_color=PALETTE["baize"], hover_color=PALETTE["baize_hover"], text_color=PALETTE["paper"],
            font_size=13, font_name=FONT_SANS,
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
        self.audio.play_sfx("paper", volume=0.45)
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
            self.audio.play_sfx("paper", volume=0.5)
            self.on_continue()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key in (arcade.key.SPACE, arcade.key.ENTER):
            if self.shown_chars < len(self.full_report):
                self.shown_chars = float(len(self.full_report))
                self.report_txt.text = self.full_report
            elif self.page_idx + 1 < len(self.pages):
                self._next_report_page()
            else:
                self.audio.play_sfx("paper", volume=0.5)
                self.on_continue()

    def on_draw(self) -> None:
        self.clear()
        if self.lamp_tex:
            arcade.draw_texture_rect(self.lamp_tex, arcade.XYWH(SCREEN_WIDTH // 2, SCREEN_HEIGHT // 2, SCREEN_WIDTH, SCREEN_HEIGHT))
        else:
            arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, PALETTE["panel_dark"])

        draw_soviet_calendar(34, SCREEN_HEIGHT - 122, self.state.day)
        draw_ritual_gauge(155, SCREEN_HEIGHT - 104, SCREEN_WIDTH - 310, 32, self.state.ritual_progress, self.state.ritual_max)
        self.danger_title.draw()

        draw_dossier_panel(155, 276, SCREEN_WIDTH - 310, 324, title_bar=True)
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex,
                arcade.XYWH(SCREEN_WIDTH // 2, 276 + 324 / 2 - 14, SCREEN_WIDTH - 322, 286),
            )
        draw_dossier_panel(155, 168, SCREEN_WIDTH - 310, 98, title_bar=False)
        draw_dossier_panel(155, 76, SCREEN_WIDTH - 310, 82, title_bar=False)

        self.sheet_header.draw()
        self.report_txt.draw()
        if self.page_info.text:
            self.page_info.draw()
        self.findings_header.draw()
        self.findings_txt.draw()
        self.note_txt.draw()
        self.page_btn.draw()
        self.next_btn.draw()
