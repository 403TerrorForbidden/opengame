"""Гео-свидетели: кто и кого мог заметить в темноте."""

import math
import random

from ..models.entities import Character, GameState, Sighting
from .world import direction_label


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
                chance = 0.22 + observer.intelligence * 0.035 + intel_bonus + desp_bonus
                if random.random() < chance:
                    if w_loc_type in ("shrine", "bakery", "glade") and (
                        observer.intelligence >= 5 or random.random() < 0.65
                    ):
                        seen_place = (
                            f"проходил(а) мимо двора ({observer.house_label}) {dir_str} "
                            f"с тяжёлым мешком — от одежды тянуло гарью и воском"
                        )
                    elif w_loc_type in ("barn", "cellar", "shed"):
                        seen_place = (
                            f"нёс(несла) мимо двора ({observer.house_label}) {dir_str} "
                            f"звенящие бидоны в сторону дальних сараев"
                        )
                    elif w_loc_type in ("visit", "archive"):
                        seen_place = f"шёл(шла) налегке с фонарём мимо двора ({observer.house_label}) {dir_str}"
                    else:
                        seen_place = (
                            f"мелькнул(а) в темноте мимо двора ({observer.house_label}) {dir_str}"
                        )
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
