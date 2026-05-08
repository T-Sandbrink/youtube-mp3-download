import re
import shutil
from pathlib import Path


INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _safe_filename(artist: str, title: str) -> str:
    raw = f"{artist} - {title}.mp3"
    cleaned = INVALID_FILENAME_CHARS.sub("_", raw).strip()
    return cleaned[:240]


def add_to_target(mp3_path: Path, artist: str, title: str, target_dir: Path) -> Path:
    """Move the MP3 into `target_dir`, deduping the filename if needed.

    Used for both Apple Music auto-import (where the app picks the file up)
    and a plain "save to folder" mode. Source is assumed to be a temp file
    that we own; this is a move, not a copy.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / _safe_filename(artist, title)

    if target.exists():
        stem = target.stem
        i = 2
        while True:
            candidate = target_dir / f"{stem} ({i}).mp3"
            if not candidate.exists():
                target = candidate
                break
            i += 1

    shutil.move(str(mp3_path), str(target))
    return target
