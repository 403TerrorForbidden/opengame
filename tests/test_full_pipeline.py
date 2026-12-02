import ast
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from controllers.desk_and_evening_ctrl import DeskAndEveningController
from controllers.game_flow_ctrl import GameFlowController
from controllers.interrogation_ctrl import InterrogationController
from core.event_bus import EventBus
from data.db_manager import DatabaseManager
from data.repositories import SceneRepository
from ui.effects import PhysicalShell


PIL_ALLOWED_SUBDIRS = {"crisp_text"}


def check_ui_modularity():
    """Проверяет через AST, что файлы в ui/ не импортируют PIL или sqlite3 напрямую.

    Исключение — ui/crisp_text/: PIL-бэкенд растеризации текста, вынос в data запланирован отдельным этапом.
    """
    ui_dir = ROOT_DIR / "ui"
    forbidden = {"PIL", "sqlite3"}
    for py_file in ui_dir.rglob("*.py"):
        if py_file.parent.name in PIL_ALLOWED_SUBDIRS:
            continue
        tree = ast.parse(py_file.read_text(encoding="utf-8"), filename=str(py_file))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    top = alias.name.split(".")[0]
                    assert top not in forbidden, f"Нарушение модульности в {py_file.name}: импорт {top}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                top = node.module.split(".")[0]
                assert top not in forbidden, f"Нарушение модульности в {py_file.name}: импорт {top}"
    print("✅ Проверка AST: слой ui/ изолирован от PIL и sqlite3 (кроме crisp_text)!")




def run_full_integration_test():
    check_ui_modularity()

    bus = EventBus()
    repo = SceneRepository(ROOT_DIR)
    test_db = ROOT_DIR / "tests" / "temp_full.db"
    if test_db.exists():
        test_db.unlink()

    db = DatabaseManager(test_db)
    flow = GameFlowController(bus, repo, db)
    state = flow.start_new_game()

    inter = InterrogationController(bus, state)
    desk = DeskAndEveningController(bus, state, db)

    # 1. Проверка дипломатии передачи улики владельцу (получение ключа)
    flow.proceed_to_day_duty()
    clue = next(iter(state.clues.values()))
    owner = state.characters[clue.target_id]
    owner.player_relation = 85
    inter.call_resident_to_window(owner.char_id)
    inter.give_clue_to_visitor(clue.clue_id)
    assert owner.has_key is True, "Владелец должен был выдать ключ за возврат улики!"

    # 2. Проверка звонка Архивариусу
    verdict = desk.call_archivist_to_verify_clue(clue.clue_id)
    assert verdict is not None, "Архивариус должен был вынести вердикт по улике"

    # 3. Проверка Психа-киллера через контроллер
    peaceful = [c for c in state.characters.values() if c.layer2_faction == "peaceful" and c.char_id != owner.char_id]
    psycho_candidate = next(iter(peaceful))
    psycho_candidate.layer2_faction = "psycho"
    psycho_candidate.layer2_role = "Псих-параноик"
    psycho_candidate.player_relation = 85

    victim = [c for c in state.characters.values() if c.layer2_faction == "cult"][0]
    killed = desk.hire_psycho_killer(victim.char_id)
    assert killed is True and victim.alive is False, "Контроллер должен был выполнить заказ Психа-киллера"

    # 4. Проверка физики гильзы
    shell = PhysicalShell(500, 200, floor_y=50)
    for _ in range(30):
        shell.update(0.05)
    assert shell.y >= 50.0, "Гильза не должна проваливаться ниже стола"

    if test_db.exists():
        test_db.unlink()

    print("✅ Полный сквозной тест всех слоёв (Core -> Data -> Controllers -> UI) прошёл успешно!")


def test_ui_modularity():
    check_ui_modularity()


def test_full_integration_pipeline():
    run_full_integration_test()


if __name__ == "__main__":
    run_full_integration_test()
