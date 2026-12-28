"""Scripts of Final Fantasy VIII for PlayStation, for Script Tools: the scripts of the fields' entities, and what the monsters do in battle.

A field has entities of four kinds (lines, doors, pieces of the picture, figures), each with a handful of scripts; the first runs at once. An event here is one
script of one entity, in the words of FFSentinel's ``ff8_field.py``. The world map's scripts are another language: four parts of its own file, each a list of
scripts with conditions and commands, in the words of ``ff8_world.py``; they stand under a group of their own. No Tk.
"""
from __future__ import annotations

import re
import struct
from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from ..ffsentinel import tool
from .data import WORLD, Ff8Game, one_line
from .tables import STAGES

FIELDS, ON_WORLD = 0, 1                                                    # the two groups of the list
WAY, BATTLE = 0xFF08, 0xFF2B                                               # words of the world's scripts that lead somewhere
GOES = re.compile(r"go to field[^\[(]*(?:\[[^\]]*\] )?\((\d+)")
NAMES = re.compile(r"name of the place\((\d+)\)")


class Ff8EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, raw, text, links)``."""
    USAGE = ("map",)

    def __init__(self, game: Ff8Game):
        self.game, self._index, self._kept = game, None, {}

    def maps(self):
        return [(FIELDS, 0, n) for n in self.game.fields] + [(ON_WORLD, 0, part) for part in tool("ff8_world").SCRIPTS]

    @staticmethod
    def group_label(group):
        return "The world map" if group == ON_WORLD else "Fields"

    def map_label(self, group, _pack, number):
        return f"part {number}: {tool('ff8_world').SCRIPTS[number]}" if group == ON_WORLD else self.game.map_label(number)

    def place_of(self, key):
        return key

    def _named(self, text):
        """The command that names the place, with the name."""
        found, names = NAMES.search(text), self.game.place_names
        return f"{text}: {one_line(names[int(found.group(1))])}" if found and int(found.group(1)) < len(names) else text

    def _links(self, text):
        found = GOES.search(text)
        to = self.game.leads_to(int(found.group(1))) if found else None
        return [("map", to)] if to is not None else []

    def _made(self, number):
        f = self.game.fields[number]
        script, out, n = f.script, [], 0
        for entity, (kind, first, count) in enumerate(script.entities):
            for k in range(count):
                lines = [(-1, b"", self._named(one_line(text)), self._links(text)) for text in script.words_of(first + k, f.texts)]
                head = next((t.partition("  ")[2] for _o, _r, t, _l in lines[1:2]), "")
                out.append({"event_id": n, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines,
                            "summary": f"entity {entity} ({kind}): script {k}" + (" (runs at once)" if k == 0 else "") + f", {len(lines)} lines: {head[:60]}"})
                n += 1
        return out

    def _world_links(self, word, n):
        """A way out of the world leads to a field, a battle to its record."""
        if word == WAY:
            to = self.game.field_numbers.get(self.game.world_ways[n][3])
            return [("map", to)] if to is not None else []
        return [("battles", n)] if word == BATTLE else []

    def _on_world(self, part):
        out = []
        for i, (place, when, rows) in enumerate(self.game.world_file.lines(part, cut=None)):
            lines = [(-1 if word is None else word & 255, b"" if word is None else struct.pack("<2H", word, n), "    " * depth + one_line(self._told(text, word, n)),
                      self._world_links(word, n)) for depth, text, word, n in rows]
            out.append({"event_id": i, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"at {place}, {when}, {len(lines)} lines"})
        return out

    def _told(self, text, word, n):
        """A way out of the world with the name the game gives it and the field it leads to."""
        if word != WAY:
            return text
        field, name = self.game.world_ways[n][3], self.game.way_names[n]
        to = self.game.field_numbers.get(field)
        return f"{text}{' ' + name if name else ''}, to " + (self.game.map_label(to) if to is not None else f"field {field}, which is not on this disc")

    def events(self, group, number):
        if group == ON_WORLD:
            return {"events": self._on_world(number)}
        if number not in self._kept:
            if len(self._kept) > 40:
                self._kept.clear()
            self._kept[number] = self._made(number)
        return {"events": self._kept[number]}

    def _label(self, kind, n):
        return f"battle {n}" if kind == "battles" else self.game.map_label(n) if n == WORLD else f"field {self.game.map_label(n)}"

    def packets(self, lines):
        return [EventPacket(i, op, raw, text, [(self._label(kind, n), kind, n) for kind, n in links])
                for i, (op, raw, text, links) in enumerate(lines)]

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)] over all fields and the world's scripts."""
        if self._index is None:
            index = defaultdict(list)
            for number, f in self.game.fields.items():
                n = 0
                for _kind, first, count in f.script.entities:
                    for k in range(count):
                        for line, text in enumerate(f.script.words_of(first + k, f.texts)):
                            for link in self._links(text):
                                index[link].append((FIELDS, number, n, line))
                        n += 1
            for part in tool("ff8_world").SCRIPTS:
                for n, event in enumerate(self._on_world(part)):
                    for line, (_op, _raw, _text, links) in enumerate(event["scripts"]):
                        for link in links:
                            index[link].append((ON_WORLD, part, n, line))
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
