"""View-model'и планирования: телефон, рация, вечер, суд и ночной рейд.

Принципы:
- Ноль спойлеров и автоподсказок противоречий.
- Ноль сокращений в подписях для игрока.
"""

from __future__ import annotations

from dataclasses import dataclass


def format_night_label(day: int) -> str:
    return f"Ночь {max(1, int(day))}"


@dataclass(frozen=True)
class PhoneResidentVM:
    char_id: str
    name: str
    short_name: str
    profession: str
    in_queue: bool
    queue_pos: int  # 0 если не в очереди
    has_incident: bool
    questioned_today: bool
    cleared: bool
    intimidated: bool
    badge_text: str


def build_phone_residents(state, draft_queue: list[str]) -> list[PhoneResidentVM]:
    """Список абонентов для коммутатора — БЕЗ меток нестыковок и БЕЗ сокращений."""
    inc_visitors = {
        inc.visitor_id
        for inc in (getattr(state, "daily_incidents", ()) or ())
        if not getattr(inc, "resolved", False)
    }
    day = int(getattr(state, "day", 1) or 1)
    night_day = max(0, day - 1)
    questioned_ids = {
        f.speaker_id for f in (getattr(state, "facts", ()) or ()) if getattr(f, "day", -1) == night_day
    } | {
        c.char_id
        for c in getattr(state, "characters", {}).values()
        if getattr(c, "last_quip_day", -1) == day
        or getattr(c, "last_soul_talk_day", -1) == day
        or getattr(c, "intimidated_day", -1) == day
    }

    q_index = {cid: i + 1 for i, cid in enumerate(draft_queue)}
    out: list[PhoneResidentVM] = []
    for c in getattr(state, "characters", {}).values():
        if not getattr(c, "alive", True) or getattr(c, "exiled", False) or getattr(c, "in_kpz", False):
            continue
        has_inc = c.char_id in inc_visitors
        q_done = c.char_id in questioned_ids
        intim = bool(getattr(c, "intimidated_by_cult", False))
        cleared = bool(getattr(c, "cleared_by_alibi", False))

        badge = ""
        if has_inc:
            badge = "Заявление"
        elif intim:
            badge = "Напуган"
        elif cleared:
            badge = "Алиби"
        elif q_done:
            badge = "Опрошен"

        parts = str(getattr(c, "name", "") or c.char_id).split()
        out.append(
            PhoneResidentVM(
                char_id=c.char_id,
                name=c.name,
                short_name=parts[-1] if parts else str(c.char_id),
                profession=str(getattr(c, "profession", "") or ""),
                in_queue=c.char_id in q_index,
                queue_pos=q_index.get(c.char_id, 0),
                has_incident=has_inc,
                questioned_today=q_done,
                cleared=cleared,
                intimidated=intim,
                badge_text=badge,
            )
        )
    return out


def filter_phone_residents(items: list[PhoneResidentVM], mode: str) -> list[PhoneResidentVM]:
    """Фильтр абонентов: 'all' | 'incident' | 'unasked' | 'cleared'."""
    if mode == "incident":
        return [x for x in items if x.has_incident]
    if mode == "unasked":
        return [x for x in items if not x.questioned_today]
    if mode == "cleared":
        return [x for x in items if x.cleared]
    return list(items)


@dataclass(frozen=True)
class RadioAgentVM:
    agent_id: str
    title: str
    alive: bool
    order_summary: str


def build_radio_agents(state) -> list[RadioAgentVM]:
    chars = getattr(state, "characters", {})
    detectives = getattr(state, "detectives", {})
    out: list[RadioAgentVM] = []
    for aid, title in (("veteran", "Ветеран"), ("rookie", "Стажёр")):
        ag = detectives.get(aid)
        if not ag or not getattr(ag, "alive", False):
            out.append(RadioAgentVM(aid, title, False, "Выбыл из строя"))
            continue
        assigned = ""
        for h in (1, 2):
            o = getattr(ag, "orders", {}).get(h)
            if o and o.get("target_id") in chars:
                t_name = chars[o["target_id"]].name
                act = "обыск" if o.get("action") == "search" else "слежка"
                half_txt = "первая половина" if h == 1 else "вторая половина"
                fire = ", с оружием" if o.get("lethal") else ""
                assigned = f"{half_txt}, {act} — {t_name}{fire}"
                break
        out.append(RadioAgentVM(aid, title, True, assigned or "наряд не задан"))
    return out


@dataclass(frozen=True)
class RadioTargetVM:
    char_id: str
    name: str
    short_name: str
    has_key: bool
    assigned_text: str


def build_radio_targets(state) -> list[RadioTargetVM]:
    detectives = getattr(state, "detectives", {})
    out: list[RadioTargetVM] = []
    for c in getattr(state, "characters", {}).values():
        if not getattr(c, "alive", True) or getattr(c, "exiled", False):
            continue
        marks: list[str] = []
        for aid, full_title in (("veteran", "Ветеран"), ("rookie", "Стажёр")):
            ag = detectives.get(aid)
            if ag and getattr(ag, "alive", False):
                for h in (1, 2):
                    o = getattr(ag, "orders", {}).get(h)
                    if o and o.get("target_id") == c.char_id:
                        half_lbl = "первая половина" if h == 1 else "вторая половина"
                        marks.append(f"{full_title} ({half_lbl})")
        parts = str(getattr(c, "name", "") or c.char_id).split()
        out.append(
            RadioTargetVM(
                char_id=c.char_id,
                name=c.name,
                short_name=parts[-1] if parts else str(c.char_id),
                has_key=bool(getattr(c, "has_key", False)),
                assigned_text=", ".join(marks),
            )
        )
    return out
