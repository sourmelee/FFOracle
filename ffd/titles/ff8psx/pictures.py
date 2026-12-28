"""Pictures of Final Fantasy VIII for PlayStation: the figures of the fields, painted from their polygons in their frame of rest. No Tk."""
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


KINDS = {"characters": _characters, "monsters": lambda _g: (), "tilesets": lambda _g: (), "backgrounds": lambda _g: (), "effects": lambda _g: (), "interface": lambda _g: ()}


def pictures(game, kind: str):
    return KINDS[kind](game)
