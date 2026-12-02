"""Бот-автоигрок: короткий регрессионный прогон (полные партии без UI)."""

import os
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT_DIR))

from tests.bot_playthrough import run_games  # noqa: E402


def test_bot_plays_full_games_to_ending():
    results = run_games(games=2, seed=123)
    assert len(results) == 2
    for r in results:
        assert r["ending"], "партия должна закончиться кодом финала"
        assert r["ending"] != ""
        assert 1 <= r["days"] <= 12
        assert 0 <= r["ritual_progress"] <= 100
        assert 0 <= r["village_anger"] <= 100


def test_bot_seeds_are_reproducible():
    a = run_games(games=1, seed=777)
    b = run_games(games=1, seed=777)
    assert a[0] == b[0]
