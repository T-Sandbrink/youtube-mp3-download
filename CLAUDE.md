# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Read AGENTS.md first

`AGENTS.md` is the authoritative primer: hard platform constraints (PC→Watch
sync is impossible, Apple Music has no automation surface, Linux forces folder
mode), behavioral invariants (folder-import is copy-not-move, dedup by video ID,
always tag `WatchSync`), the ffmpeg-location story, both build pipelines, and the
"ask before / do without asking" lists. Don't restate or re-derive those — this
file only adds what AGENTS.md doesn't yet cover.

**Staleness warning:** `AGENTS.md` and `README.md` still describe the original
single-screen UI ("toggle bovenaan", top-5 results). The GUI is now a
**3-tab `ttk.Notebook`** (see Architecture below). Trust the code over those docs
for UI structure; update them when you touch user-facing behavior.

## Commands

Dev (from project root, in the venv):
```powershell
.\.venv\Scripts\pythonw.exe main.py          # run GUI (pythonw = no console window)
.\.venv\Scripts\python.exe -m pytest -q       # offline unit tests (no network/ffmpeg)
.\.venv\Scripts\python.exe -m pytest -q tests/test_pure.py::test_video_format_best   # single test
.\.venv\Scripts\python.exe _smoke_test.py            # E2E: real YouTube download + tag check
.\.venv\Scripts\python.exe _smoke_test_features.py   # dedup + folder-import + settings (mock paths)
pwsh installer\build.ps1                       # build Windows installer (needs Inno Setup 6)
```
Linux: swap `.\.venv\Scripts\python.exe` → `.venv/bin/python`.

`pytest` is offline and fast — run it on every change. The `_smoke_test*.py`
scripts hit the network/ffmpeg; run after touching `downloader.py`,
`folder_import.py`, `library.py`, or `settings.py`.

## Architecture (current GUI)

`gui.py` is a `ttk.Notebook` with three tabs, all sharing a `BaseTab` base class
that owns the search box + results `Treeview` + progress/status + the YouTube
search workers (`on_submit` → `_search_worker`/`_expand_worker`). Subclasses only
override destination controls and the download workers:

- **`MusicTab`** — MP3, Apple-Watch/PC-folder mode bar, album/track tagging,
  "Map herstructureren". Uses `downloader.download` + `library.add_to_target` +
  `history` (kind `audio`).
- **`VideoTab`** — MP4, resolution dropdown, separate Videos folder. Uses
  `downloader.download_video` + `library.add_video_to_target` + `history`
  (kind `video`).
- **`LinkTab`** — universal: paste a link (or search) and pick MP3 **or** MP4 per
  download; routes to the music or video path accordingly.

`App` owns the root window, the global theme toggle, and instantiates the tabs.
When adding a tab, subclass `BaseTab`, implement `_current_target_dir` +
`on_download_one`/`on_download_all`, register it in `App._build_ui`.

Key cross-cutting points (these span multiple files):

- **Lazy `yt_dlp` import.** `youtube_search` and `downloader` import `YoutubeDL`
  *inside* their functions, not at module top, so the window paints fast
  (~100ms import chain vs ~360ms). Keep new yt-dlp uses lazy.
- **Download workers own a temp workdir** and `shutil.rmtree` it in `finally`
  (single downloads and per-iteration in batch). `download*()` writes into that
  workdir; the caller moves the file out, then cleans up. Don't reintroduce the
  old leak where `download()` mkdtemp'd for itself.
- **History is namespaced by kind.** `history.is_known/mark_done` take
  `kind="audio"` (default, bare video-id key, backwards-compatible) or
  `kind="video"` (`video:<id>` key) so the same clip can be fetched as both.
- **`_video_format(resolution)`** maps `best|2160|1440|1080|720|480` to a yt-dlp
  format string (`height<=` cap with `/best` fallback). `probe_max_height(url)`
  is a metadata-only fetch used by `BaseTab._resolve_video_quality` to warn (and
  offer the highest available) when a chosen resolution isn't offered — single
  downloads only; batch silently takes best-available ≤ cap.
- **Settings** (`settings.py`, `@dataclass Settings`) persists mode, pc_folder,
  theme, video_folder, video_resolution, search_results to JSON in
  `config.APP_STATE_DIR`. `load()` validates/migrates unknown enum values;
  `clamp_search_results` bounds the count to 1–25. Workers read
  `self.settings` live (shared instance across tabs), never at import time.

Module dependency flow is unchanged from AGENTS.md: `gui` → everything; `config`
→ nothing; `settings` → `config`; worker modules don't import each other except
`folder_import` reusing `library.add_to_target`.

## Conventions

Dutch user-facing strings; English identifiers/comments. Type hints on public
functions. `black`-style formatting, no lint config. Multi-line docstrings only
when behavior has non-obvious constraints. `.claude/` is gitignored.
