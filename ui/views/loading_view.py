# -*- coding: utf-8 -*-
"""Экран загрузки «Заря-12» (v4): прогрев ассетов, текстов и звука до старта.

Контракт: LoadingView(loader, on_done, screen_size=..., audio=None).
Ошибки колбэка on_done НЕ проглатываются: они печатаются в консоль
(полный traceback) и показываются прямо на экране загрузки.
"""

from __future__ import annotations

import gc
import traceback

import arcade

from core.logging_config import get_logger
from ui.crisp_text import CrispText, warm_texts
from ui.widgets.palette import (
    FONT_BODY,
    FONT_BOOK,
    FONT_HEADER,
    FONT_MONO,
    PALETTE,
)

logger = get_logger(__name__)


def _build_warm_specs() -> list[dict]:
    """Спеки реальных CrispText-рендеров первых экранов под новый UI."""
    from data.config_loader import get_ui_layout_section
    from ui.views.intro_view import INTRO_SLIDES

    specs = [
        {
            "text": "Клик или ПРОБЕЛ — следующий кадр",
            "font_size": 12,
            "font_name": FONT_MONO,
            "color": PALETTE["paper_dark"],
        },
        {
            "text": "Пропустить",
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["paper"],
        },
    ]
    panel = get_ui_layout_section("intro").get("text_panel_rect", [140, 68, 1000, 148])
    panel_w = min(1000, max(560, int(panel[2]))) if isinstance(panel, (list, tuple)) else 1000
    for slide in INTRO_SLIDES:
        specs.append(
            {
                "text": slide["title"],
                "font_size": 18,
                "font_name": FONT_HEADER,
                "color": PALETTE["amber_dial"],
                "bold": True,
                "width": max(400, panel_w - 56),
            }
        )
        specs.append(
            {
                "text": slide["text"],
                "font_size": 15,
                "font_name": FONT_BODY,
                "color": PALETTE["paper"],
                "width": max(400, panel_w - 72),
                "multiline": True,
                "align": "center",
            }
        )
    specs.extend(
        [
            {
                "text": "Окошко дежурной части",
                "font_size": 12,
                "font_name": FONT_HEADER,
                "color": PALETTE["red_dim"],
                "bold": True,
            },
            {
                "text": "К столу",
                "font_size": 12,
                "font_name": FONT_HEADER,
                "color": PALETTE["paper"],
            },
            {
                "text": "Завершить смену",
                "font_size": 12,
                "font_name": FONT_HEADER,
                "color": PALETTE["paper"],
            },
            {
                "text": "Выстрел (4)",
                "font_size": 12,
                "font_name": FONT_HEADER,
                "color": PALETTE["paper"],
            },
            {
                "text": "Доверие: Спокоен",
                "font_size": 12,
                "font_name": FONT_BOOK,
                "color": PALETTE["ink_soft"],
            },
            {
                "text": "Выдержка: Спокоен",
                "font_size": 12,
                "font_name": FONT_BOOK,
                "color": PALETTE["ink_soft"],
            },
            {
                "text": "Утренний Совет · Акт 1 из 3 · Смена 1  ·  Настроение: спокойное",
                "font_size": 15,
                "font_name": FONT_HEADER,
                "color": PALETTE["paper"],
                "bold": True,
            },
            {
                "text": "Изгнать жителя (две трети за)",
                "font_size": 12,
                "font_name": FONT_BOOK,
                "color": PALETTE["paper"],
            },
            {
                "text": "Уличить прямой уликой",
                "font_size": 12,
                "font_name": FONT_BOOK,
                "color": PALETTE["ink"],
            },
            {
                "text": "В дежурную часть",
                "font_size": 13,
                "font_name": FONT_HEADER,
                "color": PALETTE["paper"],
            },
            {
                "text": "Улики [E]",
                "font_size": 12,
                "font_name": FONT_HEADER,
                "color": PALETTE["amber_dial"],
            },
            {
                "text": "Закрыть [E]",
                "font_size": 12,
                "font_name": FONT_HEADER,
                "color": PALETTE["amber_dial"],
            },
        ]
    )
    return specs


class LoadingView(arcade.View):
    """Экран загрузки: держит окно живым, пока ассеты, тексты и звук греются."""

    def __init__(
        self,
        loader,
        on_done,
        screen_size=(1280, 720),
        audio=None,
        min_show_sec: float = 0.8,
        max_wait_sec: float = 25.0,
        stall_sec: float = 8.0,
    ) -> None:
        super().__init__()
        self.loader = loader
        self._on_done = on_done
        self.audio = audio
        self.w, self.h = int(screen_size[0]), int(screen_size[1])

        self._min_show = float(min_show_sec)
        self._max_wait = float(max_wait_sec)
        self._stall = float(stall_sec)

        self._t_show = 0.0
        self._last_progress = -1.0
        self._last_progress_t = 0.0
        self._finished = False
        self._fatal: str | None = None
        self._fatal_detail: str = ""

        self._warm_specs = _build_warm_specs()
        self._warm_idx = 0
        self._warmed_count = 0
        self._warm_per_frame = 4

        self._mat_done = 0
        self._mat_total = 0
        self._gpu_done = 0
        self._gpu_total = 0

        self._audio_names: list[str] = []
        if audio is not None:
            try:
                self._audio_names = list(audio.pending_warm_sounds())
            except Exception:
                self._audio_names = []
        self._audio_total = len(self._audio_names)
        self._audio_done = 0
        self._audio_primed = False
        self._audio_submitted: set[str] = set()

        cx, cy = self.w // 2, self.h // 2
        self.caption = CrispText(
            "ПОДГОТОВКА ДЕЛА",
            cx,
            cy + 40,
            PALETTE["ink"],
            22,
            anchor_x="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.status = CrispText(
            "чтение картотек...",
            cx,
            cy,
            PALETTE["ink_soft"],
            13,
            anchor_x="center",
            font_name=FONT_MONO,
        )
        self.percent = CrispText(
            "0%",
            cx,
            cy - 46,
            PALETTE["red_dim"],
            16,
            anchor_x="center",
            bold=True,
            font_name=FONT_HEADER,
        )
        self.error_text = CrispText(
            "",
            cx,
            cy - 110,
            PALETTE["stamp_red"],
            12,
            anchor_x="center",
            anchor_y="top",
            align="center",
            multiline=True,
            width=max(240, self.w - 160),
            font_name=FONT_MONO,
        )
        self.footer = CrispText(
            "РОВД · ЗАРЯ-12 · 1986",
            cx,
            40,
            PALETTE["ink_soft"],
            12,
            anchor_x="center",
            font_name=FONT_MONO,
        )

    # ------------------------------------------------------------- lifecycle

    def on_show_view(self) -> None:
        self._t_show = 0.0
        try:
            self.loader.queue_all_assets()
        except Exception:
            pass
        try:
            self.loader.warm_procedural_textures()
        except Exception:
            pass
        try:
            self._preload_court_portraits()
        except Exception:
            pass

    def _preload_court_portraits(self) -> None:
        """Прогрев портретов Совета в фоне (до первого построения CourtView)."""
        from data.config_loader import get_court_layout

        layout = get_court_layout()
        names = {
            str(cfg.get("name"))
            for cfg in layout.values()
            if isinstance(cfg, dict) and cfg.get("name")
        }
        if names:
            count = self.loader.preload_court_textures(names, layout)
            logger.info("Прогрев портретов Совета поставлен в фон: %d", count)

    def _progress(self) -> tuple[int, int]:
        try:
            poll = getattr(self.loader, "poll_ready", None)
            if poll is not None:
                result = poll()
                if result is not None:
                    return tuple(result)
            source = getattr(self.loader, "source", None)
            futures = getattr(source, "_futures", {})
            done = sum(1 for fut in futures.values() if fut is not None and fut.done())
            return done, len(futures)
        except Exception:
            return 0, 0

    def _materialize_step(self) -> None:
        try:
            self._mat_done, self._mat_total = self.loader.materialize_step(6)
        except Exception as exc:
            logger.warning("materialize_step: %s", exc)

    def _gpu_step(self) -> None:
        try:
            self._gpu_done, self._gpu_total = self.loader.gpu_warm_step(8)
        except Exception as exc:
            logger.warning("gpu_warm_step: %s", exc)

    def _warm_step(self) -> None:
        while self._warm_idx < len(self._warm_specs) and self._warm_per_frame > 0:
            spec = self._warm_specs[self._warm_idx]
            try:
                warm_texts([spec])
                self._warmed_count += 1
            except Exception:
                pass
            self._warm_idx += 1
            self._warm_per_frame -= 1

    def _audio_step(self) -> None:
        if self.audio is None:
            self._audio_primed = True
            return
        for name in self._audio_names:
            if name in self._audio_submitted:
                continue
            self._audio_submitted.add(name)
            warm = getattr(self.loader, "warm", None)
            try:
                if warm is not None:
                    warm.submit_bg(self.audio.warm_all, name)
                else:
                    self.loader.source.submit(self.audio.warm_all, name)
            except Exception as exc:
                logger.warning("Прогрев звука %s не поставлен в фон: %s", name, exc)
        try:
            pending = self.audio.pending_warm_sounds()
        except Exception:
            pending = []
        self._audio_done = max(self._audio_done, self._audio_total - len(pending))
        if not pending and not self._audio_primed:
            try:
                self.audio.prime_audio_driver()
            except Exception as exc:
                logger.warning("prime_audio_driver: %s", exc)
            self._audio_primed = True

    def _combined_fraction(self) -> tuple[float, str]:
        done, total = self._progress()
        assets_frac = 1.0 if total <= 0 else done / total
        mat_frac = 1.0 if self._mat_total <= 0 else self._mat_done / self._mat_total
        gpu_frac = 1.0 if self._gpu_total <= 0 else self._gpu_done / self._gpu_total
        text_total = len(self._warm_specs)
        text_frac = (self._warm_idx / text_total) if text_total else 1.0
        audio_total = self._audio_total + 1
        audio_frac = (
            ((self._audio_done + (1 if self._audio_primed else 0)) / audio_total)
            if audio_total
            else 1.0
        )
        frac = (assets_frac + mat_frac + gpu_frac + text_frac + audio_frac) / 5.0
        status = f"картотеки: {done} из {total}"
        if mat_frac < 1.0:
            status = f"подготовка текстур: {self._mat_done} из {self._mat_total}"
        if gpu_frac < 1.0:
            status = f"загрузка в видеопамять: {self._gpu_done} из {self._gpu_total}"
        if self._warm_idx < text_total:
            status = f"тексты отпечатаны: {self._warmed_count} из {text_total}"
        if self._audio_done < self._audio_total:
            status = f"звук: {self._audio_done} из {self._audio_total}"
        elif self._audio_total and not self._audio_primed:
            status = "настройка звука..."
        elif self._audio_primed and self._warm_idx >= text_total:
            status = f"всё готово: тексты {self._warmed_count}, звук {self._audio_done}"
        return frac, status

    def _finish(self) -> None:
        if self._finished or self._fatal:
            return
        gc.collect()
        cb = self._on_done
        if cb is None:
            self._finished = True
            return
        try:
            cb()
        except Exception:
            logger.exception("Ошибка построения экрана после загрузки")
            tb = traceback.format_exc(limit=6)
            self._fatal = "СБОЙ ПОСЛЕ ЗАГРУЗКИ — смотрите консоль"
            self._fatal_detail = tb
            self.percent.text = "!"
            self.error_text.text = self._fatal_detail

    def on_update(self, delta_time: float) -> None:
        if self._fatal or self._finished:
            return
        self._t_show += delta_time

        self._warm_per_frame = 4
        try:
            self.loader.poll_ready()
        except Exception:
            pass
        self._materialize_step()
        try:
            self.loader.drain_deferred(max_items=16)
        except Exception:
            pass
        self._gpu_step()
        self._warm_step()
        self._audio_step()

        frac, status = self._combined_fraction()

        self.status.text = status
        self.percent.text = f"{int(frac * 100)}%"

        if frac != self._last_progress:
            self._last_progress = frac
            self._last_progress_t = self._t_show

        all_done = (
            self._warm_idx >= len(self._warm_specs)
            and self._audio_done >= self._audio_total
            and self._audio_primed
        )
        assets_done, assets_total = self._progress()
        assets_ready = assets_total <= 0 or assets_done >= assets_total
        mat_ready = self._mat_total <= 0 or self._mat_done >= self._mat_total
        gpu_ready = self._gpu_total <= 0 or self._gpu_done >= self._gpu_total
        pending_deferred = getattr(self.loader, "pending_deferred", None)
        deferred_ready = pending_deferred is None or pending_deferred() == 0
        percent_done = all_done and assets_ready and mat_ready and gpu_ready and deferred_ready

        stalled = (self._t_show - self._last_progress_t) >= self._stall
        expired = self._t_show >= self._max_wait

        if percent_done:
            if self._t_show >= self._min_show:
                self._finish()
            return
        if expired:
            self._fatal = "ЗАГРУЗКА НЕ ЗАВЕРШИЛАСЬ"
            self._fatal_detail = (
                "Не удалось загрузить все ассеты за отведённое время. "
                "Проверьте файлы в assets и перезапустите игру."
            )
            self.percent.text = "!"
            self.error_text.text = self._fatal_detail
        elif stalled:
            self.status.text = "ожидание ассетов..."

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.w, 0, self.h, PALETTE["panel_dark"])

        m = 60
        arcade.draw_lrbt_rectangle_filled(
            m + 4, self.w - m + 4, m - 4, self.h - m + 4, (*PALETTE["shadow"], 220)
        )
        arcade.draw_lrbt_rectangle_filled(m, self.w - m, m, self.h - m, PALETTE["paper"])
        arcade.draw_lrbt_rectangle_outline(
            m + 14, self.w - m - 14, m + 14, self.h - m - 14, PALETTE["paper_rule"], 1
        )

        bar_w = max(200, self.w - 2 * (m + 96))
        bar_h = 16
        bar_x = (self.w - bar_w) // 2
        bar_y = self.h // 2 - 78
        arcade.draw_lrbt_rectangle_filled(bar_x, bar_x + bar_w, bar_y, bar_y + bar_h, PALETTE["paper_aged"])
        arcade.draw_lrbt_rectangle_outline(
            bar_x, bar_x + bar_w, bar_y, bar_y + bar_h, PALETTE["folder_dark"], 1
        )
        frac, _status = self._combined_fraction()
        frac = min(1.0, max(0.0, frac))
        fill_w = int((bar_w - 4) * frac)
        if fill_w > 0:
            arcade.draw_lrbt_rectangle_filled(
                bar_x + 2, bar_x + 2 + fill_w, bar_y + 2, bar_y + bar_h - 2, PALETTE["red_dim"]
            )

        self.caption.draw()
        self.status.draw()
        self.percent.draw()
        if self._fatal:
            self.error_text.draw()
        self.footer.draw()
