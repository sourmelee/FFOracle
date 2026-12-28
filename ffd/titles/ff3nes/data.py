"""Final Fantasy III for the Famicom: the loaded cartridge.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff3-nes.md``. The game has two groups of 256 maps,
one for the floating continent and one for the world below, and four worlds that it does not count among them: here the
maps are numbered 0 to 511 and the worlds 512 to 515. English stands beside the Japanese when a translation is laid over
the cartridge with the Patch field: the game is read from the cartridge, the names and lines from the patched copy.
Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
import io
import re
import wave
from collections import Counter, defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import tool

KEY = "ff3-nes"
LABELS = {KEY: "Famicom"}
#: number here -> (number of the world in the game, group of its maps, name given here)
WORLDS = {512: (0, 0, "Floating continent"), 513: (2, 1, "World below, flooded"), 514: (3, 1, "World below"), 515: (4, 1, "Bottom of the sea")}
GROUPS = ("floating continent", "world below")
DOORS = ("door", "locked door", "way")
BATTLE_SONGS = {32: "battles", 42: "battles with a boss", 40: "battles whose first monster has picture 8", 7: "after a battle won", 19: "when the party has fallen"}
INNS, SHOPS, CHOCOBO = range(0xE0, 0xE3), range(0xE3, 0xFC), range(0xFC, 0x100)
SIGNS = {7: "weapons", 8: "armour", 9: "things", 10: "magic"}
FLOOR = re.compile(r"(?:ちか)?\d+かい\b|B?\d+F\b")       # names of maps that tell only the floor
CODE = re.compile(r"<[0-9A-F ]+>")        # how the reader writes a byte that is not a letter: a small picture, a place on the screen


def clean(text: str) -> str:
    """A name without the marks in front of it."""
    return " ".join(CODE.sub(" ", text).replace("( ", "(").split())


def image(picture) -> Image.Image:
    """A picture of the reader, ``(width, height, RGB bytes)``."""
    return Image.frombytes("RGB", picture[:2], picture[2])


class Ff3Game:
    """Reads one cartridge file. Parsed parts are kept."""
    worlds = 0
    world_numbers = tuple(WORLDS)
    world_scale = "half"
    kept = 24                              # map pictures in memory

    def __init__(self, key: str, path, patched=None, version: str = ""):
        reader = tool("ff3_nes")
        self.key, self.path = key, str(path)
        self.rom = reader.Rom(self.path)
        self.patch_note = ""
        if patched is not None:
            other = reader.Rom(str(patched))
            if other.fan:                                  # a translation that FFSentinel knows: its words stand beside the Japanese
                self.rom.other = other
                self.patch_note = "English beside the Japanese"
            else:                                          # another patch: the patched copy is what is read
                self.rom, self.patch_note = other, "read from the patched copy"
        self.media = tool("ff3_nes_media").Maps(self.rom)
        self.scripts = reader.Scripts(self.rom)
        self.book = reader.BOOK
        self.version = "Famicom, " + (version or "Japan")
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    @cached_property
    def fingerprint(self) -> str:
        other = getattr(self.rom, "other", None)
        return hashlib.sha256(bytes(self.rom.b) + (bytes(other.b) if other is not None else b"")).hexdigest()

    @cached_property
    def tables(self):
        from .tables import Ff3Tables
        return Ff3Tables(self)

    @cached_property
    def sound(self):
        return tool("ff3_nes_sound").Sound(self.rom)

    # ------------------------------------------------------------- text
    def said(self, i: int) -> str:
        """Text ``i`` in one line; with a translation "Japanese (English)"."""
        return " ".join(self.rom.said(i).split())

    def pair(self, i: int) -> tuple:
        """(the text of the cartridge, the English of a translation or "")"""
        other = getattr(self.rom, "other", None)
        own = clean((self.rom.text(i) or "").strip("\u3000"))
        return own, clean(self.rom.english(other, i) or "") if other is not None else ""

    def named(self, i: int) -> str:
        """Text ``i`` as a name: without the small picture or the place on the screen in front of it."""
        return clean(self.said(i))

    def short(self, i: int, most: int = 70) -> str:
        """The beginning of a line: of the English when a translation is loaded, else of the text of the cartridge."""
        own, english = self.pair(i)
        return (english or own)[:most]

    def item(self, i: int) -> str:
        return self.named(self.book["lists"]["items"][0] + i)

    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        lists = self.book["lists"]
        some = lambda kind: lambda: [self.said(i) for i in range(*lists[kind])]
        return {"All text": lambda: [self.said(i) for i in range(self.book["strings"]["count"])],
                "Story": some("story"), "Menus and messages": some("system"), "Lines of people": some("people"),
                "Names: items and spells": some("items"), "Names: what monsters do": some("attacks"), "Names: monsters": some("monsters"),
                "Names: summons": some("summons"), "Names: jobs": some("jobs"), "Battle messages": some("battle")}

    # ------------------------------------------------------------- maps
    @staticmethod
    def split(number: int) -> tuple:
        """(group, number in the group) of a map."""
        return number >> 8, number & 0xFF

    @cached_property
    def headers(self) -> Dict[int, dict]:
        """Map -> its header. Numbers that all hold the same empty map are left out."""
        heads = {n: self.media.header(*self.split(n)) for n in range(512)}
        often = Counter(bytes(h["raw"]) for h in heads.values())
        return {n: h for n, h in heads.items() if often[bytes(h["raw"])] < 8}

    @cached_property
    def map_numbers(self) -> tuple:
        return (*WORLDS, *self.headers)

    def own_name(self, number: int) -> str:
        name = self.headers[number]["name"] if number in self.headers else 0xFF
        return self.named(256 + name) if name != 0xFF else ""

    @cached_property
    def regions(self) -> Dict[int, int]:
        """Map without a name of a place -> a map that has one: the nearest on the way in from a world, by ways one can reach on foot and by scenes; for a
        map behind something a scene opens, the first of the maps that make up the same place."""
        found, come = {}, self.media.found()
        for number in self.headers:
            at, seen = number, set()
            while at in come and at not in seen and not self.is_place(at):
                seen.add(at)
                at = come[at]
            if at in self.headers and self.is_place(at):
                found[number] = at
        for maps in tool("ff3_editions").PLACES.values():
            named = next((n for n in maps if self.is_place(n)), None)
            if named is not None:
                found.update({n: named for n in maps if n not in found and n in self.headers})
        return found

    def is_place(self, number) -> bool:
        """Whether the game shows a name on entering that is more than a floor."""
        name = self.own_name(number)
        return bool(name) and not FLOOR.match(name)

    def place(self, number: int) -> str:
        """The name the game shows on entering; for a map without one, the named place it lies in."""
        if number in WORLDS:
            return WORLDS[number][2]
        own = self.own_name(number)
        if number not in self.regions or self.regions[number] == number:
            return own
        around = self.own_name(self.regions[number])
        return f"{own}, {around}" if own else f"in {around}"

    def area(self, number: int) -> str:
        """The named place that a map is or lies in, or "" when none is known."""
        if number in WORLDS:
            return WORLDS[number][2]
        return self.own_name(self.regions[number]) if number in self.regions else self.own_name(number)

    def map_label(self, number: int) -> str:
        return self.place(number) if number in WORLDS else f"{number}  {self.place(number)}".rstrip()

    def own_number(self, number: int) -> str:
        group, n = self.split(number)
        return f"{n} of the {GROUPS[group]} ({number} here)"

    @cached_property
    def rooms(self) -> Dict[tuple, List[int]]:
        """(layout, x, y) of a square that does something -> the maps on which one gets there on foot. Maps that share a layout are its rooms."""
        out: Dict[tuple, List[int]] = {}
        for number in self.headers:
            group, own = self.split(number)
            for x, y, *_ in self.media.reached(group, own)[1]:
                out.setdefault((self.media.layout_number(group, own), x, y), []).append(number)
        return out

    def _inside(self, number: int, x: int, y: int) -> dict:
        """What the chest on a square holds; ``number`` is the map in whose room it stands, for its flags tell gil from items."""
        return next(dict(zip(("kind", "value", "battle"), held)) for at_x, at_y, _what, _n, *held in self.media.holds(*self.split(number)) if (at_x, at_y) == (x, y))

    def held(self, chest: dict) -> str:
        """What a chest or hidden thing of a map holds."""
        kind, value = chest["kind"], chest["value"]
        text = f"{value:,} gil" if kind == "gil" else ("20 of " if value in tool("ff3_editions").ARROWS else "") + self.item(value)
        return text + (f", then battle {chest['battle']}: {self.tables.name('formations', chest['battle'])}" if chest["battle"] is not None else "")

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or world."""
        if number not in self._objects:
            found = {"exits": [], "triggers": [], "people": [], "chests": []}
            if number in WORLDS:
                world, group, _name = WORLDS[number]
                for x, y, _square, what, n in self.media.world_marks(world):
                    if what == "map":
                        found["exits"].append({"x": x, "y": y, "map": 256 * group + n, "what": "way"})
                    else:
                        found["triggers"].append({"x": x, "y": y, "event": n})
            else:
                group, own = self.split(number)
                layout = self.media.layout_number(group, own)
                for x, y, _square, what, n in self.media.marks(group, own):
                    rooms = self.rooms.get((layout, x, y), ())
                    at = {"x": x, "y": y, "what": what, **({"room": rooms[0]} if rooms and number not in rooms else {})}
                    if what in DOORS:
                        found["exits"].append({**at, "map": 256 * group + n})
                    elif what in ("back", "world"):
                        found["exits"].append(at)
                    elif what == "event":
                        found["triggers"].append({**at, "event": n})
                    else:
                        found["chests"].append({**at, "chest": n, "number": 256 * group + n, **self._inside(rooms[0] if rooms and number not in rooms else number, x, y)})
                for index, (who, x, y, flags) in enumerate(self.media.people(group, own)):
                    found["people"].append({"x": x, "y": y, "who": who, "flags": flags, "index": index, "group": group, "figure": self.media.figure_of(group, who)})
            self._objects[number] = found
        return self._objects[number]

    def map_image(self, number: int):
        """(image, pixels per square). The worlds are drawn at half size, 8 pixels a square."""
        if number not in self._images:
            if number in WORLDS:
                whole = image(self.media.world_picture(WORLDS[number][0]))
                result = whole.resize((whole.width // 2, whole.height // 2), Image.Resampling.BOX), 8
            else:
                result = image(self.media.picture(*self.split(number))), 16
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def song_choices(self, number: int) -> list:
        """[(flags set, flags clear, song)] of a map: one entry without flags, or the choices of a map whose song depends on flags. 127 is silence."""
        song = self.headers[number]["song"]
        return (self.scripts.songs(song & 7) or []) if song & 0x80 else [([], [], song)]

    def music(self, number: int) -> List[str]:
        out = []
        for on, off, song in self.song_choices(number):
            need = [f"flag {f} set" for f in on] + [f"flag {f} clear" for f in off]
            what = "silence" if song == 0x7F else f"song {song}"
            out.append(("  else " if out else "music: ") + what + (" while " + " and ".join(need) if need else ""))
        return out

    def fights(self, number: int) -> tuple:
        """(chance of 256 at a step, row of ``encounters``, ground behind the battle) of a map."""
        rom = self.rom
        return rom.row("map_rates", number)["of_256"], rom.row("map_rows", number)["encounters"], rom.row("map_battles", number)["ground"]

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        if number in WORLDS:
            world, group, _name = WORLDS[number]
            found = self.objects(number)
            return [f"world {world} of the game, 256 x 256 squares", f"its maps are those of the {GROUPS[group]}",
                    f"{len(found['exits'])} squares lead into a map, {len(found['triggers'])} start an event", "",
                    "Battles depend on where one walks:", "Data Browser, Encounters."]
        head, (group, own) = self.headers[number], self.split(number)
        lines = [f"32 x 32 squares, layout {self.media.layout_number(group, own)}, set of squares {head['tiles']}",
                 f"one enters at {head['x']},{head['y']}"]
        lines += self.music(number)
        if any(e["what"] == "world" for e in self.objects(number)["exits"]):
            lines.append("out to the world at {},{}".format(*self.media.comes_out(group, own)))
        rate, row, ground = self.fights(number)
        lines.append(f"ground behind a battle: {ground & 31}" + (", the party must stay tiny here" if ground & 0x20 else ""))
        if rate:
            formations = self.rom.row("encounters", row)["formations"]
            lines += ["", f"a battle at a step in {rate} of 256 cases (row {row}):",
                      *(f"  {n} of 64: {256 * group + f} {self.tables.name('formations', 256 * group + f)}" for f, n in zip(formations, (12, 12, 12, 12, 6, 6, 3, 1)))]
        else:
            lines += ["", "no battles by chance"]
        return lines

    # ----------------------------------------------------------- people
    def person(self, group: int, who: int) -> str:
        """What a person is, in a few words: a shop, an inn, or the first thing they say."""
        if who in INNS or who in CHOCOBO:
            return "keeps an inn" if who in INNS else "the fat Chocobo, which keeps things"
        shop = self.scripts.shop(group, who)
        if shop:
            return f"shop: {SIGNS[shop[0]]}"
        record = self.scripts.person(group, who)
        if not record:
            return "says nothing"
        choices, lines = record
        first = next((n for n in lines if n is not None), None)
        return self.short((768 if group else 512) + first) if first is not None else f"scene {choices[-1][2]}" if choices else "says nothing"

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest; for one in another room of the layout, whose room that is."""
        return self._line(kind, item) + (f" (in the room of map {item['room']})" if "room" in item else "")

    def _line(self, kind: str, item: dict) -> str:
        if kind == "exits":
            if "map" not in item:
                return "back to where one came from" if item["what"] == "back" else "out to the world, at the place of the map"
            return f"{item['what']} to {item['map']} {self.place(item['map'])}".rstrip()
        if kind == "chests":
            return ("hidden: " if item["what"] == "hidden" else "") + f"chest {item['chest']}: {self.held(item)}"
        if kind == "triggers":
            return f"event {item['event']}"
        return f"person {item['who']:02X}, figure {item['figure']}: {self.person(item['group'], item['who'])}"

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
        if table == "jobs":
            return "characters", f"battle{row.id:02d}"
        if table == "items" and row.id < 0x58:
            return "characters", f"weapon{row.id:02d}"
        return None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> the places whose header names it, then the battles."""
        where = defaultdict(list)
        for number in self.headers:
            place = self.area(number)
            for _on, _off, song in self.song_choices(number):
                if place and place not in where[song]:
                    where[song].append(place)
        for song, when in BATTLE_SONGS.items():
            where[song].insert(0, when)
        return where

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file of two passes of the song's loop."""
        reader = tool("ff3_nes_sound")

        def midi(n):
            player = reader.player(self.sound, n)
            player.run(rounds=2)
            return reader.midi(player.events, player.ticks, [v.kind for v in player.v])
        return [{"number": n, "name": f"song{n:02d}", "title": "", "where": self.song_uses.get(n, []), "make": lambda n=n: midi(n)} for n in range(reader.SONGS)]

    @cached_property
    def samples(self) -> List[dict]:
        """The sound effects, each played once: ``{name, make}``; ``make()`` returns a WAV file."""
        reader = tool("ff3_nes_sound")

        def sound(n):
            player = reader.player(self.sound, effect=n)
            frames, _again = player.run(rounds=1)
            out = io.BytesIO()
            with wave.open(out, "wb") as w:
                w.setnchannels(1)
                w.setsampwidth(2)
                w.setframerate(reader.RATE)
                w.writeframes(reader.render(frames, [v.kind for v in player.v]))
            return out.getvalue()
        return [{"name": f"sound{n:02d}", "make": lambda n=n: sound(n)} for n in range(reader.EFFECT_COUNT)]


def game_of(data, key: str) -> Optional[Ff3Game]:
    """The loaded game of the edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        base = getattr(files, "base", None)
        files.game = Ff3Game(key, (base or files).path, files.path if base is not None else None, (base or files).version)
        if base is not None:
            files.game.version += f", {files.game.patch_note}"
    return files.game
