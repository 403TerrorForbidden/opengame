"""Per-user writable paths for game data."""

from __future__ import annotations

import os
import sys
from pathlib import Path

APP_DATA_DIR_NAME = "Zarya-12"


def get_user_data_dir() -> Path:
    """Return the platform's per-user data directory for the game."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA")
        if base:
            return Path(base) / APP_DATA_DIR_NAME
        return Path.home() / "AppData" / "Roaming" / APP_DATA_DIR_NAME

    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / APP_DATA_DIR_NAME

    base = os.environ.get("XDG_DATA_HOME")
    return (Path(base) if base else Path.home() / ".local" / "share") / APP_DATA_DIR_NAME
