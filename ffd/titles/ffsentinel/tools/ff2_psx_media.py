#!/usr/bin/env python3
"""Pictures of Final Fantasy II on PlayStation (Origins, USA): maps, people, monsters, members, grounds, drawings and every other picture of the disc.

  python3 -B tools/ff2_psx_media.py DISC.chd --check
  python3 -B tools/ff2_psx_media.py DISC.chd --out DIR --all      # or --maps 1 117, --looks, --monsters, --members, --grounds, --drawings, --others

Everything is a TIM of the PlayStation library in archives PK02, and people are put together from PSP and PSE. Reads the owner's disc; pictures go
to DIR, which must stay outside Git. Places: data/ff2_psx.json; evidence: docs/games/ff2-psx.md. Standard library only."""
import argparse, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff2_psx
from ff1_psx_media import Picture, drawn, indices
from ff2_psx import BOOK, members
from tim import Tim

PICTURES = BOOK['pictures']; FOURTH = ('Minwu', 'Josef', 'Gordon', 'Leila', 'Ricard', 'Leon')


def colours(t, wide=16):
    """Tables of ``wide`` colours that lie in a picture of 16 bits."""
    v = struct.unpack('<%dH' % (len(t.data) // 2), t.data); return [[bytes(Tim.rgba(c)) for c in v[i:i + wide]] for i in range(0, len(v), wide)]


def painted(rows, table, x=0, y=0, w=None, h=None):
    """A Picture of the part ``x``, ``y``, ``w``, ``h`` of rows of numbers of colours."""
    w = len(rows[0]) - x if w is None else w; h = len(rows) - y if h is None else h
    return Picture(w, h, [bytearray(b''.join(table[v] for v in r[x:x + w])) for r in rows[y:y + h]])


def sprites(b):
    """[[(four x, four y, u, v, width, height, tone)] for each picture] of a PSP."""
    if b[:4] != b'PSP ': raise ValueError('no PSP')
    n = struct.unpack_from('<I', b, 28)[0]; p = 32 + 4 * n; out = []
    for _ in range(n):
        k = struct.unpack_from('<I', b, p)[0]; p += 4; g = []
        for _ in range(k): r = struct.unpack_from('<10h4B', b, p); p += 24; g.append((r[2:6], r[6:10], *r[10:14], r[0]))
        out.append(g)
    return out, p


def steps(b):
    """[[(time, picture)] for each course] of a PSE."""
    if b[:4] != b'PSE ': raise ValueError('no PSE')
    n = struct.unpack_from('<I', b, 12)[0]; out = []; ends = []
    for a in struct.unpack_from('<%dI' % n, b, 16): p = a; k = struct.unpack_from('<H', b, p)[0]; out.append([struct.unpack_from('<2H', b, p + 4 + 4 * i) for i in range(k)]); ends.append(p + 4 + 4 * k)
    return out, max(ends, default=16)


def tim(b):
    """A Tim whose blocks are as long as their width and height say: tables of colours as a picture tell half their length, others have none."""
    t = Tim.__new__(Tim); flags = struct.unpack_from('<I', b, 4)[0]; t.depth = flags & 7; t.colours = []; p = 8
    if flags & 8: _, _, _, w, h = struct.unpack_from('<I4H', b, p); t.colours = [struct.unpack_from('<%dH' % w, b, p + 12 + 2 * w * k) for k in range(h)]; p += 12 + 2 * w * h
    _, t.x, t.y, w, t.height = struct.unpack_from('<I4H', b, p); t.width = w * (4, 2, 1)[t.depth]; t.end = p + 12 + 2 * w * t.height; t.data = b[p + 12:t.end]
    if t.end > len(b): raise ValueError('a picture longer than its piece')
    return t


class Media(ff2_psx.Disc):
    def __init__(self, path): super().__init__(path); self._area = None

    def area(self, file):
        """What the pictures of an area of maps are: pages of squares as numbers of colours, tables for them, people and their tables, places and parts of the looks."""
        if self._area is None or self._area[0] != file:
            n = BOOK['maps']['pictures'] + 2 * (file - BOOK['maps']['first']); T = [tim(x) for x in members(self.file(n)) + members(self.file(n + 1))]; W = indices(T[0]); P = [[r[256 * k:256 * k + 256] for r in W] for k in range(T[0].width // 256)]
            if len(T) > 4 and T[4].width == 256: P += [indices(T[4])]
            m = members(self.file(file)); dots, P2 = indices(T[2]), m[2]; first = min((P2[5 + 4 * k] for k in range(len(P2) // 4 - 1) if P2[4 + 4 * k:8 + 4 * k] != b'\xff' * 4), default=0)
            if first >= len(dots): dots = [bytes(len(dots[0]))] * 128 + list(dots)                      # those of the world stand 128 lines lower than their picture says
            self._area = file, P, colours(T[1], 256), dots, colours(T[3]), P2, members(m[3]), T
        return self._area

    # ---- maps and people
    def map_image(self, m, which=0, people=False):
        """Map ``m`` with both layers; the world (map 0) five times under ``which``."""
        H = self.header(m, which); _, pages, tables, *_ = self.area(H['file']); w, h = H['width'], H['height']; to = Picture(16 * w, 16 * h); cut = {}
        for name in ('lower', 'upper'):
            rows = self.layer(m, name, which)[0]
            for y in range(h):
                for x in range(w):
                    v = rows[y][x]
                    if not v and name == 'upper' or v >> 8 >= len(pages): continue
                    if v not in cut: C = tables[min(1 if v >> 8 == 3 else H['colours'], len(tables) - 1)]; cut[v] = painted(pages[v >> 8], C, 16 * (v & 15), v & 240, 16, 16)
                    if name == 'lower':
                        for j, r in enumerate(cut[v].rows): to.rows[16 * y + j][64 * x:64 * x + 64] = r
                    else: to.paste(cut[v], 16 * x, 16 * y)
        if people:
            for p in self.people(m, which)[0]:
                got = self.figure(H['file'], p[0], p[7]) if p[0] is not None else None
                if got: to.paste(got[0], 16 * p[4] + got[1], 16 * p[5] + got[2])
        return to

    def looks(self, file):
        """[number of a look] that area ``file`` has pictures for."""
        P = self.area(file)[5]; return [k for k in range(len(P) // 4 - 1) if P[4 + 4 * k:8 + 4 * k] != b'\xff' * 4]

    def look(self, file, k):
        """(place of its pictures, number of its colours, [pictures as sprites], [courses of steps]) of look ``k``, None where the area has none."""
        P, X = self.area(file)[5:7]; u, v, table, _ = P[4 + 4 * k:8 + 4 * k]
        if u == v == table == 255: return None
        a, b = X[0][4 + 4 * k:6 + 4 * k]; return (u, v), table, sprites(X[a])[0], steps(X[b])[0]

    def figure(self, file, k, course=0, step=0):
        """(Picture, x, y from the corner of its square) of look ``k``."""
        got = self.look(file, k)
        if not got: return None
        (u0, v0), table, S, E = got; dots, C = self.area(file)[3:5]; E = [e for e in E if e] or [[(0, 0)]]; e = E[course % len(E)]; g = S[min(e[step % len(e)][1], len(S) - 1)]
        if not g: return None
        x0, y0 = min(min(s[0]) for s in g), min(min(s[1]) for s in g); to = Picture(max(max(s[0]) for s in g) - x0, max(max(s[1]) for s in g) - y0)
        for X, Y, u, v, w, h, _ in reversed(g):
            if u0 + u + w <= len(dots[0]) and v0 + v + h <= len(dots): to.paste(painted(dots, C[table], u0 + u, v0 + v, w, h), min(X) - x0, min(Y) - y0, X[0] > X[1])
        return to, x0, y0

    # ---- battle
    def monster(self, i): return drawn(tim(members(self.file(PICTURES['monsters'] + i))[0]))

    def ground(self, i): return drawn(tim(self.file(PICTURES['grounds'][0] + i)), solid=True)

    def member(self, who, kind=0, stone=False):
        """The sheet of member ``who`` (0 to 2, 3 to 8 by who is fourth) in battle: ``kind`` 0 as he is, 1 a toad, 2 small."""
        t, c = (tim(x) for x in members(self.file(PICTURES['battle'] + max(0, who - 3)))); n = min(who, 3); C = colours(c)[n + 4 * stone]; R = indices(t)
        return painted(R, C, *((0, 64 * n, 256, 64), (256, 24 * n, 256, 24), (256, 96 + 24 * n, 256, 24))[kind])

    def walker(self, who):
        """The sheet of member ``who`` on maps: 32 poses of 16 by 16."""
        t, c = (tim(x) for x in members(self.file(PICTURES['walkers'] + max(0, who - 3)))); n = min(who, 3); R = [bytes(v for b in t.data[t.width * y:t.width * (y + 1)] for v in (b & 15, b >> 4)) for y in range(32 * n, 32 * n + 32)]
        return painted(R, colours(c)[n])

    # ---- what the disc adds
    def drawing(self, i): return drawn(tim(members(self.file(PICTURES['drawings'][0] + i))[0]), solid=True)

    def tims(self, i):
        """[(path in the archive, Tim)] of all pictures in file ``i``."""
        out = []
        def look(b, path):
            if b[:4] == b'PK02': [look(x, path + (k,)) for k, x in enumerate(members(b))]
            elif b[:4] == b'\x10\0\0\0' and struct.unpack_from('<I', b, 4)[0] < 11: out.append((path, tim(b), len(b)))
        if i > 12: look(self.file(i), ())                                # overlay 11 has the number 10
        return out


def checks(d):
    out = []; n = good = files = 0
    for i in range(len(d.places)):
        T = d.tims(i); files += bool(T); n += len(T); good += sum(0 <= long - t.end < 4 for _, t, long in T)
    out.append(('pictures of %d files that fill their piece' % files, good, n)); M = BOOK['maps']; good = n = tables = looks = drawn = 0
    for f in range(M['first'], M['first'] + M['count']):
        K = d.looks(f); X = d.area(f)[6]; looks += len(K); drawn += sum(any(any(g[0].rgba()[3::4]) for c, e in enumerate(e for e in d.look(f, k)[3] if e) for q in range(len(e)) for g in [d.figure(f, k, c, q)] if g) for k in K); tables += sorted(d.area(f)[5][6 + 4 * k] for k in K) == list(range(len(K))) and len(K) <= len(d.area(f)[4])
        for x in X[1:]: n += 1; good += (sprites(x) if x[:4] == b'PSP ' else steps(x))[1] == len(x)
    out.append(('looks that draw something in their area', drawn, looks)); out.append(('areas whose looks have a table of colours each', tables, M['count'])); out.append(('sprites and steps of people read to their last byte', good, n)); good = n = 0
    for m, v in d.maps().items():
        for k in range(len(v)):
            H = d.header(m, k); p = len(d.area(H['file'])[1]); n += 1; good += all(x >> 8 < p for name in ('lower', 'upper') for r in d.layer(m, name, k)[0] for x in r) and H['colours'] < max(1, len(d.area(H['file'])[2]))
    out.append(('maps whose squares lie in the pictures of their area', good, n)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc'); p.add_argument('--check', action='store_true'); p.add_argument('--out'); p.add_argument('--maps', nargs='*', type=int); p.add_argument('--people', action='store_true', help='maps with the people on them')
    for n in ('all', 'looks', 'monsters', 'members', 'grounds', 'drawings', 'others'): p.add_argument('--' + n, action='store_true')
    a = p.parse_args(); d = Media(a.disc)
    if a.check:
        for what, x, y in checks(d): print('%-70s %d of %d' % (what, x, y))
    if not a.out: return
    def save(name, got): path = os.path.join(a.out, name + '.png'); os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(got.png())
    if a.maps is not None or a.all:
        for m in a.maps or sorted(d.maps()):
            for k in range(len(d.maps()[m])): save('maps/map%03d' % m + ('_%d' % k if k else ''), d.map_image(m, k, a.people))
    if a.looks or a.all:
        for f in range(BOOK['maps']['first'], BOOK['maps']['first'] + BOOK['maps']['count']):
            for k in d.looks(f):
                for c in range(len(d.look(f, k)[3])):
                    got = d.figure(f, k, c)
                    if got: save('looks/look%03d_area%d_%d' % (k, f, c), got[0])
    if a.monsters or a.all:
        for i in range(128): save('monsters/monster%03d' % i, d.monster(i))
    if a.members or a.all:
        for i in range(9):
            save('members/walks%d' % i, d.walker(i))
            for k in range(3): save('members/battle%d_%d' % (i, k), d.member(i, k))
    if a.grounds or a.all:
        for i in range(PICTURES['grounds'][1]): save('grounds/ground%02d' % i, d.ground(i))
    if a.drawings or a.all:
        for i in range(PICTURES['drawings'][1]): save('drawings/drawing%02d' % i, d.drawing(i))
    if a.others or a.all:
        for i in range(316, 715):
            if not PICTURES['drawings'][0] <= i < sum(PICTURES['drawings']):
                for path, t, _ in d.tims(i):
                    if t.height > 1 and (t.colours or t.depth == 2): save('others/%04d%s' % (i, ''.join('_%d' % k for k in path)), drawn(t))


if __name__ == '__main__': main()
