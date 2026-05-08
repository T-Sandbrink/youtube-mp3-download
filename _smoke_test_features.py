"""Smoke test: history dedup + folder-restructure + add_to_target + settings.

All file operations are redirected to temp dirs so the real Apple Music
library is never touched.
"""
import shutil
import sys
import tempfile
from pathlib import Path

import config

# Redirect persisted state to temp dirs before importing modules that read
# these constants at import time.
_TMP_LIB = Path(tempfile.mkdtemp(prefix="ytmp3_fakelib_"))
_TMP_STATE = Path(tempfile.mkdtemp(prefix="ytmp3_state_"))
config.APPLE_MUSIC_AUTO_IMPORT = _TMP_LIB
config.APP_STATE_DIR = _TMP_STATE
config.HISTORY_FILE = _TMP_STATE / "history.json"
config.SETTINGS_FILE = _TMP_STATE / "settings.json"
config.DEFAULT_PC_FOLDER = _TMP_STATE / "pc-music"

import history  # noqa: E402
import folder_import  # noqa: E402
import library  # noqa: E402
import settings as settings_mod  # noqa: E402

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

    _step(2, "Settings: defaults + load/save round-trip")
    s = settings_mod.load()
    print(f"  defaults: mode={s.mode}, pc_folder={s.pc_folder}, theme={s.theme}")
    s.mode = "folder"
    s.theme = "dark"
    settings_mod.save(s)
    s2 = settings_mod.load()
    if s2.mode != "folder" or s2.theme != "dark":
        failures.append(f"settings round-trip failed: {s2}")
    else:
        print("  OK (round-trip)")

    _step(3, "Download een test-MP3 (we hergebruiken hem voor de map-test)")
    src_dir = Path(tempfile.mkdtemp(prefix="ytmp3_src_"))
    dl = download(
        "https://www.youtube.com/watch?v=W8r-tXRLazs",
        workdir=src_dir,
        progress=lambda m: None,
    )
    print(f"  bestand: {dl.mp3_path.name}, artist={dl.artist!r}, title={dl.title!r}")

    _step(4, "library.add_to_target naar custom folder")
    custom_dir = Path(tempfile.mkdtemp(prefix="ytmp3_custom_"))
    src_for_target = src_dir / "for_target.mp3"
    shutil.copy2(dl.mp3_path, src_for_target)
    landed = library.add_to_target(src_for_target, dl.artist, dl.title, custom_dir)
    if not landed.exists() or landed.parent != custom_dir:
        failures.append(f"add_to_target landed in wrong dir: {landed}")
    else:
        print(f"  OK: {landed.name} in {custom_dir}")

    _step(5, "folder_import.import_folder met expliciete target_dir")
    test_root = Path(tempfile.mkdtemp(prefix="ytmp3_testroot_"))
    album_dir = test_root / "Test Album"
    album_dir.mkdir()
    in_album = album_dir / "01 - Sample Song.mp3"
    shutil.copy2(dl.mp3_path, in_album)
    loose = test_root / "Some Loose Song.mp3"
    shutil.copy2(dl.mp3_path, loose)

    target_for_import = Path(tempfile.mkdtemp(prefix="ytmp3_target_"))
    stats = folder_import.import_folder(
        test_root, target_for_import, progress=lambda m: print(f"   {m}")
    )
    print(f"  stats: {stats}")
    if stats.get("imported") != 2:
        failures.append(f"verwacht 2 imports, kreeg {stats.get('imported')}")
    if stats.get("failed"):
        failures.append(f"{stats['failed']} files faalden")

    _step(6, "Check tags op herstructureerde files")
    files = sorted(target_for_import.glob("*.mp3"))
    has_album_tag = False
    has_no_album = False
    for f in files:
        tags = ID3(f)
        album = tags.get("TALB")
        grp1 = tags.get("GRP1")
        print(f"   - {f.name}: TALB={album}  GRP1={grp1}")
        if not grp1 or grp1.text[0] != "WatchSync":
            failures.append(f"{f.name}: GRP1 != WatchSync")
        if album and album.text[0] == "Test Album":
            has_album_tag = True
        if album is None:
            has_no_album = True
    if not has_album_tag:
        failures.append("Geen file met TALB='Test Album' gevonden")
    if not has_no_album:
        failures.append("Geen file zonder TALB gevonden (loose file)")

    # cleanup
    shutil.rmtree(src_dir, ignore_errors=True)
    shutil.rmtree(test_root, ignore_errors=True)
    shutil.rmtree(custom_dir, ignore_errors=True)
    shutil.rmtree(target_for_import, ignore_errors=True)
    shutil.rmtree(_TMP_LIB, ignore_errors=True)
    shutil.rmtree(_TMP_STATE, ignore_errors=True)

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
