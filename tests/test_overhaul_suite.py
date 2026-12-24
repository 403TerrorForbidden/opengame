import importlib.util
import json
import random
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
from core.night.world import INTEL_LOCATIONS
from core.rules import (
    can_overcome_intimidation,
    check_council_standing,
    check_facts_contradiction,
    compute_character_epilogues,
    evaluate_tactic,
    has_secret_passage_lead,
    is_raid_ready,
    shift_composure,
)
from core.world.generator import create_new_game
from data.db_manager import DatabaseManager
from core.content.dialogues import (
    GROMOV_CHAPTERS,
    PERSONAL_ARCS,
    STORY_LEADS,
    UNCANNY_DREAD_LINES,
    get_contextual_quip,
)
from data.repositories import SceneRepository


class OverhaulGameTests(unittest.TestCase):
    def setUp(self):
        random.seed(86)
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
        self.assertGreaterEqual(leaders[0].intelligence, 1)
        self.assertGreaterEqual(leaders[0].resilience, 1)

        lovers = [c for c in self.state.characters.values() if c.love_id is not None]
        friends = [c for c in self.state.characters.values() if len(c.friend_ids) >= 1]
        enemies = [c for c in self.state.characters.values() if len(c.enemy_ids) >= 1]
        self.assertEqual(len(lovers), 2)
        self.assertGreaterEqual(len(friends), 2)
        self.assertGreaterEqual(len(enemies), 2)

        # Статистическая вариативность ролей (председатель может попасть в разные роли/культ)
        chairman_roles = set()
        for _ in range(28):
            w = create_new_game()
            ch = w.characters["chairman"]
            chairman_roles.add((ch.layer1_faction, ch.layer2_faction))
        self.assertGreaterEqual(len(chairman_roles), 2)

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

        self.inter.verify_clue("planted_test")
        # экспертиза по доменам: генетик (nature) не берёт телесную улику (explicit_cult → body),
        # отказ происходит ДО списания действия
        self.assertIsNone(planted.verified_by_archivist)
        self.assertEqual(self.state.visitor_actions_left, 1)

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
        cultists = [c for c in self.state.characters.values() if c.layer2_faction == "cult"]
        # На ранних днях даже при найденном луче ночной рейд невозможен до III акта
        self.state.known_cult_site_ray = 2
        self.state.leads["lead_notebooks_1934"].discovered = True
        ready_d1, reason_d1 = is_raid_ready(self.state)
        self.assertFalse(ready_d1)
        self.assertIn("акт", reason_d1.lower())

        # Сортируем от лидера к младшему и имитируем последовательное изгнание сектантов к III акту
        weight_order = {"Глава Культа": 0, "Брат Колобок": 1, "Младший брат": 2}
        cult_sorted = sorted(cultists, key=lambda c: weight_order.get(c.layer2_role, 3))
        for day_step in range(9):
            if day_step == 1 and len(cult_sorted) >= 1:
                cult_sorted[0].exiled = True
            if day_step == 4 and len(cult_sorted) >= 2:
                cult_sorted[1].exiled = True
            resolve_night_phase(self.state)

        self.assertEqual(self.state.day, 10)
        self.assertEqual(self.state.act, 3)
        self.assertGreaterEqual(self.state.gromov_chapter, 7)
        self.assertLess(self.state.ritual_progress, 100)
        self.assertGreaterEqual(len(self.state.act_events_triggered), 3)
        ready_d10, _ = is_raid_ready(self.state)
        self.assertTrue(ready_d10)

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
        cultist = next(
            (
                c for c in self.state.characters.values()
                if c.layer2_faction == "cult" and c.char_id != "librarian" and not c.can_verify_clues
            ),
            None,
        )
        if cultist is None:
            cultist = next(
                c for c in self.state.characters.values()
                if c.layer2_faction == "cult" and c.char_id != "librarian"
            )
            cultist.can_verify_clues = False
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
        tokens_src = (ui_dir / "theme" / "tokens.py").read_text(encoding="utf-8")
        # FONT_HEADER больше не использует узкий PT Sans Narrow
        m = re.search(r"FONT_HEADER\s*=\s*\(([^)]+)\)", tokens_src)
        self.assertIsNotNone(m)
        self.assertNotIn("Narrow", m.group(1))

        # Ни в одном файле UI не используется FONT_CONDENSED и нет кегля <= 11pt
        for py_file in sorted(ui_dir.rglob("*.py")):
            src = py_file.read_text(encoding="utf-8")
            if py_file.parent.name != "widgets" and "theme" not in py_file.relative_to(ui_dir).parts:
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
            if "crisp_text" in py_file.relative_to(ui_dir).parts:
                continue
            src = py_file.read_text(encoding="utf-8")
            self.assertNotIn("arcade.Text(", src, f"Найден устаревший arcade.Text в {py_file}")

        # Подсказки у ящика стола и на самом столе полностью удалены
        hud_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ui_dir / "hud").glob("*.py")))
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
        # Спойлер обряда и верхняя плашка патронов убраны из дневного HUD
        self.assertNotIn("hud_ritual", hud_src)
        self.assertNotIn("Патр:", hud_src)
        # Патроны перенесены на стол, подсветка предметов идёт по альфа-контуру, а не жёлтым квадратом
        self.assertIn('"bullets"', desk_src)
        self.assertIn("request_contour_highlight_texture", desk_src)
        self.assertNotIn("draw_lrbt_rectangle_outline", desk_src)

    def test_has_key_silent_search_even_when_resident_home(self):
        from core.night.detectives import run_detective_actions

        target = self.state.characters["milkmaid"]
        target.alive = True
        target.exiled = False
        target.in_kpz = False
        target.has_key = True
        target.player_relation = 25
        anger_before = self.state.village_anger

        # 1) Жительница дома, но ключ делает обыск тихим (без гнева/штрафа) и открывает улику
        schedules = {target.char_id: {1: (target.house_ray, "home", ""), 2: (target.house_ray, "home", "")}}
        self.state.detectives["veteran"].orders = {1: {"action": "search", "target_id": target.char_id, "lethal": False}}
        logs = run_detective_actions(self.state, schedules, [c for c in self.state.characters.values() if c.alive])

        self.assertEqual(target.player_relation, 25)
        self.assertEqual(self.state.village_anger, anger_before)
        self.assertTrue(any("КЛЮЧ В ДЕЛЕ" in ln for ln in logs))
        self.assertTrue(any(cl.discovered_by_player for cl in target.home_clues))

        # 2) Если жительница уходила в ночь — обыск с ключом также фиксирует ключевую заметку о её отсутствии
        self.state.day += 1
        schedules_away = {target.char_id: {1: (3, "archive", "в читальном зале"), 2: (target.house_ray, "home", "")}}
        self.state.detectives["rookie"].orders = {1: {"action": "search", "target_id": target.char_id, "lethal": False}}
        run_detective_actions(self.state, schedules_away, [c for c in self.state.characters.values() if c.alive])
        self.assertTrue(any(f.fact_id.startswith("key_note_") for f in self.state.facts))

    def test_nontrivial_intimidation_cure_and_council_standing(self):
        ch = self.state.characters["groom"]
        ch.alive = True
        ch.exiled = False
        ch.in_kpz = False
        ch.intimidated_by_cult = True
        ch.player_relation = 15
        self.state.proven_cult_ids.clear()
        for other in self.state.characters.values():
            other.in_kpz = False
            other.alive = True
            other.exiled = False

        # Низкого доверия без доказательства ареста/разоблачения недостаточно для снятия запугивания
        ok_low, _ = can_overcome_intimidation(self.state, ch)
        self.assertFalse(ok_low)
        standing_low = check_council_standing(self.state)

        # Разоблачение хотя бы одного сектанта + доверие >= 20 или высокий порог совета меняет дело
        cultist = next(c for c in self.state.characters.values() if c.layer2_faction == "cult")
        self.state.proven_cult_ids.add(cultist.char_id)
        ch.player_relation = 22
        ok_proven, _ = can_overcome_intimidation(self.state, ch)
        self.assertTrue(ok_proven)

        ch.player_relation = 42  # меньше порога 55 для запуганного в Совете
        st_mid = check_council_standing(self.state)
        ch.player_relation = 60  # >= 55: голос запуганного наконец переходит на сторону игрока
        st_high = check_council_standing(self.state)
        self.assertGreater(st_high["support"], st_mid["support"])
        self.assertGreaterEqual(st_mid["support"], standing_low["support"])

    def test_gromov_madness_twist_uncanny_quips_and_map_objects(self):
        # 8 глав записок Громова: путь от бумаги про муку к осознанию, что он закваска для хлеба
        self.assertIn("мук", GROMOV_CHAPTERS[1]["note"].lower())
        all_chapters = " ".join(ch["note"].lower() for ch in GROMOV_CHAPTERS.values())
        self.assertIn("тёпл", all_chapters)
        self.assertIn("закваск", all_chapters)
        self.assertTrue(len(UNCANNY_DREAD_LINES.get(1, [])) >= 1)
        self.assertTrue(len(UNCANNY_DREAD_LINES.get(3, [])) >= 1)

        # Антиповтор реплик при заполненном списке использованных фраз
        ch = self.state.characters["tractor"]
        used: set[str] = set()
        seen_quips = []
        for idx in range(5):
            q_text, _emo = get_contextual_quip(
                ch.char_id,
                relation=ch.player_relation,
                char_faction=ch.layer1_faction,
                dominant_faction=None,
                dominant_hostile=False,
                day=1 + idx,
                notes_count=idx,
                act=2,
                ritual_progress=45,
                used_quips=used,
            )
            seen_quips.append(q_text)
            used.add(q_text)
        self.assertEqual(len(set(seen_quips)), 5)

        # 3 локации интеллигенции + полная карта с 11 домами, 3 точками интеллигенции, 3 самогонщиков и 3 культа
        self.assertEqual(len(INTEL_LOCATIONS), 3)
        objs = self.repo.get_map_objects()
        self.assertEqual(len([o for o in objs if o.get("type") == "house"]), 11)
        groups = [o.get("group", "") for o in objs]
        self.assertEqual(groups.count("intelligentsia"), 2)
        self.assertEqual(groups.count("moonshiners"), 2)
        self.assertEqual(groups.count("cult"), 3)
        self.assertEqual(len([o for o in objs if o.get("type") == "station"]), 1)

    def test_disabled_button_text_contrast(self):
        from ui.widgets import PALETTE, color_luminance, compute_disabled_button_colors

        for name in ("paper", "paper_dark", "baize", "red_dim", "slate_btn"):
            bg, _brd, fg = compute_disabled_button_colors(PALETTE[name])
            diff = abs(color_luminance(bg) - color_luminance(fg))
            self.assertGreaterEqual(diff, 75.0, f"Низкий контраст неактивной кнопки '{name}': diff={diff}")

    def test_soviet_paper_folder_radio_and_percentage_free_morning_report(self):
        import importlib
        import inspect
        import types
        from ui.crisp_text import CrispText

        ui_dir = ROOT_DIR / "ui"

        # 1. Советские ретро-шрифты с засечками по умолчанию в CrispText и отсутствие FONT_SANS в переработанных модулях
        sig = inspect.signature(CrispText.__init__)
        default_font = sig.parameters["font_name"].default
        self.assertIn("PT Serif", default_font)

        ui_files = [
            *(sorted((ui_dir / "hud").glob("*.py"))),
            *(sorted((ui_dir / "notebook").glob("*.py"))),
            ui_dir / "radio_overlay.py",
            ui_dir / "phone_overlay.py",
            ui_dir / "evidence_drawer.py",
            ui_dir / "views/duty_view.py",
            ui_dir / "views/morning_report_view.py",
            ui_dir / "views/evening_view.py",
            ui_dir / "views/raid_view.py",
        ]
        for py_path in ui_files:
            src = py_path.read_text(encoding="utf-8")
            self.assertNotIn("FONT_SANS", src, f"Найден FONT_SANS в {py_path}")

        # 2. Временно подставляем заглушки arcade/PIL в headless-среде для проверки геометрии HUD, сцены и сводки
        added_stubs: list[str] = []
        if "arcade" not in sys.modules:
            try:
                importlib.import_module("arcade")
            except ImportError:
                stub = types.ModuleType("arcade")
                stub.View = object  # type: ignore[attr-defined]
                stub.Sprite = object  # type: ignore[attr-defined]
                stub.Texture = object  # type: ignore[attr-defined]
                stub.SpriteList = object  # type: ignore[attr-defined]
                stub.Sound = object  # type: ignore[attr-defined]
                stub.key = types.SimpleNamespace(ESCAPE=0, SPACE=0, ENTER=0)  # type: ignore[attr-defined]
                sys.modules["arcade"] = stub
                added_stubs.append("arcade")
        if "PIL" not in sys.modules and importlib.util.find_spec("PIL") is None:
            try:
                importlib.import_module("PIL")
            except ImportError:
                pil_mod = types.ModuleType("PIL")
                pil_img = types.ModuleType("PIL.Image")
                pil_draw = types.ModuleType("PIL.ImageDraw")
                pil_enh = types.ModuleType("PIL.ImageEnhance")
                pil_mod.Image = pil_img  # type: ignore[attr-defined]
                pil_mod.ImageDraw = pil_draw  # type: ignore[attr-defined]
                pil_mod.ImageEnhance = pil_enh  # type: ignore[attr-defined]
                sys.modules["PIL"] = pil_mod
                sys.modules["PIL.Image"] = pil_img
                sys.modules["PIL.ImageDraw"] = pil_draw
                sys.modules["PIL.ImageEnhance"] = pil_enh
                added_stubs.extend(["PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageEnhance"])

        try:
            from ui.duty_desk_scene import DutyDeskScene
            from ui.duty_hud import DutyHUD
            from ui.views.morning_report_view import STAGE_ATMOSPHERE_TEXT

            # Утренняя сводка: никаких процентов, шкалы прогресса и цифр этапа
            morning_src = (ui_dir / "views" / "morning_report_view.py").read_text(encoding="utf-8")
            self.assertNotIn("draw_ritual_gauge", morning_src)
            self.assertNotIn("ДО ЗАВЕРШЕНИЯ ОБРЯДА", morning_src)
            self.assertEqual(set(STAGE_ATMOSPHERE_TEXT.keys()), {1, 2, 3, 4})
            for txt in STAGE_ATMOSPHERE_TEXT.values():
                self.assertNotIn("%", txt)
                self.assertFalse(any(ch.isdigit() for ch in txt))

            # Дежурное окошко: бумага вместо тёмной коробки, компактная нижняя консоль (лицо открыто),
            # выступающие ярлычки папки и машинописные строки с красной рамкой штампа на опасных действиях
            self.assertLessEqual(DutyHUD.dialogue_rect[1] + DutyHUD.dialogue_rect[3], 200)
            self.assertLessEqual(DutyHUD.folder_rect[1] + DutyHUD.folder_rect[3], 200)
            duty_src = (ui_dir / "views" / "duty_view.py").read_text(encoding="utf-8")
            self.assertIn("dark_mode=False", duty_src)

            hud_src = "\n".join(p.read_text(encoding="utf-8") for p in sorted((ui_dir / "hud").glob("*.py")))
            hud_src_flat = " ".join(hud_src.split())
            self.assertIn("draw_folder_with_tabs", hud_src_flat)
            self.assertIn("TypewriterActionItem", hud_src_flat)
            self.assertIn('"force", danger=True', hud_src_flat)
            self.assertIn('"kpz", danger=True', hud_src_flat)
            self.assertIn('"blackmail", danger=True', hud_src_flat)

            # Радиостанция «Лён-В» оформлена как аппаратный приёмопередатчик
            radio_src = (ui_dir / "radio_overlay.py").read_text(encoding="utf-8")
            self.assertIn("draw_bakelite_casing", radio_src)
            self.assertIn("_TwoWayToggleSwitch", radio_src)
            self.assertIn("vfd_bg", radio_src)

            # Патроны на столе не пересекаются с занятыми прямоугольниками и ручкой ящика
            class _DummySprite:
                width = 96.0
                height = 72.0

            scene = DutyDeskScene.__new__(DutyDeskScene)
            occupied = [
                (200.0, 450.0, 320.0, 540.0),   # map
                (490.0, 730.0, 240.0, 420.0),   # notebook
                (150.0, 340.0, 140.0, 290.0),   # phone
                (760.0, 960.0, 220.0, 350.0),   # revolver
            ]
            bx, by = scene._find_clear_bullets_pos(860.0, 285.0, _DummySprite(), occupied)
            self.assertFalse(DutyDeskScene._overlaps_any(bx, by, 48.0, 36.0, occupied, margin=12.0))
        finally:
            for mod_name in added_stubs:
                sys.modules.pop(mod_name, None)
            if added_stubs:
                for mod_name in (
                    "data.asset_loader",
                    "ui.duty_desk_scene",
                    "ui.duty_hud",
                    "ui.views.morning_report_view",
                ):
                    sys.modules.pop(mod_name, None)

    def test_all_views_and_overlays_instantiate_and_draw_without_errors(self):
        import importlib
        import types

        # Подготавливаем лёгкую заглушку arcade/PIL, если в окружении нет графических библиотек,
        # и прогоняем создание + on_update + on_mouse_motion + on_draw всех экранов и оверлеев.
        added_stubs: list[str] = []
        created_mocks = False
        try:
            importlib.import_module("arcade")
            importlib.import_module("PIL")
        except ImportError:
            created_mocks = True

        if created_mocks:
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
                    self.angle = 0.0
                    self.width = 120.0
                    self.height = 90.0
                    self.visible = True
                    self.alpha = 255

                @property
                def left(self):
                    return self.center_x - self.width * 0.5

                def collides_with_point(self, _pt):
                    return False

            class _DummySpriteList(list):
                def draw(self):
                    pass

            class _DummyView:
                def __init__(self):
                    self.window = types.SimpleNamespace(show_view=lambda _v: None)

                def clear(self):
                    pass

            class _DummyCam:
                def __init__(self):
                    self.position = (640, 360)

                def use(self):
                    pass

            stub = types.ModuleType("arcade")
            stub.View = _DummyView
            stub.Sprite = _DummySprite
            stub.SpriteList = _DummySpriteList
            stub.Camera2D = _DummyCam
            stub.Texture = _DummyTex
            stub.Sound = object
            stub.XYWH = lambda x, y, w, h: (x, y, w, h)
            stub.make_soft_square_texture = lambda *_a, **_kw: _DummyTex()
            stub.make_soft_circle_texture = lambda *_a, **_kw: _DummyTex()
            stub.load_font = lambda *_a, **_kw: None
            stub.load_texture = lambda *_a, **_kw: _DummyTex()
            stub.load_sound = lambda *_a, **_kw: None
            stub.play_sound = lambda *_a, **_kw: None
            stub.get_window = lambda: None
            stub.exit = lambda: None
            stub.MOUSE_BUTTON_LEFT = 1
            stub.key = types.SimpleNamespace(
                ESCAPE=1, SPACE=2, ENTER=3, RIGHT=4, UP=5, DOWN=6,
                W=7, S=8, KEY_1=9, KEY_2=10, KEY_3=11, N=12, M=13, T=14,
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
            ):
                setattr(stub, fn_name, lambda *_a, **_kw: None)

            if "arcade" not in sys.modules:
                sys.modules["arcade"] = stub
                added_stubs.append("arcade")

            if "PIL" not in sys.modules and importlib.util.find_spec("PIL") is None:
                pil_mod = types.ModuleType("PIL")
                pil_img = types.ModuleType("PIL.Image")
                pil_draw = types.ModuleType("PIL.ImageDraw")
                pil_enh = types.ModuleType("PIL.ImageEnhance")
                pil_mod.Image = pil_img
                pil_mod.ImageDraw = pil_draw
                pil_mod.ImageEnhance = pil_enh
                sys.modules["PIL"] = pil_mod
                sys.modules["PIL.Image"] = pil_img
                sys.modules["PIL.ImageDraw"] = pil_draw
                sys.modules["PIL.ImageEnhance"] = pil_enh
                added_stubs.extend(["PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageEnhance"])

        try:
            for mod_name in list(sys.modules.keys()):
                if mod_name.startswith("ui.") or mod_name in ("data.asset_loader", "core.audio_manager", "core.audio.manager"):
                    sys.modules.pop(mod_name, None)

            class _DummyLoader:
                def get_texture(self, *_a, **_kw):
                    return None
                asset_dir = ROOT_DIR / "assets"

                def get_first_prop_texture(self, *_a, **_kw):
                    return None

                def get_character_texture(self, *_a, **_kw):
                    return None

                def get_court_character_texture(self, *_a, **_kw):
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

                def get_soviet_paper_texture(self, *_a, **_kw):
                    return None

                def request_soviet_paper_texture(self, *_a, **_kw):
                    return False

                def get_cached_soviet_paper_texture(self, *_a, **_kw):
                    return None

                def get_lamp_vignette_texture(self, *_a, **_kw):
                    return None

                def get_cached_lamp_vignette_texture(self, *_a, **_kw):
                    return None

                def request_lamp_vignette_texture(self, *_a, **_kw):
                    return False

                def get_gunsmoke_puff_texture(self, *_a, **_kw):
                    return None

                def get_bullets_prop_texture(self, *_a, **_kw):
                    return None

                def get_svg_soviet_emblem(self, *_a, **_kw):
                    return None

                def get_svg_wax_seal(self, *_a, **_kw):
                    return None

                def get_svg_divider(self, *_a, **_kw):
                    return None
                def get_folded_note_texture(self, *_a, **_kw):
                    return sys.modules["arcade"].Texture()

                def get_unfolded_note_texture(self, *_a, **_kw):
                    return sys.modules["arcade"].Texture()

                def make_window_fallback_texture(self, *_a, **_kw):
                    return sys.modules["arcade"].Texture()

                def make_fallback_card_texture(self, *_a, **_kw):
                    return sys.modules["arcade"].Texture()

                def poll_ready(self):
                    pass

            class _DummyAudio:
                def play_music(self, *_a, **_kw):
                    pass

                def poll(self):
                    pass

                def play_once(self, *_a, **_kw):
                    pass

                def play_sfx(self, *_a, **_kw):
                    pass

                def stop_current(self):
                    pass

            loader = _DummyLoader()
            audio = _DummyAudio()

            from ui.views.start_menu_view import StartMenuView
            from ui.views.intro_view import IntroCutsceneView
            from ui.views.morning_report_view import MorningReportView
            from ui.views.court_view import CourtView
            from ui.views.duty_view import DutyView
            from ui.views.evening_view import EveningView
            from ui.views.raid_view import NightRaidView
            from ui.views.hayloft_view import HayloftView
            from ui.views.ending_view import EndingView
            from ui.overlays import (
                DayPhoneOverlay,
                MapOverlay,
                NotebookOverlay,
                RadioSwitchboardOverlay,
            )

            # Подготавливаем состояние с найденной уликой и открытой зацепкой
            first_clue = next(iter(self.state.clues.values()))
            first_clue.discovered_by_player = True
            self.state.leads["lead_notebooks_1934"].discovered = True
            self.state.known_cult_site_ray = 2
            self.state.act = 3

            views = [
                StartMenuView(self.flow, self.db, lambda _s: None, loader=loader),
                IntroCutsceneView(loader, audio, lambda: None),
                MorningReportView(self.state, audio, lambda: None, loader=loader),
                CourtView(self.state, self.repo, loader, self.flow, bus=self.bus, audio=audio),
                DutyView(self.bus, self.state, self.repo, loader, audio, self.flow, self.inter, self.desk),
                EveningView(self.state, loader, audio, self.flow, self.desk),
                NightRaidView(self.state, loader, audio, self.flow, on_back=lambda: None),
                HayloftView("Галина", "Тестовая сцена на сеновале.", loader, audio, on_finish=lambda: None),
                EndingView(self.state, lambda: None, loader=loader),
            ]
            for v in views:
                if hasattr(v, "on_show_view"):
                    v.on_show_view()
                if hasattr(v, "on_update"):
                    v.on_update(0.05)
                if hasattr(v, "on_mouse_motion"):
                    v.on_mouse_motion(800, 120, 0, 0)
                v.on_draw()
                if hasattr(v, "on_hide_view"):
                    v.on_hide_view()

            # Проверка переключения вкладок и ветвящихся реплик внутри DutyView / DutyHUD
            duty_v = views[4]
            self.state.phase = "day_duty"
            self.inter.call_resident_to_window("chairman")
            duty_v.hud.set_active_tab("evidence")
            duty_v.on_draw()
            duty_v.hud.set_active_tab("pressure")
            duty_v.on_draw()
            duty_v.hud.set_active_tab("ask")
            topics = self.inter.get_contextual_topics()
            self.inter.start_topic(topics[0].topic_id)
            duty_v.on_draw()

            overlays = [
                NotebookOverlay(self.state, self.desk, 1280, 720),
                DayPhoneOverlay(self.state, self.inter, 1280, 720),
                RadioSwitchboardOverlay(self.state, self.desk, 1280, 720),
                MapOverlay(None, self.repo.get_village_map(), self.state, 1280, 720),
            ]
            for ov in overlays:
                ov.on_mouse_motion(640, 360)
                ov.draw()
        finally:
            if added_stubs:
                for mod_name in added_stubs:
                    sys.modules.pop(mod_name, None)
                for mod_name in list(sys.modules.keys()):
                    if mod_name.startswith("ui.") or mod_name in ("data.asset_loader", "core.audio_manager", "core.audio.manager"):
                        sys.modules.pop(mod_name, None)

    def test_empty_house_search_no_omniscience_and_pacing_guards(self):
        import re
        from core.night.detectives import run_detective_actions
        from core.night.gromov_story import advance_gromov_story
        from core.rules import find_contradiction_pairs_for_char
        from core.content.dialogues import BASE_TOPICS_BY_CHAR

        # 1) Обыск пустой избы по ключу НЕ знает, куда и зачем ушёл жилец, но даёт факт 'away' для сверки лжи
        target = self.state.characters["groom"]
        target.alive = True
        target.exiled = False
        target.in_kpz = False
        target.has_key = True
        self.state.day = 2
        secret_dest = "ушёл на тайный склад за мельницей"
        schedules = {target.char_id: {1: (2, "shrine", secret_dest), 2: (target.house_ray, "home", "")}}
        self.state.detectives["veteran"].orders = {1: {"action": "search", "target_id": target.char_id, "lethal": False}}
        self.state.last_night_findings.clear()
        logs = run_detective_actions(self.state, schedules, [c for c in self.state.characters.values() if c.alive])

        key_fact = next(f for f in self.state.facts if f.fact_id == f"key_note_{target.char_id}_d2")
        self.assertEqual(key_fact.location_type, "away")
        self.assertEqual(key_fact.ray, 0)
        self.assertNotIn(secret_dest, key_fact.summary)
        self.assertNotIn("склад", key_fact.summary.lower())
        self.assertFalse(any(secret_dest in ln for ln in logs))
        self.assertFalse(any(secret_dest in ln for ln in self.state.last_night_findings))

        # Алиби жильца «был дома» в ту же половину ночи всё равно даёт противоречие с 'away'
        lie_fact = StatementFact(
            "lie_home_d2", target.char_id, target.char_id, 2, 1, target.house_ray, "home", "[Антон] Спал дома"
        )
        self.state.facts.append(lie_fact)
        pairs = find_contradiction_pairs_for_char(self.state.facts, target.char_id)
        self.assertTrue(any({f1.fact_id, f2.fact_id} == {key_fact.fact_id, "lie_home_d2"} for f1, f2 in pairs))

        # 2) Плавный темп записок Громова: не более +1 главы за ночь даже при обилии улик/зацепок в 1-й день
        self.state.gromov_chapter = 1
        self.state.day = 2
        for ld in self.state.leads.values():
            ld.discovered = True
        for cl in list(self.state.clues.values())[:5]:
            cl.discovered_by_player = True
        advance_gromov_story(self.state, [])
        self.assertEqual(self.state.gromov_chapter, 2)

        # 3) Темы 1-го дня (слот 1) не спойлерят развязку про спорынью, 1934 год, Первый Хлеб и ожоги
        spoiler_rx = re.compile(r"спорынь|1934|первый\s+хлеб|ожог|подземн\w+\s+погреб", re.IGNORECASE)
        for cid, spec in BASE_TOPICS_BY_CHAR.items():
            blob = " ".join(
                [spec["slot1_title"], spec["slot1_prompt"], spec["slot1_reply"]]
                + [b["reply"] + " " + b.get("nerve_slip", "") for b in spec["slot1_branches"]]
            )
            self.assertIsNone(spoiler_rx.search(blob), f"Преждевременный спойлер в Day-1 теме персонажа {cid}")

        # 4) Никакого «дышащего хлеба / тёплых половиц / самоподнимающегося теста»
        trope_rx = re.compile(r"дышащ|половиц\w*\s+тёпл|тёпл\w*\s+половиц|тесто\s+сам|самоподнимающ|парн(ое|ым)\s+молок", re.IGNORECASE)
        for rel in (
            "core/content/dialogues/stories.py",
            "core/content/dialogues/voices.py",
            "core/content/dialogues/topics.py",
            "ui/views/morning_report_view.py",
            "ui/views/ending_view.py",
            "core/dialogue_engine.py",
            *(str(p.relative_to(ROOT_DIR)) for p in sorted((ROOT_DIR / "core" / "dialogue").glob("*.py"))),
            "core/rules/endings.py",
            "core/rules/raid_rules.py",
            "controllers/game_flow_ctrl.py",
        ):
            src = (ROOT_DIR / rel).read_text(encoding="utf-8")
            self.assertIsNone(trope_rx.search(src), f"Найден устаревший штамп в {rel}")

    def test_ui_layout_no_overlaps_face_clearance_and_gromov_archive_tab(self):
        import importlib
        import types

        added_stubs: list[str] = []
        if "arcade" not in sys.modules:
            try:
                importlib.import_module("arcade")
            except ImportError:
                class _DummyTex:
                    width = 128
                    height = 128

                    def __init__(self, *args, **kwargs):
                        if args:
                            self.width = getattr(args[0], "width", 128)
                            self.height = getattr(args[0], "height", 128)

                    def __init__(self, *args, **kwargs):
                        if args:
                            self.width = getattr(args[0], "width", 128)
                            self.height = getattr(args[0], "height", 128)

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

                stub = types.ModuleType("arcade")
                stub.View = object
                stub.Sprite = _DummySprite
                stub.SpriteList = list
                stub.Texture = _DummyTex
                stub.XYWH = lambda x, y, w, h: (x, y, w, h)
                stub.make_soft_square_texture = lambda *_a, **_kw: _DummyTex()
                stub.load_texture = lambda *_a, **_kw: _DummyTex()
                stub.key = types.SimpleNamespace(ESCAPE=1, SPACE=2, ENTER=3)
                for fn_name in (
                    "draw_lrbt_rectangle_filled", "draw_lrbt_rectangle_outline",
                    "draw_line", "draw_circle_filled", "draw_circle_outline", "draw_texture_rect",
                ):
                    setattr(stub, fn_name, lambda *_a, **_kw: None)
                sys.modules["arcade"] = stub
                added_stubs.append("arcade")

        if "PIL" not in sys.modules and importlib.util.find_spec("PIL") is None:
            pil_mod = types.ModuleType("PIL")
            for sub in ("Image", "ImageDraw", "ImageEnhance"):
                m = types.ModuleType(f"PIL.{sub}")
                setattr(pil_mod, sub, m)
                sys.modules[f"PIL.{sub}"] = m
            sys.modules["PIL"] = pil_mod
            added_stubs.extend(["PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageEnhance"])

        try:
            for mod_name in list(sys.modules.keys()):
                if mod_name.startswith("ui."):
                    sys.modules.pop(mod_name, None)

            from ui.crisp_text import measure_text_width
            from ui.duty_desk_scene import DutyDeskScene
            from ui.duty_hud import DutyHUD
            from ui.overlays import NotebookOverlay, RadioSwitchboardOverlay
            from ui.views.evening_view import EveningView
            from ui.widgets import TypewriterActionItem, TypewriterDialogueBox

            # 1) Выезд посетителя не закрывает нижнюю половину лица нижней консолью (y <= 184)
            class _Loader:
                def get_texture(self, *_a, **_kw): return None
                asset_dir = ROOT_DIR / "assets"
                def get_first_prop_texture(self, *_a, **_kw): return None
                def get_character_texture(self, *_a, **_kw): return None
                def get_contour_highlight_texture(self, *_a, **_kw): return None
                def request_contour_highlight_texture(self, *_a, **_kw): return False
                def get_cached_contour(self, *_a, **_kw): return None
                def queue_gpu_warm(self, *_a, **_kw): return None
                def drain_deferred(self, *_a, **_kw): return 0
                def get_cached_lamp_vignette_texture(self, *_a, **_kw): return None
                def request_lamp_vignette_texture(self, *_a, **_kw): return False
                def get_lamp_vignette_texture(self, *_a, **_kw): return None
                def get_bullets_prop_texture(self, *_a, **_kw): return None
                def request_soviet_paper_texture(self, *_a, **_kw): return False
                def get_cached_soviet_paper_texture(self, *_a, **_kw): return None
                def get_soviet_paper_texture(self, *_a, **_kw): return None
                def get_svg_soviet_emblem(self, *_a, **_kw): return None
                def get_svg_wax_seal(self, *_a, **_kw): return None
                def get_svg_divider(self, *_a, **_kw): return None
                def get_folded_note_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def get_unfolded_note_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def make_window_fallback_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def make_fallback_card_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()

            scene = DutyDeskScene(self.repo, _Loader(), initial_bullets=3)
            self.assertGreaterEqual(scene.char_target_y, 390.0)
            scene.show_visitor("chairman", emotion="neutral")
            self.assertGreaterEqual(scene.visitor_goal_y, 390.0)
            hud_top_y = DutyHUD.dialogue_rect[1] + DutyHUD.dialogue_rect[3]
            self.assertLessEqual(hud_top_y, 188)

            # 2) DutyHUD: имя не наезжает на шкалу доверия (x=392), шкалы не наезжают друг на друга
            hud = DutyHUD(self.state)
            hud.set_visitor(self.state.characters["mushroomer"], mood="neutral")
            name_w = measure_text_width(hud.visitor_name_lbl.text, hud.visitor_name_lbl.font_name, hud.visitor_name_lbl.font_size, bold=True)
            self.assertLessEqual(44 + name_w, 392)
            trust_w = measure_text_width(hud.trust_lbl.text, hud.trust_lbl.font_name, hud.trust_lbl.font_size, bold=True)
            self.assertLessEqual(392 + trust_w, 558)

            # 3) TypewriterActionItem: длинная подпись и правый бейдж не пересекаются
            tai = TypewriterActionItem(20, 20, 320, 30, "01. Библиотекарь Вера — Очень длинная строка", "a", badge="[В:I С:II]")
            lbl_w = measure_text_width(tai.lbl.text, tai.lbl.font_name, tai.lbl.font_size, bold=tai.bold)
            badge_w = measure_text_width(tai.badge_lbl.text, tai.badge_lbl.font_name, tai.badge_lbl.font_size, bold=True)
            self.assertLess(tai.lbl.x + lbl_w, tai.badge_lbl.x - badge_w - 4)

            # 4) TypewriterDialogueBox: длинный монолог пагинируется с сохранением ограничения строк
            dbox = TypewriterDialogueBox(24, 10, 704, 174)
            dbox.set_dialogue("Иван", "Слово " * 120, mood="neutral")
            self.assertGreaterEqual(len(dbox.pages), 2)
            for pg in dbox.pages:
                self.assertLessEqual(len(pg.splitlines()), dbox.max_lines)

            # 5) Рация: тумблеры ниже VFD, _orders_box строго выше _status_box внутри VFD
            radio = RadioSwitchboardOverlay(self.state, self.desk, 1280, 720)
            vx0, vy0, vx1, _vy1 = (
                radio._vfd_rect.left,
                radio._vfd_rect.bottom,
                radio._vfd_rect.right,
                radio._vfd_rect.top,
            )
            ox0, oy0, ox1, _oy1 = (
                radio._orders_rect.left,
                radio._orders_rect.bottom,
                radio._orders_rect.right,
                radio._orders_rect.top,
            )
            _sx0, sy0, _sx1, sy1 = (
                radio._status_rect.left,
                radio._status_rect.bottom,
                radio._status_rect.right,
                radio._status_rect.top,
            )
            self.assertGreaterEqual(ox0, vx0)
            self.assertLessEqual(ox1, vx1)
            self.assertGreater(oy0, sy1)
            self.assertGreaterEqual(sy0, vy0)
            self.assertLess(max(sw.rect.y + sw.rect.h for sw in radio.switches), vy0)
            for sw in radio.switches:
                self.assertGreaterEqual(abs(sw.cap_txt.y - sw.right_txt.y), 20)

            # 6) Блокнот: 5 вкладок без наложения + отдельная вкладка «Записки Громова» с полным чтением глав
            self.state.gromov_chapter = 3
            nb = NotebookOverlay(self.state, self.desk, 1280, 720)
            tab_bounds = [
                (tx, tx + tw) for _key, tx, _ty, tw, _th, _lbl in nb.tab_strip._items
            ]
            self.assertEqual(len(tab_bounds), 5)
            for i in range(len(tab_bounds) - 1):
                self.assertLess(tab_bounds[i][1], tab_bounds[i + 1][0])
            self.assertLessEqual(tab_bounds[-1][1], 1240)

            nb.active_tab = "gromov"
            nb.rebuild_items()
            self.assertEqual(len(nb.gromov_tab.ch_btns), 8)
            self.assertIn("запись", nb.gromov_tab.ch_title.text.lower())
            self.assertGreater(len(nb.gromov_tab.ch_body.text), 40)
            # Неоткрытые главы (>3) помечены закрытыми, открытые (<=3) читаются полностью
            nb.selected_gromov_chapter = 2
            nb.rebuild_items()
            self.assertIn(GROMOV_CHAPTERS[2]["note"][:30], nb.gromov_tab.ch_body.text)

            # 7) Вечерний кабинет: однострочный заголовок досье + раздельные рамки
            ev = EveningView(self.state, _Loader(), types.SimpleNamespace(play_music=lambda *a, **k: None), self.flow, self.desk)
            self.assertNotIn("\n", ev.target_title.text)
            self.assertLessEqual(
                ev.target_title.x
                + measure_text_width(
                    ev.target_title.text,
                    ev.target_title.font_name,
                    ev.target_title.font_size,
                    bold=True,
                ),
                ev._target_card_rect.right,
            )
        finally:
            if added_stubs:
                for mod_name in added_stubs:
                    sys.modules.pop(mod_name, None)
                for mod_name in list(sys.modules.keys()):
                    if mod_name.startswith("ui."):
                        sys.modules.pop(mod_name, None)

    def test_stage2_ritual_20pct_exploits_psycho_and_ui_safety(self):
        import importlib
        import types
        from core.night.ritual import simulate_ritual_progress
        from core.rules.raid_rules import step_raid_stage
        from core.rules.endings import evaluate_raid_outcome

        # 1) Веса ритуала 10/6/4 = 20% при живых всех троих культистах
        cultists = [c for c in self.state.characters.values() if c.layer2_faction == "cult"]
        for c in cultists:
            c.alive = True
            c.exiled = False
            c.in_kpz = False
        self.state.ritual_progress = 0
        self.state.day = 1
        schedules = {c.char_id: {1: (2, "shrine", "Капище"), 2: (c.house_ray, "home", "")} for c in cultists}
        simulate_ritual_progress(self.state, schedules, [c for c in self.state.characters.values() if c.alive])
        self.assertEqual(self.state.ritual_progress, 20)

        # Устранение Главы Культа снижает прирост с 20% до 10% (6 + 4)
        leader = next(c for c in cultists if c.layer2_role == "Глава Культа")
        leader.alive = False
        self.state.ritual_progress = 0
        simulate_ritual_progress(self.state, schedules, [c for c in self.state.characters.values() if c.alive])
        self.assertEqual(self.state.ritual_progress, 10)
        leader.alive = True

        # 2) Канон Громова — «живая закваска», без замуровывания в подпечек
        self.assertIn("закваск", GROMOV_CHAPTERS[4]["note"].lower())
        self.assertIn("закваск", GROMOV_CHAPTERS[8]["note"].lower())
        self.assertNotIn("замуровала", GROMOV_CHAPTERS[4]["note"].lower())

        # 3) Раскрытие Психа через DialogueEngine + лимит 2 заказов
        for c in self.state.characters.values():
            if c.layer2_faction == "psycho":
                c.layer2_faction = "peaceful"
                c.psycho_revealed = False
        psycho = self.state.characters["groom"]
        psycho.alive = True
        psycho.exiled = False
        psycho.in_kpz = False
        psycho.layer2_faction = "psycho"
        psycho.psycho_revealed = False
        psycho.arc_stage = 1
        psycho.player_relation = 50
        self.state.psycho_contact_unlocked = False
        self.state.phase = "day_duty"
        self.inter.call_resident_to_window(psycho.char_id)
        self.inter.start_topic(f"arc:{psycho.char_id}:1")
        self.assertTrue(psycho.psycho_revealed)
        self.assertTrue(self.state.psycho_contact_unlocked)

        psycho.player_relation = 70
        self.state.vodka = 5
        t1, t2, t3 = [c for c in self.state.characters.values() if c.char_id != psycho.char_id][:3]
        ok1, msg1 = self.desk.hire_psycho_killer(t1.char_id)
        ok2, msg2 = self.desk.hire_psycho_killer(t2.char_id)
        ok3, msg3 = self.desk.hire_psycho_killer(t3.char_id)
        self.assertTrue(ok1, msg1)
        self.assertTrue(ok2, msg2)
        self.assertFalse(ok3)
        self.assertIn("отказывается", msg3.lower())

        # 4) Культистка на сеновале не выдаёт сообщников
        girl = self.state.characters["seller"]
        girl.alive = True
        girl.exiled = False
        girl.in_kpz = False
        girl.layer2_faction = "cult"
        girl.flirt_count = 3
        girl.player_relation = 70
        self.state.hayloft_visited_tonight = False
        hay_txt = self.desk.go_to_hayloft(girl.char_id)
        self.assertIsNotNone(hay_txt)
        for other_c in cultists:
            if other_c.char_id != girl.char_id:
                self.assertNotIn(other_c.name, hay_txt)

        # 5) Защита от фарма lead_film_paramedic и преждевременного shared_sin
        para = self.state.characters["paramedic"]
        para.alive = True
        para.can_verify_clues = True
        self.state.leads["lead_film_paramedic"].discovered = True
        self.state.leads["lead_film_paramedic"].verified = False
        self.state.known_cult_site_ray = 0
        self.state.sector_sightings.clear()
        self.inter.call_resident_to_window(para.char_id)
        self.inter.present_lead("lead_film_paramedic")
        self.inter.present_lead("lead_film_paramedic")
        ray_checked = (self.state.cult_site_index % 3) + 1
        self.assertEqual(self.state.sector_sightings.get(ray_checked, 0), 1)
        self.assertEqual(self.state.known_cult_site_ray, 0)

        innocent = self.state.characters["milkmaid"]
        innocent.alive = True
        innocent.exiled = False
        innocent.in_kpz = False
        innocent.layer2_faction = "peaceful"
        innocent.shared_sin = False
        innocent.arc_stage = 2
        innocent.player_relation = 40
        innocent.friend_ids = []
        innocent.love_id = None
        innocent.intimidated_day = 0
        self.inter.call_resident_to_window(innocent.char_id)
        turn_dilemma = self.inter.start_topic(f"arc:{innocent.char_id}:2")
        self.assertGreaterEqual(len(turn_dilemma.choices), 2, turn_dilemma.text)
        self.assertFalse(innocent.shared_sin)
        self.inter.choose_dialogue_branch(turn_dilemma.choices[0].choice_id)
        self.assertTrue(innocent.shared_sin)

        # 6) Этап 3 рейда (extinguish_oven) даёт пользу даже при 0 патронах
        self.state.bullets = 0
        self.state.raid_phase = 3
        self.state.raid_log = []
        self.state.raid_shots = 0
        self.state.raid_stealth = False
        res3 = step_raid_stage(self.state, "extinguish_oven", "Старая мельница")
        self.assertTrue(any("ЗАЛИВ ПЕЧИ" in ln for ln in self.state.raid_log))
        ok_r, _, _ = evaluate_raid_outcome(self.state, 1, False, res3["used_bullets"], 0, "Старая мельница")
        self.assertTrue(ok_r)

        # 7) UI Stage 1 проверки: UIButton full_text/HoverTooltip, CourtView 1-разовый бан, NightRaidView без патронов, EndingView без FONT_SANS
        added_stubs: list[str] = []
        if "arcade" not in sys.modules:
            try:
                importlib.import_module("arcade")
            except ImportError:
                class _DummyTex:
                    width = 128
                    height = 128

                    def __init__(self, *args, **kwargs):
                        if args:
                            self.width = getattr(args[0], "width", 128)
                            self.height = getattr(args[0], "height", 128)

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

                class _DummySpriteList(list):
                    def draw(self, *_a, **_kw):
                        pass

                class _DummyCam:
                    def __init__(self):
                        self.position = (640, 360)

                    def use(self):
                        pass

                stub = types.ModuleType("arcade")
                stub.View = object
                stub.Sprite = _DummySprite
                stub.SpriteList = _DummySpriteList
                stub.Camera2D = _DummyCam
                stub.Texture = _DummyTex
                stub.XYWH = lambda x, y, w, h: (x, y, w, h)
                stub.make_soft_square_texture = lambda *_a, **_kw: _DummyTex()
                stub.make_soft_circle_texture = lambda *_a, **_kw: _DummyTex()
                stub.set_background_color = lambda *_a, **_kw: None
                stub.key = types.SimpleNamespace(
                    ESCAPE=1, SPACE=2, ENTER=3, RIGHT=4, UP=5, DOWN=6,
                    W=7, S=8, KEY_1=9, KEY_2=10, KEY_3=11, N=12, M=13, T=14,
                )
                for fn_name in (
                    "draw_lrbt_rectangle_filled", "draw_lrbt_rectangle_outline",
                    "draw_line", "draw_circle_filled", "draw_circle_outline",
                    "draw_ellipse_outline", "draw_polygon_filled", "draw_polygon_outline",
                    "draw_triangle_filled", "draw_texture_rect",
                ):
                    setattr(stub, fn_name, lambda *_a, **_kw: None)
                sys.modules["arcade"] = stub
                added_stubs.append("arcade")

        if "PIL" not in sys.modules and importlib.util.find_spec("PIL") is None:
            pil_mod = types.ModuleType("PIL")
            for sub in ("Image", "ImageDraw", "ImageEnhance"):
                m = types.ModuleType(f"PIL.{sub}")
                setattr(pil_mod, sub, m)
                sys.modules[f"PIL.{sub}"] = m
            sys.modules["PIL"] = pil_mod
            added_stubs.extend(["PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageEnhance"])

        try:
            for mod_name in list(sys.modules.keys()):
                if mod_name.startswith("ui."):
                    sys.modules.pop(mod_name, None)

            from ui.widgets import HoverTooltip, UIButton
            from ui.views.court_view import CourtView
            from ui.views.raid_view import NightRaidView
            from ui.views.ending_view import EndingView

            class _Loader:
                def get_texture(self, *_a, **_kw): return None
                asset_dir = ROOT_DIR / "assets"
                def get_court_character_texture(self, *_a, **_kw): return None
                def get_cached_lamp_vignette_texture(self, *_a, **_kw): return None
                def request_lamp_vignette_texture(self, *_a, **_kw): return False
                def get_lamp_vignette_texture(self, *_a, **_kw): return None
                def request_soviet_paper_texture(self, *_a, **_kw): return False
                def get_cached_soviet_paper_texture(self, *_a, **_kw): return None
                def get_soviet_paper_texture(self, *_a, **_kw): return None
                def get_svg_soviet_emblem(self, *_a, **_kw): return None
                def get_svg_wax_seal(self, *_a, **_kw): return None
                def get_svg_divider(self, *_a, **_kw): return None
                def get_folded_note_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def get_unfolded_note_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def make_fallback_card_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()

            # 5b) Не-explicit_cult шантаж культиста не сливает луч и не доказывает культ; поручение (errand) честно признаётся при доверии
            cult_other = next(c for c in cultists if c.alive)
            ambig_clue = Clue(
                "bm_ambig_test", cult_other.char_id, "ambiguous_flour", "Мешок муки", "Без клейма",
                discovered_by_player=True, is_planted=False,
            )
            self.state.clues["bm_ambig_test"] = ambig_clue
            self.state.proven_cult_ids.discard(cult_other.char_id)
            self.state.known_cult_site_ray = 0
            from controllers.clue_interrogation_service import ClueInterrogationService
            ClueInterrogationService(self.bus, self.state).build_blackmail_payload(cult_other, "bm_ambig_test")
            self.assertNotIn(cult_other.char_id, self.state.proven_cult_ids)
            self.assertEqual(self.state.known_cult_site_ray, 0)

            innocent.player_relation = 35
            innocent.last_night_schedule = {1: (2, "errand", "По своим делам на окраине (север)"), 2: (innocent.house_ray, "home", "Дома")}
            self.state.facts = [f for f in self.state.facts if f.fact_id != f"alibi_{innocent.char_id}_d{max(0, self.state.day - 1)}_h1"]
            self.inter.call_resident_to_window(innocent.char_id)
            self.inter.ask_night_whereabouts(1)
            errand_fact = next(f for f in self.state.facts if f.fact_id == f"alibi_{innocent.char_id}_d{max(0, self.state.day - 1)}_h1")
            self.assertEqual(errand_fact.location_type, "errand")
            self.assertFalse(errand_fact.is_lie)

            long_lbl = "Очень длинный заголовок кнопки который точно не поместится в узкий прямоугольник"
            btn = UIButton(10, 10, 140, 34, long_lbl, "act")
            self.assertNotEqual(btn.lbl.text, long_lbl)
            self.assertTrue(btn.was_clipped)
            self.assertEqual(btn.full_label, long_lbl)
            self.assertEqual(btn.get_tooltip(), ("", long_lbl))

            tip = HoverTooltip()
            tip.set_content(long_lbl, 100, 100)
            self.assertTrue(tip.visible)
            tip.draw()

            self.state.council_exile_used = True
            court = CourtView(
                self.state, self.repo, _Loader(), self.flow,
                self.bus, types.SimpleNamespace(play_music=lambda *a, **k: None, play_sfx=lambda *a, **k: None),
            )
            court.clear = lambda *_a, **_kw: None
            court.on_draw()
            self.assertFalse(court.exile_btn.enabled)

            self.state.bullets = 0
            raid = NightRaidView(
                self.state, _Loader(),
                types.SimpleNamespace(play_music=lambda *a, **k: None, play_sfx=lambda *a, **k: None),
                self.flow, lambda: None,
            )
            raid.clear = lambda *_a, **_kw: None
            self.state.raid_phase = 2
            raid._rebuild_stage_ui()
            shoot_btn = next(b for b in raid.stage_buttons if b.action_id == "shoot")
            self.assertFalse(shoot_btn.enabled)
            raid.on_draw()

            self.state.ending_code = "victory_cult_destroyed_gromov_saved"
            end_v = EndingView(self.state, lambda: None, _Loader())
            end_v.clear = lambda *_a, **_kw: None
            self.assertIn("ДЕЛО ЗАКРЫТО", end_v.header.text)
            end_v.on_draw()
            ending_src = (ROOT_DIR / "ui/views/ending_view.py").read_text(encoding="utf-8")
            self.assertNotIn("FONT_SANS", ending_src)
        finally:
            if added_stubs:
                for mod_name in added_stubs:
                    sys.modules.pop(mod_name, None)
                for mod_name in list(sys.modules.keys()):
                    if mod_name.startswith("ui."):
                        sys.modules.pop(mod_name, None)

    def test_improvements_gameplay_audio_persistence_and_ui(self):
        import importlib
        import types
        from core.audio.synth import SoundSynthesizer
        from core.entities import WindowIncident
        from core.night.detectives import run_detective_actions
        from core.night.gromov_story import advance_gromov_story
        from core.night.morning import apply_morning_transition
        from controllers.clue_interrogation_service import ClueInterrogationService
        from controllers.tactic_service import TacticService

        # 1) Реактивные инциденты: шум -> ночной патруль, кража -> проверка чулана
        self.state.day = 2
        cultist = next(c for c in self.state.characters.values() if c.layer2_faction == "cult")
        cultist.alive = True
        cultist.exiled = False
        cultist.in_kpz = False
        inc_noise = WindowIncident(
            "inc_n", "postman", cultist.char_id, "noise_complaint",
            "Ночной шум у дороги", "Ночью скрипели телеги в 2-м луче.",
            "Принять", "Отклонить", target_ray=2,
        )
        c_svc_init = ClueInterrogationService(self.bus, self.state)
        t_svc = TacticService(self.bus, self.state, c_svc_init)
        self.inter.call_resident_to_window("postman")
        t_svc.resolve_incident(self.inter.current_visitor, inc_noise, True)
        self.assertEqual(self.state.patrol_boost_ray, 2)

        target_thief = next(c for c in self.state.characters.values() if c.char_id != cultist.char_id)
        target_thief.alive = True
        target_thief.exiled = False
        inc_theft = WindowIncident(
            "inc_t", "seller", target_thief.char_id, "theft_report",
            "Пропажа", "Ночью пропали припасы из подсобки.",
            "Принять", "Отклонить",
        )
        self.inter.call_resident_to_window("seller")
        t_svc.resolve_incident(self.inter.current_visitor, inc_theft, True)
        self.assertEqual(self.state.pending_theft_check, target_thief.char_id)

        home_clue = Clue(
            "home_theft_test", target_thief.char_id, "ambiguous_book", "Записка из чулана", "Обрывок",
            discovered_by_player=False, is_planted=False,
        )
        self.state.clues["home_theft_test"] = home_clue
        target_thief.home_clues.insert(0, home_clue)
        schedules = {
            cultist.char_id: {1: (2, "shrine", "Капище"), 2: (cultist.house_ray, "home", "")},
            target_thief.char_id: {1: (3, "errand", "По делам"), 2: (target_thief.house_ray, "home", "")},
        }
        self.state.unseen_clues_count = 0
        run_detective_actions(self.state, schedules, [c for c in self.state.characters.values() if c.alive])
        self.assertEqual(self.state.patrol_boost_ray, 0)
        self.assertEqual(self.state.pending_theft_check, "")
        self.assertTrue(any(f.fact_id.startswith("patrol_d2_r2_") for f in self.state.facts))
        self.assertTrue(home_clue.discovered_by_player)
        self.assertGreaterEqual(self.state.unseen_clues_count, 1)

        # 2) Враждебная доминирующая фракция: наценка патронов (3 водки) + отказ в уличных слухах
        self.state.faction_influence = {"moonshiners": 60, "intelligentsia": 10}
        self.state.faction_betrayed = {"moonshiners": True, "intelligentsia": False}
        self.assertEqual(self.desk.get_ammo_cost(), 3)
        self.state.vodka = 2
        self.state.ammo_bought_tonight = False
        ok_a, msg_a = self.desk.buy_in_shop_detailed("Патроны")
        self.assertFalse(ok_a)
        self.assertIn("3", msg_a)
        self.state.vodka = 3
        ok_b, _ = self.desk.buy_in_shop_detailed("Патроны")
        self.assertTrue(ok_b)
        self.assertEqual(self.state.vodka, 0)

        moon_member = next(
            (c for c in self.state.characters.values() if c.alive and not c.exiled),
            self.state.characters["groom"],
        )
        moon_member.layer1_faction = "moonshiners"
        moon_member.player_relation = 10
        dialogues_seen: list[str] = []
        self.bus.subscribe("SHOW_DIALOGUE", lambda ev: dialogues_seen.append(ev.payload.get("text", "")))
        t_svc.ask_about_sightings(moon_member)
        self.assertTrue(any("сгладьте конфликт" in txt.lower() for txt in dialogues_seen))

        # 3) Шантаж контакта и утренняя заметка + unseen_gromov + SQLite roundtrip
        for c in self.state.characters.values():
            c.layer2_faction = "peaceful" if c.layer2_faction == "psycho" else c.layer2_faction
        psycho = next(c for c in self.state.characters.values() if c.layer2_faction != "cult")
        psycho.alive = True
        psycho.exiled = False
        psycho.in_kpz = False
        psycho.layer2_faction = "psycho"
        psycho.psycho_revealed = True
        psycho.player_relation = 70
        self.state.psycho_contact_unlocked = True
        self.state.psycho_blackmail_stage = 0
        self.state.vodka = 4
        vict = next(c for c in self.state.characters.values() if c.char_id != psycho.char_id and c.layer2_faction != "cult")
        ok_k, _ = self.desk.hire_psycho_killer(vict.char_id)
        self.assertTrue(ok_k)
        self.assertEqual(self.state.psycho_blackmail_stage, 1)
        morning = apply_morning_transition(self.state, [c for c in self.state.characters.values() if c.alive])
        self.assertTrue(any("НЕГЛАСНЫЙ ШЁПОТ" in ln for ln in morning))

        self.state.gromov_chapter = 3
        self.state.unseen_gromov = False
        for ld in self.state.leads.values():
            ld.discovered = True
        advance_gromov_story(self.state, [])
        self.assertEqual(self.state.gromov_chapter, 4)
        self.assertTrue(self.state.unseen_gromov)

        self.db.save_game(self.state)
        loaded = self.db.load_game()
        self.assertIsNotNone(loaded)
        self.assertEqual(loaded.psycho_blackmail_stage, 1)
        self.assertTrue(loaded.unseen_gromov)
        self.assertGreaterEqual(loaded.unseen_clues_count, 1)

        # 4) Темы Громова (4 и 6) и реакция Главы Культа на разоблачённый подброс
        self.state.gromov_chapter = 6
        for ld in self.state.leads.values():
            ld.verified = True
        cult_leader = next(c for c in self.state.characters.values() if c.layer2_role == "Глава Культа")
        cult_leader.alive = True
        cult_leader.exiled = False
        cult_leader.in_kpz = False
        cult_leader.intimidated_by_cult = False
        cult_leader.composure = 90
        cult_leader.can_verify_clues = False
        self.state.phase = "day_duty"
        self.inter.call_resident_to_window(cult_leader.char_id)
        topics = self.inter.get_contextual_topics()
        self.assertTrue(any(t.topic_id.startswith("gromov_") for t in topics))
        g_topic = next(t for t in topics if t.topic_id.startswith("gromov_"))
        comp_before = cult_leader.composure
        self.inter.start_topic(g_topic.topic_id)
        self.assertEqual(cult_leader.composure, comp_before)
        self.assertTrue(any("заквас" in note.lower() for note in self.state.gromov_notes))

        innocent_t = next(c for c in self.state.characters.values() if c.char_id != cult_leader.char_id)
        planted = Clue(
            "planted_forgery_test", innocent_t.char_id, "explicit_cult", "Подмётная записка", "Каракули",
            discovered_by_player=True, is_planted=True,
        )
        self.state.clues["planted_forgery_test"] = planted
        para = next(
            (c for c in self.state.characters.values() if c.char_id != cult_leader.char_id and c.can_verify_clues),
            innocent_t,
        )
        para.alive = True
        para.layer2_faction = "peaceful"
        para.can_verify_clues = True
        para.verify_domain = "body"  # телесная улика (explicit_cult) — domain фельдшера
        c_svc = ClueInterrogationService(self.bus, self.state)
        c_svc.verify_clue(para, "planted_forgery_test")
        self.assertTrue(any("[Экспертиза подброса]" in n for n in self.state.gromov_notes))
        comp_before_f = cult_leader.composure
        c_svc.show_clue(cult_leader, "planted_forgery_test")
        self.assertLess(cult_leader.composure, comp_before_f)

        # 5) Новые процедурные звуки синтезатора
        synth = SoundSynthesizer()
        for name in SoundSynthesizer._SOUND_SPECS:
            getattr(synth, name)
        for fname in ("window_knock.wav", "radio_static.wav", "ritual_drone.wav"):
            self.assertTrue((synth._tmp_dir / fname).exists(), f"Отсутствует {fname}")

        # 6) Новые UI-фичи (фильтры блокнота, ОПР. телефона, разведка рации, расклад суда, хоткеи N/M/T, рейд-бэкдроп)
        added_stubs: list[str] = []
        if "arcade" not in sys.modules:
            try:
                importlib.import_module("arcade")
            except ImportError:
                class _DummyTex:
                    width = 128
                    height = 128

                    def __init__(self, *args, **kwargs):
                        if args:
                            self.width = getattr(args[0], "width", 128)
                            self.height = getattr(args[0], "height", 128)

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

                stub = types.ModuleType("arcade")
                stub.View = type("_DummyView", (), {
                    "__init__": lambda self: setattr(self, "window", types.SimpleNamespace(show_view=lambda _v: None)),
                    "clear": lambda self: None,
                })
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
                    ESCAPE=1, SPACE=2, ENTER=3, RIGHT=4, UP=5, DOWN=6,
                    W=7, S=8, KEY_1=9, KEY_2=10, KEY_3=11, N=12, M=13, T=14, Z=15,
                )
                stub.MOUSE_BUTTON_RIGHT = 4
                for fn_name in (
                    "draw_lrbt_rectangle_filled", "draw_lrbt_rectangle_outline",
                    "draw_line", "draw_circle_filled", "draw_circle_outline",
                    "draw_ellipse_outline", "draw_polygon_filled", "draw_polygon_outline",
                    "draw_triangle_filled", "draw_texture_rect",
                ):
                    setattr(stub, fn_name, lambda *_a, **_kw: None)
                sys.modules["arcade"] = stub
                added_stubs.append("arcade")

        if "PIL" not in sys.modules and importlib.util.find_spec("PIL") is None:
            pil_mod = types.ModuleType("PIL")
            for sub in ("Image", "ImageDraw", "ImageEnhance"):
                m = types.ModuleType(f"PIL.{sub}")
                setattr(pil_mod, sub, m)
                sys.modules[f"PIL.{sub}"] = m
            sys.modules["PIL"] = pil_mod
            added_stubs.extend(["PIL", "PIL.Image", "PIL.ImageDraw", "PIL.ImageEnhance"])

        try:
            for mod_name in list(sys.modules.keys()):
                if mod_name.startswith("ui."):
                    sys.modules.pop(mod_name, None)

            from ui.overlays import (
                DayPhoneOverlay,
                MapOverlay,
                NotebookOverlay,
                RadioSwitchboardOverlay,
            )
            from ui.views.court_view import CourtView
            from ui.views.duty_view import DutyView
            from ui.views.evening_view import EveningView
            from ui.views.raid_view import NightRaidView

            class _Loader:
                def get_texture(self, *_a, **_kw): return None
                asset_dir = ROOT_DIR / "assets"
                def get_first_prop_texture(self, *_a, **_kw): return None
                def get_character_texture(self, *_a, **_kw): return None
                def get_court_character_texture(self, *_a, **_kw): return None
                def get_contour_highlight_texture(self, *_a, **_kw): return None
                def request_contour_highlight_texture(self, *_a, **_kw): return False
                def get_cached_contour(self, *_a, **_kw): return None
                def queue_gpu_warm(self, *_a, **_kw): return None
                def drain_deferred(self, *_a, **_kw): return 0
                def get_cached_lamp_vignette_texture(self, *_a, **_kw): return None
                def request_lamp_vignette_texture(self, *_a, **_kw): return False
                def get_lamp_vignette_texture(self, *_a, **_kw): return None
                def get_gunsmoke_puff_texture(self, *_a, **_kw): return None
                def get_bullets_prop_texture(self, *_a, **_kw): return None
                def request_soviet_paper_texture(self, *_a, **_kw): return False
                def get_cached_soviet_paper_texture(self, *_a, **_kw): return None
                def get_soviet_paper_texture(self, *_a, **_kw): return None
                def get_svg_soviet_emblem(self, *_a, **_kw): return None
                def get_svg_wax_seal(self, *_a, **_kw): return None
                def get_svg_divider(self, *_a, **_kw): return None
                def get_folded_note_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def get_unfolded_note_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def make_window_fallback_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def make_fallback_card_texture(self, *_a, **_kw): return sys.modules["arcade"].Texture()
                def poll_ready(self): pass

            sfx_played: list[str] = []
            audio = types.SimpleNamespace(
                play_music=lambda *_a, **_kw: None,
                play_once=lambda *_a, **_kw: None,
                play_sfx=lambda name, **_kw: sfx_played.append(name),
                stop_current=lambda: None,
            )

            # Notebook filter + unseen_gromov reset
            self.state.unseen_gromov = True
            nb = NotebookOverlay(self.state, self.desk, 1280, 720)
            nb.facts_filter_cid = cultist.char_id
            nb.rebuild_items()
            self.assertIn(cultist.name.split()[-1], nb.facts_filter_btn.lbl.text)
            nb.active_tab = "gromov"
            nb.rebuild_items()
            self.assertFalse(self.state.unseen_gromov)

            # Phone ОПР. badge
            cult_leader.last_quip_day = self.state.day
            ph = DayPhoneOverlay(self.state, self.inter, 1280, 720)
            self.assertTrue(any("Опрошен" in b.badge_lbl.text for b in ph.char_btns))

            # Radio intel readout
            from core.entities import StatementFact
            self.state.facts = [
                StatementFact("radio_t_1", "patrol", cultist.char_id, max(0, self.state.day - 1), 1, 1, "shrine", "Тест луч 1")
            ]
            rd = RadioSwitchboardOverlay(self.state, self.desk, 1280, 720)
            self.assertIn("запад: 1", rd.status_lbl.text.lower())

            # Court breakdown
            cv = CourtView(self.state, self.repo, _Loader(), self.flow, self.bus, audio)
            cv.on_draw()
            self.assertIn("Поддерживают вас:", cv.standing_text.text)
            self.assertIn("Интеллигенция:", cv.standing_text.text)

            # EveningView dynamic ammo price + 2-click raid confirmation
            ev = EveningView(self.state, _Loader(), audio, self.flow, self.desk)
            self.assertIn("Патрон 7.62", ev.shop_items[2].lbl.text)
            self.assertIn("3 бутылки водки", ev.shop_items[2].lbl.text)
            self.state.act = 3
            self.state.known_cult_site_ray = 2
            self.state.bullets = 0
            ev._handle_action("start_raid")
            self.assertTrue(ev._confirm_raid)
            self.assertIn("Рискованный выезд", ev.status_text.text)

            # DutyView hotkeys N/M/Z/T and right-click revolver
            dv = DutyView(self.bus, self.state, self.repo, _Loader(), audio, self.flow, self.inter, self.desk)
            dv.on_show_view()
            self.inter.call_resident_to_window(cult_leader.char_id)
            self.assertIn("window_knock", sfx_played)
            dv.on_key_press(sys.modules["arcade"].key.Z, 0)
            self.assertIsInstance(dv.active_overlay, NotebookOverlay)
            dv.on_key_press(sys.modules["arcade"].key.Z, 0)
            self.assertIsNone(dv.active_overlay)
            dv.on_key_press(sys.modules["arcade"].key.M, 0)
            self.assertIsInstance(dv.active_overlay, MapOverlay)
            self.state.revolver_drawn = False
            dv.on_mouse_press(0, 0, sys.modules["arcade"].MOUSE_BUTTON_RIGHT, 0)
            self.assertFalse(self.state.revolver_drawn)
            dv.on_key_press(sys.modules["arcade"].key.M, 0)
            self.assertIsNone(dv.active_overlay)
            dv.on_mouse_press(0, 0, sys.modules["arcade"].MOUSE_BUTTON_RIGHT, 0)
            self.assertTrue(self.state.revolver_drawn)
            dv.on_mouse_press(0, 0, sys.modules["arcade"].MOUSE_BUTTON_RIGHT, 0)
            self.assertFalse(self.state.revolver_drawn)
            dv.on_key_press(sys.modules["arcade"].key.T, 0)
            self.assertIsInstance(dv.active_overlay, DayPhoneOverlay)
            dv.on_hide_view()

            # RaidView backdrop + muzzle flash update
            rv = NightRaidView(self.state, _Loader(), audio, self.flow, lambda: None)
            rv._muzzle_flash = 0.2
            rv.on_update(0.05)
            rv.on_draw()
            self.assertIn("ritual_drone", sfx_played)
        finally:
            if added_stubs:
                for mod_name in added_stubs:
                    sys.modules.pop(mod_name, None)
                for mod_name in list(sys.modules.keys()):
                    if mod_name.startswith("ui."):
                        sys.modules.pop(mod_name, None)


if __name__ == "__main__":
    unittest.main()

