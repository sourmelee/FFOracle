"""Event scripts of Final Fantasy II for Game Boy Advance, for Script Tools: those of the PlayStation in one list, where the numbers of most are
one higher, with the scripts of Soul of Rebirth behind them."""
from __future__ import annotations

from ..ff2psx.scripts import PARTS, Ff2PsxAiService, Ff2PsxEventService
from ..ff2wsc.scripts import FIELD, PEOPLE
from ..ffsentinel import tool
from .data import PEOPLE as FIRST_PERSON

NEW = 4
FIRST_PART, FIRST_NEW = 739, 770
FIRST = {"field": 0, "people": FIRST_PERSON, "parts": FIRST_PART, "new": FIRST_NEW}


class Ff2GbaEventService(Ff2PsxEventService):
    LISTS = {FIELD: ("field", 0, "Scripts of squares, maps and scenes"), PEOPLE: ("people", FIRST_PERSON, "Scripts of people"), PARTS: ("parts", FIRST_PART, "Parts that others call"),
             NEW: ("new", FIRST_NEW, "Scripts of Soul of Rebirth and others that are new")}
    FIRST = FIRST

    def _lists(self):
        found, ends = self.game.rom.scripts(), [*list(FIRST.values())[1:], None]
        return {name: found[first:end] for (name, first), end in zip(FIRST.items(), ends)}

    def _does(self, op, values):
        return tool("ff2_gba").alike(self.game.rom, op, values)


class Ff2GbaAiService(Ff2PsxAiService):
    RULE = "the rule of every monster as the Famicom has it, with the numbers of this version, whose own program is not read here yet"
