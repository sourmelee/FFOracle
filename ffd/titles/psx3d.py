"""Paints the polygons FFSentinel's PlayStation readers give (``psx_3d.Polygon``) with numpy, many triangles at a time.

It gives what ``psx_3d.Canvas`` gives, but fast enough to turn a figure on the screen: corners are (x, y, depth) on the canvas, a
picture is looked up in the memory of the console, and dots that let light through come last, in the order of their polygons (the
plain painter puts the solid dots of such a polygon among them). No Tk.
"""
from __future__ import annotations

import numpy as np
from PIL import Image

SIZES = (4, 8, 16, 32, 64, 128, 256, 512, 1024, 2048)
MOST = 3_000_000                           # dots looked at in one go


def video(memory) -> np.ndarray:
    """The memory of a ``psx_3d.Memory`` as 512 rows of 1,024 numbers; kept with it."""
    kept = getattr(memory, "as_array", None)
    if kept is None:
        kept = memory.as_array = np.array(memory.v, dtype=np.uint16).reshape(512, 1024)
    return kept


def _texels(v, page, clut, u, w):
    """Colours (16 bits) of places in pictures of 4, 8 or 16 bits."""
    u, w = u & 255, w & 255
    x, y, deep = (page & 15) * 64, (page >> 4 & 1) * 256 + w, page >> 7 & 3
    y &= 511
    cx, cy = (clut & 63) * 16, clut >> 6 & 511
    four = v[y, x + (u >> 2) & 1023] >> (4 * (u & 3)).astype(np.uint16) & 15
    eight = v[y, x + (u >> 1) & 1023] >> (8 * (u & 1)).astype(np.uint16) & 255
    index = np.where(deep == 0, four, eight).astype(np.int64)
    return np.where(deep >= 2, v[y, x + u & 1023], v.reshape(-1)[cy * 1024 + cx + index & 0x7FFFF])


class _Triangles:
    """Triangles of polygons as arrays."""

    def __init__(self, polygons):
        at, colours, places, more = [], [], [], []
        for p in polygons:
            n, uv = len(p.colours), p.uv
            for t in p.triangles():
                at.append([p.at[i] for i in t])
                colours.append([p.colours[i % n] for i in t])
                places.append([uv[i] for i in t] if uv is not None else ((0, 0),) * 3)
                more.append((uv is not None, p.page, p.clut, -1 if p.blend is None else p.blend))
        self.at = np.array(at, dtype=float).reshape(-1, 3, 3)
        self.colours = np.array(colours, dtype=float).reshape(-1, 3, 3)
        self.places = np.array(places, dtype=float).reshape(-1, 3, 2)
        self.more = np.array(more, dtype=np.int64).reshape(-1, 4)

    def __len__(self):
        return len(self.at)


def _dots(t, chosen, size, w, h, v):
    """(place on the canvas, depth, colour, lets light through) of every dot that the chosen triangles cover."""
    at = t.at[chosen]
    x0, y0 = np.maximum(0, np.ceil(at[:, :, 0].min(1) - .5)).astype(np.int64), np.maximum(0, np.ceil(at[:, :, 1].min(1) - .5)).astype(np.int64)
    step = np.arange(size)
    px, py = x0[:, None, None] + step[None, None, :], y0[:, None, None] + step[None, :, None]
    ax, ay = at[:, :, 0, None, None], at[:, :, 1, None, None]
    fx, fy = px + .5 - ax[:, 0], py + .5 - ay[:, 0]
    bx, by, cx, cy = ax[:, 1] - ax[:, 0], ay[:, 1] - ay[:, 0], ax[:, 2] - ax[:, 0], ay[:, 2] - ay[:, 0]
    area = bx * cy - cx * by
    b, c = (fx * cy - cx * fy) / area, (bx * fy - fx * by) / area
    a = 1 - b - c
    inside = (a >= -1e-9) & (b >= -1e-9) & (c >= -1e-9) & (px < w) & (py < h)
    k, j, i = np.nonzero(inside)
    share = np.stack((a[k, j, i], b[k, j, i], c[k, j, i]), 1)
    which = chosen[k]
    depth = (share * t.at[which, :, 2]).sum(1)
    colour = (share[:, :, None] * t.colours[which]).sum(1)
    tex, page, clut, blend = t.more[which].T
    place = (y0[k] + j) * w + x0[k] + i
    through, seen = blend >= 0, np.ones(len(k), bool)
    if tex.any():
        uv = ((share[:, :, None] * t.places[which]).sum(1) + .01).astype(np.int64)
        q = _texels(v, page, clut, uv[:, 0], uv[:, 1]).astype(np.int64)
        picture = np.stack(((q & 31) * 255 // 31, (q >> 5 & 31) * 255 // 31, (q >> 10 & 31) * 255 // 31), 1)
        tex = tex.astype(bool)
        colour = np.where(tex[:, None], np.minimum(255, colour * picture / 128), colour)
        seen, through = ~tex | (q > 0), through & (~tex | (q >> 15 > 0))
    return place[seen], depth[seen], colour[seen], through[seen], which[seen], blend[seen]


def paint(polygons, memory, w: int, h: int, both: bool = True) -> Image.Image:
    """An RGBA picture of polygons whose corners are (x, y, depth) on a canvas of ``w`` by ``h``."""
    dots, deep = np.zeros((w * h, 4), np.uint8), np.full(w * h, 1e30)
    t = _Triangles(sorted(polygons, key=lambda q: q.blend is not None))
    if len(t):
        v = video(memory)
        x, y = t.at[:, :, 0], t.at[:, :, 1]
        area = (x[:, 1] - x[:, 0]) * (y[:, 2] - y[:, 0]) - (x[:, 2] - x[:, 0]) * (y[:, 1] - y[:, 0])
        use = (np.abs(area) >= 1e-9 if both else area >= 1e-9) & (x.max(1) > 0) & (y.max(1) > 0) & (x.min(1) < w) & (y.min(1) < h)
        span = np.maximum(np.minimum(w, x.max(1)) - np.maximum(0, x.min(1)), np.minimum(h, y.max(1)) - np.maximum(0, y.min(1))) + 2
        found, start = [], 0
        for size in SIZES:
            chosen = np.nonzero(use & (span > start) & (span <= size))[0]
            many = max(1, MOST // (size * size))
            found += [_dots(t, chosen[i:i + many], size, w, h, v) for i in range(0, len(chosen), many)]
            start = size
        if found:
            place, depth, colour, through, which, blend = (np.concatenate(part) for part in zip(*found))
            order = np.argsort(which, kind="stable")
            solid = order[~through[order]][::-1]            # of two at one depth the first stays, so it is written last
            solid = solid[np.argsort(-depth[solid], kind="stable")]
            deep[place[solid]] = depth[solid]
            dots[place[solid], :3], dots[place[solid], 3] = colour[solid].astype(np.uint8), 255
            glass = order[through[order]]
            cuts = np.nonzero(np.diff(which[glass]))[0] + 1
            for part in np.split(glass, cuts) if len(glass) else ():
                part = part[depth[part] < deep[place[part]]]
                old, new = dots[place[part], :3].astype(float), colour[part]
                mixed = ((old + new) / 2, old + new, old - new, old + new / 4)[blend[part[0]]] if len(part) else new
                dots[place[part], :3], dots[place[part], 3] = np.clip(mixed, 0, 255).astype(np.uint8), 255
    return Image.fromarray(dots.reshape(h, w, 4), "RGBA")


def fitted(polygons, memory, w: int, h: int, margin: int = 8, frame=None) -> Image.Image:
    """The polygons as large as the canvas allows. ``frame``: (scale, x, y) for all pictures of a motion, else its own."""
    from .ffsentinel import tool
    points = [p for q in polygons for p in q.at]
    if not points:
        return Image.new("RGBA", (w, h))
    k, x, y = frame or tool("psx_3d").fit(points, w, h, margin)
    for q in polygons:
        q.at = [(k * p[0] + x, k * p[1] + y, p[2]) for p in q.at]
    return paint(polygons, memory, w, h)
