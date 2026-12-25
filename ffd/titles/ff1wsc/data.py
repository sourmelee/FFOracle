"""Final Fantasy for the WonderSwan Color: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff1-wsc.md``. Maps keep the numbers of the cartridge: 0 is the
world, and four of the 124 are scenes that the program draws without a map. English is borrowed from the disc of Final Fantasy Origins,
which translates this version line by line, or else from the American cartridge of the Famicom version, and always marked; names of
places in round brackets are given here. Nothing here needs Tk.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from ..ff1nes.data import Ff1Game
from ..ffsentinel import tool
from ..origins import disc_path, first_area
from ..wsc_common import CHANCES, WORLD, WscGame, image, one_line

KEY = "ff1-wsc"
LABELS = {KEY: "WonderSwan Color"}
MAPS = 124
#: first map, last map -> name of the place, as the American cartridge's people call it. The cartridge's own names are Japanese
PLACES = {(1, 5): "Earth Cave", (6, 6): "Castle of ElfLand", (7, 16): "ElfLand", (17, 22): "Onrac", (23, 30): "Sunken Shrine", (31, 31): "Temple of Fiends",
          (32, 39): "Temple of Fiends, 2000 years ago", (40, 40): "Titan's Tunnel", (41, 46): "Gurgu Volcano", (47, 54): "Crescent Lake", (55, 55): "Sarda's Cave", (56, 57): "Coneria Castle",
          (58, 65): "Coneria", (66, 70): "Ice Cave", (71, 76): "Gaia", (77, 79): "Castle of Ordeal", (80, 82): "Mirage Tower", (83, 83): "Waterfall", (84, 85): "Cardia, Bahamut", (86, 86): "Cardia",
          (87, 87): "Dwarf Cave", (88, 88): "Astos's Castle", (89, 91): "Marsh Cave", (92, 96): "Floating Castle", (97, 97): "Matoya's Cave", (98, 105): "Pravoka", (106, 111): "Melmond", (112, 113): "Lefein",
          (114, 115): "the caravan", (116, 117): "Gaia", (118, 118): "scene: the bridge", (119, 119): "scene: the canal", (120, 120): "scene: the airship", (121, 121): "scene: the desert",
          (122, 122): "scene: the Sunken Shrine", (123, 123): "scene: the view"}
#: maps that are a room of the place, by what one does there
ROOMS = {"inn": (8, 18, 48, 59, 72, 99, 107), "weapons": (9, 49, 60, 100, 108), "armour": (10, 50, 61, 101, 109), "weapons and armour": (73,), "things": (11, 19, 51, 62, 74, 102, 115),
         "white magic": (12, 13, 20, 52, 63, 103, 110, 116), "black magic": (14, 15, 21, 53, 64, 104, 111, 117), "magic": (75, 113), "church": (16, 22, 54, 65, 76, 105)}
ROOM = {number: what for what, numbers in ROOMS.items() for number in numbers}
#: lines that say something else than the Famicom's of the same number (FFSentinel's page): the American words would be wrong here
REWRITTEN = (120, 125, 199, 240)
FIRST_SOUND = 62
#: list of texts -> number here -> number on the disc of Origins, where it is another; the other lists have the same numbers
OFFICIAL = {"classes": {**{c: c for c in range(6)}, **{c + 2: c for c in range(6, 12)}}, "states": {2: 5, 3: 4, 4: 3, 5: 2, 6: 1, 7: 0}, "shops": {i + 11: i for i in range(19)}}
OFFICIAL_LISTS = ("lines", "items", "spells", "monsters", "classes", "plans", "states", "items_told", "spells_told", "shops", "world")
CODES = {"FD 00": "[thing or sum]", "FD 01": "[number]", "FD 02": "[price]"}


class Ff1WscGame(WscGame):
    TOOL, LENDER, LENT_BY = "ff1_wsc", "NES", "the American cartridge of the Famicom version"
    TEXTS = {"lines": "Lines of people and squares", "items": "Names: things", "spells": "Names: spells", "monsters": "Names: monsters", "classes": "Names: classes", "plans": "Names: places", "states": "Names: states",
             "items_told": "What a thing is", "spells_told": "What a spell does", "classes_told": "What a class is", "shops": "Names: kinds of shops", "world": "Words on the map of the world", "menus": "Words of the menu", "settings": "What a setting does",
             "saves": "Loading and saving"}
    every_map = range(MAPS)

    @cached_property
    def tables(self):
        from .tables import Ff1WscTables
        return Ff1WscTables(self)

    # ------------------------------------------------------------- text
    def _lender(self, path):
        if self.official:
            return tool("ff1_psx").Disc(str(path))
        rom = tool("ff1_nes").Rom(str(path))
        return rom if rom.latin else None

    def own(self, name, i):
        if name in ("items", "spells", "monsters", "classes", "states", "plans"):
            return one_line(self.rom.plain(name, i))
        text = re.sub(r"<([0-9A-F ]+)>", lambda m: CODES.get(m[1], " "), self.rom.text(name, i))
        return one_line(text)

    @cached_property
    def there(self) -> Dict[str, Dict[int, tuple]]:
        """List of texts -> number here -> (list, number) on the Famicom."""
        reader, spells = tool("ff1_wsc"), {}
        for i in range(64):
            spells[reader.spell_there(i)] = "names", 0xB0 + i
        things = {reader.thing_there(n): ("names", n) for n in range(1, 0x6C) if reader.thing_there(n)}
        return {"items": things, "spells": spells, "monsters": {i: ("monsters", i) for i in range(128)}, "lines": {i: ("lines", i) for i in range(1, 256) if i not in REWRITTEN},
                "classes": {c + 2 * (c > 5): ("names", 0xF0 + c) for c in range(12)}}

    def _official(self, name, i):
        """The words of the disc of Origins for the same text, without what it left in Japanese or has no name for."""
        if name not in OFFICIAL_LISTS:
            return ""
        i = OFFICIAL.get(name, {}).get(i, None if name in OFFICIAL else i)
        if i is None or i >= tool("ff1_psx").BOOK["texts"][name]["count"]:
            return ""
        text = self.lender.text(name, i) if name in ("lines", "items_told", "spells_told", "shops", "world") else self.lender.plain(name, i)
        text = one_line(re.sub(r"<([0-9A-F ]+)>", lambda m: CODES.get(m[1], " "), text))
        return "" if re.search("[\u3040-\u30ff]", text) or text == "?" else text

    def english(self, name, i):
        if self.official:
            return self._official(name, i) if self.own(name, i) else ""
        at = self.there.get(name, {}).get(i)
        return self._english(*at) if at else ""

    def _english(self, name, i):
        """A text of the American cartridge. The small picture behind a name says in a word what kind of thing it is."""
        return re.sub(r"\[(\w+)\]", r"\1", Ff1Game._words(self.lender, name, i))

    def item(self, i: int) -> str:
        return self.said("items", i) if 0 <= i < 256 else ""

    def act(self, i: int) -> str:
        """Row ``i`` of the spells, from 1: 65 on are what monsters do, which has no name of its own here, 91 on three things."""
        if i < 65:
            return self.said("spells", i)
        if i > 90:
            return self.item((0x23, 0x24, 0x25)[i - 91])
        english = "" if self.lender is None else one_line(self.lender.spell(i)) if self.official else self._english("attacks", i - 65)
        return self.marked(f"act {i - 64}", english)

    # ------------------------------------------------------------- maps
    @cached_property
    def map_numbers(self) -> tuple:
        """The maps with a picture; the scenes without one are read in Script Tools only."""
        return tuple(m for m in self.every_map if self.rom.layout(m) and self.rom.header(m)[1] not in (46, 47))

    def area(self, number: int) -> str:
        return "World" if number == WORLD else first_area(number) if self.official else next(name for (first, last), name in PLACES.items() if first <= number <= last)

    def place(self, number: int) -> str:
        """The cartridge's name of a map, floor and all, and the place in English as given here."""
        own = self.own("plans", number)
        official = self._official("plans", number) if self.official else ""
        if official:
            return self.marked(own, official if number not in ROOM else f"{self.area(number)}, {official}")
        return f"{own} (World)" if number == WORLD else f"{own} ({self.area(number)}{', ' + ROOM[number] if number in ROOM else ''})"

    def shops_of(self, number: int, x: int) -> List[int]:
        """The shop for one who asks at ``x``: worked out by the program (F000:650D); the caravan has two, the second by a flag of the story."""
        found = [self.rom.shop_of(number, x, later) for later in ((False, True) if number == 115 else (False,))]
        return [s for s in found if s is not None]

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or the world."""
        if number not in self._objects:
            found, ways = {"exits": [], "triggers": [], "people": [], "chests": []}, self.rom.exits(number)
            for index, (kind, n, x, y, look, way, walks, lit) in enumerate(self.rom.elements(number)[0]):
                at = {"x": x, "y": y, "index": index, "number": n}
                if kind == 5:
                    found["people"].append({**at, "look": look, "way": way, "walks": walks, "lit": bool(lit)})
                elif kind == 1:
                    found["chests"].append({**at, "chest": n})
                elif kind == 0 and 0 < n < 3999:
                    to, tx, ty, _way, _lit = ways[n - 1]
                    found["exits"].append({**at, "what": "way", "map": to, "to": (tx, ty)} if to or number != WORLD and (tx or ty) else {**at, "what": "back"})
                elif n == 3999:
                    found["exits"].append({**at, "what": "back"})
                elif n:
                    shops = self.shops_of(number, x) if n == 4010 else []
                    found["triggers"].append({**at, "asked": kind == 2, **({"shops": shops} if shops else {}), **({"formation": n - 4500} if 4500 <= n < 5000 else {})})
            self._objects[number] = found
        return self._objects[number]

    def song(self, number: int) -> int:
        return self.rom.song(number)

    @cached_property
    def fees(self) -> Dict[int, tuple]:
        """Map -> ("inn" or "church", gil)"""
        return {m: (kind, gil) for m, kind, gil in self.rom.fees()}

    def draw(self, number):
        """A map with rooms is drawn as one sees it from inside them, since its people and chests stand there."""
        return self.media.map_image(number, self.rom.header(number)[3] == 1)

    def standing(self, number):
        if number != WORLD:
            rows = self.media.colours_of(number)[0]
            for p in self.objects(number)["people"]:
                row = rows.get(p["look"], 0xFF)
                if p["look"] != 0xFF and row != 0xFF:
                    ways = self.media.look(p["look"])[1]
                    yield p["x"], p["y"], image(self.media.figure(p["look"], p["way"] if p["way"] < len(ways) else 0), self.media.person_colours(row), clear=True)

    def rate(self, number: int) -> list:
        """Sixteen chances of 1024, one for each step since the last battle; none where a map has no battles."""
        return self.rom.rates(number) if number != WORLD else []

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        wide, high = self.rom.layout(number)[:2]
        found, head = self.objects(number), self.rom.header(number)
        if number == WORLD:
            return [f"{wide} x {high} squares", f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits']})} maps", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        lines = [f"{wide} x {high} squares", f"layout {head[0]}, picture set {head[1]}, music: song {self.song(number)}"]
        if head[3] == 1:
            lines.append("rooms are shown open; the game shows them so to who stands inside")
        lines.append("who steps off the place is back on the world")
        if number in self.fees:
            lines.append("{0}: {1} gil".format(*self.fees[number]))
        if number in self.famicom:
            lines.append(f"on the Famicom: map {self.famicom[number]}")
        rate = self.rate(number)
        if rate:
            lines += ["", f"battles: {rate[0]} of 1024 at the first step,", f"growing to {rate[-1]} at the sixteenth:", *(f"  {n} of 64: {self.tables.formation_of(f)[0]} {self.tables.met(f)}" for f, n in zip(self.rom.encounters(number), CHANCES))]
        else:
            lines += ["", "no battles by chance"]
        fixed = sorted({t["formation"] for t in found["triggers"] if "formation" in t})
        return lines + [""] * bool(fixed) + [f"battle on a square: {self.tables.formation_of(f)[0]} {self.tables.met(f)}" for f in fixed]

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff1WscEventService
        return Ff1WscEventService(self)

    def shop(self, n: int) -> str:
        kind, goods = self.rom.shop(n)
        return f"{self.book['shops']['kinds'][str(kind)]}: {', '.join(self.act(x) if kind in (4, 5) else self.item(x) for x in goods)}"

    def script(self, number: int) -> str:
        """The first line that the script of an element says, or what it is."""
        line = self.events.first(number)
        return self.short("lines", line) if line is not None else f"script {number}"

    def chest(self, number: int) -> str:
        kind, value = self.rom.chest(number)
        return f"{value} gil" if kind == "gil" else self.item(value) if kind == "thing" else "nothing: an event gives what is in it"

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        n = item["number"]
        if kind == "exits":
            return "back to where one came from" if "map" not in item else ("out to the world" if item["map"] == WORLD else f"way to {item['map']} {self.place(item['map'])}") + " at {},{}".format(*item["to"])
        if kind == "chests":
            return f"chest {n}: {self.chest(n)}"
        if kind == "triggers":
            if "shops" in item:
                return " / ".join(f"shop {s}: {self.shop(s)}" for s in item["shops"])
            if "formation" in item:
                return f"battle {item['formation']}: {self.tables.met(item['formation'])}"
            return f"{'asked' if item['asked'] else 'stepped on'}: {self.script(n)}"
        return f"look {item['look']:02X}{', seen inside only' if item['lit'] else ''}: {self.script(n) if n else 'says nothing'}"

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        return ("monsters", f"monster{row.id:03d}") if table == "monsters" else ("characters", f"battle{row.id:02d}") if table == "classes" else None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> the places whose maps have it, then the battles of the last enemies."""
        out = defaultdict(list)
        for number in self.every_map:
            place = ROOM.get(number, self.area(number))
            if place not in out[self.song(number)]:
                out[self.song(number)].append(place)
        for song, formations in ((17, "battles"), (26, "battles 124, 125 and 127"), (27, "battles 120 and 122"), (28, "battle 123, the last"), (30, "battles 119 and 121")):
            out[song].append(formations)
        return out

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file, each track once with its counted repeats."""
        return [{"number": n, "name": f"song{n:03d}", "title": "" if n < FIRST_SOUND else "a sound", "where": self.song_uses.get(n, []), "make": lambda n=n: self.sound.midi(n)} for n in range(self.sound.count)]


def american(data) -> Optional[str]:
    """The loaded American cartridge of Final Fantasy: in its own field, or as the Famicom edition itself."""
    lent, own = data.titles.get("ff1-names"), data.titles.get("ff1-nes")
    return lent.path if lent is not None else own.path if own is not None and own.version.startswith("USA") else None


def game_of(data, key: str) -> Optional[Ff1WscGame]:
    """The loaded game of the edition, shared by every view, or ``None``. It is read again when what lends its English comes or goes."""
    files = data.titles.get(key)
    if files is None:
        return None
    disc = disc_path(data)
    names = disc or american(data)
    game = getattr(files, "game", None)
    if game is None or game.names != names:
        files.game = Ff1WscGame(key, files.path, names, files.version, disc is not None)
    return files.game
