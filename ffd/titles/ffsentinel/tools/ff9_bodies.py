#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: bodies (kind 02h), their motions (03h) and their pictures, drawn.

  python3 -B tools/ff9_bodies.py DISC --check                      every body and every motion of the disc, read to the last byte
  python3 -B tools/ff9_bodies.py DISC --list 10/8                  the bodies, motions and pictures of an archive (fields are 4/number, figures 10/number, battle 7/ and 8/number)
  python3 -B tools/ff9_bodies.py DISC 10/8 --out /tmp/x.png [--body 8] [--motion 148] [--frame 0] [--turn 30] [--size 320]     a body in a frame of a motion, seen from the front and turned by some degrees

A body is a tree of bones, each as long as its number says and hanging at the end of the one before; the points of a part belong to one bone each. A motion gives three angles for each bone
and frame. Pictures of the game do not go into the repository. Evidence: docs/games/ff9-psx-bodies.md.
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import psx_3d as P

BODY, MOTION, DOTS, LOOKS = 0x02, 0x03, 0x04, 0x12
u = struct.unpack_from
SIZES = 24, 20, 32, 24, 24, 20, 16, 12                                                                 # a face's bytes: flat with a picture (4, 3 corners), shaded with one, shaded, flat
DRAWN = 40, 32, 52, 40, 36, 28, 24, 20                                                                 # what it takes when it is drawn

Face = collections.namedtuple('Face', 'corners uv colour picture marks')                               # marks: 1 half through, 2 seen from both sides, bits 5 and 6 the way
Part = collections.namedtuple('Part', 'depth points owner faces')                                       # owner: the bone of each point
Look = collections.namedtuple('Look', 'body motion eyes pictures')                                      # pictures: [(page, colours, u, v, mark, x, y, first)]


class Body:
    """`bones` [(parent, length)], `parts` [Part], `height`, `radius` and a third number."""
    def __init__(self, b):
        zero, bones, parts, size, self.a, self.b, self.c, first, second = u('<HBB4HII', b)
        if zero or first != 20 or second != 20 + 4 * bones: raise ValueError('no body')
        self.bones = [(b[23 + 4 * i], u('<h', b, 20 + 4 * i)[0]) for i in range(bones)]; self.parts = []; at = second + 40 * parts; total = 0
        for i in range(parts):
            v = u('<9HxbH', b, second + 40 * i)[:9]; depth = u('<b', b, second + 40 * i + 19)[0]; count = v[1:]; owners, points, faces, places, colours = u('<5I', b, second + 40 * i + 20)
            if v[0] != sum(p * q for p, q in zip(count, DRAWN)): raise ValueError('part %d says %d bytes are drawn' % (i, v[0]))
            if any(count[2:]): raise ValueError('part %d has shaded faces' % i)
            total += v[0]; many = u('<%dH' % bones, b, owners); end = owners + 2 * bones; owner = [k for k, n in enumerate(many) for _ in range(n)]
            if owners != at or points != end + (-end & 3) or faces != points + 8 * len(owner): raise ValueError('the pieces of part %d do not follow one another' % i)
            spots = [u('<4h', b, points + 8 * k) for k in range(len(owner))]; out = []; at = faces; top = -1
            for _ in range(count[0]): c, t = u('<4H', b, at), u('<4H', b, at + 8); out.append((c, t, tuple(b[at + 16:at + 19]), b[at + 19], b[at + 21])); at += 24
            for _ in range(count[1]): c, t = u('<3H', b, at), u('<3H', b, at + 12); out.append((c, t, tuple(b[at + 8:at + 11]), b[at + 6], b[at + 18])); at += 20
            top = max([-1] + [k for f in out for k in f[1]])
            if places != at or colours < places + 2 * (top + 1) or any(k >= len(spots) for f in out for k in f[0]): raise ValueError('the faces of part %d' % i)
            self.parts.append(Part(depth, [s[:3] for s in spots], owner, [Face(c, [(b[places + 2 * k], b[places + 2 * k + 1]) for k in t], colour, picture, marks) for c, t, colour, picture, marks in out])); at = colours
        if at != len(b) or total & 0xFFFF != size: raise ValueError('%d bytes of a body are left' % (len(b) - at))

    def pose(self, motion=None, frame=0, turn=(0, 0, 0), at=(0, 0, 0)):
        """The bones as (matrix, place) in a frame, standing at a place and turned by three angles of 4096 to the circle."""
        where, angles = motion.frame(frame, len(self.bones)) if motion else ((0, 0, 0), [(0, 0, 0)] * len(self.bones)); base = matrix(*turn), at; out = []
        for (parent, length), a, k in zip(self.bones, angles, range(len(self.bones))): out.append(P.joined(out[parent], (matrix(*a), (0, 0, length))) if k else P.joined(base, (matrix(*a), where)))
        return out

    def points(self, bones): return [[P.placed(bones[o], p) for p, o in zip(part.points, part.owner)] for part in self.parts]


def matrix(x, y, z):
    """First round x, then y, then z (80031284 of the main program)."""
    k = math.pi / 2048; sx, cx, sy, cy, sz, cz = math.sin(x * k), math.cos(x * k), math.sin(y * k), math.cos(y * k), math.sin(z * k), math.cos(z * k)
    return (cy * cz, sy * cz * sx - sz * cx, sz * sx + sy * cz * cx, cy * sz, cz * cx + sy * sz * sx, sy * sz * cx - cz * sx, -sy, cy * sx, cy * cx)


class Motion:
    """`frames`: how many. `frame(k, bones)` gives (place of the first bone, three angles of 4096 for every bone)."""
    def __init__(self, b): self.b = b; self.zero, self.frames, *self.axes, self.fixed, self.high, self.low = u('<5HHII', b); self.first = u('<3h', b, 4)

    def frame(self, k, bones):
        b = self.b; where = tuple(self.first[i] if self.fixed >> i & 1 else u('<h', b, self.axes[i] + 2 * k)[0] for i in range(3)); out = []
        for i in range(bones):
            v = u('<4H', b, self.high + 8 * i); a = [(v[j] if v[3] >> j & 1 else b[v[j] + k]) << 4 & 0xFF0 for j in range(3)]
            if self.low:
                w = u('<4H', b, self.low + 8 * i)
                for j in range(3): a[j] |= (w[j] if w[3] >> j & 1 else b[w[j] + (k >> 1)] >> 4 * (k & 1)) & 15
            out.append(tuple(a))
        return where, out

    def left(self, bones):
        """How many bytes of the motion nothing of a body with so many bones reads, and whether they are zero."""
        b = self.b; seen = bytearray(len(b)); seen[:20] = b'\1' * 20
        for i in range(3):
            if not self.fixed >> i & 1: seen[self.axes[i]:self.axes[i] + 2 * self.frames] = b'\1' * (2 * self.frames)
        for place, many in (self.high, self.frames), (self.low, self.frames + 1 >> 1):
            if not place: continue
            if place + 8 * bones > len(b): raise ValueError('%d bones are too many' % bones)
            seen[place:place + 8 * bones] = b'\1' * (8 * bones)
            for i in range(bones):
                v = u('<4H', b, place + 8 * i)
                for j in range(3):
                    if not v[3] >> j & 1:
                        if v[j] + many > len(b): raise ValueError('an angle behind the end')
                        seen[v[j]:v[j] + many] = b'\1' * many
        rest = [i for i, s in enumerate(seen) if not s]; return len(rest), not any(b[i] for i in rest)

    def bones(self):
        """The numbers of bones the motion can be for: all of it is read but fewer than 16 bytes, which are zero."""
        out = []
        for k in range(1, 85):
            try: left, zero = self.left(k)
            except (ValueError, struct.error, IndexError): continue
            if zero and left < 16: out.append(k)
        return out


def looks(b):
    """The list of kind 12h: what bodies there are, the motion each begins with (None: none), what kind 19h belongs to it, and where its pictures go."""
    if b[0] != 0xDC: raise ValueError('no list of bodies')
    out = []
    for i in range(b[1]):
        at = 4 + 12 * i; body, motion, word, eyes, zero = u('<HHIHH', b, at); n = word >> 24; p = at + (word & 0xFFFFFF)
        out.append(Look(body, None if motion == 0xFFFF else motion, None if eyes == 0xFFFF else eyes, [u('<HH', b, p + 4 * k) + u('<HH', b, p + 4 * n + 4 * k) + u('<4H', b, p + 8 * n + 8 * k) for k in range(n)]))
    return out


class Archive:
    """What an archive holds of figures: `bodies`, `motions`, `pictures` (kind 04h in their order), `looks`."""
    def __init__(self, disc, folder, number):
        self.place = folder, number; self.bodies = {}; self.motions = {}; self.pictures = []; self.looks = []; self.names = []
        for path, n, b in X.kinds(disc.archive(folder, number)):
            if path[-1] == BODY: self.bodies[n] = b
            elif path[-1] == MOTION: self.motions[n] = b
            elif path[-1] == DOTS: self.pictures.append(b); self.names.append(n)
            elif path[-1] == LOOKS: self.looks += looks(b)

    def look(self, body): return next((k for k in self.looks if k.body == body), None)

    def dress(self, body):
        """(memory, [(page, colours, u, v) of every picture number]): the pictures of a field stand where its list says; those of a figure's own file are put into pages of their own."""
        m = P.Memory(); look = self.look(body)
        if look and any(p[0] for p in look.pictures): [put(m, b) for b in self.pictures if len(b) >= 20 and u('<I', b)[0] == 16]; return m, [p[:4] for p in look.pictures]
        out = []
        for i, b in enumerate(self.pictures):
            v = (look.pictures[i][4] - 2 & 7) * 32 & 127 if look and i < len(look.pictures) and not look.pictures[i][4] & 1 else 0
            put(m, b, (64 * (i & 15), 256 * (i >> 4), 768, 480 + i)); out.append((0x80 | i >> 4 << 4 | i & 15, 480 + i << 6 | 48, 0, -v))
        return m, out


def put(memory, b, move=None):
    """Put a picture in the console's form into the memory; `move`: (x, y, x of the colours, y of the colours) instead of its own places."""
    head, form = u('<II', b); at = 8
    if head != 16: raise ValueError('no picture')
    if form & 8:
        size, x, y, w, h = u('<I4H', b, at)
        if move: x, y = move[2:]
        memory.put(x, y, w, h, b, at + 12); at += size
    size, x, y, w, h = u('<I4H', b, at)
    if move: x, y = move[:2]
    if w and h: memory.put(x, y, w, h, b, at + 12)


def tim(b, row=0):
    """A picture in the console's form by itself, with one of its rows of colours: (width, height, r g b a)."""
    head, form = u('<II', b); at = 8; colours = None; deep = form & 7
    if head != 16 or deep > 2: raise ValueError('no picture')
    if form & 8: size, _x, _y, w, h = u('<I4H', b, at); colours = u('<%dH' % (w * h), b, at + 12)[w * min(row, h - 1):]; at += size
    _size, _x, _y, w, h = u('<I4H', b, at); at += 12; out = bytearray(); wide = w * (4, 2, 1)[deep]; h = min(h, (len(b) - at) // (2 * w))      # one picture of folder 1 says more rows than it has
    for y in range(h):
        line = b[at + 2 * w * y:at + 2 * w * (y + 1)]
        for q in ([v for c in line for v in (c & 15, c >> 4)] if deep == 0 else line if deep == 1 else u('<%dH' % w, line)):
            c = q if deep == 2 else colours[q] if colours else q * 0x0421; out += bytes((*P.rgb(c), 255)) if c else bytes(4)
    return wide, h, bytes(out)


def polygons(body, bones, dress, project):
    """Every face as a polygon of `psx_3d` with its corners through `project` ((x, y, z) -> (x, y, depth) or None)."""
    out = []
    for part, points in zip(body.parts, body.points(bones)):
        seen = [project(p) for p in points]
        for f in part.faces:
            at = [seen[k] for k in f.corners]
            if None in at: continue
            page, colours, du, dv = dress[f.picture] if f.picture < len(dress) else (0, 0, 0, 0)
            if not f.marks & 2 and (at[1][0] - at[0][0]) * (at[2][1] - at[0][1]) - (at[1][1] - at[0][1]) * (at[2][0] - at[0][0]) <= 0: continue
            out.append(P.Polygon(at, [f.colour] * len(at), [(a + du & 255, b + dv & 255) for a, b in f.uv], page, colours, f.marks >> 5 & 3 if f.marks & 1 else None))
    return out


def paint(archive, number, motion=None, frame=0, turn=30, size=320, back=(58, 62, 74, 255)):
    """A body, turned by some degrees about the upright axis: a `psx_3d.Canvas`."""
    body = Body(archive.bodies[number]); move = Motion(archive.motions[motion]) if motion is not None else None
    bones = body.pose(move, frame, (0, round(turn * 4096 / 360), 0) if move else (2048, round(turn * 4096 / 360), 0)); every = [p for q in body.points(bones) for p in q]; k, x, y = P.fit(every, size, size); memory, dress = archive.dress(number)
    c = P.Canvas(size, size, back); c.paint(polygons(body, bones, dress, lambda p: (k * p[0] + x, k * p[1] + y, p[2])), memory); return c


def check(disc, folders=range(13)):
    """Every body and motion of a disc: counts, and what is wrong. A field also holds motions for bodies that stand elsewhere."""
    c = collections.Counter(); bad = []; seen = set()
    for folder in folders:
        for number in disc.folders[folder]:
            b = disc.read(folder, number)
            if b[:1] != b'\xDB': continue
            a = Archive(disc, folder, number); bones = set()
            for n, t in a.bodies.items():
                try: body = Body(t); bones.add(len(body.bones))
                except (ValueError, struct.error, IndexError) as e: bad.append((folder, number, n, str(e))); continue
                if (n, hash(t)) in seen: continue
                seen.add((n, hash(t))); c['bodies'] += 1; c['bones'] += len(body.bones); c['parts'] += len(body.parts); c['points'] += sum(len(p.points) for p in body.parts); c['faces'] += sum(len(p.faces) for p in body.parts)
                if any(p >= k for k, (p, _l) in enumerate(body.bones) if k): bad.append((folder, number, n, 'a bone before its parent'))
            for n, t in a.motions.items():
                if (n, hash(t)) in seen: continue
                seen.add((n, hash(t))); m = Motion(t); fits = m.bones(); c['motions'] += 1; c['frames'] += m.frames; c['motions for a body of the same archive'] += bool(bones & set(fits))
                if not fits: bad.append((folder, number, n, 'a motion for no number of bones'))
    return c, bad


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('path', nargs='?'); a.add_argument('--check', action='store_true'); a.add_argument('--list')
    a.add_argument('--out'); a.add_argument('--body', type=int); a.add_argument('--motion', type=int); a.add_argument('--frame', type=int, default=0); a.add_argument('--turn', type=float, default=30); a.add_argument('--size', type=int, default=320); a = a.parse_args(); d = X.Disc(a.disc)
    if a.check: c, bad = check(d); print(dict(c)); print(len(bad), 'wrong', bad[:12]); return
    if a.list:
        r = Archive(d, *map(int, a.list.split('/')))
        for n, b in r.bodies.items(): q = Body(b); print('body %5d: %2d bones, %d parts, %4d points, %4d faces; %d, %d, %d; %s' % (n, len(q.bones), len(q.parts), sum(len(p.points) for p in q.parts), sum(len(p.faces) for p in q.parts), q.a, q.b, q.c, r.look(n)))
        print('motions', {n: Motion(b).frames for n, b in r.motions.items()}); print('pictures', r.names); return
    r = Archive(d, *map(int, a.path.split('/'))); n = a.body if a.body is not None else next(iter(r.bodies)); m = a.motion
    if m is None: k = r.look(n); m = k.motion if k else next(iter(r.motions), None)
    c = paint(r, n, m if m in r.motions else None, a.frame, a.turn, a.size)
    import ff9_field
    if a.out: ff9_field.png(a.out, c.w, c.h, c.rows())


if __name__ == '__main__': main()
