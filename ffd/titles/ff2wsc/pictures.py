"""Pictures of Final Fantasy II for the WonderSwan Color, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..rom_common import Picture
from ..wsc_common import WORLD, image, side, tiles
from .data import Ff2WscGame

STEPS = 10                                 # poses side by side before a new row begins


def pictures(game: Ff2WscGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _short(names, most: int = 3) -> str:
    return ", ".join(names[:most]) + (f" and {len(names) - most} more" if len(names) > most else "")


def _characters(game):
    media, tables, book = game.media, game.tables, game.book["pictures"]
    poses = book["members"]["poses"]
    for who in range(book["members"]["count"]):
        yield Picture(f"battle{who}", tables.row("party", who).name, "Party in battle: 13 poses, below them the same as a toad and small", lambda w=who: _rows([image(*media.member(w, pose), clear=True) for pose in range(poses)], 13), (24, 24))
    where = defaultdict(list)
    for number in game.every_map:
        for p in game.objects(number)["people"]:
            if p["look"] is not None and game.area(number) not in where[p["look"]]:
                where[p["look"]].append(game.area(number))
    for look, colour in sorted(media.dressed().items()):
        yield Picture(f"look{look:02d}", _short(where[look]) if where[look] else "in scenes only", "People on the maps: every pose, in the colours of the first map that shows them", lambda k=look, c=colour: _look(media, k, c), (16, 24))


def _rows(frames, across=STEPS):
    """Pictures in rows, each in a field of the largest size."""
    w, h = max(f.width for f in frames), max(f.height for f in frames)
    lines = [side(frames[k:k + across]) for k in range(0, len(frames), across)]
    out = Image.new("RGBA", (w * min(across, len(frames)), h * len(lines)))
    for i, line in enumerate(lines):
        out.paste(line, (0, i * h + h - line.height))
    return out


def _look(media, look, colour):
    return _rows([image(*media.figure(look, pose, colour), clear=True) for pose in range(media.poses(look))])


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: image(*game.media.monster(n), clear=True))


def _tilesets(game):
    """The pictures of tiles of the maps as they lie in the cartridge, in the colours of the first map that has them."""
    first, where = {}, defaultdict(list)
    for number in game.every_map:
        for tile in game.rom.header(number)["tiles"]:
            if tile != 0xFFFF:
                first.setdefault(tile, number)
                if game.area(number) not in where[tile]:
                    where[tile].append(game.area(number))
    for tile, number in sorted(first.items()):
        yield Picture(f"tiles{tile:04X}", _short(where[tile]), "Tiles of the maps, each in the row of colours that most squares give it", lambda t=tile, m=number: _tiles(game, t, m))
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])
    yield Picture("world_later", "World with all that the story changes", "The world at half size", lambda: _later(game))


def _tiles(game, tile, number):
    """A picture of tiles, each in the first row of colours that a square of the map names it with."""
    media = game.media
    head, rows = media.header(number), {}
    first, (looks, colours) = 64 * head["tiles"].index(tile), media.looks_of(number)
    squares, used = media.listed("squares", head["squares"]), {s for name in ("lower", "upper") for line in media.layer(number, name)[0] for s in line}
    for at in (squares + 8 * s + 2 * k for s in sorted(used) for k in range(4)):
        v = media.u(at)
        rows.setdefault((v & 0x1FF) | (v >> 13 & 1) << 9, v >> 9 & 15)
    return tiles([(looks[first + k], rows.get(first + k, 0)) for k in range(64) if first + k in looks], colours)


def _later(game):
    whole = image(*game.media.map_image(WORLD, range(10)))
    return whole.resize((whole.width // 2, whole.height // 2), Image.Resampling.BOX)


def _backgrounds(game):
    where = defaultdict(list)
    for number in game.every_map[1:]:
        chance, _row, ground = game.fights(number)
        if chance and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for i in range(game.book["pictures"]["grounds"]["count"]):
        yield Picture(f"ground{i:02d}", _short(where[i]) if where[i] else "the world and battles of the story", "Battle backgrounds", lambda n=i: image(*game.media.ground(n)))


def _effects(_game):
    """The looks of spells and strokes are not read yet."""
    return iter(())
