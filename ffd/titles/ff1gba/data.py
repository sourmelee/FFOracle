"""Final Fantasy of Final Fantasy I & II: Dawn of Souls for Game Boy Advance: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff1-gba.md``. Monsters, spells, maps, shops, chests, lines and
scripts keep the numbers of the older versions; things are counted anew in four lists, which have one number here: things of the story from
0, things from 100, weapons from 200, armour from 300 (hexadecimal). New are magic points, 99 levels and the dungeons of Soul of Chaos,
whose floors are maps from 135 on. Nothing here needs Tk.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property
from typing import Dict, List

from ..dawn import DawnGame, game_of as cartridge_game, spoken
from ..ff1wsc.data import ROOM, Ff1WscGame
from ..ffsentinel import tool
from ..origins import pil
from ..wsc_common import CHANCES, WORLD

KEY = "ff1-gba"
LABELS = {KEY: "Game Boy Advance"}
FIRST = tool("ff1_gba").FIRST              # kind of thing -> what is added to its number
KINDS = {"keys": "thing of the story", "items": "thing", "weapons": "weapon", "armour": "armour"}
CHAOS = 135                                # maps from here on are floors of Soul of Chaos
WANDERING, SHOPS_BY_DEPTH = 0xFFFF, range(40, 44)          # an element with this number opens the shop that belongs to the depth
_FREE = re.compile(r"\s*[0-9A-Fa-f]{1,3}\s*")              # a line that nobody says holds its own number
_FLOOR = re.compile(r" (B?\d+F?)$")


class Ff1GbaGame(DawnGame, Ff1WscGame):
    TOOL, PART, GENERATION = "ff1_gba", "First", "FF1"
    TEXTS = {"lines": "Lines of people and squares", "spells": "Names: spells and acts of monsters", "monsters": "Names: monsters", "classes": "Names: classes", "plans": "Names: places", "dungeons": "Names: dungeons of Soul of Chaos",
             "spells_told": "What a spell does"}

    def __init__(self, key, path, names=None, version=""):
        super().__init__(key, path, None, version or "USA")
        texts = {name: {"count": t["count"]} for name, t in self.book["texts"].items()}
        texts.update(plans={"count": self.book["maps"]["count"]}, spells_told={"count": texts["spells"]["count"]})
        self.book = {**self.book, "texts": {**texts, **{name: texts[name] for name in self.TEXTS}}}
        self.map_numbers = self.every_map = tuple(self.rom.maps())

    @cached_property
    def tables(self):
        from .tables import Ff1GbaTables
        return Ff1GbaTables(self)

    # ------------------------------------------------------------- text
    def own(self, name, i):
        rom = self.rom
        if name == "items":
            return spoken(rom.name(i), str, str)
        if name == "items_told":
            return spoken(rom.told_of(i), str, str)
        if name == "spells_told":
            return spoken(rom.told(i), str, str)
        if name == "plans":
            return spoken(rom.place(i), str, str)
        if name == "dungeons":
            return spoken(rom.text(name, i).replace("\n", " "), str, str)
        text = rom.text(name, i)
        if name == "lines" and _FREE.fullmatch(text):
            return ""
        return spoken(re.sub(r"^(<[0-9A-F]{2}>)?[MN]?(?=[A-Z])", "", text) if name == "spells" else text, str, str)

    @cached_property
    def things(self) -> List[int]:
        """The number of everything that has a name."""
        return [n for kind, first in FIRST.items() for n in range(first + 1, first + self.book["texts"][kind]["count"]) if self.rom.name(n)]

    def item(self, i: int) -> str:
        return self.own("items", i) if i else ""

    def act(self, i: int) -> str:
        """Row ``i`` of the spells: 65 to 101 are what monsters do, the last what things do."""
        if i < self.book["texts"]["spells"]["count"]:
            return self.own("spells", i)
        thing = self.done_by.get(i)
        return f"what {self.item(thing)} does" if thing else f"row {i}"

    @cached_property
    def done_by(self) -> Dict[int, int]:
        """Row of the spells -> the first thing that does it."""
        out = {}
        for i in range(1, self.rom.count("items")):
            if self.rom.does(i) is not None:
                out.setdefault(self.rom.does(i), FIRST["items"] + i)
        return out

    def texts(self, borrowed=True):
        some = lambda name: lambda: [self.own(name, i) for i in range(self.book["texts"][name]["count"])]
        return {"All text": lambda: [text for name in self.TEXTS for text in some(name)()], **{label: some(name) for name, label in self.TEXTS.items()}, "Names: things": lambda: [self.item(n) for n in self.things],
                "What a thing is": lambda: [self.own("items_told", n) for n in self.things]}

    @cached_property
    def there(self) -> Dict[str, Dict[int, tuple]]:
        """List of texts -> number here -> (list, number) on the Famicom, by way of the WonderSwan Color's numbers."""
        reader = tool("ff1_wsc")
        things = {self.rom.from_wsc(reader.thing_there(n)): ("names", n) for n in range(1, 0x6C) if reader.thing_there(n)}
        return {"items": {here: at for here, at in things.items() if here is not None}, "spells": {reader.spell_there(i): ("names", 0xB0 + i) for i in range(64)}, "monsters": {i: ("monsters", i) for i in range(128)},
                "classes": {c: ("names", 0xF0 + c) for c in range(12)}}

    # ------------------------------------------------------------- maps
    def area(self, number):
        if number == WORLD:
            return "World"
        found = self.rom.dungeon(number) if number >= CHAOS else None
        return self.own("dungeons", found[0]) if found else _FLOOR.sub("", self.own("plans", number))

    def place(self, number):
        """The cartridge's name of a map; a floor of Soul of Chaos has only that of its dungeon, so what is known of its depth is added."""
        if number == WORLD:
            return "World"
        if number >= CHAOS and self.rom.dungeon(number):
            depth = self.rom.depth(number)
            return f"{self.area(number)}, {f'always floor {depth}' if depth else 'a floor drawn by lot'}"
        return self.own("plans", number) + (f": {ROOM[number]}" if number in ROOM else "")

    def objects(self, number):
        """Exits, triggers, people and chests of a map or the world. Floors of Soul of Chaos get their chests by the depth: see the notes."""
        if number not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            for index, (kind, n, x, y, *more) in enumerate(self.rom.elements(number)[0]):
                at = {"x": x, "y": y, "index": index, "number": n}
                if kind == 2:
                    look, way, walks, lit = more
                    found["people"].append({**at, "look": look, "way": way, "walks": walks, "lit": bool(lit)})
                elif kind == 3:
                    found["chests"].append({**at, "chest": n})
                elif kind == 5:
                    found["triggers"].append({**at, "asked": True, "shops": list(SHOPS_BY_DEPTH) if n == WANDERING else [n]})
                elif kind == 1 and 0 < n < 500:
                    to, _looks, tx, ty, _kind = self.rom.way(number, n)
                    found["exits"].append({**at, "what": "way", "map": to, "to": (tx, ty)})
                elif kind == 1 and n in (0, 3998, 3999):
                    found["exits"].append({**at, "what": "back"})
                elif kind in (1, 4) and n:
                    found["triggers"].append({**at, "asked": kind == 4, **({"formation": n - 4500} if 4500 <= n < 5000 else {})})
            self._objects[number] = found
        return self._objects[number]

    @cached_property
    def fees(self):
        return {int(m): (kind, gil) for m, (kind, gil) in self.book["inns"]["maps"].items()}

    @cached_property
    def famicom(self):
        return {here: there for here, there in tool("ff1_wsc").places(tool("ff1_wsc").BOOK["maps"]).items()}

    def drawn(self, number):
        """A map with rooms is drawn as one sees it from inside them, since its people and chests stand there."""
        return self.drawn_map(number)

    def standing(self, number):
        for p in self.objects(number)["people"] if number != WORLD else ():
            if p["look"] < len(self.media.looks()):
                *_rest, courses = self.media.look(p["look"])
                steps = courses[p["way"]][2] if p["way"] < len(courses) else ()
                figure = self.media.look_images(p["look"])[steps[0][0] if steps else 0]
                if figure is not None:
                    yield p["x"], p["y"], pil(figure)

    def rate(self, number):
        return self.rom.rates(number)

    def notes(self, number):
        found, head = self.objects(number), self.rom.header(number)
        rows = self.rom.layer(number)
        lines = [f"{len(rows[0])} x {len(rows)} squares"]
        if number == WORLD:
            return lines + [f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits'] if 'map' in e})} maps", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        lines.append(f"picture set {head['tileset']}, music: song {self.song(number)}")
        if head["kind"] == 1:
            lines.append("rooms are shown open; the game shows them so to who stands inside")
        if number in self.fees:
            lines.append("{0}: {1} gil".format(*self.fees[number]))
        if number in self.famicom:
            lines.append(f"on the Famicom: map {self.famicom[number]}")
        if number >= CHAOS:
            floor = self.rom.floor(number)
            lines += ["one comes in at " + " or ".join(f"{x},{y}" for x, y in floor["ways"])] if floor["ways"] else []
            lines += ["places for chests: " + " ".join(f"{x},{y}" + ("r" if inside else "") for x, y, inside in floor["chests"]), "what they hold goes by the depth: Data Browser, Chests of Soul of Chaos"] if floor["chests"] else []
        rate, battles = self.rate(number), self.rom.battles(number)
        if battles:
            lines += ["", f"battles: {rate[0]} of 1024 at the first step,", f"growing to {rate[-1]} at the sixteenth:"] if rate else ["", "battles:"]
            for k, formations in enumerate(battles):
                lines += [self.tables.part(number, k, len(battles)) + ":"] if len(battles) > 1 else []
                lines += [f"  {n} of 64: {self.tables.formation_of(f)[0]} {self.tables.met(f)}" for f, n in zip(formations, CHANCES)]
        else:
            lines += ["", "no battles by chance"]
        fixed = sorted({t["formation"] for t in found["triggers"] if "formation" in t})
        return lines + [""] * bool(fixed) + [f"battle on a square: {self.tables.formation_of(f)[0]} {self.tables.met(f)}" for f in fixed]

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff1GbaEventService
        return Ff1GbaEventService(self)

    def ware(self, listed) -> tuple:
        """(table, number, name, gil) of one of the goods of a shop."""
        kind, n = listed
        if kind == "spells":
            return "spells", n, self.act(n), self.rom.row("spells", n)["price"]
        number = self.rom.number(kind, n)
        return "items", number, self.item(number), (self.rom.price(number) or (0, 0))[0]

    def shop(self, n):
        kind, goods = self.rom.shop(n)
        return f"{kind}: {', '.join(self.ware(x)[2] for x in goods)}"

    def holds(self, held) -> tuple:
        """(what it is in words, number of the thing or ``None``) of what a chest holds."""
        kind, value = held
        if kind == "gil":
            return f"{value} gil", None
        number = self.rom.number({"key": "keys", "thing": "items", "weapon": "weapons", "armour": "armour"}[kind], value)
        return (self.item(number), number) if value else ("nothing: an event gives what is in it", None)

    def chest(self, number):
        return self.holds(self.rom.chest(number))[0]

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table, row):
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        return {"monsters": ("monsters", f"monster{row.id:03d}"), "classes": ("characters", f"battle{row.id:02d}"), "weapons": ("effects", f"weapon{row.id:02d}")}.get(table)

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Entry of the list of songs, which the maps name, -> places, then battles."""
        out = defaultdict(list)
        add = lambda song, where: where in out[song] or out[song].append(where)
        for number in self.every_map:
            add(self.song(number), ROOM.get(number, self.area(number)))
        for song, battles in ((17, "battles"), (26, "battles 124, 125 and 127"), (27, "battles 120 and 122"), (28, "battle 123, the last"), (30, "battles 119 and 121")):
            if song in self.entries:
                add(self.entries[song], battles)
        return out

    songs = DawnGame.songs
    samples = DawnGame.samples


def game_of(data, key: str):
    return cartridge_game(data, key, Ff1GbaGame)
