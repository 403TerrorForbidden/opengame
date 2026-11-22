import random
from typing import Dict, List, Tuple
from core.entities import AnonymousNote, Character, Clue, GameState, Sighting, StatementFact
from core.rules import clamp, get_living_residents, shift_faction_relation

DIRECTION_NAMES: Dict[int, str] = {
    1: "на запад",
    2: "на север",
    3: "на восток",
}

CULT_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "shrine", "Капище в чаще на западе"),
    (2, "bakery", "Потайная печь в лесу на севере"),
    (3, "glade", "Поляна на болоте на востоке"),
]

MOONSHINE_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "barn", "Старый амбар на западе"),
    (2, "cellar", "Погреб у фермы на севере"),
    (3, "shed", "Заброшенный сарай на востоке"),
]

INTEL_SPECIAL_LOC: Tuple[int, str, str] = (3, "archive", "Читальный зал архива на востоке")


def _dir_label(ray: int) -> str:
    return DIRECTION_NAMES.get(ray, "по улице")


def _build_night_schedules(state: GameState) -> Dict[str, Dict[int, Tuple[int, str, str]]]:
    """Строит ночные маршруты: мирные к друзьям/любви, интеллигенция к своим, самогонщики и культисты на точки"""
    schedules: Dict[str, Dict[int, Tuple[int, str, str]]] = {}
    living = get_living_residents(state)

    cultists = [c for c in living if c.layer2_faction == "cult" and not c.in_kpz]
    cult_spot = random.choice(CULT_LOCATIONS)
    moon_spot = random.choice(MOONSHINE_LOCATIONS)

    intel_members = [c for c in living if c.layer1_faction == "intelligentsia" and not c.in_kpz]
    intel_host = random.choice(intel_members) if intel_members else None

    for c in state.characters.values():
        if not c.alive or c.exiled:
            schedules[c.char_id] = {1: (0, "dead", "Выбыл"), 2: (0, "dead", "Выбыл")}
            continue
        if c.in_kpz:
            schedules[c.char_id] = {1: (0, "kpz", "В КПЗ"), 2: (0, "kpz", "В КПЗ")}
            continue

        h1: Tuple[int, str, str] = (c.house_ray, "home", f"Дома ({c.house_label})")
        h2: Tuple[int, str, str] = (c.house_ray, "home", f"Дома ({c.house_label})")
        out_half = random.choice((1, 2))
        destination: Tuple[int, str, str] | None = None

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
                destination = INTEL_SPECIAL_LOC
        else:
            close_ids: List[str] = []
            if c.love_id:
                close_ids.append(c.love_id)
            close_ids.extend(c.friend_ids)
            valid_close = [
                state.characters[cid]
                for cid in close_ids
                if cid in state.characters and state.characters[cid].alive and not state.characters[cid].in_kpz
            ]
            if valid_close and random.random() < 0.80:
                peer = random.choice(valid_close)
                destination = (
                    peer.house_ray,
                    "visit",
                    f"В гостях у {peer.name} ({peer.house_label})",
                )

        if destination is not None:
            if out_half == 1:
                h1 = destination
            else:
                h2 = destination

        schedules[c.char_id] = {1: h1, 2: h2}

    return schedules
def resolve_night_phase(state: GameState) -> List[str]:
    """Ночная симуляция: строгий вклад культа (13%+7%+4%), свидетели мимо домов <= 3 домов, беспалевность глав"""
    logs: List[str] = []
    schedules = _build_night_schedules(state)
    living = get_living_residents(state)

    # 1. Прогресс ритуала Культа Колобка: Глава (+13%), Брат Колобок (+7%), Младший брат (+4%)
    role_weights: Dict[str, int] = {
        "Глава Культа": 13,
        "Брат Колобок": 7,
        "Младший брат": 4,
    }
    gain = 0
    attendees = 0
    for c in living:
        if c.layer2_faction != "cult" or c.in_kpz:
            continue
        char_sched = schedules.get(c.char_id, {})
        h1_tuple = char_sched.get(1, (0, "home", ""))
        h2_tuple = char_sched.get(2, (0, "home", ""))
        _, h1_loc, _ = h1_tuple
        _, h2_loc, _ = h2_tuple
        came_to_ritual = (h1_loc in ("shrine", "bakery", "glade")) or (h2_loc in ("shrine", "bakery", "glade"))
        if came_to_ritual:
            gain += role_weights.get(c.layer2_role, 4)
            attendees += 1

    if gain > 0:
        state.ritual_progress = min(state.ritual_max, state.ritual_progress + gain)
        logs.append(f"Ночью в лесной стороне замечено свечение (участников сходки: {attendees}). Ритуал продвинулся (+{gain}%).")
    else:
        logs.append("Ночью лесное капище пустовало — обряд не продвинулся ни на процент.")

    # 2. Ночные свидетели (видят только проходящих мимо их дома <= 3 домов, главы беспалевны)
    new_sightings: List[Sighting] = []
    for half in (1, 2):
        walkers: List[Character] = []
        for c in living:
            char_sched = schedules.get(c.char_id, {})
            _, loc_t, _ = char_sched.get(half, (0, "home", ""))
            if loc_t not in ("home", "kpz", "dead") and not c.is_faction_leader:
                walkers.append(c)

        for walker in walkers:
            walker_sched = schedules.get(walker.char_id, {})
            w_ray, _, _ = walker_sched.get(half, (0, "home", ""))
            dir_str = _dir_label(w_ray)

            for observer in living:
                if observer.char_id == walker.char_id or observer.in_kpz:
                    continue

                house_dist = abs(observer.house_index - walker.house_index)
                if house_dist > 3 and observer.house_ray != w_ray:
                    continue

                intel_bonus = 0.18 if observer.layer1_faction == "intelligentsia" else 0.0
                chance = 0.25 + observer.intelligence * 0.04 + intel_bonus
                if random.random() < chance:
                    seen_place = f"проходил мимо дома ({observer.house_label}) {dir_str}"
                    s = Sighting(
                        witness_id=observer.char_id,
                        target_id=walker.char_id,
                        day=state.day,
                        half=half,
                        ray=w_ray,
                        location_label=seen_place,
                    )
                    new_sightings.append(s)

    for s in new_sightings:
        witness = state.characters.get(s.witness_id)
        if not witness:
            continue
        for ally in living:
            if ally.char_id == s.target_id:
                continue
            same_l1 = (witness.layer1_faction != "civilian" and witness.layer1_faction == ally.layer1_faction)
            same_cult = (witness.layer2_faction == "cult" and ally.layer2_faction == "cult")
            if ally.char_id == witness.char_id or same_l1 or same_cult:
                ally.known_sightings.append(s)
    # 3. Действия двух следователей (слежка, обыски со взломом/ключом, перестрелки)
    for agent in state.detectives.values():
        if not agent.alive:
            continue
        for half in (1, 2):
            order = agent.orders.get(half)
            if not order or not order.get("target_id"):
                continue
            target = state.characters.get(order["target_id"])
            if not target or not target.alive or target.exiled:
                continue

            target_sched = schedules.get(target.char_id, {})
            t_ray, t_loc, t_label = target_sched.get(half, (target.house_ray, "home", f"Дома ({target.house_label})"))
            dir_str = _dir_label(t_ray)

            if order["action"] == "tail":
                if t_loc == "kpz":
                    logs.append(f"{agent.name} ({half} пол.): {target.name} просидел в КПЗ.")
                else:
                    fact = StatementFact(
                        fact_id=f"det_{agent.agent_id}_{target.char_id}_d{state.day}_h{half}",
                        speaker_id=agent.agent_id,
                        subject_id=target.char_id,
                        day=state.day,
                        half=half,
                        ray=t_ray,
                        location_type=t_loc,
                        summary=f"[{agent.name}] Зафиксировал ({dir_str}): {target.name} — {t_label}",
                    )
                    state.facts.append(fact)
                    logs.append(f"{agent.name} ({half} пол.): проследил за {target.name} ({dir_str}) — {t_label}.")

                    if t_loc in ("shrine", "bakery", "glade"):
                        clue_id = f"tail_cult_{target.char_id}_d{state.day}_h{half}"
                        if clue_id not in state.clues:
                            state.clues[clue_id] = Clue(
                                clue_id=clue_id,
                                target_id=target.char_id,
                                category="explicit_cult",
                                title=f"Рапорт слежки: {target.name} ({t_label})",
                                description=f"{agent.name} зафиксировал визит на точку культа в {half}-ю пол. ночи.",
                                discovered_by_player=True,
                            )
                            logs.append(f"УЛИКА! {agent.name} задокументировал участие {target.name} в ритуале!")

                    notice_chance = 0.25 + target.intelligence * 0.04
                    if agent.agent_id == "rookie":
                        notice_chance *= 0.55

                    if random.random() < notice_chance:
                        target.player_relation = clamp(target.player_relation - 25)
                        logs.append(f"{target.name} заметил слежку ({agent.name}) и озлобился!")

                        if target.layer2_faction == "cult" and order.get("lethal"):
                            if agent.agent_id == "veteran" and random.random() < 0.75:
                                target.alive = False
                                logs.append(f"ПЕРЕСТРЕЛКА! {agent.name} застрелил {target.name} прямо на точке культа!")
                            else:
                                agent.alive = False
                                logs.append(f"ТРАГЕДИЯ! Культисты застрелили следователя ({agent.name})!")

            elif order["action"] == "search":
                is_empty = (t_loc != "home")
                silent = target.has_key and is_empty

                if not silent:
                    target.player_relation = clamp(target.player_relation - 30)
                    shift_faction_relation(state, target.layer1_faction, -8)
                    state.village_anger = min(100, state.village_anger + 7)
                    logs.append(f"Громкий обыск без ключа в избе ({target.name}): хозяин в ярости!")

                found_any = False
                for cl in target.home_clues:
                    if not cl.discovered_by_player:
                        cl.discovered_by_player = True
                        found_any = True
                        logs.append(f"{agent.name} нашёл в избе ({target.name}) улику: «{cl.title}»!")
                if not found_any:
                    logs.append(f"{agent.name} обыскал избу ({target.name}), но ничего нового не нашёл.")

        agent.orders.clear()

    # 4. Действие Гения Культа (подброс ложной улики мирному жителю)
    # 4. Действие Гения Культа (подброс ложной улики мирному жителю)
    active_cultists = [c for c in living if c.layer2_faction == "cult" and not c.in_kpz]
    genius = next((c for c in active_cultists if c.layer2_role == "Глава Культа"), None)

    if genius and random.random() < 0.65:
        innocents = [c for c in living if c.layer2_faction == "peaceful" and not c.in_kpz]
        if innocents:
            victim = random.choice(innocents)
            fake_id = f"planted_{victim.char_id}_d{state.day}"
            fake_clue = Clue(
                clue_id=fake_id,
                target_id=victim.char_id,
                category="explicit_cult",
                title=f"Обрядовый рушник и печать Первого Хлеба ({victim.name})",
                description=f"Найдено в дровянике ({victim.house_label}).",
                discovered_by_player=False,
                is_planted=True,
            )
            victim.home_clues.append(fake_clue)
            state.clues[fake_id] = fake_clue

    # 5. Освобождение из КПЗ и генерация утренней анонимной записки
    for c in state.characters.values():
        if c.in_kpz:
            c.in_kpz = False
            logs.append(f"{c.name} выпущен из КПЗ наутро.")

    state.active_note = None
    factions = ["moonshiners", "intelligentsia", "cult"]
    sender = random.choice(factions)
    targets = [c for c in living if c.layer1_faction != sender and c.layer2_faction != sender]
    if targets:
        t_char = random.choice(targets)
        act_type = random.choice(["arrest_kpz", "search_home"])
        state.active_note = AnonymousNote(
            sender_faction=sender,
            target_id=t_char.char_id,
            action_type=act_type,
            text=f"Анонимная записка: «Убери с дороги {t_char.name} завтра — брось в КПЗ или обыщи избу. Мы в долгу не останемся».",
        )

    state.day += 1
    state.calls_left_today = 6
    state.revolver_drawn = False
    state.hayloft_visited_tonight = False
    state.phase = "morning_report"
    state.night_log = logs
    return logs
