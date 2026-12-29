#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: a field's picture, its cameras and its walking ground.

  python3 -B tools/ff9_field.py DISC --check                 every field of the disc: picture, colours and ground read to their last byte
  python3 -B tools/ff9_field.py DISC --show 101              the cameras, layers, picture motions, floors and ground motions of a field
  python3 -B tools/ff9_field.py DISC 101 --out /tmp/101.png [--camera 0] [--ground] [--layer 5] [--all]     the picture of a camera (--ground: the walking ground over it; --all: also layers hidden on entering)

A field's archive (folder 4) holds one picture layout (kind 0Ah), its colours and dots as pictures for the console's memory (kind 04h) and one ground (kind 0Bh). A layer is a set of tiles of
16 by 16 dots; every tile says how deep it lies, so that figures walk behind some and in front of others. The picture of a camera is as large as the camera says, and the screen shows 320 by 224
of it. Pictures of the game do not go into the repository. Evidence: docs/games/ff9-psx-field.md.
"""
import argparse
import collections
import os
import struct
import sys
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X

FIELDS = 4                                                                                             # the folder of the fields' archives
PICTURE, DOTS, GROUND = 0x0A, 0x04, 0x0B
MOVES, SHOWN, SCROLL, DRIFT, ALONG = 1, 2, 4, 8, 0x80                                                    # marks of a layer
SIDES = (0, 2), (0, 1), (1, 2)                                                                         # the corners between which a triangle meets each of its three neighbours
LATER = 20000                                                                                          # dots from this number on are not there on entering
u = struct.unpack_from

Layer = collections.namedtuple('Layer', 'marks depth word size home place bounds speed rest camera window tiles')
Tile = collections.namedtuple('Tile', 'x y depth u v page_x page_y mode blend clear colours')          # the page and the colour table in dots of the console's memory; clear: drawn half through, the way `blend` says
Motion = collections.namedtuple('Motion', 'marks camera speed frames')                                 # frames: [(layer, how many ticks it stays)]
Triangle = collections.namedtuple('Triangle', 'marks second floor normal slope corners edges beside centre constant')
Floor = collections.namedtuple('Floor', 'marks number home place low high triangles')
Shift = collections.namedtuple('Shift', 'marks speed wait now frames')                                 # a motion of the ground: frames [(marks, ticks, triangles)]


class Camera:
    """How a point of the ground comes to a dot of the picture: the console's own projection."""
    def __init__(self, b, at):
        self.distance, = u('<H', b, at); self.turn = u('<9h', b, at + 2); self.shift = u('<3i', b, at + 0x14); self.centre = u('<2h', b, at + 0x20); self.size = u('<2h', b, at + 0x24); self.bounds = u('<4h', b, at + 0x28)
        self.depth, self.last = u('<hH', b, at + 0x30)

    def turned(self, x, y, z):
        m = self.turn; return tuple(((m[3 * i] * x + m[3 * i + 1] * y + m[3 * i + 2] * z) / 4096) + self.shift[i] for i in range(3))

    def see(self, x, y, z):
        """(x, y in the picture, distance) of a point, or None when it lies behind the camera."""
        a, b, c = self.turned(x, y, z)
        return None if c <= 0 else (self.size[0] / 2 + self.centre[0] + a * self.distance / c, self.size[1] / 2 + self.centre[1] + b * self.distance / c, c)


class Picture:
    """The layout: `layers`, `motions`, `cameras`, `shift` (how many bits a distance loses to become a depth), `depth` (added to every depth), `home`."""
    def __init__(self, b):
        size, self.shift, motions, layers, lights, cameras = u('<6H', b); a, o, l, c = u('<4I', b, 12); self.depth = u('<h', b, 0x1C)[0]; self.home = u('<2h', b, 0x20); self.bounds = u('<4h', b, 0x28)
        if (a, o, l, c) != (0x34, a + 16 * motions, o + 56 * layers, l) or lights: raise ValueError('the parts of a picture do not follow one another')
        self.cameras = [Camera(b, c + 52 * i) for i in range(cameras)]; at = c + 52 * cameras; self.motions = []; self.layers = []
        for i in range(motions):
            v, camera, speed, place = u('<IIII', b, a + 16 * i)
            if place != at: raise ValueError('the frames of motion %d' % i)
            at += 2 * (v >> 8); self.motions.append(Motion(v & 255, camera & 255, u('<h', b, a + 16 * i + 8)[0], [tuple(b[place + 2 * k:place + 2 * k + 2]) for k in range(v >> 8)]))
        at += -at & 3; heads = [u('<I2H2h2h4h2h2h2h2H3I', b, o + 56 * i) for i in range(layers)]
        for h in heads:
            if h[-3] != at: raise ValueError('the places of a layer')
            at += 4 * h[-4]
        for h in heads:
            word, w, tall, hx, hy, x, y, x0, x1, y0, y1, _a, _b, sx, sy, r0, r1, camera, many, places, looks, _run = h; tiles = []
            if looks != at: raise ValueError('the looks of a layer')
            at += 8 * many
            for k in range(many):
                p, = u('<I', b, places + 4 * k); t, s = u('<II', b, looks + 8 * k)
                if s >> 8 & 0xFFFFF != 0x4010 and s >> 8 & 0xFFFFF != 0x04010: raise ValueError('a tile that is not 16 by 16: %08X' % s)
                tiles.append(Tile(p >> 22, p >> 12 & 0x3FF, p & 0xFFF, s & 255, t >> 24, (t >> 16 & 15) << 6, (t >> 15 & 1) << 8, t >> 20 & 3, t >> 22 & 3, s >> 28 & 1, ((t >> 9 & 63) << 4, t & 0x1FF)))
            self.layers.append(Layer(word & 255, word >> 8 & 0xFFF, word, (w, tall), (hx, hy), (x, y), (x0, x1, y0, y1), (sx, sy), (r0, r1), camera & 255, camera >> 9, tiles))
        if size != at or len(b) != at: raise ValueError('%d bytes of a picture are left, its head says %d' % (len(b) - at, size))

    def shown(self):
        """The numbers of the layers one sees on entering: those marked, and the first of every motion."""
        return {i for i, l in enumerate(self.layers) if l.marks & SHOWN} | {m.frames[0][0] for m in self.motions if m.frames}


class Memory:
    """The console's picture memory, 1024 by 512 words, with the field's pictures (kind 04h) in it."""
    def __init__(self, pictures):
        self.b = bytearray(1024 * 512 * 2)
        for t in pictures:
            head, form = u('<II', t); at = 8
            if head != 16: raise ValueError('no picture for the memory')
            for _ in range(2 if form & 8 else 1):
                size, x, y, w, h = u('<I4H', t, at)
                if size < 12 + 2 * w * h or at + 12 + 2 * w * h > len(t): raise ValueError('a picture that is cut')
                for r in range(h): self.b[(y + r) * 2048 + 2 * x:(y + r) * 2048 + 2 * (x + w)] = t[at + 12 + 2 * w * r:at + 12 + 2 * w * (r + 1)]
                at += size

    def word(self, x, y): i = (y & 511) * 2048 + 2 * (x & 1023); return self.b[i] | self.b[i + 1] << 8

    def tile(self, t):
        """The 256 colours of a tile, as words of the memory (0: nothing is drawn)."""
        cx, cy = t.colours; out = []; b = self.b
        for r in range(16):
            row = (t.page_y + (t.v + r & 255)) * 2048
            for c in range(16):
                x = t.u + c & 255
                if t.mode == 1: k = b[row + 2 * t.page_x + x & 0xFFFFF]
                elif t.mode == 0: k = b[row + 2 * t.page_x + (x >> 1) & 0xFFFFF] >> (4 * (x & 1)) & 15
                else: out.append(self.word(t.page_x + x, t.page_y + (t.v + r & 255))); continue
                out.append(self.word(cx + k, cy))
        return out


def rgb(c): return (c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31


def mixed(way, old, new):
    """The console's four ways to draw half through: the mean, the sum, the difference, a quarter added."""
    if way == 0: return tuple((a + b) // 2 for a, b in zip(old, new))
    if way == 1: return tuple(min(255, a + b) for a, b in zip(old, new))
    if way == 2: return tuple(max(0, a - b) for a, b in zip(old, new))
    return tuple(min(255, a + b // 4) for a, b in zip(old, new))


class Ground:
    """The walking ground: `points`, `triangles`, `floors`, `normals`, `edges`, `shifts` (motions), `home`, `place`, `low`, `high`, `around` (points about it), `now` (floor and triangle at the start)."""
    def __init__(self, b):
        if b[:4] != b'\xAD\xDE\xDC\xAC': raise ValueError('no ground')
        b = b[4:]; size, = u('<H', b); v = u('<15h', b, 2); self.home, self.place, self.low, self.high, self.around = v[:3], v[3:6], v[6:9], v[9:12], v[12:15]; self.now = u('<2h', b, 0x20); c = u('<12H', b, 0x24); at = 0x3C
        for (many, place), one in zip(zip(c[::2], c[1::2]), (40, 4, 16, 32, 16, 6)):
            if place != at: raise ValueError('the parts of a ground do not follow one another')
            at += many * one
        at += -at & 3; self.triangles = []; self.floors = []; self.shifts = []
        for i in range(c[0]):
            t = u('<HH2h2h3h3h3h3hi', b, c[1] + 40 * i); self.triangles.append(Triangle(t[0], t[1], t[2], t[3], t[4:6], t[6:9], t[9:12], t[12:15], t[15:18], t[18]))
        self.edges = [u('<Hh', b, c[3] + 4 * i) for i in range(c[2])]; self.normals = [u('<4i', b, c[9] + 16 * i) for i in range(c[8])]; self.points = [u('<3h', b, c[11] + 6 * i) for i in range(c[10])]
        moves = [u('<HHhhiI', b, c[5] + 16 * i) for i in range(c[4])]; lists = []
        for i, m in enumerate(moves):
            if m[5] != at: raise ValueError('the frames of ground motion %d' % i)
            lists.append([u('<HhHH', b, at + 8 * k) for k in range(m[1])]); at += 8 * m[1]
        for i in range(c[6]):
            f = u('<HH12h2H', b, c[7] + 32 * i)
            if f[15] != at: raise ValueError('the list of floor %d' % i)
            self.floors.append(Floor(f[0], f[1], f[2:5], f[5:8], f[8:11], f[11:14], list(u('<%dI' % f[14], b, at)))); at += 4 * f[14]
        for i, (m, frames) in enumerate(zip(moves, lists)):
            out = []
            for marks, wait, n, place in frames:
                if place != at: raise ValueError('a frame of ground motion %d' % i)
                out.append((marks, wait, list(u('<%dI' % n, b, at)))); at += 4 * n
            self.shifts.append(Shift(m[0], m[2], m[3], m[4], out))
        if at != size or len(b) != at: raise ValueError('%d bytes of a ground are left' % (len(b) - at))

    def corners(self, triangle):
        """The three corners of a triangle in the space of the field."""
        f = self.floors[triangle.floor]; return [tuple(p + a + b for p, a, b in zip(self.points[i], self.place, f.place)) for i in triangle.corners]

    def problems(self):
        """Numbers that point nowhere, floors whose lists and triangles disagree, neighbours that do not know each other."""
        n = len(self.triangles); out = []
        for i, t in enumerate(self.triangles):
            if not 0 <= t.floor < len(self.floors): out.append('floor of %d' % i); continue
            if i not in self.floors[t.floor].triangles: out.append('%d is not in the list of its floor' % i)
            if not -1 <= t.normal < len(self.normals): out.append('normal of %d' % i)
            if not all(0 <= p < len(self.points) for p in t.corners): out.append('corners of %d' % i)
            if not all(0 <= e < len(self.edges) for e in t.edges): out.append('edges of %d' % i)
            for k in t.beside:
                if not -1 <= k < n: out.append('beside %d' % i)
        if sorted(k for f in self.floors for k in f.triangles) != list(range(n)): out.append('the lists of the floors do not hold every triangle once')
        return out

    def one_way(self): return [(i, k) for i, t in enumerate(self.triangles) for k in t.beside if 0 <= k < len(self.triangles) and i not in self.triangles[k].beside]

    def height(self, x, z, triangle):
        """The height of a triangle at x, z (the axis y points down), by its three corners."""
        (x0, y0, z0), (x1, y1, z1), (x2, y2, z2) = self.corners(self.triangles[triangle]); d = (z1 - z2) * (x0 - x2) + (x2 - x1) * (z0 - z2)
        if not d: return y0
        a = ((z1 - z2) * (x - x2) + (x2 - x1) * (z - z2)) / d; b = ((z2 - z0) * (x - x2) + (x0 - x2) * (z - z2)) / d; return a * y0 + b * y1 + (1 - a - b) * y2


class Field:
    """A field of a disc: `picture`, `ground`, `memory`; `image(camera)` gives (width, height, dots as bytes r g b a)."""
    def __init__(self, disc, number):
        self.number = number; a = disc.archive(FIELDS, number); self.things = collections.defaultdict(list)
        for path, n, b in X.kinds(a): self.things[path[-1]].append((n, b))
        if len(self.things[PICTURE]) != 1 or len(self.things[GROUND]) != 1: raise ValueError('field %d has %d pictures and %d grounds' % (number, len(self.things[PICTURE]), len(self.things[GROUND])))
        self.picture = Picture(self.things[PICTURE][0][1]); self.ground = Ground(self.things[GROUND][0][1])

    @property
    def memory(self):
        if not hasattr(self, '_m'): self._m = Memory([b for n, b in self.things[DOTS] if n < LATER])
        return self._m

    def order(self, camera=0, layers=None):
        """The tiles of a camera in the order they are drawn, the farthest first: [(depth, x, y, tile)]."""
        p = self.picture; layers = p.shown() if layers is None else layers; out = []
        for i, l in enumerate(p.layers):
            if l.camera != camera or i not in layers: continue
            out += [(p.depth + l.depth + t.depth, p.home[0] + l.place[0] + t.x, p.home[1] + l.place[1] + t.y, t) for t in l.tiles]
        return [q for _k, q in sorted(enumerate(out), key=lambda q: (-q[1][0], -q[0]))]

    def image(self, camera=0, layers=None, among=()):
        """`among`: more things to draw, [(depth, [(x, y, (r, g, b))])], each before the first tile that is nearer than it."""
        w, h = self.picture.cameras[camera].size; out = bytearray(bytes((0, 0, 0, 255)) * (w * h)); m = self.memory; kept = {}; among = sorted(among, key=lambda q: -q[0]); at = 0

        def dots(nearer_than):
            nonlocal at
            while at < len(among) and among[at][0] > nearer_than:
                for x, y, c in among[at][1]:
                    if 0 <= x < w and 0 <= y < h: out[4 * (y * w + x):4 * (y * w + x) + 3] = bytes(c)
                at += 1
        for depth, x, y, t in self.order(camera, layers):
            dots(depth); key = t[3:]; look = kept.get(key)
            if look is None: look = kept[key] = m.tile(t)
            for i, c in enumerate(look):
                px = x + (i & 15); py = y + (i >> 4)
                if not c or not (0 <= px < w and 0 <= py < h): continue
                j = 4 * (py * w + px); new = rgb(c); out[j:j + 3] = bytes(mixed(t.blend, out[j:j + 3], new) if t.clear and c & 0x8000 else new)
        dots(-1 << 30); return w, h, bytes(out)

    def lines(self, camera=0):
        """The edges of the ground in the picture of a camera: [((x, y), (x, y), triangle, whether nothing lies beyond)]."""
        c = self.picture.cameras[camera]; out = []
        for i, t in enumerate(self.ground.triangles):
            p = [c.see(*q) for q in self.ground.corners(t)]
            if None in p: continue
            out += [(p[j][:2], p[k][:2], i, n < 0) for (j, k), n in zip(SIDES, t.beside)]
        return out


def line(w, h, out, a, b, colour):
    """Draw a line into dots r g b a."""
    n = int(max(abs(a[0] - b[0]), abs(a[1] - b[1]))) + 1
    if n > 8000: return
    for k in range(n + 1):
        x = round(a[0] + (b[0] - a[0]) * k / n); y = round(a[1] + (b[1] - a[1]) * k / n)
        if 0 <= x < w and 0 <= y < h: out[4 * (y * w + x):4 * (y * w + x) + 4] = bytes(colour) + b'\xFF'


def png(path, w, h, rgba):
    def part(kind, data): return struct.pack('>I', len(data)) + kind + data + struct.pack('>I', zlib.crc32(kind + data))
    open(path, 'wb').write(b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + rgba[4 * w * y:4 * w * (y + 1)] for y in range(h)), 6)) + part(b'IEND', b''))


def check(disc):
    """Counts over every field of a disc, and what is wrong."""
    c = collections.Counter(); bad = []
    for number in sorted(disc.folders[FIELDS]):
        try: f = Field(disc, number); f.memory
        except (ValueError, struct.error, IndexError) as e: bad.append((number, str(e))); continue
        p, g = f.picture, f.ground; c['fields'] += 1; c['cameras'] += len(p.cameras); c['layers'] += len(p.layers); c['tiles'] += sum(len(l.tiles) for l in p.layers); c['picture motions'] += len(p.motions)
        c['triangles'] += len(g.triangles); c['floors'] += len(g.floors); c['ground motions'] += len(g.shifts); c['one-way neighbours'] += len(g.one_way()); bad += [(number, q) for q in g.problems()]
        if any(k >= len(p.layers) for m in p.motions for k, _t in m.frames) or any(l.camera >= len(p.cameras) for l in p.layers): bad.append((number, 'a layer or camera that is not there'))
    return c, bad


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('field', nargs='?', type=int); a.add_argument('--check', action='store_true'); a.add_argument('--show', type=int)
    a.add_argument('--out'); a.add_argument('--camera', type=int, default=0); a.add_argument('--ground', action='store_true'); a.add_argument('--layer', type=int, action='append'); a.add_argument('--all', action='store_true'); a = a.parse_args(); d = X.Disc(a.disc)
    if a.check:
        c, bad = check(d); print(dict(c)); print(len(bad), 'wrong', bad[:8]); return
    if a.show is not None:
        f = Field(d, a.show); p, g = f.picture, f.ground
        for i, c in enumerate(p.cameras): print('camera %d: %d by %d, distance %d, centre %s, view may move %s, sort %d; turn %s; shift %s' % (i, *c.size, c.distance, c.centre, c.bounds, c.depth, c.turn, c.shift))
        for i, l in enumerate(p.layers): print('layer %2d: marks %02X camera %d, %3d tiles, depth %4d, %s at %s%s%s' % (i, l.marks, l.camera, len(l.tiles), l.depth, '%d x %d' % l.size, l.place, ', window %d' % l.window if l.window else '', ', half through' if any(t.clear for t in l.tiles) else ''))
        for i, m in enumerate(p.motions): print('picture motion %d: marks %02X, camera %d, speed %d/256, layers and ticks %s' % (i, m.marks, m.camera, m.speed, m.frames))
        print('ground: %d points, %d triangles, home %s, place %s, %s to %s' % (len(g.points), len(g.triangles), g.home, g.place, g.low, g.high))
        for i, q in enumerate(g.floors): print('floor %d: %d triangles, at %s, home %s, %s to %s' % (i, len(q.triangles), q.place, q.home, q.low, q.high))
        for i, s in enumerate(g.shifts): print('ground motion %d: marks %d, speed %d, %s' % (i, s.marks, s.speed, [(m, w, len(t)) for m, w, t in s.frames]))
        return
    if a.field is not None and a.out:
        f = Field(d, a.field); layers = set(a.layer) if a.layer else set(range(len(f.picture.layers))) if a.all else None; w, h, out = f.image(a.camera, layers); out = bytearray(out)
        if a.ground:
            for p, q, _t, edge in sorted(f.lines(a.camera), key=lambda r: r[3]): line(w, h, out, p, q, (255, 60, 60) if edge else (60, 220, 255))
        png(a.out, w, h, bytes(out)); print(w, h)


if __name__ == '__main__': main()
