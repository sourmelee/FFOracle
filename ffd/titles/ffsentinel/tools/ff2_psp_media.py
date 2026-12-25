"""Maps, people, members, monsters, grounds, weapons, songs and sounds of Final Fantasy II, 20th Anniversary Edition (PSP and Android) as pictures and WAV.

    python3 tools/ff2_psp_media.py DISC.chd --program APP.apk --check
    python3 tools/ff2_psp_media.py CACHE.zip --program APP.apk --out local/ff2psp --maps 0 1 393 --kinds looks members monsters weapons grounds

The pictures are those of *Dawn of Souls* drawn anew with twice the dots: tiles of 16 by 16 dots with a byte a dot (ACG2), colours as u16, maps of tiles and pieces in the
layout that tools/dawn_gba_media.py describes. The disc has GIM textures where the Android version has TGA. Read-only; standard library only."""
import argparse, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_psp
from dawn_gba_media import SIZES, rgba
from ff1_psp_media import animation, gim
from ff1_psx_media import Picture, drawn
from tim import Tim

BOOK = ff2_psp.BOOK
CLEAR = bytes(4)


def tiles(b):
    """(tiles of 256 bytes one after another, how many, tiles in a row) of an ACG2 file (_dcg, _fhr); five of them have only the C of that name. Thirteen lots of 64 are still the
    small tiles of *Dawn of Souls* with half a byte a dot: they come with every dot doubled."""
    if len(b) == 2048 and b[:4] != b'ACG2':
        out = bytearray()
        for p in range(0, 2048, 32):
            for q in range(p, p + 32, 4): line = bytes(x for c in b[q:q + 4] for x in (c & 15, c & 15, c >> 4, c >> 4)); out += line + line
        return bytes(out), 64, 32
    if b[:4] not in (b'ACG2', b'C\0\0\0'): raise ValueError('no tiles')
    n, _, _rows, across = struct.unpack_from('<4H', b, 8); n, across = n or (len(b) - 16) // 256, across or 32; return b[16:16 + 256 * n], n, across


def colours(b):
    """Colours as RGBA, 256 a row, the first of each row clear; a file may have eight bytes of head (3, how many)."""
    if len(b) % 512 == 8 and struct.unpack_from('<I', b)[0] == 3 or len(b) == 264: b = b[8:]
    v = [rgba(c) for c in struct.unpack('<%dH' % (len(b) // 2), b)]; return [[CLEAR if not i else c for i, c in enumerate(v[p:p + 256])] for p in range(0, len(v), 256)]


def tga(b):
    """A Picture of a TGA with 256 colours of 32 bits, or with 32 bits a dot, as the Android version has them."""
    n, kind, coded, _first, many, bits, _x, _y, w, h, deep, how = struct.unpack_from('<3B2HB4H2B', b); p = 18 + n
    if (kind, coded, deep) == (0, 2, 32): v = bytearray(b[p:p + 4 * w * h]); v[0::4], v[2::4] = v[2::4], v[0::4]; rows = [v[4 * w * y:4 * w * y + 4 * w] for y in range(h)]; return Picture(w, h, rows if how & 32 else rows[::-1])
    if (kind, coded & 7, bits, deep) != (1, 1, 32, 8): raise ValueError('a TGA of another kind')
    c = [bytes((b[q + 2], b[q + 1], b[q], b[q + 3])) for q in range(p, p + 4 * many, 4)]; p += 4 * many; v = b[p:p + w * h]
    if coded & 8:                                                          # packed in runs
        out = bytearray()
        while len(out) < w * h:
            k = b[p]; p += 1
            if k & 128: out += b[p:p + 1] * (k - 127); p += 1
            else: out += b[p:p + k + 1]; p += k + 1
        v = bytes(out)
    rows = [bytearray(b''.join(c[x] for x in v[w * y:w * y + w])) for y in range(h)]; return Picture(w, h, rows if how & 32 else rows[::-1])


def texture(b):
    """A Picture: GIM of the disc, TGA of the Android version, or the TIM of the PlayStation that the drawings of the gallery still are."""
    return gim(b) if b[:4] == b'MIG.' else drawn(Tim(b), solid=True) if b[:4] == b'\x10\0\0\0' else tga(b)


def cells(b):
    """(pieces, courses) of a _dob file: see dawn_gba_media.Pieces.cells."""
    w = struct.unpack('<%dH' % (len(b) // 2), b)
    if w[:2] != (4, 0): raise ValueError('no pieces')
    return [[w[w[w[4] + i] + 1 + 3 * j:w[w[4] + i] + 4 + 3 * j] for j in range(w[w[w[4] + i]])] for i in range(w[2])], [(w[o], w[o + 1], [(w[o + 3 + 2 * j], w[o + 4 + 2 * j]) for j in range(w[o + 2])]) for i in range(w[3]) for o in [w[w[5] + i]]]


def cut(sheet, table, entry, kept):
    """Sixteen rows of RGBA of the tile that ``entry`` names: ten bits of number, mirrored, upside down, row of colours."""
    if entry not in kept:
        p = 256 * (entry & 1023); row = table[entry >> 12] if entry >> 12 < len(table) else None; out = None
        if row and p + 256 <= len(sheet) and any(sheet[p:p + 256]):
            out = [[row[x] if x < len(row) else CLEAR for x in (v[::-1] if entry & 0x400 else v)] for v in (sheet[q:q + 16] for q in (p + 16 * (15 - y if entry & 0x800 else y) for y in range(16)))]
        kept[entry] = out
    return kept[entry]


def put(to, t, x, y):
    for j, r in enumerate(t):
        if not 0 <= y + j < to.height: continue
        at = to.rows[y + j]
        for i, c in enumerate(r):
            if c[3] and 0 <= x + i < to.width: at[4 * (x + i):4 * (x + i) + 4] = c


def laid(sheet, table, piece, tight=False):
    """A piece of a cells list as a Picture, or None for an empty one. ``tight``: the tiles of a part follow each other and do not lie 32 a row."""
    parts = []
    for a, b, c in reversed(piece): w, h = SIZES[a >> 14, b >> 14]; parts.append((2 * ((b & 511) - (b & 256) * 2), 2 * ((a & 255) - (a & 128) * 2), w, h, b >> 12 & 1, b >> 13 & 1, c & 1023, c >> 12))
    if not parts: return None
    x0, y0 = min(p[0] for p in parts), min(p[1] for p in parts); to = Picture(max(p[0] + 16 * p[2] for p in parts) - x0, max(p[1] + 16 * p[3] for p in parts) - y0); kept = {}
    for x, y, w, h, across, down, t, row in parts:
        for j in range(h):
            for i in range(w):
                got = cut(sheet, table, t + (w if tight else 32) * j + i & 1023 | across << 10 | down << 11 | (row if row < len(table) else 0) << 12, kept)
                if got: put(to, got, x - x0 + 16 * (w - 1 - i if across else i), y - y0 + 16 * (h - 1 - j if down else j))
    return to


class Media(ff2_psp.Game):
    M = BOOK['media']

    # ---- maps
    def slots(self, m):
        """(sixteen names of tiles or None, sixteen of colours) of a map; without the program from the order in its pack and the book's list of empty places."""
        if self.b:
            H = self.header(m); return [self.file_of('pictures', i) if i != 0xFFFF else None for i in H['pictures']], [self.file_of('colours', i) if i != 0xFFFF else None for i in H['colours']]
        P = self.pack(m); a = [n for n in P if n.startswith('BL_')]; own = [n for n in P if n.startswith('PL_') and '_ani' not in n]; who = [n for n in P if n.endswith('_dcl') and n[:3] in ('npc', 'fpc')]
        gone = next((k for k, v in BOOK['maps']['empty_places'].items() if m in ff2_psp.number_ranges(v)), '|').split('|')
        def spread(names, places):                                             # a digit: the same as in that place
            it, out = iter(names), []
            for c in places: out.append(next(it, None) if c == '#' else None if c == '.' else out[int(c, 16)])
            return out
        return spread(a, gone[0] or '.' * (16 - len(a)) + '#' * len(a)), spread(own + who, gone[1] or (('#' * len(own)).ljust(11, '.') + '#' * len(who)).ljust(16, '.'))

    def map_parts(self, m):
        """([rows of entries of the lower layer, the upper], tiles, sixteen rows of 256 colours, colour of the ground). An entry: see ``cut``."""
        F = self.files; P = self.pack(m)
        if not m:
            sheet = tiles(F['mpl_000_dcg'])[0]; S = F['worldmap_zcl']; low = self.world('lower'); L = BOOK['maps']['world']['squares']; up = blocks(F['wmap_up_osc'], 16)
            return [[[S[4 * L[n] + 2 * (y & 1) + k] for n in low[y >> 1] for k in (0, 1)] for y in range(512)], up], sheet, colours(F['mpl_000_dcl']), CLEAR
        laid_out = next(n for n in P if n.endswith('_osc')); new = laid_out.startswith('map_n')
        if new: sheet = tiles(F[laid_out[:-3] + 'dcg'])[0]; table = colours(F[laid_out[:-3] + 'dcl'])
        else:
            files, rows = self.slots(m); lots = bytearray(256 * 1024); own = tiles(F[laid_out[:-3] + 'plus_fhr'])[0][:len(lots)]; lots[:len(own)] = own
            for k, n in enumerate(files):
                if n: b = tiles(F[n])[0][:0x4000]; lots[0x4000 * k:0x4000 * k + len(b)] = b
            table = [colours(F[n])[0] if n else [] for n in rows]; table[14] = colours(F[laid_out[:-3] + 'plus_dcl'])[0]; sheet = bytes(lots)
        v = F[laid_out]; half = len(v) // 2; return [blocks(v[:half], 3), blocks(v[half:], 3)], sheet, table, bytes((0, 0, 0, 255))

    def map_image(self, m):
        rows, sheet, table, ground = self.map_parts(m); h, w = len(rows[0]), len(rows[0][0]); to = Picture(16 * w, 16 * h, [bytearray(ground * (16 * w)) for _ in range(16 * h)]); kept = {}
        for layer in rows:
            for y, line in enumerate(layer):
                for x, e in enumerate(line):
                    got = cut(sheet, table, e, kept)
                    if got: put(to, got, 16 * x, 16 * y)
        return to

    # ---- people
    def looks(self): return range(len(self.M['looks']))

    def rows_of(self, m): return [colours(self.files[n])[0] if n else None for n in self.slots(m)[1]] if m else []

    def worn(self):
        """{look: (map, row)} of the first who stands somewhere with it."""
        if not hasattr(self, '_worn'):
            self._worn = {}
            for m in self.maps() if self.b else ():
                for p in self.people(m)[0]:
                    if 8 <= p[2] < 16 and p[0] is not None: self._worn.setdefault(p[0], (m, p[2]))
        return self._worn

    def look_row(self, i, m=None, row=None):
        """The colours of a look: those of the map's row, else those of the first map where somebody has it, else its own file or that of its number."""
        if m is None and i in self.worn(): m, row = self.worn()[i]
        name = self.slots(m)[1][row] if m and row is not None and row < 16 else None; own = self.M['looks'][i][:5] + '_dcl'
        return colours(self.files[name or (own if own in self.files else self.M['party'] % 0)])[0]

    def look_images(self, i, row=None):
        name = self.M['looks'][i]; pieces = name + '_dob' if name + '_dob' in self.files else name[:5] + '_dob'
        return [laid(tiles(self.files[name + '_dcg'])[0], [row or self.look_row(i)], p) for p in cells(self.files[pieces])[0]] if pieces in self.files else []

    # ---- battle
    def member_images(self, i):
        """The poses of member ``i`` in battle: eleven members, then as toads, then small, whose colours the first members lend."""
        name = self.M['members'][i]; own = name + '_dcl'; return [laid(tiles(self.files[name + '_dcg'])[0], colours(self.files[own if own in self.files else self.M['members'][i % 11] + '_dcl'])[:1], p) for p in cells(self.files[self.M['member_pieces']])[0]]

    def faces(self):
        """{name: Picture} of the faces: member 1 to 11, then 1 to 5 for a mood or a letter; four parts of 32 by 32 dots (face_dob)."""
        piece = cells(self.files['face_dob'])[0][0]; return {n[9:-4]: laid(tiles(self.files[n])[0], colours(self.files[n[:-3] + 'dcl'])[:1], piece, True) for n in sorted(self.files) if n.startswith('ff2_face_') and n.endswith('_dcg') and n[:-3] + 'dcl' in self.files}

    def drawings(self):
        """Names of the drawings of the gallery, which only the disc has; `texture` draws them. An ``s`` behind the number: a small one."""
        return sorted(n for n in self.files if n.startswith('ama_psp_') and n.endswith('_wim'))

    def three(self, stem): return tuple(self.files[stem + e] for e in ('_dcg', '_dcl', '_dsc'))

    def monster_image(self, i):
        t, c, m = self.three(self.M['monsters'][i]); kind, n, w, h = struct.unpack_from('<2I2B', m)
        if kind != 2 or n != w * h: raise ValueError('no map of tiles for monster %d' % i)
        sheet, table, kept, to = tiles(t)[0], colours(c)[:1], {}, Picture(16 * w, 16 * h)
        for k, e in enumerate(struct.unpack_from('<%dH' % n, m, 12)):
            got = cut(sheet, table, e & 0xFFF, kept) if e & 1023 != 1023 else None
            if got: put(to, got, 16 * (k % w), 16 * (k // w))
        return to

    def ground_image(self, i): sheet, n, across = tiles(self.files[self.M['grounds'][i] + '_dcg']); return sheet_of(sheet, colours(self.files[self.M['grounds'][i] + '_dcl'])[0], n, across)

    def weapon_images(self, i): return [texture(b) for _n, b in animation(self.files[self.M['weapons'][i] + '_dna'])] if self.M['weapons'][i] else []


def sheet_of(sheet, row, n, across):
    to = Picture(16 * across, 16 * -(-n // across)); kept = {}
    for k in range(n):
        p = 256 * k
        if any(sheet[p:p + 256]): put(to, [[row[x] for x in sheet[q:q + 16]] for q in range(p, p + 256, 16)], 16 * (k % across), 16 * (k // across))
    return to


def blocks(b, side):
    """Rows of entries of a layer that is kept in blocks of 32 by 32, ``side`` of them across."""
    v = struct.unpack('<%dH' % (len(b) // 2), b); return [[x for k in range(side) for x in v[1024 * (y // 32 * side + k) + 32 * (y & 31):1024 * (y // 32 * side + k) + 32 * (y & 31) + 32]] for y in range(32 * (len(v) // 1024 // side))]


# ------------------------------------------------------------------ songs and sounds
def songs(g):
    """{number: bytes} of the songs: Ogg Vorbis on Android; the disc has ATRAC3, which is not read here."""
    return {int(n[9:11]): (lambda n=n: g.files.loose(n)) for n in g.files.outer if n.startswith('sound/bgm') and n[9:11].isdigit()} if g.files.kind == 'android' else {}


def sounds(g):
    """{name: function that gives the sound}: Ogg on Android, the banks of the disc as WAV."""
    if g.files.kind == 'android': return {n[6:-4]: (lambda n=n: g.files.loose(n)) for n in sorted(g.files.outer) if n.startswith('sound/') and not n.startswith('sound/bgm')}
    return {'%s_%02d' % (n[:-4], k): (lambda n=n, k=k: bank(g.files, n[:-4])[k]()) for n in sorted(g.files) if n.endswith('_shd') for k in range(len(bank(g.files, n[:-4])))}


STEP = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))


def adpcm(b):
    """Samples of Sony's ADPCM: 16 bytes hold 28."""
    out = []; one = two = 0
    for p in range(0, len(b) - 15, 16):
        shift, way, flag = b[p] & 15, b[p] >> 4, b[p + 1]
        if flag == 7: break
        x, y = STEP[way] if way < 5 else (0, 0)
        for c in b[p + 2:p + 16]:
            for n in (c & 15, c >> 4): v = (n << 12 ^ 0x8000) - 0x8000 >> shift; v = max(-32768, min(32767, v + (one * x + two * y >> 6))); out.append(v); two, one = one, v
        if flag & 1: break
    return out


def bank(files, name):
    """[function that gives a WAV] of a bank: _shd (PPHD8 with the lists PPPG, PPTN, PPVA) and _sbd. PPVA: from 32 on 16 bytes a wave, u32 place, u32 rate, u32 bytes, -1."""
    h, d = files[name + '_shd'], files[name + '_sbd']; p = h.find(b'PPVA'); out = []
    if h[:5] != b'PPHD8' or p < 0: return out
    size, = struct.unpack_from('<I', h, p + 4)
    for q in range(p + 32, min(p + 8 + size, len(h) - 15), 16):
        at, rate, n, end = struct.unpack_from('<4I', h, q)
        if not n or n == 0xFFFFFFFF or at + n > len(d) or not 1000 < rate < 96000: continue
        def make(at=at, n=n, rate=rate): v = adpcm(d[at:at + n]); b = struct.pack('<%dh' % len(v), *v); return b'RIFF' + struct.pack('<I', 36 + len(b)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, 2 * rate, 2, 16) + b'data' + struct.pack('<I', len(b)) + b
        out.append(make)
    return out


KINDS = {'looks': ('looks', 'look_images'), 'members': ('member_count', 'member_images'), 'weapons': ('weapon_count', 'weapon_images'), 'monsters': ('monster_count', 'monster_image'), 'grounds': ('ground_count', 'ground_image')}
Media.member_count = lambda g: range(len(g.M['members'])); Media.weapon_count = lambda g: range(len(g.M['weapons'])); Media.monster_count = lambda g: range(len(g.M['monsters'])); Media.ground_count = lambda g: range(len(g.M['grounds']))


def of_kind(g, kind):
    """(number, [Picture]) of every one of a kind."""
    many, make = KINDS[kind]
    for i in getattr(g, many)(): v = getattr(g, make)(i); yield i, [p for p in (v if isinstance(v, list) else [v]) if p is not None]


def checks(g):
    out = []; shown = lambda p: p is not None and any(any(r) for r in p.rows)
    for k in KINDS: v = [any(shown(p) for p in ps) for _i, ps in of_kind(g, k)]; out.append((k + ' that draw', sum(v), len(v)))
    v = list(g.faces().values()); out.append(('faces', sum(map(shown, v)), len(v))); v = g.drawings(); out.append(('drawings of the gallery', sum(shown(texture(g.files[n])) for n in v[::9]), len(v[::9])))
    M = [m for m in g.maps() if m]; bad = []
    for m in M:
        rows, sheet, table, _ = g.map_parts(m); bad += [(m, e) for e in {e for r in rows for line in r for e in line} if any(sheet[256 * (e & 1023):256 * (e & 1023) + 256]) and not (e >> 12 < len(table) and table[e >> 12])]
    if g.b:
        own, g.b = g.b, None; plain = {m: g.slots(m) for m in M}; g.b = own; low = lambda v: [[n and n.lower() for n in x] for x in v]; out.append(('maps whose tiles and colours the pack and the book tell as the program does', sum(low(plain[m]) == low(g.slots(m)) for m in M[:BOOK['maps']['packs'] - 1]), BOOK['maps']['packs'] - 1))
    out.append(('maps whose tiles all have their colours', len(M) - len({m for m, _ in bad}), len(M))); out.append(('sounds', sum(s()[:4] in (b'RIFF', b'OggS') for s in list(sounds(g).values())[::20]), len(sounds(g)) // 20 + bool(len(sounds(g)) % 20))); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('path'); add('--program'); add('--check', action='store_true'); add('--out'); add('--maps', type=int, nargs='*', default=[]); add('--kinds', nargs='*', choices=KINDS, default=[]); a = p.parse_args(); g = Media(a.path, a.program)
    if a.check: [print('%-60s %d of %d' % x) for x in checks(g)]
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        def save(name, pic):
            with open(os.path.join(a.out, name + '.png'), 'wb') as f: f.write(pic.png())
        for m in a.maps: save('map%03d' % m, g.map_image(m))
        for k in a.kinds:
            for i, ps in of_kind(g, k): [save('%s%03d_%02d' % (k, i, j), q) for j, q in enumerate(ps) if q.width]


if __name__ == '__main__': main()
