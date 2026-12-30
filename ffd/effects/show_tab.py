"""Effect Player of the SNES games and of the editions that share their scripts: spells, summons, weapons and commands as the cartridge plays them."""
from __future__ import annotations

import threading
import time

from PIL import Image, ImageTk

from ..gui_core.base import TabBase
from ..gui_stub import filedialog, tk, ttk
from .shows import LENDERS, MEMBER, MONSTER, STAGES, Shows

SIZE = 256, 224
SPEEDS = ("10 %", "25 %", "50 %", "100 %", "200 %")
BY = {"a member": MEMBER, "a monster": MONSTER}
LAYERS = ("1", "2", "3", "figures")
LAYER_NUMBERS = (0, 1, 2, 4)
EVERYTHING = "Everything"
CONSOLES = {"ff4-psx": "PlayStation", "ff5-psx": "PlayStation", "ff5-gba": "Advance", "ff6-psx": "PlayStation", "ff6-gba": "Advance"}


class ShowPage(TabBase):
    """``EDITION`` and ``_find(edition)`` -> loaded game or ``None`` come from the subclass."""
    LABEL = "Effect Player"
    WANTS_APP = True
    REFRESH_ON_OPEN = True
    EDITION = ""
    SIZE = SIZE                            # the canvas at first; pictures are enlarged by whole numbers
    LAYERS = LAYERS                        # what can be left out
    SAVED = "every second frame"

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.shows = self.reel = self.entry = None
        self.playing, self.moving, self.index = False, True, 0
        self._job = self._poll_job = self._typing = self._photo = self._drawn = self._saving = None
        self._entries, self._listed, self._loaded, self._marked = {}, 0, (None, None), 0.
        self._build()

    # ------------------------------------------------------------- window
    def _build(self):
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=6)
        left = ttk.Frame(body)
        self.group = tk.StringVar(value=EVERYTHING)
        self.group_box = ttk.Combobox(left, textvariable=self.group, values=[EVERYTHING], state="readonly")
        self.group_box.pack(fill="x")
        self.group_box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill="x", pady=(4, 0))
        entry.bind("<Return>", lambda _e: self._fill())
        entry.bind("<KeyRelease>", lambda _e: self._later())
        ttk.Label(left, text="Filter by name or number").pack(anchor="w")
        frame = ttk.Frame(left)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        self.tree.column("#0", width=270)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._chosen())
        self.number = ttk.Label(left, text="")
        self.number.pack(anchor="w")
        body.add(left, weight=1)

        middle = ttk.Frame(body)
        top = ttk.Frame(middle)
        top.pack(fill="x")
        self._choices(top)
        self.canvas = tk.Canvas(middle, bg="#222", highlightthickness=0, width=2 * self.SIZE[0], height=2 * self.SIZE[1])
        self.canvas.pack(fill="both", expand=True, pady=4)
        self.canvas.bind("<Configure>", lambda _e: self._draw(True))
        self.slider = ttk.Scale(middle, from_=0, to=1, command=self._slid)
        self.slider.pack(fill="x")
        row = ttk.Frame(middle)
        row.pack(fill="x", pady=(2, 0))
        self.button = ttk.Button(row, text="Play", width=7, command=self.toggle)
        self.button.pack(side="left")
        ttk.Button(row, text="◀", width=3, command=lambda: self._step(-1)).pack(side="left", padx=(6, 0))
        ttk.Button(row, text="▶", width=3, command=lambda: self._step(1)).pack(side="left")
        self.again = tk.BooleanVar(value=True)
        ttk.Checkbutton(row, text="Again and again", variable=self.again).pack(side="left", padx=8)
        ttk.Label(row, text="Speed").pack(side="left")
        self.speed = tk.StringVar(value="100 %")
        speed = ttk.Combobox(row, textvariable=self.speed, values=SPEEDS, state="readonly", width=6)
        speed.pack(side="left", padx=2)
        speed.bind("<<ComboboxSelected>>", lambda _e: self._set_clock())
        self.place = ttk.Label(row, text="", width=16, anchor="e")
        self.place.pack(side="right")
        row = ttk.Frame(middle)
        row.pack(fill="x", pady=(4, 0))
        ttk.Button(row, text="Save animation...", command=self.save).pack(side="right")
        ttk.Button(row, text="Save picture...", command=self.save_picture).pack(side="right", padx=4)
        self.layers = []
        if self.LAYERS:
            ttk.Label(row, text="Layers").pack(side="left")
        for name in self.LAYERS:
            var = tk.BooleanVar(value=True)
            ttk.Checkbutton(row, text=name, variable=var, command=lambda: self._draw(True)).pack(side="left", padx=2)
            self.layers.append(var)
        self._extras(row)
        self.note = ttk.Label(middle, text="", wraplength=600, justify="left")
        self.note.pack(fill="x", pady=(4, 0))
        self.note.bind("<Configure>", lambda e: self.note.config(wraplength=max(200, e.width - 8)))
        body.add(middle, weight=4)

        right = ttk.Frame(body)
        ttk.Label(right, text="What happens when").pack(anchor="w")
        frame = ttk.Frame(right)
        frame.pack(fill="both", expand=True)
        self.steps = ttk.Treeview(frame, columns=("who", "what"), show="tree headings", selectmode="browse")
        for column, text, width, stretch in (("#0", "frame", 58, False), ("who", "object", 52, False), ("what", "what", 300, True)):
            self.steps.heading(column, text=text)
            self.steps.column(column, width=width, stretch=stretch)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.steps.yview)
        self.steps.configure(yscrollcommand=scroll.set)
        self.steps.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.steps.bind("<Double-1>", lambda _e: self._to_step())
        body.add(right, weight=3)

    def _choices(self, top):
        """Who does it, against whom and where."""
        ttk.Label(top, text="Done by").pack(side="left")
        self.by = tk.StringVar(value="a member")
        self._choice(top, self.by, list(BY), 9)
        ttk.Label(top, text="Against").pack(side="left", padx=(8, 0))
        self.formation = tk.StringVar(value="0")
        self.formation_box = self._choice(top, self.formation, [], 19)
        ttk.Label(top, text="Background").pack(side="left", padx=(8, 0))
        self.ground = tk.StringVar()
        self.ground_box = self._choice(top, self.ground, [], 15)

    def _extras(self, row):
        """What else a page can be told, beside the buttons that save."""

    def _choice(self, parent, variable, values, width):
        box = ttk.Combobox(parent, textvariable=variable, values=values, state="readonly", width=width)
        box.pack(side="left", padx=3)
        box.bind("<<ComboboxSelected>>", lambda _e: self._open(self.entry))
        return box

    # ------------------------------------------------------------- what is loaded
    def _find(self, edition):
        raise NotImplementedError

    def _missing(self) -> str:
        return self.MISSING

    def on_data_change(self):
        game = self._find(self.EDITION)
        lender = LENDERS.get(self.EDITION)
        cartridge = self._find(lender) if lender else game
        if (game, cartridge) == self._loaded and game is not None:
            return
        self._loaded = game, cartridge
        self._close()
        self.shows = self.entry = None
        self._words = ""
        if game is None:
            self._words = self._missing()
        elif cartridge is None:
            self._words = (f"The {CONSOLES[self.EDITION]} version has the scripts of the SNES cartridge. Its own program is not run here: "
                           f"load the SNES cartridge as well, and its shows stand in, marked as borrowed.")
        else:
            try:
                self.shows = Shows(game, cartridge)
            except Exception as exc:       # a cartridge that somebody changed deeply
                self._words = f"The battle program of this cartridge is not the known one: {exc}"
        self.note.config(text=self._words)
        shows = self.shows
        self.group_box.configure(values=[EVERYTHING, *(shows.groups if shows else ())])
        if shows is None or self.group.get() not in (EVERYTHING, *shows.groups):
            self.group.set(EVERYTHING)
        formations = shows.formations if shows else []
        self.formation_box.configure(values=formations)
        self.formation.set(formations[0] if formations else "")
        grounds = list(shows.grounds) if shows else []
        self.ground_box.configure(values=grounds)
        self.ground.set(grounds[0] if grounds else "")
        self._fill()

    def _all_groups(self):
        return self.shows.groups

    def _later(self):
        if self._typing:
            self.after_cancel(self._typing)
        self._typing = self.after(250, self._fill)

    def _fill(self):
        self._typing = None
        self.tree.delete(*self.tree.get_children())
        self._entries = {}
        if self.shows is None:
            self.number.config(text="")
            return
        query, one, shown = self.query.get().strip().lower(), self.group.get(), 0
        groups = self._all_groups()
        for group, entries in groups.items():
            if one not in (EVERYTHING, group):
                continue
            hits = [e for e in entries if query in e.label.lower()]
            if not hits:
                continue
            shown += len(hits)
            parent = "" if one == group else self.tree.insert("", "end", text=f"{group} ({len(hits)})", open=bool(query))
            for entry in hits:
                self._entries[self.tree.insert(parent, "end", text=entry.label)] = entry
        self.number.config(text=f"{shown} of {sum(map(len, groups.values()))}")

    def goto(self, group, number):
        """Show something of another page."""
        if self.shows is None or group not in self._all_groups():
            return
        self.group.set(group)
        self.query.set("")
        self._fill()
        item = next((i for i, e in self._entries.items() if e.number == number), None)
        if item:
            self.tree.selection_set(item)
            self.tree.see(item)

    def _chosen(self):
        selected = self.tree.selection()
        entry = self._entries.get(selected[0]) if selected else None
        if entry is not None:
            self._open(entry)

    # ------------------------------------------------------------- playing
    def _close(self):
        self.playing = False
        for job in ("_job", "_poll_job"):
            if getattr(self, job):
                self.after_cancel(getattr(self, job))
                setattr(self, job, None)
        if self.reel is not None:
            self.reel.stop()
        self.reel, self._drawn, self.index, self._listed = None, None, 0, 0
        self.button.config(text="Play")
        self.canvas.delete("all")
        self.place.config(text="")
        self.steps.delete(*self.steps.get_children())

    def _open(self, entry):
        if entry is None or self.shows is None:
            return
        self._close()
        self.entry = entry
        self.reel = self._reel(entry).start()
        self.note.config(text=f"{entry.name or entry.label}: the battle is set up ...")
        self._poll()
        if self.moving:
            self._run()

    def _reel(self, entry):
        """The show of an entry as the choices above it want it."""
        return self.shows.play(entry, BY[self.by.get()], int(self.formation.get().split()[0]), self.shows.grounds[self.ground.get()])

    def _poll(self):
        """Take over what the bench has done since the last look."""
        self._poll_job = None
        reel = self.reel
        if reel is None or not self.winfo_exists():
            return
        done = reel.done                                   # before the lists are read: what comes later is taken next time
        for number, who, words in reel.steps[self._listed:]:
            self.steps.insert("", "end", iid=str(self._listed), text=str(number), values=("" if who is None else f"{who:04X}", words))
            self._listed += 1
        self._setting = True
        self.slider.configure(to=max(1, reel.count - 1))
        self._setting = False
        if self._drawn is None and reel.count:
            self._draw(True)
        self.note.config(text=self._describe(done))
        if not done:
            self._poll_job = self.after(80, self._poll)

    def _describe(self, done) -> str:
        reel, shows = self.reel, self.shows
        words = [f"{reel.entry.name or reel.entry.label}: "]
        if reel.error:
            return f"{words[0]}cannot be shown ({reel.error})."
        words.append(f"{reel.count} frames, {reel.seconds:.1f} s" + ("" if done else " so far") if reel.count or done else "the battle is set up ...")
        if reel.endless:
            words.append(", then it would go on without an end")
        words.append(f". Played by the program of the cartridge ({shows.cartridge.version})")
        if shows.borrowed:
            words.append(", borrowed for this version")
        if done and not reel.steps:
            words.append(". Drawn by routines alone, without a script")
        return "".join(words) + "."

    def toggle(self):
        if self.reel is None:
            return
        self.moving = not self.playing
        if self.playing:
            self._pause()
        else:
            if self.reel.done and self.index >= self.reel.count - 1:
                self.index = 0
            self._run()

    def _pause(self):
        self.playing = False
        self.button.config(text="Play")

    def _run(self):
        self.playing = True
        self.button.config(text="Pause")
        self._set_clock()
        if self._job is None:
            self._tick()

    def _set_clock(self):
        self._clock, self._from = time.perf_counter(), self.index

    def _tick(self):
        self._job = None
        reel = self.reel
        if not self.playing or reel is None or not self.winfo_exists():
            return
        due = self._from + int((time.perf_counter() - self._clock) * reel.rate * int(self.speed.get().split()[0]) / 100)
        if due >= reel.count:
            if not reel.done:                              # the clock waits for the bench
                self.index = max(0, reel.count - 1)
                self._set_clock()
            elif reel.count < 2 or not self.again.get():
                self.index = max(0, reel.count - 1)
                self._draw()
                self._pause()
                return
            else:
                self.index = 0
                self._set_clock()
        else:
            self.index = due
        self._draw()
        self._job = self.after(8, self._tick)

    def _step(self, by):
        if self.reel is not None and self.reel.count:
            self._pause()
            self.moving = False
            self.index = (self.index + by) % self.reel.count
            self._draw()

    def _slid(self, value):
        index = int(float(value))
        if self.reel is None or getattr(self, "_setting", False) or index == self.index or not self.reel.count:
            return
        self.index = min(index, self.reel.count - 1)
        self._set_clock()
        self._draw()

    def _to_step(self):
        selected = self.steps.selection()
        if selected and self.reel is not None:
            self._pause()
            self.moving = False
            self.index = min(self.reel.count - 1, self.reel.steps[int(selected[0])][0])
            self._draw()

    def _without(self):
        return tuple(n for n, var in zip(LAYER_NUMBERS, self.layers) if not var.get())

    def _draw(self, anew=False):
        reel = self.reel
        if reel is None or self.index >= reel.count or not anew and self._drawn == self.index:
            return
        self._drawn = self.index
        image = reel.frame(self.index, self._without())
        w, h = image.size
        wide, high = max(self.canvas.winfo_width(), w), max(self.canvas.winfo_height(), h)
        zoom = max(1, min(wide // w, high // h))
        if zoom > 1:
            image = image.resize((w * zoom, h * zoom), Image.NEAREST)
        if self._photo is None or (self._photo.width(), self._photo.height()) != image.size or not self.canvas.find_all():
            self._photo = ImageTk.PhotoImage(image)
            self.canvas.delete("all")
            self.canvas.create_image(wide // 2, high // 2, image=self._photo)
        else:                                              # the same picture, painted over: much quicker than a new one
            self._photo.paste(image)
            if anew:
                self.canvas.coords("all", wide // 2, high // 2)
        self._setting = True
        self.slider.set(self.index)
        self._setting = False
        self.place.config(text=f"frame {self.index} of {reel.count - 1}")
        now = time.perf_counter()
        if anew or not self.playing or now - self._marked > .1:      # the list costs more than the picture
            self._marked = now
            self._mark()

    def _mark(self):
        """Select the last step that ran up to this frame."""
        steps, low, high = self.reel.steps, 0, self._listed
        while low < high:
            half = (low + high) // 2
            if steps[half][0] <= self.index:
                low = half + 1
            else:
                high = half
        if low and self.steps.selection() != (str(low - 1),):
            self.steps.selection_set(str(low - 1))
            self.steps.see(str(low - 1))

    # ------------------------------------------------------------- saving
    def _file(self, more=""):
        name = "".join(c if c.isalnum() else "_" for c in f"{self.entry.group} {self.entry.label}").strip("_").lower()
        while "__" in name:
            name = name.replace("__", "_")
        return name + more

    def save_picture(self):
        if self.reel is None or self.index >= self.reel.count:
            return
        index = self.index
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=self._file(f"_{index}.png"))
        if path:
            self.reel.frame(index, self._without()).save(path)
            self.note.config(text=f"Saved {path}")

    def save(self):
        """The whole show as an animated PNG or GIF in the size of the game."""
        reel = self.reel
        if reel is None or not reel.count or self._saving is not None:
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=self._file(".png"),
                                            filetypes=[("Animated PNG", "*.png"), ("GIF", "*.gif")])
        if not path:
            return
        self._pause()
        self.moving = False
        without, state = self._without(), {"done": 0, "end": None}

        def work():
            try:
                reel.wait()
                n = reel.save(path, without=without, log=lambda done, _all: state.update(done=done))
                state["end"] = f"Saved {n} pictures, {self.SAVED}: {path}"
            except (OSError, ValueError) as exc:
                state["end"] = f"Not saved: {exc}"
        self._saving = threading.Thread(target=work, daemon=True)
        self._saving.start()

        def poll():
            if state["end"] is None:
                self.note.config(text=f"Saving: {state['done']} of {reel.count} frames")
                self.after(150, poll)
                return
            self._saving = None
            self.note.config(text=state["end"])
        poll()

    # ------------------------------------------------------------- the page goes
    def on_hide(self):
        if self.playing:
            self._pause()

    def destroy(self):
        self._close()
        super().destroy()


assert set(CONSOLES) == set(LENDERS) and set(LENDERS.values()) <= set(STAGES)
