"""Effect Player of the six Pixel Remasters: spells, weapons, items, conditions, scenes and what lies on maps, played from the game's own files."""
from __future__ import annotations

from ...effects.show_tab import ShowPage
from ...gui_stub import tk, ttk
from . import TITLES
from .data import game_of
from .effects import DARK, NOBODY, SIZE, PixelShows


class EffectPage(ShowPage):
    """``EDITION`` and ``NUMBER`` come from the game's own class."""
    SIZE = SIZE
    LAYERS = ()
    SAVED = "every one"
    NUMBER = 1

    def _find(self, edition):
        return game_of(self.data, edition)

    def _missing(self):
        return f"Choose the Steam folder of {TITLES[self.NUMBER]} (Pixel Remaster) in Project > Sources."

    def _choices(self, top):
        self.target, self.actor, self.ground = (tk.StringVar() for _ in range(3))
        self.boxes = []
        for text, variable, width in (("Target", self.target, 26), ("Done by", self.actor, 22), ("Ground", self.ground, 14)):
            ttk.Label(top, text=text).pack(side="left", padx=(8 if self.boxes else 0, 0))
            self.boxes.append(self._choice(top, variable, [], width))

    def _build(self):
        super()._build()
        self.canvas.configure(width=self.SIZE[0], height=self.SIZE[1])
        self.steps.configure(displaycolumns=("what",))

    def on_data_change(self):
        game = self._find(self.EDITION)
        if game is self._loaded[0] and game is not None:
            return
        self._loaded = game, game
        self._close()
        self.shows, self.entry = PixelShows(game) if game is not None else None, None
        self.note.config(text="" if game is not None else self._missing())
        groups = self.shows.groups if self.shows else {}
        self.group_box.configure(values=["Everything", *groups])
        if self.group.get() not in groups:
            self.group.set("Everything")
        lists = [[NOBODY, *self.shows.monsters], [NOBODY, *self.shows.members], [DARK, *self.shows.grounds]] if self.shows else [[], [], []]
        for box, variable, values in zip(self.boxes, (self.target, self.actor, self.ground), lists):
            box.configure(values=values)
            variable.set(values[min(1, len(values) - 1)] if values else "")
        self._fill()

    def _reel(self, entry):
        return self.shows.play(entry, self.target.get(), self.actor.get(), self.ground.get())

    def _describe(self, done) -> str:
        reel = self.reel
        name = reel.entry.name or reel.entry.label
        if reel.error:
            return f"{name}: cannot be shown ({reel.error})."
        if not reel.count:
            return f"{name}: read and set up ..."
        what = reel.entry.show
        told = [f"{name} ({what.effect}): {reel.count} pictures, {reel.seconds:.1f} s" + ("" if done else " so far, painted while you watch") + (", and it goes on and on" if reel.endless else "") + "."]
        if what.users:
            told.append(what.users.capitalize() + ".")
        told.append("Settings, pictures and colours are the game's; how a particle flies follows the engine's description, and chance is ours. Poses, walks and numbers of the figures are told at the right, not shown.")
        return " ".join(told)
