#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the grounds battles are fought on, and a battle with its monsters where its record puts them.

  python3 -B tools/ff9_battle.py DISC --check                     every ground of the disc read to its last byte; every battle's ground and bodies found
  python3 -B tools/ff9_battle.py DISC --grounds                   the grounds: meshes, points, faces, which battles use each
  python3 -B tools/ff9_battle.py DISC 4 --out /tmp/4.png [--group 0] [--turn 0] [--up 14] [--far 4500] [--empty]     a battle seen from behind the party
  python3 -B tools/ff9_battle.py DISC --moves 4                   what the monsters' actions show, step by step (kind 11h)
  python3 -B tools/ff9_battle.py DISC --ground 11 --out /tmp/g.png                                                   a ground alone

The eye is ours, not the game's (its own camera work is not read yet). Pictures of the game do not go into the repository. Evidence: docs/games/ff9-psx-battle.md.
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_bodies as B
import ff9_field as F
import ff9_tables as Q
import psx_3d as P

BATTLES, GROUNDS, BODIES = 5, 6, 7                                                                     # folders
GROUND, LIGHT, MOVES = 0x0C, 0x1A, 0x11                                                                # kinds
KINDS = {0: 'ground', 2: 'before everything', 4: 'behind the figures', 8: 'sky'}
u = struct.unpack_from

Group = collections.namedtuple('Group', 'kind points faces')                                           # faces: (corners, places in the picture, colour, page and colours, way it is mixed or None)


class Mesh:
    def __init__(self, b, at):
        size, self.second, groups, first, pages, page, points, point, faces, colour, corner, place = u('<12H', b, at); self.groups = []
        if (first, page, point, colour) != (24, 24 + 16 * groups, 24 + 16 * groups + 4 * pages, 24 + 16 * groups + 4 * pages + 6 * points) or corner != colour + 4 * faces: raise ValueError('the parts of a ground do not follow one another')
        self.pages = [u('<HH', b, at + page + 4 * i) for i in range(pages)]; p = f = c = 0
        for i in range(groups):
            g = first + 16 * i; kind, many, start, *places, four, three = u('<8H', b, at + g)
            if start != p or [g + q for q in places] != [colour + 4 * f, corner + c, place + c] or kind not in KINDS: raise ValueError('group %d of a ground' % i)
            dots = [u('<3h', b, at + point + 6 * (p + k)) for k in range(many)]; out = []; n = four + three
            for k in range(n):
                size4 = k < four; o = c + (8 * k if size4 else 8 * four + 6 * (k - four)); v = u('<4H' if size4 else '<3H', b, at + corner + o); t = b[at + place + o:at + place + o + (8 if size4 else 6)]; w, = u('<I', b, at + colour + 4 * (f + k))
                if any(q & 3 or q >> 2 >= many for q in v): raise ValueError('a corner of group %d' % i)
                out.append((tuple(q >> 2 for q in v), [(t[2 * j], t[2 * j + 1]) for j in range(len(v))], (w & 255, w >> 8 & 255, w >> 16 & 255), self.pages[w >> 24 & 31], w >> 30 if w >> 29 & 1 else None))
            p += many; f += n; c += 8 * four + 6 * three; c += -c & 3; self.groups.append(Group(kind, dots, out))
        if (p, f, corner + c, place + c) != (points, faces, place, size): raise ValueError('%d bytes of a ground are left' % (size - place - c))
        self.end = at + size


class Ground:
    """A ground: `meshes` (the first lies still; the others are turned by the program, each ground in its own way), `memory`, `light` (the colour of the figures, the darkness of their shadows)."""
    def __init__(self, disc, number):
        a = disc.archive(GROUNDS, number); b, = a.of(GROUND).values(); at = 0; self.number = number; self.meshes = []; self.memory = P.Memory()
        while at < len(b): self.meshes.append(Mesh(b, at)); at = self.meshes[-1].end
        l, = a.of(LIGHT).values(); self.sound, self.marks = u('<II', l); self.light = tuple(l[12:15]); self.shadow = l[15]
        for t in a.of(4).values(): B.put(self.memory, t)

    def polygons(self, see, every=True):
        """The faces of all meshes seen by `see` ((x, y, z) -> (x, y, distance) or None); the sky lies farthest."""
        out = []
        for m in self.meshes[:None if every else 1]:
            for g in m.groups:
                seen = [see(p) for p in g.points]
                for v, t, colour, (page, colours), way in g.faces:
                    at = [seen[k] for k in v]
                    if None in at: continue
                    if (at[1][0] - at[0][0]) * (at[2][1] - at[0][1]) - (at[1][1] - at[0][1]) * (at[2][0] - at[0][0]) < 0: continue
                    out.append(P.Polygon([(x, y, z + (1e6 if g.kind == 8 else 1e5 if g.kind == 4 else 0)) for x, y, z in at], [colour] * len(at), t, page, colours, way))
        return out


STEPS = {                                                                                              # number: (words, the forms of its arguments); the table of routines at 800F5858
    0x00: ('end, after the motion', ''), 0x01: ('wait {} ticks', 'B'), 0x02: ('it strikes', ''), 0x03: ('run to the target in {} ticks, {} before it', 'Bh'), 0x04: ('back to its place in {} ticks', 'B'), 0x05: ('motion {}', 'B'),
    0x06: ('show {}, at bone {}, after {} ticks', 'HBB'), 0x07: ('wait for the motion', ''), 0x08: ('show {}: {} {} {}', 'H3h'), 0x09: ('wait for the mark of the show', ''), 0x0A: ('let the show go on', ''), 0x0B: ('wait for the show', ''),
    0x0C: ('size x {} / 4096 in {} ticks', 'hB'), 0x0D: ('hide parts {:04X}', 'H'), 0x0E: ('line {}', 'B'), 0x0F: ('show parts {:04X}', 'H'), 0x10: ('camera {}', 'B'), 0x11: ('second standing motion {}', 'B'), 0x12: ('perhaps camera {}, on the two', 'B'),
    0x13: ('go to in {} ticks: {} {} {}, and stay there', 'B3h'), 0x14: ('turn to {:04X}, {} more, in {} ticks', 'HhB'), 0x15: ('moving picture {}', 'B'), 0x16: ('moving picture {} once', 'B'), 0x17: ('moving picture {} off', 'B'), 0x18: ('end', ''),
    0x19: ('sound {} after {} ticks, {} loud {}', 'HBBB'), 0x1A: ('show {} of the second kind: {} {} {}', 'H3h'), 0x1B: ('go by in {} ticks: {} {} {}, and stay there', 'B3h'), 0x1C: ('it hangs on bone {}', 'B'), 0x1D: ('fade in {} ticks', 'B'),
    0x1E: ('run straight to the target in {} ticks, {} before it', 'Bh'), 0x1F: ('mark 24: {}', 'B'), 0x20: ('camera {}, on the two', 'B'), 0x21: ('line {}, as a title', 'B')}


class Moves:
    """Kind 11h: `motions` (numbers of kind 03h), `orders` [(first of the motions its body uses, [(step, arguments)])], one for each attack of the battle's record; `camera`: the bytes of the battle's own camera work, not read yet."""
    def __init__(self, b):
        place, camera = u('<HH', b); many, motions = u('<HH', b, place); at = place + 4; starts = u('<%dH' % many, b, at); at += 2 * many; self.motions = list(u('<%dI' % motions, b, at)); at += 4 * motions; own = b[at:at + many]; at += many; seen = bytearray(camera); seen[:at] = b'\1' * at; self.orders = []
        for start, first in zip(starts, own):
            p = place + start; out = []
            while True:
                words, form = STEPS[b[p]]; n = 1 + struct.calcsize('<' + form); out.append((b[p], u('<' + form, b, p + 1))); seen[p:p + n] = b'\1' * n; p += n
                if out[-1][0] in (0, 0x18): break
            if p > camera: raise ValueError('an order runs into the camera work')
            self.orders.append((first, out))
        self.camera = b[camera:]; self.left = [b[i] for i, s in enumerate(seen) if not s]
        if any(self.left): raise ValueError('bytes of the orders nobody reads')

    def words(self, i):
        first, steps = self.orders[i]; out = []
        for op, a in steps:
            if op == 5: a = ('standing',) if a[0] == 255 else (self.motions[first + a[0]],)
            out.append(STEPS[op][0].format(*a))
        return out


def moves(disc, battle): return Moves(next(iter(disc.archive(BATTLES, battle).of(MOVES).values())))


def eye(turn=0, up=14, far=4500, plane=460, size=(640, 448), at=(0, -500, 100)):
    """A camera of our own: it looks at a point from `far` away, turned by degrees about the upright axis and raised by `up` degrees."""
    a, b = math.radians(turn), math.radians(up); ca, sa, cb, sb = math.cos(a), math.sin(a), math.cos(b), math.sin(b)

    def see(p):
        x, y, z = p[0] - at[0], p[1] - at[1], p[2] - at[2]; x, z = x * ca + z * sa, z * ca - x * sa; y, z = y * cb + z * sb * -1, z * cb + y * sb; z += far
        return None if z < 60 else (size[0] / 2 + x * plane / z, size[1] / 2 + y * plane / z, z)
    return see


def ground_of(disc, battle):
    """The number of the ground a battle is fought on (its list of what it may want, kind 14h)."""
    return next((q.number for q in X.needs(disc.archive(BATTLES, battle)) if q.kind == GROUND), None)


def bare(disc, number, see=None, size=(640, 448)):
    """A ground by itself."""
    g = Ground(disc, number); c = P.Canvas(*size); c.paint(g.polygons(see or eye(size=size)), g.memory); return c


def paint(tables, battle, group=0, see=None, size=(640, 448), empty=False):
    """A battle: its ground and the monsters of a group in the first frame of their standing motion."""
    disc = tables.disc; see = see or eye(size=size); r = tables.battle(battle); g = Ground(disc, ground_of(disc, battle)); c = P.Canvas(*size); c.paint(g.polygons(see), g.memory)
    if not empty:
        g = r['groups'][group]
        for m in g['places'][:g['monsters']]:
            q = r['monsters'][m['kind']]; a = B.Archive(disc, BODIES, q['body']); body = B.Body(a.bodies[q['body']]); n = q['motions'][0]; move = B.Motion(a.motions[n]) if n in a.motions else None
            bones = body.pose(move, 0, (0 if move else 2048, m['turn'], 0), (m['x'], m['y'], m['z'])); memory, dress = a.dress(q['body']); c.paint(B.polygons(body, bones, dress, see), memory)
    return c


def check(tables):
    """Counts, and what is wrong: grounds, and battles whose ground or bodies are on no disc file that is here."""
    d = tables.disc; c = collections.Counter(); bad = []
    for n in sorted(d.folders[GROUNDS]):
        try: g = Ground(d, n)
        except (ValueError, struct.error, KeyError) as e: bad.append((n, repr(e))); continue
        c['grounds'] += 1; c['meshes'] += len(g.meshes); c['points'] += sum(len(q.points) for m in g.meshes for q in m.groups); c['faces'] += sum(len(q.faces) for m in g.meshes for q in m.groups)
    for n in tables.battles():
        c['battles'] += 1; k = ground_of(d, n); c['battles with their ground on this disc'] += k in d.folders[GROUNDS]
        if k is None: bad.append((n, 'no ground'))
        r = tables.battle(n); w = moves(d, n); c['orders'] += len(w.orders); c['steps'] += sum(len(q[1]) for q in w.orders); c['orders fit the attacks'] += len(w.orders) == len(r['attacks'])
        for m in r['monsters']: c['bodies found'] += m['body'] in d.folders[BODIES]; c['bodies elsewhere'] += m['body'] not in d.folders[BODIES]
    return dict(c), bad


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('battle', nargs='?', type=int); a.add_argument('--check', action='store_true'); a.add_argument('--grounds', action='store_true'); a.add_argument('--ground', type=int); a.add_argument('--moves', type=int)
    a.add_argument('--out'); a.add_argument('--group', type=int, default=0); a.add_argument('--turn', type=float, default=0); a.add_argument('--up', type=float, default=14); a.add_argument('--far', type=float, default=4500); a.add_argument('--empty', action='store_true'); a = a.parse_args(); t = Q.Tables(X.Disc(a.disc)); d = t.disc
    if a.check: print(*check(t)); return
    if a.grounds:
        used = collections.defaultdict(list)
        for n in d.folders[BATTLES]: used[ground_of(d, n)].append(n)
        for n in sorted(d.folders[GROUNDS]): g = Ground(d, n); print('%4d: %s; light %s, shadow %d; battles %s' % (n, ', '.join('%d points %d faces' % (sum(len(q.points) for q in m.groups), sum(len(q.faces) for q in m.groups)) for m in g.meshes), g.light, g.shadow, used.get(n, '-')))
        return
    if a.moves is not None:
        m = moves(d, a.moves); r = t.battle(a.moves)
        for i in range(len(m.orders)): print('%d %s: %s' % (i, r['attacks'][i]['name'] if i < len(r['attacks']) else '?', '; '.join(m.words(i))))
        return
    see = eye(a.turn, a.up, a.far)
    if a.ground is not None: g = Ground(d, a.ground); c = P.Canvas(640, 448); c.paint(g.polygons(see), g.memory)
    else: c = paint(t, a.battle, a.group, see, empty=a.empty)
    if a.out: F.png(a.out, c.w, c.h, c.rows())


if __name__ == '__main__': main()
