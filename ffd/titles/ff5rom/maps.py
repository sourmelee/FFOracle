"""Overlays for maps of the FF5 console editions: where people, triggers, exits and chests are."""
from __future__ import annotations

from PIL import ImageDraw

#: kind -> (label, colour); the order in which they are drawn
KINDS = {"exits": ("Exits", (90, 200, 255)), "triggers": ("Triggers", (255, 210, 60)),
         "people": ("People", (120, 235, 120)), "chests": ("Chests", (240, 120, 230))}


def draw_objects(image, objects, tile, kinds):
    """A copy of ``image`` with a numbered box for each object; numbers follow the lists of the page."""
    out = image.copy()
    draw = ImageDraw.Draw(out)
    for kind in kinds:
        colour = KINDS[kind][1]
        for i, item in enumerate(objects[kind]):
            x, y = item["x"] * tile, item["y"] * tile
            draw.rectangle((x, y, x + tile - 1, y + tile - 1), outline=colour, width=2 if tile >= 16 else 1)
            if tile >= 16:
                draw.text((x + 3, y + 2), str(i), fill=colour, stroke_width=1, stroke_fill=(0, 0, 0))
    return out
