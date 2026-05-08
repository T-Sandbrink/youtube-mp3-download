"""Smoke test: search, download, verify tags. Does NOT touch Apple Music folder."""
import shutil
import sys
import tempfile
from pathlib import Path

from mutagen.id3 import ID3

from downloader import download
from youtube_search import search

QUERY = "video killed the radio star buggles"


def main() -> int:
    print(f"[1/3] Zoeken: {QUERY!r}")
    results = search(QUERY, limit=3)
    if not results:
        print("FAIL: geen resultaten"); return 1
    for i, r in enumerate(results):
        print(f"  {i}. {r.display()}")
    chosen = results[0]
    print(f"-> kies: {chosen.display()}  ({chosen.url})")

    tmp = Path(tempfile.mkdtemp(prefix="ytmp3_smoke_"))
    try:
        print(f"[2/3] Downloaden naar {tmp}")
        dl = download(chosen.url, workdir=tmp, progress=lambda m: print(f"    {m}"))
        print(f"  artist={dl.artist!r}  title={dl.title!r}")
        print(f"  bestand: {dl.mp3_path}  ({dl.mp3_path.stat().st_size:,} bytes)")

        print("[3/3] Tags controleren")
        tags = ID3(dl.mp3_path)
        tpe1 = tags.get("TPE1")
        tit2 = tags.get("TIT2")
        tit1 = tags.get("TIT1")
        grp1 = tags.get("GRP1")
        apic = [k for k in tags.keys() if k.startswith("APIC")]
        print(f"  TPE1 (artist):   {tpe1}")
        print(f"  TIT2 (title):    {tit2}")
        print(f"  TIT1 (grouping): {tit1}")
        print(f"  GRP1 (grouping): {grp1}")
        print(f"  APIC (cover):    {apic if apic else 'GEEN'}")

        problems = []
        if not tpe1: problems.append("TPE1 ontbreekt")
        if not tit2: problems.append("TIT2 ontbreekt")
        if not tit1 or tit1.text[0] != "WatchSync": problems.append("TIT1 != WatchSync")
        if not grp1 or grp1.text[0] != "WatchSync": problems.append("GRP1 != WatchSync")
        if not apic: problems.append("Geen embedded album-art")

        if problems:
            print("FAIL: " + "; ".join(problems))
            return 2
        print("OK: alle tags aanwezig en correct")
        return 0
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    sys.exit(main())
