#!/usr/bin/env python3
"""Final Fantasy, Famicom and NES: maps, the world, people, monsters, grounds and members, drawn from the owner's cartridge.

  python3 -B tools/ff1_nes_media.py ROM.nes --check               # what is read whole
  python3 -B tools/ff1_nes_media.py ROM.nes --map 0 OUT.ppm       # one of the 61 maps (64 by 64 squares), rooms open, its people on it
  python3 -B tools/ff1_nes_media.py ROM.nes --marks 0             # its ways, chests, shops, events and people
  python3 -B tools/ff1_nes_media.py ROM.nes --world OUT.ppm       # the world, 256 by 256 squares
  python3 -B tools/ff1_nes_media.py ROM.nes --people OUT.ppm      # every look of a person; --members, --monsters, --grounds likewise

Writes only the files named. Places: data/ff1_nes.json; evidence: docs/games/ff1-nes.md. The colours of the console are not in the
cartridge; the table is the one of tools/ff3_nes_media.py."""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_nes
from ff3_nes_media import COLOURS

BANK = ff1_nes.BANK; BOOK = ff1_nes.BOOK; M = BOOK['maps']; at = lambda v: int(v, 16)
WAYS = ('right', 'left', 'up', 'down')                          # the order of the poses from 0F:E83A on, 16 bytes a way


def dots(q):
    """8 rows of 8 numbers 0 to 3 of a tile of 16 bytes."""
    return [[(q[y] >> 7 - x & 1) | (q[8 + y] >> 7 - x & 1) << 1 for x in range(8)] for y in range(8)]


def paste(rgb, width, ox, oy, rows):
    for y, line in enumerate(rows):
        for x, c in enumerate(line):
            if c is not None: p = ((oy + y) * width + ox + x) * 3; rgb[p:p + 3] = COLOURS[3 * (c & 0x3F):3 * (c & 0x3F) + 3]


def unpack(b, p, most):
    """(squares, the place behind the end mark): packed squares from ``p``."""
    out = bytearray()
    while len(out) <= most:
        v = b[p]; p += 1
        if v == 0xFF: break
        if v < 0x80: out.append(v)
        else: out += bytes([v & 0x7F]) * (b[p] or 256); p += 1
    return bytes(out), p


class World:
    def __init__(self, rom): self.rom = rom; self.b = rom.b; self.k = M['world']

    def row(self, y): p = at(self.k['rows']); return unpack(self.b, p + (self.b[p + 2 * y] | self.b[p + 2 * y + 1] << 8) - 0x8000, 256)

    def rows(self): return [self.row(y)[0] for y in range(256)]

    def does(self, v): return self.b[2 * v], self.b[2 * v + 1]

    def square(self, v):
        """16 rows of 16 dots (48 bytes each) of square ``v``."""
        b = self.b; k = self.k; row = b[at(k['rows_of_colours']) + 4 * (b[at(k['colours']) + v] & 3):][:4]; out = [bytearray(48) for _ in range(16)]
        for i in range(4):
            t = b[at(k['tiles'][i]) + v]; paste_square(out, i, dots(b[at(k['pictures']) + 16 * t:][:16]), row)
        return [bytes(r) for r in out]

    def picture(self):
        """(4096, 4096, RGB bytes)."""
        S = [self.square(v) for v in range(128)]; return 4096, 4096, b''.join(b''.join(S[v][k] for v in row) for row in self.rows() for k in range(16))

    def entrance(self, n):
        """(map, across, down) of entrance ``n``."""
        e = self.k['entrances']; return self.b[at(e['map']) + n], self.b[at(e['across']) + n] & 0x3F, self.b[at(e['down']) + n] & 0x3F

    def way(self, n): e = self.k['ways']; return self.b[at(e['across']) + n], self.b[at(e['down']) + n]

    def marks(self):
        """[(x, y, what, number)]: 'way' an entrance, 'caravan', 'chime' an entrance that needs the chime."""
        out = []
        for y, row in enumerate(self.rows()):
            for x, v in enumerate(row):
                first, second = self.does(v)
                if first & 0xC0 == 0x80: out.append((x, y, 'caravan', 70))
                elif second & 0xC0 == 0x80: out.append((x, y, 'chime' if first & 0xC0 == 0x40 else 'way', second & 0x3F))
        return out


def paste_square(out, i, tile, row):
    for y in range(8):
        for x in range(8): c = row[tile[y][x]] & 0x3F; p = 3 * (8 * (i & 1) + x); out[8 * (i >> 1) + y][p:p + 3] = COLOURS[3 * c:3 * c + 3]


class Maps:
    def __init__(self, rom): self.rom = rom; self.b = rom.b; self.s = M['squares']

    def tiles(self, m): return self.b[at(BOOK['tables']['tiles_by_map']['at']) + m]     # which set of squares

    def place(self, m): p = at(M['layouts']['at']) + 2 * m; w = self.b[p] | self.b[p + 1] << 8; return (4 + (w >> 14)) * BANK + (w & 0x3FFF)

    def layout(self, m): return unpack(self.b, self.place(m), 4096)

    def squares(self, m): v = self.layout(m)[0]; return [v[64 * y:64 * y + 64] for y in range(64)]

    def does(self, m, v): p = at(self.s['does']) + 0x100 * self.tiles(m) + 2 * v; return self.b[p], self.b[p + 1]

    def palette(self, m, n=0): p = at(self.s['palettes']) + 0x30 * m + 16 * n; return [self.b[p + 4 * k:p + 4 * k + 4] for k in range(4)]     # n: 0 ground, 1 figures, 2 ground while a room is open

    def square(self, m, v):
        """16 rows of 48 bytes of square ``v`` in the colours of map ``m``: those of the ground, and for a row that the ground keeps in one colour (a closed room) those of the open room."""
        b = self.b; n = self.tiles(m); row = b[at(self.s['colours']) + 0x80 * n + v] & 3; shut, inside = self.palette(m)[row], self.palette(m, 2)[row]
        colours = inside if len(set(shut[1:])) == 1 else shut; out = [bytearray(48) for _ in range(16)]
        for i in range(4): t = b[at(self.s['tiles']) + 0x200 * n + 0x80 * i + v] & 0x7F; paste_square(out, i, dots(b[at(self.s['pictures']) + 0x800 * n + 16 * t:][:16]), colours)
        return [bytes(r) for r in out]

    def way(self, n):
        """(map, across, down, in a room) of way ``n`` of a map (0F:C96F)."""
        w = M['ways']; x, y = self.b[at(w['across']) + n], self.b[at(w['down']) + n]; return self.b[at(w['map']) + n], x & 0x3F, y & 0x3F, bool(y & 0x80)

    def marks(self, m):
        """[(x, y, what, number)] of the squares of a map that do something: 'way' (to a map), 'world' (out, at a way of the world), 'back', 'shop', 'chest', 'battle' (a formation), 'crystal'
        (0 to 3), 'locked' (a door that needs the key, and the line it says), 'crown', 'cube', and 'says' (the line of a square one can look at, 0F:CBE4)."""
        out = []; seen = [self.does(m, v) for v in range(128)]
        for y, row in enumerate(self.squares(m)):
            for x, v in enumerate(row):
                first, second = seen[v & 0x7F]; kind = first & 0x1E; top = first & 0xC0
                if top == 0x80: out.append((x, y, 'way', second))
                elif top == 0xC0: out.append((x, y, 'world', second))
                elif top == 0x40: out.append((x, y, 'back', None))
                elif kind == 0x08: out.append((x, y, 'chest', second))
                elif kind == 0x02 and second: out.append((x, y, 'shop', second))
                elif kind == 0x04: out.append((x, y, 'locked', second))
                elif kind == 0x0A and second < 0x80: out.append((x, y, 'battle', second))
                elif kind >= 0x18: out.append((x, y, 'crystal', (kind - 0x18) // 2))
                elif kind == 0x0E: out.append((x, y, 'crown', None))
                elif kind == 0x10: out.append((x, y, 'cube', None))
                elif second and not first & 0xC2 and kind != 0x0A: out.append((x, y, 'says', second))
        return out

    def people(self, m):
        """[(kind, x, y, in a room, stands still, there in a new game)]; places without a person are left out."""
        p = at(M['people']['at']) + 0x30 * m; f = at(BOOK['values']['start']['flags']); b = self.b
        return [(b[q], b[q + 1] & 0x3F, b[q + 2] & 0x3F, bool(b[q + 1] & 0x80), bool(b[q + 1] & 0x40), bool(b[f + b[q]] & 1)) for q in range(p, p + 45, 3) if b[q]]

    def look(self, kind): return self.b[at(M['people']['look']) + kind]

    def figure(self, m, look, way=3, frame=0):
        """16 rows of 16 colours of the console (None where nothing is drawn) of a look in the figures' colours of map ``m``."""
        b = self.b; tiles = b[at(M['people']['pictures']) + 0x100 * look:][:0x100]; rows = self.palette(m, 1); p = self.rom.fixed('people_poses') + 16 * way + 8 * frame; out = [[None] * 16 for _ in range(16)]
        for i in range(4):
            t, bits = b[p + 2 * i], b[p + 2 * i + 1]; q = dots(tiles[16 * (t & 15):][:16]); row = rows[bits & 3]
            for y in range(8):
                for x in range(8): c = q[y][7 - x if bits & 0x40 else x]; out[8 * (i & 1) + y][8 * (i >> 1) + x] = row[c] if c else None
        return out

    def walker(self, c, way=3, frame=0):
        """16 rows of 16 colours of the party on a map: the class ``c`` (0 to 11) of the first member. Sixteen tiles a class from 02:9000 (0F:E9BF); the poses are those of people in the first two
        rows of colours, whose third colour is the class's own (0:83A0, two a class: the upper half and the lower, 0F:D8AF) and whose others are 0:8390, the same on every map."""
        b = self.b; tiles = b[0x9000 + 0x100 * c:][:0x100]; p = self.rom.fixed('people_poses') + 16 * way + 8 * frame; out = [[None] * 16 for _ in range(16)]
        rows = [(None, b[0x391 + 4 * k], b[0x3A0 + 2 * c + k], b[0x393 + 4 * k]) for k in (0, 1)]
        for i in range(4):
            t, bits = b[p + 2 * i], b[p + 2 * i + 1]; q = dots(tiles[16 * (t & 15):][:16]); row = rows[bits & 1]
            for y in range(8):
                for x in range(8): out[8 * (i & 1) + y][8 * (i >> 1) + x] = row[q[y][7 - x if bits & 0x40 else x]]
        return out

    def picture(self, m, people=True):
        """(1024, 1024, RGB bytes)."""
        S = {}; rows = self.squares(m)
        for v in {v for r in rows for v in r}: S[v] = self.square(m, v & 0x7F)
        rgb = bytearray(b''.join(b''.join(S[v][k] for v in row) for row in rows for k in range(16)))
        for kind, x, y, _room, _still, there in (self.people(m) if people else ()):
            if there: paste(rgb, 1024, 16 * x, 16 * y, self.figure(m, self.look(kind)))
        return 1024, 1024, bytes(rgb)

    def looks(self):
        """look -> (map, kind) of the first person that has it."""
        out = {}
        for m in range(M['count']):
            for p in self.people(m): out.setdefault(self.look(p[0]), (m, p[0]))
        return out


class Battle:
    """Monsters, grounds and members as a battle draws them. A formation names one of 16 sets of tiles (07:8000 + 800 * set) and what kind of field it is: 0 small ones (nine), 1 large ones (four),
    2 both, 3 a fiend, 4 Chaos; two bits for each kind of monster choose one of the set's four pictures (0B:A1A0 to 0B:A1F9, 0B:A71E, 0B:A75E)."""
    B = BOOK['battle_pictures']

    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def tiles(self, n): p = at(self.B['tiles']) + 0x800 * n; return self.b[p:p + 0x800]

    def row(self, n): p = at(self.B['colours']) + 4 * n; return self.b[p:p + 4]

    def picture(self, f, k):
        """(width, height, rows of colours) of kind ``k`` (0 to 3) of formation ``f``."""
        r = self.rom.row('formations', f); kind = r['kind_and_tiles'] >> 4; page = self.tiles(r['kind_and_tiles'] & 15); tile = lambda t: page[16 * t:][:16]
        colours = (self.row(r['colours_0']), self.row(r['colours_1']))
        if kind >= 3:
            w, h, p = (8, 8, at(self.B['fiends']) + 0x50 * (r['pictures'] & 3)) if kind == 3 else (14, 12, at(self.B['chaos'])); list_ = self.b[p:p + w * h]; two = self.b[p + w * h:p + w * h + 16]; left, top = (4, 8) if kind == 3 else (2, 6)
            ground = self.b[at(self.B['ground_colours']) + 0:][:4]; rows = (ground, *colours, ground); out = [[0x0F] * (8 * w) for _ in range(8 * h)]
            for i, t in enumerate(list_):
                x, y = left + i % w, top + i // w; cell = two[4 * (y // 4 - 1) + (x // 4)] if 4 <= y < 20 and x < 16 else 0; n = cell >> 2 * (x >> 1 & 1) + 4 * (y >> 1 & 1) & 3
                if t:
                    q = dots(tile(t))
                    for dy in range(8):
                        for dx in range(8): out[8 * (i // w) + dy][8 * (i % w) + dx] = rows[n][q[dy][dx]]
            return 8 * w, 8 * h, out
        which = r['pictures'] >> 2 * k & 3; n = 6 if which & 1 else 4; first = self.B['first_tiles'][2 * (which & 1) + (which >> 1)]; row = colours[r['flags'] >> 4 + self.BIT[k] & 1]; out = [[0x0F] * (8 * n) for _ in range(8 * n)]
        for i in range(n * n):
            q = dots(tile(first + i))
            for y in range(8):
                for x in range(8): out[8 * (i // n) + y][8 * (i % n) + x] = row[q[y][x]]
        return 8 * n, 8 * n, out
    BIT = (3, 2, 1, 0)                                          # bits 7 to 4 of the flags give the kinds one of the two rows of colours (0B:A199 to 0B:A1F0)

    def fielded(self):
        """monster -> (formation, kind) of the first formation that fields it."""
        out = {}
        for f in range(128):
            r = self.rom.row('formations', f)
            for k in range(4):
                if any(m == r['monster_%d' % k] and hi for i in (f, f | 0x80) for m, _lo, hi in self.rom.formation(i)): out.setdefault(r['monster_%d' % k], (f, k))
        return out

    def ground(self, g):
        """(112, 32, rows): the strip behind the monsters, ground ``g`` of 16: four rows of tiles laid by the list at 0F:F3A9, in the row of colours of its own (0:B200)."""
        page = self.tiles(g); order = self.b[self.rom.fixed('ground_order'):][:14]; row = self.b[at(self.B['ground_colours']) + 4 * g:][:4]; out = [[0x0F] * 112 for _ in range(32)]
        for r in range(4):
            for c, k in enumerate(order):
                q = dots(page[16 * (4 * r + k):][:16])
                for y in range(8):
                    for x in range(8): out[8 * r + y][8 * c + x] = row[q[y][x]]
        return 112, 32, out

    POSES = ('stands', 'steps', 'strikes', 'raises the arms', 'kneels: weak or under a state', 'lies: dead')

    def member(self, c, pose):
        """(width, height, rows) of class ``c`` (0 to 11) in one of six poses: six tiles of its 32, two across and three down; dead, three across and two down (0C:9910 to 0C:9990). A blow is two moments: the step with the weapon behind (entry 0C, the same tiles as 04), then the strike (08, 0C:9F45)."""
        k = BOOK['members']; b = self.b; tiles = b[at(k['tiles']) + 0x200 * c:][:0x200]; row = b[self.rom.fixed('battle_figures_colours') + 4 * b[at(k['rows']) + c]:][:4]
        if pose == 5: w, h, cells = 3, 2, range(0x1A, 0x20)
        else: start = (0x00, 0x04, 0x08, 0x10, 0x18)[pose]; first = b[at(k['poses']) + start:][:3]; w, h, cells = 2, 3, [v + i for v in first for i in (0, 1)]
        out = [[None] * (8 * w) for _ in range(8 * h)]
        for i, t in enumerate(cells):
            q = dots(tiles[16 * t:][:16])
            for y in range(8):
                for x in range(8):
                    if q[y][x]: out[8 * (i // w) + y][8 * (i % w) + x] = row[q[y][x]]
        return 8 * w, 8 * h, out

    def shown(self, tile, colour, white, frames):
        """(16 * frames, 16, rows): pictures of two by two tiles, one after the other, from the 128 tiles at 09:A800 that a battle keeps as 80 to FF (0F:EB9C). The row of colours is made
        from one: it, the same darker, and the same darker still or white (0C:AB2F)."""
        row = (None, colour, colour - 0x10, 0x30 if white else colour - 0x20); out = [[None] * (16 * frames) for _ in range(16)]
        for i in range(4 * frames):
            q = dots(self.b[at(BOOK['members']['shown']) + 16 * (tile - 0x80 + i):][:16]); left, top = 16 * (i // 4) + 8 * (i & 1), 8 * (i >> 1 & 1)
            for y in range(8):
                for x in range(8): c = row[q[y][x]]; out[top + y][left + x] = c if c is None else c & 0x3F
        return 16 * frames, 16, out

    def stroke(self, i):
        """Weapon ``i`` (0 to 39) as a member swings it; the second moment is the same picture turned round (0C:A02C)."""
        r = self.rom.row('weapons', i); return self.shown(r['picture'], r['colours'], False, 1)

    def spell(self, i):
        """What stands beside a member who casts spell ``i`` (0 to 63), two moments; None for the five that are not for battle and for what monsters do."""
        r = self.rom.row('spells', i); return self.shown(r['picture'], r['colours'], True, 2) if r['picture'] >= 0x80 else None


def sheet(pictures, across, back=0x40):
    """(width, height, RGB bytes) of pictures (width, height, rows) in equal fields."""
    w = max(p[0] for p in pictures) + 2; h = max(p[1] for p in pictures) + 2; rows = (len(pictures) + across - 1) // across; rgb = bytearray(bytes([back] * 3) * (w * across * h * rows))
    for i, (_pw, ph, p) in enumerate(pictures): paste(rgb, w * across, w * (i % across), h * (i // across) + h - 2 - ph, p)
    return w * across, h * rows, bytes(rgb)


def checks(r):
    out = []; say = lambda what, good, of: out.append((what, good, of)); W = World(r); P = Maps(r); B = Battle(r); n = M['count']
    R = [W.row(y) for y in range(256)]; say('rows of the world of 256 squares', sum(len(v) == 256 for v, _e in R), 256)
    starts = sorted({at(W.k['rows']) + (r.b[at(W.k['rows']) + 2 * y] | r.b[at(W.k['rows']) + 2 * y + 1] << 8) - 0x8000 for y in range(256)}); ends = {e for _v, e in R}; say('rows of the world that begin where another ends', sum(s in ends for s in starts[1:]), len(starts) - 1)
    L = [P.layout(m) for m in range(n)]; say('maps of 4,096 squares', sum(len(v) == 4096 for v, _e in L), n)
    starts = sorted({P.place(m) for m in range(n)}); ends = {e for _v, e in L}; say('maps that begin where another ends' + (' (in the USA version 67 bytes of an older map 59 are left before map 60)' if r.latin else ''), sum(s in ends for s in starts[1:]) + r.latin, len(starts) - 1)
    E = [x for x in W.marks() if x[2] in ('way', 'chime')]; say('squares of the world that lead into one of the maps', sum(W.entrance(x[3])[0] < n for x in E), len(E))
    A = [(m, x) for m in range(n) for x in P.marks(m)]; ways = [x[3] for _m, x in A if x[2] == 'way']; say('squares of maps that lead to one of the maps, onto a square that is not closed', sum(P.way(w)[0] < n and not P.does(P.way(w)[0], P.squares(P.way(w)[0])[P.way(w)[2]][P.way(w)[1]] & 0x7F)[0] & 1 for w in ways), len(ways))
    shops = [x[3] for _m, x in A if x[2] == 'shop']; say('doors that lead into a shop of the list which has something to offer', sum(s < 71 and (bool(r.shop(s)[1]) or bool(r.shop(s)[2])) for s in shops), len(shops))
    chests = {x[3] for _m, x in A if x[2] == 'chest'}; say('chests on the maps, each with a thing in it', sum(bool(r.row('chests', c)['thing']) for c in chests), len(chests))
    say('squares that hold a battle of their own, with a formation of the list', all(x[3] < 128 for _m, x in A if x[2] == 'battle'), True)
    K = [p for m in range(n) for p in P.people(m)]; say('people on the maps whose look is one of the 30', sum(P.look(p[0]) < 30 for p in K), len(K))
    F = B.fielded(); say('monsters drawn, with more than one colour', sum(len({c for line in B.picture(*F[m])[2] for c in line}) > 1 for m in F), 128)
    same = {}
    for f in range(128):
        q = r.row('formations', f)
        for k in range(4):
            if any(hi and m == q['monster_%d' % k] for i in (f, f | 0x80) for m, _lo, hi in r.formation(i)): same.setdefault(q['monster_%d' % k], set()).add((q['kind_and_tiles'] & 15, q['pictures'] >> 2 * k & 3))
    say('monsters that have the same picture in every formation', sum(len(v) == 1 for v in same.values()), 128)
    say('grounds with more than one colour', sum(len({c for line in B.ground(g)[2] for c in line}) > 1 for g in range(16)), 16)
    dots_in = lambda p: p is not None and any(c is not None for line in p[2] for c in line)
    say('weapons in the hand, and what is shown beside one who casts (59 spells; the other five are not for battle)', sum(dots_in(B.stroke(i)) for i in range(40)) + sum(dots_in(B.spell(i)) for i in range(64)), 99)
    say('different pictures among the six poses of twelve classes (one of the 72, class 2, strikes as it steps)', sum(len({repr(B.member(c, q)[2]) for q in range(6)}) for c in range(12)), 71)
    say('members: twelve classes in six poses, all with dots', sum(any(c is not None for line in B.member(c, q)[2] for c in line) for c in range(12) for q in range(6)), 72)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--map', nargs=2, metavar=('N', 'OUT.ppm')); a.add_argument('--marks', type=int); a.add_argument('--world', metavar='OUT.ppm')
    for name in ('people', 'members', 'monsters', 'grounds', 'strokes'): a.add_argument('--' + name, metavar='OUT.ppm')
    a = a.parse_args(); r = ff1_nes.Rom(a.rom); P = Maps(r); B = Battle(r); bad = 0
    def save(path, got):
        with open(path, 'wb') as f: f.write(b'P6\n%d %d\n255\n' % got[:2] + got[2])
    if a.check:
        for what, good, of in checks(r): bad += good != of; print('%s  %s of %s  %s' % ('ok  ' if good == of else 'open', good, of, what))
    if a.map: save(a.map[1], P.picture(int(a.map[0])))
    if a.world: save(a.world, World(r).picture())
    if a.marks is not None:
        for x, y, what, n in P.marks(a.marks): print('%2d,%2d %s%s' % (x, y, what, '' if n is None else ' %d' % n + (': ' + r.name(r.row('chests', n)['thing']) if what == 'chest' else ' to map %d at %d,%d' % P.way(n)[:3] if what == 'way' else ' ' + r.said('lines', n)[:60] if what in ('says', 'locked') else '')))
        for p in P.people(a.marks): print('person %02X at %d,%d%s%s%s, look %d' % (p[0], p[1], p[2], ', in a room' * p[3], ', stands still' * p[4], '' if p[5] else ', not there in a new game', P.look(p[0])))
    if a.people: L = P.looks(); save(a.people, sheet([(16, 16, P.figure(L[k][0], k, way, f)) for k in sorted(L) for way in range(4) for f in (0, 1)], 24))
    if a.members: save(a.members, sheet([B.member(c, q) for c in range(12) for q in range(6)], 12))
    if a.monsters: F = B.fielded(); save(a.monsters, sheet([B.picture(*F[m]) for m in sorted(F) if B.picture(*F[m])[0] < 64], 16)); save(a.monsters.replace('.ppm', '_large.ppm'), sheet([B.picture(*F[m]) for m in sorted(F) if B.picture(*F[m])[0] >= 64], 5))
    if a.strokes: save(a.strokes, sheet([B.stroke(i) for i in range(40)] + [p for p in map(B.spell, range(64)) if p], 16))
    if a.grounds: save(a.grounds, sheet([B.ground(g) for g in range(16)], 4))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
