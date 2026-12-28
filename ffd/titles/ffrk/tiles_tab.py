"""Ports page of Record Keeper: dungeon maps as tilesets of Final Fantasy Dimensions."""
from __future__ import annotations

import threading
from pathlib import Path

from PIL import Image, ImageTk

from ...gui_core.base import TabBase
from ...gui_stub import filedialog, tk, ttk
from . import tiles
from .data import KEY, game_of
from .player import MISSING
from .port_tab import GROUND
from .sheets_tab import _many

HINT = "Open a game to take its maps apart; that takes a few seconds. Select tilesets, maps or games to write only those."


class TilesTab(TabBase):
    LABEL = "Tilesets for Dimensions"
    REFRESH_ON_OPEN = True
    EDITION = KEY

    def __init__(self, parent, data):
        super().__init__(parent, data)
        self.game, self._games, self._sets, self._photos, self._late = None, {}, {}, [], None
        self._thread, self._after, self._said, self._stop = None, None, "", threading.Event()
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
        self.files, self.number, self.first = tk.BooleanVar(value=False), tk.BooleanVar(value=False), tk.StringVar(value="80")
        ttk.Checkbutton(box, text="Also as files of the Android game (.dat)", variable=self.files).pack(side="left")
        ttk.Checkbutton(box, text="Name them like files of the game, from tileset", variable=self.number).pack(side="left", padx=(16, 2))
        ttk.Entry(box, textvariable=self.first, width=5).pack(side="left")
        ttk.Label(box, text="(your own begin at 80, the last is 127)", style="Muted.TLabel").pack(side="left", padx=4)
        self.note = ttk.Label(self, text="", wraplength=1100, justify="left")
        self.note.pack(anchor="w", padx=8, pady=4)
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        left = ttk.Frame(body)
        self.tree = ttk.Treeview(left, show="tree", selectmode="extended")
        self.tree.column("#0", width=290)
        scroll = ttk.Scrollbar(left, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._soon())
        self.tree.bind("<<TreeviewOpen>>", lambda _e: self._opened())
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

    # ------------------------------------------------------------- games, tilesets, maps
    def on_data_change(self):
        game = game_of(self.data)
        if game is self.game and self._games:
            return
        self.game, self._games, self._sets = game, {}, {}
        self.tree.delete(*self.tree.get_children())
        for name, maps in (tiles.maps_of(game) if game else {}).items():
            node = self.tree.insert("", "end", text=f"{name}  ({_many(len(maps), 'map')})")
            self.tree.insert(node, "end", text="...")
            self._games[node] = name
            self._fill(node)
        self._say(HINT if game else MISSING)
        self._show()

    def _fill(self, node):
        """The tilesets of a game that was taken apart."""
        name = self._games[node]
        done = getattr(self.game, "_tilesets", {}).get(name)
        if done is None:
            return
        self.tree.delete(*self.tree.get_children(node))
        found, missing = done
        for tileset in found:
            top = self.tree.insert(node, "end", text=f"{tileset.number}  {' + '.join(map(str, tileset.used))} tiles, {_many(len(tileset.maps), 'map')}" + (", a battle backdrop" if tiles.backdrop(tileset) else ""))
            self._sets[top] = tileset, None
            for layout in tileset.maps:
                self._sets[self.tree.insert(top, "end", text=f"Map {layout.number}  {layout.width} x {layout.height}")] = tileset, layout
        if missing:
            top = self.tree.insert(node, "end", text=f"Not possible: {len(missing)}")
            for number, why in missing.items():
                self.tree.insert(top, "end", text=f"{number}  {why}")

    def _opened(self):
        node = self.tree.focus()
        if node in self._games and self._games[node] not in getattr(self.game, "_tilesets", {}):
            self._build([node])

    def _build(self, nodes, then=None):
        """Take games apart beside the window."""
        if self._thread is not None:
            return
        game, wanted = self.game, [self._games[n] for n in nodes]

        def work():
            for name in wanted:
                if self._stop.is_set():
                    return ""
                tiles.build(game, name, lambda number, name=name: self._state(f"{name}: map {number}"), self._stop.is_set)
            return HINT
        self._run(work, lambda: ([self._fill(n) for n in nodes], self._show(), then and not self._stop.is_set() and then()))

    # ------------------------------------------------------------- pictures
    def _soon(self):
        if self._late:
            self.after_cancel(self._late)
        self._late = self.after(60, self._show)

    def _show(self):
        self._late, self._photos = None, []
        self.canvas.delete("all")
        picked = self.tree.selection()
        if self._thread is None:
            self.start.configure(text="Write the selection" if picked else "Write everything", state="normal" if self.game else "disabled")
        found = [self._sets[n] for n in picked if n in self._sets][:3]
        y, seen = 4, set()
        for tileset, layout in found:
            stems, x, high = tiles.names(tileset), 4, 0
            if id(tileset) not in seen:
                seen.add(id(tileset))
                pictures = [(f"{stem}: {used} of 255 tiles", tiles.sheet_picture(sheet)) for stem, used, sheet in zip(stems, tileset.used, tileset.sheets)]
            else:
                pictures = []
            if layout is not None:
                pictures.append((f"Map {layout.number}, put together from the tiles" + (f" ({'; '.join(layout.notes)})" if layout.notes else ""), tiles.map_picture(tileset, layout)))
            for title, image in pictures:
                ground = Image.new("RGBA", image.size, GROUND)
                ground.alpha_composite(image)
                self._photos.append(ImageTk.PhotoImage(ground))
                self.canvas.create_text(x, y, text=title, anchor="nw", fill="#ccc")
                self.canvas.create_image(x, y + 18, image=self._photos[-1], anchor="nw")
                x, high = x + image.width + 14, max(high, image.height)
            y += high + 34
        self.canvas.configure(scrollregion=self.canvas.bbox("all") or (0, 0, 1, 1))

    # ------------------------------------------------------------- writing
    def _browse(self):
        folder = filedialog.askdirectory(parent=self, title="Folder for the tilesets")
        if folder:
            self.folder.set(folder)

    def _nodes(self):
        """(games to take apart, chosen tilesets or nothing for all)."""
        picked = self.tree.selection()
        games = [n for n in picked if n in self._games]
        chosen = list({id(self._sets[n][0]): self._sets[n][0] for n in picked if n in self._sets}.values())
        return (list(self._games), None) if not games and not chosen else (games, chosen)

    def write(self):
        if self._thread is not None or self.game is None:
            return
        folder, (nodes, chosen) = self.folder.get().strip(), self._nodes()
        if not folder:
            self._say("Choose a folder first.")
            return
        first = None
        if self.number.get():
            if not self.first.get().strip().isdigit():
                self._say("The number of the first tileset is not a number.")
                return
            first = int(self.first.get())
        kept = getattr(self.game, "_tilesets", {})
        open_ = [n for n in nodes if self._games[n] not in kept]
        if open_:
            self._build(open_, self.write)
            return
        found, missing = list(chosen or ()), {}
        for n in nodes:
            more, why = kept[self._games[n]]
            found += [t for t in more if all(t is not f for f in found)]
            missing[self._games[n]] = why
        files = bool(self.files.get())

        def work():
            count = tiles.write(found, missing, Path(folder), files, first, lambda _line: None, self._stop.is_set, lambda done, all_: self._state(f"Writing: {done} of {all_} tilesets"))
            return f"{'Stopped' if self._stop.is_set() else 'Finished'}: {_many(count, 'sheet')} in {folder}. index.csv lists them all."
        self._run(work, None)

    # ------------------------------------------------------------- work beside the window
    def _state(self, text):
        self._said = text

    def _say(self, text):
        self._said = text
        self.note.config(text=text)

    def _run(self, work, after):
        self._stop.clear()

        def guarded():
            try:
                self._said = work() or self._said
            except ValueError as exc:
                self._said = f"Not possible: {exc}"
            except Exception as exc:                       # shown in the window, which stays usable
                self._said = f"Failed: {type(exc).__name__}: {exc}"
        self._after = after
        self._thread = threading.Thread(target=guarded, daemon=True)
        self._thread.start()
        self.start.configure(state="disabled")
        self.cancel.configure(state="normal")
        self._poll()

    def _poll(self):
        self.note.config(text=self._said)
        if self._thread is not None and self._thread.is_alive():
            self.after(120, self._poll)
            return
        self._thread, after, self._after = None, self._after, None
        self.cancel.configure(state="disabled")
        self.start.configure(state="normal")
        self.note.config(text=self._said)
        if after:
            after()
