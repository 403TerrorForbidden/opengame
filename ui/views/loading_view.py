# -*- coding: utf-8 -*-
"""Экран загрузки «Заря-12» (v3): прогрев ассетов + прогрев шрифтовых текстур.

Пока игрок смотрит на экран загрузки, параллельно с чтением PNG-ассетов
делается предрендер первых текстов тяжёлых экранов (интро, дежурный стол,
Совет) через warm_texts(). В результате конструкторы IntroCutsceneView и
DutyView, которые в холодном прогоне стоят ~600 мс каждый, находят готовые
шрифтовые объекты и текстуры в кэшах CrispText и собираются за десятки мс.

Контракт не изменился: LoadingView(loader, on_done, screen_size=...).
"""

import time

import arcade

from ui.crisp_text import CrispText, warm_texts
from ui.widgets.palette import (
    FONT_BOOK,
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
)


def _build_warm_specs() -> list[dict]:
    """Спеки первых CrispText-рендеров тяжёлых экранов.

    Точный строгий матч сигнатуры (text/px/color/width/multiline/align) даёт
    попадание в _TEXTURE_CACHE; даже неточный матч всё равно греет
    _FONT_OBJ_CACHE и конвейер рендера — основную часть стоимости.
    """
    return [
        # --- интро (ui/views/intro_view.py): статичные тексты + размеры слайдов ---
        {
            "text": "Кликните мышью или нажмите ПРОБЕЛ для следующего кадра...",
            "font_size": 12,
            "font_name": FONT_MONO,
            "color": PALETTE["paper_dark"],
        },
        {
            "text": "Пропустить >>",
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["paper"],
        },
        {
            "text": "ЗАРЯ-12",
            "font_size": 19,
            "font_name": FONT_HEADER,
            "color": PALETTE["amber_dial"],
            "bold": True,
            "width": 800,
        },
        {
            "text": "Осень 1986 года. Посёлок Заря-12.",
            "font_size": 15,
            "font_name": FONT_BODY,
            "color": PALETTE["paper"],
            "width": 800,
            "multiline": True,
            "align": "center",
        },
        # --- дежурный стол (ui/hud/duty_hud.py) ---
        {
            "text": "ОКОШКО ДЕЖУРНОЙ ЧАСТИ",
            "font_size": 13,
            "font_name": FONT_HEADER,
            "color": PALETTE["red_dim"],
            "bold": True,
            "width": 342,
        },
        {
            "text": "ЗАЯВЛЕНИЕ ДЕЖУРНОМУ",
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["red_dim"],
            "bold": True,
        },
        {
            "text": "Стол [S]",
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["ink"],
        },
        {
            "text": "Конец смены >>",
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["paper"],
        },
        {
            "text": "ВЫСТРЕЛ",
            "font_size": 14,
            "font_name": FONT_POSTER,
            "color": PALETTE["paper"],
        },
        {
            "text": "Доверие: 000",
            "font_size": 12,
            "font_name": FONT_BOOK,
            "color": PALETTE["ink_soft"],
            "width": 160,
        },
        {
            "text": "Нервы: 000",
            "font_size": 12,
            "font_name": FONT_BOOK,
            "color": PALETTE["ink_soft"],
            "width": 154,
        },
        {
            "text": "12 / X / 1986",
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["ink"],
            "bold": True,
            "width": 410,
        },
        {
            "text": (
                "Перейти к оперстолу [S] / окошку [W]. "
                "Быстро: [N] Журнал, [M] Карта, [T] Телефон."
            ),
            "font_size": 12,
            "font_name": FONT_HEADER,
            "color": PALETTE["ink"],
        },
        # --- Совет (ui/views/court_view.py): шапка ---
        {
            "text": "СОВЕТ // ЗАРЯ-12",
            "font_size": 14,
            "font_name": FONT_HEADER,
            "color": PALETTE["ink"],
            "bold": True,
        },
    ]


class LoadingView(arcade.View):
    """Экран загрузки: держит окно живым, пока ассеты и текстуры греются."""

    def __init__(
        self,
        loader,
        on_done,
        screen_size=(1280, 720),
        min_show_sec: float = 0.8,
        max_wait_sec: float = 25.0,
        stall_sec: float = 8.0,
    ) -> None:
        super().__init__()
        self.loader = loader
        self._on_done = on_done
        self.w, self.h = int(screen_size[0]), int(screen_size[1])

        self._min_show = float(min_show_sec)
        self._max_wait = float(max_wait_sec)
        self._stall = float(stall_sec)

        self._t_show = 0.0
        self._last_progress = -1
        self._last_progress_t = 0.0
        self._finished = False

        self._warm_specs = _build_warm_specs()
        self._warm_idx = 0
        self._warmed_count = 0
        self._warm_per_frame = 4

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
        self.footer = CrispText(
            "РОВД // ЗАРЯ-12 · 1986",
            cx,
            40,
            PALETTE["ink_soft"],
            11,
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

    def _progress(self) -> tuple[int, int]:
        """(готово, всего) прямо по _futures — без завязки на форму ответов."""
        try:
            futures = getattr(self.loader, "_futures", None)
            if not futures:
                return 0, 0
            done = 0
            for fut in futures.values():
                if fut is not None and fut.done():
                    done += 1
            return done, len(futures)
        except Exception:
            return 0, 0

    def _warm_step(self) -> None:
        """Допечатывает по _warm_per_frame текстов за кадр, пока идёт загрузка."""
        while self._warm_idx < len(self._warm_specs) and self._warm_per_frame > 0:
            spec = self._warm_specs[self._warm_idx]
            try:
                warm_texts([spec])
                self._warmed_count += 1
            except Exception:
                pass
            self._warm_idx += 1
            self._warm_per_frame -= 1

    def _finish(self) -> None:
        if self._finished:
            return
        self._finished = True
        cb = self._on_done
        try:
            if cb:
                cb()
        except Exception:
            pass

    def on_update(self, delta_time: float) -> None:
        if self._finished:
            return
        self._t_show += delta_time

        self._warm_per_frame = 4
        self._warm_step()

        done, total = self._progress()
        if total <= 0:
            frac = 1.0
            status = "картотеки пусты — горячий запуск"
        else:
            frac = done / total
            status = f"картотеки: {done}/{total}"

        if frac >= 1.0 and self._warm_idx >= len(self._warm_specs):
            status = f"тексты отпечатаны: {self._warmed_count}"

        self.status.text = status
        self.percent.text = f"{int(frac * 100)}%"

        if frac != self._last_progress:
            self._last_progress = frac
            self._last_progress_t = self._t_show

        percent_done = frac >= 1.0
        stalled = (self._t_show - self._last_progress_t) >= self._stall
        expired = self._t_show >= self._max_wait

        if (percent_done and self._t_show >= self._min_show) or stalled or expired:
            self._finish()

    def on_draw(self) -> None:
        self.clear()
        arcade.draw_lrbt_rectangle_filled(0, self.w, 0, self.h, PALETTE["panel_dark"])

        m = 60
        arcade.draw_lrbt_rectangle_filled(
            m + 4, self.w - m + 4, m - 4, self.h - m + 4, (*PALETTE["shadow"], 220)
        )
        arcade.draw_lrbt_rectangle_filled(m, self.w - m, m, self.h - m, PALETTE["paper"])
        arcade.draw_lrbt_rectangle_outline(
            m + 12, self.w - m - 12, m + 12, self.h - m - 12, PALETTE["ink_soft"], 1
        )

        bar_w = self.w - 2 * (m + 80)
        bar_h = 18
        bar_x = (self.w - bar_w) // 2
        bar_y = self.h // 2 - 78
        arcade.draw_lrbt_rectangle_outline(
            bar_x, bar_x + bar_w, bar_y, bar_y + bar_h, PALETTE["ink_soft"], 1
        )
        done, total = self._progress()
        frac = 1.0 if total <= 0 else min(1.0, done / total)
        fill_w = int(bar_w * frac)
        if fill_w > 0:
            arcade.draw_lrbt_rectangle_filled(
                bar_x + 2, bar_x + 2 + fill_w, bar_y + 2, bar_y + bar_h - 2, PALETTE["red_dim"]
            )

        self.caption.draw()
        self.status.draw()
        self.percent.draw()
        self.footer.draw()