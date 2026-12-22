"""Pictures of the FF5 console editions: a list for the export and a catalogue for the gallery pages."""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Iterator

from PIL import Image

from ...services.graphics import GraphicsCatalog
from ..ffsentinel import tool
from .data import RomGame, game_of, picture

KINDS = ("characters", "monsters", "tilesets", "backgrounds", "effects")
CHARACTERS = ("Bartz", "Lenna", "Galuf", "Faris", "Krile")
FRAMES = "Actions: frames in order of use"


@dataclass(frozen=True)
class Picture:
    key: str                               # unique, also the file name of an export
    name: str                              # what it shows, "" when unknown
    group: str
    make: Callable[[], Image.Image]


def pictures(game: RomGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds,
            "effects": _effects}[kind](game)


def _characters(game):
    rom, jobs = game.rom, game.rom.names("jobs")
    member = lambda who, job: f"{CHARACTERS[who]}, {jobs[job]}" if job < len(jobs) else CHARACTERS[who]
    if game.gba:
        for i in range(140):
            yield Picture(f"party{i:03d}", member(i // 26, i % 26) if i < 130 else "", "Party in battle",
                          lambda n=i: picture(*rom.character(n)))
        media = tool("ff5_gba_media")
        for i in range(3):
            yield Picture(f"field{i}", "", "Field sprites", lambda n=i: _field_sheet(rom, media, n))
        for i in range(14):
            for v, look in enumerate(("colour", "grey", "blue")):
                yield Picture(f"portrait{i:02d}_{look}", "", "Portraits", lambda n=i, k=v: picture(*rom.portrait(n, k)))
        return
    for i in range(len(CHARACTERS) * 22):
        yield Picture(f"party{i // 22}_{i % 22:02d}", member(i // 22, i % 22), "Party in battle",
                      lambda n=i: picture(*rom.character(n // 22, n % 22)))
    palette = tool("ff5_snes_media").colours(rom.b[0x1FFC00:0x1FFC80])
    for i in range(0x69):
        yield Picture(f"field{i:02X}", "", "Field sprites", lambda n=i: picture(rom.npc(n), palette))


def _field_sheet(rom, media, sheet):
    """One of the three blocks of 16 x 16 field sprites."""
    canvas = media.Canvas(256, 256)
    for n, tile in enumerate(rom.tiles(rom.ptr(media.NPCS, sheet))):
        canvas.tile(tile, n // 4 % 16 * 16 + (n & 1) * 8, n // 64 * 16 + (n >> 1 & 1) * 8)
    return picture(canvas, rom.palette(0x315F6C)[:16])


def _monsters(game):
    rom = game.rom
    for row in game.tables.rows("monsters"):
        yield Picture(f"monster{row.id:03d}", row.name, "Bosses" if row.id >= (512 if game.gba else 256) else "Monsters",
                      lambda n=row.id: picture(*rom.monster(n)[:2]))


def _backgrounds(game):
    for i in range(34):
        if game.gba or i != 31:                            # 31 is drawn by code of its own on SNES and PlayStation
            yield Picture(f"background{i:02d}", "", "Battle backgrounds",
                          lambda n=i: picture(*game.rom.background(n), clear=None))


def _effects(game):
    rom, names, clear = game.rom, game.rom.names("spells"), 16 if game.gba else 8
    for i in game.effects:
        yield Picture(f"action{i:03d}", names[i] if i < len(names) else "", FRAMES,
                      lambda n=i: picture(*rom.effect(n), clear=clear))


# ------------------------------------------------------------------ tilesets
def _tilesets(game):
    """The 256 tiles of layers 1 and 2 for each combination of tileset, graphics and palette in use."""
    seen = {}
    for number in game.map_numbers:
        if number < 5:
            continue
        head = game.header(number)
        key = head["tileset"] & 63, head["graphics"], head["palette"]
        seen.setdefault(key, []).append(number)
    for (tileset, graphics, palette), numbers in sorted(seen.items()):
        names = list(dict.fromkeys(filter(None, map(game.place, numbers))))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")
        yield Picture(f"tileset{tileset:02d}_{graphics:06x}_{palette:02d}", label, f"Tileset {tileset:02d}",
                      lambda n=numbers[0]: picture(*game.rom.tileset(n)))


class RomPictures(GraphicsCatalog):
    EDITION = ""
    NOTE = "names come from the game's own tables."

    def build(self, kind, platform="", composed=True):
        self.assets.clear()
        self.images.clear()
        self.errors.clear()
        game = game_of(self.data, self.EDITION)
        if game is not None:
            for p in pictures(game, kind):
                self._add(p.key, f"{p.name or p.key}\n{p.key}" if p.name else p.key, p.group,
                          {"identity": p.name, "source": p.group, "edition": game.version}, p.make, f"{game.key}:{game.fingerprint}:{p.key}")
        return self.assets
