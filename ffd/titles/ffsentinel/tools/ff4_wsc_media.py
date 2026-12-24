#!/usr/bin/env python3
"""Final Fantasy IV for WonderSwan Color: maps, worlds, figures, monsters, party, portraits and battle scenes as PNG, songs as MIDI, waves as WAV.

  python3 -B tools/ff4_wsc_media.py ROM --check
  python3 -B tools/ff4_wsc_media.py ROM --out local/ff4_wsc --all      # or --maps --worlds --figures --monsters --party --portraits --scenes --effects --songs --waves

Pictures and songs belong to the game: write them to local/ only, never to Git. Data: tools/ff4_wsc.py; page: docs/games/ff4-wsc.md. Standard library only.
"""
import argparse, math, os, struct, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from ff4_wsc import Rom, unlz, maps

HIGH, LOW = bytes(v >> 4 for v in range(256)), bytes(v & 15 for v in range(256))


def tiles(d):
    """Tiles of 32 bytes: two dots a byte, the left one in the high half."""
    out = []
    for i in range(0, len(d) - 31, 32): t = bytearray(64); t[::2] = d[i:i + 32].translate(HIGH); t[1::2] = d[i:i + 32].translate(LOW); out.append(bytes(t))
    return out


def colours(d): return [tuple(17 * (v >> s & 15) for s in (8, 4, 0)) for v, in struct.iter_unpack('<H', d)]


class Picture:
    """Rows of palette numbers; 0 = nothing drawn."""
    def __init__(self, w, h): self.w, self.h = w, h; self.rows = [bytearray(w) for _ in range(h)]

    def tile(self, t, x, y, base=0, across=False, down=False):
        for k in range(8):
            r = t[8 * k:8 * k + 8]; r = r[::-1] if across else r; row = self.rows[y + (7 - k if down else k)]
            for i, v in enumerate(r):
                if v: row[x + i] = v + base

    def cell(self, T, v, x, y, first=0, base=0):
        """An entry of the console's screen: bits 0-8 tile, 9-12 palette, 14 and 15 mirrored."""
        k = (v & 511) - first
        if 0 <= k < len(T): self.tile(T[k], x, y, 16 * (v >> 9 & 15) + base, v >> 14 & 1, v >> 15 & 1)

    def png(self, palette, clear=True):
        part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d)); p = (list(palette) + [(0, 0, 0)] * 256)[:256]
        return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', self.w, self.h, 8, 3, 0, 0, 0)) + part(b'PLTE', b''.join(map(bytes, p))) + (part(b'tRNS', b'\0') if clear else b'') + part(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in self.rows), 6)) + part(b'IEND', b'')


class Media(Rom):
    LOOKS, FIGURES, FIGURE_NAMES = 0x374D30, 0x351A4D, 0x326000
    WORLDS = ((0x8E, 0x8F, 0x377032, 0x95, 256), (0x96, 0x97, 0x377832, 0x98, 144), (0x9C, 0x9D, 0x378032, 0x9E, 64))   # tiles, colours, squares, map (one byte a square), side
    PALETTE_GROUPS = 14                                                       # from here on the colours lie before the first pose

    def raw(self, i, n): p = self.asset_at(i); return self.b[p:p + n]

    def unpacked(self, i): return unlz(self.b, self.asset_at(i))[0]

    def exact(self, i):
        """Packed file that ends exactly where another file of the same list begins?"""
        for first, at, n in self.d['assets']:
            if first <= i < first + n:
                S = self.__dict__.setdefault('_places', {}).setdefault(first, {self.asset_at(k) for k in range(first, first + n)}); p = self.asset_at(i)
                try: e = unlz(self.b, p)[1]
                except (ValueError, IndexError): return False
                return e in S

    def look(self, k):
        """(colours, how many, tiles, squares: files; lists of moving tiles)"""
        return struct.unpack_from('<HBHHHH', self.b, 0x370000 + self.u(self.LOOKS + 2 * k))

    def draw(self, T, square, w, h, layers):
        """Squares of 16 x 16 dots, four screen entries each; every square is drawn once and then copied."""
        S = {}; c = Picture(16 * w, 16 * h)
        for L in layers:
            for i, s in enumerate(L[:w * h]):
                if s not in S:
                    q = Picture(16, 16)
                    for k, v in enumerate(struct.unpack_from('<4H', square, 8 * s)): q.cell(T, v, 8 * (k & 1), 8 * (k >> 1))
                    S[s] = [bytes(r) for r in q.rows]
                x, y = 16 * (i % w), 16 * (i // w)
                for k, r in enumerate(S[s]):
                    row = c.rows[y + k]
                    if L is layers[0] or 0 not in r: row[x:x + 16] = r
                    elif any(r): row[x:x + 16] = bytes(n or o for n, o in zip(r, row[x:x + 16]))
        return c

    def map_image(self, m):
        h = self.row('maps', m); w, n, d, _f = self.layout(m); pal, count, gfx, squares, _a, _b = self.look(h['look']); k = w * n; f = h['flags']; layers = [d[k * i:k * i + k] for i in range((f & 1) + (f >> 1 & 1))]
        q = self.asset_at(squares); return self.draw(tiles(self.unpacked(gfx)), self.b[q:q + 2048], w, n, layers), [(0, 0, 0)] * 16 + colours(self.raw(pal, 2 * count))

    def world_image(self, k):
        gfx, pal, squares, m, side = self.WORLDS[k]; return self.draw(tiles(self.unpacked(gfx)), self.b[squares:squares + 2048], side, side, [self.raw(m, side * side)]), [(0, 0, 0)] * 16 + colours(self.raw(pal, 192))

    @staticmethod
    def block(T, w, h, first=0):
        c = Picture(8 * w, 8 * h)
        for i in range(min(w * h, len(T) - first)): c.tile(T[first + i], 8 * (i % w), 8 * (i // w))
        return c

    def figures(self):
        """[(number, name, poses, first file, tiles a pose)]. The names and counts are the developers'; the count of large effects is not one of poses, so
        the first file of the next figure ends the list too."""
        out = []; p = self.FIGURE_NAMES; first = sorted({self.u(self.FIGURES + 3 * self.b[p + 6 * k]) for k in range(151)}) + [0x7E8]
        for k in range(151):
            i, n, name, _japanese = struct.unpack_from('<BBHH', self.b, p + 6 * k); base, t = struct.unpack_from('<HB', self.b, self.FIGURES + 3 * i); n = min(n, min((x for x in first if x > base), default=base + 1) - base - 1); out.append((i, self.string(0x320000 + name).decode('ascii'), n, base, t))
        return out

    def figure_image(self, base, n, t):
        w = {1: 1, 4: 2, 7: 7, 8: 4, 10: 5, 16: 4, 24: 6, 48: 8, 64: 8}.get(t, 2); h = -(-t // w); c = Picture(8 * w * n, 8 * h)
        for k in range(n):
            for i, x in enumerate(tiles(self.raw(base + 1 + k, 32 * t))): c.tile(x, 8 * (w * k + i % w), 8 * (i // w))
        return c, colours(self.raw(base, 32))

    def monster_image(self, i):
        """Rows 202 to 206 are members of the party, pictures 200 on in groups of 14."""
        r = self.row('monster_pictures', i)
        if r['picture'] < 0x400: _p, d, _q = self.part_at(r['picture']); return self.block(tiles(d), 2, 3), colours(self.raw(0x20D + (r['picture'] - 0x200) // 14 * 14, 32))
        return self.block(tiles(self.raw(r['picture'] + 1, 32 * r['width'] * r['height'])), r['width'], r['height']), colours(self.raw(r['picture'], 32))

    def part_at(self, i):
        """Tiles and colours of a list entry: u16 place in the same bank, u16 length."""
        p = self.asset_at(i); q = (p & ~0xFFFF) + self.u(p); return p, self.b[q:q + self.u(p + 2)], q

    def party_image(self, g):
        c = Picture(24 * 13, 24)
        for k in range(13):
            _p, d, _q = self.part_at(0x200 + 14 * g + k); w = {0xC0: 2, 0x120: 3}[len(d)]
            for i, t in enumerate(tiles(d)): c.tile(t, 24 * k + 8 * (i % w), 8 * (i // w))
        q = self.asset_at(0x200 + 14 * g + 13) if g < self.PALETTE_GROUPS else self.part_at(0x200 + 14 * g)[2] - 32; return c, colours(self.b[q:q + 32])

    def portrait(self, k):
        p, d, _q = self.part_at(0xA + k); q = (p & ~0xFFFF) + self.u(p + 4); return self.block(tiles(d), 3, 3), colours(self.b[q:q + 32])

    def scene(self, k):
        T = tiles(self.unpacked(0x3000 + 3 * k)); v = struct.unpack('<377H', self.unpacked(0x3002 + 3 * k)[:754]); c = Picture(232, 104)
        for i, x in enumerate(v): c.cell(T, x & ~0x1E00, 8 * (i % 29), 8 * (i // 29), 0x180)
        return c, colours(self.raw(0x3001 + 3 * k, 32))


class Sound(Media):
    """The driver of segment 6000 (play 360BB4, a tick 360141, commands 360443). Eight tracks, two for each of the four voices of the console: 0 to 3 are music
    (songs 151 on), 4 to 7 sounds, which silence the music's voice while they play. A song is a list of u8 track, u16 place, closed by FF."""
    SONGS, NSONGS, PITCHES, WAVES, NWAVES = 0x360D31, 207, 0x36106D, 0x361123, 106
    LENGTH = {0xF9: 2, 0xF8: 1, 0xF6: 1, 0xF5: 1, 0xF4: 0, 0xF3: 0, 0xF2: 0, 0xF1: 0, 0xF0: 0}      # arguments; FE = jump (u16); FF and FA to FD, F7 = end
    TICKS = 3072000 / 40704 * 75 / 76                                         # screens a second, and every 76th does nothing (360150)

    def song(self, i):
        """(place, segment, [(track, place)])"""
        o, seg = struct.unpack_from('<2H', self.b, self.SONGS + 4 * i); base = self.place(0, seg); p = base + o; out = []
        while self.b[p] != 0xFF: out.append((self.b[p], base + self.u(p + 1))); p += 3
        return base + o, base, out

    def track(self, p, base):
        """([(place, kind, values)], [(first, end)]). Kinds: note (number, ticks), off, hold (ticks), pitch (register, left, right, ticks), wave, volume, jump, end, other. A jump is followed to places not yet read."""
        b = self.b; out = []; seen = {}; mode = 0; start = p; parts = []
        while True:
            if p in seen: out.append((p, 'loop', (seen[p],))); parts.append((start, p)); break
            seen[p] = len(out); c = b[p]
            if c < 0xD0:
                if mode == 1: x = c << 4 | b[p + 1] >> 4; out.append((p, 'pitch', (x, b[p + 1] & 15, b[p + 1] & 15, b[p + 2]))); p += 3
                elif mode == 2: out.append((p, 'pitch', ((c & 7) << 8 | b[p + 1], b[p + 2] >> 4, b[p + 2] & 15, b[p + 3]))); p += 4
                else: out.append((p, 'off' if c == 0x60 else 'hold' if c > 0x60 else 'note', (c, b[p + 1]))); p += 2
            elif c < 0xE0: out.append((p, 'volume', (c & 15,))); p += 1
            elif c < 0xF0: n = 4 if c & 15 else 2; out.append((p, 'other', (c,) + tuple(b[p + 1:p + 1 + n]))); p += 1 + n
            elif c == 0xFE:
                q = base + self.u(p + 1); out.append((p, 'jump', (q,))); parts.append((start, p + 3)); p = start = q
                if p in seen: out.append((p, 'loop', (seen[p],))); break
            elif c not in self.LENGTH: out.append((p, 'end', ())); parts.append((start, p + 1)); break
            else:
                n = self.LENGTH[c]; mode = {0xF0: 1, 0xF1: 0, 0xF2: 2}.get(c, mode); out.append((p, 'wave' if c == 0xF6 else 'other', (b[p + 1],) if c == 0xF6 else (c,) + tuple(b[p + 1:p + 1 + n]))); p += 1 + n
        return out, parts

    def key(self, register):
        """MIDI key of a pitch register: 32 steps of a wave at 3072000 / (2048 - register) steps a second."""
        return round(69 + 12 * math.log2(3072000 / (2048 - min(register, 2047)) / 32 / 440))

    def midi(self, i):
        chunks = []; var = lambda n: bytes([n >> k & 127 | (128 if k else 0) for k in (21, 14, 7, 0) if n >> k or not k])
        for t, p in self.song(i)[2]:
            ev = []; now = 0; on = None; volume = 15; ch = t & 7; noise = False
            def stop():
                if on is not None: ev.append((now, bytes((0x80 | (9 if noise and ch & 3 == 3 else ch), on, 0))))
            for _p, kind, v in self.track(p, self.song(i)[1])[0]:
                if kind == 'volume': volume = v[0]
                if kind == 'wave':
                    stop(); on = None; noise = ch & 3 == 3 and v[0] >= 128
                    if not noise: ev.append((now, bytes((0xC0 | ch, v[0] & 127))))
                if kind == 'note': stop(); on = v[0] & 127 if noise else max(0, min(127, self.key(self.u(self.PITCHES + 2 * v[0])))); ev.append((now, bytes((0x90 | (9 if noise else ch), on, 8 + volume * 7))))
                if kind == 'pitch':
                    k = max(0, min(127, self.key(v[0]))) if v[1] + v[2] else None
                    if k != on:
                        stop(); on = k
                        if k is not None: ev.append((now, bytes((0x90 | (9 if noise else ch), k, 8 + max(v[1:3]) * 7))))
                if kind == 'off': stop(); on = None
                if kind in ('note', 'pitch', 'off', 'hold'): now += v[-1] or 256
            stop(); d = b''; last = 0
            for at, m in ev: d += var(at - last) + m; last = at
            chunks.append(d + b'\0\xFF\x2F\0')
        tempo = b'\0\xFF\x51\3' + int(48 / self.TICKS * 1e6).to_bytes(3, 'big') + b'\0\xFF\x2F\0'; return b'MThd' + struct.pack('>I3H', 6, 1, len(chunks) + 1, 48) + b''.join(b'MTrk' + struct.pack('>I', len(d)) + d for d in [tempo] + chunks)

    def wave(self, k):
        """One wave: 32 steps of 0 to 15, the low half of a byte first; here a second of it at 375 Hz."""
        d = [x for c in self.b[self.WAVES + 16 * k:self.WAVES + 16 * k + 16] for x in (c & 15, c >> 4)]; s = bytes(8 + 15 * v for v in d) * 375; return b'RIFF' + struct.pack('<I', 36 + len(s)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, 12000, 12000, 1, 8) + b'data' + struct.pack('<I', len(s)) + s


def checks(r):
    out = []; say = lambda *a: out.append(a); L = [r.look(k) for k in sorted({r.row('maps', m)['look'] for m in maps(r)})]
    say('looks of maps whose squares name only tiles they have', sum(max(v & 511 for v in struct.unpack('<1024H', r.raw(x[3], 2048))) < len(r.unpacked(x[2])) // 32 for x in L), len(L))
    n = 0
    for i in range(224): x = r.row('monster_pictures', i); a, z = r.asset_at(x['picture']), r.asset_at(x['picture'] + 1); n += z - a == 32
    say('pictures of monsters whose tiles follow their 16 colours', n, 224)
    F = r.figures(); say('figures whose poses lie one after the other', sum(all(r.asset_at(b + 2 + k) - r.asset_at(b + 1 + k) == 32 * t for k in range(n - 1)) for _i, _s, n, b, t in F), len(F))
    say('battle scenes whose tiles and screen end where another file begins', sum(r.exact(0x3000 + 3 * k) and r.exact(0x3002 + 3 * k) for k in range(21)), 21)
    P = []; H = {}; W = set()
    for i in range(r.NSONGS):
        at, base, T = r.song(i); H[at] = at + 3 * len(T) + 1
        for _t, p in T: L, parts = r.track(p, base); P += parts; W |= {v[0] for _p, k, v in L if k == 'wave' and v[0] < 128}
    A = sorted(set(P) | set(H.items())); say('parts of songs that end where the next begins, or one FF before it, or at the end of a bank', sum(e == q or e + 1 == q and r.b[e] == 0xFF or a >> 16 != q >> 16 for (a, e), (q, _z) in zip(A, A[1:])) + 1, len(A)); say('waves that songs name and that exist', sum(w < r.NWAVES for w in W), len(W))
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true')
    kinds = ('maps', 'worlds', 'figures', 'monsters', 'party', 'portraits', 'scenes', 'effects', 'songs', 'waves')
    for k in kinds: A.add_argument('--' + k, action='store_true')
    a = A.parse_args(); r = Sound(a.rom)
    if a.check:
        for name, n, of in checks(r): print('%-70s %d of %d' % (name, n, of))
    want = [k for k in kinds if a.all or getattr(a, k)]
    if want and not a.out: A.error('--out DIR is needed')
    def save(kind, name, c, pal, clear=True):
        d = os.path.join(a.out, kind); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name + '.png'), 'wb') as f: f.write(c.png(pal, clear))
    def write(kind, name, data):
        d = os.path.join(a.out, kind); os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, name), 'wb') as f: f.write(data)
    for k in want:
        if k == 'maps':
            for m in maps(r): save(k, '%03d' % m, *r.map_image(m), False)
        if k == 'worlds':
            for i in range(3): save(k, str(i), *r.world_image(i), False)
        if k == 'figures':
            for i, name, n, base, t in r.figures(): save(k, '%03d_%s' % (i, name), *r.figure_image(base, n, t))
        if k == 'monsters':
            for i in range(224): save(k, '%03d' % i, *r.monster_image(i))
        if k == 'party':
            for i in range(17): save(k, '%02d' % i, *r.party_image(i))
        if k == 'portraits':
            for i in range(50): save(k, '%02d' % i, *r.portrait(i))
        if k == 'scenes':
            for i in range(21): save(k, '%02d' % i, *r.scene(i))
        if k == 'effects':
            for i in range(0x4000, 0x4236, 2):
                if r.exact(i): T = tiles(r.unpacked(i)); save(k, '%X' % i, r.block(T, 16, max(1, -(-len(T) // 16))), colours(r.raw(i + 1, 32)))
        if k == 'songs':
            for i in range(r.NSONGS):
                if r.song(i)[2]: write(k, '%03d.mid' % i, r.midi(i))
        if k == 'waves':
            for i in range(r.NWAVES): write(k, '%03d.wav' % i, r.wave(i))
    return 0


if __name__ == '__main__': sys.exit(main())
