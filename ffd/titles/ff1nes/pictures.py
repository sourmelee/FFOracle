"""Pictures of Final Fantasy for the Famicom and the NES, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ff2nes.pictures import _rgba, _side, _squares, _tiles
from ..rom_common import Picture
from .data import MAPS, WORLD, Ff1Game


def pictures(game: Ff1Game, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _some(names) -> str:
    return ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "")


def _characters(game):
    media, battle, tables, book = game.media, game.battle, game.tables, game.book["members"]
    poses = ", ".join(battle.POSES)
    start, rows = int(book["tiles"], 16), int(book["rows"], 16)
    for c in range(12):
        name = tables.name("classes", c)
        yield Picture(f"battle{c:02d}", name, f"Classes in battle: {poses}", lambda c=c: _side([_rgba(battle.member(c, pose)[2]) for pose in range(6)]), (24, 24))
        colours = game.rom.fixed("battle_figures_colours") + 4 * battle.b[rows + c]
        yield Picture(f"tiles{c:02d}", name, "Classes in battle: the 32 tiles as they lie in the cartridge", lambda c=c, at=colours: _tiles(battle.b[start + 0x200 * c:start + 0x200 * (c + 1)], battle.b[at:at + 4]))
    for i in range(game.rom.count("weapons")):
        yield Picture(f"weapon{i:02d}", tables.name("weapons", i), "Weapons in battle, in their own colours", lambda n=i: _rgba(battle.stroke(n)[2]), (16, 16))
    first, who = media.looks(), defaultdict(list)
    for number in range(MAPS):
        for p in game.objects(number)["people"]:
            place = game.area(number)
            if place not in who[media.look(p["who"])]:
                who[media.look(p["who"])].append(place)
    for look, (number, _kind) in sorted(first.items()):
        yield Picture(f"look{look:02d}", _some(who[look]), "People on the maps: right, left, up, down, two steps each, in the colours of the first map that shows them",
                      lambda m=number, k=look: _side([_rgba(media.figure(m, k, way, frame)) for way in range(4) for frame in (0, 1)]), (16, 16))


def _monsters(game):
    where = game.battle.fielded()
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: _rgba(game.battle.picture(*where[n])[2]))


def _backgrounds(game):
    behind, used = int(game.book["battle_pictures"]["ground_colours"], 16) + 0x100, defaultdict(list)
    for entrance, squares in game.on_world.items():                       # a battle on a map has the ground of the square of the world one came in by (0F:EAB7)
        x, y = squares[0]
        ground = game.rom.b[behind + game.ground.rows()[y][x]] & 15
        area = game.area(game.ground.entrance(entrance)[0])
        if area not in used[ground]:
            used[ground].append(area)
    for ground in range(16):
        yield Picture(f"ground{ground:02d}", _some(used.get(ground, [])), "Grounds behind a battle, with the entrances they belong to", lambda g=ground: _rgba(game.battle.ground(g)[2]))


def _effects(game):
    for i in range(64):
        if game.battle.spell(i) is not None:
            yield Picture(f"spell{i:02d}", game.tables.name("spells", i), "What is shown beside one who casts, two moments, in its colours", lambda n=i: _rgba(game.battle.spell(n)[2]), (32, 16))


def _tilesets(game):
    """The 128 squares of a set, 16 a row, in the colours of the first map that uses it."""
    used = defaultdict(list)
    for number in range(MAPS):
        used[game.media.tiles(number)].append(number)
    for which, numbers in sorted(used.items()):
        yield Picture(f"squares{which}", _some(list(dict.fromkeys(map(game.area, numbers)))), "Sets of 128 squares",
                      lambda n=numbers[0]: _squares(lambda v: Image.frombytes("RGB", (16, 16), b"".join(game.media.square(n, v)))))
    yield Picture("squares_world", "World", "Sets of 128 squares", lambda: _squares(lambda v: Image.frombytes("RGB", (16, 16), b"".join(game.ground.square(v)))))
    yield Picture("world", "World", "The world, at half size", lambda: game.map_image(WORLD)[0])
