from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class Clue:
    clue_id: str
    target_id: str
    category: str  # "explicit_cult", "ambiguous_flour", "ambiguous_book", "clan_secret", "contradiction"
    title: str
    description: str
    discovered_by_player: bool = False
    is_planted: bool = False
    verified_by_archivist: Optional[bool] = None
    inspect_detail: str = ""
    examined: bool = False


@dataclass
class Sighting:
    witness_id: str
    target_id: str
    day: int
    half: int
    ray: int
    location_label: str


@dataclass
class StatementFact:
    fact_id: str
    speaker_id: str
    subject_id: str
    day: int
    half: int
    ray: int
    location_type: str
    summary: str
    is_lie: bool = False


@dataclass
class AnonymousNote:
    sender_faction: str
    target_id: str
    action_type: str  # "arrest_kpz" | "search_home"
    text: str
    completed: bool = False


@dataclass
class WindowIncident:
    """Входящее дневное заявление/жалоба у окошка (активная дилемма в стиле дежурной части)."""
    incident_id: str
    visitor_id: str
    subject_id: str
    kind: str  # "theft_report" | "enemy_accusation" | "noise_complaint" | "fuel_dispute"
    title: str
    text: str
    accept_label: str
    reject_label: str
    resolved: bool = False


@dataclass
class Character:
    char_id: str
    name: str
    gender: str
    profession: str
    layer1_faction: str
    layer1_role: str
    bio: str  # Личность и характер от 1-го лица (не зависит от фракций и культа)
    secret: str  # Бытовой человеческий грешок (не про культ)

    bravery_range: Tuple[int, int] = (3, 8)
    resilience_range: Tuple[int, int] = (3, 8)
    intel_range: Tuple[int, int] = (3, 8)
    greed_range: Tuple[int, int] = (3, 8)
    flirt_range: Tuple[int, int] = (1, 8)
    strength_range: Tuple[int, int] = (3, 8)

    bravery: int = 5
    resilience: int = 5
    intelligence: int = 5
    greed: int = 5
    flirtability: int = 3
    strength: int = 5

    layer2_faction: str = "peaceful"  # "peaceful" | "cult" | "psycho"
    layer2_role: str = "Мирный житель"
    is_faction_leader: bool = False

    house_index: int = 1
    house_ray: int = 1
    house_label: str = "Изба №1"
    home_locative: str = "у себя в избе №1"
    house_x: float = 0.0
    house_y: float = 0.0

    player_relation: int = 0
    alive: bool = True
    exiled: bool = False
    in_kpz: bool = False
    has_key: bool = False
    flirt_count: int = 0

    love_id: Optional[str] = None
    friend_ids: List[str] = field(default_factory=list)
    enemy_ids: List[str] = field(default_factory=list)

    home_clues: List[Clue] = field(default_factory=list)
    known_sightings: List[Sighting] = field(default_factory=list)

    # Поля для пошагового раскрытия доверия, суточных лимитов, живых бесед и дедукции
    unlocked_bg_stage: int = 0
    background_notes: List[str] = field(default_factory=list)
    shared_sin: bool = False
    psycho_revealed: bool = False
    last_night_schedule: Dict[int, Tuple[int, str, str]] = field(default_factory=dict)
    last_gift_day: int = 0
    last_flirt_day: int = 0
    last_soul_talk_day: int = 0
    intimidated_day: int = 0

    cult_trait: str = ""          # Наблюдаемая ритуальная примета у культиста (независима от bio/secret)
    false_lead_trait: str = ""    # Невинная бытовая примета (самогон/работа), создающая честную интригу
    cleared_by_alibi: bool = False
    player_tag: str = ""          # Метка игрока на доске дела: "" | "suspect" | "cleared" | "cult"
    intimidated_by_cult: bool = False
    last_quip_day: int = 0

    def can_be_hired_as_killer(self) -> bool:
        return (
            self.alive
            and not self.exiled
            and not self.in_kpz
            and self.layer2_faction == "psycho"
            and self.psycho_revealed
            and self.player_relation >= 65
        )

    def generate_home_clue(self, planted_hint: str = "") -> Clue:
        if self.layer2_faction == "cult":
            return Clue(
                clue_id=f"home_cult_{self.char_id}",
                target_id=self.char_id,
                category="explicit_cult",
                title=f"Обрядовый рушник и печать Первого Хлеба ({self.name})",
                description=f"Найдено под половицей ({self.house_label}): вышитый рушник со знаком колоса и свинцовая печать.",
                inspect_detail="Плотное домотканое полотно, тёмные пятна закваски и свежая берёзовая зола с лесной просеки.",
                discovered_by_player=False,
                is_planted=False,
            )
        if self.layer1_faction == "moonshiners":
            return Clue(
                clue_id=f"home_moon_{self.char_id}",
                target_id=self.char_id,
                category="clan_secret",
                title=f"Чёрная тетрадь сбыта первача ({self.name})",
                description=f"Найдено в погребе ({self.house_label}): расчёты подпольных перегонок и долги по литражу.",
                inspect_detail="Учётная тетрадь 1986 года. Про культ ни слова — только даты перегона и клиенты.",
                discovered_by_player=False,
                is_planted=False,
            )
        if self.layer1_faction == "intelligentsia":
            return Clue(
                clue_id=f"home_intel_{self.char_id}",
                target_id=self.char_id,
                category="clan_secret",
                title=f"Шифрованные записки читального кружка ({self.name})",
                description=f"Найдено в бумагах ({self.house_label}): переписка о подпольных собраниях и запрещённых книгах.",
                inspect_detail="Аккуратный почерк, ссылки на списанный фонд библиотеки и накладные на медицинский спирт.",
                discovered_by_player=False,
                is_planted=False,
            )
        if self.char_id in ("chairman", "milkmaid", "groom", "tractor", "mushroomer"):
            return Clue(
                clue_id=f"home_flour_{self.char_id}",
                target_id=self.char_id,
                category="ambiguous_flour",
                title=f"Мешок крупчатки и зола ({self.name})",
                description=f"Найдено в сенях ({self.house_label}): полотняный мешок немаркированной муки со следами копоти.",
                inspect_detail="Косвенная улика: мука может быть украдена из совхоза или предназначена для обряда. Требует проверки алиби или экспертизы.",
                discovered_by_player=False,
                is_planted=False,
            )
        return Clue(
            clue_id=f"home_civ_{self.char_id}",
            target_id=self.char_id,
            category="ambiguous_book",
            title=f"Личный дневник и заметки ({self.name})",
            description=f"Найдено в доме ({self.house_label}): тетрадь с личными записями и обрывками счетов.",
            inspect_detail=f"Косвенная улика. Запись на полях касается личных дел хозяина: «{self.secret}».",
            discovered_by_player=False,
            is_planted=False,
        )


@dataclass
class DetectiveAgent:
    agent_id: str
    name: str
    experience: int
    stealth: int
    combat: int
    alive: bool = True
    orders: Dict[int, dict] = field(default_factory=dict)


@dataclass
class GameState:
    day: int = 1
    phase: str = "morning_report"
    calls_left_today: int = 6
    call_queue: List[str] = field(default_factory=list)
    visitor_actions_left: int = 3
    vodka: int = 3
    bullets: int = 4  # Строго 4 патрона в барабане табельного нагана
    gifts: List[str] = field(default_factory=lambda: ["Тушёнка"])
    ritual_progress: int = 0
    ritual_max: int = 100

    village_anger: int = 10
    council_exile_used: bool = False
    revolver_drawn: bool = False
    hayloft_visited_tonight: bool = False
    ammo_bought_tonight: bool = False
    psycho_contact_unlocked: bool = False

    characters: Dict[str, Character] = field(default_factory=dict)
    detectives: Dict[str, DetectiveAgent] = field(default_factory=dict)
    clues: Dict[str, Clue] = field(default_factory=dict)
    facts: List[StatementFact] = field(default_factory=list)
    proven_cult_ids: Set[str] = field(default_factory=set)
    contradiction_targets: Set[str] = field(default_factory=set)
    revealed_sins: Set[str] = field(default_factory=set)
    unjustified_victims: List[str] = field(default_factory=list)
    daily_incidents: List[WindowIncident] = field(default_factory=list)

    gromov_chapter: int = 1
    gromov_notes: List[str] = field(default_factory=list)

    cult_site_index: int = 1        # 0: западное капище, 1: северная печь, 2: восточная мельница
    known_cult_site_ray: int = 0    # Луч (1..3), вычисленный следствием
    specialist_hints_found: List[str] = field(default_factory=list)
    raid_completed: bool = False

    active_note: Optional[AnonymousNote] = None
    night_log: List[str] = field(default_factory=list)
    last_night_findings: List[str] = field(default_factory=list)
    council_feedback: str = ""
    faction_influence: Dict[str, int] = field(default_factory=lambda: {"moonshiners": 0, "intelligentsia": 0})
    faction_betrayed: Dict[str, bool] = field(default_factory=lambda: {"moonshiners": False, "intelligentsia": False})
    coerced_ids: Set[str] = field(default_factory=set)
    council_leverage_notes: List[str] = field(default_factory=list)
    ending_code: Optional[str] = None
    ending_summary: str = ""
    village_epilogue: str = ""
    achievements_unlocked: Set[str] = field(default_factory=set)


# Личность каждого жителя полностью независима от layer1 и layer2 и приземлена к реалиям СССР 1986 года!
ROSTER_BLUEPRINTS: List[dict] = [
    {
        "char_id": "chairman",
        "name": "Председатель Иван",
        "gender": "M",
        "profession": "Председатель сельсовета",
        "layer1_faction": "civilian",
        "layer1_role": "Председатель сельсовета",
        "home_locative": "в конторе сельсовета",
        "bio": "Восемнадцать лет отбиваю посёлок от списка «неперспективных» — закроют совхоз, разбредутся люди кто куда. Живу один в сторожке при конторе и отвечаю тут за каждый гвоздь.",
        "secret": "Оформил три тонны семенной пшеницы как падёж и выменял у шабашников на запчасти для МТС, чтобы посевную не сорвать.",
        "bravery": (5, 8), "resilience": (6, 9), "intel": (6, 8), "greed": (5, 8), "flirt": (1, 2), "strength": (4, 7),
    },
    {
        "char_id": "seller",
        "name": "Продавщица Зина",
        "gender": "F",
        "profession": "Заведующая сельпо",
        "layer1_faction": "civilian",
        "layer1_role": "Заведующая сельпо",
        "home_locative": "в комнате за прилавком сельпо",
        "bio": "До «Зари-12» работала бухгалтером в райторге, но после выговора мужа и развода уехала сюда по обмену. Привыкла считать на костяшках быстро и никому на слово не верить.",
        "secret": "Держу под прилавком дефицитный индийский чай, батарейки и сапоги — отпускаю не по очереди, а нужным водителям и бригадирам.",
        "bravery": (6, 8), "resilience": (7, 10), "intel": (7, 10), "greed": (6, 9), "flirt": (5, 9), "strength": (3, 5),
    },
    {
        "char_id": "milkmaid",
        "name": "Доярка Глаша",
        "gender": "F",
        "profession": "Доярка фермы",
        "layer1_faction": "civilian",
        "layer1_role": "Доярка фермы",
        "home_locative": "в своей избе у фермы",
        "bio": "Осталась в посёлке из-за младшей сестры — в городе ей с плохим слухом ни общежития, ни работы не дали. На ферме с четырёх утра, на язык острая, спуску никому не даю.",
        "secret": "Перед утренней сепарацией сливаю по пять литров цельного молока и переправляю с попуткой на трассу, чтобы копить сестре на слуховой аппарат.",
        "bravery": (4, 6), "resilience": (5, 7), "intel": (4, 6), "greed": (4, 7), "flirt": (5, 9), "strength": (4, 6),
    },
    {
        "char_id": "postman",
        "name": "Почтальон Егор",
        "gender": "M",
        "profession": "Почтальон",
        "layer1_faction": "civilian",
        "layer1_role": "Почтальон",
        "home_locative": "в комнатушке при отделении связи",
        "bio": "Тридцать лет просидел телеграфистом на узловой станции, пока не оглох на левое ухо. Попросился сюда на тихую ставку — разношу газеты, посылки и знаю по почерку, от кого вестей ждут.",
        "secret": "Иногда по просьбе соседей придерживаю в сумке на пару дней повестки, штрафы и бумаги из сберкассы, чтобы люди успели выкрутиться.",
        "bravery": (2, 5), "resilience": (3, 6), "intel": (6, 9), "greed": (4, 7), "flirt": (1, 3), "strength": (3, 5),
    },
    {
        "char_id": "groom",
        "name": "Конюх Антон",
        "gender": "M",
        "profession": "Конюх",
        "layer1_faction": "civilian",
        "layer1_role": "Конюх",
        "home_locative": "в каморке при конюшне",
        "bio": "До сорока лет возил крепёж в кузбасской шахте, пока не пережил обвал в забое. Бросил город, пошёл на конюшню — в распутицу, когда трактора встают, без лошадей посёлок не вытянет.",
        "secret": "Списанную по разнарядке кобылу спрятал на дальнем сеновале, а в акт на мясокомбинат вписал хромую клячу из старого обоза.",
        "bravery": (6, 9), "resilience": (6, 9), "intel": (4, 6), "greed": (4, 7), "flirt": (2, 4), "strength": (7, 10),
    },
    {
        "char_id": "geneticist",
        "name": "Генетик Аркадий",
        "gender": "M",
        "profession": "Агроном-генетик",
        "layer1_faction": "civilian",
        "layer1_role": "Агроном-генетик",
        "home_locative": "в лабораторном флигеле",
        "bio": "Меня сослали сюда из областного НИИ после того, как я отказался подписывать дутые отчёты по морозостойкой ржи. Местные считают чудаком, но только цифры не врут.",
        "secret": "Без разрешения института веду за флигелем закрытый посев озимых со спорыньёй — пытаюсь доказать причину прошлогоднего поражения колосьев.",
        "bravery": (6, 8), "resilience": (7, 10), "intel": (9, 10), "greed": (2, 5), "flirt": (1, 3), "strength": (3, 5),
    },
    {
        "char_id": "ranger",
        "name": "Егерь Игнат",
        "gender": "M",
        "profession": "Лесник-егерь",
        "layer1_faction": "civilian",
        "layer1_role": "Лесник-егерь",
        "home_locative": "на кордоне у кромки леса",
        "bio": "После службы в погранвойсках вернулся в здешнюю тайгу. Бумажных комиссий не терплю: в лесу человек проверяется не удостоверением, а тем, слышит ли он чужую тропу.",
        "secret": "Бью по осени сохатого сверх квоты и меняю копчёную лосятину у бригады МТС на керосин и цепи для бензопилы.",
        "bravery": (7, 10), "resilience": (7, 10), "intel": (5, 7), "greed": (3, 6), "flirt": (1, 2), "strength": (7, 10),
    },
    {
        "char_id": "librarian",
        "name": "Библиотекарь Вера",
        "gender": "F",
        "profession": "Архивариус и библиотекарь",
        "layer1_faction": "civilian",
        "layer1_role": "Архивариус и библиотекарь",
        "home_locative": "в избе рядом с избой-читальней",
        "bio": "Приехала по распределению после пединститута, да так и осталась у матери на руках. Топлю в читальне печку старыми брошюрами и спасаю от сырости всё, что ещё можно прочесть.",
        "secret": "Во время списания фонда унесла домой две дореволюционные тетради с записями о пожаре мельницы 1934 года — не дала сжечь в котельной.",
        "bravery": (3, 6), "resilience": (4, 7), "intel": (7, 10), "greed": (2, 4), "flirt": (5, 9), "strength": (2, 4),
    },
    {
        "char_id": "mushroomer",
        "name": "Грибник Кузьмич",
        "gender": "M",
        "profession": "Пенсионер-грибник",
        "layer1_faction": "civilian",
        "layer1_role": "Пенсионер-грибник",
        "home_locative": "в старой избе у болота",
        "bio": "Семьдесят один год, пережил и голодный сорок седьмой, и три укрупнения колхоза. Знаю в округе каждую гать и каждую заросшую вырубу — здесь ещё мой дед дёготь гнал.",
        "secret": "Сушу полынь, белену и горькие настойки для заезжих лесорубов — за бутыль дают рублями или хорошим табаком.",
        "bravery": (4, 7), "resilience": (5, 8), "intel": (5, 8), "greed": (5, 8), "flirt": (1, 2), "strength": (3, 6),
    },
    {
        "char_id": "tractor",
        "name": "Тракторист Степан",
        "gender": "M",
        "profession": "Механизатор",
        "layer1_faction": "civilian",
        "layer1_role": "Механизатор",
        "home_locative": "в общежитии при МТС",
        "bio": "Жена три года назад уехала в город на ткацкую фабрику, а я остался при МТС тянуть два полуживых ДТ-75. Не люблю хитростей — говорю в лоб и чиню всё, что ещё крутится.",
        "secret": "Сливаю по канистре солярки из трактора, чтобы по вечерам подвозить дрова старикам за наличные или магарыч.",
        "bravery": (6, 9), "resilience": (6, 8), "intel": (2, 4), "greed": (6, 9), "flirt": (2, 4), "strength": (8, 10),
    },
    {
        "char_id": "paramedic",
        "name": "Фельдшер Павел",
        "gender": "M",
        "profession": "Сельский фельдшер",
        "layer1_faction": "civilian",
        "layer1_role": "Сельский фельдшер",
        "home_locative": "при сельском медпункте",
        "bio": "Перевёлся из городской скорой после тяжёлого конфликта с главврачом. Держу на себе весь медпункт: от переломов до простуд, когда районная машина не может пробиться через грязь.",
        "secret": "Выписываю по журналу лишний медицинский спирт и йод — без этой валюты в посёлке даже крыльцо медпункта никто не починит.",
        "bravery": (4, 7), "resilience": (5, 8), "intel": (7, 9), "greed": (3, 6), "flirt": (1, 3), "strength": (4, 6),
    },
]
