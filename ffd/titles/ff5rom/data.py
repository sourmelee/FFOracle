"""Final Fantasy V for SNES, Game Boy Advance and PlayStation: one loaded cartridge or disc.

The readers are FFSentinel's; formats and evidence are in its ``docs/games/ff5-snes*.md``,
``ff5-gba*.md`` and ``ff5-psx.md``. Nothing here needs Tk.
"""
from __future__ import annotations

import hashlib
from collections import defaultdict
from functools import cached_property
from typing import Dict, List, Optional

from PIL import Image

from ..ffsentinel import tool
from ..named_story import NamedStory

LABELS = {"ff5-snes": "SNES", "ff5-gba": "Advance", "ff5-psx": "PlayStation"}
WORLDS = 5                                 # maps 0-4 are the three worlds and two sea floors
READERS = {"ff5-snes": ("ff5_snes_media", "Media"), "ff5-gba": ("ff5_gba_media", "Advance"),
           "ff5-psx": ("ff5_psx", "Anthology")}


class RomGame(NamedStory):
    """Reads one edition. Parsed parts are kept."""
    worlds = WORLDS
    STORY = "ff5"

    def __init__(self, key: str, path):
        module, name = READERS[key]
        self.key, self.path = key, str(path)
        self.rom = getattr(tool(module), name)(str(path))
        self.script = tool("ff5_script").Script(self.rom)
        self.gba = self.rom.gba
        self._objects: Dict[int, dict] = {}
        self._images: Dict[object, tuple] = {}

    @property
    def version(self) -> str:
        """What exactly is loaded, for notes."""
        if self.key == "ff5-snes":
            return ("SNES, English translation by RPGe" if self.rom.rpge else "SNES, Japan") + getattr(self, "patched", "")
        return {"ff5-gba": "Game Boy Advance, USA", "ff5-psx": "PlayStation, Anthology, USA"}[self.key] + getattr(self, "patched", "")

    @cached_property
    def fingerprint(self) -> str:
        """Hash of the loaded image, for the picture cache."""
        return hashlib.sha256(self.rom.b).hexdigest()

    @cached_property
    def tables(self):
        from .tables import RomTables
        return RomTables(self)

    # ------------------------------------------------------------- maps
    @property
    def map_numbers(self) -> range:
        return range(self.script.maps)

    def place(self, number: int) -> str:
        """Place name on one line. SNES and PlayStation leave it empty where the game shows none."""
        return " ".join(self.script.place(number).split())

    def story_source(self):
        return self.script

    def story_rows(self, kind, item):
        return self.script.lists_of(item)[0]

    def objects(self, number: int, state=None) -> dict:
        """Exits, triggers, people and chests; the last map number has no entry of its own. ``state``: a point of the story (``map_states``), for who is there then."""
        if state is not None:
            return self.objects_at(number, self.story_marks(state))
        if number not in self._objects:
            empty = {"exits": [], "triggers": [], "people": [], "chests": []}
            self._objects[number] = self.script.objects(number) if number + 1 < self.script.maps else empty
        return self._objects[number]

    def header(self, number: int) -> dict:
        """Named fields of a map header."""
        raw = self.rom.header(number)
        return {f["key"]: int.from_bytes(raw[f["at"]:f["at"] + f["width"]], "little")
                for f in self.rom.tables["map_headers"]["fields"]}

    #: what the Maps page can draw into a map's picture, beside its marks
    map_layers = {"figures": "People as figures"}

    def map_image(self, number: int, layers=(), state=None):
        """(image, pixels per tile). World maps are drawn at half size: 2048 x 2048, 8 pixels a tile. ``layers``: "figures" for the people where they stand
        on entering, among the layers of the map; ``state``: the point of the story, for who is there."""
        if "figures" in layers and number >= WORLDS and self.objects(number)["people"]:
            rows = self.rom.map_image(number, True if state is None else self.story.stands(self.story_marks(state), number))
            return Image.frombytes("RGB", (1024, len(rows)), b"".join(rows)), 16
        if number not in self._images:
            if number < WORLDS:
                rows, palette = self.rom.world_image(number)
                size = len(rows[0]), len(rows)
                image = Image.frombytes("P", size, b"".join(bytes(r) for r in rows))
                image.putpalette([v for c in list(palette)[:256] for v in c])
                result = image.convert("RGB").resize((size[0] // 2, size[1] // 2), Image.Resampling.BOX), 8
            else:
                rows = self.rom.map_image(number)
                result = Image.frombytes("RGB", (1024, len(rows)), b"".join(rows)), 16
            if len(self._images) >= 24:
                self._images.pop(next(iter(self._images)))
            self._images[number] = result
        return self._images[number]

    def encounters(self, number: int) -> Optional[tuple]:
        """(encounter group, rate 0-3) of a map; world maps choose by area and terrain."""
        if number < WORLDS or number >= 512:
            return None
        group = self.rom.row("map_groups", number)
        rate = self.rom.row("map_rates", number // 4)[0] >> 2 * (number % 4) & 3
        return group[0] | group[1] << 8, rate

    # what the Maps page writes beside a map
    def notes(self, number: int) -> List[str]:
        if number < WORLDS:
            return ["", "Encounters depend on the area and the terrain:", "Data Browser, World encounters."] if number < 3 else []
        head, layers = self.header(number), self.header(number)["tilemaps"]
        lines = [f"tileset {head['tileset'] & 63}, properties {head['properties']}, palette {head['palette']}",
                 "layouts of layers 1-3: " + ", ".join(str((layers >> 10 * i & 1023) - 1) if layers >> 10 * i & 1023 else "none" for i in range(3)),
                 f"battle background {head['background']}", f"music {head['music']}"]
        found = self.encounters(number)
        if found and found[0]:
            row = self.tables.row("encounter_groups", found[0])
            lines += ["", f"encounter group {found[0]}, rate {found[1]} of 3", *(f"  {self.script.formation(f)}" for _l, _t, f in row.links)]
        return lines

    def line(self, kind: str, item: dict) -> str:
        """One line about a person, trigger, exit or chest."""
        if kind == "exits":
            return f"to {item['map']} {self.place(item['map'])} at {item['to_x']},{item['to_y']}"
        if kind == "chests":
            fight = f", after a fight: {self.script.battle(item['battle'])}" if "battle" in item else ""
            return self.tables.row("chests", item["number"]).name + fight
        rows, talk, _left = self.script.lists_of(item)
        says = f": {self.script.said(talk[0], 60)}" if talk else f": event {rows[0][1]}" if rows else ""
        now = "" if "now" not in item or len(rows) < 2 and item["now"] is not None else ", now nothing" if item["now"] is None else f", now event {item['now']}"
        return f"list {item['list']}" + (f", picture {item['sprite']:02X}" if kind == "people" else "") + now + says

    @staticmethod
    def starts(item: dict, summary: str) -> bool:
        """Does the event with this summary belong to the person or trigger?"""
        kind = "trigger" if "square" in item else "person"                    # both count their lists from 0
        return summary.startswith(kind) and (f"at {item['x']},{item['y']}," in summary or f"list {item['list']}:" in summary)

    # ------------------------------------------------------------- text
    def dialogue(self, number: int) -> str:
        return self.rom.text(number)

    @property
    def dialogues(self) -> int:
        """How many dialogues there are; on Advance the container holds every text of the game."""
        return 6009 if self.gba else 2160

    def texts(self) -> Dict[str, object]:
        """Label -> function that returns the lines."""
        from .export import NAMES, names
        out = {"All text" if self.gba else "Dialogue": lambda: [self.dialogue(i) for i in range(self.dialogues)]}
        for kind in NAMES:
            if names(self, kind):
                out[f"Names: {kind}"] = lambda k=kind: names(self, k)
        return out

    # --------------------------------------------------------- pictures
    def pictures(self, kind: str):
        from .pictures import pictures
        return pictures(self, kind)

    @cached_property
    def effects(self) -> List[int]:
        """Actions with a battle animation this reader can draw; summons have code of their own."""
        return [i for i in range(18, 510 if self.gba else 256) if self.rom.effect(i)]

    # ------------------------------------------------------------ music
    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, where, make}``; ``make()`` returns a MIDI file, or a WAV file where ``ext`` says so."""
        where = defaultdict(list)
        for number in self.map_numbers:
            if number >= WORLDS:
                name = self.place(number)
                song = self.header(number)["music"]
                if name and name not in where[song]:
                    where[song].append(name)
        out, recorded = [], set()
        if self.key == "ff5-psx":
            disc, wav = self.rom.disc, tool("ff5_psx").wav
            songs = disc.songs()                           # 15 of the 72 numbers are recorded streams, not songs
            for i, (source, n) in enumerate(disc.song_numbers()):
                if source == "seq":
                    out.append((i, f"song{i:02d}", lambda s=songs[n][2]: disc.midi(s)))
                else:
                    recorded.add(i)
                    out.append((i, f"song{i:02d}", lambda f=source, c=n: wav(disc.stream(f, c), 37800, 2)))
        elif self.gba:
            count = tool("ff5_gba_media").NSONGS
            out = [(i, f"song{i:03d}", lambda n=i: self.rom.song_midi(n)) for i in range(count) if self.rom.song(i)[4]]
        else:
            out = [(i, f"song{i:02d}", lambda n=i: self.rom.song_midi(n)) for i in range(72)]
        return [{"number": i, "name": name, "where": where.get(i, []), "make": make, "ext": ".wav" if i in recorded else ".mid"}
                for i, name, make in out]

    @cached_property
    def samples(self) -> List[dict]:
        """``{name, make}``; ``make()`` returns a WAV file."""
        if self.key == "ff5-psx":
            psx = tool("ff5_psx")

            def make(name, raw):
                pcm, loop, _end = psx.adpcm(raw)
                return psx.wav(pcm, 44100 if name.startswith("music") else 22050, 1, loop)
            return [{"name": n, "make": lambda n=n, r=r: make(n, r)} for n, r in self.rom.disc.samples()]
        found = self.rom.samples() if self.gba else range(35)
        return [{"name": f"sample{i:03d}", "make": lambda s=s: self.rom.sample_wav(s)} for i, s in enumerate(found)]


def game_of(data, key: str) -> Optional[RomGame]:
    """The loaded game of an edition, shared by every view, or ``None``."""
    files = data.titles.get(key)
    if files is None:
        return None
    if getattr(files, "game", None) is None:
        files.game = RomGame(key, files.path)
    return files.game
