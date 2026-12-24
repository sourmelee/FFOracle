#!/usr/bin/env python3
"""Final Fantasy for WonderSwan Color: maps, the world, people, monsters, members and grounds of battles as PNG.

  python3 -B tools/ff1_wsc_media.py ROM.wsc --check
  python3 -B tools/ff1_wsc_media.py ROM.wsc --out local/ff1_wsc --all     # or --maps --world --people --monsters --members --grounds

Pictures belong to the game: write them to local/ only, never to Git. Data: tools/ff1_wsc.py; page: docs/games/ff1-wsc.md. Standard library only."""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff1_wsc import BOOK, Rom, at, unpack
from ff4_wsc_media import Picture, colours

BACK = [int('%s' % format(v, '04b')[::-1], 2) for v in range(16)]                       # the four bits of a dot turned round


def planes(d):
    """Tiles of 32 bytes: four bytes a row, one for each bit of the colour."""
    out = []
    for i in range(0, len(d) - 31, 32):
        t = bytearray(64)
        for y in range(8):
            a, b, c, e = d[i + 4 * y:i + 4 * y + 4]
            for x in range(8): s = 7 - x; t[8 * y + x] = (a >> s & 1) | (b >> s & 1) << 1 | (c >> s & 1) << 2 | (e >> s & 1) << 3
        out.append(bytes(t))
    return out


def dots(d):
    """The same from two dots a byte, whose four bits stand the other way round (7000:43F4)."""
    out = []
    for i in range(0, len(d) - 31, 32): t = bytearray(64); t[::2] = bytes(BACK[v >> 4] for v in d[i:i + 32]); t[1::2] = bytes(BACK[v & 15] for v in d[i:i + 32]); out.append(bytes(t))
    return out


def zeros(d):
    """(bytes, how many were read): u16 length, then bytes, 0 followed by how many zeros: 7000:43A2."""
    n = d[0] | d[1] << 8; q = 2; out = bytearray()
    while len(out) < n:
        if d[q]: out.append(d[q]); q += 1
        else: out += bytes(d[q + 1]); q += 2
    return bytes(out), q


class Media(Rom):
    def picture_set(self, i):
        """(tiles by number, squares: 8 bytes each and layer, bytes a layer, packed 'colours') of set ``i`` for the dark side; see ``lit``."""
        S = self.__dict__.setdefault('_sets', {})
        if i not in S:
            p = at(BOOK['maps']['sets']) + 12 * i; v = [self.u(p + 2 * k) for k in range(6)]; bank = (v[5] & 0x3F) << 16; z, _ = zeros(unpack(self.b, bank + v[0])[0]); T = dots(z)
            sides = [planes(unpack(self.b, bank + v[k])[0]) if v[k] != 0xFFFF else None for k in (1, 2)]; layer = 0x1000 if i == 0 else 0x800
            S[i] = T, sides, self.b[bank + v[3]:bank + v[3] + 2 * layer], layer, unpack(self.b, bank + v[4])[0]
        return S[i]

    def grounds_of(self, m):
        """What each square of the pictures of map ``m`` does: u16 by number."""
        d = self.picture_set(self.header(m)[1])[4][0x2400:]; return [d[i] | d[i + 1] << 8 for i in range(0, len(d) - 1, 2)]

    def squares(self, m):
        """(width, height, rows of numbers): the world with its upper bits."""
        w, h, rows, _ = self.layout(m)
        if m: return w, h, [list(r) for r in rows]
        g = at(BOOK['maps']['high_bits']); return w, h, [[v | (self.b[g + (w * y + x >> 2)] >> 2 * (w * y + x & 3) & 3) << 8 for x, v in enumerate(r)] for y, r in enumerate(rows)]

    def map_image(self, m, lit=False):
        """(Picture, colours) of map ``m``; ``lit``: the side of the rooms."""
        T, sides, S, layer, extra = self.picture_set(self.header(m)[1]); w, h, rows = self.squares(m); c = Picture(16 * w, 16 * h); side = sides[0 if lit else 1]; Q = {}
        def tile(n): return T[n - 256] if 256 <= n < (768 if side else 1024) and n - 256 < len(T) else side[n - 768] if side and 768 <= n < 1024 else None
        for y, row in enumerate(rows):
            for x, s in enumerate(row):
                if s not in Q:
                    q = Picture(16, 16)
                    for base in (0, layer):
                        for k in range(4):
                            v = S[base + 8 * s + 2 * k] | S[base + 8 * s + 2 * k + 1] << 8; t = tile((v & 0x1FF) | (v >> 13 & 1) << 9)
                            if t: q.tile(t, 8 * (k & 1), 8 * (k >> 1), 16 * (v >> 9 & 15), v >> 14 & 1, v >> 15 & 1)
                    Q[s] = q.rows
                for k, line in enumerate(Q[s]): c.rows[16 * y + k][16 * x:16 * x + 16] = line
        a = 0x2200 if lit else 0x2000; return c, colours(extra[a:a + 0x200])

    # ---- people
    def look(self, k):
        """(tiles, [way][step] -> [(tile, x, y, across, down)]) of look ``k``; 60 to 6B the members, 0 for none."""
        W = BOOK['pictures']['people']; a, b, c = map(at, W['tiles']); p = a + 4 * k if k < 0x50 else b + 4 * (k - 0x50) if k < 0x60 else c + 4 * (k - 0x60) if k < 0x68 else c + 4 * (k - 0x62)
        first = ((self.u(p + 2) & 0x3F) << 16) + self.u(p); q = self.u(at(W['poses']) + 2 * min(k, 0x60)); D = 0x1F0000; parts = self.u(at(W['parts']) + 2 * k); ways = []
        for way in range(min(4, self.u(D + q) - q >> 1)):                               # the first pose follows the list of ways: some look one way only
            z = D + self.u(D + q + 2 * way); n = self.b[z]; steps = []
            for s in range(n):
                g = D + self.u(D + parts + 2 * self.b[z + 2 + 2 * s]); one = []
                for i in range(self.u(g)): v, xy = self.u(g + 2 + 4 * i), self.u(g + 4 + 4 * i); one.append((v & 0x1FF, (xy >> 8 ^ 128) - 128, (xy & 255 ^ 128) - 128, v >> 14 & 1, v >> 15 & 1))
                steps.append(one)
            ways.append(steps)
        most = max([t[0] for w in ways for s in w for t in s] or [0]); return planes(self.b[first:first + 32 * (most + 1)]), ways

    def colours_of(self, m):
        """({look: number of a palette}, six numbers) that map ``m`` loads for its people: 7000:4ACC, 4B3F."""
        p = 0x1F0000 + self.u(at(BOOK['pictures']['people']['colours_by_map']) + 2 * m); six = list(self.b[p:p + 6]); p += 6; out = {}
        while self.b[p] != 0xFF: v = self.b[p + 1]; out[self.b[p]] = six[v - 1] if 1 <= v <= 6 else 0xFF; p += 2
        return out, six

    def figure(self, k, way=0, step=0):
        T, W = self.look(k); one = W[way][step % max(1, len(W[way]))] if W[way] else []
        if not one: return Picture(8, 8)
        x0, y0 = min(t[1] for t in one), min(t[2] for t in one); c = Picture(max(t[1] for t in one) - x0 + 8, max(t[2] for t in one) - y0 + 8)
        for n, x, y, a, d in reversed(one): c.tile(T[n], x - x0, y - y0, 0, a, d)
        return c

    def person_colours(self, n): p = at(BOOK['pictures']['people']['colours']) + 32 * n; return colours(self.b[p:p + 32])

    # ---- battle
    def monster(self, i):
        """(Picture, colours) of monster ``i``."""
        G = BOOK['pictures']['monsters']; size, k, n = self.b[at(G['rows']) + 3 * i:][:3]; first, w, h = G['sizes'][size]; p = at(first) + 32 * w * h * k; T = planes(self.b[p:p + 32 * w * h])
        pal = 0x1A0000 + self.u(at(G['colours']) + 2 * i); spread = 0x1A0000 + self.u(at(G['spread']) + 2 * i); c = Picture(8 * w, 8 * h)
        for j, t in enumerate(T): c.tile(t, 8 * (j % w), 8 * (j // w), 16 * self.b[spread + j])
        return c, colours(self.b[pal:pal + 32 * n])

    def member(self, c, pose):
        """(Picture, colours) of class ``c`` (8 more for the higher one) in pose 0 to 12."""
        G = BOOK['pictures']['members']; p = at(G['rows']) + 4 * c; a = (G['bank'] << 16) + self.u(p); w, h = self.b[a], self.b[a + 1]; a += 4 + 32 * w * h * (G['poses'] * self.b[p + 2] + pose); T = planes(self.b[a:a + 32 * w * h]); q = Picture(8 * w, 8 * h)
        for j, t in enumerate(T): q.tile(t, 8 * (j % w), 8 * (j // w))
        a = at(G['colours']) + 32 * c; return q, colours(self.b[a:a + 32])

    def ground(self, i, which=0):
        """(Picture, colours) of ground ``i`` of a battle; five that move have a second picture."""
        p = at(BOOK['pictures']['grounds']['rows']) + 8 * i; t, s, pal, bank = (self.u(p + 2 * k) for k in range(4)); bank = (bank & 0x3F) << 16; T = planes(unpack(self.b, bank + t)[0]); a = bank + s; w, h = self.b[a], self.b[a + 1]; which = min(which, self.b[a + 2] - 1); c = Picture(8 * w, 8 * h)
        for j in range(w * h):
            v = self.u(a + 4 + 2 * (j + w * h * which)); n = v & 0x1FF                                    # tiles past the end are the empty part below
            if n < len(T): c.tile(T[n], 8 * (j % w), 8 * (j // w), 16 * (v >> 9 & 15), v >> 14 & 1, v >> 15 & 1)
        return c, colours(self.b[bank + pal:bank + pal + 0x80])

    def looks(self):
        """{look: map that shows it first} of everybody on the maps, and of the scripts that let somebody appear (command 13)."""
        out = {}
        for m in range(BOOK['maps']['count']):
            for e in self.elements(m)[0]:
                if e[0] == 5: out.setdefault(e[4], m)
        for op, v, _ in self.walk(self.starts())[0].values():
            if op == 0x13: out.setdefault(v[0], None)
        return out


def checks(r):
    out = []; good = n = 0
    for i in list(range(46)) + [48]:
        p = at(BOOK['maps']['sets']) + 12 * i; v = [r.u(p + 2 * k) for k in range(6)]; bank = (v[5] & 0x3F) << 16; d, q = unpack(r.b, bank + v[0]); z, used = zeros(d); n += 1
        first = min(bank + v[k] for k in (1, 2, 3) if v[k] != 0xFFFF); layer = 0x1000 if i == 0 else 0x800
        good += used + 1 == len(d) and d[used] == 0xFF and len(z) % 32 == 0 and q == first and bank + v[3] + 2 * layer == bank + v[4]
    out.append(('sets of pictures: tiles used up, squares right behind them, colours behind those', good, n))
    good = n = 0
    for m in range(BOOK['maps']['count']):
        if r.layout(m) and r.header(m)[1] not in (46, 47):
            T, sides, S, layer, extra = r.picture_set(r.header(m)[1]); n += 1; good += max(max(q) for q in r.squares(m)[2]) < layer // 8 and len(extra) in (0x2600, 0x2800)
    out.append(('maps whose squares all have a picture', good, n))
    L = r.looks(); good = 0
    for k in L:
        try: good += len(r.look(k)[1]) and all(len(w) for w in r.look(k)[1]) and r.figure(k).w >= 8
        except (IndexError, ValueError): pass
    out.append(('looks of people with poses for each way they have', good, len(L)))
    G = BOOK['pictures']['monsters']; out.append(('monsters with a size, a picture and palettes for every tile', sum(max(v for q in r.monster(i)[0].rows for v in q) < 16 * r.b[at(G['rows']) + 3 * i + 2] for i in range(128)), 128))
    g = BOOK['pictures']['grounds']; rows = [tuple(r.u(at(g['rows']) + 8 * i + 2 * k) for k in range(4)) for i in range(g['count'])]
    out.append(('grounds: tiles end at the screen, the screen at the colours', sum(unpack(r.b, ((d & 63) << 16) + a)[1] == ((d & 63) << 16) + b and b + 4 + 960 * r.b[((d & 63) << 16) + b + 2] == c for a, b, c, d in rows), len(rows)))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--out')
    for k in ('all', 'maps', 'world', 'people', 'monsters', 'members', 'grounds'): a.add_argument('--' + k, action='store_true')
    a = a.parse_args(); r = Media(a.rom)
    if a.check:
        ok = True
        for what, x, y in checks(r): print('%-82s %d of %d' % (what, x, y)); ok &= x == y
        return 0 if ok else 1
    if not a.out: return 0
    def save(name, got): p = os.path.join(a.out, name + '.png'); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(got[0].png(got[1]))
    if a.maps or a.all:
        for m in range(1, 122):
            if r.layout(m) and r.header(m)[1] not in (46, 47):
                save('maps/%03d' % m, r.map_image(m))
                if r.header(m)[3] == 1: save('maps/%03d_rooms' % m, r.map_image(m, True))
    if a.world or a.all: save('world', r.map_image(0))
    if a.people or a.all:
        for k, m in r.looks().items():
            if k == 0xFF: continue
            pal = r.colours_of(m)[0].get(k, 0xFF) if m else 0xFF; pal = r.person_colours(pal if pal != 0xFF else 0)
            for way in range(len(r.look(k)[1])):
                for s in range(len(r.look(k)[1][way])): save('people/%02X_%d%d' % (k, way, s), (r.figure(k, way, s), pal))
    if a.monsters or a.all:
        for i in range(128): save('monsters/%03d' % i, r.monster(i))
    if a.members or a.all:
        for c in BOOK['pictures']['members']['classes']:
            for q in range(13): save('members/%02d_%02d' % (c, q), r.member(c, q))
    if a.grounds or a.all:
        for g in range(BOOK['pictures']['grounds']['count']): save('grounds/%02d' % g, r.ground(g))
    return 0


if __name__ == '__main__': sys.exit(main())
