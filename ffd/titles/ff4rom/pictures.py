"""Pictures of Final Fantasy IV for SNES, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from ..ffsentinel import picture_names, tool
from ..rom_common import Picture, picture
from .data import MAPS, WORLD, WORLDS, RomGame

KINDS = ("characters", "monsters", "tilesets", "backgrounds", "effects")
JOBS, MEMBERS, PEOPLE = 14, 17, 47         # pictures of the maps: below 14 members, then Mini, Frog and Pig, then people; behind them things and scenes
SHEET_COLOURS = {15: 14, 16: 15}           # Golbez and Anna behind the 14 jobs; the Pig takes the colours of the member
OTHER_COLOURS = 0x1F7BC                    # by background: another palette, for bit 6 of the map's battle byte
SUMMON = 0x4D                              # action of the first summoned figure


def pictures(game: RomGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _row(frames):
    return tool("ff4_snes_media").row(frames)


def _characters(game):
    rom, seen, jobs = game.rom, picture_names("ff4"), game.rom.schema["bitsets"]["job"]
    for i in range(rom.FIGURES):
        group = "Party on the maps: poses" if i < MEMBERS else "People: poses" if i < PEOPLE else "Things and scenes on the maps"
        yield Picture(f"figure{i:03d}", jobs[i] if i < JOBS else seen["field_pictures"][str(i)], group, lambda n=i: picture(rom.figure(n), rom.figure_colours(n)), (16, 17))
    for i in range(MEMBERS):
        yield Picture(f"party{i:02d}", jobs[i] if i < JOBS else seen["party_sheets"][str(i)], "Party in battle: poses",
                      lambda n=i: picture(rom.battle_poses(n), rom.job_colours(n if n < JOBS else SHEET_COLOURS.get(n, 0))), (24, 24))
    for i, name in enumerate(("Mini", "Frog")):
        yield Picture(f"party_{name.lower()}", name, "Party in battle: poses", lambda n=i: picture(rom.tiny_poses(n), rom.job_colours(0)), (16, 8))
    for i in range(MEMBERS):
        yield Picture(f"portrait{i:02d}", jobs[i] if i < JOBS else seen["portraits"][str(i)], "Portraits", lambda n=i: picture(*rom.portrait(n)))
    for i, row in enumerate(rom.VEHICLES):
        yield Picture(f"vehicle{i}", row[0], "Vehicles on the worlds", lambda n=i: picture(*rom.vehicle(n)), (32, 32) if row[0] == "Lunar Whale" else (16, 16))


def _monsters(game):
    rom, names, other = game.rom, game.rom.names("monsters"), defaultdict(set)
    for i in range(len(names)):
        yield Picture(f"monster{i:03d}", names[i], "Monsters", lambda n=i: picture(*rom.monster_picture(n)))
        m = rom.monster(i)
        for index in filter(lambda x: x is not None, (m["scripts"], m["reactions"])):
            for moon in game.tables.banks(i):
                other[i].update(raw[1] & 0x3F for _when, script in rom.pairs(index, moon) for raw, _words in rom.battle_steps(script) if raw[0] == 0xF0)
    for i, shapes in sorted(other.items()):
        first = rom.b[rom.PICTURES + 4 * i]
        for shape in sorted(shapes - ({first & 0x3F} if first & 0x80 else set())):
            yield Picture(f"monster{i:03d}_{shape:02d}", f"{names[i]}, picture {shape}", "Monsters: pictures their scripts change to", lambda n=i, k=shape: picture(*rom.monster_picture(n, k)))


def _backgrounds(game):
    names = picture_names("ff4")["backgrounds"]
    for i in range(game.rom.BACKGROUNDS):
        for other in (False, True) if game.rom.b[OTHER_COLOURS + i] else (False,):
            yield Picture(f"background{i:02d}" + "b" * other, names[i] + (", other colours" if other else ""), "Battle backgrounds", lambda n=i, o=other: picture(*game.rom.background(n, o), clear=None))


def _tilesets(game):
    """The 128 squares of a tileset for each palette it is used with, then those of the worlds."""
    seen = defaultdict(list)
    for number in range(MAPS):
        head = game.header(number)
        seen[head["tileset"], head["palette"]].append(number)
    for (tileset, palette), numbers in sorted(seen.items()):
        names = list(dict.fromkeys(filter(None, map(game.place, numbers))))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps without a name"
        yield Picture(f"tileset{tileset:02d}_{palette:02d}", label, f"Tileset {tileset:02d}", lambda t=tileset, p=palette: picture(*game.rom.tileset_image(t, p)))
    for i, name in enumerate(WORLDS):
        yield Picture(f"tileset_world{i}", game.place(WORLD + i), "Worlds", lambda n=i: picture(*game.rom.world_squares(n), clear=None))


def _effects(game):
    rom, names, items = game.rom, game.rom.names("spells"), game.rom.names("items")
    drawn = lambda make, n: picture(*(lambda frames, colours: (_row(frames), colours))(*make(n)))
    for i in range(1, rom.ACTIONS + 1):
        if rom.effect(i)[0]:
            yield Picture(f"action{i:03d}", names[i], "Spells and attacks: frames in order", lambda n=i: drawn(rom.effect, n))
    for i in range(rom.SUMMONS):
        yield Picture(f"summon{i:02d}", names[SUMMON + i], "Summoned figures: poses", lambda n=i: drawn(rom.summon, n))
    for i in range(rom.WEAPONS):
        yield Picture(f"weapon{i:03d}", items[i] if 0 < i < 96 else "" if i else "Bare hands", "Weapons: in the hand, then what flies or hits", lambda n=i: drawn(rom.weapon, n), (16, 16))
