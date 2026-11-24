"""Ночные действия двух следователей: слежка и обыски."""

import random
from typing import Dict, List, Tuple

from ..models.entities import Character, Clue, GameState, StatementFact
from .world import direction_label
from ..rules import clamp, mark_faction_quarrel, shift_faction_relation


def run_detective_actions(
    state: GameState,
    schedules: Dict[str, Dict[int, Tuple[int, str, str]]],
    living: List[Character],
) -> List[str]:
    """Исполняет приказы следователей и возвращает записи ночного отчёта."""
    logs: List[str] = []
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
                    logs.append(f"{agent.name} ({half} пол.): {target.name} просидел в КПЗ.")
                else:
                    fact = StatementFact(
                        fact_id=f"det_{agent.agent_id}_{target.char_id}_d{state.day}_h{half}",
                        speaker_id=agent.agent_id,
                        subject_id=target.char_id,
                        day=state.day,
                        half=half,
                        ray=t_ray,
                        location_type=t_loc,
                        summary=f"[{agent.name}] Зафиксировал ({dir_str}): {target.name} — {t_label}",
                    )
                    state.facts.append(fact)
                    logs.append(f"{agent.name} ({half} пол.): проследил за {target.name} ({dir_str}) — {t_label}.")

                    if t_loc in ("shrine", "bakery", "glade"):
                        clue_id = f"tail_cult_{target.char_id}_d{state.day}_h{half}"
                        if clue_id not in state.clues:
                            clue_title = f"Рапорт слежки: {target.name} ({t_label})"
                            state.clues[clue_id] = Clue(
                                clue_id=clue_id,
                                target_id=target.char_id,
                                category="explicit_cult",
                                title=clue_title,
                                description=f"{agent.name} зафиксировал визит на точку культа в {half}-ю пол. ночи.",
                                inspect_detail="Официальный рапорт оперативника с координатами сектора и временем.",
                                discovered_by_player=True,
                            )
                            state.proven_cult_ids.add(target.char_id)
                            if not hasattr(state, "sector_sightings") or state.sector_sightings is None:
                                state.sector_sightings = {}
                            state.sector_sightings[t_ray] = state.sector_sightings.get(t_ray, 0) + 1
                            sightings_here = state.sector_sightings[t_ray]
                            if sightings_here >= 2 or len(state.proven_cult_ids) >= 2 or state.gromov_chapter >= 5:
                                state.known_cult_site_ray = t_ray
                                logs.append(f"СЕКТОР КАПИЩА ПОДТВЕРЖДЁН! Повторная слежка вывела группу на луч {t_ray}.")
                            else:
                                logs.append(f"НАВОДКА ПО ЛУЧУ {t_ray}: нужна повторная проверка сектора для точного выхода к печи.")
                            finding = f"{agent.name} засёк на точке культа ({target.name}): «{clue_title}»"
                            state.last_night_findings.append(finding)
                            logs.append(f"ЖЕЛЕЗНАЯ УЛИКА! {agent.name} задокументировал участие {target.name} в обряде!")

                    notice_chance = 0.22 + target.intelligence * 0.035
                    if agent.agent_id == "rookie":
                        notice_chance *= 0.55

                    if random.random() < notice_chance:
                        target.player_relation = clamp(target.player_relation - 25)
                        logs.append(f"{target.name} заметил слежку ({agent.name}) и озлобился!")

                        if target.layer2_faction == "cult" and order.get("lethal"):
                            if agent.agent_id == "veteran" and random.random() < 0.75:
                                target.alive = False
                                logs.append(f"ПЕРЕСТРЕЛКА! {agent.name} застрелил {target.name} прямо на точке культа!")
                            else:
                                agent.alive = False
                                logs.append(f"ТРАГЕДИЯ! Сектанты застрелили следователя ({agent.name}) в темноте!")

            elif order["action"] == "search":
                is_empty = (t_loc != "home")
                silent = target.has_key and is_empty

                if not silent:
                    target.player_relation = clamp(target.player_relation - 30)
                    shift_faction_relation(state, target.layer1_faction, -8)
                    mark_faction_quarrel(state, target, severity=2)
                    state.village_anger = min(100, state.village_anger + 7)
                    logs.append(f"Громкий обыск без ключа в доме ({target.name}): хозяин в ярости!")

                found_any = False
                for cl in target.home_clues:
                    if not cl.discovered_by_player:
                        cl.discovered_by_player = True
                        found_any = True
                        finding = f"{agent.name} нашёл при обыске ({target.name}): «{cl.title}»"
                        state.last_night_findings.append(finding)
                        logs.append(f"НАЙДЕНА УЛИКА! {agent.name} нашёл при обыске ({target.name}) улику: «{cl.title}»!")
                if not found_any:
                    logs.append(f"{agent.name} обыскал дом ({target.name}), но ничего нового не нашёл.")

            break

        agent.orders.clear()
    return logs
