import os
from pathlib import Path

WATCH_TAG = "WatchSync"

APPLE_MUSIC_AUTO_IMPORT = (
    Path.home() / "Music" / "Apple Music" / "Media" / "Automatically Add to Apple Music"
)

_APP_DATA = Path(os.environ.get("LOCALAPPDATA", Path.home() / "AppData" / "Local"))
APP_STATE_DIR = _APP_DATA / "youtube_mp3_download"
HISTORY_FILE = APP_STATE_DIR / "history.json"

SEARCH_RESULTS = 5
MP3_BITRATE = "192"
