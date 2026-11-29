import argparse
from pathlib import Path

import arcade

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.audio_manager import AudioManager
from core.entities import GameState
from core.event_bus import EventBus
from core.logging_config import get_logger
from data.asset_loader import AsyncAssetLoader
from data.config_loader import get_game_config
from data.db_manager import DatabaseManager
from data.precache import ensure_precached, run_precache_cli
from data.repositories import SceneRepository
from ui.duty_desk_scene import iter_desk_outline_warm_jobs
from ui.views.court_view import CourtView
from ui.views.duty_view import DutyView
from ui.views.evening_view import EveningView
from ui.views.intro_view import IntroCutsceneView
from ui.views.loading_view import LoadingView
from ui.views.menu_and_ending_view import EndingView, StartMenuView
from ui.views.morning_report_view import MorningReportView
from ui.widgets import register_soviet_fonts

_SCREEN_CFG = get_game_config().get("screen", {})
SCREEN_WIDTH = int(_SCREEN_CFG.get("width", 1280))
SCREEN_HEIGHT = int(_SCREEN_CFG.get("height", 720))
SCREEN_TITLE = str(_SCREEN_CFG.get("title", "Свидетели Колобка — Совхоз «Заря-12» (1986)"))

ROOT_DIR = Path(__file__).resolve().parent

logger = get_logger(__name__)


def _parse_cli_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Свидетели Колобка — Совхоз «Заря-12» (1986)")
    parser.add_argument(
        "--precache",
        action="store_true",
        help="Только прогреть ресурсы (байткод, импорты, шрифты, текст, БД) и выйти",
    )
    parser.add_argument(
        "--skip-precache",
        action="store_true",
        help="Не выполнять прогрев перед запуском окна",
    )
    return parser.parse_args()


class DetectiveGameWindow(arcade.Window):
    """Главное окно: связывает шину событий, шрифты, контроллеры и экраны."""

    def __init__(self):
        super().__init__(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
        self.root_dir = ROOT_DIR
        self.bus = EventBus()
        self.repo = SceneRepository(self.root_dir)
        register_soviet_fonts(self.repo.get_font_dir())

        self.db = DatabaseManager(self.root_dir / "data" / "game.db")
        self.loader = AsyncAssetLoader(self.repo.asset_dir)
        self.loader.queue_all_assets()
        self.loader.warm_procedural_textures()
        self.audio = AudioManager(self.repo.asset_dir)

        self.flow_ctrl = GameFlowController(self.bus, self.repo, self.db)
        self.inter_ctrl: InterrogationController | None = None
        self.desk_ctrl: DeskAndEveningController | None = None

        self._duty_view: DutyView | None = None
        self._duty_warm_scheduled = False

        self.bus.subscribe("PHASE_CHANGED", self._on_phase_changed)
        self.bus.subscribe("GAME_ENDED", self._on_game_ended)

        self._show_loading()

    def _show_loading(self) -> None:
        """Экран-кэш: до меню прогреваются картотеки, тексты, звуки и ареолы."""
        self.audio.stop_current()
        self._duty_view = None
        self._cancel_duty_warm()
        self.show_view(
            LoadingView(
                self.loader,
                self.open_main_menu,
                screen_size=(SCREEN_WIDTH, SCREEN_HEIGHT),
                audio=self.audio,
                desk_jobs=iter_desk_outline_warm_jobs(self.repo, self.loader),
            )
        )

    def open_main_menu(self) -> None:
        self.audio.stop_current()
        self._duty_view = None
        self._cancel_duty_warm()
        self.show_view(
            StartMenuView(self.flow_ctrl, self.db, self._on_session_ready, loader=self.loader)
        )

    def _on_session_ready(self, state: GameState) -> None:
        self.inter_ctrl = InterrogationController(self.bus, state)
        self.desk_ctrl = DeskAndEveningController(self.bus, state, self.db)
        self._duty_view = None
        self._preload_court_textures(state)
        self._warm_duty_view_sync()
        self._switch_to_phase(state.phase)
        self._schedule_duty_warm()

    def _preload_court_textures(self, state: GameState) -> None:
        try:
            layout = self.repo.get_court_layout()
            if layout:
                self.loader.preload_court_textures(set(state.characters.keys()), layout)
        except Exception as exc:
            logger.warning("Не удалось предзагрузить текстуры суда: %s", exc)

    def _schedule_duty_warm(self) -> None:
        if self._duty_warm_scheduled:
            return
        self._duty_warm_scheduled = True
        arcade.schedule(self._warm_duty_view, 0.8)

    def _cancel_duty_warm(self) -> None:
        if self._duty_warm_scheduled:
            try:
                arcade.unschedule(self._warm_duty_view)
            except Exception:
                pass
            self._duty_warm_scheduled = False

    def _warm_duty_view_sync(self) -> None:
        """Строит DutyView до старта заставки, пока музыка ещё не играет."""
        self._cancel_duty_warm()
        state = self.flow_ctrl.state
        if self._duty_view is not None or state is None:
            return
        try:
            self._get_duty_view(state)
        except Exception as exc:
            logger.warning("Прогрев DutyView не удался: %s", exc)

    def _warm_duty_view(self, _dt: float) -> None:
        self._duty_warm_scheduled = False
        self._warm_duty_view_sync()

    def _get_duty_view(self, state: GameState) -> DutyView:
        if self._duty_view is None:
            self._duty_view = DutyView(
                self.bus,
                state,
                self.repo,
                self.loader,
                self.audio,
                self.flow_ctrl,
                self.inter_ctrl,
                self.desk_ctrl,
            )
        return self._duty_view

    def _on_phase_changed(self, ev) -> None:
        self._switch_to_phase(ev.payload.get("phase", "morning_report"))

    def _on_game_ended(self, _ev) -> None:
        self.audio.stop_current()
        if self.flow_ctrl.state:
            self.show_view(
                EndingView(self.flow_ctrl.state, self.open_main_menu, loader=self.loader)
            )

    def _switch_to_phase(self, phase: str) -> None:
        state = self.flow_ctrl.state
        if not state:
            return
        if not self.inter_ctrl:
            self.inter_ctrl = InterrogationController(self.bus, state)
        if not self.desk_ctrl:
            self.desk_ctrl = DeskAndEveningController(self.bus, state, self.db)

        if phase == "intro":
            self.show_view(IntroCutsceneView(self.loader, self.audio, self.flow_ctrl.finish_intro))
            self._schedule_duty_warm()
        elif phase == "morning_report":
            self.show_view(
                MorningReportView(
                    state, self.audio, self.flow_ctrl.finish_morning_report, loader=self.loader
                )
            )
            self._schedule_duty_warm()
        elif phase == "morning_council":
            self.show_view(
                CourtView(
                    state, self.repo, self.loader, self.flow_ctrl, bus=self.bus, audio=self.audio
                )
            )
        elif phase == "day_duty":
            self.show_view(self._get_duty_view(state))
        elif phase == "evening":
            self.show_view(
                EveningView(state, self.loader, self.audio, self.flow_ctrl, self.desk_ctrl)
            )
        elif phase == "ending":
            self.audio.stop_current()
            self._duty_view = None
            self._cancel_duty_warm()
            self.show_view(EndingView(state, self.open_main_menu, loader=self.loader))

    def on_close(self) -> None:
        self._cancel_duty_warm()
        self.audio.shutdown()
        self.loader.shutdown()
        super().on_close()


def main() -> None:
    args = _parse_cli_args()
    if args.precache:
        run_precache_cli()
        return
    if not args.skip_precache:
        try:
            ensure_precached(ROOT_DIR)
        except Exception as exc:
            logger.warning("Прекэш перед запуском не удался: %s", exc)
    DetectiveGameWindow()
    arcade.run()


if __name__ == "__main__":
    main()