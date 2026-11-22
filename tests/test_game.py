import random
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import Clue, StatementFact
from core.event_bus import EventBus
from core.generator import create_new_game
from core.night_sim import resolve_night_phase
from core.rules import evaluate_tactic
from core.text_utils import paginate_text
from data.db_manager import DatabaseManager
from data.dialogue_db import FEMALE_FLIRT_REPLIES, PERSONAL_STORIES
from data.repositories import SceneRepository


class TestKolobokGame(unittest.TestCase):
    def setUp(self):
        random.seed(1986)
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.db = DatabaseManager(self.root / "game.db")
        self.repo = SceneRepository(self.root)
        self.bus = EventBus()

    def tearDown(self):
        self.tmp.cleanup()

    def test_initial_four_bullets_and_selpo_ammo_scarcity(self):
        state = create_new_game()
        self.assertEqual(state.bullets, 4)

        state.vodka = 3
        desk = DeskAndEveningController(self.bus, state, self.db)
        ok, _ = desk.buy_in_shop_detailed("Патроны")
        self.assertTrue(ok)
        self.assertEqual(state.bullets, 5)
        self.assertEqual(state.vodka, 1)
        self.assertTrue(state.ammo_bought_tonight)

        # Повторная покупка патронов за тот же вечер запрещена
        state.vodka = 5
        ok2, _ = desk.buy_in_shop_detailed("Патроны")
        self.assertFalse(ok2)
        self.assertEqual(state.bullets, 5)

        # На следующее утро лимит сбрасывается
        resolve_night_phase(state)
        self.assertFalse(state.ammo_bought_tonight)

    def test_dialogue_pagination_never_overflows_bounds(self):
        for cid, story in PERSONAL_STORIES.items():
            full = f"{story['stage_2']}\n\n{story['gromov_tip']}"
            pages = paginate_text(full, max_chars_per_line=60, max_lines_per_page=3)
            self.assertGreaterEqual(len(pages), 1, msg=cid)
            for page in pages:
                lines = page.split("\n")
                self.assertLessEqual(len(lines), 3, msg=f"{cid}: too many lines")
                for ln in lines:
                    self.assertLessEqual(len(ln), 60, msg=f"{cid}: line too long: {ln}")

        for cid, replies in FEMALE_FLIRT_REPLIES.items():
            for idx, txt in enumerate(replies):
                pages = paginate_text(txt, max_chars_per_line=60, max_lines_per_page=3)
                self.assertGreaterEqual(len(pages), 1, msg=f"{cid}#{idx}")
                for page in pages:
                    lines = page.split("\n")
                    self.assertLessEqual(len(lines), 3, msg=f"{cid}#{idx}: too many lines")
                    for ln in lines:
                        self.assertLessEqual(len(ln), 60, msg=f"{cid}#{idx}: line too long: {ln}")

    def test_flirt_and_gift_balance_slow_curve(self):
        state = create_new_game()
        state.phase = "day_duty"
        seller = state.characters["seller"]
        seller.love_id = None
        seller.player_relation = 0
        seller.flirtability = max(3, seller.flirtability)

        # Свободная девушка с первых дней тепло реагирует на флирт (+9), но не влюбляется сразу
        ok, code = evaluate_tactic(state, seller, "flirt")
        self.assertTrue(ok)
        self.assertEqual(code, "flirt_success")
        self.assertEqual(seller.player_relation, 9)
        self.assertEqual(seller.flirt_count, 1)

        # Повторный флирт в тот же день мягко отклоняется без штрафа
        ok_dup, code_dup = evaluate_tactic(state, seller, "flirt")
        self.assertFalse(ok_dup)
        self.assertEqual(code_dup, "flirt_already_today")
        self.assertEqual(seller.player_relation, 9)

        # Накопление до сеновала требует минимум 3 флиртов в разные дни и relation >= 60
        state.day += 1
        seller.player_relation = 52
        seller.flirt_count = 2
        ok_hay, code_hay = evaluate_tactic(state, seller, "flirt")
        self.assertTrue(ok_hay)
        self.assertEqual(code_hay, "flirt_hayloft_unlocked")
        self.assertEqual(seller.player_relation, 61)

        # Девушка в отношениях при низком доверии (< 35) вежливо отказывает без штрафа
        librarian = state.characters["librarian"]
        librarian.love_id = "teacher"
        librarian.player_relation = 10
        ok_taken, code_taken = evaluate_tactic(state, librarian, "flirt")
        self.assertFalse(ok_taken)
        self.assertEqual(code_taken, "flirt_taken")
        self.assertEqual(librarian.player_relation, 10)

        # Подарок / водка можно вручить только 1 раз в день
        state.vodka = 3
        seller.layer1_faction = "civilian"
        seller.greed = 6
        ok_b, _ = evaluate_tactic(state, seller, "bribe_vodka")
        self.assertTrue(ok_b)
        ok_b2, code_b2 = evaluate_tactic(state, seller, "bribe_vodka")
        self.assertFalse(ok_b2)
        self.assertEqual(code_b2, "gift_already_today")

    def test_db_commit_and_full_roundtrip_save_load(self):
        state = create_new_game()
        state.call_queue = ["seller", "milkmaid"]
        state.visitor_actions_left = 1
        state.hayloft_visited_tonight = True
        state.ammo_bought_tonight = True
        state.psycho_contact_unlocked = True
        state.unjustified_victims = ["Конюх Антон"]
        state.last_night_findings = ["Григорьич нашёл при обыске (Продавщица Раиса): «Мешок муки»"]
        state.gromov_chapter = 3
        self.assertGreaterEqual(len(state.daily_incidents), 1)
        self.db.save_game(state, slot_id=1)

        db2 = DatabaseManager(self.root / "game.db")
        loaded = db2.load_game(slot_id=1)
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.bullets, 4)
        self.assertEqual(loaded.call_queue, ["seller", "milkmaid"])
        self.assertEqual(loaded.visitor_actions_left, 1)
        self.assertTrue(loaded.hayloft_visited_tonight)
        self.assertTrue(loaded.ammo_bought_tonight)
        self.assertTrue(loaded.psycho_contact_unlocked)
        self.assertEqual(loaded.unjustified_victims, ["Конюх Антон"])
        self.assertEqual(loaded.last_night_findings, state.last_night_findings)
        self.assertEqual(loaded.gromov_chapter, 3)
        self.assertEqual(len(loaded.daily_incidents), len(state.daily_incidents))

        db2.record_ending("victory_cult_destroyed", 4, "Test summary")
        db2.record_match(loaded)

    def test_no_5day_cap_and_ritual_progression(self):
        flow = GameFlowController(self.bus, self.repo, self.db)
        state = flow.start_new_game(skip_intro=True)
        for _ in range(6):
            state.ritual_progress = 40
            flow.run_night_and_next_morning()
        self.assertEqual(state.day, 7)
        self.assertNotEqual(state.phase, "ending")

        state.ritual_progress = 100
        flow.proceed_to_evening()
        self.assertEqual(state.phase, "ending")
        self.assertEqual(state.ending_code, "defeat_ritual_complete")

    def test_personality_independent_of_faction_and_cult(self):
        state = create_new_game()
        for ch in state.characters.values():
            self.assertNotIn("Культа", ch.secret)
            self.assertNotIn("Пекарь", ch.secret)
            self.assertNotIn("Младший брат", ch.secret)
            self.assertNotIn("самогонщиков", ch.bio.lower())
            self.assertNotIn("алкогольной интеллигенции", ch.bio.lower())
            self.assertNotIn("баме", ch.bio.lower())
            self.assertNotIn("щенков", ch.secret.lower())

    def test_psycho_50_percent_spawn_distribution(self):
        psycho_count = 0
        runs = 200
        for i in range(runs):
            random.seed(1000 + i)
            st = create_new_game()
            if any(c.layer2_faction == "psycho" for c in st.characters.values()):
                psycho_count += 1
        self.assertGreater(psycho_count, 70)
        self.assertLess(psycho_count, 130)

    def test_heart_to_heart_daily_cap_and_psycho_reveal(self):
        state = create_new_game()
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)
        desk = DeskAndEveningController(self.bus, state, self.db)

        psycho = next((c for c in state.characters.values() if c.layer2_faction == "psycho"), None)
        if not psycho:
            psycho = state.characters["tractor"]
            psycho.layer2_faction = "psycho"

        inter.set_daily_call_queue([psycho.char_id])
        self.assertTrue(inter.call_next_in_queue())

        inter.ask_about_self()
        self.assertEqual(psycho.unlocked_bg_stage, 1)

        psycho.player_relation = 25
        self.assertTrue(inter.talk_heart_to_heart())
        self.assertEqual(psycho.unlocked_bg_stage, 2)
        self.assertGreaterEqual(len(state.gromov_notes), 2)

        # Повторная беседа по душам в тот же день не открывает следующую ступень сразу!
        psycho.player_relation = 55
        self.assertTrue(inter.talk_heart_to_heart())
        self.assertEqual(psycho.unlocked_bg_stage, 2)

        # На следующий день открывается 3-я ступень
        state.day += 1
        state.visitor_actions_left = 3
        self.assertTrue(inter.talk_heart_to_heart())
        self.assertEqual(psycho.unlocked_bg_stage, 3)
        self.assertTrue(psycho.shared_sin)

        ok, _ = desk.hire_psycho_killer("chairman")
        self.assertFalse(ok)

        state.day += 1
        psycho.player_relation = 75
        state.visitor_actions_left = 3
        self.assertTrue(inter.talk_heart_to_heart())
        self.assertTrue(psycho.psycho_revealed)
        self.assertTrue(state.psycho_contact_unlocked)

        ok, _ = desk.hire_psycho_killer("chairman")
        self.assertTrue(ok)
        self.assertFalse(state.characters["chairman"].alive)

    def test_mutual_cover_up_alibi_cracked_in_notebook(self):
        state = create_new_game()
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)
        desk = DeskAndEveningController(self.bus, state, self.db)

        speaker = state.characters["seller"]
        peer = state.characters["milkmaid"]
        speaker.friend_ids = [peer.char_id]
        speaker.love_id = None
        speaker.enemy_ids = []
        speaker.known_sightings.clear()
        speaker.player_relation = 25
        peer.last_night_schedule = {1: (2, "shrine", "Капище"), 2: (peer.house_ray, "home", "Дома")}

        inter.set_daily_call_queue([speaker.char_id])
        inter.call_next_in_queue()
        inter.ask_about_sightings()

        cover_fact = next(f for f in state.facts if f.fact_id.startswith(f"cover_{speaker.char_id}_{peer.char_id}"))
        self.assertTrue(cover_fact.is_lie)

        det_fact = StatementFact("det_test", "veteran", peer.char_id, 0, 1, 2, "shrine", "Зафиксировал на капище")
        state.facts.append(det_fact)
        self.assertTrue(desk.compare_notebook_facts(cover_fact.fact_id, det_fact.fact_id))
        self.assertIn(peer.char_id, state.contradiction_targets)

    def test_window_incident_resolution(self):
        state = create_new_game()
        state.phase = "day_duty"
        self.assertGreaterEqual(len(state.daily_incidents), 1)
        inc = state.daily_incidents[0]
        inter = InterrogationController(self.bus, state)
        inter.set_daily_call_queue([inc.visitor_id])
        self.assertTrue(inter.call_next_in_queue())
        self.assertEqual(inter.get_current_incident().incident_id, inc.incident_id)
        self.assertTrue(inter.resolve_current_incident(True))
        self.assertTrue(inc.resolved)
        self.assertIsNone(inter.get_current_incident())

    def test_anti_speedrun_revolver_gate(self):
        state = create_new_game()
        state.phase = "day_duty"
        state.revolver_drawn = True
        inter = InterrogationController(self.bus, state)
        cultist = next(c for c in state.characters.values() if c.layer2_faction == "cult")

        inter.set_daily_call_queue([cultist.char_id])
        inter.call_next_in_queue()
        anger_before = state.village_anger
        self.assertTrue(inter.shoot_visitor())
        self.assertEqual(state.village_anger, anger_before + 30)
        self.assertIn(cultist.name, state.unjustified_victims)

        cultist2 = next(c for c in state.characters.values() if c.layer2_faction == "cult" and c.alive)
        state.proven_cult_ids.add(cultist2.char_id)
        inter.set_daily_call_queue([cultist2.char_id])
        inter.call_next_in_queue()
        anger_before2 = state.village_anger
        self.assertTrue(inter.shoot_visitor())
        self.assertLessEqual(state.village_anger, anger_before2)

    def test_planted_clue_not_proven_by_show_and_rejected_by_council(self):
        flow = GameFlowController(self.bus, self.repo, self.db)
        state = flow.start_new_game(skip_intro=True)
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)

        innocent = next(c for c in state.characters.values() if c.layer2_faction == "peaceful")
        other = next(c for c in state.characters.values() if c.char_id != innocent.char_id)
        fake_clue = Clue(
            clue_id="fake_test",
            target_id=innocent.char_id,
            category="explicit_cult",
            title="Подброшенный рушник",
            description="Тест",
            discovered_by_player=True,
            is_planted=True,
        )
        state.clues[fake_clue.clue_id] = fake_clue

        inter.set_daily_call_queue([other.char_id])
        inter.call_next_in_queue()
        inter.show_or_give_clue(fake_clue.clue_id, transfer=False)
        self.assertNotIn(innocent.char_id, state.proven_cult_ids)

        events = []
        self.bus.subscribe("COUNCIL_CLUE_REJECTED", lambda ev: events.append(ev))
        res = flow.present_cult_clue_to_council(fake_clue.clue_id)
        self.assertFalse(res)
        self.assertEqual(len(events), 1)
        self.assertIn("ФАЛЬШИВКА", state.council_feedback)

    def test_contradiction_comparison_does_not_spoil_cult_category(self):
        state = create_new_game()
        desk = DeskAndEveningController(self.bus, state, self.db)
        cultist = next(c for c in state.characters.values() if c.layer2_faction == "cult")
        f1 = StatementFact("f1", cultist.char_id, cultist.char_id, 1, 1, 1, "home", "Был дома")
        f2 = StatementFact("f2", "chairman", cultist.char_id, 1, 1, 2, "sighting", "Шёл на север")
        state.facts.extend([f1, f2])

        self.assertTrue(desk.compare_notebook_facts("f1", "f2"))
        cl = next(c for c in state.clues.values() if c.clue_id.startswith("contradiction_"))
        self.assertEqual(cl.category, "contradiction")
        self.assertIn(cultist.char_id, state.contradiction_targets)

    def test_morning_anonymous_note_and_completion_reward(self):
        state = create_new_game()
        resolve_night_phase(state)
        self.assertIsNotNone(state.active_note)
        target = state.characters[state.active_note.target_id]
        if state.active_note.action_type == "arrest_kpz":
            target.in_kpz = True
        else:
            target.home_clues[0].discovered_by_player = True

        vodka_before = state.vodka
        desk = DeskAndEveningController(self.bus, state, self.db)
        msg = desk.check_anonymous_note_completion()
        self.assertIsNotNone(msg)
        self.assertEqual(state.vodka, vodka_before + 1)
        self.assertTrue(state.active_note.completed)

    def test_honest_visit_alibi_at_trust(self):
        state = create_new_game()
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)
        peaceful = next(c for c in state.characters.values() if c.layer2_faction == "peaceful")
        peaceful.player_relation = 35
        peaceful.last_night_schedule = {
            1: (2, "visit", "В гостях у Доярка Глаша (Изба №3)"),
            2: (peaceful.house_ray, "home", "Дома"),
        }
        inter.set_daily_call_queue([peaceful.char_id])
        inter.call_next_in_queue()
        inter.ask_night_whereabouts(1)
        alibi = next(f for f in state.facts if f.fact_id == f"alibi_{peaceful.char_id}_d0_h1")
        self.assertEqual(alibi.location_type, "visit")
        self.assertFalse(alibi.is_lie)

    def test_detective_search_populates_last_night_findings(self):
        state = create_new_game()
        target = next(c for c in state.characters.values() if c.home_clues)
        target.home_clues[0].discovered_by_player = False
        clue_title = target.home_clues[0].title

        vet = state.detectives["veteran"]
        vet.orders = {1: {"action": "search", "target_id": target.char_id, "lethal": False}}

        logs = resolve_night_phase(state)
        self.assertTrue(
            any(clue_title in item for item in state.last_night_findings),
            msg=f"Expected '{clue_title}' in last_night_findings={state.last_night_findings}",
        )
        self.assertTrue(any("НАЙДЕНА УЛИКА!" in line for line in logs))

    def test_blackmail_yields_meaningful_payoff(self):
        state = create_new_game()
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)

        # 1. Шантаж сектанта реальной уликой выдаёт точку сбора и ориентир сообщника
        cultist = next(
            c for c in state.characters.values()
            if c.layer2_faction == "cult" and not c.is_faction_leader
        )
        cult_clue = Clue(
            clue_id="bm_cult_test",
            target_id=cultist.char_id,
            category="explicit_cult",
            title="Медный штамп Первого Хлеба",
            description="Найден под половицей",
            discovered_by_player=True,
            is_planted=False,
        )
        state.clues[cult_clue.clue_id] = cult_clue
        cultist.last_night_schedule = {
            1: (2, "bakery", "Потайная печь на просеке на севере"),
            2: (cultist.house_ray, "home", "Дома"),
        }

        captured = []
        self.bus.subscribe("SHOW_DIALOGUE", lambda ev: captured.append(ev))
        inter.set_daily_call_queue([cultist.char_id])
        inter.call_next_in_queue()
        notes_before = len(state.gromov_notes)

        self.assertTrue(inter.apply_tactic("blackmail", extra=cult_clue.clue_id))
        self.assertIn(cultist.char_id, state.proven_cult_ids)
        self.assertGreater(len(state.gromov_notes), notes_before)
        self.assertTrue(any(f.fact_id.startswith(f"cult_leak_{cultist.char_id}") for f in state.facts))
        self.assertIn("печь", captured[-1].payload["text"].lower())

        # 2. Шантаж мирного жителя раскрывает секрет и конкретную ночную вылазку (или ключ/водку)
        peaceful = next(
            c for c in state.characters.values()
            if c.layer2_faction == "peaceful" and not c.is_faction_leader and not (c.bravery >= 9 and c.resilience >= 9)
        )
        flour_clue = Clue(
            clue_id="bm_flour_test",
            target_id=peaceful.char_id,
            category="ambiguous_flour",
            title="Мешок муки без клейма",
            description="Найден в сенях",
            discovered_by_player=True,
            is_planted=False,
        )
        state.clues[flour_clue.clue_id] = flour_clue

        other = next(
            c for c in state.characters.values()
            if c.char_id != peaceful.char_id and c.layer2_faction == "cult"
        )
        peaceful.enemy_ids = [other.char_id]
        peaceful.friend_ids = []
        peaceful.love_id = None
        other.last_night_schedule = {
            1: (1, "shrine", "Капище в чаще на западе"),
            2: (other.house_ray, "home", "Дома"),
        }

        state.day += 1
        inter.set_daily_call_queue([peaceful.char_id])
        inter.call_next_in_queue()
        self.assertTrue(inter.apply_tactic("blackmail", extra=flour_clue.clue_id))
        self.assertTrue(peaceful.shared_sin)
        self.assertIn(peaceful.char_id, state.revealed_sins)
        self.assertTrue(any(f.fact_id.startswith(f"bm_crack_{peaceful.char_id}_") for f in state.facts))
        self.assertIn(peaceful.secret, captured[-1].payload["text"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
