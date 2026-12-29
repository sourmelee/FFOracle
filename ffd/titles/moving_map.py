"""A map whose picture moves: a game that offers it has ``map_moves(number)`` (what moves there, in words, or nothing) and
``map_motion(number, layers, state)``, an endless row of pictures at ``map_rate`` a second. ``MovingMap`` makes them beside the window."""
from __future__ import annotations

import itertools
import threading
from typing import Callable, Iterable, List

KEPT = 150                                  # pictures made; then they come again from the first


class MovingMap:
    """The pictures of a moving map, made one after the other in a thread of their own. ``at(n)``: the n-th, or ``None`` while it is not made."""

    def __init__(self, pictures: Iterable, after: Callable = None, kept: int = KEPT):
        self.made: List = []
        self.kept, self.after, self.error, self.over = kept, after, "", False
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._make, args=(pictures,), daemon=True)
        self._thread.start()

    def _make(self, pictures) -> None:
        try:
            for image in itertools.islice(pictures, self.kept):
                if self._stop.is_set():
                    return
                self.made.append(self.after(image) if self.after else image)
        except Exception as problem:         # shown beside the picture: a map that cannot move is still a map
            self.error = f"{type(problem).__name__}: {problem}"
        self.over = True

    def at(self, n: int):
        if self.over and self.made:
            n %= len(self.made)
        return self.made[n] if n < len(self.made) else None

    def close(self) -> None:
        self._stop.set()
