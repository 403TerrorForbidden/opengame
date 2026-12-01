"""Совместимый фасад над пакетом ``core.content.dialogues``.

Исторически все диалоговые данные лежали в этом модуле. Теперь они разделены
по смыслу (реакции, истории, голоса) и живут в ``core.content.dialogues`` —
это игровой контент, а не хранилище. Файл оставлен только как стабильная
точка входа для существующих импортов контроллеров и тестов.
"""

from core.content.dialogues import *  # noqa: F401,F403
from core.content.dialogues import __all__ as _dialogues_all

__all__ = list(_dialogues_all)
