"""Event scripts of Final Fantasy II, 20th Anniversary Edition, for Script Tools: those of *Dawn of Souls*, up to 23 places further on, with those of the Arcane Labyrinth
behind them. They stand in the open in the archive, so the disc shows them without its program."""
from __future__ import annotations

from ..ff2gba.scripts import FIRST_NEW, FIRST_PART, NEW, PARTS, Ff2GbaAiService, Ff2GbaEventService
from ..ff2wsc.scripts import BATTLE, FIELD, GET, JOINS, LOSE, PEOPLE
from ..ffsentinel import tool
from .data import CLOSED, PEOPLE as FIRST_PERSON

LABYRINTH = 5
_here = tool("ff2_psp").here
FIRST = {"field": 0, "people": FIRST_PERSON, "parts": _here("scripts", FIRST_PART), "new": _here("scripts", FIRST_NEW), "labyrinth": _here("scripts", tool("ff2_gba").BOOK["scripts"]["count"] - 1) + 1}


#: commands that name something of the program
CLOSED_WORDS = {BATTLE: "a battle: formation {0}", GET: "the party gets thing {0}", LOSE: "the party loses thing {0}", JOINS: "member {1} joins at place {0}"}


class Ff2PspEventService(Ff2GbaEventService):
    LISTS = {FIELD: ("field", 0, "Scripts of squares, maps and scenes"), PEOPLE: ("people", FIRST_PERSON, "Scripts of people"), PARTS: ("parts", FIRST["parts"], "Parts that others call"),
             NEW: ("new", FIRST["new"], "Scripts of Soul of Rebirth and others"), LABYRINTH: ("labyrinth", FIRST["labyrinth"], "Scripts that are new since Dawn of Souls: the Arcane Labyrinth")}
    FIRST = FIRST

    def _lists(self):
        found, ends = self.game.rom.scripts() if self.game.has_files else [], [*list(FIRST.values())[1:], None]
        return {name: found[first:end] for (name, first), end in zip(FIRST.items(), ends)}

    def _does(self, op, values):
        return tool("ff2_psp").alike(self.game.rom, op, values)

    def told(self, op, values):
        if self.game.open or op not in CLOSED_WORDS:
            return super().told(op, values)
        return CLOSED_WORDS[op].format(*values), []                      # what the numbers stand for is in the program

    def _starts(self, number):
        return super()._starts(number) if self.game.open and self.game.has_files else []


class Ff2PspAiService(Ff2GbaAiService):
    RULE = "the rule of every monster as the Famicom has it, with the numbers of this version; the Android program has its own, which is not read yet"

    @property
    def note(self):
        """What stands above the page when there is nothing to show."""
        return "" if self.game.open else CLOSED[0].upper() + CLOSED[1:] + "."

    def scripts(self, bank):
        return super().scripts(bank) if self.game.open else []
