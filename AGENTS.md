# Agent guide — youtube_mp3_download

This file is a primer for any AI coding agent (Claude Code, Cursor, etc.)
working on this project. Read it before making changes — it captures the
hard constraints and conventions that aren't obvious from the code alone.

## What this project does

A cross-platform GUI tool (Windows + Linux) that downloads YouTube audio as
tagged MP3s and routes them to one of two destinations:

- **Watch mode** (Windows only): drops MP3s into Apple Music for Windows'
  auto-import folder, where they reach the Apple Watch via a smart-playlist
  the user configured once on iPhone.
- **PC folder mode** (any OS): drops MP3s into a chosen folder. Works for
  users without the Apple ecosystem and is the only mode on Linux.

The toggle between modes lives at the top of the GUI. The owner is on
Windows 11 with iPhone + Apple Watch + Apple Music for Windows. Friends may
be on Linux or Windows-without-Apple — that's why both modes exist.

## The hard platform constraints (don't try to "fix" these)

1. **Apple Watch ⇐ PC sync does not exist.** No API, no USB, no Windows
   tool. The actual chain is:
   ```
   PC → Apple Music for Windows → iPhone (sync) → Watch (when charging)
   ```
   This tool only automates the first arrow. The rest is the user's iPhone
   smart playlist matching `Grouping == "WatchSync"`.

2. **Apple Music for Windows has NO automation surface** — no COM, no
   AppleScript, no scriptable URL handler. Don't propose "auto-add to
   playlist via API". The smart-playlist trick is the only working approach.

3. **Apple Music doesn't run on Linux.** The Watch path is Windows-only.
   On Linux the GUI hides the toggle and forces folder mode (see
   `IS_WINDOWS` branches in `gui.py` and `settings.py`).

If a future request asks to bypass any of the above, the answer is: not
possible. Don't waste cycles on it.

## Architecture

```
main.py            -> entrypoint (one-liner that starts the GUI)
gui.py             -> Tkinter UI + sv-ttk theme; threading boundary lives here
youtube_search.py  -> yt-dlp wrappers: search() + expand_url()
downloader.py      -> yt-dlp download + ffmpeg → MP3 + mutagen ID3 write
library.py         -> add_to_target(): move tagged MP3 into a target dir
folder_import.py   -> bulk-restructure existing on-disk MP3s with album tags
history.py         -> JSON-backed dedup keyed by YouTube video ID
settings.py        -> JSON-backed user prefs (mode, pc_folder, theme)
config.py          -> platform-aware paths + constants
installer/
  build.ps1                  -> Windows installer build orchestrator
  youtube_watch_sync.spec    -> PyInstaller spec
  setup.iss                  -> Inno Setup wizard script
  vendor/                    -> ffmpeg.exe + ffprobe.exe (downloaded by build.ps1)
  linux/install.sh           -> Linux install script (venv + launcher + .desktop)
```

Module dependencies flow downward: `gui` depends on everything; `config`
depends on nothing; `settings` depends only on `config`; worker modules
(`downloader`, `library`, `folder_import`, `history`) don't import each
other (except `folder_import` reusing `library.add_to_target`).

## Key constants and conventions

- **`WATCH_TAG = "WatchSync"`** in `config.py` — case-sensitive, MUST match
  the value the user configured in their iPhone smart-playlist rule. Don't
  rename without coordinating with the user.
- **Both `TIT1` and `GRP1` ID3 frames are set** to `WATCH_TAG`. Apple has
  used both over time for the "Grouping" field; setting both ensures the
  tag is visible in any version of Apple Music. Never write only one.
  Always apply WatchSync regardless of mode — it's free insurance if the
  user later switches modes.
- **`APPLE_MUSIC_AUTO_IMPORT: Path | None`** is `None` on non-Windows.
  Always check `IS_WINDOWS` (or `is None`) before using it.
- **`IS_WINDOWS`, `IS_MACOS`, `IS_LINUX`** in `config.py` — use these instead
  of `sys.platform == "win32"` strings throughout the codebase.
- **Platform-aware app data dir** (`config.APP_STATE_DIR`):
  - Windows: `%LOCALAPPDATA%\youtube_mp3_download\`
  - macOS: `~/Library/Application Support/youtube_mp3_download/`
  - Linux: `${XDG_DATA_HOME:-~/.local/share}/youtube_mp3_download/`
  Always derive paths from this constant; never hardcode platform paths in
  worker modules.
- **History and settings files** live in `APP_STATE_DIR`, not in the project
  directory. Don't move them into the repo.

## Behavioral invariants

These are deliberate choices. Don't change them without asking the user.

1. **Folder import is COPY, not MOVE.** `folder_import.py` makes a tagged
   copy in a temp dir, then `add_to_target` moves that temp file into the
   destination. The user's original files in the source folder are never
   touched. Don't change to a destructive move — risk of data loss.
2. **`library.add_to_target` IS a move** (from temp → destination). That's
   fine because the source is a temp file we created.
3. **Existing ID3 tags are not overwritten in folder-restructure**. If the
   user already has good tags, we only fill in what's missing. The
   `WatchSync` grouping (TIT1/GRP1) is the exception — it's always set.
4. **Dedup is by YouTube video ID, not by title or file content.** The
   user can intentionally re-download a different version of "the same"
   song if it has a different video ID. That's a feature.
5. **Both modes always tag with WatchSync** — costs nothing and works as
   forward-compat if a PC-mode user later switches to Watch mode.
6. **No telemetry, no extra external API calls** beyond yt-dlp's contact
   with YouTube. Don't add MusicBrainz, Last.fm, etc. without asking.

## Threading model in `gui.py`

The Tkinter `mainloop` runs on the main thread. Long operations
(`search`, `expand_url`, `download`, `import_folder`) run in
`threading.Thread(daemon=True)` workers. UI updates from workers go through
`self.root.after(0, ...)` callbacks. The `_set_status` and `_pct` helpers
already wrap `after()` so they're safe to call from any thread.

There is one global `self.busy` flag — only one heavy operation runs at a
time. No queue, no cancellation. If you add cancellation, do it via a
`threading.Event` that workers check between tracks; don't try to interrupt
an in-flight `yt-dlp` call.

The progress bar has two modes: determinate (download %) and indeterminate
(animated, used during search/expand and the ffmpeg conversion phase
between download finish and tag write).

## ffmpeg location

`downloader._FFMPEG_LOCATION` looks for `ffmpeg.exe` (or `ffmpeg`) next to
`sys.executable`. This is for the **PyInstaller bundle case**: the build
pipeline copies the binary into `dist/YouTubeWatchSync/`. Outside of a
PyInstaller bundle (`sys.frozen` is False), `_FFMPEG_LOCATION` is None and
yt-dlp falls back to PATH lookup, which is correct for both the dev venv
and the Linux install (where ffmpeg comes from `apt`/`dnf`/`pacman`).

If you add new ffmpeg-using code, use `_FFMPEG_LOCATION` rather than
re-detecting it.

## Build pipeline (Windows installer)

`installer/build.ps1` is the orchestrator. Steps:
1. Creates `installer/build-venv/` and installs `requirements.txt` +
   `pyinstaller`.
2. Downloads ffmpeg essentials build from gyan.dev, extracts `ffmpeg.exe`
   and `ffprobe.exe` into `installer/vendor/`. Cached — re-runs are fast.
3. Runs PyInstaller via `installer/youtube_watch_sync.spec` (onedir layout).
4. Copies `installer/vendor/ffmpeg.exe` and `ffprobe.exe` into
   `dist/YouTubeWatchSync/` next to the launcher.
5. Compiles `installer/setup.iss` with Inno Setup → Setup.exe.

Inno Setup 6 must be installed at `C:\Program Files (x86)\Inno Setup 6\`
(or pass `-IsccExe` to override). Without it the bundle is still produced
but step 5 fails.

The installer is **not code-signed**. Windows SmartScreen will warn users.
A code-signing cert (~$200/yr) would fix that — out of scope.

Distribution: upload `installer/output/YouTubeWatchSync-Setup.exe` as a
GitHub Release artifact. The repo can stay private; release downloads can
be public.

## Build pipeline (Linux install)

`installer/linux/install.sh` is idempotent. Steps:
1. Detects missing prerequisites (`python3`, `ffmpeg`, `python3-tk`) and
   prints distro-specific install commands. Bails out cleanly if any are
   missing.
2. Copies the source files to `~/.local/share/youtube_mp3_download/app/`.
3. Creates a venv at `~/.local/share/youtube_mp3_download/venv/` and
   installs `requirements.txt`.
4. Writes a launcher script at `~/.local/bin/youtube-watch-sync`.
5. Writes a `.desktop` file at `~/.local/share/applications/youtube-watch-sync.desktop`.

If you add new Python files to the project, also add them to the cp loop
in step 2 of the script. Do NOT use globbing — explicit list keeps the
install minimal and avoids copying smoke tests / dev tooling.

## Common pitfalls (we've already hit these)

- **`extract_flat=True` returns lazy entries** — wrap in `list(...)` before
  iterating, especially if you'll iterate twice.
- **`default_search` option doesn't always trigger** — pass the search query
  as `f"ytsearch{N}:{query}"` directly to `extract_info`. We had a bug
  where `default_search` returned 0 results.
- **YouTube radio/Mix playlists** start with `RD` in the `list=` param.
  These auto-generate ~25 tracks per visit and aren't a stable album.
  `_has_playlist()` in `youtube_search.py` excludes them deliberately.
- **`pythonw.exe` vs `python.exe`** — launch the GUI with `pythonw.exe`
  on Windows to avoid a stray console window.
- **Filename collisions** — `library._safe_filename` strips Windows-illegal
  chars and `add_to_target` handles `(2)` `(3)` ... suffixes. Don't bypass.
- **Settings reload pattern** — workers call `self._current_target_dir()`
  (which reads `self.settings`) at start, NOT at module import time. If you
  add new worker entrypoints, do the same; reading `config.APPLE_MUSIC_AUTO_IMPORT`
  directly bypasses the toggle.
- **Card.TFrame style** — sv-ttk provides it but the catch in `_build_ui`
  falls back to a plain frame if the style isn't registered yet (some
  versions/timings). Don't remove the `try/except`.

## Testing

Two smoke tests, both written to be self-contained:

- `_smoke_test.py` — does a real YouTube download (Buggles, ~5 MB) into a
  temp dir, verifies all ID3 tags. Doesn't write to Apple Music or any
  destination.
- `_smoke_test_features.py` — monkey-patches `config.APPLE_MUSIC_AUTO_IMPORT`,
  `config.APP_STATE_DIR`, `config.HISTORY_FILE`, and `config.SETTINGS_FILE`
  to temp dirs **before** importing the modules that capture them. This is
  important because `library`, `folder_import`, `history`, and `settings`
  read these at import time. If you add a new module that reads any of
  these, also patch it in the test.

Run from the project root, in the venv:

```powershell
.\.venv\Scripts\python.exe _smoke_test.py
.\.venv\Scripts\python.exe _smoke_test_features.py
```

Both should exit 0 / print `ALL OK`. If you change `downloader.py`,
`folder_import.py`, `library.py`, or `settings.py`, run them.

## Things you should ASK before doing

- Renaming `WATCH_TAG` (breaks user's iPhone smart playlist setup)
- Changing the auto-import folder path (Apple Music's behavior depends on
  this exact location)
- Adding any "auto-delete original" behavior to folder restructure
- Adding network calls beyond yt-dlp (no MusicBrainz, no Last.fm, etc.)
- Writing to the actual Apple Music library tree (the `Music\` subdir,
  not the auto-import folder)
- Switching Tkinter to a different GUI framework (PyQt/Flutter/Tauri)
- Removing PC-folder mode (it's how Linux users and Apple-less friends use
  the tool)

## Things you can do without asking

- Refactor internal helpers in any module (as long as public function
  signatures stay the same)
- Add new ID3 tag fields (year, genre, etc.) on download
- Improve the artist/title parsing heuristic in `downloader._split_artist_title`
- Add new GUI features that fit the existing layout (header → mode bar →
  results → actions → progress)
- Add cancellation support via a `threading.Event`
- Bump dependency versions in `requirements.txt` after smoke tests pass
- Add new platform support (e.g., macOS native install) by extending the
  `IS_*` branches in `config.py` and adding a new section to AGENTS.md

## Style

- Type hints on public functions, optional on private helpers.
- No external linting config; aim for `black`-style formatting.
- Dutch user-facing strings (status messages, dialogs, button labels).
  Code identifiers and comments stay English.
- Don't add docstrings that just restate the function name. Multi-line
  docstrings ONLY when the behavior has non-obvious constraints worth
  explaining (the existing `folder_import.import_folder` and
  `library.add_to_target` docstrings are the bar).

## Out-of-scope ideas (the user has explicitly declined or postponed)

- **TrueNAS / Docker / web UI hosting** — would require replacing Tkinter
  with a web framework. Suggested as a future separate iteration; document
  the use case but don't pivot to it without an explicit ask. Existing
  alternative: MeTube (no WatchSync tagging though).
- **Album-art thumbnails in the Treeview** — Pillow + async download +
  thumbnail cache. Worthwhile but its own iteration.
- **macOS native installer** — would map to the macOS Apple Music auto-
  import path; not requested yet.
- **MusicBrainz / external metadata enrichment** — explicitly declined.
- **Direct USB sync to Watch** — impossible.
- **Automatic Apple Music playlist insertion via API** — impossible on
  Windows; smart-playlist trick is the only working approach.
- **Code-signing for the Windows installer** — costs money, SmartScreen
  warning is acceptable for personal/friends distribution.
- **Auto-update mechanism** — out of scope; releases are manual via GitHub.
- **Android / iOS native apps** — NewPipe already covers Android; iOS App
  Store rejects yt-dlp-style apps.
