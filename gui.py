import os
import queue
import shutil
import subprocess
import sys
import tempfile
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

import sv_ttk

import history
import settings as settings_mod
from config import APPLE_MUSIC_AUTO_IMPORT, IS_WINDOWS, SUPPORTED_COOKIE_BROWSERS
from downloader import download, download_video, probe_max_height
from folder_import import import_folder
from library import add_to_target, add_video_to_target
from youtube_search import AlbumInfo, SearchResult, expand_url, is_youtube_url, search


def _format_duration(seconds: int) -> str:
    if not seconds:
        return "—"
    mins, secs = divmod(seconds, 60)
    if mins >= 60:
        hours, mins = divmod(mins, 60)
        return f"{hours}:{mins:02d}:{secs:02d}"
    return f"{mins}:{secs:02d}"


def _shorten_path(p: Path, limit: int = 50) -> str:
    s = str(p)
    if len(s) <= limit:
        return s
    return f"…{s[-(limit - 1):]}"


def _res_label(res: str) -> str:
    return "4K (2160p)" if res == "2160" else f"{res}p"


THEME_CYCLE = ("light", "dark")
THEME_GLYPHS = {"light": "☀", "dark": "🌙"}
THEME_LABELS = {"light": "Licht", "dark": "Donker"}


class BaseTab(ttk.Frame):
    """Shared search → results → download scaffolding for both tabs.

    Subclasses customise the destination controls (`_build_target_bar`), any
    extra action buttons (`_build_extra_actions` / `_set_extra_busy`), the
    download target (`_current_target_dir`) and the actual download workers
    (`on_download_one` / `on_download_all`). The YouTube search itself is
    identical for music and video, so it lives here.
    """

    empty_text = "Type een zoekterm of plak een YouTube link"

    def __init__(self, parent: ttk.Notebook, app: "App") -> None:
        super().__init__(parent)
        self.app = app
        self.root = app.root
        self.settings = app.settings

        self.results: list[SearchResult] = []
        self.album: AlbumInfo | None = None
        self.busy = False
        self._progress_mode = "determinate"

        self._build_common_ui()

    # ----- UI build --------------------------------------------------------------

    def _build_common_ui(self) -> None:
        ttk.Style().configure("Treeview", rowheight=32)

        search_row = ttk.Frame(self, padding=(20, 12, 20, 8))
        search_row.pack(fill=tk.X)
        self.query_var = tk.StringVar()
        self.entry = ttk.Entry(search_row, textvariable=self.query_var, font=("Segoe UI", 11))
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.on_submit())
        self.search_btn = ttk.Button(
            search_row, text="Zoek / Open", command=self.on_submit, style="Accent.TButton"
        )
        self.search_btn.pack(side=tk.LEFT)

        ttk.Label(search_row, text="Resultaten:").pack(side=tk.LEFT, padx=(8, 4))
        self.results_var = tk.IntVar(value=self.settings.search_results)
        self.results_spin = ttk.Spinbox(
            search_row, width=4,
            from_=settings_mod.MIN_SEARCH_RESULTS, to=settings_mod.MAX_SEARCH_RESULTS,
            textvariable=self.results_var, command=self._on_results_change,
        )
        self.results_spin.pack(side=tk.LEFT)
        self.results_spin.bind("<FocusOut>", self._on_results_change)
        self.results_spin.bind("<Return>", self._on_results_change)

        # Destination controls — subclass-specific.
        self._build_target_bar()

        ttk.Separator(self, orient="horizontal").pack(fill=tk.X, padx=20, pady=(0, 6))

        self.header_var = tk.StringVar(value="")
        ttk.Label(
            self, textvariable=self.header_var, padding=(20, 4, 20, 4),
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor=tk.W)

        mid = ttk.Frame(self, padding=(20, 0))
        mid.pack(fill=tk.BOTH, expand=True)
        mid.grid_rowconfigure(0, weight=1)
        mid.grid_columnconfigure(0, weight=1)

        cols = ("idx", "title", "artist", "duration")
        self.tree = ttk.Treeview(
            mid, columns=cols, show="headings", selectmode="browse", height=12
        )
        self.tree.heading("idx", text="#")
        self.tree.heading("title", text="Titel")
        self.tree.heading("artist", text="Artiest / kanaal")
        self.tree.heading("duration", text="Duur")
        self.tree.column("idx", width=40, anchor=tk.E, stretch=False)
        self.tree.column("title", minwidth=200, anchor=tk.W, stretch=True)
        self.tree.column("artist", minwidth=120, anchor=tk.W, stretch=True)
        self.tree.column("duration", width=70, anchor=tk.E, stretch=False)

        self.scroll = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.tree.yview)
        self.tree.configure(yscrollcommand=self.scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-Button-1>", lambda _e: self.on_download_one())

        self.empty_label = ttk.Label(
            mid, text=self.empty_text, foreground="#888", anchor="center"
        )
        self.empty_label.grid(row=0, column=0, sticky="nsew")

        actions = ttk.Frame(self, padding=(20, 12, 20, 4))
        actions.pack(fill=tk.X)
        self.download_btn = ttk.Button(
            actions, text="↓  Download geselecteerd", command=self.on_download_one,
            state=tk.DISABLED, style="Accent.TButton",
        )
        self.download_btn.pack(side=tk.LEFT)
        self.download_all_btn = ttk.Button(
            actions, text="↓↓  Download alles", command=self.on_download_all, state=tk.DISABLED
        )
        self.download_all_btn.pack(side=tk.LEFT, padx=(8, 0))
        self._build_extra_actions(actions)

        ttk.Separator(self, orient="horizontal").pack(fill=tk.X, padx=20, pady=(8, 0))

        status = ttk.Frame(self, padding=(20, 8, 20, 16))
        status.pack(fill=tk.X)
        self.progress = ttk.Progressbar(status, mode="determinate", maximum=100)
        self.progress.pack(fill=tk.X, pady=(0, 6))
        self.status_var = tk.StringVar(value="Klaar.")
        ttk.Label(status, textvariable=self.status_var, foreground="#888").pack(anchor=tk.W)

    # Subclass hooks (default: nothing).
    def _build_target_bar(self) -> None:
        ...

    def _build_extra_actions(self, actions: ttk.Frame) -> None:
        ...

    def _set_extra_busy(self, busy: bool) -> None:
        ...

    def _current_target_dir(self) -> Path:
        raise NotImplementedError

    def _cookie_opts(self) -> dict:
        """yt-dlp cookie options from the (shared) settings; empty when disabled."""
        return settings_mod.cookie_opts(self.settings)

    # ----- thread-safe UI helpers ------------------------------------------------

    def _set_status(self, msg: str) -> None:
        self.root.after(0, self.status_var.set, msg)

    def _ask_yes_no(self, title: str, msg: str) -> bool:
        """Show a yes/no dialog on the main thread, block the worker for the answer."""
        answer: queue.Queue[bool] = queue.Queue()
        self.root.after(0, lambda: answer.put(messagebox.askyesno(title, msg)))
        return answer.get()

    def _resolve_video_quality(self, url: str) -> str | None:
        """Resolution to download with, or None if the user cancelled.

        When a specific resolution is chosen but the source doesn't offer it,
        ask whether to fall back to the highest available quality.
        """
        res = self.settings.video_resolution
        if res == "best":
            return "best"
        try:
            max_h = probe_max_height(url, cookies=self._cookie_opts())
        except Exception:
            return res  # probe failed; just try the requested cap
        if max_h is not None and int(res) > max_h:
            ok = self._ask_yes_no(
                "Kwaliteit niet beschikbaar",
                f"{_res_label(res)} is niet beschikbaar voor dit filmpje.\n"
                f"Hoogste beschikbaar: {max_h}p.\n\n"
                f"Downloaden in {max_h}p?",
            )
            return "best" if ok else None
        return res

    def _pct(self, value: float | None) -> None:
        """value=None puts the progress bar in indeterminate mode (animated)."""

        def apply():
            if value is None:
                if self._progress_mode != "indeterminate":
                    self.progress.configure(mode="indeterminate")
                    self.progress.start(80)
                    self._progress_mode = "indeterminate"
            else:
                if self._progress_mode != "determinate":
                    self.progress.stop()
                    self.progress.configure(mode="determinate")
                    self._progress_mode = "determinate"
                self.progress["value"] = max(0.0, min(100.0, value))

        self.root.after(0, apply)

    def _pct_idle(self) -> None:
        def apply():
            self.progress.stop()
            self.progress.configure(mode="determinate")
            self.progress["value"] = 0
            self._progress_mode = "determinate"

        self.root.after(0, apply)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state_busy = tk.DISABLED if busy else tk.NORMAL
        self.search_btn.configure(state=state_busy)
        self._set_extra_busy(busy)
        if busy:
            self.download_btn.configure(state=tk.DISABLED)
            self.download_all_btn.configure(state=tk.DISABLED)
        else:
            sel = self.tree.selection()
            self.download_btn.configure(state=tk.NORMAL if sel else tk.DISABLED)
            self.download_all_btn.configure(state=tk.NORMAL if self.results else tk.DISABLED)
            self._pct_idle()

    def _on_results_change(self, _event=None) -> None:
        try:
            raw = self.results_var.get()
        except tk.TclError:
            return  # mid-edit empty box; ignore until a valid value
        n = settings_mod.clamp_search_results(raw)
        if n != raw:
            self.results_var.set(n)
        self.settings.search_results = n
        settings_mod.save(self.settings)

    def _on_select(self, _event=None) -> None:
        if self.busy:
            return
        sel = self.tree.selection()
        self.download_btn.configure(state=tk.NORMAL if sel else tk.DISABLED)

    def _populate_tree(self, results: list[SearchResult]) -> None:
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(results, start=1):
            self.tree.insert(
                "", tk.END, iid=str(i - 1),
                values=(i, r.title, r.channel or "—", _format_duration(r.duration)),
            )
        if results:
            self.empty_label.grid_remove()
            self.tree.grid(row=0, column=0, sticky="nsew")
            self.scroll.grid(row=0, column=1, sticky="ns")
        else:
            self.tree.grid_remove()
            self.scroll.grid_remove()
            self.empty_label.grid(row=0, column=0, sticky="nsew")

    def _selected_index(self) -> int | None:
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    # ----- search (shared) -------------------------------------------------------

    def on_submit(self) -> None:
        if self.busy:
            return
        text = self.query_var.get().strip()
        if not text:
            return
        self._set_busy(True)
        self.tree.delete(*self.tree.get_children())
        self.empty_label.grid_remove()
        self.results = []
        self.album = None
        self.header_var.set("")
        self._pct(None)
        if is_youtube_url(text):
            self._set_status("Link openen...")
            threading.Thread(target=self._expand_worker, args=(text,), daemon=True).start()
        else:
            self._set_status(f'Zoeken naar "{text}"...')
            threading.Thread(target=self._search_worker, args=(text,), daemon=True).start()

    def _search_worker(self, query: str) -> None:
        try:
            results = search(
                query, limit=self.settings.search_results, cookies=self._cookie_opts()
            )
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Zoekfout", str(e)))
            self.root.after(0, self._set_busy, False)
            self._set_status("Klaar.")
            return

        def apply():
            self.results = results
            self.album = None
            self.header_var.set(
                f"{len(results)} zoekresultaten" if results else "Geen resultaten"
            )
            self._populate_tree(results)
            self._set_status(f"{len(results)} resultaten." if results else "Geen resultaten.")
            self._set_busy(False)

        self.root.after(0, apply)

    def _expand_worker(self, url: str) -> None:
        try:
            results, album = expand_url(url, cookies=self._cookie_opts())
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Linkfout", str(e)))
            self.root.after(0, self._set_busy, False)
            self._set_status("Klaar.")
            return

        def apply():
            self.results = results
            self.album = album
            self._populate_tree(results)
            if album:
                self.header_var.set(f"📀  {album.title}  ·  {len(results)} tracks")
                self._set_status(f"{len(results)} tracks. Gebruik 'Download alles' of selecteer.")
            else:
                self.header_var.set("Eén video")
                self._set_status(f"{len(results)} resultaat." if results else "Geen resultaten.")
            self._set_busy(False)

        self.root.after(0, apply)

    # Download entry points — subclass implements.
    def on_download_one(self) -> None:
        raise NotImplementedError

    def on_download_all(self) -> None:
        raise NotImplementedError


class MusicTab(BaseTab):
    """MP3 flow: Apple Watch / PC-folder destination, album tagging, history."""

    def _build_target_bar(self) -> None:
        mode_bar = ttk.Frame(self, padding=(20, 8, 20, 8))
        mode_bar.pack(fill=tk.X)

        if IS_WINDOWS:
            self.mode_var = tk.BooleanVar(value=(self.settings.mode == "watch"))
            self.mode_switch = ttk.Checkbutton(
                mode_bar, style="Switch.TCheckbutton",
                variable=self.mode_var, command=self._on_mode_toggle,
            )
            self.mode_switch.pack(side=tk.LEFT)
            self.mode_label_var = tk.StringVar()
            ttk.Label(
                mode_bar, textvariable=self.mode_label_var, font=("Segoe UI", 10)
            ).pack(side=tk.LEFT, padx=(8, 0))

        self.folder_path_var = tk.StringVar()
        self.folder_label = ttk.Label(
            mode_bar, textvariable=self.folder_path_var, foreground="#888"
        )
        self.folder_change_btn = ttk.Button(
            mode_bar, text="Wijzigen…", command=self._on_change_folder
        )
        self._refresh_mode_bar()

    def _build_extra_actions(self, actions: ttk.Frame) -> None:
        self.import_btn = ttk.Button(
            actions, text="📁  Map herstructureren…", command=self.on_restructure_folder
        )
        self.import_btn.pack(side=tk.LEFT, padx=(8, 0))
        ttk.Button(
            actions, text="📱  Naar iPhone…", command=self.on_transfer_help
        ).pack(side=tk.LEFT, padx=(8, 0))

    def on_transfer_help(self) -> None:
        folder = self._current_target_dir()
        folder.mkdir(parents=True, exist_ok=True)
        if IS_WINDOWS:
            os.startfile(folder)  # noqa: S606
        else:
            subprocess.Popen(["open" if sys.platform == "darwin" else "xdg-open", str(folder)])
        messagebox.showinfo(
            "Naar iPhone / Apple Music",
            "De map met je MP3's is geopend.\n\n"
            "Apple laat alleen Apple Music of iTunes (Windows/Mac) nummers in de "
            "Muziek-app zetten. Op Linux kan dat niet rechtstreeks.\n\n"
            "1. Kopieer de MP3's naar een Windows-pc of Mac.\n"
            "2. Apple Music/iTunes: Bestand > Toevoegen aan bibliotheek.\n"
            "3. Sluit de iPhone aan, kies Muziek en zet Muziek synchroniseren aan.\n"
            "4. Klik op Pas toe / Synchroniseer.\n\n"
            "Voor de Apple Watch: zet de nummers in een afspeellijst en "
            "synchroniseer die.",
        )

    def _set_extra_busy(self, busy: bool) -> None:
        self.import_btn.configure(state=tk.DISABLED if busy else tk.NORMAL)

    # ----- mode bar --------------------------------------------------------------

    def _refresh_mode_bar(self) -> None:
        if IS_WINDOWS:
            if self.settings.mode == "watch":
                self.mode_switch.state(["selected"])
                self.mode_label_var.set("⌚  Naar Apple Watch (via Apple Music)")
                self.folder_label.pack_forget()
                self.folder_change_btn.pack_forget()
            else:
                self.mode_switch.state(["!selected"])
                self.mode_label_var.set("💾  Naar PC-map")
                self.folder_path_var.set(_shorten_path(self.settings.pc_folder_path))
                self.folder_label.pack(side=tk.LEFT, padx=(16, 6))
                self.folder_change_btn.pack(side=tk.LEFT)
        else:
            self.folder_path_var.set(f"💾  Doel: {_shorten_path(self.settings.pc_folder_path)}")
            self.folder_label.pack(side=tk.LEFT)
            self.folder_change_btn.pack(side=tk.LEFT, padx=(8, 0))

    def _on_mode_toggle(self) -> None:
        new_mode = "watch" if self.mode_var.get() else "folder"
        if new_mode == "watch" and (
            APPLE_MUSIC_AUTO_IMPORT is None or not APPLE_MUSIC_AUTO_IMPORT.exists()
        ):
            messagebox.showwarning(
                "Apple Music niet gevonden",
                "De Apple Music auto-import map bestaat niet.\n\n"
                "Installeer Apple Music voor Windows en start hem één keer, "
                "dan kan deze stand werken.\n\n"
                "Voor nu blijft de tool in PC-map modus.",
            )
            self.mode_var.set(False)
            return
        self.settings.mode = new_mode
        settings_mod.save(self.settings)
        self._refresh_mode_bar()

    def _on_change_folder(self) -> None:
        chosen = filedialog.askdirectory(
            title="Kies map om naar te downloaden",
            initialdir=self.settings.pc_folder
            if Path(self.settings.pc_folder).exists()
            else str(Path.home()),
        )
        if not chosen:
            return
        self.settings.pc_folder = chosen
        settings_mod.save(self.settings)
        self._refresh_mode_bar()

    def _current_target_dir(self) -> Path:
        if self.settings.mode == "watch" and APPLE_MUSIC_AUTO_IMPORT is not None:
            return APPLE_MUSIC_AUTO_IMPORT
        return self.settings.pc_folder_path

    # ----- download --------------------------------------------------------------

    def on_download_one(self) -> None:
        if self.busy:
            return
        idx = self._selected_index()
        if idx is None:
            return
        result = self.results[idx]
        track_num = (idx + 1) if self.album else None
        total = len(self.results) if self.album else None
        album_title = self.album.title if self.album else None
        self._set_busy(True)
        self._pct(0.0)
        self._set_status(f'Voorbereiden: "{result.title}"')
        threading.Thread(
            target=self._download_one_worker,
            args=(result, album_title, track_num, total),
            daemon=True,
        ).start()

    def _download_one_worker(
        self, result: SearchResult, album: str | None,
        track_number: int | None, total_tracks: int | None,
    ) -> None:
        workdir = Path(tempfile.mkdtemp(prefix="ytmp3_"))
        try:
            if history.is_known(result.video_id):
                self._set_status(f"Al gedownload, overgeslagen: {result.title}")
                return
            target_dir = self._current_target_dir()
            dl = download(
                result.url, workdir=workdir, progress=self._set_status, on_pct=self._pct,
                album=album, track_number=track_number, total_tracks=total_tracks,
                cookies=self._cookie_opts(),
            )
            self._pct(None)
            self._set_status("Toevoegen aan bestemming...")
            target = add_to_target(dl.mp3_path, dl.artist, dl.title, target_dir)
            history.mark_done(result.video_id, dl.title, dl.artist)
            self._set_status(f"Klaar: {dl.artist} — {dl.title}  →  {target.name}")
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Downloadfout", str(e)))
            self._set_status("Klaar.")
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
            self.root.after(0, self._set_busy, False)

    def on_download_all(self) -> None:
        if self.busy or not self.results:
            return
        self._set_busy(True)
        self._pct(0.0)
        self._set_status(f"Voorbereiden: 0/{len(self.results)}...")
        threading.Thread(target=self._download_all_worker, daemon=True).start()

    def _download_all_worker(self) -> None:
        total = len(self.results)
        album_title = self.album.title if self.album else None
        target_dir = self._current_target_dir()
        ok = 0
        skipped = 0
        failed: list[str] = []
        for i, result in enumerate(self.results, start=1):
            base = ((i - 1) / total) * 100.0
            slot = (1.0 / total) * 100.0

            def make_pct(b=base, s=slot):
                def cb(pct: float | None):
                    if pct is None:
                        self._pct(None)
                    else:
                        self._pct(b + (pct / 100.0) * s)
                return cb

            def make_progress(idx: int, t: str):
                return lambda msg: self._set_status(f"[{idx}/{total}] {t} — {msg}")

            workdir = Path(tempfile.mkdtemp(prefix="ytmp3_"))
            try:
                if history.is_known(result.video_id):
                    self._set_status(
                        f"[{i}/{total}] Al gedownload, overgeslagen: {result.title}"
                    )
                    self._pct((i / total) * 100.0)
                    skipped += 1
                    continue
                self._set_status(f"[{i}/{total}] Start: {result.title}")
                dl = download(
                    result.url, workdir=workdir,
                    progress=make_progress(i, result.title), on_pct=make_pct(),
                    album=album_title,
                    track_number=i if album_title else None,
                    total_tracks=total if album_title else None,
                    cookies=self._cookie_opts(),
                )
                add_to_target(dl.mp3_path, dl.artist, dl.title, target_dir)
                history.mark_done(result.video_id, dl.title, dl.artist)
                ok += 1
                self._pct((i / total) * 100.0)
            except Exception as e:
                failed.append(f"{result.title}: {e}")
            finally:
                shutil.rmtree(workdir, ignore_errors=True)

        if failed:
            details = "\n".join(failed[:10])
            self.root.after(
                0,
                lambda: messagebox.showwarning(
                    "Klaar met fouten",
                    f"{ok}/{total} gelukt, {skipped} overgeslagen. Mislukt:\n\n{details}",
                ),
            )
        self._set_status(
            f"Klaar: {ok} toegevoegd, {skipped} overgeslagen, {len(failed)} mislukt (van {total})."
        )
        self.root.after(0, self._set_busy, False)

    # ----- folder restructure ----------------------------------------------------

    def on_restructure_folder(self) -> None:
        if self.busy:
            return
        folder = filedialog.askdirectory(title="Kies map om te herstructureren")
        if not folder:
            return
        self._set_busy(True)
        self._pct(None)
        self._set_status(f"Herstructureren: {folder}...")
        threading.Thread(
            target=self._restructure_worker, args=(Path(folder),), daemon=True
        ).start()

    def _restructure_worker(self, folder: Path) -> None:
        try:
            target_dir = self._current_target_dir()
            stats = import_folder(folder, target_dir, progress=self._set_status)
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Importfout", str(e)))
            self._set_status("Klaar.")
            self.root.after(0, self._set_busy, False)
            return

        self._set_status(
            f"Klaar: {stats['imported']} herstructureerd, "
            f"{stats['skipped']} overgeslagen, {stats['failed']} mislukt."
        )
        self.root.after(0, self._set_busy, False)


class VideoTab(BaseTab):
    """MP4 flow: pick resolution, save to a (separate) Videos folder."""

    empty_text = "Type een zoekterm of plak een YouTube link"

    _RES_DISPLAY = {
        "best": "Beste kwaliteit",
        "2160": "4K (2160p)",
        "1440": "1440p",
        "1080": "1080p",
        "720": "720p",
        "480": "480p",
    }

    def _build_target_bar(self) -> None:
        bar = ttk.Frame(self, padding=(20, 8, 20, 8))
        bar.pack(fill=tk.X)

        ttk.Label(bar, text="Kwaliteit:").pack(side=tk.LEFT)
        self.res_var = tk.StringVar(value=self._RES_DISPLAY[self.settings.video_resolution])
        self.res_combo = ttk.Combobox(
            bar, textvariable=self.res_var, state="readonly",
            values=list(self._RES_DISPLAY.values()), width=14,
        )
        self.res_combo.pack(side=tk.LEFT, padx=(6, 16))
        self.res_combo.bind("<<ComboboxSelected>>", self._on_res_change)

        self.folder_path_var = tk.StringVar(
            value=f"💾  Doel: {_shorten_path(self.settings.video_folder_path)}"
        )
        ttk.Label(bar, textvariable=self.folder_path_var, foreground="#888").pack(side=tk.LEFT)
        ttk.Button(bar, text="Wijzigen…", command=self._on_change_folder).pack(
            side=tk.LEFT, padx=(8, 0)
        )

    def _on_res_change(self, _event=None) -> None:
        disp = self.res_var.get()
        for code, label in self._RES_DISPLAY.items():
            if label == disp:
                self.settings.video_resolution = code
                break
        settings_mod.save(self.settings)

    def _on_change_folder(self) -> None:
        chosen = filedialog.askdirectory(
            title="Kies map om video's naar te downloaden",
            initialdir=self.settings.video_folder
            if Path(self.settings.video_folder).exists()
            else str(Path.home()),
        )
        if not chosen:
            return
        self.settings.video_folder = chosen
        settings_mod.save(self.settings)
        self.folder_path_var.set(f"💾  Doel: {_shorten_path(self.settings.video_folder_path)}")

    def _current_target_dir(self) -> Path:
        return self.settings.video_folder_path

    # ----- download --------------------------------------------------------------

    def on_download_one(self) -> None:
        if self.busy:
            return
        idx = self._selected_index()
        if idx is None:
            return
        result = self.results[idx]
        self._set_busy(True)
        self._pct(0.0)
        self._set_status(f'Voorbereiden: "{result.title}"')
        threading.Thread(
            target=self._download_one_worker, args=(result,), daemon=True
        ).start()

    def _download_one_worker(self, result: SearchResult) -> None:
        workdir = Path(tempfile.mkdtemp(prefix="ytmp4_"))
        try:
            if history.is_known(result.video_id, kind="video"):
                self._set_status(f"Al gedownload, overgeslagen: {result.title}")
                return
            self._set_status("Kwaliteit controleren...")
            resolution = self._resolve_video_quality(result.url)
            if resolution is None:
                self._set_status("Geannuleerd.")
                return
            target_dir = self._current_target_dir()
            vid = download_video(
                result.url, workdir=workdir, resolution=resolution,
                progress=self._set_status, on_pct=self._pct,
                cookies=self._cookie_opts(),
            )
            self._pct(None)
            self._set_status("Verplaatsen naar map...")
            target = add_video_to_target(vid.path, vid.title, target_dir)
            history.mark_done(result.video_id, vid.title, "", kind="video")
            self._set_status(f"Klaar: {vid.title}  →  {target.name}")
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Downloadfout", str(e)))
            self._set_status("Klaar.")
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
            self.root.after(0, self._set_busy, False)

    def on_download_all(self) -> None:
        if self.busy or not self.results:
            return
        self._set_busy(True)
        self._pct(0.0)
        self._set_status(f"Voorbereiden: 0/{len(self.results)}...")
        threading.Thread(target=self._download_all_worker, daemon=True).start()

    def _download_all_worker(self) -> None:
        total = len(self.results)
        target_dir = self._current_target_dir()
        resolution = self.settings.video_resolution
        ok = 0
        skipped = 0
        failed: list[str] = []
        for i, result in enumerate(self.results, start=1):
            base = ((i - 1) / total) * 100.0
            slot = (1.0 / total) * 100.0

            def make_pct(b=base, s=slot):
                def cb(pct: float | None):
                    if pct is None:
                        self._pct(None)
                    else:
                        self._pct(b + (pct / 100.0) * s)
                return cb

            def make_progress(idx: int, t: str):
                return lambda msg: self._set_status(f"[{idx}/{total}] {t} — {msg}")

            workdir = Path(tempfile.mkdtemp(prefix="ytmp4_"))
            try:
                if history.is_known(result.video_id, kind="video"):
                    self._set_status(
                        f"[{i}/{total}] Al gedownload, overgeslagen: {result.title}"
                    )
                    self._pct((i / total) * 100.0)
                    skipped += 1
                    continue
                self._set_status(f"[{i}/{total}] Start: {result.title}")
                vid = download_video(
                    result.url, workdir=workdir, resolution=resolution,
                    progress=make_progress(i, result.title), on_pct=make_pct(),
                    cookies=self._cookie_opts(),
                )
                add_video_to_target(vid.path, vid.title, target_dir)
                history.mark_done(result.video_id, vid.title, "", kind="video")
                ok += 1
                self._pct((i / total) * 100.0)
            except Exception as e:
                failed.append(f"{result.title}: {e}")
            finally:
                shutil.rmtree(workdir, ignore_errors=True)

        if failed:
            details = "\n".join(failed[:10])
            self.root.after(
                0,
                lambda: messagebox.showwarning(
                    "Klaar met fouten",
                    f"{ok}/{total} gelukt, {skipped} overgeslagen. Mislukt:\n\n{details}",
                ),
            )
        self._set_status(
            f"Klaar: {ok} gedownload, {skipped} overgeslagen, {len(failed)} mislukt (van {total})."
        )
        self.root.after(0, self._set_busy, False)


class LinkTab(BaseTab):
    """Universal flow: paste a link (or search) and pick MP3 or MP4 per download.

    MP3 lands in the PC music folder, MP4 in the video folder; the quality
    dropdown only applies to MP4. History is namespaced per kind, same as the
    dedicated tabs, so a clip can be fetched once as audio and once as video.
    """

    empty_text = "Plak een YouTube link (of typ een zoekterm) en kies MP3 of MP4"

    def _build_target_bar(self) -> None:
        bar = ttk.Frame(self, padding=(20, 8, 20, 8))
        bar.pack(fill=tk.X)

        self.fmt_var = tk.StringVar(value="mp3")
        ttk.Radiobutton(
            bar, text="🎵 MP3 (audio)", value="mp3",
            variable=self.fmt_var, command=self._on_fmt_change,
        ).pack(side=tk.LEFT)
        ttk.Radiobutton(
            bar, text="🎬 MP4 (video)", value="mp4",
            variable=self.fmt_var, command=self._on_fmt_change,
        ).pack(side=tk.LEFT, padx=(8, 16))

        ttk.Label(bar, text="Kwaliteit:").pack(side=tk.LEFT)
        self.res_var = tk.StringVar(value=VideoTab._RES_DISPLAY[self.settings.video_resolution])
        self.res_combo = ttk.Combobox(
            bar, textvariable=self.res_var, state="disabled",
            values=list(VideoTab._RES_DISPLAY.values()), width=14,
        )
        self.res_combo.pack(side=tk.LEFT, padx=(6, 16))
        self.res_combo.bind("<<ComboboxSelected>>", self._on_res_change)

        self.folder_path_var = tk.StringVar()
        ttk.Label(bar, textvariable=self.folder_path_var, foreground="#888").pack(side=tk.LEFT)
        ttk.Button(bar, text="Wijzigen…", command=self._on_change_folder).pack(
            side=tk.LEFT, padx=(8, 0)
        )
        self._refresh_folder_label()

    def _on_fmt_change(self) -> None:
        self.res_combo.configure(state="readonly" if self.fmt_var.get() == "mp4" else "disabled")
        self._refresh_folder_label()

    def _refresh_folder_label(self) -> None:
        self.folder_path_var.set(f"💾  Doel: {_shorten_path(self._current_target_dir())}")

    def _on_res_change(self, _event=None) -> None:
        disp = self.res_var.get()
        for code, label in VideoTab._RES_DISPLAY.items():
            if label == disp:
                self.settings.video_resolution = code
                break
        settings_mod.save(self.settings)

    def _on_change_folder(self) -> None:
        is_mp3 = self.fmt_var.get() == "mp3"
        current = self.settings.pc_folder if is_mp3 else self.settings.video_folder
        chosen = filedialog.askdirectory(
            title="Kies doelmap",
            initialdir=current if Path(current).exists() else str(Path.home()),
        )
        if not chosen:
            return
        if is_mp3:
            self.settings.pc_folder = chosen
        else:
            self.settings.video_folder = chosen
        settings_mod.save(self.settings)
        self._refresh_folder_label()

    def _current_target_dir(self) -> Path:
        if self.fmt_var.get() == "mp3":
            return self.settings.pc_folder_path
        return self.settings.video_folder_path

    # ----- download --------------------------------------------------------------

    def on_download_one(self) -> None:
        if self.busy:
            return
        idx = self._selected_index()
        if idx is None:
            return
        result = self.results[idx]
        self._set_busy(True)
        self._pct(0.0)
        self._set_status(f'Voorbereiden: "{result.title}"')
        threading.Thread(
            target=self._download_one_worker, args=(result, self.fmt_var.get()), daemon=True
        ).start()

    def _download_one_worker(self, result: SearchResult, fmt: str) -> None:
        workdir = Path(tempfile.mkdtemp(prefix="ytmp3_" if fmt == "mp3" else "ytmp4_"))
        try:
            kind = "audio" if fmt == "mp3" else "video"
            if history.is_known(result.video_id, kind=kind):
                self._set_status(f"Al gedownload, overgeslagen: {result.title}")
                return
            target_dir = self._current_target_dir()
            if fmt == "mp3":
                dl = download(
                    result.url, workdir=workdir, progress=self._set_status,
                    on_pct=self._pct, cookies=self._cookie_opts(),
                )
                self._pct(None)
                self._set_status("Toevoegen aan bestemming...")
                target = add_to_target(dl.mp3_path, dl.artist, dl.title, target_dir)
                history.mark_done(result.video_id, dl.title, dl.artist)
                self._set_status(f"Klaar: {dl.artist} — {dl.title}  →  {target.name}")
            else:
                self._set_status("Kwaliteit controleren...")
                resolution = self._resolve_video_quality(result.url)
                if resolution is None:
                    self._set_status("Geannuleerd.")
                    return
                vid = download_video(
                    result.url, workdir=workdir, resolution=resolution,
                    progress=self._set_status, on_pct=self._pct,
                    cookies=self._cookie_opts(),
                )
                self._pct(None)
                self._set_status("Verplaatsen naar map...")
                target = add_video_to_target(vid.path, vid.title, target_dir)
                history.mark_done(result.video_id, vid.title, "", kind="video")
                self._set_status(f"Klaar: {vid.title}  →  {target.name}")
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Downloadfout", str(e)))
            self._set_status("Klaar.")
        finally:
            shutil.rmtree(workdir, ignore_errors=True)
            self.root.after(0, self._set_busy, False)

    def on_download_all(self) -> None:
        if self.busy or not self.results:
            return
        self._set_busy(True)
        self._pct(0.0)
        self._set_status(f"Voorbereiden: 0/{len(self.results)}...")
        threading.Thread(
            target=self._download_all_worker, args=(self.fmt_var.get(),), daemon=True
        ).start()

    def _download_all_worker(self, fmt: str) -> None:
        total = len(self.results)
        target_dir = self._current_target_dir()
        kind = "audio" if fmt == "mp3" else "video"
        resolution = self.settings.video_resolution
        ok = 0
        skipped = 0
        failed: list[str] = []
        for i, result in enumerate(self.results, start=1):
            base = ((i - 1) / total) * 100.0
            slot = (1.0 / total) * 100.0

            def make_pct(b=base, s=slot):
                def cb(pct: float | None):
                    if pct is None:
                        self._pct(None)
                    else:
                        self._pct(b + (pct / 100.0) * s)
                return cb

            def make_progress(idx: int, t: str):
                return lambda msg: self._set_status(f"[{idx}/{total}] {t} — {msg}")

            workdir = Path(tempfile.mkdtemp(prefix="ytmp3_" if fmt == "mp3" else "ytmp4_"))
            try:
                if history.is_known(result.video_id, kind=kind):
                    self._set_status(
                        f"[{i}/{total}] Al gedownload, overgeslagen: {result.title}"
                    )
                    self._pct((i / total) * 100.0)
                    skipped += 1
                    continue
                self._set_status(f"[{i}/{total}] Start: {result.title}")
                if fmt == "mp3":
                    dl = download(
                        result.url, workdir=workdir,
                        progress=make_progress(i, result.title), on_pct=make_pct(),
                        cookies=self._cookie_opts(),
                    )
                    add_to_target(dl.mp3_path, dl.artist, dl.title, target_dir)
                    history.mark_done(result.video_id, dl.title, dl.artist)
                else:
                    vid = download_video(
                        result.url, workdir=workdir, resolution=resolution,
                        progress=make_progress(i, result.title), on_pct=make_pct(),
                        cookies=self._cookie_opts(),
                    )
                    add_video_to_target(vid.path, vid.title, target_dir)
                    history.mark_done(result.video_id, vid.title, "", kind="video")
                ok += 1
                self._pct((i / total) * 100.0)
            except Exception as e:
                failed.append(f"{result.title}: {e}")
            finally:
                shutil.rmtree(workdir, ignore_errors=True)

        if failed:
            details = "\n".join(failed[:10])
            self.root.after(
                0,
                lambda: messagebox.showwarning(
                    "Klaar met fouten",
                    f"{ok}/{total} gelukt, {skipped} overgeslagen. Mislukt:\n\n{details}",
                ),
            )
        self._set_status(
            f"Klaar: {ok} gedownload, {skipped} overgeslagen, {len(failed)} mislukt (van {total})."
        )
        self.root.after(0, self._set_busy, False)


class CookieDialog(tk.Toplevel):
    """Modal dialog to configure cookie auth for members-only / age-gated videos.

    Writes the chosen source (none / browser / cookies.txt) straight into the
    shared Settings instance and persists it, so every tab picks it up live.
    """

    def __init__(self, app: "App") -> None:
        super().__init__(app.root)
        self.app = app
        self.settings = app.settings
        self.title("Cookies voor leden-video's")
        self.resizable(False, False)
        self.transient(app.root)
        self.grab_set()

        frm = ttk.Frame(self, padding=20)
        frm.pack(fill=tk.BOTH, expand=True)

        ttk.Label(
            frm,
            text="Voor leden-only of leeftijdsbeperkte video's heeft yt-dlp je\n"
                 "ingelogde cookies nodig. Kies een bron:",
            justify=tk.LEFT,
        ).pack(anchor=tk.W, pady=(0, 12))

        self.source_var = tk.StringVar(value=self.settings.cookie_source)
        for value, text in (
            ("none", "Geen — alleen publieke video's"),
            ("browser", "Uit een browser (automatisch)"),
            ("file", "Uit een cookies.txt bestand"),
        ):
            ttk.Radiobutton(
                frm, text=text, value=value, variable=self.source_var,
                command=self._refresh_state,
            ).pack(anchor=tk.W)

        browser_row = ttk.Frame(frm, padding=(24, 4, 0, 4))
        browser_row.pack(fill=tk.X)
        ttk.Label(browser_row, text="Browser:").pack(side=tk.LEFT)
        self.browser_var = tk.StringVar(value=self.settings.cookie_browser)
        self.browser_combo = ttk.Combobox(
            browser_row, textvariable=self.browser_var, state="readonly",
            values=list(SUPPORTED_COOKIE_BROWSERS), width=12,
        )
        self.browser_combo.pack(side=tk.LEFT, padx=(6, 0))

        file_row = ttk.Frame(frm, padding=(24, 4, 0, 4))
        file_row.pack(fill=tk.X)
        self.file_var = tk.StringVar(value=self.settings.cookie_file)
        self.file_entry = ttk.Entry(file_row, textvariable=self.file_var, width=34)
        self.file_entry.pack(side=tk.LEFT, fill=tk.X, expand=True)
        self.file_btn = ttk.Button(file_row, text="Bladeren…", command=self._browse_file)
        self.file_btn.pack(side=tk.LEFT, padx=(6, 0))

        ttk.Label(
            frm,
            text="Tip: log in de browser in en zorg dat je lid bent van het kanaal.",
            foreground="#888",
        ).pack(anchor=tk.W, pady=(8, 12))

        btns = ttk.Frame(frm)
        btns.pack(fill=tk.X)
        ttk.Button(btns, text="Annuleren", command=self.destroy).pack(side=tk.RIGHT)
        ttk.Button(
            btns, text="Opslaan", command=self._save, style="Accent.TButton"
        ).pack(side=tk.RIGHT, padx=(0, 8))

        self._refresh_state()
        self.bind("<Escape>", lambda _e: self.destroy())

    def _refresh_state(self) -> None:
        src = self.source_var.get()
        self.browser_combo.configure(state="readonly" if src == "browser" else "disabled")
        file_state = tk.NORMAL if src == "file" else tk.DISABLED
        self.file_entry.configure(state=file_state)
        self.file_btn.configure(state=file_state)

    def _browse_file(self) -> None:
        chosen = filedialog.askopenfilename(
            title="Kies cookies.txt",
            filetypes=[("Cookies", "*.txt"), ("Alle bestanden", "*.*")],
        )
        if chosen:
            self.file_var.set(chosen)

    def _save(self) -> None:
        src = self.source_var.get()
        if src == "file" and not self.file_var.get().strip():
            messagebox.showwarning(
                "Geen bestand", "Kies een cookies.txt bestand of een andere bron.",
                parent=self,
            )
            return
        self.settings.cookie_source = src
        self.settings.cookie_browser = self.browser_var.get()
        self.settings.cookie_file = self.file_var.get().strip()
        settings_mod.save(self.settings)
        self.destroy()


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("YouTube Downloader")
        root.geometry("900x680")
        root.minsize(720, 520)

        self.settings = settings_mod.load()
        sv_ttk.set_theme(self.settings.theme)

        # On non-Windows the Watch path doesn't exist; force folder mode.
        if not IS_WINDOWS and self.settings.mode == "watch":
            self.settings.mode = "folder"
            settings_mod.save(self.settings)

        self._build_ui()

    def _build_ui(self) -> None:
        header = ttk.Frame(self.root, padding=(20, 16, 20, 4))
        header.pack(fill=tk.X)

        title_row = ttk.Frame(header)
        title_row.pack(fill=tk.X)
        title_font = tkfont.Font(family="Segoe UI", size=16, weight="bold")
        ttk.Label(title_row, text="YouTube Downloader", font=title_font).pack(side=tk.LEFT)
        self.theme_btn = ttk.Button(title_row, command=self._cycle_theme, width=10)
        self.theme_btn.pack(side=tk.RIGHT)
        ttk.Button(
            title_row, text="🍪  Leden / cookies", command=self._open_cookie_dialog
        ).pack(side=tk.RIGHT, padx=(0, 8))
        self._refresh_theme_button()

        ttk.Label(
            header,
            text="Zoek een nummer/video of plak een YouTube link (video, playlist of album)",
            foreground="#888",
        ).pack(anchor=tk.W, pady=(2, 0))

        notebook = ttk.Notebook(self.root)
        notebook.pack(fill=tk.BOTH, expand=True, pady=(6, 0))
        self.music_tab = MusicTab(notebook, self)
        self.video_tab = VideoTab(notebook, self)
        self.link_tab = LinkTab(notebook, self)
        notebook.add(self.music_tab, text="🎵  Muziek (MP3)")
        notebook.add(self.video_tab, text="🎬  Video (MP4)")
        notebook.add(self.link_tab, text="🔗  Link (MP3/MP4)")

    def _open_cookie_dialog(self) -> None:
        CookieDialog(self)

    def _cycle_theme(self) -> None:
        idx = THEME_CYCLE.index(self.settings.theme)
        self.settings.theme = THEME_CYCLE[(idx + 1) % len(THEME_CYCLE)]
        settings_mod.save(self.settings)
        sv_ttk.set_theme(self.settings.theme)
        self._refresh_theme_button()

    def _refresh_theme_button(self) -> None:
        glyph = THEME_GLYPHS[self.settings.theme]
        label = THEME_LABELS[self.settings.theme]
        self.theme_btn.configure(text=f"{glyph}  {label}")


def run() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
