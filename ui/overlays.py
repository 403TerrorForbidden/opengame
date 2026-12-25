"""Фасад оверлеев дежурной части."""

from ui.map_overlay import MapOverlay
from ui.note_overlay import NoteOverlay
from ui.notebook_overlay import NotebookOverlay
from ui.phone_overlay import DayPhoneOverlay
from ui.radio_overlay import RadioSwitchboardOverlay

NokiaNightPhoneOverlay = RadioSwitchboardOverlay

__all__ = [
    "DayPhoneOverlay",
    "MapOverlay",
    "NokiaNightPhoneOverlay",
    "NoteOverlay",
    "NotebookOverlay",
    "RadioSwitchboardOverlay",
]
