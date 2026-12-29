#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the world map: its blocks, pictures and the marks of its ground, drawn from above.

  python3 -B tools/ff9_world.py DISC --check                      every block read to its last byte, both orders of the map compared
  python3 -B tools/ff9_world.py DISC --out /tmp/world.png [--dots 16] [--progress 1000] [--kinds] [--regions]      the whole world from above at a point of the story;
                                                                  --kinds, --regions: the marks of the ground as colours
  python3 -B tools/ff9_world.py DISC --tile 20 12 --out /tmp/t.png [--dots 256]     one tile of the 48 by 40
  python3 -B tools/ff9_world.py DISC --meet                       the battles met on the map, by zone, kind of ground and mist
  python3 -B tools/ff9_world.py DISC --doors [--progress 1000]    the marked spots of the map and the fields they lead to at a point of the story
  python3 -B tools/ff9_world.py DISC --ways                       the ways of travel: speed and the kinds of ground that stop them
  python3 -B tools/ff9_world.py DISC --marks                      how often each kind of ground and each region stands on the map

The map is 24 by 20 blocks of 2 by 2 tiles; a tile is 8192 units wide. Pictures of the game do not go into the repository. Evidence: docs/games/ff9-psx-world.md.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_bodies as B
import ff9_field as F
import ff9_scene as R
import ff9_script as S
import psx_3d as P

WORLD, MAPS, ALWAYS = 3, 12, 1                                                                                # folders
WIDE = 8192
EDITIONS = {False: ((1021, 1031), 10002, 0), True: ((1024, 1034), 10006, 3)}                            # before the last disc, and on it: the two orders of the map, the file of what is always there, what its numbers have more
u = struct.unpack_from

Face = collections.namedtuple('Face', 'corners uv page colours sea marks')                              # marks: bits 2 to 7 the kind of ground, 8 to 13 the region
Tile = collections.namedtuple('Tile', 'points shades faces look extra mist')


CHANGES = {                                                                                             # (from this number of the story on): the blocks (x, y) that take their second form; 800BB508 of the world's program
    2990: ((18, 14), (17, 12)), 4990: ((13, 12), (14, 12)), 5598: ((13, 16), (13, 17), (14, 16), (14, 17)), 6200: ((14, 6), (21, 10), (22, 14)), 8800: ((19, 10), (19, 11), (20, 10), (20, 11))}
PASSING = {10600: ((3, 9), (9, 1), (7, 1), (8, 1), (14, 15))}                                            # only from this number to the next step, 10700
MARKED = {0x80: ((16, 0), (13, 4), (14, 5)), 0x40: ((0, 0), (16, 14), (9, 17))}                          # by bits of the kept byte 65h, not by the story
AREAS = (0, 0, 1, 1, 2, 2, 2, 2, 3, 3, 4, 4, 5, 5, 6, 7, 7, 7, 7, 7, 7, 7, 8, 9, 9, 9, 10, 11, 11, 11, 11, 11, 12, 12, 13, 13, 14, 14, 14, 14, 15, 15, 15, 16, 16, 17, 18, 18, 18, 18, 18, 19, 19, 19, 19, 20, 20, 21, 21, 21, 22, 22, 23, 24)      # the zone of each area, 800CCFB4
CHOICES = (96, 168, 224), (64, 128, 192), (90, 167, 244), (115, 217, 244)                     # of 256: up to which the first, second, third of four battles comes; main program, 8006E648


WATER = (48, 50, 51, 53, 54, 55, 56, 57, 61)                                                            # kinds of ground, 800CCB20; the faces' own mark says the same
HARD = 8, 9, 14, 15, 24, 25, 26, 29, 39, 40, 43, 44, 47, 63                                             # kinds nobody walks on or flies over
WALLS = HARD + (48, 49, 50, 51, 53, 54, 55, 56, 57, 58, 59, 60, 61, 62)
WAYS = (                                                                                                # way of travel, table 800CCB70: (what, by 0 ground, 1 air, 2 water; speed; kinds of ground that stop it)
    ('on foot', 0, 112, WALLS), ('chocobo', 0, 200, WALLS), ('chocobo, shallows', 0, 200, tuple(k for k in WALLS if k not in (51, 53, 54, 55, 61))), ('chocobo, mountains', 0, 200, tuple(k for k in WALLS if k not in (49, 50, 51, 53, 54, 55, 61))),
    ('chocobo, sea', 0, 200, HARD + (58, 59, 60, 62)), ('chocobo, sky, on the ground', 0, 200, HARD + (58, 59, 60, 62)), ('chocobo, sky, in the air', 1, 300, HARD), ('ship', 2, 240, tuple(k for k in range(64) if k not in (53, 54, 57))),
    ('airship', 1, 500, HARD), ('airship, the last', 1, 500, HARD), ('the free camera', 3, 140, ()))


def ways(program):
    """The table of the ways of travel out of the world's program (folder 0's part at 800A7000), in the shape of `WAYS` without names."""
    out = []
    for i in range(len(WAYS)): r = program[0x800CCB70 - 0x800A7000 + 28 * i:][:28]; far, near = u('<II', r, 20); out.append((r[0], u('<H', r, 2)[0], tuple(k for k in range(64) if not (near >> k if k < 32 else far >> k - 32) & 1)))
    return out


def changed(progress, bits=0):
    """The blocks that stand in their second form."""
    out = set()
    if progress < 11090: out |= {q for k, v in CHANGES.items() if k <= progress and not (k == 2990 and progress >= 6990) for q in v} | {q for k, v in PASSING.items() if k <= progress < 10700 for q in v}
    return out | {q for k, v in MARKED.items() if bits & k for q in v}


def mist(progress): return not 5990 <= progress <= 11090                                               # 800C3E88


def things(b): n, = u('<I', b); p = u('<%dI' % n, b, 4) + (len(b),); return [b[x:y] for x, y in zip(p, p[1:])]


def tile(b, at):
    """(Tile, end). Points are x, y (down), z (0 to -8192); each has a shade, 128 for the picture as it is, and 512 more where the mist lies (`mist`)."""
    points, extra, faces, first, second = u('<BBHII', b, at)
    if (first, second) != (at + 0x24, at + 0x24 + 8 * points): raise ValueError('the parts of a tile do not follow one another')
    p = [u('<4h', b, first + 8 * i) for i in range(points)]; out = []
    for i in range(faces):
        c = b[second + 16 * i:second + 16 * i + 16]; v = u('<6H', c, 4)
        if max(c[:3]) >= points or c[3] > 1: raise ValueError('face %d of a tile' % i)
        out.append(Face(tuple(c[:3]), [(c[4], c[5]), (c[8], c[9]), (c[12], c[13])], v[3], v[1], c[3], v[5]))
    return Tile([q[:3] for q in p], [q[3] & 511 for q in p], out, tuple(b[at + 12:at + 36]), extra, [q[3] >> 9 for q in p]), second + 16 * faces


def block(b):
    """The four tiles of a block (left and right, then the row below); `b` its first part."""
    many, extra, size = u('<BxHI', b)
    if size != len(b) or many != 4: raise ValueError('no block')
    at = 8 + 4 * many; out = []
    for place in u('<%dI' % many, b, 8):
        if place != at: raise ValueError('the tiles of a block do not follow one another')
        t, at = tile(b, at); out.append(t)
    if any(b[at:]) or len(b) - at >= X.SECTOR: raise ValueError('%d bytes of a block are left' % (len(b) - at))
    return out


class World:
    """`wide`, `high` in blocks; `block(number, changed)` -> (tiles, its own pictures); `memory`: the pictures all blocks share; `sea`: the block that stands where the map has none."""
    def __init__(self, disc):
        self.disc = disc; self.last = 1024 in disc.folders[MAPS]; (near, far), always, more = EDITIONS[self.last]; self.b = disc.read(MAPS, near); self.other = disc.read(MAPS, far); self.wide, self.high = u('<HH', self.b)
        self.always = disc.archive(ALWAYS, always).of(0); self.more = more; s = things(self.always[1051 + more])[66]; self.sea = block(s[:u('<I', s, 4)[0]]); self.memory = P.Memory()
        if self.always[1061 + more] != self.b[:len(self.always[1061 + more])]: raise ValueError('the list of blocks is not the one of the map')
        for t in things(self.always[1081 + more]): B.put(self.memory, t)
        self.sets = self.always[1500]; self.owner = {}                                                  # each block's number of a set of pictures (0: none); the block that brings the set
        for i in range(self.wide * self.high):
            for c in (False, True):
                if self.place(i, c)[2]: self.owner.setdefault((self.sets[i] & 63, c), i)

    def place(self, number, changed=False, b=None): return u('<HBB', self.b if b is None else b, 4 + 4 * (2 * number + changed))

    def raw(self, number, changed=False, across=False):
        b = self.other if across else self.b; at, shape, looks = self.place(number % self.wide * self.high + number // self.wide if across else number, changed, b)
        return b[at * X.SECTOR:(at + shape) * X.SECTOR], b[(at + shape) * X.SECTOR:(at + shape + looks) * X.SECTOR]

    def block(self, number, changed=False):
        """(the four tiles, the pictures of its set); a block without a second form keeps the first."""
        shape = self.raw(number, changed)[0]; second = bool(shape and changed); shape = shape or self.raw(number)[0]; k = self.set_of(number); looks = b''
        for c in ((True, False) if second else (False,)):
            if k and not looks and (k, c) in self.owner: looks = self.raw(self.owner[k, c], c)[1]
        return (block(shape) if shape else self.sea), things(looks) if looks else []

    def set_of(self, number):
        """The set of pictures a block draws with: its own, or that of the nearest block that has one, two blocks away at most [MEDIUM]; 0: none."""
        if self.sets[number] & 63: return self.sets[number] & 63
        x, y = number % self.wide, number // self.wide; near = [((x - i % self.wide) ** 2 + (y - i // self.wide) ** 2, i) for i in range(len(self.sets)) if self.sets[i] & 63]; far, i = min(near)
        return self.sets[i] & 63 if far <= 8 else 0

    def marked(self, second=()):
        """Where the faces with a door's mark lie: {(tile x, tile y, mark): (x, y) in tiles from the left upper corner of the map}."""
        spots = {}
        for i in range(self.wide * self.high):
            x, y = i % self.wide, i // self.wide
            if self.place(i)[1]:
                for j, t in enumerate(self.block(i, (x, y) in second)[0]):
                    for f in t.faces:
                        if f.marks >> 14:
                            q = [t.points[c] for c in f.corners]; spots.setdefault((2 * x + j % 2, 2 * y + j // 2, f.marks >> 14), []).append((2 * x + j % 2 + sum(p[0] for p in q) / 3 / WIDE, 2 * y + j // 2 - sum(p[2] for p in q) / 3 / WIDE))
        return {k: (sum(p[0] for p in v) / len(v), sum(p[1] for p in v) / len(v)) for k, v in spots.items()}

    def meetings(self):
        """The battles met on foot: [(zone, kind of ground, whether it is for the mist, (first, second, third, fourth), which of `CHOICES`)] in the order of the table; two halves of 254 rows and what is left, the second for the last disc."""
        b = things(self.always[1051 + self.more])[3]; out = []
        for i in range(len(b) // 10): *four, a, c = u('<4HBB', b, 10 * i); out.append((c >> 1, a >> 2, c & 1, tuple(four), a & 3))
        return out

    def met(self, area, kind, progress):
        """The row of battles for an area and a kind of ground at a point of the story, or None."""
        rows = self.meetings(); last = progress >= 11090
        for i, (zone, k, m, four, choice) in enumerate(rows[:254]):
            if (zone, k, m) == (AREAS[area], kind, int(mist(progress))): return rows[i + 254 if last and i < 100 else i][3:]
        return None

    def problems(self):
        bad = []; used = {0, 1}
        for i in range(self.wide * self.high):
            for c in (False, True):
                at, a, b = self.place(i, c); s = set(range(at, at + a + b))
                if s & used: bad.append((i, 'a sector of two blocks'))
                used |= s
                if self.raw(i, c) != self.raw(i, c, True): bad.append((i, 'the other order holds another block'))
                try: self.block(i, c)
                except (ValueError, struct.error, IndexError) as e: bad.append((i, c, str(e)))
        if used != set(range(len(self.b) // X.SECTOR)): bad.append('sectors of no block')
        return bad


def script_of(progress): return 9000 if progress < 5990 else 9003 if progress < 10400 else 9007 if progress < 11090 else 9008       # the script of the map one walks and flies on; the others are for scenes (docs)


def doors(disc, progress, number=None):
    """What the script of the map does with the marked faces of a tile: {(x, y, mark 1 to 3): (number of the place, field it leads to or None)} at a point of the story. The functions from 8000h on are the marks'."""
    s = S.of(disc, WORLD, number or script_of(progress)); out = {}; to = {}
    choose = next((c for _e, _k, a, b in s.functions() if _e == 1 for c in s.function(a, b) if c.op in (6, 11, 13) and len(c.args[0]) > 40), None)
    for n, _p in s.entries[0]['functions']:
        if n < 0x8000: continue
        r = R.Run(s, {0: progress}); q = r.runners[0]; q.calls = []; r.field[0x18:0x1B] = b'dud'; r.field[0x19] = 100; r.make(1, 0); r.call(q, n, 0)
        for _ in range(4): r.turn(q)
        place = r.field[0x27]
        if place and place not in to:
            to[place] = None
            if choose and dict(choose.args[0]).get(place):
                r = R.Run(s, {0: progress}); q = r.runners[0]; end = max(b for _e, _k, _a, b in s.functions() if _e == 1); q.calls = [[dict(choose.args[0])[place], end, 0, None]]; q.begun = True; r.turn(q)
                if r.ended and r.ended[0] == 'to field': to[place] = r.ended[1][0]
        if place: out[n >> 2 & 63, n >> 8 & 63, n & 3] = place, to[place]
    return out


SPREAD = [(37 * i % 200 + 55, 91 * i % 200 + 55, 149 * i % 200 + 55) for i in range(64)]


def paint(world, dots=16, second=(), tiles=None, marks=None):
    """The world, or some tiles (x, y, wide, high), from above: (width, height, r g b a). `second`: the blocks in their second form; `marks`: 'kinds' or 'regions' paint those instead of the pictures."""
    x0, y0, w, h = tiles or (0, 0, 2 * world.wide, 2 * world.high); W, H = w * dots, h * dots; out = bytearray(b'\0\0\0\xFF' * (W * H)); k = dots / WIDE; kept = {}
    for by in range(y0 // 2, (y0 + h + 1) // 2):
        for bx in range(x0 // 2, (x0 + w + 1) // 2):
            four, own = world.block(by * world.wide + bx, (bx, by) in second); m = None
            for j, t in enumerate(four):
                ox, oy = (2 * bx + j % 2 - x0) * dots, (2 * by + j // 2 - y0) * dots
                if not (0 <= ox < W and 0 <= oy < H): continue
                for f in sorted(t.faces, key=lambda f: -min(t.points[c][1] for c in f.corners)):
                    (ax, _a, ay), (cx, _c, cy), (dx, _d, dy) = [(ox + t.points[c][0] * k, 0, oy - t.points[c][2] * k) for c in f.corners]; area = (cx - ax) * (dy - ay) - (dx - ax) * (cy - ay)
                    if abs(area) < 1e-9: continue
                    if own and m is None and f.page & 0x1F < 0x10: m = P.Memory(); [B.put(m, q) for q in own]
                    mem = m if m is not None and f.page & 0x1F < 0x10 else world.memory; s = [t.shades[c] for c in f.corners]; (u0, v0), (u1, v1), (u2, v2) = f.uv
                    for y in range(max(oy, int(min(ay, cy, dy))), min(oy + dots, int(max(ay, cy, dy)) + 1)):
                        for x in range(max(ox, int(min(ax, cx, dx))), min(ox + dots, int(max(ax, cx, dx)) + 1)):
                            px, py = x + .5, y + .5; b = ((px - ax) * (dy - ay) - (dx - ax) * (py - ay)) / area; c = ((cx - ax) * (py - ay) - (px - ax) * (cy - ay)) / area; a = 1 - b - c
                            if a < -1e-6 or b < -1e-6 or c < -1e-6: continue
                            i = 4 * (y * W + x)
                            if marks: out[i:i + 3] = bytes(SPREAD[f.marks >> (2 if marks == 'kinds' else 8) & 63]); continue
                            q = mem.texel(f.page, f.colours, int(a * u0 + b * u1 + c * u2), int(a * v0 + b * v1 + c * v2))
                            if not q: continue
                            z = (a * s[0] + b * s[1] + c * s[2]) / 128; out[i:i + 3] = bytes(min(255, int(g * z)) for g in P.rgb(q))
    return W, H, bytes(out)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('--check', action='store_true'); a.add_argument('--marks', action='store_true'); a.add_argument('--out'); a.add_argument('--dots', type=int); a.add_argument('--progress', type=int, default=1000); a.add_argument('--meet', action='store_true'); a.add_argument('--doors', action='store_true'); a.add_argument('--ways', action='store_true')
    a.add_argument('--kinds', action='store_true'); a.add_argument('--regions', action='store_true'); a.add_argument('--tile', type=int, nargs=2); a = a.parse_args(); w = World(X.Disc(a.disc))
    if a.check: bad = w.problems(); print('%d by %d blocks, %d of them of land and %d with a second form; %d wrong %s' % (w.wide, w.high, sum(bool(w.place(i)[1]) for i in range(480)), sum(bool(w.place(i, True)[1]) for i in range(480)), len(bad), bad[:5])); return
    if a.meet:
        for i, (zone, kind, m, four, choice) in enumerate(w.meetings()): print('%3d zone %2d (areas %s), ground %2d%s: %s, %s in 256' % (i, zone, ' '.join(str(k) for k, z in enumerate(AREAS) if z == zone), kind, ', mist' if m else '', four, CHOICES[choice]))
        return
    if a.ways:
        for name, by, speed, no in WAYS: print('%-28s %s, speed %3d, not on %s' % (name, ('ground', 'air', 'water', 'free')[by], speed, ' '.join(map(str, no)) or 'nothing'))
        return
    if a.doors:
        for (x, y, n), (place, field) in sorted(doors(w.disc, a.progress).items(), key=lambda q: q[1][0]): print('place %2d: tile %2d, %2d, mark %d%s' % (place, x, y, n, ' to field %d' % field if field else ''))
        return
    if a.marks:
        kinds = collections.Counter(); regions = collections.Counter(); rest = collections.Counter()
        for i in range(w.wide * w.high):
            for t in w.block(i)[0]:
                for f in t.faces: kinds[f.marks >> 2 & 63] += 1; regions[f.marks >> 8 & 63] += 1; rest[f.marks & 0xC003] += 1
        print('kinds', dict(sorted(kinds.items()))); print('regions', dict(sorted(regions.items()))); print('other bits', dict(rest)); return
    if a.out: q = paint(w, a.dots or (256 if a.tile else 16), changed(a.progress), (*a.tile, 1, 1) if a.tile else None, 'kinds' if a.kinds else 'regions' if a.regions else None); F.png(a.out, *q)


if __name__ == '__main__': main()
