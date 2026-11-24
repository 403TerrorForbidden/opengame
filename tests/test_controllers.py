import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.entities import StatementFact
from core.event_bus import EventBus
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository


def run_controllers_diagnostics():
    bus = EventBus()
    events_log = []
    bus.subscribe("VISITOR_CALLED", lambda e: events_log.append(f"Вызван: {e.payload['name']} -> «{e.payload['text']}»"))
    bus.subscribe("SHOW_DIALOGUE", lambda e: events_log.append(f"Ответ [{e.payload['emotion']}]: «{e.payload['text']}»"))
    bus.subscribe("CONTRADICTION_FOUND", lambda e: events_log.append(f"ПРОТИВОРЕЧИЕ! Новая улика: {e.payload['clue_id']}"))
    bus.subscribe("REVOLVER_FIRED", lambda e: events_log.append(f"ВЫСТРЕЛ! Цель: {e.payload['target_id']}, пуль: {e.payload['bullets_left']}"))

    repo = SceneRepository(ROOT_DIR)
    test_db = ROOT_DIR / "tests" / "temp_ctrl.db"
    if test_db.exists():
        test_db.unlink()
    db = DatabaseManager(test_db)

    flow = GameFlowController(bus, repo, db)
    state = flow.start_new_game()

    interrogation = InterrogationController(bus, state)
    desk_evening = DeskAndEveningController(bus, state, db)

    print("=== 1. УТРЕННИЙ СОВЕТ -> ПЕРЕХОД В ДЕНЬ ===")
    flow.proceed_to_day_duty()
    assert state.phase == "day_duty"

    print("\n=== 2. ДОПРОС У ОКОШКА И ЗАПИСЬ ТЕЗИСОВ В БЛОКНОТ ===")
    cultists = [c for c in state.characters.values() if c.layer2_faction == "cult"]
    suspect = next(iter(cultists))
    interrogation.call_resident_to_window(suspect.char_id)
    interrogation.ask_night_whereabouts(half=1)

    # Имитируем наблюдение свидетеля, противоречащее алиби подозреваемого
    f_alibi = next(f for f in reversed(state.facts) if f.subject_id == suspect.char_id and f.half == 1)
    f_witness = StatementFact(
        fact_id="wit_test_1", speaker_id="postman", subject_id=suspect.char_id,
        day=f_alibi.day, half=1, ray=3, location_type="glade",
        summary=f"[Свидетель] Видел {suspect.name} на Поляне на болоте в 1-ю пол. ночи"
    )
    state.facts.append(f_witness)

    print("\n=== 3. ПОИСК ПРОТИВОРЕЧИЙ В БЛОКНОТЕ НА СТОЛЕ ===")
    found = desk_evening.compare_notebook_facts(f_alibi.fact_id, f_witness.fact_id)
    assert found is True, "Противоречие должно было обнаружиться!"

    print("\n=== 4. ДОСТАЁМ РЕВОЛЬВЕР И ПРОВЕРЯЕМ КОНТРОЛЬ ===")
    desk_evening.on_desk_prop_clicked("revolver")
    assert state.revolver_drawn is True

    print("\n=== 5. ВЕЧЕР: МАГАЗИН, ПРИКАЗЫ СЛЕДАКАМ И ПЕРЕХОД В НОЧЬ ===")
    flow.proceed_to_evening()
    desk_evening.buy_in_shop("Книга")
    print(f"• Куплена книга в сельпо. Подарки: {state.gifts}, водки: {state.vodka}")

    desk_evening.set_detective_order("rookie", 1, "search", target_id=suspect.char_id)
    flow.run_night_and_next_morning()
    print(f"• Наступило утро Дня {state.day}, фаза: {state.phase}")

    print("\n=== ЛОГ СОБЫТИЙ ШИНЫ (EVENT BUS) ===")
    for item in events_log:
        print(" ->", item)

    if test_db.exists():
        test_db.unlink()

    print("\n✅ Все тесты Контроллеров (Этап 4) прошли успешно!")


if __name__ == "__main__":
    run_controllers_diagnostics()
