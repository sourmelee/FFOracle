"""Final Fantasy VI for SNES, PlayStation and Game Boy Advance: one loaded cartridge or disc. Android: ``android.py``.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff6-snes*.md``, ``ff6-psx.md``
and ``ff6-gba.md``. The disc holds the data of the Japanese cartridge and is read as one; the Advance
cartridge keeps the same records at other addresses, with more rows.
Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from .. import LIBRARY
from ..ffsentinel import tool
from ..named_story import NamedStory

LABELS = {"ff6-android": "Android", "ff6-snes": "SNES", "ff6-psx": "PlayStation", "ff6-gba": "Advance"}
WORLDS = ("World of Balance", "World of Ruin", "Serpent Trench")
EVENTS = 0xA0000                           # file offset of CA/0000; scripts are numbered from here


class RomGame(NamedStory):
    """Reads one cartridge. Parsed parts are kept."""
    STORY = "ff6"
    worlds = len(WORLDS)
    kept = 24                              # map pictures in memory

    def __init__(self, key: str, path):
        self.key, self.path = key, path
        self.rom = self._open()
        self.script = self._script()
        self._objects: Dict[int, dict] = {}
        self._images: Dict[int, tuple] = {}

    def _open(self):
        return tool("ff6_snes_media").Media(self.path)

    def _script(self):
        return tool("ff6_script").Script(self.rom)

    @property
    def version(self) -> str:
        return ("SNES, USA (sold as Final Fantasy III)" if self.rom.usa else "SNES, Japan") + getattr(self, "patched", "")

    @cached_property
    def fingerprint(self) -> str:
        return hashlib.sha256(self.rom.b).hexdigest()

    @cached_property
    def tables(self):
        from .tables import RomTables
        return RomTables(self)

    # ------------------------------------------------------------- maps
    @property
    def map_numbers(self) -> range:
        return range(self.rom.MAPS)

    def place(self, number: int) -> str:
        """Place name on one line; empty where the game shows none."""
        if number < self.worlds:
            return WORLDS[number]
        return " ".join(self.script.place(number).split()) if number in self.map_numbers else ""

    def story_source(self):
        return self.script

    def story_rows(self, kind, item):
        return item["event"]

    def objects(self, number: int, state=None) -> dict:
        """Exits, triggers, people and chests of a map. ``state``: a point of the story (``map_states``), for who is there and what they say then."""
        if state is not None:
            return self.objects_at(number, self.story_marks(state))
        if number not in self._objects:
            s, first = self.script, self.rom.u(self.rom.table("treasure_index")[0] + 2 * number) // 5
            people = [{**p, "x": p["x"], "y": p["y"]} for p in s.npcs(number)]
            chests = [{**c, "number": first + i} for i, c in enumerate(s.chests(number))]
            self._objects[number] = {"exits": s.exits(number), "triggers": s.triggers(number), "people": people, "chests": chests}
        return self._objects[number]

    def header(self, number: int) -> dict:
        return self.rom.map_info(number)

    #: what the Maps page can draw into a map's picture, beside its marks
    map_layers = {"figures": "People as figures"}

    def map_image(self, number: int, layers=(), state=None):
        """(image, pixels per tile). World maps are drawn smaller, 8 pixels a tile. ``layers``: "figures" for the people as they stand on entering, among the
        layers of the map; ``state``: the point of the story, for who is there."""
        if "figures" in layers and number >= self.worlds and self.objects(number)["people"]:
            there = None if state is None else self.story.stands(self.story_marks(state), number)
            w, h, rows = self.rom.map_image(number, people=self.script.npcs(number), there=there)
            return Image.frombytes("RGB", (w, h), b"".join(bytes(r) for r in rows)), 16
        if number not in self._images:
            result = self._make_map(number)
            if len(self._images) >= self.kept:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def _make_map(self, number: int):
        if number < self.worlds:
            w, h, rows = self.rom.world_image(number)
            image = Image.frombytes("P", (w, h), b"".join(bytes(r) for r in rows))
            image.putpalette([v for c in list(self.rom.world_palette(number))[:256] for v in c])
            return image.convert("RGB").resize((w // 2, h // 2), Image.Resampling.BOX), 8
        w, h, rows = self.rom.map_image(number)
        return Image.frombytes("RGB", (w, h), b"".join(bytes(r) for r in rows)), 16

    def encounters(self, number: int) -> Optional[tuple]:
        """(encounter group, rate 0-3) of a map with random battles; world maps choose by square and terrain."""
        if number < self.worlds or not self.header(number)["encounters"]:
            return None
        return self.rom.row("map_groups", number)[0], self.rom.row("map_rates", number // 4)[0] >> 2 * (number % 4) & 3

    def notes(self, number: int) -> List[str]:
        """What the Maps page writes beside a map."""
        start = f"starts with CA+{self.script.start_event(number) - EVENTS:05X}"
        if number < self.worlds:
            return [start] + (["", "Encounters depend on the square and the terrain:", "Data Browser, World encounters."] if number < 2 else [])
        h = self.header(number)
        lines = ["size " + " x ".join(map(str, h["sizes"][0])), "graphics " + ", ".join(map(str, h["graphics"])) + f"; layer 3: {h['bg3_graphics']}",
                 f"tilesets {h['tilesets'][0]}, {h['tilesets'][1]}, properties {h['tile_properties']}, palette {h['palette']}",
                 "layouts of layers 1-3: " + ", ".join(str(n) if n else "none" for n in h["tilemaps"]),
                 f"battle background {h['battle_background']}", f"music {h['song']}", start]
        found = self.encounters(number)
        if found:
            row = self.tables.row("encounter_groups", found[0])
            lines += ["", f"encounter group {found[0]}, rate {found[1]} of 3", *(f"  {self.tables.name('formations', f)}" for _l, _t, f in row.links)]
        return lines

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            back = item["map"] >= 0x1FE
            return "back to the map before" if back else f"to {item['map']} {self.place(item['map'])} at {item['to_x']},{item['to_y']}"
        if kind == "chests":
            return self.tables.row("chests", item["number"]).name
        look = f"picture {item['picture']}, " if kind == "people" else ""
        if "now" in item:                                    # at a point of the story: what the script comes to with its marks
            says = "" if item["event"] is None else f"CA+{item['event'] - EVENTS:05X}: {self.said_at(item['now'])}" if item["now"] else f"CA+{item['event'] - EVENTS:05X}, says nothing now"
            return look + (says or "no script")
        return look + ("no script" if item["event"] is None else f"CA+{item['event'] - EVENTS:05X}{self._says(item['event'], kind)}")

    def _says(self, event: int, kind: str) -> str:
        """The first dialogue of a script, for the lists of a map."""
        for at, raw, mode in self.script.steps(event, limit=12):
            if mode == "field" and raw[0] in (0x48, 0x4B):
                return ": " + self.said_at(at)
        return ""

    def said_at(self, at: int) -> str:
        """The dialogue a command shows, shortened for a list."""
        return self.said(int.from_bytes(self.script.rom.b[at + 1:at + 3], "little") & 0x1FFF, 60)

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Does the event with this summary belong to the person or trigger?"""
        return f"at {item['x']},{item['y']}" in summary

    # ------------------------------------------------------------- text
    def dialogue(self, number: int) -> str:
        return self.rom.dialogue(number) if number < self.rom.DIALOGUES else ""

    def said(self, number: int, limit: int = 150) -> str:
        text = " ".join(self.dialogue(number).split())
        return text if len(text) <= limit else text[:limit - 3] + "..."

    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        rom, out = self.rom, {"Dialogue": lambda: [self.dialogue(i) for i in range(rom.DIALOGUES)]}
        kinds, lists = tool("ff6_rom").KINDS, tool("ff6_rom").LISTS
        for kind in lists:
            out[kind.replace("_", " ").capitalize()] = lambda k=kind: [rom.text(k, i) for i in range(rom.count(k))]
        for kind in kinds:
            out[f"Names: {kind.replace('_', ' ')}"] = lambda k=kind: rom.names(k)
        return out

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    # ------------------------------------------------------------ music
    @cached_property
    def sound(self):
        return tool("ff6_snes_sound").Sound(None, self.rom.b)

    def song_places(self) -> Dict[int, List[str]]:
        """Song number -> places whose maps name it."""
        where = defaultdict(list)
        for number in range(self.worlds, len(self.map_numbers)):
            name, song = self.place(number), self.header(number)["song"]
            if name and name not in where[song]:
                where[song].append(name)
        return where

    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, where, make}``; ``make()`` returns a MIDI file, or a WAV file where ``ext`` says so."""
        where = self.song_places()
        out = [{"number": i, "name": f"song{i:02d}", "where": where.get(i, []), "make": lambda n=i: self.sound.song_midi(n)} for i in range(85)]
        return out + [{"number": 85, "name": "song_unused", "where": [], "make": lambda: self.sound.song_midi(85)}]

    @cached_property
    def samples(self) -> List[dict]:
        """``{name, make}``; ``make()`` returns a WAV file."""
        return [{"name": f"sample{i:02d}", "make": lambda n=i: self.sound.sample_wav(n)} for i in range(63)]


class DiscGame(RomGame):
    """The PlayStation disc: the same tables, maps and pictures, with its own text and sound."""
    version = "PlayStation, Anthology, USA"

    def _open(self):
        return tool("ff6_psx").Anthology(self.path)

    @cached_property
    def sound(self):
        return tool("ff6_psx").Sounds(self.rom.disc)

    def _stream(self, file: str, channel: int) -> bytes:
        return tool("ff6_psx").wav(self.rom.disc.stream(file, channel), 37800, 2)

    @cached_property
    def songs(self) -> List[dict]:
        psx, sound, where = tool("ff6_psx"), self.sound, self.song_places()
        blocks, out = {*sound.songs(), *psx.OWN}, []
        for i in range(psx.SONGS):
            source, n = sound.number(i)
            song = {"number": i, "name": f"song{i:02d}", "where": where.get(i, [])}
            if source != "seq":
                out.append({**song, "ext": ".wav", "make": lambda f=source, c=n: self._stream(f, c)})
            elif n in blocks and not sound.filler(n):      # 85 and 87 lead nowhere; 0, 37 and 81 to a copy of song 27
                out.append({**song, "make": lambda b=n: sound.song(b).midi()})
        return out

    @cached_property
    def samples(self) -> List[dict]:
        """The instruments, and the sound effects that are recordings."""
        psx, sound = tool("ff6_psx"), self.sound

        def make(raw):
            pcm, loop, _end = psx.adpcm(raw)
            return psx.wav(pcm, 44100, 1, loop)
        out = [{"name": f"sample{i:02d}", "make": lambda r=raw: make(r)} for i, raw in enumerate(sound.samples())]
        for i in range(psx.NUMBERS):
            file, channel = sound.number(i, psx.EFFECT_TABLE)
            if file != "seq":
                out.append({"name": f"effect{i:03d}", "make": lambda f=file, c=channel: self._stream(f, c)})
        return out


class AdvanceGame(RomGame):
    """Game Boy Advance: the SNES program and data moved, with added maps, monsters, items and Espers."""
    version = "Game Boy Advance, USA"

    def _open(self):
        return tool("ff6_gba").Advance(self.path)

    def _script(self):
        return tool("ff6_gba").AdvanceScript(self.rom)

    @cached_property
    def songs(self) -> List[dict]:
        """0-99 keep the song numbers of the SNES; from 100 on the entries are its sound effects."""
        where, rom, out = self.song_places(), self.rom, []
        for i in range(rom.NSONGS):
            if rom.song(i)[4]:
                name = f"song{i:02d}" if i < 100 else f"effect{i - 100:03d}"
                out.append({"number": i, "name": name, "where": where.get(i, []), "make": lambda n=i: rom.song_midi(n)})
        return out

    @cached_property
    def samples(self) -> List[dict]:
        return [{"name": f"sample{i:03d}", "make": lambda p=at: self.rom.sample_wav(p)} for i, at in enumerate(self.rom.samples())]


GAMES = {"ff6-snes": RomGame, "ff6-psx": DiscGame, "ff6-gba": AdvanceGame}


def game_of(data, key: str) -> Optional[RomGame]:
    """The loaded game of an edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if key == "ff6-android":                                # reads two files
        from .android import AndroidGame
        library = data.titles.get(LIBRARY)
        if files is None or library is None:
            return None
        paths = files.path, library.path
        if getattr(files, "game", None) is None or files.game.path != paths:
            files.game = AndroidGame(key, paths)
        return files.game
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = GAMES[key](key, files.path)
    return files.game
