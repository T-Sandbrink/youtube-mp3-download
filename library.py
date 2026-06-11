import re
import shutil
from pathlib import Path


INVALID_FILENAME_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')


def _sanitize(name: str) -> str:
    return INVALID_FILENAME_CHARS.sub("_", name).strip()


def _safe_filename(artist: str, title: str) -> str:
    # Cap the stem at 236 so the ".mp3" extension always survives (240 total).
    return _sanitize(f"{artist} - {title}")[:236] + ".mp3"


def _dedupe(target_dir: Path, target: Path) -> Path:
    """If `target` exists, return the first free '... (N)' variant."""
    if not target.exists():
        return target
    stem, suffix = target.stem, target.suffix
    i = 2
    while True:
        candidate = target_dir / f"{stem} ({i}){suffix}"
        if not candidate.exists():
            return candidate
        i += 1


def add_to_target(mp3_path: Path, artist: str, title: str, target_dir: Path) -> Path:
    """Move the MP3 into `target_dir`, deduping the filename if needed.

    Used for both Apple Music auto-import (where the app picks the file up)
    and a plain "save to folder" mode. Source is assumed to be a temp file
    that we own; this is a move, not a copy.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    target = _dedupe(target_dir, target_dir / _safe_filename(artist, title))
    shutil.move(str(mp3_path), str(target))
    return target


def add_video_to_target(video_path: Path, title: str, target_dir: Path) -> Path:
    """Move a downloaded video into `target_dir` named after its title.

    Keeps the source file's extension (usually .mp4). Source is a temp file we
    own; this is a move, not a copy.
    """
    target_dir.mkdir(parents=True, exist_ok=True)
    name = _sanitize(title)[:236] + video_path.suffix
    target = _dedupe(target_dir, target_dir / name)
    shutil.move(str(video_path), str(target))
    return target
