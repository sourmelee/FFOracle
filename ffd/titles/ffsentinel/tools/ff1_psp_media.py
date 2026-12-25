"""Maps, people, members, monsters, weapons, grounds and artwork of Final Fantasy of the PSP line as pictures, and the songs of the 3DS version as WAV.

    python3 tools/ff1_psp_media.py FILE [--program OTHER] --check
    python3 tools/ff1_psp_media.py FILE [--program OTHER] --out local/ff1psp --maps 0 1 1r 58     (r: with the rooms closed)
    python3 tools/ff1_psp_media.py FILE --out local/ff1psp --kinds looks members monsters weapons grounds art
    python3 tools/ff1_psp_media.py FILE --out local/ff1psp --pictures PACK [NAME]                 every picture of a pack
    python3 tools/ff1_psp_media.py 3DS_IMAGE --out local/ff1psp --songs

PSP pictures are GIM: 16, 256 or all colours, in blocks of 16 bytes by 8 lines. Those of the 3DS (CTPK, BCTEX) lie in tiles of 8 by 8 whose dots go in the order
of the bits of x and y. A piece (.OTI) is a list of parts cut from a picture, a course (.AOB) a list of pieces and how long each stays. Squares are 32 by 32 dots:
one picture with sixteen squares a row for what lies below people and one for what lies above, twice: rooms open and closed; ``_IN`` and ``_OUT`` files lay finer
squares over them, turned over where bit 8 or 9 says so. Read-only; standard library only."""
import argparse, os, struct, sys, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_psp
from ff1_psp import BOOK, table_of, unpacked
from ff1_psx_media import Picture

MEDIA = BOOK['media']; WIDE = bytes(v * 17 for v in range(16))
ETC = ((2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183))
ORDER = [sum((n >> 2 * k & 1) << k for k in range(3)) | sum((n >> 2 * k + 1 & 1) << k for k in range(3)) << 3 for n in range(64)]          # dot n of a tile -> x | y << 3


# ---- pictures of the PSP
def colours(b, kind, p, n):
    """``n`` colours as RGBA."""
    if kind == 3: return [b[q:q + 4] for q in range(p, p + 4 * n, 4)]
    v = struct.unpack_from('<%dH' % n, b, p)
    if kind == 0: return [bytes(((c & 31) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c >> 11) * 255 // 31, 255)) for c in v]
    if kind == 1: return [bytes(((c & 31) * 255 // 31, (c >> 5 & 31) * 255 // 31, (c >> 10 & 31) * 255 // 31, 255 * (c >> 15))) for c in v]
    return [bytes((WIDE[c & 15], WIDE[c >> 4 & 15], WIDE[c >> 8 & 15], WIDE[c >> 12])) for c in v]


def gim(b, row=0):
    """A GIM picture; ``row``: which of its tables of colours."""
    if b[:4] not in (b'MIG.', b'.GIM'): raise ValueError('not a GIM picture')
    found = {4: [], 5: []}
    def blocks(p, end):
        while p < end:
            kind, _, size, _next, data = struct.unpack_from('<2H3I', b, p)
            if not size: break
            if kind in (2, 3): blocks(p + 16, p + size)
            elif kind in found: h = p + data; found[kind].append((*struct.unpack_from('<7H', b, h + 4), h + struct.unpack_from('<I', b, h + 0x1C)[0]))
            p += size
    blocks(16, len(b))
    kind, order, w, h, _bits, wide, high, at = found[4][0]; bits = {0: 16, 1: 16, 2: 16, 3: 32, 4: 4, 5: 8}[kind]; line = -(-w * bits // 8 // wide) * wide if w * bits % 8 == 0 else (w * bits + 7) // 8
    line = -(-((w * bits + 7) // 8) // wide) * wide if wide else (w * bits + 7) // 8; rows = -(-h // high) * high if high else h; raw = b[at:at + line * rows].ljust(line * rows, b'\0')
    if order: raw = b''.join(raw[(y & ~7) * line + 128 * x + 16 * (y & 7):][:16] for y in range(rows) for x in range(line // 16))
    if kind in (4, 5):
        k, _o, n, m, _b, _w, _h, p = found[5][row]; table = colours(b, k, p, n * m)
        table = table + [bytes(4)] * (256 - len(table)); say = table.__getitem__
        if kind == 4: raw = bytes(v for c in raw for v in (c & 15, c >> 4)); line *= 2
        return Picture(w, h, [bytearray(b''.join(map(say, raw[line * y:line * y + w]))) for y in range(h)])
    if kind == 3: return Picture(w, h, [bytearray(raw[line * y:line * y + 4 * w]) for y in range(h)])
    return Picture(w, h, [bytearray(b''.join(colours(raw, kind, line * y, w))) for y in range(h)])


# ---- pictures of the 3DS
def etc(v):
    """Sixteen dots of a block of ETC1, going down first."""
    low, high = v & 0xFFFFFFFF, v >> 32; split, differs = high & 1, high >> 1 & 1; base = []
    for sh in (24, 16, 8):
        c = high >> sh & 255
        if differs: a = c >> 3; d = (c & 7) - (8 if c & 4 else 0); e = a + d & 31; base.append((a << 3 | a >> 2, e << 3 | e >> 2))
        else: base.append(((c >> 4) * 17, (c & 15) * 17))
    shade = []
    for half, t in ((0, high >> 5 & 7), (1, high >> 2 & 7)):
        for k in range(4): s = ETC[t][k & 1] * (-1 if k & 2 else 1); shade.append(bytes(min(255, max(0, c[half] + s)) for c in base))
    out = []
    for n in range(16): x, y = n >> 2, n & 3; half = (y if split else x) >> 1; out.append(shade[4 * half | (low >> n & 1) | (low >> 16 + n & 1) << 1])
    return out


def texture(b, w, h, kind, at):
    """A texture of the 3DS as a picture; ``kind`` as its graphics chip counts."""
    to = [bytearray(4 * w) for _ in range(h)]
    if kind in (12, 13):
        p = at; q = '<Q'
        for ty in range(0, h, 8):
            for tx in range(0, w, 8):
                for by, bx in ((0, 0), (0, 4), (4, 0), (4, 4)):
                    a = None
                    if kind == 13: a, = struct.unpack_from(q, b, p); p += 8
                    v, = struct.unpack_from(q, b, p); p += 8
                    if a == 0: continue
                    dots = etc(v)
                    for n, c in enumerate(dots): x = tx + bx + (n >> 2); to[ty + by + (n & 3)][4 * x:4 * x + 4] = c + (b'\xff' if a is None else WIDE[a >> 4 * n & 15:(a >> 4 * n & 15) + 1])
        return Picture(w, h, to)
    size = {0: 32, 1: 24, 2: 16, 3: 16, 4: 16, 5: 16, 6: 16, 7: 8, 8: 8, 9: 8, 10: 4, 11: 4}[kind]; total = w * h
    if size == 4: v = [x for c in b[at:at + total // 2] for x in (c & 15, c >> 4)]
    elif size == 8: v = b[at:at + total]
    elif size == 16: v = struct.unpack_from('<%dH' % total, b, at)
    else: v = [b[p:p + size // 8] for p in range(at, at + total * size // 8, size // 8)]
    say = {0: lambda c: c[::-1], 1: lambda c: c[::-1] + b'\xff', 2: lambda c: bytes(((c >> 11) * 255 // 31, (c >> 6 & 31) * 255 // 31, (c >> 1 & 31) * 255 // 31, 255 * (c & 1))),
           3: lambda c: bytes(((c >> 11) * 255 // 31, (c >> 5 & 63) * 255 // 63, (c & 31) * 255 // 31, 255)), 4: lambda c: bytes((WIDE[c >> 12], WIDE[c >> 8 & 15], WIDE[c >> 4 & 15], WIDE[c & 15])),
           5: lambda c: bytes((c >> 8, c >> 8, c >> 8, c & 255)), 6: lambda c: bytes((c >> 8, c & 255, 0, 255)), 7: lambda c: bytes((c, c, c, 255)), 8: lambda c: bytes((255, 255, 255, c)),
           9: lambda c: bytes((WIDE[c >> 4],) * 3 + (WIDE[c & 15],)), 10: lambda c: bytes((WIDE[c],) * 3 + (255,)), 11: lambda c: bytes((255, 255, 255, WIDE[c]))}[kind]; known = {}
    for i, c in enumerate(v):
        if c not in known: known[c] = say(c)
        t = i >> 6; n = ORDER[i & 63]; x = (t % (w >> 3) << 3) + (n & 7); y = (t // (w >> 3) << 3) + (n >> 3); to[y][4 * x:4 * x + 4] = known[c]
    return Picture(w, h, to)


def ctex(b, texture=texture):
    """The first texture of a CTPK or a CGFX file. ``texture``: what reads its dots, for a program that has a faster way."""
    if b[:4] == b'CTPK': data, = struct.unpack_from('<I', b, 8); _name, _size, at, kind, w, h = struct.unpack_from('<4I2H', b, 32); return texture(b, w, h, kind, data + at)
    p = b.find(b'TXOB')
    if b[:4] != b'CGFX' or p < 0: raise ValueError('not a texture')
    h, w = struct.unpack_from('<2I', b, p + 20); kind, = struct.unpack_from('<I', b, p + 48); at, = struct.unpack_from('<I', b, p + 68); return texture(b, w, h, kind, p + 68 + at)


# ---- pieces and courses
def pieces(b):
    """[(x, y, u, v, width, height, [parts: the same six and their number])] of an OTI file: the whole piece as it lies in the picture, then the parts
    it had on the Advance. The four fiends have a third piece without parts, whose numbers say nothing."""
    n, = struct.unpack_from('<I', b); out = []
    for i in range(n):
        p, = struct.unpack_from('<I', b, 4 + 4 * i); *whole, many = struct.unpack_from('<2h5H', b, p)
        if many: out.append((*whole, [struct.unpack_from('<2h5H', b, p + 14 + 14 * k) for k in range(many)]))
    return out


def animation(b):
    """[(name, GIM)] of the pictures that an animation file (.ANA) holds."""
    if b[:4] != b'@ANA': raise ValueError('not an animation')
    return [(b[p + 8:p + 16].split(b'\0')[0].decode('latin1'), b[at:at + size]) for k in range(struct.unpack_from('<I', b, 16)[0]) for p in [32 + 16 * k] for at, size in [struct.unpack_from('<2I', b, p)]]


def moving(b):
    """{(half, square): (picture, first tile)} of a file of squares that move (.ATI)."""
    n, = struct.unpack_from('<I', b); out = {}
    for p in struct.unpack_from('<%dI' % n, b, 4):
        many, _one, _two, _clear, picture, first = struct.unpack_from('<6i', b, p); out.update({struct.unpack_from('<2i', b, p + 24 + 8 * k): (picture, first) for k in range(many)})
    return out


def courses(b):
    """[[(piece, how long)]] of an AOB file."""
    u = lambda i: struct.unpack_from('<H', b, 2 * i)[0]; out = []
    for i in range(u(3)): p = u(u(5) + i); out.append([(u(p + 3 + 2 * k), u(p + 4 + 2 * k)) for k in range(u(p + 2))])
    return out


class Media(ff1_psp.Game):
    """The game with its pictures: those of the archive that ``files`` names, else of its own."""
    texture = staticmethod(texture)

    def sheet(self, files, name, row=0):
        """Picture ``name`` of an open pack, without its ending."""
        if self.files.kind != '3ds': return gim(files[name + '.GIM'], row)
        name += '_%d' % row if row else ''; return ctex(files[name + '.BCTEX'] if name + '.BCTEX' in files else files[name + '.CTPK'], self.texture)

    def monster_image(self, i, shadow=False):
        first, last = MEDIA['bosses']; name = 'BOSS_%02X' % (i - first) if first <= i <= last else 'MS_%02X' % (i if i < first else i - last + first - 1)
        return self.sheet(self.files.pack(name + '.PCK'), name + '_S' * shadow)

    def ground_image(self, i): name = 'BG_%02X' % i; return self.sheet(self.files.pack(name + '.PCK'), name)

    def how_many(self, kind): return MEDIA[kind]

    def laid(self, sheet, parts, first=0, box=None):
        """A piece put together: each part takes squares of 16 by 16 dots one after the other from the sheet, ``first`` further on."""
        x0, y0, x1, y1 = box or (min(p[0] for p in parts), min(p[1] for p in parts), max(p[0] + p[4] for p in parts), max(p[1] + p[5] for p in parts)); to = Picture(x1 - x0, y1 - y0); across = sheet.width // 16
        for x, y, u, v, w, h, _n in parts:
            for k in range(w // 16 * (h // 16)): at = u // 16 + v // 16 * across + first + k; to.paste(sheet.part(at % across * 16, at // across * 16, 16, 16), x - x0 + k % (w // 16) * 16, y - y0 + k // (w // 16) * 16)
        return to

    def member_images(self, c):
        """The poses of a class in battle."""
        f = self.files.pack('JOB_ALL.PCK'); s = self.sheet(f, 'JOB%02X' % c)
        if self.files.kind == '3ds': return [s.part(64 * (k & 3), 64 * (k >> 2), 64, 64) for k in range(MEDIA['poses'])]
        return [self.laid(s, pieces(f['JOB.OTI'])[0][6], 9 * k) for k in range(MEDIA['poses'])]

    def looks(self): return range(len(MEDIA['looks']))

    def look_files(self, i):
        """(files, name of the picture, course, row of colours) of a look, None for one that no pack has."""
        name, course, row, *packs = MEDIA['looks'][i].split()[:5]; pack = packs[self.files.kind == '3ds']
        if pack == '-': return None
        kept = self._packs.setdefault('looks', {})
        if pack not in kept:
            if len(kept) > 5: del kept[next(iter(kept))]
            kept[pack] = self.files.pack('MEV_%s.PCK' % pack)
        f = kept[pack]
        if pack == 'CMN': b = unpacked(f[name + '.PCK']); f = {n: b[at:at + here] for n, at, here, _w in table_of(b)}
        return f, name, course, int(row)

    def look_images(self, i):
        """Every picture of somebody on a map; those of the 3DS version lie side by side, as large as on the PSP."""
        found = self.look_files(i)
        if found is None: return []
        f, name, _course, row = found; s = self.sheet(f, name, row)
        if self.files.kind != '3ds': return [s.part(u, v, w, h) for _x, _y, u, v, w, h, _parts in pieces(f[name + '.OTI'])]
        w, h = map(int, MEDIA['looks'][i].split()[5].split('x')); out = [p if any(any(r[3::4]) for r in p.rows) else None for y in range(0, s.height - h + 1, h) for x in range(0, s.width - w + 1, w) for p in [s.part(x, y, w, h)]]
        while out and out[-1] is None: out.pop()
        return out

    def look_stands(self, i):
        """Number of the picture for each way he may look, the first of its course."""
        *_rest, stands = MEDIA['looks'][i].split(); return [int(n) for n in stands.split(',')] if stands != '-' else []

    def look_courses(self, i):
        """[[(picture, how long)]] of the PSP version."""
        f, _name, course, _row = self.look_files(i); return courses(f[course + '.BIN']) if self.files.kind != '3ds' and course + '.BIN' in f else []

    def weapon_images(self, i):
        """The sheet of a weapon as it is swung."""
        name = MEDIA['weapons'][i]
        if not name: return []
        kept = self._packs.setdefault('weapons', {}); kept.setdefault('pack', None)
        if kept['pack'] is None: kept['pack'] = self.files.pack('WEAPON.PCK')
        b = unpacked(kept['pack'][name + '.PCK']); f = {n: unpacked(b[at:at + here]) for n, at, here, _w in table_of(b)}
        sheets = [gim(g) for n, v in f.items() if n.endswith('.ANA') for _name, g in animation(v)] if self.files.kind != '3ds' else [ctex(v, self.texture) for n, v in f.items() if n.endswith(('.CTPK', '.BCTEX'))]
        return sheets

    # ---- maps
    def squares(self, pack, name, row=0):
        """A picture of squares; the last few stay in memory, since maps of one place share them."""
        kept = self._packs.setdefault('sheets', {}); key = pack, name, row
        if key not in kept:
            while len(kept) > 7: del kept[next(iter(kept))]
            kept[key] = self.sheet(self.tile_pack(pack), name, row)
        return kept[key]

    def map_layers(self, m, closed=False):
        """What a map is drawn from, the lowest first: [(picture with squares of 32 by 32 dots, rows of (square, mirrored, upside down) or None)]. ``closed``: a map
        with rooms as one sees it from outside them. The 3DS version sets models upon its squares; here they lie flat."""
        place = self.tiles_of(m); f = self.tile_pack(place); base = place.upper(); G = self.layer(m); w, h = len(G[0]), len(G); world = base == 'MAP_00'
        flags = f.get(base + '.CLI'); deep = self.files.kind == '3ds'; out = []; above = set(ff1_psp.number_ranges(BOOK['maps']['world_above'])) if deep and world else None; seen = lambda k, n: (n, False, False) if (flags is None and (above is None or not k or n in above)) or flags is not None and flags[256 * k + (n & 255)] else None
        picture = self.fine_picture(m, base, closed); dim = not deep and picture.endswith('_IN.GIM')       # one who stands in a room of such a map sees the rest darker
        fine = BOOK['maps']['fine'].get(str(m), self.layer_name(m)).upper()
        for side in (0, 1):
            for k in ((side, side + 2) if world and not deep else (side + 2 * closed,)):
                rows = [[seen(k, n if deep else n & 255) if deep or world and n >> 8 == k >> 1 or not world and n < 256 else None for n in line] for line in G]
                if any('%d%s' % (k, base) + end in f for end in ('.GIM', '.BCTEX')) and any(x for line in rows for x in line): out.append((self.squares(place, '%d%s' % (k, base), int(dim)), rows))        # not every place of the 3DS version has an upper half
            found = next((moving(b) for n, b in f.items() if n.endswith('_ANM.ATI')), {}); half = side if world else side + 2 * closed
            for one in sorted({found[half, n][0] for line in G for n in line if (half, n) in found}):
                name = next((n for n in ('%d%s_ANM' % (one, base), base + '_ANM') if n + '.GIM' in f), None)
                if name: out.append((self.squares(place, name), [[(found[half, n][1], False, False) if found.get((half, n), (None,))[0] == one else None for n in line] for line in G]))
            name = next((n for n in (fine + way + ('.ACT' if side else '.ACD') for way in (('_OUT', '_IN') if closed else ('_IN', '_OUT'))) if n in f), '')        # one stands in for the other
            if name and struct.unpack_from('<2H', f[name], 4) == (w, h):
                v = struct.unpack_from('<%dH' % (w * h), f[name], 8); rows = [[(n & 255, bool(n & 0x200), bool(n & 0x100)) if n & 255 else None for n in v[w * y:w * y + w]] for y in range(h)]
                shown = self.fine_picture(m, base, '_OUT.' in name)
                if shown in f and any(x for line in rows for x in line): out.append((self.squares(place, shown[:-4]), rows))
        return out

    def fine_picture(self, m, base, closed):
        name = BOOK['maps']['pictures'].get(str(m), base).upper(); f = self.tile_pack(self.tiles_of(m)); return next((n for n in (name + ('' if closed else '_IN') + '.GIM', name + '.GIM', base + '.GIM') if n in f), base + '.GIM')

    def map_image(self, m, closed=False):
        G = self.layer(m); to = Picture(32 * len(G[0]), 32 * len(G))
        for s, rows in self.map_layers(m, closed):
            cut = {}
            for y, line in enumerate(rows):
                for x, e in enumerate(line):
                    if e is None: continue
                    if e not in cut: cut[e] = square(s, *e)
                    lay(to, cut[e], 32 * x, 32 * y)
        return to


def square(s, n, mirrored, upside):
    """The 32 lines of square ``n`` of a picture, as bytes."""
    across = s.width // 32; p = s.part(n % across * 32, n // across * 32, 32, 32); rows = [bytes(r).ljust(128, b'\\0') for r in p.rows]; rows += [bytes(128)] * (32 - len(rows))
    if mirrored: rows = [b''.join(r[4 * i:4 * i + 4] for i in range(31, -1, -1)) for r in rows]
    return rows[::-1] if upside else rows


def lay(to, rows, x, y):
    for j, r in enumerate(rows):
        a = r[3::4]; at = to.rows[y + j]
        if min(a) == 255: at[4 * x:4 * x + 128] = r; continue
        if not any(a): continue
        for i, t in enumerate(a):
            q = 4 * (x + i)
            if t == 255 or t and not at[q + 3]: at[q:q + 4] = r[4 * i:4 * i + 4]
            elif t: at[q:q + 3] = bytes((r[4 * i + c] * t + at[q + c] * (255 - t)) // 255 for c in range(3))


KINDS = {'looks': 'look_images', 'members': 'member_images', 'weapons': 'weapon_images', 'monsters': 'monster_image', 'grounds': 'ground_image'}


def of_kind(g, kind):
    """(number, [Picture or None, …]) for all of a kind."""
    for i in g.looks() if kind == 'looks' else range(len(MEDIA['weapons'])) if kind == 'weapons' else range(MEDIA[kind]): got = getattr(g, KINDS[kind])(i); yield i, got if isinstance(got, list) else [got]


def art(files):
    """Names of the packs with a drawing or a scene of the story as large as the screen."""
    return sorted(n for n in files.rows if n.startswith(('GARELLY0', 'GARELLY1', 'GARELLY2', 'GARELLY3', 'GARELLY4', 'GARELLY5', 'GARELLY6', 'GARELLY7', 'SS')) and n.endswith('.PCK'))


def pictures_in(g, pack, inner=None):
    """[(name, Picture)] of every picture in a pack, also in packs and animations inside of it."""
    b = unpacked(inner) if inner is not None else g.files[pack]
    for n, at, here, _w in table_of(b):
        v = unpacked(b[at:at + here]); stem = n.rsplit('.', 1)[0]
        if n.endswith('.PCK'): yield from ((stem + '_' + m, p) for m, p in pictures_in(g, n, v))
        elif n.endswith('.GIM'): yield stem, gim(v)
        elif n.endswith('.ANA'): yield from ((stem + '_' + m, gim(x)) for m, x in animation(v))
        elif n.endswith(('.CTPK', '.BCTEX')) and v: yield stem, ctex(v, g.texture)


def checks(g, maps=True):
    out = []; full = lambda p: p is not None and any(any(r[3::4]) for r in p.rows)
    for kind in KINDS:
        got = [x for _i, x in of_kind(g, kind)]; out.append((kind + ' of which a picture shows something', sum(any(map(full, x)) for x in got), len(got)))
    if maps:
        good = 0
        for m in range(g.maps_count):
            found = g.map_layers(m); good += all(e is None or e[0] // (s.width // 32) * 32 < s.height for s, rows in found for line in rows for e in set(line))
        out.append(('maps whose squares lie in their pictures', good, g.maps_count))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('file'); p.add_argument('--program'); p.add_argument('--out', default='local/ff1psp'); p.add_argument('--check', action='store_true')
    p.add_argument('--maps', nargs='+', default=[]); p.add_argument('--kinds', nargs='+', choices=[*KINDS, 'art'], default=[]); p.add_argument('--pictures', nargs='+', metavar='PACK'); p.add_argument('--songs', action='store_true'); a = p.parse_args(); g = Media(a.file, a.program)
    def save(name, data):
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, name), 'wb') as f: f.write(data)
    if a.check:
        for what, x, y in checks(g): print('%-60s %d of %d' % (what, x, y))
    for m in a.maps: save('map%s.png' % m, g.map_image(int(m.rstrip('r')), m.endswith('r')).png())
    for kind in a.kinds:
        if kind == 'art':
            for n in art(g.files): save(n[:-4].lower() + '.png', next(pictures_in(g, n))[1].png())
            continue
        for i, got in of_kind(g, kind):
            for k, picture in enumerate(got):
                if picture is not None: save('%s%03d%s.png' % (kind, i, '_%02d' % k if len(got) > 1 else ''), picture.png())
    if a.pictures:
        for n, picture in pictures_in(g, a.pictures[0]):
            if len(a.pictures) == 1 or a.pictures[1].upper() in n: save(n.lower() + '.png', picture.png())
    if a.songs:
        import ctr_sound
        names = g.messages('fm_mplayer.pck')
        for k, (n, at) in enumerate(sorted(ctr_sound.songs(g.own.image).items())): print(n, names[k]); save(n + '.wav', ctr_sound.Sound(g.own.image.read(*at)).wav())


if __name__ == '__main__': main()
