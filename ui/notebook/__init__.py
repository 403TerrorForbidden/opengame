"""Пакет Журнала дела: оверлей и 5 тематических вкладок."""

from ui.notebook.board_tab import BoardTabView
from ui.notebook.dossier_tab import DossierTabView
from ui.notebook.facts_tab import FactsTabView
from ui.notebook.gromov_tab import GromovTabView
from ui.notebook.leads_tab import LeadsTabView
from ui.notebook.overlay import NotebookOverlay

__all__ = [
    "BoardTabView",
    "DossierTabView",
    "FactsTabView",
    "GromovTabView",
    "LeadsTabView",
    "NotebookOverlay",
]
