import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from config import DisplaySettings, load_settings, save_settings


class SettingsTests(unittest.TestCase):
    def test_defaults_and_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            self.assertEqual(load_settings(path), DisplaySettings(False, True))
            settings = DisplaySettings(True, False)
            save_settings(path, settings)
            self.assertEqual(load_settings(path), settings)
            settings = DisplaySettings(True, False, True)
            save_settings(path, settings)
            self.assertEqual(load_settings(path), settings)
            path.write_text('{"show_zero_stock": true, "show_without_code": false}', encoding="utf-8")
            self.assertEqual(load_settings(path), DisplaySettings(True, False, False))

    def test_new_setting_must_be_boolean(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text(
                '{"show_zero_stock": false, "show_without_code": true, "show_only_differences": 1}',
                encoding="utf-8",
            )
            with self.assertRaises(ValueError):
                load_settings(path)

    def test_invalid_file_is_reported_and_failed_save_preserves_previous_settings(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "settings.json"
            path.write_text('{"show_zero_stock": "false"}', encoding="utf-8")
            with self.assertRaises(ValueError):
                load_settings(path)
            original = DisplaySettings()
            save_settings(path, original)
            with patch("config.os.replace", side_effect=OSError("cannot replace")), self.assertRaises(OSError):
                save_settings(path, DisplaySettings(True, False))
            self.assertEqual(load_settings(path), original)
            self.assertEqual([item.name for item in Path(directory).iterdir()], ["settings.json"])


if __name__ == "__main__":
    unittest.main()
