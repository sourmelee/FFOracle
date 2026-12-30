#!/usr/bin/env python3
"""Final Fantasy IV Advance (USA): maps, worlds, figures, battle pictures and sound to local files.

  python3 -B tools/ff4_gba_media.py ROM --check                 # draw and read everything, write nothing
  python3 -B tools/ff4_gba_media.py ROM --out DIR --maps 5 30   # single maps (no numbers: all)
  python3 -B tools/ff4_gba_media.py ROM --out DIR --all         # or --worlds --figures --monsters --party --portraits --backgrounds --effects --songs --samples

The output is game content: keep it in local/, never commit it. Formats and evidence: docs/games/ff4-gba.md. Standard library only.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff4_gba import Rom, lz10
from ff5_snes_media import colours, png
from mp2000 import Mp2000


def split(d, bits=4):
    """Tiles as 64 bytes, one a dot."""
    if bits == 8: return [d[i:i + 64] for i in range(0, len(d) - 63, 64)]
    low = bytes(v & 15 for v in range(256)); high = bytes(v >> 4 for v in range(256)); out = []
    for i in range(0, len(d) - 31, 32): t = bytearray(64); t[::2] = d[i:i + 32].translate(low); t[1::2] = d[i:i + 32].translate(high); out.append(bytes(t))
    return out


class Picture:
    """Rows of palette numbers, 0 = nothing drawn."""
    def __init__(self, w, h): self.w, self.h = w, h; self.rows = [bytearray(w) for _ in range(h)]

    def tile(self, t, x, y, palette=0, across=False, down=False, solid=False):
        for k in range(8):
            r = t[8 * k:8 * k + 8]; r = r[::-1] if across else r; row = self.rows[y + (7 - k if down else k)]
            if solid: row[x:x + 8] = bytes(v + palette for v in r); continue
            for i, v in enumerate(r):
                if v: row[x + i] = v + palette


class Media(Mp2000, Rom):
    SONGS, NSONGS, WAVES = 0x3DC894, 221, (0x3DC894, 0x700000)
    FIGURES, MONSTERS, PARTY, SCENES, FACES, WORLD = 0xD6D28, 0xF6FC8, 0xF7B18, (0xF6EB4, 0xF6F10, 0xF6F6C), 0xF2D48, 0xF2560
    WIDTHS = {4: 2, 8: 4, 12: 4, 16: 4, 10: 5, 24: 6, 48: 8, 64: 4}

    # -- objects of the program -------------------------------------------------------------------
    def thing(self, p):
        """(kind, count, value, bytes) of an object: 1 tiles, 2 a screen, 3 colours, 4 parts of sprites; maybe packed as a whole."""
        b = self.b
        if b[p] == 0x10: d = lz10(b, p)[0]
        else:
            kind = b[p]; n = self.u(p + 4); d = b[p:p + 8 + (n * 2 if kind == 3 else n * (32 << b[p + 6]) if kind == 1 else 0x2000)]
        return d[0], d[4] | d[5] << 8, d[6], d[8:]

    def shades(self, p):
        kind, n, _v, d = self.thing(p)
        if kind != 3: raise ValueError('no colours at %X' % p)
        return colours(d[:2 * n])

    def tiles_at(self, p):
        kind, n, v, d = self.thing(p)
        if kind != 1: raise ValueError('no tiles at %X' % p)
        return split(d[:n * (32 << v)], 4 << v)

    @staticmethod
    def grid(T, w, h):
        c = Picture(8 * w, 8 * h)
        for i, t in enumerate(T[:w * h]): c.tile(t, i % w * 8, i // w * 8)
        return c

    # -- maps -------------------------------------------------------------------------------------
    def look(self, k):
        """(colours, tiles, squares) of a set: u16 colours, u16 how many, u16 tiles, u16 squares (four entries of the console's screens each); tiles count from 0x200."""
        if not hasattr(self, '_looks'): self._looks = {}
        if k not in self._looks:
            p = self.at(self.tables['looks'][0] + 4 * k); c, n, t, s = struct.unpack_from('<4H', self.b, p); q = self.asset_at(c); d = self.asset(s)
            self._looks[k] = [(0, 0, 0)] * 16 + colours(self.b[q:q + 2 * n]) + [(0, 0, 0)] * (240 - n), split(self.asset(t)), [struct.unpack_from('<4H', d, 8 * i) for i in range(min(256, len(d) // 8))]
        return self._looks[k]

    def plane(self, squares, tiles, layer, w, h, c=None):
        c = c or Picture(16 * w, 16 * h); done = {}
        for i, s in enumerate(layer):
            if s >= len(squares): continue
            if s not in done:
                q = done[s] = Picture(16, 16)
                for k, v in enumerate(squares[s]):
                    t = (v & 0x3FF) - 0x200
                    if 0 <= t < len(tiles): q.tile(tiles[t], (k & 1) * 8, (k >> 1) * 8, (v >> 12) * 16, v & 0x400, v & 0x800)
            x, y = i % w * 16, i // w * 16
            for k, r in enumerate(done[s].rows):
                row = c.rows[y + k]
                if 0 not in r: row[x:x + 16] = r
                else:
                    for j, v in enumerate(r):
                        if v: row[x + j] = v
        return c

    def map_image(self, m, only=None):
        """(picture, colours). Layer 2 lies behind layer 1."""
        h = self.row('maps', m); pal, tiles, squares = self.look(h['look']); w, n, L, _f = self.layout(m); c = Picture(16 * w, 16 * n); use = [k for k in (0, 1) if h['flags'] >> k & 1 and k < len(L)] or [0]
        for k in reversed(use):
            if only is None or only == k: self.plane(squares, tiles, L[use.index(k)], w, n, c)
        return c, pal

    def world(self, k):
        """The row of a world as places and numbers: tiles, tiles of the clouds, colours, squares, squares of the second plane, map, second map, ..."""
        w = struct.unpack_from('<21I', self.b, self.WORLD + 0x54 * k); return [x - 0x8000000 if x >> 27 == 1 and x & 0xFFFFFF else None for x in w[:13]] + list(w[13:])

    def world_image(self, k):
        """(picture, colours): one byte a square (four tiles of 8 bits a dot), rows of 256, 144, 64 or 45 squares. Where a second plane is, it is the ground
        and the first one (woods, mountains) lies on it, colour 0 clear."""
        w = self.world(k); side = {0x1000: 256, 0x900: 144, 0x400: 64, 0x2D0: 45}[w[13] & 0xFFFF]; pal = self.shades(w[2]); pal += [(0, 0, 0)] * (256 - len(pal)); c = Picture(16 * side, 16 * side)
        for tiles, squares, cells in ((w[1], w[4], w[6]), (w[0], w[3], w[5])):
            if not cells: continue
            T = split(lz10(self.b, tiles)[0][8:], 8); q = self.b[squares:squares + 1024]; S = {}
            for i in range(side * side):
                s = self.b[cells + i]
                if s not in S:
                    z = S[s] = Picture(16, 16)
                    for n in range(4):
                        if q[4 * s + n] < len(T): z.tile(T[q[4 * s + n]], (n & 1) * 8, (n >> 1) * 8)
                x, y = i % side * 16, i // side * 16
                for n, r in enumerate(S[s].rows):
                    row = c.rows[y + n]
                    if 0 not in r: row[x:x + 16] = r
                    elif any(r):
                        for j, v in enumerate(r):
                            if v: row[x + j] = v
        return c, pal

    # -- figures ----------------------------------------------------------------------------------
    def figures(self):
        """[(number, first block, tiles a picture)]. The first block has the 16 colours, the next blocks a picture each. Several rows may share pictures."""
        out = []
        for i in range(256):
            first, n = self.u(self.FIGURES + 4 * i), self.b[self.FIGURES + 4 * i + 2]
            if not 0x400 <= first < 0x400 + 1304 or not 0 < n <= 64: break
            out.append((i, first, n))
        return out

    def figure(self, i):
        """(pictures, colours). 0, 1 down; 2, 3 up; 4, 5 to the side; the rest are poses."""
        F = self.figures(); _i, first, n = F[i]; later = min([f for _k, f, _n in F if f > first] + [0x400 + 1304]); pal = colours(self.b[self.asset_at(first):self.asset_at(first) + 32]); out = []; w = self.WIDTHS[n]
        for k in range(first + 1, later): p = self.asset_at(k); out.append(self.grid(split(self.b[p:p + 32 * n]), w, n // w))
        return out, pal

    # -- battle -----------------------------------------------------------------------------------
    def monster(self, i):
        """(picture, colours) of picture ``i``: 0 to 282 are the monsters, then changed forms, summons and parts. Picture numbers under 0x20 are party figures."""
        r = self.row('pictures', i)
        if r['picture'] < 0x20: return self.fighter(r['picture'], 0)
        p = self.MONSTERS + 8 * (r['picture'] - 0x20); return self.grid(self.tiles_at(self.at(p + 4)), r['width'], r['height']), self.shades(self.at(p))

    def fighter(self, i, pose):
        """(picture, colours) of a member in battle; the poses' names are the makers' own (data/picture_names.json, `ff4 advance`). All are three tiles high but 9, `dead`: three across, two down."""
        p = self.PARTY + 0x40 * i; T = self.tiles_at(self.at(p + 4 * pose)); return self.grid(T, *((3, 2) if pose == 9 and len(T) == 6 else (len(T) // 3, 3))), self.shades(self.at(p + 60))

    def face(self, i, state):
        p = self.FACES + 96 * i; return self.grid(self.tiles_at(self.at(p + 4 * state)), 4, 4), self.shades(self.at(p + 48 + 4 * state))

    def scene(self, i):
        """Background 1 to 22: 512 tiles, six palettes, a screen; the program shows it 16 dots further right, 128 lines."""
        a, p, m = (self.at(t + 4 * i) for t in self.SCENES); T = self.tiles_at(a); d = self.thing(m)[3]; c = Picture(256, 128)
        for k in range(32 * 16):
            v = d[2 * k] | d[2 * k + 1] << 8; t = v & 0x3FF
            if t < len(T): c.tile(T[t], k % 32 * 8, k // 32 * 8, (v >> 12) * 16, v & 0x400, v & 0x800)
        pal = self.shades(p); return c, pal + [(0, 0, 0)] * (256 - len(pal))

    def effects(self):
        """[(place, picture, colours)] of the pictures of attacks: 16 colours right before the tiles they belong to."""
        out = []; p = 0x109F7C; last = None
        while p < 0x1236DC:
            if self.b[p] == 3: last = p; p += 8 + 2 * self.u(p + 4); continue
            T = self.tiles_at(p); q = lz10(self.b, p)[1]; out.append((p, self.grid(T, 8, (len(T) + 7) // 8), self.shades(last) if last else [(17 * k,) * 3 for k in range(16)])); p = (q + 3) & ~3
        return out


def sheet(path, items, columns, back=(40, 40, 56)):
    """Pictures with their own colours on one sheet."""
    cw, ch = max(c.w for c, _p in items), max(c.h for c, _p in items); n = (len(items) + columns - 1) // columns; W, H = columns * (cw + 2), n * (ch + 2); rows = [bytearray(bytes(back) * W) for _ in range(H)]
    for i, (c, pal) in enumerate(items):
        x0, y0 = i % columns * (cw + 2), i // columns * (ch + 2)
        for y, r in enumerate(c.rows):
            for x, v in enumerate(r):
                if v: rows[y0 + y][3 * (x0 + x):3 * (x0 + x) + 3] = bytes(pal[v] if v < len(pal) else (255, 0, 255))
    png(path, W, H, rows)


def save(folder, name, c, pal, clear=True):
    os.makedirs(folder, exist_ok=True); png(os.path.join(folder, name), c.w, c.h, c.rows, pal + [(0, 0, 0)] * (256 - len(pal)), 16 if clear else False)   # the first colour of each row of sixteen shows what lies behind


def checks(r):
    out = []; maps = [m for m in range(r.count('maps')) if r.row('maps', m)['layout']]
    ok = sum(max(max(x) for x in r.layout(m)[2][:1 + (r.row('maps', m)['flags'] >> 1 & 1)]) < len(r.look(r.row('maps', m)['look'])[2]) for m in maps); out.append(('maps whose squares all exist', ok, len(maps)))
    out.append(('worlds of the right size', sum(len(r.world_image(k)[0].rows) in (4096, 2304, 1024, 720) for k in range(5)), 5))
    F = r.figures(); out.append(('figures with colours and pictures', sum(len(r.figure(i)[0]) > 0 for i in range(len(F))), len(F)))
    P = [r.monster(i) for i in range(r.count('pictures'))]; R = [r.row('pictures', i) for i in range(len(P))]; n = sum(q['width'] * q['height'] == (6 if q['picture'] < 0x20 else r.thing(r.at(r.MONSTERS + 8 * (q['picture'] - 0x20) + 4))[1]) for q in R)
    out.append(('battle pictures with width x height tiles', n, len(P))); out.append(('party pictures of 6 or 9 tiles, or two rows of a pose that lies', sum(len(r.fighter(i, k)[0].rows) == 24 or (k, r.fighter(i, k)[0].w, len(r.fighter(i, k)[0].rows)) == (9, 24, 16) for i in range(20) for k in range(15)), 300))
    out.append(('portraits of 16 tiles', sum(r.thing(r.at(r.FACES + 96 * i + 4 * k))[1] == 16 for i in range(15) for k in range(12)), 180)); out.append(('battle scenes', sum(len(r.scene(i)[0].rows) == 128 for i in range(1, 23)), 22))
    out.append(('pictures of attacks', len(r.effects()), 105)); H = {r.song(i)[0]: r.song(i) for i in range(r.NSONGS)}; T = sorted((t, r.track(t)[1]) for t in {t for h in H.values() for t in h[4]})
    out.append(('song tracks that end before the next begins', sum(e <= n[0] for (_t, e), n in zip(T, T[1:])), len(T) - 1)); W = r.samples()
    out.append(('samples that end where the next begins', sum(0 <= n - (a + 16 + r.u(a + 12, 4)) <= 4 for a, n in zip(W, W[1:])), len(W) - 1)); return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true'); A.add_argument('--maps', type=int, nargs='*')
    kinds = ('worlds', 'figures', 'monsters', 'party', 'portraits', 'backgrounds', 'effects', 'songs', 'samples')
    for k in kinds: A.add_argument('--' + k, action='store_true')
    a = A.parse_args(); r = Media(a.rom)
    if a.check:
        for name, n, of in checks(r): print('%-50s %d of %d' % (name, n, of))
        return 0
    if not a.out: sys.exit('--out DIR is needed')
    want = lambda k: a.all or getattr(a, k); d = lambda *p: os.path.join(a.out, *p); os.makedirs(a.out, exist_ok=True)
    if a.all or a.maps is not None:
        for m in a.maps or [m for m in range(r.count('maps')) if r.row('maps', m)['layout']]: save(d('maps'), '%03d.png' % m, *r.map_image(m), False)
    if want('worlds'):
        for k in range(5): save(d('worlds'), '%d.png' % k, *r.world_image(k), False)
    if want('figures'):
        for i, _f, _n in r.figures(): c, pal = r.figure(i); os.makedirs(d('figures'), exist_ok=True); sheet(d('figures', '%03d.png' % i), [(x, pal) for x in c], 8)
    if want('monsters'):
        for i in range(r.count('pictures')): save(d('monsters'), '%03d.png' % i, *r.monster(i))
    if want('party'): sheet(d('party.png'), [r.fighter(i, k) for i in range(20) for k in range(15)], 15)
    if want('portraits'): sheet(d('portraits.png'), [r.face(i, k) for i in range(15) for k in range(12)], 12)
    if want('backgrounds'):
        for i in range(1, 23): save(d('backgrounds'), '%02d.png' % i, *r.scene(i), False)
    if want('effects'):
        for i, (p, c, pal) in enumerate(r.effects()): save(d('effects'), '%03d_%06X.png' % (i, p), c, pal)
    def write(folder, name, data):
        os.makedirs(d(folder), exist_ok=True)
        with open(d(folder, name), 'wb') as f: f.write(data)
    if want('songs'):
        for i in range(r.NSONGS):
            if r.song(i)[4]: write('songs' if i >= r.MUSIC else 'sounds', '%03d.mid' % i, r.song_midi(i))
    if want('samples'):
        for i, w in enumerate(r.samples()): write('samples', '%03d.wav' % i, r.sample_wav(w))
    return 0


if __name__ == '__main__': sys.exit(main())
