# Agent guide — youtube_mp3_download

This file is a primer for any AI coding agent (Claude Code, Cursor, etc.)
working on this project. Read it before making changes — it captures the
hard constraints and conventions that aren't obvious from the code alone.

## What this project does

A Windows GUI tool that downloads YouTube audio as tagged MP3s and feeds
them into the user's Apple Music library, with the goal of making the
songs land on their **Apple Watch** for offline playback during runs.

The user is on Windows 11, runs Apple Music for Windows, and uses an
iPhone + Apple Watch.

## The hard platform constraint (don't try to "fix" this)

You **cannot** push music directly from a PC to an Apple Watch. There is
no API, no USB sync, no Windows tool. Anyone proposing such a feature is
proposing something impossible. The actual chain is:

```
PC  →  Apple Music for Windows  →  iPhone (sync)  →  Watch (when charging)
```

This tool only automates the **first arrow**. The rest is plumbing the
user has set up once: a smart playlist on iPhone Apple Music that filters
on `Grouping == "WatchSync"` and is configured to sync to the Watch.

If a future request asks for "direct watch sync" or "automatic Apple Music
playlist add", the answer is: not possible on Windows. The smart-playlist
trick is the only working approach. Apple Music for Windows has **no**
COM/AppleScript automation surface (unlike legacy iTunes).

## Architecture

```
main.py            -> entrypoint (one-liner that starts the GUI)
gui.py             -> Tkinter UI; threading boundary lives here
youtube_search.py  -> yt-dlp wrappers: search() + expand_url()
downloader.py      -> yt-dlp download + ffmpeg → MP3 + mutagen ID3 write
library.py         -> move file into Apple Music auto-import folder
folder_import.py   -> bulk-import existing on-disk MP3s with album tags
history.py         -> JSON-backed dedup keyed by YouTube video ID
config.py          -> paths + constants (WATCH_TAG, paths, bitrate)
```

Module dependencies flow downward: `gui` depends on everything; `config`
depends on nothing; the worker modules don't import each other (except
`folder_import` reusing `library.add_to_apple_music`).

## Key constants and conventions

- **`WATCH_TAG = "WatchSync"`** in `config.py` — case-sensitive, MUST match
  the value the user configured in their iPhone smart-playlist rule. Don't
  rename without coordinating with the user.
- **Both `TIT1` and `GRP1` ID3 frames are set** to `WATCH_TAG`. Apple has
  used both over time for the "Grouping" field; setting both ensures the
  tag is visible in any version of Apple Music. Never write only one.
- **Apple Music auto-import folder**:
  `~\Music\Apple Music\Media\Automatically Add to Apple Music\`. Anything
  dropped here is auto-imported by Apple Music for Windows. This is the
  ONLY supported entry point — don't try to write to the actual library
  tree (`Apple Music\Media\Music\`), Apple Music will not pick it up and
  may corrupt its own database.
- **History file** lives in `%LOCALAPPDATA%\youtube_mp3_download\history.json`,
  NOT inside the project directory. Don't move it into the repo.

## Behavioral invariants

These are deliberate choices. Don't change them without asking the user.

1. **Folder import is COPY, not MOVE.** `folder_import.py` makes a tagged
   copy in a temp dir, then `add_to_apple_music` moves the temp file into
   auto-import. The user's original files in the source folder are
   untouched. Never change to a destructive move — risk of data loss.
2. **`library.add_to_apple_music` IS a move** (from temp → auto-import).
   That's fine because the source is a temp file we created.
3. **Existing ID3 tags are not overwritten in folder-import**. If the
   user already has good tags on their MP3s, we only fill in what's
   missing. The `WatchSync` grouping (TIT1/GRP1) is the exception — it's
   always set/overwritten.
4. **Dedup is by YouTube video ID, not by title or file content.** The
   user can intentionally re-download a different version of "the same"
   song if it has a different video ID. That's a feature.
5. **No telemetry, no external API calls** beyond yt-dlp's own contact
   with YouTube. Don't add MusicBrainz, Last.fm, etc. without asking — the
   user explicitly opted out of external metadata enrichment.

## Threading model in `gui.py`

The Tkinter `mainloop` runs on the main thread. Long operations
(`search`, `expand_url`, `download`, `import_folder`) run in
`threading.Thread(daemon=True)` workers. UI updates from workers go
through `self.root.after(0, ...)` callbacks. The `_set_status` helper
already wraps `after()` so it's safe to call from any thread.

There is one global "busy" flag (`self.busy`) — only one heavy operation
runs at a time. No queue, no cancellation. If you add cancellation, do it
via a `threading.Event` that the workers check between tracks; don't try
to interrupt an in-flight `yt-dlp` call.

## Common pitfalls (we've already hit these)

- **`extract_flat=True` returns lazy entries** — wrap in `list(...)`
  before iterating, especially if you'll iterate twice.
- **`default_search` option doesn't always trigger** — pass the search
  query as `f"ytsearch{N}:{query}"` directly to `extract_info`. We had a
  bug where `default_search` returned 0 results.
- **YouTube radio/Mix playlists** start with `RD` in the `list=` param.
  These auto-generate ~25 tracks per visit and aren't a stable album.
  `_has_playlist()` in `youtube_search.py` excludes them deliberately.
- **`pythonw.exe` vs `python.exe`** — launch the GUI with `pythonw.exe`
  to avoid a stray console window on Windows.
- **Filename collisions** — `library._safe_filename` strips Windows-illegal
  chars and `add_to_apple_music` handles `(2)`, `(3)`, ... suffixes when
  a target already exists. Don't bypass that.

## Testing

Two smoke tests, both written to be self-contained:

- `_smoke_test.py` — does a real YouTube download (Buggles, ~5 MB) into a
  temp dir, verifies all ID3 tags. Doesn't write to Apple Music.
- `_smoke_test_features.py` — monkey-patches `config.APPLE_MUSIC_AUTO_IMPORT`
  and `config.HISTORY_FILE` to temp dirs **before** importing dependent
  modules. This is important because `library.py` and `folder_import.py`
  capture the constant at import time. If you add a new module that reads
  `APPLE_MUSIC_AUTO_IMPORT`, also patch it in the test.

Run them from the project root, in the venv:

```powershell
.\.venv\Scripts\python.exe _smoke_test.py
.\.venv\Scripts\python.exe _smoke_test_features.py
```

Both should exit 0 / print `ALL OK`. If you change `downloader.py` or
`folder_import.py`, run them.

## Things you should ASK before doing

- Renaming `WATCH_TAG` (breaks user's iPhone smart playlist setup)
- Switching from `pip` + venv to a different package manager
- Changing the auto-import folder path (Apple Music's behavior depends on
  this exact location)
- Adding any "auto-delete original" behavior to folder import
- Adding network calls beyond yt-dlp
- Writing to the actual Apple Music library tree (the `Music\` subdir,
  not the auto-import folder)

## Things you can do without asking

- Refactor internal helpers in any module (as long as public function
  signatures stay the same)
- Add new ID3 tag fields (year, genre, etc.) on download
- Improve the artist/title parsing heuristic in `downloader._split_artist_title`
- Add new GUI features that fit the existing layout (search bar at top,
  list in middle, action buttons at bottom)
- Add cancellation support via a `threading.Event`
- Bump dependency versions in `requirements.txt` after smoke tests pass

## Style

- Type hints on public functions, optional on private helpers.
- No external linting config; aim for `black`-style formatting.
- Dutch user-facing strings (status messages, dialogs, button labels).
  Code identifiers and comments stay English.
- Don't add docstrings that just restate the function name. Multi-line
  docstrings ONLY when the behavior has non-obvious constraints worth
  explaining (the existing `folder_import.import_folder` docstring is
  the bar).

## Out-of-scope ideas (the user has explicitly declined or postponed)

- MusicBrainz / external metadata enrichment
- Direct USB sync to Watch (impossible)
- Automatic Apple Music playlist insertion via API (impossible on Windows)
- Cancellation / pause UI (not requested yet, but easy to add later)
- Concurrent downloads (single-stream is fine for this use case)
