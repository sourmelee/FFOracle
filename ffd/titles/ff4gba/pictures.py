"""Pictures of Final Fantasy IV Advance, for the gallery pages and the export."""
from __future__ import annotations

from collections import defaultdict
from typing import Iterator

from PIL import Image

from ..ffsentinel import picture_names
from ..rom_common import Picture
from .data import AdvanceGame

#: member here -> number of the job on the cartridge, so that the Compare page puts the same people beside each other;
#: then Mini, Frog, Pig, Golbez, Anna and Dark Kain
JOBS = (0, 1, 5, 2, 10, 3, 4, 6, 7, 8, 12, 13, 9, 11, 17, 18, 14, 15, 16, 19)
SPECIAL = {17: "party_mini", 18: "party_frog"}
MARGIN = 16                                # the program shows a scene so many dots further right


def pictures(game: AdvanceGame, kind: str) -> Iterator[Picture]:
    return {"characters": _characters, "monsters": _monsters, "tilesets": _tilesets, "backgrounds": _backgrounds, "effects": _effects}[kind](game)


def _image(canvas, colours, clear=True) -> Image.Image:
    """RGBA; colour 0 is clear, as nothing is drawn there."""
    image = Image.frombytes("P", (canvas.w, canvas.h), b"".join(map(bytes, canvas.rows)))
    colours = (list(colours) + [(0, 0, 0)] * 256)[:256]
    image.putpalette([v for i, colour in enumerate(colours) for v in (*colour, 0 if clear and i == 0 else 255)], "RGBA")
    return image.convert("RGBA")


def _row(frames, per_row=8) -> Image.Image:
    """Pictures of one size next to each other."""
    w, h = max(f.width for f in frames), max(f.height for f in frames)
    out = Image.new("RGBA", (w * min(per_row, len(frames)), h * ((len(frames) - 1) // per_row + 1)))
    for i, frame in enumerate(frames):
        out.paste(frame, (i % per_row * w, i // per_row * h + h - frame.height))
    return out


def _characters(game):
    rom, seen = game.rom, picture_names("ff4 advance")

    def figure(i):
        canvases, colours = rom.figure(i)
        return _row([_image(c, colours) for c in canvases])
    size = {n: (rom.WIDTHS[n] * 8, n // rom.WIDTHS[n] * 8) for n in rom.WIDTHS}
    for i, _first, tiles in rom.figures():
        group = "Party on the maps: poses" if i < 14 else "People and things on the maps: poses" if tiles in (4, 16) else "Parts of scenes on the maps"
        yield Picture(f"advance_figure{i:03d}", seen["field_pictures"][str(i)], group, lambda n=i: figure(n), size[tiles])
    for i, name in enumerate(seen["party"].values()):
        yield Picture(SPECIAL.get(JOBS[i], f"party{JOBS[i]:02d}"), name, "Party in battle: poses",
                      lambda n=i: _row([_image(*rom.fighter(n, pose)) for pose in range(len(seen["poses"]))], 15), (24, 24))
    for i, name in enumerate(seen["portraits"].values()):
        yield Picture(f"portrait{JOBS[i] if i < 14 else 20:02d}", name, "Portraits: " + "well, stone, stopped; then the same as frog, pig and mini",
                      lambda n=i: _row([_image(*rom.face(n, state)) for state in range(len(seen["portrait_states"]))], 12), (32, 32))


def _monsters(game):
    rom, names = game.rom, game.rom.d["text"]["names"]["monsters"]
    monsters = rom.count("monsters")
    for i in range(rom.count("pictures")):
        if i < monsters:
            yield Picture(f"monster{i:03d}", game.words(names + i), "Monsters", lambda n=i: _image(*rom.monster(n)))
        else:
            yield Picture(f"advance_picture{i:03d}", " ".join(rom.ascii("debug_names", 61 + i).split()), "Changed forms, summons and parts (developers' names)", lambda n=i: _image(*rom.monster(n)))


def _backgrounds(game):
    for i, name in enumerate(picture_names("ff4 advance")["backgrounds"].values(), 1):
        yield Picture(f"advance_scene{i:02d}", name, "Battle backgrounds", lambda n=i: _image(*game.rom.scene(n), clear=False).crop((MARGIN, 0, 256, 128)))


def _tilesets(game):
    """The squares of a set of tiles, 16 a row."""
    used = defaultdict(list)
    for number, head in game.headers.items():
        used[head["look"]].append(number)

    def squares(look):
        colours, tiles, cells = game.rom.look(look)
        rows = (len(cells) + 15) // 16
        numbers = [i if i < len(cells) else len(cells) for i in range(16 * rows)]          # one behind the last: nothing
        return _image(game.rom.plane(cells, tiles, numbers, 16, rows), colours, clear=False)
    for look, numbers in sorted(used.items()):
        names = list(dict.fromkeys(game.place(n).split(",")[0] for n in numbers if not game.place(n).startswith("(")))
        label = ", ".join(names[:3]) + (f" and {len(names) - 3} more" if len(names) > 3 else "") or "Maps without a name"
        yield Picture(f"advance_tileset{look:02d}", label, "Sets of tiles", lambda n=look: squares(n))
    yield Picture("small_world", "A small world that nothing was found to show", "Worlds",
                  lambda: _image(*game.rom.world_image(4), clear=False))


def _effects(game):
    for i, (_place, canvas, colours) in enumerate(game.rom.effects()):
        yield Picture(f"attack{i:03d}", "", "Pictures of attacks", lambda c=canvas, p=colours: _image(c, p))
