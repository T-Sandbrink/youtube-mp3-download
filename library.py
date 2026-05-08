import re
import shutil
from pathlib import Path

from config import APPLE_MUSIC_AUTO_IMPORT


INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_filename(artist: str, title: str) -> str:
    raw = f"{artist} - {title}.mp3"
    cleaned = INVALID_FILENAME_CHARS.sub("_", raw).strip()
    return cleaned[:240]


def add_to_apple_music(mp3_path: Path, artist: str, title: str) -> Path:
    """Move the MP3 into the Apple Music auto-import folder.

    Apple Music for Windows watches this folder and imports anything dropped in,
    moving it onward to the actual library tree on its own.
    """
    APPLE_MUSIC_AUTO_IMPORT.mkdir(parents=True, exist_ok=True)
    target = APPLE_MUSIC_AUTO_IMPORT / _safe_filename(artist, title)

    if target.exists():
        stem = target.stem
        i = 2
        while True:
            candidate = APPLE_MUSIC_AUTO_IMPORT / f"{stem} ({i}).mp3"
            if not candidate.exists():
                target = candidate
                break
            i += 1

    shutil.move(str(mp3_path), str(target))
    return target
