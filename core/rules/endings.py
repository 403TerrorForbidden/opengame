from dataclasses import dataclass

from core.content.config_defaults import DEFAULT_ENDINGS_CONFIG
from core.gender import gender_form
from core.config_access import get_endings_config

from ..models.entities import GameState
from .relations import get_living_residents


@dataclass(frozen=True)
class EndingDefinition:
    """Единый декларативный реестр концовок: заголовки, тексты, акцент, достижения и кастомные иллюстрации."""

    code: str
    title: str
    default_summary: str
    is_victory: bool
    accent_key: str  # "baize" | "red_dim"
    image_files: tuple[str, ...] = ()
    fallback_images: tuple[str, ...] = ()
    image_caption: str = "ФОТОДОКУМЕНТ К ДЕЛУ № 14/86"


def _build_ending_catalog(cfg: dict) -> dict[str, EndingDefinition]:
    raw_endings = (cfg or {}).get("endings", {})
    catalog: dict[str, EndingDefinition] = {}
    for code, entry in raw_endings.items():
        if not isinstance(entry, dict):
            continue
        catalog[code] = EndingDefinition(
            code=code,
            title=entry.get("title", code),
            default_summary=entry.get("default_summary", ""),
            is_victory=bool(entry.get("is_victory", code.startswith("victory"))),
            accent_key=entry.get(
                "accent_key", "baize" if code.startswith("victory") else "red_dim"
            ),
            image_files=tuple(entry.get("image_files", ())),
            fallback_images=tuple(entry.get("fallback_images", ())),
            image_caption=entry.get("image_caption", "ФОТОДОКУМЕНТ К ДЕЛУ № 14/86"),
        )
    return catalog


ENDING_CATALOG: dict[str, EndingDefinition] = _build_ending_catalog(DEFAULT_ENDINGS_CONFIG)


def get_ending_catalog() -> dict[str, EndingDefinition]:
    """Возвращает актуальный реестр концовок с учётом настроек в assets/endings_config.json."""
    try:
        cfg = get_endings_config()
        cat = _build_ending_catalog(cfg)
        if cat:
            return cat
    except Exception:
        pass
    return ENDING_CATALOG


def get_ending_definition(ending_code: str | None) -> EndingDefinition | None:
    if not ending_code:
        return None
    return get_ending_catalog().get(ending_code)


def get_ending_image_candidates(ending_code: str | None) -> list[str]:
    """Возвращает упорядоченный список относительных путей картинок для указанного финала."""
    defn = get_ending_definition(ending_code)
    if not defn:
        if not ending_code:
            return []
        return [f"endings/{ending_code}.png", f"endings/{ending_code}.jpg"]
    seen: list[str] = []
    for candidate in (*defn.image_files, *defn.fallback_images):
        if candidate not in seen:
            seen.append(candidate)
    return seen


def evaluate_end_condition(state: GameState) -> tuple[str, str] | None:
    """Проверяет условия завершения игры (кроме импичмента Совета и ночного рейда)."""
    living = get_living_residents(state)
    cult_alive = [c for c in living if c.layer2_faction == "cult"]

    if len(cult_alive) == 0:
        if len(state.unjustified_victims) >= 2:
            return (
                "victory_bloody_purge",
                "Ячейка Культа уничтожена, тайна печи и живой закваски вскрыта, но ценой бессудных расправ. "
                "Районная комиссия возбудила дело о превышении полномочий.",
            )
        if state.ritual_progress < 75 and len(state.unjustified_victims) == 0:
            return (
                "victory_cult_destroyed_gromov_saved",
                "Все трое фанатиков обезврежены! В погребе при мельнице открылась жуткая правда: Громова "
                "опаивали сладкой болтушкой со спорыньёй, готовя из него живую закваску для Первого Хлеба. "
                "Вы успели погасить печь и вытащить лейтенанта живым.",
            )
        return (
            "victory_cult_destroyed",
            "Все трое фанатиков Культа Колобка обезврежены! Вы вовремя потушили печь, не дав сектантам "
            "пустить истощённого Громова на живую закваску для обряда. Посёлок спасён.",
        )

    if state.ritual_progress >= state.ritual_max:
        return (
            "defeat_ritual_complete",
            "Культ Колобка завершил обряд Первого Хлеба до заморозков, обратив Громова в живую закваску "
            "в потайном чане под сводом мельницы. Посёлок «Заря-12» погрузился во тьму.",
        )

    if state.village_anger >= 100:
        return (
            "defeat_village_revolt",
            "Разъярённая толпа взяла дежурную часть штурмом после ваших расправ.",
        )

    return None


def evaluate_raid_outcome(
    state: GameState,
    cult_alive_count: int,
    stealth_approach: bool,
    used_bullets: int,
    allies_count: int,
    site_name: str,
) -> tuple[bool, str, str]:
    """Рассчитывает исход финального ночного рейда на капище и возвращает (успех, код, сводка)."""
    tunnel_bonus = 2 if getattr(state, "raid_gromov_rescued", False) else 0
    oven_douse_bonus = 2 if any("ЗАЛИВ ПЕЧИ" in ln for ln in getattr(state, "raid_log", [])) else 0
    power = (
        used_bullets * 2
        + allies_count * 2
        + (2 if stealth_approach else 1)
        + tunnel_bonus
        + oven_douse_bonus
    )
    resistance = cult_alive_count * 2 + (1 if state.ritual_progress >= 80 else 0)

    if power >= resistance or cult_alive_count == 0:
        gromov_saved = (
            state.ritual_progress < 85 or getattr(state, "raid_gromov_rescued", False)
        ) and len(state.unjustified_victims) == 0
        if len(state.unjustified_victims) >= 2:
            return (
                True,
                "victory_bloody_purge",
                f"Ночной рейд в секторе «{site_name}» сокрушил остатки культа у опарного чана. "
                f"Печь потушена, но прошлые бессудные расправы в дежурке вылились в прокурорскую проверку.",
            )
        if gromov_saved:
            return (
                True,
                "victory_cult_destroyed_gromov_saved",
                f"Ночной рейд ({'тихий обход' if stealth_approach else 'штурм'}) застал сектантов врасплох: {site_name.lower()}. "
                f"У горячего свода вскрылся ужас обряда: Громова держали как живую закваску для Первого Хлеба! "
                f"Печь разрушена, а лейтенант Пётр Громов спасён из каменного подклета.",
            )
        return (
            True,
            "victory_cult_destroyed",
            f"В ходе ночного рейда ({site_name.lower()}) ячейка Культа Колобка ликвидирована у самого устья печи. "
            f"Громова — уже почти превращённого обрядом в живую закваску — нашли без сознания, но посёлок спасён.",
        )

    return (
        False,
        "defeat_raid_failed",
        f"На подступах к точке «{site_name}» не хватило огневой мощи и поддержки "
        f"(патронов потрачено: {used_bullets}, союзников: {allies_count}). Сектанты отбили атаку, "
        f"и тёплое дыхание печи поглотило Громова как закваску Первого Хлеба.",
    )


def compute_character_epilogues(state: GameState) -> list[str]:
    """Собирает персональные эпилоги для всех 11 жителей по итогам их личных арок и финала."""
    from core.content.dialogues import PERSONAL_ARCS

    lines: list[str] = []
    for cid, ch in state.characters.items():
        if not ch.alive:
            lines.append(
                f"• {ch.name}: "
                f"{gender_form(ch, 'погиб', 'погибла')} в ходе октябрьских событий 1986 года."
            )
            continue
        if ch.exiled:
            lines.append(
                f"• {ch.name}: "
                f"{gender_form(ch, 'выдворен', 'выдворена')} из «Зари-12» "
                "по постановлению Совета."
            )
            continue
        if ch.in_kpz:
            lines.append(
                f"• {ch.name}: до финала "
                f"{gender_form(ch, 'отсидел', 'отсидела')} в КПЗ по вашему постановлению — "
                f"и {gender_form(ch, 'вышел', 'вышла')} молча, глядя в стол."
            )
            continue
        if ch.layer2_faction == "cult":
            proven = ch.char_id in getattr(state, "proven_cult_ids", ())
            if proven:
                lines.append(
                    f"• {ch.name} ({ch.layer2_role}): "
                    f"{gender_form(ch, 'арестован', 'арестована')} и "
                    f"{gender_form(ch, 'этапирован', 'этапирована')} "
                    "в областной следственный изолятор. "
                    f"На допросах "
                    f"{gender_form(ch, 'молчал', 'молчала')} — и "
                    f"{gender_form(ch, 'напевал', 'напевала')} что-то без слов."
                )
            else:
                lines.append(
                    f"• {ch.name}: улик не хватило. "
                    f"{gender_form(ch, 'Он', 'Она')} до сих пор живёт среди людей, "
                    "печёт хлеб и здоровается за руку. "
                    "Печь остыла — но, говорят, где-то в другом посёлке снова пахнет горелым сахаром."
                )
            continue

        arc = PERSONAL_ARCS.get(cid, {})
        eps = arc.get("epilogues", {})
        outcome = getattr(ch, "arc_outcome", "") or "default"
        text = (
            eps.get(outcome)
            or eps.get("default")
            or f"{ch.name}: {gender_form(ch, 'остался', 'осталась')} зимовать в посёлке."
        )
        lines.append(f"• {text}")
    return lines
