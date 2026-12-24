"""Final Fantasy for the Famicom and the NES: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff1-nes.md``. One edition takes all four
cartridges: Japan (Rev 0A, Rev B), USA, and Japan's *Final Fantasy I, II*. The game has 61 maps and one world, which is
number 256 here. English stands beside the Japanese when the American cartridge is loaded in the second field; the
American cartridge in the first field is read by itself. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
import io
import re
import wave
from collections import defaultdict, deque
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ff2nes.data import Ff2Game, clean, image
from ..ffsentinel import tool

KEY, NAMES = "ff1-nes", "ff1-names"
LABELS = {KEY: "Famicom / NES"}
WORLD, MAPS = 256, 61
#: entrance of the world -> name, as the people of the American cartridge call it. The cartridge has no list of places.
PLACES = {0: "Cardia", 1: "Coneria", 2: "Pravoka", 3: "ElfLand", 4: "Melmond", 5: "Crescent Lake", 6: "Gaia", 7: "Onrac", 8: "Lefein", 9: "Coneria Castle", 10: "Castle of ElfLand", 11: "Astos's Castle",
          12: "Castle of Ordeal", 13: "Temple of Fiends", 14: "Earth Cave", 15: "Gurgu Volcano", 16: "Ice Cave", 17: "Cardia", 18: "Cardia, Bahamut", 19: "Waterfall", 20: "Dwarf Cave", 21: "Matoya's Cave",
          22: "Sarda's Cave", 23: "Marsh Cave", 24: "Mirage Tower", 25: "Titan's Tunnel", 26: "Titan's Tunnel", 27: "Cardia", 28: "Cardia", 29: "Cardia"}
#: maps that belong to an entrance only by a way through another place: first map, last map -> name
WITHIN = {(42, 46): "Sunken Shrine", (47, 51): "Floating Castle", (52, 59): "Temple of Fiends, 2000 years ago"}
CHANCES = (12, 12, 12, 12, 6, 6, 3, 1)      # of 64: which of a row's eight formations is met (0F:C56A)
CRYSTALS = ("earth", "fire", "water", "wind")
CODE = re.compile(r"<([0-9A-F]{2})(?: ([0-9A-F]{2}))?>")
OF_MEMBER = {0: "name", 1: "class", 2: "state", 3: "level", 4: "experience", 0x42: "experience to go"}


def words(rom, text: str, names) -> str:
    """The codes of a text in words: ``names(n)`` gives the name of thing ``n``. The small picture behind an American name says what kind of thing it is."""
    pictures = tool("ff1_nes").BOOK["pictures"]

    def one(m):
        code, n = int(m[1], 16), int(m[2], 16) if m[2] else None
        if m[1] in pictures:
            return f" [{pictures[m[1]]}]" if rom.latin else " "
        if code == 2:
            return names(n) if n is not None else "[thing]"
        if code == 3:
            return "[price]" if n is not None else "[first member]"
        if code == 4:
            return "[gil held]"
        if 0x10 <= code <= 0x13 and n is not None:
            return f"[member {code - 15}: {OF_MEMBER.get(n, f'number {n:02X}')}]"
        return " "
    return CODE.sub(one, text)


class Ff1Game:
    """Reads one cartridge file. Parsed parts are kept."""
    worlds = 0
    world_numbers = (WORLD,)
    world_scale = "half"
    kept = 16                              # map pictures in memory

    def __init__(self, key: str, path, names=None, version: str = ""):
        reader = tool("ff1_nes")
        self.key, self.path, self.names = key, str(path), names
        self.rom = reader.Rom(self.path)
        if names is not None and not self.rom.latin:
            self.rom.other = reader.Rom(str(names))
        media = tool("ff1_nes_media")
        self.media, self.ground, self.battle = media.Maps(self.rom), media.World(self.rom), media.Battle(self.rom)
        self.book = reader.BOOK
        self.version = "Famicom / NES, " + (version or "Japan") + (", English beside the Japanese" if self.rom.other is not None else "")
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(bytes(self.rom.b) + (bytes(self.rom.other.b) if self.rom.other is not None else b"")).hexdigest()

    @cached_property
    def tables(self):
        from .tables import Ff1Tables
        return Ff1Tables(self)

    @cached_property
    def people(self):
        from .scripts import People
        return People(self)

    @cached_property
    def sound(self):
        return tool("ff1_nes_sound").Sound(self.rom)

    # ------------------------------------------------------------- text
    @staticmethod
    def _words(rom, name, i) -> str:
        text = words(rom, rom.text(name, i), lambda n: Ff1Game._words(rom, "names", n))
        return " ".join(clean(text.replace("\n", " / ").replace("\u3000", " ")).split()).strip("/ ")

    def pair(self, name: str, i: int) -> tuple:
        """(the text of the cartridge, the English of the American one or "")"""
        return self._words(self.rom, name, i), self._words(self.rom.other, name, i) if self.rom.other is not None else ""

    def said(self, name: str, i: int) -> str:
        own, english = self.pair(name, i)
        return f"{own} ({english})" if english and english != own else own

    def short(self, name: str, i: int, most: int = 90) -> str:
        own, english = self.pair(name, i)
        return (english or own)[:most]

    def item(self, i: int) -> str:
        """The name of thing ``i`` in the list of names, which also holds spells, sums of gil and classes."""
        return self.said("names", i)

    @cached_property
    def text_place(self) -> Dict[str, int]:
        """List of texts -> its first number in "All text"."""
        out, at = {}, 0
        for name, t in self.book["texts"].items():
            out[name], at = at, at + t["count"]
        return out

    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        count = {name: t["count"] for name, t in self.book["texts"].items()}
        some = lambda name: lambda: [self.said(name, i) for i in range(count[name])]
        return {"All text": lambda: [self.said(name, i) for name in count for i in range(count[name])],
                "Lines of people and squares": some("lines"), "The bridge and the end": some("story"), "Menus": some("menus"), "Shops": some("shops"), "Names: things, spells, classes": some("names"),
                "Names: monsters": some("monsters"), "Names: acts of monsters": some("attacks"), "Battle messages": some("battle")}

    # ------------------------------------------------------------- maps
    map_numbers = (WORLD, *range(MAPS))

    @cached_property
    def on_world(self) -> Dict[int, list]:
        """Entrance -> its squares on the world."""
        out = defaultdict(list)
        for x, y, what, n in self.ground.marks():
            if what in ("way", "chime"):
                out[n].append((x, y))
        return dict(sorted(out.items()))

    @cached_property
    def regions(self) -> Dict[int, tuple]:
        """Map -> (the entrance of the world it is reached from, which map from there it is: 1 the first)."""
        found = {}
        for entrance in self.on_world:
            waiting, count = deque([self.ground.entrance(entrance)[0]]), 0
            while waiting:
                number = waiting.popleft()
                if number in found or number >= MAPS:
                    continue
                count += 1
                found[number] = entrance, count
                waiting += [self.media.way(n)[0] for _x, _y, what, n in self.media.marks(number) if what == "way"]
        return found

    def area(self, number: int) -> str:
        """The place a map belongs to."""
        if number == WORLD:
            return "World"
        inside = next((name for (first, last), name in WITHIN.items() if first <= number <= last), None)
        return inside or PLACES.get(self.regions.get(number, (None,))[0], "")

    def place(self, number: int) -> str:
        """Its place, and which part of it when it has several maps; the parts follow the ways in from the entrance."""
        area = self.area(number)
        parts = [n for n in self.regions if self.area(n) == area] if number != WORLD else []
        return f"{area}, part {parts.index(number) + 1}" if len(parts) > 1 and number in parts else area

    def map_label(self, number: int) -> str:
        return "World" if number == WORLD else f"{number}  {self.place(number)}".rstrip()

    def chest(self, number: int) -> str:
        return self.item(self.rom.row("chests", number)["thing"])

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or the world."""
        if number not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            if number == WORLD:
                for x, y, what, n in self.ground.marks():
                    if what == "caravan":
                        found["triggers"].append({"x": x, "y": y, "shop": n, "what": what})
                    else:
                        found["exits"].append({"x": x, "y": y, "map": self.ground.entrance(n)[0], "what": what, "entrance": n})
            else:
                edges = []
                for x, y, what, n in self.media.marks(number):
                    if what in ("back", "world"):
                        edges.append((x, y, (what, n)))
                    elif what == "way":
                        found["exits"].append({"x": x, "y": y, "what": what, "map": self.media.way(n)[0], "to": self.media.way(n)[1:3]})
                    elif what == "chest":
                        found["chests"].append({"x": x, "y": y, "what": what, "chest": n, "number": n})
                    else:
                        found["triggers"].append({"x": x, "y": y, "what": what, "number": n, **({"shop": n} if what == "shop" else {})})
                found["exits"] += [{**e, "what": e["what"][0], "way": e["what"][1]} for e in Ff2Game._edges(edges)]
                for index, (kind, x, y, room, still, there) in enumerate(self.media.people(number)):
                    found["people"].append({"x": x, "y": y, "who": kind, "room": room, "still": still, "index": index, "there": there})
            self._objects[number] = found
        return self._objects[number]

    def map_image(self, number: int):
        """(image, pixels per square). People who are there in a new game stand on a map; the world is drawn at half size, 8 pixels a square."""
        if number not in self._images:
            if number == WORLD:
                whole = image(self.ground.picture())
                result = whole.resize((whole.width // 2, whole.height // 2), Image.Resampling.BOX), 8
            else:
                result = image(self.media.picture(number, people=True)), 16
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def song(self, number: int) -> int:
        """The song of a map goes by its set of squares (0F:CFC5)."""
        return 7 + self.media.tiles(number)

    def rate(self, number: int) -> int:
        """A battle begins at a step in so many of 256 cases (0F:C74E). Only squares of one kind ask for it, and 20 maps have none of them though they have a rate."""
        return self.rom.row("rates", number + 1)["below"] if number in self.wild else 0

    @cached_property
    def wild(self) -> set:
        """Maps with squares that bring a battle by chance: kind 0A with a second byte from 80 on (0F:CDC5)."""
        brings = lambda number: {v for v in range(128) if (d := self.media.does(number, v))[0] & 0x1E == 0x0A and d[1] >= 0x80}
        return {number for number in range(MAPS) if brings(number) & {v & 0x7F for row in self.media.squares(number) for v in row}}

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        if number == WORLD:
            found = self.objects(number)
            return ["256 x 256 squares", f"{len(self.on_world)} entrances on {len(found['exits'])} squares", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        lines = ["64 x 64 squares", f"set {self.media.tiles(number)} of squares, music: song {self.song(number)}"]
        ways = sorted({e["way"] for e in self.objects(number)["exits"] if e["what"] == "world"})
        lines += ["out to the world at {},{}".format(*self.ground.way(n)) for n in ways]
        chance, row = self.rate(number), 0x40 + number
        fixed = sorted({t["number"] for t in self.objects(number)["triggers"] if t["what"] == "battle"})
        if chance:
            lines += ["", f"a battle at a step in {chance} of 256 cases:", *(f"  {n} of 64: {f & 0x7F} {self.tables.met(f)}" for f, n in zip(self.rom.row("encounters", row).values(), CHANCES))]
        else:
            lines += ["", "no battles by chance"]
        return lines + [""] * bool(fixed) + [f"battle on a square: {f & 0x7F} {self.tables.met(f)}" for f in fixed]

    # ----------------------------------------------------------- people
    def person(self, kind: int) -> str:
        """The first line a person can say."""
        line = self.people.first(kind)
        return self.short("lines", line) if line is not None else "says nothing"

    def shop(self, n: int) -> str:
        kind, goods, price = self.rom.shop(n)
        what = self.book["shop_kinds"][str(kind)]
        return f"{what}, {price} gil" if price is not None else f"{what}: {', '.join(self.item(x) for x in goods)}"

    def trigger(self, item: dict) -> str:
        what, n = item["what"], item.get("number")
        if "shop" in item:
            return f"shop {item['shop']}: {self.shop(item['shop'])}"
        if what == "battle":
            return f"battle {n & 0x7F}: {self.tables.met(n)}"
        if what == "crystal":
            return f"the altar: gives back the light of the {CRYSTALS[n]} crystal"
        if what in ("says", "locked"):
            return f"{'needs the key' if what == 'locked' else 'says'}: {self.short('lines', n)}"
        return {"crown": "closed to who has no crown", "cube": "needs the cube, or the light of all four"}[what]

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            if "map" not in item:
                return "back to where one came from" if item["what"] == "back" else "out to the world at {},{}".format(*self.ground.way(item["way"]))
            return f"{'way, only with the chime,' if item['what'] == 'chime' else 'way'} to {item['map']} {self.place(item['map'])}".rstrip()
        if kind == "chests":
            return f"chest {item['chest']}: {self.chest(item['chest'])}"
        if kind == "triggers":
            return self.trigger(item)
        return f"person {item['who']:02X}, look {self.media.look(item['who'])}{'' if item['there'] else ', not there in a new game'}: {self.person(item['who'])}"

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Does the event with this summary belong to the person or trigger?"""
        return f" at {item['x']},{item['y']}:" in summary

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        if table == "monsters":
            return "monsters", f"monster{row.id:03d}"
        if table == "classes":
            return "characters", f"battle{row.id:02d}"
        if table == "weapons":
            return "characters", f"weapon{row.id:02d}"
        if table == "spells" and row.id < 64 and row.fields["picture"] != "none":
            return "effects", f"spell{row.id:02d}"
        return None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> what the program uses it for, or the places whose maps have it."""
        out = {n: [use.split(" (")[0]] for n, use in tool("ff1_nes_sound").PROGRAM.items()}
        for number in range(MAPS):
            uses = out.setdefault(self.song(number), [])
            if self.area(number) not in uses:
                uses.append(self.area(number))
        return out

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file of two passes of the song's loop."""
        reader = tool("ff1_nes_sound")

        def midi(n):
            player = reader.Player(self.sound, n)
            player.run(2)
            return reader.midi([(0, None, "tempo", reader.FRAMES * 60 / 24)] + player.events, player.ticks, (0, 1, 2))
        return [{"number": n, "name": f"song{n:02d}", "title": "", "where": self.song_uses.get(n, []), "make": lambda n=n: midi(n)} for n in range(1, reader.COUNT + 1)]

    @cached_property
    def samples(self) -> List[dict]:
        """The three sounds of a battle, each played once: ``{name, make}``; ``make()`` returns a WAV file."""
        reader = tool("ff1_nes_sound")

        def sound(n):
            out = io.BytesIO()
            with wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(tool("ff3_nes_sound").RATE)
                w.writeframes(reader.render(reader.effect(self.rom, n), (1, 3)))
            return out.getvalue()
        return [{"name": f"sound{n}", "make": lambda n=n: sound(n)} for n in range(3)]


def game_of(data, key: str) -> Optional[Ff1Game]:
    """The loaded game of the edition, shared by every view, or ``None``. It is read again when the American cartridge beside it comes or goes."""
    files, names = data.titles.get(key), data.titles.get(NAMES)
    if files is None:
        return None
    names = names.path if names is not None else None
    game = getattr(files, "game", None)
    if game is None or game.names != names:
        files.game = Ff1Game(key, files.path, names, files.version)
    return files.game
