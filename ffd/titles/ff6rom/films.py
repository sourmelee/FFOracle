"""Draws the frames of FLB films (Final Fantasy VI for Android) with Pillow. The format is read by FFSentinel's ``flb.py``."""
from __future__ import annotations

from typing import List

from PIL import Image, ImageChops

from ..ffsentinel import tool

DOT = 40                                   # units of the film for one dot of its pictures
FRAMES = 16                                # frames on a sheet
LARGEST = 1 << 21                          # dots of a frame before it is drawn smaller


def _tinted(image, colours):
    """Multiply and add per channel, as Flash does. ``colours``: four factors (256 = 1), four sums."""
    if tuple(colours) == (256, 256, 256, 256, 0, 0, 0, 0):
        return image
    tables = [[max(0, min(255, int(v * colours[k] / 256 + colours[4 + k]))) for v in range(256)] for k in range(4)]
    tables[3][0] = 0
    return image.point([v for table in tables for v in table])


class Film:
    def __init__(self, data: bytes):
        self.flb = tool("flb")
        self.film = self.flb.Film(data)
        self._images = {}

    def _image(self, number):
        if number not in self._images:
            w, h, at = self.film.images[number]
            self._images[number] = Image.frombytes("RGBA", (w, h), self.film.d[at:at + 4 * w * h])
        return self._images[number]

    def _layer(self, thing, box, scale, size):
        """One thing at its place on the canvas: (RGBA image, position) or ``None``."""
        (number, colour, inner, rect), matrix, colours, _blend, _masks = thing
        corners = self.flb.corners(rect, matrix)
        x0 = max(0, int((min(p[0] for p in corners) - box[0]) / scale))
        y0 = max(0, int((min(p[1] for p in corners) - box[1]) / scale))
        x1 = min(size[0], int((max(p[0] for p in corners) - box[0]) / scale) + 1)
        y1 = min(size[1], int((max(p[1] for p in corners) - box[1]) / scale) + 1)
        if x1 <= x0 or y1 <= y0:
            return None
        if number is None:                                  # a filled rectangle
            source, inner = Image.new("RGBA", (1, 1), colour), (rect[2] - rect[0], rect[3] - rect[1], 0, 0, rect[0], rect[1])
        else:
            source = self._image(number)
        back = self.flb.back(self.flb.join(matrix, inner))
        if back is None:
            return None
        a, d, b, c, x, y = back                             # canvas -> picture
        left, top = box[0] + x0 * scale, box[1] + y0 * scale
        out = source.transform((x1 - x0, y1 - y0), Image.Transform.AFFINE,
                               (a * scale, c * scale, a * left + c * top + x, b * scale, d * scale, b * left + d * top + y), Image.Resampling.NEAREST)
        return _tinted(out, colours), (x0, y0)

    def frame(self, things, box, scale):
        size = max(1, round((box[2] - box[0]) / scale)), max(1, round((box[3] - box[1]) / scale))
        canvas = Image.new("RGBA", size)
        for thing in things:
            layer = self._layer(thing, box, scale, size)
            if layer is None:
                continue
            image, at = layer
            for mask in thing[4]:                           # show only what lies below one of the shapes of the mask
                shape = Image.new("L", image.size)
                for part in mask:
                    found = self._layer(part, box, scale, size)
                    if found is not None:
                        alpha, where = found[0].getchannel("A").point(lambda v: 255 if v else 0), found[1]
                        shape.paste(255, (where[0] - at[0], where[1] - at[1]), alpha)
                image.putalpha(ImageChops.multiply(image.getchannel("A"), shape))
            if thing[3] == 8:                               # adds its light
                below = canvas.crop((*at, at[0] + image.width, at[1] + image.height))
                light = Image.composite(image.convert("RGB"), Image.new("RGB", image.size), image.getchannel("A"))
                total = ImageChops.add(Image.composite(below.convert("RGB"), Image.new("RGB", image.size), below.getchannel("A").point(lambda v: 255 if v else 0)), light)
                bright = ImageChops.lighter(ImageChops.lighter(*light.split()[:2]), light.split()[2])
                total.putalpha(ImageChops.lighter(below.getchannel("A"), bright))
                canvas.paste(total, at)
            else:
                canvas.alpha_composite(image, at)
        return canvas

    def sheet(self, frames: int = FRAMES):
        """Up to ``frames`` frames of the film, evenly spread, eight in a row."""
        played = list(self.film.play())
        box = self.flb.bounds(played)
        scale = DOT
        while (box[2] - box[0]) * (box[3] - box[1]) / scale / scale > LARGEST:
            scale *= 2
        step = max(1, -(-len(played) // frames))
        drawn = [self.frame(things, box, scale) for things in played[::step]]
        w, h = drawn[0].size
        across = min(8, len(drawn))
        out = Image.new("RGBA", (across * w, -(-len(drawn) // across) * h))
        for i, image in enumerate(drawn):
            out.paste(image, (i % across * w, i // across * h))
        return out
