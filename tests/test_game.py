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
from core.night.morning import apply_morning_transition
from core.night_sim import resolve_night_phase
from core.rules import (
    check_council_standing,
    compute_village_epilogue,
    evaluate_tactic,
    hand_over_clue,
    mark_faction_quarrel,
)
from core.text_utils import paginate_text
from data.db_manager import DatabaseManager
from data.dialogue_db import (
    FACTION_MOTIVES,
    FEMALE_FLIRT_REPLIES,
    PERSONAL_STORIES,
    get_contextual_quip,
    get_tactic_reply,
    get_transfer_clue_reply,
)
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

    def test_kpz_arrest_reply_survives_the_night(self):
        """Посадил просяимого в КПЗ — ответ фракции обязан появиться в утренней сводке.

        Раньше вечерняя проверка начисляла награду, но её текст писался в
        night_log, который ночная симуляция заменяет целиком — игрок не видел
        никакой реакции.
        """
        state = create_new_game()
        resolve_night_phase(state)
        self.assertIsNotNone(state.active_note)
        note = state.active_note
        note.action_type = "arrest_kpz"
        state.characters[note.target_id].in_kpz = True

        desk = DeskAndEveningController(self.bus, state, self.db)
        msg = desk.check_anonymous_note_completion()
        self.assertIsNotNone(msg)

        # ночь полностью перезаписывает night_log — ответ не должен потеряться
        resolve_night_phase(state)
        self.assertIn(msg, state.night_log)
        self.assertEqual(state.note_reply, "")

    def test_note_completion_checked_at_morning_transition(self):
        """Требование «обыска избы» исполняется НОЧЬЮ — утром награда должна прийти."""
        state = create_new_game()
        resolve_night_phase(state)
        self.assertIsNotNone(state.active_note)
        note = state.active_note
        target = state.characters[note.target_id]
        # любая записка приводится к «обыску» и требование исполняется ночным обыском
        note.action_type = "search_home"
        target.home_clues[0].discovered_by_player = True
        # прежний отправитель не должен повториться на следующее утро
        prev_sender = note.sender_faction

        logs = apply_morning_transition(state, list(state.characters.values()))
        self.assertTrue(note.completed)
        self.assertTrue(any("ОТВЕТ НА ЗАПИСКУ" in s for s in logs))
        if state.active_note is not None:
            self.assertNotEqual(state.active_note.sender_faction, prev_sender)
            self.assertEqual(
                state.last_note_key,
                f"{state.active_note.sender_faction}:{state.active_note.target_id}",
            )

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

    def test_cult_traits_and_specialist_observations(self):
        state = create_new_game()
        cultists = [c for c in state.characters.values() if c.layer2_faction == "cult"]
        traits = [c.cult_trait for c in cultists]
        self.assertEqual(len(cultists), 3)
        self.assertTrue(all(traits))
        self.assertEqual(len(set(traits)), 3)

        decoys = [c for c in state.characters.values() if c.false_lead_trait]
        self.assertEqual(len(decoys), 2)
        for d in decoys:
            self.assertNotEqual(d.layer2_faction, "cult")

        # Фельдшер при доверии >= 15 выдаёт наблюдение по ожогам (если в деревне есть живой носитель wrist_burn не сам фельдшер)
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)
        paramedic = state.characters["paramedic"]
        paramedic.player_relation = 20
        target = next(c for c in state.characters.values() if c.char_id != "paramedic")
        target.cult_trait = "wrist_burn"

        inter.set_daily_call_queue(["paramedic"])
        inter.call_next_in_queue()
        facts_before = len(state.facts)
        self.assertTrue(inter.chat_or_specialist())
        self.assertTrue(any(h.startswith("spec:wrist_burn:") for h in state.specialist_hints_found))
        self.assertGreater(len(state.facts), facts_before)

    def test_confront_with_fact_clears_innocent_and_cracks_cultist(self):
        state = create_new_game()
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)

        peaceful = next(c for c in state.characters.values() if c.layer2_faction == "peaceful")
        peaceful.intelligence = 5  # средний: оправдывается реальным местом (гений 7+ легендой бы покрывался)
        peaceful.last_night_schedule = {
            1: (2, "barn", "На дальнем сеновале"),
            2: (peaceful.house_ray, "home", "Дома"),
        }
        f1 = StatementFact("cf_p1", peaceful.char_id, peaceful.char_id, 0, 1, peaceful.house_ray, "home", "Был дома")
        f2 = StatementFact("cf_p2", "veteran", peaceful.char_id, 0, 1, 2, "barn", "Видел у сеновала")
        state.facts.extend([f1, f2])

        inter.set_daily_call_queue([peaceful.char_id])
        inter.call_next_in_queue()
        self.assertTrue(inter.confront_with_fact("cf_p1"))
        self.assertTrue(peaceful.cleared_by_alibi)
        self.assertTrue(peaceful.shared_sin)

        cultist = next(c for c in state.characters.values() if c.layer2_faction == "cult")
        cultist.last_night_schedule = {
            1: (2, "bakery", "Потайная печь на просеке на севере"),
            2: (cultist.house_ray, "home", "Дома"),
        }
        c1 = StatementFact("cf_c1", cultist.char_id, cultist.char_id, 0, 1, cultist.house_ray, "home", "Был дома")
        c2 = StatementFact("cf_c2", "veteran", cultist.char_id, 0, 1, 2, "bakery", "Видел у печи")
        c3 = StatementFact("cf_c3", cultist.char_id, cultist.char_id, 0, 2, cultist.house_ray, "home", "Спал дома")
        c4 = StatementFact("cf_c4", "rookie", cultist.char_id, 0, 2, 2, "shrine", "Видел на тропе")
        state.facts.extend([c1, c2, c3, c4])

        inter.set_daily_call_queue([cultist.char_id])
        inter.call_next_in_queue()
        self.assertTrue(inter.confront_with_fact("cf_c1"))
        self.assertEqual(state.known_cult_site_ray, 2)
        self.assertIn(cultist.char_id, state.proven_cult_ids)

    def test_active_cult_relocation_and_witness_intimidation(self):
        random.seed(42)
        state = create_new_game()
        state.cult_site_index = 0
        state.known_cult_site_ray = 1  # Совпадает с CULT_LOCATIONS[0][0]
        # Делаем 1-го сектанта выбывшим — оставшиеся должны перенести точку обряда
        cultists = [c for c in state.characters.values() if c.layer2_faction == "cult"]
        cultists[0].exiled = True

        # Высокое доверие у мирного -> культ припугнёт его ночью
        for c in state.characters.values():
            if c.layer2_faction == "peaceful":
                c.player_relation = 40

        logs = resolve_night_phase(state)
        self.assertNotEqual(state.cult_site_index, 0)
        self.assertEqual(state.known_cult_site_ray, 0)
        self.assertTrue(any("перенесли место сходок" in line for line in logs))
        intimidated = [c for c in state.characters.values() if c.intimidated_by_cult]
        self.assertGreaterEqual(len(intimidated), 1)

        # Следователь может успокоить запуганного свидетеля при хорошем доверии
        state.phase = "day_duty"
        inter = InterrogationController(self.bus, state)
        target = intimidated[0]
        target.player_relation = 20
        inter.set_daily_call_queue([target.char_id])
        inter.call_next_in_queue()
        self.assertTrue(inter.chat_or_specialist())
        self.assertFalse(target.intimidated_by_cult)

    def test_case_board_tags_and_night_raid_outcomes(self):
        flow = GameFlowController(self.bus, self.repo, self.db)
        state = flow.start_new_game(skip_intro=True)
        desk = DeskAndEveningController(self.bus, state, self.db)

        self.assertTrue(desk.set_player_tag("seller", "suspect"))
        self.assertEqual(state.characters["seller"].player_tag, "suspect")
        self.db.save_game(state, slot_id=2)
        loaded = self.db.load_game(slot_id=2)
        self.assertEqual(loaded.characters["seller"].player_tag, "suspect")

        # Успешный рейд с патронами и союзниками
        state.known_cult_site_ray = 2
        state.bullets = 4
        state.characters["ranger"].layer2_faction = "peaceful"
        state.characters["ranger"].player_relation = 50
        ok, summary = flow.resolve_night_raid(stealth_approach=True, shots_fired=3)
        self.assertTrue(ok)
        self.assertEqual(state.phase, "ending")
        self.assertIn("victory", state.ending_code)
        self.assertIn("рейд", summary.lower())

        # Неудачный рейд в одиночку без патронов
        flow2 = GameFlowController(self.bus, self.repo, self.db)
        st2 = flow2.start_new_game(skip_intro=True)
        st2.bullets = 0
        st2.detectives["veteran"].alive = False
        ok2, _ = flow2.resolve_night_raid(stealth_approach=False, shots_fired=0)
        self.assertFalse(ok2)
        self.assertEqual(st2.ending_code, "defeat_raid_failed")

    def test_numpy_sound_synthesizer_builds_all_wavs(self):
        from core.sound_synth import SoundSynthesizer
        synth = SoundSynthesizer()
        for name in SoundSynthesizer._SOUND_SPECS:
            getattr(synth, name)
        expected_files = {
            "sad_intro.wav", "revolver_shot.wav", "day_ambient.wav", "night_ambient.wav",
            "typewriter_click.wav", "drawer_slide.wav", "ink_stamp.wav", "paper_flip.wav",
            "rotary_phone.wav", "revolver_cock.wav", "council_bell.wav",
        }
        for fname in expected_files:
            p = synth._tmp_dir / fname
            self.assertTrue(p.exists(), msg=fname)
            self.assertGreater(p.stat().st_size, 100, msg=fname)

    def test_faction_clue_leverage_own_clan_backfire_and_council_impeachment(self):
        flow = GameFlowController(self.bus, self.repo, self.db)
        state = flow.start_new_game(skip_intro=True)

        moon = [c for c in state.characters.values() if c.layer1_faction == "moonshiners"]
        intel = [c for c in state.characters.values() if c.layer1_faction == "intelligentsia"]
        civ = [c for c in state.characters.values() if c.layer1_faction == "civilian"]
        self.assertGreaterEqual(len(moon), 2)
        self.assertGreaterEqual(len(intel), 2)
        self.assertGreaterEqual(len(civ), 1)

        # 1. Отдача улики на своего же соклановца -> раздражение и падение влияния
        own_clue = Clue(
            clue_id="cl_own_test",
            target_id=moon[1].char_id,
            category="clan_secret",
            title="Тетрадь перегонки",
            description="Тест",
            discovered_by_player=True,
        )
        state.clues[own_clue.clue_id] = own_clue
        state.faction_influence["moonshiners"] = 10
        res_own = hand_over_clue(state, moon[0], own_clue.clue_id)
        self.assertEqual(res_own, "backfired_own_clan")
        self.assertLess(state.faction_influence["moonshiners"], 10)

        # 2. Передача компромата на чужака и соперника возвышает интеллигенцию и прижимает жертв
        c1 = Clue("cl_ext1", civ[0].char_id, "ambiguous_flour", "Мешок муки", "Тест", discovered_by_player=True)
        c2 = Clue("cl_ext2", moon[0].char_id, "clan_secret", "Тетрадь артели", "Тест", discovered_by_player=True)
        state.clues[c1.clue_id] = c1
        state.clues[c2.clue_id] = c2
        self.assertEqual(hand_over_clue(state, intel[0], c1.clue_id), "given_to_rival_clan")
        self.assertEqual(hand_over_clue(state, intel[0], c2.clue_id), "given_to_rival_clan")
        self.assertGreaterEqual(state.faction_influence["intelligentsia"], 40)
        self.assertIn(civ[0].char_id, state.coerced_ids)
        self.assertIn(moon[0].char_id, state.coerced_ids)
        self.assertGreaterEqual(len(state.council_leverage_notes), 2)

        # Пока мы в союзе с возвышенной фракцией — её люди и прижатые голоса поддерживают нас
        for m in intel:
            m.player_relation = 25
        standing_ally = check_council_standing(state)
        self.assertEqual(standing_ally["dominant_faction"], "intelligentsia")
        self.assertFalse(standing_ally["game_over_shame"])
        self.assertGreaterEqual(standing_ally["support"], len(intel))

        # 3. Ссора/удар по возвышенной фракции (арест лидера или обыск без ключа) -> импичмент 2/3 голосов
        leader_intel = next((c for c in intel if c.is_faction_leader), intel[0])
        mark_faction_quarrel(state, leader_intel, severity=2)
        standing_betrayed = check_council_standing(state)
        self.assertTrue(standing_betrayed["game_over_shame"])
        self.assertEqual(standing_betrayed["ousted_by_faction"], "intelligentsia")

        flow.proceed_to_day_duty()
        self.assertEqual(state.phase, "ending")
        self.assertEqual(state.ending_code, "defeat_council_shame")

    def test_village_epilogue_and_save_roundtrip(self):
        state = create_new_game()
        state.faction_influence = {"moonshiners": 5, "intelligentsia": 55}
        title_i, body_i = compute_village_epilogue(state)
        self.assertIn("ИНТЕЛЛИГЕНЦИИ", title_i)
        self.assertIn("архив", body_i.lower())

        state.faction_influence = {"moonshiners": 60, "intelligentsia": 10}
        title_m, body_m = compute_village_epilogue(state)
        self.assertIn("САМОГОНЩИКОВ", title_m)
        self.assertIn("первача", body_m.lower())

        state.faction_influence = {"moonshiners": 15, "intelligentsia": 15}
        title_b, _ = compute_village_epilogue(state)
        self.assertIn("РАВНОВЕСИЕ", title_b)

        state.coerced_ids = {"chairman", "seller"}
        state.faction_betrayed = {"moonshiners": True, "intelligentsia": False}
        state.council_leverage_notes = ["Самогонщики прижали Продавщица Зина"]
        state.village_epilogue = f"{title_m}\n{body_m}"
        self.db.save_game(state, slot_id=3)

        loaded = self.db.load_game(slot_id=3)
        self.assertEqual(loaded.faction_influence, state.faction_influence)
        self.assertEqual(loaded.faction_betrayed, state.faction_betrayed)
        self.assertEqual(loaded.coerced_ids, {"chairman", "seller"})
        self.assertEqual(loaded.council_leverage_notes, state.council_leverage_notes)
        self.assertEqual(loaded.village_epilogue, state.village_epilogue)

    def test_rich_contextual_dialogues_and_pagination_limits(self):
        t_txt, t_emo = get_tactic_reply("geneticist", "bribe_refused", "fallback", "neutral")
        self.assertIn("этиловый спирт", t_txt)
        self.assertEqual(t_emo, "neutral")

        tr_txt, tr_emo = get_transfer_clue_reply("moonshiners", "Почтальон Егор", "given_to_rival_clan")
        self.assertIn("Почтальон Егор", tr_txt)
        self.assertEqual(tr_emo, "happy")

        q_txt, q_emo = get_contextual_quip("chairman", 10, "intelligentsia", "intelligentsia", True, day=2, notes_count=2)
        self.assertIn("сходе", q_txt)
        self.assertEqual(q_emo, "angry")

        for txt in (t_txt, tr_txt, q_txt):
            pages = paginate_text(txt, max_chars_per_line=60, max_lines_per_page=3)
            self.assertGreaterEqual(len(pages), 1)
            for page in pages:
                self.assertLessEqual(len(page.split("\n")), 3)
        self.assertEqual(set(FACTION_MOTIVES.keys()), {"moonshiners", "intelligentsia", "civilian"})


if __name__ == "__main__":
    unittest.main(verbosity=2)
