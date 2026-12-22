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

LABELS = {"ff5-snes": "SNES", "ff5-gba": "Advance", "ff5-psx": "PlayStation"}
WORLDS = 5                                 # maps 0-4 are the three worlds and two sea floors
READERS = {"ff5-snes": ("ff5_snes_media", "Media"), "ff5-gba": ("ff5_gba_media", "Advance"),
           "ff5-psx": ("ff5_psx", "Anthology")}


def picture(canvas, palette, clear: Optional[int] = 16) -> Image.Image:
    """RGBA from a canvas of colour numbers; numbers divisible by ``clear`` are transparent."""
    image = Image.frombytes("P", (canvas.w, canvas.h), b"".join(bytes(row) for row in canvas.rows))
    colours = (list(palette) + [(0, 0, 0)] * 256)[:256]
    alpha = [0 if clear and i % clear == 0 else 255 for i in range(256)]
    image.putpalette([v for colour, a in zip(colours, alpha) for v in (*colour, a)], "RGBA")
    return image.convert("RGBA")


class RomGame:
    """Reads one edition. Parsed parts are kept."""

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
            return "SNES, English translation by RPGe" if self.rom.rpge else "SNES, Japan"
        return {"ff5-gba": "Game Boy Advance, USA", "ff5-psx": "PlayStation, Anthology, USA"}[self.key]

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

    def objects(self, number: int) -> dict:
        """Exits, triggers, people and chests; the last map number has no entry of its own."""
        if number not in self._objects:
            empty = {"exits": [], "triggers": [], "people": [], "chests": []}
            self._objects[number] = self.script.objects(number) if number + 1 < self.script.maps else empty
        return self._objects[number]

    def header(self, number: int) -> dict:
        """Named fields of a map header."""
        raw = self.rom.header(number)
        return {f["key"]: int.from_bytes(raw[f["at"]:f["at"] + f["width"]], "little")
                for f in self.rom.tables["map_headers"]["fields"]}

    def map_image(self, number: int):
        """(image, pixels per tile). World maps are drawn at half size: 2048 x 2048, 8 pixels a tile."""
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

    @cached_property
    def list_users(self) -> Dict[int, List[int]]:
        """Event list -> maps whose people or triggers name it."""
        out = defaultdict(list)
        for number in self.map_numbers:
            found = self.objects(number)
            for item in found["triggers"] + found["people"]:
                if number not in out[item["list"]]:
                    out[item["list"]].append(number)
        return dict(out)

    # ------------------------------------------------------------- text
    def dialogue(self, number: int) -> str:
        return self.rom.text(number)

    @property
    def dialogues(self) -> int:
        """How many dialogues there are; on Advance the container holds every text of the game."""
        return 6009 if self.gba else 2160

    # --------------------------------------------------------- pictures
    @cached_property
    def effects(self) -> List[int]:
        """Actions with a battle animation this reader can draw; summons have code of their own."""
        return [i for i in range(18, 510 if self.gba else 256) if self.rom.effect(i)]

    # ------------------------------------------------------------ music
    @cached_property
    def songs(self) -> List[dict]:
        """``{number, name, where, make}``; ``make()`` returns a MIDI file."""
        where = defaultdict(list)
        for number in self.map_numbers:
            if number >= WORLDS:
                name = self.place(number)
                song = self.header(number)["music"]
                if name and name not in where[song]:
                    where[song].append(name)
        out = []
        if self.key == "ff5-psx":
            songs = self.rom.disc.songs()                  # 15 of the 72 numbers are recorded streams, not songs
            for i, (source, n) in enumerate(self.rom.disc.song_numbers()):
                if source == "seq":
                    out.append((i, f"song{i:02d}", lambda s=songs[n][2]: self.rom.disc.midi(s)))
        elif self.gba:
            count = tool("ff5_gba_media").NSONGS
            out = [(i, f"song{i:03d}", lambda n=i: self.rom.song_midi(n)) for i in range(count) if self.rom.song(i)[4]]
        else:
            out = [(i, f"song{i:02d}", lambda n=i: self.rom.song_midi(n)) for i in range(72)]
        return [{"number": i, "name": name, "where": where.get(i, []), "make": make} for i, name, make in out]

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
