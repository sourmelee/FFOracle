"""The scripts of Final Fantasy IV and the Interlude on the PSP for Script Tools.

They are written in the language of Final Fantasy IV Advance with wider numbers and 41 commands more, whose bytes are shown as
they are. Which map or person starts a script is written in the locked program, so they are listed by number.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import EventPacket
from ..ffsentinel import tool
from .data import PspGame

BY_NUMBER = 0
BLOCK = 32                                 # scripts per entry of the list
NUMBERS = {"flag": "flag", "map": "map", "text": "dialogue"}


class PspEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("flag", "map", "event", "dialogue", "op")

    def __init__(self, game: PspGame):
        self.game, self._index = game, None
        self.count = len(game.scripts.raw)
        rom = tool("ff4_gba").Rom
        self.words = {"way": rom.WAYS, "test": rom.TESTS, "target": rom.TARGETS}

    def maps(self):
        return [(BY_NUMBER, 0, i) for i in range(self.count // BLOCK + 1)]

    @staticmethod
    def group_label(_group):
        return "Every script, by number"

    def map_label(self, _group, _pack, number):
        return f"scripts {max(number * BLOCK, 1)} to {min(number * BLOCK + BLOCK - 1, self.count)}"

    def events(self, _group, number):
        return {"events": [self._event(i) for i in range(max(number * BLOCK, 1), min((number + 1) * BLOCK, self.count + 1))]}

    def _event(self, number):
        lines = self._lines(number)
        first = next((text.partition('"')[2] for _op, text, _links in lines if '"' in text), "")
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines,
                "summary": " ".join(first.split())[:90].rstrip('"') or f"{len(lines)} commands"}

    def _word(self, kind, v):
        if kind == "text":
            return f'{v} "{" / ".join(self.game.said(v).splitlines())}"'
        if kind in ("item", "spell", "monster", "member", "map"):
            return f"{v} {self.game.name(kind, v)}".rstrip()
        if kind in self.words:
            return self.words[kind][v] if v < len(self.words[kind]) else str(v)
        if kind == "person":
            return "this person" if v == 0xFFFF else "the party" if v == 0x8000 else f"added {v & 0x7FFF}" if v & 0x8000 else f"person {v}"
        if kind in ("script", "other"):
            return "this script" if v in (0, 0xFFFF) else f"script {v}"
        return f"{v:X}" if kind in ("status", "element", "var") else str(v)

    def _lines(self, number):
        out = []
        for at, op, args in self.game.scripts.script(number):
            if op is None:
                out.append((0xFFFF, f"{at:5}  End of this part", []))
                continue
            command = self.game.scripts.commands[op]
            if "words" not in command:                     # one of the 41 that Advance does not have
                out.append((op, f"{at:5}  Command {op:X}, new on the PSP" + (": " + " ".join(f"{v:02X}" for v in args.values()) if args else ""), []))
                continue
            said = []
            for f in command["args"]:
                value = args[f[0]]
                said.append(f[0].replace("_", " ") + " " + ("places " + " ".join(str(x) for x in value if x) if f[1] == "u16x32" else self._word(f[2] if len(f) > 2 else "", value)))
            out.append((op, f"{at:5}  {command['words']}" + (f": {', '.join(said)}" if said else ""), self.links(op, args)))
        return out

    def links(self, op, args):
        """(kind, number) of everything a command names."""
        out = []
        for f in self.game.scripts.commands[op]["args"]:
            kind, value = f[2] if len(f) > 2 else "", args[f[0]]
            if kind in NUMBERS:
                out.append((NUMBERS[kind], value))
            elif kind in ("script", "other") and 0 < value <= self.count:
                out.append(("event", value))
        return out

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        return f"map {n} {self.game.place(n)}".rstrip() if kind == "map" else f"{kind} {n}"

    def place_of(self, event):
        """(group, number, index) of a script."""
        return BY_NUMBER, event // BLOCK, event - max(event // BLOCK * BLOCK, 1)

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]"""
        if self._index is None:
            index = defaultdict(list)
            for number in range(1, self.count + 1):
                where = self.place_of(number)
                for line, (_at, op, args) in enumerate(self.game.scripts.script(number)):
                    if op is not None:
                        index["op", op].append((*where, line))
                        for link in self.links(op, args):
                            index[link].append((*where, line))
            self._index = dict(index)
        return self._index


class PspAiService:
    """Which script a monster runs is written in the locked program, so none is listed here."""

    def __init__(self, game: PspGame):
        self.game = game

    def scripts(self, _bank):
        return []

    def listing(self, _bank, slot):
        return {"slot": slot}, []

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters' scripts of this edition are not told apart yet")
