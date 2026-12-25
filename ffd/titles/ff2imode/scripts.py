"""Event scripts of Final Fantasy II for i-mode phones, for Script Tools.

Every map has its scripts, which its squares and people start; nineteen more belong to all maps. FFSentinel's ``ff2_imode.json`` names the
commands. A person who is asked for a word has one script that compares what was shown. Monsters have no scripts.
"""
from __future__ import annotations

from ..ff2wsc.scripts import Ff2WscAiService
from ..imode import ImodeEventService

FLAG = 1                                   # kind of value


class Ff2ImodeEventService(ImodeEventService):
    PUSHES, SUM, POP, WHEN, JUMP, SONG = (12, 13), 15, 14, 16, 17, 22
    GO, BATTLE, SHOP, GETS, LOSES, JOINS, AGAIN = 4, 5, 6, 19, 20, 34, 29
    LAST_MEMBER = 8

    def _layouts(self):
        """The first map of every layout, by the number of the layout: its scripts are kept once."""
        out = {}
        for m in self.game.every_map:
            out.setdefault(self.game.g.row("maps", m)["layout"], m)
        return out

    def _all(self):
        g = self.game.g
        return [(("layout", n), i) for n in range(len(g.parts("maps")) - 1) for i in range(len(g.layout(n).scripts))] + [(None, i) for i in range(len(self.game.common_scripts))]

    def __init__(self, game):
        super().__init__(game)
        said = dict(self._said)
        for m in game.every_map:                            # maps with one layout share its scripts
            for i in range(len(game.g.map(m).scripts)):
                self._said[m, i] = said[("layout", game.g.row("maps", m)["layout"]), i]

    def _of(self, number):
        return [(number, i) for i in range(len(self.game.g.map(number).scripts))]

    def code(self, start):
        m, i = start
        g = self.game.g
        return self.game.common_scripts[i] if m is None else g.layout(m[1]).scripts[i] if isinstance(m, tuple) else g.map(m).scripts[i]

    def _value(self, book, v):
        words = self.game.g.book[book][str(v[0])][0] + (" " + ", ".join(map(str, v[1:])) if v[1:] else "")
        return words, [("flag", v[1])] if v[0] == FLAG else []

    def _pushed(self, op, v):
        return (str(v[0]), []) if op == self.PUSHES[0] else self._value("values_read", v)

    def _popped(self, v, value):
        words, links = self._value("values_written", v)
        return f"sets {words} to {value}", links

    def told(self, op, v):
        """(a command in words, links)"""
        game = self.game
        if op == self.GO:
            return f"goes to map {v[0]} {game.place(v[0])} at {v[1]},{v[2]}", [("map", v[0])]
        if op == self.BATTLE:
            formation, _other = game.tables.formation_of(v[1])
            return f"a battle: {v[1]} {game.tables.met(v[1])}, ground {v[0]}", [("formations", formation)]
        if op == self.SHOP:
            return f"shop {v[0]}: {game.tables.goods(v[0])}", [("shops", v[0])] + [("items", x) for x, _gil in game.rom.shop(v[0])[1]]
        if op in (self.GETS, self.LOSES):
            return f"the party {'gets' if op == self.GETS else 'loses'} {game.item(v[0])}", [("items", v[0])]
        if op == self.JOINS:
            return f"{game.tables.row('party', v[0]).name} joins" if v[0] <= self.LAST_MEMBER else "the fourth member comes back", [("party", v[0])] if v[0] <= self.LAST_MEMBER else []
        if op == self.AGAIN:
            return f"asks again from {v[0]:04X}, until one is done", []
        return game.g.told(op, v), []

    def _label(self, kind, n):
        return f"shop {n}" if kind == "shops" else self.game.tables.row("party", n).name if kind == "party" else super()._label(kind, n)


class Ff2ImodeAiService(Ff2WscAiService):
    RULE = "the rule of every monster as the Famicom has it, with the numbers of this version; the program's own was not compared"
