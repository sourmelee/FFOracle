"""People, squares and scenes of Final Fantasy III for the Famicom, for Script Tools.

A person or a square has a record of choices: the first whose flags hold names a scene, and a scene is a list of commands.
An event here is such a record with the scenes it can start written out under each choice. Monsters have no scripts: the
program decides for them (31:A732), and their page says how, with the numbers of each.
"""
from __future__ import annotations

from collections import defaultdict

from ...services.scripts import BscLine, EventPacket
from .data import CHOCOBO, INNS, SIGNS, WORLDS, Ff3Game, clean

BY_MAP, BY_NUMBER, EVENTS = 0, 1, 2        # the groups of the event tree
BLOCK = 32                                 # scenes or events per entry of the lists by number
CHOICE = -1                                # a line that is a condition, not a command
#: kind of a command's number -> what it links to
LINKS = {"item": "items", "message": "dialogue", "line": "dialogue"}


class Ff3EventService:
    """The interface of ``services.scripts.EventService``. A script line is ``(op, text, links)``."""
    USAGE = ("items", "flag", "event", "dialogue", "op")

    def __init__(self, game: Ff3Game):
        self.game, self.scripts, self._index = game, game.scripts, None
        self.kinds = {int(k, 16): (v[1] if not isinstance(v, str) else "") for k, v in game.book["scripts"]["with_a_number"].items() if k != "_"}

    def maps(self):
        own = [(BY_MAP, 0, m) for m in self.game.map_numbers if self._starts(m)]
        return own + [(BY_NUMBER, 0, i) for i in range(256 // BLOCK)] + [(EVENTS, 0, i) for i in range(128 // BLOCK)]

    @staticmethod
    def group_label(group):
        return ("Maps: their people and squares", "Every scene, by number", "Every event of a square, by number")[group]

    def map_label(self, group, _pack, number):
        if group != BY_MAP:
            return f"{'scenes' if group == BY_NUMBER else 'events'} {number * BLOCK} to {number * BLOCK + BLOCK - 1}"
        return self.game.map_label(number)

    # ------------------------------------------------------------ events
    def _starts(self, number):
        """[(title, kind, group of maps, number of the person or event)] of what a map can start."""
        out, found = [], self.game.objects(number)
        group = WORLDS[number][1] if number in WORLDS else number >> 8
        for p in found["people"]:
            out.append((f"person at {p['x']},{p['y']}: {p['who']:02X}, figure {p['figure']}", "person", group, p["who"]))
        for t in found["triggers"]:
            out.append((f"square at {t['x']},{t['y']}: event {t['event']}", "event", group, t["event"]))
        return out

    def events(self, group, number):
        if group == BY_NUMBER:
            return {"events": [self._event(n, f"scene {n}", self._scene(n, 0)) for n in range(number * BLOCK, number * BLOCK + BLOCK) if self.scripts.scene(n)[0] is not None]}
        if group == EVENTS:
            return {"events": [self._event(n, f"event {n}", self._record("event", 0, n)) for n in range(number * BLOCK, number * BLOCK + BLOCK) if self.scripts.event(n) is not None]}
        return {"events": [self._event(n, title, self._record(kind, g, n)) for title, kind, g, n in self._starts(number)]}

    @staticmethod
    def _event(number, title, lines):
        first = next((text.partition(": ")[2] for op, text, _links in lines if op in (0xF0, 0xF1)), "")
        return {"event_id": number, "type": 0, "boot": 0, "chara_img": 0, "chara_var": 0, "flags": (), "scripts": lines,
                "summary": f"{title}: {clean(first)[:80]}".rstrip(" ") if title.startswith(("person at", "square at")) else f"{title}: {clean(first)[:80]}".rstrip(": ")}

    def _record(self, kind, group, number):
        """The lines of a person or of the event of a square: each choice, then the scene it starts."""
        game, scripts = self.game, self.scripts
        if kind == "person" and (number in INNS or number in CHOCOBO):
            if number in CHOCOBO:
                return [(CHOICE, "the fat Chocobo: things are put in and taken out (3D:B383)", [])]
            at = scripts._place(int(scripts.k["people"][group], 16), number)
            if at is None:
                return [(CHOICE, "an inn without a record", [])]
            price, scene = game.rom.b[at], game.rom.b[at + 1]
            return [(CHOICE, f"an inn: a night costs {5 * price} gil for each member who is neither dead nor stone, then scene {scene} (3C:8E8D)", [("event", scene)]),
                    *self._scene(scene, group, indent="    ")]
        shop = scripts.shop(group, number) if kind == "person" else None
        if shop:
            return [(CHOICE, f"a shop of {SIGNS[shop[0]]} (3D:AF1F):", []), *((CHOICE, f"    {x:3} {game.item(x)}", [("items", x)]) for x in shop[1])]
        record = scripts.person(group, number) if kind == "person" else (scripts.event(number), [])
        if not record or record[0] is None:
            return [(CHOICE, "no record", [])]
        choices, spoken = record
        out = []
        for on, off, scene in choices:
            need = [f"flag {f} set" for f in on] + [f"flag {f} clear" for f in off]
            out.append((CHOICE, ("when " + " and ".join(need) if need else "otherwise" if out else "always") + f": scene {scene}", [("flag", f) for f in (*on, *off)] + [("event", scene)]))
            out += self._scene(scene, group, spoken, "    ")
        return out

    def _scene(self, number, group, spoken=(), indent=""):
        commands, _end = self.scripts.scene(number)
        if commands is None:
            return [(CHOICE, f"{indent}(no scene {number})", [])]
        out = []
        for command, value in commands:
            text = self.scripts.words(command, value, group, spoken)
            out.append((command, f"{indent}{command:02X}  {text}", self.links(command, value, group, spoken)))
        return out

    # ------------------------------------------------------------- links
    def links(self, command, value, group=0, spoken=()):
        """(kind, number) of everything a command names."""
        kind = self.kinds.get(command, "")
        if kind == "item":
            return [("items", value)]
        if kind == "message":
            return [("dialogue", 256 + value)]
        if kind == "line" and value < len(spoken) and spoken[value] is not None:
            return [("dialogue", (768 if group else 512) + spoken[value])]
        if command in (0xF2, 0xF3):
            return [("flag", value)]
        return []

    def packets(self, lines):
        return [EventPacket(i, op, b"", text, [(self._label(kind, n), kind, n) for kind, n in links]) for i, (op, text, links) in enumerate(lines)]

    def _label(self, kind, n):
        if kind == "items":
            return f"item {n} {self.game.item(n)}".rstrip()
        return f"scene {n}" if kind == "event" else f"text {n}" if kind == "dialogue" else f"{kind} {n}"

    def place_of(self, event):
        """(group, number, index) of a scene in the list by number."""
        first = event // BLOCK * BLOCK
        return BY_NUMBER, event // BLOCK, sum(self.scripts.scene(n)[0] is not None for n in range(first, event))

    def usage_index(self):
        """(kind, id) -> [(group, number, event index, line)]: every scene, and the people and squares that start one."""
        if self._index is None:
            index = defaultdict(list)
            for scene in range(256):
                commands, _end = self.scripts.scene(scene)
                where = self.place_of(scene)
                for line, (command, value) in enumerate(commands or ()):
                    index["op", command].append((*where, line))
                    for link in self.links(command, value):
                        index[link].append((*where, line))
            for group, _pack, number in self.maps():
                if group == BY_MAP:
                    for i, (_title, kind, g, n) in enumerate(self._starts(number)):
                        for line, (_op, _text, links) in enumerate(self._record(kind, g, n)):
                            for link in links:
                                if _op == CHOICE or link[0] == "dialogue":         # the commands themselves are counted with their scene
                                    index[link].append((BY_MAP, number, i, line))
            self._index = dict(index)
        return self._index


class Ff3AiService:
    """What a monster does is a rule of the program (31:A732); the listing gives it with the numbers of the monster."""

    def __init__(self, game: Ff3Game):
        self.game = game

    def scripts(self, _bank):
        return [(i, self.game.tables.name("monsters", i), False) for i in range(self.game.rom.count("monsters"))]

    def listing(self, _bank, slot):
        rom, tables = self.game.rom, self.game.tables
        row = rom.row("monsters", slot)
        specials = rom.row("special_lists", row["specials"])["spells"]
        said = ["does nothing while dead, stone, toad or tiny, paralysed or asleep",
                f"runs when the battle may be run from, its level + 15 ({row['level'] + 15}) is below the lowest level in the party, and a number from 0 to 100 is not below its chance to evade",
                f"else, when a number from 0 to 100 is below {row['special_chance']}: one of its eight specials, by chance; in a boss battle the next in turn"]
        lines = [BscLine(0, "", "the rule of every monster (31:A732), with its own numbers", "turn")]
        for text in said[:3 if row["special_chance"] else 2]:
            lines.append(BscLine(len(lines), "", "  " + text, ""))
        for k, x in enumerate(specials if row["special_chance"] else ()):
            aim = rom.row("spells", x & 0x7F)["aim"]
            where = ("its own side" if aim & 0x80 else "the party") + (", all of them" if aim & 0x40 or x & 0x80 else ", one by chance")
            lines.append(BscLine(len(lines), f"{x:02x}", f"      {k + 1}: {tables.name('spells', x & 0x7F)}, at {where}", ""))
        lines.append(BscLine(len(lines), "", "  else it strikes a member by chance who is not dead, stone or up in a jump; confused, a monster", ""))
        return {"slot": slot}, lines

    def stepper(self, *_a, **_k):
        raise NotImplementedError("the monsters of this game have no scripts to step through")
