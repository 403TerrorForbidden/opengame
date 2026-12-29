"""Стартовое меню: архивная обложка дела № 14/86."""

from __future__ import annotations

import threading

import arcade

from controllers.game_flow_ctrl import GameFlowController
from data.config_loader import get_game_config
from data.db_manager import DatabaseManager
from ui.crisp_text import warm_objects
from ui.texture_loader import TextureLoader
from ui.views.case_instruction_view import CaseInstructionOverlay
from ui.views.start_menu_view_build import build_start_menu_widgets
from ui.widgets import PALETTE, draw_stamp_oval, draw_star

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
    """Стартовое меню: чистая обложка дела с удобной справкой и записью голоса."""

    def __init__(
        self,
        flow_ctrl: GameFlowController,
        db: DatabaseManager,
        on_game_started,
        loader: TextureLoader | None = None,
    ):
        super().__init__()
        self.flow_ctrl = flow_ctrl
        self.db = db
        self.on_game_started = on_game_started
        self.loader = loader
        self._texts_warm = False

        scr = get_game_config().get("screen", {})
        self.screen_w = int(scr.get("width", SCREEN_WIDTH))
        self.screen_h = int(scr.get("height", SCREEN_HEIGHT))
        build_start_menu_widgets(self)

    def _open_case_instruction(self) -> None:
        if self.case_instruction is None:
            self.case_instruction = CaseInstructionOverlay(self.screen_w, self.screen_h)
        self.case_instruction.open_view()
        self.show_brief = True

    def _refresh_voice_status(self, note: str = "") -> None:
        if self.voice_status is None:
            return
        if not _VOICE_OK or voice_recorder is None:
            self.voice_status.text = (
                f"Запись недоступна: {_VOICE_REASON}.\n"
                "Будет звучать синтетический сигнал дверного датчика."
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
            base = f"Голос записан ({dur:.1f} секунд) — «Следующий» звучит вашим голосом."
        else:
            base = "Записи нет — звучит сигнал дверного датчика."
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
            self.voice_rec_btn.set_label("Остановить запись")
        self._voice_thread = threading.Thread(target=self._voice_worker, daemon=True)
        self._voice_thread.start()

    def _voice_worker(self) -> None:
        stop = self._voice_stop
        raw = voice_recorder.record_manual(stop)
        self._voice_result = voice_recorder.finalize_voice(raw)

    def on_update(self, dt: float) -> None:
        if not self._texts_warm:
            self._texts_warm = warm_objects(self, budget_ms=5.0)
        if self.paper_tex is None and self.loader is not None:
            self.paper_tex = self.loader.get_cached_soviet_paper_texture(
                *self._paper_size, tone="paper"
            )
        if self._voice_thread is None or self._voice_thread.is_alive():
            return
        self._voice_thread = None
        self._voice_stop = None
        if self.voice_rec_btn is not None:
            self.voice_rec_btn.set_label("Записать")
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
        self._refresh_voice_status(f"Готово: {dur:.1f} секунд. Сохранено в дело.")

    def on_key_press(self, symbol: int, modifiers: int) -> None:
        if self.show_brief and self.case_instruction is not None:
            if self.case_instruction.on_key_press(symbol):
                self.show_brief = self.case_instruction.open
                return
        if symbol == arcade.key.ESCAPE and self.show_voice:
            if self._voice_stop is not None and not self._voice_stop.is_set():
                self._voice_stop.set()
            self.show_voice = False
        elif symbol == arcade.key.ESCAPE and self.show_brief:
            self.show_brief = False

    def on_mouse_motion(self, x: float, y: float, dx: float, dy: float) -> None:
        if self.show_voice:
            self.voice_modal.on_mouse_motion(x, y)
            for vb in (self.voice_rec_btn, self.voice_del_btn):
                if vb is not None:
                    vb.on_mouse_motion(x, y)
            return
        if self.show_brief:
            if self.case_instruction is not None:
                self.case_instruction.on_mouse_motion(x, y)
            return
        for b in self.buttons:
            b.on_mouse_motion(x, y)

    def on_mouse_press(self, x: float, y: float, button: int, modifiers: int) -> None:
        if self.show_voice:
            if self.voice_modal.close_btn.contains(x, y) or self.voice_modal.is_outside(x, y):
                if self._voice_stop is not None and not self._voice_stop.is_set():
                    self._voice_stop.set()
                self.show_voice = False
            elif self.voice_rec_btn is not None and self.voice_rec_btn.contains(x, y):
                self._toggle_voice_recording()
            elif self.voice_del_btn is not None and self.voice_del_btn.contains(x, y):
                if voice_recorder is not None:
                    try:
                        voice_recorder.delete_user_voice()
                    except Exception:
                        pass
                self._refresh_voice_status("Запись удалена.")
            return
        if self.show_brief:
            if self.case_instruction is not None:
                self.case_instruction.on_mouse_press(x, y)
                self.show_brief = self.case_instruction.open
            return
        for b in self.buttons:
            if not b.contains(x, y):
                continue
            if b.action_id == "new_game":
                state = self.flow_ctrl.start_new_game(publish_phase=False)
                self.on_game_started(state)
            elif b.action_id == "load_game":
                state = self.flow_ctrl.load_saved_game(slot_id=1, publish_phase=False)
                if state:
                    self.on_game_started(state)
                else:
                    self.info_text.text = (
                        "В картотеке нет сохранённого дела. Начните новую смену — и запись появится в архиве."
                    )
            elif b.action_id == "show_ach":
                achs = self.db.get_achievements()
                if achs:
                    names = ", ".join(a["title"] for a in achs[:3])
                    self.info_text.text = f"Грамоты и поощрения ({len(achs)}): {names}."
                else:
                    self.info_text.text = (
                        "Поощрений пока нет. Раскройте культ, завоюйте доверие жителей — и загляните на сеновал."
                    )
            elif b.action_id == "toggle_brief":
                self._open_case_instruction()
            elif b.action_id == "voice_setup":
                self.show_voice = True
                self._refresh_voice_status()
            elif b.action_id == "quit":
                arcade.exit()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.screen_w, 0, self.screen_h, PALETTE["panel_dark"])

        m = self.margin
        w, h = self.screen_w, self.screen_h
        arcade.draw_lrbt_rectangle_filled(
            m + 4, w - m + 4, m - 4, h - m - 4, (*PALETTE["shadow"], 220)
        )
        if self.paper_tex:
            arcade.draw_texture_rect(
                self.paper_tex, arcade.XYWH(w // 2, h // 2, w - m * 2, h - m * 2)
            )
        else:
            arcade.draw_lrbt_rectangle_filled(m, w - m, m, h - m, PALETTE["paper"])

        arcade.draw_lrbt_rectangle_outline(
            m + 14, w - m - 14, m + 14, h - m - 14, PALETTE["paper_rule"], 1
        )
        arcade.draw_lrbt_rectangle_filled(m, m + 12, m, h - m, PALETTE["folder_dark"])

        # Верхняя бордовая лента обложки
        banner_h = 78
        arcade.draw_lrbt_rectangle_filled(
            m, w - m, h - m - banner_h, h - m, PALETTE["banner_red"]
        )
        arcade.draw_line(m, h - m - banner_h, w - m, h - m - banner_h, PALETTE["gold"], 2)
        if self.emblem_tex:
            arcade.draw_texture_rect(
                self.emblem_tex, arcade.XYWH(m + 54, h - m - banner_h // 2, 64, 64)
            )
        else:
            draw_star(m + 46, h - m - banner_h // 2, 14, PALETTE["gold"])
        draw_star(w - m - 46, h - m - banner_h // 2, 14, PALETTE["gold"])

        self.banner_title.draw()
        self.banner_sub.draw()

        for line in self.grif_lines:
            line.draw()
        arcade.draw_line(m + 34, h - m - 236, m + 216, h - m - 236, PALETTE["paper_rule"], 1)

        self.title.draw()
        self.title_line.draw()
        if self.divider_tex:
            arcade.draw_texture_rect(self.divider_tex, arcade.XYWH(w // 2, h - 236, 520, 20))
        else:
            arcade.draw_line(w // 2 - 240, h - 236, w // 2 + 240, h - 236, PALETTE["red_dim"], 1)

        for b in self.buttons:
            b.draw()

        if self.seal_tex:
            arcade.draw_texture_rect(
                self.seal_tex, arcade.XYWH(self.emblem_pos[0], self.emblem_pos[1], 124, 124)
            )
        else:
            draw_stamp_oval(self.stamp_pos[0], self.stamp_pos[1] - 16, 98, 44, PALETTE["red_dim"])
            self.stamp_label.draw()
            self.stamp_sub.draw()
            self.stamp_date.draw()

        self.epigraph.draw()
        arcade.draw_line(140, 120, w - 140, 120, PALETTE["paper_rule"], 1)
        self.footer.draw()
        self.info_text.draw()

        if self.show_brief and self.case_instruction is not None:
            self.case_instruction.draw()

        if self.show_voice and self.voice_rec_btn is not None:
            self.voice_modal.draw_backdrop_and_frame()
            if self.voice_hint is not None:
                self.voice_hint.draw()
            if (
                self._voice_thread is not None
                and self._voice_thread.is_alive()
                and self.voice_status is not None
            ):
                arcade.draw_circle_filled(
                    self.voice_modal.content_rect.x + 24,
                    self.voice_status.y,
                    5,
                    PALETTE["stamp_red"],
                )
            if self.voice_status is not None:
                self.voice_status.draw()
            self.voice_rec_btn.draw()
            self.voice_del_btn.draw()
    def on_mouse_scroll(self, x: float, y: float, scroll_x: float, scroll_y: float) -> None:
        if self.show_brief and self.case_instruction is not None:
            self.case_instruction.on_mouse_scroll(x, y, scroll_x, scroll_y)
