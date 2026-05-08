import json
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from typing import Literal

from config import (
    APP_STATE_DIR,
    APPLE_MUSIC_AUTO_IMPORT,
    DEFAULT_PC_FOLDER,
    IS_WINDOWS,
    SETTINGS_FILE,
)


Mode = Literal["watch", "folder"]
Theme = Literal["light", "dark"]

_lock = Lock()


@dataclass
class Settings:
    mode: Mode = "folder"
    pc_folder: str = str(DEFAULT_PC_FOLDER)
    theme: Theme = "light"

    @property
    def pc_folder_path(self) -> Path:
        return Path(self.pc_folder)


def _default() -> Settings:
    """Pick a sensible default mode based on whether Apple Music is reachable.

    Watch mode requires Apple Music for Windows (or macOS), so on Linux we
    always start in folder mode. On Windows we still default to folder mode
    if the auto-import directory hasn't been created yet — Apple Music
    creates it on first launch, so its absence is a strong signal that the
    user hasn't set Apple Music up.
    """
    watch_available = (
        IS_WINDOWS
        and APPLE_MUSIC_AUTO_IMPORT is not None
        and APPLE_MUSIC_AUTO_IMPORT.exists()
    )
    return Settings(mode="watch" if watch_available else "folder")


def load() -> Settings:
    with _lock:
        if not SETTINGS_FILE.exists():
            return _default()
        try:
            data = json.loads(SETTINGS_FILE.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return _default()
        defaults = _default()
        # Migrate older "auto" theme value (no longer supported) → "light"
        theme_raw = data.get("theme", defaults.theme)
        theme = theme_raw if theme_raw in ("light", "dark") else "light"
        return Settings(
            mode=data.get("mode", defaults.mode),
            pc_folder=data.get("pc_folder", defaults.pc_folder),
            theme=theme,
        )


def save(settings: Settings) -> None:
    with _lock:
        APP_STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)
