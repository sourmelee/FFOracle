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
from ff5_snes_media import Canvas, png

RAM = 0x708678                                             # file offset of the initialised data the game copies to 0x02000000
MAPS, WORLDS = 548, (0x279BAC, 0x280EA8, 0x28760C, 0x2908E4, 0x293CA0)
T_MAP, T_GFX, T_PAL, T_SET, T_WGFX, T_WPAL, T_WSET = (0x70871C + 4 * k for k in (0, 380, 436, 480, 508, 512, 515))
HEADERS, PRIORITY, PROPS, LAYERS = 0x136760, 0x11E400, 0x133960, 0x13C038
BACKS, MON, MON_SIZE, SHEETS, FACES, NPCS = 0x1305F8, 0x130790, 0x145D40, 0x130008, 0x1446E8, 0x708FD8
SCRIPTS, FRAMES, E_GFX, E_PAL, E_SPELL = 0x1122A4, 0x115630, 0x11795C, 0x1184B0, 0x118858
SONGS, NSONGS, WAVES = 0x3F2CB4, 290, (0x3F35C4, 0x6A7318)
SIZES = ((8, 8), (16, 16), (32, 32), (64, 64)), ((16, 8), (32, 8), (32, 16), (64, 32)), ((8, 16), (8, 32), (16, 32), (32, 64))
WAIT = list(range(25)) + [28, 30, 32, 36, 40, 42, 44, 48, 52, 54, 56, 60, 64, 66, 68, 72, 76, 78, 80, 84, 88, 90, 92, 96]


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


class Advance(Rom):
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

    def tileset(self, m):
        """The 256 tiles that layers 1 and 2 of a map can place, with its graphics and palette."""
        h = self.header(m); w = lambda k: h[k] | h[k + 1] << 8; T = []
        for k in (h[9] & 63, w(9) >> 6 & 63, w(10) >> 4 & 63):
            t = self.tiles(self.ptr(T_GFX, k)); T += t[:256] + [[bytes(8)] * 8] * (256 - len(t))
        ts = self.tilemap(self.ptr(T_SET, h[8] & 63))[2]; c = Canvas(256, 256)
        for n, e in enumerate(ts[:1024]):
            if e & 0x3FF < len(T): c.tile(T[e & 0x3FF], n % 32 * 8, n // 32 * 8, (e >> 12) * 16, e >> 10 & 1, e >> 11 & 1)
        return c, self.palette(self.ptr(T_PAL, h[0x16]))

    def map_image(self, m):
        """1024 x 1024 RGB rows. The header is the SNES record plus two bytes; tile priority is a table of its own."""
        b = self.b; h = self.header(m); w = lambda k: h[k] | h[k + 1] << 8; T4 = []
        for k in (h[9] & 63, w(9) >> 6 & 63, w(10) >> 4 & 63):
            t = self.tiles(self.ptr(T_GFX, k)); T4 += t[:256] + [[bytes(8)] * 8] * (256 - len(t))
        T2 = self.tiles(self.ptr(T_GFX, 39 + (w(10) >> 10 & 63)))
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
        order = [k for k in ((2, 1), (0, 1), (1, 1), (0, 0), (1, 0), (2, 0)) if k in planes]; out = []; maths = b[LAYERS + 3 * (h[4] & 63)]
        def top(rows, x):
            for l, r in rows:
                if r[x]: return l, pal[r[x]]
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

    def character(self, i):
        """Sheet i = 26 x character + job: 9 poses of 16 x 24 and three more tiles."""
        T = self.tiles(self.ptr(SHEETS, i)); c = Canvas(160, 24)
        for k, t in enumerate(T): c.tile(t, k // 6 * 16 + (k % 6 & 1) * 8, k % 6 // 2 * 8)
        return c, self.palette(self.ptr(SHEETS, 140 + min(i, 129)))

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

    # ---- sound (Nintendo's standard MP2000 driver)
    def song(self, i):
        """(header offset, priority, reverb, voice group, track offsets)."""
        a = self.ptr(SONGS + 8 * i); n = self.b[a]
        return a, self.b[a + 2], self.b[a + 3], self.ptr(a + 4) if n else 0, [self.ptr(a + 8, k) for k in range(n)]

    def track(self, p):
        b = self.b; run = 0; out = []
        while True:
            c = b[p]; at = p
            if c < 0x80: c = run
            else:
                p += 1
                if c >= 0xBD: run = c
            q = p
            if c == 0xB1: out.append((at, c, b'')); return out, p
            if 0x80 <= c <= 0xB0 or c == 0xB4: pass
            elif c in (0xB2, 0xB3): p += 4
            elif c == 0xB5: p += 5
            elif c == 0xB9: p += 3
            elif 0xBA <= c <= 0xC5 or c == 0xC8: p += 1
            elif c == 0xCD: p += 2
            elif c == 0xCE: p += b[p] < 0x80
            elif c >= 0xCF:
                while p - q < 3 and b[p] < 0x80: p += 1
            else: raise ValueError('command %02X at %06X' % (c, at))
            out.append((at, c, b[q:p]))

    def song_midi(self, i, loops=2):
        tracks = []; tempo = []
        for ch, start in enumerate(self.song(i)[4]):
            code, _end = self.track(start); at = {a: k for k, (a, _c, _d) in enumerate(code)}; mch = ch + (ch >= 9) & 15
            k = t = key = shift = 0; vel = 127; back = None; seen = {}; ev = []; ties = {}; steps = 0
            while k < len(code) and steps < 100000:
                steps += 1; _a, c, d = code[k]; k += 1
                if c <= 0xB0: t += WAIT[c - 0x80]
                elif c == 0xB1: break
                elif c == 0xB2:
                    seen[k] = seen.get(k, 0) + 1
                    if seen[k] >= loops: break
                    k = at.get(int.from_bytes(d, 'little') & 0x1FFFFFF, len(code))
                elif c == 0xB3: back = k; k = at.get(int.from_bytes(d, 'little') & 0x1FFFFFF, len(code))
                elif c == 0xB4 and back is not None: k = back; back = None
                elif c == 0xBB: tempo.append((t, 0, b'\xff\x51\x03' + int(3e7 / max(1, d[0])).to_bytes(3, 'big')))
                elif c == 0xBC: shift = d[0] - 256 * (d[0] >> 7)
                elif c == 0xBD: ev.append((t, 1, bytes((0xC0 | mch, d[0] & 127))))
                elif c in (0xBE, 0xBF, 0xC4): ev.append((t, 1, bytes((0xB0 | mch, {0xBE: 7, 0xBF: 10, 0xC4: 1}[c], d[0] & 127))))
                elif c == 0xC0: ev.append((t, 1, bytes((0xE0 | mch, 0, d[0] & 127))))
                elif c == 0xC1: ev += [(t, 1, bytes((0xB0 | mch, x, y))) for x, y in ((101, 0), (100, 0), (6, d[0] & 127))]
                elif c == 0xCE:
                    n = d[0] if d else key
                    if n in ties: ev.append((t, 0, bytes((0x80 | mch, ties.pop(n), 0))))
                elif c >= 0xCF:
                    if d: key = d[0]
                    if len(d) > 1: vel = d[1]
                    n = max(0, min(127, key + shift)); ev.append((t, 2, bytes((0x90 | mch, n, max(1, vel)))))
                    if c == 0xCF: ties[key] = n
                    else: ev.append((t + WAIT[c - 0xCF] + (d[2] if len(d) > 2 else 0), 0, bytes((0x80 | mch, n, 0))))
            ev += [(t, 0, bytes((0x80 | mch, n, 0))) for n in ties.values()]; tracks.append(ev)
        out = b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks) + 1, 24)
        for ev in [tempo] + tracks:
            t0 = 0; s = bytearray()
            for t, _k, m in sorted(ev, key=lambda e: e[:2]):
                n = t - t0; t0 = t; v = [n & 127]
                while n > 127: n >>= 7; v.insert(0, n & 127 | 128)
                s += bytes(v) + m
            s += b'\0\xff\x2f\0'; out += b'MTrk' + struct.pack('>I', len(s)) + s
        return out

    def samples(self):
        """Offsets of every recorded wave that a voice group, key split or drum set names."""
        b = self.b; out = set()
        def voice(p, inner=False):
            t, x = b[p], self.u(p + 4, 4) - 0x8000000
            if t & 0xC0:
                if not inner:
                    for k in range(128):
                        if self.u(x + 12 * k + 4, 4) >> 24 == 8: voice(x + 12 * k, True)
            elif t & 7 == 0 and WAVES[0] <= x < WAVES[1]: out.add(x)
        for v in {self.song(i)[3] for i in range(NSONGS)} - {0}:
            for k in range(128): voice(v + 12 * k)
        return sorted(out)

    def sample_wav(self, a):
        _t, status, freq, start, size = struct.unpack_from('<HHIII', self.b, a); rate = freq // 1024
        d = bytes(x ^ 0x80 for x in self.b[a + 16:a + 16 + size]); d += b'\x80' * (len(d) & 1)
        smpl = b'smpl' + struct.pack('<IIIIIIIIII', 60 if status else 36, 0, 0, 10 ** 9 // max(1, rate), 60, 0, 0, 0, 1 if status else 0, 0)
        if status: smpl += struct.pack('<IIIIII', 0, 0, start, max(start, size - 1), 0, 0)
        f = b'fmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, rate, 1, 8) + b'data' + struct.pack('<I', len(d)) + d + smpl
        return b'RIFF' + struct.pack('<I', len(f) + 4) + b'WAVE' + f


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
            for i in range(140): save('%s/char%d_job%02d.png' % (d, i // 26, i % 26), r.character(i), 16)
        if k == 'npcs':
            p = r.palette(0x315F6C)
            for i in range(3):
                T = r.tiles(r.ptr(NPCS, i)); c = Canvas(256, 256)
                for n, t in enumerate(T): c.tile(t, n // 4 % 16 * 16 + (n & 1) * 8, n // 64 * 16 + (n >> 1 & 1) * 8)
                png('%s/sheet%d.png' % (d, i), c.w, c.h, c.rows, p[:16], 16)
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
