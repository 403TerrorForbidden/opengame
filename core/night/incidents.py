"""Генерация входящих жалоб и заявлений на дневную смену."""

import random

from ..gender import gender_form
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

    # 1.5 Акт 2+: редкий «именной» инцидент — житель предлагает раскрыть нераскрытую зацепку
    if state.act >= 2 and len(incidents) < 2 and random.random() < 0.25:
        from ..night.story_director import seed_story_leads

        seed_story_leads(state)
        undiscovered = [ld for ld in state.leads.values() if not ld.discovered]
        tip_vis = next((c for c in living if c.char_id not in used_visitors), None)
        if undiscovered and tip_vis:
            lead = random.choice(undiscovered)
            used_visitors.add(tip_vis.char_id)
            incidents.append(
                WindowIncident(
                    incident_id=f"inc_tip_d{state.day}_{tip_vis.char_id}",
                    visitor_id=tip_vis.char_id,
                    subject_id="",
                    kind="lead_tip",
                    title="Тихий разговор о странном",
                    text=(
                        f"Товарищ уполномоченный, у меня к вам дело, не для протокола. Про «{lead.title}» я знаю "
                        f"кое-что — и расскажу, только дайте слово, что без огласки. Внесёте в журнал?"
                    ),
                    accept_label="Внести зацепку в дело",
                    reject_label="Отказаться от слухов",
                    target_lead_id=lead.lead_id,
                )
            )

    # 2. Бытовая жалоба / спор о пропаже припасов или шуме ночью
    pool = [c for c in living if c.char_id not in used_visitors]
    if len(pool) >= 2:
        vis = random.choice(pool)
        subj = random.choice([c for c in living if c.char_id != vis.char_id])
        kind_pool = ["theft_report", "noise_complaint", "fuel_dispute"]
        if state.act >= 2:
            kind_pool += ["strange_books", "sweet_taste"]
        if state.act >= 3:
            kind_pool += ["ash_hands", "night_baking"]
        kind = random.choice(kind_pool)
        target_ray = 0
        if kind == "theft_report":
            txt = (
                f"У меня из сеней пропали две пачки свечей и моток шпагата! Я на «{subj.name}» не тычу пальцем, "
                f"но именно "
                f"{gender_form(subj, 'он', 'она')} вчера "
                f"{gender_form(subj, 'крутился', 'крутилась')} рядом. "
                "Выдадите ордер на проверку или спишете в архив?"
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
        elif kind == "strange_books":
            txt = (
                f"У «{subj.name}» в избе пахнет воском, а на полке — тетрадки с крестиками, словно из дела "
                f"тридцать четвёртого года! Я такие в школе "
                f"{gender_form(vis, 'видел', 'видела')} один раз. "
                "Ордер на осмотр дадите?"
            )
            acc = f"Занести в журнал (на {subj.name})"
            rej = "Книги — не дело милиции"
            title = "Донос о странных тетрадях и свечах"
        elif kind == "sweet_taste":
            txt = (
                f"У половины деревни во рту стоит приторный привкус горелого сахара, и люди грехотят на "
                f"«{subj.name}» — мол, "
                f"{gender_form(subj, 'он', 'она')} в муку что-то мешает! "
                "Совет шепчется, а мне спокойно нет."
            )
            acc = f"Взять на заметку (на {subj.name})"
            rej = "Привкус — от болтушки, не паниковать"
            title = "Паника из-за сладкого привкуса"
        elif kind == "ash_hands":
            txt = (
                f"Я утром у колодца "
                f"{gender_form(vis, 'спросил', 'спросила')} время — "
                f"а у «{subj.name}» рукава в печёной золе и "
                f"под ногтями чёрно! Это не от самовара, я знаю золу. Примите заявление!"
            )
            acc = f"Занести заявление (на {subj.name})"
            rej = "Зола — от каменной печки, отмазать"
            title = "Заявление о золе на рукавах"
        elif kind == "night_baking":
            txt = (
                "Хозяйка с фермы в третьей десятом видела свет у старой мельницы и слышала гуденье, "
                "как будто печь топят! А на утро ни дыма, ни следа. Выставьте дозор на северную просеку!"
            )
            acc = "Выставить дозор (луч 2)"
            rej = "Не раздувать панику"
            title = "Сигнал о ночном гуденье у мельницы"
            target_ray = 2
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
