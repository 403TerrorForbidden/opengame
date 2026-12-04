# -*- coding: utf-8 -*-
"""Экран загрузки «Заря-12» (v4): прогрев ассетов, текстов и звука до старта.

Пока игрок смотрит на экран загрузки, параллельно с чтением PNG-ассетов
делается прендер первых текстов тяжёлых экранов (интро, дежурный стол,
Совет) через warm_texts(), а затем пошагово прогреваются все звуки
(warm_all) и инициализируется аудио-драйвер (prime_audio_driver). В
результате конструкторы IntroCutsceneView и DutyView, которые в холодном
прогоне стоят ~600 мс каждый, находят готовые шрифтовые объекты и текстуры
в кэшах CrispText, а первый звук в заставке не заикается.

Контракт: LoadingView(loader, on_done, screen_size=..., audio=None).
Ошибки колбэка on_done НЕ проглатываются: они печатаются в консоль
(полный traceback) и показываются прямо на экране загрузки.
"""

import gc
import traceback

import arcade

from core.logging_config import get_logger
from ui.crisp_text import CrispText, warm_texts
from ui.widgets.palette import (
    FONT_BOOK,
    FONT_BODY,
    FONT_HEADER,
    FONT_MONO,
    FONT_POSTER,
    PALETTE,
)

logger = get_logger(__name__)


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
            width=self.w - 160,
            font_name=FONT_MONO,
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
        try:
            self._preload_court_portraits()
        except Exception:
            pass

    def _preload_court_portraits(self) -> None:
        """Прогрев портретов Совета в фоне (до первого построения CourtView).

        preload_court_textures() раньше нигде не вызывался, и каждый портрет
        обрабатывался (PIL: crop/flip/brightness) синхронно при первой сборке
        утреннего Совета. Здесь он ставится в фоновый пул лоадера заранее.
        """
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

    def _materialize_step(self) -> None:
        """Пошагово декодирует готовые PNG-байты в текстуры (CPU), чтобы не блокировать кадр."""
        try:
            self._mat_done, self._mat_total = self.loader.materialize_step(6)
        except Exception as exc:
            logger.warning("materialize_step: %s", exc)
            self._mat_done, self._mat_total = 1, 1

    def _gpu_step(self) -> None:
        """Пошагово заливает готовые текстуры в GPU-атлас, убирая фризы первого показа."""
        try:
            self._gpu_done, self._gpu_total = self.loader.gpu_warm_step(8)
        except Exception as exc:
            logger.warning("gpu_warm_step: %s", exc)
            self._gpu_done, self._gpu_total = 1, 1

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

    def _audio_step(self) -> None:
        """Синтез/декод всех звуков — в фоновый пул лоадера (вне кадра).

        Раньше warm_all() вызывался синхронно на главном потоке по 2 звука за кадр:
        генерация numpy-синтеза (12-16 с @ 22050 Гц) + запись WAV + декод pyglet
        давали подфризы кадров экрана загрузки. Теперь пул делает это сам, а здесь
        только честный прогресс и прайм драйвера, когда всё уже в кэше.
        """
        if self.audio is None:
            self._audio_primed = True
            return
        for name in self._audio_names:
            if name in self._audio_submitted:
                continue
            self._audio_submitted.add(name)
            # ЕДИНАЯ система прогрева: coordinator принимает ТОЛЬКО позиционные
            # аргументы (контракт пула). Передача only=kwargs ломала прогрев всех
            # 16 звуков (submit() got an unexpected keyword argument 'only') и
            # звук синтезировался на главном потоке при первом play_* = фриз.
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
        """Общая готовность: байты + декод + GPU + тексты + звук (один честный процент)."""
        done, total = self._progress()
        if total <= 0:
            assets_frac = 1.0
        else:
            assets_frac = done / total
        mat_frac = 1.0 if self._mat_total <= 0 else self._mat_done / self._mat_total
        gpu_frac = 1.0 if self._gpu_total <= 0 else self._gpu_done / self._gpu_total
        text_total = len(self._warm_specs)
        text_frac = (self._warm_idx / text_total) if text_total else 1.0
        audio_total = self._audio_total + 1  # +1 за prime драйвера
        audio_frac = ((self._audio_done + (1 if self._audio_primed else 0)) / audio_total) if audio_total else 1.0
        frac = (assets_frac + mat_frac + gpu_frac + text_frac + audio_frac) / 5.0
        status = f"картотеки: {done}/{total}"
        if mat_frac < 1.0:
            status = f"подготовка текстур: {self._mat_done}/{self._mat_total}"
        if gpu_frac < 1.0:
            status = f"загрузка в видеопамять: {self._gpu_done}/{self._gpu_total}"
        if self._warm_idx < text_total:
            status = f"тексты отпечатаны: {self._warmed_count}/{text_total}"
        if self._audio_done < self._audio_total:
            status = f"звук: {self._audio_done}/{self._audio_total}"
        elif self._audio_total and not self._audio_primed:
            status = "настройка звука..."
        elif self._audio_primed and self._warm_idx >= text_total:
            status = f"всё готово: тексты {self._warmed_count}, звук {self._audio_done}"
        return frac, status

    def _finish(self) -> None:
        if self._finished or self._fatal:
            return
        gc.collect()
        gc.freeze()
        gc.set_threshold(100_000, 100, 100)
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
        if self._fatal:
            return
        if self._finished:
            return
        self._t_show += delta_time

        self._warm_per_frame = 4
        self._materialize_step()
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
            and not self._audio_names
            and self._audio_primed
        )
        assets_done, assets_total = self._progress()
        assets_ready = assets_total <= 0 or assets_done >= assets_total
        mat_ready = self._mat_total <= 0 or self._mat_done >= self._mat_total
        gpu_ready = self._gpu_total <= 0 or self._gpu_done >= self._gpu_total
        percent_done = all_done and assets_ready and mat_ready and gpu_ready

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
        frac, _status = self._combined_fraction()
        frac = min(1.0, max(0.0, frac))
        fill_w = int(bar_w * frac)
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