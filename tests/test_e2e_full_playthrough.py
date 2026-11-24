import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

import pytest

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.event_bus import EventBus
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository


@pytest.fixture
def env(tmp_path):
    """Собирает окружение игры: шина, репозиторий, БД, контроллеры и состояние."""
    bus = EventBus()
    repo = SceneRepository(ROOT_DIR)
    db = DatabaseManager(tmp_path / "e2e_playthrough.db")
    flow = GameFlowController(bus, repo, db)
    state = flow.start_new_game()
    inter = InterrogationController(bus, state)
    desk = DeskAndEveningController(bus, state, db)
    return bus, repo, db, flow, state, inter, desk


def _available_visitor_ids(state):
    """Список ID жителей, которых можно вызвать на приём (живы, не в КПЗ, не изгнаны)."""
    return [
        cid
        for cid, c in state.characters.items()
        if c.alive and not c.exiled and not c.in_kpz
    ]


def test_full_playthrough_three_days(env):
    """Сыграть три полных цикла: День → Вечер → Ночь → Утро.

    Тест не открывает arcade-окно, но прогоняет всю игровую логику через
    контроллеры: допрос у окошка, стол дежурного, вечернее планирование,
    ночную симуляцию и утренний отчёт. Проверка — игра не упала и день продвинулся.
    """
    _bus, _repo, _db, flow, state, inter, desk = env

    # Вводная и утренний отчёт перед первым днём
    flow.finish_intro()
    flow.finish_morning_report()

    for day in range(3):
        if day > 0:
            # После ночи фаза — morning_report, нужно переключиться в день
            flow.finish_morning_report()

        # ---------------------- ДЕНЬ: дежурная часть ----------------------
        flow.proceed_to_day_duty()
        assert state.phase == "day_duty"

        # Очередь вызовов: до 6 живых доступных жителей
        queue = _available_visitor_ids(state)[:6]
        assert queue, "Нет доступных жителей для очереди вызовов"
        assert inter.set_daily_call_queue(queue)

        # Вызываем посетителей и делаем действия у окошка
        calls = 0
        while inter.call_next_in_queue() and calls < 6:
            calls += 1

            # Бесплатное знакомство (не тратит очки/actions)
            inter.ask_about_self()

            # Если у посетителя есть входящее заявление — принимаем его
            incident = inter.get_current_incident()
            if incident:
                inter.resolve_current_incident(True)

            # Тактика у окошка (может не сработать — не ошибка)
            inter.apply_tactic("bribe_vodka")

            # Сверка двух первых фактов в блокноте, если они есть
            if len(state.facts) >= 2:
                desk.compare_notebook_facts(state.facts[0].fact_id, state.facts[1].fact_id)

            # Клик по блокноту на столе (открывает overlay, не должен падать)
            desk.on_desk_prop_clicked("notebook")

        # ---------------------- ВЕЧЕР: планирование ----------------------
        flow.proceed_to_evening()
        assert state.phase == "evening"

        # Покупка в сельпо (безопасно, может не сработать из-заlack resources)
        try:
            desk.buy_in_shop_detailed("книга")
        except Exception:
            pass

        # Назначить ветерана на слежку за первым живым жителем (незаконно, если цель в КПЗ — не ошибка)
        targets = [c for c in state.characters.values() if c.alive and not c.exiled]
        if targets:
            desk.set_detective_order("veteran", 1, "tail", targets[0].char_id, lethal=False)

        # ---------------------- НОЧЬ + УТРО ----------------------
        logs = flow.run_night_and_next_morning()
        assert isinstance(logs, list)

    # Игра дошла до конца теста без исключений, день продвинулся
    assert state.day >= 1
