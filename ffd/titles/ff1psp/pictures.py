"""Pictures of Final Fantasy of the PSP line, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..dawn import rows_of
from ..ffsentinel import tool
from ..origins import pil
from ..rom_common import Picture
from ..wsc_common import WORLD
from .data import NAMES, Ff1PspGame


def pictures(game: Ff1PspGame, kind: str) -> Iterator[Picture]:
    if game.rom.files is None:             # the Android app without a version that lends its pictures
        return iter(())
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _few(names) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def _lent(game) -> str:
    return f" (borrowed from {NAMES[game.files_from]})" if game.files_from else ""


def _characters(game):
    lent = _lent(game)
    for c in range(12):
        yield Picture(f"battle{c:02d}", game.tables.name("classes", c), "Party in battle: 12 poses" + lent, lambda c=c: rows_of(game.frames("member", c), 6), (64, 64))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look in game.media.looks():
        if game.media.look_files(look) is not None:
            yield Picture(f"look{look:03d}", _few(where[look]) if where[look] else "in scenes only" if game.open else f"look {look}", "People on the maps: every picture of the look" + lent, lambda k=look: rows_of(game.frames("look", k), 8), (32, 32))


def _monsters(game):
    lent = _lent(game)
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), ("Monsters" if i < 128 else "Monsters of Soul of Chaos" if i < 195 else "Monsters of Labyrinth of Time") + lent, lambda n=i: pil(game.media.monster_image(n)))


def _tilesets(game):
    """Maps share packs of 256 squares; one with rooms shows them open and closed."""
    first, where, lent = {}, defaultdict(list), _lent(game)
    for number in game.map_numbers:
        pack = game.rom.tiles_of(number)
        kind = game.rom.header(number)["kind"] if game.open else 1
        first.setdefault(pack, (number, kind == 1))
        if game.area(number) not in where[pack]:
            where[pack].append(game.area(number))
    for pack, (number, rooms) in sorted(first.items()):
        for closed in (False, True) if rooms and pack != "map_00" else (False,):
            yield Picture(f"set{pack[4:]}{'_closed' if closed else ''}", _few(where[pack]), "Squares that the first of its maps uses" + (", with the rooms closed" if closed else "") + lent, lambda n=number, x=closed: game.squares(n, x))
    yield Picture("world", "World", "The world, a quarter of its size" + lent, lambda: game.map_image(WORLD)[0])


def _backgrounds(game):
    where, lent = defaultdict(list), _lent(game)
    for number in game.every_map[1:] if game.open else ():
        ground = game.rom.row("ground_of_map", number)["ground"] if game.rom.battles(number) else None
        if ground is not None and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for kind in range(1, 13) if game.open else ():
        where[game.tables._ground(kind)[0]].insert(0, f"World, ground {kind}")
    for i in range(game.media.how_many("grounds")):
        yield Picture(f"ground{i:02d}", _few(where[i]) if where[i] else "battles of the story" if game.open else f"ground {i}", "Battle backgrounds" + lent, lambda n=i: pil(game.media.ground_image(n)))
    media, files = tool("ff1_psp_media"), game.rom.files
    for name in media.art(files):
        scene = name.startswith("SS")
        yield Picture(name[:-4].lower(), f"scene {int(name[2:6])}" if scene else f"drawing {int(name[7:9])}", ("Scenes that the game keeps as pictures" if scene else "Drawings of the gallery") + lent,
                      lambda n=name: pil(next(media.pictures_in(game.media, n))[1]))


def _effects(game):
    """Weapons as they are swung. The looks of spells are not read yet."""
    for i in range(game.rom.count("weapons")):
        if game.media.weapon_images(i):
            yield Picture(f"weapon{i:02d}", game.tables.name("weapons", i) if i and game.open else "the bare hand" if not i else f"weapon {i}", "Weapons in battle" + _lent(game), lambda n=i: pil(game.media.weapon_images(n)[0]))
