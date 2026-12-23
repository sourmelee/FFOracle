"""Pages the games in ``ffd.titles`` share: text and export. A subclass says which game to read and
what it offers; nothing here knows a file format."""
from __future__ import annotations

import csv
import threading
from pathlib import Path

from ..gui_core.base import TabBase
from ..gui_stub import filedialog, tk, ttk


class TitleTextTab(TabBase):
    """Message tables. A source is a list of records, a record holds a list of strings per language."""
    LABEL = "Text"
    REFRESH_ON_OPEN = True
    LANGS = ("text",)
    MISSING = ""
    FILE = "text.csv"

    def _sources(self) -> dict:
        """Label -> function that returns the records; empty when nothing is loaded."""
        return {}

    def _write(self, path, records) -> None:
        with open(path, "w", encoding="utf-8-sig", newline="") as fh:
            writer = csv.writer(fh)
            writer.writerow(["number", *self.LANGS])
            writer.writerows([i, *(" | ".join(strings) for strings in record)] for i, record in enumerate(records))

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.sources = {}
        self._rows = []
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        self.source = tk.StringVar()
        self.source_box = ttk.Combobox(bar, textvariable=self.source, state="readonly", width=44)
        self.source_box.pack(side="left")
        self.source_box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        many = len(self.LANGS) > 1
        self.lang = tk.StringVar(value="en" if "en" in self.LANGS else self.LANGS[0])
        if many:
            ttk.Label(bar, text="Language").pack(side="left", padx=(10, 2))
            box = ttk.Combobox(bar, textvariable=self.lang, values=self.LANGS, state="readonly", width=9)
            box.pack(side="left")
            box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        ttk.Label(bar, text="Search").pack(side="left", padx=(10, 2))
        self.query = tk.StringVar()
        entry = ttk.Entry(bar, textvariable=self.query, width=20)
        entry.pack(side="left")
        entry.bind("<Return>", lambda _e: self._fill())
        ttk.Button(bar, text="Find", command=self._fill).pack(side="left", padx=2)
        self.everywhere = tk.BooleanVar()
        if many:
            ttk.Checkbutton(bar, text="in every language", variable=self.everywhere, command=self._fill).pack(side="left")
        ttk.Button(bar, text="Save as CSV...", command=self._save).pack(side="right")
        self.note = ttk.Label(self, text="")
        self.note.pack(anchor="w", padx=8)
        body = ttk.Panedwindow(self, orient="vertical")
        body.pack(fill="both", expand=True, padx=8, pady=4)
        frame = ttk.Frame(body)
        self.tree = ttk.Treeview(frame, columns=("text",), show="tree headings", selectmode="browse")
        self.tree.heading("#0", text="number")
        self.tree.heading("text", text="text")
        self.tree.column("#0", width=80, stretch=False)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._show())
        body.add(frame, weight=3)
        self.detail = tk.Text(body, wrap="word", height=14)
        body.add(self.detail, weight=2)

    def on_data_change(self):
        self.sources = self._sources()
        self.source_box.configure(values=list(self.sources))
        if self.source.get() not in self.sources:
            self.source.set(next(iter(self.sources), ""))
        self._fill()

    @staticmethod
    def _line(strings):
        return "  |  ".join(s.replace("\r", "").replace("\n", " / ") for s in strings if s)

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        self.detail.delete("1.0", "end")
        make = self.sources.get(self.source.get())
        if make is None:
            self.note.config(text=self.MISSING)
            return
        self._rows = make() or []
        lang, query = self.LANGS.index(self.lang.get()), self.query.get().strip().lower()
        shown = 0
        for i, record in enumerate(self._rows):
            pool = record if self.everywhere.get() else (record[lang],)
            if query and not any(query in s.lower() for strings in pool for s in strings):
                continue
            strings = record[lang] if any(record[lang]) else next((x for x in record if any(x)), ())     # a text of one language
            self.tree.insert("", "end", iid=str(i), text=str(i), values=(self._line(strings),))
            shown += 1
        tail = f" Select one to read it in all {len(self.LANGS)} languages." if len(self.LANGS) > 1 else ""
        self.note.config(text=f"{shown} of {len(self._rows)} records.{tail}")

    def _show(self):
        selected = self.tree.selection()
        if not selected:
            return
        self.detail.delete("1.0", "end")
        for lang, strings in zip(self.LANGS, self._rows[int(selected[0])]):
            if not any(strings):
                continue
            self.detail.insert("end", (f"[{lang}]\n" if len(self.LANGS) > 1 else "") + "\n".join(s.replace("\r", "") for s in strings if s) + "\n\n")

    def _save(self):
        if not self._rows:
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".csv", initialfile=self.FILE)
        if path:
            self._write(path, self._rows)
            self.note.config(text=f"Saved {len(self._rows)} records.")


class TitleExportTab(TabBase):
    LABEL = "Extract"
    REFRESH_ON_OPEN = True
    MISSING = ""

    def _module(self):
        """The module with ``PARTS`` and ``export`` of this game."""
        raise NotImplementedError

    def _game(self):
        raise NotImplementedError

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self._stop = threading.Event()
        self._thread, self._lines = None, []
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=8)
        ttk.Label(bar, text="Folder").pack(side="left")
        self.folder = tk.StringVar()
        ttk.Entry(bar, textvariable=self.folder).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(bar, text="Browse...", command=self._browse).pack(side="left")
        self.vars = {}
        box = ttk.LabelFrame(self, text="What to export")
        box.pack(fill="x", padx=8)
        for i, (key, part) in enumerate(self._module().PARTS.items()):
            self.vars[key] = tk.BooleanVar(value=part.default)
            ttk.Checkbutton(box, text=part.label, variable=self.vars[key]).grid(row=i // 2, column=i % 2, sticky="w",
                                                                              padx=8, pady=3)
        row = ttk.Frame(self)
        row.pack(fill="x", padx=8, pady=8)
        self.start = ttk.Button(row, text="Export", command=self._run)
        self.start.pack(side="left")
        self.cancel = ttk.Button(row, text="Stop", command=self._stop.set, state="disabled")
        self.cancel.pack(side="left", padx=6)
        self.note = ttk.Label(row, text="")
        self.note.pack(side="left", padx=8)
        self.log = tk.Text(self, height=14, wrap="word")
        self.log.pack(fill="both", expand=True, padx=8, pady=(0, 8))

    def on_data_change(self):
        ready = self._game() is not None
        if self._thread is None:
            self.start.configure(state="normal" if ready else "disabled")
            self.note.config(text="" if ready else self.MISSING)

    def _browse(self):
        folder = filedialog.askdirectory(parent=self, title="Folder to export into")
        if folder:
            self.folder.set(folder)

    def _run(self):
        game, folder = self._game(), self.folder.get().strip()
        parts = [key for key, var in self.vars.items() if var.get()]
        if game is None or not folder or not parts:
            self.note.config(text="Choose a folder and at least one thing to export.")
            return
        self._stop.clear()
        self._lines = []
        self.log.delete("1.0", "end")

        def work():
            try:
                count = self._module().export(game, Path(folder), parts, self._lines.append, self._stop.is_set)
                self._lines.append(f"{'Stopped' if self._stop.is_set() else 'Finished'}: {count} files.")
            except Exception as exc:                       # shown in the log; the window stays usable
                self._lines.append(f"Failed: {type(exc).__name__}: {exc}")

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        self.start.configure(state="disabled")
        self.cancel.configure(state="normal")
        self._poll(0)

    def _poll(self, shown):
        alive = self._thread.is_alive()
        lines = self._lines[shown:]
        for line in lines:
            self.log.insert("end", line + "\n")
            self.log.see("end")
        if alive or len(self._lines) > shown + len(lines):
            self.after(150, self._poll, shown + len(lines))
            return
        self._thread = None
        self.cancel.configure(state="disabled")
        self.on_data_change()

    def destroy(self):
        self._stop.set()
        super().destroy()
