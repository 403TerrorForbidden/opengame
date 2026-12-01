"""Продвижение сюжетной линии пропавшего лейтенанта Громова (8 глав по 3 актам)."""

from core.content.dialogues import GROMOV_CHAPTERS

from ..models.entities import GameState


def advance_gromov_story(state: GameState, logs: list[str]) -> None:
    found_clues = len([cl for cl in state.clues.values() if cl.discovered_by_player])
    leads_found = len([ld for ld in getattr(state, "leads", {}).values() if ld.discovered])
    target_ch = 1

    if state.day >= 2 or found_clues >= 2 or leads_found >= 2:
        target_ch = 2
    if state.day >= 3 or leads_found >= 3:
        target_ch = 3
    if state.day >= 4 or state.ritual_progress >= 28:
        target_ch = 4
    if state.day >= 5 or leads_found >= 5 or state.ritual_progress >= 38:
        target_ch = 5
    if state.day >= 6 or state.known_cult_site_ray > 0 or state.ritual_progress >= 48:
        target_ch = 6
    if state.day >= 7 and (
        state.ritual_progress >= 55 or len(state.proven_cult_ids) >= 2 or state.day >= 8
    ):
        target_ch = 7
    if state.day >= 8 and (
        state.ritual_progress >= 65 or len(state.proven_cult_ids) >= 2 or state.day >= 9
    ):
        target_ch = 8

    if state.gromov_chapter < target_ch and (state.gromov_chapter + 1) in GROMOV_CHAPTERS:
        state.gromov_chapter += 1
        ch_data = GROMOV_CHAPTERS[state.gromov_chapter]
        entry = f"{ch_data['title']}: {ch_data['note']}"
        state.gromov_notes.append(entry)
        state.unseen_gromov = True
        logs.append(f"НОВОЕ ПО ДЕЛУ ГРОМОВА: {ch_data['title']}")
