"""П3: кризисы акта — выбор, последствия, бездействие, сохранение."""

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from core.entities import GameState  # noqa: E402
from core.night.crises import (  # noqa: E402
    CRISIS_CHOICES,
    CRISIS_INACTION,
    get_crisis_choices,
    ignore_pending_crisis,
    resolve_crisis,
)
from core.night.story_director import advance_story_director  # noqa: E402


def _make_state(**kw) -> GameState:
    state = GameState()
    state.day = kw.get("day", 2)
    state.act = kw.get("act", 1)
    state.ritual_progress = kw.get("ritual_progress", 10)
    state.ritual_max = 100
    state.village_anger = kw.get("village_anger", 20)
    state.vodka = kw.get("vodka", 5)
    state.bullets = kw.get("bullets", 3)
    state.faction_influence = {"moonshiners": 0, "intelligentsia": 0}
    return state


class TestCrisisCatalog:
    def test_every_crisis_has_choices_and_result(self):
        for cid, choices in CRISIS_CHOICES.items():
            assert 2 <= len(choices) <= 3, cid
            for ch in choices:
                assert ch["key"] and ch["label"] and ch["result"]

    def test_inaction_defined_for_every_crisis(self):
        assert set(CRISIS_INACTION) == set(CRISIS_CHOICES)

    def test_get_crisis_choices_unknown_is_empty(self):
        assert get_crisis_choices("no_such_crisis") == []


class TestStoryDirectorSetsPendingCrisis:
    def test_trigger_sets_id_and_text(self):
        state = _make_state(day=2, act=1)
        logs: list[str] = []
        advance_story_director(state, logs)
        assert state.pending_crisis_text
        assert state.pending_crisis_id in CRISIS_CHOICES

    def test_film_developed_has_no_choice_crisis(self):
        state = _make_state(day=5, act=2)
        state.act_events_triggered = [
            "act1_bridge_out",
            "act1_radio_storm",
            "act2_bread_scare",
        ]
        logs: list[str] = []
        advance_story_director(state, logs)
        assert state.pending_crisis_id == "act2_film_developed" or state.pending_crisis_id == ""
        if state.pending_crisis_id:
            assert state.pending_crisis_id not in CRISIS_CHOICES


class TestResolveCrisis:
    def test_choice_applies_effects_and_clears(self):
        state = _make_state()
        state.pending_crisis_id = "act1_bridge_out"
        state.pending_crisis_text = "текст"
        choices = get_crisis_choices("act1_bridge_out")
        lockdown = next(c for c in choices if c["key"] == "lockdown")
        result = resolve_crisis(state, "act1_bridge_out", "lockdown")
        assert result == lockdown["result"]
        assert state.village_anger == 20 + 8
        assert state.pending_crisis_id == ""
        assert state.pending_crisis_text == ""
        assert any("[Кризис]" in n for n in state.gromov_notes)

    def test_choice_with_influence(self):
        state = _make_state(day=6, act=2)
        state.act_events_triggered = [
            "act1_bridge_out",
            "act1_radio_storm",
            "act2_bread_scare",
        ]
        state.pending_crisis_id = "act2_commission_rumor"
        resolve_crisis(state, "act2_commission_rumor", "intelligentsia")
        assert state.faction_influence["intelligentsia"] == 8
        assert state.faction_influence["moonshiners"] == 0

    def test_clamping(self):
        state = _make_state(village_anger=98)
        state.pending_crisis_id = "act1_bridge_out"
        resolve_crisis(state, "act1_bridge_out", "lockdown")
        assert state.village_anger == 100

    def test_wrong_id_or_key_is_noop(self):
        state = _make_state()
        state.pending_crisis_id = "act1_bridge_out"
        before = (state.village_anger, state.pending_crisis_id)
        assert resolve_crisis(state, "other_crisis", "lockdown") is None
        assert resolve_crisis(state, "act1_bridge_out", "no_such_key") is None
        assert (state.village_anger, state.pending_crisis_id) == before


class TestIgnorePendingCrisis:
    def test_inaction_applies_and_clears(self):
        state = _make_state()
        state.pending_crisis_id = "act1_radio_storm"
        result = ignore_pending_crisis(state)
        assert result
        assert state.village_anger == 26
        assert state.ritual_progress == 16
        assert state.pending_crisis_id == ""

    def test_inaction_not_triggered_without_pending(self):
        state = _make_state()
        assert ignore_pending_crisis(state) is None

    def test_inaction_is_worse_than_any_choice(self):
        state = _make_state(village_anger=50)
        worst_choice = 0
        for ch in get_crisis_choices("act1_bridge_out"):
            s = _make_state(village_anger=50)
            s.pending_crisis_id = "act1_bridge_out"
            resolve_crisis(s, "act1_bridge_out", ch["key"])
            worst_choice = max(worst_choice, s.village_anger)
        s2 = _make_state(village_anger=50)
        s2.pending_crisis_id = "act1_bridge_out"
        ignore_pending_crisis(s2)
        assert s2.village_anger >= worst_choice


class TestPersistence:
    def test_pending_crisis_id_roundtrip(self):
        import tempfile

        from data.db_manager import DatabaseManager

        with tempfile.TemporaryDirectory() as tmp:
            db = DatabaseManager(Path(tmp) / "save.db")
            state = _make_state()
            state.pending_crisis_id = "act1_bridge_out"
            state.pending_crisis_text = "Дорога размыта"
            db.save_game(state)
            loaded = db.load_game()
            assert loaded.pending_crisis_id == "act1_bridge_out"
            assert loaded.pending_crisis_text == "Дорога размыта"
