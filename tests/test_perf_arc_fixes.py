"""Регрессионные тесты фиксов производительности/арок (смена с PR по лагам и диллемам).

Проверяется:
1. Личная арка после развязки (stage >= 3) не предлагает диллему заново —
   нельзя переиграть выбор «помощь <-> протокол» задним числом.
2. Все кризисы с выбором имеют >= 2 варианта и жёсткий вариант бездействия;
   информационные события акта (например, act2_film_developed) не попадают
   в CRISIS_CHOICES — утром они не должны требовать «Выберите решение».
3. Хелперы GPU-прогрева CrispText (cached_texture / collect_cached_gpu_textures).
"""

import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.content.dialogues import ACT_EVENTS, PERSONAL_ARCS
from core.dialogue.arc_handler import handle_arc_topic
from core.generator import create_new_game
from core.night.crises import CRISIS_CHOICES, CRISIS_INACTION


def _noop_claim(char, key: str) -> bool:
    return False


class TestArcDilemmaClosure(unittest.TestCase):
    def setUp(self):
        random.seed(1986)
        self.state = create_new_game()

    def _char(self):
        for v in self.state.characters.values():
            if v.char_id in PERSONAL_ARCS and v.alive and not v.exiled:
                return v
        self.skipTest("нет живого персонажа с личной аркой")

    def test_dilemma_offered_at_stage2(self):
        v = self._char()
        v.arc_stage = 2
        v.player_relation = 80
        branches: dict = {}
        turn = handle_arc_topic(
            self.state, v, claim_reward_fn=_noop_claim, active_branches=branches
        )
        self.assertEqual(len(turn.choices), 2, "диллема должна предлагать оба варианта")
        self.assertEqual(branches.get(v.char_id, {}).get("kind"), "arc_dilemma")

    def test_dilemma_not_represented_after_helped(self):
        v = self._char()
        v.arc_stage = 3
        v.arc_outcome = "helped"
        v.player_relation = 80
        branches: dict = {}
        turn = handle_arc_topic(
            self.state, v, claim_reward_fn=_noop_claim, active_branches=branches
        )
        self.assertEqual(turn.choices, [], "повторная диллема после «помощь» недопустима")
        self.assertNotIn("arc_dilemma", branches)
        self.assertEqual(turn.emotion, "happy")

    def test_dilemma_not_represented_after_exposed(self):
        v = self._char()
        v.arc_stage = 3
        v.arc_outcome = "exposed"
        v.player_relation = 80
        branches: dict = {}
        turn = handle_arc_topic(
            self.state, v, claim_reward_fn=_noop_claim, active_branches=branches
        )
        self.assertEqual(turn.choices, [], "повторная диллема после «протокол» недопустима")
        self.assertEqual(turn.emotion, "angry")


class TestCrisisChoicesConsistency(unittest.TestCase):
    def test_choice_crisis_has_options_and_inaction(self):
        for ev_id, choices in CRISIS_CHOICES.items():
            with self.subTest(crisis=ev_id):
                self.assertIn(ev_id, ACT_EVENTS, "кризис с выбором должен быть событием акта")
                self.assertGreaterEqual(
                    len(choices), 2, f"{ev_id}: у диллемы должно быть минимум 2 варианта"
                )
                self.assertIn(ev_id, CRISIS_INACTION, f"{ev_id}: нет варианта бездействия")

    def test_informational_event_has_no_crisis_id(self):
        # act2_film_developed — зацепка без решения: pending_crisis_id для него
        # не ставится, и утренняя сводка не должна требовать «Выберите решение».
        self.assertIn("act2_film_developed", ACT_EVENTS)
        self.assertNotIn("act2_film_developed", CRISIS_CHOICES)


class TestGpuPrewarmHelpers(unittest.TestCase):
    def test_collect_cached_gpu_textures(self):
        try:
            from ui.crisp_text import CrispText
            from ui.crisp_text.prewarm import collect_cached_gpu_textures
        except ImportError:
            self.skipTest("crisp_text недоступен без arcade/PIL")
        t = CrispText("Проверка прогрева", 10, 10, (0, 0, 0, 255), 12)
        warmed = t.warm()
        texs = collect_cached_gpu_textures({"panel": t})
        if warmed:
            self.assertTrue(texs, "после warm() текстура должна быть доступна для GPU-прогрева")
        else:
            self.assertIsInstance(texs, list)


if __name__ == "__main__":
    unittest.main()
