"""Pictures of Final Fantasy II for Game Boy Advance, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..dawn import rows_of
from ..ff2wsc.pictures import _short
from ..origins import pil
from ..rom_common import Picture
from ..wsc_common import WORLD
from .data import Ff2GbaGame

MEMBERS = 11


def pictures(game: Ff2GbaGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _characters(game):
    for who in range(MEMBERS):
        yield Picture(f"battle{who}", game.rom.member_name(who) if who != 9 else "Leon, a second time", "Party in battle: poses, as a toad, small",
                      lambda w=who: rows_of([rows_of(game.frames("member", w + MEMBERS * k), 14) for k in range(3)], 1), (32, 32))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if p["look"] is not None and game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look in game.media.looks():
        if not any(p is not None and any(any(row) for row in p.rows) for p in game.media.look_images(look)):
            continue                                       # two looks have no picture
        yield Picture(f"look{look:03d}", _short(where[look]) if where[look] else "in scenes only", "People on the maps: every picture of the look, in the colours of the first who wears it", lambda k=look: rows_of(game.frames("look", k)), (16, 16))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters" if i < 128 else "Monsters that are new here", lambda n=i: pil(game.media.monster_image(n)))


def _tilesets(game):
    """Maps are laid from sixteen pictures of 64 tiles each; what several maps share is shown with the first."""
    first, where = {}, defaultdict(list)
    for number in game.map_numbers[1:]:
        for slot, picture in enumerate(game.rom.header(number)["pictures"]):
            if picture != 0xFFFF:
                first.setdefault(picture, (number, slot))
                if game.area(number) not in where[picture]:
                    where[picture].append(game.area(number))
    for picture, (number, slot) in sorted(first.items()):
        yield Picture(f"tiles{picture:03d}", _short(where[picture]), "Pictures of 64 tiles that maps are laid from, in the colours that the first map gives most of them", lambda n=number, k=slot: _tiles(game, n, k))
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _tiles(game, number, slot):
    """The 64 tiles in slot ``slot`` of a map, each in the row of colours that the map uses it with first; the others in the row that most have."""
    from collections import Counter

    from ..ffsentinel import tool
    media = tool("dawn_gba_media")
    rows, halves, pictures, table, _ground = game.media.map_parts(number)
    used, counted = {}, Counter()
    for layer, half in zip(rows, halves):
        for square in {n for line in layer for n in line}:
            for entry in half(square):
                if entry >> 6 & 15 == slot:
                    used.setdefault(entry & 1023, entry >> 12)
                    counted[entry >> 12] += 1
    common, kept = counted.most_common(1)[0][0] if counted else 0, {}
    to = media.Picture(128, 32, [bytearray(4 * 128) for _ in range(32)])
    for k in range(64):
        tile = 64 * slot + k
        found = media.tile(pictures, table, tile | used.get(tile, common) << 12, kept) if tile & 1023 != 1023 else None
        if found:
            media.put(to, found, 8 * (k % 16), 8 * (k // 16))
    return pil(to)


def _backgrounds(game):
    where = defaultdict(list)
    for number in game.every_map[1:]:
        chance, _row, ground = game.fights(number)
        if chance and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for i in range(game.media.how_many("grounds")):
        yield Picture(f"ground{i:02d}", _short(where[i]) if where[i] else "the world and battles of the story", "Battle backgrounds", lambda n=i: pil(game.media.ground_image(n)))


def _effects(game):
    """Weapons as they are swung. The looks of spells are not read yet."""
    for i in range(game.rom.count("weapons")):
        yield Picture(f"weapon{i:02d}", game.tables.name("weapons", i), "Weapons and shields in battle: their pieces", lambda n=i: rows_of(game.frames("weapon", n)), (32, 32))
