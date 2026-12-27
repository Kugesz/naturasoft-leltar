import os
import sqlite3
import sys
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

import data_directory


class DataDirectoryTests(unittest.TestCase):
    def test_windows_migrates_existing_data_without_overwriting_it(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "old" / "data"
            legacy.mkdir(parents=True)
            with closing(sqlite3.connect(legacy / "db.sqlite3")) as connection:
                connection.execute("CREATE TABLE products (name TEXT)")
                connection.execute("INSERT INTO products VALUES ('existing')")
                connection.commit()
            (legacy / "settings.json").write_text('{"saved": true}', encoding="utf-8")

            with patch.object(data_directory.sys, "platform", "win32"), patch.dict(
                os.environ, {"LOCALAPPDATA": str(root / "local")}
            ):
                target = data_directory.prepare_data_directory(legacy)
                self.assertEqual(target, root / "local" / "Naturasoft-Leltar")
                with closing(sqlite3.connect(target / "db.sqlite3")) as connection:
                    self.assertEqual(connection.execute("SELECT name FROM products").fetchall(), [("existing",)])
                    connection.execute("INSERT INTO products VALUES ('new')")
                    connection.commit()
                (target / "settings.json").write_text("new settings", encoding="utf-8")
                data_directory.prepare_data_directory(legacy)
                with closing(sqlite3.connect(target / "db.sqlite3")) as connection:
                    self.assertEqual(connection.execute("SELECT COUNT(*) FROM products").fetchone(), (2,))
                self.assertEqual((target / "settings.json").read_text(encoding="utf-8"), "new settings")
                self.assertTrue((legacy / "db.sqlite3").exists())
                self.assertTrue((legacy / "settings.json").exists())

    def test_xdg_data_directory_is_used_without_legacy_files(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch.object(data_directory.sys, "platform", "linux"), patch.dict(
                os.environ, {"XDG_DATA_HOME": str(root / "xdg")}
            ):
                target = data_directory.prepare_data_directory(root / "missing")
            self.assertEqual(target, root / "xdg" / "Naturasoft-Leltar")
            self.assertEqual(list(target.iterdir()), [])

    def test_failed_migration_does_not_leave_a_partial_destination(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            legacy = root / "old"
            legacy.mkdir()
            (legacy / "settings.json").write_text("settings", encoding="utf-8")
            with patch.object(data_directory.sys, "platform", "win32"), patch.dict(
                os.environ, {"LOCALAPPDATA": str(root / "local")}
            ), patch.object(data_directory.shutil, "copyfile", side_effect=OSError("copy failed")):
                with self.assertRaisesRegex(OSError, "copy failed"):
                    data_directory.prepare_data_directory(legacy)
            self.assertEqual(list((root / "local" / "Naturasoft-Leltar").iterdir()), [])


if __name__ == "__main__":
    unittest.main()
