import os
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, font as tkfont, messagebox, ttk

import sv_ttk

import history
import settings as settings_mod
from config import APPLE_MUSIC_AUTO_IMPORT, IS_WINDOWS
from downloader import download
from folder_import import import_folder
from library import add_to_target
from youtube_search import AlbumInfo, SearchResult, expand_url, is_youtube_url, search


def _detect_os_dark_mode() -> bool:
    """Read Windows registry to detect light vs dark theme. Returns False on
    non-Windows or on registry errors."""
    if not IS_WINDOWS:
        return False
    try:
        import winreg
        key = winreg.OpenKey(
            winreg.HKEY_CURRENT_USER,
            r"Software\Microsoft\Windows\CurrentVersion\Themes\Personalize",
        )
        value, _ = winreg.QueryValueEx(key, "AppsUseLightTheme")
        return value == 0
    except OSError:
        return False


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


THEME_CYCLE = ("auto", "light", "dark")
THEME_GLYPHS = {"auto": "🌗", "light": "☀", "dark": "🌙"}
THEME_LABELS = {"auto": "Auto", "light": "Licht", "dark": "Donker"}


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("YouTube → Apple Watch")
        root.geometry("900x640")
        root.minsize(720, 480)

        self.settings = settings_mod.load()
        self._apply_theme()

        self.results: list[SearchResult] = []
        self.album: AlbumInfo | None = None
        self.busy = False
        self._progress_mode = "determinate"

        # On non-Windows the Watch path doesn't exist; force folder mode.
        if not IS_WINDOWS and self.settings.mode == "watch":
            self.settings.mode = "folder"
            settings_mod.save(self.settings)

        self._build_ui()

    # ----- theme -----------------------------------------------------------------

    def _apply_theme(self) -> None:
        choice = self.settings.theme
        if choice == "auto":
            sv_ttk.set_theme("dark" if _detect_os_dark_mode() else "light")
        else:
            sv_ttk.set_theme(choice)

    def _cycle_theme(self) -> None:
        idx = THEME_CYCLE.index(self.settings.theme)
        self.settings.theme = THEME_CYCLE[(idx + 1) % len(THEME_CYCLE)]
        settings_mod.save(self.settings)
        self._apply_theme()
        self._refresh_theme_button()

    def _refresh_theme_button(self) -> None:
        glyph = THEME_GLYPHS[self.settings.theme]
        label = THEME_LABELS[self.settings.theme]
        self.theme_btn.configure(text=f"{glyph}  {label}")

    # ----- UI build --------------------------------------------------------------

    def _build_ui(self) -> None:
        style = ttk.Style()
        style.configure("Treeview", rowheight=32)

        # Header section: title + theme toggle row, then subtitle, then search
        header = ttk.Frame(self.root, padding=(20, 16, 20, 8))
        header.pack(fill=tk.X)

        title_row = ttk.Frame(header)
        title_row.pack(fill=tk.X)

        title_font = tkfont.Font(family="Segoe UI", size=16, weight="bold")
        ttk.Label(title_row, text="YouTube → Apple Watch", font=title_font).pack(side=tk.LEFT)

        self.theme_btn = ttk.Button(title_row, command=self._cycle_theme, width=10)
        self.theme_btn.pack(side=tk.RIGHT)
        self._refresh_theme_button()

        ttk.Label(
            header,
            text="Zoek een nummer of plak een YouTube link (video, playlist of album)",
            foreground="#888",
        ).pack(anchor=tk.W, pady=(2, 10))

        search_row = ttk.Frame(header)
        search_row.pack(fill=tk.X)
        self.query_var = tk.StringVar()
        self.entry = ttk.Entry(search_row, textvariable=self.query_var, font=("Segoe UI", 11))
        self.entry.pack(side=tk.LEFT, fill=tk.X, expand=True, ipady=4, padx=(0, 8))
        self.entry.bind("<Return>", lambda _e: self.on_submit())
        self.entry.focus()
        self.search_btn = ttk.Button(
            search_row, text="Zoek / Open", command=self.on_submit, style="Accent.TButton"
        )
        self.search_btn.pack(side=tk.LEFT)

        ttk.Separator(self.root, orient="horizontal").pack(fill=tk.X, padx=20, pady=(6, 0))

        # Mode bar: where do downloads land?
        mode_bar = ttk.Frame(self.root, padding=(20, 8, 20, 8))
        mode_bar.pack(fill=tk.X)

        if IS_WINDOWS:
            self.mode_var = tk.BooleanVar(value=(self.settings.mode == "watch"))
            self.mode_switch = ttk.Checkbutton(
                mode_bar,
                style="Switch.TCheckbutton",
                variable=self.mode_var,
                command=self._on_mode_toggle,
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

        ttk.Separator(self.root, orient="horizontal").pack(fill=tk.X, padx=20, pady=(0, 6))

        # Results section header
        self.header_var = tk.StringVar(value="")
        ttk.Label(
            self.root,
            textvariable=self.header_var,
            padding=(20, 4, 20, 4),
            font=("Segoe UI", 10, "bold"),
        ).pack(anchor=tk.W)

        # Treeview with columns, wrapped in a Card frame for visual grouping
        mid = ttk.Frame(self.root, padding=(20, 0))
        mid.pack(fill=tk.BOTH, expand=True)

        try:
            card = ttk.Frame(mid, style="Card.TFrame", padding=4)
        except tk.TclError:
            card = ttk.Frame(mid, padding=4)
        card.pack(fill=tk.BOTH, expand=True)

        cols = ("idx", "title", "artist", "duration")
        self.tree = ttk.Treeview(
            card, columns=cols, show="headings", selectmode="browse", height=12
        )
        self.tree.heading("idx", text="#")
        self.tree.heading("title", text="Titel")
        self.tree.heading("artist", text="Artiest / kanaal")
        self.tree.heading("duration", text="Duur")
        self.tree.column("idx", width=40, anchor=tk.E, stretch=False)
        self.tree.column("title", width=380, anchor=tk.W)
        self.tree.column("artist", width=240, anchor=tk.W)
        self.tree.column("duration", width=70, anchor=tk.E, stretch=False)
        self.tree.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        scroll = ttk.Scrollbar(card, orient=tk.VERTICAL, command=self.tree.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.bind("<<TreeviewSelect>>", self._on_select)
        self.tree.bind("<Double-Button-1>", lambda _e: self.on_download_one())

        # Empty state placeholder over the Treeview
        self.empty_label = ttk.Label(
            card,
            text="Type een zoekterm of plak een YouTube link",
            foreground="#888",
            anchor="center",
        )
        self.empty_label.place(relx=0.5, rely=0.5, anchor="center")

        # Action buttons
        actions = ttk.Frame(self.root, padding=(20, 12, 20, 4))
        actions.pack(fill=tk.X)
        self.download_btn = ttk.Button(
            actions,
            text="↓  Download geselecteerd",
            command=self.on_download_one,
            state=tk.DISABLED,
            style="Accent.TButton",
        )
        self.download_btn.pack(side=tk.LEFT)
        self.download_all_btn = ttk.Button(
            actions, text="↓↓  Download alles", command=self.on_download_all, state=tk.DISABLED
        )
        self.download_all_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.import_btn = ttk.Button(
            actions, text="📁  Map herstructureren…", command=self.on_restructure_folder
        )
        self.import_btn.pack(side=tk.LEFT, padx=(8, 0))

        ttk.Separator(self.root, orient="horizontal").pack(fill=tk.X, padx=20, pady=(8, 0))

        # Status / progress section
        status = ttk.Frame(self.root, padding=(20, 8, 20, 16))
        status.pack(fill=tk.X)

        self.progress = ttk.Progressbar(status, mode="determinate", maximum=100)
        self.progress.pack(fill=tk.X, pady=(0, 6))

        self.status_var = tk.StringVar(value="Klaar.")
        ttk.Label(status, textvariable=self.status_var, foreground="#888").pack(anchor=tk.W)

    # ----- mode bar --------------------------------------------------------------

    def _refresh_mode_bar(self) -> None:
        """Show/hide elements based on current mode and platform."""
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
            # Linux/Mac: switch is hidden, only the folder controls show.
            self.folder_path_var.set(
                f"💾  Doel: {_shorten_path(self.settings.pc_folder_path)}"
            )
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

    # ----- thread-safe UI helpers ------------------------------------------------

    def _set_status(self, msg: str) -> None:
        self.root.after(0, self.status_var.set, msg)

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
        self.import_btn.configure(state=state_busy)
        if busy:
            self.download_btn.configure(state=tk.DISABLED)
            self.download_all_btn.configure(state=tk.DISABLED)
        else:
            sel = self.tree.selection()
            self.download_btn.configure(state=tk.NORMAL if sel else tk.DISABLED)
            self.download_all_btn.configure(
                state=tk.NORMAL if self.results else tk.DISABLED
            )
            self._pct_idle()

    def _on_select(self, _event=None) -> None:
        if self.busy:
            return
        sel = self.tree.selection()
        self.download_btn.configure(state=tk.NORMAL if sel else tk.DISABLED)

    def _populate_tree(self, results: list[SearchResult]) -> None:
        self.tree.delete(*self.tree.get_children())
        for i, r in enumerate(results, start=1):
            self.tree.insert(
                "",
                tk.END,
                iid=str(i - 1),
                values=(i, r.title, r.channel or "—", _format_duration(r.duration)),
            )
        # Toggle empty-state placeholder.
        if results:
            self.empty_label.place_forget()
        else:
            self.empty_label.place(relx=0.5, rely=0.5, anchor="center")

    def _selected_index(self) -> int | None:
        sel = self.tree.selection()
        if not sel:
            return None
        try:
            return int(sel[0])
        except ValueError:
            return None

    # ----- event handlers --------------------------------------------------------

    def on_submit(self) -> None:
        if self.busy:
            return
        text = self.query_var.get().strip()
        if not text:
            return
        self._set_busy(True)
        self.tree.delete(*self.tree.get_children())
        self.empty_label.place_forget()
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
            results = search(query)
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
            results, album = expand_url(url)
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
        self,
        result: SearchResult,
        album: str | None,
        track_number: int | None,
        total_tracks: int | None,
    ) -> None:
        try:
            if history.is_known(result.video_id):
                self._set_status(f"Al gedownload, overgeslagen: {result.title}")
                return
            target_dir = self._current_target_dir()
            dl = download(
                result.url,
                progress=self._set_status,
                on_pct=self._pct,
                album=album,
                track_number=track_number,
                total_tracks=total_tracks,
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

            try:
                if history.is_known(result.video_id):
                    self._set_status(
                        f"[{i}/{total}] Al gedownload, overgeslagen: {result.title}"
                    )
                    self._pct(((i) / total) * 100.0)
                    skipped += 1
                    continue
                self._set_status(f"[{i}/{total}] Start: {result.title}")
                dl = download(
                    result.url,
                    progress=make_progress(i, result.title),
                    on_pct=make_pct(),
                    album=album_title,
                    track_number=i if album_title else None,
                    total_tracks=total if album_title else None,
                )
                add_to_target(dl.mp3_path, dl.artist, dl.title, target_dir)
                history.mark_done(result.video_id, dl.title, dl.artist)
                ok += 1
                self._pct(((i) / total) * 100.0)
            except Exception as e:
                failed.append(f"{result.title}: {e}")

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


def run() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
