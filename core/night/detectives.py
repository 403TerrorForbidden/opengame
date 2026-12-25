"""Ночные действия двух следователей: слежка и обыски."""

import random

from ..gender import gender_form
from ..models.entities import Character, Clue, GameState, StatementFact
from ..rules import clamp, mark_faction_quarrel, shift_faction_relation
from .world import direction_label


def run_detective_actions(
    state: GameState,
    schedules: dict[str, dict[int, tuple[int, str, str]]],
    living: list[Character],
) -> list[str]:
    """Исполняет приказы следователей и возвращает записи ночного отчёта."""
    logs: list[str] = []
    # 3. Действия двух следователей
    for agent in state.detectives.values():
        if not agent.alive:
            continue
        for half in (1, 2):
            order = agent.orders.get(half)
            if not order or not order.get("target_id"):
                continue
            target = state.characters.get(order["target_id"])
            if not target or not target.alive or target.exiled:
                continue

            t_ray, t_loc, t_label = schedules.get(target.char_id, {}).get(
                half, (target.house_ray, "home", f"Дома ({target.home_locative})")
            )
            dir_str = direction_label(t_ray)

            if order["action"] == "tail":
                if t_loc == "kpz":
                    logs.append(
                        f"{agent.name} ({half} пол.): {target.name} "
                        f"{gender_form(target, 'просидел', 'просидела')} в КПЗ."
                    )
                else:
                    fact = StatementFact(
                        fact_id=f"det_{agent.agent_id}_{target.char_id}_d{state.day}_h{half}",
                        speaker_id=agent.agent_id,
                        subject_id=target.char_id,
                        day=state.day,
                        half=half,
                        ray=t_ray,
                        location_type=t_loc,
                        summary=(
                            f"[{agent.name}] "
                            f"{gender_form(agent, 'Зафиксировал', 'Зафиксировала')} "
                            f"({dir_str}): {target.name} — {t_label}"
                        ),
                    )
                    state.facts.append(fact)
                    logs.append(
                        f"{agent.name} ({half} пол.): "
                        f"{gender_form(agent, 'проследил', 'проследила')} за {target.name} "
                        f"({dir_str}) — {t_label}."
                    )

                    if t_loc in ("shrine", "bakery", "glade"):
                        clue_id = f"tail_cult_{target.char_id}_d{state.day}_h{half}"
                        if clue_id not in state.clues:
                            clue_title = f"Рапорт слежки: {target.name} ({t_label})"
                            state.clues[clue_id] = Clue(
                                clue_id=clue_id,
                                target_id=target.char_id,
                                category="explicit_cult",
                                title=clue_title,
                                description=(
                                    f"{agent.name} "
                                    f"{gender_form(agent, 'зафиксировал', 'зафиксировала')} "
                                    f"визит на точку культа в {half}-ю пол. ночи."
                                ),
                                inspect_detail="Официальный рапорт оперативника с координатами сектора и временем.",
                                discovered_by_player=True,
                                day=state.day,
                            )
                            state.proven_cult_ids.add(target.char_id)
                            if (
                                not hasattr(state, "sector_sightings")
                                or state.sector_sightings is None
                            ):
                                state.sector_sightings = {}
                            state.sector_sightings[t_ray] = state.sector_sightings.get(t_ray, 0) + 1
                            sightings_here = state.sector_sightings[t_ray]
                            if (
                                sightings_here >= 2
                                or len(state.proven_cult_ids) >= 2
                                or state.gromov_chapter >= 5
                            ):
                                state.known_cult_site_ray = t_ray
                                logs.append(
                                    f"СЕКТОР КАПИЩА ПОДТВЕРЖДЁН! Повторная слежка вывела группу на луч {t_ray}."
                                )
                            else:
                                logs.append(
                                    f"НАВОДКА ПО ЛУЧУ {t_ray}: нужна повторная проверка сектора для точного выхода к печи."
                                )
                            finding = (
                                f"{agent.name} "
                                f"{gender_form(agent, 'засёк', 'засекла')} "
                                f"на точке культа ({target.name}): «{clue_title}»"
                            )
                            state.last_night_findings.append(finding)
                            logs.append(
                                f"ЖЕЛЕЗНАЯ УЛИКА! {agent.name} "
                                f"{gender_form(agent, 'задокументировал', 'задокументировала')} "
                                f"участие {target.name} в обряде!"
                            )

                    notice_chance = 0.22 + target.intelligence * 0.035
                    if agent.agent_id == "rookie":
                        notice_chance *= 0.55

                    if random.random() < notice_chance:
                        target.player_relation = clamp(target.player_relation - 25)
                        logs.append(
                            f"{target.name} "
                            f"{gender_form(target, 'заметил', 'заметила')} слежку "
                            f"({agent.name}) и "
                            f"{gender_form(target, 'озлобился', 'озлобилась')}!"
                        )

                        if target.layer2_faction == "cult" and order.get("lethal"):
                            if agent.agent_id == "veteran" and random.random() < 0.75:
                                target.alive = False
                                logs.append(
                                    f"ПЕРЕСТРЕЛКА! {agent.name} "
                                    f"{gender_form(agent, 'застрелил', 'застрелила')} "
                                    f"{target.name} прямо на точке культа!"
                                )
                            else:
                                agent.alive = False
                                logs.append(
                                    f"ТРАГЕДИЯ! Сектанты застрелили следователя ({agent.name}) в темноте!"
                                )

            elif order["action"] == "search":
                has_key = bool(target.has_key)
                silent = has_key

                if has_key:
                    logs.append(
                        f"КЛЮЧ В ДЕЛЕ: {agent.name} бесшумно "
                        f"{gender_form(agent, 'отпер', 'отперла')} замок "
                        f"({target.name}) запасным ключом — без взлома и скандала."
                    )
                else:
                    target.player_relation = clamp(target.player_relation - 30)
                    shift_faction_relation(state, target.layer1_faction, -8)
                    mark_faction_quarrel(state, target, severity=2)
                    state.village_anger = min(100, state.village_anger + 7)
                    logs.append(
                        f"Громкий обыск без ключа в доме ({target.name}): "
                        f"{gender_form(target, 'хозяин', 'хозяйка')} в ярости!"
                    )

                found_any = False
                for cl in target.home_clues:
                    if not cl.discovered_by_player:
                        cl.discovered_by_player = True
                        cl.day = state.day
                        found_any = True
                        finding = (
                            f"{agent.name} "
                            f"{gender_form(agent, 'нашёл', 'нашла')} "
                            f"при обыске ({target.name}): «{cl.title}»"
                        )
                        state.last_night_findings.append(finding)
                        logs.append(
                            f"НАЙДЕНА УЛИКА! {agent.name} "
                            f"{gender_form(agent, 'нашёл', 'нашла')} "
                            f"при обыске ({target.name}) улику: «{cl.title}»!"
                        )

                # Запасной ключ позволяет без спешки осмотреть запертый ящик и блокноты хозяина
                if has_key:
                    key_fact_id = f"key_note_{target.char_id}_d{state.day}"
                    if not any(f.fact_id == key_fact_id for f in state.facts):
                        sched_note = schedules.get(target.char_id, {}).get(half)
                        if sched_note and sched_note[1] not in ("home", "kpz", "dead"):
                            note_txt = f"[Ключ-обыск ({target.name})] В {half}-ю пол. ночи изба пустовала — жилец уходил из дома."
                            state.facts.append(
                                StatementFact(
                                    fact_id=key_fact_id,
                                    speaker_id=agent.agent_id,
                                    subject_id=target.char_id,
                                    day=state.day,
                                    half=half,
                                    ray=0,
                                    location_type="away",
                                    summary=note_txt,
                                )
                            )
                            state.last_night_findings.append(
                                f"По ключу зафиксировано отсутствие ({target.name}) в {half}-ю пол. ночи (без адреса)"
                            )
                            logs.append(f"ТИХИЙ ОСМОТР ПО КЛЮЧУ: {note_txt}")
                            found_any = True
                        elif getattr(target, "cult_trait", "") or getattr(
                            target, "false_lead_trait", ""
                        ):
                            trait_note = f"[Ключ-обыск ({target.name})] В чулане замечены следы бытовой/обрядовой утвари; личный грех не тронут."
                            if trait_note not in target.background_notes:
                                target.background_notes.append(trait_note)
                                state.last_night_findings.append(
                                    f"По ключу осмотрен чулан ({target.name}) — добавлена заметка в досье."
                                )
                                logs.append(
                                    f"ТИХИЙ ОСМОТР ПО КЛЮЧУ: в доме ({target.name}) проверен запертый сундук без следов взлома."
                                )
                                found_any = True

                if not found_any:
                    logs.append(
                        f"{agent.name} "
                        f"{gender_form(agent, 'обыскал', 'обыскала')} дом ({target.name}), "
                        f"но ничего нового не "
                        f"{gender_form(agent, 'нашёл', 'нашла')}."
                    )

            break

        agent.orders.clear()

    # Локальный ночной дозор по принятой днём жалобе о шуме
    boost_ray = int(getattr(state, "patrol_boost_ray", 0) or 0)
    if boost_ray in (1, 2, 3):
        spotted = None
        spotted_half = 1
        spotted_tuple = None
        for c in sorted(living, key=lambda x: (0 if x.layer2_faction == "cult" else 1, x.char_id)):
            if c.in_kpz:
                continue
            for half in (1, 2):
                sc = schedules.get(c.char_id, {}).get(half)
                if sc and sc[0] == boost_ray and sc[1] not in ("home", "kpz", "dead"):
                    spotted = c
                    spotted_half = half
                    spotted_tuple = sc
                    break
            if spotted:
                break
        if spotted and spotted_tuple:
            dir_str = direction_label(boost_ray)
            fid = f"patrol_d{state.day}_r{boost_ray}_{spotted.char_id}"
            if not any(f.fact_id == fid for f in state.facts):
                state.facts.append(
                    StatementFact(
                        fact_id=fid,
                        speaker_id="patrol",
                        subject_id=spotted.char_id,
                        day=state.day,
                        half=spotted_half,
                        ray=boost_ray,
                        location_type=spotted_tuple[1],
                        summary=(
                            f"[Ночной дозор · луч {boost_ray}] В {spotted_half}-ю пол. ночи "
                            f"{gender_form(spotted, 'замечен', 'замечена')} {spotted.name} "
                            f"({dir_str} — {spotted_tuple[2]})"
                        ),
                    )
                )
            msg = (
                f"ДОЗОР ПО ЖАЛОБЕ (луч {boost_ray}): в {spotted_half}-ю пол. ночи "
                f"{gender_form(spotted, 'замечен', 'замечена')} {spotted.name} — "
                f"{spotted_tuple[2]}."
            )
            state.last_night_findings.append(msg)
            logs.append(msg)
        else:
            logs.append(
                f"ДОЗОР ПО ЖАЛОБЕ (луч {boost_ray}): ночь в секторе прошла без подозрительного движения."
            )
        state.patrol_boost_ray = 0

    theft_cid = getattr(state, "pending_theft_check", "") or ""
    if theft_cid and theft_cid in state.characters:
        subj = state.characters[theft_cid]
        if subj.alive and not subj.exiled:
            undiscovered = [cl for cl in subj.home_clues if not cl.discovered_by_player]
            if undiscovered and any(
                sc[1] != "home" for sc in schedules.get(subj.char_id, {}).values()
            ):
                cl = undiscovered[0]
                cl.discovered_by_player = True
                cl.day = state.day
                state.unseen_clues_count = int(getattr(state, "unseen_clues_count", 0)) + 1
                msg = (
                    f"ПРОВЕРКА КЛАДОВОЙ ПО ЗАЯВЛЕНИЮ ({subj.name}): обнаружена вещь — «{cl.title}»!"
                )
                state.last_night_findings.append(msg)
                logs.append(msg)
            else:
                logs.append(
                    f"ПРОВЕРКА КЛАДОВОЙ ({subj.name}): краденых свечей и шпагата не найдено."
                )
        state.pending_theft_check = ""

    return logs
