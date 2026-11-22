from dataclasses import dataclass, field
from typing import Dict, List, Optional, Set, Tuple


@dataclass
class Clue:
    clue_id: str
    target_id: str
    category: str
    title: str
    description: str
    discovered_by_player: bool = False
    is_planted: bool = False
    verified_by_archivist: Optional[bool] = None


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
    action_type: str
    text: str
    completed: bool = False


@dataclass
class Character:
    char_id: str
    name: str
    gender: str
    profession: str
    layer1_faction: str
    layer1_role: str
    bio: str
    secret: str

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

    layer2_faction: str = "peaceful"
    layer2_role: str = "Мирный житель"
    is_faction_leader: bool = False

    house_index: int = 1
    house_ray: int = 1
    house_label: str = "Изба №1"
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

    def can_be_hired_as_killer(self) -> bool:
        return (
            self.alive
            and not self.exiled
            and not self.in_kpz
            and self.layer2_faction == "psycho"
            and self.player_relation >= 75
        )

    def generate_home_clue(self) -> Clue:
        if self.layer2_faction == "cult":
            return Clue(
                clue_id=f"home_cult_{self.char_id}",
                target_id=self.char_id,
                category="explicit_cult",
                title=f"Обрядовый рушник и печать Первого Хлеба ({self.name})",
                description=f"Найдено под половицей ({self.house_label}): прямая печать Культа Колобка.",
                discovered_by_player=False,
                is_planted=False,
            )
        if self.layer1_faction == "moonshiners":
            return Clue(
                clue_id=f"home_moon_{self.char_id}",
                target_id=self.char_id,
                category="clan_secret",
                title=f"Чёрная тетрадь сбыта первача ({self.name})",
                description=f"Найдено в погребе ({self.house_label}): расчёты подпольных перегонок.",
                discovered_by_player=False,
                is_planted=False,
            )
        if self.layer1_faction == "intelligentsia":
            return Clue(
                clue_id=f"home_intel_{self.char_id}",
                target_id=self.char_id,
                category="clan_secret",
                title=f"Шифрованные письма кружка ({self.name})",
                description=f"Найдено в бумагах ({self.house_label}): переписка алкогольной интеллигенции.",
                discovered_by_player=False,
                is_planted=False,
            )
        return Clue(
            clue_id=f"home_civ_{self.char_id}",
            target_id=self.char_id,
            category="ambiguous_book",
            title=f"Личный дневник и заметки ({self.name})",
            description=f"Найдено в доме ({self.house_label}): {self.secret}",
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
    max_days: int = 5
    phase: str = "morning_report"
    calls_left_today: int = 6
    call_queue: List[str] = field(default_factory=list)
    visitor_actions_left: int = 2
    vodka: int = 3
    bullets: int = 6
    gifts: List[str] = field(default_factory=lambda: ["Тушёнка"])
    ritual_progress: int = 0
    ritual_max: int = 100

    village_anger: int = 10
    council_exile_used: bool = False
    revolver_drawn: bool = False
    hayloft_visited_tonight: bool = False

    characters: Dict[str, Character] = field(default_factory=dict)
    detectives: Dict[str, DetectiveAgent] = field(default_factory=dict)
    clues: Dict[str, Clue] = field(default_factory=dict)
    facts: List[StatementFact] = field(default_factory=list)
    proven_cult_ids: Set[str] = field(default_factory=set)
    unjustified_victims: List[str] = field(default_factory=list)

    active_note: Optional[AnonymousNote] = None
    night_log: List[str] = field(default_factory=list)
    ending_code: Optional[str] = None
    achievements_unlocked: Set[str] = field(default_factory=set)


ROSTER_BLUEPRINTS: List[dict] = [
    {
        "char_id": "chairman",
        "name": "Председатель Иван",
        "gender": "M",
        "profession": "Председатель сельсовета",
        "layer1_faction": "civilian",
        "layer1_role": "Глава поселения",
        "bio": "Руководит совхозом двадцать лет. Боится проверок из райцентра и бережёт кресло.",
        "secret": "Списал три тонны зерна на падёж скота и продал налево.",
        "bravery": (5, 8), "resilience": (6, 9), "intel": (6, 8), "greed": (5, 8), "flirt": (1, 2), "strength": (4, 7),
    },
    {
        "char_id": "seller",
        "name": "Продавщица Зина",
        "gender": "F",
        "profession": "Заведующая сельпо",
        "layer1_faction": "moonshiners",
        "layer1_role": "Глава самогонщиков",
        "bio": "Хозяйка лавки и неформальный лидер подпольных самогонщиков. Осторожна и расчётлива.",
        "secret": "Держит общую кассу самогонщиков и сбывает первач в райцентр.",
        "bravery": (6, 8), "resilience": (8, 10), "intel": (8, 10), "greed": (6, 9), "flirt": (5, 9), "strength": (3, 5),
    },
    {
        "char_id": "milkmaid",
        "name": "Доярка Глаша",
        "gender": "F",
        "profession": "Доярка фермы",
        "layer1_faction": "civilian",
        "layer1_role": "Работница фермы",
        "bio": "Встаёт раньше всех в посёлке и видит, кто возвращается домой на рассвете.",
        "secret": "Тайно подкармливает бродячих собак колхозным молоком.",
        "bravery": (3, 6), "resilience": (4, 7), "intel": (3, 6), "greed": (4, 7), "flirt": (6, 10), "strength": (4, 6),
    },
    {
        "char_id": "postman",
        "name": "Почтальон Егор",
        "gender": "M",
        "profession": "Почтальон",
        "layer1_faction": "intelligentsia",
        "layer1_role": "Связной кружка",
        "bio": "Разносит письма по всем улицам посёлка. Подмечает каждый шорох.",
        "secret": "Вскрывает конверты из города на пару над чайником.",
        "bravery": (2, 5), "resilience": (3, 6), "intel": (6, 9), "greed": (4, 7), "flirt": (1, 3), "strength": (3, 5),
    },
    {
        "char_id": "groom",
        "name": "Конюх Антон",
        "gender": "M",
        "profession": "Конюх",
        "layer1_faction": "moonshiners",
        "layer1_role": "Перевозчик",
        "bio": "Молчаливый парень с конюшни. Ночью вывозит фляги по лесным тропам.",
        "secret": "Прячет в сене на конюшне фляги с двойным первачом.",
        "bravery": (6, 9), "resilience": (6, 9), "intel": (3, 6), "greed": (5, 8), "flirt": (2, 4), "strength": (7, 10),
    },
    {
        "char_id": "geneticist",
        "name": "Генетик Аркадий",
        "gender": "M",
        "profession": "Агроном-генетик",
        "layer1_faction": "intelligentsia",
        "layer1_role": "Глава интеллигенции",
        "bio": "Глава кружка алкогольной интеллигенции. Проводит экспертизу документов и подделок.",
        "secret": "Проводит ночные опыты со спорыньёй и хранит архив подделок.",
        "bravery": (6, 8), "resilience": (8, 10), "intel": (9, 10), "greed": (2, 5), "flirt": (1, 3), "strength": (3, 5),
    },
    {
        "char_id": "ranger",
        "name": "Егерь Игнат",
        "gender": "M",
        "profession": "Лесник-егерь",
        "layer1_faction": "civilian",
        "layer1_role": "Охотник",
        "bio": "Знает каждую тропу в чаще. Ходит с двустволкой и никому не доверяет.",
        "secret": "Бьёт лося в заказнике без лицензии.",
        "bravery": (7, 10), "resilience": (7, 10), "intel": (5, 7), "greed": (3, 6), "flirt": (1, 2), "strength": (7, 10),
    },
    {
        "char_id": "librarian",
        "name": "Библиотекарь Вера",
        "gender": "F",
        "profession": "Архивариус и библиотекарь",
        "layer1_faction": "intelligentsia",
        "layer1_role": "Хранитель книг",
        "bio": "Хранит подшивки старых газет и метрические книги. Много читает и помнит детали.",
        "secret": "Вынесла из архива дореволюционную книгу о языческих обрядах хлеба.",
        "bravery": (3, 6), "resilience": (4, 7), "intel": (7, 10), "greed": (2, 4), "flirt": (5, 9), "strength": (2, 4),
    },
    {
        "char_id": "mushroomer",
        "name": "Грибник Кузьмич",
        "gender": "M",
        "profession": "Пенсионер-грибник",
        "layer1_faction": "moonshiners",
        "layer1_role": "Травник-варщик",
        "bio": "Старый я уже, милок, на пенсии. По лесам да болотам с лукошком брожу, травы да грибы собираю. Всякий кустик в округе знаю, а в ваши споры не лезу.",
        "secret": "Добавляет дурман-траву в самогон для особых клиентов.",
        "bravery": (4, 7), "resilience": (5, 8), "intel": (5, 8), "greed": (5, 8), "flirt": (1, 2), "strength": (3, 6),
    },
    {
        "char_id": "tractor",
        "name": "Тракторист Степан",
        "gender": "M",
        "profession": "Механизатор",
        "layer1_faction": "moonshiners",
        "layer1_role": "Громила клана",
        "bio": "Механизатор я в МТС, на тракторе пашу с рассвета до заката. Руки в мазуте, характер прямой — за словом в карман не полезу.",
        "secret": "Сливает солярку из колхозных баков за бутылку.",
        "bravery": (6, 9), "resilience": (6, 8), "intel": (2, 4), "greed": (6, 9), "flirt": (2, 4), "strength": (8, 10),
    },
    {
        "char_id": "paramedic",
        "name": "Фельдшер Павел",
        "gender": "M",
        "profession": "Сельский фельдшер",
        "layer1_faction": "intelligentsia",
        "layer1_role": "Лекарь кружка",
        "bio": "Я единственный фельдшер на весь посёлок. Лечу простуды, перевязываю раны, слежу за санчастью. Привык держать голову холодной в любой ситуации.",
        "secret": "Выписывает спирт из медпункта для подпольных посиделок интеллигенции.",
        "bravery": (4, 7), "resilience": (5, 8), "intel": (7, 9), "greed": (3, 6), "flirt": (1, 3), "strength": (4, 6),
    },
]
SELF_INTRO_LINES: Dict[str, str] = {
    "chairman": "Я, товарищ уполномоченный, двадцать лет этим совхозом руковожу. Отвечаю за план, дисциплину и порядок — лишней самодеятельности не терплю.",
    "seller": "А чего обо мне рассказывать, касатик? За прилавком в сельпо с утра до ночи кручусь. Кому соль, кому спички — через мои руки вся деревня проходит.",
    "milkmaid": "Я на ферме с четырёх утра работаю, коров дою. Человек я простой, тихий — ни в какие тёмные дела не лезу, только за скотиной смотрю.",
    "postman": "Я человек казённый, товарищ начальник: каждое утро с сумкой по всем улицам обход делаю, газеты да письма разношу. Ноги гудят, зато всех в лицо знаю.",
    "groom": "На конюшне я работаю. Лошадей кормлю, телеги чиню. Болтать не люблю — дело своё знаю и в чужие избы без спроса не суюсь.",
    "geneticist": "Я агроном-генетик, направлен сюда из столичного института для селекции морозостойких злаков. Ценю логику, факты и старые архивные документы.",
    "ranger": "Лесник я местный. Десять лет по таёжным тропам хожу, зверя от браконьеров берегу. К конторским разговорам не приучен — привык следам верить, а не словам.",
    "librarian": "Я заведую сельской библиотекой и архивом. Подшивки газет, метрические книги, старые описи — всё это на мне. Люблю тишину и порядок в бумагах.",
    "mushroomer": "Старый я уже, милок, на пенсии. По лесам да болотам с лукошком брожу, травы да грибы собираю. Всякий кустик в округе знаю, а в ваши споры не лезу.",
    "tractor": "Механизатор я в МТС, на тракторе пашу с рассвета до заката. Руки в мазуте, характер прямой — за словом в карман не полезу.",
    "paramedic": "Я единственный фельдшер на весь посёлок. Лечу простуды, перевязываю раны, слежу за санчастью. Привык держать голову холодной в любой ситуации.",
}
