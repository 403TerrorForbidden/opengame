"""
Гео-свидетели: кто и кого мог заметить в темноте.

Профиль ума культиста влияет на заметность: Младший брат ходит шумно и заметно,
гений — тенью; свидетели с низким интеллектом путаются в деталях.
"""

import math
import random

from ..gender import gender_form
from ..models.entities import Character, GameState, Sighting
from .world import direction_label


def _cult_visibility_mod(walker: Character) -> float:
    """Поправка заметности по культовой роли (гений — осторожен, младший — шумный)."""
    if walker.layer2_faction != "cult":
        return 0.0
    if walker.layer2_role == "Младший брат":
        return 0.10
    if walker.layer2_role == "Глава Культа":
        return -0.08
    return 0.0


def simulate_night_sightings(
    state: GameState,
    schedules: dict[str, dict[int, tuple[int, str, str]]],
    living: list[Character],
    desperation_mode: bool,
) -> list[Sighting]:
    """Собирает ночные наблюдения по координатам, лучу и интеллекту свидетеля."""
    # 2. Ночные свидетели по координатам карты и лучу
    new_sightings: list[Sighting] = []
    for half in (1, 2):
        walkers: list[Character] = []
        for c in living:
            _, loc_t, _ = schedules.get(c.char_id, {}).get(half, (0, "home", ""))
            if loc_t not in ("home", "kpz", "dead"):
                if not c.is_faction_leader or desperation_mode:
                    walkers.append(c)

        for walker in walkers:
            w_ray, w_loc_type, _ = schedules.get(walker.char_id, {}).get(half, (0, "home", ""))
            dir_str = direction_label(w_ray)
            role_mod = _cult_visibility_mod(walker)
            is_genius = walker.layer2_faction == "cult" and walker.layer2_role == "Глава Культа"
            is_junior = walker.layer2_faction == "cult" and walker.layer2_role == "Младший брат"

            for observer in living:
                if observer.char_id == walker.char_id or observer.in_kpz:
                    continue

                dist = math.hypot(
                    observer.house_x - walker.house_x, observer.house_y - walker.house_y
                )
                if dist > 280.0 and observer.house_ray != w_ray:
                    continue

                intel_bonus = 0.14 if observer.layer1_faction == "intelligentsia" else 0.0
                desp_bonus = 0.25 if (desperation_mode and walker.layer2_faction == "cult") else 0.0
                chance = 0.22 + observer.intelligence * 0.035 + intel_bonus + desp_bonus + role_mod
                if random.random() < chance:
                    if (
                        w_loc_type in ("shrine", "bakery", "glade")
                        and is_junior
                    ):
                        seen_place = (
                            f"{gender_form(walker, 'возился', 'возилась')} у старой лесной печи {dir_str}, "
                            f"долго не "
                            f"{gender_form(walker, 'мог', 'могла')} затушить огонёк "
                            f"и "
                            f"{gender_form(walker, 'спохватился', 'спохватилась')}, "
                            f"заметив окна ({observer.house_label})"
                        )
                    elif w_loc_type in ("shrine", "bakery", "glade") and (
                        observer.intelligence >= 5 or random.random() < 0.65
                    ):
                        seen_place = (
                            f"{gender_form(walker, 'проходил', 'проходила')} мимо двора "
                            f"({observer.house_label}) {dir_str} "
                            f"с тяжёлым мешком — от одежды тянуло гарьёй и воском"
                        )
                    elif w_loc_type in ("barn", "cellar", "shed"):
                        seen_place = (
                            f"{gender_form(walker, 'нёс', 'несла')} мимо двора "
                            f"({observer.house_label}) {dir_str} "
                            f"звенящие бидоны в сторону дальних сараев"
                        )
                    elif w_loc_type in ("visit", "archive"):
                        seen_place = (
                            f"{gender_form(walker, 'шёл', 'шла')} налегке с фонарём "
                            f"мимо двора ({observer.house_label}) {dir_str}"
                        )
                    else:
                        seen_place = (
                            f"{gender_form(walker, 'мелькнул', 'мелькнула')} в темноте мимо двора "
                            f"({observer.house_label}) {dir_str}"
                        )
                    if is_genius:
                        seen_place = f"мне показалось: {seen_place}"
                    new_sightings.append(
                        Sighting(
                            witness_id=observer.char_id,
                            target_id=walker.char_id,
                            day=state.day,
                            half=half,
                            ray=w_ray,
                            location_label=seen_place,
                        )
                    )
    return new_sightings


def distribute_sightings(state: GameState, new_sightings: list[Sighting]) -> None:
    """Записывает наблюдения свидетелю и его близким, если они не фигуранты."""
    for s in new_sightings:
        witness = state.characters.get(s.witness_id)
        if not witness:
            continue
        witness.known_sightings.append(s)
        for peer_id in ([witness.love_id] if witness.love_id else []) + list(witness.friend_ids):
            peer = state.characters.get(peer_id)
            if peer and peer.alive and not peer.exiled and peer.char_id != s.target_id:
                peer.known_sightings.append(s)