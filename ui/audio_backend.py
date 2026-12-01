"""Arcade-реализация звукового бэкенда: единственное место, где ядро встречается с pyglet."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

import arcade

from core.audio.backend import AudioBackend, register_backend


class ArcadeAudioBackend:
    """load/play/stop поверх arcade.Sound + планировщик чистки плееров."""

    def load_sound(self, path: str | Path) -> Any | None:
        try:
            return arcade.load_sound(str(path), streaming=False)
        except Exception:
            return None

    def play(self, sound: Any, volume: float = 1.0, loop: bool = False) -> Any | None:
        return arcade.play_sound(sound, volume=volume, loop=loop)

    def stop(self, player: Any) -> None:
        arcade.stop_sound(player)

    def schedule(self, interval: float, handler: Callable[[float], None]) -> None:
        arcade.schedule(handler, interval)

    def unschedule(self, handler: Callable[[float], None]) -> None:
        arcade.unschedule(handler)


def use_arcade_audio() -> AudioBackend:
    backend = ArcadeAudioBackend()
    register_backend(backend)
    return backend
