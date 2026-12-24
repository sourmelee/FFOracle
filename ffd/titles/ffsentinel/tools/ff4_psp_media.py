#!/usr/bin/env python3
"""Final Fantasy IV: The Complete Collection (PSP): maps and pictures.

  python3 -B tools/ff4_psp_media.py DISC.chd --check                       # every picture and map
  python3 -B tools/ff4_psp_media.py DISC.chd --scenes [TEXT] --out DIR     # maps as drawn, such as baron_town
  python3 -B tools/ff4_psp_media.py DISC.chd --pictures TEXT --out DIR     # pictures of the files whose path holds TEXT, such as battle/00ta_mon
  python3 -B tools/ff4_psp_media.py DISC.chd --songs --out DIR             # recordings as they are (ATRAC3+)

`DISC` may also be a folder with PAC0.BIN and PAC1.BIN. Evidence: docs/games/ff4-psp.md. Files are only read; keep DIR out of Git. Standard library only.
"""
import argparse, os, re, struct, sys, zlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_psp

BITS = {1: 16, 2: 24, 3: 32, 4: 4, 5: 8}
#: tile sets of one letter that serve maps named after another kind of place
ALIASES = {'llusiontown': 'underground', 'underground': 'llusiontown', 'castle1': 'castle2', 'townroom_d': 'dtownroom'}


class Picture:
    """``dots``: a byte a dot into ``palette`` (r, g, b, a), or r, g, b, a themselves when there is none."""
    def __init__(self, w, h, dots, palette): self.w, self.h, self.dots, self.palette = w, h, dots, palette

    def rgba(self):
        if self.palette is None: return self.dots
        p = [bytes(c) for c in self.palette] + [bytes(4)] * (256 - len(self.palette)); return b''.join(map(p.__getitem__, self.dots))


def tim2(b):
    """TIM2 as this game stores it: dots in blocks of 16 bytes by 8 lines (a few line by line), colours of 32 bits after them."""
    b = ff4_psp.picture(b)
    if b[:4] != b'TIM2': b = ff4_psp.picture(ff4_psp.unpack(b)[0])                 # monsters in battle are packed as a file of their own
    if b[:4] != b'TIM2': raise ValueError('no TIM2')
    _all, colours, size, head, count, _f, sizes, kind, form, w, h = struct.unpack_from('<3I2H4B2H', b, 16); p = 16 + head; bits = BITS[form]; line = w * bits // 8
    d = b[p:p + size]; c = b[p + size:p + size + colours]
    if size != sum(line * h >> 2 * k for k in range(sizes)) or len(b) not in (p + size + colours, p + size + 4 * count) or count and kind & 63 != 3: raise ValueError('another form of TIM2')
    out = bytearray(line * h); q = 0                                              # smaller copies of the picture may follow
    plain = line < 16 or head >= 48 and not any(b[60:64])                         # the converter left its last setting empty for 15 pictures: these lie line by line
    if plain: out[:] = d[:line * h]; h, whole = 0, h
    elif line % 16: raise ValueError('line of %d bytes' % line)
    else: whole = h
    for y in range(0, h, 8):
        for x in range(0, line, 16):
            for k in range(8):
                if y + k < h: out[(y + k) * line + x:(y + k) * line + x + 16] = d[q:q + 16]
                q += 16
    if bits == 4: out = bytes(v for x in out for v in (x & 15, x >> 4))
    return Picture(w, whole, bytes(out), [tuple(c[4 * i:4 * i + 4]) for i in range(count)] if bits < 16 else None)


def png(w, h, rgba):
    part = lambda k, d: struct.pack('>I', len(d)) + k + d + struct.pack('>I', zlib.crc32(k + d))
    return b'\x89PNG\r\n\x1a\n' + part(b'IHDR', struct.pack('>2I5B', w, h, 8, 6, 0, 0, 0)) + part(b'IDAT', zlib.compress(b''.join(b'\0' + rgba[4 * w * y:4 * w * (y + 1)] for y in range(h)), 6)) + part(b'IEND', b'')


class Scenes:
    """The maps as this version draws them: files data/CN_PLACE.lzs with layouts (.cn2), sets of tiles and what a square does (_hit.cns)."""
    def __init__(self, archive): self.archive = archive; self._open = (None, None); self._sets = {}; self._tiles = {}

    def files(self): return [p[5:-4] for p in self.archive.files if re.match(r'data/(CN_|fld_map)', p) and not p.endswith('_char.lzs')]

    def inside(self, file):
        if self._open[0] != file: self._open = file, self.archive.inside('data/%s.lzs' % file); self._tiles = {}
        return self._open[1]

    def names(self, file): return [n[:-4] for n in self.inside(file) if n.lower().endswith('.cn2')]

    def layout(self, file, name):
        """(width, height, [two layers of tiles], [levels of squares])"""
        q = self.inside(file); b = next(v for n, v in q.items() if n.lower() == name.lower() + '.cn2'); w, h = struct.unpack_from('<2H', b); n = w * h; layers = 2 if len(b) >= 4 + 4 * n else 1
        rest = b[4 + 2 * n * layers:]; hit = q.get(name + '_hit.cns', b''); levels = [rest[i:i + n] for i in range(0, len(rest), n)] if len(rest) % n == 0 else []
        return w, h, [struct.unpack_from('<%dH' % n, b, 4 + 2 * n * k) for k in range(layers)], [hit[i:i + n] for i in range(0, len(hit) - n + 1, n)] or levels

    def sets(self, file):
        """{map: name of its set of tiles}. Maps are named after their set but for its last letter. Where several sets differ in the letter only, the numbers of the maps begin anew for each set, in the order of the sets (MEDIUM)."""
        if file in self._sets: return self._sets[file]
        q = self.inside(file); have = [re.sub(r'_base\.tm2$', '', n) for n in q if n.endswith('_base.tm2')]; kind = lambda s: re.sub(r'_[a-z]$', '', s).lower(); out, groups = {}, {}
        for m in self.names(file):
            stem = next((k for k in sorted({kind(s) for s in have}, key=len, reverse=True) if m.lower().startswith(k + '_')), None)
            if stem is None: stem = next((v for k, v in ALIASES.items() if m.lower().startswith(k + '_') and v in map(kind, have)), kind(have[0]) if have else None)
            groups.setdefault(stem, []).append(m)
        for stem, maps in groups.items():
            fit = [s for s in have if kind(s) == stem]; k, last = 0, -1
            for m in maps:
                number = int((re.findall(r'\d+', m) or ['0'])[-1])
                if number <= last and '_bg' not in m.lower(): k += 1
                last = number if '_bg' not in m.lower() else last; out[m] = fit[min(k, len(fit) - 1)] if fit else None
        self._sets[file] = out; return out

    def tile(self, file, group, t):
        """(16-byte rows are 128 long here) 32 rows of r, g, b, a, or None where the tile is empty; second value: whether every dot is solid."""
        key = group, t
        if key not in self._tiles:
            part = ('base', 'var', 'anm')[t >> 8] if t < 768 else None; sheet = 'sheet', group, part
            if sheet not in self._tiles:
                b = self.inside(file).get('%s_%s.tm2' % (group, part)); self._tiles[sheet] = tim2(b).rgba() if b and part else None
            s = self._tiles[sheet]; rows = None
            if s:
                x, y = (t & 15) * 128, (t >> 4 & 15) * 32; rows = [s[(y + k) * 2048 + x:(y + k) * 2048 + x + 128] for k in range(32)]
            solid = bool(rows) and all(min(r[3::4]) == 255 for r in rows); self._tiles[key] = (rows if rows and any(any(r[3::4]) for r in rows) else None, solid)
        return self._tiles[key]

    def draw(self, file, name):
        """(width, height, r g b a) with 32 dots a square; moving tiles in their first picture, no clouds and far backgrounds."""
        w, h, layers, _levels = self.layout(file, name); group = self.sets(file)[name]; W = 128 * w; out = bytearray(b'\0\0\0\xff' * (1024 * w * h))
        for k, layer in enumerate(layers):
            for i, t in enumerate(layer):
                if not t and k: continue
                rows, solid = self.tile(file, group, t)
                if rows is None: continue
                p = i // w * 32 * W + i % w * 128
                for r in rows:
                    if solid: out[p:p + 128] = r
                    else:
                        for x in range(0, 128, 4):
                            a = r[x + 3]
                            if a == 255: out[p + x:p + x + 4] = r[x:x + 4]
                            elif a: out[p + x:p + x + 3] = bytes((r[x + c] * a + out[p + x + c] * (255 - a)) // 255 for c in range(3))
                    p += W
        return 32 * w, 32 * h, bytes(out)


def pictures(archive, text=''):
    """(path, name, bytes) of every picture, also of those in files within files."""
    def walk(path, u):
        for n, _kind, at, size in ff4_psp.contents(u) or ():
            b = u[at:at + size]
            if n.lower().endswith(('.tm2', '.t2')): yield path, n, b
            elif n.endswith('.lzs'): yield path, n, b
    for path in archive.files:
        if path.endswith('.lzs') and text in path and 'message' not in path: yield from walk(path[5:-4], archive.file(path))


def checks(r):
    """{claim: (hits, of)}"""
    out = {}; good = of = 0
    for _p, _n, b in pictures(r):
        of += 1
        try: tim2(b); good += 1
        except ValueError: pass
    out['pictures read whole'] = (good, of); S = Scenes(r); n = known = empty = size = 0
    for f in S.files():
        for m in S.names(f):
            w, h, layers, levels = S.layout(f, m); n += 1; rest = [v for v in S.inside(f) if v.lower() == m.lower() + '.cn2'][0]; size += len(S.inside(f)[rest]) == 4 + w * h * (2 * len(layers) + (2 if len(S.inside(f)[rest]) == 4 + 6 * w * h else 0))
            known += S.sets(f)[m] is not None or f.startswith('fld_')
    out['layouts with the size they declare (one background, ship_j_base_bg, is longer)'] = (size, n - 1); out['layouts with a set of tiles'] = (known, n); return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true')
    A.add_argument('--scenes', nargs='?', const=''); A.add_argument('--pictures'); A.add_argument('--songs', action='store_true'); A.add_argument('--out'); a = A.parse_args(); r = ff4_psp.Archive(a.disc)
    if a.check:
        v = checks(r)
        for k, (n, of) in v.items(): print('%-4s %d of %d %s' % ('ok' if n == of else 'FAIL', n, of, k))
        return any(n != of for n, of in v.values())
    if not a.out: sys.exit('--out DIR is needed')
    def save(folder, name, data):
        os.makedirs(os.path.join(a.out, folder), exist_ok=True)
        with open(os.path.join(a.out, folder, name), 'wb') as f: f.write(data)
    if a.scenes is not None:
        S = Scenes(r)
        for f in S.files():
            if a.scenes in f and f.startswith('CN_'):
                for m in S.names(f): save('scenes/' + f, m + '.png', png(*S.draw(f, m)))
    if a.pictures is not None:
        for path, n, b in pictures(r, a.pictures): p = tim2(b); save('pictures/' + path, re.sub(r'\.\w+$', '', n.replace('/', '_')) + '.png', png(p.w, p.h, p.rgba()))
    if a.songs: [save(os.path.dirname(p), os.path.basename(p), r.raw(p)) for p in r.files if p.endswith('.at3')]
    return 0


if __name__ == '__main__': sys.exit(main())
