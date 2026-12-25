"""Pictures of Final Fantasy for MSX2, for the gallery pages and the export. All were made for this version; the outlines are often the Famicom's."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ff1nes.pictures import _some
from ..ff2nes.pictures import _side, _squares
from ..rom_common import Picture
from .data import MAPS, WORLD, Ff1MsxGame, pil

#: files with the members, whole; the others are tiles of maps, or belong to the menus and the show
MEMBERS = ("JOBS_L1.PIC", "JOBS_L2.PIC", "BAT_L1.PIC", "BAT_L2.PIC")
SCREENS = {"ELOGO.PIC": "the end", "ENDGRP.PIC": "the end", "FONT.PIC": "letters and frames", "FONT2.PIC": "letters and frames", "MAPDSP.PIC": "the map of the world", "MENU_L1.PIC": "members and crystals of the menu",
           "MENU_L2.PIC": "members and crystals of the menu", "OPENGRP.PIC": "the opening", "OPMSG.PIC": "words of the opening", "SHOPBG.PIC": "shops"}


def pictures(game: Ff1MsxGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects, "interface": _interface}[kind](game)


def _characters(game):
    art, name = game.art, lambda c: game.tables.name("classes", c)
    poses = [pose for pose, _at in game.own["members"]["battle_poses"]]
    for c in range(12):
        yield Picture(f"battle{c:02d}", name(c), f"Classes in battle: {', '.join(poses)}", lambda c=c: _side([pil(art.member(c, k), True) for k in range(len(poses))]), (24, 24))
    steps = game.own["members"]["map_poses"]
    for c in range(12):
        yield Picture(f"walks{c:02d}", name(c), f"Classes on the maps: {', '.join(steps)}", lambda c=c: _side([pil(art.walker(c, k), True) for k in range(len(steps))]), (16, 16))
    for i in range(game.rom.count("weapons")):
        r = game.rom.row("weapons", i)
        yield Picture(f"weapon{i:02d}", game.tables.name("weapons", i), "Weapons in battle, in their own colours, both moments of a blow",
                      lambda r=r: _side([pil(art.shown(r["picture"], r["colours"], turned), True) for turned in (False, True)]), (16, 16))
    who = defaultdict(list)
    for number in range(MAPS):
        for p in game.objects(number)["people"]:
            if game.area(number) not in who[game.media.look(p["who"])]:
                who[game.media.look(p["who"])].append(game.area(number))
    _file, looks, ways = game.own["figures"]["people"]
    for look in range(looks):
        yield Picture(f"look{look:02d}", _some(who[look]) or "stands on no map", "People on the maps, in four poses", lambda k=look: _side([pil(art.figure(k, way), True) for way in range(ways)]), (16, 16))
    for n in range(game.own["figures"]["vehicles"][1]):
        yield Picture(f"vehicle{n:02d}", f"figure {n}", "What moves on the world", lambda n=n: pil(art.vehicle(n), True), (16, 16))
    for file in MEMBERS:
        yield Picture(file[:-4].lower(), file, "Members: the files as they lie on the disk", lambda f=file: pil(art.file(f)))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: pil(game.art.monster(n), True))


def _tilesets(game):
    """The 128 squares of a set, 16 a row, and the pictures they are cut from."""
    used, squares = defaultdict(list), "Sets of 128 squares"
    for number in range(MAPS):
        used[game.media.tiles(number)].append(number)
    for which, numbers in sorted(used.items()):
        yield Picture(f"squares{which}", _some(list(dict.fromkeys(map(game.area, numbers)))), squares, lambda n=numbers[0]: _squares(lambda v: Image.frombytes("RGB", (16, 16), b"".join(game.media.square(n, v)))))
    yield Picture("squares_world", "World", squares, lambda: _squares(lambda v: Image.frombytes("RGB", (16, 16), b"".join(game.ground.square(v)))))
    yield Picture("world", "World", "The world, at half size", lambda: game.map_image(WORLD)[0])
    for file in game.art.names():
        if file == "MAINBG.PIC" or file.startswith("SUB"):
            yield Picture(file[:-4].lower(), file, "Tiles: the files as they lie on the disk", lambda f=file: pil(game.art.file(f)))


def _backgrounds(game):
    behind, used = int(game.book["battle_pictures"]["ground_colours"], 16) + 0x100, defaultdict(list)
    for entrance, squares in game.on_world.items():                       # as on the Famicom, by the square of the world one came in by (BATTLE.COM 8BAE)
        x, y = squares[0]
        ground = game.rom.b[behind + game.ground.rows()[y][x]] & 15
        area = game.area(game.ground.entrance(entrance)[0])
        if area not in used[ground]:
            used[ground].append(area)
    for ground in range(16):
        yield Picture(f"ground{ground:02d}", _some(used.get(ground, [])), "Grounds behind a battle, with the entrances they belong to", lambda g=ground: pil(game.art.ground(g)))


def _effects(game):
    for i in range(64):
        r = game.rom.row("spells", i)
        if r["picture"]:
            yield Picture(f"spell{i:02d}", game.tables.name("spells", i), "What is shown beside one who casts, two moments, in its colours", lambda r=r: _side([pil(game.art.shown(r["picture"], r["colours"], False, k), True) for k in (0, 1)]), (16, 16))


def _interface(game):
    for file in game.art.names():
        if file in SCREENS:
            yield Picture(file[:-4].lower(), f"{file}: {SCREENS[file]}", "Pictures of screens, as they lie on the disk", lambda f=file: pil(game.art.file(f)))
