"""Pictures of Final Fantasy for Game Boy Advance, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..dawn import rows_of
from ..origins import pil
from ..rom_common import Picture
from ..wsc_common import WORLD
from .data import Ff1GbaGame


def pictures(game: Ff1GbaGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _few(names) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def _characters(game):
    for c in range(12):
        yield Picture(f"battle{c:02d}", game.tables.name("classes", c), "Party in battle: 11 poses", lambda c=c: rows_of(game.frames("member", c), 11), (24, 24))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look in game.media.looks():
        yield Picture(f"look{look:03d}", _few(where[look]) if where[look] else "in scenes only", "People on the maps: every picture of the look", lambda k=look: rows_of(game.frames("look", k)), (16, 16))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters" if i < 128 else "Monsters that are new here", lambda n=i: pil(game.media.monster_image(n)))


def _tilesets(game):
    """Maps share sets of 256 squares; one with rooms has every square twice."""
    first, where = {}, defaultdict(list)
    for number in game.map_numbers:
        head = game.rom.header(number)
        first.setdefault(head["tileset"], (number, head["kind"] == 1))
        if game.area(number) not in where[head["tileset"]]:
            where[head["tileset"]].append(game.area(number))
    for t, (number, rooms) in sorted(first.items()):
        for closed in (False, True) if rooms else (False,):
            yield Picture(f"set{t:02d}{'_closed' if closed else ''}", _few(where[t]), "Squares of the maps" + (", with the rooms closed" if closed else ""), lambda n=number, x=closed: game.squares(n, x))
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _backgrounds(game):
    where = defaultdict(list)
    for number in game.every_map[1:]:
        ground = game.rom.row("ground_of_map", number)["ground"]
        if game.rom.battles(number) and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for kind in range(1, 13):
        where[game.tables._ground(kind)[0]].insert(0, f"World, ground {kind}")
    for i in range(game.media.how_many("grounds")):
        yield Picture(f"ground{i:02d}", _few(where[i]) if where[i] else "battles of the story", "Battle backgrounds", lambda n=i: pil(game.media.ground_image(n)))


def _effects(game):
    """Weapons as they are swung. The looks of spells are not read yet."""
    for i in range(game.rom.count("weapons")):
        yield Picture(f"weapon{i:02d}", game.tables.name("weapons", i) if i else "the bare hand", "Weapons in battle: their pieces", lambda n=i: rows_of(game.frames("weapon", n)), (32, 32))
