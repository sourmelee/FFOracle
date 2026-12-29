"""Final Fantasy II for the Famicom: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff2-nes.md``. The game has 256 maps and one
world, which is number 256 here. English stands beside the Japanese when the unreleased American version is loaded too:
the game is read from the cartridge, the words from that file. Nothing here needs Tk.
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

from ..ffsentinel import tool

KEY, NAMES = "ff2-nes", "ff2-names"
LABELS = {KEY: "Famicom"}
WORLD = 256
#: entrance of the world -> name given here. The cartridge has no list of places: each name is what people of that place say in it
PLACES = {1: "Altair", 2: "Gatrea", 3: "Paloom", 4: "Poft", 5: "Bafsk", 6: "Salamand", 7: "Mysidia", 13: "Fynn", 14: "Fynn Castle", 15: "Deist", 16: "Kashuan"}
SHOPS, SERVICES, THINGS = range(0xC0, 0xDC), range(0xDC, 0xE0), range(0xE0, 0x100)
SERVICE = {0xDC: "the ferry", 0xDD: "Cid's airship", 0xDE: "an inn", 0xDF: "a sanctuary"}
SPECIAL = {0: "with the Crystal Rod, while person 19 is there: scene 16", 1: "with the Crystal Rod: a show opens the way in",
           2: "the airship lands here with the Wyvern: into the place kept for it", 3: "with the Wyvern, once: a show", 4: "with the Sunfire, once: a show, and the square changes"}
#: scenes that a square starts only under a condition (0F:CF0F to 0F:CF4E)
WHILE = {3: "while person 01 is away", 4: "while the Goddess's Bell is held and person 37 is away", 5: "while persons 03 and 20 are there", 6: "while person 28 is there"}
CHANCES = (12, 12, 12, 12, 6, 6, 3, 1)      # of 64: which of a row's eight formations is met (0F:C5C8)
CODE = re.compile(r"<[0-9A-F ]+>")          # how the reader writes a byte that is not a letter
NAME, MEMBER, SMALL = re.compile(r"<18 ([0-9A-F]{2})>"), re.compile(r"<1([0-3]) 02>"), re.compile(r"<((?!9F)[0-9A-F]{2})>")


def clean(text: str) -> str:
    """One line, without small pictures and marks of place."""
    return " ".join(CODE.sub(" ", text).split()).replace("( ", "(")


def rom_pictures() -> Dict[str, str]:
    """Tile of the American version -> the small picture in front of a name, in a word."""
    return tool("ff2_nes").BOOK["prototype"]["pictures_in_text"]


def image(picture) -> Image.Image:
    """A picture of the reader, ``(width, height, RGB bytes)``."""
    return Image.frombytes("RGB", picture[:2], picture[2])


class Ff2Game:
    """Reads one cartridge file. Parsed parts are kept."""
    worlds = 0
    world_numbers = (WORLD,)
    world_scale = "half"
    kept = 24                              # map pictures in memory

    def __init__(self, key: str, path, names=None, version: str = ""):
        reader = tool("ff2_nes")
        self.key, self.path, self.names = key, str(path), names
        self.rom = reader.Rom(self.path)
        if names is not None:
            self.rom.other = reader.Rom(str(names))
        media = tool("ff2_nes_media")
        self.media, self.ground, self.battle = media.Maps(self.rom), media.World(self.rom), media.Battle(self.rom)
        self.book = reader.BOOK
        self.version = "Famicom, " + (version or "Japan") + (", English beside the Japanese" if names is not None else "")
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(bytes(self.rom.b) + (bytes(self.rom.other.b) if self.rom.other is not None else b"")).hexdigest()

    @cached_property
    def tables(self):
        from .tables import Ff2Tables
        return Ff2Tables(self)

    @cached_property
    def people(self):
        from .scripts import People
        return People(self)

    @cached_property
    def scenes(self):
        return tool("ff2_nes_scenes").Scenes(self.rom)

    @cached_property
    def sound(self):
        return tool("ff2_nes_sound").Sound(self.rom)

    # ------------------------------------------------------------- text
    @staticmethod
    def _words(rom, name, i) -> str:
        """A text with the names it calls for put in."""
        text = NAME.sub(lambda m: Ff2Game._words(rom, "names", int(m[1], 16)), rom.text(name, i))
        picture = SMALL.match(text) if rom.prototype and name == "names" else None      # in English the small picture tells a cap from a shield: both are "Leather"
        if picture:
            text += f" [{rom_pictures()[picture[1]]}]"
        return clean(MEMBER.sub(lambda m: f"[member {int(m[1]) + 1}]", text).replace("\n", " / ").replace("\u3000", " ")).strip("/ ").replace("[ ", "[")

    def pair(self, name: str, i: int) -> tuple:
        """(the text of the cartridge, the English of the American version or "")"""
        return self._words(self.rom, name, i), self._words(self.rom.other, name, i) if self.rom.other is not None else ""

    def said(self, name: str, i: int) -> str:
        own, english = self.pair(name, i)
        return f"{own} ({english})" if english and english != own else own

    def short(self, name: str, i: int, most: int = 90) -> str:
        own, english = self.pair(name, i)
        return (english or own)[:most]

    def item(self, i: int) -> str:
        return self.said("names", i)

    def readable(self, text: str) -> str:
        """A line of FFSentinel's tools with the names put in and the small pictures left out."""
        return clean(NAME.sub(lambda m: self.item(int(m[1], 16)), text))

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
                "Lines of people, first list": some("lines"), "Lines of people, second list": some("more"), "Scenes": some("scenes"), "Menus and shops": some("menus"),
                "Names: things, people, words": some("names"), "Names: spells and what is done in battle": some("attacks"), "Names: monsters": some("monsters"),
                "Battle messages": some("battle")}

    # ------------------------------------------------------------- maps
    map_numbers = (WORLD, *range(256))

    @cached_property
    def regions(self) -> Dict[int, int]:
        """Map -> the entrance of the world it is reached from, through doors and ways."""
        found = {}
        for entrance in sorted(self.on_world) + [n for n in range(32) if n not in self.on_world]:
            waiting = deque([self.ground.entrance(entrance)[0]])
            while waiting:
                number = waiting.popleft()
                if number in found or number == 0:
                    continue
                found[number] = entrance
                waiting += [e["map"] for e in self.objects(number)["exits"] if "map" in e]
        return found

    @cached_property
    def on_world(self) -> Dict[int, list]:
        return self.ground.entrances()

    def area(self, number: int) -> str:
        """The place a map belongs to: a name, or the entrance of the world one comes in by."""
        if number == WORLD:
            return "World"
        entrance = self.regions.get(number)
        if entrance is None:
            return ""
        return PLACES.get(entrance) or (f"entrance {entrance}, at {{}},{{}} of the world".format(*self.on_world[entrance][0]) if entrance in self.on_world else f"entrance {entrance}, opened by the story")

    def place(self, number: int) -> str:
        area = self.area(number)
        first = number != WORLD and number in self.regions and self.ground.entrance(self.regions[number])[0] == number
        return area if number == WORLD or first or not area else f"in {area}" if self.regions[number] in PLACES else f"behind {area}"

    def map_label(self, number: int) -> str:
        return "World" if number == WORLD else f"{number}  {self.place(number)}".rstrip()

    def chest_gil(self, number: int):
        """The gil in chest ``number``, None when it holds a thing."""
        kind, value = self.rom.chest(number)
        return value if kind == "gil" else None

    def chest(self, number: int) -> str:
        """What chest ``number`` (0 to 255) holds."""
        gil = self.chest_gil(number)
        if gil is not None:
            return f"{gil} gil"
        thing = self.item(self.rom.row("chest_things", number)["thing"])
        return f"{thing}, then a battle: {self.tables.name('formations', number & 31)}" if number >= 0xE0 else thing

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or the world."""
        if number not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            if number == WORLD:
                for entrance, squares in self.on_world.items():
                    found["exits"] += [{"x": x, "y": y, "map": self.ground.entrance(entrance)[0], "what": "way", "entrance": entrance} for x, y in squares]
                for y, row in enumerate(self.ground.rows()):
                    for x, v in enumerate(row):
                        first, second = self.ground.does(v)
                        if first & 0x40:
                            found["triggers"].append({"x": x, "y": y, "special": second})
            else:
                for x, y, what, n in self.media.marks(number):
                    if what == "chest" and n is not None:
                        found["chests"].append({"x": x, "y": y, "what": what, "chest": n, "number": n})
                    elif what != "chest" and n:             # a door numbered 0 is the lower half of a doorway
                        found["exits"].append({"x": x, "y": y, "what": "door that says it is locked" if what == "special" else what, "map": n})
                found["exits"] += self._edges(self.media.leaves(number))
                does = self.media.lists(number)[3]
                for y, row in enumerate(self.media.squares(number)):
                    for x, v in enumerate(row):
                        first, scene = does[v & 0x7F]
                        if first & 9 == 8 and scene >= 3:
                            found["triggers"].append({"x": x, "y": y, "scene": scene})
                for index, (kind, x, y, flags, there) in enumerate(self.media.people(number)):
                    found["people"].append({"x": x, "y": y, "who": kind, "flags": flags, "index": index, "there": there})
            self._objects[number] = found
        return self._objects[number]

    @staticmethod
    def _edges(squares) -> list:
        """Squares that end a map, joined to strips: rows first, then equal rows below each other."""
        rows, out = [], []
        for x, y, what in squares:
            if rows and rows[-1]["what"] == what and rows[-1]["y"] == y and rows[-1]["x"] + rows[-1]["wide"] == x:
                rows[-1]["wide"] += 1
            else:
                rows.append({"x": x, "y": y, "what": what, "wide": 1, "high": 1})
        for row in rows:
            above = next((o for o in out if (o["what"], o["x"], o["wide"], o["y"] + o["high"]) == (row["what"], row["x"], row["wide"], row["y"])), None)
            if above:
                above["high"] += 1
            else:
                out.append(row)
        return out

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
        """The song a map names (byte 15 of its 16)."""
        return self.media.header(number)[15] & 0x3F

    def fights(self, number: int) -> tuple:
        """(a battle begins when the number drawn from 0 to 255 is below this, row of ``encounters``, ground behind the battle) of a map."""
        return self.rom.row("map_chance", number)["below"], self.rom.row("map_group", number)["group"], self.rom.b[0x1400 + number] & 0x7F

    def sealed(self, number: int) -> bool:
        """Whether Dezone and Teleport are refused in a map (bit 7 of its ground byte, 0F:D134)."""
        return bool(self.rom.b[0x1400 + number] & 0x80)

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        if number == WORLD:
            found = self.objects(number)
            return ["256 x 256 squares", f"{len(self.on_world)} entrances on {len(found['exits'])} squares, {len(found['triggers'])} special squares", "",
                    "Battles depend on where one walks:", "Data Browser, Encounters."]
        head, (x, y) = self.media.header(number), self.media.entry(number)
        lines = [f"32 x 32 squares, layout {self.rom.layout_of(number):02X}", f"one enters at {x},{y}", f"music: song {self.song(number)}"]
        if any(e["what"] == "world" for e in self.objects(number)["exits"]):
            lines.append("out to the world at {},{}".format(*self.media.world_way(head[6] & 31)))
        chance, row, ground = self.fights(number)
        lines += [f"ground behind a battle: {ground}"] + ["no leaving by spell"] * self.sealed(number)
        if chance:
            lines += ["", f"a battle at a step in {chance} of 256 cases (row {row}):",
                      *(f"  {n} of 64: {f & 0x7F} {self.tables.met(f)}" for f, n in zip(self.rom.row("groups", row).values(), CHANCES))]
        else:
            lines += ["", "no battles by chance"]
        if number == 14:
            lines += ["", "The layout holds 210 of 256 blocks; the", "game shows what lay in memory for the rest."]
        return lines

    # ----------------------------------------------------------- people
    def person(self, kind: int) -> str:
        """What a person is, in a few words: a shop, a service, or a line they say."""
        if kind in SHOPS:
            return f"shop: {self.tables.goods(kind - 0xC0)}"
        if kind in SERVICES:
            return SERVICE[kind]
        if kind in THINGS:
            return "a thing that stands here"
        line = self.people.first(kind)
        return self.short(*line) if line else "says nothing"

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            if "map" not in item:
                return "back to where one came from" if item["what"] == "back" else "out to the world, at the place of the map"
            return f"{item['what']} to {item['map']} {self.place(item['map'])}".rstrip()
        if kind == "chests":
            return f"chest {item['chest']}: {self.chest(item['chest'])}"
        if kind == "triggers":
            if "special" in item:
                return f"special square {item['special']}: {SPECIAL.get(item['special'], '')}"
            return f"scene {item['scene']:02X}" + (f" {WHILE[item['scene']]}" if item["scene"] in WHILE else "")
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
        if table == "party":
            return "characters", f"battle{row.id}"
        if table == "weapons" and row.id >= 10:
            return "characters", f"weapon{row.id:02d}"
        if table == "spells" and row.fields["look"] != "none":
            return "effects", f"look{row.id:02d}"
        return None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> what the program uses it for, then the places whose maps name it, then scenes."""
        where = defaultdict(list)
        for song, uses in tool("ff2_nes_sound").asked(self.rom).items():
            for use in uses:
                if use.startswith("map "):
                    number = int(use[4:])
                    use = self.area(number) or f"map {number}"
                elif not use.startswith("scene "):
                    use = use.split(" (")[0]
                if use not in where[song]:
                    where[song].append(use)
        return where

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file of two passes of the song's loop."""
        reader = tool("ff2_nes_sound")

        def midi(n):
            player = reader.Player(self.sound, self.sound.song(n))
            player.run(2)
            return reader.midi(player.events, player.ticks, (0, 1, 2))
        return [{"number": n, "name": f"song{n:02d}", "title": "", "where": self.song_uses.get(n, []), "make": lambda n=n: midi(n)} for n in range(reader.COUNT)]

    @cached_property
    def samples(self) -> List[dict]:
        """The sounds of a battle, each played once: ``{name, make}``; ``make()`` returns a WAV file."""
        reader = tool("ff2_nes_sound")
        effects = reader.Effects(self.rom)

        def sound(n):
            out = io.BytesIO()
            with wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(tool("ff3_nes_sound").RATE)
                w.writeframes(reader.render(effects.frames(n), (1, 3)))
            return out.getvalue()
        return [{"name": f"sound{n:02d}", "make": lambda n=n: sound(n)} for n in range(reader.EFFECT_COUNT) if effects.places(n) is not None]


def game_of(data, key: str) -> Optional[Ff2Game]:
    """The loaded game of the edition, shared by every view, or ``None``. It is read again when the American version comes or goes."""
    files, names = data.titles.get(key), data.titles.get(NAMES)
    if files is None:
        return None
    names = names.path if names is not None else None
    game = getattr(files, "game", None)
    if game is None or game.names != names:
        files.game = Ff2Game(key, files.path, names, files.version)
    return files.game
