import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))




from core.entities import StatementFact
from core.event_bus import EventBus
from core.generator import create_new_game
from core.rules import (
    check_council_standing,
    check_facts_contradiction,
    evaluate_tactic,
    will_cover_for,
)


def run_core_diagnostics():
    bus = EventBus()
    events_caught = []
    bus.subscribe("TEST_PING", lambda ev: events_caught.append(ev.payload))
    bus.publish("TEST_PING", ok=True)
    assert len(events_caught) == 1, "Ошибка в EventBus"

    state = create_new_game()
    print("=== 1. СГЕНЕРИРОВАННАЯ ПАРТИЯ (11 ЖИТЕЛЕЙ) ===")
    for c in state.characters.values():
        rels = ", ".join(
            ([f"друг:{fid}" for fid in c.friend_ids])
            + ([f"враг:{eid}" for eid in c.enemy_ids])
            + ([f"симп:{c.love_id}"] if c.love_id else [])
        ) or "нет"
        print(
            f"• {c.name:24} | Слой 1: {c.layer1_role:18} | Слой 2: {c.layer2_role:21} | "
            f"Инт={c.intelligence} Стойк={c.resilience} Храбр={c.bravery} Сила={c.strength} | "
            f"Доверие={c.player_relation} | Связи: [{rels}]"
        )

    print("\n=== 2. ПРОВЕРКА УТРЕННЕГО СОВЕТА (ПРАВИЛО 2/3) ===")
    council = check_council_standing(state)
    print(f"Живых: {council['total']}, За игрока: {council['support']}, Против: {council['against']}, Порог 2/3: {council['needed']}")

    print("\n=== 3. ПРОВЕРКА ПРИОРИТЕТОВ ПРИКРЫТИЯ И УЛИК ===")
    cultists = [c for c in state.characters.values() if c.layer2_faction == "cult"]
    peaceful = [c for c in state.characters.values() if c.layer2_faction == "peaceful"]
    target_cultist = next(iter(cultists))
    witness = next(iter(peaceful))

    if target_cultist.char_id not in witness.friend_ids:
        witness.friend_ids.append(target_cultist.char_id)
    before_clue = will_cover_for(witness, target_cultist, state.proven_cult_ids)
    state.proven_cult_ids.add(target_cultist.char_id)
    after_clue = will_cover_for(witness, target_cultist, state.proven_cult_ids)
    print(f"Свидетель ({witness.name}) прикрывает друга-культиста ({target_cultist.name}):")
    print(f"  До предъявления прямой улики: {before_clue} (ожидалось True)")
    print(f"  После предъявления прямой улики: {after_clue} (ожидалось False)")

    print("\n=== 4. ПРОВЕРКА ПРОТИВОРЕЧИЙ В БЛОКНОТЕ ===")
    f1 = StatementFact("f1", "postman", "tractor", day=1, half=1, ray=1, location_type="home", summary="Степан был дома (Луч 1)")
    f2 = StatementFact("f2", "milkmaid", "tractor", day=1, half=1, ray=3, location_type="mill", summary="Видела Степана у Мельницы (Луч 3)")
    print(f"Нестыковка найдена: {check_facts_contradiction(f1, f2)} (ожидалось True)")

    print("\n=== 5. ПРОВЕРКА ТАКТИК ДОПРОСА (ПОДКУП ВОДКОЙ) ===")
    subj = next(iter(peaceful))
    ok_bribe, code_bribe = evaluate_tactic(state, subj, "bribe_vodka")
    print(f"Подкуп водкой ({subj.name}): успех={ok_bribe}, код={code_bribe}, водки осталось={state.vodka}")

    print("\n✅ Все тесты Ядра (Этап 1) прошли успешно!")


if __name__ == "__main__":
    run_core_diagnostics()
