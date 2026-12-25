"""Event scripts of Final Fantasy II for PlayStation, for Script Tools.

They are those of the WonderSwan Color in one list with numbers of their own: those of squares, maps and scenes, then those of people, then
parts that others call. The disc has 22 commands more; what they do is not known yet.
"""
from __future__ import annotations

from ..ff2wsc.scripts import BY_MAP, FIELD, PEOPLE, Ff2WscAiService, Ff2WscEventService     # noqa: F401
from .data import PEOPLE as FIRST_PERSON

PARTS, FIRST_PART = 3, 738
FIRST = {"field": 0, "people": FIRST_PERSON, "parts": FIRST_PART}


class Ff2PsxEventService(Ff2WscEventService):
    LISTS = {FIELD: ("field", 0, "Scripts of squares, maps and scenes"), PEOPLE: ("people", FIRST_PERSON, "Scripts of people"), PARTS: ("parts", FIRST_PART, "Parts that others call")}
    FIRST, FLAGS_AT = FIRST, 127

    def _lists(self):
        found = self.game.rom.scripts()
        return {"field": found[:FIRST_PERSON], "people": found[FIRST_PERSON:FIRST_PART], "parts": found[FIRST_PART:]}

    def _called(self, _group, number):
        return number

    def _walk(self, _name, place):
        """Places count from the start of the script."""
        return self.game.rom.walk(place, [0])

    def start(self, number):
        name = max((n for n in self.FIRST if self.FIRST[n] <= number), key=self.FIRST.get)
        n = number - self.FIRST[name]
        return (name, self.places[name][n]) if n < len(self.places[name]) else None

    def map_label(self, group, _pack, number):
        if group == BY_MAP:
            return self.game.map_label(number)
        numbers, first = self._numbers(group, number), self.LISTS[group][1]
        return f"scripts {first + numbers[0]} to {first + numbers[-1]}"

    def events(self, group, number):
        if group == BY_MAP:
            return super().events(group, number)
        name, first, _label = self.LISTS[group]
        return {"events": [self._event(first + n, f"script {first + n}", self.lines((name, self.places[name][n]))) for n in self._numbers(group, number)]}

    def _label(self, kind, n):
        return f"script {n}" if kind == "event" else super()._label(kind, n)


class Ff2PsxAiService(Ff2WscAiService):
    pass
