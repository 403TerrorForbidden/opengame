import random
from typing import Dict, List
from core.entities import Character, DetectiveAgent, GameState, ROSTER_BLUEPRINTS, Sighting, StatementFact
from core.rules import clamp


# ----------------------------------------------------------------------------
# Пул faction-специфичных ролей и секретов. Используется после рандомизации
# layer1 — чтобы bio и secret соответствовали выпавшей фракции.
# ----------------------------------------------------------------------------
_MOON_ROLES = ["Перевозчик", "Травник-варщик", "Громила клана", "Сбытчик", "Проводник"]
_INTEL_ROLES = ["Связной кружка", "Хранитель книг", "Лекарь кружка", "Эксперт-архивист", "Делопроизводитель"]

_MOON_SECRETS = [
    "Хранит в подполе общую кассу клана и долговые расписки.",
    "Сбывает первач в райцентр через проводников.",
    "Держит в сене фляги с двойным первачом.",
    "Знает все точки перегонки в округе и молчит.",
    "Подкупает кладовщика, чтобы списывать зерно на перегон.",
]
_INTEL_SECRETS = [
    "Выносит медицинский спирт из медпункта для посиделок.",
    "Хранит в переплёте книг поддельные документы.",
    "Проводит ночные опыты со спорыньёй в архиве.",
    "Ведёт подпольный кружок в старом читальном зале.",
    "Переписывает метрические книги, чтобы скрыть чужие грехи.",
]


def _assign_house_locations(chars: Dict[str, Character], map_objects: List[dict]) -> None:
    houses = [o for o in map_objects if o.get("type") == "house"]
    for idx, ch in enumerate(chars.values()):
        ch.house_index = idx + 1
        if idx < len(houses):
            h = houses[idx]
            ch.house_ray = int(h.get("ray", (idx % 3) + 1))
            ch.house_label = str(h.get("label", f"Изба №{idx + 1}"))
        else:
            ch.house_ray = (idx % 3) + 1
            ch.house_label = f"Изба №{idx + 1}"


def _roll_psychotypes(chars: Dict[str, Character]) -> None:
    """Разыгрывает психотип. is_faction_leader и layer1_role назначаются позже."""
    for ch in chars.values():
        ch.bravery = random.randint(*ch.bravery_range)
        ch.resilience = random.randint(*ch.resilience_range)
        ch.intelligence = random.randint(*ch.intel_range)
        ch.greed = random.randint(*ch.greed_range)
        ch.flirtability = random.randint(*ch.flirt_range)
        ch.strength = random.randint(*ch.strength_range)
        ch.is_faction_leader = False


# ----------------------------------------------------------------------------
# Layer 1 — взвешенная рандомизация. Председатель всегда гражданский.
# Главы двух кланов выбираются по «соответствию личности», остальные —
# с вероятностью 55% гражданские, иначе — в более подходящий клан.
# ----------------------------------------------------------------------------
def _moon_fit(c: Character) -> float:
    # Самогонщик: жадность, стойкость, сила; не слишком книжный.
    return c.greed * 1.5 + c.resilience * 1.0 + c.strength * 0.7 - c.intelligence * 0.3 + 4.0


def _intel_fit(c: Character) -> float:
    # Интеллигент: ум, не-жадность, стойкость.
    return c.intelligence * 1.7 + (10 - c.greed) * 0.6 + c.resilience * 0.4 + 4.0


def _weighted_pick(pool: List[Character], weight_fn, exclude: set) -> Character | None:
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


def _assign_layer1_factions(chars: Dict[str, Character]) -> None:
    """Взвешенная рандомизация layer1 с сохранением фиксированных ролей."""
    chairman = chars.get("chairman")
    if chairman:
        chairman.layer1_faction = "civilian"
        chairman.layer1_role = "Глава поселения"

    candidates = [c for c in chars.values() if c.char_id != "chairman"]

    used: set = set()

    moon_leader = _weighted_pick(candidates, _moon_fit, used)
    used.add(moon_leader.char_id)
    moon_leader.layer1_faction = "moonshiners"
    moon_leader.layer1_role = "Глава самогонщиков"
    moon_leader.is_faction_leader = True

    intel_leader = _weighted_pick(candidates, _intel_fit, used)
    used.add(intel_leader.char_id)
    intel_leader.layer1_faction = "intelligentsia"
    intel_leader.layer1_role = "Глава интеллигенции"
    intel_leader.is_faction_leader = True

    for c in candidates:
        if c.char_id in used:
            continue
        mw, iw = _moon_fit(c), _intel_fit(c)
        roll = random.random()
        if roll < 0.55:
            c.layer1_faction = "civilian"
            c.layer1_role = c.profession
        elif mw > iw:
            c.layer1_faction = "moonshiners"
            c.layer1_role = random.choice(_MOON_ROLES)
        else:
            c.layer1_faction = "intelligentsia"
            c.layer1_role = random.choice(_INTEL_ROLES)

    # Подгоняем секреты под выпавшую фракцию (кроме тех, кого позже сделают культистами).
    for c in candidates:
        if c.layer1_faction == "moonshiners":
            c.secret = random.choice(_MOON_SECRETS)
        elif c.layer1_faction == "intelligentsia":
            c.secret = random.choice(_INTEL_SECRETS)
        # civilian — оставляем оригинальный секрет.


# ----------------------------------------------------------------------------
# Layer 2 — культ. Пул кандидатов — все кроме председателя (он публичная фигура,
# которую нельзя сделать культистом без сюжетного конфликта).
# ----------------------------------------------------------------------------
def _assign_layer2_roles(chars: Dict[str, Character]) -> None:
    # Председатель не может быть культистом — слишком заметен.
    candidates = [cid for cid in chars.keys() if cid != "chairman"]
    random.shuffle(candidates)

    leader_id = candidates.pop(0)
    junior_id = candidates.pop(0)
    brother_id = candidates.pop(0)

    leader = chars[leader_id]
    leader.layer2_faction = "cult"
    leader.layer2_role = "Глава Культа"
    leader.is_faction_leader = True  # не снимаем — если он был лидером клана, остаётся тоже
    leader.intelligence = 10
    leader.resilience = 10
    leader.bravery = max(leader.bravery, 8)
    leader.secret = f"{leader.name} — тайный Верховный Пекарь Культа Колобка."

    junior = chars[junior_id]
    junior.layer2_faction = "cult"
    junior.layer2_role = "Младший брат"
    junior.secret = f"{junior.name} — Младший брат культа, носит хворост к тайной печи в лесу."

    brother = chars[brother_id]
    brother.layer2_faction = "cult"
    brother.layer2_role = "Брат Колобок"
    brother.secret = f"{brother.name} — Брат Колобок, готовит муку и закваску для обряда."

    psycho_id: str | None = None
    if random.random() < 0.50 and candidates:
        psycho_id = candidates.pop(0)
        psycho = chars[psycho_id]
        psycho.layer2_faction = "psycho"
        psycho.layer2_role = "Псих-параноик"
        psycho.bravery = max(psycho.bravery, 8)
        psycho.strength = max(psycho.strength, 7)
        psycho.secret = f"{psycho.name} прячет под половицей обрез и ждёт приказа «очистить» деревню."

    cult_ids = {leader_id, junior_id, brother_id}
    for cid, ch in chars.items():
        if cid in cult_ids or cid == psycho_id:
            continue
        ch.layer2_faction = "peaceful"
        ch.layer2_role = "Мирный житель"


def _assign_social_ties(chars: Dict[str, Character]) -> None:
    """Строго ОДНА пара любви, ОДНА пара друзей и ОДНА пара врагов."""
    females = [c for c in chars.values() if c.gender == "F"]
    males = [c for c in chars.values() if c.gender == "M"]
    random.shuffle(females)
    random.shuffle(males)

    paired: set[str] = set()
    if females and males:
        fl = females.pop(0)
        ml = males.pop(0)
        fl.love_id = ml.char_id
        ml.love_id = fl.char_id
        paired.add(fl.char_id)
        paired.add(ml.char_id)

    free_fr = [c for c in chars.values() if c.char_id not in paired]
    random.shuffle(free_fr)
    if len(free_fr) >= 2:
        f1 = free_fr.pop(0)
        f2 = free_fr.pop(0)
        f1.friend_ids.append(f2.char_id)
        f2.friend_ids.append(f1.char_id)
        paired.add(f1.char_id)
        paired.add(f2.char_id)

    free_en = [c for c in chars.values() if c.char_id not in paired]
    random.shuffle(free_en)
    if len(free_en) >= 2:
        e1 = free_en.pop(0)
        e2 = free_en.pop(0)
        e1.enemy_ids.append(e2.char_id)
        e2.enemy_ids.append(e1.char_id)


def _seed_zero_night(state: GameState) -> None:
    """Нулевая ночь: чтобы к 1-му утру были зацепки."""
    dir_map = {1: "на запад", 2: "на север", 3: "на восток"}
    cult_walkers = [
        c for c in state.characters.values()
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
            location_label=f"проходил мимо дома ({obs.house_label}) {d_str}",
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
                summary=f"[Запись пропавшего дежурного] В ночь пропажи {w.name} был замечен {d_str} от {obs.house_label}",
            )
        )

    state.night_log = [
        "Прошлый участковый не вернулся с ночного обхода лесной просеки.",
        "На столе найден обрывок его рапорта о подозрительном движении ночью.",
        "Жители взволнованы — открывайте дежурное окно и начинайте опрос.",
    ]


def create_new_game(map_objects: List[dict] | None = None) -> GameState:
    state = GameState()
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
            bravery_range=bp["bravery"],
            resilience_range=bp["resilience"],
            intel_range=bp["intel"],
            greed_range=bp["greed"],
            flirt_range=bp["flirt"],
            strength_range=bp["strength"],
        )
        state.characters[ch.char_id] = ch

    _assign_house_locations(state.characters, map_objects or [])
    _roll_psychotypes(state.characters)
    _assign_layer1_factions(state.characters)
    _assign_layer2_roles(state.characters)
    _assign_social_ties(state.characters)

    for ch in state.characters.values():
        home_clue = ch.generate_home_clue()
        ch.home_clues.append(home_clue)
        state.clues[home_clue.clue_id] = home_clue

    state.detectives["veteran"] = DetectiveAgent(
        agent_id="veteran", name="Оперуполномоченный Илья (Ветеран)", experience=8, stealth=4, combat=9
    )
    state.detectives["rookie"] = DetectiveAgent(
        agent_id="rookie", name="Стажёр Костя (Новичок)", experience=3, stealth=8, combat=3
    )
    _seed_zero_night(state)
    return state