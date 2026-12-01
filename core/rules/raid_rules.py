"""Готовность к ночному рейду, состав союзников и 3-этапное разрешение штурма."""

from core.config_access import get_game_config

from ..models.entities import GameState
from .relations import get_living_residents


def is_raid_ready(state: GameState) -> tuple[bool, str]:
    """Ночной рейд на капище доступен только в III акте / развязке (параметры из game_config.json)."""
    if state.raid_completed:
        return False, "Рейд уже проведён."

    bal = get_game_config().get("balance", {})
    req_day = int(bal.get("raid_unlock_day", 7))
    req_act = int(bal.get("raid_unlock_act", 3))
    req_ritual = int(bal.get("raid_unlock_ritual", 75))
    req_chapter = int(bal.get("raid_unlock_gromov_chapter", 7))

    late_enough = (
        state.day >= req_day
        or getattr(state, "act", 1) >= req_act
        or state.ritual_progress >= req_ritual
        or state.gromov_chapter >= req_chapter
    )
    if not late_enough:
        return (
            False,
            f"Выходить на штурм капища пока рано: рейд открывается в {req_act}-м акте "
            f"(с {req_day}-го дня или при угрозе обряда {req_ritual}%+). "
            "Собирайте улики, союзников и раскрывайте заговор в селе.",
        )

    if state.known_cult_site_ray > 0:
        return (
            True,
            f"Вычислен сектор капища (луч {state.known_cult_site_ray}). Отряд готов выходить на просеку!",
        )
    if len(state.proven_cult_ids) >= 2:
        return (
            True,
            f"Раскрыто достаточно сектантов и наступил {req_act}-й акт — пора брать капище штурмом!",
        )
    if state.gromov_chapter >= req_chapter or state.ritual_progress >= req_ritual:
        return True, "Критический этап расследования — пора идти на мельницу по следам Громова!"
    return (
        False,
        "Вычислите сектор капища (слежкой/очной ставкой) или доведите дело Громова до финальных глав.",
    )


def get_raid_allies(state: GameState) -> list[str]:
    """Список союзников, готовых пойти на ночной рейд к просеке."""
    allies: list[str] = []
    ranger = state.characters.get("ranger")
    if (
        ranger
        and ranger.alive
        and not ranger.exiled
        and not ranger.in_kpz
        and ranger.layer2_faction != "cult"
        and (ranger.player_relation >= 30 or getattr(ranger, "arc_outcome", "") == "helped")
    ):
        allies.append("Егерь Игнат (проводник с карабином)")

    vet = state.detectives.get("veteran")
    if vet and vet.alive:
        allies.append("Оперуполномоченный Илья")

    groom = state.characters.get("groom")
    if (
        groom
        and groom.alive
        and not groom.exiled
        and not groom.in_kpz
        and groom.layer2_faction != "cult"
        and getattr(groom, "arc_outcome", "") == "helped"
    ):
        allies.append("Конюх Антон (верховой дозор и след)")

    tractor = state.characters.get("tractor")
    if (
        tractor
        and tractor.alive
        and not tractor.exiled
        and not tractor.in_kpz
        and tractor.layer2_faction != "cult"
        and getattr(tractor, "arc_outcome", "") == "helped"
    ):
        allies.append("Тракторист Степан (трос и прожектор ДТ-75)")

    for c in state.characters.values():
        if (
            c.alive
            and not c.exiled
            and c.layer2_faction == "psycho"
            and c.psycho_revealed
            and c.player_relation >= 65
        ):
            allies.append(f"{c.name} (тайный боец с обрезом)")
            break

    for c in state.characters.values():
        if (
            c.alive
            and not c.exiled
            and c.gender == "F"
            and c.flirt_count >= 3
            and c.player_relation >= 60
        ):
            allies.append(f"{c.name} (подстраховка и фонарь)")
            break
    return allies


def has_secret_passage_lead(state: GameState) -> bool:
    """Проверяет, открыт ли потайной лаз в погреб через тетради Веры или кадры плёнки."""
    leads = getattr(state, "leads", {})
    nb = leads.get("lead_notebooks_1934")
    if nb and nb.discovered:
        return True
    lib = state.characters.get("librarian")
    if lib and getattr(lib, "arc_outcome", "") == "helped":
        return True
    return False


def step_raid_stage(
    state: GameState,
    action: str,
    site_name: str,
) -> dict:
    """Пошагово проводит 3 этапа финального ночного рейда.
    action:
      Stage 1: 'stealth' | 'tractor_light' | 'assault'
      Stage 2: 'shoot' | 'secret_tunnel' | 'bluff_surrender'
      Stage 3: 'rescue_gromov' | 'extinguish_oven'
    Возвращает dict с текстом, дельтой патронов/скрытности и флагом завершения.
    """
    cult_alive = [c for c in get_living_residents(state) if c.layer2_faction == "cult"]
    allies = get_raid_allies(state)
    secret_tunnel = has_secret_passage_lead(state)
    phase = getattr(state, "raid_phase", 0)

    if phase <= 1:
        state.raid_phase = 2
        if action == "stealth":
            state.raid_stealth = True
            has_guide = any("Егерь Игнат" in a or "Конюх Антон" in a for a in allies)
            bonus_txt = (
                "Проводник вывел группу низиной без единого хруста ветки."
                if has_guide
                else "Вы прошли просеку в темноте, не зажигая фонарей."
            )
            msg = f"[ЭТАП I · ПОДСТУПЫ] {bonus_txt} Часовые у {site_name.lower()} не заметили подхода."
            state.raid_log.append(msg)
            return {"done": False, "phase": 2, "log": msg}

        if action == "tractor_light":
            state.raid_stealth = False
            has_tractor = any("Степан" in a for a in allies)
            if has_tractor:
                msg = f"[ЭТАП I · ОСЛЕПЛЕНИЕ] Степан рванул ДТ-75 из-за ёлок и ударил прожектором по дверям {site_name.lower()} — сектанты шарахнулись в укрытие!"
                state.raid_stealth = True  # тактическое преимущество
            else:
                msg = "[ЭТАП I · ШУМ] Вы пошли напролом с карманным фонарём — на тропе сработала сигнальная банка, впереди захлопали засовы."
            state.raid_log.append(msg)
            return {"done": False, "phase": 2, "log": msg}

        state.raid_stealth = False
        msg = f"[ЭТАП I · ЛОБОВОЙ НАТИСК] Вы подняли отряд в открытую к {site_name.lower()}. Впереди у кирпичной кладки мелькнули тени."
        state.raid_log.append(msg)
        return {"done": False, "phase": 2, "log": msg}

    if phase == 2:
        state.raid_phase = 3
        if action == "shoot":
            used = min(state.bullets, 2 if len(cult_alive) >= 2 else 1)
            state.bullets -= used
            state.raid_shots += used
            if used > 0:
                msg = f"[ЭТАП II · ОГНЕВОЙ КОНТАКТ] Выстрелы из нагана ({used} патр.) прижали старшего у входа к печи — охрана сложила вилы и арматуру."
            else:
                msg = "[ЭТАП II · РУКОПАШНАЯ] Барабан нагана пуст! Пришлось броситься на сектантов врукопашную вместе с отрядом."
            state.raid_log.append(msg)
            return {"done": False, "phase": 3, "log": msg}

        if action == "secret_tunnel":
            if secret_tunnel:
                state.raid_stealth = True
                msg = "[ЭТАП II · ТАЙНЫЙ ХОД 1934 Г.] По чертежу из тетрадей Веры вы обошли засов через дымоходный лаз и вышли сектантам за спину!"
            else:
                msg = "[ЭТАП II · ЗАВАЛ] Пытались искать боковой лаз наугад, но наткнулись на осыпавшуюся кладку — пришлось брать дверь силой."
                state.raid_stealth = False
            state.raid_log.append(msg)
            return {"done": False, "phase": 3, "log": msg}

        # bluff_surrender
        if len(state.proven_cult_ids) >= 2 or len(allies) >= 2:
            msg = "[ЭТАП II · ПСИХОЛОГИЧЕСКИЙ НАЖИМ] Вы назвали имена заговорщиков и предъявили окружение — младшие дрогнули и отошли от устья печи!"
        else:
            state.raid_stealth = False
            msg = "[ЭТАП II · ОТКАЗ] Старший сектант не поверил угрозам и задвинул тяжёлый засов — пришлось вышибать дверь бревном."
        state.raid_log.append(msg)
        return {"done": False, "phase": 3, "log": msg}

    # Stage 3: Погреб, печь и финальный расчёт
    extra_bullet = 1 if (action == "extinguish_oven" and state.bullets > 0) else 0
    if extra_bullet:
        state.bullets -= 1
        state.raid_shots += 1
    state.raid_gromov_rescued = (action == "rescue_gromov") or secret_tunnel or (len(allies) >= 2)
    if action == "extinguish_oven":
        if extra_bullet:
            state.raid_log.append(
                "[ЭТАП III · СРЫВ ЗАСЛОНКИ] Выстрелом вы сбили запорный клин печной тяги — жаром и паром отбросило старшего от чана."
            )
        else:
            state.raid_log.append(
                "[ЭТАП III · ЗАЛИВ ПЕЧИ] Отряд опрокинул кадки с рассолом и водой прямо в топку — густой пар ослепил сектантов даже без единого патрона!"
            )
    if state.raid_gromov_rescued:
        state.raid_log.append(
            "[ЭТАП III · ПОГРЕБ] С каменного свода капает сладковатый конденсат. "
            "У опарного чана вы нашли Громова живым — его держали на сладкой болтушке, как закваску для Первого Хлеба!"
        )
    else:
        state.raid_log.append(
            "[ЭТАП III · ПЕЧЬ] Из глубины подклета тянет сладковатым душным паром: сектанты уже готовили "
            "живую закваску для Первого Хлеба, пока отряд не сбил засов."
        )
    return {
        "done": True,
        "phase": 3,
        "action": action,
        "allies_count": len(allies),
        "cult_alive_count": len(cult_alive),
        "secret_tunnel": secret_tunnel,
        "used_bullets": state.raid_shots,
        "stealth_approach": state.raid_stealth,
    }
