"""Точка доступа ядра к игровым конфигам.

Ядро работает на значениях по умолчанию из core.content.config_defaults.
Чтение JSON-оверрайдов из assets/ — обязанность data-слоя: data.config_loader
при импорте регистрирует своих поставщиков через register_providers, после
чего ядро получает переопределённые значения. Если поставщики не
зарегистрированы (изолированные юнит-тесты, инструменты), ядро честно
использует дефолты.
"""

from __future__ import annotations

from collections.abc import Callable
from copy import deepcopy
from pathlib import Path

from core.content.config_defaults import DEFAULT_ENDINGS_CONFIG, DEFAULT_GAME_CONFIG

Provider = Callable[[], object]

_game_config_provider: Provider | None = None
_endings_config_provider: Provider | None = None
_project_root_provider: Provider | None = None


def register_providers(
    game_config: Provider | None = None,
    endings_config: Provider | None = None,
    project_root: Provider | None = None,
) -> None:
    """Регистрирует поставщиков конфигов (вызывается data.config_loader)."""
    global _game_config_provider, _endings_config_provider, _project_root_provider
    if game_config is not None:
        _game_config_provider = game_config
    if endings_config is not None:
        _endings_config_provider = endings_config
    if project_root is not None:
        _project_root_provider = project_root


def get_game_config() -> dict:
    """Игровой конфиг: JSON-оверрайды, а без поставщика — дефолты."""
    if _game_config_provider is not None:
        return _game_config_provider()
    return deepcopy(DEFAULT_GAME_CONFIG)


def get_endings_config() -> dict:
    """Реестр концовок: JSON-оверрайды, а без поставщика — дефолты."""
    if _endings_config_provider is not None:
        return _endings_config_provider()
    return deepcopy(DEFAULT_ENDINGS_CONFIG)


def get_project_root() -> Path:
    """Корень проекта; без поставщика — каталог пакета core."""
    if _project_root_provider is not None:
        return _project_root_provider()
    return Path(__file__).resolve().parent.parent
