#!/usr/bin/env python3
"""Export maps, people, monsters, backgrounds and sound of Final Fantasy IV for SNES to local files.

  python3 -B tools/ff4_snes_media.py ROM --check                          # read everything, write nothing
  python3 -B tools/ff4_snes_media.py ROM --out DIR --maps 36 200          # single maps (no numbers: all 384)
  python3 -B tools/ff4_snes_media.py ROM --out DIR --all                  # or --worlds --figures --vehicles --party --portraits --monsters
                                                                          #    --backgrounds --effects --summons --weapons --songs --samples

The output is game content: keep it in local/, never commit it. Formats and evidence: docs/games/ff4-snes-media.md. Standard library only.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff4_rom import Rom
from ff5_snes_media import Canvas, colours, midi, png, tiles, wav
from ff6_snes_media import mix

NOTE = (192, 144, 96, 72, 64, 48, 36, 32, 24, 16, 12, 8, 6, 4, 3)                     # ticks, table 0x18B1 of the driver; two pairs swapped against FF5
SPC_LEN = (3, 3, 1, 2, 3, 3, 3, 3, 1, 1, 1, 1, 1, 1, 1, *[0] * 17, 3, 3, 2, 3, *[0] * 10)    # operand bytes of D2 to FF, table 0x1849 of the driver


class Media(Rom):
    # -- maps -------------------------------------------------------------------------------------
    def map_tiles(self, k):
        """The tiles a map uses, 8 x 8: 384 with 8 colours, 0x120 to 0x12F the first pictures of the animated ones. Sets 0 and 15 have 288 with 16 colours (15/B088)."""
        p = 0xF0000 + 2 * k; bank = self.b[0xAB104 + k]; at = bank * 0x8000 + self.u(p) - 0x8000
        T = tiles(self.b[at:at + 0x2400], 4) if k in (0, 15) else tiles(self.b[at:at + 0x2400], 3)
        T += [T[0]] * (0x400 - len(T)); A = self.moving(k)
        for g in range(4):
            for t in range(4): T[0x120 + 4 * g + t] = A[16 * g + t]
        return T

    def moving(self, k):
        """64 tiles: four groups with four pictures of four tiles (15/CB01, 15/CB5F)."""
        at = 0xFB9C0 + 0x180 * self.b[(0xACB55 if self.usa else 0xACB4F) + k]; return tiles(self.b[at:at + 0x600], 3)

    def map_palette(self, k):
        """Row 0 is the window's; rows 1 to 7 take 8 colours from palette k and 8 from the next one (15/C1F9)."""
        p = 0xA5E10 + 0x80 * k; return colours(self.b[0x687D0:0x687F0]) + [c for r in range(7) for q in (p + 16 * r, p + 0x80 + 16 * r) for c in colours(self.b[q:q + 16])]

    def tileset(self, k):
        """128 squares of four tile words: left top, right top, left bottom, right bottom (14/9E00, 00/F86F)."""
        p = 0xA1E00 + 0x400 * k; return [[self.u(p + 0x100 * q + 2 * t) for q in range(4)] for t in range(128)]

    def plane(self, layout, squares, T, planes, layer):
        """Draws a layout of 32 x 32 squares into planes[layer, priority]; every square is drawn once."""
        drawn = {}
        for t in set(layout):
            pair = drawn[t] = Canvas(16, 16), Canvas(16, 16)
            for q, w in enumerate(squares[t]): pair[w >> 13 & 1].tile(T[w & 0x3FF], (q & 1) * 8, (q >> 1) * 8, (w >> 10 & 7) * 16, w & 0x4000, w & 0x8000)
        for front in (0, 1):
            c = planes[layer, front] = Canvas(512, 512)
            for r in range(32):
                row = [drawn[t][front].rows for t in layout[32 * r:32 * r + 32]]
                for y in range(16): c.rows[16 * r + y][:] = b''.join(x[y] for x in row)

    def tileset_image(self, k, palette):
        """(canvas, colours): the 128 squares of a tileset, sixteen a row."""
        T = self.map_tiles(k); c = Canvas(256, 128)
        for t, square in enumerate(self.tileset(k)):
            for q, w in enumerate(square): c.tile(T[w & 0x3FF], t % 16 * 16 + (q & 1) * 8, t // 16 * 16 + (q >> 1) * 8, (w >> 10 & 7) * 16, w & 0x4000, w & 0x8000)
        return c, self.map_palette(palette)

    def person(self, m, p):
        """(canvas of 16 x 16, eight colours) of one of `people(m)` as he stands on entering: bits 0 and 1 of his fourth byte the way he looks (00/C1CF: up, right, down, left), 2 and 3 his colours among the map's (00/C1F4, C2BC)."""
        s = self.b[0x97000 + p['person']]; at, n = self.figure_place(s); T = tiles(self.b[at:at + 24 * n], 3); c = Canvas(16, 24)
        f = 2 * (p['how'] & 3) if s < 0x2E else 16
        for k in range(4): x, y, t, a = self.b[self.FRAMES + 16 * f + 4 * k:][:4]; c.tile(T[t % n], x, y, 0, a & 0x40, a & 0x80)
        if s < 14: return c, colours(self.b[0x68000 + 16 * self.b[0xAB2FA + s]:][:16])
        sets = self.b[0xA9C84 + 13 * m + 6]; q = (sets >> 4 if p['how'] & 8 else sets & 15) * 2 + (p['how'] >> 2 & 1); return c, colours(self.b[0x680D0 + 16 * q:][:16])

    def people_plane(self, m, there=None):
        """(plane for `mix`, colours from 128 on) with the people of a map; ``there``: which of them, None for all."""
        c = Canvas(512, 512); pal = []; kept = {}
        for i, p in sorted(enumerate(self.people(m)), key=lambda q: -q[0]):                              # the first one stands before the others
            if there is not None and not there[i]: continue
            pose, own = self.person(m, p); own = tuple(own); row = kept.setdefault(own, len(kept)); x0, y0 = 16 * p['x'], 16 * p['y']
            for y, line in enumerate(pose.rows):
                if y0 + y < 512:
                    for x, v in enumerate(line):
                        if v and x0 + x < 512: c.rows[y0 + y][x0 + x] = 128 + 8 * row + v
        for own in kept: pal += own
        return c, pal

    def map_image(self, m, people=None):
        """(rows of RGB) of a map with both layers, each at its start. ``people``: which of the map's people to draw (a truth value for each, or True for all), behind what stands before them."""
        i = self.map_info(m); up = 256 if m > 255 else 0; T = self.map_tiles(i['tileset']); S = self.tileset(i['tileset']); planes = {}
        self.plane(self.layout(i['layout'] + up)[0], S, T, planes, 0); self.plane(self.layout(i['layout_2'] + (up or 256 * i['other_half']))[0], S, T, planes, 1)
        glass = i['background'] & 1; pal = self.map_palette(i['palette'])
        if people: planes[4, 2], own = self.people_plane(m, None if people is True else people); pal = (list(pal) + [(0, 0, 0)] * 128)[:128] + own
        return mix(planes, 512, 512, pal, 0x43 if glass else 0, 0x17, 0x11)

    # -- worlds -----------------------------------------------------------------------------------
    WORLDS = (('overworld', 0xB0000, 0xB0480, 256, 256), ('underworld', 0xB0200, 0xB4480, 256, 256), ('moon', 0xB0400, 0xB6180, 64, 64))

    def world(self, w):
        """(width, height, squares) of a world: a place for every row, runs as in the maps (00/FD72, FE00, FE4D). On the overworld 00, 10, 20 and 30 stand for four squares."""
        _name, table, base, width, height = self.WORLDS[w]; out = []
        for y in range(height):
            p = base + self.u(table + 2 * y); row = bytearray()
            while len(row) < width:
                c = self.b[p]; p += 1
                if c & 0x80: row += bytes([c & 0x7F]) * (self.b[p] + 1); p += 1
                elif w == 0 and c in (0, 0x10, 0x20, 0x30): row += bytes((c, 0x70 + 3 * (c >> 4), 0x71 + 3 * (c >> 4), 0x72 + 3 * (c >> 4)))
                else: row.append(c)
            out.append(bytes(row[:width]))
        return width, height, out

    def world_tiles(self, w):
        """256 tiles of 32 bytes, two dots a byte, low half first; 14/8600 adds the palette row (15/B181)."""
        out = []
        for t in range(256):
            q = self.b[0xE8000 + 0x2000 * w + 32 * t:][:32]; add = self.b[0xA0600 + 0x100 * w + t]; px = bytes(((v >> s & 15) + add) & 255 for v in q for s in (0, 4)); out.append([px[8 * y:8 * y + 8] for y in range(8)])
        return out

    def world_palette(self, w): return colours(self.b[0xA0900 + 0x80 * w:][:0x80])

    def world_squares(self, w):
        """(canvas, colours): the 128 squares a world is made of, sixteen a row; no colour is transparent."""
        T = self.world_tiles(w); P = 0xA0000 + 0x200 * w; c = Canvas(256, 128)
        for t in range(128):
            for k in range(4):
                tile = T[self.b[P + 0x80 * k + t]]; x = t % 16 * 16 + (k & 1) * 8; y = t // 16 * 16 + (k >> 1) * 8
                for j in range(8): c.rows[y + j][x:x + 8] = bytes(v & 63 for v in tile[j])
        return c, self.world_palette(w)

    def world_image(self, w):
        W, H, rows = self.world(w); T = self.world_tiles(w); P = 0xA0000 + 0x200 * w; made = {}; pal = [bytes(c) for c in self.world_palette(w)]; out = []
        for t in range(128):
            q = [T[self.b[P + 0x80 * k + t]] for k in range(4)]; made[t] = [b''.join(pal[v & 63] for v in a[y] + b[y]) for a, b in ((q[0], q[1]), (q[2], q[3])) for y in range(8)]
        for row in rows: out += [b''.join(made[t & 127][y] for t in row) for y in range(16)]
        return W * 16, H * 16, out

    # -- people on the maps -----------------------------------------------------------------------
    FRAMES, FIGURES = 0xA7846, 0x6B

    def figure_place(self, s):
        """(offset, tiles) of picture s: 17 with 32 tiles, then 31 with 16, 22 with 8, the rest with 4 (00/C38B)."""
        for first, at, n in ((0x46, 0x7200, 4), (0x30, 0x6180, 8), (0x11, 0x3300, 16), (0, 0, 32)):
            if s >= first: return 0xD8000 + at + (s - first) * n * 24, n

    def poses(self, s):
        """Frames of picture s in the table at 14/F846, four times x, y, tile, flips, the one that looks down first; what only mirrors another one is left out."""
        turn = (4, 5, 0, 1, 2, 3, 6, 7, *range(8, 16)) if s < 0x11 else (4, 5, 0, 1, 2, 3, 6, 7) if s < 0x2E else range(16, 20) if s < 0x30 else (16, 17) if s < 0x46 else (16,); out, seen = [], set()
        for f in turn:
            q = [tuple(self.b[self.FRAMES + 16 * f + 4 * k:][:4]) for k in range(4)]; places = {(x >> 3, y >> 3): (t, a & 0xC0) for x, y, t, a in q}
            key = tuple(sorted(places.items())); twin = tuple(sorted(((1 - x, y), (t, a ^ 0x40)) for (x, y), (t, a) in places.items()))
            if key not in seen and twin not in seen: seen.add(key); out.append(q)
        return out

    def figure(self, s):
        """The poses of a picture side by side, 16 x 17 each: the steps to the side stand a line lower than the others."""
        at, n = self.figure_place(s); T = tiles(self.b[at:at + 24 * n], 3); P = self.poses(s); c = Canvas(16 * len(P), 17)
        for k, q in enumerate(P):
            for x, y, t, a in q: c.tile(T[t], 16 * k + x, y, 0, a & 0x40, a & 0x80)
        return c

    def figure_colours(self, s):
        """The first 14 pictures have their own colours (15/B2FA, 0D/8000); the others those of the map, picked by bits 2 and 3 of a person (00/C1F0, C2BC). Taken: the most frequent."""
        if s < 14: return colours(self.b[0x68000 + 16 * self.b[0xAB2FA + s]:][:16])
        if not hasattr(self, '_worn'):
            self._worn = {}
            for m in range(384):
                sets = self.b[0xA9C84 + 13 * m + 6]
                for q in self.people(m): k = self.b[0x97000 + q['person']], (sets >> 4 if q['how'] & 8 else sets & 15) * 2 + (q['how'] >> 2 & 1); self._worn[k] = self._worn.get(k, 0) + 1
        return colours(self.b[0x680D0 + 16 * -max([(v, -p) for (k, p), v in self._worn.items() if k == s], default=(0, 0))[1]:][:16])

    # name, table of poses in bank 15, what is added to tile and flags (15/B3DC, B4FA, B66F, B712, B8D1, B9CC, B5EF, BC2A)
    VEHICLES = (('Chocobo', 0xC034, 0, 0), ('Black Chocobo', 0xBFB4, 0x90, 0x1A), ('Hovercraft', 0xBFB4, 0x48, 0x18), ('Enterprise', 0xBFB4, 0x78, 0x18), ('Falcon', 0xBFB4, 0xD8, 0x1C),
                ('Ship', 0xBFB4, 0x60, 0x18), ('Dwarf tank', 0xBFB4, 0xA8, 0x18), ('Lunar Whale', 0xBD97, 0, 0))

    def vehicle(self, k):
        """(canvas, colours) of a vehicle on the world maps: four directions with two pictures each; the last one is 32 x 32 with one."""
        name, table, tile, flags = self.VEHICLES[k]; b = self.b; at = 0xA8000 + table - 0x8000; big = name == 'Lunar Whale'
        c = Canvas(128, 32 if big else 16); pal = [x for p in range(8) for x in colours(b[0x68000 + 16 * p:][:16]) + [(0, 0, 0)] * 8]
        for n in range(4 if big else 8):
            for q in range(16 if big else 4):
                if big: x, y = b[at + 2 * q] - 8, b[at + 2 * q + 1] + 3 & 255; t, a = b[at + 32 + 32 * n + 2 * q:][:2]
                else: x, y, t, a = b[at + 16 * n + 4 * q:][:4]
                t += tile + 256 * (a + flags & 1); a += flags; src = 0xE0000 + 24 * (t - 0x30) if t >= 0x30 else 0xDC680 + 24 * (t - 0x20)
                c.tile(tiles(b[src:src + 24], 3)[0], n * (32 if big else 16) + x, y, 16 * (a >> 1 & 7), a & 0x40, a & 0x80)
        return c, pal

    # -- monsters ---------------------------------------------------------------------------------
    PICTURES, SHAPED, PLANS, SIZES, COLOURS = 0x7CA00, 0x7CE00, 0x74F00, 0x6FF5E, 0xE6E00

    def size(self, k): return self.b[self.SIZES + 2 * k], self.b[self.SIZES + 2 * k + 1]

    def battle_colours(self, k): return colours(self.b[self.COLOURS + 16 * k:][:32])

    def plan(self, k, count):
        """Tile numbers of a big monster, -1 for an empty place: FF is one, FE n are n of them (0E/CF00, 02/8CE1)."""
        p = 0x70000 + self.u(self.PLANS + 2 * k) - 0x8000; out = []
        while len(out) < count:
            c = self.b[p]; p += 1
            if c == 0xFE: out += [-1] * self.b[p]; p += 1
            else: out.append(-1 if c == 0xFF else c)
        return out[:count], p

    def monster_picture(self, i, shape=None):
        """(canvas, colours) of monster i (02/8F06): a plain block of tiles; bit 7: a plan; bit 6: a member of the party, whose first pose stands there."""
        how, pal, low, high = self.b[self.PICTURES + 4 * i:][:4]; bank = 9 + (high >> 4 & 7); at = bank * 0x8000 + ((low | high << 8) & 0xFFF) * 8; bpp = 3 if high & 0x80 else 4
        if how & 0x40 and not how & 0x80: return self.battle_poses(how & 0x3F, (0,), 16), self.battle_colours(pal)
        if how & 0x80 or shape is not None:
            _place, size, pal, slot, k = self.b[self.SHAPED + 5 * ((how & 0x3F) if shape is None else shape):][:5]; w, h = self.size(size & 0x3F); cells = self.plan(k, w * h)[0]
        else: w, h = self.size(how & 0x3F); cells = list(range(w * h))
        n = max(cells) + 1; T = tiles(self.b[at:at + n * 8 * bpp], bpp); c = Canvas(8 * w, 8 * h)
        for q, t in enumerate(cells):
            if 0 <= t < len(T): c.tile(T[t], q % w * 8, q // w * 8)
        return c, self.battle_colours(pal)

    # -- the party in battle ----------------------------------------------------------------------
    POSES, POSE_KIND, POSE_PLACES, JOB_COLOURS = 0x6F961, 0x6F83C, 0x6F861, 0xE7D00

    def battle_poses(self, k, poses=None, wide=24):
        """Whole poses of the party's sheet k, side by side: six tile numbers each (0D/F961), where they stand depends on the pose (0D/F83C, F861; 02/E41C); pose 36 has eight.
        Sheets 0 to 13 are the jobs, 14 the Pig; 15 and 16 have 27 tiles and five poses of their own (16/FC86); only the first two of 16, Anna, are whole."""
        poses = poses or ((31, 32) if k == 16 else range(31, 36) if k == 15 else range(10) if k == 14 else (*range(12), 36)); at = 0xD0000 + (0x800 * k if k < 15 else self.u(0xB7C86 + 2 * (k - 15)))
        T = tiles(self.b[at:at + (0x800 if k < 14 else 0x600 if k == 14 else 0x360)], 4); c = Canvas(wide * len(poses), 24); b = self.b
        for n, p in enumerate(poses):
            kind = b[self.POSE_KIND + p]; left = 8 if kind in (2, 6) else 0
            for q in range(8 if p == 36 else 6):
                t = b[self.POSES + 6 * p + q]; x, y = b[self.POSE_PLACES + 32 * kind + 4 * q:][:2]
                if t < len(T): c.tile(T[t], n * wide + left + (x ^ 128) - 128, y)
        return c

    def portrait(self, k):
        """(canvas, colours) of the faces in the menu, 32 x 32: 14 members, then Pig, Mini and Frog, which take the colours of the member (01/9273, 01/932E)."""
        T = tiles(self.b[0xED3C0 + 0x180 * k:][:0x180], 3); c = Canvas(32, 32)
        for i, t in enumerate(T): c.tile(t, i % 4 * 8, i // 4 * 8)
        return c, colours(self.b[0x686D0 + 16 * (k if k < 14 else 0):][:16])

    def tiny_poses(self, frog):
        """Mini (ten poses) or Frog (eight) in battle: tiles 8 x 8 of the small pictures at 0C/F9C0 (02/9063, DD99); the last pose lies and has two."""
        T = tiles(self.b[0x679C0:0x68000], 3); poses = range(22, 30) if frog else [*range(12, 19), 20, 21, 19]; c = Canvas(16 * len(poses), 8)
        for n, p in enumerate(poses):
            for q, t in enumerate(self.b[self.POSES + 6 * p + 4:][:2]):
                if t != 0xFF: c.tile(T[t - 0x40], 16 * n + 8 * q + (0 if self.b[self.POSE_KIND + p] == 0 else 4), 0)
        return c

    def job_colours(self, k): return colours(self.b[self.JOB_COLOURS + 32 * k:][:32])

    # -- battle backgrounds -----------------------------------------------------------------------
    BACKGROUNDS = 17

    def background(self, k, other=False):
        """(canvas, colours): 32 x 18 tiles (01/E8BD). Eight rows of plan [0], ten rows of ground (two that repeat) of pattern [2], over them eight rows of plan [1] if there is one; [3] moves the tiles of the ground."""
        b = self.b; top, middle, ground, more = b[0x6FCCB + 4 * k:][:4]; at = 0xE0000 + self.u(0xB7DB4 + 2 * k) - 0x8000; T = tiles(b[at:at + 40 * 24], 3); c = Canvas(256, 144)
        def lay(cells, row, add=0):
            for q, v in enumerate(cells):
                t = (v & 0x3F) + add
                if t < len(T): c.tile(T[t], q % 32 * 8, (row + q // 32) * 8, 32 if v & 0x40 else 16, False, v & 0x80)
        lay(b[0xB6D80 + 256 * top:][:256], 0); lay(b[0xB7880 + 64 * ground:][:64] * 5, 8, more)
        if middle: lay(b[0xB6D80 + 256 * middle:][:256], 8)
        pal = b[0x1F7BC + k] if other else k; q = 0x7D200 + 32 * pal; none = [(0, 0, 0)] * 8
        return c, none * 2 + colours(b[q:q + 16]) + none + colours(b[q + 16:q + 32]) + none

    # -- pictures of spells and attacks -----------------------------------------------------------
    ACTIONS = 0xA8

    def effect_tiles(self, k):
        """128 tiles of set k: 14 bits number a tile from 0C/B6C0 on (01/EB87), bit 14 mirrors, bit 15 turns it over (0C/F3C0, 02/FE2E)."""
        out = []
        for q in range(128):
            v = self.u(0x673C0 + 64 * k + 2 * q); at = 0x636C0 + 24 * (v & 0x3FFF); t = tiles(self.b[at:at + 24], 3)[0]
            if v & 0x8000: t = t[::-1]
            out.append([r[::-1] for r in t] if v & 0x4000 else t)
        return out

    def effect_script(self, k):
        """(columns, rows, group of frames, frames in order) of script k (0F/D5E0, 02/F6BC): 80 to FE move it, 88 with a number flashes, the others are frames."""
        p = 0x78000 + self.u(0x7D5E0 + 2 * k) - 0x8000; a, c = self.b[p], self.b[p + 1]; w, h = self.b[0x6FF3E + 2 * (a >> 4)], self.b[0x6FF3F + 2 * (a >> 4)]; out = []; p += 2
        while self.b[p] != 0xFF:
            v = self.b[p]; p += 2 if v == 0x88 else 1
            if v < 0x80: out.append(v)
        return w, h, c & 7, out

    def effect_frame(self, w, h, group, n, T):
        """Cells of 16 x 16, row by row: bits 0 to 4 the cell of the set, 1F none, bit 5 mirrors, bit 6 turns it over; a byte from 80 on is repeated (0F/DDE0, 02/FD99)."""
        p = 0x78000 + self.u(0x7DDE0 + 2 * (128 * group + n)) - 0x8000; cells = []
        while len(cells) < w * h and self.b[p] != 0xFF:
            v = self.b[p]; cells += [v & 0x7F] * (self.b[p + 1] if v & 0x80 else 1); p += 2 if v & 0x80 else 1
        c = Canvas(16 * w, 16 * h)
        for q, v in enumerate(cells[:w * h]):
            if v & 0x1F == 0x1F: continue
            t = self.b[0xB7CCB + (v & 0x1F)] - 0x80; hf, vf = v >> 5 & 1, v >> 6 & 1
            for i in range(4): c.tile(T[t + (i & 1 ^ hf) + 16 * (i >> 1 ^ vf)], q % w * 16 + (i & 1) * 8, q // w * 16 + (i >> 1) * 8, 0, hf, vf)
        return c

    def effect(self, action):
        """([frames], colours) of actions 1 to A8, the spells and attacks (0F/A050, 02/EAC9): palette, set of tiles, script; FF or no script: drawn by the program alone."""
        pal, tiles_, script, how = self.b[0x7A050 + 4 * (action - 1):][:4]
        if script == 0xFF or how == 0xFF: return [], None
        w, h, group, order = self.effect_script(script); T = self.effect_tiles(tiles_); return [self.effect_frame(w, h, group, n, T) for n in dict.fromkeys(order)], colours(self.b[0x74B00 + 16 * pal:][:16])

    SUMMONS = 17

    def summon(self, k):
        """([poses], colours) of the figure that action 4D + k calls (02/EA82, 01/FE19): tiles 0D/87F0, the numbers they go to 0D/F260, cells of 16 x 16 0D/F660, size 13/FA59, poses 13/FA9D. Shown mirrored, so that it looks at the monsters (01/FEB9)."""
        b = self.b; bank = 0x68000 - 0x8000; at = bank + self.u(0x687F0 + 2 * k); p = bank + self.u(0x6F260 + 2 * k); T = {}
        while b[p] != 0xFF:
            if not b[p] & 0x80: T[b[p]] = tiles(b[at:at + 24], 3)[0]; at += 24
            p += 1
        _x, _y, w, h = b[0x9FA59 + 4 * k:][:4]; out = []
        for f in dict.fromkeys(b[0x9FA9D + 4 * k:][:4]):
            q = bank + self.u(0x6F660 + 2 * f); c = Canvas(16 * w, 16 * h); n = 0
            while n < w * h:
                v = b[q]; q += 1
                if v == 0xFE: n += b[q]; q += 1; continue
                if v != 0xFF:
                    for i in range(4):
                        if v + (i & 1) + 16 * (i >> 1) in T: c.tile(T[v + (i & 1) + 16 * (i >> 1)], n % w * 16 + (8, 0)[i & 1], n // w * 16 + (i >> 1) * 8, 0, True)
                n += 1
            out.append(c)
        return out, self.battle_colours(b[0x6FE4C + k])

    WEAPONS = 0x64

    def weapon(self, item):
        """([pictures], colours) of weapon item (0F/9E10, 02/D8BD): what is in the hand, then what flies or hits, tile sets at 1C/D900. The program always loads two squares; the second is left out where it is another weapon's. From 60 on: bare hands, claws and monsters."""
        pal, hand, hit, _how = self.b[0x79E10 + 4 * item:][:4]; at = 0xE5900; out = []; first = self.b[0xB7B6D + hand]
        def square(n):
            T = tiles(self.b[at + 24 * n:at + 24 * n + 96], 3); c = Canvas(16, 16)
            for i, t in enumerate(T): c.tile(t, (i & 1) * 8, (i >> 1) * 8)
            return c
        used = [set(self.b[0x79E10 + k:0x79E10 + 4 * 0x60:4]) for k in (1, 2)]; pair = lambda k, q: (0, 1) if k + 1 not in used[q] else (0,)
        out += [square(first + 4 * k) for k in pair(hand, 0)]; n = self.b[0xB7B57 + hit]
        if hit >= 8: out += [square(n + 4 * k) for k in pair(hit, 1)]
        else:
            T = tiles(self.b[at + 24 * n:at + 24 * (n + 16)], 3); c = Canvas(128, 8)
            for i, t in enumerate(T): c.tile(t, i * 8, 0)
            out.append(c)
        return out, colours(self.b[0x74B00 + 16 * pal:][:16])

    # -- sound ------------------------------------------------------------------------------------
    SOUND, SONGS, SAMPLES, EFFECTS = 0x24000, 70, 22, 128                       # five tables at 04/C000: songs, samples, samples of a song, loops, tuning

    def blob(self, table, i):
        """(offset, bytes) of block i: a three-byte place from 04/C000 on, its length, its bytes (04/817F, 864E)."""
        at = self.SOUND + self.u(self.SOUND + self.u(self.SOUND + table, 3) + 3 * i, 3); return at, self.b[at + 2:at + 2 + self.u(at)]

    def song(self, i):
        """(bytes, start of each of the eight voices). The program puts them at 0x2000 of the sound memory; the starts come first."""
        d = self.blob(0, i)[1]; return d, [int.from_bytes(d[2 * k:2 * k + 2], 'little') - 0x2000 for k in range(8)]

    def instruments(self, i):
        """Samples of a song in order; its programs 40, 41 ... mean them."""
        p = self.SOUND + self.u(self.SOUND + 6, 3) + 32 * i; return [v for v in (self.u(p + 2 * k) for k in range(16)) if v]

    def follow(self, d, heads):
        """{place: length} of every command that a voice reaches."""
        seen = {}; todo = [h for h in heads if 0 <= h < len(d)]
        while todo:
            p = todo.pop()
            while p < len(d) and p not in seen:
                c = d[p]; n = 1 + (SPC_LEN[c - 0xD2] if c >= 0xD2 else 0); seen[p] = n
                if c in (0xF4, 0xF5): todo.append((d[p + n - 2] | d[p + n - 1] << 8) - 0x2000 & 0xFFFF)
                if c in (0xF1, 0xF4) or c >= 0xF7: break
                p += n
        return seen

    def voice(self, d, p, own, ch, loops, until=None):
        """(events, tempo changes, ticks, loops?) of the voice that starts at p: so many passes of its endless loop, or as many as fill `until` ticks."""
        t = steps = 0; octave = 4; ev = []; tempo = []; stack = []; held = None; passes = {}; endless = False
        more = lambda at: t < until if until else passes.get(at, 1) < loops
        while p < len(d) and steps < 300000:
            steps += 1; c = d[p]; a = d[p + 1:p + 4]; at = p
            if c < 0xD2:
                n, dur = divmod(c, 15); p += 1
                if n != 13 and held is not None: ev.append((t, 0, bytes((0x80 | ch, held, 0)))); held = None
                if n < 12: held = max(0, min(127, octave * 12 + n)); ev.append((t, 2, bytes((0x90 | ch, held, 100))))
                t += NOTE[dur]; continue
            n = SPC_LEN[c - 0xD2]; target = (d[p + n - 1] | d[p + n] << 8) - 0x2000 & 0xFFFF if n > 1 else 0; p += 1 + n
            if c == 0xDA: octave = a[0]
            elif c == 0xE1: octave += 1
            elif c == 0xE2: octave -= 1
            elif c == 0xDB: k = a[0] - 0x40; ev.append((t, 1, bytes((0xC0 | ch, (own[k] - 1 if 0 <= k < len(own) else 0x40 + a[0]) & 127))))
            elif c in (0xF2, 0xF3): ev.append((t, 1, bytes((0xB0 | ch, 7 if c == 0xF2 else 10, a[2] >> 1))))
            elif c == 0xD2: tempo.append((t, max(1, a[2])))
            elif c == 0xE0: stack.append([p, a[0] + 1 if a[0] else 0, 0])                # start, passes left (0: endless), number of the pass
            elif c == 0xF0 and stack:
                s = stack[-1]
                if s[1] == 1: stack.pop()
                elif s[1]: s[1] -= 1; p = s[0]
                else:
                    endless = True
                    if not more(at): break
                    passes[at] = passes.get(at, 1) + 1; p = s[0]
            elif c == 0xF5 and stack:
                s = stack[-1]; s[2] += 1
                if s[2] == a[0]:
                    p = target
                    if s[1]:
                        s[1] -= 1
                        if not s[1]: stack.pop()
            elif c == 0xF4:
                if target <= at:
                    endless = True
                    if not more(at): break
                    passes[at] = passes.get(at, 1) + 1
                p = target
            elif c == 0xF1 or c >= 0xF7: break
        if held is not None: ev.append((t, 0, bytes((0x80 | ch, held, 0))))
        return ev, tempo, t, endless

    def song_voices(self, i, loops=2):
        d, heads = self.song(i); own = self.instruments(i); jobs = [(p, k if k < 9 else k + 1) for k, p in enumerate(heads) if 0 <= p < len(d)]
        out = [self.voice(d, p, own, ch, loops) for p, ch in jobs]; longest = max([v[2] for v in out], default=0)
        return [self.voice(d, p, own, ch, loops, longest) if v[3] and v[2] < longest else v for v, (p, ch) in zip(out, jobs)]

    def song_midi(self, i, loops=2):
        """MIDI with two passes of the endless loop; voices with a shorter loop of their own play on. 8000 / 36 steps a second, a tick each time the sum of the tempo passes 256."""
        V = self.song_voices(i, loops); return midi([v[0] for v in V], [(t, 48 * 256 * 36e6 / 8000 / x) for v in V for t, x in v[1]])

    def loop_start(self, i): return self.u(self.SOUND + self.u(self.SOUND + 9, 3) + 4 * i + 2)

    def sample_wav(self, i): return wav(self.blob(3, i)[1], self.loop_start(i))

    def sound_memory(self):
        """The sound program and its own data as they lie in the memory of the sound CPU (04/8683: length, place, bytes)."""
        ram = bytearray(65536); p = 0x20683
        while self.u(p): n, at = self.u(p), self.u(p + 2); ram[at:at + n] = self.b[p + 4:p + 4 + n]; p += 4 + n
        return ram


def checks(r):
    """{claim: (hits, of)}"""
    b, u, out = r.b, r.u, {}; good = total = 0
    for w, (_n, table, base, width, height) in enumerate(r.WORLDS):
        for y in range(height):
            p = base + u(table + 2 * y); n = 0
            while n < width:
                c = b[p]; p += 1
                if c & 0x80: n += b[p] + 1; p += 1
                else: n += 4 if w == 0 and c in (0, 16, 32, 48) else 1
            total += 1; good += n == width and b[p] == 0xFF and (y == height - 1 or p + 1 == base + u(table + 2 * y + 2))
    out['rows of the worlds: full, closed by FF, the next one follows'] = (good, total)
    M = [r.map_info(m) for m in range(384)]; out['maps whose tileset, palettes and figures exist'] = (sum(i['tileset'] < 16 and i['palette'] < 31 for i in M), 384)
    used = {k: r.effect_script(k) for k in range(0x4F)}; st = sorted({u(0x7D5E0 + 2 * k) for k in used}); ends = set()
    for a in st:
        p = 0x78000 + a - 0x8000 + 2
        while b[p] != 0xFF: p += 2 if b[p] == 0x88 else 1
        ends.add(p + 1 - 0x70000)
    out['scripts of spell pictures that end where the next begins'] = (1 + sum(a in ends for a in st[1:]), len(st)); good = total = 0
    for w, h, group, order in used.values():
        for n in order:
            p = 0x78000 + u(0x7DDE0 + 2 * (128 * group + n)) - 0x8000; k = 0
            while k < w * h and b[p] != 0xFF: k += b[p + 1] if b[p] & 0x80 else 1; p += 2 if b[p] & 0x80 else 1
            total += 1; good += k == w * h
    out['their frames, which fill columns x rows exactly'] = (good, total)
    plans = {(0x70000 + u(r.PLANS + 2 * b[r.SHAPED + 5 * k + 4]) - 0x8000, r.size(b[r.SHAPED + 5 * k + 1] & 63)) for k in range(64)}; q = sorted((a, r.plan(next(b[r.SHAPED + 5 * k + 4] for k in range(64) if 0x70000 + u(r.PLANS + 2 * b[r.SHAPED + 5 * k + 4]) - 0x8000 == a), w * h)[1]) for a, (w, h) in plans)
    out['plans of big monsters: the next one follows (one gap, one that shares its end)'] = (1 + sum(e == c for (_a, e), (c, _e) in zip(q, q[1:])), len(q)); good = 0
    for i in range(r.SONGS):
        d, heads = r.song(i); f = r.follow(d, heads); p = 16
        while p in f: p += f[p]
        good += p == len(d)
    out['songs in which every byte belongs to one command (two keep a voice that no start names)'] = (good, r.SONGS)
    V = [t for t in ({v[2] for v in r.song_voices(i)} for i in range(r.SONGS)) if t]; out['songs with sound whose voices all last the same'] = (sum(len(t) == 1 for t in V), len(V))
    S = [r.blob(3, i)[1] for i in range(1, r.SAMPLES + 1)]; out['samples made of whole blocks with an end mark'] = (sum(len(d) % 9 == 0 and d[-9] & 1 for d in S), r.SAMPLES)
    q = sorted({r.blob(t, i)[0]: r.blob(t, i)[0] + 2 + len(r.blob(t, i)[1]) for t, n in ((0, range(r.SONGS)), (3, range(1, r.SAMPLES + 1))) for i in n}.items()); out['songs and samples that follow each other'] = (1 + sum(e == c for (_a, e), (c, _e) in zip(q, q[1:])), len(q))
    return out


def row(pictures, gap=2):
    """Pictures side by side on one canvas."""
    c = Canvas(sum(p.w + gap for p in pictures) - gap, max(p.h for p in pictures)); x = 0
    for p in pictures:
        for y in range(p.h): c.rows[y][x:x + p.w] = p.rows[y]
        x += p.w + gap
    return c


KINDS = ('worlds', 'figures', 'vehicles', 'party', 'portraits', 'monsters', 'backgrounds', 'effects', 'summons', 'weapons', 'songs', 'samples')


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true'); A.add_argument('--maps', nargs='*', type=int)
    for k in KINDS: A.add_argument('--' + k, action='store_true')
    q = A.parse_args(); r = Media(q.rom)
    if q.check:
        for k, (n, of) in checks(r).items(): print('%-88s %d / %d' % (k, n, of))
    want = [k for k in KINDS if q.all or getattr(q, k)]; maps = range(384) if q.all or q.maps == [] else q.maps or ()
    if not want and not maps: return
    if not q.out: sys.exit('--out DIR is needed')
    export(r, q.out, want, maps)


def export(r, out, want, maps=()):
    """Pictures, songs and samples of the kinds in ``want`` into folders of ``out``."""
    def save(kind, name, canvas, pal): os.makedirs(os.path.join(out, kind), exist_ok=True); png(os.path.join(out, kind, name + '.png'), canvas.w, canvas.h, canvas.rows, (list(pal) + [(0, 0, 0)] * 256)[:256], 16)
    def raw(kind, name, data):
        os.makedirs(os.path.join(out, kind), exist_ok=True)
        with open(os.path.join(out, kind, name), 'wb') as f: f.write(data)
    for m in maps: os.makedirs(os.path.join(out, 'maps'), exist_ok=True); png(os.path.join(out, 'maps', 'map%03d.png' % m), 512, 512, r.map_image(m))
    for k in want:
        if k == 'worlds':
            for w in range(3): os.makedirs(os.path.join(out, k), exist_ok=True); W, H, rows = r.world_image(w); png(os.path.join(out, k, r.WORLDS[w][0] + '.png'), W, H, rows)
        elif k == 'figures': [save(k, 'figure%02x' % i, r.figure(i), r.figure_colours(i)) for i in range(r.FIGURES)]
        elif k == 'vehicles': [save(k, r.VEHICLES[i][0].lower().replace(' ', '_'), *r.vehicle(i)) for i in range(len(r.VEHICLES))]
        elif k == 'party': [save(k, 'sheet%02d' % i, r.battle_poses(i), r.job_colours(i if i < 14 else {15: 14, 16: 15}.get(i, 0))) for i in range(17)]; [save(k, n, r.tiny_poses(f), r.job_colours(0)) for f, n in enumerate(('mini', 'frog'))]
        elif k == 'portraits': [save(k, 'face%02d' % i, *r.portrait(i)) for i in range(17)]
        elif k == 'monsters': [save(k, 'monster%03d' % i, *r.monster_picture(i)) for i in range(224)]
        elif k == 'backgrounds': [save(k, 'background%02d%s' % (i, 'b' * o), *r.background(i, o)) for i in range(r.BACKGROUNDS) for o in (0, 1) if not o or r.b[0x1F7BC + i]]
        elif k == 'effects':
            for i in range(1, r.ACTIONS + 1):
                f, pal = r.effect(i)
                if f: save(k, 'action%02x' % i, row(f), pal)
        elif k == 'summons':
            for i in range(r.SUMMONS): f, pal = r.summon(i); save(k, 'action%02x' % (0x4D + i), row(f), pal)
        elif k == 'weapons':
            for i in range(r.WEAPONS): f, pal = r.weapon(i); save(k, 'weapon%02x' % i, row(f), pal)
        elif k == 'songs': [raw(k, 'song%02d.mid' % i, r.song_midi(i)) for i in range(r.SONGS)]
        else: [raw(k, 'sample%02d.wav' % i, r.sample_wav(i)) for i in range(1, r.SAMPLES + 1)]


if __name__ == '__main__': main()
