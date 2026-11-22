import arcade
from core.audio_manager import AudioManager
from core.entities import GameState
from ui.widgets import UIButton

SCREEN_WIDTH = 1280
SCREEN_HEIGHT = 720


class MorningReportView(arcade.View):
    """Утренний отчёт перед Советом: красная шкала угрозы Культа и печатная машинка"""

    def __init__(self, state: GameState, audio: AudioManager, on_continue):
        super().__init__()
        self.state = state
        self.audio = audio
        self.on_continue = on_continue

        self.audio.play_music("day_ambient", volume=0.35)

        lines = state.night_log if state.night_log else ["Ночь прошла без происшествий."]
        self.full_report = "\n\n".join(f"• {ln}" for ln in lines)
        self.shown_chars = 0.0
        self.type_speed = 48.0
        self.click_sound_acc = 0.0

        rem_pct = max(0, state.ritual_max - state.ritual_progress)
        self.danger_title = arcade.Text(
            f"ТРЕВОГА: КУЛЬТУ КОЛОБКА ОСТАЛОСЬ ДО ЗАВЕРШЕНИЯ ОБРЯДА — {rem_pct}%",
            SCREEN_WIDTH // 2, SCREEN_HEIGHT - 55, (235, 68, 56), 14, anchor_x="center", bold=True
        )
        self.sheet_header = arcade.Text(
            f"УТРЕННЯЯ СВОДКА ДЕЖУРНОЙ ЧАСТИ // СМЕНА {state.day} ИЗ {state.max_days}",
            210, SCREEN_HEIGHT - 165, (135, 32, 26), 12, bold=True
        )
        self.report_txt = arcade.Text(
            "", 210, SCREEN_HEIGHT - 205, (32, 23, 15), 11, width=860, multiline=True, bold=True
        )
        self.next_btn = UIButton(
            SCREEN_WIDTH // 2 - 170, 38, 340, 44, "Перейти в зал Совета Деревни →", "next",
            bg_color=(45, 95, 62), hover_color=(58, 118, 78), text_color=(245, 235, 220), font_size=11
        )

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

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.shown_chars < len(self.full_report):
            self.shown_chars = float(len(self.full_report))
            self.report_txt.text = self.full_report
            return
        if self.next_btn.contains(x, y):
            self.on_continue()

    def on_key_press(self, key: int, modifiers: int) -> None:
        if key in (arcade.key.SPACE, arcade.key.ENTER):
            if self.shown_chars < len(self.full_report):
                self.shown_chars = float(len(self.full_report))
                self.report_txt.text = self.full_report
            else:
                self.on_continue()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, SCREEN_WIDTH, 0, SCREEN_HEIGHT, (18, 14, 11))

        # Красная шкала прогресса культа сверху экрана
        bar_x0, bar_x1 = 180, SCREEN_WIDTH - 180
        bar_y0, bar_y1 = SCREEN_HEIGHT - 115, SCREEN_HEIGHT - 82
        arcade.draw_lrbt_rectangle_filled(bar_x0, bar_x1, bar_y0, bar_y1, (48, 22, 20))
        fill_w = (bar_x1 - bar_x0) * (self.state.ritual_progress / max(1, self.state.ritual_max))
        arcade.draw_lrbt_rectangle_filled(bar_x0, bar_x0 + fill_w, bar_y0, bar_y1, (195, 38, 32))
        arcade.draw_lrbt_rectangle_outline(bar_x0, bar_x1, bar_y0, bar_y1, (220, 180, 140), 2)
        self.danger_title.draw()

        # Машинописный лист сводки
        arcade.draw_lrbt_rectangle_filled(180, SCREEN_WIDTH - 180, 105, SCREEN_HEIGHT - 135, (218, 202, 172))
        arcade.draw_lrbt_rectangle_outline(180, SCREEN_WIDTH - 180, 105, SCREEN_HEIGHT - 135, (46, 34, 22), 3)
        arcade.draw_line(200, SCREEN_HEIGHT - 178, SCREEN_WIDTH - 200, SCREEN_HEIGHT - 178, (135, 42, 34), 2)

        self.sheet_header.draw()
        self.report_txt.draw()
        self.next_btn.draw()
