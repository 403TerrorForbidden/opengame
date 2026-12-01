"""Точка подключения звукового движка: ядро не знает об arcade и pyglet.

ui.audio_backend.ArcadeAudioBackend регистрируется в main.py при старте; до
регистрации (и в изолированных тестах/инструментах) AudioManager работает
с no-op-бэкендом, у которого все операции безопасно ничего не делают.
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any, Protocol


class AudioBackend(Protocol):
    def load_sound(self, path: str | Path) -> Any | None: ...

    def play(self, sound: Any, volume: float = 1.0, loop: bool = False) -> Any | None: ...

    def stop(self, player: Any) -> None: ...

    def schedule(self, interval: float, handler: Callable[[float], None]) -> None: ...

    def unschedule(self, handler: Callable[[float], None]) -> None: ...


class NoopAudioBackend:
    """Бэкенд по умолчанию: тишина. Годится для headless-тестов и инструментов."""

    def load_sound(self, path: str | Path) -> Any | None:
        return None

    def play(self, sound: Any, volume: float = 1.0, loop: bool = False) -> Any | None:
        return None

    def stop(self, player: Any) -> None:
        return None

    def schedule(self, interval: float, handler: Callable[[float], None]) -> None:
        return None

    def unschedule(self, handler: Callable[[float], None]) -> None:
        return None


_backend: AudioBackend | None = None


def register_backend(backend: AudioBackend) -> None:
    global _backend
    _backend = backend


def get_backend() -> AudioBackend:
    return _backend if _backend is not None else NoopAudioBackend()
