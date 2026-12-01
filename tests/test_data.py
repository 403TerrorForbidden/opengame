import sys
import time
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.generator import create_new_game
from core.night_sim import resolve_night_phase
from data.asset_loader import AsyncAssetLoader
from data.db_manager import DatabaseManager
from data.dialogue_db import format_line, pick_greeting
from core.content.dialogues import VOICE_PROFILES
from data.repositories import SceneRepository


def run_data_diagnostics():
    print("=== 1. ПРОВЕРКА РЕПОЗИТОРИЯ СЦЕН И ТВОЕЙ КАРТЫ ===")
    repo = SceneRepository(ROOT_DIR)
    win_cfg = repo.get_window_layout()
    desk_cfg = repo.get_desk_layout()
    court_cfg = repo.get_court_layout()
    map_objs = repo.get_map_objects()

    print(f"• Папка ассетов: {repo.asset_dir}")
    print(f"• Настройки окошка: {win_cfg.get('window')}")
    print(f"• Предметов на столе (desk_layout): {len(desk_cfg)}")
    print(f"• Персонажей в суде (court_layout): {len(court_cfg)}")
    print(f"• Объектов на твоей карте (village_map): {len(map_objs)}")

    state = create_new_game(map_objects=map_objs)
    resolve_night_phase(state)

    print("\n=== 2. ПРОВЕРКА БАЗЫ ДАННЫХ SQLITE (СЕЙВЫ И АЧИВКИ) ===")
    test_db_path = ROOT_DIR / "tests" / "temp_test.db"
    if test_db_path.exists():
        test_db_path.unlink()

    db = DatabaseManager(test_db_path)
    db.save_game(state, slot_id=1)
    loaded = db.load_game(slot_id=1)

    assert loaded is not None, "Не удалось загрузить сохранение из SQLite"
    assert loaded.day == state.day, "День после загрузки не совпадает"
    assert len(loaded.characters) == 11, "Количество персонажей не совпадает"

    orig_chair = state.characters["chairman"]
    load_chair = loaded.characters["chairman"]
    assert orig_chair.layer1_role == load_chair.layer1_role
    assert orig_chair.layer2_role == load_chair.layer2_role
    assert len(orig_chair.known_sightings) == len(load_chair.known_sightings)
    print(f"• Сейв/загрузка SQLite успешны! (День {loaded.day}, улик: {len(loaded.clues)}, фактов: {len(loaded.facts)})")

    db.unlock_achievement("hayloft_romance", "Ночной сеновал", "Завоевать сердце жителя совхоза 'Заря-12'.")
    achs = db.get_achievements()
    assert len(achs) == 1, "Достижение не записалось в SQLite"
    first_ach = next(iter(achs))
    print(f"• Ачивка в БД: {first_ach['title']} — {first_ach['description']}")

    print("\n=== 3. ПРОВЕРКА ШАБЛОНОВ ДИАЛОГОВ ===")
    greet, emo = pick_greeting("chairman", 35)
    tpl = VOICE_PROFILES["postman"]["witness_intro"][0]
    line = format_line(tpl, target="Почтальон Егор", half=1, location="Капище в чаще")
    print(f"• Приветствие ({emo}): {greet}")
    print(f"• Свидетельство: {line}")

    print("\n=== 4. ПРОВЕРКА ФОНОВОГО ЗАГРУЗЧИКА ТЕКСТУР ===")
    loader = AsyncAssetLoader(repo.asset_dir)
    queued = loader.queue_all_assets()
    time.sleep(0.2)
    done, total = loader.poll_ready()
    loader.shutdown()
    print(f"• В фоновой очереди PNG: {queued} | Готово к рендеру: {done}/{total}")

    if test_db_path.exists():
        test_db_path.unlink()

    print("\n✅ Все тесты Слоя Данных (Этап 3) прошли успешно!")


if __name__ == "__main__":
    run_data_diagnostics()
