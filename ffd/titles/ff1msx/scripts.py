"""People and monsters of Final Fantasy for MSX2, for Script Tools.

Each of the 208 kinds of people has a routine of its own here; FFSentinel's ``ff1_msx_people.py`` walks them and gives rules in the form of
the Famicom's, which were run beside the program. Twelve kinds say something else than on the Famicom.
"""
from __future__ import annotations

from dataclasses import replace

from ..ff1nes.scripts import Ff1AiService, Ff1EventService, People
from ..ffsentinel import tool

ASLEEP = "asleep: it wakes when its most hit points are not below a number of 0 to 80, and does nothing else; stunned: free again in 25 of 256 cases, else nothing"


class MsxPeople(People):
    def __init__(self, game):
        self.game, self.reader = game, tool("ff1_msx_people").People(game.rom)

    def effect(self, e):
        what, n = e
        if what == "map":
            return f"into map {n} {self.game.place(n)}", [("map", n)]
        return super().effect(e)


class Ff1MsxEventService(Ff1EventService):
    pass


class Ff1MsxAiService(Ff1AiService):
    def listing(self, bank, slot):
        head, lines = super().listing(bank, slot)
        return head, [replace(lines[0], text="the rule of every monster, as on the Famicom but for sleep, with its own numbers"), replace(lines[1], text="  " + ASLEEP), *lines[2:]]
