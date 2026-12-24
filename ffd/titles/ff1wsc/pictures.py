"""Pictures of Final Fantasy for the WonderSwan Color, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..ffsentinel import tool
from ..rom_common import Picture
from ..wsc_common import WORLD, image, side, tiles
from .data import Ff1WscGame

NO_PALETTE = 0xFF
#: poses 11 and 12 of every class are a figure without clothes that nothing was seen to ask for (FFSentinel's page)
POSES, STAND_IN = 13, (11, 12)


def pictures(game: Ff1WscGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _characters(game):
    rom, tables = game.media, game.tables
    for c in range(12):
        code = c + 2 * (c > 5)                              # the higher classes stand eight further on
        yield Picture(f"battle{c:02d}", tables.name("classes", c), "Party in battle: 13 poses; the last two are a stand-in that nothing asks for",
                      lambda c=code: side([image(*rom.member(c, pose), clear=True) for pose in range(POSES)]), (24, 24))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look, number in sorted(rom.looks().items()):
        if look == 0xFF:
            continue
        names = where[look]
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") if names else "in scenes only"
        yield Picture(f"look{look:02X}", label, "People on the maps: each way and step the look has, in the colours of the first map that shows it", lambda k=look, m=number: _person(rom, k, m), (16, 24))


def _person(rom, look, number):
    """All poses of a look in one row. Who shows only in scenes gets the first row of colours."""
    row = rom.colours_of(number)[0].get(look, NO_PALETTE) if number is not None else NO_PALETTE
    colours = rom.person_colours(row if row != NO_PALETTE else 0)
    ways = rom.look(look)[1]
    return side([image(rom.figure(look, way, step), colours, clear=True) for way in range(len(ways)) for step in range(len(ways[way]))])


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: image(*game.rom.monster(n), clear=True))


def _tilesets(game):
    """The tiles of a picture set as they lie in the cartridge, in the colours of the map that has it."""
    used = defaultdict(list)
    for number in game.map_numbers:
        used[game.rom.header(number)[1]].append(number)
    for i, numbers in sorted(used.items()):
        names = list(dict.fromkeys(game.area(n) for n in numbers))
        yield Picture(f"set{i:02d}", ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else ""), "Tiles of the 47 picture sets, each in the row of colours that most squares give it", lambda n=numbers[0]: _set(game.rom, n))
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _set(rom, number):
    """Every tile that a square of the set names, in the first row of colours it is named with."""
    found, sides, squares, layer, extra = rom.picture_set(rom.header(number)[1])
    lit = rom.header(number)[3] == 1
    side_tiles, rows = sides[0 if lit else 1], {}
    for at in range(0, 2 * layer, 2):
        v = squares[at] | squares[at + 1] << 8
        rows.setdefault((v & 0x1FF) | (v >> 13 & 1) << 9, v >> 9 & 15)
    out = [(t, rows.get(256 + i, 0)) for i, t in enumerate(found)] + [(t, rows.get(768 + i, 0)) for i, t in enumerate(side_tiles or ())]
    first = 0x2200 if lit else 0x2000
    return tiles(out, tool("ff1_wsc_media").colours(extra[first:first + 0x200]))


def _backgrounds(game):
    grounds, picture = defaultdict(list), game.rom.at(game.book["encounters"]["grounds_of_maps"])
    for number in game.every_map[1:]:
        if game.rate(number) and game.area(number) not in grounds[game.rom.b[picture + number]]:
            grounds[game.rom.b[picture + number]].append(game.area(number))
    for kind in range(1, 13):
        grounds[game.tables._ground(kind)[0]].insert(0, f"World, ground {kind}")
    for i in range(game.book["pictures"]["grounds"]["count"]):
        names = grounds.get(i, ["battles of the story"])
        yield Picture(f"ground{i:02d}", ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else ""), "Battle backgrounds", lambda n=i: image(*game.rom.ground(n)))


def _effects(_game):
    """The looks of spells and strokes are not read yet."""
    return iter(())
