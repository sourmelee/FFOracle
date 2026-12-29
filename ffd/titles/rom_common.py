"""What the readers of cartridge and disc editions share: pictures, map marks, named numbers. No Tk."""
from __future__ import annotations

import csv
from dataclasses import dataclass
from typing import Callable, Optional

from PIL import Image, ImageDraw

from ..services.graphics import GraphicsCatalog

#: kind -> (label, colour); the order in which they are drawn
KINDS = {"exits": ("Exits", (90, 200, 255)), "triggers": ("Triggers", (255, 210, 60)),
         "people": ("People", (120, 235, 120)), "chests": ("Chests", (240, 120, 230))}


def is_world(game, number: int) -> bool:
    """World maps lead the list of most games; others name the numbers they gave them."""
    return number in getattr(game, "world_numbers", range(game.worlds))


def map_title(game, number: int) -> str:
    """Number and place name; a world that the game does not count among its maps has only a name."""
    if hasattr(game, "map_label"):
        return game.map_label(number)
    return f"{'' if number in getattr(game, 'world_numbers', ()) else number}  {game.place(number)}".strip()


def draw_objects(image, objects, tile, kinds):
    """A copy of ``image`` with a numbered box for each object; numbers follow the lists of the page."""
    if hasattr(image, "overlay"):                  # a picture that is painted only where it is looked at
        return image.overlay(lambda clear: draw_objects(clear, objects, tile, kinds))
    out = image.copy()
    draw = ImageDraw.Draw(out)
    for kind in kinds:
        colour = KINDS[kind][1]
        for i, item in enumerate(objects[kind]):
            if item.get("nowhere"):               # listed, but the game gives it no place
                continue
            x, y = item["x"] * tile, item["y"] * tile
            right, bottom = x + item.get("wide", 1) * tile - 1, y + item.get("high", 1) * tile - 1
            draw.rectangle((x, y, right, bottom), outline=colour, width=2 if tile >= 16 else 1)
            if tile >= 16:
                draw.text((x + 3, y + 2), str(i), fill=colour, stroke_width=1, stroke_fill=(0, 0, 0))
    return out


def picture(canvas, palette, clear: Optional[int] = 16) -> Image.Image:
    """RGBA from a canvas of colour numbers; numbers divisible by ``clear`` are transparent."""
    image = Image.frombytes("P", (canvas.w, canvas.h), b"".join(bytes(row) for row in canvas.rows))
    colours = (list(palette) + [(0, 0, 0)] * 256)[:256]
    alpha = [0 if clear and i % clear == 0 else 255 for i in range(256)]
    image.putpalette([v for colour, a in zip(colours, alpha) for v in (*colour, a)], "RGBA")
    return image.convert("RGBA")


@dataclass(frozen=True)
class Picture:
    key: str                               # unique, also the file name of an export
    name: str                              # what it shows, "" when unknown
    group: str
    make: Callable[[], Image.Image]
    cell: Optional[tuple] = None           # size of a pose on a sheet, for the thumbnail


def story_points(asked, look) -> list:
    """The list *Story* of a map: (progress, label) for a new game and every number in ``asked``. ``look(progress)`` is what the map shows then; a point that shows
    the same as the one before it says so (what people say may still differ)."""
    points, before = [(0, "new game (progress 0)")], look(0)
    for n in asked:
        if n:
            now = look(n)
            points.append((n, f"progress {n}" + (", looks as before" if now == before else "")))
            before = now
    return points


class RomPictures(GraphicsCatalog):
    """Gallery catalogue of a loaded cartridge or disc; ``game.pictures(kind)`` yields ``Picture``."""
    NOTE = "names come from the game's own tables."
    game = None

    def build(self, kind, platform="", composed=True):
        self.assets.clear()
        self.images.clear()
        self.errors.clear()
        if self.game is not None:
            for p in self.game.pictures(kind):
                self._add(p.key, f"{p.name or p.key}\n{p.key}" if p.name else p.key, p.group,
                          {"identity": p.name, "source": p.group, "edition": self.game.version, **({"cell": p.cell} if p.cell else {})}, p.make,
                          f"{self.game.key}:{self.game.fingerprint}:{p.key}")
        return self.assets


class Named(int):
    """A number that prints its reading; still a number for filters and exports."""

    def __new__(cls, value, text):
        self = super().__new__(cls, value)
        self.text = text
        return self

    def __str__(self):
        return f"{int(self)} ({self.text})" if self.text else str(int(self))


def write_csv(path, lines, languages=("text",)) -> None:
    """One line a text; ``lines`` holds texts, or a list of them for several ``languages``."""
    with open(path, "w", encoding="utf-8-sig", newline="") as fh:
        writer = csv.writer(fh)
        writer.writerow(["number", *languages])
        writer.writerows([i, *([line] if isinstance(line, str) else line)] for i, line in enumerate(lines))
