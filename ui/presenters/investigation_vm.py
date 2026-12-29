"""View-model'и допроса, стола сверки показаний и очной ставки.

ПРИНЦИП: никаких подсказок о нестыковках! Ни в карточках показаний, ни в
сортировке очной ставки, ни в бейджах. Метка «Сверено» или «Опровержено»
появляется ТОЛЬКО после того, как игрок сам зафиксировал противоречие.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class EmptyWindowVM:
    title: str
    body: str
    cta_label: str
    cta_action: str  # "open_phone" | "next_visitor" | "end_day"


def build_empty_window_vm(state, daily_call_limit: int = 6) -> EmptyWindowVM:
    """Понятная карточка для пустого окошка вместо исчезающего тоста."""
    used = max(0, int(getattr(state, "calls_used_today", 0) or 0))
    remaining = max(0, int(daily_call_limit) - used)
    queue = list(getattr(state, "call_queue", ()) or ())
    if queue:
        nxt_id = queue[0]
        ch = getattr(state, "characters", {}).get(nxt_id)
        name = ch.name if ch else "следующего жителя"
        return EmptyWindowVM(
            title="В очереди ждёт свидетель",
            body=f"Следующий по вызову: {name}. Нажмите, чтобы пригласить к окошку.",
            cta_label="Пригласить в окошко",
            cta_action="next_visitor",
        )
    if remaining <= 0:
        return EmptyWindowVM(
            title="Лимит вызовов на смену исчерпан",
            body="Все звонки на сегодня использованы. Можно изучить дело или перейти к вечеру.",
            cta_label="Завершить смену",
            cta_action="end_day",
        )
    return EmptyWindowVM(
        title="Окошко пусто",
        body=f"Откройте телефон дежурного и соберите очередь вызовов (доступно звонков: {remaining}).",
        cta_label="Открыть телефон",
        cta_action="open_phone",
    )


def build_tactic_disabled_reason(action_id: str, state, visitor) -> str:
    """Короткая человеческая причина, почему действие недоступно."""
    if visitor is None:
        return "Сначала вызовите жителя"
    actions_left = int(getattr(state, "visitor_actions_left", 0) or 0)
    if action_id != "kpz" and actions_left <= 0:
        return "Нет вопросов к этому посетителю"
    if action_id == "bribe_vodka" and int(getattr(state, "vodka", 0) or 0) <= 0:
        return "Нет водки"
    if action_id == "gift" and not getattr(state, "gifts", None):
        return "Нет подарков"
    if action_id == "flirt" and getattr(visitor, "gender", "") != "F":
        return "Только с женщинами"
    has_clues = any(
        getattr(c, "discovered_by_player", False) for c in getattr(state, "clues", {}).values()
    )
    if action_id in ("show_clue", "verify_clue", "give_clue", "blackmail") and not has_clues:
        return "Нет улик"
    has_leads = any(getattr(ld, "discovered", False) for ld in getattr(state, "leads", {}).values())
    if action_id == "show_lead" and not has_leads:
        return "Нет зацепок"
    if action_id == "confront" and not getattr(state, "facts", None):
        return "Нет записей"
    return ""


@dataclass(frozen=True)
class ClipFactVM:
    fact_id: str
    subject_id: str
    subject_name: str
    day: int
    summary: str
    compromised: bool
    player_verified_tag: str  # "" | "Сверено" | "Опровержено" | "Выжжено"
    selected: bool


def build_comparison_facts(
    state,
    filter_cid: str | None = None,
    selected_ids: list[str] | tuple[str, ...] = (),
) -> list[ClipFactVM]:
    """Карточки показаний для стола сверки — строго без авто-подсветки нестыковок."""
    chars = getattr(state, "characters", {})
    checked_targets = set(getattr(state, "contradiction_targets", ()) or ())
    sel_set = set(selected_ids)
    raw = list(reversed(getattr(state, "facts", ()) or ()))
    if filter_cid and filter_cid in chars:
        raw = [f for f in raw if getattr(f, "subject_id", "") == filter_cid]

    out: list[ClipFactVM] = []
    for f in raw:
        compromised = bool(getattr(f, "compromised", False))
        sid = str(getattr(f, "subject_id", "") or "")
        ch = chars.get(sid)
        sname = ch.name.split()[-1] if ch and getattr(ch, "name", "") else sid
        if compromised:
            tag = "Выжжено"
        elif int(getattr(f, "doubt", 0) or 0) >= 2:
            tag = "Опровержено"
        elif sid in checked_targets:
            # Только уже зафиксированное самим игроком противоречие.
            tag = "Сверено"
        else:
            tag = ""
        out.append(
            ClipFactVM(
                fact_id=f.fact_id,
                subject_id=sid,
                subject_name=sname,
                day=int(getattr(f, "day", 0) or 0),
                summary=str(getattr(f, "summary", "") or ""),
                compromised=compromised,
                player_verified_tag=tag,
                selected=(f.fact_id in sel_set) and not compromised,
            )
        )
    return out


def build_fact_rows_for_confront(state, visitor) -> list[dict]:
    """Список записей для очной ставки: сначала о текущем посетителе, затем по свежести.

    НИКАКОЙ сортировки «нестыковки вперёд» и НИКАКИХ меток нестыковок!
    """
    vid = getattr(visitor, "char_id", "") if visitor is not None else ""
    facts = list(getattr(state, "facts", ()) or ())
    ordered = sorted(
        facts,
        key=lambda f: (
            0 if getattr(f, "subject_id", "") == vid else 1,
            -int(getattr(f, "day", 0) or 0),
        ),
    )
    chars = getattr(state, "characters", {})
    rows: list[dict] = []
    for f in ordered:
        sid = str(getattr(f, "subject_id", "") or "")
        ch = chars.get(sid)
        rows.append(
            {
                "fact_id": f.fact_id,
                "subject_id": sid,
                "subject_name": ch.name if ch else sid,
                "day": int(getattr(f, "day", 0) or 0),
                "summary": str(getattr(f, "summary", "") or ""),
                "compromised": bool(getattr(f, "compromised", False)),
            }
        )
    return rows
