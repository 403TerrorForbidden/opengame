import random
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from core.content.dialogues.stories import ACT_EVENTS, ACT_EVENT_VARIANTS
from core.dialogue.special_topics import handle_cult_dossier_topic
from core.dialogue.topics import build_contextual_topics
from core.event_bus import EventBus
from core.generator import create_new_game
from core.models.entities import WindowIncident
from core.night.incidents import generate_daily_incidents
from core.night.story_director import advance_story_director, _variant_for
from core.rules.ritual_rules import get_ritual_stage_info


class TestWorldReactivity(unittest.TestCase):
    def setUp(self):
        random.seed(1986)
        self.state = create_new_game()
        self.bus = EventBus()

    # --- П2: эскалация инцидентов по актам ---

    def test_act3_incident_pool_extends(self):
        self.state.act = 3
        self.state.day = 9
        kinds_seen = set()
        for _ in range(40):
            incs = generate_daily_incidents(self.state)
            for inc in incs:
                kinds_seen.add(inc.kind)
        self.assertTrue(
            kinds_seen & {"ash_hands", "night_baking"},
            f"в 3 акте должны попадаться новые типы, получено: {kinds_seen}",
        )

    def test_act1_incident_pool_classic(self):
        self.state.act = 1
        self.state.day = 2
        for _ in range(10):
            incs = generate_daily_incidents(self.state)
            for inc in incs:
                self.assertIn(inc.kind, {"enemy_accusation", "theft_report", "noise_complaint", "fuel_dispute"})

    def test_lead_tip_incident_discovers_lead(self):
        from controllers.incident_service import IncidentService
        from controllers.clue_interrogation_service import ClueInterrogationService

        self.state.act = 2
        self.state.day = 5
        undiscovered_before = {ld.lead_id for ld in self.state.leads.values() if not ld.discovered}
        tip = WindowIncident(
            incident_id="inc_tip_test",
            visitor_id="chairman",
            subject_id="",
            kind="lead_tip",
            title="Тихий разговор о странном",
            text="...тест...",
            accept_label="Внести",
            reject_label="Отказаться",
            target_lead_id=sorted(undiscovered_before)[0],
        )
        service = IncidentService(
            self.bus,
            self.state,
            ClueInterrogationService(self.bus, self.state),
        )
        visitor = self.state.characters["chairman"]
        self.assertTrue(service.resolve_incident(visitor, tip, True))
        lead = self.state.leads[tip.target_lead_id]
        self.assertTrue(lead.discovered)
        self.assertTrue(any(tip.target_lead_id in note or lead.title in note for note in self.state.gromov_notes))

    # --- П3: биты реагируют на поведение ---

    def test_variant_helper_prefers_unjustified(self):
        self.state.unjustified_victims = ["Тест Тестов"]
        self.state.proven_cult_ids = {"genius"}
        var = _variant_for("act3_arson_attempt", self.state)
        self.assertIsNotNone(var)
        self.assertIn("произвол", var[0])

    def test_variant_helper_proven_cult(self):
        self.state.proven_cult_ids = {"genius"}
        var = _variant_for("act3_arson_attempt", self.state)
        self.assertIsNotNone(var)
        self.assertIn("СПЕШАТ", var[1])

    def test_no_variant_without_player_history(self):
        self.state.unjustified_victims = []
        self.state.proven_cult_ids = set()
        self.assertIsNone(_variant_for("act3_arson_attempt", self.state))
        self.assertIsNone(_variant_for("act1_bridge_out", self.state))

    def test_arson_fires_early_on_cult_pressure(self):
        # за игроком уже числятся ранние биты — очередь дошла до поджога
        self.state.act_events_triggered = [
            "act1_bridge_out",
            "act1_radio_storm",
            "act2_bread_scare",
            "act2_film_developed",
            "act2_commission_rumor",
        ]
        self.state.day = 7
        self.state.ritual_progress = 60
        self.state.act = 3
        logs: list[str] = []
        advance_story_director(self.state, logs)
        self.assertIn("act3_arson_attempt", self.state.act_events_triggered)

    def test_arson_not_early_without_pressure(self):
        self.state.act_events_triggered = [
            "act1_bridge_out",
            "act1_radio_storm",
            "act2_bread_scare",
            "act2_film_developed",
            "act2_commission_rumor",
        ]
        self.state.day = 7
        self.state.ritual_progress = 10
        self.state.act = 3
        logs: list[str] = []
        advance_story_director(self.state, logs)
        self.assertNotIn("act3_arson_attempt", self.state.act_events_triggered)

    def test_variants_catalog_covers_declared_events(self):
        for ev_id, variants in ACT_EVENT_VARIANTS.items():
            self.assertIn(ev_id, ACT_EVENTS)
            for cond, spec in variants.items():
                self.assertIn(cond, ("proven_cult", "unjustified"))
                self.assertIn("log", spec)
                self.assertIn("crisis_text", spec)

    # --- П4: досье-сцены культовиков ---

    def _pick_cultist(self):
        cultist = next(
            (c for c in self.state.characters.values() if c.layer2_faction == "cult"),
            None,
        )
        return cultist

    def test_cult_dossier_scene_first_and_echo(self):
        cultist = self._pick_cultist()
        self.assertIsNotNone(cultist)
        turn = handle_cult_dossier_topic(self.state, cultist, f"cult_dossier:{cultist.char_id}")
        self.assertIsNotNone(turn)
        self.assertGreater(len(turn.text), 60)
        self.assertIn("cult_dossier:", turn.topic_id)
        # второй вызов — короткое эхо, не повтор сцены
        turn2 = handle_cult_dossier_topic(self.state, cultist, f"cult_dossier:{cultist.char_id}")
        self.assertIsNotNone(turn2)
        self.assertNotEqual(turn.text, turn2.text)

    def test_dossier_returns_none_for_peaceful(self):
        peaceful = next(
            (c for c in self.state.characters.values() if c.layer2_faction == "peaceful"),
            None,
        )
        self.assertIsNotNone(peaceful)
        self.assertIsNone(handle_cult_dossier_topic(self.state, peaceful, "cult_dossier:x"))

    def test_dossier_topic_offered_in_slot2(self):
        cultist = self._pick_cultist()
        self.assertIsNotNone(cultist)
        topics = build_contextual_topics(
            self.state,
            cultist,
            visit_state={"topics": set(), "branches": set()},
            has_rewarded_fn=lambda ch, key: False,
            ensure_flags_fn=lambda ch: getattr(ch, "memory_flags", []),
        )
        ids = [t.topic_id for t in topics]
        self.assertIn(f"cult_dossier:{cultist.char_id}", ids)

    def test_ritual_stage_info_unchanged(self):
        self.assertEqual(get_ritual_stage_info(0)[0], 1)
        self.assertEqual(get_ritual_stage_info(100)[0], 4)


if __name__ == "__main__":
    unittest.main()
