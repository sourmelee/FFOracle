"""Pictures of the FF5 console editions, for the gallery pages and the export."""
from __future__ import annotations

from typing import Iterator

from PIL import Image

from ..ffsentinel import picture_names
from ..rom_common import Picture, picture
from .data import RomGame

KINDS = ("characters", "monsters", "tilesets", "backgrounds", "effects")
CHARACTERS = ("Bartz", "Lenna", "Galuf", "Faris", "Krile")
FRAMES = "Actions: frames in order of use"
EMPTY = "Record without a name"


def pictures(game: RomGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds,
            "effects": _effects}[kind](game)


def _characters(game):
    """Members in battle with every job, as Mini and as Frog; people and things on the maps; portraits."""
    rom, jobs, seen = game.rom, game.rom.names("jobs"), picture_names("ff5")
    count = 26 if game.gba else 22
    for who, name in enumerate(CHARACTERS):
        for job in range(count):
            if not game.gba or any(any(row) for tile in rom.party_tiles(who, job)[:6] for row in tile):    # Galuf never has the new jobs
                yield Picture(f"party{who}_{job:02d}", f"{name}, {jobs[job]}" if job < len(jobs) else name, "Party in battle",
                              lambda w=who, k=job: picture(*rom.character(w, k)), (16, 24))
        for frog, state in enumerate(("Mini", "Frog")):
            yield Picture(f"party{who}_{state.lower()}", f"{name}, {state}", "Party in battle", lambda w=who, k=frog: picture(*rom.small(w, k)), (16, 24))
    for i in range(0x69):
        yield Picture(f"field{i:02X}", seen["field_sprites"][f"{i:02X}"], "Field sprites", lambda n=i: picture(rom.npc(n), rom.npc_palette(n)), (16, 16))
    yield Picture("field_syldra", "Syldra", "Field sprites", lambda: _syldra(rom), (48, 48))
    if game.gba:
        for i, name in seen["portraits"].items():
            for v, look in enumerate(("colour", "grey", "blue")):
                yield Picture(f"portrait{i:02d}_{look}", name if v == 0 else f"{name} ({look})", "Portraits",
                              lambda n=i, k=v: picture(*rom.portrait(n, k)))


def _syldra(rom):
    """Nine people side by side make one picture of 48 x 48 with two frames; sprites 0x53 to 0x57 hold them in pairs."""
    pieces = [picture(rom.npc(0x53 + k // 2), rom.npc_palette(0x53)).crop((k % 2 * 32, 0, k % 2 * 32 + 32, 16)) for k in range(9)]
    out = Image.new("RGBA", (96, 48))
    for k, piece in enumerate(pieces):
        for frame in range(2):
            out.paste(piece.crop((frame * 16, 0, frame * 16 + 16, 16)), (frame * 48 + k % 3 * 16, k // 3 * 16))
    return out


def _monsters(game):
    rom, other = game.rom, picture_names("ff5")["advance_monster_pictures" if game.gba else "monster_pictures"]
    for row in game.tables.rows("monsters"):                # the records of summons and scenes have no name, or that of the first record
        yield Picture(f"monster{row.id:03d}", other.get(str(row.id), row.name) or EMPTY, "Bosses" if row.id >= (512 if game.gba else 256) else "Monsters",
                      lambda n=row.id: picture(*rom.monster(n)[:2]))


def _backgrounds(game):
    for i in range(34):
        if game.gba or i != 31:                            # 31 is drawn by code of its own on SNES and PlayStation
            yield Picture(f"background{i:02d}", picture_names("ff5")["backgrounds"][i], "Battle backgrounds",
                          lambda n=i: picture(*game.rom.background(n), clear=None))


def _effects(game):
    rom, names, clear = game.rom, game.rom.names("spells"), 16 if game.gba else 8
    for i in game.effects:
        yield Picture(f"action{i:03d}", names[i] if i < len(names) else "", FRAMES,
                      lambda n=i: picture(*rom.effect(n), clear=clear))


# ------------------------------------------------------------------ tilesets
def _tilesets(game):
    """The 256 tiles of layers 1 and 2 for each combination of tileset, graphics and palette in use."""
    seen = {}
    for number in game.map_numbers:
        if number < 5:
            continue
        head = game.header(number)
        key = head["tileset"] & 63, head["graphics"], head["palette"]
        seen.setdefault(key, []).append(number)
    for (tileset, graphics, palette), numbers in sorted(seen.items()):
        names = list(dict.fromkeys(filter(None, map(game.place, numbers))))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps without a name"
        yield Picture(f"tileset{tileset:02d}_{graphics:06x}_{palette:02d}", label, f"Tileset {tileset:02d}",
                      lambda n=numbers[0]: picture(*game.rom.tileset(n)))
