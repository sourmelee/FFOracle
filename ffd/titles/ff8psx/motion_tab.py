"""Animation page of Final Fantasy VIII for PlayStation."""
from __future__ import annotations

from .. import motion_tab
from .data import KEY, game_of
from .pictures import GROUPS, actors


class MotionTab(motion_tab.MotionTab):
    EDITION = KEY
    MISSING = "Load the first disc of Final Fantasy VIII (.chd, USA) in Project > Sources."
    GROUPS = GROUPS

    def game_of(self, data):
        return game_of(data, KEY)

    def actors(self, game, group):
        return actors(game, group)
