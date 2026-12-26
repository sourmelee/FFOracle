#!/usr/bin/env python3
"""Pieces shared by the readers of PlayStation 3D games: picture memory, turns, and a small painter with a depth buffer.

Used by tools/ff7_models.py and others. A figure gives polygons (three or four corners, colours, places in a page of the
picture memory); ``Canvas`` paints them. Plain Python: one figure takes about a second. ``--selftest`` checks the arithmetic.
"""
import math, struct, sys

ONE = 4096


class Memory:
    """The console's picture memory: 1024 x 512 numbers of 16 bits."""
    def __init__(self): self.v = [0] * (1024 * 512)

    def put(self, x, y, w, h, b, at=0):
        d = struct.unpack_from('<%dH' % (w * h), b, at)
        for r in range(h):
            p = ((y + r) & 511) * 1024 + x; self.v[p:p + w] = d[w * r:w * (r + 1)]

    def texel(self, page, clut, u, v):
        """Dot (u, v) of a page: a colour of 16 bits, 0 is clear. ``page`` and ``clut`` as the picture chip takes them."""
        px, py, depth = (page & 15) * 64, (page >> 4 & 1) * 256, page >> 7 & 3
        cx, cy = (clut & 63) * 16, clut >> 6 & 511
        row = ((py + (v & 255)) & 511) * 1024 + px; u &= 255
        if depth == 0: return self.v[cy * 1024 + cx + (self.v[row + (u >> 2)] >> 4 * (u & 3) & 15)]
        if depth == 1: return self.v[cy * 1024 + cx + (self.v[row + (u >> 1)] >> 8 * (u & 1) & 255)]
        return self.v[row + u]


def rgb(c): return (c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31


def turn(rx, ry, rz, full=4096):
    """Matrix of nine numbers: first round z, then x, then y (the order of the console's library RotMatrixYXZ)."""
    k = 2 * math.pi / full; sx, cx, sy, cy, sz, cz = math.sin(rx * k), math.cos(rx * k), math.sin(ry * k), math.cos(ry * k), math.sin(rz * k), math.cos(rz * k)
    return (cy * cz + sx * sy * sz, sx * sy * cz - cy * sz, cx * sy, cx * sz, cx * cz, -sx, sx * cy * sz - sy * cz, sx * cy * cz + sy * sz, cx * cy)


def turn_xyz(rx, ry, rz, full=4096):
    """First round z, then y, then x (RotMatrix)."""
    k = 2 * math.pi / full; sx, cx, sy, cy, sz, cz = math.sin(rx * k), math.cos(rx * k), math.sin(ry * k), math.cos(ry * k), math.sin(rz * k), math.cos(rz * k)
    return (cy * cz, -cy * sz, sy, cx * sz + sx * sy * cz, cx * cz - sx * sy * sz, -sx * cy, sx * sz - cx * sy * cz, sx * cz + cx * sy * sz, cx * cy)


def times(a, b): return tuple(sum(a[3 * i + k] * b[3 * k + j] for k in range(3)) for i in range(3) for j in range(3))


def moved(m, p): return tuple(m[3 * i] * p[0] + m[3 * i + 1] * p[1] + m[3 * i + 2] * p[2] for i in range(3))


def joined(parent, own):
    """(matrix, place) of a bone in its parent -> in the world."""
    (a, p), (b, q) = parent, own; r = moved(a, q); return times(a, b), (p[0] + r[0], p[1] + r[1], p[2] + r[2])


def placed(m, p): r = moved(m[0], p); return r[0] + m[1][0], r[1] + m[1][1], r[2] + m[1][2]


class Polygon:
    """Corners (3 or 4, in strip order), a colour for each (128 = as the picture has it), and for pictures the places (u, v), page and clut; blend None or 0 to 3."""
    __slots__ = ('at', 'colours', 'uv', 'page', 'clut', 'blend')

    def __init__(self, at, colours, uv=None, page=0, clut=0, blend=None): self.at, self.colours, self.uv, self.page, self.clut, self.blend = at, colours, uv, page, clut, blend

    def triangles(self): return ((0, 1, 2),) if len(self.at) == 3 else ((0, 1, 2), (1, 3, 2))


class Canvas:
    def __init__(self, w, h, back=(0, 0, 0, 0)): self.w, self.h = w, h; self.dots = [back] * (w * h); self.deep = [1e30] * (w * h)

    def paint(self, polygons, memory, both=True):
        """Polygons with corners as (x, y, depth) on the canvas; the see-through ones last."""
        for p in sorted(polygons, key=lambda q: q.blend is not None):
            for t in p.triangles(): self._triangle(p, t, memory, both)

    def _triangle(self, p, t, memory, both):
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = (p.at[i] for i in t); area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if abs(area) < 1e-9 or not both and area < 0: return
        c0, c1, c2 = (p.colours[i % len(p.colours)] for i in t); tex = p.uv is not None
        if tex: (u0, v0), (u1, v1), (u2, v2) = (p.uv[i] for i in t)
        w = self.w; dots, deep = self.dots, self.deep
        for y in range(max(0, math.ceil(min(y0, y1, y2) - .5)), min(self.h - 1, math.floor(max(y0, y1, y2) - .5)) + 1):
            for x in range(max(0, math.ceil(min(x0, x1, x2) - .5)), min(w - 1, math.floor(max(x0, x1, x2) - .5)) + 1):
                px, py = x + .5, y + .5; b = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / area; c = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / area; a = 1 - b - c
                if a < -1e-9 or b < -1e-9 or c < -1e-9: continue
                z = a * z0 + b * z1 + c * z2; i = y * w + x
                if z >= deep[i]: continue
                col = [a * c0[k] + b * c1[k] + c * c2[k] for k in range(3)]; through = p.blend is not None
                if tex:
                    q = memory.texel(p.page, p.clut, int(a * u0 + b * u1 + c * u2 + .01), int(a * v0 + b * v1 + c * v2 + .01))
                    if not q: continue
                    through = through and q >> 15; col = [min(255, m * n / 128) for m, n in zip(col, rgb(q))]
                if through:
                    o = dots[i]; m = p.blend; col = [min(255, max(0, (o[k] + col[k]) / 2 if m == 0 else o[k] + col[k] if m == 1 else o[k] - col[k] if m == 2 else o[k] + col[k] / 4)) for k in range(3)]
                else: deep[i] = z
                dots[i] = int(col[0]), int(col[1]), int(col[2]), 255

    def rows(self): return b''.join(bytes(v for d in self.dots[self.w * y:self.w * (y + 1)] for v in d) for y in range(self.h))


def fit(points, w, h, margin=8):
    """(scale, x, y) that brings points seen from the front onto a canvas."""
    xs, ys = [p[0] for p in points], [p[1] for p in points]; k = min((w - 2 * margin) / max(1e-6, max(xs) - min(xs)), (h - 2 * margin) / max(1e-6, max(ys) - min(ys)))
    return k, w / 2 - k * (max(xs) + min(xs)) / 2, h / 2 - k * (max(ys) + min(ys)) / 2


def selftest():
    a = turn(100, 200, 300); assert all(abs(sum(a[3 * i + k] * a[3 * j + k] for k in range(3)) - (i == j)) < 1e-9 for i in range(3) for j in range(3))
    assert max(abs(x - y) for x, y in zip(a, times(times(turn(0, 200, 0), turn(100, 0, 0)), turn(0, 0, 300)))) < 1e-9
    assert max(abs(x - y) for x, y in zip(turn_xyz(100, 200, 300), times(times(turn(100, 0, 0), turn(0, 200, 0)), turn(0, 0, 300)))) < 1e-9
    m = Memory(); m.put(0, 480, 16, 1, struct.pack('<16H', *range(16))); m.put(64, 0, 1, 1, b'\x21\x43'); assert [m.texel(1, 480 << 6, u, 0) for u in range(4)] == [1, 2, 3, 4]
    c = Canvas(8, 8); c.paint([Polygon([(0, 0, 1), (8, 0, 1), (0, 8, 1), (8, 8, 1)], [(255, 0, 0)])], m); assert all(d == (255, 0, 0, 255) for d in c.dots); print('ok')


if __name__ == '__main__': selftest()
