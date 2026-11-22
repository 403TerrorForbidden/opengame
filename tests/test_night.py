import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))



from core.generator import create_new_game
from core.night_sim import resolve_night_phase


def run_night_diagnostics():
    state = create_new_game()
    print("=== ПОДГОТОВКА К НОЧНОЙ СИМУЛЯЦИИ ===")

    cultists = [c for c in state.characters.values() if c.layer2_faction == "cult"]
    fallback_cult = next(iter(cultists))
    junior = next((c for c in cultists if c.layer2_role == "Младший Брат Колобок"), fallback_cult)
    brother = next((c for c in cultists if c.layer2_role == "Брат Колобок"), fallback_cult)

    # Сажаем одного культиста в КПЗ, чтобы проверить реакцию Гения Культа
    brother.in_kpz = True
    print(f"• В КПЗ посажен: {brother.name} ({brother.layer2_role})")

    # Приказ Ветерану: следить за Младшим Братом обе половины ночи с огнём на поражение
    state.detectives["veteran"].orders = {
        1: {"action": "tail", "target_id": junior.char_id, "lethal": True},
        2: {"action": "tail", "target_id": junior.char_id, "lethal": True},
    }

    # Приказ Новичку: тихий обыск избы Младшего Брата по ключу
    junior.has_key = True
    state.detectives["rookie"].orders = {
        1: {"action": "search", "target_id": junior.char_id, "lethal": False},
    }

    logs = resolve_night_phase(state)

    print("\n=== ЛОГ НОЧНЫХ СОБЫТИЙ ===")
    for line in logs:
        print(" ->", line)

    print("\n=== ПРОВЕРКА НОЧНЫХ СВИДЕТЕЛЕЙ И ПЕРЕДАЧИ ЗНАНИЙ ФРАКЦИИ ===")
    witnesses = [c for c in state.characters.values() if c.known_sightings]
    print(f"Жителей, знающих о ночных передвижениях: {len(witnesses)}")
    for w in witnesses[:4]:
        first_s = next(iter(w.known_sightings))
        target_name = state.characters[first_s.target_id].name
        print(
            f"• {w.name} ({w.layer1_role}) знает: видел(а) {target_name} "
            f"в {first_s.half}-ю пол. ночи ({first_s.location_label}, Луч {first_s.ray})"
        )

    print("\n=== ПРОВЕРКА НАЙДЕННЫХ И ПОДБРОШЕННЫХ УЛИК ===")
    for cl in state.clues.values():
        t_name = state.characters[cl.target_id].name
        print(
            f"• Улика '{cl.title}' -> цель: {t_name} | категория: {cl.category} | "
            f"найдена игроком: {cl.discovered_by_player} | подброшена Гением: {cl.is_planted}"
        )

    print("\n=== ПРОВЕРКА АНОНИМНОЙ ЗАПИСКИ НА УТРО ===")
    if state.active_note:
        print(f"• От фракции [{state.active_note.sender_faction}]: {state.active_note.text}")

    assert state.day == 2, "День должен был переключиться на 2"
    assert state.phase == "morning_council", "Фаза должна стать morning_council"
    print("\n✅ Все тесты Ночной Симуляции (Этап 2) прошли без ошибок!")


if __name__ == "__main__":
    run_night_diagnostics()
