"""Event scripts of Final Fantasy for i-mode phones, for Script Tools.

Every map has its scripts, which its squares and people start; ten more belong to all maps. FFSentinel's ``ff1_imode.json`` names the commands.
Monsters have no scripts.
"""
from __future__ import annotations

from ..ff1wsc.scripts import Ff1WscAiService
from ..imode import ImodeEventService

FLAG, CHEST, THING = 14, 15, 1             # kinds of values


class Ff1ImodeEventService(ImodeEventService):
    PUSHES, SUM, POP, WHEN, JUMP, SONG = (11,), 13, 12, 14, 15, 23
    GO, BATTLE, SHOP, INN = 6, 7, 8, 9

    def _all(self):
        return [start for m in self.game.every_map for start in self._of(m)] + [(None, i) for i in range(len(self.game.common_scripts))]

    def _of(self, number):
        return [(number, i) for i in range(len(self.game.g.map(number).scripts))]

    def code(self, start):
        m, i = start
        return self.game.common_scripts[i] if m is None else self.game.g.map(m).scripts[i]

    def _value(self, kind, at):
        words = self.game.g.book["variables"][str(kind)][0] + (" " + ", ".join(map(str, at)) if at else "")
        return words, [("flag", at[0])] if kind == FLAG else []

    def _pushed(self, op, v):
        return (str(v[1]), []) if v[0] == 1 else self._value(v[1], v[2:])

    def _popped(self, v, value):
        words, links = self._value(v[0], v[1:])
        return f"sets {words} to {value}", links

    def told(self, op, v):
        """(a command in words, links)"""
        game = self.game
        if op == self.GO:
            return f"goes to map {v[0]} {game.place(v[0])} at {v[1]},{v[2]}", [("map", v[0])]
        if op == self.BATTLE:
            formation, _second = game.tables.formation_of(v[1])
            return f"a battle: {v[1]} {game.tables.met(v[1])}, ground {v[0]}", [("formations", formation)]
        if op == self.SHOP and tuple(v) in game.rom.shops:
            n = game.rom.shops.index(tuple(v))
            return f"shop {n}: {game.shop(n)}", [("shops", n)]
        if op == self.INN:
            row = game.g.row("inns", v[1])
            return f"an inn, {row['inn']} gil" if v[0] == 0 else f"a church, {row['church']} gil", []
        return game.g.told(op, v), []

    def _label(self, kind, n):
        return f"shop {n}" if kind == "shops" else super()._label(kind, n)


class Ff1ImodeAiService(Ff1WscAiService):
    RULE = "the rule of every monster as the Famicom has it, with the numbers of this version; the program's own was not compared"
