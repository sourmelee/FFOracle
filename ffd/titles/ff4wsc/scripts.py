"""Event and monster scripts of Final Fantasy IV for the WonderSwan Color, for Script Tools.

Both are lists of commands that the reader names from the schema. A script is shown with every part it can go on to, in
the order of the file; the place of a command, six hexadecimal digits, stands before it.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import KINDS, WORLDS, WscGame

BY_MAP = 0
MOST = 600                                 # commands shown for one script
#: kind of an argument in the schema -> what it links to
LINKS = {"text": "dialogue", "item": "items", "flag": "flag"}


class _Machine:
    """One of the two script machines: all its commands, read once."""

    def __init__(self, game: WscGame, machine: str):
        self.rom, self.machine = game.rom, machine
        starts = self.rom.event_starts() if machine == "event" else self.rom.monster_starts()
        self.commands, _loose = self.rom.read(machine, starts)

    def walk(self, start):
        """[(place, command, arguments)] reachable from ``start``, in the order of the file."""
        seen, waiting = {}, [start]
        while waiting and len(seen) < MOST:
            p = waiting.pop()
            while p in self.commands and p not in seen and len(seen) < MOST:
                c, a, n = self.commands[p]
                seen[p] = c, a
                waiting += [q for q in self.rom.next(self.machine, p, c, a)] + list(a.get("places", ()))
                if self.rom.ends(self.machine, c, a) or "places" in a:
                    break
                p += n
        return sorted(seen.items())

    def links(self, c, a):
        out = []
        for f in self.rom.d[self.machine + "_commands"].get(f"{c:02X}", {}).get("args", ()) if c != 0xFF else ():
            kind, value = LINKS.get(f[2] if len(f) > 2 else ""), a.get(f[0])
            if kind and isinstance(value, int) and (kind != "dialogue" or self.machine == "event" and value < self.rom.TEXTS):
                out.append((kind, value))
        return out


class WscEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "flag", "dialogue", "op")

    def __init__(self, game: WscGame):
        self.game, self._machine, self._index = game, None, None

    @property
    def machine(self):
        if self._machine is None:
            self._machine = _Machine(self.game, "event")
        return self._machine

    def _scripts(self, number):
        if number in WORLDS:
            return []
        found = self.game.objects(number)
        return [p for p in (*found["triggers"], *found["people"]) if p["place"] is not None and p["kind"] != 8]

    def maps(self):
        return [(BY_MAP, 0, m) for m in self.game.map_numbers if self._scripts(m)]

    @staticmethod
    def group_label(_group):
        return "Maps: their scripts"

    def map_label(self, _group, _pack, number):
        return self.game.map_label(number)

    def events(self, _group, number):
        out = []
        for p in self._scripts(number):
            lines = self.script(p["place"])
            what = KINDS.get(p["kind"]) or f"person at {p['x']},{p['y']}, figure {p['figure']}, kind {p['kind']}"
            first = next((text.partition('"')[2].rstrip('"') for _op, text, links in lines if any(k == "dialogue" for k, _n in links)), "")
            out.append({"event_id": p["index"], "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines,
                        "summary": f"{p['index']}: {what}" + (f": {first[:70]}" if first else "")})
        return {"events": out}

    def script(self, place):
        rom, machine = self.game.rom, self.machine
        return [(c, rom.line("event", p, c, a), machine.links(c, a)) for p, (c, a) in machine.walk(place)]

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        return f"item {n} {self.game.item(n)}".rstrip() if kind == "items" else f"text {n}" if kind == "dialogue" else f"{kind} {n}"

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]"""
        if self._index is None:
            index = defaultdict(list)
            for group, _pack, number in self.maps():
                for i, event in enumerate(self.events(group, number)["events"]):
                    for line, (op, _text, links) in enumerate(event["scripts"]):
                        index["op", op].append((group, number, i, line))
                        for link in links:
                            index[link].append((group, number, i, line))
            self._index = dict(index)
        return self._index


class WscAiService:
    """A monster has a script and, some, an answer to being hit."""

    def __init__(self, game: WscGame):
        self.game, self._machine = game, None

    @property
    def machine(self):
        if self._machine is None:
            self._machine = _Machine(self.game, "battle")
        return self._machine

    def scripts(self, _bank):
        return [(i, self.game.rom.name("monsters", i), False) for i in range(224)]

    def listing(self, _bank, slot):
        rom, lines = self.game.rom, []
        for label, start in zip(("turn", "answer"), rom.monster(slot)):
            for k, (p, (c, a)) in enumerate(self.machine.walk(start) if start else ()):
                lines.append(BscLine(p, f"{c:02x}", rom.line("battle", p, c, a), label if k == 0 else ""))
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the scripts of this edition cannot be stepped through yet")
