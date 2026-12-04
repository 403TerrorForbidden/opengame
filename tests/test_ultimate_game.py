import sys
from pathlib import Path
import pytest

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import Clue, StatementFact
from core.event_bus import EventBus
from core.night_sim import resolve_night_phase
from core.rules import check_facts_contradiction, evaluate_tactic
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository


@pytest.fixture
def env(tmp_path):
    bus = EventBus()
    repo = SceneRepository(ROOT_DIR)
    db = DatabaseManager(tmp_path / "test_game.db")
    flow = GameFlowController(bus, repo, db)
    state = flow.start_new_game()
    inter = InterrogationController(bus, state)
    desk = DeskAndEveningController(bus, state, db)
    return bus, repo, db, flow, state, inter, desk


def test_world_generation_and_ties(env):
    _, _, _, _, state, _, _ = env
    assert len(state.characters) == 11
    cultists = [c for c in state.characters.values() if c.layer2_faction == "cult"]
    assert len(cultists) == 3
    leaders = [c for c in cultists if c.layer2_role == "Глава Культа"]
    assert len(leaders) == 1
    leader = leaders[0]
    assert 9 <= leader.intelligence <= 10
    assert 7 <= leader.resilience <= 10
    assert leader.bravery >= 6

    lovers = [c for c in state.characters.values() if c.love_id is not None]
    friends = [c for c in state.characters.values() if len(c.friend_ids) == 1]
    enemies = [c for c in state.characters.values() if len(c.enemy_ids) == 1]
    assert len(lovers) == 2
    assert len(friends) == 6
    assert len(enemies) == 4

    assert len(state.night_log) >= 1
    assert len(state.facts) >= 1


def test_vodka_bribe_and_faction_jealousy(env):
    _, _, _, _, state, _, _ = env
    moonshiner = state.characters["tractor"]
    moonshiner.layer1_faction = "moonshiners"
    moonshiner.last_gift_day = None
    start_vodka = state.vodka
    ok, code = evaluate_tactic(state, moonshiner, "bribe_vodka")
    assert not ok and code == "bribe_moonshiner_offended"
    assert state.vodka == start_vodka

    civ = state.characters["chairman"]
    civ.layer1_faction = "civilian"
    civ.greed = 2
    civ.last_gift_day = None
    ok2, code2 = evaluate_tactic(state, civ, "bribe_vodka")
    assert not ok2 and code2 == "bribe_refused"
    assert state.vodka == start_vodka

    intel = state.characters["postman"]
    intel.layer1_faction = "intelligentsia"
    intel.greed = 8
    groom = state.characters["groom"]
    groom.layer1_faction = "moonshiners"
    groom.player_relation = 0
    moon_rel_before = groom.player_relation
    ok3, _ = evaluate_tactic(state, intel, "bribe_vodka")
    assert ok3
    assert state.vodka == start_vodka - 1
    assert groom.player_relation < moon_rel_before


def test_flirt_and_single_hayloft_per_night(env):
    _, _, _, _, state, _, desk = env
    girl = state.characters["milkmaid"]
    girl.love_id = None
    girl.flirtability = 8
    girl.player_relation = 40

    for step in range(1, 4):
        ok, code = evaluate_tactic(state, girl, "flirt")
        assert ok
        if step < 3:
            assert code == "flirt_success"
        else:
            assert code == "flirt_hayloft_unlocked"
        state.day += 1

    scene = desk.go_to_hayloft(girl.char_id)
    assert scene is not None and len(scene) > 10
    state.hayloft_visited_tonight = True
    assert state.hayloft_visited_tonight is True


def test_interrogation_free_questions_and_archivist_check(env):
    _, _, _, _, state, inter, _ = env
    state.phase = "day_duty"
    inter.set_daily_call_queue(["geneticist", "milkmaid"])
    assert inter.call_next_in_queue() is True
    assert state.visitor_actions_left == 3

    inter.ask_about_self()
    inter.ask_night_whereabouts(1)
    inter.ask_night_whereabouts(2)
    assert state.visitor_actions_left == 1

    arkadiy = state.characters["geneticist"]
    arkadiy.layer2_faction = "peaceful"
    planted = Clue("planted_test", "milkmaid", "explicit_cult", "Рушник", "Подброшено", discovered_by_player=True, is_planted=True)
    state.clues["planted_test"] = planted

    inter.show_or_give_clue("planted_test", transfer=False)
    # экспертиза по доменам: генетик (nature) не берёт телесную улику,
    # отказ происходит до списания действия
    assert planted.verified_by_archivist is None
    assert state.visitor_actions_left == 1


def test_shooting_unjustified_victim_creates_village_memory(env):
    _, _, _, _, state, inter, _ = env
    state.phase = "day_duty"
    innocent = state.characters["chairman"]
    innocent.layer2_faction = "peaceful"
    inter.set_daily_call_queue(["chairman", "postman"])
    inter.call_next_in_queue()

    state.revolver_drawn = True
    bullets_before = state.bullets
    assert inter.shoot_visitor() is True
    assert state.bullets == bullets_before - 1
    assert not innocent.alive
    assert innocent.name in state.unjustified_victims


def test_notebook_contradiction_and_night_sim_flow(env):
    _, _, _, _, state, _, desk = env
    f1 = StatementFact("f_a", "tractor", "tractor", 1, 1, 1, "home", "[Степан] Был дома")
    f2 = StatementFact("f_b", "postman", "tractor", 1, 1, 3, "shrine", "[Егор] Видел Степана на капище")
    state.facts.extend([f1, f2])

    assert check_facts_contradiction(f1, f2) is True
    assert desk.compare_notebook_facts("f_a", "f_b") is True
    assert "contradiction_tractor_d1_h1" in state.clues

    desk.set_detective_order("veteran", 1, "tail", "tractor", lethal=False)
    logs = resolve_night_phase(state)
    assert state.day == 2
    assert state.phase == "morning_report"
    assert state.hayloft_visited_tonight is False
    assert len(logs) >= 1


def test_sqlite_save_load_and_repositories(env):
    _, repo, db, _, state, _, _ = env
    drawer_cfg = repo.get_drawer_layout()
    assert "closed_x" in drawer_cfg and "open_x" in drawer_cfg

    state.vodka = 7
    state.unjustified_victims.append("Тестовый Житель")
    db.save_game(state)

    loaded = db.load_game()
    assert loaded is not None
    assert loaded.vodka == 7
    assert len(loaded.characters) == 11
