"""Maps, people, members, monsters, weapons and grounds of both games of Final Fantasy I & II: Dawn of Souls (Game Boy Advance, USA) as pictures.

    python3 tools/dawn_gba_media.py CARTRIDGE --check
    python3 tools/dawn_gba_media.py CARTRIDGE --out local/dawn --maps 1:0 1:58 1:58r 2:0 2:344     (game:map; r: with the rooms closed)
    python3 tools/dawn_gba_media.py CARTRIDGE --out local/dawn --kinds looks members monsters weapons grounds

Every picture of the program is three things: pictures (kind 1: u32 kind, u16 tiles, u16 1 for a byte a point), colours (kind 3: u32 kind, u32 how many, u16 each) and how they are
laid (kind 2: u32 kind, u32 how many, u8 across, u8 down, u16 0, entries of a map of tiles; kind 4: pieces and steps, see ``cells``). The first game packs them with LZ77, the second
with its own packing (70). Read-only; standard library only."""
import argparse, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_gba, ff2_gba
from ff1_psx_media import Picture
from ff4_gba import unpack70
from ff5_gba_media import lz77

FIVE = [v << 3 | v >> 2 for v in range(32)]
SIZES = {(0, 0): (1, 1), (0, 1): (2, 2), (0, 2): (4, 4), (0, 3): (8, 8), (1, 0): (2, 1), (1, 1): (4, 1), (1, 2): (4, 2), (1, 3): (8, 4), (2, 0): (1, 2), (2, 1): (1, 4), (2, 2): (2, 4), (2, 3): (4, 8)}


def rgba(c): return bytes((FIVE[c & 31], FIVE[c >> 5 & 31], FIVE[c >> 10 & 31], 255))


def colours(b, p, n):
    """Rows of 16 colours as RGBA; the first of each row is clear."""
    v = struct.unpack_from('<%dH' % n, b, p); return [[bytes(4) if not i % 16 else rgba(c) for i, c in enumerate(v)][16 * k:16 * k + 16] for k in range(n // 16)]


def tile(pictures, table, entry, kept):
    """Eight rows of RGBA for an entry of a map of tiles, None for one behind the pictures or the colours. ``table`` as one row of more than 16: a byte a point."""
    if entry not in kept and entry & 1023 == 1023: kept[entry] = [[bytes(4)] * 8] * 8     # the last tile stands for nothing
    if entry not in kept:
        p = 32 * (entry & 1023); out = None; deep = len(table) == 1 and len(table[0]) > 16; row = table[0] if deep else table[entry >> 12] if entry >> 12 < len(table) else None
        if deep:
            p *= 2
            if p + 64 <= len(pictures): out = [[row[x] for x in (v[::-1] if entry & 0x400 else v)] for v in (pictures[q:q + 8] for q in (p + 8 * (7 - y if entry & 0x800 else y) for y in range(8)))]
        elif row and p + 32 <= len(pictures):
            out = []
            for y in range(8):
                q = p + 4 * (7 - y if entry & 0x800 else y); v = [x for c in pictures[q:q + 4] for x in (c & 15, c >> 4)]; out.append([row[x] for x in (v[::-1] if entry & 0x400 else v)])
        kept[entry] = out
    return kept[entry]


def put(to, t, x, y):
    for j, r in enumerate(t):
        at = to.rows[y + j]; q = 4 * x
        for i, c in enumerate(r):
            if c[3]: at[q + 4 * i:q + 4 * i + 4] = c


def draw(rows, halves, pictures, table, ground):
    """(Picture, entries that name no tile). ``halves``: functions square -> its four entries, the lower half first."""
    h, w = len(rows[0]), len(rows[0][0]); to = Picture(16 * w, 16 * h, [bytearray(ground * (16 * w)) for _ in range(16 * h)]); kept = {}; missing = 0; cut = {}
    for layer, half in zip(rows, halves):
        for y, line in enumerate(layer):
            for x, n in enumerate(line):
                key = (half, n)
                if key not in cut: cut[key] = [tile(pictures, table, e, kept) for e in half(n)]
                for k, t in enumerate(cut[key]):
                    if t is None: missing += 1
                    else: put(to, t, 16 * x + 8 * (k & 1), 16 * y + 8 * (k >> 1))
    return to, missing


class Pieces:
    """What both games share: rows (pictures, colours, layout) and lists of them. ``KINDS``: name -> (place of the list, first row, rows)."""
    def blob(self, p): return lz77(self.b, p)[0] if self.b[p] == 0x10 else unpack70(self.b, p)[0] if self.b[p] == 0x70 else self.b[p:p + 0x10000]

    def pictures(self, p):
        """(tiles as bytes, a byte a point)"""
        v = self.blob(p); kind, n, deep = struct.unpack_from('<I2H', v, 0)
        if kind != 1: raise ValueError('no pictures at %X' % p)
        return bytes(v[8:8 + n * (64 if deep else 32)]), bool(deep)

    def table(self, p, deep=False):
        v = self.blob(p); kind, n = struct.unpack_from('<2I', v, 0)
        if kind != 3: raise ValueError('no colours at %X' % p)
        c = colours(v, 8, n); return [sum(c, [])] if deep else c

    def cells(self, p):
        """(pieces, courses, place behind) of kind 4: u32 kind, u16 how many pieces, u16 courses, u16 where the places of the pieces and u16 where those of the courses stand (all places count u16
        from the start). A piece: u16 parts, three u16 a part as the video chip takes them, u16 0. A course: u16 across, u16 down, u16 steps, then (piece, time in frames) a step."""
        w = lambda i: struct.unpack_from('<H', self.b, p + 2 * i)[0]
        if self.u4(p) != 4: raise ValueError('no pieces at %X' % p)
        n, m, a, c = (w(k) for k in range(2, 6)); C, S, end = [], [], 0
        for i in range(n): o = w(a + i); k = w(o); C.append([struct.unpack_from('<3H', self.b, p + 2 * o + 2 + 6 * j) for j in range(k)]); end = max(end, o + 2 + 3 * k)
        for i in range(m): o = w(c + i); k = w(o + 2); S.append((w(o), w(o + 1), [(w(o + 3 + 2 * j), w(o + 4 + 2 * j)) for j in range(k)])); end = max(end, o + 3 + 2 * k)
        return C, S, p + 2 * end

    def laid(self, pictures, table, piece, first=0, box=None):
        """A piece of a cells list as a Picture, or None for an empty one. ``first``: added to every number of a tile."""
        parts = []
        for a, b, c in reversed(piece): w, h = SIZES[a >> 14, b >> 14]; parts.append(((b & 511) - (b & 256) * 2, (a & 255) - (a & 128) * 2, w, h, b >> 12 & 1, b >> 13 & 1, (c & 1023) + first, c >> 12))
        if not parts: return None
        x0, y0, x1, y1 = box or (min(p[0] for p in parts), min(p[1] for p in parts), max(p[0] + 8 * p[2] for p in parts), max(p[1] + 8 * p[3] for p in parts)); to = Picture(x1 - x0, y1 - y0); kept = {}
        for x, y, w, h, across, down, t, row in parts:
            for j in range(h):
                for i in range(w):
                    got = tile(pictures, table, (t + j * w + i) & 1023 | across << 10 | down << 11 | (row if row < len(table) else 0) << 12, kept)
                    if got: put(to, got, x - x0 + 8 * (w - 1 - i if across else i), y - y0 + 8 * (h - 1 - j if down else j))
        return to

    def flat(self, at):
        """The Picture of a row whose layout is a map of tiles."""
        v, deep = self.pictures(at[0]); c = self.table(at[1], deep); m = self.blob(at[2]); kind, n, w, h = struct.unpack_from('<2I2B', m, 0)
        if kind != 2 or n != w * h: raise ValueError('no map of tiles at %X' % at[2])
        to = Picture(8 * w, 8 * h); kept = {}
        for k, e in enumerate(struct.unpack_from('<%dH' % n, m, 12)):
            got = tile(v, c, e, kept)
            if got: put(to, got, 8 * (k % w), 8 * (k // w))
        return to

    def map_image(self, m, closed=False): return draw(*self.map_parts(m, closed))              # (Picture, entries without a tile)

    def three(self, kind, i): at, first, n = self.KINDS[kind]; return [self.link(at + 12 * (first + i) + 4 * k) for k in range(3)]

    def how_many(self, kind): return self.KINDS[kind][2]

    def monster_image(self, i): return self.flat(self.three('monsters', i))

    def ground_image(self, i): return self.flat(self.three('grounds', i))

    def pieces_images(self, kind, i): v, c, m = self.three(kind, i); v, deep = self.pictures(v); c = self.table(c, deep); return [self.laid(v, c, p) for p in self.cells(m)[0]]

    def weapon_images(self, i): return self.pieces_images('weapons', i)


class First(Pieces, ff1_gba.Rom):
    M = ff1_gba.BOOK['media']; KINDS = {k: (int(v['at'], 16), v['first'], v['count']) for k, v in M['rows'].items()}

    def maps(self): return range(ff1_gba.BOOK['maps']['count'])

    def map_parts(self, m, closed=False):
        """What ``draw`` takes for a map; ``closed``: a map with rooms as one sees it from outside them."""
        H = self.header(m); T = self.tileset(H['tileset']); S = lz77(self.b, T[0])[0]; V, deep = self.pictures(T[1]); C = self.table(T[3 if closed else 2], deep); G = self.layer(m)
        def half(side): return lambda n: [struct.unpack_from('<H', S, 12 + 2 * ((n >> 4) * 128 + (n & 15) * 2 + side + 64 * (k >> 1) + (k & 1) + (2048 if closed else 0)))[0] for k in range(4)]
        return [G, G], [half(0), half(32)], V, C, rgba(self.u(T[2] + 8))

    def looks(self): return range(self.M['looks']['count'])

    def look(self, i):
        """(tiles, colours, pieces, courses) of somebody on a map."""
        L = self.M['looks']; at = [int(L[k], 16) + 4 * self.u4(int(L['at'], 16) + 12 * i + 4 * j) for j, k in enumerate(('pieces', 'pictures', 'colours'))]; c, s, _ = self.cells(self.link(at[0])); v, deep = self.pictures(self.link(at[1])); return v, self.table(self.link(at[2])), c, s

    def look_images(self, i): v, t, c, _ = self.look(i); return [self.laid(v, t, p) for p in c]

    def member_images(self, i):
        """Eleven poses of a class in battle: each takes the next nine tiles."""
        v, c, m = self.three('members', i); v, _ = self.pictures(v); c = self.table(c); p = self.cells(m)[0][1]; return [self.laid(v, c, p, 9 * k) for k in range(len(v) // 288)]


class Second(Pieces, ff2_gba.Rom):
    M = ff2_gba.BOOK['media']; KINDS = {k: (int(v['at'], 16), v['first'], v['count']) for k, v in M['rows'].items()}

    def maps(self): return range(ff2_gba.BOOK['maps']['count'])

    def rows_of(self, m):
        """The sixteen rows of colours of a map; rows 8 to 10 are those of the party."""
        party = int(self.M['party_colours']); H = self.header(m)['colours']; return [colours(self.b, self.listed('colours', i), 16)[0] if i != 0xFFFF else [bytes(4)] * 16 for i in (party + k - 8 if 8 <= k < 11 and v == 0xFFFF else v for k, v in enumerate(H))]

    def map_parts(self, m, closed=False):
        if not m:
            W = ff2_gba.BOOK['maps']['world']; at = lambda name: int(W[name], 16); V = self.pictures(at('pictures'))[0].ljust(512 * 64, b'\0'); C = colours(self.b, at('colours') + 8, 192); S = at('squares')
            return [self.world('lower'), self.world('upper')], [lambda n: tuple(self.b[S + 4 * n:S + 4 * n + 4]), lambda n: tuple(256 + v for v in self.b[S + 4 * n:S + 4 * n + 4])], V, [sum(C, [])], bytes(4)
        H = self.header(m); V = bytearray(0x8000)
        for k, i in enumerate(H['pictures']):
            if i != 0xFFFF: V[0x800 * k:0x800 * k + 0x800] = self.packed(self.listed('pictures', i))[:0x800]
        S = self.listed('squares', H['squares']); half = lambda n: struct.unpack_from('<4H', self.b, S + 8 * (n & 0x3FFF)); c = self.u(self.listed('colours', H['colours'][0])) if H['colours'][0] != 0xFFFF else 0
        return [self.layer(m, 'lower')[0], self.layer(m, 'upper')[0]], [half, half], bytes(V), self.rows_of(m), rgba(c)

    def looks(self): return range(self.M['looks']['count'])

    def worn(self):
        """{look: (map, row)} of the first who stands somewhere with it: a look has no colours of its own."""
        if not hasattr(self, '_worn'):
            self._worn = {}
            for m in self.maps():
                for p in self.people(m)[0]:
                    if 8 <= p[2] < 16: self._worn.setdefault(p[0], (m, p[2]))
        return self._worn

    def look(self, i, row=None):
        """(tiles, colours, pieces, courses); ``row``: a row of 16 colours, else that of the first who wears the look (the party's where nobody does)."""
        L = self.M['looks']; v, _ = self.pictures(self.link(int(L['pictures'], 16) + 4 * i)); c, s, _ = self.cells(self.link(int(L['pieces'], 16) + 4 * i))
        if row is None: m, k = self.worn().get(i, (1, 8)); row = self.rows_of(m)[k]
        return v, [row], c, s

    def look_images(self, i, row=None): v, t, c, _ = self.look(i, row); return [self.laid(v, t, p) for p in c]

    def member_images(self, i): return self.pieces_images('members', i)

    def weapon_images(self, i): return self.pieces_images('weapons', i + 1 if i >= 64 else self.b[int(self.M['weapon_looks'], 16) + 4 * i + 1])         # the three new ones stand behind


KINDS = {'looks': ('looks', 'look_images'), 'members': ('members', 'member_images'), 'weapons': ('weapons', 'weapon_images'), 'monsters': ('monsters', 'monster_image'), 'grounds': ('grounds', 'ground_image')}


def of_kind(r, kind):
    """(number, [Picture or None, …]) for all of a kind."""
    name, how = KINDS[kind]
    for i in (r.looks() if kind == 'looks' else range(r.count('weapons')) if kind == 'weapons' else range(r.how_many(name))): got = getattr(r, how)(i); yield i, got if isinstance(got, list) else [got]


def checks(one, two, maps=True):
    """With ``maps`` every map is drawn, which takes some minutes."""
    out = []
    for name, r in (('first', one), ('second', two)):
        for kind in KINDS:
            good = n = 0
            for _, L in of_kind(r, kind): n += 1; good += any(p and any(any(row) for row in p.rows) for p in L)
            out.append(('%s of the %s game with a picture' % (kind, name), good, n))
        if maps:
            good = n = 0
            for m in r.maps(): _, missing = r.map_image(m); n += 1; good += not missing
            out.append(('maps of the %s game whose squares all have their tiles' % name, good, n))
    return out


def side_by_side(pictures):
    L = [p for p in pictures if p]; to = Picture(sum(p.width + 1 for p in L), max(p.height for p in L)); x = 0
    for p in L: to.paste(p, x, 0); x += p.width + 1
    return to


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('cartridge'); p.add_argument('--check', action='store_true'); p.add_argument('--out'); p.add_argument('--maps', nargs='*'); p.add_argument('--kinds', nargs='*', choices=sorted(KINDS))
    a = p.parse_args(); games = {'1': First(a.cartridge), '2': Second(a.cartridge)}
    if a.check:
        for what, x, y in checks(*games.values()): print('%-60s %d of %d' % (what, x, y))
    if not a.out: return
    os.makedirs(a.out, exist_ok=True)
    def save(name, picture):
        with open(os.path.join(a.out, name + '.png'), 'wb') as f: f.write(picture.png())
    for g, r in games.items():
        for kind in a.kinds or ():
            for i, L in of_kind(r, kind):
                if any(L): save('ff%s_%s_%03d' % (g, kind, i), side_by_side(L))
    for which in () if a.maps is None else a.maps or ['%s:%d' % (g, m) for g, r in games.items() for m in r.maps()]: g, m = which.split(':'); save('ff%s_map%s' % (g, m), games[g].map_image(int(m.rstrip('r')), m.endswith('r'))[0])


if __name__ == '__main__': main()
