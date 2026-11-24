"""Единая настройка логирования (фасад).

Реальный код живёт в ``core.logging.config``.
"""

from core.logging.config import configure_logging, get_logger  # noqa: F401

__all__ = ["configure_logging", "get_logger"]
