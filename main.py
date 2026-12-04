import gc
import os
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
from data.repositories import SceneRepository
from ui.audio_backend import use_arcade_audio
from ui.texture_loader import TextureLoader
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

logger = get_logger(__name__)


class DetectiveGameWindow(arcade.Window):
    """Главное окно: связывает шину событий, шрифты, контроллеры и экраны."""

    def __init__(self):
        super().__init__(SCREEN_WIDTH, SCREEN_HEIGHT, SCREEN_TITLE)
        try:
            # ВАЖНО: arcade.ctx НЕ существует в arcade 3.3.3 — корректный доступ через self.ctx.
            # Раньше это молча падало в except и атлас оставался 512x512 с auto_resize
            # (периодические фризы-передвоения атласа прямо в геймплее).
            # default_atlas создаётся лениво, поэтому задать размер нужно ДО первого обращения.
            # Рабочий набор игры: ~40 портретов суда + контуры + фоны + тексты
            # (после экранного даунскейла ~150-200 МБ). 8192x8192 = 268 МБ — влезает
            # без единого авто-ресайза (каждый ресайз = полная перевыделение атласа).
            self.ctx.atlas_size = (8192, 8192)
        except Exception:
            pass
        self.root_dir = Path(__file__).resolve().parent
        self.bus = EventBus()
        self.repo = SceneRepository(self.root_dir)
        register_soviet_fonts(self.repo.get_font_dir())

        self.db = DatabaseManager(self.root_dir / "data" / "game.db")
        self.asset_source = AsyncAssetLoader(self.repo.asset_dir)
        self.loader = TextureLoader(self.asset_source)
        self.loader.queue_all_assets()
        self.loader.warm_procedural_textures()
        use_arcade_audio()
        self.audio = AudioManager(self.repo.asset_dir)

        self.flow_ctrl = GameFlowController(self.bus, self.repo, self.db)
        self.inter_ctrl: InterrogationController | None = None
        self.desk_ctrl: DeskAndEveningController | None = None
        self._duty_view: DutyView | None = None
        self._duty_state_key: int | None = None
        self._court_view: CourtView | None = None
        self._court_state_key: int | None = None
        self._court_prewarm_scheduled = False
        self._court_prewarm_delay = 0.0

        # ГЛОБАЛЬНЫЙ drain: раньше drain_deferred() вызывали только court/duty/morning_report.
        # Вьюхи evening/ending/start_menu/raid ставят фьючерсы бумаг/виньеток/обводок,
        # но не имеют on_update — фьючерсы НЕ СОБИРАЛИСЬ, пока показаны эти экраны,
        # и текстуры материализовывались с опозданием на несколько экранов.
        self._loader_drain_scheduled = False
        try:
            arcade.schedule(self._loader_drain_tick, 1.0 / 30.0)
            self._loader_drain_scheduled = True
        except Exception as exc:
            logger.warning("global drain schedule: %s", exc)

        self.bus.subscribe("PHASE_CHANGED", self._on_phase_changed)
        self.bus.subscribe("GAME_ENDED", self._on_game_ended)

        self.open_loading()

    def _loader_drain_tick(self, _dt: float) -> None:
        """Дешёвый глобальный тик: собирает готовые фоновые текстуры вне кадра отрисовки."""
        try:
            self.loader.drain_deferred(max_items=1)
        except Exception:
            pass

    def open_loading(self) -> None:
        """Экран загрузки: греет ассеты, тексты и звук, затем открывает меню."""
        self.audio.stop_current()
        self.show_view(
            LoadingView(
                self.loader,
                self.open_main_menu,
                screen_size=(self.width, self.height),
                audio=self.audio,
            )
        )

    def open_main_menu(self) -> None:
        gc.collect()
        gc.freeze()
        self.audio.stop_current()
        self.show_view(
            StartMenuView(self.flow_ctrl, self.db, self._on_session_ready, loader=self.loader)
        )

    def _on_session_ready(self, state: GameState) -> None:
        self.inter_ctrl = InterrogationController(self.bus, state)
        self.desk_ctrl = DeskAndEveningController(self.bus, state, self.db)
        self._preload_court_textures(state)
        self._switch_to_phase(state.phase)

    def _preload_court_textures(self, state: GameState) -> None:
        try:
            layout = self.repo.get_court_layout()
            if layout:
                self.loader.preload_court_textures(set(state.characters.keys()), layout)
        except Exception as exc:
            logger.warning("Не удалось предзагрузить текстуры суда: %s", exc)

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
        elif phase == "morning_report":
            self.show_view(
                MorningReportView(
                    state, self.audio, self.flow_ctrl.finish_morning_report, loader=self.loader
                )
            )
        elif phase == "morning_council":
            self._start_duty_prewarm()
            # Переиспользуем предсобранный во время дежурства CourtView (тот же state).
            if self._court_view is not None and self._court_state_key == id(state):
                self._unschedule_court_prewarm()
                self.show_view(self._court_view)
            else:
                self.show_view(
                    CourtView(
                        state, self.repo, self.loader, self.flow_ctrl, bus=self.bus, audio=self.audio
                    )
                )
        elif phase == "day_duty":
            self._unschedule_duty_warm()
            self._schedule_court_prewarm()
            state_key = id(state)
            if self._duty_view is None or self._duty_state_key != state_key:
                self._duty_view = self._make_duty_view(state, deferred_warm=False)
                self._duty_state_key = state_key
            else:
                self._duty_view.prepare_day()
            self.show_view(self._duty_view)
        elif phase == "evening":
            self.show_view(
                EveningView(state, self.loader, self.audio, self.flow_ctrl, self.desk_ctrl)
            )
        elif phase == "ending":
            self.audio.stop_current()
            self.show_view(EndingView(state, self.open_main_menu, loader=self.loader))

    def _make_duty_view(self, state: GameState, deferred_warm: bool) -> DutyView:
        return DutyView(
            self.bus,
            state,
            self.repo,
            self.loader,
            self.audio,
            self.flow_ctrl,
            self.inter_ctrl,
            self.desk_ctrl,
            deferred_warm=deferred_warm,
        )

    def _start_duty_prewarm(self) -> None:
        state = self.flow_ctrl.state
        if state is None or self.inter_ctrl is None or self.desk_ctrl is None:
            return
        if self._duty_view is not None and self._duty_state_key == id(state):
            return
        self._unschedule_duty_warm()
        self._duty_view = self._make_duty_view(state, deferred_warm=True)
        self._duty_state_key = id(state)
        arcade.schedule(self._duty_warm_tick, 1.0 / 60.0)

    def _duty_warm_tick(self, _dt: float) -> None:
        view = self._duty_view
        if view is None or view.warm_step():
            self._unschedule_duty_warm()

    def _unschedule_duty_warm(self) -> None:
        try:
            arcade.unschedule(self._duty_warm_tick)
        except Exception:
            pass

    # ------------------------------------------------ предсоздание Суда вне экрана
    def _schedule_court_prewarm(self) -> None:
        """Во время дневного дежурства заранее собирает CourtView (виджеты/спрайты).

        К моменту утреннего Совета вью уже создана за пределами экрана — переход
        мгновенный. Жители и шапка пересобираются в on_show_view из актуального
        состояния (за ночь могли быть смерти), поэтому предсоздание безопасно.
        """
        state = self.flow_ctrl.state
        if state is None or self.repo is None:
            return
        if self._court_view is not None and self._court_state_key == id(state):
            return
        self._unschedule_court_prewarm()
        self._court_prewarm_delay = 6.0  # даём дежурству спокойно начаться
        try:
            arcade.schedule(self._court_prewarm_tick, 1.0 / 30.0)
            self._court_prewarm_scheduled = True
        except Exception as exc:
            logger.warning("court prewarm schedule: %s", exc)

    def _court_prewarm_tick(self, dt: float) -> None:
        self._court_prewarm_delay -= dt
        if self._court_prewarm_delay > 0.0:
            return
        self._unschedule_court_prewarm()
        state = self.flow_ctrl.state
        if state is None:
            return
        try:
            self._court_view = CourtView(
                state, self.repo, self.loader, self.flow_ctrl, bus=self.bus, audio=self.audio
            )
            self._court_state_key = id(state)
            logger.info("CourtView предсобран вне экрана")
        except Exception as exc:
            logger.warning("court prewarm build: %s", exc)

    def _unschedule_court_prewarm(self) -> None:
        if self._court_prewarm_scheduled:
            try:
                arcade.unschedule(self._court_prewarm_tick)
            except Exception:
                pass
            self._court_prewarm_scheduled = False

    def on_close(self) -> None:
        self._unschedule_duty_warm()
        self._unschedule_court_prewarm()
        if self._loader_drain_scheduled:
            try:
                arcade.unschedule(self._loader_drain_tick)
                self._loader_drain_scheduled = False
            except Exception:
                pass
        self.audio.shutdown()
        self.loader.shutdown()
        super().on_close()


def main() -> None:
    window = DetectiveGameWindow()
    try:
        arcade.run()
    finally:
        try:
            window.audio.shutdown()
        except Exception:
            pass
        try:
            window.loader.shutdown()
        except Exception:
            pass
    os._exit(0)


if __name__ == "__main__":
    main() 