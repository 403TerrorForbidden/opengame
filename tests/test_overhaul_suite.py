import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import Clue, StatementFact
from core.event_bus import EventBus
from core.night_sim import resolve_night_phase
from core.rules import (
    check_facts_contradiction,
    compute_character_epilogues,
    evaluate_tactic,
    has_secret_passage_lead,
    shift_composure,
)
from data.db_manager import DatabaseManager
from data.dialogues import GROMOV_CHAPTERS, PERSONAL_ARCS, STORY_LEADS
from data.repositories import SceneRepository


class OverhaulGameTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp_path = Path(self._tmp.name)
        self.bus = EventBus()
        self.repo = SceneRepository(ROOT_DIR)
        self.db = DatabaseManager(self.tmp_path / "test_game.db")
        self.flow = GameFlowController(self.bus, self.repo, self.db)
        self.state = self.flow.start_new_game(skip_intro=True)
        self.inter = InterrogationController(self.bus, self.state)
        self.desk = DeskAndEveningController(self.bus, self.state, self.db)

    def tearDown(self):
        self._tmp.cleanup()

    def test_world_generation_and_ties(self):
        self.assertEqual(len(self.state.characters), 11)
        cultists = [c for c in self.state.characters.values() if c.layer2_faction == "cult"]
        self.assertEqual(len(cultists), 3)
        leaders = [c for c in cultists if c.layer2_role == "Глава Культа"]
        self.assertEqual(len(leaders), 1)
        self.assertEqual(leaders[0].intelligence, 10)
        self.assertEqual(leaders[0].resilience, 10)

        lovers = [c for c in self.state.characters.values() if c.love_id is not None]
        friends = [c for c in self.state.characters.values() if len(c.friend_ids) == 1]
        enemies = [c for c in self.state.characters.values() if len(c.enemy_ids) == 1]
        self.assertEqual(len(lovers), 2)
        self.assertEqual(len(friends), 2)
        self.assertEqual(len(enemies), 2)

        self.assertGreaterEqual(len(self.state.night_log), 1)
        self.assertGreaterEqual(len(self.state.facts), 1)
        self.assertEqual(self.state.max_days, 10)
        self.assertEqual(self.state.act, 1)
        self.assertEqual(set(self.state.leads.keys()), set(STORY_LEADS.keys()))

    def test_vodka_bribe_and_faction_jealousy(self):
        moonshiner = next(c for c in self.state.characters.values() if c.layer1_faction == "moonshiners")
        start_vodka = self.state.vodka
        ok, code = evaluate_tactic(self.state, moonshiner, "bribe_vodka")
        self.assertFalse(ok)
        self.assertEqual(code, "bribe_moonshiner_offended")
        self.assertEqual(self.state.vodka, start_vodka)

        civ = self.state.characters["chairman"]
        civ.layer1_faction = "civilian"
        civ.greed = 2
        ok2, code2 = evaluate_tactic(self.state, civ, "bribe_vodka")
        self.assertFalse(ok2)
        self.assertEqual(code2, "bribe_refused")
        self.assertEqual(self.state.vodka, start_vodka)

        intel = self.state.characters["postman"]
        intel.layer1_faction = "intelligentsia"
        intel.greed = 8
        groom = self.state.characters["groom"]
        groom.layer1_faction = "moonshiners"
        groom.player_relation = 0
        moon_rel_before = groom.player_relation
        ok3, _ = evaluate_tactic(self.state, intel, "bribe_vodka")
        self.assertTrue(ok3)
        self.assertEqual(self.state.vodka, start_vodka - 1)
        self.assertLess(groom.player_relation, moon_rel_before)

    def test_flirt_and_hayloft(self):
        girl = self.state.characters["milkmaid"]
        girl.love_id = None
        girl.flirtability = 8
        girl.player_relation = 40

        for step in range(1, 4):
            ok, code = evaluate_tactic(self.state, girl, "flirt")
            self.assertTrue(ok)
            self.assertEqual(code, "flirt_hayloft_unlocked" if step == 3 else "flirt_success")
            self.state.day += 1

        scene = self.desk.go_to_hayloft(girl.char_id)
        self.assertIsNotNone(scene)
        self.assertGreater(len(scene), 10)

    def test_interrogation_free_questions_and_archivist_check(self):
        self.state.phase = "day_duty"
        self.inter.set_daily_call_queue(["geneticist", "milkmaid"])
        self.assertTrue(self.inter.call_next_in_queue())
        self.assertEqual(self.state.visitor_actions_left, 3)

        self.inter.ask_about_self()
        self.inter.ask_night_whereabouts(1)
        self.inter.ask_night_whereabouts(2)
        self.assertEqual(self.state.visitor_actions_left, 1)

        arkadiy = self.state.characters["geneticist"]
        arkadiy.layer2_faction = "peaceful"
        planted = Clue(
            "planted_test", "milkmaid", "explicit_cult", "Рушник", "Подброшено",
            discovered_by_player=True, is_planted=True,
        )
        self.state.clues["planted_test"] = planted

        self.inter.show_or_give_clue("planted_test", transfer=False)
        self.assertFalse(planted.verified_by_archivist)
        self.assertEqual(self.state.visitor_actions_left, 0)

    def test_shooting_unjustified_victim_creates_village_memory(self):
        self.state.phase = "day_duty"
        innocent = self.state.characters["chairman"]
        innocent.layer2_faction = "peaceful"
        self.inter.set_daily_call_queue(["chairman", "postman"])
        self.inter.call_next_in_queue()

        self.state.revolver_drawn = True
        bullets_before = self.state.bullets
        self.assertTrue(self.inter.shoot_visitor())
        self.assertEqual(self.state.bullets, bullets_before - 1)
        self.assertFalse(innocent.alive)
        self.assertIn(innocent.name, self.state.unjustified_victims)

    def test_notebook_contradiction_and_night_sim(self):
        f1 = StatementFact("f_a", "tractor", "tractor", 1, 1, 1, "home", "[Степан] Был дома")
        f2 = StatementFact("f_b", "postman", "tractor", 1, 1, 3, "shrine", "[Егор] Видел Степана на капище")
        self.state.facts.extend([f1, f2])

        self.assertTrue(check_facts_contradiction(f1, f2))
        self.assertTrue(self.desk.compare_notebook_facts("f_a", "f_b"))
        self.assertIn("contradiction_tractor_d1_h1", self.state.clues)

        self.desk.set_detective_order("veteran", 1, "tail", "tractor", lethal=False)
        logs = resolve_night_phase(self.state)
        self.assertEqual(self.state.day, 2)
        self.assertEqual(self.state.phase, "morning_report")
        self.assertFalse(self.state.hayloft_visited_tonight)
        self.assertGreaterEqual(len(logs), 1)

    def test_ten_shift_campaign_acts_and_8_gromov_chapters(self):
        self.assertEqual(len(GROMOV_CHAPTERS), 8)
        for _ in range(9):
            resolve_night_phase(self.state)
        self.assertEqual(self.state.day, 10)
        self.assertEqual(self.state.act, 3)
        self.assertGreaterEqual(self.state.gromov_chapter, 7)
        self.assertLess(self.state.ritual_progress, 100)
        self.assertGreaterEqual(len(self.state.act_events_triggered), 3)

    def test_contextual_dialogue_branches_composure_and_all_11_arcs(self):
        self.state.phase = "day_duty"
        empty_topics = self.inter.get_contextual_topics()
        self.assertEqual(len(empty_topics), 3)
        self.assertTrue(all(t.topic_id.startswith("empty_") for t in empty_topics))

        self.assertEqual(set(PERSONAL_ARCS.keys()), set(self.state.characters.keys()))

        # Проверка ветвлений и шкалы нервов на примере председателя
        ch = self.state.characters["chairman"]
        self.inter.call_resident_to_window(ch.char_id)
        topics = self.inter.get_contextual_topics()
        self.assertEqual(len(topics), 3)
        self.assertTrue(topics[0].topic_id.startswith("intro:"))

        turn = self.inter.start_topic(topics[0].topic_id)
        self.assertGreaterEqual(len(turn.choices), 2)
        self.inter.choose_dialogue_branch(turn.choices[0].choice_id)
        self.assertGreaterEqual(ch.unlocked_bg_stage, 1)

        # Повторный get_contextual_topics переводит слот 1 в предметный вопрос probe:
        topics2 = self.inter.get_contextual_topics()
        self.assertTrue(topics2[0].topic_id.startswith("probe:"))
        turn_probe = self.inter.start_topic(topics2[0].topic_id)
        self.assertGreaterEqual(len(turn_probe.choices), 2)
        self.inter.choose_dialogue_branch("press")

        # Проверка состояний нервов с учётом стойкости
        ch.composure = 100
        ch.resilience = 5  # res_factor = 0.90
        self.assertEqual(shift_composure(ch, -40), "tense")    # 100 - 36 = 64
        self.assertEqual(shift_composure(ch, -35), "shaken")   # 64 - 32 = 32
        self.assertEqual(shift_composure(ch, -30), "cracked")  # 32 - 27 = 5

        # Проход всех 11 личных арок (этапы 0 -> 1 -> 2 -> дилемма help/expose)
        for idx, (cid, resident) in enumerate(self.state.characters.items()):
            resident.in_kpz = False
            resident.alive = True
            resident.exiled = False
            resident.player_relation = 35
            resident.composure = 85
            resident.arc_stage = 0
            resident.arc_outcome = ""
            # В рамках теста прогона всех 11 персонажей сбрасываем суточный счётчик смены
            self.state.calls_used_today = 0
            self.inter.call_resident_to_window(cid)
            for _step in range(3):
                self.state.visitor_actions_left = 3
                turn_arc = self.inter.start_topic(f"arc:{cid}:{resident.arc_stage}")
                if turn_arc.choices:
                    pick = "arc_help" if idx % 2 == 0 else "arc_expose"
                    self.inter.choose_dialogue_branch(pick)
            self.assertIn(resident.arc_outcome, ("helped", "exposed"))
            self.assertEqual(resident.arc_stage, 3)

        epilogues = compute_character_epilogues(self.state)
        self.assertEqual(len(epilogues), 11)

    def test_lead_inspection_and_secret_passage_unlock(self):
        self.state.phase = "day_duty"
        lib = self.state.characters["librarian"]
        lib.alive = True
        lib.exiled = False
        lib.in_kpz = False
        lib.layer2_faction = "peaceful"

        lead = self.state.leads["lead_notebooks_1934"]
        lead.discovered = True
        self.assertTrue(has_secret_passage_lead(self.state))

        self.inter.call_resident_to_window("librarian")
        turn = self.inter.present_lead("lead_notebooks_1934")
        self.assertIsNotNone(turn)
        self.assertTrue(lead.verified)

        # Предъявление зацепки культисту снижает его самообладание
        cultist = next(c for c in self.state.characters.values() if c.layer2_faction == "cult" and c.char_id != "librarian")
        cultist.alive = True
        cultist.exiled = False
        cultist.in_kpz = False
        comp_before = cultist.composure
        self.inter.call_resident_to_window(cultist.char_id)
        self.inter.present_lead("lead_notebooks_1934")
        self.assertLess(cultist.composure, comp_before)

    def test_interactive_3_stage_night_raid_and_sqlite_migration(self):
        # Сохранение и загрузка нового состояния
        self.state.vodka = 7
        self.state.act = 2
        self.state.sector_sightings[2] = 1
        self.state.leads["lead_notebooks_1934"].discovered = True
        self.db.save_game(self.state)
        loaded = self.db.load_game()
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.vodka, 7)
        self.assertEqual(loaded.act, 2)
        self.assertEqual(loaded.sector_sightings.get(2), 1)
        self.assertTrue(loaded.leads["lead_notebooks_1934"].discovered)

        # Проверка совместимости со старым форматом сохранения (без act, leads, arc_stage и т.п.)
        conn = self.db._connect()
        try:
            row = conn.execute("SELECT state_json FROM saves WHERE slot_id = 1").fetchone()
            legacy = json.loads(row["state_json"])
            for new_key in ("act", "max_days", "leads", "sector_sightings", "raid_phase", "raid_log"):
                legacy.pop(new_key, None)
            for ch_dict in legacy["characters"].values():
                for k in ("composure", "nerve_state", "arc_stage", "arc_outcome", "asked_topics"):
                    ch_dict.pop(k, None)
            with conn:
                conn.execute("UPDATE saves SET state_json = ? WHERE slot_id = 1", (json.dumps(legacy, ensure_ascii=False),))
        finally:
            conn.close()

        migrated = self.db.load_game()
        self.assertIsNotNone(migrated)
        self.assertEqual(migrated.act, 1)
        self.assertEqual(migrated.max_days, 10)
        self.assertEqual(len(migrated.characters), 11)

        # Прогон 3-этапного интерактивного ночного рейда до победы со спасением Громова
        self.state.bullets = 4
        self.state.ritual_progress = 45
        self.state.known_cult_site_ray = 2
        self.state.characters["ranger"].layer2_faction = "peaceful"
        self.state.characters["ranger"].player_relation = 50
        self.state.leads["lead_notebooks_1934"].discovered = True

        self.flow.start_interactive_raid()
        self.assertEqual(self.state.raid_phase, 1)
        r1 = self.flow.advance_raid_stage("stealth")
        self.assertFalse(r1["done"])
        self.assertEqual(self.state.raid_phase, 2)

        r2 = self.flow.advance_raid_stage("secret_tunnel")
        self.assertFalse(r2["done"])
        self.assertEqual(self.state.raid_phase, 3)

        r3 = self.flow.advance_raid_stage("rescue_gromov")
        self.assertTrue(r3["done"])
        self.assertTrue(r3["ok"])
        self.assertEqual(r3["code"], "victory_cult_destroyed_gromov_saved")
        self.assertEqual(self.state.phase, "ending")

    def test_strict_six_witnesses_per_day_cap_and_morning_reset(self):
        self.state.phase = "day_duty"
        all_ids = list(self.state.characters.keys())
        self.assertEqual(len(all_ids), 11)

        # Попытка задать очередь > 6 урезается ровно до 6
        self.assertTrue(self.inter.set_daily_call_queue(all_ids))
        self.assertEqual(len(self.state.call_queue), 6)

        called = []
        for _ in range(8):
            if self.inter.call_next_in_queue():
                called.append(self.inter.current_visitor.char_id)
        self.assertEqual(len(called), 6)
        self.assertEqual(self.state.calls_used_today, 6)
        self.assertEqual(self.state.calls_left_today, 0)

        # Повторное открытие телефона / попытка добавить ещё в ту же смену строго запрещены
        self.assertFalse(self.inter.set_daily_call_queue(all_ids[6:]))
        self.assertEqual(self.state.call_queue, [])
        self.assertFalse(self.inter.call_resident_to_window(all_ids[6]))

        # После ночи счётчик сбрасывается и снова доступно 6 вызовов
        resolve_night_phase(self.state)
        self.state.phase = "day_duty"
        self.assertEqual(self.state.calls_used_today, 0)
        self.assertEqual(self.state.calls_left_today, 6)
        self.assertTrue(self.inter.set_daily_call_queue(all_ids[6:9]))
        self.assertEqual(len(self.state.call_queue), 3)

    def test_detective_works_only_one_half_per_night(self):
        cids = list(self.state.characters.keys())
        # Назначение на II половину должно автоматически снимать приказ на I половину
        self.assertTrue(self.desk.set_detective_order("veteran", 1, "tail", cids[0]))
        self.assertEqual(list(self.state.detectives["veteran"].orders.keys()), [1])

        self.assertTrue(self.desk.set_detective_order("veteran", 2, "tail", cids[1]))
        self.assertEqual(list(self.state.detectives["veteran"].orders.keys()), [2])

        # Защита от старых сохранений / прямого заполнения обоих слотов: исполняется только 1 приказ
        self.state.detectives["rookie"].orders = {
            1: {"action": "tail", "target_id": cids[2], "lethal": False},
            2: {"action": "tail", "target_id": cids[3], "lethal": False},
        }
        facts_before = len(self.state.facts)
        resolve_night_phase(self.state)
        vet_facts = [f for f in self.state.facts[facts_before:] if f.speaker_id == "veteran"]
        rookie_facts = [f for f in self.state.facts[facts_before:] if f.speaker_id == "rookie"]
        self.assertLessEqual(len(vet_facts), 1)
        self.assertLessEqual(len(rookie_facts), 1)

    def test_ui_fonts_not_narrow_or_microscopic(self):
        import re

        ui_dir = ROOT_DIR / "ui"
        widgets_src = (ui_dir / "widgets.py").read_text(encoding="utf-8")
        # FONT_HEADER больше не использует узкий PT Sans Narrow
        m = re.search(r"FONT_HEADER\s*=\s*\(([^)]+)\)", widgets_src)
        self.assertIsNotNone(m)
        self.assertNotIn("Narrow", m.group(1))

        # Ни в одном файле UI не используется FONT_CONDENSED и нет кегля <= 11pt
        for py_file in sorted(ui_dir.rglob("*.py")):
            src = py_file.read_text(encoding="utf-8")
            if py_file.name != "widgets.py":
                self.assertNotIn("FONT_CONDENSED", src, f"Узкий FONT_CONDENSED найден в {py_file}")
            tiny = re.findall(r"font_size\s*=\s*(\d+)", src)
            for val in tiny:
                self.assertGreaterEqual(int(val), 12, f"Слишком мелкий font_size={val} в {py_file}")

    def test_crisp_text_engine_and_decluttered_desk_hud(self):
        from ui.crisp_text import CrispText, resolve_font_path, wrap_text_by_pixel_width

        # Локальные TTF-файлы резолвятся без ошибок и в обычном, и в жирном начертании
        p_sans = resolve_font_path(("PT Sans", "DejaVu Sans"), bold=False)
        p_bold = resolve_font_path(("PT Sans", "DejaVu Sans"), bold=True)
        p_serif = resolve_font_path(("PT Serif", "DejaVu Serif"), italic=True)
        self.assertIsNotNone(p_sans)
        self.assertTrue(p_sans.exists())
        self.assertIsNotNone(p_bold)
        self.assertTrue(p_bold.exists())
        self.assertIsNotNone(p_serif)
        self.assertTrue(p_serif.exists())

        # Предрасчёт переносов для стенограммы не теряет слова
        sample = "Товарищ дежурный, ночью у старой мельницы снова горел недобрый огонь за печью."
        wrapped = wrap_text_by_pixel_width(sample, max_width=260, font_name=("PT Serif",), font_size=14)
        self.assertGreaterEqual(len(wrapped), 2)
        self.assertEqual(" ".join(wrapped), sample)

        ct = CrispText(sample, 24, 100, width=260, multiline=True, font_size=14)
        self.assertIn("\n", ct.wrap_text(sample))

        # Ни в одном файле UI не осталось мыльного arcade.Text
        ui_dir = ROOT_DIR / "ui"
        for py_file in sorted(ui_dir.rglob("*.py")):
            if py_file.name == "crisp_text.py":
                continue
            src = py_file.read_text(encoding="utf-8")
            self.assertNotIn("arcade.Text(", src, f"Найден устаревший arcade.Text в {py_file}")

        # Подсказки у ящика стола и на самом столе полностью удалены
        hud_src = (ui_dir / "duty_hud.py").read_text(encoding="utf-8")
        desk_src = (ui_dir / "duty_desk_scene.py").read_text(encoding="utf-8")
        drawer_src = (ui_dir / "evidence_drawer.py").read_text(encoding="utf-8")
        duty_view_src = (ui_dir / "views" / "duty_view.py").read_text(encoding="utf-8")

        self.assertNotIn("desk_hint", hud_src)
        self.assertNotIn("_prop_hints", desk_src)
        self.assertNotIn("_hover_label", desk_src)
        self.assertNotIn("Ящик: стр.", drawer_src)
        self.assertNotIn("УЛИКИ (", drawer_src)
        self.assertNotIn("вкладка Улики", duty_view_src)

        # Новый минималистичный HUD разбит на 3 вкладки вместо загромождающих стен кнопок
        self.assertIn("hud_tab:ask", hud_src)
        self.assertIn("hud_tab:evidence", hud_src)
        self.assertIn("hud_tab:pressure", hud_src)


if __name__ == "__main__":
    unittest.main()
