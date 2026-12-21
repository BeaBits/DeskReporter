"""Where DeskReporter stores its data file and settings.

Both applications use the same data file, so the viewer always shows the
file the reporter writes to.
"""

import json
import logging
import os
import sys
from pathlib import Path

# ---------------------------------------------------------------------------
# DATA FILE – set the path to the Excel file here
# ---------------------------------------------------------------------------
# Both The Reporter, Log Viewer and Statistics tabs use this file.
#
# Example (Windows):  DATA_FILE = r"C:\Users\Public\Documents\DeskReporter\report.xlsx"
# Example (macOS):    DATA_FILE = "~/Documents/DeskReporter/report.xlsx"
#
# Leave it empty ("") to let DeskReporter ask for the file the first
# time a report is sent. That choice is then remembered in settings.json in
# the user's DeskReporter config folder.
DATA_FILE = ""
# ---------------------------------------------------------------------------

log = logging.getLogger(__name__)


def config_dir() -> Path:
    """Return the per-user DeskReporter config folder (not created here)."""
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming")
        return base / "DeskReporter"
    base = Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config")
    return base / "deskreporter"


def settings_file() -> Path:
    return config_dir() / "settings.json"


def load_data_file() -> Path | None:
    """Return the data file: DATA_FILE above if set, else the remembered choice.

    Returns None if no file has been set or chosen yet.
    """
    if DATA_FILE.strip():
        return Path(DATA_FILE.strip()).expanduser()
    try:
        data = json.loads(settings_file().read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError) as exc:
        log.warning("Could not read %s: %s", settings_file(), exc)
        return None
    value = str(data.get("data_file") or "").strip()
    return Path(value).expanduser() if value else None


def save_data_file(path: Path) -> None:
    """Store the data file path in the shared settings file."""
    target = settings_file()
    target.parent.mkdir(parents=True, exist_ok=True)
    data = {}
    try:
        data = json.loads(target.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        pass
    data["data_file"] = str(path)
    target.write_text(json.dumps(data, indent=2), encoding="utf-8")


def setup_logging(app_name: str) -> None:
    """Log warnings and errors to a size-limited file in the config folder."""
    from logging.handlers import RotatingFileHandler

    folder = config_dir()
    try:
        folder.mkdir(parents=True, exist_ok=True)
        handler = RotatingFileHandler(
            folder / f"{app_name}.log", maxBytes=256_000, backupCount=2, encoding="utf-8"
        )
    except OSError:
        handler = logging.StreamHandler()
    handler.setFormatter(logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s"))
    logging.basicConfig(level=logging.INFO, handlers=[handler])
