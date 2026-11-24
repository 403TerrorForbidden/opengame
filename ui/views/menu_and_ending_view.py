"""Совместимый фасад экранов меню и финала.

Реализации живут в ``ui/views/start_menu_view.py`` и ``ui/views/ending_view.py``.
Файл сохранён как стабильная точка входа для существующих импортов.
"""

from ui.views.ending_view import EndingView
from ui.views.start_menu_view import StartMenuView

__all__ = ["EndingView", "StartMenuView"]
