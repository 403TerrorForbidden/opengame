"""П1: фракционные записки — генерация, маршрут клика, процедурная бумага."""

import os
import sys
from pathlib import Path
from unittest.mock import MagicMock

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from core.entities import AnonymousNote, Character, Clue, GameState  # noqa: E402
from core.event_bus import EventBus  # noqa: E402
from core.night.morning import _generate_faction_note  # noqa: E402


def _make_state() -> GameState:
    state = GameState()

    def _char(cid, name, layer1, layer2="peaceful"):
        return Character(
            char_id=cid,
            name=name,
            gender="f" if cid == "shink" else "m",
            profession="test",
            layer1_faction=layer1,
            layer1_role="рядовой",
            bio="био",
            secret="грешок",
            layer2_faction=layer2,
        )

    state.characters = {
        "shink": _char("shink", "Шинкарка", "moonshiners"),
        "uch": _char("uch", "Учитель", "intelligentsia"),
        "pop": _char("pop", "Поп", "intelligentsia", layer2="cult"),
    }
    return state


class TestFactionNoteGeneration:
    def test_note_uses_faction_targets(self):
        import random

        random.seed(7)
        state = _make_state()
        for _ in range(60):
            _generate_faction_note(state, list(state.characters.values()))
            note = state.active_note
            assert note is not None
            assert note.sender_faction in ("moonshiners", "intelligentsia", "cult")
            target = state.characters[note.target_id]
            if note.sender_faction == "moonshiners":
                assert target.layer1_faction == "intelligentsia"
            elif note.sender_faction == "intelligentsia":
                assert target.layer1_faction == "moonshiners"
            state.active_note = None

    def test_cult_targets_witness_with_discovered_clue(self):
        import random

        random.seed(11)
        state = _make_state()
        state.clues["clue_uch"] = Clue(
            clue_id="clue_uch", target_id="uch", category="test", title="t", description="d"
        )
        state.clues["clue_uch"].discovered_by_player = True
        for _ in range(60):
            _generate_faction_note(state, list(state.characters.values()))
            note = state.active_note
            sender = note.sender_faction
            if sender == "cult":
                target = state.characters[note.target_id]
                assert target.layer2_faction != "cult"
                assert note.target_id == "uch"
            state.active_note = None

    def test_only_one_note_per_night(self):
        state = _make_state()
        state.active_note = AnonymousNote(
            sender_faction="cult", target_id="pop", action_type="arrest_kpz", text="старая"
        )
        _generate_faction_note(state, list(state.characters.values()))
        note = state.active_note
        assert note is not None
        assert note.text.startswith("Анонимная записка")

    def test_no_living_no_note(self):
        state = _make_state()
        state.active_note = None
        _generate_faction_note(state, [])
        assert state.active_note is None

    def test_note_task_requires_day_or_night_action(self):
        state = _make_state()
        _generate_faction_note(state, list(state.characters.values()))
        note = state.active_note
        assert note is not None
        assert note.action_type in ("arrest_kpz", "search_home")
        assert "сегодня" in note.text


class TestNoteOverlayRouting:
    def test_desk_prop_click_opens_note_overlay(self):
        from controllers.desk_and_evening_ctrl import DeskAndEveningController

        bus = EventBus()
        seen = {}
        bus.subscribe("OPEN_OVERLAY", lambda ev: seen.update(ev.payload))
        state = _make_state()
        ctrl = DeskAndEveningController(bus, state, db=MagicMock())
        ctrl.on_desk_prop_clicked("anonymous_note")
        assert seen.get("overlay") == "note"

    def test_notebook_click_still_opens_notebook(self):
        from controllers.desk_and_evening_ctrl import DeskAndEveningController

        bus = EventBus()
        seen = {}
        bus.subscribe("OPEN_OVERLAY", lambda ev: seen.update(ev.payload))
        ctrl = DeskAndEveningController(bus, _make_state(), db=MagicMock())
        ctrl.on_desk_prop_clicked("notebook")
        assert seen.get("overlay") == "notebook"


class TestNotePaperImages:
    def test_folded_and_unfolded_images(self):
        if os.environ.get("FORCE_HEADLESS_STUBS") == "1":
            from data import procedural_assets as proc

            folded = proc.build_folded_note_image(84)
            assert folded.size[0] >= 84
            unfolded = proc.build_unfolded_note_image(
                "Анонимная записка под дверью: убери с дороги Шинкарку.",
                font_dir=ROOT_DIR / "assets" / "fonts",
            )
            assert unfolded.size == (560, 430)
            assert unfolded.getbbox() is not None
