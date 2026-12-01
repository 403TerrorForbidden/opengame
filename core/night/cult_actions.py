"""
Активные контрмеры культа по профилю ума: гений, средний брат, глупый младший.

Роли распределяются генератором по traits каждую партию, поэтому механика
привязана к layer2_role: Глава Культа действует тонко и бережливо, Брат Колобок
— исполнитель средней руки, Младший брат — неаккуратен и заметен.
"""

import random

from core.content.dialogues import PLANTED_CLUE_DETAILS

from ..models.entities import Character, Clue, GameState, Sighting
from .world import CULT_LOCATIONS

_BROTHER_ROLE = "Брат Колобок"
_JUNIOR_ROLE = "Младший брат"


def _plant_fake_clue(state: GameState, living: list[Character], clumsy: bool) -> None:
    """Подбрасывает обрядовую улику мирному жителю (clumsy — подброс второпях, с нестыковкой)."""
    innocents = [c for c in living if c.layer2_faction == "peaceful" and not c.in_kpz]
    if not innocents:
        return
    victim = random.choice(innocents)
    fake_id = f"planted_{victim.char_id}_d{state.day}"
    if fake_id in state.clues:
        return
    detail = random.choice(PLANTED_CLUE_DETAILS)
    if clumsy:
        detail = f"{detail} Улика оставлена второпях: пыль вокруг лежит ровным слоем."
    fake_clue = Clue(
        clue_id=fake_id,
        target_id=victim.char_id,
        category="explicit_cult",
        title=f"Обрядовый рушник и печать Первого Хлеба ({victim.name})",
        description=f"Найдено в дровянике ({victim.house_label}).",
        inspect_detail=detail,
        discovered_by_player=False,
        is_planted=True,
    )
    victim.home_clues.append(fake_clue)
    state.clues[fake_id] = fake_clue


def _junior_slip(state: GameState, living: list[Character], junior: Character) -> str | None:
    """Прокол младшего: сосед издалека замечает его возню у лесной печи (без имён в журнале)."""
    witnesses = [c for c in living if c.layer2_faction != "cult" and not c.in_kpz]
    if not witnesses:
        return None
    witness = random.choice(witnesses)
    site_ray = CULT_LOCATIONS[state.cult_site_index][0]
    slip = Sighting(
        witness_id=witness.char_id,
        target_id=junior.char_id,
        day=state.day,
        half=random.choice((1, 2)),
        ray=site_ray,
        location_label="возился у старой лесной печи и долго не мог потушить огонёк",
    )
    witness.known_sightings.append(slip)
    return (
        "ПРОКОЛ: кто-то из соседей плохо спал — ему мерещился огонёк у старой печи "
        "и чья-то неуклюжая фигура."
    )


def run_cult_actions(state: GameState, living: list[Character]) -> list[str]:
    """Разыгрывает ночные действия сектантов и возвращает записи отчёта."""
    logs: list[str] = []
    active_cultists = [c for c in living if c.layer2_faction == "cult" and not c.in_kpz]
    genius = next((c for c in active_cultists if c.layer2_role == "Глава Культа"), None)
    brother = next((c for c in active_cultists if c.layer2_role == _BROTHER_ROLE), None)
    junior = next((c for c in active_cultists if c.layer2_role == _JUNIOR_ROLE), None)

    # 4. Подброс ложной улики: гений делает это тонко, брат-заменитель — с нестыковкой в деталях
    if genius is not None:
        if random.random() < 0.55:
            _plant_fake_clue(state, living, clumsy=False)
    elif brother is not None and random.random() < 0.35:
        _plant_fake_clue(state, living, clumsy=True)

    # 4b. Прокол младшего брата: неаккуратность, оставляющая свидетельства
    if junior is not None and random.random() < 0.30:
        slip_log = _junior_slip(state, living, junior)
        if slip_log:
            logs.append(slip_log)

    # 4c. Смена точки сбора при потерях — решение гения (или брата в его отсутствие)
    eliminated_cult = sum(
        1
        for c in state.characters.values()
        if c.layer2_faction == "cult" and (not c.alive or c.exiled)
    )
    decision_maker = genius or brother
    if (
        active_cultists
        and decision_maker is not None
        and eliminated_cult > 0
        and state.known_cult_site_ray == CULT_LOCATIONS[state.cult_site_index][0]
    ):
        other_indices = [i for i in range(len(CULT_LOCATIONS)) if i != state.cult_site_index]
        if other_indices:
            state.cult_site_index = random.choice(other_indices)
            state.known_cult_site_ray = 0
            logs.append(
                "ТРЕВОГА: Уцелевшие сектанты бросили прежнюю печь и перенесли место сходок в другой сектор!"
            )

    # 4d. Запугивание свидетелей: гений выбирает самую опасную цель, брат — наугад, младший — неумело
    intimidator = genius or brother or (active_cultists[0] if active_cultists else None)
    if intimidator is not None:
        witnesses_at_risk = [
            c
            for c in living
            if c.layer2_faction != "cult"
            and not c.in_kpz
            and not c.intimidated_by_cult
            and (
                any(
                    state.characters.get(s.target_id)
                    and state.characters[s.target_id].layer2_faction == "cult"
                    for s in c.known_sightings
                )
                or c.player_relation >= 30
            )
        ]
        if witnesses_at_risk:
            if genius is not None:
                chance = 0.70
                scared = max(
                    witnesses_at_risk,
                    key=lambda c: (
                        sum(
                            1
                            for s in c.known_sightings
                            if state.characters.get(s.target_id)
                            and state.characters[s.target_id].layer2_faction == "cult"
                        ),
                        c.player_relation,
                    ),
                )
            elif brother is not None:
                chance = 0.50
                scared = random.choice(witnesses_at_risk)
            else:
                chance = 0.35
                scared = random.choice(witnesses_at_risk)
            if random.random() < chance:
                scared.intimidated_by_cult = True
                if intimidator is junior:
                    logs.append(
                        f"УГРОЗЫ В НОЧИ: под крыльцо {scared.name} кто-то неуклюже насыпал золы "
                        "и уронил свисток — свидетель напуган, но запомнил шорох."
                    )
                else:
                    logs.append(
                        f"УГРОЗЫ В НОЧИ: Кто-то подбросил уголь под крыльцо {scared.name} — свидетель напуган."
                    )
    return logs