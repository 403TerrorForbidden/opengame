import os
import sqlite3
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from core.user_paths import get_user_data_dir  # noqa: E402
from data.db_manager import migrate_legacy_database  # noqa: E402


class TestUserDataPaths(unittest.TestCase):
    def test_windows_data_directory_uses_roaming_appdata(self):
        with (
            patch("core.user_paths.sys.platform", "win32"),
            patch.dict(os.environ, {"APPDATA": "/user/roaming"}),
        ):
            self.assertEqual(get_user_data_dir(), Path("/user/roaming") / "Zarya-12")

    def test_voice_recording_uses_user_data_directory(self):
        from core.voice_recorder import voice_file_path

        with (
            tempfile.TemporaryDirectory() as temp_dir,
            patch("core.user_paths.sys.platform", "win32"),
            patch.dict(os.environ, {"APPDATA": temp_dir}),
        ):
            self.assertEqual(
                voice_file_path(),
                Path(temp_dir) / "Zarya-12" / "saves" / "voice_next.wav",
            )

    def test_legacy_database_is_migrated_once(self):
        with tempfile.TemporaryDirectory() as temp_dir:
            root = Path(temp_dir)
            source = root / "legacy.db"
            destination = root / "AppData" / "game.db"
            with sqlite3.connect(source) as conn:
                conn.execute("CREATE TABLE saves (slot INTEGER PRIMARY KEY, value TEXT)")
                conn.execute("INSERT INTO saves VALUES (1, 'old save')")

            self.assertTrue(migrate_legacy_database(source, destination))
            self.assertFalse(migrate_legacy_database(source, destination))
            with sqlite3.connect(destination) as conn:
                self.assertEqual(conn.execute("SELECT value FROM saves").fetchone()[0], "old save")
            self.assertTrue(source.exists())


if __name__ == "__main__":
    unittest.main()
