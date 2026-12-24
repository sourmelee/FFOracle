"""Final Fantasy IV for the WonderSwan Color: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff4-wsc.md``. Maps keep the numbers of the
cartridge's own table (0 to 349); the three worlds, which it keeps apart, are 1000 to 1002 here. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
from collections import Counter, deque
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import load_json, tool

KEY = "ff4-wsc"
LABELS = {KEY: "WonderSwan Color"}
#: number here -> (world of the cartridge, name given here); its own name is that of place 1, 2 or 3
WORLDS = {1000: (0, "Overworld"), 1001: (1, "Underworld"), 1002: (2, "Moon")}
OWN = 36                                   # names of places from here on belong to one place; those below are floors and rooms
MUSIC = 151                                # songs from here on are music, those below sounds
KINDS = {0: "script of the map", 8: "routine of the program"}


def image(canvas, colours, clear=False) -> Image.Image:
    """A picture of the reader as RGBA; with ``clear`` colour 0 shows nothing."""
    out = Image.frombytes("P", (canvas.w, canvas.h), b"".join(map(bytes, canvas.rows)))
    colours = (list(colours) + [(0, 0, 0)] * 256)[:256]
    out.putpalette([v for i, colour in enumerate(colours) for v in (*colour, 0 if clear and i == 0 else 255)], "RGBA")
    return out.convert("RGBA")


def reader(path):
    """The reader of the file. It knows the cartridge by its check sum; a patched copy is read all the same, as the patch left it."""
    media = tool("ff4_wsc_media")
    try:
        return media.Sound(str(path))
    except ValueError:
        rom = media.Sound.__new__(media.Sound)
        with open(path, "rb") as fh:
            rom.b = fh.read()
        if len(rom.b) != 0x400000:
            raise
        rom.d = load_json("data/ff4_wsc.json")
        rom.letters = {int(k, 16): v for k, v in rom.d["letters"].items()}
        return rom


class WscGame:
    """Reads one cartridge file. Parsed parts are kept."""
    worlds = 0
    world_numbers = tuple(WORLDS)
    kept = 24

    def __init__(self, key: str, path, version: str = ""):
        self.key, self.path = key, str(path)
        self.rom = reader(self.path)
        self.version = "WonderSwan Color, " + (version or "Japan")
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.rom.b).hexdigest()

    @cached_property
    def tables(self):
        from .tables import WscTables
        return WscTables(self)

    # ------------------------------------------------------------- text
    @staticmethod
    def flat(text: str) -> str:
        return " / ".join(part.strip() for part in text.split("\n") if part.strip())

    def words(self, i: int) -> str:
        return self.flat(self.rom.text(i)) if 0 <= i < self.rom.TEXTS else ""

    def item(self, i: int) -> str:
        return self.rom.name("items", i) if 0 <= i < 256 else ""

    def texts(self) -> Dict[str, object]:
        rom = self.rom
        names = lambda kind, n: lambda: [rom.name(kind, i) for i in range(n)]
        return {"All text": lambda: [self.words(i) for i in range(rom.TEXTS)],
                "Battle messages": lambda: [self.flat(rom.battle_text(i)) for i in range(251)],
                "Names: monsters": names("monsters", 224), "Names: items": names("items", 256), "Names: spells": names("spells", 173),
                "Names: places": lambda: [rom.place_name(i) for i in range(rom.NPLACES)]}

    # ------------------------------------------------------------- maps
    @cached_property
    def map_numbers(self) -> tuple:
        return (*WORLDS, *tool("ff4_wsc").maps(self.rom))

    @cached_property
    def headers(self) -> Dict[int, dict]:
        return {m: self.rom.row("maps", m) for m in self.map_numbers if m not in WORLDS}

    @cached_property
    def named(self) -> Dict[int, int]:
        """Map -> the name that most doors and entrances give it; 0 when none does."""
        votes: Dict[int, Counter] = {}
        for number in self.map_numbers:
            for e in self.objects(number)["exits"]:
                if e["name"]:
                    votes.setdefault(e["map"], Counter())[e["name"]] += 1
        return {m: v.most_common(1)[0][0] for m, v in votes.items()}

    @cached_property
    def regions(self) -> Dict[int, int]:
        """Map -> the name of the nearest place of its own on the way in from a world."""
        found, waiting, seen = {}, deque(), set()
        for world in WORLDS:
            waiting += [(e["map"], 0) for e in self.objects(world)["exits"]]
        while waiting:
            number, region = waiting.popleft()
            if number in seen or number not in self.headers:
                continue
            seen.add(number)
            own = self.named.get(number, 0)
            region = own if own >= OWN else region
            found[number] = region
            waiting += [(e["map"], region) for e in self.objects(number)["exits"]]
        return found

    def place(self, number: int) -> str:
        """The name doors give a map; a floor or room gets the place it lies in before it."""
        rom = self.rom
        if number in WORLDS:
            world, name = WORLDS[number]
            return f"{name} ({rom.place_name(world + 1)})"
        own, around = self.named.get(number, 0), self.regions.get(number, 0)
        if own >= OWN or not around:
            return rom.place_name(own) if own else ""
        return f"{rom.place_name(around)}, {rom.place_name(own)}" if own else f"in {rom.place_name(around)}"

    def area(self, number: int) -> str:
        """The place of its own that a map is or lies in, or ""."""
        if number in WORLDS:
            return WORLDS[number][1]
        own = self.named.get(number, 0)
        own = own if own >= OWN else self.regions.get(number, 0)
        return self.rom.place_name(own) if own else ""

    def map_label(self, number: int) -> str:
        return self.place(number) if number in WORLDS else f"{number}  {self.place(number)}".rstrip()

    def size(self, number: int) -> tuple:
        if number in WORLDS:
            side = self.rom.WORLDS[WORLDS[number][0]][4]
            return side, side
        return self.rom.layout(number)[:2]

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or world."""
        if number not in self._objects:
            rom, found = self.rom, {"exits": [], "triggers": [], "people": [], "chests": []}
            if number in WORLDS:
                for x, y, wide, high, to, tx, ty, way, name in rom.entrances(WORLDS[number][0])[0]:
                    found["exits"].append({"x": x, "y": y, "wide": wide, "high": high, "map": to, "to_x": tx, "to_y": ty, "way": way, "name": name})
            else:
                wide, high, _layers, floor = rom.layout(number)
                marks = [(i % (wide * high) % wide, i % (wide * high) // wide, i // (wide * high), v) for i, v in enumerate(floor) if v >= 0x20]
                doors = dict(zip(sorted({v - 0x40 for *_at, v in marks if v >= 0x40}), rom.doors(number, sorted({v - 0x40 for *_at, v in marks if v >= 0x40}))))
                chests = dict(zip(sorted({v - 0x20 for *_at, v in marks if v < 0x3F}), rom.chests(number, sorted({v - 0x20 for *_at, v in marks if v < 0x3F}))))
                for x, y, layer, v in marks:
                    if v >= 0x40 and v - 0x40 in doors:
                        to, tx, ty, way, name, _open, _layer = doors[v - 0x40]            # maps 0 to 2 are the worlds
                        found["exits"].append({"x": x, "y": y, "map": to if to > 2 else 1000 + to, "to_x": tx, "to_y": ty, "way": way, "name": name, "layer": layer})
                    elif v < 0x3F and v - 0x20 in chests:
                        found["chests"].append({"x": x, "y": y, "layer": layer, **chests[v - 0x20]})
                for index, p in enumerate(rom.people(number)):
                    kind = "triggers" if p["kind"] == 0 else "people"
                    found[kind].append({**p, "index": index, "place": rom.place(p["script"], p["segment"]) if p["segment"] else None})
            self._objects[number] = found
        return self._objects[number]

    def map_image(self, number: int):
        """(image, pixels per square). The worlds are drawn at half size, 8 pixels a square."""
        if number not in self._images:
            canvas, colours = self.rom.world_image(WORLDS[number][0]) if number in WORLDS else self.rom.map_image(number)
            result = image(canvas, colours), 16
            if number in WORLDS:                           # the worlds at half size, as in the other editions
                result = result[0].resize((canvas.w // 2, canvas.h // 2), Image.Resampling.BOX), 8
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def notes(self, number: int) -> List[str]:
        if number in WORLDS:
            wide, high = self.size(number)
            return [f"{wide} x {high} squares", f"{len(self.objects(number)['exits'])} entrances", "", "Battles depend on where one walks:", "Data Browser, Encounters."]
        head, (wide, high) = self.headers[number], self.size(number)
        layers = (head["flags"] & 1) + (head["flags"] >> 1 & 1)
        lines = [f"{wide} x {high} squares, {layers} layer{'s' * (layers != 1)}", f"look {head['look']}, layout file {head['layout']:X}, flags {head['flags']:04X}"]
        found = self.rom.encounters(number)
        if found:
            lines += ["", f"battles (chance {found[8]}):", *(f"  {f} {self.tables.name('formations', f)}" for f in dict.fromkeys(found[:8]))]
        else:
            lines += ["", "no battles by chance"]
        return lines

    def chest(self, item: dict) -> str:
        if item["item"] == 0xFF:
            return f"{item['value']} gil"
        return self.item(item["item"]) + (f", after a battle ({item['value']})" if item["value"] else "")

    def line(self, kind: str, item: dict) -> str:
        if kind == "exits":
            return f"to {item['map']} {self.place(item['map'])} at {item['to_x']},{item['to_y']}".replace("  ", " ")
        if kind == "chests":
            return f"flag {item['flag']}: {self.chest(item)}"
        what = KINDS.get(item["kind"], f"kind {item['kind']}")
        if kind == "triggers":
            return what + (f", at {item['place']:06X}" if item["place"] else "")
        return f"figure {item['figure']}, {what}" + (f", script at {item['place']:06X}" if item["place"] else "")

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        return summary.startswith(f"{item['index']}: ")

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        return ("monsters", f"monster{row.id:03d}") if table == "monsters" else None

    # ------------------------------------------------------------ music
    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file."""
        rom = self.rom
        return [{"number": i, "name": f"song{i:03d}", "title": "" if i >= MUSIC else "a sound", "where": [], "make": lambda i=i: rom.midi(i)}
                for i in range(rom.NSONGS) if rom.song(i)[2]]

    @cached_property
    def samples(self) -> List[dict]:
        """The waves the four voices play: ``{name, make}``; ``make()`` returns a second of one as WAV."""
        return [{"name": f"wave{k:03d}", "make": lambda k=k: self.rom.wave(k)} for k in range(self.rom.NWAVES)]


def game_of(data, key: str) -> Optional[WscGame]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = WscGame(key, files.path, files.version)
    return files.game
