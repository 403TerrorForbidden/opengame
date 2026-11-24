"""Единая настройка логирования.

Уровень можно переопределить переменной окружения ``DETECTIVE_LOG_LEVEL``
(например, ``DEBUG`` или ``WARNING``), не меняя код.
"""

import logging
import os

_CONFIGURED = False
_DEFAULT_FORMAT = "%(asctime)s | %(levelname)-7s | %(name)s | %(message)s"


def configure_logging(level: str | int | None = None) -> None:
    """Настраивает корневой логгер один раз за процесс."""
    global _CONFIGURED
    if _CONFIGURED:
        return

    resolved_level = level or os.getenv("DETECTIVE_LOG_LEVEL", "INFO")
    if isinstance(resolved_level, str):
        resolved_level = resolved_level.upper()

    logging.basicConfig(
        level=resolved_level,
        format=_DEFAULT_FORMAT,
        datefmt="%H:%M:%S",
    )
    _CONFIGURED = True


def get_logger(name: str) -> logging.Logger:
    """Возвращает логгер модуля, гарантируя, что логирование настроено."""
    configure_logging()
    return logging.getLogger(name)
