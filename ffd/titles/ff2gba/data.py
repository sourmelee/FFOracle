"""Final Fantasy II of Final Fantasy I & II: Dawn of Souls for Game Boy Advance: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff2-gba.md``. The program is new, its data are those of Final
Fantasy Origins with the same numbers of things, monsters, maps, chests and rows, so this edition is that one's with other files behind it.
What is new stands behind: the monsters, formations, maps and scripts of Soul of Rebirth. Nothing here needs Tk.
"""
from __future__ import annotations

from collections import defaultdict
from functools import cached_property
from typing import Dict, List

from ..dawn import DawnGame, game_of as cartridge_game, once, spoken
from ..ff2psx.data import PEOPLE as PSX_PEOPLE, Ff2PsxGame
from ..ff2wsc.data import CHEST, DOOR, OUT, SERVE, Ff2WscGame, line_lists
from ..ffsentinel import tool
from ..origins import pil, second_area
from ..wsc_common import CHANCES, WORLD

KEY = "ff2-gba"
LABELS = {KEY: "Game Boy Advance"}
PEOPLE = tool("ff2_gba").Rom.psx_script(PSX_PEOPLE)      # the first script of a person
FIRST_NEW_MAP = 344                        # maps from here on belong to Soul of Rebirth, but for one
NEW_SHOPS, FIRST_SELLER = 0x100, 0xC0
SELLS = tool("ff2_gba").Rom.psx_script(PSX_PEOPLE + 186)      # the script of everybody who sells: the shop is his number less 192
#: ways that the program follows itself: the reader's word -> what this edition calls it
STANDS_FOR = {"door": DOOR, "chest": CHEST, "person 195": PEOPLE + 195}
#: what a name of a map ends in when it is one room of the place
ROOMS = {" Inn": "inn", " Item Shop": "things", " Weapon Shop": "weapons", " Armor Shop": "armour", " Magic Shop": "magic", " Sanctuary": "sanctuary", " Pub": "pub"}


class Ff2GbaGame(DawnGame, Ff2PsxGame):
    TOOL, PART, GENERATION = "ff2_gba", "Second", "FF2"
    TEXTS = {"lines": "All text", "things": "Names: things", "spells": "Names: spells", "monsters": "Names: monsters", "acts": "Names: what monsters do", "places": "Names: places", "keywords": "Names: words",
             "states": "Names: states", "told": "What a thing, word or spell is"}
    SERVE = {PEOPLE + (script & 0x7FFF): who for script, who in SERVE.items()}
    SELLS, STANDS_FOR = SELLS, STANDS_FOR
    #: number of who sells -> shop; those of the new shops are the older ones' of the ferry and others, so they get numbers of their own here
    SHOPS = {**Ff2PsxGame.SHOPS, **{NEW_SHOPS + i: i for i in range(28, 42)}}

    def __init__(self, key, path, names=None, version=""):
        Ff2WscGame.__init__(self, key, path, None, version or "USA")
        book = self.book
        count = {**{name: listed["count"] for name, listed in book["names"].items() if isinstance(listed, dict)}, **{name: listed[1] for name, listed in book["texts"]["lists"].items()}, "lines": book["texts"]["count"], "spells": 40}
        self.book = {**book, "commands": self.rom.book["commands"], "texts": {name: {"count": count[name]} for name in self.TEXTS}}
        self.map_numbers = self.every_map = tuple(self.rom.maps())

    def _reader(self):
        return self.media                                  # one reader for all: its records are those of the tables too

    @cached_property
    def tables(self):
        from .tables import Ff2GbaTables
        return Ff2GbaTables(self)

    # ------------------------------------------------------------- text
    def own(self, name, i):
        text = self.rom.string(i) if name == "lines" else self.rom.text(name, i)
        return self._spoken(once(text) if name == "told" else text)

    def _spoken(self, text):
        return spoken(text, lambda n: f"[member {n}]", lambda n: self.rom.text("keywords", (n - 17) % 15))

    def item(self, i: int) -> str:
        return self.own("things", i) if 0 <= i < self.book["texts"]["things"]["count"] else ""

    def texts(self, borrowed=True):
        """The lists of the older versions under their labels, then what is new."""
        read = lambda name: lambda: [self.own(name, i) for i in range(self.book["texts"][name]["count"])]
        old = {label: [self.line_of_wsc(i) for i in numbers] for label, numbers in line_lists().items()}
        lines = lambda numbers: lambda: [self.own("lines", i) if i is not None else "" for i in numbers]
        return {"All text": read("lines"), **{label: lines(numbers) for label, numbers in old.items()}, "Lines that are new here": lambda: [self.own("lines", i) for i in self.new_lines],
                **{label: read(name) for name, label in self.TEXTS.items() if name != "lines"}, "Words of a battle and of the menus": lines(range(425))}

    def line_of_wsc(self, i):
        """The number here of a line of the WonderSwan Color, or ``None``."""
        there = tool("ff2_psx").Disc.wsc_line(i)
        return None if there is None else self.rom.psx_line(there)

    @cached_property
    def new_lines(self) -> List[int]:
        """Lines that scripts of this version say and no older version has. (Many messages hold a developer's name for them in place of words.)"""
        old = {number for a, z, add in self.book["lines_from_psx"] for number in range(a + add, z + add + 1)}
        first = self.text_place["lines"]
        return sorted({n - first for e in self.events.by_number.values() for _op, _text, links in e["scripts"] for kind, n in links if kind == "dialogue"} - old)

    # ------------------------------------------------------------- maps
    def place(self, number):
        return "World" if number == WORLD else self.rom.place(number)

    def area(self, number):
        """The place without the floor or the room."""
        return "World" if number == WORLD else second_area(next((name[:-len(end)] for name in [self.rom.place(number)] for end in ROOMS if name.endswith(end)), self.rom.place(number)))

    def room(self, number):
        return next((word for end, word in ROOMS.items() if self.rom.place(number).endswith(end)), "")

    def ways(self, number):
        return [(kind, x, y, OUT if what.startswith("to a map") else self.STANDS_FOR.get(what, what), value, place) for kind, x, y, what, value, place in self.rom.ways(number)[0]]

    def serves(self, who, script):
        if script == self.SELLS:
            return who if who in Ff2PsxGame.SHOPS else NEW_SHOPS + who - FIRST_SELLER
        return self.SERVE.get(script)

    def chest(self, number):
        kind, value = self.rom.chest(number)
        return f"{value} gil" if kind == "gil" else self.item(value) + (f", then a battle: {self.tables.name('formations', self.tables.guard_of(number))}" if kind == "guarded" else "")

    def drawn(self, number):
        return self.drawn_map(number)

    def used(self, number):
        """Layouts lent by an older map leave squares empty that people and ways stand on."""
        found = super().used(number)
        places = [(item["x"] + 1, item["y"] + 1) for items in self.objects(number).values() for item in items] if found else ()
        return tuple(max(x) for x in zip(found, *places)) if found else None

    def standing(self, number):
        rows = self.media.rows_of(number) if number != WORLD else ()
        for p in self.objects(number)["people"] if rows else ():
            if p["look"] is not None and p["x"] + p["y"] and p["look"] < len(self.media.looks()) and p["row"] < 16:     # some wait in the corner until a scene calls them
                yield p["x"], p["y"], self.frames("look", p["look"], rows[p["row"]])[0]

    def song(self, number):
        """The entry of the cartridge's list of songs, ``None`` for a map without one."""
        return self.rom.song_entry(number)

    def fights(self, number):
        return (*self.rom.chance(number), self.rom.header(number)["ground"])

    def notes(self, number):
        found, head = self.objects(number), self.rom.header(number)
        if number == WORLD:
            return ["256 x 256 squares", f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits']})} maps", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        used = self.used(number) or (48, 48)
        lines = ["48 x 48 squares" + (f", of which {used[0]} x {used[1]} are used" if used != (48, 48) else ""), f"music: song {self.song(number)}" if self.song(number) is not None else "no music of its own"]
        lines += [f"on the Famicom: map {self.famicom[number]}"] if number in self.famicom else [self.new_map(number)] if number >= FIRST_NEW_MAP else []
        lines += [f"drawn from the layout of an older map: {head['lower'] & 0x3FFF}"] if head["lower"] & 0x8000 else []
        chance, row, ground = self.fights(number)
        lines.append(f"ground behind a battle: {ground}")
        if chance:
            return lines + ["", f"a battle at a step in {chance} of 256 cases (row {row}):", *(f"  {n} of 64: {self.tables.formation_of(f, row)[0]} {self.tables.met(f, row)}" for f, n in zip(self.rom.row("groups", row).values(), CHANCES))]
        return lines + ["", "no battles by chance"]

    @staticmethod
    def new_map(_number):
        return "new in this version: Soul of Rebirth"

    @cached_property
    def famicom(self) -> Dict[int, int]:
        known = tool("ff2_wsc").BOOK["maps"]["famicom"]
        return {here: there for here, there in ((int(a), int(b)) for a, b in (pair.split("=") for pair in known.split())) }

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff2GbaEventService
        return Ff2GbaEventService(self)

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table, row):
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        return {"monsters": ("monsters", f"monster{row.id:03d}"), "party": ("characters", f"battle{row.id if row.id < 9 else 8 if row.id == 9 else 10}"), "weapons": ("effects", f"weapon{row.id:02d}")}.get(table)

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Entry of the list of songs -> places, scenes, then battles."""
        out = defaultdict(list)
        add = lambda song, where: where in out[song] or out[song].append(where)
        for number in self.every_map:
            if self.song(number) is not None:
                add(self.song(number), self.room(number) or self.area(number))
        for number in self.every_map:
            for song in self.events.songs_of(number):
                if song in self.entries:
                    add(self.entries[song], f"scene: {self.area(number)}")
        for song, what in ((2, "battles"), (24, "battles with a boss"), (25, "battles with a boss"), (16, "battle with the Emperor")):
            if song in self.entries:
                add(self.entries[song], what)
        return out

    songs = DawnGame.songs
    samples = DawnGame.samples


def game_of(data, key: str):
    return cartridge_game(data, key, Ff2GbaGame)
