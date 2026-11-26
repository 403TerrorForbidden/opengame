from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple
from .relations import get_living_residents
from ..models.entities import GameState


@dataclass(frozen=True)
class EndingDefinition:
    """Единый декларативный реестр концовок: заголовки, тексты, акцент, достижения и кастомные иллюстрации."""

    code: str
    title: str
    default_summary: str
    is_victory: bool
    accent_key: str  # "baize" | "red_dim"
    image_files: Tuple[str, ...] = ()
    fallback_images: Tuple[str, ...] = ()
    image_caption: str = "ФОТОДОКУМЕНТ К ДЕЛУ № 14/86"


ENDING_CATALOG: Dict[str, EndingDefinition] = {
    "victory_cult_destroyed_gromov_saved": EndingDefinition(
        code="victory_cult_destroyed_gromov_saved",
        title="ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · ЛЕЙТЕНАНТ ГРОМОВ СПАСЁН",
        default_summary=(
            "Все трое сектантов обезврежены. Тайная печь на просеке потушена до первого наста — и в каменном "
            "подклете открылась страшная правда: Громова держали живым на сладкой сусловатой болтушке, чтобы его "
            "кровь и тело стали живой закваской для Первого Хлеба. Вы вытащили напарника живым и спасли «Зарю-12»."
        ),
        is_victory=True,
        accent_key="baize",
        image_files=(
            "endings/victory_cult_destroyed_gromov_saved.png",
            "endings/victory_cult_destroyed_gromov_saved.jpg",
            "endings/victory_gromov_saved.png",
            "endings/victory_gromov_saved.jpg",
            "desk_ready/ending_victory_gromov_saved.png",
        ),
        fallback_images=("endings/victory_default.png", "endings/victory_default.jpg"),
        image_caption="АРХИВНОЕ ФОТО: ОСВОБОЖДЕНИЕ ЛЕЙТЕНАНТА ГРОМОВА",
    ),
    "victory_cult_destroyed": EndingDefinition(
        code="victory_cult_destroyed",
        title="ПОСТАНОВЛЕНИЕ: ДЕЛО ЗАКРЫТО · КУЛЬТ ЛИКВИДИРОВАН",
        default_summary=(
            "Все трое фанатиков обезврежены, каменная печь Первого Хлеба разрушена. В чане у самого устья "
            "обнаружили полуживого Громова — сектанты уже перевели его на сладкую закваску, готовя из участкового "
            "живые дрожжи обряда. Посёлок «Заря-12» спасён, а записки Громова легли в основу трибунала."
        ),
        is_victory=True,
        accent_key="baize",
        image_files=(
            "endings/victory_cult_destroyed.png",
            "endings/victory_cult_destroyed.jpg",
            "desk_ready/ending_victory_cult.png",
        ),
        fallback_images=("endings/victory_default.png", "endings/victory_default.jpg"),
        image_caption="АРХИВНОЕ ФОТО: ЛИКВИДАЦИЯ КАПИЩА НА ПРОСЕКЕ",
    ),
    "victory_bloody_purge": EndingDefinition(
        code="victory_bloody_purge",
        title="ПОСТАНОВЛЕНИЕ: КУЛЬТ СЛОМЛЕН · НАЗНАЧЕНО СЛУЖЕБНОЕ РАЗБИРАТЕЛЬСТВО",
        default_summary=(
            "Ячейка Культа уничтожена, а страшная тайна закваски в мельничной печи пресечена, но бессудная "
            "стрельба в дежурке не осталась незамеченной. Районная прокуратура открыла проверку ваших методов."
        ),
        is_victory=True,
        accent_key="red_dim",
        image_files=(
            "endings/victory_bloody_purge.png",
            "endings/victory_bloody_purge.jpg",
            "desk_ready/ending_victory_purge.png",
        ),
        fallback_images=("endings/victory_default.png", "endings/victory_default.jpg"),
        image_caption="ПРОТОКОЛ ОСМОТРА: ПРЕВЫШЕНИЕ ПОЛНОМОЧИЙ",
    ),
    "defeat_ritual_complete": EndingDefinition(
        code="defeat_ritual_complete",
        title="ПОСТАНОВЛЕНИЕ: РИТУАЛ ЗАВЕРШЁН · СВЯЗЬ С «ЗАРЁЙ-12» ПОТЕРЯНА",
        default_summary=(
            "Печь разожгли перед первыми заморозками, спустив живую закваску из тела Громова в общий чан. "
            "Над тайгой поднялся сладковатый пар, а утренний патруль нашёл пустые избы и ещё тёплый чёрный каравай на столе сельсовета."
        ),
        is_victory=False,
        accent_key="red_dim",
        image_files=(
            "endings/defeat_ritual_complete.png",
            "endings/defeat_ritual_complete.jpg",
            "desk_ready/ending_defeat_ritual.png",
        ),
        fallback_images=("endings/defeat_default.png", "endings/defeat_default.jpg"),
        image_caption="СНИМОК ПАТРУЛЯ: ПУСТОЙ СЕЛЬСОВЕТ «ЗАРИ-12»",
    ),
    "defeat_council_shame": EndingDefinition(
        code="defeat_council_shame",
        title="ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
        default_summary=(
            "Совет деревни двумя третями голосов потребовал вашего немедленного отстранения. "
            "Приказ подшит в дело, печать поставлена."
        ),
        is_victory=False,
        accent_key="red_dim",
        image_files=(
            "endings/defeat_council_shame.png",
            "endings/defeat_council_shame.jpg",
            "desk_ready/ending_defeat_council.png",
        ),
        fallback_images=("endings/defeat_default.png", "endings/defeat_default.jpg"),
        image_caption="ВЫПИСКА ИЗ ПРОТОКОЛА ЗАСЕДАНИЯ СОВЕТА",
    ),
    "defeat_shame_exile": EndingDefinition(
        code="defeat_shame_exile",
        title="ПОСТАНОВЛЕНИЕ: ОТСТРАНЁН РЕШЕНИЕМ СОВЕТА",
        default_summary="Больше двух третей жителей выступили против ваших методов.",
        is_victory=False,
        accent_key="red_dim",
        image_files=(
            "endings/defeat_shame_exile.png",
            "endings/defeat_shame_exile.jpg",
        ),
        fallback_images=("endings/defeat_default.png", "endings/defeat_default.jpg"),
        image_caption="ВЫПИСКА О СНЯТИИ С ДОЛЖНОСТИ",
    ),
    "defeat_village_revolt": EndingDefinition(
        code="defeat_village_revolt",
        title="ПОСТАНОВЛЕНИЕ: БУНТ ПОСЁЛКА",
        default_summary="Разъярённая толпа взяла дежурную часть штурмом после ваших расправ.",
        is_victory=False,
        accent_key="red_dim",
        image_files=(
            "endings/defeat_village_revolt.png",
            "endings/defeat_village_revolt.jpg",
            "desk_ready/ending_defeat_revolt.png",
        ),
        fallback_images=("endings/defeat_default.png", "endings/defeat_default.jpg"),
        image_caption="ДОНЕСЕНИЕ О БЕСПОРЯДКАХ В «ЗАРЕ-12»",
    ),
    "defeat_raid_failed": EndingDefinition(
        code="defeat_raid_failed",
        title="ПОСТАНОВЛЕНИЕ: НОЧНОЙ РЕЙД СОРВАН · ОБРЯД ЗАВЕРШЁН",
        default_summary=(
            "На лесной просеке группе не хватило огневой мощи и поддержки. "
            "Печь разгорелась в полную силу до рассвета — Первый Хлеб поставили на живой закваске Громова."
        ),
        is_victory=False,
        accent_key="red_dim",
        image_files=(
            "endings/defeat_raid_failed.png",
            "endings/defeat_raid_failed.jpg",
            "desk_ready/ending_defeat_raid.png",
        ),
        fallback_images=("endings/defeat_default.png", "endings/defeat_default.jpg"),
        image_caption="СНИМОК С ЛЕСНОЙ ПРОСЕКИ ПОСЛЕ СРЫВА ШТУРМА",
    ),
}


def get_ending_definition(ending_code: Optional[str]) -> Optional[EndingDefinition]:
    if not ending_code:
        return None
    return ENDING_CATALOG.get(ending_code)


def get_ending_image_candidates(ending_code: Optional[str]) -> List[str]:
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


def evaluate_end_condition(state: GameState) -> Optional[Tuple[str, str]]:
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
) -> Tuple[bool, str, str]:
    """Рассчитывает исход финального ночного рейда на капище и возвращает (успех, код, сводка)."""
    tunnel_bonus = 2 if getattr(state, "raid_gromov_rescued", False) else 0
    oven_douse_bonus = 2 if any("ЗАЛИВ ПЕЧИ" in ln for ln in getattr(state, "raid_log", [])) else 0
    power = used_bullets * 2 + allies_count * 2 + (2 if stealth_approach else 1) + tunnel_bonus + oven_douse_bonus
    resistance = cult_alive_count * 2 + (1 if state.ritual_progress >= 80 else 0)

    if power >= resistance or cult_alive_count == 0:
        gromov_saved = (
            (state.ritual_progress < 85 or getattr(state, "raid_gromov_rescued", False))
            and len(state.unjustified_victims) == 0
        )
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


def compute_character_epilogues(state: GameState) -> List[str]:
    """Собирает персональные эпилоги для всех 11 жителей по итогам их личных арок и финала."""
    from data.dialogues import PERSONAL_ARCS

    lines: List[str] = []
    for cid, ch in state.characters.items():
        if not ch.alive:
            lines.append(f"• {ch.name}: погиб(ла) в ходе октябрьских событий 1986 года.")
            continue
        if ch.exiled:
            lines.append(f"• {ch.name}: выдворен(а) из «Зари-12» по постановлению Совета.")
            continue
        if ch.layer2_faction == "cult":
            lines.append(f"• {ch.name} ({ch.layer2_role}): арестован(а) и этапирован(а) в областной следственный изолятор.")
            continue

        arc = PERSONAL_ARCS.get(cid, {})
        eps = arc.get("epilogues", {})
        outcome = getattr(ch, "arc_outcome", "") or "default"
        text = eps.get(outcome) or eps.get("default") or f"{ch.name}: остался(ась) зимовать в посёлке."
        lines.append(f"• {text}")
    return lines

