#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the world map (the list `world/`): its land.

  python3 -B tools/ff8_world.py DISC --check                 every segment and block of both land files read to their ends
  python3 -B tools/ff8_world.py DISC --files                 what the twelve files of the list are, as far as known
  python3 -B tools/ff8_world.py DISC --above OUT.png [--file 1] [--dots 8] [--at 18 7 --size 2 2] [--plain]     the land from above with its pictures (--dots: dots for a block; --plain: a colour for each kind of ground)

`world/0` and `world/1` are the land twice (562 of 835 segments differ; which is used when is open): 835 segments of 9000h bytes. A segment: a number, sixteen places, sixteen blocks
(four by four). A block: four counts in bytes (polygons, corners, second numbers, zero), polygons of 16 bytes, corners of 8 bytes (x, height, z; the fourth number is zero), second
numbers of 8 bytes (by their look the directions the faces look in), and four bytes more that are not read. A polygon: three corners, three second numbers, three places in a picture
(two bytes each), and four bytes: the first names the picture and its colours (see `Pictures.texel`), the second is the kind of ground, the third holds marks (20h a road or rail, 40h water). The first 768 segments are the map, 32 across and 24 down; what the other 67 are for is open.
Pictures of the game do not go into the repository. Evidence: docs/games/ff8-psx-world.md.
"""
import argparse
import collections
import colorsys
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X

SEGMENT, SEGMENTS, ACROSS, DOWN, BLOCK = 0x9000, 835, 32, 24, 2048
FILES = {0: 'the land: 835 segments', 1: 'the land a second time; 562 segments differ from the first', 2: 'TEXL.OBJ: twenty pictures in the console\'s TIM form, 256 by 256 with sixteen lists of 256 colours (the land seen from near)', 3: 'RAIL.OBJ: not read yet', 4: 'WMSET.OBJ: 49 parts; the pictures of the land and the list for roads are read (`Pictures`)',
         5: 'packed; not read yet', 6: 'sound in the AKAO form', 7: 'sound in the AKAO form', 8: 'sound in the AKAO form', 9: 'sound in the AKAO form', 10: 'sound in the AKAO form', 11: 'sound in the AKAO form'}


class Land:
    """One of the two land files. `problems` lists what does not fit."""
    def __init__(self, disc, which=0):
        self.b = disc.read('world/%d' % which); self.problems = []; self.kinds = collections.Counter()               # kinds of ground -> polygons, filled by `check`
        if len(self.b) != SEGMENT * SEGMENTS: self.problems.append('%d bytes, not %d segments' % (len(self.b), SEGMENTS))

    def segment(self, i):
        """(its number, the sixteen places of its blocks)"""
        h = struct.unpack_from('<17I', self.b, i * SEGMENT); return h[0], h[1:]

    def block(self, i, k):
        """Block k of segment i: (polygons, corners, second numbers, the four bytes behind them). A polygon: (three corners, three second numbers, three (across, down) in a picture, four bytes)."""
        s = i * SEGMENT; o = s + self.segment(i)[1][k]; b = self.b; n, nc, ns, zero = b[o:o + 4]; p = o + 4
        polygons = [(tuple(b[p + 16 * j:p + 16 * j + 3]), tuple(b[p + 16 * j + 3:p + 16 * j + 6]), tuple((b[p + 16 * j + 6 + 2 * t], b[p + 16 * j + 7 + 2 * t]) for t in range(3)), bytes(b[p + 16 * j + 12:p + 16 * j + 16])) for j in range(n)]
        p += 16 * n; corners = [struct.unpack_from('<4h', b, p + 8 * j) for j in range(nc)]; p += 8 * nc; seconds = [struct.unpack_from('<4h', b, p + 8 * j) for j in range(ns)]; p += 8 * ns
        return polygons, corners, seconds, bytes(b[p:p + 4]), p + 4 - s, zero

    def check(self):
        c = collections.Counter(); bad = list(self.problems)
        for i in range(SEGMENTS if not bad else 0):
            number, places = self.segment(i); c['segments'] += 1; c['segments numbered FFh'] += number == 255
            if list(places) != sorted(places) or places[0] != 0x44: bad.append('segment %d: its places do not rise from 44h' % i); continue
            for k in range(16):
                polygons, corners, seconds, more, end, zero = self.block(i, k); c['blocks'] += 1; c['polygons'] += len(polygons); c['corners'] += len(corners); c['second numbers'] += len(seconds)
                if zero or any(x[3] for x in corners): bad.append('segment %d block %d: a fourth number is set' % (i, k))
                if any(max(p[0]) >= len(corners) or max(p[1]) >= len(seconds) for p in polygons): bad.append('segment %d block %d: a polygon names what is not there' % (i, k))
                if end != (places[k + 1] if k < 15 else end): bad.append('segment %d block %d ends at %Xh, the next begins at %Xh' % (i, k, end, places[k + 1]))
                if k == 15 and any(self.b[i * SEGMENT + end:(i + 1) * SEGMENT]): bad.append('segment %d: bytes after its last block' % i)
                c['blocks whose four bytes more are zero'] += not any(more)
                for p in polygons: self.kinds[p[3][1]] += 1
        return c, bad

    def above(self, dots=8, pictures=None, first=(0, 0), size=(ACROSS, DOWN)):
        """Segments of the map from above: (width, height, RGBA). `first`: the left upper segment (across, down), `size`: how many across and down. With `pictures` (a `Pictures`) every dot
        takes its colour from the polygon's picture; without, a colour for each kind of ground, lighter where the land is higher."""
        w, h = size[0] * 4 * dots, size[1] * 4 * dots; img = bytearray(4 * w * h); scale = dots / BLOCK
        for i in range(ACROSS * DOWN):
            if not (first[0] <= i % ACROSS < first[0] + size[0] and first[1] <= i // ACROSS < first[1] + size[1]): continue
            for k in range(16):
                polygons, corners, _s, _m, _e, _z = self.block(i, k); bx = ((i % ACROSS - first[0]) * 4 + k % 4) * dots; by = ((i // ACROSS - first[1]) * 4 + k // 4) * dots
                for cs, _n, uv, more in polygons:
                    (x0, y0, z0, _), (x1, y1, z1, _), (x2, y2, z2, _) = (corners[c] for c in cs); kind = more[1]; high = min(1.0, max(0.0, -(y0 + y1 + y2) / 3 / 1800))
                    r, g, bl = (30, 60, 140) if kind >= 31 else colorsys.hsv_to_rgb((kind * 0.137) % 1, 0.45, 0.45 + 0.5 * high); r, g, bl = (r, g, bl) if kind >= 31 else (int(255 * r), int(255 * g), int(255 * bl))
                    ax, ay, cx, cy, ex, ey = bx + x0 * scale, by - z0 * scale, bx + x1 * scale, by - z1 * scale, bx + x2 * scale, by - z2 * scale; area = (cx - ax) * (ey - ay) - (ex - ax) * (cy - ay)
                    for y in range(max(0, int(min(ay, cy, ey))), min(h - 1, int(max(ay, cy, ey))) + 1):
                        for x in range(max(0, int(min(ax, cx, ex))), min(w - 1, int(max(ax, cx, ex))) + 1):
                            u = v = 1 / 3
                            if area:
                                px, py = x + 0.5, y + 0.5; u = ((px - ax) * (ey - ay) - (ex - ax) * (py - ay)) / area; v = ((cx - ax) * (py - ay) - (px - ax) * (cy - ay)) / area
                                if u < -0.02 or v < -0.02 or u + v > 1.02: continue
                            if pictures:
                                t = 1 - u - v; c = pictures.texel(more, int(t * uv[0][0] + u * uv[1][0] + v * uv[2][0]), int(t * uv[0][1] + u * uv[1][1] + v * uv[2][1]))
                                if not c: continue
                                r, g, bl = (c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31
                            img[4 * (y * w + x):4 * (y * w + x) + 4] = bytes((r, g, bl, 255))
        return w, h, bytes(img)


class Pictures:
    """The pictures of the land as the program lays them into the console's picture memory (1,024 by 512 dots of 16 bits), from `world/4`: every picture there in the console's TIM form
    with 16 colours says where it and its colours go. `texel` gives the colour of a polygon at a place in its picture by the rule of the program's drawing routine (800ACDC4 of `root/26`)."""
    def __init__(self, disc):
        self.b = b = disc.read('world/4'); self.v = [0] * (1024 * 512); self.put = []; n = struct.unpack_from('<I', b)[0] // 4; self.parts = struct.unpack_from('<%dI' % n, b)
        p = 0
        while True:
            p = b.find(b'\x10\0\0\0\x08\0\0\0', p)
            if p < 0: break
            if p % 4 == 0:
                size, cx, cy, cw, ch = struct.unpack_from('<I4H', b, p + 8); q = p + 8 + size
                if size == 12 + 2 * cw * ch and cw * ch <= 4096 and cx + cw <= 1024 and cy + ch <= 512 and q + 12 <= len(b):
                    size2, x, y, w, h = struct.unpack_from('<I4H', b, q)
                    if size2 == 12 + 2 * w * h and w * h and x + w <= 1024 and y + h <= 512:
                        self._lay(cx, cy, cw, ch, p + 20); self._lay(x, y, w, h, q + 12); self.put.append((p, (cx, cy, cw, ch), (x, y, w, h)))
            p += 4
        a = self.parts[6]; self.roads = [struct.unpack_from('<2H', b, a + 4 * i) for i in range((self.parts[7] - a) // 4)]          # (picture page, colours) for the polygons marked 20h

    def _lay(self, x, y, w, h, at):
        words = struct.unpack_from('<%dH' % (w * h), self.b, at)
        for j in range(h): self.v[(y + j) * 1024 + x:(y + j) * 1024 + x + w] = words[j * w:(j + 1) * w]

    def texel(self, more, u, v):
        """The colour (15 bits, 0 see-through) of a polygon whose last four bytes are `more`, at u, v of its picture. The first byte says it all for plain land: its two top bits the
        page (64 dots apart at 256 down, 16 colours a dot), the next two a quarter of the page (128 across, 128 down), and the colours stand in row 224 plus its top four bits at 16
        times its low four bits; u and v are halved. A polygon marked 40h in the third byte is water: page at 768, 256 and colours in row 255. One marked 20h takes page and colours
        from a list of pairs in part 6 of `world/4` (roads and rails)."""
        first, _kind, marks, _last = more
        if marks & 0x20:
            if first >= len(self.roads): return 0
            page, colours = self.roads[first]; tx, ty, cx, cy = (page & 15) * 64, (page >> 4 & 1) * 256, (colours & 63) * 16, colours >> 6
        elif marks & 0x40: tx, ty, cx, cy = 768, 256, (first & 63) * 16, 255
        else: tx, ty, cx, cy = (first >> 6) * 64, 256, (first & 15) * 16, 224 + (first >> 4); u = (u >> 1) + (128 if first & 0x10 else 0); v = (v >> 1) + (128 if first & 0x20 else 0)
        return self.v[cy * 1024 + cx + (self.v[(ty + (v & 255)) * 1024 + tx + ((u & 255) >> 2)] >> 4 * (u & 3) & 15)]


def check(disc):
    """(counts of both land files, what does not fit, kinds of ground of the first file with their numbers of polygons)"""
    out = collections.Counter(); bad = []; kinds = None
    for which in (0, 1):
        land = Land(disc, which); c, b = land.check(); bad += ['world/%d: %s' % (which, x) for x in b]
        for k, v in c.items(): out['%s of file %d' % (k, which)] = v
        if which == 0: kinds = dict(land.kinds)
    pictures = Pictures(disc); land = Land(disc, 0); out['pictures laid into the picture memory'] = len(pictures.put); out['pairs for roads'] = len(pictures.roads)
    for i in range(SEGMENTS):
        for k in range(16):
            for _c, _n, uv, more in land.block(i, k)[0]:
                kind = 'roads' if more[2] & 0x20 else 'water' if more[2] & 0x40 else 'plain land'; out['polygons: ' + kind] += 1
                if kind == 'roads' and more[0] >= len(pictures.roads): out['road polygons beyond the list'] += 1
                if i < ACROSS * DOWN and not pictures.texel(more, (uv[0][0] + uv[1][0] + uv[2][0]) // 3, (uv[0][1] + uv[1][1] + uv[2][1]) // 3): out['polygons of the map whose middle is see-through: ' + kind] += 1
    a, b = Land(disc, 0).b, Land(disc, 1).b; out['segments that differ'] = sum(a[i * SEGMENT:(i + 1) * SEGMENT] != b[i * SEGMENT:(i + 1) * SEGMENT] for i in range(SEGMENTS))
    return out, bad, kinds


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--files', action='store_true')
    A.add_argument('--above'); A.add_argument('--file', type=int, default=0); A.add_argument('--dots', type=int, default=8); A.add_argument('--plain', action='store_true', help='a colour for each kind of ground, not the pictures')
    A.add_argument('--at', type=int, nargs=2, default=(0, 0), metavar=('ACROSS', 'DOWN'), help='the left upper segment'); A.add_argument('--size', type=int, nargs=2, default=(ACROSS, DOWN), metavar=('ACROSS', 'DOWN'), help='how many segments'); a = A.parse_args(); d = X.Disc(a.disc)
    if a.check:
        c, bad, kinds = check(d); print('\n'.join(bad[:20])); print('%s: %s' % ('BAD' if bad else 'ok', {k: v for k, v in c.items() if v})); print('kinds of ground (polygons): %s' % dict(sorted(kinds.items()))); return 1 if bad else 0
    if a.files:
        for n in range(12): print('world/%-2d %9d bytes%s  %s' % (n, len(d.read('world/%d' % n)), ', packed' if d.packed('world/%d' % n) else '', FILES[n]))
    if a.above:
        import ff8_background as B
        if os.path.abspath(a.above).startswith(os.path.dirname(os.path.dirname(os.path.abspath(__file__))) + os.sep) and os.sep + 'local' + os.sep not in os.path.abspath(a.above) + os.sep: sys.exit('pictures of the game do not go into the repository: choose a place outside it, or local/')
        B.png(a.above, *Land(d, a.file).above(a.dots, None if a.plain else Pictures(d), tuple(a.at), tuple(a.size)))


if __name__ == '__main__':
    sys.exit(main())
