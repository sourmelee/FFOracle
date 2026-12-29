#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): maps and the world as pictures, with their doors, chests, ways and people.

  python3 -B tools/ff2_nes_media.py ROM.nes --check             # every map: its layout, squares and colours are read whole
  python3 -B tools/ff2_nes_media.py ROM.nes --map 1 OUT.ppm     # one map, 512 by 512 dots; with --people those of a new game stand on it
  python3 -B tools/ff2_nes_media.py ROM.nes --figures OUT.ppm   # every look of a person, turned down
  python3 -B tools/ff2_nes_media.py ROM.nes --monsters OUT.ppm  # every monster as a battle draws it
  python3 -B tools/ff2_nes_media.py ROM.nes --monster 5 OUT.ppm # one monster
  python3 -B tools/ff2_nes_media.py ROM.nes --grounds OUT.ppm   # the 16 strips behind battles
  python3 -B tools/ff2_nes_media.py ROM.nes --members OUT.ppm   # the nine who fight, eight poses each; --strokes: every weapon's stroke; --looks: every spell's tiles
  python3 -B tools/ff2_nes_media.py ROM.nes --marks 1           # its doors, chests, ways to other maps and people
  python3 -B tools/ff2_nes_media.py ROM.nes --world 60 90 64 48 OUT.ppm    # a part of the world: from square 60,90, 64 across and 48 down
  python3 -B tools/ff2_nes_media.py ROM.nes --entrances         # where the world leads into maps

Reads the owner's file and writes only the picture that is named; pictures hold game graphics and belong
outside the repository. Places are those of docs/games/ff2-nes.md; the colours of the console are the common
table of tools/ff3_nes_media.py.
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes
from ff3_nes_media import COLOURS

BANK = ff2_nes.BANK
PICTURES = 3 * BANK                                            # bank 03: the tiles of maps
FIRST_TWO = (PICTURES + 0x1EC0, 0x20)                          # two tiles by the kind of map (00:B000, bits 7 to 5)
SETS = (PICTURES + 0x0000, PICTURES + 0x0240, 0x240)           # 36 tiles, by bit 0 of 00:B300
SMALL = (PICTURES + 0x0480, 0xC0, 0x3E5F8)                    # 12 tiles, by bits 4 to 1 of 00:B300 through the list 0F:E5F8 (ten places)
LARGE = (PICTURES + 0x0C00, 0x3C0, 0x3E602)                   # 60 tiles, by bits 7 to 5 through the list 0F:E602 (five places)
FONT = (9 * BANK + 0x0A00, 0x6E0, 0x920)                       # from tile 6E on: letters and frames out of bank 09
LOOKS = 0x0D00                                                 # 00:8D00 + kind: the look of a person (00 to 2E)
FIGURES = (2 * BANK + 0x1B00, 2 * BANK + 0x3B00, 0x3E6C3)      # 16 tiles of a look: 02:9B00 + 100 * look below 20; else 02:BB00 + the word at 0F:E6C3 + 2 * (look - 20) (0F:E66E)
POSES = 3 * BANK + 0x2DC2                                      # 03:ADC2: four places (right, left, down, up) of two frames of four tiles with their bits


class Maps:
    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def header(self, m): return self.b[0x2000 + 16 * m:0x2010 + 16 * m]

    def kind(self, m): return self.b[0x3000 + m]              # 00:B000

    def choice(self, m): return self.b[0x3300 + m]            # 00:B300

    def lists(self, m):
        """(four lists of 128: the tiles of a square; four lists of 128: the squares of a block; 128 colours; 128 pairs of what a square does) (00:9E3B)."""
        second = self.choice(m) & 1; b = self.b
        cut = lambda first, both: b[first + (0x100 if second else 0):][:0x40] + b[both:][:0x40]
        tiles = [cut(0x0400 + 0x40 * k, 0x0600 + 0x40 * k) for k in range(4)]; blocks = [cut(0x0700 + 0x40 * k, 0x0900 + 0x40 * k) for k in range(4)]
        colours = b[0x0A40 if second else 0x0A00:][:0x40] + b[0x0A80:][:0x40]
        does = [(b[0x0B00 + 2 * i], b[0x0B01 + 2 * i]) for i in range(128)]
        return tiles, blocks, colours, does

    def squares(self, m):
        """32 rows of 32 squares, as the program lays them out before chests and doors are looked at (00:9D8D)."""
        blocks, _end = self.rom.layout(self.rom.layout_of(m)); blocks = blocks + bytes(256 - len(blocks)); _tiles, four, _c, _d = self.lists(m); rows = [bytearray(32) for _ in range(32)]
        for i, v in enumerate(blocks[:256]):
            x, y = 2 * (i & 15), 2 * (i >> 4); rows[y][x], rows[y][x + 1], rows[y + 1][x], rows[y + 1][x + 1] = (four[k][v & 0x7F] for k in range(4))
        return rows

    def entry(self, m): return self.b[0x3000 + m] & 0x1F, self.b[0x3100 + m]      # where the party stands on entering (0F:CAD8)

    def world_way(self, n): return self.b[0x34C0 + n], self.b[0x34E0 + n]        # where on the world way out ``n`` leads (0F:CB0D)

    def marks(self, m):
        """[(x, y, what, number)] of the squares 39 to 3F of a map in the order the program meets them (row by row, 00:9DD0): each takes the next
        of the map's bytes 7 to 15 as its number (00:9F24). what: 'chest' (the number of the chest), 'door' and 'way' (the map they lead into; a
        door numbered 0 is the lower half of a doorway and is not reached), 'special'."""
        h = self.header(m); out = []; names = {0x39: 'chest', 0x3A: 'door', 0x3B: 'special'}
        for y, row in enumerate(self.squares(m)):
            for x, v in enumerate(row):
                if 0x39 <= v <= 0x3F: out.append((x, y, names.get(v, 'way'), h[7 + len(out)] if len(out) < 9 else None))
        return out

    def leaves(self, m):
        """[(x, y, what)] of the squares that end a map: 'back' to where one came from (bit 6 of what the square does), 'world' out to the world
        at the map's way (bits 7 and 6)."""
        does = self.lists(m)[3]
        return [(x, y, 'world' if does[v][0] & 0x80 else 'back') for y, row in enumerate(self.squares(m)) for x, v in enumerate(row) if v < 0x39 and does[v][0] & 0x40]

    def people(self, m):
        """[(kind, x, y, flags, there at the start)] of the people of a map (03:B26F): three bytes each, the kind, then across in the low five bits
        with three flags above them (80: stands still; 40: moves its legs where it stands; 20: never moves its legs, 03:B1BB), then down. A person is there while the flag of its kind is set (6040 + kind / 8); the
        flags a new game starts with are at 00:8AC0."""
        n = self.header(m)[0] & 0x7F; b = self.b
        rows = b[0x3500 + 36 * n:][:36] if n < 0x40 else b[0x3E00 + 3 * (n & 0x3F):][:3]
        return [(k, x & 0x1F, y & 0x1F, x & 0xE0, bool(b[0x0AC0 + (k >> 3)] >> (k & 7) & 1)) for k, x, y in zip(rows[0::3], rows[1::3], rows[2::3]) if k]

    def look(self, kind): return self.b[LOOKS + kind]

    def figure_tiles(self, kind):
        """The 256 bytes (16 tiles) the screen gets for a person of ``kind`` (0F:E607). Looks from 24 on have four tiles of their own, 20 to 23 eight;
        the rest of the 256 bytes is what follows in the cartridge."""
        b = self.b; v = self.look(kind)
        at = FIGURES[0] + 0x100 * v if v < 0x20 else FIGURES[1] + (b[FIGURES[2] + 2 * (v - 0x20)] | b[FIGURES[2] + 2 * (v - 0x20) + 1] << 8)
        return b[at:at + 0x100]

    def pose(self, way=2, frame=0):
        """Four (tile, bits) of a pose: upper left, lower left, upper right, lower right. way: 0 right, 1 left, 2 down, 3 up (03:ADC2); bits: 40 turned over
        sideways, the low two the row of colours (2 the upper half, 3 the lower)."""
        b = self.b; p = 3 * BANK + (b[POSES + 2 * way] | b[POSES + 2 * way + 1] << 8) - 0x8000 + 8 * frame
        return [(b[p + 2 * i], b[p + 2 * i + 1]) for i in range(4)]

    def people_rows(self, m):
        """The two rows of colours of people in a map: bytes 4 and 5 of its 16 (00:9D1E); the first colour of a row is not drawn."""
        h = self.header(m); b = self.b; return {k + 2: (None, b[0x0E00 + h[4 + k]], b[0x0E80 + h[4 + k]], b[0x0F00 + h[4 + k]]) for k in (0, 1)}

    def figure(self, m, kind, way=2, frame=0):
        """16 rows of 16 colours of the console (None where nothing is drawn) of a person of ``kind`` in the colours of map ``m``."""
        tiles = self.figure_tiles(kind); rows = self.people_rows(m); out = [[None] * 16 for _ in range(16)]
        for i, (t, bits) in enumerate(self.pose(way, frame)):
            q = tiles[16 * (t & 15):16 * (t & 15) + 16]; row = rows.get(bits & 3, (None, 0x0F, 0x10, 0x30))
            for y in range(8):
                for x in range(8):
                    sx = 7 - x if bits & 0x40 else x; out[8 * (i & 1) + y][8 * (i >> 1) + x] = row[(q[y] >> 7 - sx & 1) | (q[8 + y] >> 7 - sx & 1) << 1]
        return out

    def walker(self, who, way=2, frame=0):
        """16 rows of 16 colours of the party on a map: ``who`` (0 to 8) is the first member that stands (0F:E4B3). Sixteen tiles each from 02:9B00; the poses are those of people in the first two
        rows of colours, whose third colour is the member's own (0:83A0, two each: the upper half and the lower, 00:9CE0) and whose others are 0:8390."""
        b = self.b; tiles = b[FIGURES[0] + 0x100 * who:][:0x100]; rows = [(None, b[0x391 + 4 * k], b[0x3A0 + 2 * who + k], b[0x393 + 4 * k]) for k in (0, 1)]; out = [[None] * 16 for _ in range(16)]
        for i, (t, bits) in enumerate(self.pose(way, frame)):
            q = tiles[16 * (t & 15):16 * (t & 15) + 16]; row = rows[bits & 1]
            for y in range(8):
                for x in range(8): sx = 7 - x if bits & 0x40 else x; out[8 * (i & 1) + y][8 * (i >> 1) + x] = row[(q[y] >> 7 - sx & 1) | (q[8 + y] >> 7 - sx & 1) << 1]
        return out

    def patterns(self, m):
        """The 256 tiles the screen holds for a map, 16 bytes each (0F:E528)."""
        b = self.b; c = self.choice(m); out = bytearray(0x1000); p = 0
        for src, n in ((FIRST_TWO[0] + 0x20 * (self.kind(m) >> 5), FIRST_TWO[1]), (SETS[c & 1], SETS[2]), (SMALL[0] + 16 * b[SMALL[2] + (c >> 1 & 15)], SMALL[1]), (LARGE[0] + 16 * b[LARGE[2] + (c >> 5)], LARGE[1])):
            out[p:p + n] = b[src:src + n]; p += n
        out[FONT[1]:FONT[1] + FONT[2]] = b[FONT[0]:FONT[0] + FONT[2]]; return bytes(out)

    def palette(self, m):
        """Four rows of four colours of the console: three by the map's bytes 1 to 3, the fourth that of the windows (00:9CF7)."""
        h = self.header(m); b = self.b
        return [(0x0F, b[0x0E00 + h[k]], b[0x0E80 + h[k]], b[0x0F00 + h[k]]) for k in (1, 2, 3)] + [(0x0F, 0x00, 0x02, 0x30)]

    def picture(self, m, people=False):
        """(width, height, RGB bytes) of a map; with ``people`` the ones who are there in a new game stand on it, turned down."""
        tiles, _blocks, colours, _does = self.lists(m); pat = self.patterns(m); pal = self.palette(m); squares = self.squares(m); rgb = bytearray(512 * 512 * 3)
        for sy in range(32):
            for sx in range(32):
                s = squares[sy][sx] & 0x7F; row = pal[colours[s] & 3]
                for k in range(4):
                    t = tiles[k][s]; q = pat[16 * t:16 * t + 16]; ox, oy = 16 * sx + 8 * (k & 1), 16 * sy + 8 * (k >> 1)
                    for y in range(8):
                        lo, hi = q[y], q[8 + y]; at = ((oy + y) * 512 + ox) * 3
                        for x in range(8):
                            c = row[(lo >> 7 - x & 1) | (hi >> 7 - x & 1) << 1] & 0x3F; rgb[at + 3 * x:at + 3 * x + 3] = COLOURS[3 * c:3 * c + 3]
        for kind, px, py, _flags, there in (self.people(m) if people else ()):
            if not there: continue
            for y, line in enumerate(self.figure(m, kind)):
                for x, c in enumerate(line):
                    if c is not None: at = ((16 * py + y) * 512 + 16 * px + x) * 3; rgb[at:at + 3] = COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]
        return 512, 512, bytes(rgb)

    def figures(self):
        """(width, height, RGB bytes): every look that a person on a map has, turned down, in the colours of the first map it stands on; 16 to a row."""
        first = {}
        for m in range(256):
            for kind, _x, _y, _f, _t in self.people(m): first.setdefault(self.look(kind), (m, kind))
        looks = sorted(first); w, h = 16 * 17, 17 * ((len(looks) + 15) // 16); rgb = bytearray(b'\x40\x40\x40' * (w * h))
        for i, v in enumerate(looks):
            m, kind = first[v]
            for y, line in enumerate(self.figure(m, kind)):
                for x, c in enumerate(line):
                    if c is not None: at = ((17 * (i // 16) + y) * w + 17 * (i % 16) + x) * 3; rgb[at:at + 3] = COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]
        return w, h, bytes(rgb), looks


class World:
    """The world: 256 by 256 squares, 128 kinds of square with their own tiles (the whole of 02:8000), colours and two bytes of what they do
    (00:8000 to 00:839F, copied by 00:9CA5 and 00:9CC3; the tiles by 0F:E4F7)."""

    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def rows(self): return [self.rom.world_row(y)[0] for y in range(256)]

    def does(self, v): return self.b[2 * v], self.b[2 * v + 1]

    def palette(self): return [tuple(self.b[0x0380 + 4 * k:0x0384 + 4 * k]) for k in range(4)]

    def square(self, v):
        """16 rows of 16 dots (48 bytes each) of square ``v``."""
        b = self.b; row = self.palette()[b[0x0300 + v] & 3]; out = [bytearray(48) for _ in range(16)]
        for k in range(4):
            t = b[0x0100 + 0x80 * k + v]; q = b[2 * BANK + 16 * t:2 * BANK + 16 * t + 16]
            for y in range(8):
                for x in range(8):
                    c = row[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1] & 0x3F; at = 3 * (8 * (k & 1) + x); out[8 * (k >> 1) + y][at:at + 3] = COLOURS[3 * c:3 * c + 3]
        return [bytes(r) for r in out]

    def picture(self, x0=0, y0=0, w=256, h=256):
        """(width, height, RGB bytes) of a part of the world, in squares."""
        S = [self.square(v) for v in range(128)]; rows = self.rows()[y0:y0 + h]
        return 16 * w, 16 * len(rows), b''.join(b''.join(S[v][k] for v in row[x0:x0 + w]) for row in rows for k in range(16))

    def entrance(self, n):
        """(map, across, down): where entrance ``n`` of the world leads (0F:C1C7; three lists of 32 at 00:B480, 00:B400 and 00:B440)."""
        return self.b[0x3480 + n], self.b[0x3400 + n], self.b[0x3440 + n]

    def entrances(self):
        """{entrance: [(x, y)]} of the squares of the world that lead into a map (bit 7 of the first byte of what they do; the second byte is
        the number of the entrance; 0F:C509)."""
        out = {}
        for y, row in enumerate(self.rows()):
            for x, v in enumerate(row):
                first, second = self.does(v)
                if first & 0x80: out.setdefault(second, []).append((x, y))
        return out


class Battle:
    """Monsters as a battle draws them. A formation names one of eight sets of 224 tiles (0F:FB62: bank 07 + set / 4, E00 bytes from 8000 + E00 * (set and 3), the
    tiles 20 to FF), for each of its four kinds a size and one of two rows of colours (0B:98D7 to 0B:9913). Sizes 0 to 8 are tiles in a row from a first one
    (0B:9FA5, 0B:9F14); sizes 9 to F fill the field alone from a list of tiles and a list of colours for every two by two (0B:9F57, 0B:A22F)."""
    WIDE, HIGH, FIRST = 11 * BANK + 0x0DBE, 11 * BANK + 0x0DCE, 11 * BANK + 0x1FA5      # 0B:8DBE, 0B:8DCE (16 each, in tiles), 0B:9FA5 (9)
    LARGE, LARGE_ROWS = 11 * BANK + 0x0DDE, 11 * BANK + 0x1216                         # 0B:8DDE: 90 bytes a size from 9 (the last, F, has D8); 0B:9216: 9 bytes a size (the last 14)
    ROWS = (0x1700, 0x1780, 0x1800)                                                    # 00:9700, 00:9780, 00:9800: the three colours of a row (0F:FC03)

    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def tiles(self, n):
        at = (7 + (n >> 2)) * BANK + 0xE00 * (n & 3); return self.b[at:at + 0xE00]

    def row(self, n): return (0x0F,) + tuple(self.b[at + n] for at in self.ROWS)

    def kinds(self, f):
        """[(monster, size, which row of colours)] for the four kinds of formation ``f``; a monster FF is none."""
        r = self.rom.row('formations', f); who = list(self.rom.row('monster_sets', r['monsters']).values())
        sizes = (r['sizes_0'] >> 4, r['sizes_0'] & 15, r['sizes_1'] >> 4, r['sizes_1'] & 15)
        return [(who[k], sizes[k], r['flags'] >> 7 - k & 1) for k in range(4)]

    def size(self, s): return self.b[self.WIDE + s], self.b[self.HIGH + s]

    def cells(self, s):
        """(width, height, tile of every cell row by row, row of colours of every cell or None for the kind's own)."""
        w, h = self.size(s); b = self.b
        if s < 9: first = b[self.FIRST + s]; return w, h, [first + i & 0xFF for i in range(w * h)], None
        at = self.LARGE + 0x90 * (s - 9); tiles = list(b[at:at + w * h]); packed = b[self.LARGE_ROWS + 9 * (s - 9):][:14]; across = w // 2
        two = [packed[i >> 2] >> 6 - 2 * (i & 3) & 3 for i in range(across * (h // 2))]
        return w, h, tiles, [two[(y // 2) * across + x // 2] for y in range(h) for x in range(w)]

    def picture(self, f, k):
        """(width, height, rows of colours of the console) of kind ``k`` of formation ``f``, or None when the formation has no such kind."""
        r = self.rom.row('formations', f); who, s, bit = self.kinds(f)[k]
        if who == 0xFF: return None
        tiles = self.tiles(r['flags'] & 7); rows = (self.row(r['colours_0']), self.row(r['colours_1'])); w, h, cells, own = self.cells(s); out = [[0x0F] * (8 * w) for _ in range(8 * h)]
        for i, t in enumerate(cells):
            if t < 0x20: continue
            q = tiles[16 * (t - 0x20):16 * (t - 0x20) + 16]; row = rows[(own[i] if own else bit) & 1]; ox, oy = 8 * (i % w), 8 * (i // w)
            for y in range(8):
                for x in range(8): out[oy + y][ox + x] = row[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1]
        return 8 * w, 8 * h, out

    def fielded(self):
        """[(monster, formation, kind, set of tiles, size, row of colours)] for every kind a formation really fields, in its first or its other line-up."""
        out = []
        for f in range(self.rom.count('formations')):
            r = self.rom.row('formations', f); kinds = self.kinds(f)
            for name in ('numbers', 'numbers_other'):
                for k, c in enumerate(self.rom.row('numbers', r[name]).values()):
                    if c >> 4: who, s, bit = kinds[k]; out.append((who, f, k, r['flags'] & 7, s, (r['colours_0'], r['colours_1'])[bit]))
        return out

    def ground(self, g):
        """(256, 32, rows of colours of the console): the strip behind a battle, ground ``g`` of 16. Its 16 tiles are at B800 + 100 * (g and 7) of bank 07 + g / 8
        (0F:FB53, 0B:9FAE); four rows of 32 tiles, each row four of its tiles laid A B C D C D A B four times, for ground 7 A B C D eight times (0B:9E9F); the
        colours are row ``g`` of the lists (0B:9698)."""
        at = (7 + (g >> 3)) * BANK + 0x3800 + 0x100 * (g & 7); tiles = self.b[at:at + 0x100]; row = self.row(g); out = [[0x0F] * 256 for _ in range(32)]
        order = (0, 1, 2, 3) * 8 if g == 7 else (0, 1, 2, 3, 2, 3, 0, 1) * 4
        for r in range(4):
            for c, k in enumerate(order):
                q = tiles[16 * (4 * r + k):16 * (4 * r + k) + 16]
                for y in range(8):
                    for x in range(8): out[8 * r + y][8 * c + x] = row[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1]
        return 256, 32, out

    def grounds(self):
        """(width, height, RGB bytes) of the 16 grounds, one under the other."""
        rgb = bytearray()
        for g in range(16):
            for line in self.ground(g)[2]: rgb += b''.join(bytes(COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]) for c in line)
            rgb += b'\x30\x30\x30' * 256 * 2
        return 256, 16 * 34, bytes(rgb)

    # ---- the members, their weapons and the looks of spells: figures in front of the ground
    FIGURES = 9 * BANK + 0x1E00                                  # 09:9E00 + 200 * who: 32 tiles for each of the nine who fight (0B:A271, 0B:A32E)
    POSES, ACROSS, DOWN = 11 * BANK + 0x1288, 11 * BANK + 0x1264, 11 * BANK + 0x1276   # 0B:9288 eight poses of six tiles; 0B:9264, 0B:9276 three ways of placing six pieces
    POSE_NAMES = ('stands', 'steps', 'strikes with the right hand', 'strikes with the left hand', 'arms up: a spell, or the win', 'draws the bow', 'kneels: weak or under a state', 'lies: dead')
    BRIGHT = 11 * BANK + 0x125A                                  # 0B:925A: a word; those whose bit is set are drawn in row 7F, the others in 7E (0B:9B8F)
    STROKES = 9 * BANK + 0x1800                                  # 09:9800 + 40 * n: four tiles for the hand, knife, staff, spear, sword, axe, bow (0B:ABA9)
    STROKE_NAMES = ('hand', 'knife', 'staff', 'spear', 'sword', 'axe', 'bow')
    LOOKS, SHOWS, LOOK_COUNT = 11 * BANK + 0x3662, 11 * BANK + 0x3692, 24   # 0B:B662: where the 12 tiles of a spell's look lie in bank 09; 0B:B692: the routine that moves them

    def member(self, who, pose):
        """(width, height, rows of colours of the console or None) of one of the nine who fight (0 to 8) in pose 1 to 8: six tiles of its 32, two across
        and three down, for pose 8 three across and two down (0B:A43A)."""
        b = self.b; base = self.FIGURES + 0x200 * who; lay = 6 if pose == 8 else 0; w, h = (24, 16) if pose == 8 else (16, 24)
        bright = (b[self.BRIGHT] | b[self.BRIGHT + 1] << 8) >> who & 1; row = self.row(0x7F if bright else 0x7E); out = [[None] * w for _ in range(h)]
        for i, t in enumerate(b[self.POSES + 6 * (pose - 1):self.POSES + 6 * pose]):
            x0 = b[self.ACROSS + lay + i] + (8 if pose == 8 else 0) & 0xFF; y0 = b[self.DOWN + lay + i] - (8 if pose == 8 else 0) & 0xFF; q = b[base + 16 * t:base + 16 * t + 16]
            for y in range(8):
                for x in range(8):
                    c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                    if c: out[y0 + y][x0 + x] = row[c]
        return w, h, out

    def stroke(self, weapon):
        """(16, 16, rows) of the picture a weapon's stroke shows beside the member: by the weapon's kind, in the row of colours of its own (the table
        weapon_colours, by its row less 10). None for rows below 10 (the bare hand and the shields)."""
        if weapon < 10: return None
        kind = self.rom.row('weapons', weapon)['kind']; n = max(kind - 1, 0); at = self.STROKES + 0x40 * n; row = self.row(self.b[int(ff2_nes.BOOK['tables']['weapon_colours']['at'], 16) + weapon - 10])
        out = [[None] * 16 for _ in range(16)]
        for i in range(4):
            q = self.b[at + 16 * i:at + 16 * i + 16]
            for y in range(8):
                for x in range(8):
                    c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                    if c: out[8 * (i >> 1) + y][8 * (i & 1) + x] = row[c]
        return 16, 16, out

    def look(self, n, colours):
        """(48, 16, rows) of the 12 tiles of look ``n`` of a spell (0 to 23), six across, in the row ``colours``. How they are moved is a routine of its own
        for each look (the list at 0B:B692) and is not followed here. None for a look whose place lies in the letters of bank 09."""
        p = self.b[self.LOOKS + 2 * n] | self.b[self.LOOKS + 2 * n + 1] << 8; at = 9 * BANK + p - 0x8000; row = self.row(colours); out = [[None] * 48 for _ in range(16)]
        if FONT[0] <= at < FONT[0] + FONT[2]: return None             # the place lies in the letters: this look has no tiles of its own
        for i in range(12):
            q = self.b[at + 16 * i:at + 16 * i + 16]
            for y in range(8):
                for x in range(8):
                    c = (q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1
                    if c: out[8 * (i // 6) + y][8 * (i % 6) + x] = row[c]
        return 48, 16, out

    @staticmethod
    def paste(rgb, width, ox, oy, rows):
        for y, line in enumerate(rows):
            for x, c in enumerate(line):
                if c is not None: p = ((oy + y) * width + ox + x) * 3; rgb[p:p + 3] = COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]

    def members(self):
        """(width, height, RGB bytes): the nine who fight, a row each, the eight poses across."""
        w, h = 8 * 26, 9 * 26; rgb = bytearray(b'\x40\x40\x40' * (w * h))
        for who in range(9):
            for pose in range(1, 9): self.paste(rgb, w, 26 * (pose - 1), 26 * who, self.member(who, pose)[2])
        return w, h, bytes(rgb)

    def strokes(self):
        """(width, height, RGB bytes): the stroke of every weapon from row 10 on, 18 across."""
        n = self.rom.count('weapons') - 10; w, h = 18 * 18, 18 * ((n + 17) // 18); rgb = bytearray(b'\x40\x40\x40' * (w * h))
        for i in range(n): self.paste(rgb, w, 18 * (i % 18), 18 * (i // 18), self.stroke(10 + i)[2])
        return w, h, bytes(rgb)

    def looks(self):
        """(width, height, RGB bytes, [(spell, look, row of colours)]): the tiles of the look of each of the 70 spells and attacks, in its colours, five across."""
        rows = [self.rom.row('spells', i) for i in range(self.rom.count('spells'))]; w, h = 5 * 50, 18 * ((len(rows) + 4) // 5); rgb = bytearray(b'\x40\x40\x40' * (w * h)); out = []
        for i, r in enumerate(rows):
            out.append((i + 1, r['look'], r['colours']))
            pic = self.look(r['look'], r['colours']) if r['look'] < self.LOOK_COUNT else None
            if pic: self.paste(rgb, w, 50 * (i % 5), 18 * (i // 5), pic[2])
        return w, h, bytes(rgb), out

    def of_monster(self):
        """monster -> (formation, kind) of the first formation that fields it."""
        out = {}
        for who, f, k, _t, _s, _row in self.fielded(): out.setdefault(who, (f, k))
        return out

    def sheet(self, across=12):
        """(width, height, RGB bytes, monsters drawn): every monster that a formation shows, each in a field of 96 by 96 dots (the largest, 144 wide, takes two)."""
        where = self.of_monster(); pics = [(m, self.picture(*where[m])) for m in sorted(where)]; n = sum(2 if p[0] > 96 else 1 for _m, p in pics)
        w, h = 98 * across, 98 * ((n + across - 1) // across + 1); rgb = bytearray(b'\x30\x30\x30' * (w * h)); at = 0
        for _m, (pw, ph, rows) in pics:
            span = 2 if pw > 96 else 1
            if at % across + span > across: at += across - at % across
            ox, oy = 98 * (at % across), 98 * (at // across) + 96 - ph; at += span
            for y, line in enumerate(rows):
                for x, c in enumerate(line): p = ((oy + y) * w + ox + x) * 3; rgb[p:p + 3] = COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]
        return w, h, bytes(rgb), [m for m, _p in pics]


def checks(r):
    M = Maps(r); out = []; say = lambda *a: out.append(a)
    say('maps whose blocks and squares are all below 128', sum(all(v < 128 for row in M.squares(m) for v in row) for m in range(256)), 256)
    say('maps whose three rows of colours are colours of the console (below 40)', sum(all(c < 0x40 for row in M.palette(m) for c in row) for m in range(256)), 256)
    say('maps whose choice of tiles names lists that the two lists of the program hold (0F:E5F8 ten places, 0F:E602 five)', sum((M.choice(m) >> 1 & 15) < 10 and M.choice(m) >> 5 < 5 for m in range(256)), 256)
    say('the two lists of the program hold what the page says (steps of 12 tiles and of 60)', int(r.b[SMALL[2]:SMALL[2] + 10] == bytes(range(0, 120, 12)) and r.b[LARGE[2]:LARGE[2] + 5] == bytes(range(0, 300, 60))), 1)
    marks = [M.marks(m) for m in range(256)]
    say('maps with at most nine doors, chests and ways, as many as their 16 bytes have numbers for', sum(len(x) <= 9 for x in marks), 256)
    doors = [(m, x, y) for m in range(256) for x, y, what, n in marks[m] if what == 'door' and n == 0]; S = {m: M.squares(m) for m, _x, _y in doors}
    say('doors numbered 0 that lie right under a square that ends the map or leads on, so that nobody steps on them', sum(y > 0 and (S[m][y - 1][x] == 0x36 or 0x3C <= S[m][y - 1][x] <= 0x3F) for m, x, y in doors), len(doors))
    P = [p for m in range(256) for p in M.people(m)]
    say('the 64 sets of twelve people and the 64 single ones lie end to end from 00:B500 to 00:BEC0, where the program goes on (the routine 00:BEC0)', int(0x3500 + 64 * 36 == 0x3E00 and 0x3E00 + 64 * 3 == 0x3EC0), 1)
    say('people of the hideout (map 1): the one at 12,12 says where one is; 595 people stand on the 256 maps', int(any((k, x, y) == (0x64, 12, 12) for k, x, y, _f, _t in M.people(1))) + len(P), 596)
    chests = {n for x in marks for _x, _y, what, n in x if what == 'chest'}
    say('chests on maps whose number names a thing or, from E0 on, a battle', sum(n >= 0xE0 or r.b[0x0C00 + n] < 0xC0 for n in chests), len(chests))
    W = World(r); E = W.entrances()
    say('entrances on the world that are among the 32 the lists have', sum(n < 32 for n in E), len(E))
    near = lambda n: any(abs(x - wx) <= 3 and abs(y - wy) <= 3 for x, y in E[n] for wx, wy in [M.world_way(M.header(W.entrance(n)[0])[6])])
    kinds = {n: {w for _x, _y, w in M.leaves(W.entrance(n)[0])} for n in E}
    who = sorted({k for m in range(256) for k, _x, _y, _f, _t in M.people(m)}); looks = sorted({M.look(k) for k in who})
    say('kinds of person on the maps whose look is one of the 47 (00 to 2E) that the program has places for', sum(M.look(k) <= 0x2E for k in who), len(who))
    poses = [M.pose(w, f) for w in range(4) for f in range(2)]
    say('poses (four ways, two frames) made of four of the 16 tiles with bits 02, 03, 42 or 43, the upper half in row 2 and the lower in row 3', sum(all(t < 16 and bits in (2, 3, 0x42, 0x43) for t, bits in p) and [bits & 3 for _t, bits in p] == [2, 3, 2, 3] for p in poses), 8)
    unseen = [v for v in looks if all(c is None for line in M.figure(0, next(k for k in who if M.look(k) == v)) for c in line)]
    say('looks that have no dot at all when turned down: only look 19, of things that are not seen (%d kinds have it)' % sum(M.look(k) == 0x19 for k in who), unseen == [0x19], True)
    B = Battle(r); F = B.fielded(); pics, rows = {}, {}
    for who, _f, _k, t, sz, row in F: pics.setdefault(who, set()).add((t, sz)); rows.setdefault(who, set()).add(row)
    say('monsters that some formation fields, each always with the same tiles and size', sum(len(v) == 1 for v in pics.values()), r.count('monsters'))
    say('monsters always in the same row of colours: 126; the other two, 39 and 52, are shown in two', (sum(len(v) == 1 for v in rows.values()), sorted(m for m, v in rows.items() if len(v) > 1)) == (126, [39, 52]), True)
    sizes = [B.size(sz) for sz in range(16)]
    say('sizes 0 to 8 whose tiles, in a row from the first, stay inside the 224 of a set (20 to FF); the sizes are 4 by 4, 4 by 6, 6 by 6, 6 by 12, and from 9 on 12 by 12 and once 18 by 12',
        sum(0x20 <= r.b[B.FIRST + sz] and r.b[B.FIRST + sz] + sizes[sz][0] * sizes[sz][1] <= 0x100 for sz in range(9)) + (sizes == [(4, 4)] * 2 + [(4, 6)] * 2 + [(6, 6)] * 4 + [(6, 12)] + [(12, 12)] * 6 + [(18, 12)]), 10)
    say('the lists of sizes begin where the pictures of weapons end (0B:8DBE), the seven large lists of tiles end where their rows of colours begin (0B:9216), and every tile in them is none or one of the 224',
        (B.WIDE == r.end_of('weapon_colours')) + (B.LARGE + 6 * 0x90 + 0xD8 == B.LARGE_ROWS) + all(t == 0 or t >= 0x20 for t in r.b[B.LARGE:B.LARGE_ROWS]), 3)
    poses = [tuple(r.b[B.POSES + 6 * i:B.POSES + 6 * i + 6]) for i in range(8)]
    say('poses of the members (eight of six tiles) whose tiles are among a member\'s 32, the first two among the eight it keeps on the screen', sum(max(p) < 32 for p in poses) + sum(max(p) < 8 for p in poses[:2]), 10)
    say('the nine who fight have 32 tiles each from 09:9E00, to the end of the bank\'s 09:B000; every one stands in more than one colour', (B.FIGURES + 9 * 0x200 == 9 * BANK + 0x3000) + sum(len({c for line in B.member(who, 1)[2] for c in line if c is not None}) > 1 for who in range(9)), 10)
    of_kind = [r.row('weapons', i)['kind'] for i in range(10, r.count('weapons'))]
    say('weapons from row 10 on whose kind is one of the six with a picture of its stroke (knife to bow), and whose stroke has dots', sum(2 <= k <= 7 for k in of_kind) + sum(any(c is not None for line in B.stroke(i)[2] for c in line) for i in range(10, r.count('weapons'))), 2 * len(of_kind))
    looks = [r.row('spells', i)['look'] for i in range(r.count('spells'))]
    places = [r.b[B.LOOKS + 2 * i] | r.b[B.LOOKS + 2 * i + 1] << 8 for i in range(B.LOOK_COUNT)]; shows = [r.b[B.SHOWS + 2 * i] | r.b[B.SHOWS + 2 * i + 1] << 8 for i in range(B.LOOK_COUNT)]
    say('looks of spells with 12 tiles of their own: 17; the other seven point into the letters and are shows without a picture', sum(B.look(i, 0) is not None for i in range(B.LOOK_COUNT)), 17)
    say('spells and attacks whose look is one of the 24 (one, row 61, has FF and shows nothing); looks whose tiles lie in bank 09 below the members\' and whose routine lies in bank 0B behind the lists',
        sum(v < B.LOOK_COUNT for v in looks) + (looks[61] == 0xFF) + sum(0x8000 <= p <= 0x9E00 - 0xC0 + 0x80 for p in places) + sum(0xB6C2 <= p < 0xC000 for p in shows), len(looks) + 48)
    G = [B.ground(g) for g in range(16)]
    say('grounds behind battles (16 tiles each, B800 on in banks 07 and 08) that are drawn in more than one colour and differ from every other', sum(len({c for line in p[2] for c in line}) > 1 for p in G) + len({bytes(c & 0x3F for line in p[2] for c in line) for p in G}), 32)
    first = sorted(W.does(v)[0] for v in range(128)); known = {0x0F: 47, 0x0E: 26, 0x8E: 25, 0x06: 8, 0x0D: 6, 0x1E: 5, 0x0B: 5, 0x4F: 2, 0x4E: 2, 0x4B: 1, 0x46: 1}
    say('maps whose byte at 00:9400 is a ground from 0 to 15, with bit 7 (no leaving by spell) or without; nothing in bits 4 to 6', sum(not r.b[0x1400 + m] & 0x70 for m in range(256)), 256)
    say('world squares whose first byte is one of the eleven values the page names, as often as it says', sum(min(first.count(k), n) for k, n in known.items()), 128)
    new = r.b[0x0AE0:0x0B00]
    say('a new game: ship, airship, chocobo and ferry away, at the places the page names; the party at 5B, 74; 400 gil',
        (new[0], new[4], new[8], new[12]) == (0, 0, 0, 0) and (new[1:3], new[5:7], new[9:11], new[13:15], new[16:18]) == (b'\x76\x61', b'\x94\x3a', b'\xc8\x7a', b'\x6f\x65', b'\x5b\x74') and new[28] | new[29] << 8 == 400, True)
    say('entrances whose map ends either on squares that lead back, or on squares that lead out to its own way, which then lies within three squares of where one went in', sum(near(n) if 'world' in kinds[n] else kinds[n] == {'back'} for n in E), len(E))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--map', nargs=2, metavar=('NUMBER', 'OUT.ppm')); a.add_argument('--marks', type=int, metavar='NUMBER', help='the doors, chests and ways of a map')
    a.add_argument('--world', nargs=5, metavar=('X', 'Y', 'W', 'H', 'OUT.ppm'), help='a part of the world, in squares'); a.add_argument('--entrances', action='store_true', help='where the world leads into maps'); a.add_argument('--people', action='store_true', help='with --map: draw the people of a new game'); a.add_argument('--figures', metavar='OUT.ppm'); a.add_argument('--monsters', metavar='OUT.ppm'); a.add_argument('--grounds', metavar='OUT.ppm', help='the 16 strips behind battles')
    a.add_argument('--members', metavar='OUT.ppm', help='the nine who fight in their eight poses'); a.add_argument('--strokes', metavar='OUT.ppm', help='the stroke of every weapon'); a.add_argument('--looks', metavar='OUT.ppm', help='the tiles of the look of every spell'); a.add_argument('--monster', nargs=2, metavar=('NUMBER', 'OUT.ppm'))
    a = a.parse_args(); r = ff2_nes.Rom(a.rom)
    if not r.known: sys.exit('not the Japanese cartridge')
    if a.check:
        for what, good, of in checks(r): print('%s  %d of %d  %s' % ('ok  ' if good == of else 'open', good, of, what))
    if a.marks is not None:
        M = Maps(r); h = M.header(a.marks); print('map %d: enters at %s, out to the world at %s (way %d), layout %02X' % ((a.marks, M.entry(a.marks), M.world_way(h[6]), h[6], r.layout_of(a.marks))))
        for x, y, what, n in M.marks(a.marks):
            print('  %2d,%2d  %-7s %3d  %s' % (x, y, what, n, ('to map %d' % n if n or what == 'way' else 'the lower half of a doorway') if what in ('way', 'door') else ('battle %d' % (n & 0x1F) if n >= 0xE0 else r.name(r.b[0x0C00 + n])) if what == 'chest' else ''))
        for k, x, y, flags, there in M.people(a.marks):
            what = 'shop %d' % (k - 0xC0) if 0xC0 <= k < 0xDC else 'service %d' % (k - 0xDC) if k < 0xE0 else 'no lines' if k >= 0xE0 else ''
            if k < 0xC0: name, row = r.person(k); what = r.said(name, row[0]).split(' / ')[0][:40] + ' …'
            print('  %2d,%2d  person %02X%s%s  %s' % (x, y, k, (' still' if flags & 0x80 else '') + (' legs moving' if flags & 0x40 else ' legs at rest' if flags & 0x20 else ''), '' if there else ' (not there at the start)', what))
        ends = M.leaves(a.marks)
        for what, words in (('back', 'back to where one came from'), ('world', 'out to the world')):
            at = [(x, y) for x, y, w in ends if w == what]
            if at: print('  %s: %s' % (words, ', '.join('%d,%d' % p for p in at[:6]) + (' and %d more squares' % (len(at) - 6) if len(at) > 6 else '')))
    if a.world:
        W = World(r); x, y, w, h = (int(v) for v in a.world[:4]); width, height, rgb = W.picture(x, y, w, h)
        with open(a.world[4], 'wb') as f: f.write(b'P6\n%d %d\n255\n' % (width, height) + rgb)
    if a.entrances:
        W = World(r)
        for n, at in sorted(W.entrances().items()): print('entrance %2d  into map %3d at %d,%d  from %s' % ((n,) + W.entrance(n) + (', '.join('%d,%d' % p for p in at[:6]) + (' …' if len(at) > 6 else ''),)))
    for flag, name in ((a.members, 'members'), (a.strokes, 'strokes'), (a.looks, 'looks')):
        if flag:
            got = getattr(Battle(r), name)()
            with open(flag, 'wb') as f: f.write(b'P6\n%d %d\n255\n' % got[:2] + got[2])
            if name == 'looks': print('\n'.join('spell %2d: look %d, row of colours %02X' % (i, look, row) for i, look, row in got[3]))
    if a.grounds:
        w, h, rgb = Battle(r).grounds()
        with open(a.grounds, 'wb') as f: f.write(b'P6\n%d %d\n255\n' % (w, h) + rgb)
    if a.monsters:
        w, h, rgb, who = Battle(r).sheet(); print('%d monsters drawn' % len(who))
        with open(a.monsters, 'wb') as f: f.write(b'P6\n%d %d\n255\n' % (w, h) + rgb)
    if a.monster:
        B = Battle(r); m = int(a.monster[0]); f, k = B.of_monster()[m]; w, h, rows = B.picture(f, k); print('monster %d %s: formation %d, kind %d, size %X, %d by %d dots' % (m, r.named('monsters', m) if hasattr(r, 'named') else '', f, k, B.kinds(f)[k][1], w, h))
        with open(a.monster[1], 'wb') as fh: fh.write(b'P6\n%d %d\n255\n' % (w, h) + b''.join(bytes(COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]) for line in rows for c in line))
    if a.figures:
        w, h, rgb, looks = Maps(r).figures(); print('%d looks: %s' % (len(looks), ' '.join('%02X' % v for v in looks)))
        with open(a.figures, 'wb') as f: f.write(b'P6\n%d %d\n255\n' % (w, h) + rgb)
    if a.map:
        w, h, rgb = Maps(r).picture(int(a.map[0]), a.people)
        with open(a.map[1], 'wb') as f: f.write(b'P6\n%d %d\n255\n' % (w, h) + rgb)
    return 0


if __name__ == '__main__': sys.exit(main())
