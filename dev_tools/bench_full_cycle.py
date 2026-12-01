# -*- coding: utf-8 -*-
"""Бенчмарк полного игрового цикла «Заря-12».

Замеряет реальный игровой цикл: меню -> новая сессия -> интро -> утренняя
сводка -> Совет -> дежурство -> вечер -> ночь -> следующий день -> ... ->
финал. Играется не инъекцией ввода, а прямыми вызовами контроллеров (как их
делают вьюхи), при этом каждая фаза реально конструируется и отрисовывается
в невидимом окне — так ловятся и тяжёлые конструкторы, и первый кадр
(загрузка/загрузка текстур), и фоновая логика.

Что замеряется по каждой фазе:
    construct_ms  — конструктор вьюхи (Build UI, тексты, спрайты);
    frames_ms     --frames кадров (on_update + on_draw), среднее за кадр;
    logic_ms      — игровые вызовы контроллеров за эту фазу
                    (у вечера сюда входит вся ночная симуляция).

Режимы:
    --mode full   — окно + вьюхи + логика (по умолчанию);
    --mode logic  — только контроллеры, без окна и вьюх (быстрая прикидка).

Примеры:
    python dev_tools/bench_full_cycle.py --purge
    python dev_tools/bench_full_cycle.py --mode logic --days 15
    python dev_tools/bench_full_cycle.py --frames 240 --days 8
"""

import argparse
import os
import sys
import time
import traceback
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.audio_manager import AudioManager
from core.event_bus import EventBus
from data.asset_loader import AsyncAssetLoader
from data.config_loader import get_game_config
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository
from ui.texture_loader import TextureLoader
from ui.views.court_view import CourtView
from ui.views.duty_view import DutyView
from ui.views.evening_view import EveningView
from ui.views.intro_view import IntroCutsceneView
from ui.views.menu_and_ending_view import EndingView, StartMenuView
from ui.views.morning_report_view import MorningReportView
from ui.widgets import register_soviet_fonts

try:
    from bench_cold_start import purge_pycache
except ImportError:
    try:
        from dev_tools.bench_cold_start import purge_pycache
    except ImportError:
        purge_pycache = None


SCREEN_CFG = get_game_config().get("screen", {})
SCREEN_WIDTH = int(SCREEN_CFG.get("width", 1280))
SCREEN_HEIGHT = int(SCREEN_CFG.get("height", 720))

INTERROGATION_STEPS_CAP = 12
OVERALL_TIMEOUT_SEC = 600.0


class _SilentAudio:
    """Заглушка аудио на случай, когда AudioManager не поднялся (нет устройства)."""

    def __getattr__(self, name):
        def _noop(*_args, **_kwargs):
            return None

        return _noop


class _EmptyView(arcade.View):
    """Пустая вьюха: показывается между фазами, чтобы сработали on_hide_view."""

    def on_draw(self) -> None:
        self.clear()


class FullCycleBench:
    """Прогон полного игрового цикла с пофазными замерами."""

    def __init__(self, args: argparse.Namespace) -> None:
        self.args = args
        self.rows: list[dict] = []
        self.ended = False
        self.night_total_ms = 0.0
        self.days_played = 0
        self.t_run0 = 0.0

        self.window: arcade.Window | None = None
        self.audio = None
        self.loader: TextureLoader | None = None

    # ------------------------------------------------------------------ setup

    def _setup_core(self) -> None:
        self.bus = EventBus()
        self.repo = SceneRepository(PROJECT_ROOT)
        register_soviet_fonts(self.repo.get_font_dir())

        self.db = DatabaseManager(PROJECT_ROOT / "data" / "bench_game.db")
        self.loader = TextureLoader(AsyncAssetLoader(self.repo.asset_dir))
        try:
            self.audio = AudioManager(self.repo.asset_dir)
        except Exception as exc:
            print(f"[bench] AudioManager не поднялся ({exc!r}), используется заглушка")
            self.audio = _SilentAudio()

        self.flow_ctrl = GameFlowController(self.bus, self.repo, self.db)
        self.inter_ctrl: InterrogationController | None = None
        self.desk_ctrl: DeskAndEveningController | None = None

        self.bus.subscribe("GAME_ENDED", self._on_game_ended)

    def _on_game_ended(self, _ev) -> None:
        self.ended = True

    def _warm_assets(self) -> float:
        """Греет ассеты синхронно и возвращает время в мс (аналог LoadingView)."""
        t0 = time.perf_counter()
        try:
            self.loader.queue_all_assets()
            self.loader.warm_procedural_textures()
            deadline = time.time() + 30.0
            while time.time() < deadline:
                done, total = self.loader.poll_ready()
                if total <= 0 or done >= total:
                    break
                time.sleep(0.02)
        except Exception as exc:
            print(f"[bench] прогрев ассетов упал: {exc!r}")
        return (time.perf_counter() - t0) * 1000.0

    def _setup_window(self) -> bool:
        try:
            self.window = arcade.Window(
                SCREEN_WIDTH,
                SCREEN_HEIGHT,
                "ZARYA BENCH",
                visible=False,
                vsync=False,
            )
            self.window.show_view(_EmptyView())
            return True
        except Exception as exc:
            print(f"[bench] окно не создалось ({exc!r}) — режим logic")
            self.window = None
            return False

    # ------------------------------------------------------------- measurement

    def _show(self, view) -> None:
        if self.window is not None:
            self.window.show_view(view)

    def _hide(self) -> None:
        if self.window is not None:
            self.window.show_view(_EmptyView())

    def _measure_view(self, factory) -> tuple[float, float]:
        """Конструирует вьюху, прогоняет --frames кадров. Возвращает (construct_ms, frames_ms)."""
        if self.window is None or self.args.mode == "logic":
            return 0.0, 0.0
        t0 = time.perf_counter()
        view = factory()
        construct_ms = (time.perf_counter() - t0) * 1000.0

        self._show(view)
        t1 = time.perf_counter()
        for _ in range(self.args.frames):
            update = getattr(view, "on_update", None)
            if callable(update):
                update(1.0 / 60.0)
            view.on_draw()
        frames_ms = (time.perf_counter() - t1) * 1000.0
        self._hide()
        return construct_ms, frames_ms

    def _record(self, day: int, phase: str, construct_ms: float, frames_ms: float, logic_ms: float) -> None:
        self.rows.append(
            {
                "day": day,
                "phase": phase,
                "construct_ms": construct_ms,
                "frames_ms": frames_ms,
                "avg_frame_ms": frames_ms / self.args.frames if self.args.frames else 0.0,
                "logic_ms": logic_ms,
            }
        )

    # ------------------------------------------------------------- logic steps

    def _ensure_session_ctrls(self, state) -> None:
        self.inter_ctrl = InterrogationController(self.bus, state)
        self.desk_ctrl = DeskAndEveningController(self.bus, state, self.db)
        try:
            layout = self.repo.get_court_layout()
            if layout:
                self.loader.preload_court_textures(set(state.characters.keys()), layout)
        except Exception as exc:
            print(f"[bench] предзагрузка текстур суда упала: {exc!r}")

    def _safe(self, fn, *args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except Exception:
            traceback.print_exc()
            return None

    def _step_intro(self) -> float:
        t0 = time.perf_counter()
        self._safe(self.flow_ctrl.finish_intro)
        return (time.perf_counter() - t0) * 1000.0

    def _step_morning_report(self) -> float:
        t0 = time.perf_counter()
        self._safe(self.flow_ctrl.finish_morning_report)
        return (time.perf_counter() - t0) * 1000.0

    def _step_council(self) -> float:
        t0 = time.perf_counter()
        self._safe(self.flow_ctrl.proceed_to_day_duty)
        return (time.perf_counter() - t0) * 1000.0

    def _step_duty(self) -> float:
        """Дежурство: цепочка допросов, как это делал бы игрок."""
        t0 = time.perf_counter()
        for _ in range(INTERROGATION_STEPS_CAP):
            if self.ended:
                break
            visitor = None
            if self.inter_ctrl is not None and hasattr(self.inter_ctrl, "call_next_in_queue"):
                visitor = self._safe(self.inter_ctrl.call_next_in_queue)
            if visitor is None:
                break
            topics = None
            if hasattr(self.inter_ctrl, "get_contextual_topics"):
                topics = self._safe(self.inter_ctrl.get_contextual_topics)
            if topics:
                topic_id = None
                first = topics[0]
                if isinstance(first, str):
                    topic_id = first
                elif isinstance(first, dict):
                    topic_id = first.get("id")
                elif isinstance(first, (tuple, list)) and first:
                    topic_id = first[0]
                if topic_id is not None and hasattr(self.inter_ctrl, "start_topic"):
                    self._safe(self.inter_ctrl.start_topic, topic_id)
            if hasattr(self.inter_ctrl, "apply_tactic"):
                self._safe(self.inter_ctrl.apply_tactic, "show_evidence", extra={})
            if hasattr(self.inter_ctrl, "resolve_current_incident"):
                self._safe(self.inter_ctrl.resolve_current_incident, True)
        self._safe(self.flow_ctrl.proceed_to_evening)
        return (time.perf_counter() - t0) * 1000.0

    def _step_evening(self) -> float:
        """Вечер: покупка в магазине + ПОЛНАЯ ночная симуляция."""
        t0 = time.perf_counter()
        if self.desk_ctrl is not None and hasattr(self.desk_ctrl, "buy_in_shop_detailed"):
            self._safe(self.desk_ctrl.buy_in_shop_detailed, "Книга")
        night_ms = 0.0
        if hasattr(self.flow_ctrl, "run_night_and_next_morning"):
            tn = time.perf_counter()
            self._safe(self.flow_ctrl.run_night_and_next_morning)
            night_ms = (time.perf_counter() - tn) * 1000.0
            self.night_total_ms += night_ms
            self.days_played += 1
        else:
            self._safe(self.flow_ctrl.proceed_to_next_day)
        logic_ms = (time.perf_counter() - t0) * 1000.0
        if night_ms:
            print(f"[bench] день {self.days_played}: ночь = {night_ms:.1f} ms")
        return logic_ms

    # -------------------------------------------------------------- main cycle

    def run(self) -> None:
        self.t_run0 = time.perf_counter()

        self._setup_core()
        warm_ms = self._warm_assets()
        print(f"[bench] прогрев ассетов: {warm_ms:.1f} ms")

        has_window = self._setup_window()
        if self.args.mode == "full" and not has_window:
            self.args.mode = "logic"

        if self.window is not None:
            try:
                c_ms, f_ms = self._measure_view(
                    lambda: StartMenuView(
                        self.flow_ctrl, self.db, self._on_bench_session_started, loader=self.loader
                    )
                )
                self._record(0, "start_menu", c_ms, f_ms, 0.0)
            except Exception:
                traceback.print_exc()

        try:
            self._run_days()
        except Exception:
            traceback.print_exc()
        finally:
            self._teardown()

        self._report(warm_ms)

    def _on_bench_session_started(self, _state) -> None:
        pass

    def _run_days(self) -> None:
        t0 = time.perf_counter()
        state = self._safe(self.flow_ctrl.start_new_game)
        session_ms = (time.perf_counter() - t0) * 1000.0
        if state is None:
            print("[bench] start_new_game() не вернул состояние — цикл невозможен")
            return
        self._ensure_session_ctrls(state)
        self._record(0, "new_game_session", 0.0, 0.0, session_ms)

        seen_phase_counts: dict[str, int] = {}
        while not self.ended:
            if time.perf_counter() - self.t_run0 > OVERALL_TIMEOUT_SEC:
                print("[bench] общий таймаут прервал цикл")
                break

            state = self.flow_ctrl.state or state
            phase = getattr(state, "phase", "") or ""
            if phase == "ending" or self.ended:
                break

            seen_phase_counts[phase] = seen_phase_counts.get(phase, 0) + 1
            if seen_phase_counts[phase] > self.args.days + 4:
                print(f"[bench] фаза '{phase}' зациклилась — стоп")
                break
            if self.args.days and self.days_played >= self.args.days and phase == "evening":
                print(f"[bench] лимит --days={self.args.days} достигнут")
                break

            day = max(1, self.days_played)
            try:
                if phase == "intro":
                    c_ms, f_ms = self._measure_view(
                        lambda: IntroCutsceneView(self.loader, self.audio, self.flow_ctrl.finish_intro)
                    )
                    logic_ms = self._step_intro()
                    self._record(day, "intro", c_ms, f_ms, logic_ms)
                elif phase == "morning_report":
                    c_ms, f_ms = self._measure_view(
                        lambda: MorningReportView(
                            state, self.audio, self.flow_ctrl.finish_morning_report, loader=self.loader
                        )
                    )
                    logic_ms = self._step_morning_report()
                    self._record(day, "morning_report", c_ms, f_ms, logic_ms)
                elif phase == "morning_council":
                    c_ms, f_ms = self._measure_view(
                        lambda: CourtView(
                            state, self.repo, self.loader, self.flow_ctrl,
                            bus=self.bus, audio=self.audio,
                        )
                    )
                    logic_ms = self._step_council()
                    self._record(day, "morning_council", c_ms, f_ms, logic_ms)
                elif phase == "day_duty":
                    c_ms, f_ms = self._measure_view(
                        lambda: DutyView(
                            self.bus, state, self.repo, self.loader, self.audio,
                            self.flow_ctrl, self.inter_ctrl, self.desk_ctrl,
                        )
                    )
                    logic_ms = self._step_duty()
                    self._record(day, "day_duty", c_ms, f_ms, logic_ms)
                elif phase == "evening":
                    c_ms, f_ms = self._measure_view(
                        lambda: EveningView(
                            state, self.loader, self.audio, self.flow_ctrl, self.desk_ctrl
                        )
                    )
                    logic_ms = self._step_evening()
                    self._record(day, "evening", c_ms, f_ms, logic_ms)
                else:
                    print(f"[bench] неизвестная фаза '{phase}' — стоп")
                    break
            except Exception:
                traceback.print_exc()
                break

            state = self.flow_ctrl.state or state
            if phase == getattr(state, "phase", None) and seen_phase_counts[phase] > 1:
                print(f"[bench] фаза '{phase}' не сменилась после логики — стоп")
                break

        if self.window is not None and (self.ended or getattr(self.flow_ctrl.state, "phase", "") == "ending"):
            state = self.flow_ctrl.state
            try:
                c_ms, f_ms = self._measure_view(
                    lambda: EndingView(state, self._on_bench_session_started, loader=self.loader)
                )
                self._record(max(1, self.days_played), "ending", c_ms, f_ms, 0.0)
            except Exception:
                traceback.print_exc()

    def _teardown(self) -> None:
        self._hide()
        try:
            if self.audio is not None and hasattr(self.audio, "shutdown"):
                self.audio.shutdown()
        except Exception:
            pass
        try:
            if self.loader is not None:
                self.loader.shutdown()
        except Exception:
            pass
        try:
            if self.window is not None:
                self.window.close()
        except Exception:
            pass

    # ------------------------------------------------------------------ report

    def _report(self, warm_ms: float) -> None:
        total_ms = (time.perf_counter() - self.t_run0) * 1000.0
        header = (
            f"{'день':>4} {'фаза':<18} {'construct':>10} {'frames':>10} "
            f"{'ms/кадр':>9} {'logic':>10}"
        )
        lines = [
            "",
            "=== BENCH FULL CYCLE (Zarya-12) ===",
            f"режим: {self.args.mode}, кадров/фазу: {self.args.frames}, дней: {self.days_played}",
            f"прогрев ассетов: {warm_ms:.1f} ms",
            header,
            "-" * len(header),
        ]
        for r in self.rows:
            lines.append(
                f"{r['day']:>4} {r['phase']:<18} {r['construct_ms']:>10.1f} "
                f"{r['frames_ms']:>10.1f} {r['avg_frame_ms']:>9.2f} {r['logic_ms']:>10.1f}"
            )

        sums: dict[str, float] = {}
        for r in self.rows:
            for k in ("construct_ms", "frames_ms", "logic_ms"):
                sums[k] = sums.get(k, 0.0) + r[k]
        lines.append("-" * len(header))
        lines.append(
            f"ИТОГО: construct={sums.get('construct_ms', 0):.1f} ms, "
            f"frames={sums.get('frames_ms', 0):.1f} ms, "
            f"logic={sums.get('logic_ms', 0):.1f} ms"
        )
        lines.append(f"НОЧНЫЕ СИМУЛЯЦИИ: {self.night_total_ms:.1f} ms за {self.days_played} дн.")
        lines.append(f"ПОЛНЫЙ ЦИКЛ: {total_ms:.1f} ms ({total_ms / 1000.0:.2f} s)")
        lines.append("=== END ===")

        text = "\n".join(lines)
        print(text)
        try:
            out = PROJECT_ROOT / "dev_tools" / "bench_full_cycle_report.txt"
            out.write_text(text + "\n", encoding="utf-8")
        except Exception:
            pass


def main() -> None:
    parser = argparse.ArgumentParser(description="Бенчмарк полного игрового цикла «Заря-12»")
    parser.add_argument("--mode", choices=("full", "logic"), default="full")
    parser.add_argument("--frames", type=int, default=120, help="кадров (on_update+on_draw) на фазу")
    parser.add_argument("--days", type=int, default=12, help="максимум игровых дней")
    parser.add_argument("--purge", action="store_true", help="снести весь __pycache__ перед прогоном")
    args = parser.parse_args()

    if args.purge:
        if purge_pycache is not None:
            purge_pycache(PROJECT_ROOT)
        else:
            import shutil

            for dirpath, dirnames, _filenames in os.walk(PROJECT_ROOT):
                if any(part in dirpath for part in (".git", "venv", ".venv", "node_modules")):
                    dirnames[:] = []
                    continue
                for d in list(dirnames):
                    if d == "__pycache__":
                        shutil.rmtree(Path(dirpath) / d, ignore_errors=True)
                        dirnames.remove(d)
            print("[bench] __pycache__ снесён")

    FullCycleBench(args).run()


if __name__ == "__main__":
    main()