"""View-model'и для досье жителей, журнала Громова и сводки Совета.

ВАЖНО: никаких авто-подсказок нестыковок. Игрок ищет противоречия сам —
на карточках показываются только собственные пометки игрока и уже
подтверждённые факты (уличение / алиби / КПЗ).
"""

from __future__ import annotations

from dataclasses import dataclass

from core.gender import gender_form

RAY_LABELS = {1: "Запад", 2: "Север", 3: "Восток"}
RAY_LABELS_FULL = {
    1: "Западная чаща",
    2: "Северная просека",
    3: "Восточная старая мельница",
}


def format_player_tag_label(char, proven_cult_ids) -> tuple[str, str]:
    """Короткая подпись пометки и её тон ('proven'|'cult'|'suspect'|'cleared'|'')."""
    if char.char_id in (proven_cult_ids or ()):
        return (gender_form(char, "Уличён", "Уличена"), "proven")
    tag = getattr(char, "player_tag", "") or ""
    if tag == "cult":
        return (gender_form(char, "Сектант", "Сектантка"), "cult")
    if tag == "suspect":
        return ("Под подозрением", "suspect")
    if tag == "cleared" or getattr(char, "cleared_by_alibi", False):
        return ("Алиби", "cleared")
    return ("", "")


def format_resident_status(char) -> str:
    """Короткий статус жителя простым русским языком."""
    if not getattr(char, "alive", True):
        return gender_form(char, "погиб", "погибла")
    if getattr(char, "exiled", False):
        return gender_form(char, "изгнан", "изгнана")
    if getattr(char, "in_kpz", False):
        return "в КПЗ"
    return str(getattr(char, "profession", "") or "житель")


def format_clue_expertise(clue) -> str:
    """Кто и в какой области проверил вещдок."""
    if getattr(clue, "verified_by_archivist", None) is None:
        return ""
    domain = str(getattr(clue, "verified_by_domain", "") or "")
    name = str(getattr(clue, "verified_by_name", "") or "").strip()
    role = {
        "nature": "генетиком",
        "documents": "библиотекарем",
        "body": "фельдшером",
    }.get(domain, "")
    if role and name:
        return f"Проверено {role} — {name}"
    if role:
        return f"Проверено {role}"
    if name:
        return f"Проверено: {name}"
    return ""


def format_clue_expert_badge(clue) -> str:
    """Короткая метка эксперта для узких строк списка."""
    if getattr(clue, "verified_by_archivist", None) is None:
        return ""
    domain = str(getattr(clue, "verified_by_domain", "") or "")
    return {
        "nature": "Генетик",
        "documents": "Библиотекарь",
        "body": "Фельдшер",
    }.get(domain, "Эксперт" if getattr(clue, "verified_by_name", "") else "")


def format_clue_verdict(clue, include_expert: bool = True) -> str:
    """Статус проверки вещдока без скобочных кодов."""
    ver = getattr(clue, "verified_by_archivist", None)
    if ver is True:
        status = "Подлинник"
    elif ver is False:
        status = "Фальшивка"
    else:
        return "Не проверена"
    if include_expert:
        expertise = format_clue_expertise(clue)
        if expertise:
            return f"{status} · {expertise}"
    return status


@dataclass(frozen=True)
class DossierCardVM:
    char_id: str
    name: str
    short_name: str
    profession: str
    status: str
    tag_label: str
    tag_tone: str
    has_key: bool
    is_available: bool
    house_label: str
    ray_label: str


def build_dossier_cards(state) -> list[DossierCardVM]:
    """Список карточек жителей без каких-либо подсказок о противоречиях."""
    proven = set(getattr(state, "proven_cult_ids", ()) or ())
    cards: list[DossierCardVM] = []
    for c in getattr(state, "characters", {}).values():
        tag_label, tag_tone = format_player_tag_label(c, proven)
        parts = str(getattr(c, "name", "") or c.char_id).split()
        short_name = parts[-1] if parts else str(c.char_id)
        is_avail = bool(
            getattr(c, "alive", True)
            and not getattr(c, "exiled", False)
            and not getattr(c, "in_kpz", False)
        )
        cards.append(
            DossierCardVM(
                char_id=c.char_id,
                name=c.name,
                short_name=short_name,
                profession=str(getattr(c, "profession", "") or ""),
                status=format_resident_status(c),
                tag_label=tag_label,
                tag_tone=tag_tone,
                has_key=bool(getattr(c, "has_key", False)),
                is_available=is_avail,
                house_label=str(getattr(c, "house_label", "") or ""),
                ray_label=RAY_LABELS.get(getattr(c, "house_ray", 0), "Центр"),
            )
        )
    return cards


@dataclass(frozen=True)
class GromovChapterVM:
    chapter: int
    title: str
    note: str
    unlocked: bool


def build_gromov_chapters(state, chapters_data: dict) -> list[GromovChapterVM]:
    unlocked = max(0, min(8, int(getattr(state, "gromov_chapter", 0) or 0)))
    out: list[GromovChapterVM] = []
    for ch_num in range(1, 9):
        raw = chapters_data.get(ch_num, {"title": f"Глава {ch_num}", "note": ""})
        is_open = ch_num <= unlocked
        out.append(
            GromovChapterVM(
                chapter=ch_num,
                title=str(raw.get("title", f"Глава {ch_num}")) if is_open else "Не найдена",
                note=str(raw.get("note", "")) if is_open else "",
                unlocked=is_open,
            )
        )
    return out


def build_board_summary(state) -> dict:
    """Сводка для доски расследования: 3 слота культа, сектор, алиби, пометки."""
    chars = getattr(state, "characters", {})
    proven_ids = list(getattr(state, "proven_cult_ids", ()) or ())
    proven_names = [chars[cid].name for cid in proven_ids if cid in chars]
    tagged_suspects = [
        c.name for c in chars.values() if getattr(c, "player_tag", "") in ("suspect", "cult")
    ]
    cleared_names = [
        c.name
        for c in chars.values()
        if getattr(c, "player_tag", "") == "cleared" or getattr(c, "cleared_by_alibi", False)
    ]
    ray = getattr(state, "known_cult_site_ray", None)
    sector = RAY_LABELS_FULL.get(ray, "Не подтверждён")
    return {
        "act": int(getattr(state, "act", 1) or 1),
        "proven_names": proven_names,
        "tagged_suspects": tagged_suspects,
        "cleared_names": cleared_names,
        "sector": sector,
        "gromov_unlocked": int(getattr(state, "gromov_chapter", 0) or 0),
        "leverage_notes": list(getattr(state, "council_leverage_notes", ()) or ()),
    }
