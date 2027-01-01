#!/usr/bin/env python3
"""Export FF6 SNES maps, sprites, monsters, backgrounds, animation frames, portraits and windows as PNG.

  python3 -B tools/ff6_snes_media.py ROM --check                       # read everything exactly, write nothing
  python3 -B tools/ff6_snes_media.py ROM --out local/ff6_snes --all
  python3 -B tools/ff6_snes_media.py ROM --out DIR --maps 20 75        # single maps (no numbers: all 415, slow)

Works for the Japanese and the American cartridge. The output is game content: keep it in local/, never commit it.
Formats and evidence: docs/games/ff6-snes-media.md. Standard library only.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff6_rom import Rom
from ff5_snes_media import Canvas, colours, png, tiles

SIZES = 16, 32, 64, 128                                                      # C0/177A


def lz(b, p):
    """C0/046C: u16 length with itself, flag bytes (bit set = literal, low bit first), pairs: low 11 bits place in a 2 KiB ring from 0x7DE, high 5 bits length - 3."""
    end = p + (b[p] | b[p + 1] << 8); q = p + 2; ring = bytearray(0x800); r = 0x7DE; out = bytearray(); flags = 1
    while q < end:
        if flags == 1: flags = b[q] | 0x100; q += 1; continue
        if flags & 1:
            c = b[q]; q += 1; out.append(c); ring[r] = c; r = r + 1 & 0x7FF
        else:
            w = b[q] | b[q + 1] << 8; q += 2
            for k in range((w >> 11) + 3):
                c = ring[(w & 0x7FF) + k & 0x7FF]; out.append(c); ring[r] = c; r = r + 1 & 0x7FF
        flags >>= 1
    return bytes(out), q


# tiles 0-7 and 16-23 make four 16 x 16 sprites, the others stand alone
PORTRAIT = {**{n: ((n & 2) * 8 + (n & 1) * 8, (n & 4) * 4 + (n >> 4) * 8) for n in (*range(8), *range(16, 24))},
            8: (32, 0), 9: (32, 8), 10: (32, 16), 11: (32, 24), 12: (32, 32), 13: (0, 32), 14: (8, 32), 15: (16, 32), 24: (24, 32)}


class Media(Rom):
    MAPS, PORTRAITS, ATTACKS, PICTURES = 415, 19, 444, 416

    def tiles(self, b, depth):
        """Tiles of 8 x 8 colour numbers in the form of the edition; here SNES bit planes, 8 bytes for every bit."""
        return tiles(b, depth)

    @staticmethod
    def tile_size(depth): return 8 * depth

    # -- field maps -------------------------------------------------------------------------------
    def header(self, m): return self.cut(self.at(0x2D8F00) + 33 * m, 33)

    def map_info(self, m):
        """Header fields by name (evidence: C0/1CBF and the readers of 0520-0540)."""
        h = self.header(m); v = int.from_bytes(h[7:18], 'little'); f = lambda at, n: v >> at & (1 << n) - 1
        s = lambda c, at: SIZES[c >> at & 3]
        return {'place': h[0], 'flags': h[1], 'battle_background': h[2] & 0x7F, 'bg3_priority': h[2] >> 7, 'window': h[3], 'tile_properties': h[4], 'encounters': h[5] >> 7, 'unknown_5': h[5] & 0x7F, 'unknown_6': h[6],
                'graphics': [f(0, 7), f(7, 7), f(14, 7), f(21, 7)], 'bg3_graphics': f(28, 6), 'tilesets': [f(34, 7), f(41, 7)], 'tilemaps': [f(48, 10), f(58, 10), f(68, 10)], 'overlay': h[17],
                'offsets': [(0, 0), (h[18], h[19]), (h[20], h[21])], 'scroll': h[22], 'sizes': [(s(h[23], 6), s(h[23], 4)), (s(h[23], 2), s(h[23], 0)), (s(h[24], 6), s(h[24], 4))], 'waves': h[24] & 15,
                'palette': h[25], 'palette_animation': h[26], 'tile_animation': h[27] & 31, 'bg3_animation': h[27] >> 5, 'song': h[28], 'unknown_1D': h[29], 'edges': (h[30], h[31]), 'maths': h[32]}

    def pointer(self, table, base, i): return self.at(base) + self.u(self.at(table) + 3 * i, 3)

    def layer(self, i):
        """Tilemap i (1-based; 0 = empty), unpacked."""
        return lz(self.b, self.pointer(0x19CD90, 0x19D1B0, i))[0] if i else b''

    def tileset(self, i):
        """Tile formation: 256 tiles, for each quadrant 256 low bytes, then the same for the high bytes (C0/27DA)."""
        d = lz(self.b, self.pointer(0x1FBA00, 0x1E0000, i))[0]; return [[d[256 * q + t] | d[0x400 + 256 * q + t] << 8 for q in range(4)] for t in range(256)]

    def properties(self, i): return lz(self.b, self.at(0x19A800) + self.u(self.at(0x19CD10) + 2 * i))[0]

    def animated(self, i, frame=0):
        """16 blocks of four tiles (C0/8E84); each has four frames."""
        at = self.at(0x9134) + self.moved + self.u(self.at(0x910A) + self.moved + 2 * i); out = b''
        for k in range(16): p = self.at(0x260000) + self.u(at + 10 * k + 2 + 2 * frame); out += self.b[p:p + 128]
        return out

    @property
    def moved(self): return 0xCB if self.usa else 0                          # the American code before these tables is longer (operands of C0/8E1A, 8E2F, 8F02)

    def map_tiles(self, i):
        """Characters of layers 1 and 2 (video memory words 0000-2FFF) and of layer 3."""
        v = bytearray(0x6000); g = i['graphics']
        for k, at in enumerate((0, 0x2000, 0x3000, 0x4000)):
            if k == 3 and g[3] == g[2]: continue                             # C0/26D0
            p = self.pointer(0x1FDA00, 0x1FDB00, g[k]); part = self.b[p:p + 0x2000][:0x6000 - at]; v[at:at + len(part)] = part
        a = self.animated(i['tile_animation']); v[0x5000:0x5000 + len(a)] = a
        d = lz(self.b, self.pointer(0x26CD60, 0x268780, i['bg3_graphics']))[0]
        return self.tiles(bytes(v), 4), self.tiles(d[0x40:0x40 + 256 * self.tile_size(2)], 2), d[:0x40]

    @staticmethod
    def shade3(p):
        """What palette p adds to the colour numbers of layer 3."""
        return p * 4

    LOOPS = {1: 0x00, 2: 0x32, 3: 0x28}                                        # the first pose of one who shows a loop of pictures (C0/5831)
    LOOKS = ((4, 0), (7, 1), (1, 0), (7, 0))                                   # the pose of one who stands and looks up, right (the left one turned over), down, left

    def people_plane(self, people, W, H, there=None):
        """(plane for `mix`, colours from 128 on) with `people` (`ff6_script.Script.npcs`) as they stand on entering; ``there``: which of them, None or True for all. One who looks a way stands in the pose of the table at C0/CD6C; one with a
        loop of pictures shows the first; a thing with pictures of its own (C0/547E, 64F5) lies on its square or beside that of another. Bits 2 to 4 of byte 2 choose the colours. [HIGH; that all stand between the halves of the two layers: MEDIUM]"""
        c = Canvas(W, H)
        def put(tile, x, y, base, turned):
            for r, line in enumerate(tile):
                if 0 <= y + r < H:
                    for k, v in enumerate(line[::-1] if turned else line):
                        if v and 0 <= x + k < W: c.rows[y + r][x + k] = base + v
        for i, n in sorted(enumerate(people), key=lambda q: -q[0]):                                          # the first one stands before the others
            if there not in (None, True) and not there[i]: continue
            raw, base, x, y = n['raw'], 128 + 16 * n['palette'], 16 * n['x'], 16 * n['y']
            if n['layer_bit'] and not n['ride']:
                size = 4 if raw[8] & 4 else 2; T = self.tiles(self.cut(self.sprite_at(n['picture']), 32 * size * size), 4); turned = raw[0] >> 7
                if raw[2] & 2:                                                                                # beside another one: so many squares to the right, or below
                    k = raw[1] & 0x1F
                    if k >= len(people): continue
                    x, y, by = 16 * people[k]['x'], 16 * people[k]['y'], (raw[1] & 0xE0) >> 1
                else: by = (raw[1] & 0xE0) >> 4                                                               # or by 2, 4 ... 14 dots
                x, y = (x, y + by) if raw[2] & 1 else (x + by, y)
                for t, tile in enumerate(T): k = t % size; put(tile, x + 8 * (size - 1 - k if turned else k), y + 8 * (t // size), base, turned)
            else:
                pose, turned = (self.LOOPS.get(n['animation'], 0), 0) if n['animation'] else self.LOOKS[n['facing']]; at = self.sprite_at(n['picture'])
                for k in range(6):
                    p = at + self.u(self.poses + 12 * pose + 2 * k)
                    if p + 32 <= len(self.b): put(self.tiles(self.b[p:p + 32], 4)[0], x + 8 * (k & 1 ^ turned), y - 8 + 8 * (k >> 1), base, turned)
        return c, colours(self.cut(self.at(0x268000), 256))

    def map_image(self, m, layers=7, people=None, there=None):
        """(width, height, RGB rows): layer 1 sets the size; priorities and colour arithmetic as the picture unit does them. ``people``: the map's people (`ff6_script.Script.npcs`), to be drawn among the layers; ``there``: a truth value for each."""
        i = self.map_info(m); T4, T2, P3 = self.map_tiles(i); pal = colours(self.cut(self.at(0x2DC480) + 256 * i['palette'], 256))
        maths, main, sub = self.cut(self.at(0xFE00) + 3 * i['maths'], 3); main |= 1; w, h = i['sizes'][0]; W, H = 16 * w, 16 * h; planes = {}
        rates = self.cut(self.at(0xFE44) + 8 * i['scroll'], 4)
        for l in range(3):
            n = i['tilemaps'][l]
            if not n or not (main | sub) >> l & 1 or not layers >> l & 1: continue
            M = self.layer(n); lw, lh = i['sizes'][l]; T = T2 if l == 2 else T4; ts = None if l == 2 else self.tileset(i['tilesets'][l]); cache = {}
            ox, oy = i['offsets'][l] if l == 0 or rates[2 * l - 2] == 16 else (0, 0); c = [Canvas(W, H), Canvas(W, H)]
            for y in range(h):
                for x in range(w):
                    at = (y + oy) % lh * lw + (x + ox) % lw; t = M[at] if at < len(M) else 0
                    for q in range(4):
                        if l == 2:
                            f = t >> 6; e = ((t & 63) * 4 + (q ^ f)) | (P3[t & 63] & 0x1C) << 8 | i['bg3_priority'] << 13 | f << 14
                        else: e = ts[t][q]
                        if e not in cache:
                            g = T[(e & 0x3FF) % len(T)]; p = self.shade3(e >> 10 & 7) if l == 2 else (e >> 10 & 7) * 16; g = g[::-1] if e & 0x8000 else g
                            cache[e] = [bytes(z and z + p for z in (r[::-1] if e & 0x4000 else r)) for r in g]
                        px = x * 16 + (q & 1) * 8; py = y * 16 + (q >> 1) * 8; dst = c[e >> 13 & 1].rows
                        for k, r in enumerate(cache[e]): dst[py + k][px:px + 8] = r
            planes[l, 0], planes[l, 1] = c
        if people: planes[4, 2], own = self.people_plane(people, W, H, there); pal = (list(pal) + [(0, 0, 0)] * 128)[:128] + own; main |= 16
        return W, H, mix(planes, W, H, pal, maths, main, sub)

    # -- world maps -------------------------------------------------------------------------------
    def world_part(self, k): return lz(self.b, self.u(0x2EB200 + 3 * k, 3) & 0x3FFFFF)[0]

    def world(self, w):
        """(tiles per side, tilemap bytes, 256 tile formations of four, characters) of world 0 (Balance), 1 (Ruin) or 2 (Serpent Trench)."""
        M = self.world_part((5, 12, 13)[w]); g = self.world_part((6, 10, 14)[w]); n = 256 if w < 2 else 128          # EE/865A, EE/8E89
        return n, M, [g[4 * t:4 * t + 4] for t in range(256)], self.world_tiles(g)

    def world_tiles(self, g):
        T = []
        for t in range(256):                                                  # 4 bits per dot; one palette nibble per tile (EE/3F49)
            q = g[0x400 + 32 * t:0x420 + 32 * t]; hi = (g[0x2400 + t // 2] >> 4 * (t & 1) & 15) << 4
            T.append([bytes(z and z | hi for c in q[4 * y:4 * y + 4] for z in (c & 15, c >> 4)) for y in range(8)])
        return T

    def world_palette(self, w):
        return colours(lz(self.b, self.at(0x18E6BA))[0][:256] if w == 2 else self.cut(self.at(0x12EC00) + 256 * w, 256))

    def world_image(self, w):
        n, M, F, T = self.world(w); rows = []; big = {}
        for t in range(256): big[t] = [T[F[t][q]][y] + T[F[t][q + 1]][y] for q in (0, 2) for y in range(8)]
        for y in range(n):
            line = M[n * y:n * y + n]
            rows += [b''.join(big[t][k] for t in line) for k in range(16)]
        return 16 * n, 16 * n, rows

    def world_rules(self, w):
        """What the 256 tiles of world 0 or 1 do, a word each (EE/9B0B, 512 bytes a world; read at EE/21D1): bit 0 closed for a chocobo (EE/1BEE), 1 no landing, 4 closed on foot
        (EE/1EDC, 1F2A, 1F78, 1FC5: the four steps), 5 hides the legs, 6 battles come by chance (EE/1DB0), 8 to 10 the ground behind them, 13 the Veldt. The trench has none."""
        return [self.u(self.at(0x2E9B0B) + 512 * w + 2 * t) for t in range(256)]

    def world_changes(self, w):
        """[(event flag, x, y, width, height, tiles)]: patches laid over the world map when a flag is set (EE/9429)."""
        b = self.b; a, e = (self.u(0x2EB260 + 3 * k, 3) & 0x3FFFFF for k in (w, w + 1)); out = []; base = self.u(0x2EB260, 3) & 0x3FFFFF
        for p in range(a, e, 4):
            q = base + self.u(p + 2); at, s = self.u(q), b[q + 2]; c, h = s >> 4, s & 15
            out.append((self.u(p) & 0x7FFF, at & 255, at >> 8, c, h, b[q + 3:q + 3 + c * h]))
        return out

    @property
    def poses(self): return self.at(0xCD6C) + (0xCE if self.usa else 0)

    sprites_end = 0x185000

    def sprite_at(self, i): m = 0xCE if self.usa else 0; return self.u(0xD024 + m + 2 * i) | (self.u(0xD16E + m + 2 * i) & 0x3F) << 16

    # -- people -----------------------------------------------------------------------------------
    def frame(self, sprite, f):
        """Field sprite, 16 x 24 dots: six tiles named by C0/CD6C (top, middle, bottom; read at C0/677B)."""
        at = self.sprite_at(sprite); c = Canvas(16, 24)
        for k in range(6):
            p = at + self.u(self.poses + 12 * f + 2 * k)
            if p + 32 <= len(self.b): c.tile(self.tiles(self.b[p:p + 32], 4)[0], 8 * (k & 1), 8 * (k >> 1))
        return c

    # -- battle graphics --------------------------------------------------------------------------
    def monster(self, i):
        """(tiles per side, set of (x, y), characters, colours) of battle picture i: 384 monsters, then 32 Espers and others (C1/2032)."""
        b = self.b; q = self.cut(0x127000 + 5 * i, 5); at = 0x297000 + ((q[0] | q[1] << 8) & 0x7FFF) * 8; deep = not q[1] & 0x80; n = 16 if q[2] & 0x80 else 8
        s = 0x120000 + self.u(0x12A820 + (2 if n == 16 else 0)) + q[4] * (32 if n == 16 else 8); mask = b[s:s + n * n // 8]
        cells = [(x, y) for y in range(n) for x in range(n) if mask[y * n // 8 + x // 8] << (x & 7) & 0x80]; size = 32 if deep else 24
        pal = ((q[2] & 3) << 8 | q[3]) * 16
        return n, cells, tiles(b[at:at + size * len(cells)], 4 if deep else 3), colours(self.cut(0x127820 + pal, 32 if deep else 16)), (at, size * len(cells))

    def monster_image(self, i):
        n, cells, T, pal, _ = self.monster(i); w = max((x for x, y in cells), default=0) + 1; h = max((y for x, y in cells), default=0) + 1; c = Canvas(8 * w, 8 * h)
        for t, (x, y) in zip(T, cells): c.tile(t, 8 * x, 8 * y)
        return c, pal

    def background_set(self, k):
        p = self.u(0x271650 + 3 * k, 3) & 0x3FFFFF; return lz(self.b, p)[0] if p >= 0x270000 else self.b[p:p + 0x2000]

    def background_map(self, k):
        """1,024 words as the picture unit of the SNES reads them."""
        m = lz(self.b, 0x270000 + self.u(0x271848 + 2 * k))[0]; return struct.unpack('<1024H', m[:2048])

    def background(self, i):
        """Battle background: three character blocks, two 32 x 32 tilemaps, 48 colours for palettes 5-7 (C1/1BBA)."""
        q = self.cut(self.at(0x270000) + 6 * i, 6); v = bytearray(0x8000); T = []
        for k, at in enumerate((0, 0x1000, 0x7000)):
            if q[k] == 0xFF: continue
            d = self.background_set(q[k] & 0x7F); d = d[:0x2000 if q[k] & 0x80 else 0x1000][:0x8000 - at]; v[at:at + len(d)] = d
        T = self.tiles(bytes(v), 4); pal = [(0, 0, 0)] * 80 + colours(self.cut(self.at(0x270150) + 96 * (q[5] & 0x7F), 96)); out = []
        for k in (3, 4):
            if q[k] == 0xFF or k == 4 and q[4] == q[3]: continue
            c = Canvas(256, 256)
            for n, e in enumerate(self.background_map(q[k])): c.tile(T[e & 0x3FF], n % 32 * 8, n // 32 * 8, (e >> 10 & 7) * 16, e & 0x4000, e & 0x8000)
            out.append(c)
        return out, pal

    # -- battle animations ------------------------------------------------------------------------
    @property
    def _efx(self): return self.at(0x14DF3C if self.usa else 0x14DF36)                 # frame offsets; the effect records at D4/D000 end here

    def effects(self): return (self._efx - self.at(0x14D000)) // 6

    def frame_cells(self, f):
        """[(x, y, tile, flips)] of animation frame f in 16 x 16 cells; ends at the next frame's offset or at FF FF (C1/A0A3)."""
        b = self.b; z = self.at(0x110000); p, n = self.u(self._efx + 2 * f), self.u(self._efx + 2 * f + 2); out = []
        while p != n and b[z + p:z + p + 2] != b'\xff\xff' and len(out) < 1024:
            v, t = b[z + p], b[z + p + 1]; out.append((v >> 4, v & 15, t & 63, t >> 6)); p += 2
        return out, p

    def effect_tiles(self, n):
        """Characters of effect n: 64 per step of the tile list; bit 7 of the record = 2 bits per dot (C1/A1AB, C1/A2B4)."""
        b = self.b; e = self.u(self.at(0x14D000) + 6 * n); two = e >> 7 & 1; z = self.tile_size(2 if two else 3); base = self.at(0x187000 if two else 0x130000); lst = self.at(0x12C000 if two else 0x120000) + 64 * (e >> 8 | (e >> 6 & 1) << 8); out = []
        for k in range(160):
            v = self.u(lst + 2 * k); i = v & 0x3FFF; q = base + z * i; t = self.tiles(b[q:q + z], 2 if two else 3)
            t = t[0] if t else [bytes(8)] * 8; t = t[::-1] if v & 0x8000 else t; out.append([r[::-1] for r in t] if v & 0x4000 else t)
        return out

    def effect(self, n):
        """Frame strip of effect n (colour numbers 0-7)."""
        c, first, w, h = struct.unpack('<HHBB', self.cut(self.at(0x14D000) + 6 * n, 6)); c &= 63; T = self.effect_tiles(n); I = Canvas(max(1, 16 * w * c), 16 * h)
        for f in range(c):
            for x, y, t, flip in self.frame_cells(first + f)[0]:
                for q in range(4):
                    k = (t & 7) * 2 + (t >> 3) * 32 + (q & 1) + (q >> 1) * 16; dx = (q & 1) ^ (flip & 1); dy = (q >> 1) ^ (flip >> 1)
                    if k < len(T) and x < w and y < h: I.tile(T[k], 16 * w * f + 16 * x + 8 * dx, 16 * y + 8 * dy, 0, flip & 1, flip >> 1)
        return I

    def attack_animation(self, i):
        """Record i of D0/7F8F (USA D0/7FB2), 14 bytes, indexed by attack number (C1/9C61)."""
        r = self.cut(self.at(0x107FB2 if self.usa else 0x107F8F) + 14 * i, 14); e = lambda k: r[k] | r[k + 1] << 8
        return {'sprite': e(0), 'layer_1': e(2), 'layer_3': e(4), 'palettes': tuple(r[6:9]), 'sound': r[9], 'setup': r[10], 'extra': e(11), 'delay': r[13]}

    def effect_palette(self, i): return colours(self.cut(self.at(0x126000) + 16 * i, 16))

    # -- menu pictures ----------------------------------------------------------------------------
    def portrait(self, i):
        """40 x 40 portrait i of 19: 25 tiles drawn as four 16 x 16 and nine 8 x 8 sprites (C3/0BFA)."""
        T = self.tiles(self.cut(self.at(0x2D1D00) + 800 * i, 800), 4); c = Canvas(40, 40)
        for n, t in enumerate(T): c.tile(t, *PORTRAIT[n])
        return c, colours(self.cut(self.at(0x2D5860) + 32 * i, 32))

    def window(self, i):
        """Window pattern i of 8: 28 tiles, the background (16) and the frame (12) (C0/2DF0)."""
        c = Canvas(56, 32)
        for n, t in enumerate(self.tiles(self.cut(self.at(0x2D0000) + 0x380 * i, 0x380), 4)): c.tile(t, n % 7 * 8, n // 7 * 8)
        return c, colours(self.cut(self.at(0x2D1C00) + 32 * i, 32))

    # Which of the 58 poses belong to a sprite follows from its size: in every row, the poses together use each tile (32 bytes) of
    # such a sprite and none behind it. Read with other poses, its tiles look cut into pieces.
    STEPS = tuple(range(9)); PARTY = tuple(range(0x28))
    POSES_OF = {181: (*PARTY, 0x2E, 0x2F), 171: PARTY, 55: (*STEPS, 0x2A, 0x2B, 0x2C, 0x29), 56: (*STEPS, 0x2D, 0x36, 0x37), 46: (*STEPS, 0x2D), 40: STEPS,
                11: (0, 0x30, 0x31), 10: (0, 1), 6: (0,), 17: (0x32, 0x33, 0x34, 0x35), 9: (0x32, 0x33), 5: (0x32,)}
    FALLEN = range(87, 93)                                               # in battle: three columns of two; no pose of the table has them

    def sprite(self, i, columns=16):
        """Every pose of field sprite i on one sheet, and its palette. Sprites of 4, 8 and 16 tiles are objects without poses: one or two
        squares of 16 x 16, or one of 32 x 32; the last one (264 tiles) is a set of such squares."""
        at, size = self.sprite_span(i); n = size // 32; P = self.POSES_OF.get(n)
        if P:
            c = Canvas(16 * min(len(P), columns), 24 * -(-len(P) // columns))
            if P[0x27:]:
                x, y = len(P) % columns * 16, len(P) // columns * 24 + 8
                for k, t in enumerate(self.FALLEN): c.tile(self.tiles(self.b[at + 32 * t:at + 32 * t + 32], 4)[0], x + k % 3 * 8, y + k // 3 * 8)
            for k, f in enumerate(P):
                for y, row in enumerate(self.frame(i, f).rows): c.rows[k // columns * 24 + y][k % columns * 16:k % columns * 16 + 16] = row
        else:
            T = self.tiles(self.b[at:at + size], 4); w = 4 if n == 16 else 2; q = max(1, n // (w * w)); c = Canvas(8 * w * min(q, columns), 8 * w * -(-q // columns))
            for k, t in enumerate(T[:q * w * w]): s = k // (w * w); m = k % (w * w); c.tile(t, s % columns * 8 * w + m % w * 8, s // columns * 8 * w + m // w * 8)
        return c, self.sprite_palette(i)

    def sprite_palette(self, i):
        """Party members: their battle palette (C2/CDCD, colours ED/6300). Others: the one used most often on maps, else the first."""
        if i < 22: return colours(self.cut(self.at(0x2D6300) + 32 * self.b[self.at(0x2CE2B if self.usa else 0x2CDCD) + i], 32))
        if not hasattr(self, '_worn'):
            self._worn = {}
            z = self.at(0x41A10)
            for p in range(z + self.u(z), z + self.u(z + 2 * 415), 9):
                r = self.b[p:p + 9]; k = r[6], r[2] >> 2 & 7; self._worn[k] = self._worn.get(k, 0) + 1
        best = max([(v, -p) for (q, p), v in self._worn.items() if q == i], default=(0, 0)); return colours(self.cut(self.at(0x268000) - 32 * best[1], 32))

    def tileset_image(self, m, layer=0):
        """The 256 tiles of layer 1 or 2 as map m shows them, 16 in a row."""
        i = self.map_info(m); T = self.map_tiles(i)[0]; c = Canvas(256, 256)
        for t, quad in enumerate(self.tileset(i['tilesets'][layer])):
            for q, e in enumerate(quad): c.tile(T[(e & 0x3FF) % len(T)], t % 16 * 16 + (q & 1) * 8, t // 16 * 16 + (q >> 1) * 8, (e >> 10 & 7) * 16, e & 0x4000, e & 0x8000)
        return c, colours(self.cut(self.at(0x2DC480) + 256 * i['palette'], 256))

    def sprite_span(self, i):
        """(first byte, frames held) of field sprite i: its tiles reach to the next sprite."""
        at = [self.sprite_at(k) for k in range(165)]; return at[i], min([a for a in at if a > at[i]] + [self.sprites_end]) - at[i]


def mix(planes, W, H, pal, maths, main, sub):
    """Background mode 1 with layer 3 on top, then the arithmetic of main and sub screen. planes[4, 3], [4, 2], [4, 1], [4, 0]: sprites by their priority, bit 4 of the screens; those of the first four palettes (below colour 192) take no part in the arithmetic."""
    order = ((2, 1), (4, 3), (0, 1), (1, 1), (4, 2), (0, 0), (1, 0), (4, 1), (2, 0), (4, 0)); solid = bytes([0]) + b'\xff' * 255; out = []; seen = {}
    ones = int.from_bytes(b'\1' * W, 'big')
    def screen(mask, y):
        col = lay = done = 0
        for l, p in order:
            if mask >> l & 1 and (l, p) in planes:
                r = planes[l, p].rows[y]; o = int.from_bytes(r.translate(solid), 'big') & ~done
                col |= int.from_bytes(r, 'big') & o; lay |= ones * (l + 1) & o; done |= o
        return col.to_bytes(W, 'big'), lay.to_bytes(W, 'big')
    for y in range(H):
        a, la = screen(main, y); s, ls = screen(sub, y); row = bytearray()
        for key in zip(a, la, s, ls):
            q = seen.get(key)
            if q is None:
                c, l, d, k = key; q = pal[c]
                if k and maths >> (l - 1 if l else 5) & 1 and not (l == 5 and c < 192):
                    q = [x - z if maths & 0x80 else x + z for x, z in zip(q, pal[d])]
                    q = [max(0, min(255, x // 2 if maths & 0x40 else x)) for x in q]
                q = seen[key] = bytes(q)
            row += q
        out.append(row)
    return out


def checks(r):
    """{claim: (hits, of)}"""
    b = r.b; out = {}
    def chain(name, table, n, size, base):
        P = [base + r.u(table + size * i, size) for i in range(n)]; E = [lz(b, p)[1] for p in P]
        out[name + ' ending at the next'] = (sum(E[i] == P[i + 1] or P[i] == P[i + 1] for i in range(n - 1)), n - 1)
    chain('tilemaps (D9/D1B0)', 0x19CD90, 350, 3, 0x19D1B0); chain('tilesets (DE/0000)', 0x1FBA00, 75, 3, 0x1E0000); chain('tile properties (D9/A800)', 0x19CD10, 42, 2, 0x19A800)
    chain('layer-3 graphics (E6/8780)', 0x26CD60, 18, 3, 0x268780); chain('layer-3 animations (E6/CDC0)', 0x26CDA0, 6, 3, 0x26CDC0); chain('overlay shapes (C0/F500)', 0xF4A0, 44, 2, 0xF500)
    M = [r.map_info(m) for m in range(415)]
    out['maps whose sets all exist'] = (sum(max(i['graphics']) < 82 and max(i['tilemaps']) < 350 and max(i['tilesets']) < 75 and i['tile_properties'] < 42 and i['palette'] < 48 for i in M), 415)
    span = sorted({r.monster(i)[4] for i in range(416)}); hi = 0x297000; k = 0
    for a, n in span: k += a <= hi; hi = max(hi, a + n)
    out['monster pictures without a gap (E9/7000 to %02X/%04X)' % (0xC0 + (hi >> 16), hi & 0xFFFF)] = (k, len(span))
    out['battle background maps of 2048 bytes'] = (sum(len(lz(b, 0x270000 + r.u(0x271848 + 2 * i))[0]) == 2048 for i in range(112)), 112)
    n = r.effects(); good = tot = 0
    for i in range(n):
        c, first, w, h = struct.unpack('<HHBB', r.cut(0x14D000 + 6 * i, 6))
        for f in range(first, first + (c & 63)): q = r.frame_cells(f)[0]; tot += len(q); good += sum(x < w and y < h for x, y, _t, _f in q)
    out['animation cells inside their frame (%d effects)' % n] = (good, tot)
    out['world maps of the right size'] = (sum(len(r.world(w)[1]) == r.world(w)[0] ** 2 for w in range(3)), 3)
    return out


def sheet(path, items, columns, back=(40, 40, 56)):
    """Pictures side by side: items = [(canvas, colours)]; colour 0 is the background."""
    w, h = max(c.w for c, _ in items) + 2, max(c.h for c, _ in items) + 2; rows = [bytearray(bytes(back) * (w * columns)) for _ in range(h * ((len(items) + columns - 1) // columns))]
    for k, (c, p) in enumerate(items):
        for y in range(c.h):
            for x in range(c.w):
                v = c.rows[y][x]
                if v and v < len(p): q = 3 * (k % columns * w + x); rows[k // columns * h + y][q:q + 3] = bytes(p[v])
    png(path, w * columns, len(rows), rows)


def export(r, out):
    d = lambda n: (os.makedirs(os.path.join(out, n), exist_ok=True), os.path.join(out, n))[1]
    for m in range(3, r.MAPS): w, h, rows = r.map_image(m); png('%s/%03d.png' % (d('maps'), m), w, h, rows)
    for w in range(3): W, H, rows = r.world_image(w); png('%s/world%d.png' % (d('maps'), w), W, H, rows, (r.world_palette(w) + [(0, 0, 0)] * 256)[:256])
    for i in range(165): sheet('%s/%03d.png' % (d('sprites'), i), [r.sprite(i)], 1)
    for i in range(r.PICTURES): sheet('%s/%03d.png' % (d('monsters'), i), [r.monster_image(i)], 1)
    for i in range(56):
        L, p = r.background(i)
        for k, c in enumerate(L): png('%s/%02d%s.png' % (d('backgrounds'), i, 'ab'[k]), c.w, c.h, c.rows, (p + [(0, 0, 0)] * 256)[:256])
    done = set()
    for i in range(r.ATTACKS):
        a = r.attack_animation(i)
        for k, q in (('sprite', 0), ('layer_1', 1), ('layer_3', 2)):
            e = a[k] & 0x7FFF; key = e, a['palettes'][q]
            if a[k] != 0xFFFF and e < r.effects() and key not in done: done.add(key); sheet('%s/%03d_%02x.png' % (d('effects'), *key), [(r.effect(e), r.effect_palette(key[1]))], 1)
    sheet(os.path.join(out, 'portraits.png'), [r.portrait(i) for i in range(r.PORTRAITS)], 10); sheet(os.path.join(out, 'windows.png'), [r.window(i) for i in range(8)], 4)


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom'); A.add_argument('--check', action='store_true'); A.add_argument('--out'); A.add_argument('--all', action='store_true')
    A.add_argument('--maps', type=int, nargs='*')
    a = A.parse_args(); r = Media(a.rom)
    if a.check:
        for k, (n, of) in checks(r).items(): print('%-60s %d of %d' % (k, n, of))
    if (a.maps is not None or a.all) and not a.out: A.error('--out DIR is needed')
    if a.maps is not None:
        os.makedirs(os.path.join(a.out, 'maps'), exist_ok=True)
        for m in a.maps or range(3, r.MAPS): w, h, rows = r.map_image(m); png(os.path.join(a.out, 'maps', '%03d.png' % m), w, h, rows)
    if a.all: export(r, a.out)


if __name__ == '__main__':
    main()
