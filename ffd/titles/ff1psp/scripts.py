"""Event scripts of Final Fantasy of the PSP line, for Script Tools: those of *Dawn of Souls*, with the scripts of Labyrinth of Time. A line
that is said comes from the texts of the map one is on at that moment, so a script is read for a map."""
from __future__ import annotations

from ..ff1gba.scripts import ASK, BY_MAP, SAY, Ff1GbaAiService, Ff1GbaEventService
from ..ff1wsc.scripts import CALL, GO, JUMP
from .data import CLOSED


class Ff1PspEventService(Ff1GbaEventService):
    def __init__(self, game):
        super().__init__(game)
        self._on = None                    # the map whose texts a line of the script comes from
        self._opened = None                # the map that is looked at

    def maps(self):
        return super().maps() if self.game.open else []

    def lines(self, start):
        key = start, self._opened
        if key not in self._kept:
            self._kept[key] = self._read(start)
        return self._kept[key]

    def _read(self, start):
        rom, out = self.game.rom, []
        on = rom.where(start, self._opened) if self._opened is not None else {}
        seen, bad = rom.walk([start])
        for place, (op, values, _next) in sorted(seen.items()):
            self._on = on.get(place)
            out.append(self._line(self.at(place), op, values))
        self._on = None
        return out + [(-1, f"{self.at(place)}  cannot be read: {why}", []) for place, why in bad]

    def told(self, op, v):
        if op in (SAY, ASK):
            game, line = self.game, self.game.rom.deed(op, v)[1]
            number = game.text_place["lines"] + line
            return f"{'says' if op == SAY else 'asks'} text {number} {game.said_on(self._on, line) or game.own('lines', line)}", [("dialogue", number)]
        if op == GO and v[0] and v[1] >= self.game.rom.maps_count:
            return f"goes to map {v[1]}, which this version does not have", []
        return super().told(op, v)

    def events(self, group, number):
        self._opened = number if group == BY_MAP else None
        try:
            return super().events(group, number)
        finally:
            self._opened = None

    def _starts(self, number):
        """As before; a map whose list names no script of its own opens without one."""
        self._opened = number
        opens = self.game.rom.script_at(number, "enter")
        if opens is not None:
            return super()._starts(number)
        found, out = self.game.objects(number), []
        out += [(f"person at {p['x']},{p['y']}", p["number"], self.place_of(p["number"])) for p in found["people"] if p["number"]]
        return out + [(f"{'asked' if t['asked'] else 'square'} at {t['x']},{t['y']}", t["number"], self._square(t) or self.place_of(t["number"])) for t in found["triggers"]]


class Ff1PspAiService(Ff1GbaAiService):
    RULE = "the rule of every monster, from the Java of the old Android version, with the numbers of this one"

    @property
    def note(self):
        """What stands above the page when there is nothing to show."""
        return "" if self.game.open else CLOSED[0].upper() + CLOSED[1:] + "."

    def scripts(self, bank):
        return super().scripts(bank) if self.game.open else []
