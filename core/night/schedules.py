"""
Ночные расписания жителей: кто где проводит каждую половину ночи.

Профиль ума культиста влияет на аккуратность: Младший брат иногда суетится
второй выход (его заметят), гений и брат выходят один раз и по делу.
"""

import random

from ..gender import gender_form
from ..models.entities import GameState
from ..rules import get_living_residents
from .world import (
    CULT_LOCATIONS,
    INTEL_LOCATIONS,
    MOONSHINE_LOCATIONS,
    direction_label,
)


def build_night_schedules(state: GameState) -> dict[str, dict[int, tuple[int, str, str]]]:
    schedules: dict[str, dict[int, tuple[int, str, str]]] = {}
    living = get_living_residents(state)

    cultists = [c for c in living if c.layer2_faction == "cult" and not c.in_kpz]
    site_idx = max(0, min(len(CULT_LOCATIONS) - 1, getattr(state, "cult_site_index", 1)))
    cult_spot = CULT_LOCATIONS[site_idx]
    moon_spot = random.choice(MOONSHINE_LOCATIONS)
    intel_spot = random.choice(INTEL_LOCATIONS)

    intel_members = [c for c in living if c.layer1_faction == "intelligentsia" and not c.in_kpz]
    intel_host = random.choice(intel_members) if intel_members else None

    for c in state.characters.values():
        if not c.alive or c.exiled:
            status = gender_form(c, "Выбыл", "Выбыла")
            sched = {1: (0, "dead", status), 2: (0, "dead", status)}
            schedules[c.char_id] = sched
            c.last_night_schedule = sched
            continue
        if c.in_kpz:
            sched = {1: (0, "kpz", "В КПЗ"), 2: (0, "kpz", "В КПЗ")}
            schedules[c.char_id] = sched
            c.last_night_schedule = sched
            continue

        h1: tuple[int, str, str] = (c.house_ray, "home", f"Дома ({c.home_locative})")
        h2: tuple[int, str, str] = (c.house_ray, "home", f"Дома ({c.home_locative})")
        out_half = random.choice((1, 2))
        destination: tuple[int, str, str] | None = None

        if c.layer2_faction == "cult" and len(cultists) >= 1:
            destination = cult_spot
        elif c.layer1_faction == "moonshiners":
            destination = moon_spot
        elif c.layer1_faction == "intelligentsia":
            if intel_host and intel_host.char_id != c.char_id and random.random() < 0.65:
                destination = (
                    intel_host.house_ray,
                    "visit",
                    f"В гостях у {intel_host.name} ({intel_host.house_label})",
                )
            else:
                destination = intel_spot
        else:
            close_ids: list[str] = []
            if c.love_id:
                close_ids.append(c.love_id)
            close_ids.extend(c.friend_ids)
            valid_close = [
                state.characters[cid]
                for cid in close_ids
                if cid in state.characters
                and state.characters[cid].alive
                and not state.characters[cid].in_kpz
            ]
            if valid_close and random.random() < 0.65:
                peer = random.choice(valid_close)
                destination = (
                    peer.house_ray,
                    "visit",
                    f"В гостях у {peer.name} ({peer.house_label})",
                )
            elif random.random() < 0.30:
                destination = (
                    c.house_ray,
                    "errand",
                    f"По своим делам на окраине ({direction_label(c.house_ray)})",
                )

        if destination is not None:
            if out_half == 1:
                h1 = destination
            else:
                h2 = destination

            # Прокол младшего брата: суетится и второй раз высовывается из дома
            if c.layer2_faction == "cult" and c.layer2_role == "Младший брат" and random.random() < 0.20:
                other_half = 2 if out_half == 1 else 1
                errand: tuple[int, str, str] = (
                    c.house_ray,
                    "errand",
                    f"Крутится у своего двора ({direction_label(c.house_ray)}) и прислушивается к лесу",
                )
                if other_half == 1:
                    h1 = errand
                else:
                    h2 = errand

        sched = {1: h1, 2: h2}
        schedules[c.char_id] = sched
        c.last_night_schedule = sched

    return schedules