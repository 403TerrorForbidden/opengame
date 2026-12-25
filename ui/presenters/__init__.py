"""Чистые Python view-model'и UI (без arcade): логика статусов, фильтров и текстов."""

from ui.presenters.dossier_vm import (
    DossierCardVM,
    GromovChapterVM,
    build_board_summary,
    build_dossier_cards,
    build_gromov_chapters,
    format_clue_expert_badge,
    format_clue_expertise,
    format_clue_verdict,
    format_player_tag_label,
    format_resident_status,
)
from ui.presenters.investigation_vm import (
    ClipFactVM,
    EmptyWindowVM,
    build_comparison_facts,
    build_empty_window_vm,
    build_fact_rows_for_confront,
    build_tactic_disabled_reason,
)
from ui.presenters.planning_vm import (
    PhoneResidentVM,
    RadioAgentVM,
    RadioTargetVM,
    build_phone_residents,
    build_radio_agents,
    build_radio_targets,
    filter_phone_residents,
    format_night_label,
)

__all__ = [
    "ClipFactVM",
    "DossierCardVM",
    "EmptyWindowVM",
    "GromovChapterVM",
    "PhoneResidentVM",
    "RadioAgentVM",
    "RadioTargetVM",
    "build_board_summary",
    "build_comparison_facts",
    "build_dossier_cards",
    "build_empty_window_vm",
    "build_fact_rows_for_confront",
    "build_gromov_chapters",
    "build_phone_residents",
    "build_radio_agents",
    "build_radio_targets",
    "build_tactic_disabled_reason",
    "filter_phone_residents",
    "format_clue_expert_badge",
    "format_clue_expertise",
    "format_clue_verdict",
    "format_night_label",
    "format_player_tag_label",
    "format_resident_status",
]
