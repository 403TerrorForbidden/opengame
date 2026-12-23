import random

from core.content.dialogues import CULT_TRAIT_CATALOG, GROMOV_CHAPTERS
from core.content.roster_db import ROSTER_BLUEPRINTS

from ..gender import gender_form
from ..models.entities import Character, DetectiveAgent, GameState, Sighting, StatementFact
from ..night_sim import generate_daily_incidents

_MOON_ROLES = ["Перевозчик", "Травник-варщик", "Сбытчик", "Связной", "Сторож"]
_INTEL_ROLES = ["Связной кружка", "Хранитель книг", "Лекарь кружка", "Архивист", "Читатель"]


def _assign_house_locations(chars: dict[str, Character], map_objects: list[dict]) -> None:
    houses = [o for o in map_objects if o.get("type") == "house"]
    for idx, ch in enumerate(chars.values()):
        ch.house_index = idx + 1
        if idx < len(houses):
            h = houses[idx]
            ch.house_ray = int(h.get("ray", (idx % 3) + 1))
            ch.house_label = str(h.get("label", f"Изба №{idx + 1}"))
            ch.house_x = float(h.get("x", 240 + (idx % 4) * 200))
            ch.house_y = float(h.get("y", 200 + (idx // 4) * 160))
        else:
            ch.house_ray = (idx % 3) + 1
            ch.house_label = f"Изба №{idx + 1}"
            ch.house_x = 240.0 + (idx % 4) * 200.0
            ch.house_y = 200.0 + (idx // 4) * 160.0


def _roll_psychotypes(chars: dict[str, Character]) -> None:
    for ch in chars.values():
        ch.bravery = random.randint(*ch.bravery_range)
        ch.resilience = random.randint(*ch.resilience_range)
        ch.intelligence = random.randint(*ch.intel_range)
        ch.greed = random.randint(*ch.greed_range)
        ch.flirtability = random.randint(*ch.flirt_range)
        ch.strength = random.randint(*ch.strength_range)
        ch.is_faction_leader = False


def _moon_fit(c: Character) -> float:
    base = c.greed * 1.45 + c.resilience * 0.95 + c.strength * 0.8 - c.intelligence * 0.25 + 3.5
    if c.char_id == "chairman":
        base *= 0.65
    return max(0.8, base)


def _intel_fit(c: Character) -> float:
    base = c.intelligence * 1.65 + (10 - c.greed) * 0.55 + c.resilience * 0.45 + 3.5
    if c.char_id == "chairman":
        base *= 0.65
    return max(0.8, base)


def _civ_fit(c: Character) -> float:
    base = 14.0 + c.bravery * 0.35 + (10 - abs(c.greed - 5)) * 0.4
    if c.char_id == "chairman":
        base += 8.0
    return max(1.0, base)


def _cult_leader_fit(c: Character) -> float:
    base = c.intelligence * 1.9 + c.resilience * 1.2 + c.bravery * 0.6 + 1.5
    if c.char_id == "chairman":
        base *= 0.72
    return max(1.0, base)


def _cult_brother_fit(c: Character) -> float:
    base = 9.0 - abs(c.intelligence - 5.5) * 1.2 + c.resilience * 0.5 + 1.5
    if c.char_id == "chairman":
        base *= 0.72
    return max(1.0, base)


def _cult_junior_fit(c: Character) -> float:
    base = (10 - c.intelligence) * 1.5 + c.resilience * 0.7 + (10 - c.bravery) * 0.3 + 1.5
    if c.char_id == "chairman":
        base *= 0.72
    return max(1.0, base)


def _psycho_fit(c: Character) -> float:
    base = c.bravery * 1.4 + c.strength * 1.35 + (10 - c.resilience) * 0.45 + 2.0
    if c.char_id == "chairman":
        base *= 0.65
    return max(1.0, base)


def _weighted_pick(pool: list[Character], weight_fn, exclude: set) -> Character | None:
    avail = [c for c in pool if c.char_id not in exclude]
    if not avail:
        return None
    weights = [max(0.5, weight_fn(c)) for c in avail]
    total = sum(weights)
    r = random.random() * total
    acc = 0.0
    for c, w in zip(avail, weights):
        acc += w
        if acc >= r:
            return c
    return avail[-1]


def _assign_layer1_factions(chars: dict[str, Character]) -> None:
    """Стат-взвешенная вероятностная рандомизация layer1 для всех 11 жителей (включая председателя)."""
    candidates = list(chars.values())
    used: set[str] = set()

    moon_leader = _weighted_pick(candidates, _moon_fit, used)
    if moon_leader:
        used.add(moon_leader.char_id)
        moon_leader.layer1_faction = "moonshiners"
        moon_leader.layer1_role = "Глава самогонщиков"
        moon_leader.is_faction_leader = True

    intel_leader = _weighted_pick(candidates, _intel_fit, used)
    if intel_leader:
        used.add(intel_leader.char_id)
        intel_leader.layer1_faction = "intelligentsia"
        intel_leader.layer1_role = "Глава кружка"
        intel_leader.is_faction_leader = True

    for c in candidates:
        if c.char_id in used:
            continue
        mw = _moon_fit(c)
        iw = _intel_fit(c)
        cw = _civ_fit(c)
        total = cw + mw + iw
        roll = random.random() * total
        if roll < cw:
            c.layer1_faction = "civilian"
            c.layer1_role = "Глава поселения" if c.char_id == "chairman" else c.profession
        elif roll < cw + mw:
            c.layer1_faction = "moonshiners"
            c.layer1_role = random.choice(_MOON_ROLES)
        else:
            c.layer1_faction = "intelligentsia"
            c.layer1_role = random.choice(_INTEL_ROLES)


def _assign_layer2_roles(chars: dict[str, Character]) -> None:
    """
    Стат-взвешенное назначение 3 культистов и Психа (50%).

    Сценарная гарантия иерархии разума культа: Глава — гений,
    Брат Колобок — средний, Младший брат — глупый. Личность каждого
    выпадает процедурно по traits, статы после отбора нормируются к роли.
    """
    candidates = list(chars.values())
    used: set[str] = set()

    leader = _weighted_pick(candidates, _cult_leader_fit, used)
    assert leader is not None
    used.add(leader.char_id)
    leader.layer2_faction = "cult"
    leader.layer2_role = "Глава Культа"
    leader.is_faction_leader = True
    leader.intelligence = min(10, max(9, leader.intelligence))
    leader.resilience = min(10, max(7, leader.resilience))
    leader.bravery = min(10, max(6, leader.bravery))

    brother = _weighted_pick(candidates, _cult_brother_fit, used)
    assert brother is not None
    used.add(brother.char_id)
    brother.layer2_faction = "cult"
    brother.layer2_role = "Брат Колобок"
    brother.intelligence = max(4, min(7, brother.intelligence))
    brother.resilience = min(10, max(brother.resilience, 5))

    junior = _weighted_pick(candidates, _cult_junior_fit, used)
    assert junior is not None
    used.add(junior.char_id)
    junior.layer2_faction = "cult"
    junior.layer2_role = "Младший брат"
    junior.intelligence = min(3, junior.intelligence)
    junior.bravery = min(10, max(2, junior.bravery))

    if random.random() < 0.50:
        psycho = _weighted_pick(candidates, _psycho_fit, used)
        if psycho:
            used.add(psycho.char_id)
            psycho.layer2_faction = "psycho"
            psycho.layer2_role = "Псих-одиночка"
            psycho.bravery = min(10, psycho.bravery + 1)
            psycho.strength = min(10, psycho.strength + 1)

    for ch in candidates:
        if ch.char_id in used:
            continue
        ch.layer2_faction = "peaceful"
        ch.layer2_role = "Мирный житель"


def _assign_observable_traits(chars: dict[str, Character]) -> None:
    """Назначает 3 отличительные приметы культистам и 2 ложных бытовых приметы мирным жителям."""
    all_traits = list(CULT_TRAIT_CATALOG.keys())
    random.shuffle(all_traits)
    cultists = [c for c in chars.values() if c.layer2_faction == "cult"]
    for c in cultists:
        chosen = next(
            (t for t in all_traits if CULT_TRAIT_CATALOG[t]["specialist"] != c.char_id),
            all_traits[0],
        )
        all_traits.remove(chosen)
        c.cult_trait = chosen

    peaceful = [c for c in chars.values() if c.layer2_faction == "peaceful"]
    random.shuffle(peaceful)
    for decoy, t_code in zip(peaceful[:2], all_traits):
        decoy.false_lead_trait = t_code


def _assign_social_ties(chars: dict[str, Character]) -> None:
    """Формирует плотную сеть родственных/дружеских и враждебных связей, усложняющую слепое прикрытие."""
    females = [c for c in chars.values() if c.gender == "F"]
    males = [c for c in chars.values() if c.gender == "M"]
    random.shuffle(females)
    random.shuffle(males)

    paired_love: set[str] = set()
    if females and males:
        fl = females.pop(0)
        ml = males.pop(0)
        fl.love_id = ml.char_id
        ml.love_id = fl.char_id
        paired_love.add(fl.char_id)
        paired_love.add(ml.char_id)

    def _link_friends(a: Character, b: Character) -> None:
        if a.char_id == b.char_id or b.char_id == a.love_id or b.char_id in a.enemy_ids:
            return
        if b.char_id not in a.friend_ids:
            a.friend_ids.append(b.char_id)
        if a.char_id not in b.friend_ids:
            b.friend_ids.append(a.char_id)

    def _link_enemies(a: Character, b: Character) -> None:
        if a.char_id == b.char_id or b.char_id == a.love_id or b.char_id in a.friend_ids:
            return
        if b.char_id not in a.enemy_ids:
            a.enemy_ids.append(b.char_id)
        if a.char_id not in b.enemy_ids:
            b.enemy_ids.append(a.char_id)

    free_fr = [c for c in chars.values() if c.char_id not in paired_love]
    random.shuffle(free_fr)
    if len(free_fr) >= 4:
        _link_friends(free_fr[0], free_fr[1])
        _link_friends(free_fr[2], free_fr[3])
        if len(free_fr) >= 6:
            _link_friends(free_fr[4], free_fr[5])
    elif len(free_fr) >= 2:
        _link_friends(free_fr[0], free_fr[1])

    pool_en = list(chars.values())
    random.shuffle(pool_en)
    enemy_pairs = 0
    used_en: set[str] = set()
    for a in pool_en:
        if a.char_id in used_en:
            continue
        for b in pool_en:
            if (
                b.char_id != a.char_id
                and b.char_id not in used_en
                and b.char_id != a.love_id
                and b.char_id not in a.friend_ids
            ):
                _link_enemies(a, b)
                used_en.add(a.char_id)
                used_en.add(b.char_id)
                enemy_pairs += 1
                break
        if enemy_pairs >= 2:
            break


def _seed_zero_night(state: GameState) -> None:
    dir_map = {1: "на запад", 2: "на север", 3: "на восток"}
    cult_walkers = [
        c
        for c in state.characters.values()
        if c.layer2_faction == "cult" and c.layer2_role != "Глава Культа"
    ]
    observers = [c for c in state.characters.values() if c.layer2_faction == "peaceful"]

    if cult_walkers and observers:
        w = random.choice(cult_walkers)
        obs = random.choice(observers)
        d_str = dir_map.get(w.house_ray, "в сторону леса")
        sight = Sighting(
            witness_id=obs.char_id,
            target_id=w.char_id,
            day=0,
            half=2,
            ray=w.house_ray,
            location_label=(
                f"{gender_form(w, 'проходил', 'проходила')} мимо двора "
                f"({obs.house_label}) {d_str}"
            ),
        )
        obs.known_sightings.append(sight)
        state.facts.append(
            StatementFact(
                fact_id=f"zero_note_{w.char_id}",
                speaker_id="prev_officer",
                subject_id=w.char_id,
                day=0,
                half=2,
                ray=w.house_ray,
                location_type="sighting",
                summary=(
                    f"[Запись л-та Громова] В ночь пропажи {w.name} "
                    f"{gender_form(w, 'замечен', 'замечена')} {d_str} от {obs.house_label}"
                ),
            )
        )

    ch1 = GROMOV_CHAPTERS[1]
    state.gromov_chapter = 1
    state.gromov_notes = [f"{ch1['title']}: {ch1['note']}"]

    state.night_log = [
        "Участковый лейтенант Пётр Громов не вернулся с ночного обхода лесной просеки.",
        "На столе остался обрывок его рапорта о пропаже семенного зерна и странных сходах в лесу.",
        "Жители напуганы и сторонятся чужих глаз — открывайте окошко и начинайте опрос.",
    ]
    generate_daily_incidents(state)


def create_new_game(map_objects: list[dict] | None = None) -> GameState:
    state = GameState()
    state.cult_site_index = random.randint(0, 2)
    for bp in ROSTER_BLUEPRINTS:
        ch = Character(
            char_id=bp["char_id"],
            name=bp["name"],
            gender=bp["gender"],
            profession=bp["profession"],
            layer1_faction=bp["layer1_faction"],
            layer1_role=bp["layer1_role"],
            bio=bp["bio"],
            secret=bp["secret"],
            home_locative=bp["home_locative"],
            bravery_range=bp["bravery"],
            resilience_range=bp["resilience"],
            intel_range=bp["intel"],
            greed_range=bp["greed"],
            flirt_range=bp["flirt"],
            strength_range=bp["strength"],
            can_verify_clues=bp.get("can_verify_clues", False),
            verify_domain=bp.get("verify_domain", ""),
            home_clue_kind=bp.get("home_clue_kind", "book"),
        )
        state.characters[ch.char_id] = ch

    _assign_house_locations(state.characters, map_objects or [])
    _roll_psychotypes(state.characters)
    _assign_layer1_factions(state.characters)
    _assign_layer2_roles(state.characters)
    _assign_observable_traits(state.characters)
    _assign_social_ties(state.characters)

    for ch in state.characters.values():
        home_clue = ch.generate_home_clue()
        ch.home_clues.append(home_clue)
        state.clues[home_clue.clue_id] = home_clue

    state.detectives["veteran"] = DetectiveAgent(
        agent_id="veteran",
        name="Оперуполномоченный Илья (Ветеран)",
        experience=8,
        stealth=4,
        combat=9,
    )
    state.detectives["rookie"] = DetectiveAgent(
        agent_id="rookie", name="Стажёр Костя (Новичок)", experience=3, stealth=8, combat=3
    )
    from ..night.story_director import seed_story_leads

    seed_story_leads(state)
    _seed_zero_night(state)
    return state