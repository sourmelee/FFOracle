#!/usr/bin/env python3
"""Final Fantasy V Advance: maps, pictures, sprites, battle effects, songs and samples.

  python3 -B tools/ff5_gba_media.py ROM --check
  python3 -B tools/ff5_gba_media.py ROM --out DIR --all
  python3 -B tools/ff5_gba_media.py ROM --out DIR --maps 5 200 --worlds --monsters --backgrounds
  python3 -B tools/ff5_gba_media.py ROM --out DIR --characters --npcs --portraits --effects --songs --samples

Pictures are PNG, songs are MIDI (type 1), samples are WAV. The ROM is only read. Keep DIR out of Git: the
output is the game's own art and music. Formats and evidence: docs/games/ff5-gba-media.md.
"""
import argparse, os, struct, sys

from ff5_rom import Rom, data
from ff5_snes_media import NPC_BLOCKS, Canvas, Figures, png
from mp2000 import Mp2000

RAM = 0x708678                                             # file offset of the initialised data the game copies to 0x02000000
MAPS, WORLDS = 548, (0x279BAC, 0x280EA8, 0x28760C, 0x2908E4, 0x293CA0)
T_MAP, T_GFX, T_PAL, T_SET, T_WGFX, T_WPAL, T_WSET = (0x70871C + 4 * k for k in (0, 380, 436, 480, 508, 512, 515))
HEADERS, PRIORITY, PROPS, LAYERS = 0x136760, 0x11E400, 0x133960, 0x13C038
ANIMATED, MOVING = 0x11D6F8, 0x2992E8                       # 28 x 12 u16: animated tiles of a block set, in tiles from the second address
BACKS, MON, MON_SIZE, SHEETS, FACES, NPCS = 0x1305F8, 0x130790, 0x145D40, 0x130008, 0x1446E8, 0x708FD8
NPC_COLOURS = 0x315F6C
SCRIPTS, FRAMES, E_GFX, E_PAL, E_SPELL = 0x1122A4, 0x115630, 0x11795C, 0x1184B0, 0x118858
SONGS, NSONGS, WAVES = 0x3F2CB4, 290, (0x3F35C4, 0x6A7318)
SIZES = ((8, 8), (16, 16), (32, 32), (64, 64)), ((16, 8), (32, 8), (32, 16), (64, 32)), ((8, 16), (8, 32), (16, 32), (32, 64))


def lz77(b, p):
    """BIOS type 0x10. Returns the data and the end."""
    size = int.from_bytes(b[p + 1:p + 4], 'little'); o = bytearray(); p += 4
    while len(o) < size:
        f = b[p]; p += 1
        for k in range(8):
            if len(o) >= size: break
            if f & 0x80 >> k:
                v = b[p] << 8 | b[p + 1]; p += 2; d = (v & 0xFFF) + 1
                for _ in range((v >> 12) + 3): o.append(o[-d])
            else: o.append(b[p]); p += 1
    return bytes(o), p


class Bits:
    """32-bit little-endian words, read from the top bit down."""
    def __init__(self, b, p): self.b, self.p, self.v, self.n = b, p, 0, 0
    def __call__(self, k):
        while self.n < k:
            self.v = self.v << 32 | int.from_bytes(self.b[self.p:self.p + 4], 'little'); self.p += 4; self.n += 32
        self.n -= k; x = self.v >> self.n; self.v &= (1 << self.n) - 1
        return x


def unpack70(b, p):
    """The game's own type 0x70: five match layouts, raw or Huffman literals, optional delta. Returns data, end, mode byte."""
    size = int.from_bytes(b[p:p + 4], 'little') >> 8; r = Bits(b, p + 4); mode = r(8); o = bytearray()
    kind, coding, delta = mode & 7, mode >> 3 & 3, mode >> 5

    def huffman(w):
        t = {}; c = 0
        for n in range(1, 2 * w + 1):
            c <<= 1
            for _ in range(r(w)): t[n, c] = r(w); c += 1
        def read():
            c = n = 0
            while (n, c) not in t:
                c = c << 1 | r(1); n += 1
                if n > 16: raise ValueError('bad code')
            return t[n, c]
        return read
    if coding == 1: sym = huffman(4); lit = lambda: sym() << 4 | sym()
    elif coding == 2: lit = huffman(8)
    else: lit = lambda: r(8)

    def ranges(n):
        s = []; a = 1
        for _ in range(n): k = r(4) + 1; s.append((a, k)); a += 1 << k
        return s
    def match(d, n):
        if d > len(o): raise ValueError('bad distance')
        for _ in range(n): o.append(o[-d])
    def literals(n):
        for _ in range(n): o.append(lit())
    def number(k):
        v = 0
        while True:
            v = (v << k) + r(k); more = v & 1; v >>= 1
            if not more: return v
    s = ranges({0: 2, 1: 4, 2: 7, 3: 3}.get(kind, 0 if kind == 4 else 2)); dist = lambda i: s[i][0] + r(s[i][1])
    while len(o) < size:
        if kind == 1:
            if r(1): d = dist(r(2)); match(d, r(4) + 3)
            else: literals(1)
        elif kind == 4: literals(1)
        elif kind in (2, 3):
            u, w, x, low = (1, 3, 4, 3) if kind == 2 else (2, 2, 3, 2)            # unit, selector bits, length bits, shortest match
            if not r(1): literals(u); continue
            i = r(w)
            if i < len(s): d = dist(i); match(u * d, u * (r(x) + low)); continue
            v = number(x)
            if r(1): d = dist(r(w)); match(u * d, u * ((v << x) + r(x) + low))
            else: literals(u * (v + 1))
        else:
            i = r(2)
            if i < 2: d = dist(i); match(d, r(6) + 3)
            elif i == 2: literals(r(6) + 1)
            else: n = r(6) + 1; o.append(r(8)); match(1, n)
    del o[size:]
    if delta in (2, 4):
        step = delta // 2
        for i in range(step, size): o[i] = o[i] + o[i - step] & 255
    elif delta == 3:
        for i in range(2, size - 1, 2): v = (o[i] | o[i + 1] << 8) + (o[i - 2] | o[i - 1] << 8) & 0xFFFF; o[i] = v & 255; o[i + 1] = v >> 8
    elif delta == 1:
        a = 0
        for i in range(size): h = a + (o[i] >> 4) & 15; a = h + (o[i] & 15) & 15; o[i] = h << 4 | a
    return bytes(o), r.p, mode


class Advance(Figures, Mp2000, Rom):
    SONGS, NSONGS, WAVES = SONGS, NSONGS, WAVES

    def ptr(self, t, i=0): return self.u(t + 4 * i, 4) & 0x1FFFFFF

    def block(self, a, n=0x2000):
        """A resource: 8-byte header (type 1 tiles, 2 tilemap, 3 palette, 4 sprite cells; count) then data, plain or LZ77."""
        return lz77(self.b, a)[0] if self.b[a] == 0x10 else self.b[a:a + n]

    def palette(self, a):
        b = self.b; n = self.u(a + 4)
        return [((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31) for c in struct.unpack_from('<%dH' % n, b, a + 8)]

    def tiles(self, a, bpp=4):
        g = self.block(a, 8 + 32 * self.u(a + 4))[8:]
        if bpp == 8: return [[g[o + 8 * y:o + 8 * y + 8] for y in range(8)] for o in range(0, len(g) - 63, 64)]
        return [[bytes(v for c in g[o + 4 * y:o + 4 * y + 4] for v in (c & 15, c >> 4)) for y in range(8)] for o in range(0, len(g) - 31, 32)]

    def tilemap(self, a):
        t = self.block(a, 0x3000); w, h = t[8], t[9]
        return w, h, struct.unpack_from('<%dH' % (w * h), t, 12)

    def picture(self, tiles, tmap, bpp=4):
        w, h, m = tmap; c = Canvas(8 * w, 8 * h)
        for i, e in enumerate(m):
            if e & 0x3FF < len(tiles): c.tile(tiles[e & 0x3FF], i % w * 8, i // w * 8, (e >> 12) * 16 if bpp == 4 else 0, e >> 10 & 1, e >> 11 & 1)
        return c

    # ---- maps
    def header(self, m): return self.b[HEADERS + 28 * m:HEADERS + 28 * m + 28]
    def layer(self, i): return unpack70(self.b, self.ptr(T_MAP, i))[0]

    def map_tiles(self, h):
        """Tiles of layers 1-2 (768) and layer 3 (256), with the first frame of animated tiles (routine 0x0262F0)."""
        w = lambda k: h[k] | h[k + 1] << 8; T = []; full = lambda t: t[:256] + [[bytes(8)] * 8] * (256 - len(t))
        for k in (h[9] & 63, w(9) >> 6 & 63, w(10) >> 4 & 63): T += full(self.tiles(self.ptr(T_GFX, k)))
        T2 = full(self.tiles(self.ptr(T_GFX, 39 + (w(10) >> 10 & 63))))
        if not h[4] & 0x80:
            for k in range(12):
                a = MOVING + 32 * self.u(ANIMATED + 24 * (h[8] & 63) + 2 * k); g = self.b[a:a + 128]
                t = [[bytes(v for c in g[o + 4 * y:o + 4 * y + 4] for v in (c & 15, c >> 4)) for y in range(8)] for o in range(0, 128, 32)]
                if k < 8: T[0x2E0 + 4 * k:0x2E4 + 4 * k] = t
                else: T2[0xF0 + 4 * (k - 8):0xF4 + 4 * (k - 8)] = t
        return T, T2

    def tileset(self, m):
        """The 256 tiles that layers 1 and 2 of a map can place, with its graphics and palette."""
        h = self.header(m); T = self.map_tiles(h)[0]
        ts = self.tilemap(self.ptr(T_SET, h[8] & 63))[2]; c = Canvas(256, 256)
        for n, e in enumerate(ts[:1024]):
            if e & 0x3FF < len(T): c.tile(T[e & 0x3FF], n % 32 * 8, n // 32 * 8, (e >> 12) * 16, e >> 10 & 1, e >> 11 & 1)
        return c, self.palette(self.ptr(T_PAL, h[0x16]))

    def map_image(self, m, people=None):
        """1024 x 1024 RGB rows. The header is the SNES record plus two bytes; tile priority is a table of its own. ``people``: which of the map's people to draw (a truth value for each, or True for all)."""
        b = self.b; h = self.header(m); T4, T2 = self.map_tiles(h)
        pal = self.palette(self.ptr(T_PAL, h[0x16])); s = h[8] & 63; _w, _h, ts = self.tilemap(self.ptr(T_SET, s))
        pr = b[PRIORITY + 1024 * s:PRIORITY + 1024 * s + 1024]; v = int.from_bytes(h[12:16], 'little'); main, sub = b[LAYERS + 3 * (h[4] & 63) + 1:][:2]; main |= 1
        planes = {}
        for l in range(3):
            if not (main | sub) >> l & 1: continue
            i = (v >> 10 * l & 0x3FF) - 1
            if not 0 <= i < 380: continue
            T = T2 if l == 2 else T4; step = 4 if l == 2 else 16; c = Canvas(1024, 1024), Canvas(1024, 1024)
            for k, t in enumerate(self.layer(i)):
                for q in range(4):
                    n = (t // 16 * 2 + (q >> 1)) * 32 + t % 16 * 2 + (q & 1); e = ts[n]
                    if e & 0x3FF < len(T):
                        c[pr[n] & 1].tile(T[e & 0x3FF], (k & 63) * 16 + (q & 1) * 8, (k >> 6) * 16 + (q >> 1) * 8, (e >> 12) * step, e >> 10 & 1, e >> 11 & 1)
            planes[l, 0], planes[l, 1] = c
        if people: more, own = self.people_planes(m, people); planes.update(more); pal = (list(pal) + [(0, 0, 0)] * 128)[:128] + own; main |= 16
        order = [k for k in ((2, 1), (4, 3), (0, 1), (1, 1), (4, 2), (0, 0), (1, 0), (2, 0)) if k in planes]; out = []; maths = b[LAYERS + 3 * (h[4] & 63)]
        def top(rows, x):
            for l, r in rows:
                if r[x]: return (l if l < 4 or r[x] > 191 else 6), pal[r[x]]                  # 6: sprites that take no part in the mixing
            return 5, pal[0]
        for y in range(1024):
            M = [(k[0], planes[k].rows[y]) for k in order if main >> k[0] & 1]; S = [(k[0], planes[k].rows[y]) for k in order if sub >> k[0] & 1]
            row = bytearray(); memo = {}
            key = list(zip(*[r for _l, r in M], *[r for _l, r in S])) if M or S else [()] * 1024
            for x in range(1024):
                p = memo.get(key[x])
                if p is None:
                    l, p = top(M, x)
                    if maths >> l & 1 and S:
                        l2, p2 = top(S, x)
                        if l2 < 5:
                            p = [a - d if maths & 0x80 else a + d for a, d in zip(p, p2)]
                            if maths & 0x40: p = [a // 2 for a in p]
                            p = tuple(max(0, min(255, a)) for a in p)
                    memo[key[x]] = p
                row += bytes(p)
            out.append(row)
        return out

    def world_row(self, w, y):
        """Pairs of (tile, last column) until column 255. 256 offsets come first."""
        a = WORLDS[w]; p = a + self.u(a + 2 * y); o = bytearray()
        while len(o) < 256: o += self.b[p:p + 1] * (self.b[p + 1] + 1 - len(o)); p += 2
        return bytes(o), p

    def world_image(self, w):
        k = (1, 0, 1, 2, 2)[w]; T = self.tiles(self.ptr(T_WGFX, k), 8); _w, _h, ts = self.tilemap(self.ptr(T_WSET, k)); rows = []
        for y in range(256):
            r = self.world_row(w, y)[0]
            for half in (0, 32):
                n = [ts[t // 16 * 64 + half + t % 16 * 2 + q] & 0x3FF for t in r for q in (0, 1)]
                rows += [b''.join(T[t][z] for t in n) for z in range(8)]
        return rows, self.palette(self.ptr(T_WPAL, k))

    # ---- battle and sprites
    def monster(self, i):
        w, h = self.b[MON_SIZE + 4 * i], self.b[MON_SIZE + 4 * i + 1]; c = Canvas(8 * w, 8 * h)
        for k, t in enumerate(self.tiles(self.ptr(MON, 2 * i))): c.tile(t, k % w * 8, k // w * 8)
        return c, self.palette(self.ptr(MON, 2 * i + 1))

    def background(self, i):
        g, m, p = (self.ptr(BACKS, 3 * i + k) for k in range(3))
        return self.picture(self.tiles(g), self.tilemap(m)), self.palette(p)

    # The poses are the SNES ones (Figures); each table was only cut anew because this edition stores the shared tiles twice.
    POSES, FIELD_POSES, LYING, PEOPLE, MAPS, SMALL = 0x1322EB, 0x125800, (0, 3, 1, 2, 4, 5), 0x3B6514, 547, 0x240704

    def party_tiles(self, who, job): return self.tiles(self.ptr(SHEETS, 26 * who + job)) + self.tiles(self.ptr(SHEETS, 130 + who))
    def party_palette(self, who, job): return self.palette(self.ptr(SHEETS, 140 + 26 * who + job))
    JOB = 25                                                             # the Freelancer
    def small_tiles(self, frog): return self.tiles(self.SMALL)[40 * frog:][:40]
    def npc_tiles(self, i):
        first, at, n = NPC_BLOCKS(i); t = (at - 0x1A0000) // 32 + 16 * n * (i - first)
        if not hasattr(self, '_npcs'): self._npcs = [t for k in range(3) for t in self.tiles(self.ptr(NPCS, k))]
        return self._npcs[t:t + 16 * n]
    def npc_colours(self, p): return self.palette(NPC_COLOURS)[16 * p:16 * p + 16]

    def portrait(self, i, version):
        c = Canvas(32, 40)
        for k, t in enumerate(self.tiles(self.ptr(FACES, 6 * i + version))): c.tile(t, k % 4 * 8, k // 4 * 8)
        return c, self.palette(self.ptr(FACES, 6 * i + 3 + version))

    def script(self, i):
        """Frames of an animation script, in order of first use, and its end. Same language as the SNES edition."""
        if not hasattr(self, '_ops'): self._ops = {int(o['op'], 16): o['operands'] for o in data('data/ff5_snes_animation_commands.json')['ops']}
        b = self.b; p = self.ptr(SCRIPTS, i); bank = (b[p + 2] & 31) << 7; p += 3; fr = []; loop = 1
        while b[p] != 0xFF:
            c = b[p]
            if c == 0xCA: loop = max(1, b[p + 1])
            if c == 0xCB: loop = 1
            if c < 0x80: fr += [bank + c + k for k in range(loop) if bank + c + k not in fr]
            p += 1 + (self._ops[c] if c >= 0x80 else 0)
        return fr, p + 1

    def cells(self, a):
        """Sprite cells: count at +14, then the three OAM attribute words of each."""
        out = []
        for k in range(self.u(a + 14)):
            x, y, z = struct.unpack_from('<3H', self.b, a + 16 + 6 * k); w, h = SIZES[x >> 14][y >> 14]
            out.append(((y & 511) - 512 * (y >> 8 & 1), (x & 255) - 256 * (x >> 7 & 1), w // 8, h // 8, z & 0x3FF, y >> 12 & 1, y >> 13 & 1))
        return out

    def effect(self, i):
        e = self.b[E_SPELL + 8 * i:E_SPELL + 8 * i + 8]; s = e[2] | e[3] << 8
        if s >= 391 or self.b[self.ptr(FRAMES, 0)] != 4: return None
        fr = [f for f in self.script(s)[0] if f < 1846 and self.b[self.ptr(FRAMES, f)] == 4]
        fr = [self.cells(self.ptr(FRAMES, f)) for f in fr]; T = self.tiles(self.ptr(E_GFX, s))
        every = [q for f in fr for q in f]
        if not every: return None
        x0, y0 = min(q[0] for q in every), min(q[1] for q in every); W = max(q[0] + 8 * q[2] for q in every) - x0; H = max(q[1] + 8 * q[3] for q in every) - y0
        c = Canvas(W * len(fr), H)
        for n, f in enumerate(fr):
            for x, y, w, h, t, hf, vf in reversed(f):
                for k in range(w * h):
                    if t + k >= len(T): continue
                    tx, ty = k % w, k // w; tile = T[t + k]; X = n * W + x - x0 + 8 * (w - 1 - tx if hf else tx); Y = y - y0 + 8 * (h - 1 - ty if vf else ty)
                    for z in range(8):
                        r = tile[7 - z if vf else z]; r = r[::-1] if hf else r; d = c.rows[Y + z]
                        for u in range(8):
                            if r[u]: d[X + u] = r[u]
        return c, self.palette(self.ptr(E_PAL, e[1] & 0x7F))


def checks(r, slow=True):
    """name -> (exact, total)."""
    b = r.b; out = {}
    q = sorted({r.ptr(T_MAP, i) for i in range(380)}) + [r.ptr(T_GFX)]
    out['map blocks, type 0x70, end where the next begins'] = sum(len(o) == 4096 and p == z for a, z in zip(q, q[1:]) for o, p, _m in [unpack70(b, a)]), 380
    out['world rows, 256 tiles, end where the next begins'] = sum(r.world_row(w, y)[1] == WORLDS[w] + r.u(WORLDS[w] + 2 * y + 2) for w in range(5) for y in range(255)), 1275
    n = 0
    for i in range(736):
        g = r.block(r.ptr(MON, 2 * i)); n += b[MON_SIZE + 4 * i] * b[MON_SIZE + 4 * i + 1] == r_count(g) == (len(g) - 8) // 32
    out['monster pictures, width x height = tiles'] = n, 736
    n = 0
    for i in range(34):
        g, m, _p = (r.ptr(BACKS, 3 * i + k) for k in range(3)); w, h, t = r.tilemap(m); n += w * h == r.u(m + 4) == len(t) and r_count(r.block(g)) == (len(r.block(g)) - 8) // 32
    out['battle backgrounds'] = n, 34
    good = total = 0; seen = set()
    for i in range(NSONGS):
        a, _p, _r, _v, t = r.song(i)
        if a in seen: continue
        seen.add(a)
        for k, s in enumerate(t):
            total += 1; e = r.track(s)[1]; good += e == t[k + 1] if k + 1 < len(t) else 0 <= a - e < 4
    out['song tracks, end where the next begins'] = good, total
    size = (0, 0, 3, 2, 2, 4, 1, 2, 4, 5, 4, 2, 2, 2, 2, 3); good = total = 0
    for at, n, end in ((0x3BE268, 1152, 0x3C08D2), (0x3BAA9C, 815, 0)):
        q = [r.u(at + 2 * i) for i in range(n)] + [end - at if end else r.u(at + 2 * n)]
        for p, z in zip(q, q[1:]):
            a = p
            while p < z and b[at + p] > 0xF0: p += size[b[at + p] & 15] or 99
            total += 1; good += p == z or p < z and b[at + p] == 0xF0 and (z - p) % 2 == 1
    out['event lists (conditions, event; F0; dialogue ids)'] = good, total
    s = r.samples(); out['samples, end where the next begins'] = sum(0 <= z - (a + 16 + r.u(a + 12, 4)) <= 4 for a, z in zip(s, s[1:])) + 1, len(s)
    return out


def r_count(g): return g[4] | g[5] << 8


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true')
    A.add_argument('--maps', nargs='*', type=int)
    kinds = ('worlds', 'monsters', 'backgrounds', 'characters', 'npcs', 'portraits', 'effects', 'songs', 'samples')
    for k in kinds: A.add_argument('--' + k, action='store_true')
    a = A.parse_args(); r = Advance(a.rom)
    if not r.gba: sys.exit('this tool reads the Advance edition')
    if a.check:
        for k, (x, n) in checks(r).items(): print('%-52s %d / %d' % (k, x, n))
    want = [k for k in kinds if a.all or getattr(a, k)]; maps = range(MAPS) if a.all or a.maps == [] else a.maps or ()
    if not want and not maps: return
    if not a.out: sys.exit('--out DIR is needed')
    def folder(k): p = os.path.join(a.out, k); os.makedirs(p, exist_ok=True); return p
    def save(path, pic, clear=0): c, p = pic; png(path, c.w, c.h, c.rows, p, clear)
    for k in want:
        d = folder(k)
        if k == 'worlds':
            for i in range(5): rows, p = r.world_image(i); png('%s/world%d.png' % (d, i), 4096, 4096, rows, p)
        if k == 'monsters':
            for i in range(736):
                if i < 384 or r.ptr(MON, 2 * i) != r.ptr(MON): save('%s/%03d.png' % (d, i), r.monster(i), 16)
        if k == 'backgrounds':
            for i in range(34): save('%s/%02d.png' % (d, i), r.background(i))
        if k == 'characters':
            for i in range(130): save('%s/char%d_job%02d.png' % (d, i // 26, i % 26), r.character(i // 26, i % 26), 16)
            for i in range(10): save('%s/char%d_%s.png' % (d, i >> 1, ('mini', 'frog')[i & 1]), r.small(i >> 1, i & 1), 16)
        if k == 'npcs':
            for i in range(0x69): save('%s/%02x.png' % (d, i), (r.npc(i), r.npc_palette(i)), 16)
        if k == 'portraits':
            for i in range(14):
                for v in range(3): save('%s/%02d_%s.png' % (d, i, ('colour', 'grey', 'blue')[v]), r.portrait(i, v), 16)
        if k == 'effects':
            for i in range(510):
                e = r.effect(i)
                if e: save('%s/animation%03d.png' % (d, i), e, 16)
        if k == 'songs':
            for i in range(NSONGS):
                if r.song(i)[4]: open('%s/song%03d.mid' % (d, i), 'wb').write(r.song_midi(i))
        if k == 'samples':
            for i, s in enumerate(r.samples()): open('%s/sample%03d.wav' % (d, i), 'wb').write(r.sample_wav(s))
        print(k, 'written to', d)
    for m in maps: png('%s/map%03d.png' % (folder('maps'), m), 1024, 1024, r.map_image(m))
    if maps: print(len(maps), 'map(s) written to', folder('maps'))


if __name__ == '__main__':
    main()
