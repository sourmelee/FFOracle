"""Final Fantasy IV Advance: the loaded file.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff4-gba.md``. The game counts its worlds among
its maps (0, 1, 2 and 350). The dungeons it adds draw their floors from pools of maps. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
import re
from collections import defaultdict, deque
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import tool

LABELS = {"ff4-gba": "Advance"}
WORLDS = {0: "Overworld", 1: "Underworld", 2: "Moon", 350: "Overworld of the Lunar Ruins"}
ADDED = ("Lunar Ruins", "Cave of Trials")
LUNAR_WORLD = 350
MONSTERS = range(735, 1031)                # scripts that monsters use
CHECK, SPOT = 5, 8                         # kinds of people that nobody sees: a square that starts something
SPEAKER = re.compile(r"\{(?:1[67][0-9A-F]|18[23])\}")          # which face, which window


class AdvanceGame:
    """Reads one file. Parsed parts are kept."""
    worlds = 0
    world_numbers = tuple(WORLDS)
    kept = 24                              # map pictures in memory

    def __init__(self, key: str, path):
        self.key, self.path = key, str(path)
        self.rom = tool("ff4_gba_media").Media(self.path)
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    version = "Game Boy Advance, USA"

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.rom.b).hexdigest()

    @cached_property
    def tables(self):
        from .tables import AdvanceTables
        return AdvanceTables(self)

    # ------------------------------------------------------------- maps
    @cached_property
    def headers(self) -> Dict[int, dict]:
        """Map -> its header; numbers without a map are left out."""
        rows = ((m, self.rom.row("maps", m)) for m in range(self.rom.count("maps")))
        return {m: row for m, row in rows if row["layout"] and m not in WORLDS}

    @cached_property
    def map_numbers(self) -> tuple:
        return (*WORLDS, *self.headers)

    @cached_property
    def floors(self) -> Dict[int, str]:
        """Map -> which floors of an added dungeon it can be, or which floor it lies behind."""
        found = defaultdict(list)
        for k, name in enumerate(ADDED):
            for floor, maps in self.rom.ruins(k):
                for m in maps:
                    found[m].append((name, floor))
        out = {}
        for m, places in found.items():
            floors = [floor for _name, floor in places]
            if len(floors) == 1:
                which = f"floor {floors[0]}"
            else:
                together = floors[-1] - floors[0] == len(floors) - 1
                which = f"one of floors {floors[0]} to {floors[-1]}" if together else f"one of floors {', '.join(map(str, floors))}"
            out[m] = f"{places[0][0]}, {which}"
        # the places behind a floor have no name either: they take that of the floor whose doors lead there
        waiting = deque((d["map"], f"{ADDED[0]}, on its overworld") for d in self.objects(LUNAR_WORLD)["exits"])
        waiting += [(d["map"], name.replace(", ", ", behind ", 1)) for m, name in sorted(out.items()) for d in self.objects(m)["exits"]]
        while waiting:
            m, name = waiting.popleft()
            if m in self.headers and m not in out and not self.rom.place(m):
                out[m] = name
                waiting += [(d["map"], name) for d in self.objects(m)["exits"]]
        return out

    @cached_property
    def regions(self) -> Dict[int, int]:
        """Map -> the map that one enters from a world and that doors lead on from; the nearest where there are several."""
        found, waiting = {}, deque((e["map"], e["map"]) for world in WORLDS for e in self.objects(world)["exits"])
        while waiting:
            number, region = waiting.popleft()
            if number not in WORLDS and number not in found:
                found[number] = region
                waiting += [(door["map"], region) for door in self.objects(number)["exits"]]
        return found

    def place(self, number: int) -> str:
        """The name the game shows, and the town or castle a room belongs to: "Inn (Kaipo)"."""
        if number in WORLDS:
            return WORLDS[number]
        if number in self.floors:
            return self.floors[number]
        own = self.rom.place(number)
        if not own and number > LUNAR_WORLD:
            return "(no door leads here)"
        if re.fullmatch(r"(Not Used|Search) \d+", own):    # what the developers left in the list of names
            return f"({own.lower()})"
        around = self.rom.place(self.regions.get(number, number)).split(",")[0]
        return own if not around or around in own else f"{own} ({around})".strip()

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests of a map or world. Chests and doors stand in the floor of the map."""
        if number not in self._objects:
            rom, found = self.rom, {"exits": [], "triggers": [], "people": [], "chests": []}
            if number in WORLDS:
                for x, y, wide, high, to, to_x, to_y, way, _name in rom.entrances(number):
                    found["exits"].append({"x": x, "y": y, "wide": wide, "high": high, "map": to, "to_x": to_x, "to_y": to_y, "way": way})
            else:
                width, _height, _layers, floors = rom.layout(number)
                doors, chests = {d[0]: d for d in rom.doors(number, floors)}, {c["square"]: c for c in rom.chests(number)}
                for level, floor in enumerate(floors):
                    for i, value in enumerate(floor):
                        at = {"x": i % width, "y": i // width}
                        if value in doors and not any(e["x"] == at["x"] and e["y"] == at["y"] for e in found["exits"]):
                            _v, to, x, y, way, *_rest = doors[value]
                            found["exits"].append({**at, "map": to, "to_x": x, "to_y": y, "way": way, "level": level})
                        elif value in chests and not any(c["square"] == value for c in found["chests"]):
                            found["chests"].append({**at, **chests[value], "number": 32 * number + value - 0x20})
            seen = []
            for table in ("people", "people_2"):
                for p in rom.persons(rom.row("maps", number)[table]):
                    if p["kind"] and p not in seen:
                        seen.append(p)
                        found["triggers" if p["kind"] in (CHECK, SPOT) else "people"].append({**p, "later": table == "people_2"})
            self._objects[number] = found
        return self._objects[number]

    def own_script(self, number: int) -> Optional[int]:
        """The script that runs when one enters a map."""
        return next((p["script"] for p in self.rom.people(number) if not p["kind"] and p["script"]), None)

    def map_image(self, number: int):
        """(image, pixels per tile). The worlds are drawn at half size, 8 pixels a tile."""
        if number not in self._images:
            world = number in WORLDS
            canvas, colours = self.rom.world_image(self.rom.WORLDS[number]) if world else self.rom.map_image(number)
            image = Image.frombytes("P", (canvas.w, canvas.h), b"".join(map(bytes, canvas.rows)))
            image.putpalette([v for colour in (list(colours) + [(0, 0, 0)] * 256)[:256] for v in colour])
            image = image.convert("RGB")
            result = (image.resize((canvas.w // 2, canvas.h // 2), Image.Resampling.BOX), 8) if world else (image, 16)
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        lines = []
        if number in WORLDS:
            return ["", "Encounters depend on the place:", "Data Browser, Encounters of the worlds."] if number in self.rom.AREAS else ["", "no battles by chance"]
        head, (width, height, layers, floors) = self.headers[number], self.rom.layout(number)
        lines += [f"{width} x {height} squares, {len(layers)} layers, {len(floors)} level{'s' * (len(floors) > 1)}", f"set of tiles {head['look']}, layout {head['layout']}, floor {head['floor']}"]
        script = self.own_script(number)
        if script:
            lines.append(f"script {script} runs on entering")
            songs = list(dict.fromkeys(self.rom.word("song", d["song"]) for _at, op, d in self.rom.script(script)[0] if op in (0x76, 0x77)))
            lines += [f"music {', '.join(s.strip() for s in songs)}"] if songs else []
        partner = self.partners.get(number)
        lines += [f"on the Super Famicom: map {partner[0]}"] if partner else []
        fights = self.rom.encounters(number)
        if fights:
            chance = tool("ff4_gba").CHANCE
            lines += ["", f"a battle at a step in {fights[8]} of 256 cases:", *(f"  {n} of 256: {f} {self.tables.name('formations', f)}" for f, n in zip(fights, chance))]
        return lines

    @cached_property
    def partners(self) -> Dict[int, tuple]:
        """Map -> (map of the Super Famicom cartridge, x, y added to a place there)."""
        return tool("ff4_gba_snes").pairs()

    # ----------------------------------------------------------- events
    @cached_property
    def callers(self) -> Dict[int, List[int]]:
        """Script -> maps that run it on entering, or whose people start it, or that a script of theirs jumps to."""
        out = defaultdict(list)
        for number in self.map_numbers:
            for script in (self.own_script(number), *(p["script"] for kind in ("people", "triggers") for p in self.objects(number)[kind])):
                if script and number not in out[script]:
                    out[script].append(number)
        for script in list(out):
            for _at, other, _offset in self.rom.targets(script):
                if other not in out and other not in MONSTERS:
                    out[other] = list(out[script])
        return dict(out)

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            return f"to {'' if item['map'] in WORLDS else str(item['map']) + ' '}{self.place(item['map'])} at {item['to_x']},{item['to_y']}"
        if kind == "chests":
            return self.tables.chest_text(item)
        look = f"picture {item['figure']}, " if kind == "people" else ""
        return f"{look}script {item['script']} at {item['offset']}" if item["script"] else f"{look}no script"

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Does the event with this summary belong to the person or trigger?"""
        return f" at {item['x']},{item['y']}:" in summary

    # ------------------------------------------------------------- text
    def words(self, i: int) -> str:
        """A text without the codes of faces and windows; a key starts a new line."""
        return SPEAKER.sub("", self.rom.text(i)).replace("{key}", "\n").strip()

    @cached_property
    def all_texts(self) -> List[str]:
        return [self.words(i) for i in range(len(self.rom.codes))]

    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        names, count = self.rom.d["text"]["names"], self.rom.count
        some = lambda kind, n: lambda: [self.words(names[kind] + i) for i in range(n)]
        return {"All text": lambda: self.all_texts, "Names: monsters": some("monsters", count("monsters")), "Names: items": some("items", count("items")), "Help: items": some("item_help", count("items")),
                "Names: spells": some("spells", 174), "Help: spells": some("spell_help", 72), "Names: commands": some("commands", 43), "Names: members": some("members", 12),
                "Names: places": some("places", 360), "Developers: places (Japanese)": lambda: [self.rom.ascii("place_names", i, "shift_jis") for i in range(count("place_names"))],
                "Developers: pictures": lambda: [self.rom.ascii("debug_names", i) for i in range(count("debug_names"))]}

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @staticmethod
    def picture_of(table: str, row) -> Optional[tuple]:
        """(gallery page, key) of the picture of a record, for the Data Browser."""
        if table == "monsters":
            return "monsters", f"monster{row.id:03d}"
        if table == "characters":
            from .pictures import JOBS
            return "characters", f"party{JOBS[row.id if row.id < 14 else 14]:02d}"
        return None

    # ------------------------------------------------------------ music
    @cached_property
    def song_uses(self) -> Dict[int, List[str]]:
        """Song -> what plays it: the scripts of maps, then those of monsters."""
        where, rom = defaultdict(list), self.rom

        def heard(song, place):
            if place and place not in where[song]:
                where[song].append(place)
        for script in range(1, rom.nscripts + 1):
            songs = [d["song"] for _at, op, d in rom.script(script)[0] if op in (0x76, 0x77)]
            for number in self.callers.get(script, [])[:3] if songs else ():
                for song in songs:
                    heard(song, self.place(number))
        return where

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, title, where, make}``; ``make()`` returns a MIDI file. Sounds come behind the songs."""
        first, rom = self.rom.MUSIC, self.rom
        numbers = [i for i in (*range(first, rom.NSONGS), *range(first)) if rom.song(i)[4]]
        return [{"number": i, "name": f"{'song' if i >= first else 'sound'}{i:03d}", "title": rom.song_name(i), "where": self.song_uses.get(i, []),
                 "make": lambda n=i: rom.song_midi(n)} for i in numbers]

    @cached_property
    def samples(self) -> List[dict]:
        """``{name, make}``; ``make()`` returns a WAV file."""
        return [{"name": f"sample{i:03d}", "make": lambda w=at: self.rom.sample_wav(w)} for i, at in enumerate(self.rom.samples())]


def game_of(data, key: str) -> Optional[AdvanceGame]:
    """The loaded game of an edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = AdvanceGame(key, files.path)
    return files.game
