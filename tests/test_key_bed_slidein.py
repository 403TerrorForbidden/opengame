"""Баланс ключа (только при очень высоком доверии, многоразовый), постельная сцена (П8)
и гарантия выезда следующего посетителя снизу."""

from __future__ import annotations

import importlib
import importlib.util
import json
import sys
import types
from pathlib import Path

import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent


# ---------------------------------------------------------------- ключ

def _make_char(relation: float):
    from core.entities import Character

    ch = Character(
        char_id="t",
        name="Тест",
        gender="f",
        profession="колхозница",
        layer1_faction="civilian",
        layer1_role="рядовая",
        bio="био",
        secret="грешок",
        greed=8,
    )
    ch.player_relation = relation
    ch.has_key = False
    return ch


def test_key_not_granted_at_moderate_relation():
    from core.rules.key_access import grant_key_if_trusted

    ch = _make_char(45)
    assert grant_key_if_trusted(ch) is False
    assert ch.has_key is False


def test_key_granted_only_at_high_trust():
    from core.rules.key_access import KEY_RELATION_THRESHOLD, grant_key_if_trusted

    ch = _make_char(KEY_RELATION_THRESHOLD - 1)
    assert grant_key_if_trusted(ch) is False
    ch.player_relation = KEY_RELATION_THRESHOLD
    assert grant_key_if_trusted(ch) is True
    assert ch.has_key is True


def test_key_is_reusable_and_idempotent():
    from core.rules.key_access import grant_key_if_trusted

    ch = _make_char(95)
    assert grant_key_if_trusted(ch) is True
    assert grant_key_if_trusted(ch) is False
    assert ch.has_key is True


def test_bribe_gift_do_not_grant_key_below_threshold():
    from core.entities import GameState
    from core.rules.tactics import evaluate_tactic

    state = GameState()
    state.vodka = 5
    state.gifts = ["Книга"]
    ch = _make_char(50)
    ok, code = evaluate_tactic(state, ch, "bribe_vodka")
    assert ok and code == "bribe_success"
    assert ch.has_key is False
    ch2 = _make_char(50)
    ok, code = evaluate_tactic(state, ch2, "gift", extra="Книга")
    assert ok and code == "gift_success"
    assert ch2.has_key is False


def test_bribe_grants_key_at_high_trust():
    from core.entities import GameState
    from core.rules.tactics import evaluate_tactic

    state = GameState()
    state.vodka = 5
    ch = _make_char(85)
    ch.greed = 8
    ok, code = evaluate_tactic(state, ch, "bribe_vodka")
    assert ok and code == "bribe_success_with_key"
    assert ch.has_key is True


def test_returning_clue_grants_key_only_at_high_trust():
    from core.entities import Clue, GameState
    from core.rules.evidence import hand_over_clue

    state = GameState()
    owner = _make_char(50)
    state.characters[owner.char_id] = owner
    clue = Clue(clue_id="c1", target_id=owner.char_id, category="ambiguous_book", title="Улика", description="улика")
    clue.discovered_by_player = True
    state.clues[clue.clue_id] = clue

    assert hand_over_clue(state, owner, "c1") == "returned_to_owner"
    assert owner.has_key is False


def test_returning_clue_grants_key_at_high_trust():
    from core.entities import Clue, GameState
    from core.rules.evidence import hand_over_clue

    state = GameState()
    owner = _make_char(85)
    state.characters[owner.char_id] = owner
    clue = Clue(clue_id="c2", target_id=owner.char_id, category="ambiguous_book", title="Улика", description="улика")
    clue.discovered_by_player = True
    state.clues[clue.clue_id] = clue

    assert hand_over_clue(state, owner, "c2") == "returned_to_owner"
    assert owner.has_key is True


# ---------------------------------------------------------------- постельная сцена (П8)

def test_bed_config_defaults_without_file(tmp_path):
    from data.bed_scenes import get_bed_scene, load_bed_config

    cfg = load_bed_config(tmp_path)
    assert cfg["amp"] > 0 and cfg["period"] > 0
    assert cfg["characters"] == {}
    assert get_bed_scene(cfg, "anyone") is None


def test_bed_scene_requires_existing_photo(tmp_path):
    from data.bed_scenes import (
        bed_image_rel_path,
        get_bed_scene,
        load_bed_config,
        save_bed_entry,
    )

    save_bed_entry(tmp_path, "vera", {"x": 600, "y": 340, "amp": 8, "period": 0.9, "scale": 1.0, "text": "ах ах..."})
    cfg = load_bed_config(tmp_path)
    assert get_bed_scene(cfg, "vera", tmp_path) is None

    img_dir = tmp_path / "desk_ready" / "bed"
    img_dir.mkdir(parents=True)
    (img_dir / "vera.png").write_bytes(b"png")
    scene = get_bed_scene(cfg, "vera", tmp_path)
    assert scene is not None
    assert scene["x"] == 600 and scene["text"] == "ах ах..."
    assert bed_image_rel_path("vera") == "desk_ready/bed/vera.png"
    data = json.loads((tmp_path / "bed_scenes.json").read_text(encoding="utf-8"))
    assert data["characters"]["vera"]["amp"] == 8


# ---------------------------------------------------------------- слайд-ин посетителя

def _install_arcade_stub() -> bool:
    if "arcade" in sys.modules:
        return False
    try:
        importlib.import_module("arcade")
        return False
    except ImportError:
        pass

    class _DummyTex:
        width = 128
        height = 128

    class _DummySprite:
        def __init__(self, tex=None):
            self.texture = tex or _DummyTex()
            self.center_x = 0.0
            self.center_y = 0.0
            self.scale = 1.0
            self.scale_x = 1.0
            self.scale_y = 1.0
            self.visible = True
            self.alpha = 255
            self.width = 240.0
            self.height = 300.0

    class _DummySpriteList(list):
        def draw(self):
            pass

    stub = types.ModuleType("arcade")
    stub.View = object
    stub.Sprite = _DummySprite
    stub.SpriteList = _DummySpriteList
    stub.Texture = _DummyTex
    stub.XYWH = lambda x, y, w, h: (x, y, w, h)
    stub.make_soft_square_texture = lambda *_a, **_kw: _DummyTex()
    stub.load_texture = lambda *_a, **_kw: _DummyTex()
    stub.key = types.SimpleNamespace(ESCAPE=1, SPACE=2, ENTER=3)
    for fn in (
        "draw_lrbt_rectangle_filled", "draw_lrbt_rectangle_outline",
        "draw_line", "draw_circle_filled", "draw_circle_outline", "draw_texture_rect",
    ):
        setattr(stub, fn, lambda *_a, **_kw: None)
    sys.modules["arcade"] = stub
    return True


class _FakeLoader:
    asset_dir = ROOT_DIR / "assets"

    def get_texture(self, *_a, **_kw):
        return None

    def get_first_prop_texture(self, *_a, **_kw):
        return None

    def get_character_texture(self, *_a, **_kw):
        return None

    def get_contour_highlight_texture(self, *_a, **_kw):
        return None

    def request_contour_highlight_texture(self, *_a, **_kw):
        return False

    def get_cached_contour(self, *_a, **_kw):
        return None

    def queue_gpu_warm(self, *_a, **_kw):
        return None

    def drain_deferred(self, *_a, **_kw):
        return 0

    def get_lamp_vignette_texture(self, *_a, **_kw):
        return None

    def get_bullets_prop_texture(self, *_a, **_kw):
        return None

    def get_soviet_paper_texture(self, *_a, **_kw):
        return None

    def get_svg_soviet_emblem(self, *_a, **_kw):
        return None

    def get_svg_wax_seal(self, *_a, **_kw):
        return None

    def get_svg_divider(self, *_a, **_kw):
        return None

    def get_folded_note_texture(self, *_a, **_kw):
        return None

    def get_unfolded_note_texture(self, *_a, **_kw):
        return None

    def make_window_fallback_texture(self, *_a, **_kw):
        return None

    def make_fallback_card_texture(self, *_a, **_kw):
        return None


def test_next_visitor_always_enters_from_below():
    installed_stub = _install_arcade_stub()
    for mod in [m for m in sys.modules if m.startswith("ui.")]:
        del sys.modules[mod]

    try:
        _run_slide_in_checks()
    finally:
        if installed_stub:
            sys.modules.pop("arcade", None)
            for mod in [m for m in sys.modules if m.startswith("ui.") or m.startswith("data.")]:
                sys.modules.pop(mod, None)


def _run_slide_in_checks() -> None:
    from data.repositories import SceneRepository
    from ui.duty_desk_scene import DutyDeskScene

    scene = DutyDeskScene(SceneRepository(ROOT_DIR), _FakeLoader(), initial_bullets=3)
    hidden, target = scene.char_hidden_y, scene.char_target_y

    scene.show_visitor("vera", "neutral")
    assert scene.visitor_cur_y == hidden
    assert scene.visitor_sprite.visible

    for _ in range(400):
        scene.update(0.016)
    assert scene.visitor_sprite.center_y == pytest.approx(target, abs=1.0)

    scene.hide_visitor()
    for _ in range(10):
        scene.update(0.016)
    assert hidden < scene.visitor_sprite.center_y < target

    scene.set_emotion("vera", "angry")
    assert scene.visitor_cur_y == hidden
    assert scene.visitor_goal_y == target

    for _ in range(400):
        scene.update(0.016)
    assert scene.visitor_sprite.center_y == pytest.approx(target, abs=1.0)

    scene.hide_visitor()
    for _ in range(400):
        scene.update(0.016)
    assert not scene.visitor_sprite.visible

    scene.set_emotion("vera", "afraid")
    assert scene.visitor_cur_y == hidden
    assert scene.visitor_sprite.visible


# ---------------------------------------------------------------- автовырезание фона

def test_auto_cutout_removes_uniform_background():
    from PIL import Image

    from dev_tools.image_processor import auto_cutout_background

    img = Image.new("RGB", (64, 64), (200, 40, 40))
    for y in range(20, 44):
        for x in range(20, 44):
            img.putpixel((x, y), (30, 160, 30))

    out = auto_cutout_background(img, tolerance=40)
    assert out.mode == "RGBA"
    corner = out.getpixel((2, 2))
    center = out.getpixel((32, 32))
    assert corner[3] == 0
    assert center[3] == 255


def test_auto_cutout_keeps_full_frame_when_background_fills_all():
    from PIL import Image

    from dev_tools.image_processor import auto_cutout_background

    img = Image.new("RGB", (48, 48), (10, 10, 10))
    out = auto_cutout_background(img, tolerance=20)
    assert out.getpixel((24, 24))[3] == 255
