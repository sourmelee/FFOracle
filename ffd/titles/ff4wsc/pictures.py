"""Pictures of Final Fantasy IV for the WonderSwan Color, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..ffsentinel import tool
from ..rom_common import Picture
from .data import WORLDS, WscGame, image

EFFECTS = range(0x4000, 0x4236, 2)         # files of tiles, each followed by its 16 colours


def pictures(game: WscGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _characters(game):
    rom = game.rom
    for i, name, poses, base, tiles in rom.figures():
        yield Picture(f"wsc_figure{i:03d}", name, "People and things on the maps: poses (developers' names)", lambda b=base, n=poses, t=tiles: image(*rom.figure_image(b, n, t), clear=True))
    for g in range(17):
        yield Picture(f"wsc_party{g:02d}", "", "Party in battle: 13 poses", lambda g=g: image(*rom.party_image(g), clear=True), (24, 24))
    for k in range(50):
        yield Picture(f"wsc_portrait{k:02d}", "", "Portraits", lambda k=k: image(*rom.portrait(k), clear=True), (24, 24))


def _monsters(game):
    for i in range(224):
        yield Picture(f"monster{i:03d}", game.rom.name("monsters", i), "Monsters", lambda n=i: image(*game.rom.monster_image(n), clear=True))


def _backgrounds(game):
    for k in range(21):
        yield Picture(f"wsc_scene{k:02d}", "", "Battle backgrounds", lambda k=k: image(*game.rom.scene(k)))


def _tilesets(game):
    """The tiles of a look, 16 a row, in its first 16 colours."""
    rom, media = game.rom, tool("ff4_wsc_media")
    used = defaultdict(list)
    for number, head in game.headers.items():
        used[head["look"]].append(number)

    def tiles(look):
        colours, count, gfx, _squares, _a, _b = rom.look(look)
        found = media.tiles(rom.unpacked(gfx))
        return image(rom.block(found, 16, -(-len(found) // 16)), media.colours(rom.raw(colours, 2 * count)))
    for look, numbers in sorted(used.items()):
        names = list(dict.fromkeys(game.area(n) for n in numbers if game.area(n)))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps without a name"
        yield Picture(f"wsc_look{look:02d}", label, "Tiles of the looks of maps", lambda n=look: tiles(n))
    for number, (_world, name) in WORLDS.items():
        yield Picture(f"wsc_world{number - 1000}", name, "Worlds", lambda n=number: game.map_image(n)[0])


def _effects(game):
    rom, media = game.rom, tool("ff4_wsc_media")

    def sheet(i):
        found = media.tiles(rom.unpacked(i))
        return image(rom.block(found, 16, max(1, -(-len(found) // 16))), media.colours(rom.raw(i + 1, 32)), clear=True)
    for i in EFFECTS:
        if rom.exact(i):
            yield Picture(f"wsc_effect{i:04X}", "", "Tiles of attacks and spells", lambda i=i: sheet(i))
