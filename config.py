import os
import sys
from pathlib import Path

WATCH_TAG = "WatchSync"
SEARCH_RESULTS = 5
MP3_BITRATE = "192"

# Browsers yt-dlp can pull cookies from (for members-only / age-gated videos).
# Order = how they're offered in the cookie dialog dropdown.
SUPPORTED_COOKIE_BROWSERS = (
    "firefox", "chrome", "edge", "brave", "opera", "chromium", "vivaldi", "safari",
)

IS_WINDOWS = sys.platform == "win32"
IS_MACOS = sys.platform == "darwin"
IS_LINUX = not (IS_WINDOWS or IS_MACOS)


def _app_state_dir() -> Path:
    if IS_WINDOWS:
        base = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
    elif IS_MACOS:
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    return base / "youtube_mp3_download"


APP_STATE_DIR = _app_state_dir()
HISTORY_FILE = APP_STATE_DIR / "history.json"
SETTINGS_FILE = APP_STATE_DIR / "settings.json"

# Apple Music auto-import folder is Windows-only here. macOS would map to
# ~/Music/Music/Media.localized/Automatically Add to Music.localized/ but is
# out of scope; Linux has no Apple Music at all.
APPLE_MUSIC_AUTO_IMPORT: Path | None = (
    Path.home() / "Music" / "Apple Music" / "Media" / "Automatically Add to Apple Music"
    if IS_WINDOWS
    else None
)

DEFAULT_PC_FOLDER = Path.home() / "Music" / "YouTube Downloads"
DEFAULT_VIDEO_FOLDER = Path.home() / "Videos" / "YouTube Downloads"
