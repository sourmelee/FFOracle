"""Events and monster scripts of Final Fantasy VI for Script Tools.

Scripts have no numbers of their own; they are named by their distance from CA/0000 (``CA+01234``).
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import EVENTS, RomGame

BY_MAP, BY_CODE, BY_ADDRESS = 0, 1, 2      # the groups of the event tree
BLOCK = 0x1000                             # bytes of the event area per entry of the last group
TABLE = {"item": "items", "esper": "espers", "battle": "event_battles"}
SPOKEN = (0x48, 0x4B)                      # field commands that open a dialogue
SHOP, FORMATION = 0x9B, 0x69               # 69: on the Advance only


class RomEventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "espers", "shops", "event_battles", "formations", "map", "event", "dialogue", "op")

    def __init__(self, game: RomGame):
        self.game, self._index, self._starts = game, None, None

    @property
    def starts(self) -> dict:
        """Every script the game can reach: offset -> language it starts in, sorted."""
        if self._starts is None:
            script = self.game.script
            seen, _bad = script.walk()
            found = dict(script.entries())
            for at, (size, mode) in seen.items():
                for target in script.targets(script.rom.b[at:at + size], mode):
                    found.setdefault(target, mode)
            self._starts = dict(sorted(found.items()))
        return self._starts

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers]
        blocks = sorted({(at - EVENTS) // BLOCK for at in self.starts})
        return own + [(BY_CODE, 0, 0)] + [(BY_ADDRESS, 0, i) for i in blocks]

    @staticmethod
    def group_label(group):
        return ("Maps: start, people and triggers", "Started by the program", "Every script, by address")[group]

    def map_label(self, group, _pack, number):
        if group == BY_CODE:
            return "new game, chests, menus, vehicles"
        if group == BY_ADDRESS:
            return f"CA+{number * BLOCK:05X} to CA+{(number + 1) * BLOCK - 1:05X}"
        return f"map {number}  {self.game.place(number)}".rstrip()

    # ------------------------------------------------------------ events
    def events(self, group, number):
        if group == BY_ADDRESS:
            return {"events": [self._event(at, "", mode) for at, mode in self.starts.items() if (at - EVENTS) // BLOCK == number]}
        if group == BY_CODE:
            from ..ffsentinel import tool
            m = tool("ff6_script")
            return {"events": [self._event(at, "", mode) for at, mode in [*((e, "field") for e in m.ENTRIES), *m.WORLD_ENTRIES]]}
        found, start = self.game.objects(number), self.game.script.start_event(number)
        out = [self._event(start, "start of the map")]
        for item in found["people"]:
            if item["event"] is not None:
                out.append(self._event(item["event"], f"person at {item['x']},{item['y']}, picture {item['picture']}, shown by flag {item['flag'] + 0x300:03X}"))
        for item in found["triggers"]:
            out.append(self._event(item["event"], f"trigger at {item['x']},{item['y']}", "field" if number >= self.game.worlds else "foot"))
        return {"events": out}

    def _event(self, at, who, mode="field"):
        lines = [(raw[0], self.game.script.words(raw, kind), self.links(raw, kind)) for _p, raw, kind in self.game.script.steps(at, mode)]
        first = next((text for _op, text, _links in lines if '"' in text), "") if not who else ""
        return {"event_id": at - EVENTS, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0,
                "summary": who or first[:90] or f"{len(lines)} commands", "scripts": lines}

    # ------------------------------------------------------------- links
    def links(self, raw, mode="field"):
        """(kind, number) of everything a command names."""
        script, out = self.game.script, []
        if mode == "field" and raw[0] >= 0x35 and raw[0] != 0xFF:
            if raw[0] == SHOP:
                out.append(("shops", raw[1]))
            if raw[0] == FORMATION:
                out.append(("formations", int.from_bytes(raw[3:5], "little")))
            k = 1
            for kind in script.d["field"]["%02X" % raw[0]][2].split():
                number = raw[k] if k < len(raw) else 0
                word = int.from_bytes(raw[k:k + 2], "little")
                if kind == "dialogue":
                    out.append(("dialogue", word & 0x1FFF))
                elif kind in ("map", "mapword") and word & 0x1FF in self.game.map_numbers:
                    out.append(("map", word & 0x1FF))
                elif kind == "esper" and 0 <= number - 54 < self.game.rom.table("espers")[2]:
                    out.append(("espers", number - 54))
                elif kind == "bigitem":
                    out.append(("items", word))
                elif kind in ("item", "battle"):
                    out.append((TABLE[kind], number))
                k += script.value(kind, raw, k)[1]
        elif mode != "field" and raw[0] in (0xD2, 0xD3) and int.from_bytes(raw[1:3], "little") & 0x1FF in self.game.map_numbers:
            out.append(("map", int.from_bytes(raw[1:3], "little") & 0x1FF))
        return out + [("event", t - EVENTS) for t in script.targets(raw, mode) if t in self.starts]

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links])
                for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "event":
            return f"script CA+{n:05X}"
        if kind == "map":
            return f"map {n} {self.game.place(n)}".rstrip()
        if kind in self.game.tables.specs:
            return f"{kind.replace('_', ' ')} {n} {self.game.tables.name(kind, n)}".rstrip()
        return f"{kind} {n}"

    def place_of(self, event):
        """(group, number, index) of a script in the last group."""
        block = [at for at in self.starts if (at - EVENTS) // BLOCK == event // BLOCK]
        return BY_ADDRESS, event // BLOCK, block.index(event + EVENTS)

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)], over every script."""
        if self._index is None:
            index, place = defaultdict(list), defaultdict(int)
            for at, mode in self.starts.items():
                block = (at - EVENTS) // BLOCK
                where = BY_ADDRESS, block, place[block]
                place[block] += 1
                for line, (_p, raw, kind) in enumerate(self.game.script.steps(at, mode)):
                    index["op", raw[0]].append((*where, line))
                    for link in self.links(raw, kind):
                        index[link].append((*where, line))
            self._index = dict(index)
        return self._index


class RomAiService:
    """Monster scripts as listings: the turn part, then the reaction part."""

    def __init__(self, game: RomGame):
        self.game = game

    def scripts(self, _bank):
        out, seen, names = [], {}, self.game.rom.names("monsters")
        for i in range(self.game.rom.table("monsters")[2]):
            same = seen.setdefault(self.game.rom.ai_at(i), i)
            out.append((i, names[i] + (f" (same as {same})" if same != i else ""), not names[i]))
        return out

    def listing(self, _bank, slot):
        lines, part = [], "turn"
        for at, raw, text in self.game.rom.ai(slot):
            lines.append(BscLine(at, raw.hex(), text, part))
            part = "reaction" if raw[0] == 0xFF else ""
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: FF6 has no reference interpreter yet")
