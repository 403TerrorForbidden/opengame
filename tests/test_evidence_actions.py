import random

from controllers.interrogation_ctrl import InterrogationController
from core.entities import Clue
from core.event_bus import EventBus
from core.generator import create_new_game
from ui.presenters.dossier_vm import format_clue_verdict


def _controller():
    random.seed(1986)
    state = create_new_game()
    state.phase = "day_duty"
    return state, InterrogationController(EventBus(), state)


def _clue(state, target_id, category="ambiguous_book"):
    clue = Clue(
        clue_id=f"test_{target_id}_{category}",
        target_id=target_id,
        category=category,
        title="Тестовая улика",
        description="Описание для проверки операций",
        discovered_by_player=True,
    )
    state.clues[clue.clue_id] = clue
    return clue


def _visit(state, controller, char_id):
    assert controller.set_daily_call_queue([char_id])
    assert controller.call_next_in_queue()
    assert controller.current_visitor is not None
    assert controller.current_visitor.char_id == char_id


def test_show_to_non_specialist_is_allowed_and_does_not_transfer():
    state, controller = _controller()
    visitor = state.characters["chairman"]
    visitor.can_verify_clues = False
    visitor.layer2_faction = "peaceful"
    clue = _clue(state, state.characters["geneticist"].char_id)
    _visit(state, controller, visitor.char_id)
    actions_before = state.visitor_actions_left

    controller.show_clue(clue.clue_id)

    assert state.visitor_actions_left == actions_before - 1
    assert clue.clue_id in state.clues
    assert clue.examined is True
    assert clue.verified_by_archivist is None


def test_verify_refusal_does_not_spend_action():
    state, controller = _controller()
    visitor = state.characters["chairman"]
    visitor.can_verify_clues = False
    clue = _clue(state, state.characters["geneticist"].char_id, "ambiguous_flour")
    _visit(state, controller, visitor.char_id)
    actions_before = state.visitor_actions_left

    controller.verify_clue(clue.clue_id)

    assert state.visitor_actions_left == actions_before
    assert clue.verified_by_archivist is None
    assert clue.clue_id in state.clues


def test_give_is_irreversible_and_spends_one_action():
    state, controller = _controller()
    recipient = state.characters["chairman"]
    recipient.layer1_faction = "civilian"
    clue = _clue(state, state.characters["geneticist"].char_id)
    _visit(state, controller, recipient.char_id)
    actions_before = state.visitor_actions_left
    relation_before = recipient.player_relation

    controller.give_clue(clue.clue_id)

    assert clue.clue_id not in state.clues
    assert state.visitor_actions_left == actions_before - 1
    assert recipient.player_relation == relation_before + 8


def test_hidden_clue_cannot_be_shown_or_given():
    state, controller = _controller()
    visitor = state.characters["chairman"]
    clue = _clue(state, state.characters["geneticist"].char_id)
    clue.discovered_by_player = False
    _visit(state, controller, visitor.char_id)
    actions_before = state.visitor_actions_left

    controller.show_clue(clue.clue_id)
    controller.give_clue(clue.clue_id)

    assert state.visitor_actions_left == actions_before
    assert clue.clue_id in state.clues


def test_expertise_stores_expert_and_domain_for_ui():
    state, controller = _controller()
    expert = state.characters["geneticist"]
    expert.layer2_faction = "peaceful"
    expert.love_id = None
    expert.friend_ids = []
    expert.enemy_ids = []
    target = state.characters["chairman"]
    target.layer2_faction = "peaceful"
    clue = _clue(state, target.char_id, "ambiguous_flour")
    _visit(state, controller, expert.char_id)

    controller.verify_clue(clue.clue_id)

    assert clue.verified_by_archivist is True
    assert clue.verified_by_name == expert.name
    assert clue.verified_by_domain == "nature"
    status = format_clue_verdict(clue)
    assert "Подлинник" in status
    assert "генетик" in status
    assert expert.name in status
    assert "генетик" not in format_clue_verdict(clue, include_expert=False)
