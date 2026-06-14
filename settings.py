import json
from dataclasses import asdict, dataclass
from pathlib import Path
from threading import Lock
from typing import Literal

from config import (
    APP_STATE_DIR,
    APPLE_MUSIC_AUTO_IMPORT,
    DEFAULT_PC_FOLDER,
    DEFAULT_VIDEO_FOLDER,
    IS_WINDOWS,
    SEARCH_RESULTS,
    SETTINGS_FILE,
    SUPPORTED_COOKIE_BROWSERS,
)


Mode = Literal["watch", "folder"]
Theme = Literal["light", "dark"]
Resolution = Literal["best", "2160", "1440", "1080", "720", "480"]
CookieSource = Literal["none", "browser", "file"]

VALID_RESOLUTIONS = ("best", "2160", "1440", "1080", "720", "480")
VALID_COOKIE_SOURCES = ("none", "browser", "file")

# Clamp the user-chosen search-result count to a sane range.
MIN_SEARCH_RESULTS = 1
MAX_SEARCH_RESULTS = 25

_lock = Lock()


@dataclass
class Settings:
    mode: Mode = "folder"
    pc_folder: str = str(DEFAULT_PC_FOLDER)
    theme: Theme = "light"
    video_folder: str = str(DEFAULT_VIDEO_FOLDER)
    video_resolution: Resolution = "best"
    search_results: int = SEARCH_RESULTS
    # Cookie auth for members-only / age-gated videos. "none" = public only.
    cookie_source: CookieSource = "none"
    cookie_browser: str = "firefox"
    cookie_file: str = ""

    @property
    def pc_folder_path(self) -> Path:
        return Path(self.pc_folder)

    @property
    def video_folder_path(self) -> Path:
        return Path(self.video_folder)


def cookie_opts(s: Settings) -> dict:
    """Translate cookie settings into yt-dlp options (empty dict when disabled).

    Merge the result into any yt-dlp opts dict to authenticate requests so that
    members-only / age-gated videos become reachable.
    """
    if s.cookie_source == "browser" and s.cookie_browser:
        return {"cookiesfrombrowser": (s.cookie_browser,)}
    if s.cookie_source == "file" and s.cookie_file:
        return {"cookiefile": s.cookie_file}
    return {}


def clamp_search_results(value) -> int:
    """Coerce a stored/user value into [MIN, MAX]; fall back to default on junk."""
    try:
        n = int(value)
    except (TypeError, ValueError):
        return SEARCH_RESULTS
    return max(MIN_SEARCH_RESULTS, min(MAX_SEARCH_RESULTS, n))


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
        res_raw = data.get("video_resolution", defaults.video_resolution)
        resolution = res_raw if res_raw in VALID_RESOLUTIONS else "best"
        src_raw = data.get("cookie_source", defaults.cookie_source)
        cookie_source = src_raw if src_raw in VALID_COOKIE_SOURCES else "none"
        browser_raw = data.get("cookie_browser", defaults.cookie_browser)
        cookie_browser = (
            browser_raw if browser_raw in SUPPORTED_COOKIE_BROWSERS else "firefox"
        )
        return Settings(
            mode=data.get("mode", defaults.mode),
            pc_folder=data.get("pc_folder", defaults.pc_folder),
            theme=theme,
            video_folder=data.get("video_folder", defaults.video_folder),
            video_resolution=resolution,
            search_results=clamp_search_results(
                data.get("search_results", defaults.search_results)
            ),
            cookie_source=cookie_source,
            cookie_browser=cookie_browser,
            cookie_file=str(data.get("cookie_file", defaults.cookie_file) or ""),
        )


def save(settings: Settings) -> None:
    with _lock:
        APP_STATE_DIR.mkdir(parents=True, exist_ok=True)
        tmp = SETTINGS_FILE.with_suffix(".json.tmp")
        tmp.write_text(json.dumps(asdict(settings), indent=2), encoding="utf-8")
        tmp.replace(SETTINGS_FILE)
