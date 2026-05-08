"""Smoke test new features: history dedup + folder import with album tag.

Mocks APPLE_MUSIC_AUTO_IMPORT to a temp dir so the real Apple Music library
is never touched.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import config

# Redirect Apple Music auto-import to a temp dir before importing the modules
# that read this constant.
_TMP_LIB = Path(tempfile.mkdtemp(prefix="ytmp3_fakelib_"))
config.APPLE_MUSIC_AUTO_IMPORT = _TMP_LIB

# Also redirect history file to a temp location
_TMP_HISTORY = Path(tempfile.mkdtemp(prefix="ytmp3_history_"))
config.HISTORY_FILE = _TMP_HISTORY / "history.json"
config.APP_STATE_DIR = _TMP_HISTORY

import history  # noqa: E402
import folder_import  # noqa: E402
import library  # noqa: E402

# library and folder_import import APPLE_MUSIC_AUTO_IMPORT at module load,
# so patch their references too.
library.APPLE_MUSIC_AUTO_IMPORT = _TMP_LIB
folder_import.APPLE_MUSIC_AUTO_IMPORT = _TMP_LIB

from mutagen.id3 import ID3  # noqa: E402

from downloader import download  # noqa: E402


def _step(n: int, msg: str) -> None:
    print(f"\n[{n}] {msg}")


def main() -> int:
    failures: list[str] = []

    _step(1, "History: schrijven, lezen, dedup")
    history.mark_done("VIDEO_X", "Foo", "Bar")
    if not history.is_known("VIDEO_X"):
        failures.append("history.is_known() faalt na mark_done")
    if history.is_known("UNKNOWN_VIDEO"):
        failures.append("history.is_known() returns True voor onbekende ID")
    print("  OK")

    _step(2, "Download een test-MP3 (we hergebruiken hem voor de folder-import test)")
    src_dir = Path(tempfile.mkdtemp(prefix="ytmp3_src_"))
    dl = download(
        "https://www.youtube.com/watch?v=W8r-tXRLazs",
        workdir=src_dir,
        progress=lambda m: None,
    )
    print(f"  bestand: {dl.mp3_path.name}, artist={dl.artist!r}, title={dl.title!r}")

    _step(3, "Folder-import: bouw tijdelijke mapstructuur")
    test_root = Path(tempfile.mkdtemp(prefix="ytmp3_testroot_"))
    album_dir = test_root / "Test Album"
    album_dir.mkdir()
    # File in a subfolder → album tag should be set to "Test Album"
    in_album = album_dir / "01 - Sample Song.mp3"
    shutil.copy2(dl.mp3_path, in_album)
    # Loose file at root → album tag should NOT be set
    loose = test_root / "Some Loose Song.mp3"
    shutil.copy2(dl.mp3_path, loose)

    _step(4, "Run import_folder")
    stats = folder_import.import_folder(test_root, progress=lambda m: print(f"   {m}"))
    print(f"  stats: {stats}")
    if stats.get("imported") != 2:
        failures.append(f"verwacht 2 imports, kreeg {stats.get('imported')}")
    if stats.get("failed"):
        failures.append(f"{stats['failed']} files faalden")

    _step(5, "Check tags op geïmporteerde files in fake-library")
    library_files = sorted(_TMP_LIB.glob("*.mp3"))
    print(f"  {len(library_files)} files in fake-library:")
    for f in library_files:
        tags = ID3(f)
        album = tags.get("TALB")
        artist = tags.get("TPE1")
        title = tags.get("TIT2")
        grp1 = tags.get("GRP1")
        print(f"   - {f.name}")
        print(f"       TPE1={artist}  TIT2={title}  TALB={album}  GRP1={grp1}")
        if not grp1 or grp1.text[0] != "WatchSync":
            failures.append(f"{f.name}: GRP1 != WatchSync")
        if "Sample Song" in f.name and (not album or album.text[0] != "Test Album"):
            failures.append(f"{f.name}: TALB != 'Test Album'")
        if "Loose" in f.name and album:
            failures.append(f"{f.name}: TALB zou leeg moeten zijn (loose file)")

    # cleanup
    shutil.rmtree(src_dir, ignore_errors=True)
    shutil.rmtree(test_root, ignore_errors=True)
    shutil.rmtree(_TMP_LIB, ignore_errors=True)
    shutil.rmtree(_TMP_HISTORY, ignore_errors=True)

    print()
    if failures:
        print("FAIL:")
        for f in failures:
            print(f"  - {f}")
        return 1
    print("ALL OK")
    return 0


if __name__ == "__main__":
    sys.exit(main())
