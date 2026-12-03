"""Пакет текстовой базы диалогов, арок, глав Громова и реплик жителей."""

from core.content.dialogues.arcs import PERSONAL_ARCS, STORY_LEADS
from core.content.dialogues.reactions import (
    CLUE_INSPECT_RESPONSES,
    CONFRONTATION_REPLIES,
    FACTION_MOTIVES,
    INTIMIDATED_WITNESS_LINES,
    TACTIC_RESPONSES,
    get_contextual_quip,
    get_tactic_reply,
    get_transfer_clue_reply,
    get_unjustified_reaction,
)
from core.content.dialogues.stories import (
    ACT_EVENT_VARIANTS,
    ACT_EVENTS,
    GROMOV_CHAPTERS,
    HAYLOFT_ATMOSPHERE,
    HAYLOFT_SCENES,
    PERSONAL_STORIES,
)
from core.content.dialogues.topics import (
    ARC_STAGE_PROMPTS,
    BASE_TOPICS_BY_CHAR,
    NERVE_MODIFIER_LINES,
)
from core.content.dialogues.voices import (
    ARCHIVIST_VERIFY_HINT,
    CHARACTER_QUIPS,
    CULT_TRAIT_CATALOG,
    FEMALE_FLIRT_REPLIES,
    PLANTED_CLUE_DETAILS,
    UNCANNY_DREAD_LINES,
    VOICE_PROFILES,
    format_line,
    pick_greeting,
)

__all__ = [
    "ACT_EVENTS",
    "ACT_EVENT_VARIANTS",
    "ARCHIVIST_VERIFY_HINT",
    "ARC_STAGE_PROMPTS",
    "BASE_TOPICS_BY_CHAR",
    "CHARACTER_QUIPS",
    "CLUE_INSPECT_RESPONSES",
    "CONFRONTATION_REPLIES",
    "CULT_TRAIT_CATALOG",
    "FACTION_MOTIVES",
    "FEMALE_FLIRT_REPLIES",
    "GROMOV_CHAPTERS",
    "HAYLOFT_ATMOSPHERE",
    "HAYLOFT_SCENES",
    "INTIMIDATED_WITNESS_LINES",
    "NERVE_MODIFIER_LINES",
    "PERSONAL_ARCS",
    "PERSONAL_STORIES",
    "PLANTED_CLUE_DETAILS",
    "STORY_LEADS",
    "TACTIC_RESPONSES",
    "UNCANNY_DREAD_LINES",
    "VOICE_PROFILES",
    "format_line",
    "get_contextual_quip",
    "get_tactic_reply",
    "get_transfer_clue_reply",
    "get_unjustified_reaction",
    "pick_greeting",
]
