"""The window around ``rebuild``: a page of FFOracle (Ports > Lost chapters) and the stand-alone ``tools/chapter_rebuilder.py``."""
from __future__ import annotations

import os
from pathlib import Path

from ..gui_core.base import TabBase
from ..gui_core.helpers import open_in_default_app
from ..gui_core.thread_log import ThreadLog
from ..gui_stub import messagebox, tk, ttk
from ..tools_view.widgets import HINT_FG, PathEntry
from . import files, rebuild

ABOUT = ("Makes the nine lost chapters of Final Fantasy Legends from your own Android main.obb and the chapter dumps that are left, "
         "and the dumped chapters with the doors that the Finale needs. This takes about five minutes. The English texts of the Android version come with them, or alone in some seconds. The files are new work after the "
         "Android version, not recovered originals. They hold game data: do not share them.")


class RebuildPane(ttk.Frame):
    """Three folders, one button. ``initial``: obb, dumps, out, jar."""

    def __init__(self, parent, initial=None):
        super().__init__(parent, padding=8)
        initial, self._thread, self._stop, self._state = initial or {}, None, False, (0, 1, "")
        self.columnconfigure(1, weight=1)
        self.rowconfigure(8, weight=1)
        about = ttk.Label(self, text=ABOUT, justify="left", wraplength=760)
        about.grid(row=0, column=0, columnspan=2, sticky="w", pady=(0, 8))
        self.bind("<Configure>", lambda e: e.widget is self and about.configure(wraplength=max(300, e.width - 24)))
        self.paths = {}
        rows = (("obb", "Android main.obb", "file", [("Android data", "*.obb"), ("All files", "*.*")]),
                ("dumps", "Folder with your .sp dumps", "dir", None),
                ("out", "Folder for the rebuilt chapters", "dir", None),
                ("jar", "Phone .jar (optional)", "file", [("Phone program", "*.jar"), ("All files", "*.*")]))
        for r, (key, label, kind, types) in enumerate(rows, 1):
            ttk.Label(self, text=label).grid(row=r, column=0, sticky="w", padx=(0, 8), pady=2)
            self.paths[key] = PathEntry(self, kind, initial.get(key) or "", title=label, filetypes=types)
            self.paths[key].grid(row=r, column=1, sticky="ew", pady=2)
        self.found = ttk.Label(self, text="", foreground=HINT_FG)
        self.found.grid(row=5, column=1, sticky="w")
        self.paths["dumps"].var.trace_add("write", lambda *_: self._look())
        bar = ttk.Frame(self)
        bar.grid(row=6, column=0, columnspan=2, sticky="ew", pady=6)
        self.start = ttk.Button(bar, text="Rebuild the chapters", command=self.run)
        self.start.pack(side="left")
        self.words = ttk.Button(bar, text="English texts only", command=lambda: self.run(True))
        self.words.pack(side="left", padx=4)
        self.halt = ttk.Button(bar, text="Stop", command=self.stop, state="disabled")
        self.halt.pack(side="left", padx=4)
        ttk.Button(bar, text="Open the folder", command=self._open).pack(side="left")
        self.status = ttk.Label(bar, text="")
        self.status.pack(side="left", padx=10)
        self.bar = ttk.Progressbar(self, maximum=1)
        self.bar.grid(row=7, column=0, columnspan=2, sticky="ew")
        box = ttk.Frame(self)
        box.grid(row=8, column=0, columnspan=2, sticky="nsew", pady=(6, 0))
        self.text = tk.Text(box, height=14, wrap="word")
        scroll = ttk.Scrollbar(box, command=self.text.yview)
        self.text.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        self.log = ThreadLog(self.text)
        self._look()

    @property
    def busy(self) -> bool:
        return self._thread is not None

    def fill(self, values) -> None:
        """Puts paths into fields that are still empty."""
        for key, value in values.items():
            if value and not self.paths[key].get():
                self.paths[key].set(value)

    def _look(self) -> None:
        folder = self.paths["dumps"].get()
        if not folder or not os.path.isdir(folder):
            self.found.configure(text="")
            return
        found = files.find_dumps(folder)
        names = [files.DUMPED.get(g, "ChapterOnline") for g in found]
        self.found.configure(text="Found: " + ", ".join(names) if names else "No chapter dump in this folder.")

    def _open(self) -> None:
        folder = self.paths["out"].get()
        if folder and os.path.isdir(folder):
            open_in_default_app(folder)

    def run(self, words: bool = False) -> None:
        if self.busy:
            return
        obb, dumps, out, jar = (self.paths[k].get() for k in ("obb", "dumps", "out", "jar"))
        for path, test, name in ((obb, os.path.isfile, "your Android main.obb"), (dumps, os.path.isdir, "the folder with your .sp dumps")):
            if not test(path):
                messagebox.showwarning("Lost chapters", f"Choose {name} first.")
                return
        if not out:
            messagebox.showwarning("Lost chapters", "Choose a folder for the rebuilt chapters first.")
            return
        self.log.clear()
        self._stop, self._made, self._state = False, None, (0, 1, "starting")
        self.start.configure(state="disabled")
        self.words.configure(state="disabled")
        self.halt.configure(state="normal")

        def work():
            try:
                if words:
                    self._made = [rebuild.texts(obb, dumps, out, jar if os.path.isfile(jar) else None, log=self.log)]
                    self.log("Choose English under Options in FFTrainman.")
                    return
                self._made = rebuild.rebuild(obb, dumps, out, jar if os.path.isfile(jar) else None, **rebuild.reviewed(), log=self.log, progress=self._progress, stop=lambda: self._stop)
            except rebuild.Stopped:
                self.log("Stopped. The chapters above are complete.")
            except (OSError, ValueError) as e:                                                    # a wrong file, a full disk
                self.log(f"This did not work: {e}")

        self._thread = self.log.run(work, self._done)
        self._tick()

    def _progress(self, done, of, name) -> None:                                                  # on the worker's thread: no Tk here
        self._state = done, of, name

    def _tick(self) -> None:
        done, of, name = self._state
        self.bar.configure(maximum=max(1, of), value=done)
        if self.busy:
            self.status.configure(text=("Stopping after " if self._stop else "Working on ") + f"{name} ({min(done + 1, of)} of {of})" if name in rebuild.NAMES.values() else name)
            self.after(200, self._tick)

    def _done(self) -> None:
        self._thread = None
        self.start.configure(state="normal")
        self.words.configure(state="normal")
        self.halt.configure(state="disabled")
        self.status.configure(text=f"Done: {len(self._made)} file{'s' * (len(self._made) != 1)}." if self._made else "Not finished.")
        self._tick()

    def stop(self) -> None:
        self._stop = True

    def may_close(self) -> bool:
        return not self.busy or messagebox.askyesno("Lost chapters", "Chapters are still being made. Stop and close?")


class RebuildTab(TabBase):
    LABEL = "Lost chapters"
    REFRESH_ON_OPEN = True

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.pane = RebuildPane(self)
        self.pane.pack(fill="both", expand=True)

    def on_data_change(self) -> None:
        d = self.data
        dumps = next((str(Path(p).parent) for p in d.sp_paths.values() if p), "")
        self.pane.fill({"obb": d.obb_path, "dumps": dumps, "jar": d.jar_path})

    def may_close(self) -> bool:
        return self.pane.may_close()
