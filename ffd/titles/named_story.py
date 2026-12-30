"""The list *Story* of the Maps page for games that keep their story in many marks and not in one number (Final Fantasy I to VI).

A game takes ``NamedStory`` in and says which list of checkpoints is its own (``STORY``), what the reader of the scripts needs (``story_source``) and
what a map shows with given marks (``story_look``). The checkpoints and their marks come from FFSentinel's ``tools/story.py``; a saved game gives its
own marks. Nothing here needs Tk.
"""
from __future__ import annotations

from functools import cached_property
from pathlib import Path
from typing import List

from .ffsentinel import tool

ANY = "at any time"                        # everybody who ever stands there, as the map itself lists them


class NamedStory:
    STORY = ""
    story_stays = True                     # the page keeps the chosen point when another map is opened

    def story_source(self):
        """What the reader in ``tools/story.py`` works on."""
        return self.rom

    @cached_property
    def story(self):
        return tool("story").GAMES[self.STORY](self.story_source())

    @cached_property
    def _saved(self) -> list:
        """[(name, marks)] of the saved games that were opened."""
        return []

    def story_marks(self, state):
        """The marks of a point of the list: a checkpoint's key or a saved game."""
        return self._saved[state[1]][1] if isinstance(state, tuple) else self.story.state(state)

    def story_look(self, number: int, marks):
        """What a map shows with these marks, for telling whether anything is another than at the point before."""
        raise NotImplementedError

    def map_states(self, number: int) -> List[tuple]:
        """(point, label), the map as it is listed first; a point at which the map is as at the one before says so."""
        points, before = [(None, ANY)], None
        for key, name in self.story.points:
            now = self.story_look(number, self.story.state(key))
            points.append((key, name + (", looks as before" if now == before else "")))
            before = now
        return points + [(("saved", i), f"saved: {name}") for i, (name, _marks) in enumerate(self._saved)]

    def add_saved(self, path) -> List[tuple]:
        """Takes the games of a battery file or memory card in; their points of the list. ``ValueError`` when it holds none of this game."""
        path = Path(path)
        found = self.story.saves(path.read_bytes())
        if not found:
            raise ValueError(f"{path.name} holds no saved game of this version.")
        first = len(self._saved)
        names = dict(self.story.points)
        self._saved += [(f"{path.stem}, {name}, near \"{names[self.story.nearest(marks)]}\"", marks) for name, marks in found]
        return [("saved", i) for i in range(first, len(self._saved))]
