"""Compare: two editions of a game next to each other, from an overview down to a field, a line of a script or a pixel.

What is compared and how is in ``editions.py`` and ``matching.py``; this file only shows it."""
from __future__ import annotations

import threading
from pathlib import Path
from typing import List, Optional

from PIL import Image

from ..gui_core.base import TabBase
from ..gui_core.editions import BY_KEY
from ..gui_core.image_panel import ImagePanel
from ..gui_stub import filedialog, tk, ttk
from .editions import OF_TILES, PARTS, Comparison, Side, sides, tally, write_differences
from .matching import (DIFFERENT, ONLY_A, ONLY_B, RECOLOURED, RENAMED, SAME, SIZE, WORDING, Pair, difference, fitted, text_spans)

SHOW = {"Everything": None, "What differs": (DIFFERENT, SIZE, RECOLOURED, RENAMED, ONLY_A, ONLY_B, ""), "Different records": (DIFFERENT, SIZE),
        "Only in A": (ONLY_A,), "Only in B": (ONLY_B,), "Not compared yet": ("",)}
WORDS = {SAME: "same", RENAMED: "other name", WORDING: "other words", RECOLOURED: "other colours", SIZE: "other size", DIFFERENT: "different",
         ONLY_A: "only in A", ONLY_B: "only in B", "": ""}
#: state -> background of a row; dark themes translate it
COLOURS = {DIFFERENT: "#ffe3c2", SIZE: "#ffe3c2", RENAMED: "#fff6cf", WORDING: "#eef4e6", RECOLOURED: "#fff6cf", ONLY_A: "#f6d9d9", ONLY_B: "#d8e8f8"}
QUICK = ("tables", "texts", "scripts", "battle")            # parts that are compared without being asked


def _one_line(text, limit=300) -> str:
    return " / ".join(str(text).split("\n"))[:limit]


class CompareTab(TabBase):
    LABEL = "Compare"
    WANTS_APP = True
    REFRESH_ON_OPEN = True

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.app = app if hasattr(app, "edition") else None
        self.edition = self.app.edition if self.app else None
        self.others: List[tuple] = []                       # (name, FFData) of files opened only here
        self.sides: List[Side] = []
        self.comparison: Optional[Comparison] = None
        self.sections = {}                                  # tree item -> (part, key, label, make, check)
        self.section = None
        self.pairs: List[Pair] = []
        self._thread, self._stop, self._done = None, threading.Event(), []
        self._build()

    # ------------------------------------------------------------- layout
    def _build(self):
        bar = ttk.Frame(self)
        bar.pack(fill="x", padx=8, pady=(6, 2))
        self.choice = [tk.StringVar(), tk.StringVar()]
        self.boxes = []
        for i, letter in enumerate("AB"):
            if i:
                ttk.Button(bar, text="⇄", width=3, command=self._swap).pack(side="left", padx=6)
            ttk.Label(bar, text=letter).pack(side="left", padx=(0, 3))
            box = ttk.Combobox(bar, textvariable=self.choice[i], state="readonly", width=34)
            box.bind("<<ComboboxSelected>>", lambda _e: self._start())
            box.pack(side="left")
            self.boxes.append(box)
        ttk.Button(bar, text="Open another file...", command=self._open_file).pack(side="left", padx=8)
        self.save = ttk.Button(bar, text="Save differences...", command=self._save)
        self.save.pack(side="right")
        self.note = ttk.Label(self, text="")
        self.note.pack(anchor="w", padx=8, pady=(0, 2))

        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=(0, 6))
        self.overview = self._tree(body, (("both", "in both", 60), ("differ", "differ", 54), ("renamed", "renamed", 74), ("a", "only A", 52), ("b", "only B", 52)), "list", 190)
        self.overview.bind("<<TreeviewSelect>>", lambda _e: self._choose_section())
        self.panes = right = ttk.Panedwindow(body, orient="vertical")
        body.add(self.overview.master, weight=2)
        body.add(right, weight=5)

        top = ttk.Frame(right)
        right.add(top, weight=3)
        tools = ttk.Frame(top)
        tools.pack(fill="x", pady=(0, 2))
        self.show = tk.StringVar(value="Everything")
        box = ttk.Combobox(tools, textvariable=self.show, values=list(SHOW), state="readonly", width=17)
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        ttk.Label(tools, text="Search").pack(side="left", padx=(8, 2))
        self.query = tk.StringVar()
        entry = ttk.Entry(tools, textvariable=self.query, width=16)
        entry.pack(side="left")
        entry.bind("<Return>", lambda _e: self._fill())
        self.match_box = ttk.Frame(tools)
        ttk.Label(self.match_box, text="Match by").pack(side="left", padx=(8, 2))
        self.match = tk.StringVar()
        box = ttk.Combobox(self.match_box, textvariable=self.match, state="readonly", width=8, values=("number", "name"))
        box.pack(side="left")
        box.bind("<<ComboboxSelected>>", lambda _e: self._load(self.match.get()))
        self.how = box
        self.language_box = ttk.Frame(tools)
        self.languages = [tk.StringVar(), tk.StringVar()]
        self.language_boxes = []
        for i, letter in enumerate("AB"):
            ttk.Label(self.language_box, text=f"Language {letter}").pack(side="left", padx=(8, 2))
            box = ttk.Combobox(self.language_box, textvariable=self.languages[i], state="readonly", width=7)
            box.pack(side="left")
            box.bind("<<ComboboxSelected>>", lambda _e: self._load())
            self.language_boxes.append(box)
        self.compare_all = ttk.Button(tools, text="Compare all pictures", command=lambda: self._check([self.section]))
        self.count = ttk.Label(tools, text="")
        self.count.pack(side="right")
        self.list = self._tree(top, (("a", "A", 60), ("name_a", "in A", 210), ("b", "B", 60), ("name_b", "in B", 210), ("state", "", 104)), None, 0, "extended")
        self.list.master.pack(fill="both", expand=True)
        self.list.bind("<<TreeviewSelect>>", lambda _e: self._choose_pair())

        self.detail = ttk.Frame(right)
        right.add(self.detail, weight=4)
        self.only = tk.BooleanVar(value=True)
        row = ttk.Frame(self.detail)
        row.pack(fill="x")
        self.only_box = ttk.Checkbutton(row, text="only what differs", variable=self.only, command=self._choose_pair)
        self.title = ttk.Label(row, text="")
        self.title.pack(side="left")
        self.frames = {}

    def _tree(self, parent, columns, first, width, mode="browse"):
        """A list with a scroll bar in a frame of its own (its ``master``)."""
        frame = ttk.Frame(parent)
        tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="tree headings" if first else "headings", selectmode=mode, height=8)
        if first:
            tree.heading("#0", text=first, anchor="w")
            tree.column("#0", width=width, minwidth=90)
        for key, label, w in columns:
            tree.heading(key, text=label, anchor="w")
            tree.column(key, width=w, minwidth=36, stretch=w > 100)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side="right", fill="y")
        tree.pack(side="left", fill="both", expand=True)
        for state, colour in COLOURS.items():
            tree.tag_configure(state, background=colour)
        return tree

    # ------------------------------------------------------------- editions
    def set_edition(self, edition):
        if edition is not self.edition:
            self.edition = edition
            self.request_refresh()

    def on_data_change(self):
        game = self.edition.game if self.edition else None
        loaded = sides(self.data)
        android = next((s for s in loaded if s.key == "ffd-android"), None)
        for name, data in self.others:
            for side in sides(data, android):
                side.label = f"{side.label}  [{name}]"
                loaded.append(side)
        self.sides = [s for s in loaded if game is None or s.game == game]
        labels = [s.label for s in self.sides]
        for box in self.boxes:
            box.configure(values=labels)
        if any(choice.get() not in labels for choice in self.choice):
            own = next((s for s in self.sides if self.edition and s.key.split(":")[0] == self.edition.key), self.sides[0] if labels else None)
            other = [s for s in self.sides if s is not own]                 # one that numbers its records alike comes first
            other.sort(key=lambda s: s.numbers != own.numbers)
            self.choice[0].set(own.label if own else "")
            self.choice[1].set(other[0].label if other else "")
        self._start()

    def _side(self, i) -> Optional[Side]:
        return next((s for s in self.sides if s.label == self.choice[i].get()), None)

    def _swap(self):
        a, b = (choice.get() for choice in self.choice)
        self.choice[0].set(b)
        self.choice[1].set(a)
        self._start()

    def _open_file(self):
        paths = filedialog.askopenfilenames(parent=self, title="Files of another edition or version (used only on this page)")
        if paths:
            self.open_files(paths)

    def open_files(self, paths):
        """Read files into a place of their own, so that they can stand next to the loaded ones."""
        from ..data.ffdata import FFData
        from ..files_io import sources
        data = FFData()
        done, failed = sources.add_all(data, paths)
        if done:
            self.others.append((Path(paths[0]).name, data))
            before = {s.label for s in self.sides}
            self.on_data_change()
            new = [s.label for s in self.sides if s.label not in before]
            if new:
                self.choice[1].set(new[0])
                self._start()
            else:
                self.note.configure(text=f"{Path(paths[0]).name} belongs to another game, or it needs a second file. Choose its game at the top to compare it.")
        if failed:
            self.note.configure(text=f"{Path(failed[0][0]).name}: {failed[0][1]}")

    # ------------------------------------------------------------- overview
    def _start(self):
        """Compare the two chosen editions from the beginning."""
        self._halt()
        self.overview.delete(*self.overview.get_children())
        self.sections, self.section, self.pairs = {}, None, []
        self._fill()
        self._clear()
        a, b = self._side(0), self._side(1)
        self.comparison = None
        self.save.configure(state="disabled")
        if a is None or b is None or a is b:
            game = self.edition.game if self.edition else "the game"
            self.note.configure(text=f"Two editions of {game} are needed. Load another one in Project > Sources, or open its file here."
                                if len(self.sides) < 2 else "Choose two different editions.")
            return
        self.comparison = Comparison(a, b)
        self.save.configure(state="normal")
        parents = {}
        for i, section in enumerate(self.comparison.sections()):
            part = section[0]
            if part not in parents:
                parents[part] = self.overview.insert("", "end", iid=part, text=PARTS[part], open=True)
            iid = f"s{i}"
            self.sections[iid] = section
            self.overview.insert(parents[part], "end", iid=iid, text=section[2])
        single = self.comparison.single_tables() if "tables" in parents else []
        if single:
            node = self.overview.insert("tables", "end", iid="single", text="Only one edition has")
            for i, (label, state) in enumerate(single):
                self.overview.insert(node, "end", iid=f"only{i}", text=label, values=("", "", "", "yes" if state == ONLY_A else "", "yes" if state == ONLY_B else ""))
        self.note.configure(text=self._explain())
        self._check([s for s in self.sections.values() if s[0] in QUICK])

    def _explain(self) -> str:
        c = self.comparison
        if not c.same_numbers:
            how = "Most lists are matched by numbers or places that both know, the rest by name." if c.lasting else "Records are matched by name."
            return f"These editions number their records differently. {how} Their scripts are written in different languages: they stand side by side without marks."
        if c.parts() == ["tables"]:
            return "Only tables are compared: the numbers of the older game are put into those of the remake, what has no partner is negative."
        if c.a.event_operands != c.b.event_operands:
            return "The commands of the event scripts have other codes and operands here: lines are matched by command and by the records they name."
        return "Records, maps and pictures have the same numbers in both editions."

    def _halt(self):
        """Stop the comparison in the background."""
        self._stop.set()
        self._thread = None

    def _check(self, sections):
        """Compare whole lists in the background and fill in the overview."""
        self._halt()
        self._stop = stop = threading.Event()
        names = {id(s): iid for iid, s in self.sections.items()}
        self._done = done = []

        def work():
            for section in sections:
                try:
                    for pair in section[3]():
                        if stop.is_set():
                            return
                        section[4](pair)
                    done.append((names[id(section)], ""))
                except Exception as exc:                    # one list that cannot be read does not stop the others
                    done.append((names[id(section)], f"{type(exc).__name__}: {exc}"))

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()
        self._poll(self._thread, done, 0)

    def _poll(self, thread, done, shown):
        if thread is not self._thread:
            return
        alive, ready = thread.is_alive(), len(done)
        for iid, error in done[shown:ready]:
            self._count(iid, error)
        if self.section is not None and any(self.sections.get(iid) is self.section for iid, _e in done[shown:ready]):
            self._fill(keep=True)
        if alive or len(done) > ready:
            self.count.configure(text="comparing...")
            self.after(150, self._poll, thread, done, ready)
        else:
            self._thread = None
            self._say_count()

    def _count(self, iid, error=""):
        _part, _key, _label, make, _check = self.sections[iid]
        if error:
            self.overview.item(iid, values=("", "error", "", "", ""))
            self.note.configure(text=f"{_label}: {error}")
            return
        n = tally(make())
        differ = n[DIFFERENT] + n[SIZE]
        both = differ + n[RENAMED] + n[RECOLOURED] + n[SAME] + n[WORDING] + n[""]
        unknown = n[""] == both and both
        self.overview.item(iid, values=(both or "", "–" if unknown else differ or "", n[RENAMED] or "", n[ONLY_A] or "", n[ONLY_B] or ""),
                           tags=(DIFFERENT,) if n[DIFFERENT] else ())

    # ------------------------------------------------------------- one list
    def _choose_section(self):
        selected = self.overview.selection()
        section = self.sections.get(selected[0]) if selected else None
        if section is None or section is self.section:
            return
        self.section = section
        part, key = section[:2]
        for widget in (self.match_box, self.language_box, self.compare_all):
            widget.pack_forget()
        if part == "tables":
            self.how.configure(values=("number", "name"))
            self.match.set("name" if self.comparison.by_names(key) else "number")
            self.match_box.pack(side="left")
        elif part == "texts":
            sides_, languages = (self.comparison.a, self.comparison.b), self.comparison.default_languages()
            for side, box, var, language in zip(sides_, self.language_boxes, self.languages, languages):
                box.configure(values=side.languages)
                var.set(language)
            self.how.configure(values=("number", "text"))
            self.match.set("number" if self.comparison.numbered(*key, *languages) else "text")
            self.match_box.pack(side="left")
            if any(len(s.languages) > 1 for s in sides_):
                self.language_box.pack(side="left")
        elif part in ("pictures", "maps"):
            self.compare_all.configure(text="Compare all maps" if part == "maps" else "Compare all pictures")
            self.compare_all.pack(side="left", padx=8)
        wide = 170 if part == "pictures" else 60
        for column in "ab":
            self.list.column(column, width=wide)
        height = self.panes.winfo_height()
        if height > 200:                                     # pictures need the room more than their list
            self.panes.sashpos(0, int(height * (0.32 if part in ("pictures", "maps") else 0.5)))
        self._load()

    def _load(self, _how=None):
        """The pairs of the chosen list; a choice of matching or language gives another list."""
        part, key, _label, make, check = self.section
        c = self.comparison
        self._check_pair = check
        try:
            if part == "tables":
                named = self.match.get() == "name"
                self.pairs = c.table(key, named)
                self._check_pair = lambda p: c.check_row(key, p, named)
                for pair in self.pairs:
                    self._check_pair(pair)
            elif part == "texts":
                self.pairs = c.text(*key, *(v.get() for v in self.languages), self.match.get() == "number")
            else:
                self.pairs = make()
        except Exception as exc:                            # a file that cannot be read shows why
            self.pairs = []
            self.note.configure(text=f"{type(exc).__name__}: {exc}")
        self._fill()
        self._clear()

    def _number(self, key):
        if isinstance(key, tuple):
            return "/".join("" if k is None else str(k) for k in key).removeprefix("script/")
        return "" if key is None else str(key)

    def _fill(self, keep=False):
        chosen = self.list.selection() if keep else ()
        self.list.delete(*self.list.get_children())
        states, query = SHOW[self.show.get()], self.query.get().strip().casefold()
        for i, p in enumerate(self.pairs):
            if states is not None and p.state not in states:
                continue
            values = self._number(p.a), _one_line(p.name_a), self._number(p.b), _one_line(p.name_b), self._state(p)
            if query and not any(query in str(v).casefold() for v in values):
                continue
            self.list.insert("", "end", iid=str(i), values=values, tags=(p.state,) if p.state else ())
        self._say_count()
        chosen = [x for x in chosen if self.list.exists(x)]
        if chosen:
            self.list.selection_set(chosen)

    def _say_count(self):
        shown = len(self.list.get_children())
        self.count.configure(text=f"{shown} of {len(self.pairs)}" if self.pairs else "")

    @staticmethod
    def _state(p):
        return WORDS[p.state] + (f" ({p.count:,})" if p.count and p.state not in (ONLY_A, ONLY_B) else "")

    # ------------------------------------------------------------- one pair
    def _choose_pair(self):
        """The marked row; one row that only A has and one that only B has are put next to each other."""
        chosen = [self.pairs[int(x)] for x in self.list.selection()]
        if not chosen or self.section is None:
            return
        pair = chosen[0]
        if len(chosen) == 2 and {p.state for p in chosen} == {ONLY_A, ONLY_B}:
            a, b = sorted(chosen, key=lambda p: p.state)
            pair = Pair(a.a, b.b, a.name_a, b.name_b)
        part, key = self.section[:2]
        self._clear()
        try:
            {"tables": self._show_fields, "texts": self._show_texts, "scripts": self._show_script, "battle": self._show_script,
             "pictures": self._show_pictures, "maps": self._show_pictures}[part](pair, key)
        except Exception as exc:                            # damaged data must not stop the page
            self.title.configure(text=f"{type(exc).__name__}: {exc}")
            return
        iid = self.list.selection()[0]
        if len(chosen) == 1:
            self.list.set(iid, "state", self._state(pair))
            self.list.item(iid, tags=(pair.state,) if pair.state else ())

    def _clear(self):
        for frame in self.frames.values():
            frame.pack_forget()
        self.only_box.pack_forget()
        self.title.configure(text="")

    def _frame(self, name, make):
        if name not in self.frames:
            self.frames[name] = make()
        self.frames[name].pack(fill="both", expand=True)
        return self.frames[name]

    def _names(self, first=None):
        return tuple(f"{letter}: {side.label}" for letter, side in zip("AB", (self.comparison.a, self.comparison.b)))

    def _show_fields(self, pair, key):
        def make():
            self.field_tree = self._tree(self.detail, (("field", "field", 150), ("a", "A", 260), ("b", "B", 260), ("meaning", "meaning", 220)), None, 0)
            return self.field_tree.master
        named = self.match.get() == "name"
        self._check_pair(pair)
        self.only_box.pack(side="right")
        self._frame("fields", make)
        for column, name in zip("ab", self._names()):
            self.field_tree.heading(column, text=name, anchor="w")
        self.field_tree.delete(*self.field_tree.get_children())
        fields = self.comparison.fields(key, pair, named)
        both = pair.a is not None and pair.b is not None
        side = self.comparison.a if pair.a is not None else self.comparison.b
        for f in fields:
            if both and self.only.get() and f.state in (SAME, WORDING, ONLY_A, ONLY_B):
                continue
            owner = self.comparison.b if f.state == ONLY_B else side
            self.field_tree.insert("", "end", values=(f.name, "" if f.state == ONLY_B else _one_line(f.a), "" if f.state == ONLY_A else _one_line(f.b),
                                                      _one_line(owner.meaning(key, f.name).split(" | ")[0])), tags=(f.state,) if both else ())
        alone = sum(f.state in (ONLY_A, ONLY_B) for f in fields) if both else 0
        shared = len(fields) - alone
        self.title.configure(text=f"{pair.name_a or pair.name_b}: {pair.count} of {shared} fields differ" + (f", {alone} exist in one edition only" if alone else "")
                             if both else f"{pair.name_a or pair.name_b}: {WORDS[pair.state]}")

    def _show_texts(self, pair, _key):
        def make():
            frame = ttk.Frame(self.detail)
            self.text_boxes = []
            for i in range(2):
                frame.columnconfigure(i, weight=1, uniform="half")
                head = ttk.Label(frame, text="")
                head.grid(row=0, column=i, sticky="w")
                box = tk.Text(frame, wrap="word", height=8, width=20)
                box.grid(row=1, column=i, sticky="nsew", padx=(0, 4))
                box.tag_configure("diff", background="#ffd966")
                self.text_boxes.append((head, box))
            frame.rowconfigure(1, weight=1)
            return frame
        self._frame("texts", make)
        same = self.languages[0].get() == self.languages[1].get() and pair.a is not None and pair.b is not None
        spans = text_spans(pair.name_a, pair.name_b) if same and pair.name_a != pair.name_b else ((), ())
        for (head, box), name, text, marks in zip(self.text_boxes, self._names(), (pair.name_a, pair.name_b), spans):
            head.configure(text=name)
            box.delete("1.0", "end")
            box.insert("1.0", text)
            for start, end in marks:
                box.tag_add("diff", f"1.0+{start}c", f"1.0+{end}c")

    def _show_script(self, pair, bank):
        def make():
            self.line_tree = self._tree(self.detail, (("a", "A", 400), ("b", "B", 400)), None, 0)
            return self.line_tree.master
        self._frame("lines", make)
        for column, name in zip("ab", self._names()):
            self.line_tree.heading(column, text=name, anchor="w")
        self.line_tree.delete(*self.line_tree.get_children())
        left, right, rows = self.comparison.lines(pair, bank)
        marked = rows is not None
        if marked:
            self.only_box.pack(side="right")
        else:
            rows = [(i if i < len(left) else None, i if i < len(right) else None, "") for i in range(max(len(left), len(right)))]
        differ = [state not in (SAME, WORDING) for _i, _j, state in rows]
        only = marked and self.only.get() and any(differ)
        head = None
        for (i, j, state), wanted in zip(rows, differ):
            a, b = left[i] if i is not None else None, right[j] if j is not None else None
            is_head = (a or b).head
            values = ("" if a is None else _one_line(a.text) if a.head else "    " + _one_line(a.text),
                      "" if b is None else _one_line(b.text) if b.head else "    " + _one_line(b.text))
            if is_head:
                head = values
            if only and not wanted:
                continue
            if only and not is_head and head:
                self.line_tree.insert("", "end", values=head)
            if only and wanted:
                head = None
            self.line_tree.insert("", "end", values=values, tags=(state,) if state else ())
        if marked and pair.a is not None and pair.b is not None:
            self.comparison.check_script(pair, bank)
        name = pair.name_a or pair.name_b
        self.title.configure(text=f"{name}: {WORDS[pair.state]}" + (f", {pair.count} line{'s' if pair.count > 1 else ''}" if pair.count else "") if marked else
                             f"{name}: these editions have different script languages, so no lines are marked")

    def _show_pictures(self, pair, kind):
        def make():
            frame = ttk.Frame(self.detail)
            self.panels = []
            for i in range(3):
                frame.columnconfigure(i, weight=1, uniform="third")
                head = ttk.Label(frame, text="")
                head.grid(row=0, column=i, sticky="w")
                panel = ImagePanel(frame, zoom_out=True)
                panel.grid(row=1, column=i, sticky="nsew", padx=(0, 4))
                self.panels.append((head, panel))
            frame.rowconfigure(1, weight=1)
            return frame
        self._frame("pictures", make)
        a, b = self.comparison.images(kind, pair)
        sizes = [f"{im.width} x {im.height}" if im is not None else "not in this edition" for im in (a, b)]
        mask = None
        if a is not None and b is not None:
            self.comparison.check_picture(kind, pair, (a, b))
            mask = difference(a, b, kind in OF_TILES)
            a, b = fitted(a, b)
        names = (*self._names(), "Difference")
        notes = (*sizes, f"{pair.count:,} pixels differ" if mask is not None else "the sizes do not fit" if None not in (a, b) else "")
        for (head, panel), name, image, note in zip(self.panels, names, (a, b, mask), notes):
            head.configure(text=name)
            panel.show(image if image is not None else Image.new("RGBA", (1, 1)), note)
        self.update_idletasks()                              # the first time, the panels have no size before this
        for _head, panel in self.panels:
            panel.fit()
        self.title.configure(text=f"{pair.name_a or pair.name_b or self._number(pair.a or pair.b)}: {WORDS[pair.state]}")

    # ------------------------------------------------------------- export
    def _save(self):
        folder = filedialog.askdirectory(parent=self, title="Folder for the lists of differences")
        if not folder or self.comparison is None:
            return
        self._halt()
        self._stop = stop = threading.Event()
        lines, comparison = [], self.comparison

        def work():
            try:
                count = write_differences(comparison, folder, log=lines.append, stopped=stop.is_set)
                lines.append(f"Saved {count} files in {folder}. They hold texts of the game: keep them to yourself.")
            except Exception as exc:                        # shown in the note; the window stays usable
                lines.append(f"Failed: {type(exc).__name__}: {exc}")
        self._thread = thread = threading.Thread(target=work, daemon=True)
        thread.start()

        def poll():
            if thread is not self._thread:
                return
            if lines:
                self.note.configure(text=lines[-1])
            if thread.is_alive():
                self.after(150, poll)
            else:
                self._thread = None
                for iid in self.sections:
                    if self.sections[iid][0] in QUICK:
                        self._count(iid)
        poll()

    def destroy(self):
        self._stop.set()
        super().destroy()
