from dataclasses import asdict, dataclass
import json
import os
from pathlib import Path
import tempfile


@dataclass(frozen=True)
class DisplaySettings:
    show_zero_stock: bool = False
    show_without_code: bool = True
    show_only_differences: bool = False


def load_settings(path: Path) -> DisplaySettings:
    try:
        with path.open(encoding="utf-8") as file:
            data = json.load(file)
    except FileNotFoundError:
        return DisplaySettings()
    required = {"show_zero_stock", "show_without_code"}
    allowed = required | {"show_only_differences"}
    if not isinstance(data, dict) or not required <= set(data) or not set(data) <= allowed:
        raise ValueError("Érvénytelen beállításfájl.")
    if not all(type(value) is bool for value in data.values()):
        raise ValueError("A megjelenítési beállítások csak igaz vagy hamis értékűek lehetnek.")
    return DisplaySettings(**data)


def save_settings(path: Path, settings: DisplaySettings) -> None:
    temporary_path = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="w", encoding="utf-8", dir=path.parent, prefix=".settings-", suffix=".tmp", delete=False
        ) as file:
            temporary_path = Path(file.name)
            json.dump(asdict(settings), file)
        os.replace(temporary_path, path)
    finally:
        if temporary_path is not None and temporary_path.exists():
            temporary_path.unlink()
