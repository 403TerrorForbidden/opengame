"""Активные контрмеры культа: подброс улики, перенос точки, запугивание."""

import random

from data.dialogue_db import PLANTED_CLUE_DETAILS

from ..models.entities import Character, Clue, GameState
from .world import CULT_LOCATIONS


def run_cult_actions(state: GameState, living: list[Character]) -> list[str]:
    """Разыгрывает ночные действия сектантов и возвращает записи отчёта."""
    logs: list[str] = []
    # 4. Действие Главы Культа (подброс ложной улики мирному с тонкой нестыковкой в деталях)
    active_cultists = [c for c in living if c.layer2_faction == "cult" and not c.in_kpz]
    genius = next((c for c in active_cultists if c.layer2_role == "Глава Культа"), None)

    if genius and random.random() < 0.55:
        innocents = [c for c in living if c.layer2_faction == "peaceful" and not c.in_kpz]
        if innocents:
            victim = random.choice(innocents)
            fake_id = f"planted_{victim.char_id}_d{state.day}"
            if fake_id not in state.clues:
                detail = random.choice(PLANTED_CLUE_DETAILS)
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

    # 4b. Активное противодействие культа: смена точки сбора при потере участника и запугивание свидетелей
    eliminated_cult = sum(
        1
        for c in state.characters.values()
        if c.layer2_faction == "cult" and (not c.alive or c.exiled)
    )
    if (
        active_cultists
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

    if active_cultists:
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
        if witnesses_at_risk and random.random() < 0.65:
            scared = random.choice(witnesses_at_risk)
            scared.intimidated_by_cult = True
            logs.append(
                f"УГРОЗЫ В НОЧИ: Кто-то подбросил уголь под крыльцо {scared.name} — свидетель напуган."
            )
    return logs
