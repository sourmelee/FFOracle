#!/usr/bin/env python3
"""Pictures of Final Fantasy on PlayStation (Origins, USA): maps, people, monsters, members, grounds, drawings, films' pictures.

  python3 -B tools/ff1_psx_media.py DISC.chd --check
  python3 -B tools/ff1_psx_media.py DISC.chd --out DIR --all      # or --maps 58 60, --looks, --monsters, --members, --grounds, --drawings, --sheets

Everything is a TIM of the PlayStation library, most of it packed (ff1_psx.unpack). Reads the owner's disc; pictures go to DIR, which must stay
outside Git. Places: data/ff1_psx.json; evidence: docs/games/ff1-psx.md. Standard library only."""
import argparse, os, struct, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff1_psx
from ff1_psx import BOOK, OVERLAY, unpack
from tim import Tim

PICTURES = BOOK['pictures']


class Picture:
    """Rows of RGBA bytes."""
    def __init__(self, width, height, rows=None): self.width, self.height = width, height; self.rows = rows or [bytearray(4 * width) for _ in range(height)]

    def paste(self, other, x, y, mirrored=False):
        """Lays ``other`` over this one; what is clear there stays."""
        for j, row in enumerate(other.rows):
            if not 0 <= y + j < self.height: continue
            if mirrored: row = b''.join(bytes(row[4 * i:4 * i + 4]) for i in range(other.width - 1, -1, -1))
            to = self.rows[y + j]
            for i in range(max(0, -x), min(other.width, self.width - x)):
                if row[4 * i + 3]: to[4 * (x + i):4 * (x + i) + 4] = row[4 * i:4 * i + 4]

    def part(self, x, y, w, h): return Picture(w, h, [bytearray(r[4 * x:4 * (x + w)]) for r in self.rows[y:y + h]])

    def rgba(self): return b''.join(bytes(r) for r in self.rows)

    def png(self):
        part = lambda n, d: struct.pack('>I', len(d)) + n + d + struct.pack('>I', zlib.crc32(n + d))
        return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', self.width, self.height, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in self.rows), 6)) + part(b'IEND', b'')


def indices(t):
    """Rows of numbers of colours."""
    if t.depth == 1: return [t.data[t.width * y:t.width * (y + 1)] for y in range(t.height)]
    return [bytes(v for b in t.data[t.width // 2 * y:t.width // 2 * (y + 1)] for v in (b & 15, b >> 4)) for y in range(t.height)]


def drawn(t, table=0, solid=False):
    """The Picture of a TIM; ``solid``: colour 0 is black and not clear."""
    if t.depth == 2: return Picture(t.width, t.height, [bytearray(b''.join(bytes(Tim.rgba(v) if v or not solid else (0, 0, 0, 255)) for v in struct.unpack_from('<%dH' % t.width, t.data, 2 * t.width * y))) for y in range(t.height)])
    C = [bytes(Tim.rgba(c) if c or not solid else (0, 0, 0, 255)) for c in t.colours[table]]; C += [bytes(4)] * (256 - len(C)); return Picture(t.width, t.height, [bytearray(b''.join(C[v] for v in row)) for row in indices(t)])


def animation(b, p):
    """((id, version, flags), steps, groups, place behind it) of an ANM of the library: a step is (group, time, attribute, x, y); a sprite (u, v, x, y, colours,
    page and flags, width, height, turned, flags, scale across, scale down). A scale of F000 is minus one: mirrored."""
    i, version, flags, groups, steps = struct.unpack_from('<BBHHH', b, p); q = p + 8; S = [struct.unpack_from('<HBBhh', b, q + 8 * k) for k in range(steps)]; q += 8 * steps; G = []
    if i != 0x21: raise ValueError('no ANM at %X' % p)
    for _ in range(groups):
        n = struct.unpack_from('<I', b, q)[0]; q += 4; g = []
        if n > 400: raise ValueError('%d sprites at %X' % (n, q))
        for _ in range(n):
            u, v, x, y, colours, how = struct.unpack_from('<4B2H', b, q); q += 8; w = h = 8
            if not how >> 11: w, h = struct.unpack_from('<2H', b, q); q += 4
            g.append((u, v, x - 128, y - 128, colours, how, w, h, *struct.unpack_from('<4H', b, q))); q += 8
        G.append(g)
    return (i, version, flags), S, G, q


class Media(ff1_psx.Disc):
    def __init__(self, path): super().__init__(path); self._people = None; self._cut = {}

    def piece(self, name):
        """The packed picture that ``name`` ('START 38DDC') says."""
        p = self.at(name); return Tim(unpack(self.b, p)[0])

    # ---- maps
    def squares(self, m, lit=None):
        """{number of a square: Picture} of map ``m``; ``lit``: the lit side or the other, by itself the one that shows the rooms."""
        S = self.block(BOOK['maps']['file'], m); lit = self.header(m)[3] == 1 if lit is None else lit; world = m == 0; found = {v for r in self.layout(m)[2] for v in r}; out = {}
        T = [Tim(S[1]), None, Tim(S[3]), Tim(S[4])] if world else [Tim(x) for x in S[1:3] if lit] or [Tim(x) for x in S[3:5]]
        pages = {(0x94, 0): 0, (0x98, 1): 2, (0x9A, 1): 3} if world else {(0x94, 0): 0, (0x96, 1): 1}; P = {k: drawn(T[k], len(T[k].colours) - 1) for k in set(pages.values())}
        for v in sorted(found):
            s = Picture(16, 16)
            for upper in (0, 1):
                e = struct.unpack_from('<2H8B', S[0], 12 * (v + (512 if world else 256) * upper)); s.paste(P[pages[e[1], upper]].part(e[2], e[3], 16, 16), 0, 0)
            out[v] = s
        return out

    def map_image(self, m, lit=None):
        w, h, rows, _ = self.layout(m); S = self.squares(m, lit); return Picture(16 * w, 16 * h, [bytearray(b''.join(bytes(S[v].rows[y]) for v in row)) for row in rows for y in range(16)])

    def moving(self, m):
        """([number of an entry for each square, both layers, None for none], [four times (u, v) or None for the lower, for the upper layer], the picture they lie in)."""
        S = self.block(BOOK['maps']['file'], m); o = S[0]; p = self.layout(m)[3]
        if p == len(o): return [], [], None
        pair = lambda a, b: None if a == b == 0xFF else (a, b); E = [struct.unpack_from('<H16B', o, q) for q in range(p + 512, len(o), 18)]
        return [None if v == 0xFF else v for v in o[p:p + 512]], [([pair(e[1 + 4 * k], e[2 + 4 * k]) for k in range(4)], [pair(e[3 + 4 * k], e[4 + 4 * k]) for k in range(4)]) for e in E], self.tims(S[5])[-1]

    @staticmethod
    def tims(b):
        """The TIMs of a piece; tables of colours by themselves (id 11) are passed over."""
        p = 0; out = []
        while p + 8 <= len(b):
            if b[p] == 0x10: t = Tim(b, p); out.append(t); p = t.end
            elif b[p] in (0x11, 0x12): p += 8 + struct.unpack_from('<I', b, p + 8)[0]
            else: break
        return out

    # ---- people
    def look(self, k):
        """([[(Picture, x, y, mirrored)] for each step] for each way], how many tables of colours below) of look ``k``."""
        W = PICTURES['people']; p = self.at(W['looks']) + 8 * k; n, shift = struct.unpack_from('<2H', self.b, p + 4); first = self.link(p); ways = []
        for j in range(n):
            _, S, G, _ = animation(self.b, self.link(first + 4 * j)); ways.append([(G[g], time) for g, time, *_ in S])
        return ways, shift

    def sheet(self, colours):
        """Sixteen colours at the place ``colours`` of the picture memory; those of look 50 lie below the sheet's and come from elsewhere (open), so it gets the last."""
        if self._people is None: self._people = Tim(unpack(self.files.read(PICTURES['people']['file']))[0])
        if colours not in self._cut:
            x, y = 16 * (colours & 63), colours >> 6; row = self._people.colours[min(y - 232, len(self._people.colours) - 1)]; C = [bytes(Tim.rgba(c)) for c in row[x - 256:x - 240]]
            self._cut[colours] = C
        return self._cut[colours]

    def figure(self, k, way=0, step=0):
        """Picture of look ``k``: way 0 down, 1 up, 2 left and 3 right for most."""
        ways, shift = self.look(k); T = None
        if not ways: return Picture(8, 8)
        g, _ = ways[way % len(ways)][step % len(ways[way % len(ways)])]
        if not g: return Picture(8, 8)
        x0, y0 = min(s[2] - (s[6] if s[10] == 0xF000 else 0) for s in g), min(s[3] for s in g); c = Picture(max(s[2] + (0 if s[10] == 0xF000 else s[6]) for s in g) - x0, max(s[3] + s[7] for s in g) - y0)
        self.sheet(g[0][4]); T = indices(self._people) if not hasattr(self, '_dots') else self._dots; self._dots = T
        for u, v, x, y, colours, how, w, h, _, _, across, _ in reversed(g):
            C = self.sheet(colours + 64 * shift); left = 256 * ((how & 31) - 4) + u; one = Picture(w, h, [bytearray(b''.join(C[i] for i in T[v + j][left:left + w])) for j in range(h)])
            mirrored = across == 0xF000; c.paste(one, x - x0 - (w if mirrored else 0), y - y0, mirrored)
        return c

    # ---- battle
    def monster(self, i): return drawn(Tim(self.block(PICTURES['monsters'], i)[0]))

    def ground(self, i): return drawn(Tim(self.block(PICTURES['grounds'], i)[0]), solid=True)

    def member(self, c, pose):
        """Class ``c`` (6 to 11 the higher ones) in pose 0 to 10; 10 lies on the ground."""
        W = PICTURES['members']; p = self.link(self.at(W['places']) + 4 * c); return drawn(Tim(unpack(self.b, p)[0])).part(24 * (pose % 10), 24 * (pose // 10), 24, 24)

    # ---- what the disc adds
    def drawing(self, i): return drawn(Tim(self.block('FF1/ART_DAT.PAK', i)[0]), 0, True)

    def photo(self, i): return drawn(Tim(self.block('FF1/IMAGE.DAT', i)[0]), solid=True)

    def looks(self):
        """{look: map that shows it first} of everybody on the maps, and of the scripts that let somebody appear."""
        out = {}
        for m in range(BOOK['maps']['count']):
            for e in self.elements(m)[0]:
                if e[0] == 5: out.setdefault(e[4], m)
        for op, v, _ in self.walk(self.starts())[0].values():
            if op == 0x13: out.setdefault(v[0], None)
        return out


def checks(d):
    out = []; W = PICTURES['people']; at = set()
    for k in range(W['count']):
        p = d.at(W['looks']) + 8 * k; first = d.link(p); at |= {d.link(first + 4 * j) for j in range(struct.unpack_from('<H', d.b, p + 4)[0])}
    at = sorted(at); ends = {animation(d.b, p)[3] for p in at}; out.append(('animations of the people that end where the next one begins', sum(q in ends for q in at[1:]), len(at) - 1))
    for name, n in (('FF1/MS.PAK', 128), ('FF1/BG.PAK', 31), ('FF1/ART_DAT.PAK', 56), ('FF1/IMAGE.DAT', 16)): out.append(('pictures of %s that fill their piece' % name, sum(Tim(d.block(name, i)[0]).end == len(d.block(name, i)[0]) for i in range(n)), n))
    good = 0
    for m in range(118): S = d.block('FF1/MAP.DAT', m); good += all(Tim(x).end == len(x) for x in (S[1:2] + S[3:5] if m == 0 else S[1:5]))
    out.append(('maps whose pictures of squares fill their pieces', good, 118))
    good = 0
    for m in range(118):
        N, E, _t = d.moving(m); good += not N or max([v for v in N if v is not None] or [0]) < len(E)
    out.append(('maps whose moving squares have their entries', good, 118)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc'); p.add_argument('--check', action='store_true'); p.add_argument('--out')
    p.add_argument('--maps', nargs='*', type=int)
    for n in ('all', 'looks', 'monsters', 'members', 'grounds', 'drawings', 'sheets'): p.add_argument('--' + n, action='store_true')
    a = p.parse_args(); d = Media(a.disc)
    if a.check:
        for what, x, y in checks(d): print('%-70s %d of %d' % (what, x, y))
    if not a.out: return
    def save(name, got): path = os.path.join(a.out, name + '.png'); os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(got.png())
    if a.maps is not None or a.all:
        for m in a.maps or range(118): save('maps/map%03d' % m, d.map_image(m))
    if a.looks or a.all:
        for k in sorted(d.looks()):
            for way in range(len(d.look(k)[0])): save('looks/look%03d_%d' % (k, way), d.figure(k, way))
    if a.monsters or a.all:
        for i in range(128): save('monsters/monster%03d' % i, d.monster(i))
    if a.members or a.all:
        for c in range(12):
            for pose in range(11): save('members/class%02d_%02d' % (c, pose), d.member(c, pose))
    if a.grounds or a.all:
        for i in range(31): save('grounds/ground%02d' % i, d.ground(i))
    if a.drawings or a.all:
        for i in range(56): save('drawings/drawing%02d' % i, d.drawing(i))
        for i in range(16): save('photos/photo%02d' % i, d.photo(i))
    if a.sheets or a.all:
        for name in PICTURES['sheets']: t = d.piece(name); [save('sheets/%s_%d' % (name.replace(' ', '_'), k), drawn(t, k)) for k in range(len(t.colours) or 1)]


if __name__ == '__main__': main()
