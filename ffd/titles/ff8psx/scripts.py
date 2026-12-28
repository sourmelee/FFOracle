"""Scripts of Final Fantasy VIII for PlayStation, for Script Tools: the scripts of the fields' entities, and what the monsters do in battle.

A field has entities of four kinds (lines, doors, pieces of the picture, figures), each with a handful of scripts; the first runs at once. An event here is one
script of one entity, in the words of FFSentinel's ``ff8_field.py``. No Tk.
"""
from __future__ import annotations

import re
from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from ..ffsentinel import tool
from .data import Ff8Game, one_line
from .tables import STAGES

GOES = re.compile(r"go to field[^\[(]*(?:\[[^\]]*\] )?\((\d+)")


class Ff8EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, raw, text, links)``."""
    USAGE = ("map",)

    def __init__(self, game: Ff8Game):
        self.game, self._index, self._kept = game, None, {}

    def maps(self):
        return [(0, 0, n) for n in self.game.fields]

    @staticmethod
    def group_label(group):
        return "Fields"

    def map_label(self, group, _pack, number):
        return self.game.map_label(number)

    def place_of(self, key):
        return key

    def _links(self, text):
        found = GOES.search(text)
        to = self.game.field_numbers.get(int(found.group(1))) if found else None
        return [("map", to)] if to is not None else []

    def _made(self, number):
        f = self.game.fields[number]
        script, out, n = f.script, [], 0
        for entity, (kind, first, count) in enumerate(script.entities):
            for k in range(count):
                lines = [(-1, b"", one_line(text), self._links(text)) for text in script.words_of(first + k, f.texts)]
                head = next((t.partition("  ")[2] for _o, _r, t, _l in lines[1:2]), "")
                out.append({"event_id": n, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines,
                            "summary": f"entity {entity} ({kind}): script {k}" + (" (runs at once)" if k == 0 else "") + f", {len(lines)} lines: {head[:60]}"})
                n += 1
        return out

    def events(self, group, number):
        if number not in self._kept:
            if len(self._kept) > 40:
                self._kept.clear()
            self._kept[number] = self._made(number)
        return {"events": self._kept[number]}

    def packets(self, lines):
        return [EventPacket(i, op, raw, text, [(f"field {self.game.map_label(n)}", kind, n) for kind, n in links]) for i, (op, raw, text, links) in enumerate(lines)]

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)] over all fields."""
        if self._index is None:
            index = defaultdict(list)
            for number, f in self.game.fields.items():
                n = 0
                for _kind, first, count in f.script.entities:
                    for k in range(count):
                        for line, text in enumerate(f.script.words_of(first + k, f.texts)):
                            for link in self._links(text):
                                index[link].append((0, number, n, line))
                        n += 1
            self._index = dict(index)
        return self._index


class Ff8AiService:
    """What each monster does in battle: five scripts (at the start, on its turn, when hit, when it dies, after a blow)."""

    def __init__(self, game: Ff8Game):
        self.game = game
        self.owners = {i: (name, script) for i, name, script in tool("ff8_ai").all_scripts(game.disc)}

    def scripts(self, _bank):
        return [(slot, name or f"monster {slot}", not any(script.scripts)) for slot, (name, script) in self.owners.items()]

    def listing(self, _bank, slot):
        _name, script = self.owners[slot]
        lines = []
        for k, stage in enumerate(STAGES[:len(script.scripts)]):
            for j, text in enumerate(script.words_of(k)):
                lines.append(BscLine(len(lines), "", text.strip(), stage if j == 0 else ""))
        return {"slot": slot}, lines or [BscLine(0, "", "no script: it does nothing of its own", "")]

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: Final Fantasy VIII has no reference interpreter yet")
