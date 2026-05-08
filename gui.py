import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import history
from downloader import download
from folder_import import import_folder
from library import add_to_apple_music
from youtube_search import AlbumInfo, SearchResult, expand_url, is_youtube_url, search


class App:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        root.title("YouTube → Apple Watch")
        root.geometry("760x500")
        root.minsize(580, 380)

        self.results: list[SearchResult] = []
        self.album: AlbumInfo | None = None
        self.busy = False

        top = ttk.Frame(root, padding=10)
        top.pack(fill=tk.X)
        ttk.Label(top, text="Zoekterm of YouTube link:").pack(anchor=tk.W)
        row = ttk.Frame(top)
        row.pack(fill=tk.X, pady=(4, 0))
        self.query_var = tk.StringVar()
        entry = ttk.Entry(row, textvariable=self.query_var)
        entry.pack(side=tk.LEFT, fill=tk.X, expand=True, padx=(0, 8))
        entry.bind("<Return>", lambda _e: self.on_submit())
        entry.focus()
        self.search_btn = ttk.Button(row, text="Zoek / Open", command=self.on_submit)
        self.search_btn.pack(side=tk.LEFT)

        self.header_var = tk.StringVar(value="")
        ttk.Label(root, textvariable=self.header_var, padding=(10, 0), foreground="#333").pack(
            anchor=tk.W
        )

        mid = ttk.Frame(root, padding=(10, 4))
        mid.pack(fill=tk.BOTH, expand=True)
        self.listbox = tk.Listbox(mid, activestyle="dotbox")
        self.listbox.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        scroll = ttk.Scrollbar(mid, orient=tk.VERTICAL, command=self.listbox.yview)
        scroll.pack(side=tk.RIGHT, fill=tk.Y)
        self.listbox.configure(yscrollcommand=scroll.set)
        self.listbox.bind("<<ListboxSelect>>", self._on_select)
        self.listbox.bind("<Double-Button-1>", lambda _e: self.on_download_one())

        bottom = ttk.Frame(root, padding=10)
        bottom.pack(fill=tk.X)
        self.download_btn = ttk.Button(
            bottom, text="Download geselecteerd", command=self.on_download_one, state=tk.DISABLED
        )
        self.download_btn.pack(side=tk.LEFT)
        self.download_all_btn = ttk.Button(
            bottom, text="Download alles", command=self.on_download_all, state=tk.DISABLED
        )
        self.download_all_btn.pack(side=tk.LEFT, padx=(8, 0))
        self.import_btn = ttk.Button(
            bottom, text="Importeer map...", command=self.on_import_folder
        )
        self.import_btn.pack(side=tk.LEFT, padx=(8, 0))

        self.status_var = tk.StringVar(value="Klaar.")
        ttk.Label(bottom, textvariable=self.status_var, foreground="#555").pack(
            side=tk.LEFT, padx=12
        )

    def _set_status(self, msg: str) -> None:
        self.root.after(0, self.status_var.set, msg)

    def _set_busy(self, busy: bool) -> None:
        self.busy = busy
        state_busy = tk.DISABLED if busy else tk.NORMAL
        self.search_btn.configure(state=state_busy)
        self.import_btn.configure(state=state_busy)
        if busy:
            self.download_btn.configure(state=tk.DISABLED)
            self.download_all_btn.configure(state=tk.DISABLED)
        else:
            sel = self.listbox.curselection()
            self.download_btn.configure(state=tk.NORMAL if sel else tk.DISABLED)
            self.download_all_btn.configure(
                state=tk.NORMAL if self.results else tk.DISABLED
            )

    def _on_select(self, _event=None) -> None:
        if self.busy:
            return
        sel = self.listbox.curselection()
        self.download_btn.configure(state=tk.NORMAL if sel else tk.DISABLED)

    def on_submit(self) -> None:
        if self.busy:
            return
        text = self.query_var.get().strip()
        if not text:
            return
        self._set_busy(True)
        self.listbox.delete(0, tk.END)
        self.results = []
        self.album = None
        self.header_var.set("")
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
            self.header_var.set("")
            self.listbox.delete(0, tk.END)
            for r in results:
                self.listbox.insert(tk.END, r.display())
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
            self.listbox.delete(0, tk.END)
            for r in results:
                self.listbox.insert(tk.END, r.display())
            if album:
                self.header_var.set(
                    f"📀  Album/playlist: {album.title}  ({len(results)} tracks)"
                )
                self._set_status(f"{len(results)} tracks. Gebruik 'Download alles' of selecteer.")
            else:
                self.header_var.set("")
                self._set_status(f"{len(results)} resultaat." if results else "Geen resultaten.")
            self._set_busy(False)

        self.root.after(0, apply)

    def on_download_one(self) -> None:
        if self.busy:
            return
        sel = self.listbox.curselection()
        if not sel:
            return
        idx = sel[0]
        result = self.results[idx]
        track_num = (idx + 1) if self.album else None
        total = len(self.results) if self.album else None
        album_title = self.album.title if self.album else None
        self._set_busy(True)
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
            dl = download(
                result.url,
                progress=self._set_status,
                album=album,
                track_number=track_number,
                total_tracks=total_tracks,
            )
            self._set_status("Toevoegen aan Apple Music...")
            target = add_to_apple_music(dl.mp3_path, dl.artist, dl.title)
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
        self._set_status(f"Voorbereiden: 0/{len(self.results)}...")
        threading.Thread(target=self._download_all_worker, daemon=True).start()

    def _download_all_worker(self) -> None:
        total = len(self.results)
        album_title = self.album.title if self.album else None
        ok = 0
        skipped = 0
        failed: list[str] = []
        for i, result in enumerate(self.results, start=1):

            def make_progress(idx: int, title: str):
                return lambda msg: self._set_status(f"[{idx}/{total}] {title} — {msg}")

            try:
                if history.is_known(result.video_id):
                    self._set_status(f"[{i}/{total}] Al gedownload, overgeslagen: {result.title}")
                    skipped += 1
                    continue
                self._set_status(f"[{i}/{total}] Start: {result.title}")
                dl = download(
                    result.url,
                    progress=make_progress(i, result.title),
                    album=album_title,
                    track_number=i if album_title else None,
                    total_tracks=total if album_title else None,
                )
                add_to_apple_music(dl.mp3_path, dl.artist, dl.title)
                history.mark_done(result.video_id, dl.title, dl.artist)
                ok += 1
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

    def on_import_folder(self) -> None:
        if self.busy:
            return
        folder = filedialog.askdirectory(title="Kies map om te importeren")
        if not folder:
            return
        self._set_busy(True)
        self._set_status(f"Importeren: {folder}...")
        threading.Thread(
            target=self._import_folder_worker, args=(Path(folder),), daemon=True
        ).start()

    def _import_folder_worker(self, folder: Path) -> None:
        try:
            stats = import_folder(folder, progress=self._set_status)
        except Exception as e:
            self.root.after(0, lambda: messagebox.showerror("Importfout", str(e)))
            self._set_status("Klaar.")
            self.root.after(0, self._set_busy, False)
            return

        self._set_status(
            f"Klaar: {stats['imported']} geïmporteerd, "
            f"{stats['skipped']} overgeslagen, {stats['failed']} mislukt."
        )
        self.root.after(0, self._set_busy, False)


def run() -> None:
    root = tk.Tk()
    App(root)
    root.mainloop()
