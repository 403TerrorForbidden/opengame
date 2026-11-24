"""Продвижение сюжетной линии пропавшего лейтенанта Громова."""

from typing import List

from ..models.entities import GameState
from data.dialogue_db import GROMOV_CHAPTERS

def advance_gromov_story(state: GameState, logs: List[str]) -> None:
    target_ch = 1
    if state.day >= 1 and (len([cl for cl in state.clues.values() if cl.discovered_by_player]) >= 2 or state.day >= 2):
        target_ch = 2
    if state.day >= 2 and (state.ritual_progress >= 35 or state.day >= 3):
        target_ch = 3
    if state.ritual_progress >= 65 or len(state.proven_cult_ids) >= 2:
        target_ch = 4

    while state.gromov_chapter < target_ch and (state.gromov_chapter + 1) in GROMOV_CHAPTERS:
        state.gromov_chapter += 1
        ch_data = GROMOV_CHAPTERS[state.gromov_chapter]
        entry = f"{ch_data['title']}: {ch_data['note']}"
        state.gromov_notes.append(entry)
        logs.append(f"НОВОЕ ПО ДЕЛУ ГРОМОВА: {ch_data['title']}")
