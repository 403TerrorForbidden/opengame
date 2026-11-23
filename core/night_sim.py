import math
import random
from typing import Dict, List, Tuple
from core.entities import AnonymousNote, Character, Clue, GameState, Sighting, StatementFact, WindowIncident
from core.rules import clamp, get_living_residents, get_ritual_stage_info, mark_faction_quarrel, shift_faction_relation
from data.dialogue_db import GROMOV_CHAPTERS, PLANTED_CLUE_DETAILS

DIRECTION_NAMES: Dict[int, str] = {
    1: "на запад",
    2: "на север",
    3: "на восток",
}

CULT_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "shrine", "Капище в чаще на западе"),
    (2, "bakery", "Потайная печь на просеке на севере"),
    (3, "glade", "Сгоревшая мельница у болота на востоке"),
]

MOONSHINE_LOCATIONS: List[Tuple[int, str, str]] = [
    (1, "barn", "Старый амбар на западе"),
    (2, "cellar", "Погреб у фермы на севере"),
    (3, "shed", "Заброшенный сарай на востоке"),
]

INTEL_SPECIAL_LOC: Tuple[int, str, str] = (3, "archive", "Читальный зал архива на востоке")


def _dir_label(ray: int) -> str:
    return DIRECTION_NAMES.get(ray, "по улице")


def generate_daily_incidents(state: GameState) -> List[WindowIncident]:
    """Генерирует 1-2 входящие жалобы/заявления у окошка на текущую смену."""
    state.daily_incidents.clear()
    living = [c for c in get_living_residents(state) if not c.in_kpz]
    if len(living) < 3:
        return []

    incidents: List[WindowIncident] = []
    used_visitors: set[str] = set()

    # 1. Если у кого-то из живых есть враг — возможен навет или конфликт на почве личной неприязни
    enemy_pair = next(
        ((c, state.characters[c.enemy_ids[0]]) for c in living if c.enemy_ids and c.enemy_ids[0] in state.characters and state.characters[c.enemy_ids[0]].alive and not state.characters[c.enemy_ids[0]].exiled),
        None,
    )
    if enemy_pair:
        vis, subj = enemy_pair
        used_visitors.add(vis.char_id)
        incidents.append(
            WindowIncident(
                incident_id=f"inc_d{state.day}_{vis.char_id}",
                visitor_id=vis.char_id,
                subject_id=subj.char_id,
                kind="enemy_accusation",
                title="Заявление о подозрительном поведении",
                text=(
                    f"Товарищ уполномоченный, примите устное заявление! «{subj.name}» вчера в сумерках "
                    f"крутился у лесной тропы с мешком — проверьте его избу, пока не поздно!"
                ),
                accept_label=f"Занести в журнал (на {subj.name})",
                reject_label="Отклонить навет как голословный",
            )
        )

    # 2. Бытовая жалоба / спор о пропаже припасов или шуме ночью
    pool = [c for c in living if c.char_id not in used_visitors]
    if len(pool) >= 2:
        vis = random.choice(pool)
        subj = random.choice([c for c in living if c.char_id != vis.char_id])
        kind = random.choice(["theft_report", "noise_complaint", "fuel_dispute"])
        if kind == "theft_report":
            txt = (
                f"У меня из сеней пропали две пачки свечей и моток шпагата! Я на «{subj.name}» не тычу пальцем, "
                f"но именно он(а) вчера крутился(ась) рядом. Выдадите ордер на проверку или спишете в архив?"
            )
            acc = f"Оформить сигнал на {subj.name}"
            rej = "Списать как бытовую пропажу"
            title = "Заявление о мелкой краже"
        elif kind == "noise_complaint":
            txt = (
                f"Всю ночь за сараями скрипела телега и мелькал фонарь. Люди шепчутся про просеку. "
                f"Если пошлёте наряд, я дам вам запасной ключ от своей кладовой для осмотра."
            )
            acc = "Принять сигнал и пообещать ночной обход"
            rej = "Не раздувать панику"
            title = "Сигнал о ночном шуме"
        else:
            txt = (
                f"Склад пустеет, солярки в обрез, а «{subj.name}» таскает что-то ночами мимо конторы! "
                f"Помогите выбить канистру — или разберитесь с этим дельцом сами."
            )
            acc = "Взять под расписку в работу"
            rej = "Отказать — не дело милиции"
            title = "Спор о совхозном имуществе"

        incidents.append(
            WindowIncident(
                incident_id=f"inc2_d{state.day}_{vis.char_id}",
                visitor_id=vis.char_id,
                subject_id=subj.char_id,
                kind=kind,
                title=title,
                text=txt,
                accept_label=acc,
                reject_label=rej,
            )
        )

    state.daily_incidents = incidents
    return incidents


def _build_night_schedules(state: GameState) -> Dict[str, Dict[int, Tuple[int, str, str]]]:
    schedules: Dict[str, Dict[int, Tuple[int, str, str]]] = {}
    living = get_living_residents(state)

    cultists = [c for c in living if c.layer2_faction == "cult" and not c.in_kpz]
    site_idx = max(0, min(len(CULT_LOCATIONS) - 1, getattr(state, "cult_site_index", 1)))
    cult_spot = CULT_LOCATIONS[site_idx]
    moon_spot = random.choice(MOONSHINE_LOCATIONS)

    intel_members = [c for c in living if c.layer1_faction == "intelligentsia" and not c.in_kpz]
    intel_host = random.choice(intel_members) if intel_members else None

    for c in state.characters.values():
        if not c.alive or c.exiled:
            sched = {1: (0, "dead", "Выбыл"), 2: (0, "dead", "Выбыл")}
            schedules[c.char_id] = sched
            c.last_night_schedule = sched
            continue
        if c.in_kpz:
            sched = {1: (0, "kpz", "В КПЗ"), 2: (0, "kpz", "В КПЗ")}
            schedules[c.char_id] = sched
            c.last_night_schedule = sched
            continue

        h1: Tuple[int, str, str] = (c.house_ray, "home", f"Дома ({c.home_locative})")
        h2: Tuple[int, str, str] = (c.house_ray, "home", f"Дома ({c.home_locative})")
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
                    f"По своим делам на окраине ({_dir_label(c.house_ray)})",
                )

        if destination is not None:
            if out_half == 1:
                h1 = destination
            else:
                h2 = destination

        sched = {1: h1, 2: h2}
        schedules[c.char_id] = sched
        c.last_night_schedule = sched

    return schedules


def _advance_gromov_story(state: GameState, logs: List[str]) -> None:
    target_ch = 1
    if state.day >= 1 and (len([cl for cl in state.clues.values() if cl.discovered_by_player]) >= 2 or state.day >= 2):
        target_ch = 2
    if state.day >= 2 and (state.ritual_progress >= 35 or state.day >= 3):
        target_ch = 3
    if state.ritual_progress >= 65 or len(state.proven_cult_ids) >= 2:
        target_ch = 4

    while state.gromov_chapter < target_ch and (state.gromov_chapter + 1) in GROMOV_CHAPTERS:
        state.gromov_chapter += 1
        ch_data = GROMOV_CHAPTERS[state.gromov_chapter]
        entry = f"{ch_data['title']}: {ch_data['note']}"
        state.gromov_notes.append(entry)
        logs.append(f"НОВОЕ ПО ДЕЛУ ГРОМОВА: {ch_data['title']}")


def resolve_night_phase(state: GameState) -> List[str]:
    """Ночная симуляция без 5-дневного лимита: прогресс ритуала (10/6/4 + отчаяние), гео-свидетели, детективы, записка и утренние заявления."""
    logs: List[str] = []
    state.last_night_findings.clear()
    schedules = _build_night_schedules(state)
    living = get_living_residents(state)

    prev_stage, _ = get_ritual_stage_info(state.ritual_progress)

    role_weights: Dict[str, int] = {
        "Глава Культа": 10,
        "Брат Колобок": 6,
        "Младший брат": 4,
    }
    active_cult_walkers = []
    gain = 0
    for c in living:
        if c.layer2_faction != "cult" or c.in_kpz:
            continue
        char_sched = schedules.get(c.char_id, {})
        _, h1_loc, _ = char_sched.get(1, (0, "home", ""))
        _, h2_loc, _ = char_sched.get(2, (0, "home", ""))
        if (h1_loc in ("shrine", "bakery", "glade")) or (h2_loc in ("shrine", "bakery", "glade")):
            active_cult_walkers.append(c)
            gain += role_weights.get(c.layer2_role, 4)

    desperation_mode = False
    if len(active_cult_walkers) == 1 and state.ritual_progress >= 70:
        gain = max(gain, 12)
        desperation_mode = True

    if gain > 0:
        state.ritual_progress = min(state.ritual_max, state.ritual_progress + gain)
        logs.append(
            f"Ночью над тайгой замечен дым и отсвет огня (участников сходки: {len(active_cult_walkers)}). "
            f"Обряд продвинулся (+{gain}%)."
        )
        if desperation_mode:
            logs.append("Оставшийся сектант действует в отчаянии и спешке — замечено яркое зарево!")
    else:
        logs.append("Ночью лесное капище пустовало — обряд не продвинулся ни на процент.")

    new_stage, new_stage_name = get_ritual_stage_info(state.ritual_progress)
    if new_stage > prev_stage:
        logs.append(f"ТРЕВОГА В СЕЛЕ! Наступил новый этап обряда: «{new_stage_name}».")

    # 2. Ночные свидетели по координатам карты и лучу
    new_sightings: List[Sighting] = []
    for half in (1, 2):
        walkers: List[Character] = []
        for c in living:
            _, loc_t, _ = schedules.get(c.char_id, {}).get(half, (0, "home", ""))
            if loc_t not in ("home", "kpz", "dead"):
                if not c.is_faction_leader or desperation_mode:
                    walkers.append(c)

        for walker in walkers:
            w_ray, w_loc_type, _ = schedules.get(walker.char_id, {}).get(half, (0, "home", ""))
            dir_str = _dir_label(w_ray)

            for observer in living:
                if observer.char_id == walker.char_id or observer.in_kpz:
                    continue

                dist = math.hypot(observer.house_x - walker.house_x, observer.house_y - walker.house_y)
                if dist > 280.0 and observer.house_ray != w_ray:
                    continue

                intel_bonus = 0.14 if observer.layer1_faction == "intelligentsia" else 0.0
                desp_bonus = 0.25 if (desperation_mode and walker.layer2_faction == "cult") else 0.0
                chance = 0.22 + observer.intelligence * 0.035 + intel_bonus + desp_bonus
                if random.random() < chance:
                    if w_loc_type in ("shrine", "bakery", "glade") and (observer.intelligence >= 5 or random.random() < 0.65):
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
                        seen_place = f"мелькнул(а) в темноте мимо двора ({observer.house_label}) {dir_str}"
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

    for s in new_sightings:
        witness = state.characters.get(s.witness_id)
        if not witness:
            continue
        witness.known_sightings.append(s)
        for peer_id in ([witness.love_id] if witness.love_id else []) + list(witness.friend_ids):
            peer = state.characters.get(peer_id)
            if peer and peer.alive and not peer.exiled and peer.char_id != s.target_id:
                peer.known_sightings.append(s)

    # 3. Действия двух следователей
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

            t_ray, t_loc, t_label = schedules.get(target.char_id, {}).get(
                half, (target.house_ray, "home", f"Дома ({target.home_locative})")
            )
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
                            clue_title = f"Рапорт слежки: {target.name} ({t_label})"
                            state.clues[clue_id] = Clue(
                                clue_id=clue_id,
                                target_id=target.char_id,
                                category="explicit_cult",
                                title=clue_title,
                                description=f"{agent.name} зафиксировал визит на точку культа в {half}-ю пол. ночи.",
                                inspect_detail="Официальный рапорт оперативника с координатами сектора и временем.",
                                discovered_by_player=True,
                            )
                            state.proven_cult_ids.add(target.char_id)
                            state.known_cult_site_ray = t_ray
                            finding = f"{agent.name} засёк на точке культа ({target.name}): «{clue_title}»"
                            state.last_night_findings.append(finding)
                            logs.append(f"ЖЕЛЕЗНАЯ УЛИКА! {agent.name} задокументировал участие {target.name} в обряде!")

                    notice_chance = 0.22 + target.intelligence * 0.035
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
                                logs.append(f"ТРАГЕДИЯ! Сектанты застрелили следователя ({agent.name}) в темноте!")

            elif order["action"] == "search":
                is_empty = (t_loc != "home")
                silent = target.has_key and is_empty

                if not silent:
                    target.player_relation = clamp(target.player_relation - 30)
                    shift_faction_relation(state, target.layer1_faction, -8)
                    mark_faction_quarrel(state, target, severity=2)
                    state.village_anger = min(100, state.village_anger + 7)
                    logs.append(f"Громкий обыск без ключа в доме ({target.name}): хозяин в ярости!")

                found_any = False
                for cl in target.home_clues:
                    if not cl.discovered_by_player:
                        cl.discovered_by_player = True
                        found_any = True
                        finding = f"{agent.name} нашёл при обыске ({target.name}): «{cl.title}»"
                        state.last_night_findings.append(finding)
                        logs.append(f"НАЙДЕНА УЛИКА! {agent.name} нашёл при обыске ({target.name}) улику: «{cl.title}»!")
                if not found_any:
                    logs.append(f"{agent.name} обыскал дом ({target.name}), но ничего нового не нашёл.")

        agent.orders.clear()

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
        1 for c in state.characters.values()
        if c.layer2_faction == "cult" and (not c.alive or c.exiled)
    )
    if active_cultists and eliminated_cult > 0 and state.known_cult_site_ray == CULT_LOCATIONS[state.cult_site_index][0]:
        other_indices = [i for i in range(len(CULT_LOCATIONS)) if i != state.cult_site_index]
        if other_indices:
            state.cult_site_index = random.choice(other_indices)
            state.known_cult_site_ray = 0
            logs.append("ТРЕВОГА: Уцелевшие сектанты бросили прежнюю печь и перенесли место сходок в другой сектор!")

    if active_cultists:
        witnesses_at_risk = [
            c for c in living
            if c.layer2_faction != "cult" and not c.in_kpz and not c.intimidated_by_cult
            and (
                any(
                    state.characters.get(s.target_id) and state.characters[s.target_id].layer2_faction == "cult"
                    for s in c.known_sightings
                )
                or c.player_relation >= 30
            )
        ]
        if witnesses_at_risk and random.random() < 0.65:
            scared = random.choice(witnesses_at_risk)
            scared.intimidated_by_cult = True
            logs.append(f"УГРОЗЫ В НОЧИ: Кто-то подбросил уголь под крыльцо {scared.name} — свидетель напуган.")

    # 5. Освобождение из КПЗ и генерация утренней анонимной записки + дневных заявлений
    for c in state.characters.values():
        if c.in_kpz:
            c.in_kpz = False
            logs.append(f"{c.name} выпущен(а) из КПЗ наутро.")

    state.active_note = None
    factions = ["moonshiners", "intelligentsia", "cult"]
    sender = random.choice(factions)
    targets = [c for c in living if c.layer1_faction != sender and c.layer2_faction != sender]
    if targets:
        t_char = random.choice(targets)
        act_type = random.choice(["arrest_kpz", "search_home"])
        action_hint = "посади в КПЗ до конца сегодняшней смены" if act_type == "arrest_kpz" else "обыщи его(её) избу сегодня ночью"
        state.active_note = AnonymousNote(
            sender_faction=sender,
            target_id=t_char.char_id,
            action_type=act_type,
            text=f"Анонимная записка под дверью: «Убери с дороги {t_char.name} — {action_hint}. Мы в долгу не останемся».",
        )

    state.day += 1
    state.calls_left_today = 6
    state.revolver_drawn = False
    state.hayloft_visited_tonight = False
    state.ammo_bought_tonight = False
    state.council_feedback = ""
    generate_daily_incidents(state)
    _advance_gromov_story(state, logs)
    state.phase = "morning_report"
    state.night_log = logs
    return logs
