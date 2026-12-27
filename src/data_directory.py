from contextlib import closing
import os
from pathlib import Path
import shutil
import sqlite3
import sys
import tempfile


def prepare_data_directory(legacy_dir: Path) -> Path:
    if sys.platform == "win32":
        base_dir = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
    else:
        base_dir = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    data_dir = base_dir / "Naturasoft-Leltar"
    data_dir.mkdir(parents=True, exist_ok=True)

    for name in ("db.sqlite3", "settings.json"):
        source = legacy_dir / name
        destination = data_dir / name
        if destination.exists() or not source.exists():
            continue

        descriptor, temporary_name = tempfile.mkstemp(prefix=".migration-", dir=data_dir)
        os.close(descriptor)
        temporary_path = Path(temporary_name)
        try:
            if name == "db.sqlite3":
                try:
                    with closing(sqlite3.connect(source)) as old_database:
                        with closing(sqlite3.connect(temporary_path)) as new_database:
                            old_database.backup(new_database)
                except sqlite3.Error as exc:
                    raise OSError(f"Nem sikerült átmásolni a korábbi adatbázist: {exc}") from exc
            else:
                shutil.copyfile(source, temporary_path)
            os.replace(temporary_path, destination)
        finally:
            temporary_path.unlink(missing_ok=True)
    return data_dir
