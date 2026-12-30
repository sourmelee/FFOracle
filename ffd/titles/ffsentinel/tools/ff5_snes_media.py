#!/usr/bin/env python3
"""Export FF5 SNES maps, sprites, monsters, backgrounds, songs and samples to local files.

  python3 -B tools/ff5_snes_media.py ROM --check                       # read everything exactly, write nothing
  python3 -B tools/ff5_snes_media.py ROM --out local/ff5_snes --all
  python3 -B tools/ff5_snes_media.py ROM --out DIR --maps 30 200       # single maps (no numbers: all 512, slow)
  python3 -B tools/ff5_snes_media.py ROM --out DIR --worlds --monsters --backgrounds --characters --npcs --effects
  python3 -B tools/ff5_snes_media.py ROM --out DIR --songs --samples   # MIDI, and WAV with loop points

Works for the Japanese ROM and RPGe (same data). The output is game content: keep it in local/, never commit it.
Formats and evidence: docs/games/ff5-snes-media.md. Standard library only.
"""
import argparse, os, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff5_rom import Rom, lzss

NOTE = (192, 144, 96, 64, 72, 48, 32, 36, 24, 16, 12, 8, 6, 4, 3)                # ticks, driver table 0x192F
SPC_LEN = (1, 2, 1, 2, 2, 3, 0, 3, 0, 2, 0, 1, 0, 0, 0, 0, 0, 0, 1, 0, 0, 1, 1, 1, 1, 1, 1, 1, 1, 0,
           1, 0, 0, 1, 2, 1, 2, 2, 1, 3, 2, 2, 0, 0, 0, 0)                       # operand bytes of D2-FF, 0x1887
MAPS, TILEMAPS = 512, 324


def png(path, w, h, rows, palette=None, alpha0=False):
    """rows: bytes per line, 8-bit indexed when a palette is given, else RGB."""
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    out = b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 3 if palette else 2, 0, 0, 0))
    if palette:
        out += chunk(b'PLTE', b''.join(bytes(c) for c in palette))
        if alpha0:
            out += chunk(b'tRNS', bytes(0 if i % alpha0 == 0 else 255 for i in range(len(palette))))
    out += chunk(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in rows), 6)) + chunk(b'IEND', b'')
    with open(path, 'wb') as f:
        f.write(out)


def colours(b):
    v = struct.unpack('<%dH' % (len(b) // 2), b)
    return [tuple((c >> s & 31) * 255 // 31 for s in (0, 5, 10)) for c in v]


def tiles(b, bpp):
    """SNES planar tiles -> list of 8 rows of 8 colour numbers."""
    size = {2: 16, 3: 24, 4: 32}[bpp]; out = []
    for t in range(0, len(b) - size + 1, size):
        rows = []
        for y in range(8):
            p = [b[t + 2 * y], b[t + 2 * y + 1]]
            if bpp == 3: p.append(b[t + 16 + y])
            if bpp == 4: p += [b[t + 16 + 2 * y], b[t + 17 + 2 * y]]
            rows.append(bytes(sum((q >> (7 - x) & 1) << k for k, q in enumerate(p)) for x in range(8)))
        out.append(rows)
    return out


class Canvas:
    def __init__(self, w, h): self.w, self.h, self.rows = w, h, [bytearray(w) for _ in range(h)]
    def tile(self, t, x, y, base=0, hf=False, vf=False):
        for k in range(8):
            r = t[7 - k if vf else k]
            r = r[::-1] if hf else r
            self.rows[y + k][x:x + 8] = bytes(c and c + base for c in r) if base else r


def NPC_BLOCKS(i):
    """(first sprite, address, blocks of 0x200 bytes a sprite) of the group that field sprite i belongs to."""
    return next(q for q in ((0x67, 0x1B2A00, 4), (0x52, 0x1B0000, 1), (0x4B, 0x1AC800, 4), (0x32, 0x1A6400, 2), (0, 0x1A0000, 1)) if i >= q[0])


class Figures:
    """Whole poses of the people. Their poses share tiles (heads, feet), so the tiles alone, in a row, look cut into pieces.

    Battle (C1/7213, 723C): D4/B997 has six tile numbers for each pose, FF = none; D8/DE36 and DE4E have their places, two columns of
    three or, for the fallen member, three of two. Field (C0/24AC): C0/2A95 has 16 bytes a pose, four times x, y, tile, flips."""
    POSES, FIELD_POSES, LYING, PEOPLE, MAPS, JOB = 0x14B997, 0x2A95, (0, 1, 2, 3, 4, 5), 0xE59C0, 512, 21
    NOT_WHOLE = 0x32, 0x36, 0x38, 0x3A                                       # in the field table too, but no whole figure

    def poses(self, first, count): return [self.b[self.POSES + 6 * k:self.POSES + 6 * k + 6] for k in range(first, first + count)]

    def posed(self, T, poses, more=0):
        c = Canvas(16 * len(poses) + more, 24)
        for n, pose in enumerate(poses):
            for k, t in enumerate(pose):
                if t != 0xFF: c.tile(T[t], n * 16 + (k & 1) * 8, (k >> 1) * 8)
        return c

    def character(self, who, job):
        """A member in battle: 11 poses of 16 x 24 and the fallen one, 24 x 16, side by side."""
        T = self.party_tiles(who, job); P = self.poses(0, 12); c = self.posed(T, P[:11], 24)
        for k, t in zip(self.LYING, P[11]): c.tile(T[t], 176 + k % 3 * 8, 8 + k // 3 * 8)
        return c, self.party_palette(who, job)

    def small(self, who, frog):
        """A member as Mini (10 poses) or Frog (8), in the colours of the Freelancer (C1/2638)."""
        return self.posed(self.small_tiles(frog), self.poses(12, 8 if frog else 10)), self.party_palette(who, self.JOB)

    def field_poses(self):
        """The different poses of a figure with 64 tiles (party, Mini, Frog), mirrored ones left out: four (x, y, tile, flip) each."""
        out = []; seen = set(); p = self.FIELD_POSES
        for f in [*range(4, 12), *range(0x10, 0x3C)]:
            q = [(x, (y + 4) & 255, t, a & 0xC0) for x, y, t, a in (self.b[p + 16 * f + 4 * k:p + 16 * f + 4 * k + 4] for k in range(4))]
            key = tuple((t, a) for _x, _y, t, a in q); twin = tuple((key[k][0], key[k][1] ^ 0x40) for k in (1, 0, 3, 2))
            if f not in self.NOT_WHOLE and key not in seen and twin not in seen: seen.add(key); out.append(q)
        return out

    def npc(self, i):
        """Frames of field sprite i, 16 x 16; of 0x4B to 0x51 (Mini, Frog, party), which share tiles, the poses."""
        T = self.npc_tiles(i)
        if 0x4B <= i <= 0x51:
            F = self.field_poses(); c = Canvas(256, 16 * -(-len(F) // 16))
            for n, f in enumerate(F):
                for x, y, t, a in f: c.tile(T[t], n % 16 * 16 + x, n // 16 * 16 + y, 0, a & 0x40, a & 0x80)
            return c
        c = Canvas(len(T) * 4, 16)
        for k, t in enumerate(T): c.tile(t, k // 4 * 16 + (k & 1) * 8, (k % 4 >> 1) * 8)
        return c

    def npc_palette(self, i):
        """The 16 colours that sprite i has most often on the maps (bits 0-1 of byte 6 of an NPC)."""
        if not hasattr(self, '_worn'):
            self._worn = {}
            for m in range(self.MAPS):
                for q in range(self.u(self.PEOPLE + 2 * m), self.u(self.PEOPLE + 2 * m + 2), 7): r = self.b[self.PEOPLE + q:self.PEOPLE + q + 7]; k = r[2], r[6] & 3; self._worn[k] = self._worn.get(k, 0) + 1
        return self.npc_colours(-max([(v, -q) for (s, q), v in self._worn.items() if s == i], default=(0, 0))[1])


    LOOKS = 8, 9, 10, 11, 12, 0x22, 0x21, 15                                  # C0/4000: the pose of one who always moves in his place, by the way he looks

    def person_pose(self, kind, look):
        """The pose (C0/2A95) in which one stands on entering: byte 5 of his record says how he moves, bits 5 to 7 of byte 6 the way he looks (C0/39DC, 3F47): up, right, down, left, then poses of their own."""
        if kind & 0x70 not in (0, 0x50): return self.LOOKS[look >> 5]
        p = 2 * (look >> 5); return p + 0x40 if p < 8 and kind & 0x70 == 0x50 else p

    def person(self, sprite, kind, look):
        """(upper half, lower half), 16 x 8 each, of one of the people as he stands."""
        T = self.npc_tiles(sprite); at = self.FIELD_POSES + 16 * self.person_pose(kind, look); half = Canvas(16, 8), Canvas(16, 8)
        for k in range(4):
            t, a = self.b[at + 4 * k + 2:at + 4 * k + 4]
            if t < len(T): half[k >> 1].tile(T[t], 8 * (k & 1), 0, 0, a & 0x40, a & 0x80)
        return half

    def people_planes(self, m, there=None):
        """({(4, priority): plane}, colours from 128 on) with the people of a map, three dots above their square (C0/3B18). ``there``: which of them, None or True for all. Bits 3 and 4 of the look give the upper and the lower half
        their priority, bits 0 to 2 the colours (C0/3EE9, 3F0A)."""
        planes = {(4, 2): Canvas(1024, 1024), (4, 3): Canvas(1024, 1024)}; a, z = self.u(self.PEOPLE + 2 * m), self.u(self.PEOPLE + 2 * m + 2)
        rows = [self.b[self.PEOPLE + q:self.PEOPLE + q + 7] for q in range(a, z, 7)]
        for i, r in reversed(list(enumerate(rows))):                                                          # the first one stands before the others
            if there not in (None, True) and not there[i]: continue
            x0, y0, look = 16 * (r[3] & 63), 16 * (r[4] & 63) - 3, r[6]
            for n, half in enumerate(self.person(r[2], r[5], look)):
                c = planes[4, 2 + (look >> 3 + n & 1)].rows; other = planes[4, 3 - (look >> 3 + n & 1)].rows
                for y, line in enumerate(half.rows, y0 + 8 * n):
                    if 0 <= y < 1024:
                        for x, v in enumerate(line, x0):
                            if v and x < 1024: c[y][x] = 128 + 16 * (look & 7) + v; other[y][x] = 0
        return planes, [c for p in range(8) for c in (list(self.npc_colours(p)) + [(0, 0, 0)] * 16)[:16]]


class Media(Figures, Rom):
    # -- field maps -------------------------------------------------------------------------------
    def header(self, m): return self.b[0xE9C00 + 26 * m:0xE9C00 + 26 * m + 26]

    def layer(self, i):
        """Tilemap i (0-based) as 4,096 bytes; -1 = the blank tile 1."""
        if i < 0: return b'\x01' * 4096
        if not hasattr(self, '_tm'): self._tm = self.tilemaps()
        a = self._tm[i]
        return bytes([self.b[a]]) * 4096 if self.b[a] else lzss(self.b, a)[0]

    def map_tiles(self, h):
        """Tiles of layers 1-2 (768, 4 bit) and layer 3 (256, 2 bit), with the first frame of animated tiles."""
        b = self.b; w = lambda k: h[k] | h[k + 1] << 8
        sets = (h[9] & 63, w(9) >> 6 & 63, w(10) >> 4 & 63); g = bytearray()
        for k in sets:
            a = 0x1C2E24 + self.u(0x1C2D84 + 4 * k, 4); g += b[a:a + 0x2000]
        a = 0x1C0024 + self.u(0x1C0000 + 2 * (w(10) >> 10 & 63)); g3 = bytearray(b[a:a + 0x1000])
        if not h[4] & 0x80:
            r = 0x9D9B + 36 * (h[8] & 63)
            for k in range(12):
                src = 0x1F0000 + (self.u(r + 12 + 2 * k) + (0x9B00 if b[r + k] & 0x80 else 0) & 0xFFFF)
                if k < 8: g[0x5C00 + 128 * k:0x5C80 + 128 * k] = b[src:src + 128]
                else: g3[0xF00 + 64 * (k - 8):0xF40 + 64 * (k - 8)] = b[src:src + 64]
        return tiles(bytes(g), 4), tiles(bytes(g3), 2)

    def tileset(self, m):
        """The 256 tiles that layers 1 and 2 of a map can place, with its graphics and palette: 16 x 16 tiles of 16 pixels."""
        h = self.header(m); T = self.map_tiles(h)[0]; ts = struct.unpack('<1024H', lzss(self.b, 0xF0000 + self.u(0xF0000 + 2 * (h[8] & 63)))[0]); c = Canvas(256, 256)
        for t in range(256):
            for q in range(4):
                e = ts[t + 256 * q]; c.tile(T[(e & 0x3FF) % len(T)], t % 16 * 16 + (q & 1) * 8, t // 16 * 16 + (q >> 1) * 8, (e >> 10 & 7) * 16, e & 0x4000, e & 0x8000)
        return c, colours(self.b[0x3BB00 + 256 * h[0x16]:0x3BC00 + 256 * h[0x16]])

    def map_image(self, m, people=None):
        """1024 x 1024 RGB rows: three layers, priorities and colour arithmetic as the PPU does them. ``people``: which of the map's people to draw among them (a truth value for each, or True for all)."""
        b = self.b; h = self.header(m); T4, T2 = self.map_tiles(h)
        pal = colours(b[0x3BB00 + 256 * h[0x16]:0x3BB00 + 256 * h[0x16] + 256])
        ts = lzss(b, 0xF0000 + self.u(0xF0000 + 2 * (h[8] & 63)))[0]; ts = struct.unpack('<1024H', ts)
        v = int.from_bytes(h[12:16], 'little'); maths, main, sub = b[0x5BB8 + 3 * (h[4] & 63):][:3]; main |= 1
        planes = {}
        for l in range(3):
            if not (main | sub) >> l & 1: continue
            T = T2 if l == 2 else T4; step = 4 if l == 2 else 16; M = self.layer((v >> 10 * l & 0x3FF) - 1); cache = {}
            c = [Canvas(1024, 1024), Canvas(1024, 1024)]
            for i, t in enumerate(M):
                for q in range(4):
                    e = ts[t + 256 * q]
                    if e not in cache:
                        g = T[(e & 0x3FF) % len(T)]; p = (e >> 10 & 7) * step
                        g = g[::-1] if e & 0x8000 else g
                        cache[e] = [bytes(x and x + p for x in (r[::-1] if e & 0x4000 else r)) for r in g]
                    x = (i & 63) * 16 + (q & 1) * 8; y = (i >> 6) * 16 + (q >> 1) * 8; dst = c[e >> 13 & 1].rows
                    for k, r in enumerate(cache[e]): dst[y + k][x:x + 8] = r
            planes[l, 0], planes[l, 1] = c
        if people: more, own = self.people_planes(m, people); planes.update(more); pal = (list(pal) + [(0, 0, 0)] * 128)[:128] + own; main |= 16
        order = [k for k in ((2, 1), (4, 3), (0, 1), (1, 1), (4, 2), (0, 0), (1, 0), (2, 0)) if k in planes]; solid = bytes([0]) + b'\xff' * 255; out = []
        def screen(mask, y):
            """(colour, layer) per pixel, layer 5 = backdrop."""
            col = 0; lay = 0; done = 0
            for l, p in order:
                if mask >> l & 1:
                    r = planes[l, p].rows[y]; o = int.from_bytes(r.translate(solid), 'big') & ~done
                    col |= int.from_bytes(r, 'big') & o; lay |= (int.from_bytes(bytes([l + 1]) * 1024, 'big')) & o; done |= o
            return col.to_bytes(1024, 'big'), lay.to_bytes(1024, 'big')
        seen = {}
        for y in range(1024):
            a, la = screen(main, y); s, ls = screen(sub, y); row = bytearray()
            for key in zip(a, la, s, ls):
                q = seen.get(key)
                if q is None:
                    c, l, d, k = key; q = pal[c]
                    if k and maths >> (l - 1 if l else 5) & 1 and not (l == 5 and c < 192):                  # sprites of the first four palettes are left alone
                        q = [x - z if maths & 0x80 else x + z for x, z in zip(q, pal[d])]
                        q = [x // 2 for x in q] if maths & 0x40 else q
                        q = [max(0, min(255, x)) for x in q]
                    q = seen[key] = bytes(q)
                row += q
            out.append(row)
        return out

    # -- world maps -------------------------------------------------------------------------------
    def world_row(self, w, y):
        """One row of 256 tiles and its end: C0 + n repeats, 0C 1C 2C stand for three tiles of a mountain."""
        x = 256 * w + y; v = self.u(0xFE000 + 2 * x); p = v + (0x80000 if x >= 0x400 and v < 0x8000 else 0x70000); out = bytearray()
        while len(out) < 256:
            c = self.b[p]
            if c >= 0xC0: out += self.b[p + 1:p + 2] * (c - 0xBF); p += 2
            elif c in (0x0C, 0x1C, 0x2C): out += bytes((c, c + 1, c + 2)); p += 1
            else: out.append(c); p += 1
        return bytes(out), p

    def world_image(self, w):
        b = self.b; g = b[0x4BBB + w]; s = b[0x5739 + w]; attr = b[0xFF9C0 + 256 * g:0xFF9C0 + 256 * g + 256]
        raw = b[0x1B8000 + 0x2000 * g:0x1BA000 + 0x2000 * g]
        T = [[bytes(((raw[32 * t + 4 * y + x // 2] >> 4 * (x & 1) & 15) | attr[t]) for x in range(8)) for y in range(8)] for t in range(256)]
        q = b[0xFF0C0 + 0x300 * s:0xFF3C0 + 0x300 * s]; rows = []
        for y in range(256):
            r = self.world_row(w, y)[0]
            for half in (0, 2):
                n = [q[192 * (half + k) + t] for t in r for k in (0, 1)]
                rows += [b''.join(T[t][k] for t in n) for k in range(8)]
        return rows, colours(b[0xFFCC0 + 256 * s:0xFFDC0 + 256 * s]) * 2

    # -- battle pictures --------------------------------------------------------------------------
    def monster(self, i):
        """(canvas, palette, start, end). Record at D4/B180: graphics / 8 + 3-bit flag, palette, size, outline."""
        b = self.b; r = b[0x14B180 + 5 * i:0x14B185 + 5 * i]; w = r[0] << 8 | r[1]; three = w >> 15; at = 0x150000 + (w & 0x7FFF) * 8
        big = r[2] >> 7; n = 16 if big else 8; form = 0x100000 + self.u(0x10D002 if big else 0x10D000) + r[4] * (32 if big else 8)
        cells = [(x, y) for y in range(n) for x in range(n)
                 if (self.u(form + 2 * y) >> 15 - x if big else b[form + y] >> 7 - x) & 1]
        size = 24 if three else 32; end = at + size * len(cells); c = Canvas(8 * n, 8 * n)
        for (x, y), t in zip(cells, tiles(b[at:end], 3 if three else 4)): c.tile(t, 8 * x, 8 * y)
        p = 0xED000 + 16 * ((r[2] & 3) << 8 | r[3])
        return c, colours(b[p:p + (16 if three else 32)]), at, end

    def background(self, i):
        """256 x 160 battle background. Record at D4/BA21: graphics, 2 palettes, tilemap, 2 flip maps, 2 colour cycles."""
        b = self.b; r = b[0x14BA21 + 8 * i:0x14BA29 + 8 * i]
        g = lzss(b, self.u(0x184196 + 3 * r[0], 3) - 0xC00000)[0]; at = self.u(0x184157 + 3 * r[0], 3) - 0x7FC000
        T = tiles(g[at:at + 0x1000].ljust(0x1000, b'\0'), 4); p = 0x140000 + self.u(0x14C86D + 2 * r[3]); cells = []
        while len(cells) < 640:
            c = b[p]; p += 1
            if c != 0xFF: cells.append(c); continue
            c, v, d = b[p:p + 3]; p += 3; n = c & 63
            cells += [v, d] * n if c & 0x80 else [(v - d * k if c & 0x40 else v + d * k) & 255 for k in range(n)]
        def flips(k):
            if r[k] == 0xFF: return bytes(80)
            q = 0x140000 + self.u(0x14C736 + 2 * r[k]); f = bytearray()
            while len(f) < 80:
                if b[q]: f.append(b[q]); q += 1
                else: f += bytes(b[q + 1]); q += 2
            return f
        H, V = flips(4), flips(5); c = Canvas(256, 160)
        for n, v in enumerate(cells[:640]):
            bit = 7 - (n & 7)
            c.tile(T[v & 127], n % 32 * 8, n // 32 * 8, 16 if v & 0x80 else 0, H[n >> 3] >> bit & 1, V[n >> 3] >> bit & 1)
        return c, colours(b[0x14BB31 + 32 * r[1]:0x14BB51 + 32 * r[1]]) + colours(b[0x14BB31 + 32 * r[2]:0x14BB51 + 32 * r[2]])

    def party_tiles(self, who, job):
        """48 tiles of the job (D2/0000 + 0x8400 who + 0x600 job) and six of the fallen member (D4/9400 + 0xC0 who; C1/24A3)."""
        a = 0x120000 + 0x8400 * who + 0x600 * job; z = 0x149400 + 0xC0 * who; return tiles(self.b[a:a + 0x600] + self.b[z:z + 0xC0], 4)

    def party_palette(self, who, job): p = 0x14A3C0 + 0x2C0 * who + 32 * job; return colours(self.b[p:p + 32])

    def small_tiles(self, frog): a = 0x149B50 if frog else 0x1497C0; return tiles(self.b[a:a + 0x390], 3)             # C1/2680

    def npc_tiles(self, i):
        """Tiles of field sprite i. Five groups with 1, 2 or 4 blocks of 0x200 bytes (C0/3DAA)."""
        first, at, n = NPC_BLOCKS(i); a = at + (i - first) * 0x200 * n; return tiles(self.b[a:a + 0x200 * n], 4)

    def npc_colours(self, p): return colours(self.b[0x1FFC00 + 32 * p:0x1FFC20 + 32 * p])

    # -- battle animations ------------------------------------------------------------------------
    def script_at(self, i): return 0x190000 + self.u(0x197D42 + 2 * i)
    def frame_at(self, f): return 0x190000 + self.u(0x19B35E + 2 * f)

    def animation(self, i):
        """(size, frames in order of first use, [(command, operands)], end). Script i of the table D9/7D42."""
        if not hasattr(self, '_ops'):
            from ff5_rom import data
            self._ops = {int(o['op'], 16): o['operands'] for o in data('data/ff5_snes_animation_commands.json')['ops']}
        b = self.b; p = self.script_at(i); size = b[p] & 63; bank = (b[p + 2] & 31) << 7; p += 3
        frames = []; code = []; loop = 1; sizes = {}
        while b[p] != 0xFF:
            c = b[p]; n = self._ops[c] if c >= 0x80 else 0; code.append((c, b[p + 1:p + 1 + n]))
            if c == 0xCA: loop = max(1, b[p + 1])
            if c == 0xCB: loop = 1
            if c == 0xC3: size = b[p + 1] & 63
            if c < 0x80:
                for k in range(loop):
                    if bank + c + k not in sizes: sizes[bank + c + k] = size; frames.append(bank + c + k)
            p += 1 + n
        return [(f, b[0x1B31C + 2 * sizes[f]], b[0x1B31D + 2 * sizes[f]]) for f in frames], code, p + 1

    def frame_cells(self, f, w, h):
        """Cells of 16 x 16 as (tile or None, flips), and the end. A byte below 0x80 is one cell, otherwise a run follows."""
        p = self.frame_at(f); out = []
        while len(out) < w * h:
            v = self.b[p]; n = 1; p += 1
            if v & 0x80: n = self.b[p]; p += 1
            out += [(None if v & 31 == 31 else (v & 31) + k, v >> 5 & 3) for k in range(n)]
        return out[:w * h], p

    def effect(self, i):
        """Frame strip of spell i, or None (summons and a few others use their own code). Table D8/38EC."""
        b = self.b; r = b[0x1838EC + 5 * i:0x1838F1 + 5 * i]; script = r[2] | (r[1] & 0x80) << 1
        if r[0] >> 5 > 3 or script >= 262 or r[4] == 0xFF: return None
        s = 0x10DF68 + 12 * (0, 3, 4, 2)[r[0] >> 5]; lst = self.u(s, 3) - 0xC00000 + 64 * (r[0] & 31); gfx = self.u(s + 4, 3) - 0xC00000
        T = []
        for k in range(b[s + 10]):
            e = b[lst + 2 * k] << 8 | b[lst + 2 * k + 1]; t = tiles(b[gfx + (e & 0x7FF) * 24:gfx + (e & 0x7FF) * 24 + 24], 3)[0]
            t = t[::-1] if e & 0x8000 else t; T.append([q[::-1] for q in t] if e & 0x4000 else t)
        T += [[bytes(8)] * 8] * (128 - len(T)); fr = self.animation(script)[0]
        if not fr: return None
        W = max(w for _f, w, _h in fr) * 16; H = max(h for _f, _w, h in fr) * 16; c = Canvas(W * len(fr), H)
        for n, (f, w, h) in enumerate(fr):
            for k, (t, flip) in enumerate(self.frame_cells(f, w, h)[0]):
                if t is None or t > 31: continue
                for q in range(4):
                    x = (q & 1) ^ (flip & 1); y = (q >> 1) ^ (flip >> 1)
                    c.tile(T[(t & 7) * 2 + (t >> 3) * 32 + (q & 1) + (q >> 1) * 16], n * W + k % w * 16 + x * 8, k // w * 16 + y * 8, 0, flip & 1, flip >> 1)
        return c, colours(b[0x11A3A0 + 16 * (r[1] & 0x7F):0x11A3B0 + 16 * (r[1] & 0x7F)])

    # -- sound ------------------------------------------------------------------------------------
    def blob(self, table, i):
        a = self.u(table + 3 * i, 3) - 0xC00000; return a, self.b[a + 2:a + 2 + self.u(a)]

    def song(self, i):
        """(data, channel offsets). Header: start, 8 channel addresses, end, relative to a base."""
        d = self.blob(0x43B97, i)[1]; w = struct.unpack('<10H', d[:20])
        return d, [x - w[0] + 20 & 0xFFFF for x in w[1:9]], w[0]

    def song_cover(self, i):
        """Follow every jump; True when each byte belongs to exactly one command."""
        d, heads, base = self.song(i); seen = {}; todo = list(heads)
        while todo:
            p = todo.pop()
            while p < len(d) and p not in seen:
                c = d[p]; n = 1 + (SPC_LEN[c - 0xD2] if c >= 0xD2 else 0); seen[p] = n
                if c in (0xF9, 0xFA, 0xFB): todo.append((d[p + n - 2] | d[p + n - 1] << 8) - base + 20 & 0xFFFF)
                if c in (0xF2, 0xFA) or c >= 0xFC: break
                p += n
        q = 20
        for p in sorted(seen):
            if p != q: return False
            q += seen[p]
        return q == len(d)

    def song_midi(self, i, loops=2):
        d, heads, base = self.song(i); tracks = []; tempo = []
        for ch, start in enumerate(heads):
            p = start; t = 0; octave = 5; trans = 0; ev = []; stack = []; held = None; back = {}; steps = 0
            mch = ch if ch < 9 else ch + 1
            while p < len(d) and steps < 200000:
                steps += 1; c = d[p]; a = d[p + 1:p + 4]
                if c < 0xD2:
                    n, dur = divmod(c, 15); p += 1; dur = NOTE[dur]
                    if n != 12 and held is not None: ev.append((t, 0, bytes((0x80 | mch, held, 0)))); held = None
                    if n < 12:
                        held = max(0, min(127, octave * 12 + n + trans + 12)); ev.append((t, 2, bytes((0x90 | mch, held, 100))))
                    t += dur; continue
                n = SPC_LEN[c - 0xD2]; target = (d[p + n - 1] | d[p + n] << 8) - base + 20 & 0xFFFF if n else 0; p += 1 + n
                if c == 0xE4: octave = a[0]
                elif c == 0xE5: octave += 1
                elif c == 0xE6: octave -= 1
                elif c == 0xE7: trans = a[0] - (a[0] & 128) * 2
                elif c == 0xE8: trans += a[0] - (a[0] & 128) * 2
                elif c == 0xEA:
                    n = a[0] if a[0] < 32 else max(0, self.u(0x43DAA + 32 * i + 2 * (a[0] - 32 & 15)) - 1) + 32   # sample number + 32
                    ev.append((t, 1, bytes((0xC0 | mch, n & 127))))
                elif c in (0xD2, 0xD3): ev.append((t, 1, bytes((0xB0 | mch, 7, a[n - 1] >> 1))))
                elif c in (0xD4, 0xD5): ev.append((t, 1, bytes((0xB0 | mch, 10, 127 - (a[n - 1] >> 1)))))
                elif c in (0xF3, 0xF4): tempo.append((t, max(1, a[n - 1])))
                elif c == 0xF0: stack.append([p, a[0], octave, 1])
                elif c == 0xF1 and stack:
                    s = stack[-1]
                    if s[1] and s[3] > s[1]: stack.pop()
                    elif not s[1] and s[3] >= loops: break
                    else: s[3] += 1; p = s[0]; octave = s[2]
                elif c == 0xF9 and stack and stack[-1][3] == a[0]: stack.pop(); p = target
                elif c == 0xFA:
                    back[p] = back.get(p, 0) + 1
                    if back[p] >= loops: break
                    p = target
                elif c == 0xF2 or c >= 0xFC: break
            if held is not None: ev.append((t, 0, bytes((0x80 | mch, held, 0))))
            tracks.append(ev)
        # the tick timer runs at 8000 / 36 Hz and a tick passes when an 8-bit sum of the tempo overflows
        return midi(tracks, [(t, 48 * 256 * 36e6 / 8000 / v) for t, v in tempo])

    def sample_wav(self, i):
        d = self.blob(0x43C6F, i)[1]; return wav(d, self.u(0x43CD8 + 2 * i))


def midi(tracks, tempo):
    """Standard MIDI file: 48 ticks to the quarter; tracks: [(tick, order, message)], tempo: [(tick, microseconds a quarter)]."""
    first = [(t, 0, b'\xff\x51\x03' + int(v).to_bytes(3, 'big')) for t, v in tempo]
    out = b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks) + 1, 48)
    for ev in [first] + tracks:
        t0 = 0; s = bytearray()
        for t, _k, m in sorted(ev, key=lambda e: e[:2]):
            n = t - t0; t0 = t; v = [n & 127]
            while n > 127: n >>= 7; v.insert(0, n & 127 | 128)
            s += bytes(v) + m
        s += b'\0\xff\x2f\0'; out += b'MTrk' + struct.pack('>I', len(s)) + s
    return out


def wav(d, start):
    """BRR blocks -> 16-bit WAV at 32 kHz; start: byte offset of the loop, used when the last block asks for one."""
    out = []; p1 = p2 = 0
    for k in range(0, len(d), 9):
        h = d[k]; shift = h >> 4; f = h >> 2 & 3
        for n in range(16):
            s = d[k + 1 + n // 2] >> (0 if n & 1 else 4) & 15; s -= (s & 8) * 2
            s = (s << shift) >> 1 if shift < 13 else (-2048 if s < 0 else 0)
            s += (0, p1 * 15 >> 4, (p1 * 61 >> 5) - (p2 * 15 >> 4), (p1 * 115 >> 6) - (p2 * 13 >> 4))[f]
            s = max(-32768, min(32767, s)); s = (s * 2 + 32768 & 0xFFFF) - 32768; p2, p1 = p1, s // 2; out.append(s)
    pcm = struct.pack('<%dh' % len(out), *out); fmt = struct.pack('<4sIHHIIHH', b'fmt ', 16, 1, 1, 32000, 64000, 2, 16)
    body = b'WAVE' + fmt + b'data' + struct.pack('<I', len(pcm)) + pcm
    if d[-9] & 2: body += b'smpl' + struct.pack('<15I', 60, 0, 0, 31250, 60, 0, 0, 0, 1, 0, 0, 0, start // 9 * 16, len(out) - 1, 0) + b'\0' * 4
    return b'RIFF' + struct.pack('<I', len(body)) + body


def checks(r):
    out = {}
    rows = [r.world_row(w, y)[1] for w in range(5) for y in range(256)]
    starts = [r.u(0xFE000 + 2 * i) + (0x80000 if i >= 0x400 and r.u(0xFE000 + 2 * i) < 0x8000 else 0x70000) for i in range(1280)]
    out['world map rows ending at the next'] = (sum(a == b for a, b in zip(rows, starts[1:])), 1279)
    span = sorted({r.monster(i)[2:] for i in range(384)})
    out['monster pictures without gap or overlap (D5/0000-D8/2DE8)'] = (1 + sum(a[1] == b[0] for a, b in zip(span, span[1:])), len(span))
    out['songs in which every byte belongs to one command'] = (sum(r.song_cover(i) for i in range(72)), 72)
    blobs = sorted((r.blob(t, i)[0], r.blob(t, i)[0] + 2 + len(r.blob(t, i)[1])) for t, n in ((0x43B97, 72), (0x43C6F, 35)) for i in range(n))
    out['songs and samples in contiguous blocks (4 areas)'] = (sum(a[1] == b[0] for a, b in zip(blobs, blobs[1:])), 103)
    out['samples made of whole 9-byte blocks with an end mark'] = (sum(len(d) % 9 == 0 and d[-9] & 1 for d in (r.blob(0x43C6F, i)[1] for i in range(35))), 35)
    starts = sorted({r.u(0x197D42 + 2 * i) for i in range(262)}); ends = {r.animation(i)[2] - 0x190000 for i in range(262)}
    out['animation scripts ending at the next (3 have a second part)'] = (sum(a in ends for a in starts[1:]), len(starts) - 1)
    known = {r.u(0x19B35E + 2 * i) for i in range(1700)}; fr = {f for i in range(262) for f in r.animation(i)[0]}
    out['animation frames ending where another starts'] = (sum(r.frame_cells(*f)[1] - 0x190000 in known for f in fr), len(fr))
    size = (0, 0, 0, 0, 0, 4, 1, 2, 4, 5, 4, 2, 2, 2, 2, 3); q = [r.u(0xE0000 + 2 * i) for i in range(922)] + [r.u(0xE0000 + 2 * 922)]; k = 0
    for a, z in zip(q, q[1:]):
        p = a
        while p < z and r.b[0xE0000 + p] != 0xF0 and r.b[0xE0000 + p] > 0xF0: p += size[r.b[0xE0000 + p] & 15] or 99
        k += a == z or (p < z and r.b[0xE0000 + p] == 0xF0 and (z - p) % 2 == 1)
    out['event trigger lists (conditions, event; F0; dialogue ids)'] = (k, 922)
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true')
    A.add_argument('--maps', nargs='*', type=int)
    kinds = ('worlds', 'monsters', 'backgrounds', 'characters', 'npcs', 'effects', 'songs', 'samples')
    for k in kinds: A.add_argument('--' + k, action='store_true')
    a = A.parse_args(); r = Media(a.rom)
    if r.gba: sys.exit('this tool reads the SNES edition')
    if a.check:
        for k, (x, n) in checks(r).items(): print('%-58s %d / %d' % (k, x, n))
    want = [k for k in kinds if a.all or getattr(a, k)]; maps = range(MAPS) if a.all or a.maps == [] else a.maps or ()
    if not want and not maps: return
    if not a.out: sys.exit('--out DIR is needed')
    def folder(k): p = os.path.join(a.out, k); os.makedirs(p, exist_ok=True); return p
    for k in want:
        d = folder(k)
        if k == 'worlds':
            for i in range(5): rows, p = r.world_image(i); png('%s/world%d.png' % (d, i), 4096, 4096, rows, p[:256])
        if k == 'monsters':
            for i in range(384): c, p, _a, _e = r.monster(i); png('%s/%03d.png' % (d, i), c.w, c.h, c.rows, p, 256)
        if k == 'backgrounds':
            for i in range(34):
                if i != 31: c, p = r.background(i); png('%s/%02d.png' % (d, i), c.w, c.h, c.rows, p)
        if k == 'characters':
            for i in range(110): c, p = r.character(i // 22, i % 22); png('%s/char%d_job%02d.png' % (d, i // 22, i % 22), c.w, c.h, c.rows, p, 16)
            for i in range(10): c, p = r.small(i >> 1, i & 1); png('%s/char%d_%s.png' % (d, i >> 1, ('mini', 'frog')[i & 1]), c.w, c.h, c.rows, p, 16)
        if k == 'npcs':
            for i in range(0x69): c = r.npc(i); png('%s/%02x.png' % (d, i), c.w, c.h, c.rows, r.npc_palette(i), 16)
        if k == 'effects':
            for i in range(18, 256):
                e = r.effect(i)
                if e: png('%s/spell%03d.png' % (d, i), e[0].w, e[0].h, e[0].rows, e[1], 8)
        if k == 'songs':
            for i in range(72): open('%s/song%02d.mid' % (d, i), 'wb').write(r.song_midi(i))
        if k == 'samples':
            for i in range(35): open('%s/sample%02d.wav' % (d, i + 1), 'wb').write(r.sample_wav(i))
        print(k, 'written to', d)
    for m in maps:
        png('%s/map%03d.png' % (folder('maps'), m), 1024, 1024, r.map_image(m))
    if maps: print(len(maps), 'map(s) written to', folder('maps'))


if __name__ == '__main__':
    main()
