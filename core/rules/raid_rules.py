"""Готовность к ночному рейду и состав союзников."""

from typing import List, Tuple

from ..models.entities import GameState


def is_raid_ready(state: GameState) -> Tuple[bool, str]:
    """Ночной рейд на капище доступен при знании сектора обряда или достаточных уликах."""
    if state.raid_completed:
        return False, "Рейд уже проведён."
    if state.known_cult_site_ray > 0:
        return True, f"Вычислен сектор капища (луч {state.known_cult_site_ray}). Можно выходить на просеку!"
    if len(state.proven_cult_ids) >= 2:
        return True, "Раскрыто достаточно сектантов — пора брать капище штурмом!"
    if state.gromov_chapter >= 4 or state.ritual_progress >= 65:
        return True, "Медлить больше нельзя — пора идти на мельницу по следам Громова!"
    return False, "Вычислите сектор капища (допросами/слежкой) или доведите дело Громова до 4 главы."


def get_raid_allies(state: GameState) -> List[str]:
    """Список союзников, готовых пойти на ночной рейд к просеке."""
    allies: List[str] = []
    ranger = state.characters.get("ranger")
    if (
        ranger
        and ranger.alive
        and not ranger.exiled
        and not ranger.in_kpz
        and ranger.layer2_faction != "cult"
        and ranger.player_relation >= 30
    ):
        allies.append("Егерь Игнат (проводник с карабином)")
    vet = state.detectives.get("veteran")
    if vet and vet.alive:
        allies.append("Оперуполномоченный Илья")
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
