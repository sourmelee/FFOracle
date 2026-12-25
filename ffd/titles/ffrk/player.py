"""Animation page of Record Keeper: heroes, bosses, enemies, abilities, theatre, grounds and menus, played from the game's own files."""
from __future__ import annotations

import threading
import time

from PIL import Image, ImageTk

from ...gui_core.base import TabBase
from ...gui_stub import filedialog, tk, ttk
from .data import KEY, KINDS, MENUS, game_of
from .playback import Playback

MISSING = "Load the data folder of Final Fantasy Record Keeper in Project > Sources."
GROUNDS = {"dark": (.13, .13, .13), "grey": (.5, .5, .5), "white": (1, 1, 1), "black": (0, 0, 0)}
#: how many frames of the game are skipped for one that is drawn
STEPS = {"every frame": 1, "every 2nd frame": 2, "every 4th frame": 4}


class PlayerTab(TabBase):
    LABEL = "Animation"
    WANTS_APP = True
    REFRESH_ON_OPEN = True
    EDITION = KEY

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.game = self.play = self.show = None
        self.playing, self.index, self._job, self._photo, self._shown = False, 0, None, None, None
        self.moving = True                                  # what is chosen next plays by itself, until the user stops it
        self._entries, self._cues, self._saving = {}, [], None
        self._build()

    # ------------------------------------------------------------- window
    def _build(self):
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=6)
        left = ttk.Frame(body)
        self.kind = tk.StringVar(value="Heroes")
        box = ttk.Combobox(left, textvariable=self.kind, values=[*KINDS, MENUS], state="readonly")
        box.pack(fill="x")
        box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill="x", pady=(4, 0))
        entry.bind("<Return>", lambda _e: self._fill())
        entry.bind("<KeyRelease>", lambda _e: self._later())
        ttk.Label(left, text="Filter by name or number").pack(anchor="w")
        frame = ttk.Frame(left)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        self.tree.column("#0", width=280)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=scroll.set)
        self.tree.pack(side="left", fill="both", expand=True)
        scroll.pack(side="left", fill="y")
        self.tree.bind("<<TreeviewSelect>>", lambda _e: self._chosen())
        self.count = ttk.Label(left, text="")
        self.count.pack(anchor="w")
        body.add(left, weight=1)

        middle = ttk.Frame(body)
        top = ttk.Frame(middle)
        top.pack(fill="x")
        ttk.Label(top, text="Move or part").pack(side="left")
        self.tag = tk.StringVar()
        self.tag_box = ttk.Combobox(top, textvariable=self.tag, state="readonly", width=20)
        self.tag_box.pack(side="left", padx=4)
        self.tag_box.bind("<<ComboboxSelected>>", lambda _e: self._open(self.show, self.tag.get()))
        ttk.Label(top, text="Size").pack(side="left", padx=(8, 2))
        self.zoom = tk.StringVar(value="2x")
        zoom = ttk.Combobox(top, textvariable=self.zoom, values=[f"{i}x" for i in range(1, 7)], state="readonly", width=4)
        zoom.pack(side="left")
        zoom.bind("<<ComboboxSelected>>", lambda _e: self._draw(True))
        ttk.Label(top, text="Ground").pack(side="left", padx=(8, 2))
        self.ground = tk.StringVar(value="dark")
        ground = ttk.Combobox(top, textvariable=self.ground, values=list(GROUNDS), state="readonly", width=7)
        ground.pack(side="left")
        ground.bind("<<ComboboxSelected>>", lambda _e: self._open(self.show, self.tag.get(), keep=True))
        self.shadow = tk.BooleanVar(value=True)
        ttk.Checkbutton(top, text="Shadow", variable=self.shadow, command=lambda: self._open(self.show, self.tag.get(), keep=True)).pack(side="left", padx=8)
        area = ttk.Frame(middle)
        area.pack(fill="both", expand=True, pady=4)
        self.canvas = tk.Canvas(area, bg="#222", highlightthickness=0)
        across, down = ttk.Scrollbar(area, orient="horizontal", command=self.canvas.xview), ttk.Scrollbar(area, orient="vertical", command=self.canvas.yview)
        self.canvas.configure(xscrollcommand=across.set, yscrollcommand=down.set)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        down.grid(row=0, column=1, sticky="ns")
        across.grid(row=1, column=0, sticky="ew")
        area.columnconfigure(0, weight=1)
        area.rowconfigure(0, weight=1)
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
        ttk.Combobox(row, textvariable=self.speed, values=("25 %", "50 %", "100 %", "200 %"), state="readonly", width=6).pack(side="left", padx=2)
        self.every = tk.StringVar(value="every 2nd frame")
        every = ttk.Combobox(row, textvariable=self.every, values=list(STEPS), state="readonly", width=15)
        every.pack(side="left", padx=(8, 0))
        every.bind("<<ComboboxSelected>>", lambda _e: self._open(self.show, self.tag.get()))
        row = ttk.Frame(middle)
        row.pack(fill="x", pady=(4, 0))
        self.save_button = ttk.Button(row, text="Save animation...", command=self.save)
        self.save_button.pack(side="right", anchor="n")
        ttk.Button(row, text="Save picture...", command=self.save_picture).pack(side="right", anchor="n", padx=4)
        self.note = ttk.Label(row, text="", wraplength=460, justify="left")
        self.note.pack(side="left", anchor="nw")
        row.bind("<Configure>", lambda e: self.note.config(wraplength=max(200, e.width - 290)))
        body.add(middle, weight=5)

        right = ttk.Frame(body)
        ttk.Label(right, text="What happens when").pack(anchor="w")
        self.cues = ttk.Treeview(right, columns=("what",), show="tree headings", selectmode="browse")
        self.cues.heading("#0", text="frame")
        self.cues.heading("what", text="what")
        self.cues.column("#0", width=70, stretch=False)
        self.cues.column("what", width=230)
        self.cues.pack(fill="both", expand=True)
        self.cues.bind("<Double-1>", lambda _e: self._to_cue())
        body.add(right, weight=2)

    # ------------------------------------------------------------- lists
    def on_data_change(self):
        game = game_of(self.data)
        if game is self.game and game is not None:
            return
        self._close()
        self.game = game
        self.note.config(text="" if game else MISSING)
        self._fill()

    def _later(self):
        if getattr(self, "_typing", None):
            self.after_cancel(self._typing)
        self._typing = self.after(250, self._fill)

    def _fill(self):
        self._typing = None
        self.tree.delete(*self.tree.get_children())
        self._entries = {}
        if self.game is None:
            self.count.config(text="")
            return
        kind, query = self.kind.get(), self.query.get().strip().lower()
        shown = 0
        for number, files in self.game.shows(kind).items():
            label = self.game.label(kind, number)
            if query and query not in label.lower():
                continue
            shown += 1
            if len(files) == 1:
                self._entries[self.tree.insert("", "end", text=label)] = files[0]
                continue
            parent = self.tree.insert("", "end", text=label)
            first = next((s for s in files if s.part in ("base", "launch", "hit", "cut_01", "map")), files[0])
            self._entries[parent] = first
            parts = [show.part for show in files]
            for show in files:
                twice = f"  ({show.file.split('/')[2]})" if parts.count(show.part) > 1 else ""
                self._entries[self.tree.insert(parent, "end", text=(show.part or "figure") + twice)] = show
        self.count.config(text=f"{shown} of {len(self.game.shows(kind))}")

    def goto(self, kind, number):
        """Show something of another page."""
        self.kind.set(kind)
        self.query.set(str(number))
        self._fill()
        first = next(iter(self.tree.get_children()), None)
        if first:
            self.tree.selection_set(first)

    def _chosen(self):
        selected = self.tree.selection()
        show = self._entries.get(selected[0]) if selected else None
        if show is not None:
            self._open(show)

    # ------------------------------------------------------------- playing
    def _close(self):
        self.playing = False
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self.play is not None:
            self.play.stop()
        self.play, self._shown = None, None
        self.button.config(text="Play")
        self.canvas.delete("all")

    def _open(self, show, tag="", keep=False):
        if show is None or self.game is None:
            return
        at = self.index if keep else 0
        self._close()
        self.show = show
        try:
            self.play = Playback(self.game, show, tag, 1 if show.figure else STEPS[self.every.get()], GROUNDS[self.ground.get()], self.shadow.get())
            self.game.store.forget()
        except (KeyError, ValueError, IndexError, StopIteration, OSError) as exc:
            self.note.config(text=f"This file cannot be shown: {type(exc).__name__}: {exc}")
            return
        play = self.play
        self.tag_box.configure(values=list(play.tags))
        self.tag.set(play.tag)
        self.again.set(True)
        self.slider.configure(to=max(1, play.count - 1))
        self.index = min(at, play.count - 1)
        name = self.game.show_name(show.kind, show.number) if show.kind != MENUS else ""
        self.note.config(text=f"{name + ': ' if name else ''}{show.file}, {f'{play.count} pictures, {play.seconds:.1f} s at {play.fps:g} a second' if play.count > 1 else 'one picture'}, {play.size[0]} x {play.size[1]} dots")
        self.cues.delete(*self.cues.get_children())
        try:
            self._cues = play.cues()
        except (KeyError, ValueError):
            self._cues = []
        for i, (frame, words) in enumerate(self._cues):
            self.cues.insert("", "end", iid=str(i), text=f"{frame:g}", values=(words,))
        self._draw(True)
        if play.count > 1:
            play.seek(self.index)
            play.start()
            if self.moving:
                self._run()

    def toggle(self):
        if self.play is None or self.play.count < 2:
            return
        self.moving = not self.playing
        if self.playing:
            self._pause()
        else:
            if self.index >= self.play.count - 1:
                self.index = 0
            self._run()

    def _pause(self):
        self.playing = False
        self.button.config(text="Play")

    def _run(self):
        self.playing = True
        self.button.config(text="Pause")
        self._clock, self._from = time.perf_counter(), self.index
        self._tick()

    def _tick(self):
        self._job = None
        play = self.play
        if not self.playing or play is None or not self.winfo_exists():
            return
        rate = play.fps * int(self.speed.get().split()[0]) / 100
        due = self._from + int((time.perf_counter() - self._clock) * rate)
        if due >= play.count:
            if not self.again.get():
                self.index = play.count - 1
                self._draw()
                self._pause()
                return
            due %= play.count
        step = (due - self.index) % play.count
        if step:
            nearest = next((i for i in ((self.index + k) % play.count for k in range(step, 0, -1)) if play.frame(i, wait=False) is not None), None)
            if nearest is None or nearest != due:          # not drawn yet: the clock waits for the pictures
                self._clock, self._from = time.perf_counter(), self.index if nearest is None else nearest
            if nearest is not None:
                self.index = nearest
                self._draw()
            play.seek(self.index)
            if play.error:
                self.note.config(text=f"This file cannot be shown: {play.error}")
                self._pause()
                return
        self._job = self.after(12, self._tick)

    def _step(self, by):
        if self.play is not None:
            self._pause()
            self.moving = False
            self.index = (self.index + by) % self.play.count
            self.play.seek(self.index)
            self._draw()

    def _slid(self, value):
        index = int(float(value))
        if self.play is None or index == self.index or getattr(self, "_setting", False):
            return
        self.index = min(index, self.play.count - 1)
        self.play.seek(self.index)
        self._clock, self._from = time.perf_counter(), self.index
        self._draw()

    def _to_cue(self):
        selected = self.cues.selection()
        if selected and self.play is not None:
            self._pause()
            self.index = max(0, min(self.play.count - 1, round((self._cues[int(selected[0])][0] - self.play.first) / self.play.every)))
            self.play.seek(self.index)
            self._draw()

    def _draw(self, anew=False):
        play = self.play
        if play is None:
            return
        zoom = int(self.zoom.get()[:-1])
        if not anew and self._shown == (self.index, zoom):
            return
        try:
            image = play.frame(self.index)
        except (KeyError, ValueError, IndexError, OSError) as exc:
            self.note.config(text=f"This file cannot be shown: {type(exc).__name__}: {exc}")
            return
        self._shown = (self.index, zoom)
        image = image.convert("RGB")
        self._photo = ImageTk.PhotoImage(image.resize((image.width * zoom, image.height * zoom), Image.NEAREST) if zoom > 1 else image)
        wide, high = max(self.canvas.winfo_width(), self._photo.width()), max(self.canvas.winfo_height(), self._photo.height())
        self.canvas.delete("all")
        self.canvas.create_image(wide // 2, high // 2, image=self._photo)
        if self.canvas.cget("scrollregion") != f"0 0 {wide} {high}":
            self.canvas.configure(scrollregion=(0, 0, wide, high))
            self.canvas.xview_moveto((1 - self.canvas.winfo_width() / wide) / 2)        # the middle first
            self.canvas.yview_moveto((1 - self.canvas.winfo_height() / high) / 2)
        self._setting = True
        self.slider.set(self.index)
        self._setting = False
        now = play.number(self.index)
        last = next((i for i in range(len(self._cues) - 1, -1, -1) if self._cues[i][0] <= now), None)
        if last is not None and self.cues.exists(str(last)) and self.cues.selection() != (str(last),):
            self.cues.selection_set(str(last))
            self.cues.see(str(last))

    # ------------------------------------------------------------- saving
    def _name(self):
        return "_".join(str(p) for p in (self.show.kind.lower().replace(" ", "_"), self.show.number, self.show.part, self.play.tag) if str(p))

    def save_picture(self):
        if self.play is None:
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=f"{self._name()}_{self.play.number(self.index)}.png")
        if path:
            zoom, image = int(self.zoom.get()[:-1]), self.play.render(self.index, None)
            image.resize((image.width * zoom, image.height * zoom), Image.NEAREST).save(path)
            self.note.config(text=f"Saved {path}")

    def save(self):
        """The part that is shown, as an animated PNG with a clear ground."""
        if self.play is None or self._saving is not None:
            return
        path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=self._name() + ".png")
        if not path:
            return
        self._pause()
        play, zoom, state = self.play, int(self.zoom.get()[:-1]), {"done": 0, "all": self.play.count, "end": None}

        def work():
            try:
                n = play.save(path, zoom, log=lambda done, _all: state.update(done=done))
                state["end"] = f"Saved {n} pictures as an animated PNG: {path}"
            except (OSError, ValueError, KeyError) as exc:
                state["end"] = f"Not saved: {exc}"
        self._saving = threading.Thread(target=work, daemon=True)
        self._saving.start()

        def poll():
            if state["end"] is None:
                self.note.config(text=f"Saving: {state['done']} of {state['all']} pictures")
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
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        if self.play is not None:
            self.play.stop()
        super().destroy()
