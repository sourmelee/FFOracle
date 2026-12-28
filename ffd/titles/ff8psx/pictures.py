"""Pictures of Final Fantasy VIII for PlayStation: the figures of the fields, those of the world map with its vehicles, the monsters
and the grounds of battle, painted from their polygons. No Tk."""
from __future__ import annotations

from PIL import Image

from ..ffsentinel import tool
from ..rom_common import Picture

SIZE = (200, 280)
TURN = 2048 + 340                          # steps of 4,096 about the figure: from the front, a little to one side


def _painted(body, block, motions, places) -> Image.Image:
    figures = tool("ff8_figures")
    frames = [m for m in motions if m[0]]
    position, turns = figures.frame(block, frames[0][2], frames[0][1], 0) if frames else ((0, 0, 0), [(0, 0, 0)] * len(body.bones))
    w, h, rgba = figures.paint(body, body.pose(position, turns), figures.pictures_of(block, places), TURN, *SIZE)
    return Image.frombytes("RGBA", (w, h), rgba)


def _shared(game, n) -> Image.Image:
    shared = tool("ff8_figures").Shared(game.disc, n)
    return _painted(shared.body, shared.b, shared.rest, shared.pictures)


def _own(game, number, i) -> Image.Image:
    figures = tool("ff8_figures")
    listed = figures.Figures(game.disc, number)
    entry, block = listed.entries[i], listed.unpacked(i)
    body = figures.Body(block, entry["body"])
    return _painted(body, block, figures.motions(block, body.motions_at)[0], entry["pictures"])


def _walker(game, kind) -> Image.Image:
    w, h, rgba = game.walkers.paint(kind, 0, 0, TURN, *SIZE)
    return Image.frombytes("RGBA", (w, h), rgba)


def _thing(game, kind) -> Image.Image:
    w, h, rgba = tool("ff8_world").Thing(game.world_file, kind).paint(30, 20, SIZE[1])
    return Image.frombytes("RGBA", (w, h), rgba)


def _of_the_world(game):
    world = tool("ff8_world")
    for kind, name in world.KINDS.items():
        make = _walker if kind < world.FIRST_MODEL else _thing
        yield Picture(f"world{kind:02x}", f"{name[0].upper()}{name[1:]} (kind {kind:X}h)", "The world map: figures, vehicles and things", lambda kind=kind, make=make: make(game, kind))


def _member(game, n) -> Image.Image:
    body = tool("ff8_bodies").member(game.disc, n)[1]
    frames = next((f for k in range(len(body.motions)) for f in [body.frames(k)[0]] if f), [None])
    w, h, rgba = body.paint(frames[0], 30, 10, SIZE[1])
    return Image.frombytes("RGBA", (w, h), rgba)


def _party(game):
    """The party as it stands in battle, each body with its weapons behind it."""
    bodies, owner, count = tool("ff8_bodies"), "", 0
    first, last = bodies.MEMBERS
    for n in range(first, last + 1):
        kind, body = bodies.member(game.disc, n)
        if n in bodies.WHO:
            owner, count = bodies.WHO[n].split(" in ")[0], 0
            yield Picture(f"battle{n}", bodies.WHO[n], "The party in battle", lambda n=n: _member(game, n))
        elif body is not None:
            count += 1
            yield Picture(f"battle{n}", f"{owner}, weapon {count}", "The party's weapons", lambda n=n: _member(game, n))


def _characters(game):
    figures = tool("ff8_figures")
    for n in range(76):
        if game.disc.files["module/%d" % n][1] >= 64:
            yield Picture(f"cast{n:02d}", f"shared body {n}", "The cast (shared bodies)", lambda n=n: _shared(game, n))
    seen = set()
    for number, f in game.fields.items():
        try:
            listed = figures.Figures(game.disc, number)
        except Exception:
            continue
        if not listed.named:
            continue
        for i, entry in enumerate(listed.entries):
            if entry["shared"] is None and entry["name"] not in seen and not any(mark & 0x80 for _p, mark in entry["pictures"]):
                seen.add(entry["name"])
                yield Picture(f"field{number:03d}_{i:02d}", f"{entry['name']} ({f.name})", "People and things of the fields", lambda number=number, i=i: _own(game, number, i))
    yield from _party(game)
    yield from _of_the_world(game)


def _monster(game, n) -> Image.Image:
    body = tool("ff8_bodies").monster(game.disc, n)
    w, h, rgba = body.paint(body.frames(0)[0][0], 30, 10, SIZE[1])         # the first frame of its first motion
    return Image.frombytes("RGBA", (w, h), rgba)


def _monsters(game):
    for n, m in game.monsters.items():
        yield Picture(f"monster{n:03d}", f"{n}  {m.name}", "Monsters", lambda n=n: _monster(game, n))


def _ground(game, n) -> Image.Image:
    w, h, rgba = tool("ff8_bodies").Ground(game.disc, n).view()
    return Image.frombytes("RGBA", (w, h), rgba)


def _backgrounds(game):
    """The ground of scene n is file n + 1. The place of the eye is the reader's choice: the ways of the game's camera are not read."""
    fought = {}
    for number, b in enumerate(game.battles):
        if b.monsters():
            fought.setdefault(b.scene, []).append(number)
    for scene in range(tool("ff8_bodies").GROUNDS):
        there = fought.get(scene, ())
        yield Picture(f"ground{scene:03d}", f"Scene {scene}" + (f" ({len(there)} battles, first {there[0]})" if there else " (no battle)"), "Grounds of battle", lambda n=scene + 1: _ground(game, n))


KINDS = {"characters": _characters, "monsters": _monsters, "tilesets": lambda _g: (), "backgrounds": _backgrounds, "effects": lambda _g: (), "interface": lambda _g: ()}


def pictures(game, kind: str):
    return KINDS[kind](game)
