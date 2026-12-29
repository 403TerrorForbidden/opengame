"""Тесты модульной архитектуры, JSON-конфигураций и headless-документов редакторов dev_tools."""

from copy import deepcopy
import importlib
import json
from pathlib import Path
import sys
import tempfile
import types
import unittest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.content.config_defaults import (
    DEFAULT_COURT_RESIDENTS,
    DEFAULT_DESK_LAYOUT,
    DEFAULT_ENDINGS_CONFIG,
    DEFAULT_GAME_CONFIG,
    DEFAULT_UI_LAYOUT,
    DEFAULT_WINDOW_LAYOUT,
)
from data.config_loader import deep_merge, load_json_with_defaults, save_json_atomic
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository
from controllers.game_flow_ctrl import GameFlowController
from core.event_bus import EventBus
from dev_tools._common import ASSET_DIR, find_asset_root, load_json_file, save_json_file_atomic
from dev_tools.image_processor import (
    ASPECT_PRESETS,
    IMAGE_SLOTS,
    PALETTE_PRESETS,
    ImageEditParams,
    compute_crop_box,
    get_slot_by_id,
    load_endings_metadata,
    update_ending_metadata,
)
from dev_tools.ui_layout_editor import UILayoutDocument
from dev_tools.window_layout_editor import WindowLayoutDocument

DeskLayoutDocument = importlib.import_module("dev_tools.5_desk_layout_editor").DeskLayoutDocument
CourtroomDocument = importlib.import_module("dev_tools.6_courtroom_editor").CourtroomDocument


def _install_ui_stubs():
    added = []
    if "arcade" not in sys.modules:
        try:
            importlib.import_module("arcade")
        except ImportError:
            class _DummyTex:
                width = 306
                height = 194

            class _DummySprite:
                def __init__(self, tex=None):
                    self.texture = tex or _DummyTex()
                    self.center_x = 0.0
                    self.center_y = 0.0
                    self.scale = 1.0
                    self.scale_x = 1.0
                    self.scale_y = 1.0
                    self.angle = 0.0
                    self.width = 240.0
                    self.height = 300.0
                    self.visible = True
                    self.alpha = 255

                @property
                def left(self):
                    return self.center_x - self.width * 0.5

                def collides_with_point(self, _pt):
                    return False

            class _DummySpriteList(list):
                def draw(self, *_a, **_kw):
                    pass

            class _DummyCam:
                def __init__(self):
                    self.position = (640, 360)

                def use(self):
                    pass

            class _DummyText:
                def __init__(self, text="", x=0, y=0, color=(255, 255, 255), font_size=12, **kwargs):
                    self.text = text
                    self.x = x
                    self.y = y
                    self.color = color
                    self.font_size = font_size
                    self.content_width = len(str(text)) * 7
                    self.content_height = int(font_size * 1.4) + 12

                def draw(self):
                    pass

            stub = types.ModuleType("arcade")
            stub.View = type(
                "_DummyView",
                (),
                {
                    "__init__": lambda self: setattr(self, "window", types.SimpleNamespace(show_view=lambda _v: None)),
                    "clear": lambda self: None,
                },
            )
            stub.Text = _DummyText
            stub.Sprite = _DummySprite
            stub.SpriteList = _DummySpriteList
            stub.Camera2D = _DummyCam
            stub.Texture = _DummyTex
            stub.Sound = object
            stub.play_sound = lambda *_a, **_kw: None
            stub.XYWH = lambda x, y, w, h: (x, y, w, h)
            stub.make_soft_square_texture = lambda *_a, **_kw: _DummyTex()
            stub.make_soft_circle_texture = lambda *_a, **_kw: _DummyTex()
            stub.load_font = lambda *_a, **_kw: None
            stub.load_texture = lambda *_a, **_kw: _DummyTex()
            stub.key = types.SimpleNamespace(
                ESCAPE=1, SPACE=2, ENTER=3, RIGHT=4, UP=5, DOWN=6, LEFT=7,
                W=8, S=9, KEY_1=10, KEY_2=11, KEY_3=12, N=13, M=14, T=15,
            )
            for fn_name in (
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
                "draw_text",
            ):
                setattr(stub, fn_name, lambda *_a, **_kw: None)
            sys.modules["arcade"] = stub
            added.append("arcade")

    if "PIL" not in sys.modules:
        try:
            importlib.import_module("PIL")
        except ImportError:
            pil_mod = types.ModuleType("PIL")
            for sub in ("Image", "ImageDraw", "ImageEnhance"):
                m = types.ModuleType(f"PIL.{sub}")
                setattr(pil_mod, sub, m)
                sys.modules[f"PIL.{sub}"] = m
            sys.modules["PIL"] = pil_mod
            added.extend(["PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageEnhance"])

    return added


class ConfigAndToolsTests(unittest.TestCase):
    def test_game_title_uses_first_bread_in_defaults_and_assets(self):
        self.assertEqual(DEFAULT_GAME_CONFIG["screen"]["title"], "Первый хлеб")
        game_config = load_json_with_defaults(
            "game_config.json", DEFAULT_GAME_CONFIG, root_dir=ROOT_DIR
        )
        self.assertEqual(game_config["screen"]["title"], "Первый хлеб")

    def test_config_loader_deep_merge_and_atomic_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            cfg_path = Path(tmp) / "custom_ui.json"
            custom = {"court": {"exile_btn": [900, 140, 350, 44]}}
            save_json_atomic(cfg_path, custom)
            loaded = load_json_with_defaults(cfg_path, DEFAULT_UI_LAYOUT)
            self.assertEqual(loaded["court"]["exile_btn"], [900, 140, 350, 44])
            # Неуказанные ключи сохраняются из DEFAULT_UI_LAYOUT
            self.assertEqual(loaded["court"]["present_clue_btn"], DEFAULT_UI_LAYOUT["court"]["present_clue_btn"])
            self.assertEqual(loaded["ending"]["photo_frame"], DEFAULT_UI_LAYOUT["ending"]["photo_frame"])

            merged = deep_merge({"a": {"x": 1, "y": 2}}, {"a": {"y": 9}, "b": 3})
            self.assertEqual(merged, {"a": {"x": 1, "y": 9}, "b": 3})

    def test_repository_loads_project_jsons_and_lower_face_clearance(self):
        repo = SceneRepository(ROOT_DIR)
        win = repo.get_window_layout()
        self.assertGreaterEqual(float(win["character"]["target_y"]), 390.0)
        desk = repo.get_desk_layout()
        self.assertIn("_meta", desk)
        self.assertIn("drawer_handle_zone", desk["_meta"])
        self.assertIn("bullet_safe_bounds", desk["_meta"])

        ui = repo.get_ui_layout()
        self.assertIn("ending", ui)
        self.assertIn("court", ui)
        endings = repo.get_endings_config()
        self.assertGreaterEqual(len(endings["endings"]), 8)

    def test_split_facade_exports(self):
        added = _install_ui_stubs()
        try:
            self._assert_facade_exports()
        finally:
            if added:
                for mod_name in added:
                    sys.modules.pop(mod_name, None)
                for mod_name in list(sys.modules.keys()):
                    if mod_name.startswith("ui."):
                        sys.modules.pop(mod_name, None)

    def _assert_facade_exports(self):
        from controllers import tactic_service
        from core import dialogue_engine
        from ui import hud, notebook, widgets

        self.assertTrue(hasattr(dialogue_engine, "DialogueEngine"))
        self.assertTrue(hasattr(tactic_service, "TacticService"))
        self.assertTrue(hasattr(widgets, "CrispText"))
        self.assertTrue(hasattr(widgets, "UIButton"))
        self.assertTrue(hasattr(hud, "DutyHUD"))
        self.assertTrue(hasattr(notebook, "NotebookOverlay"))

    def test_views_honor_config_overrides_and_ending_texture(self):
        added = _install_ui_stubs()
        try:
            for mod_name in list(sys.modules.keys()):
                if mod_name.startswith("ui."):
                    sys.modules.pop(mod_name, None)

            from ui.hud import DutyHUD
            from ui.views.court_view import CourtView
            from ui.views.ending_view import EndingView, resolve_ending_texture
            from ui.views.evening_view import EveningView
            from ui.views.morning_report_view import MorningReportView, STAGE_ATMOSPHERE_TEXT

            self.assertEqual(set(STAGE_ATMOSPHERE_TEXT.keys()), {1, 2, 3, 4})

            with tempfile.TemporaryDirectory() as tmp:
                tmp_path = Path(tmp)
                bus = EventBus()
                repo = SceneRepository(ROOT_DIR)
                db = DatabaseManager(tmp_path / "view_test.db")
                flow = GameFlowController(bus, repo, db)
                state = flow.start_new_game(skip_intro=True)
                desk_ctrl = types.SimpleNamespace(
                    advance_to_evening=lambda: None,
                    set_raid_mode=lambda _m: None,
                    set_radio_setting=lambda *_a: None,
                    hire_psycho_killer=lambda *_a: (False, ""),
                    buy_supplies=lambda *_a: (False, ""),
                )
                audio = types.SimpleNamespace(
                    play_music=lambda *_a, **_kw: None,
                    play_once=lambda *_a, **_kw: None,
                    play_sfx=lambda *_a, **_kw: None,
                    stop_current=lambda: None,
                )

                class _FakeLoader:
                    def __init__(self, with_ending_img: bool = True):
                        self.with_ending_img = with_ending_img
                        self.requested = []

                    def get_texture(self, rel, **_kw):
                        self.requested.append(rel)
                        if self.with_ending_img and rel == "endings/victory_cult_destroyed_gromov_saved.png":
                            return sys.modules["arcade"].Texture()
                        return None

                    def get_court_character_texture(self, *_a, **_kw):
                        return None

                    def get_soviet_paper_texture(self, *_a, **_kw):
                        return None

                    def request_soviet_paper_texture(self, *_a, **_kw):
                        return False

                    def get_cached_soviet_paper_texture(self, *_a, **_kw):
                        return None

                    def get_svg_wax_seal(self, *_a, **_kw):
                        return None

                    def get_svg_divider(self, *_a, **_kw):
                        return None

                    def get_cached_lamp_vignette_texture(self, *_a, **_kw):
                        return None

                    def request_lamp_vignette_texture(self, *_a, **_kw):
                        return False

                    def get_lamp_vignette_texture(self, *_a, **_kw):
                        return None

                    def get_svg_soviet_emblem(self, *_a, **_kw):
                        return None

                # 1) Кастомный layout для DutyHUD
                custom_win = deepcopy(DEFAULT_WINDOW_LAYOUT)
                custom_win["dialogue_box"] = {"x": 40, "y": 14, "w": 680, "h": 180}
                hud_obj = DutyHUD(state, layout=custom_win)
                self.assertEqual(hud_obj.dialogue_rect, (40, 14, 680, 180))

                # 2) MorningReportView / CourtView / EveningView инстанцируются и рисуются из конфигов
                mr = MorningReportView(state, audio, lambda: None, _FakeLoader())
                mr.on_draw()
                cv = CourtView(state, repo, _FakeLoader(), flow, bus, audio)
                cv.on_draw()
                ev = EveningView(state, _FakeLoader(), audio, flow, desk_ctrl)
                ev.on_draw()

                # 3) EndingView: текстура найдена vs заглушка (None)
                state.ending_code = "victory_cult_destroyed_gromov_saved"
                state.ending_summary = "Итог"
                loader_hit = _FakeLoader(with_ending_img=True)
                tex = resolve_ending_texture(loader_hit, state.ending_code)
                self.assertIsNotNone(tex)
                ev_ok = EndingView(state, lambda: None, loader_hit)
                self.assertIsNotNone(ev_ok.ending_tex)
                ev_ok.on_draw()

                loader_miss = _FakeLoader(with_ending_img=False)
                ev_none = EndingView(state, lambda: None, loader_miss)
                self.assertIsNone(ev_none.ending_tex)
                ev_none.on_draw()
        finally:
            if added:
                for mod_name in added:
                    sys.modules.pop(mod_name, None)
                for mod_name in list(sys.modules.keys()):
                    if mod_name.startswith("ui."):
                        sys.modules.pop(mod_name, None)

    def test_dev_tools_common_and_documents_roundtrips(self):
        self.assertEqual(ASSET_DIR, ROOT_DIR / "assets")
        self.assertEqual(find_asset_root(), ROOT_DIR / "assets")

        with tempfile.TemporaryDirectory() as tmp:
            tmp_dir = Path(tmp)

            # 1) WindowLayoutDocument: move, resize, zoom, undo, reset, save
            win_path = tmp_dir / "window_layout.json"
            wdoc = WindowLayoutDocument(path=win_path)
            orig_y = wdoc.data["character"]["target_y"]
            wdoc.move_element("character", 12, 8)
            self.assertEqual(wdoc.data["character"]["target_y"], orig_y + 8)
            wdoc.resize_rect("dialogue_box", 20, 10)
            self.assertEqual(wdoc.data["dialogue_box"]["w"], DEFAULT_WINDOW_LAYOUT["dialogue_box"]["w"] + 20)
            wdoc.adjust_zoom(0.1)
            self.assertTrue(wdoc.undo())
            wdoc.reset()
            wdoc.save()
            saved_w = load_json_file(win_path)
            self.assertGreaterEqual(saved_w["character"]["target_y"], 405.0)

            # 2) DeskLayoutDocument: сохраняет _meta при перемещении и сохранении
            desk_path = tmp_dir / "desk_layout.json"
            ddoc = DeskLayoutDocument(path=desk_path)
            ddoc.move_prop("revolver", 25, -15)
            ddoc.scale_prop("revolver", 0.1)
            ddoc.rotate_prop("revolver", 15)
            ddoc.change_z("revolver", 1)
            self.assertTrue(ddoc.undo())
            ddoc.save()
            saved_d = load_json_file(desk_path)
            self.assertIn("_meta", saved_d)
            self.assertEqual(saved_d["_meta"]["drawer_handle_zone"], DEFAULT_DESK_LAYOUT["_meta"]["drawer_handle_zone"])
            self.assertEqual(saved_d["_meta"]["bullet_safe_bounds"], DEFAULT_DESK_LAYOUT["_meta"]["bullet_safe_bounds"])

            # 3) CourtroomDocument: жители + UI направляющие
            court_path = tmp_dir / "court_layout.json"
            ui_path = tmp_dir / "ui_layout.json"
            cdoc = CourtroomDocument(court_path=court_path, ui_path=ui_path)
            cdoc.move_resident("chairman", 18, -12)
            cdoc.set_crop_bottom("chairman", 0.05)
            cdoc.set_brightness("chairman", -0.1)
            cdoc.move_ui_guide("exile_btn", 10, 5)
            cdoc.save()
            self.assertEqual(load_json_file(court_path)["chairman"]["x"], DEFAULT_COURT_RESIDENTS["chairman"]["x"] + 18)
            self.assertEqual(load_json_file(ui_path)["court"]["exile_btn"][0], DEFAULT_UI_LAYOUT["court"]["exile_btn"][0] + 10)

            # 4) UILayoutDocument: секции, элементы, привязка к сетке, undo, save
            ui_doc_path = tmp_dir / "ui_layout_2.json"
            udoc = UILayoutDocument(path=ui_doc_path)
            self.assertIn("ending", udoc.list_sections())
            self.assertTrue(any(e[0] == "photo_frame" and e[1] == "rect" for e in udoc.list_elements("ending")))
            udoc.snap_enabled = True
            udoc.move_element("ending", "photo_frame", 13, 5)
            self.assertEqual(udoc.data["ending"]["photo_frame"][0] % 8, 0)
            udoc.resize_element("ending", "photo_frame", 16, 8)
            self.assertTrue(udoc.undo())
            udoc.reset_section("ending")
            udoc.save()
            self.assertEqual(load_json_file(ui_doc_path)["ending"]["photo_frame"], DEFAULT_UI_LAYOUT["ending"]["photo_frame"])

            # 5) image_processor headless: слоты, кадрирование, обновление endings_config.json
            self.assertGreaterEqual(len(IMAGE_SLOTS), 14)
            self.assertIn("sepia", PALETTE_PRESETS)
            self.assertIn("ending_archive", ASPECT_PRESETS)
            self.assertIsNotNone(get_slot_by_id("ending:victory_cult_destroyed_gromov_saved"))

            params = ImageEditParams(zoom=1.5, pan_x=0.25, pan_y=-0.25)
            self.assertEqual(params.aspect_mode, "ending_archive")
            l, t, r, b = compute_crop_box(1600, 900, 306 / 194.0, zoom=1.4, pan_x=0.5, pan_y=-0.5)
            self.assertTrue(0 <= l < r <= 1600)
            self.assertTrue(0 <= t < b <= 900)

            endings_path = tmp_dir / "endings_config.json"
            save_json_file_atomic(endings_path, deepcopy(DEFAULT_ENDINGS_CONFIG))
            update_ending_metadata(
                "victory_cult_destroyed_gromov_saved",
                title="НОВЫЙ ЗАГОЛОВОК",
                image_caption="НОВАЯ ПОДПИСЬ",
                primary_image="endings/custom_victory.png",
                path=endings_path,
            )
            reloaded_endings = load_endings_metadata(endings_path)
            entry = reloaded_endings["endings"]["victory_cult_destroyed_gromov_saved"]
            self.assertEqual(entry["title"], "НОВЫЙ ЗАГОЛОВОК")
            self.assertEqual(entry["image_caption"], "НОВАЯ ПОДПИСЬ")
            self.assertEqual(entry["image_files"][0], "endings/custom_victory.png")


if __name__ == "__main__":
    unittest.main()
