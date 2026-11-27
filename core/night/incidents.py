"""Генерация входящих жалоб и заявлений на дневную смену."""

import random

from ..models.entities import GameState, WindowIncident
from ..rules import get_living_residents


def generate_daily_incidents(state: GameState) -> list[WindowIncident]:
    """Генерирует 1-2 входящие жалобы/заявления у окошка на текущую смену."""
    state.daily_incidents.clear()
    living = [c for c in get_living_residents(state) if not c.in_kpz]
    if len(living) < 3:
        return []

    incidents: list[WindowIncident] = []
    used_visitors: set[str] = set()

    # 1. Если у кого-то из живых есть враг — возможен навет или конфликт на почве личной неприязни
    enemy_pair = next(
        (
            (c, state.characters[c.enemy_ids[0]])
            for c in living
            if c.enemy_ids
            and c.enemy_ids[0] in state.characters
            and state.characters[c.enemy_ids[0]].alive
            and not state.characters[c.enemy_ids[0]].exiled
        ),
        None,
    )
    if enemy_pair:
        vis, subj = enemy_pair
        used_visitors.add(vis.char_id)
        incidents.append(
            WindowIncident(
                incident_id=f"inc_d{state.day}_{vis.char_id}",
                visitor_id=vis.char_id,
                subject_id=subj.char_id,
                kind="enemy_accusation",
                title="Заявление о подозрительном поведении",
                text=(
                    f"Товарищ уполномоченный, примите устное заявление! «{subj.name}» вчера в сумерках "
                    f"крутился у лесной тропы с мешком — проверьте его избу, пока не поздно!"
                ),
                accept_label=f"Занести в журнал (на {subj.name})",
                reject_label="Отклонить навет как голословный",
            )
        )

    # 2. Бытовая жалоба / спор о пропаже припасов или шуме ночью
    pool = [c for c in living if c.char_id not in used_visitors]
    if len(pool) >= 2:
        vis = random.choice(pool)
        subj = random.choice([c for c in living if c.char_id != vis.char_id])
        kind = random.choice(["theft_report", "noise_complaint", "fuel_dispute"])
        target_ray = 0
        if kind == "theft_report":
            txt = (
                f"У меня из сеней пропали две пачки свечей и моток шпагата! Я на «{subj.name}» не тычу пальцем, "
                f"но именно он(а) вчера крутился(ась) рядом. Выдадите ордер на проверку или спишете в архив?"
            )
            acc = f"Оформить сигнал на {subj.name}"
            rej = "Списать как бытовую пропажу"
            title = "Заявление о мелкой краже"
        elif kind == "noise_complaint":
            target_ray = random.choice((1, 2, 3))
            sector_txt = {
                1: "на западной тропе за сараями",
                2: "на северной просеке за фермой",
                3: "на восточной дороге к мельнице",
            }[target_ray]
            txt = (
                f"Всю ночь {sector_txt} скрипела телега и мелькал фонарь. Люди шепчутся про просеку. "
                f"Если пошлёте наряд в этот сектор, я дам вам запасной ключ от своей кладовой для осмотра."
            )
            acc = f"Выставить дозор (луч {target_ray})"
            rej = "Не раздувать панику"
            title = f"Сигнал о ночном шуме (луч {target_ray})"
        else:
            txt = (
                f"Склад пустеет, солярки в обрез, а «{subj.name}» таскает что-то ночами мимо конторы! "
                f"Помогите выбить канистру — или разберитесь с этим дельцом сами."
            )
            acc = "Взять под расписку в работу"
            rej = "Отказать — не дело милиции"
            title = "Спор о совхозном имуществе"

        incidents.append(
            WindowIncident(
                incident_id=f"inc2_d{state.day}_{vis.char_id}",
                visitor_id=vis.char_id,
                subject_id=subj.char_id,
                kind=kind,
                title=title,
                text=txt,
                accept_label=acc,
                reject_label=rej,
                target_ray=target_ray,
            )
        )

    state.daily_incidents = incidents
    return incidents
