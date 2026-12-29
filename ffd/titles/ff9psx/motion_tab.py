"""Animation page of Final Fantasy IX for PlayStation."""
from __future__ import annotations

from .. import motion_tab
from .data import KEY, game_of
from .pictures import GROUPS, actors


class MotionTab(motion_tab.MotionTab):
    EDITION = KEY
    MISSING = "Load a disc of Final Fantasy IX (.chd, USA) in Project > Sources."
    GROUPS = GROUPS

    def game_of(self, data):
        return game_of(data, KEY)

    def actors(self, game, group):
        return actors(game, group)
