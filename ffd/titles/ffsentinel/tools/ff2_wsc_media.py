#!/usr/bin/env python3
"""Final Fantasy II for WonderSwan Color: maps, the world, people, monsters, members and grounds of battles as PNG.

  python3 -B tools/ff2_wsc_media.py ROM.wsc --check
  python3 -B tools/ff2_wsc_media.py ROM.wsc --out local/ff2_wsc --all     # or --maps --world --people --monsters --members --grounds

Pictures belong to the game: write them to local/ only, never to Git. Data: tools/ff2_wsc.py; page: docs/games/ff2-wsc.md. Standard library only."""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff2_wsc import BOOK, Rom, at
from ff4_wsc_media import Picture, colours, tiles


class Bits:
    def __init__(self, b, p): self.b, self.p, self.left = b, p, 8

    def take(self, k):
        v = 0
        while k:
            t = min(k, self.left); v = v << t | self.b[self.p] >> self.left - t & (1 << t) - 1; self.left -= t; k -= t
            if not self.left: self.left = 8; self.p += 1
        return v

    def end(self): return self.p + (self.left < 8)


def unpack(b, p):
    """(bytes, the place behind them) of a packed record: u16 method, u16 size (A000:7AC0). 3 and 5 copy from a ring of 256 half bytes or bytes
    that is filled from 1 on: a bit 1 and the value, or 0, eight bits of place, three of length less three. 7 and 9 are runs of bytes or words
    led by a half byte: below 8 so many less one as they are, from 8 on the low three bits and two times the same; a run of words rises by one."""
    how, size = b[p] | b[p + 1] << 8, b[p + 2] | b[p + 3] << 8; s = Bits(b, p + 4); out = bytearray()
    if how in (3, 5):
        ring = bytearray(256); i = 1; wide = 4 if how == 3 else 8; need = 2 * size if how == 3 else size
        while len(out) < need:
            if s.take(1): v = s.take(wide); out.append(v); ring[i] = v; i = i + 1 & 255; continue
            a = s.take(8)
            for z in range(s.take(3) + 3): v = ring[a + z & 255]; out.append(v); ring[i] = v; i = i + 1 & 255
        if len(out) != need: raise ValueError('too long at %X' % p)
        return bytes(out[z] << 4 | out[z + 1] for z in range(0, need, 2)) if how == 3 else bytes(out), s.end()
    if how not in (7, 9): raise ValueError('method %d at %X' % (how, p))
    while len(out) < size:
        c = s.take(4)
        if how == 7: out += bytes(s.take(8) for _ in range(c + 1)) if c < 8 else bytes([s.take(8)]) * ((c & 7) + 2)
        elif c < 8: out += bytes(s.take(8) for _ in range(2 * c + 2))
        else:
            v = s.take(8) | s.take(8) << 8
            for z in range((c & 7) + 2): out += (v + z & 0xFFFF).to_bytes(2, 'little')
    if len(out) != size: raise ValueError('too long at %X' % p)
    return bytes(out), s.end()


class Media(Rom):
    def group(self, which, g):
        """Places of the records of a group: which 'pictures', 'parts' or 'moves'. The list ends where its first record begins, or at a place before that."""
        k = which, g
        if k not in self.kept:
            L = BOOK['pictures'][which]
            if not 0 <= g < L['count']: raise IndexError('%s %02X' % k)
            p = at(L['at']) + 4 * g; base = (self.u(p + 2) & 0x3F) << 16; o = self.u(p); out = []; first = 0x10000
            while o + 2 * len(out) < first: v = self.u(base + o + 2 * len(out)); first = min(first, v) if v >= o else first; out.append(base + v)
            self.kept[k] = out
        return self.kept[k]

    def record(self, i): return self.group('pictures', i >> 8)[i & 255]

    def bytes_of(self, i):
        """The bytes of a record of tiles or squares, unpacked where it is packed."""
        p = self.record(i); k = self.u(p); return unpack(self.b, p + 4)[0] if k == 16 else self.b[p + 4:p + 4 + self.u(p + 2) * (128 if k in (11, 17) else 32)]

    def tiles_of(self, i):
        """A record's tiles; kind 17 holds blocks of two by two tiles."""
        return tiles(self.bytes_of(i))

    def row(self, *a): return super().row(*a)

    def colour_row(self, i): p = self.record(i); return colours(self.b[p + 4:p + 36])

    def screen(self, i):
        """(columns, rows, entries) of a record of kind 7, 9 or 12."""
        p = self.record(i); k = self.u(p)
        w, h = (self.b[p + 2], self.b[p + 3]); return w, h, [self.u(p + 4 + 2 * j) for j in range(w * h)]

    # ---- maps
    def looks_of(self, m):
        """({number: tile}, the fifteen rows of colours) of a map."""
        H = self.header(m); T = {}
        for s, i in enumerate(H['tiles']):
            if i != 0xFFFF: T.update({64 * s + k: t for k, t in enumerate(self.tiles_of(i))})
        return T, [c for i in H['colours'] + [0xFFFF] for c in (self.colour_row(i) if i != 0xFFFF else [(0, 0, 0)] * 16)]

    def map_image(self, m, later=(), over=True):
        """(picture, colours) of a map, or of the world (0)."""
        T, pal = self.looks_of(m); H = self.header(m); q = self.listed('squares', H['squares']); rows = [self.layer(m, 'lower', later)[0]] + ([self.layer(m, 'upper', later)[0]] if over else []); n = len(rows[0]); c = Picture(16 * n, 16 * n); made = {}
        for R in rows:
            for y in range(n):
                for x in range(n):
                    s = R[y][x]
                    for k in range(4):
                        v = self.u(q + 8 * s + 2 * k); t = T.get(v & 511 | (v >> 13 & 1) << 9)
                        if t: c.tile(t, 16 * x + 8 * (k & 1), 16 * y + 8 * (k >> 1), 16 * (v >> 9 & 15), v >> 14 & 1, v >> 15 & 1)
        return c, pal

    # ---- people
    def poses(self, look): return len(self.group('pictures', BOOK['pictures']['people']['tiles'] + look))

    def figure(self, look, pose, colour):
        """(picture, colours) of a pose of a look in the row of colours ``colour`` (a number of the catalogue)."""
        F = BOOK['pictures']['people']; T = self.tiles_of((F['tiles'] + look) << 8 | pose); p = self.group('parts', F['parts'] + look)[pose]; n = self.u(p); P = []; sign = lambda v: v - 256 if v > 127 else v
        for k in range(n): v = self.u(p + 2 + 4 * k); P.append((v, sign(self.b[p + 5 + 4 * k]), sign(self.b[p + 4 + 4 * k])))
        x0, y0 = min(x for _, x, _ in P), min(y for _, _, y in P); c = Picture(max(x for _, x, _ in P) - x0 + 8, max(y for _, _, y in P) - y0 + 8)
        for v, x, y in reversed(P):
            if (v & 511) < len(T): c.tile(T[v & 511], x - x0, y - y0, 0, v >> 14 & 1, v >> 15 & 1)
        return c, self.colour_row(colour)

    def dressed(self):
        """{look: number of a row of colours}: that of the first map where somebody looks so; the first six members have their own."""
        P = BOOK['pictures']['people']; out = dict(enumerate(P['group'] << 8 | v for v in P['party']))
        for m in range(BOOK['maps']['count']):
            H = self.header(m)['colours']
            for p in self.people(m)[0]:
                if p[0] is None or p[0] in out: continue
                k = p[2]; i = H[k] if k < 15 else 0xFFFF; out[p[0]] = i if i != 0xFFFF else P['group'] << 8 | max(0, min(2, k - 8))
        return out

    # ---- battles
    def monster(self, i):
        """(picture, colours): 33:A250. The tiles lie row by row as they are seen; of the screen's entries only the rows of colours count, their
        numbers leave out the empty tiles (F000:20F0)."""
        b = self.b; p = 0x330000 + self.u(at(BOOK['pictures']['monsters']['at']) + 2 * i); T = self.tiles_of(b[p] << 8 | b[p + 1]); w, h, E = self.screen(b[p + 3] << 8 | b[p + 4]); c = Picture(8 * w, 8 * h); pal = [(0, 0, 0)] * 256; q = p + 6
        while b[q] != 0xFF: pal[16 * b[q + 2]:16 * b[q + 2] + 16] = self.colour_row(b[q] << 8 | b[q + 1]); q += 3
        for k, v in enumerate(E): c.tile(T[k], 8 * (k % w), 8 * (k // w), 16 * (v >> 9 & 15))
        return c, pal

    def member(self, who, pose):
        """(picture, colours): nine tiles, three by three."""
        M = BOOK['pictures']['members']; T = self.tiles_of((M['tiles'] + who) << 8 | pose); c = Picture(24, 24)
        for k, t in enumerate(T[:9]): c.tile(t, 8 * (k % 3), 8 * (k // 3))
        return c, self.colour_row(M['colours'] << 8 | who)

    def ground(self, g):
        """(picture, colours): 33:A1E0."""
        p = 0x330000 + self.u(at(BOOK['pictures']['grounds']['at']) + 2 * g); v = [self.u(p + 2 * k) for k in range(12)]; T = self.tiles_of(v[0] << 8 | v[1]); w, h, E = self.screen(v[3] << 8 | v[4]); c = Picture(8 * w, 8 * h); pal = [(0, 0, 0)] * 256
        for k in (6, 9): pal[16 * v[k + 2]:16 * v[k + 2] + 16] = self.colour_row(v[k] << 8 | v[k + 1])
        for k, e in enumerate(E):
            t = (e & 511 | (e >> 13 & 1) << 9) - 0x1F5                                      # the tiles are put at 7EA0
            if 0 <= t < len(T): c.tile(T[t], 8 * (k % w), 8 * (k // w), 16 * (e >> 9 & 15), e >> 14 & 1, e >> 15 & 1)
        return c, pal


def whole(r, i):
    b = r.b; p = 0x330000 + r.u(at(BOOK['pictures']['monsters']['at']) + 2 * i); w, h, _ = r.screen(b[p + 3] << 8 | b[p + 4]); return len(r.tiles_of(b[p] << 8 | b[p + 1])) == w * h


def checks(r):
    out = []; L = BOOK['pictures']['pictures']; good = n = 0
    for g in range(L['count']):
        if g in L['others']: continue
        P = r.group('pictures', g); S = sorted(set(P))
        for p in P:
            if r.u(p) != 16: continue
            n += 1; later = [x for x in S if x > p]
            try: e = unpack(r.b, p + 4)[1]; good += not later or 0 <= later[0] - e < 4
            except (ValueError, IndexError): pass
    out.append(('monsters with a tile for every place of their screen', sum(whole(r, i) for i in range(128)), 128))
    out.append(('packed records that unpack to their size and end where the next begins', good, n)); return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--out')
    for k in ('all', 'maps', 'world', 'people', 'monsters', 'members', 'grounds'): a.add_argument('--' + k, action='store_true')
    a = a.parse_args(); r = Media(a.rom); P = BOOK['pictures']
    if a.check:
        ok = True
        for what, x, y in checks(r): print('%-90s %d of %d' % (what, x, y)); ok &= x == y
        return 0 if ok else 1
    if not a.out: return 0
    def save(name, got): p = os.path.join(a.out, name + '.png'); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(got[0].png(got[1]))
    if a.maps or a.all:
        for m in range(1, BOOK['maps']['count']): save('maps/%03d' % m, r.map_image(m))
    if a.world or a.all: save('world', r.map_image(0)); save('world_later', r.map_image(0, range(10)))
    if a.people or a.all:
        for look, colour in sorted(r.dressed().items()):
            for q in range(r.poses(look)): save('people/%02X_%02d' % (look, q), r.figure(look, q, colour))
    if a.monsters or a.all:
        for i in range(128): save('monsters/%03d' % i, r.monster(i))
    if a.members or a.all:
        for who in range(P['members']['count']):
            for q in range(P['members']['poses']): save('members/%d_%02d' % (who, q), r.member(who, q))
    if a.grounds or a.all:
        for g in range(P['grounds']['count']): save('grounds/%02d' % g, r.ground(g))
    return 0


if __name__ == '__main__': sys.exit(main())
