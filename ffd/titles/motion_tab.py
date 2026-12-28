"""Animation page for games whose figures are polygons: every figure plays its motions, turns and can be saved.

A game's own page names its edition, its groups and what lists its figures (``actors.Actor``)."""
from __future__ import annotations

import time

from PIL import Image, ImageTk

from ..gui_core.base import TabBase
from ..gui_stub import filedialog, tk, ttk
from .actors import TURN

SPEEDS = ("25 %", "50 %", "100 %", "200 %")
SIZES = ("256", "384", "512", "768")
MOST_BYTES = 160 << 20                     # frames kept of the motion on show


class MotionTab(TabBase):
    LABEL = "Animation"
    WANTS_APP = True
    REFRESH_ON_OPEN = True
    EDITION = ""                           # the key of the edition
    MISSING = ""                           # what to load when it is not there
    GROUPS = ()                            # names of the groups of figures

    def game_of(self, data):
        """The game among the loaded sources, or None."""
        raise NotImplementedError

    def actors(self, game, group):
        """(key, name, actor) of every figure of a group."""
        raise NotImplementedError

    def __init__(self, parent, app):
        super().__init__(parent, app)
        self.game = self.actor = self.entry = None
        self.playing, self.index, self.count = False, 0, 0
        self._job = self._typing = self._photo = self._fit = self._from = None
        self._entries, self._frames, self._due, self._lists, self._tilt = {}, {}, 0., {}, 0
        self._build()

    # ------------------------------------------------------------- window
    def _build(self):
        body = ttk.Panedwindow(self, orient="horizontal")
        body.pack(fill="both", expand=True, padx=8, pady=6)
        left = ttk.Frame(body)
        self.group = tk.StringVar(value=self.GROUPS[0])
        box = ttk.Combobox(left, textvariable=self.group, values=self.GROUPS, state="readonly")
        box.pack(fill="x")
        box.bind("<<ComboboxSelected>>", lambda _e: self._fill())
        self.query = tk.StringVar()
        entry = ttk.Entry(left, textvariable=self.query)
        entry.pack(fill="x", pady=(4, 0))
        entry.bind("<Return>", lambda _e: self._fill())
        entry.bind("<KeyRelease>", lambda _e: self._later())
        ttk.Label(left, text="Filter by name, field or number").pack(anchor="w")
        frame = ttk.Frame(left)
        frame.pack(fill="both", expand=True)
        self.tree = ttk.Treeview(frame, show="tree", selectmode="browse")
        self.tree.column("#0", width=280)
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
        ttk.Label(top, text="Motion").pack(side="left")
        self.motion = tk.StringVar()
        self.motion_box = ttk.Combobox(top, textvariable=self.motion, state="readonly", width=18)
        self.motion_box.pack(side="left", padx=4)
        self.motion_box.bind("<<ComboboxSelected>>", lambda _e: self._restart())
        ttk.Button(top, text="◀", width=3, command=lambda: self._other(-1)).pack(side="left")
        ttk.Button(top, text="▶", width=3, command=lambda: self._other(1)).pack(side="left")
        ttk.Label(top, text="Size").pack(side="left", padx=(10, 2))
        self.size = tk.StringVar(value="384")
        size = ttk.Combobox(top, textvariable=self.size, values=SIZES, state="readonly", width=5)
        size.pack(side="left")
        size.bind("<<ComboboxSelected>>", lambda _e: self._restart(keep=True))
        ttk.Label(top, text="Turn").pack(side="left", padx=(10, 2))
        self.turn = tk.IntVar(value=TURN)
        self.turn_scale = ttk.Scale(top, from_=0, to=359, length=140, command=lambda v: self._turned(float(v)))
        self.turn_scale.set(TURN)
        self.turn_scale.pack(side="left")
        self.turn_note = ttk.Label(top, text=f"{TURN}°", width=5)
        self.turn_note.pack(side="left")
        self.canvas = tk.Canvas(middle, bg="#3a3c46", highlightthickness=0)
        self.canvas.pack(fill="both", expand=True, pady=4)
        self.canvas.bind("<Configure>", lambda _e: self._draw())
        self.canvas.bind("<Button-1>", lambda e: setattr(self, "_from", (e.x, self.turn.get(), e.y, self._tilt)))
        self.canvas.bind("<B1-Motion>", self._dragged)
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
        ttk.Combobox(row, textvariable=self.speed, values=SPEEDS, state="readonly", width=6).pack(side="left", padx=2)
        ttk.Button(row, text="Save animation...", command=self.save).pack(side="right")
        ttk.Button(row, text="Save picture...", command=self.save_picture).pack(side="right", padx=4)
        self.note = ttk.Label(middle, text="", justify="left")
        self.note.pack(fill="x", pady=(4, 0))
        self.note.bind("<Configure>", lambda e: self.note.config(wraplength=max(200, e.width - 8)))
        body.add(middle, weight=4)

    # ------------------------------------------------------------- lists
    def on_data_change(self):
        game = self.game_of(self.data)
        if game is self.game and game is not None:
            return
        self.stop()
        self.game, self.actor, self.entry, self._photo, self._frames, self.count = game, None, None, None, {}, 0
        self.canvas.delete("all")
        self._lists = {}
        self.note.config(text="" if game else self.MISSING)
        self._fill()

    def _listed(self, group):
        """The figures of a group, listed when it is first looked at."""
        if self.game is None:
            return []
        if group not in self._lists:
            self._lists[group] = list(self.actors(self.game, group))
        return self._lists[group]

    def _later(self):
        if self._typing:
            self.after_cancel(self._typing)
        self._typing = self.after(300, self._fill)

    def _fill(self):
        self._typing = None
        words = self.query.get().lower().split()
        self.tree.delete(*self.tree.get_children())
        self._entries = {}
        for key, name, actor in self._listed(self.group.get()):
            if all(w in f"{name} {key}".lower() for w in words):
                self._entries[key] = (name, actor)
                self.tree.insert("", "end", iid=key, text=name)
        self.number.config(text=f"{len(self._entries)} figures" if self.game else "")
        if self._entries and self.entry not in self._entries:
            self.tree.selection_set(next(iter(self._entries)))

    def show(self, key, motion=None):
        """Open a figure, for jumps from other pages and for tests."""
        group = next((g for g in self.GROUPS if any(k == key for k, _n, _a in self._listed(g))), None)
        if group is None:
            return
        self.group.set(group)
        self.query.set("")
        self.entry = key
        self._fill()
        self.entry = None
        self.tree.selection_set(key)
        self.tree.see(key)
        self._chosen()
        if motion is not None and str(motion) in {m.split()[0] for m in self.motion_box["values"]}:
            self.motion.set(next(m for m in self.motion_box["values"] if m.split()[0] == str(motion)))
            self._restart()

    def _chosen(self):
        chosen = self.tree.selection()
        if not chosen or chosen[0] == self.entry or chosen[0] not in self._entries:
            return
        self.entry = chosen[0]
        _name, self.actor = self._entries[self.entry]
        self._tilt = self.actor.tilt
        names = [f"{i}  ({n} frame{'s' * (n != 1)})" for i, n in enumerate(self.actor.motions()) if n]
        self.motion_box.configure(values=names)
        first = next((m for m in names if m.split()[0] == str(self.actor.first)), names[0] if names else "")
        self.motion.set(first)
        self._restart()

    def _other(self, way):
        names = list(self.motion_box["values"])
        if names:
            self.motion.set(names[((names.index(self.motion.get()) if self.motion.get() in names else 0) + way) % len(names)])
            self._restart()

    # ------------------------------------------------------------ frames
    def _restart(self, keep=False):
        """Another motion, size or angle: forget the drawn frames."""
        self._frames, self._fit = {}, None
        number = self.motion.get().split()
        self.count = self.actor.motions()[int(number[0])] if self.actor and number else 0
        self.index = min(self.index, max(0, self.count - 1)) if keep else 0
        self.slider.configure(to=max(1, self.count - 1))
        if self.actor:
            name = self._entries.get(self.entry, ("",))[0]
            self.note.config(text=f"{name}: motion {number[0]}, {self.count} frames, {self.count / self.actor.rate:.1f} s at {self.actor.rate} frames a second. Drag the picture sideways to turn the figure, up or down to look from below or above. "
                                  "The first round paints the frames and may be slower." if number else f"{name} has no motion of its own.")
        self._draw()

    def _frame(self, i) -> Image.Image:
        if i not in self._frames:
            size, motion, angle = int(self.size.get()), int(self.motion.get().split()[0]), self.turn.get()
            if self._fit is None:
                self._fit = self.actor.fit(motion, angle, size, tilt=self._tilt)
            if (len(self._frames) + 1) * size * size * 4 > MOST_BYTES:
                self._frames.pop(next(iter(self._frames)))
            self._frames[i] = self.actor.draw(motion, i, angle, size, self._fit, self._tilt)
        return self._frames[i]

    def _draw(self):
        if not self.count:
            self.canvas.delete("all")
            return
        self._photo = ImageTk.PhotoImage(self._frame(self.index), master=self.canvas)
        self.canvas.delete("all")
        self.canvas.create_image(self.canvas.winfo_width() // 2, self.canvas.winfo_height() // 2, image=self._photo)
        self._sliding = True
        self.slider.set(self.index)
        self._sliding = False
        self.canvas.create_text(8, 8, anchor="nw", fill="#ddd", text=f"frame {self.index + 1} of {self.count}")

    # ----------------------------------------------------------- playing
    def toggle(self):
        self.stop() if self.playing else self.start()

    def start(self):
        if self.count > 1:
            if self.index >= self.count - 1:
                self.index = 0
            self.playing, self._due = True, time.monotonic()
            self.button.config(text="Stop")
            self._tick()

    def stop(self):
        self.playing = False
        if self._job:
            self.after_cancel(self._job)
            self._job = None
        self.button.config(text="Play")

    def _tick(self):
        self._job = None
        if not self.playing or not self.count:
            return self.stop()
        self._draw()
        wait = 1 / (self.actor.rate * int(self.speed.get().split()[0]) / 100)
        self._due = max(self._due + wait, time.monotonic() - wait)       # a slow first round does not race afterwards
        if self.index >= self.count - 1 and not self.again.get():
            return self.stop()
        self.index = (self.index + 1) % self.count
        self._job = self.after(max(1, int((self._due - time.monotonic()) * 1000)), self._tick)

    def _step(self, way):
        self.stop()
        if self.count:
            self.index = (self.index + way) % self.count
            self._draw()

    def _slid(self, value):
        if not getattr(self, "_sliding", False) and self.count:
            self.stop()
            self.index = min(self.count - 1, max(0, round(float(value))))
            self._draw()

    def _turned(self, value):
        angle = int(value) % 360
        if angle != self.turn.get():
            self.turn.set(angle)
            self.turn_note.config(text=f"{angle}°")
            self._restart(keep=True)

    def _dragged(self, event):
        if self._from:
            tilt = max(-90, min(90, round(self._from[3] + (event.y - self._from[2]) / 2)))
            if tilt != self._tilt:
                self._tilt = tilt
                self._restart(keep=True)
            self.turn_scale.set((self._from[1] - (event.x - self._from[0]) / 2) % 360)

    def destroy(self):
        self.stop()
        super().destroy()

    # ------------------------------------------------------------ saving
    def _name(self):
        return f"{self.entry}_motion{self.motion.get().split()[0]}"

    def save_picture(self):
        if self.count:
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=f"{self._name()}_{self.index:02d}.png", filetypes=[("PNG", "*.png")])
            if path:
                self._frame(self.index).save(path)

    def save(self):
        if self.count:
            path = filedialog.asksaveasfilename(parent=self, defaultextension=".png", initialfile=f"{self._name()}.png", filetypes=[("Animated PNG", "*.png")])
            if path:
                self.write(path)

    def write(self, path):
        """The whole motion as an animated PNG with a clear ground."""
        frames = [self._frame(i) for i in range(self.count)]
        frames[0].save(path, save_all=True, append_images=frames[1:], duration=round(1000 / self.actor.rate), loop=0, disposal=1, blend=0)
        self.note.config(text=f"Saved {self.count} frames.")
