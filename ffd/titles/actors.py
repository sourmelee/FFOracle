"""Bodies with motions, for the pictures and the Animation page of games whose figures are polygons. No Tk."""
from __future__ import annotations

from PIL import Image

from . import psx3d
from .ffsentinel import tool

SIZE = 256                                 # a figure in the gallery
TURN = 30                                  # degrees from the front


def turned(angle: float, tilt: float = 0):
    """A figure turned about its height, then seen from ``tilt`` degrees above."""
    D = tool("psx_3d")
    return D.times(D.turn(int(tilt * 4096 / 360), 0, 0), D.turn(0, int(angle * 4096 / 360), 0)), (0, 0, 0)


class Actor:
    """A body with its motions. Files are read when it is first drawn, and only the last ones stay in memory."""
    rate = 30                              # frames a second
    first = 0                              # the motion of the gallery
    tilt = 0                               # degrees from which it is seen from above at first

    def __init__(self, game):
        self.game, self.disc = game, game.disc

    def motions(self) -> list:
        """How many frames each motion has; 0 for an empty one."""
        raise NotImplementedError

    def _polygons(self, motion, frame, root):
        """``psx_3d.Polygon``s with corners (across, down, away from the eye), moved by ``root``."""
        raise NotImplementedError

    def _memory(self):
        """The ``psx_3d.Memory`` that holds the pictures of the polygons."""
        raise NotImplementedError

    def draw(self, motion=None, frame=0, angle=TURN, size=SIZE, fit=None, tilt=None) -> Image.Image:
        root = turned(angle, self.tilt if tilt is None else tilt)
        return psx3d.fitted(self._polygons(self.first if motion is None else motion, frame, root), self._memory(), size, size, frame=fit)

    def fit(self, motion, angle=TURN, size=SIZE, most=24, tilt=None):
        """(scale, x, y) at which every frame of a motion stays on the canvas; long motions are looked at in ``most`` places."""
        frames, root = max(1, self.motions()[motion]), turned(angle, self.tilt if tilt is None else tilt)
        points = [p for f in range(0, frames, max(1, frames // most)) for q in self._polygons(motion, f, root) for p in q.at]
        return tool("psx_3d").fit(points, size, size, 8) if points else None
