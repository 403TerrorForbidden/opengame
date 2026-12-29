from __future__ import annotations

import json
import sys
import types
from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryDirectory

from PIL import Image

from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import DialogueChoice, DialogueTurn, GameState
from core.event_bus import EventBus
from core.generator import create_new_game
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository

ROOT = Path(__file__).resolve().parent.parent


@contextmanager
def _headless_ui():
    saved = {
        name: module
        for name, module in sys.modules.items()
        if name == "arcade" or name.startswith("ui.")
    }
    for name in list(sys.modules):
        if name == "arcade" or name.startswith("ui."):
            del sys.modules[name]

    arcade = types.ModuleType("arcade")

    class _Texture:
        def __init__(self, image=None):
            self.image = image
            self.width = 64
            self.height = 64

    class _Sprite:
        def __init__(self, texture=None):
            self.texture = texture or _Texture()
            self.center_x = 0.0
            self.center_y = 0.0
            self.scale = 1.0
            self.scale_x = 1.0
            self.scale_y = 1.0
            self.angle = 0.0
            self.visible = True
            self.alpha = 255
            self.width = 64.0
            self.height = 64.0

        @property
        def left(self):
            return self.center_x - self.width * self.scale_x * 0.5

        @property
        def right(self):
            return self.center_x + self.width * self.scale_x * 0.5

        @property
        def top(self):
            return self.center_y + self.height * self.scale_y * 0.5

        @property
        def bottom(self):
            return self.center_y - self.height * self.scale_y * 0.5

        def collides_with_point(self, _point):
            return False

    class _SpriteList(list):
        def draw(self, *_args, **_kwargs):
            return None

    class _View:
        def __init__(self):
            self.window = types.SimpleNamespace(show_view=lambda _view: None)

        def clear(self):
            return None

    arcade.View = _View
    arcade.Sprite = _Sprite
    arcade.SpriteList = _SpriteList
    arcade.Texture = _Texture
    arcade.Camera2D = lambda: types.SimpleNamespace(position=(0, 0), use=lambda: None)
    arcade.XYWH = lambda x, y, w, h: (x, y, w, h)
    arcade.make_soft_square_texture = lambda *_args, **_kwargs: _Texture()
    arcade.make_soft_circle_texture = lambda *_args, **_kwargs: _Texture()
    arcade.load_texture = lambda *_args, **_kwargs: _Texture()
    arcade.load_font = lambda *_args, **_kwargs: None
    arcade.get_window = lambda: (_ for _ in ()).throw(RuntimeError("no window"))
    arcade.key = types.SimpleNamespace(
        ESCAPE=1,
        SPACE=2,
        ENTER=3,
        RIGHT=4,
        UP=5,
        DOWN=6,
        W=7,
        S=8,
        KEY_1=9,
        KEY_2=10,
        KEY_3=11,
        N=12,
        M=13,
        T=14,
        E=15,
    )
    for name in (
        "draw_lrbt_rectangle_filled",
        "draw_lrbt_rectangle_outline",
        "draw_line",
        "draw_circle_filled",
        "draw_circle_outline",
        "draw_ellipse_outline",
        "draw_polygon_filled",
        "draw_polygon_outline",
        "draw_triangle_filled",
        "draw_texture_rect",
    ):
        setattr(arcade, name, lambda *_args, **_kwargs: None)
    sys.modules["arcade"] = arcade
    try:
        yield arcade
    finally:
        for name in list(sys.modules):
            if name == "arcade" or name.startswith("ui."):
                del sys.modules[name]
        sys.modules.update(saved)


def _loading_view(loader, finished):
    from ui.views.loading_view import LoadingView

    view = LoadingView.__new__(LoadingView)
    view.loader = loader
    view._on_done = lambda: finished.append(True)
    view.audio = None
    view._t_show = 0.0
    view._last_progress = -1.0
    view._last_progress_t = 0.0
    view._finished = False
    view._fatal = None
    view._fatal_detail = ""
    view._min_show = 0.0
    view._max_wait = 100.0
    view._stall = 100.0
    view._warm_specs = []
    view._warm_idx = 0
    view._warmed_count = 0
    view._warm_per_frame = 0
    view._mat_done = 0
    view._mat_total = 0
    view._gpu_done = 0
    view._gpu_total = 0
    view._audio_names = []
    view._audio_total = 0
    view._audio_done = 0
    view._audio_primed = False
    view._audio_submitted = set()
    view.status = types.SimpleNamespace(text="")
    view.percent = types.SimpleNamespace(text="")
    view.error_text = types.SimpleNamespace(text="")
    return view


def test_loading_waits_for_assets_and_then_finishes():
    class _Loader:
        def __init__(self):
            self.ready = False
            self.poll_calls = 0

        def poll_ready(self):
            self.poll_calls += 1
            return (1, 1) if self.ready else (0, 1)

        def materialize_step(self, _limit):
            return (1, 1) if self.ready else (0, 1)

        def drain_deferred(self, _limit):
            return 0

        def gpu_warm_step(self, _limit):
            return 0, 0

        def pending_deferred(self):
            return 0 if self.ready else 1

    with _headless_ui():
        loader = _Loader()
        finished = []
        view = _loading_view(loader, finished)
        view.on_update(1.0)
        assert not finished
        assert view._fatal is None
        loader.ready = True
        view.on_update(1.0)
        assert finished == [True]
        assert loader.poll_calls >= 2


def test_asset_materialize_tracks_asset_total_not_procedural_textures():
    with _headless_ui():
        from data.asset_loader import AsyncAssetLoader
        from ui.texture_loader import TextureLoader

        with TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            path = root / "game_ready" / "test" / "neutral.png"
            path.parent.mkdir(parents=True)
            Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(path)
            source = AsyncAssetLoader(root, max_workers=1)
            try:
                loader = TextureLoader(source)
                assert loader.queue_all_assets() == 1
                for _ in range(100):
                    done, total = source.poll_ready()
                    if done == total:
                        break
                assert loader.materialize_step(6) == (1, 1)
                assert "game_ready/test/neutral.png" in loader._textures
            finally:
                source.shutdown()


def test_deferred_readiness_includes_gpu_queue():
    with _headless_ui():
        from ui.texture_loader import TextureLoader

        loader = TextureLoader.__new__(TextureLoader)
        loader._paper_futures = {}
        loader._outline_futures = {}
        loader._asset_futures = {}
        loader._court_futures = {}
        loader._gpu_warm_queue = [object()]
        assert loader.pending_deferred() == 1
        loader._gpu_warm_queue.clear()
        assert loader.pending_deferred() == 0


def test_court_deferred_images_use_portrait_downscale():
    with _headless_ui():
        from ui.texture_loader import TextureLoader

        loader = TextureLoader.__new__(TextureLoader)
        loader._textures = {}
        keys = []
        loader._downscale_for_gpu = lambda image, key: keys.append(key) or image
        loader._pil_to_texture = lambda _image: object()
        loader.queue_gpu_warm = lambda _texture: None
        loader._cache_deferred_image("court:resident:0.00:False:1.00", object(), court=True)
        assert keys and keys[0].startswith("game_ready/court:")


def test_procedural_warm_uses_current_svg_sizes():
    with _headless_ui():
        from ui.texture_loader import TextureLoader

        class _Source:
            def submit(self, _fn, *_args):
                return object()

        loader = TextureLoader.__new__(TextureLoader)
        loader.source = _Source()
        loader._textures = {}
        loader._paper_futures = {}
        loader.warm_procedural_textures()
        assert {
            "svg_emblem:68",
            "svg_seal:124",
            "svg_div:520:20",
            "svg_seal:102",
        } <= set(loader._paper_futures)
        from ui.layout import centered_rect

        sheet = centered_rect(1280, 720, 860, 548, margin_x=40, margin_y=76, offset_y=-6)
        raid_key = f"proc_paper_v2:{int(sheet.w)}x{max(200, int(sheet.h) - 20)}:paper"
        assert raid_key in loader._paper_futures


def test_court_build_step_runs_exactly_once():
    with _headless_ui():
        from ui.views.court_view import CourtView

        calls = []
        view = CourtView.__new__(CourtView)
        view._build_steps = [lambda: calls.append("first"), lambda: calls.append("second")]
        view._steps_done = set()
        view.warm_state = "building"
        view.run_build_step(0)
        view.run_build_step(0)
        view.warm_step()
        view.run_build_step(1)
        assert calls == ["first", "second"]
        assert view.warm_state == "ready"


def test_dialogue_and_active_branch_survive_sqlite_roundtrip():
    repo = SceneRepository(ROOT)
    state = create_new_game(repo.get_map_objects())
    state.phase = "day_duty"
    controller = InterrogationController(EventBus(), state)
    character = next(iter(state.characters.values()))
    assert controller.call_resident_to_window(character.char_id)
    turn = controller.start_topic(f"probe:{character.char_id}")
    assert turn is not None and turn.choices
    choice_id = turn.choices[0].choice_id

    with TemporaryDirectory() as temp_dir:
        db = DatabaseManager(Path(temp_dir) / "game.db")
        db.save_game(state)
        loaded = db.load_game()
        assert loaded is not None
        assert loaded.current_visitor_id == character.char_id
        assert loaded.current_dialogue is not None
        assert loaded.current_dialogue.text == turn.text
        restored = InterrogationController(EventBus(), loaded)
        assert restored.current_visitor is not None
        reply = restored.choose_dialogue_branch(choice_id)
        assert reply is not None
        assert reply.text != "Разговор по этому вопросу уже закончен."


def test_choices_survive_tab_switch_and_next_visitor_needs_a_queue():
    with _headless_ui():
        from ui.hud.folder_panel import DutyFolderPanel

        panel = DutyFolderPanel((746, 5, 510, 174))
        panel.set_dialogue_choices([DialogueChoice("warm", "Тёплый ответ")])
        buttons = list(panel.choice_buttons)
        panel.set_active_tab("evidence")
        assert panel.choice_buttons == buttons
        assert not any(button.visible for button in buttons)
        panel.set_active_tab("ask")
        assert all(button.visible for button in buttons)

        state = GameState()
        panel.sync_button_states(state, None)
        assert not panel._btn_by_action["next_visitor"].enabled
        state.call_queue = ["resident"]
        panel.sync_button_states(state, None)
        assert panel._btn_by_action["next_visitor"].enabled


def test_leaving_duty_clears_persisted_dialogue():
    repo = SceneRepository(ROOT)
    with TemporaryDirectory() as temp_dir:
        db = DatabaseManager(Path(temp_dir) / "game.db")
        flow = GameFlowController(EventBus(), repo, db)
        state = flow.start_new_game(skip_intro=True, publish_phase=False)
        state.phase = "day_duty"
        character = next(iter(state.characters.values()))
        state.current_visitor_id = character.char_id
        state.current_dialogue = DialogueTurn(
            speaker_name=character.name,
            text="Старая реплика",
            speaker_id=character.char_id,
        )
        state.dialogue_engine_state = {"visits": {}, "branches": {}}

        flow.proceed_to_evening()

        assert state.phase == "evening"
        assert state.current_visitor_id == ""
        assert state.current_dialogue is None
        assert state.dialogue_engine_state == {}


def test_overlay_internal_type_error_is_not_retried():
    with _headless_ui():
        from ui.views.duty_view import DutyView

        calls = []

        class _Overlay:
            def on_mouse_press(self, _x, _y, _button=1):
                calls.append("call")
                raise TypeError("internal")

        view = DutyView.__new__(DutyView)
        view.active_overlay = _Overlay()
        view.hud = types.SimpleNamespace(
            tooltip=types.SimpleNamespace(clear=lambda: None)
        )
        try:
            view._handle_overlay_press(0, 0)
        except TypeError:
            pass
        assert calls == ["call"]


def test_phase_publication_can_be_deferred_for_session_ready():
    repo = SceneRepository(ROOT)
    with TemporaryDirectory() as temp_dir:
        db = DatabaseManager(Path(temp_dir) / "game.db")
        bus = EventBus()
        phases = []
        bus.subscribe("PHASE_CHANGED", lambda event: phases.append(event.payload))
        flow = GameFlowController(bus, repo, db)
        flow.start_new_game(skip_intro=True, publish_phase=False)
        assert phases == []
        assert flow.load_saved_game(publish_phase=False) is not None
        assert phases == []
        flow.start_new_game(skip_intro=True)
        assert len(phases) == 1


def test_evidence_drawer_has_no_button():
    source = (ROOT / "ui" / "evidence_drawer.py").read_text(encoding="utf-8")
    duty_source = (ROOT / "ui" / "views" / "duty_view.py").read_text(encoding="utf-8")
    assert "tab_btn" not in source
    assert ".tab_btn" not in duty_source
    assert "self.drawer_sp.collides_with_point((x, y))" in source


def test_evidence_drawer_sprite_click_and_original_animation():
    cfg = json.loads((ROOT / "assets" / "drawer_layout.json").read_text(encoding="utf-8"))
    assert cfg["open_x"] == 1547.0

    class _Repo:
        def get_drawer_layout(self):
            return cfg

        def get_clue_texture_rel_path(self, _clue):
            return ""

    class _Loader:
        def get_texture(self, _key):
            return None

        def request_contour_highlight_texture(self, *_args, **_kwargs):
            return False

        def queue_gpu_warm(self, *_args, **_kwargs):
            return None

    with _headless_ui():
        from ui.evidence_drawer import EvidenceDrawerWidget

        drawer = EvidenceDrawerWidget(GameState(), _Repo(), _Loader())
        drawer.drawer_sp.width = 906
        drawer.drawer_sp.height = 602
        assert not hasattr(drawer, "tab_btn")

        def collides(point):
            x, y = point
            return (
                drawer.drawer_sp.left <= x <= drawer.drawer_sp.right
                and drawer.drawer_sp.bottom <= y <= drawer.drawer_sp.top
            )

        drawer.drawer_sp.collides_with_point = collides
        assert drawer.on_mouse_press(1270, drawer.y)
        assert drawer.is_open
        start_x = drawer.cur_x
        drawer.update(0.01)
        assert start_x < drawer.cur_x < drawer.open_x
