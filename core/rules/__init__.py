"""Совместимый фасад над тематическими модулями правил.

Новый код должен импортировать функции напрямую из профильных модулей:
``core.rules.relations``, ``core.rules.council_rules``, ``core.rules.tactics``,
``core.rules.evidence``, ``core.rules.contradictions``, ``core.rules.raid_rules``,
``core.rules.ritual_rules`` и ``core.rules.testimony_rules``. Файл сохранён как
стабильная точка входа для существующих импортов ``from core.rules import ...``.
"""

from core.rules.contradictions import check_facts_contradiction, find_contradiction_pairs_for_char
from core.rules.council_rules import (
    check_council_standing,
    compute_village_epilogue,
    get_council_balance,
)
from core.rules.endings import compute_character_epilogues
from core.rules.evidence import can_justify_execution, hand_over_clue
from core.rules.raid_rules import (
    get_raid_allies,
    has_secret_passage_lead,
    is_raid_ready,
    step_raid_stage,
)
from core.rules.relations import (
    can_overcome_intimidation,
    clamp,
    get_dominant_faction,
    get_faction_members,
    get_living_residents,
    get_nerve_tier_label,
    get_trust_tier_label,
    is_faction_hostile,
    mark_faction_quarrel,
    shift_composure,
    shift_faction_relation,
    update_nerve_state,
)
from core.rules.ritual_rules import get_ritual_stage_info
from core.rules.tactics import evaluate_tactic
from core.rules.testimony_rules import will_cover_for

__all__ = [
    "can_justify_execution",
    "can_overcome_intimidation",
    "check_council_standing",
    "check_facts_contradiction",
    "clamp",
    "compute_character_epilogues",
    "compute_village_epilogue",
    "evaluate_tactic",
    "find_contradiction_pairs_for_char",
    "get_council_balance",
    "get_dominant_faction",
    "get_faction_members",
    "get_living_residents",
    "get_nerve_tier_label",
    "get_raid_allies",
    "get_ritual_stage_info",
    "get_trust_tier_label",
    "hand_over_clue",
    "has_secret_passage_lead",
    "is_faction_hostile",
    "is_raid_ready",
    "mark_faction_quarrel",
    "shift_composure",
    "shift_faction_relation",
    "step_raid_stage",
    "update_nerve_state",
    "will_cover_for",
]
