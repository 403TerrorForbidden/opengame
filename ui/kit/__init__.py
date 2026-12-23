"""Физические компоненты UI: фотокарточки, переключатели, прокрутка, модалки и док."""

from ui.kit.dock import DockItem, ToolDock
from ui.kit.modal_frame import ModalFrame
from ui.kit.photo_card import PhotoCard
from ui.kit.scroll_strip import ScrollState
from ui.kit.segmented import SegmentedControl, TabStrip

__all__ = [
    "DockItem",
    "ModalFrame",
    "PhotoCard",
    "ScrollState",
    "SegmentedControl",
    "TabStrip",
    "ToolDock",
]
