"""Совместимый фасад над правилами расследования.

Реальный код живёт в ``core.rules.investigation_rules``.
"""

from core.rules.investigation_rules import *  # noqa: F401, F403

__all__ = [
    "check_facts_contradiction",
    "can_justify_execution",
    "hand_over_clue",
    "find_contradiction_pairs_for_char",
    "evaluate_tactic",
    "clamp",
    "get_living_residents",
    "get_raid_allies",
    "is_raid_ready",
    "get_ritual_stage_info",
    "get_trust_tier_label",
    "will_cover_for",
    "shift_faction_relation",
    "mark_faction_quarrel",
    "is_faction_hostile",
    "get_dominant_faction",
    "get_faction_members",
    "check_council_standing",
    "compute_village_epilogue",
    "get_council_balance",
]
