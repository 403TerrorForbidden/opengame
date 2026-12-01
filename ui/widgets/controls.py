"""
Совместимый фасад контролов; реализации разнесены в ui/widgets/tooltip.py,
ui/widgets/action_item.py и ui/widgets/button.py.
"""

from ui.widgets.action_item import TypewriterActionItem
from ui.widgets.button import UIButton
from ui.widgets.tooltip import HoverTooltip

__all__ = ["HoverTooltip", "TypewriterActionItem", "UIButton"]
