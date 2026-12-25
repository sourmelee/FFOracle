"""Final Fantasy for i-mode phones: the loaded dumps.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff1-imode.md``. The game is that of the WonderSwan Color written with
kanji: ``Rom`` answers as the reader of that cartridge, with numbers of things, maps, chests and shops of this version, and FFSentinel's ``wsc``
lists tell the partners. So the English of Final Fantasy Origins fits here too; it is borrowed and always marked. Nothing here needs Tk.
"""
from __future__ import annotations

import unicodedata
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from ..ff1wsc.data import Ff1WscGame, american
from ..ffsentinel import tool
from ..imode import FF1, ImodeGame, game_of as find
from ..origins import disc_path, first_area, pil
from ..wsc_common import WORLD, one_line

SHOP, INN, GO, BATTLE = 8, 9, 6, 7         # commands of the scripts that make a square a shop, an inn, a way or a battle
#: commands besides these leave a square an ordinary one that acts
_PLAIN = {0, 6, 16, 23, 24, 25, 26, 27, 28}
INSIDE_FROM = 14                           # squares from here on show the insides of rooms
KEPT_OUTSIDE = ((6, 31), (4, 63))          # but for these, by the set of squares


class Rom:
    """FFSentinel's reader of a dump, asked as if it were that of the WonderSwan Color."""
    b = b""

    def __init__(self, g):
        self.g, self.wsc = g, tool("ff1_wsc").Rom
        self.shops = [(kind, i) for kind in range(6) for i in range(g.count(g.book["shop_kinds"][str(kind)][0]))]
        self.starts, self.held = g.begins(), g.chests() if g.jar else []

    KINDS = {0: 1, 1: 2, 2: 3, 3: 5, 4: 4, 5: 6}           # kind of a shop here -> on the WonderSwan Color

    def count(self, table):
        return {"spells": 93, "spells_learnt": 64, "weapons": 40, "armour": 40, "weapons_worn": 40, "armour_worn": 40, "shops": len(self.shops)}.get(table) or self.g.count(table)

    def row(self, table, i):
        if table == "classes":
            return self.starts[i] if self.starts else {}
        g, source, first = self.g, table.removesuffix("_worn").removesuffix("_learnt"), 0
        if table == "spell_prices":
            return {"gil": g.row("spells", i + 1)["price"]}
        if source in ("weapons", "armour", "spells"):
            first = 1
        if table == "formations" and i >= g.count("formations"):
            return {name: 255 if name.startswith("monster") else 0 for name, _kind in g.book["tables"]["formations"]["fields"]}
        row = g.row(source, i + first)
        if table == "acts":                                 # an act counts from the first behind the spells there
            row.update({f"act_{k}": row[f"act_{k}"] - 65 for k in range(4) if row[f"act_{k}"] != 255})
        if table == "weapons":
            row = {{"look": "picture", "tint": "colours"}.get(k, k): v for k, v in row.items()}
        return {k: v for k, v in row.items() if k not in ("name", "told", "acts_row", *(("classes", "price") if table == "spells" else ()))}

    def record(self, table, i):
        first = table in ("weapons", "armour", "spells")
        if i + first >= self.g.count(table):
            return b""
        fixed = sum({"u8": 1, "u16": 2, "u32": 4}.get(kind, 0) for _name, kind in self.g.book["tables"][table]["fields"])
        return self.g.record(table, i + first)[-fixed:]     # without the texts before

    def formation(self, i):
        return self.wsc.formation(self, i)

    def acts(self, i):
        return self.wsc.acts(self, i)

    def classes_of(self, table, i):
        return self.wsc.classes_of(self, table, i)

    def price(self, i):
        return self.g.row("things", i)["price"] if 0 < i < self.g.count("things") else 0

    RISES = ("luck", "vitality", "intelligence", "agility", "strength", "hp")

    def levels(self, c):
        """As there: bits of what rises surely, bits of the levels of spells that gain a use."""
        return [(level, total, sum(1 << k for k, name in enumerate(self.RISES) if rises.get(name)), sum(1 << n - 1 for n in charges)) for level, total, rises, charges in self.g.levels_of(c)]

    def shop(self, i):
        kind, row = self.shops[i]
        return self.KINDS[kind], self.g.shop(kind, row)

    def chest(self, i):
        _m, _x, _y, thing, gil = self.held[i]
        return ("thing", thing) if gil is None else ("gil", gil)

    def pairs(self, name):
        """Shop or chest here -> on the Famicom, by way of the WonderSwan Color."""
        there = tool("ff1_wsc").places(tool("ff1_wsc").BOOK[name])
        here = {n: self.g.book["wsc"]["shops"].get(f"{kind} {row}") for n, (kind, row) in enumerate(self.shops)} if name == "shops" else dict(enumerate(self.g.book["wsc"]["chests"]))
        return {n: there[w] for n, w in here.items() if w in there}

    def famicom(self):
        there = tool("ff1_wsc").places(tool("ff1_wsc").BOOK["maps"])
        return {m: there[w] for m, w in enumerate(self.g.book["wsc"]["maps"]) if w in there}


class Ff1ImodeGame(ImodeGame, Ff1WscGame):
    TOOL = "ff1_imode"
    SONGS_FROM_WSC = 2
    TEXTS = {"lines": "Lines of people and squares", "items": "Names: things", "spells": "Names: spells", "monsters": "Names: monsters", "classes": "Names: classes", "places": "Names: places",
             "items_told": "What a thing is", "spells_told": "What a spell does", "classes_told": "What a class is"}
    OPENS = {0: "when the map opens"}

    def __init__(self, key, dumps, view, names=None, official=False):
        super().__init__(key, dumps, view, names, official)
        g, own = self.g, tool("ff1_imode").BOOK
        self.rom, self.partners_there = Rom(g), own["wsc"]
        count = {"lines": len(g.lines()), "items": g.count("things"), "spells": 65, "monsters": 128, "classes": 12, "places": g.count("places"), "items_told": g.count("things"), "spells_told": 65, "classes_told": 6}
        kinds = tool("ff1_wsc").BOOK["shops"]["kinds"]
        self.book = {**own, "texts": {name: {"count": n} for name, n in count.items()}, "shops": {"count": len(self.rom.shops), "kinds": kinds}, "chests": {"count": len(self.rom.held)},
                     "tables": {name: {**table, "count": self.rom.count(name)} for name, table in own["tables"].items()}}
        self.common_scripts = g.common()
        self.every_map = range(len(own["wsc"]["maps"]))

    def _reader_with_pictures(self):
        return None

    @property
    def map_numbers(self):
        return tuple(self.every_map)

    @cached_property
    def tables(self):
        from .tables import Ff1ImodeTables
        return Ff1ImodeTables(self)

    # ------------------------------------------------------------- text
    @cached_property
    def _lines(self) -> List[str]:
        return [text for _m, _i, text in self.g.lines()]

    def own(self, name, i):
        g = self.g
        if name == "lines":
            return self.words(self._lines[i])
        if name == "classes":
            found = g.class_names()
            return found[i] if found else f"class {i}"
        if name == "classes_told":
            return self.words(g.class_told(i))
        if name in ("spells", "spells_told") and i >= 65 or i < 0:
            return ""
        table = {"items": "things", "items_told": "things", "spells_told": "spells"}.get(name, name)
        return self.words(g.row(table, i)["told" if name.endswith("_told") else "name"].strip("\u3000 ")) if i < g.count(table) else ""

    def there_number(self, name, i) -> Optional[int]:
        """The number that a text has on the WonderSwan Color."""
        if name == "lines":
            return self.partners_there["lines"][i]
        if name in ("items", "items_told"):
            return self.g.thing_wsc(i) or None
        if name == "classes":
            return i + 2 * (i > 5)
        return i if name in ("spells", "spells_told", "monsters") else None

    def english(self, name, i):
        n = self.there_number(name, i)
        if n is None or not self.own(name, i):
            return ""
        if self.official:
            return self._official(name, n)
        at = self.there.get(name, {}).get(n)
        return self._english(*at) if at else ""

    def item(self, i):
        return self.said("items", i) if 0 < i < self.g.count("things") else ""

    def act(self, i):
        if i < 65:
            return self.said("spells", i)
        if i > 90:                                          # three things that heal
            return self.item({35: 1, 36: 2, 37: 3}[(0x23, 0x24, 0x25)[i - 91]])
        return super().act(i)

    # ------------------------------------------------------------- maps
    def area(self, number):
        there = self.partners_there["maps"][number]
        return "World" if number == WORLD else first_area(there) if self.official else super().area(there)

    def place(self, number):
        if number == WORLD:
            return "World"
        own = unicodedata.normalize("NFKC", one_line(self.g.place(number))) or f"map {number}"
        english = self._official("plans", self.partners_there["maps"][number]) if self.official else ""
        return self.marked(own, english) if english else f"{own} ({self.area(number)})"

    def draw(self, number):
        g, M = self.g, self.g.map(number)
        out, lit = g.tiles(number)
        rows = M.squares
        if lit is None:
            return self.laid(rows, [out])
        kept = {t for kind, t in KEPT_OUTSIDE if kind == M.head[0]}
        return self.laid([[t + 256 * (t >= INSIDE_FROM and t not in kept) for t in row] for row in rows], [out, lit])

    def drawn(self, number):
        return self.draw(number)

    def objects(self, number):
        """Ways, squares that act, people and chests. A square is told by the commands of its script."""
        if number not in self._objects:
            g, found = self.g, {"exits": [], "triggers": [], "people": [], "chests": []}
            M, shops = g.map(number), {pair: n for n, pair in enumerate(self.rom.shops)}
            for index, (x, y, n) in enumerate(M.triggers):
                commands = g.listing(M.scripts[n]) if n < len(M.scripts) else []
                ops = {op for _p, op, _v in commands}
                ways = [v for _p, op, v in commands if op == GO]
                at = {"x": x, "y": y, "index": index, "number": n, "script": n, "here": number}
                if len(ways) == 1 and ops <= _PLAIN:
                    found["exits"].append({**at, "what": "way", "map": ways[0][0], "to": (ways[0][1], ways[0][2])})
                    continue
                sells = [shops[tuple(v)] for _p, op, v in commands if op == SHOP and tuple(v) in shops]
                fights = [v[1] for _p, op, v in commands if op == BATTLE]
                sleeps = [tuple(v) for _p, op, v in commands if op == INN]
                found["triggers"].append({**at, "asked": False, **({"shops": sells} if sells else {}), **({"formation": fights[0]} if len(fights) == 1 and len(commands) <= 2 else {}), **({"inn": sleeps[0]} if sleeps else {})})
            for index, p in enumerate(M.people):
                found["people"].append({"x": p.x, "y": p.y, "index": index, "number": p.script, "script": p.script, "look": p.look, "colours": p.colours, "way": p.facing, "walks": p.walks, "there": p.there, "here": number})
            for n, (m, x, y, _thing, _gil) in enumerate(self.rom.held):
                if m == number:
                    found["chests"].append({"x": x, "y": y, "index": n, "number": n, "chest": n})
            self._objects[number] = found
        return self._objects[number]

    def song(self, number):
        """The first song that the script of the map's opening plays."""
        scripts = self.g.map(number).scripts
        return next((v[0] for _p, op, v in (self.g.listing(scripts[0]) if scripts else ()) if op == 23), None)

    @cached_property
    def fees(self):
        """Map -> [("inn" or "church", gil)]"""
        out = defaultdict(list)
        for number in self.every_map[1:]:
            for t in self.objects(number)["triggers"]:
                if "inn" in t:
                    kind, row = t["inn"]
                    found = ("inn", "church")[kind], self.g.row("inns", row)["inn" if kind == 0 else "church"]
                    if found not in out[number]:
                        out[number].append(found)
        return dict(out)

    def rate(self, number):
        return []

    def row_of(self, number) -> Optional[int]:
        """The row of the groups of formations of a map, or ``None`` where nobody attacks."""
        row = self.g.map(number).head[4]
        return row if row != 255 and number != WORLD else None

    def standing(self, number):
        if number != WORLD:
            for p in self.objects(number)["people"]:
                file = self.g.pictures("common_npc")[p["look"]] if p["look"] < len(self.g.pictures("common_npc")) else None
                if file is not None and file.frames:
                    course = file.courses.get(p["way"]) or [(min(file.frames), 1)]       # the first step of the way one looks
                    drawn = file.drawn(course[0][0], p["colours"])
                    if drawn:
                        yield p["x"], p["y"], pil(drawn[0])

    def notes(self, number):
        M, head = self.g.map(number), self.g.map(number).head
        wide, high = len(M.squares[0]), len(M.squares)
        found = self.objects(number)
        if number == WORLD:
            return [f"{wide} x {high} squares", f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits']})} maps", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        lines = [f"{wide} x {high} squares", f"set of squares {head[0]}, colours {head[1]}" + (f", rooms in {head[2]}" if head[0] > 1 else ""), f"music: song {self.song(number)}", f"on the WonderSwan Color: map {self.partners_there['maps'][number]}"]
        if number in self.famicom:
            lines.append(f"on the Famicom: map {self.famicom[number]}")
        lines += [f"{kind}: {gil} gil" for kind, gil in self.fees.get(number, ())]
        row = self.row_of(number)
        if row is None:
            return lines + ["", "no battles by chance"]
        return lines + ["", f"battles, row {row}, each as likely as the others:", *(f"  {self.tables.formation_of(f)[0]} {self.tables.met(f)}" for f in self.g.row("groups", row).values())]

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff1ImodeEventService
        return Ff1ImodeEventService(self)

    def script(self, number, m):
        """The first line that script ``number`` of map ``m`` says, or what it is."""
        line = self.events.first((m, number))
        return self.short("lines", line) if line is not None else f"script {number}"

    def line(self, kind, item):
        if kind == "exits":
            return ("out to the world" if item["map"] == WORLD else f"way to {item['map']} {self.place(item['map'])}") + " at {},{}".format(*item["to"])
        if kind == "chests":
            return f"chest {item['number']}: {self.chest(item['number'])}"
        m = item["here"]
        if kind == "triggers":
            if "shops" in item:
                return " / ".join(f"shop {s}: {self.shop(s)}" for s in item["shops"])
            if "inn" in item:
                return f"{('inn', 'church')[item['inn'][0]]}, {self.g.row('inns', item['inn'][1])['inn' if item['inn'][0] == 0 else 'church']} gil"
            if "formation" in item:
                return f"battle {item['formation']}: {self.tables.met(item['formation'])}"
            return f"stepped on: {self.script(item['number'], m)}"
        says = item["number"] < len(self.g.map(m).scripts) and self.events.lines((m, item["number"]))
        return f"look {item['look']}: {self.script(item['number'], m) if says else 'says nothing'}"

    # --------------------------------------------------------- pictures
    def pictures(self, kind):
        from .pictures import pictures
        return pictures(self, kind)

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        out = defaultdict(list)
        for number in self.every_map:
            for song in self.events.songs_of(number):
                if self.area(number) not in out[song]:
                    out[song].append(self.area(number))
        return out


def game_of(data, key: str = FF1, view: Optional[str] = None) -> Optional[Ff1ImodeGame]:
    disc = disc_path(data)
    return find(data, FF1, Ff1ImodeGame, view, (disc or american(data), disc is not None))

