from dataclasses import dataclass, field


@dataclass
class Clue:
    clue_id: str
    target_id: str
    category: (
        str  # "explicit_cult", "ambiguous_flour", "ambiguous_book", "clan_secret", "contradiction"
    )
    title: str
    description: str
    discovered_by_player: bool = False
    is_planted: bool = False
    verified_by_archivist: bool | None = None
    inspect_detail: str = ""
    examined: bool = False
    day: int = 0  # день, когда улика найдена игроком (0 — старый сейв/не отмечена)
    verified_by_name: str = ""
    verified_by_domain: str = ""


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
    doubt: int = 0  # 0 — норма; 1 — внутренняя метка сомнения (не показывается); 2 — опровергнуто экспертизой
    compromised: bool = False  # запись «выжжена» (саботаж культиста) — не сверяется и не участвует в очных ставках


@dataclass
class AnonymousNote:
    sender_faction: str
    target_id: str
    action_type: str  # "arrest_kpz" | "search_home"
    text: str
    completed: bool = False
    day: int = 0  # день, когда записка получена (0 — старый сейв)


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
    target_ray: int = 0
    target_lead_id: str = ""  # kind="lead_tip": зацепка, которую посетитель готов раскрыть


@dataclass
class Lead:
    """Сюжетная зацепка или оперативный след, связывающий допросы, арки и сектора."""

    lead_id: str
    title: str
    kind: str = "story"  # "story" | "sector" | "arc" | "gromov" | "contradiction"
    owner_id: str = ""
    description: str = ""
    discovered: bool = False
    verified: bool = False


@dataclass
class DialogueChoice:
    """Вариант ответной реплики игрока внутри активного узла беседы."""

    choice_id: str
    label: str
    tone: str = "neutral"  # "empathy" | "probe" | "press" | "deal" | "close"
    cost: int = 0
    next_node_id: str = ""
    lead_id: str = ""


@dataclass
class DialogueTopic:
    """Контекстная тема вопроса для первых 3 кнопок у дежурного окошка."""

    topic_id: str
    button_label: str
    full_title: str = ""
    prompt_text: str = ""
    cost: int = 0
    min_relation: int = -100
    is_new: bool = False


@dataclass
class DialogueTurn:
    """Результат шага диалога с текущим состоянием узла и доступными ветками."""

    speaker_name: str
    text: str
    emotion: str = "neutral"
    choices: list[DialogueChoice] = field(default_factory=list)
    speaker_id: str = ""
    topic_id: str = ""
    active_node_id: str = ""
    completed: bool = False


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

    bravery_range: tuple[int, int] = (3, 8)
    resilience_range: tuple[int, int] = (3, 8)
    intel_range: tuple[int, int] = (3, 8)
    greed_range: tuple[int, int] = (3, 8)
    flirt_range: tuple[int, int] = (1, 8)
    strength_range: tuple[int, int] = (3, 8)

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

    # Роли в механике, задаваемые данными ростера (data/roster_db.py), а не хардкодом char_id
    can_verify_clues: bool = False
    verify_domain: str = ""  # "" | "nature" (генетик) | "documents" (библиотекарь) | "body" (фельдшер)
    home_clue_kind: str = "book"  # "flour" | "book"

    player_relation: int = 0
    composure: int = 100  # Самообладание / нервы (0..100)
    nerve_state: str = "calm"  # "calm" | "tense" | "cracking" | "shut_down"
    alive: bool = True
    exiled: bool = False
    in_kpz: bool = False
    has_key: bool = False
    flirt_count: int = 0

    love_id: str | None = None
    friend_ids: list[str] = field(default_factory=list)
    enemy_ids: list[str] = field(default_factory=list)

    home_clues: list[Clue] = field(default_factory=list)
    known_sightings: list[Sighting] = field(default_factory=list)

    # Поля для пошагового раскрытия доверия, личных арок, памяти и веток диалога
    unlocked_bg_stage: int = 0
    background_notes: list[str] = field(default_factory=list)
    shared_sin: bool = False
    psycho_revealed: bool = False
    last_night_schedule: dict[int, tuple[int, str, str]] = field(default_factory=dict)
    last_gift_day: int = 0
    last_flirt_day: int = 0
    last_soul_talk_day: int = 0
    intimidated_day: int = 0

    cult_trait: str = ""  # Наблюдаемая ритуальная примета у культиста (независимо от bio/secret)
    false_lead_trait: str = (
        ""  # Невинная бытовая примета (самогон/работа), создающая честную интригу
    )
    cleared_by_alibi: bool = False
    player_tag: str = ""  # Метка игрока на доске дела: "" | "suspect" | "cleared" | "cult"
    intimidated_by_cult: bool = False
    last_quip_day: int = 0

    arc_stage: int = 0  # 0..4 этап личной сюжетной арки
    arc_outcome: str = ""  # "" | "helped" | "exposed" | "failed"
    unlocked_topics: list[str] = field(default_factory=list)
    asked_topics: list[str] = field(default_factory=list)
    memory_flags: list[str] = field(default_factory=list)

    # Псих-режим: счётчик сеансов «шёпота» на нервах (для эскалации в поздних актах)
    psychic_visits: int = 0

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
                inspect_detail="Учётная тетрадь 1986 года. Про культ ни слова — только даты перегонки и клиенты.",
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
        if self.home_clue_kind == "flour":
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
    orders: dict[int, dict] = field(default_factory=dict)


@dataclass
class GameState:
    day: int = 1
    act: int = 1
    max_days: int = 10
    phase: str = "morning_report"
    calls_left_today: int = 6
    calls_used_today: int = 0
    call_queue: list[str] = field(default_factory=list)
    visitor_actions_left: int = 3
    vodka: int = 3
    bullets: int = 4  # Строго 4 патрона в барабане табельного нагана
    gifts: list[str] = field(default_factory=lambda: ["Тушёнка"])
    ritual_progress: int = 0
    ritual_max: int = 100

    village_anger: int = 10
    council_exile_used: bool = False
    revolver_drawn: bool = False
    hayloft_visited_tonight: bool = False
    ammo_bought_tonight: bool = False
    psycho_contact_unlocked: bool = False

    characters: dict[str, Character] = field(default_factory=dict)
    detectives: dict[str, DetectiveAgent] = field(default_factory=dict)
    clues: dict[str, Clue] = field(default_factory=dict)
    leads: dict[str, Lead] = field(default_factory=dict)
    facts: list[StatementFact] = field(default_factory=list)
    manual_map_links: list[list[str]] = field(default_factory=list)
    proven_cult_ids: set[str] = field(default_factory=set)
    presented_council_clues: set[str] = field(default_factory=set)
    contradiction_targets: set[str] = field(default_factory=set)
    revealed_sins: set[str] = field(default_factory=set)
    unjustified_victims: list[str] = field(default_factory=list)
    daily_incidents: list[WindowIncident] = field(default_factory=list)

    gromov_chapter: int = 1
    gromov_notes: list[str] = field(default_factory=list)
    act_events_triggered: list[str] = field(default_factory=list)
    pending_crisis_text: str = ""
    pending_crisis_id: str = ""

    cult_site_index: int = 1  # 0: западное капище, 1: северная печь, 2: восточная мельница
    known_cult_site_ray: int = 0  # Луч (1..3), вычисленный следствием
    sector_sightings: dict[int, int] = field(default_factory=dict)
    specialist_hints_found: list[str] = field(default_factory=list)
    raid_completed: bool = False
    raid_phase: int = 0
    raid_log: list[str] = field(default_factory=list)
    raid_stealth: bool = True
    raid_shots: int = 0
    raid_gromov_rescued: bool = False

    active_note: AnonymousNote | None = None
    last_note_key: str = ""
    last_hayloft_partner_id: str = ""  # партнёра ночного сеновала (для саботажа записей)
    note_reply: str = ""  # ответ, который должен дожить до утренней сводки (см. phase.py)
    last_note_reply: str = ""
    last_note_reply_day: int = -1
    night_log: list[str] = field(default_factory=list)
    last_night_findings: list[str] = field(default_factory=list)
    council_feedback: str = ""
    faction_influence: dict[str, int] = field(
        default_factory=lambda: {"moonshiners": 0, "intelligentsia": 0}
    )
    faction_betrayed: dict[str, bool] = field(
        default_factory=lambda: {"moonshiners": False, "intelligentsia": False}
    )
    coerced_ids: set[str] = field(default_factory=set)
    council_leverage_notes: list[str] = field(default_factory=list)
    ending_code: str | None = None
    ending_summary: str = ""
    village_epilogue: str = ""
    achievements_unlocked: set[str] = field(default_factory=set)
    patrol_boost_ray: int = 0
    pending_theft_check: str = ""
    psycho_blackmail_stage: int = 0
    unseen_gromov: bool = False
    unseen_clues_count: int = 0
    current_visitor_id: str = ""
    current_dialogue: DialogueTurn | None = None
    dialogue_engine_state: dict = field(default_factory=dict)
    save_version: int = 3