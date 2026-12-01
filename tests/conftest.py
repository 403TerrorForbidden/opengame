"""Общие настройки тестового окружения.

FORCE_HEADLESS_STUBS=1 блокирует импорт arcade, чтобы headless-набор тестов
всегда шёл через собственные заглушки тестов — независимо от того, установлен
ли в окружении настоящий arcade с рабочими GL-библиотеками. CI-задача
"tests-headless" выставляет эту переменную; локально и в GL-задаче arcade
остаётся доступен.
"""

import importlib.abc
import os
import sys

if os.environ.get("FORCE_HEADLESS_STUBS") == "1" and "arcade" not in sys.modules:

    class _BlockArcade(importlib.abc.MetaPathFinder):
        def find_spec(self, fullname, path=None, target=None):
            if fullname == "arcade" or fullname.startswith("arcade."):
                raise ImportError(
                    f"{fullname} заблокирован: FORCE_HEADLESS_STUBS=1 "
                    f"(headless-прогон должен использовать заглушки тестов)"
                )

    sys.meta_path.insert(0, _BlockArcade())
