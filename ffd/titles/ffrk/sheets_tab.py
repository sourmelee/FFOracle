"""Ports page of Record Keeper: every figure as a sheet of Final Fantasy Dimensions, into folders by game and character."""
from __future__ import annotations

import threading
from collections import OrderedDict
from pathlib import Path

from PIL import Image, ImageTk

from ...gui_core.base import TabBase
from ...gui_stub import filedialog, tk, ttk
from . import sheets
from .data import KEY, game_of
from .player import MISSING
from .port_tab import GROUND

NEEDS = ("Characters need Final Fantasy Dimensions for Android (main.obb) in Project > Sources as well: the places of the poses are read from it. Monsters can be written without it.")
SHOWN = 12


def _many(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


class SheetsTab(TabBase):
    LABEL = "Everything by game"
    REFRESH_ON_OPEN = True
    EDITION = KEY

    def __init__(self, parent, data):
        super().__init__(parent, data)
        from ...ports.session import get_session
        self.sess = get_session(self.data)
        self.game, self.base, self._nodes, self._photos, self._late, self._queue, self._at = None, None, {}, [], None, [], [0, 0, 0]
        self._thread, self._lines, self._done, self._stop = None, [], (0, 0), threading.Event()
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(8, 4))
        ttk.Label(bar, text="Folder").pack(side="left")
        self.folder = tk.StringVar()
        ttk.Entry(bar, textvariable=self.folder).pack(side="left", fill="x", expand=True, padx=4)
        ttk.Button(bar, text="Browse...", command=self._browse).pack(side="left")
        self.start = ttk.Button(bar, text="Write everything", command=self.write)
        self.start.pack(side="left", padx=(12, 4))
        self.cancel = ttk.Button(bar, text="Stop", command=self._stop.set, state="disabled")
        self.cancel.pack(side="left")
        box = ttk.Frame(self)
        box.pack(fill="x", padx=8)
        self.what = {}
        for i, (key, label) in enumerate(sheets.WHAT.items()):
            self.what[key] = tk.BooleanVar(value=True)
            ttk.Checkbutton(box, text=label, variable=self.what[key], command=self._fill).grid(row=i // 2, column=i % 2, sticky="w", padx=(0, 16))
        self.files = tk.BooleanVar(value=False)
        ttk.Checkbutton(box, text="Also as files of the Android game (.dat)", variable=self.files).grid(row=0, column=2, sticky="w")
        self.note = ttk.Label(self, text="", wraplength=1000, justify="left")
        self.note.pack(anchor="w", padx=8, pady=4)
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        left = ttk.Frame(body)
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill="x")
        entry.bind("<KeyRelease>", lambda _e: self._fill())
        ttk.Label(left, text="Filter by name or number").pack(anchor="w")
        holder = ttk.Frame(left)
        holder.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(holder, show="tree", selectmode="extended")
        self.tree.column("#0", width=300)
        scroll = ttk.Scrollbar(holder, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._soon())
        ttk.Button(left, text="Select nothing (write everything)", command=lambda: self.tree.selection_set(())).pack(fill="x", pady=(4, 0))
        body.add(left, weight=1)
        area = ttk.Frame(body)
        self.canvas = tk.Canvas(area, bg="#222", highlightthickness=0)
        across, down = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview), ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=across.set, yscrollcommand=down.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
        body.add(area, weight=3)

    # ------------------------------------------------------------- what there is
    def on_data_change(self):
        self.game = game_of(self.data)
        try:
            self.base = self.sess.base()
            if not self.base.file("btlanm_sp.dat") or not self.base.file("field_anm.dat"):
                self.base = None
        except (KeyError, ValueError, OSError):
            self.base = None
        self._fill()

    def _offered(self):
        if self.game is None:
            return []
        query = self.query.get().strip().lower()
        return [s for s in sheets.sheets(self.game) if self.what[s.group].get() and (not query or query in f"{s.who} {s.name} {s.number}".lower())]

    def _fill(self):
        self.tree.delete(*self.tree.get_children())
        self._nodes, groups = {}, OrderedDict()
        for sheet in self._offered():
            groups.setdefault(sheet.kind, OrderedDict()).setdefault(sheet.game, OrderedDict()).setdefault(sheet.who, []).append(sheet)
        for kind, games in groups.items():
            top = self.tree.insert("", "end", text=f"{kind}  ({sum(map(len, games.values()))})", open=True)
            self._nodes[top] = [s for people in games.values() for found in people.values() for s in found]
            for name, people in games.items():
                node = self.tree.insert(top, "end", text=f"{name}  ({len(people)})", open=bool(self.query.get().strip()))
                self._nodes[node] = [s for found in people.values() for s in found]
                for who, found in people.items():
                    self._nodes[self.tree.insert(node, "end", text=who)] = found
        self._show()

    def chosen(self):
        """What is selected, or everything that is listed."""
        picked = [s for node in self.tree.selection() for s in self._nodes[node]]
        return list(dict.fromkeys(picked)) or self._offered()

    # ------------------------------------------------------------- a look at them
    def _soon(self):
        if self._late:
            self.after_cancel(self._late)
        self._late = self.after(60, self._show)

    def _show(self):
        self._late, self._photos, self._at = None, [], [4, 4, 0]
        self.canvas.delete("all")
        self.canvas.configure(scrollregion=(0, 0, 1, 1))
        picked = self.tree.selection()
        if self._thread is None:
            count = len(self.chosen())
            self.start.configure(text="Write the selection" if picked else "Write everything", state="normal" if count else "disabled")
            if self.game is None:
                self.note.config(text=MISSING)
            else:
                self.note.config(text=(f"{_many(count, 'sheet')} selected." if picked else f"{_many(count, 'sheet')}; select games or characters to write only those.") + ("" if self.base else " " + NEEDS))
        self._queue = [s for node in picked for s in self._nodes[node]][:SHOWN] if picked else []
        if self._queue:
            self._late = self.after(1, self._next)

    def _next(self):
        """One sheet at a time, so that the window stays usable."""
        self._late = None
        if not self._queue:
            return
        sheet = self._queue.pop(0)
        try:
            made, notes = sheets.make(self.game, sheet, self.base)
        except (LookupError, ValueError, OSError) as exc:
            made, notes = [], [str(exc)]
        x, y, high = self._at
        if not made:
            self.canvas.create_text(4, y + high, text=f"{sheet.stem}: {'; '.join(notes)}", anchor="nw", fill="#ccc", width=760)
            x, y, high = 4, y + high + 40, 0
        for one in made:
            box = one.image.getbbox()
            image = one.image.crop((0, 0, *box[2:]))
            if x > 4 and x + image.width > max(700, self.canvas.winfo_width()):
                x, y, high = 4, y + high, 0
            ground = Image.new("RGBA", image.size, GROUND)
            ground.alpha_composite(image)
            self._photos.append(ImageTk.PhotoImage(ground))
            title = sheet.stem + one.suffix
            self.canvas.create_text(x, y, text=title, anchor="nw", fill="#ccc")
            self.canvas.create_image(x, y + 18, image=self._photos[-1], anchor="nw")
            x, high = x + max(image.width, 7 * len(title)) + 14, max(high, image.height + 30)
        self._at = [x, y, high]
        self.canvas.configure(scrollregion=self.canvas.bbox("all") or (0, 0, 1, 1))
        if self._queue:
            self._late = self.after(1, self._next)

    # ------------------------------------------------------------- writing
    def _browse(self):
        folder = filedialog.askdirectory(parent=self, title="Folder for the sheets")
        if folder:
            self.folder.set(folder)

    def write(self):
        folder, chosen = self.folder.get().strip(), self.chosen()
        left_out = 0
        if self.base is None:
            left_out = len(chosen)
            chosen = [s for s in chosen if s.kind == sheets.MONSTERS]
            left_out -= len(chosen)
        if self._thread is not None or self.game is None:
            return
        if not folder or not chosen:
            self.note.config(text="Choose a folder first." if chosen else NEEDS)
            return
        self._queue, self._lines, self._done = [], [], (0, len(chosen))
        self._stop.clear()
        game, base, files = self.game, self.base, bool(self.files.get())

        def work():
            try:
                count = sheets.write(game, base, Path(folder), chosen, files, self._lines.append, self._stop.is_set, lambda *at: setattr(self, "_done", at))
                self._lines.append(f"{'Stopped' if self._stop.is_set() else 'Finished'}: {_many(count, 'picture')} in {folder}. index.csv lists them all"
                                   + (f"; {left_out} sheets of characters were left out. {NEEDS}" if left_out else "."))
            except Exception as exc:                       # shown in the window, which stays usable
                self._lines.append(f"Failed: {type(exc).__name__}: {exc}")
        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        self.start.configure(state="disabled")
        self.cancel.configure(state="normal")
        self._poll()

    def _poll(self):
        if self._thread is not None and self._thread.is_alive():
            self.note.config(text=f"Writing: {self._done[0]} of {self._done[1]} sheets")
            self.after(150, self._poll)
            return
        self._thread = None
        self.cancel.configure(state="disabled")
        self.start.configure(state="normal")
        self.note.config(text=self._lines[-1] if self._lines else "")
