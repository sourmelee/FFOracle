"""Scripts of Final Fantasy VII for PlayStation, for Script Tools: the fields, the worlds, and the battle scripts of monsters.

A field has people with up to 32 scripts each; script 0 runs at once. An event here is one script of one person. A world has
scripts for its figures and for pieces of its land. The words come from FFSentinel's readers. No Tk.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from ..ffsentinel import tool
from .data import WORLDS, Ff7Game, one_line

FIELDS, LANDS = 0, 1
#: command of a field -> (kind of link, place of the number in its bytes), where the bank byte is 0
LINKS = {0x58: ("item", 1), 0x59: ("item", 1), 0x70: ("battles", 1), 0x5B: ("materia", 2)}


class Ff7EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, raw, text, links)``."""
    USAGE = ("items", "weapons", "armour", "accessories", "materia", "battles", "shops", "map", "saved")

    def __init__(self, game: Ff7Game):
        self.game, self._index, self._kept = game, None, {}

    def maps(self):
        return [(FIELDS, 0, n) for n in self.game.fields] + [(LANDS, 0, n) for n in WORLDS]

    @staticmethod
    def group_label(group):
        return ("Fields", "Worlds")[group]

    def map_label(self, group, _pack, number):
        return self.game.map_label(number)

    def place_of(self, key):
        return key

    # ------------------------------------------------------------ events
    def _links(self, c, x):
        """What a command of a field names."""
        tables, out = self.game.tables, []
        if c in LINKS and not x[0]:
            kind, at = LINKS[c]
            n = x[at] | (x[at + 1] << 8 if c != 0x5B else 0)
            if kind != "item":
                out.append((kind, n))
            elif n < 320:
                out.append(tables.item_table(n))
        elif c == 0x49 and x[1] == 8 and not x[0]:
            out.append(("shops", x[2]))
        elif c == 0x60 and (x[0] | x[1] << 8) in self.game.fields:
            out.append(("map", x[0] | x[1] << 8))
        elif c == 0x14 and x[0] >> 4 in (1, 2):
            out.append(("saved", x[1]))
        return out

    def _field_event(self, f, who, number, start, end):
        lines, jumps = [], 0
        for p, c, x in f.steps(start, end):
            lines.append((c, bytes(x), f"{p:04X}  {one_line(f.words(p, c, x))}", self._links(c, x)))
        first = next((t.partition("  ")[2] for c, _x, t, _l in lines if c == 0x40), "") or (lines[0][2].partition("  ")[2] if lines else "")
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"{who} {f.people[who]}: script {number}, {len(lines)} commands: {first[:70]}"}

    def _world_events(self, number):
        scripts, texts, out = self.game.disc.world_scripts(WORLDS[number][0]), self.game.disc.world_texts, []
        for key, at in scripts.keys:
            lines = [(-1, b"", f"{p:04X}  {text}", []) for p, text in scripts.words(at, texts)]
            out.append({"event_id": key, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines, "summary": f"{scripts.key_words(key)}: {len(lines)} lines"})
        return out

    def events(self, group, number):
        if (group, number) not in self._kept:
            if group == LANDS:
                made = self._world_events(number)
            else:
                f = self.game.fields[number]
                made = [self._field_event(f, who, n, *place) for who in range(len(f.people)) for n, place in f.scripts(who).items() if place[1] > place[0]]
            if len(self._kept) > 40:
                self._kept.clear()
            self._kept[group, number] = made
        return {"events": self._kept[group, number]}

    # ------------------------------------------------------------- links
    def packets(self, lines):
        return [EventPacket(i, op, raw, text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, raw, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "map":
            return f"field {self.game.map_label(n)}"
        return f"saved {n}" if kind == "saved" else f"{kind} {n} {self.game.tables.name(kind, n)}".rstrip()

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)] over all fields."""
        if self._index is None:
            index = defaultdict(list)
            for number, f in self.game.fields.items():
                i = 0
                for who in range(len(f.people)):
                    for start, end in f.scripts(who).values():
                        if end <= start:
                            continue
                        for line, (_p, c, x) in enumerate(f.steps(start, end)):
                            for link in self._links(c, x):
                                index[link].append((FIELDS, number, i, line))
                        i += 1
            self._index = dict(index)
        return self._index


class Ff7AiService:
    """Battle scripts of the monsters, then those of the characters."""
    CHARACTERS_AT = 1000

    def __init__(self, game: Ff7Game):
        self.game, disc = game, game.disc
        #: a monster has its own number, as in the table; the characters follow from ``CHARACTERS_AT``
        self.owners = {r.id: ("monster", r.id, r.name) for r in game.tables.rows("monsters")}
        self.owners.update((self.CHARACTERS_AT + i, ("character", i, name)) for i, name in enumerate(tool("ff7_psx").CHARACTERS[:len(disc.character_scripts())]))

    def _scripts(self, slot):
        kind, i, _name = self.owners[slot]
        disc = self.game.disc
        if kind == "character":
            return disc.character_scripts()[i] or {}, None
        m = disc.monster(i)
        return disc.monster_scripts(m["scene"])[m["place"]] or {}, m["scene"]

    def scripts(self, _bank):
        return [(slot, f"{name}" + (" (character)" if kind == "character" else ""), not self._scripts(slot)[0]) for slot, (kind, _i, name) in self.owners.items()]

    def listing(self, _bank, slot):
        reader, lines = tool("ff7_ai"), []
        scripts, scene = self._scripts(slot)
        for event, (_at, raw) in scripts.items():
            for k, text in enumerate(self.game.disc.script_words(raw, scene)):
                lines.append(BscLine(len(lines), "", text, reader.EVENTS[event] if k == 0 else ""))
        return {"slot": slot}, lines or [BscLine(0, "", "no script: it does nothing of its own", "")]

    def stepper(self, *_a, **_k):
        raise NotImplementedError("listing only: Final Fantasy VII has no reference interpreter yet")
