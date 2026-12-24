"""Pictures of Final Fantasy II for PlayStation, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ff2wsc.pictures import _rows, _short
from ..ffsentinel import tool
from ..origins import pil
from ..rom_common import Picture
from ..wsc_common import WORLD
from .data import Ff2PsxGame

SPELLS = range(396, 611)                   # files with the pictures of spells and other effects
WEAPONS = range(317, 384)
OTHERS = (range(384, 390), range(686, 695), range(701, 715))


def pictures(game: Ff2PsxGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _characters(game):
    media, tables = game.media, game.tables
    for who in range(9):
        name = tables.row("party", who).name
        yield Picture(f"battle{who}", name, "Party in battle: poses, as a toad, small", lambda w=who: _rows([pil(media.member(w, kind)) for kind in range(3)], 1), (24, 32))
        yield Picture(f"walks{who}", name, "Party on the maps: 32 poses", lambda w=who: pil(media.walker(w)), (16, 16))
    first, where = {}, defaultdict(list)
    for number in game.every_map:
        file = game.rom.header(number)["file"]
        for p in game.objects(number)["people"]:
            if p["look"] is not None:
                first.setdefault((p["look"], file), number)
                if game.area(number) not in where[p["look"]]:
                    where[p["look"]].append(game.area(number))
    maps, seen = game.book["maps"], set()
    for file in range(maps["first"], maps["first"] + maps["count"]):
        for look in media.looks(file):
            if look not in seen:
                seen.add(look)
                yield Picture(f"look{look:03d}", _short(where[look]) if where[look] else "in scenes only", "People on the maps: every picture of the look, from the first area that has it", lambda f=file, k=look: _look(media, f, k), (16, 24))


def _look(media, file, look):
    """Every picture that the courses of steps show, once."""
    courses, frames, seen = media.look(file, look)[3], [], set()
    for c, course in enumerate(e for e in courses if e):
        for s, (_time, picture) in enumerate(course):
            if picture not in seen:
                seen.add(picture)
                found = media.figure(file, look, c, s)
                if found:
                    frames.append(pil(found[0]))
    return _rows(frames, 10) if frames else Image.new("RGBA", (16, 16))


def _monsters(game):
    for i in range(game.rom.count("monsters")):
        yield Picture(f"monster{i:03d}", game.tables.name("monsters", i), "Monsters", lambda n=i: pil(game.media.monster(n)))


def _tilesets(game):
    """Areas of maps share their squares: 256 dots a page, up to four pages."""
    media, where, first = game.media, defaultdict(list), {}
    for number in game.every_map:
        for which, (file, _bytes, _at) in enumerate(game.rom.maps()[number]):
            first.setdefault(file, (number, which))
            if game.area(number) not in where[file]:
                where[file].append(game.area(number))
    for file, (number, which) in sorted(first.items()):
        yield Picture(f"squares{file}", _short(where[file]), "Squares of an area of maps, in the colours of its first map", lambda f=file, n=number, w=which: _squares(media, f, media.header(n, w)["colours"]))
    yield Picture("world", "World", "The world at half size", lambda: game.map_image(WORLD)[0])


def _squares(media, file, colours):
    _file, pages, tables, *_rest = media.area(file)
    painted, out = tool("ff2_psx_media").painted, Image.new("RGBA", (256 * len(pages), 256))
    for k, page in enumerate(pages):
        out.paste(pil(painted(page, tables[min(1 if k == 3 else colours, len(tables) - 1)])), (256 * k, 0))
    return out


def _backgrounds(game):
    pictures, media = game.book["pictures"], game.media
    where = defaultdict(list)
    for number in game.every_map[1:]:
        chance, _row, ground = game.fights(number)
        if chance and game.area(number) not in where[ground]:
            where[ground].append(game.area(number))
    for i in range(pictures["grounds"][1]):
        yield Picture(f"ground{i:02d}", _short(where[i]) if where[i] else "the world and battles of the story", "Battle backgrounds", lambda n=i: pil(media.ground(n)))
    for i in range(pictures["drawings"][1]):
        yield Picture(f"drawing{i:02d}", f"Drawing {i + 1}", "What the disc adds: drawings", lambda n=i: pil(media.drawing(n)))


def _effects(game):
    """The pictures that weapons and spells are made of; how they move is not read yet."""
    groups = ((WEAPONS, "weapon", "Strokes of weapons"), (SPELLS, "spell", "Pictures that spells and other effects are made of"), *((files, "other", "Signs, faces, the title and other pictures") for files in OTHERS))
    for files, key, label in groups:
        for file in files:
            for path, picture, _size in game.media.tims(file):
                if picture.height > 1 and (picture.colours or picture.depth == 2):
                    yield Picture(f"{key}{file:03d}" + "".join(f"_{k}" for k in path), f"file {file}", label, lambda t=picture: pil(tool("ff1_psx_media").drawn(t)))
