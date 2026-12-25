"""Final Fantasy II for i-mode phones: the loaded dumps.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff2-imode.md``. The maps are those of the WonderSwan Color, the numbers
of monsters, prices and chests those of *Dawn of Souls*, and the lines were written anew, with kanji. ``Rom`` answers as the reader of the older
cartridge does. English is borrowed from the disc of Final Fantasy Origins and always marked: names by their numbers, lines where FFSentinel
found the line that says the same. Nothing here needs Tk.
"""
from __future__ import annotations

import unicodedata
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from ..ff2wsc.data import ACTS, MONSTERS, NAMED_ACTS, SPELL_NAMES, Ff2WscGame
from ..ffsentinel import tool
from ..imode import FF2, ImodeGame, game_of as find
from ..origins import disc_path, pil, second_area
from ..wsc_common import CHANCES, WORLD, one_line

GO, BATTLE, SHOP, INN, SANCTUARY, SONG = 4, 5, 6, 7, 8, 22             # commands of the scripts
NUMBER, VALUE, POP, SUM, WHEN, JUMP, ENDS, AGAIN = 12, 13, 14, 15, 16, 17, 18, 29
#: commands that leave a square nothing but a way
_PLAIN = {0, 4, 12, 13, 15, 16, 17, 18, 22, 23, 43}
ACT_NAMES = 30                             # acts of monsters that have a name; the rows of spells behind them have none
#: floor of a map -> what one does there
ROOMS = {12: "inn", 13: "things", 14: "weapons", 15: "armour", 16: "magic", 17: "sanctuary", 18: "pub", 19: "passage", 20: "library"}
PLACES = 754                               # the texts from here on are names of places


def reached(commands, number: int) -> list:
    """The commands of a script that can run on map ``number``. Maps that share a layout share its scripts, which ask where one is."""
    at = {place: k for k, (place, _op, _v) in enumerate(commands)}
    todo, seen, out = [(0, ())], set(), set()
    while todo:
        k, stack = todo.pop()
        if (k, stack) in seen or k is None or k >= len(commands):
            continue
        seen.add((k, stack))
        out.add(k)
        _place, op, v = commands[k]
        if op in (NUMBER, VALUE):
            stack += (v[0] if op == NUMBER else number if v == [0] else None,)
        elif op == SUM:
            (a, b), stack = stack[-2:] if len(stack) > 1 else (None, None), stack[:-2]
            stack += (None if None in (a, b) or v[0] not in (4, 5) else int((a == b) == (v[0] == 4)),)
        elif op == POP:
            stack = stack[:-1]
        elif op in (WHEN, AGAIN):
            known, stack = (stack[-1] if stack else None, stack[:-1]) if op == WHEN else (None, stack)
            if known != 0:
                todo.append((at.get(v[0]), stack))
            if known:
                continue
        elif op == JUMP:
            todo.append((at.get(v[0]), stack))
            continue
        elif op in (0, ENDS):
            continue
        todo.append((k + 1, stack))
    return [commands[k] for k in sorted(out)]


class Rom:
    """FFSentinel's reader of a dump, asked as if it were that of the WonderSwan Color."""
    b = b""

    def __init__(self, g):
        self.g, self.wsc = g, tool("ff2_wsc").Rom
        self.book = tool("ff2_wsc").BOOK
        self.held = g.chests()
        self.people = g.members()

    def count(self, table):
        return {"spells": self.g.count("spells") - 1, "ranks": 128, "ready_first": 128, "world_zones": 128, "gil": 16, "party": len(self.people), "chests": len(self.held)}.get(table) or self.g.count(table)

    def row(self, table, i):
        g = self.g
        if table == "ranks":
            return {"rank": g.row("monsters", i)["rank"]}
        if table == "ready_first":
            return {"chance": g.row("monsters", i)["ready_first"]}
        if table == "world_zones":
            return {"group": g.row("zones", i & 63)["group_later" if i > 63 else "group"]}
        if table == "gil":
            return {"gil": (g.gil["rewards"] or ["an unknown sum of"] * 16)[i]}
        row = g.row(table, i + (table == "spells"))
        if table == "monsters":
            row["rows_of_colours"] = row["colours"]
        if table == "spells":                               # what the older versions have in place of the four numbers of the show
            row.update(colours=0, look=0xFF, picture=row["show"])
        return {k: v for k, v in row.items() if k not in ("name", "told", "told_more")}

    def record(self, table, i):
        return self.g.record(table, i + (table == "spells"))

    def formation(self, i, other=False):
        return self.wsc.formation(self, i, other)

    def sale(self, i):
        return self.g.row("things", i)["price"] if 0 < i < self.g.count("things") else 0

    def shop(self, i):
        """What the shop deals in is not told by a number here."""
        return 0, [(x, 2 * self.sale(x)) for x in self.g.row("shops", i).values() if x]

    def chest(self, i):
        _m, _x, _y, thing, gil = self.held[i]
        return ("gil", gil) if thing is None else ("guarded" if self.g.guard(i) is not None else "thing", thing)

    def member(self, i):
        m = self.people[i]
        right, left, head, body, arms, *things = m["worn"]
        return {"who": m["who"] & 0x3F, "name": m["name"], "left_handed": bool(m["who"] & 0x80), "front_row": not m["who"] & 0x40, "hp": m["hp"][0], "most_hp": m["hp"][1], "mp": m["mp"][0], "most_mp": m["mp"][1],
                **dict(zip(("strength", "agility", "stamina", "intelligence", "spirit", "magic_power"), m["numbers"])), "right": right, "left": left, "head": head, "body": body, "arms": arms, "things": things,
                "spells": [(v, m["spell_levels"][k] >> 8) for k, v in enumerate(m["spells"]) if v], "weapons": {k: v >> 8 for k, v in enumerate(m["weapon_levels"]) if v >> 8 > 1},
                "evasion": (m["evade_levels"][0] >> 8) + 1, "magic_defence": (m["evade_levels"][1] >> 8) + 1, "spare": m["spare"]}

    def famicom(self):
        return self.wsc.famicom(self)

    def place(self, m, x=0, y=0):
        return self.g.place(m, x, y)

    def chance(self, m):
        r = self.g.row("maps", m)
        return r["battle_chance"] if r["group"] != 255 else 0, r["group"]


class Ff2ImodeGame(ImodeGame, Ff2WscGame):
    TOOL = "ff2_imode"
    SONGS_FROM_WSC = 1
    TEXTS = {"texts": "Names, what things are, and words of the menus", "lines": "Lines of people and scenes"}
    OPENS = {0: "when the map is entered", 1: "once the map is seen", 2: "after a night at the inn"}
    SHOPS: Dict[int, int] = {}

    def __init__(self, key, dumps, view, names=None, official=False):
        super().__init__(key, dumps, view, names, official)
        g, own = self.g, tool("ff2_imode").BOOK
        self.partners_there = own
        self.book = {**own, "texts": {"texts": {"count": len(g.texts)}, "lines": {"count": len(g.lines())}}}
        self.common_scripts = g.common()
        self.every_map = range(g.count("maps"))

    def _reader(self):
        return Rom(self.g)

    def _reader_with_pictures(self):
        return None

    @property
    def map_numbers(self):
        return tuple(self.every_map)

    @cached_property
    def tables(self):
        from .tables import Ff2ImodeTables
        return Ff2ImodeTables(self)

    # ------------------------------------------------------------- text
    def member_name(self, n):
        return self.rom.people[n]["name"] if n < 9 else f"[member {n}]"

    @cached_property
    def _lines(self) -> List[str]:
        return [text for _m, _i, text in self.g.lines()]

    def own(self, name, i):
        """``names`` and ``told`` are lists of the WonderSwan Color, which the tables here ask by its numbers."""
        g = self.g
        if name == "lines":
            return self.words(self._lines[i])
        if name == "texts":
            return self.words(g.texts[i]).strip()
        if name == "told":
            return self.words(g.said("spells", i - SPELL_NAMES + 1, "told") if i >= SPELL_NAMES else g.said("things", i, "told_long") if i < g.count("things") else "")
        if name == "names":
            return self.words(g.monster(i - MONSTERS) if MONSTERS <= i < ACTS else g.spell(i - SPELL_NAMES + 1 if i < MONSTERS else i - ACTS + NAMED_ACTS + 1) if i >= SPELL_NAMES else g.name(i)).strip()
        return ""

    @cached_property
    def _of_text(self) -> Dict[int, tuple]:
        """Number of a text -> (list, number) of the same on the WonderSwan Color."""
        g, out = self.g, {}
        for i in range(1, min(SPELL_NAMES, g.count("things"))):
            r = g.row("things", i)
            out.setdefault(r["name"], ("names", i))
            out.setdefault(r["told_long"], ("told", i))
        for i in range(128):
            out.setdefault(g.row("monsters", i)["name"], ("names", MONSTERS + i))
        for i in range(1, NAMED_ACTS + ACT_NAMES + 1):
            r = g.row("spells", i)
            at = SPELL_NAMES + i - 1 if i <= NAMED_ACTS else ACTS + i - 1 - NAMED_ACTS
            out.setdefault(r["name"], ("names", at))
            if i <= NAMED_ACTS:
                out.setdefault(r["told"], ("told", at))
        for m in self.every_map:
            place = g.row("maps", m)["place"]
            if place != 255:
                out.setdefault(PLACES + place, ("map", m))
        return out

    def there_number(self, name, i) -> Optional[int]:
        return self.partners_there["lines_from_wsc"][i] if name == "lines" else i

    def english(self, name, i):
        if not self.own(name, i):
            return ""
        if name == "texts":
            name, i = self._of_text.get(i, ("", 0))
            if name == "map":
                return second_area(self.lender.place(i)) if self.official else ""
            if not name:
                return ""
        elif name == "lines":
            i = self.there_number(name, i)
            if i is None:
                return ""
        return self._official(name, i) if self.official else super().english(name, i) if name != "lines" else ""

    def item(self, i):
        if i == SPELL_NAMES:                                # one more thing than there, under the number that a spell has there
            return self.words(self.g.name(i)).strip()
        return self.said("names", i) if 0 < i < SPELL_NAMES else ""

    def texts(self, borrowed=True):
        read, g = self.said if borrowed else self.own, self.g
        some = lambda name, numbers: lambda: [read(name, i) for i in numbers]
        texts, lines = range(len(g.texts)), range(len(self._lines))
        named = {i for i in self._of_text if i}
        return {"All text": lambda: [read("texts", i) for i in texts] + [read("lines", i) for i in lines], self.TEXTS["lines"]: some("lines", lines),
                "Names: things, people, words": some("names", range(SPELL_NAMES)), "Names: spells and what is done in battle": some("names", [*range(SPELL_NAMES, SPELL_NAMES + NAMED_ACTS), *range(ACTS, ACTS + ACT_NAMES)]),
                "Names: monsters": some("names", range(MONSTERS, MONSTERS + 128)), "What a thing, word or spell is": some("told", range(SPELL_NAMES + NAMED_ACTS)), "Names of places": some("texts", sorted(i for i in named if self._of_text[i][0] == "map")),
                "Words of battles and of the menus": some("texts", [i for i in texts if i not in named])}

    # ------------------------------------------------------------- maps
    def there(self, number: int) -> int:
        """The same map on the WonderSwan Color: two are exchanged."""
        return self.partners_there["maps_from_wsc"].get(str(number), number)

    def area(self, number):
        return "World" if number == WORLD else super().area(self.there(number))

    def room(self, number):
        return ROOMS.get(self.g.row("maps", number)["floor"], "")

    def place(self, number):
        if number == WORLD:
            return "World"
        own = unicodedata.normalize("NFKC", one_line(self.g.place(number)))
        if self.official:
            return self.marked(own or f"map {number}", self.lender.place(self.there(number)))
        return f"{own or f'map {number}'} ({self.area(number)}{', ' + self.room(number) if self.room(number) else ''})"

    def drawn(self, number):
        g = self.g
        return self.laid([[t & 127 for t in row] for row in g.map(number).squares], [g.tiles(number)])

    def used(self, number):
        return None

    def objects(self, number):
        if number not in self._objects:
            g, found = self.g, {"exits": [], "triggers": [], "people": [], "chests": []}
            M = g.map(number)
            for index, (x, y, n) in enumerate(M.triggers):
                commands = reached(g.listing(M.scripts[n]), number) if 0 <= n < len(M.scripts) else []
                at = {"x": x, "y": y, "index": index, "script": n if n >= 0 else None, "here": number}
                ways = [v for _p, op, v in commands if op == GO]
                if len(ways) == 1 and {op for _p, op, _v in commands} <= _PLAIN:
                    found["exits"].append({**at, "what": "way", "map": ways[0][0], "to": (ways[0][1], ways[0][2])})
                    continue
                sells = [v[0] for _p, op, v in commands if op == SHOP]
                does = next((word for op, word in ((INN, "inn"), (SANCTUARY, "sanctuary")) if op in {op for _p, op, _v in commands}), "")
                found["triggers"].append({**at, **({"shops": sells} if sells else {}), **({"service": does} if does else {})})
            for index, p in enumerate(M.people):
                commands = reached(g.listing(M.scripts[p.script]), number) if p.script < len(M.scripts) else []
                sells = [v[0] for _p, op, v in commands if op == SHOP]
                found["people"].append({"x": p.x, "y": p.y, "index": index, "look": p.look, "colours": p.colours, "way": p.facing, "walks": p.walks, "flag": p.flag, "script": p.script if commands else None, "here": number, "serves": None, **({"shops": sells} if sells else {})})
            for n, (m, x, y, _thing, _gil) in enumerate(self.rom.held):
                if m == number:
                    found["chests"].append({"x": x, "y": y, "chest": n, "number": n})
            self._objects[number] = found
        return self._objects[number]

    def standing(self, number):
        if number != WORLD:
            files = self.g.pictures("figures")
            for p in self.objects(number)["people"]:
                file = files[p["look"]] if 0 <= p["look"] < len(files) else None
                if file is not None and file.frames:
                    course = file.courses.get(p["way"]) or file.courses.get(0) or [(min(file.frames), 1)]
                    drawn = file.drawn(course[0][0], p["colours"])
                    if drawn:
                        yield p["x"], p["y"], pil(drawn[0])

    def song(self, number):
        return self.g.row("maps", number)["song"]

    def fights(self, number):
        return (*self.rom.chance(number), self.g.row("maps", number)["ground"])

    def notes(self, number):
        M, r, found = self.g.map(number), self.g.row("maps", number), self.objects(number)
        size = f"{len(M.squares[0])} x {len(M.squares)} squares"
        if number == WORLD:
            return [size, f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits']})} maps", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        same = [m for m in self.every_map if m != number and self.g.row("maps", m)["layout"] == r["layout"]]
        lines = [size, f"layout {r['layout']}, set of squares {r['squares']}", f"music: song {r['song']}"] + ([f"the same layout: map{'s' if len(same) > 1 else ''} {', '.join(map(str, same[:6]))}" + (" ..." if len(same) > 6 else "")] if same else [])
        if number in self.famicom:
            lines.append(f"on the Famicom: map {self.famicom[number]}")
        lines.append(f"ground behind a battle: {r['ground']}")
        chance, row, _ground = self.fights(number)
        if chance:
            return lines + ["", f"a battle at a step in {chance} of 255 cases (row {row}):", *(f"  {n} of 64: {self.tables.formation_of(f, row)[0]} {self.tables.met(f, row)}" for f, n in zip(self.rom.row("groups", row).values(), CHANCES))]
        return lines + ["", "no battles by chance"]

    @cached_property
    def famicom(self):
        """Map here -> the map of the Famicom that is the same place."""
        there = self.rom.famicom()
        return {m: there[self.there(m)] for m in self.every_map if self.there(m) in there}

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff2ImodeEventService
        return Ff2ImodeEventService(self)

    def says(self, item) -> str:
        start = item["here"], item["script"]
        if item["script"] is None:
            return "says nothing"
        line = self.events.first(start)
        return self.short("lines", line) if line is not None else f"script {item['script']}"

    def line(self, kind, item):
        if kind == "chests":
            return f"chest {item['chest']}: {self.chest(item['chest'])}"
        if kind == "exits":
            return super().line(kind, item)
        if "shops" in item:
            return " / ".join(f"shop {s}: {self.tables.goods(s)}" for s in item["shops"])
        if kind == "triggers":
            return item["service"] if "service" in item else f"stepped on: {self.says(item)}"
        return f"while flag {item['flag']} is set, {'nobody is seen' if item['look'] < 0 else 'look %d' % item['look']}: {self.says(item)}"

    def chest(self, number):
        kind, value = self.rom.chest(number)
        return f"{value if value is not None else 'a sum of'} gil" if kind == "gil" else self.item(value) + (f", then a battle: {self.tables.name('formations', self.g.guard(number))}" if kind == "guarded" else "")

    # --------------------------------------------------------- pictures
    def pictures(self, kind):
        from .pictures import pictures
        return pictures(self, kind)

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self):
        out = defaultdict(list)
        for number in self.every_map:
            if self.area(number) not in out[self.song(number)]:
                out[self.song(number)].append(self.area(number))
        for number in self.every_map:
            for song in self.events.songs_of(number):
                if f"scene: {self.area(number)}" not in out[song]:
                    out[song].append(f"scene: {self.area(number)}")
        return out


def game_of(data, key: str = FF2, view: Optional[str] = None) -> Optional[Ff2ImodeGame]:
    disc, names = disc_path(data), data.titles.get("ff2-names")
    return find(data, FF2, Ff2ImodeGame, view, (disc or (names.path if names is not None else None), disc is not None))
