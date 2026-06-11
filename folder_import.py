"""Restructure an existing folder of MP3s with album tags + WatchSync grouping.

For each MP3:
  - Album tag set from the parent folder's name (only when MP3 lives in a
    subfolder of the chosen root, so loose files at the root stay album-less).
  - Watch grouping (TIT1/GRP1) set so the smart playlist picks them up.
  - Artist/title filled in from the filename ("Artist - Title.mp3") only when
    those tags are missing, so existing metadata is never overwritten.
The original file is left in place — a tagged copy is dropped into the
configured target directory (Apple Music auto-import or PC folder).
"""
import re
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from mutagen.id3 import ID3, ID3NoHeaderError, GRP1, TALB, TIT1, TIT2, TPE1

from config import WATCH_TAG
from library import add_to_target


LEADING_TRACK_RE = re.compile(r"^\s*\d{1,3}[\s._-]+")


@dataclass
class ImportStats:
    imported: int = 0
    skipped: int = 0
    failed: int = 0

    def to_dict(self) -> dict:
        return {"imported": self.imported, "skipped": self.skipped, "failed": self.failed}


def _filename_artist_title(stem: str) -> tuple[str | None, str]:
    cleaned = LEADING_TRACK_RE.sub("", stem)
    for sep in (" - ", " – ", " — "):
        if sep in cleaned:
            left, right = cleaned.split(sep, 1)
            return left.strip() or None, right.strip()
    return None, cleaned.strip()


def _process_one(mp3_path: Path, album_from_folder: str | None) -> Path:
    """Make a tagged copy of mp3_path in a temp dir, return temp file path."""
    tmpdir = Path(tempfile.mkdtemp(prefix="ytmp3_import_"))
    tmp_file = tmpdir / mp3_path.name
    shutil.copy2(mp3_path, tmp_file)

    try:
        tags = ID3(tmp_file)
    except ID3NoHeaderError:
        tags = ID3()

    existing_artist = tags.get("TPE1")
    existing_title = tags.get("TIT2")
    existing_album = tags.get("TALB")

    parsed_artist, parsed_title = _filename_artist_title(mp3_path.stem)

    if not existing_artist and parsed_artist:
        tags["TPE1"] = TPE1(encoding=3, text=parsed_artist)
    if not existing_title:
        tags["TIT2"] = TIT2(encoding=3, text=parsed_title)
    if not existing_album and album_from_folder:
        tags["TALB"] = TALB(encoding=3, text=album_from_folder)

    tags["TIT1"] = TIT1(encoding=3, text=WATCH_TAG)
    tags["GRP1"] = GRP1(encoding=3, text=WATCH_TAG)
    tags.save(tmp_file, v2_version=3)

    return tmp_file


def import_folder(
    root: Path,
    target_dir: Path,
    progress: Callable[[str], None] | None = None,
) -> dict:
    """Recursively restructure MP3s from `root` and drop tagged copies into
    `target_dir` (Apple Music auto-import folder or a chosen PC folder).

    Returns a stats dict: {imported, skipped, failed}.
    """
    if not root.exists() or not root.is_dir():
        raise ValueError(f"Map bestaat niet: {root}")

    target_dir.mkdir(parents=True, exist_ok=True)
    target_resolved = target_dir.resolve()

    stats = ImportStats()
    mp3_files = sorted(root.rglob("*.mp3"))
    total = len(mp3_files)

    for i, mp3_path in enumerate(mp3_files, start=1):
        # Don't re-process files already inside the target tree.
        try:
            if target_resolved in mp3_path.resolve().parents:
                stats.skipped += 1
                continue
        except OSError:
            pass

        # Read existing artist/title from tags so the destination filename is
        # nicely "Artist - Title.mp3" if that info is already known.
        existing_artist = ""
        existing_title = ""
        try:
            t = ID3(mp3_path)
            if t.get("TPE1"):
                existing_artist = str(t["TPE1"].text[0])
            if t.get("TIT2"):
                existing_title = str(t["TIT2"].text[0])
        except Exception:
            # Best-effort read; on any tag error fall back to the filename parse.
            pass

        parsed_artist, parsed_title = _filename_artist_title(mp3_path.stem)
        artist = existing_artist or parsed_artist or "Unknown Artist"
        title = existing_title or parsed_title or mp3_path.stem

        parent = mp3_path.parent
        album_from_folder = parent.name if parent != root else None

        if progress:
            progress(f"[{i}/{total}] {artist} — {title}")

        try:
            tmp_file = _process_one(mp3_path, album_from_folder)
            add_to_target(tmp_file, artist, title, target_dir)
            shutil.rmtree(tmp_file.parent, ignore_errors=True)
            stats.imported += 1
        except Exception:
            stats.failed += 1

    return stats.to_dict()
