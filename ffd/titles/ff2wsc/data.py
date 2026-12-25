"""Final Fantasy II for the WonderSwan Color: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff2-wsc.md``. Maps keep the numbers of the cartridge: 0 is the
world, and every shop and house has a map of its own. English is borrowed from the disc of Final Fantasy Origins, which translates this
version line by line, or else from the unreleased American version for the Famicom, and always marked; names of places in round brackets
are given here. Nothing here needs Tk.
"""
from __future__ import annotations

import re
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from ..ff2nes.data import SERVICE, SHOPS, Ff2Game
from ..ffsentinel import tool
from ..origins import disc_path, second_area, told
from ..wsc_common import CHANCES, WORLD, WscGame, image, one_line

KEY = "ff2-wsc"
LABELS = {KEY: "WonderSwan Color"}
MAPS = 344
#: last map of a run of maps -> name of the place, in the spelling players know; runs follow each other from map 1 on
PLACES = {1: "Altair", 2: "Gatrea", 3: "Paloom", 4: "Poft", 5: "Bafsk", 6: "Salamand", 7: "Mysidia", 8: "Fynn", 9: "Chocobo forest", 10: "the Imperial camp", 11: "Altair", 16: "the rebels' hideout", 24: "Fynn Castle",
          25: "Altair", 46: "Fynn Castle", 64: "Semitt Falls", 67: "Bafsk Cave", 77: "Snow Cave", 92: "Kashuan", 99: "Deist", 107: "Deist Cave", 116: "Coliseum", 128: "Dreadnought", 146: "Mysidian Cave",
          153: "Tropical Island", 156: "Leviathan", 190: "Mysidian Tower", 201: "Cyclone", 213: "Palamecia Castle", 238: "Jade", 249: "Pandaemonium", 251: "Paul's house", 257: "Altair", 262: "Gatrea", 270: "Fynn", 275: "Paloom",
          281: "Poft", 287: "Bafsk", 293: "Salamand", 294: "Josef's house", 302: "Mysidia", 305: "Altair", 309: "Gatrea", 312: "Mysidian Cave", 313: "Altair", 314: "Gatrea", 315: "Paloom", 316: "Poft", 317: "Snow Cave", 319: "Paloom",
          321: "Poft", 322: "Gatrea", 324: "Altair", 325: "Gatrea", 328: "Mysidian Cave", 329: "Altair", 330: "Gatrea", 331: "Paloom", 332: "Poft", 333: "Snow Cave", 335: "Paloom", 336: "Altair", 337: "Cyclone", 338: "Leviathan",
          339: "Dreadnought", 340: "Jade", 341: "Pandaemonium", 342: "Mysidian Cave", 343: "Dreadnought"}
#: what a name of a map ends in when it is one room of the place
ROOMS = {"やどや": "inn", "どうぐや": "things", "ぶきや": "weapons", "ぼうぐや": "armour", "まほうや": "magic", "せいどう": "sanctuary", "パブ": "pub", "しょこ": "library"}
MONSTERS, ACTS, WORDS = 256, 384, 240      # the first of the monsters, of the acts in battle and, less 1, of the words to learn in the list of names
#: first line here -> list of the Famicom that stands from there on
LISTS = {0: "lines", 259: "more", 515: "scenes"}
NEW_LINES = 596                            # lines from here on belong to the scripts that took the place of the Famicom's scenes
SPELL_NAMES, NAMED_ACTS = 192, 40          # spell 1 is this name; so many spells have theirs there, the others among the acts
#: scripts of people that serve -> the number that a person who does so has on the Famicom
SERVE = {0x80BB: 0xDC, 0x80C0: 0xDD, 0x80C1: 0xDE, 0x80C2: 0xDF, 0x80C3: 0xDF}
FIRST_PLACE = 15                           # the names of places before it are fields of the world, which Origins names elsewhere
OUT, DOOR, CHEST = 0xFF01, 0xFF00, 0x4B    # what the script number of a way stands for


def line_lists() -> Dict[str, list]:
    """Label -> numbers of its lines: the three lists that the Famicom has, then what is new."""
    old = {name: (first, first + tool("ff2_nes").BOOK["texts"][name]["count"]) for first, name in LISTS.items()}
    out = {label: list(range(*old[name])) for label, name in (("Lines of people, first list", "lines"), ("Lines of people, second list", "more"), ("Scenes", "scenes"))}
    taken = {i for numbers in out.values() for i in numbers}
    return {**out, "New lines": [i for i in range(tool("ff2_wsc").BOOK["texts"]["lines"]["count"]) if i not in taken]}


class Ff2WscGame(WscGame):
    TOOL, LENDER, LENT_BY = "ff2_wsc", "prototype", "the unreleased American version for the Famicom"
    TEXTS = {"lines": "Lines", "states": "Names: states", "places": "Names: places", "names": "Names", "told": "What a thing, word or spell is"}
    SERVE = SERVE
    SHOPS = {who: i for i, who in enumerate(SHOPS)}        # number of who serves -> shop
    every_map = range(MAPS)
    map_numbers = tuple(range(MAPS))

    def __init__(self, key, path, names=None, version="", official=False):
        super().__init__(key, path, names, version, official)
        self.rom = self._reader()

    def _reader(self):
        """The reader of tables, texts, maps and scripts."""
        return tool("ff2_wsc").Rom(self.path)

    @cached_property
    def tables(self):
        from .tables import Ff2WscTables
        return Ff2WscTables(self)

    # ------------------------------------------------------------- text
    def _lender(self, path):
        if self.official:
            return tool("ff2_psx").Disc(str(path))
        rom = tool("ff2_nes").Rom(str(path))
        return rom if rom.prototype else None

    def _code(self, m):
        code, value = m[1], m[2]
        if code == "E5":
            return self.rom.name(WORDS + int(value, 16))
        return f"[member {int(value, 16)}]" if code == "E1" else "[number]" if code == "DF" else ""

    def own(self, name, i):
        text = re.sub(r"<([0-9A-F]{2})(?: ([0-9A-F]+))?>", self._code, self.rom.text(name, i))
        return one_line(re.sub(r"\n\n", "\n", text))

    def _official(self, name, i):
        """The words of the disc of Origins for the same text."""
        disc, lists = self.lender, tool("ff2_psx").BOOK["texts"]["lists"]
        if name == "lines":
            number = disc.wsc_line(i)
            return told(disc.string(number), disc) if number is not None else ""
        i -= FIRST_PLACE if name == "places" else 0
        return told(disc.name(i) if name == "names" else disc.text(name, i), disc, name == "told") if name == "names" or 0 <= i < lists[name][1] else ""

    def english(self, name, i):
        """Of the lists of the Famicom that this cartridge took over; not for a line that is empty here."""
        if self.official:
            return self._official(name, i) if self.own(name, i) else ""
        if name == "names" and i < MONSTERS + 128 + 30:
            at = ("names", i) if i < MONSTERS else ("monsters", i - MONSTERS) if i < ACTS else ("attacks", NAMED_ACTS + i - ACTS)
        elif name == "lines" and i < NEW_LINES and self.own(name, i):
            first = max(f for f in LISTS if f <= i)
            at = LISTS[first], i - first
            if at[1] >= tool("ff2_nes").BOOK["texts"][at[0]]["count"]:
                return ""
        else:
            return ""
        return re.sub(r"\[(\w+)\]", r"\1", Ff2Game._words(self.lender, *at)) if at != ("names", 0) else ""

    def item(self, i: int) -> str:
        return self.said("names", i) if 0 <= i < 256 else ""

    def texts(self, borrowed=True):
        """The lists of the Famicom edition under its labels, then what is new."""
        read, count = self.said if borrowed else self.own, {name: self.book["texts"][name]["count"] for name in self.TEXTS}
        some = lambda name, numbers: lambda: [read(name, i) for i in numbers]
        return {"All text": lambda: [read(name, i) for name in count for i in range(count[name])],
                **{label: some("lines", numbers) for label, numbers in line_lists().items()},
                "Names: things, people, words": some("names", range(MONSTERS)), "Names: spells and what is done in battle": some("names", [*range(SPELL_NAMES, SPELL_NAMES + NAMED_ACTS), *range(ACTS, count["names"])]),
                "Names: monsters": some("names", range(MONSTERS, ACTS)), "Names: places": some("places", range(count["places"])), "Names: states": some("states", range(count["states"])),
                "What a thing, word or spell is": some("told", range(count["told"]))}

    # ------------------------------------------------------------- maps
    def area(self, number: int) -> str:
        return "World" if number == WORLD else second_area(self.lender.place(number)) if self.official else next(name for last, name in PLACES.items() if number <= last)

    def room(self, number: int) -> str:
        own = one_line(self.rom.place(number))
        return next((word for end, word in ROOMS.items() if own.endswith(end)), "")

    def place(self, number: int) -> str:
        """The cartridge's name of a map, floor and all, and the place in English as given here. Copies for scenes have the same name."""
        if number == WORLD:
            return "World"
        room = self.room(number)
        if self.official:
            return self.marked(one_line(self.rom.place(number)), self.lender.place(number))
        return f"{one_line(self.rom.place(number))} ({self.area(number)}{', ' + room if room else ''})"

    def ways(self, number: int) -> list:
        """[(kind, x, y, script or what stands for one, value, place)]"""
        return self.rom.ways(number)[0]

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or the world. A door that opens is told with the way behind it."""
        if number not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            for index, (look, who, row, _stands, x, y, _pose, way, _picture, walks, script) in enumerate(self.rom.people(number)[0]):
                serves = self.serves(who, script)
                found["people"].append({"x": x, "y": y, "index": index, "look": look, "who": who, "serves": serves, "row": row, "way": way, "walks": walks, "script": script})
            ways = self.ways(number)
            doors = {(x, y) for _kind, x, y, script, _value, _place in ways if script == DOOR}
            for kind, x, y, script, value, place in ways:
                if script == OUT:
                    found["exits"].append({"x": x, "y": y, "what": "door" if (x, y) in doors else "way", "map": value & 0x3FFF, "to": (place >> 8, place & 255)})
                elif script == CHEST:
                    found["chests"].append({"x": x, "y": y, "chest": value, "number": value})
                elif script != DOOR:
                    found["triggers"].append({"x": x, "y": y, "script": script, "values": (value, place), "kind": kind})
            self._objects[number] = found
        return self._objects[number]

    def serves(self, who, script):
        """The number of who sells or serves, the same as on the Famicom; ``None`` for all others."""
        return who if who in self.SHOPS else self.SERVE.get(script)

    def used(self, number):
        """Every layout has 48 by 48 squares; the picture ends with the last column and row in which something lies."""
        if number == WORLD:
            return None
        found = {(x, y) for name in ("lower", "upper") for y, row in enumerate(self.rom.layer(number, name)[0]) for x, square in enumerate(row) if square}
        return (1 + max(x for x, _y in found), 1 + max(y for _x, y in found)) if found else None

    def standing(self, number):
        rows, group = self.media.header(number)["colours"], self.book["pictures"]["people"]["group"] << 8
        for p in self.objects(number)["people"] if number != WORLD else ():
            if p["look"] is not None and p["x"] + p["y"]:   # some wait in the corner until a scene calls them
                colour = rows[p["row"]] if p["row"] < 15 else 0xFFFF
                colour = colour if colour != 0xFFFF else group | max(0, min(2, p["row"] - 8))
                yield p["x"], p["y"], image(*self.media.figure(p["look"], 0, colour), clear=True)

    def song(self, number: int) -> int:
        return self.rom.header(number)["song"]

    def fights(self, number: int) -> tuple:
        """(a battle begins when the number drawn from 0 to 255 is below this, row of ``encounters``, ground behind the battle) of a map."""
        return (*self.rom.chance(number), self.rom.header(number)["ground"])

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        found, head = self.objects(number), self.rom.header(number)
        if number == WORLD:
            return ["256 x 256 squares", f"{len(found['exits'])} squares lead to {len({e['map'] for e in found['exits']})} maps", "ten parts look different later: Tilesets, World", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        used = self.used(number) or (48, 48)
        lines = ["48 x 48 squares" + (f", of which {used[0]} x {used[1]} are used" if used != (48, 48) else ""), f"layers {head['lower']}, {head['upper']}, what squares do {head['does']}", f"music: song {self.song(number)}"]
        if number in self.famicom:
            lines.append(f"on the Famicom: map {self.famicom[number]}")
        chance, row, ground = self.fights(number)
        lines.append(f"ground behind a battle: {ground}")
        if chance:
            return lines + ["", f"a battle at a step in {chance} of 256 cases (row {row}):", *(f"  {n} of 64: {self.tables.formation_of(f, row)[0]} {self.tables.met(f, row)}" for f, n in zip(self.rom.row("groups", row).values(), CHANCES))]
        return lines + ["", "no battles by chance"]

    # ----------------------------------------------------------- people
    @cached_property
    def events(self):
        from .scripts import Ff2WscEventService
        return Ff2WscEventService(self)

    def script(self, number: Optional[int]) -> str:
        """The first line that a script says, or what it is."""
        line = self.events.first(number) if number is not None else None
        return self.short("lines", line) if line is not None else "says nothing" if number is None else f"script {number}"

    def person(self, p: dict) -> str:
        """What a person is, in a few words: a shop, a service, or a line they say. They keep their numbers of the Famicom."""
        if p["serves"] in self.SHOPS:
            shop = self.SHOPS[p["serves"]]
            return f"shop {shop}: {self.tables.goods(shop)}"
        return SERVICE[p["serves"]] if p["serves"] else self.script(p["script"])

    def chest(self, number: int) -> str:
        """What chest ``number`` (0 to 255) holds."""
        kind, value = self.rom.chest(number)
        return f"{value} gil" if kind == "gil" else self.item(value) + (f", then a battle: {self.tables.name('formations', number & 31)}" if kind == "guarded" else "")

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            return ("out to the world" if item["map"] == WORLD else f"{item['what']} to {item['map']} {self.place(item['map'])}") + " at {},{}".format(*item["to"])
        if kind == "chests":
            return f"chest {item['chest']}: {self.chest(item['chest'])}"
        if kind == "triggers":
            return f"stepped on: {self.script(item['script'])}"
        who = "always there" if item["who"] is None else f"person {item['who']:02X}"
        return f"{who}, {'nobody is seen' if item['look'] is None else 'look %d' % item['look']}: {self.person(item)}"

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        return ("monsters", f"monster{row.id:03d}") if table == "monsters" else ("characters", f"battle{min(row.id, 8)}") if table == "party" else None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> the places whose maps have it, the scenes that play it, then the battles."""
        out = defaultdict(list)
        for number in self.every_map:
            place = self.room(number) or self.area(number)
            if place not in out[self.song(number)]:
                out[self.song(number)].append(place)
        for number in self.every_map:
            for song in self.events.songs_of(number):
                if f"scene: {self.area(number)}" not in out[song]:
                    out[song].append(f"scene: {self.area(number)}")
        for song, what in ((2, "battles"), (24, "battles with a boss"), (25, "battles with a boss"), (16, "battle with the Emperor")):
            out[song].append(what)
        return out

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file. Three numbers have no song."""
        return [{"number": n, "name": f"song{n:02d}", "title": "", "where": self.song_uses.get(n, []), "make": lambda n=n: self.sound.midi(n)} for n in range(self.sound.count) if self.sound.head(n)]


def game_of(data, key: str) -> Optional[Ff2WscGame]:
    """The loaded game of the edition, shared by every view, or ``None``. It is read again when what lends its English comes or goes."""
    files, names = data.titles.get(key), data.titles.get("ff2-names")
    if files is None:
        return None
    disc = disc_path(data)
    names = disc or (names.path if names is not None else None)
    game = getattr(files, "game", None)
    if game is None or game.names != names:
        files.game = Ff2WscGame(key, files.path, names, files.version, disc is not None)
    return files.game
