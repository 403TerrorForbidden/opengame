"""Совместимый фасад над тематическими модулями расследования.

Исторически этот модуль содержал тактики, улики, противоречия и рейд в одном
месте. Теперь реализации живут в профильных модулях; здесь остаются только
реэкспорты для старых импортов.
"""

from .contradictions import check_facts_contradiction, find_contradiction_pairs_for_char
from .evidence import can_justify_execution
from .raid_rules import get_raid_allies, is_raid_ready
from .relations import clamp, get_trust_tier_label, mark_faction_quarrel, shift_faction_relation
from .ritual_rules import get_ritual_stage_info
from .tactics import evaluate_tactic
from .testimony_rules import will_cover_for

__all__ = [
    "can_justify_execution",
    "check_facts_contradiction",
    "clamp",
    "evaluate_tactic",
    "find_contradiction_pairs_for_char",
    "get_raid_allies",
    "get_ritual_stage_info",
    "get_trust_tier_label",
    "is_raid_ready",
    "mark_faction_quarrel",
    "shift_faction_relation",
    "will_cover_for",
]
