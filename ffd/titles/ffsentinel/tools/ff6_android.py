#!/usr/bin/env python3
"""Final Fantasy VI for Android (package 21701): the .obb and libFF6.so through the readers of the Advance edition.

  python3 -B tools/ff6_android.py OBB LIB --check
  python3 -B tools/ff6_android.py OBB LIB --files [TEXT]                 names of the files, found again from their hashes
  python3 -B tools/ff6_android.py OBB LIB --map 20 --out DIR             one map as PNG, at twice the size of the Advance
  python3 -B tools/ff6_android.py OBB LIB --file NAME --out DIR          one file: pictures as PNG, sounds as WAV or OGG, models as OBJ
  python3 -B tools/ff6_android.py OBB LIB --names maps [--language 0]
  python3 -B tools/ff6_android.py OBB LIB --patches                      what the program changes in its ROM at the start
  python3 -B tools/ff6_android.py OBB LIB --all --out DIR
"""
import argparse, gzip, itertools, os, re, struct, sys, zipfile, zlib, threading
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff5_snes_media import png
from ff6_gba import Advance, AdvanceScript
from ff6_obb import decode, index
from ff6_rom import data
from flb import Film, image as film_image
from thumb import Machine

LANGUAGES = 13
# Names of files are not stored in the archive. The library holds most of them as they are, and these patterns; the rest follows the rules below them.
NUMBERS = {'%02d': 100, '%03d': 576, '%02x': 256, '%03x': 0x240, '%d': 3, '%s': 0}
WORDS = {'Flb/Effect/': (('magic', 'weapon', 'attack2', 'summon', 'def'), ('obj', 'bg1', 'bg3')), 'Graphic/': (('a', 'b'),)}
PATTERNS = ('Graphic/Event/Smoke.png', 'Graphic/Ending/Demo_Ending_White_BG.png', 'Graphic/Opening/op_snow_field.png', 'Graphic/Opening/Demo_Opning_Snow_00.png', 'sound/s%03d.akb', 'battle/bg/Land%03d.tga.gz', 'battle/bg/Land%03da.tga.gz', 'field/bg/map3bg%02d.bmp.gz', 'Graphic/Ui/EventAlbum/SS_%02d.png') + tuple('world/ground/world%s_ground%%02d%%02d.%s' % (w, e) for w in ('00', '01', '10', '11') for e in ('png', 'pvr')) + tuple(
    'world/ground/world%s_water.%s' % (w, e) for w in ('00', '10') for e in ('pvr', 'pkm')) + tuple('snake/ground/snake_ground%s%%d.%s' % (k, e) for k in range(8) for e in ('png', 'pvr.gz')) + tuple('Sky/sky%d.%s.gz' % (k, e) for k in range(4) for e in ('pvr', 'pkm'))
FOLDERS = ('world/ground/', 'world/buildings/', 'Sky/', 'battle/bg/', 'Graphic/Event/', 'Graphic/Opening/', 'Graphic/Ending/', 'Graphic/Ui/iPhone5/', 'field/bg/', 'character/', 'battle/effect/', 'Graphic/Ui/Other/')


def name_hash(name):
    """The number under which the archive lists a file name (Yat::Xbb::Impl::Hash, with the seed 0 of this file)."""
    v = q = 0
    for c in name.encode():
        q += c; k = q & 31; v += (c << k | c >> 32 - k) & 0xFFFFFFFF
    return v & 0xFFFFFFFF


class Obb:
    """The archive: files by name. Names are not stored, only their hashes."""
    def __init__(self, path):
        self.f = open(path, 'rb'); self.lock = threading.Lock(); self.e = index(self.f); self.of = {e[3]: i for i, e in enumerate(self.e)}

    def raw(self, i):
        with self.lock: self.f.seek(self.e[i][0]); b = self.f.read(self.e[i][1])
        return decode(b)

    def number(self, name): return self.of.get(name_hash(name))

    def has(self, name): return self.number(name) is not None

    def read(self, name):
        i = name if isinstance(name, int) else self.number(name)
        if i is None: raise KeyError(name)
        b = self.raw(i); return gzip.decompress(b) if b[:3] == b'\x1f\x8b\x08' else b

    def names(self, library):
        """{file name: number}, by trying every name and pattern the library holds (bytes)."""
        texts = {t.decode() for t in re.findall(rb'[ -~]{5,100}', library)}; out = {}
        def test(name):
            i = self.number(name)
            if i is not None: out[name] = i
        for t in texts:
            if re.search(r'\.(png|bmp|tga|flb|akb|pvr|pkm|tmb|bin)(\.gz)?$', t) and '%' not in t:
                for f in ('',) if '/' in t else FOLDERS: test(f + t); test(f + t + '.gz')
        for t in {t for t in texts if '%' in t and re.match(r'(Flb|Graphic|battle|character|ending|field)/[^ ]+$', t)} | set(PATTERNS):
            parts = re.split('(%0?[0-9]?[dxs])', t); words = list(next((w for f, w in WORDS.items() if t.startswith(f)), ())); choice = []
            for q in parts:
                if not q.startswith('%'): choice.append((q,))
                elif q == '%s': choice.append(words.pop(0) if words else ('',))
                else: choice.append([q % k for k in range(8 if 'snake' in t else 16 if 'world' in t else NUMBERS.get(q, 100))])
            for c in itertools.product(*choice): test(''.join(c))
        of = {}                                                              # two names can have one hash: the archive is sorted by name
        for v, i in out.items(): of.setdefault(i, []).append(v)
        for i, L in of.items():
            if len(L) > 1:
                near = lambda step: next((of[k][0].lower() for k in range(i + step, i + 40 * step, step) if len(of.get(k, ())) == 1), None); a, z = near(-1), near(1); fit = [v for v in L if (a is None or a < v.lower()) and (z is None or v.lower() < z)]
                for v in L:
                    if v != (fit or L)[0]: del out[v]
        return out


def library_bytes(path):
    """libFF6.so itself, or the 32-bit one out of an .apk."""
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z: return z.read(next(n for n in sorted(z.namelist()) if n.endswith('/libFF6.so') and 'arm' in n and '64' not in n))
    with open(path, 'rb') as f: return f.read()


class Library:
    """libFF6.so (32-bit ARM ELF): the places of its named data."""
    def __init__(self, path):
        self.b = b = library_bytes(path)
        if b[:5] != b'\x7fELF\x01': raise ValueError('not a 32-bit ELF file')
        o, = struct.unpack_from('<I', b, 32); size, n = struct.unpack_from('<2H', b, 46); self.sections = [struct.unpack_from('<10I', b, o + size * i) for i in range(n)]; self.symbols = {}
        for s in self.sections:
            if s[1] == 11:                                                   # .dynsym
                names = self.sections[s[6]][4]
                for p in range(s[4], s[4] + s[5], 16):
                    q, v, z = struct.unpack_from('<3I', b, p); q += names; self.symbols[b[q:b.index(0, q)].decode()] = v, z

    def offset(self, v): return next(v - s[3] + s[4] for s in self.sections if s[1] != 8 and s[2] & 2 and s[3] <= v < s[3] + s[5])

    def data(self, name): v, z = self.symbols[name]; p = self.offset(v); return self.b[p:p + z]


class Messages:
    """"TXET": 13 places for languages (12 used, the third is empty), 8,838 texts. A text is UTF-8; a zero byte says that the next character is a command, 0x235 the last one."""
    def __init__(self, b):
        if b[4:8] != b'TXET': raise ValueError('no TXET block')
        self.b = b; self.languages, self.count, size, n = struct.unpack_from('<4I', b, 8); self.groups = struct.unpack_from('<%dI' % n, b, 24); k = self.languages * self.count
        self.at = struct.unpack_from('<%dI' % k, b, 24 + 4 * n) + (size,); self.start = 24 + 4 * n + 4 * k

    def raw(self, i, language): k = i * self.languages + language; return self.b[self.at[k]:self.at[k + 1]].decode('utf-8')


class AndroidScript(AdvanceScript):
    """Every map has a name here."""
    def place(self, m): return self.rom.names('maps')[m]


class Android(Advance):
    DIALOGUES = 3277

    def __init__(self, obb, lib, language=1):
        self.obb = Obb(obb); self.lib = Library(lib); self.language = language; d = dict(data('data/ff6_gba.json')); own = data('data/ff6_android.json')
        for k in ('at', 'places', 'tables'): d[k] = {**d[k], **own[k]}
        d.update({k: own[k] for k in ('names', 'lists', 'languages', 'events')}); rom = self.obb.read('misc/rom.bin.gz')
        if rom[0xAC:0xB0] != b'BZ6J': raise ValueError('not the ROM of Final Fantasy VI for Android')
        self.original = rom; self.load(self.repaired(rom), d); self.messages = Messages(self.lib.data('_binary_sp_all_mes_msg_bin'))

    REPAIRS = 'EventScriptOriginalBugFix', 'BattleMonsterSceneFix'

    def repaired(self, rom):
        """The ROM as the program uses it: at the start two routines correct event scripts, people, a chest, text places and formations. They are run here (thumb.py)."""
        m = Machine(data=self.lib.b); p = m.symbols['AgbRom'][0]; m.m[p:p + len(rom)] = rom
        for f in self.REPAIRS: m.run(f)
        return bytes(m.m[p:p + len(rom)])

    def repairs(self):
        """[(first, last + 1)] of the changed bytes, joined over gaps of up to three equal ones."""
        out = []; new, old = self.rom, self.original
        for k in range(0, len(old), 4096):
            if new[k:k + 4096] != old[k:k + 4096]:
                for i in range(k, min(k + 4096, len(old))):
                    if new[i] != old[i]:
                        if out and i - out[-1][1] < 4: out[-1][1] = i + 1
                        else: out.append([i, i + 1])
        return [tuple(q) for q in out]

    @property
    def files(self):
        if not hasattr(self, '_files'): self._files = self.obb.names(self.lib.b)
        return self._files

    # -- text -------------------------------------------------------------------------------------
    def said(self, i, language=None):
        t = self.messages.raw(i, self.language if language is None else language); out = []; k = 0
        while k < len(t):
            if t[k] != '\0' or k + 1 == len(t): out.append(t[k]); k += 1; continue
            out.append(self.sign(ord(t[k + 1]))); k += 2
        return ''.join(out).replace('\r', '')

    CHARACTERS = 'Terra Locke Cyan Shadow Edgar Sabin Celes Strago Relm Setzer Mog Gau Gogo Umaro'.split()

    def sign(self, c):
        if 0xD9 <= c <= 0xE6: return '<%s>' % self.CHARACTERS[c - 0xD9]
        return {0xEA: '<13>', 0xEB: '<15>', 0x205: '\u2018', 0x206: '\u201c', 0x207: '\u266a'}.get(c, '')

    def _range(self, table): return [first + i for first, n in self.d['names'].get(table) or self.d['lists'][table] for i in range(n)]

    def names(self, kind):
        if not hasattr(self, '_names'): self._names = {}
        if kind not in self._names: self._names[kind] = [' '.join(self.said(i).split()) for i in self._range(kind)]
        return self._names[kind]

    def text(self, kind, i): q = self._range(kind); return self.said(q[i]) if i < len(q) else ''

    def dialogue(self, i): return self.said(i)

    # -- maps -------------------------------------------------------------------------------------
    def map_file(self, m):
        """field/map/mapNNN.bin: palette (256 x B, G, R, 0), 1,024 characters of 16 x 16 dots (512 x 512, bottom row first), 16 palettes (one for each
        palette number of a tileset entry); then, except in ten small files, for layers 1 and 2 a map of replaced tiles (0 = none), their palette and
        two sheets of 256 tiles of 32 x 32 dots (bottom row first)."""
        n = 'field/map/map%03d.bin.gz' % m
        if not self.obb.has(n): return None
        d = self.obb.read(n); p = 0x400; colour = lambda at: [(d[k + 2], d[k + 1], d[k]) for k in range(at, at + 0x400, 4)]; sheet = lambda at: [d[at + 512 * y:at + 512 * y + 512] for y in range(511, -1, -1)]
        out = {'palette': colour(0), 'characters': sheet(p), 'palettes': [colour(p + 0x40000 + 0x400 * k) for k in range(16)], 'size': len(d)}; p += 0x44000
        if p == len(d): return out
        s = [w * h for w, h in self.map_info(m)['sizes'][:2]]; out['replaced'] = d[p:p + s[0]], d[p + s[0]:p + sum(s)]; p += sum(s); out['new palette'] = colour(p); p += 0x400
        out['new tiles'] = sheet(p), sheet(p + 0x40000); out['end'] = p + 0x80000; return out

    BACKGROUNDS = {0x62: '00', 0xC8: '03', 0x11A: '04', 0x102: '05', 0x128: '06'}      # layer-3 tilemap -> field/bg/map3bgNN (trans_map_cgx)

    def map_pictures(self, m):
        """Whole layers painted anew: {layer: picture}. field/screen/mapscreenNNN_1 and _2 (two maps: _1_0 and _1_1, left and right half), layer 3 from field/bg."""
        out = {}; n = self.BACKGROUNDS.get(self.map_info(m)['tilemaps'][2])
        for l in (0, 1):
            p = [self.picture('field/screen/mapscreen%03d_%d%s.bmp.gz' % (m, l + 1, t)) for t in ('', '_0', '_1')]
            if p[0]: out[l] = p[0]
            elif p[1] and p[2]: out[l] = p[1][0] + p[2][0], p[1][1], [x + y for x, y in zip(p[1][2], p[2][2])], p[1][3]
        if n: out[2] = self.picture('field/bg/map3bg%s.bmp.gz' % n)
        return out

    def map_image(self, m, layers=7, frame=0):
        """As the program draws it: the ROM's tilemaps with characters twice as large; animated characters from their own picture (field/anime), whole tiles
        replaced where the file says so, whole layers where a picture exists. Priorities stay those of the tilesets."""
        f = self.map_file(m)
        if f is None: return super().map_image(m, layers)
        i = self.map_info(m); P3 = self.map_tiles(i)[2]; clear = bytes(c if c & 15 else 0 for c in range(256)); C = f['characters']; palettes = [f['palette'], f.get('new palette')]; whole = self.map_pictures(m)
        def number(p):
            if p not in palettes: palettes.append(p)
            return palettes.index(p)
        which = [number(p) for p in f['palettes']]                           # palette number of a tileset entry -> palette in use
        def moving(name):                                                    # rows, palette in use, transparent colours
            q = self.picture(name)
            return q and (q[2], number(q[3]), bytes(0 if q[3][c] == (255, 0, 255) else c for c in range(256)))
        moves = moving('field/anime/mapanm%02x.bmp.gz' % i['tile_animation']) if i['tile_animation'] != 7 else None; moves3 = moving('field/anime/map3anm%02x.bmp.gz' % (i['bg3_animation'] - 1)) if i['bg3_animation'] else None
        whole = {l: (w, h, rows, number(p), bytes(0 if p[c] == (255, 0, 255) or not c else c for c in range(256))) for l, (w, h, rows, p) in whole.items()}
        maths, main, sub = self.cut(self.at(0xFE00) + 3 * i['maths'], 3); main |= 1; w, h = i['sizes'][0]; W, H = 32 * w, 32 * h; planes = {}; rates = self.cut(self.at(0xFE44) + 8 * i['scroll'], 4)
        for l in range(3):
            n = i['tilemaps'][l]
            if not n or not (main | sub) >> l & 1 or not layers >> l & 1: continue
            M = self.layer(n); lw, lh = i['sizes'][l]; ts = None if l == 2 else self.tileset(i['tilesets'][l]); cache = {}; new = f['replaced'][l] if l < 2 and 'replaced' in f else b''; image = whole.get(l)
            ox, oy = i['offsets'][l] if l == 0 or rates[2 * l - 2] == 16 else (0, 0)
            for y in range(h):
                for x in range(w):
                    tx, ty = (x + ox) % lw, (y + oy) % lh; at = ty * lw + tx; t = M[at] if at < len(M) else 0; r = new[at] if at < len(new) else 0; key4 = (t, r, tx, ty) if image else (t, r)
                    if key4 not in cache:
                        cache[key4] = q4 = []
                        for q in range(4):
                            if l == 2: v = t >> 6; e = 0x300 + ((t & 63) * 4 + (q ^ v)) | (P3[t & 63] & 0x1C) << 8 | i['bg3_priority'] << 13 | v << 14
                            else: e = ts[t][q]
                            c = e & 0x3FF; dx, dy = (q & 1) * 16, (q >> 1) * 16
                            if image: a, b = tx * 32 + dx, ty * 32 + dy; g = [s[a:a + 16].translate(image[4]).ljust(16, b'\0') for s in image[2][b:b + 16]]; k = image[3]
                            elif r: a, b = (r & 15) * 32 + dx, (r >> 4) * 32 + dy; g = [s[a:a + 16].translate(clear) for s in f['new tiles'][l][b:b + 16]]; k = 1
                            else:
                                pic, a, b = None, (c & 31) * 16, (c >> 5) * 16
                                if 0x280 <= c < 0x2C0 and moves: pic = moves; b += 32 * (frame & 3) - 320
                                elif 0x300 <= c < 0x340 and moves3 and frame: pic = moves3; b += 32 * (frame & 7) - 384
                                g = [s[a:a + 16].translate(pic[2]).translate(clear) for s in pic[0][b:b + 16]] if pic else [s[a:a + 16].translate(clear) for s in C[b:b + 16]]; k = pic[1] if pic else which[e >> 10 & 7]
                                if e & 0x8000: g = g[::-1]
                                if e & 0x4000: g = [s[::-1] for s in g]
                            if any(map(any, g)): q4.append((dx, dy, (l, e >> 13 & 1, k), g))
                    for dx, dy, key, g in cache[key4]:
                        if key not in planes: planes[key] = [bytearray(W) for _ in range(H)]
                        c = planes[key]; px = 32 * x + dx; py = 32 * y + dy
                        for k, s in enumerate(g): c[py + k][px:px + 16] = s
        return W, H, blend(planes, W, H, palettes, maths, main, sub)

    # -- pictures ---------------------------------------------------------------------------------
    def picture(self, name):
        """(width, height, rows, palette) of a .bmp or .tga file; without palette the rows are RGBA. None = no such file."""
        i = self.obb.number(name)
        return None if i is None else picture(self.obb.read(i))


ETC = (2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183)


def pkm(d):
    """PKM 10, ETC1: (width, height, RGB rows). Blocks of 4 x 4 dots in two halves, each with a colour and one of eight tables of brightness."""
    if d[:6] != b'PKM 10': raise ValueError('not a PKM file')
    W, H, w, h = struct.unpack_from('>4H', d, 8); out = [bytearray(3 * W) for _ in range(H)]; p = 16
    for by in range(0, H, 4):
        for bx in range(0, W, 4):
            a, bits = struct.unpack_from('>2I', d, p); p += 8; two = []
            if a & 2: base = [a >> k & 31 for k in (27, 19, 11)]; other = [c + (v - 8 if v > 3 else v) for c, v in zip(base, (a >> k & 7 for k in (24, 16, 8)))]; two = [[c << 3 | c >> 2 for c in base], [c << 3 | c >> 2 for c in other]]
            else: two = [[(a >> k & 15) * 17 for k in (28, 20, 12)], [(a >> k & 15) * 17 for k in (24, 16, 8)]]
            tables = ETC[a >> 5 & 7], ETC[a >> 2 & 7]
            for i in range(16):
                x, y = i >> 2, i & 3; half = (y if a & 1 else x) > 1; v = tables[half][bits >> i & 1] * (-1 if bits >> 16 + i & 1 else 1)
                out[by + y][3 * (bx + x):3 * (bx + x) + 3] = bytes(max(0, min(255, c + v)) for c in two[half])
    return w, h, [bytes(r[:3 * w]) for r in out[:h]]


def sound(d):
    """AKB version 2: u8 kind at 12 (2 = MS-ADPCM, 5 = Ogg Vorbis), channels, u16 rate, u32 samples, loop start, loop end, u32 length of the extra block at 0xC0 -> dict."""
    if d[:4] != b'AKB ': raise ValueError('not an AKB file')
    kind, channels, rate, samples, first, last, extra = struct.unpack_from('<2BH4I', d, 12); out = {'kind': kind, 'channels': channels, 'rate': rate, 'samples': samples, 'loop': (first, last), 'volume': struct.unpack_from('<f', d, 32)[0], 'data': d[0xC0 + extra:]}
    if kind == 2: out['block'], out['samples'], a, b = struct.unpack_from('<H3I', d, 0xC2); out['loop'] = a, b
    return out


COEFFICIENTS = (256, 0), (512, -256), (0, 0), (192, 64), (240, 0), (460, -208), (392, -232)
STEPS = 230, 230, 230, 230, 307, 409, 512, 614, 768, 614, 512, 409, 307, 230, 230, 230


def adpcm(s):
    """Microsoft ADPCM -> 16-bit samples, channels mixed as in a WAV file."""
    d, c, z = s['data'], s['channels'], s['block']; out = bytearray()
    for at in range(0, len(d) - z + 1, z):
        kinds = d[at:at + c]; delta = list(struct.unpack_from('<%dh' % c, d, at + c)); s1 = list(struct.unpack_from('<%dh' % c, d, at + 3 * c)); s2 = list(struct.unpack_from('<%dh' % c, d, at + 5 * c)); part = s2 + s1; k = 0; co = [COEFFICIENTS[q] for q in kinds]
        for b in d[at + 7 * c:at + z]:
            for n in (b >> 4, b & 15):
                v = max(-32768, min(32767, (s1[k] * co[k][0] + s2[k] * co[k][1] >> 8) + (n - 16 if n > 7 else n) * delta[k])); s2[k] = s1[k]; s1[k] = v; part.append(v); delta[k] = max(16, STEPS[n] * delta[k] >> 8); k = (k + 1) % c
        out += struct.pack('<%dh' % len(part), *part)
    return bytes(out[:2 * c * s['samples']])


def wav(samples, channels, rate): return b'RIFF' + struct.pack('<I', 36 + len(samples)) + b'WAVEfmt ' + struct.pack('<I2H2I2H', 16, 1, channels, rate, rate * channels * 2, channels * 2, 16) + b'data' + struct.pack('<I', len(samples)) + samples


def model(d):
    """TMB, the buildings of the world map: one mesh as a strip of triangles. ({texture names}, [(x, y, z)], [(u, v)], [three corners])"""
    if d[:4] != b'TMB ': raise ValueError('not a TMB file')
    h = struct.unpack_from('<20I', d, 12); part = lambda k: (16 * h[2 * k], h[2 * k + 1]); at, n = part(0); names = [d[at + 64 * i:at + 64 * i + 64].split(b'\0')[0].decode() for i in range(n)]; at, n = part(6); n >>= 4
    points = [struct.unpack_from('<3f', d, at + 16 * i) for i in range(n)]; at = part(7)[0]; skip = d[at:at + n]; at = part(9)[0]; uv = [struct.unpack_from('<2f', d, at + 8 * i) for i in range(n)]
    return names, points, uv, [(i - 2, i - 1, i) if i & 1 else (i - 1, i - 2, i) for i in range(2, n) if not skip[i]]


def obj(d):
    names, points, uv, faces = model(d); return ('# texture %s\n' % ' '.join(names) + ''.join('v %g %g %g\n' % p for p in points) + ''.join('vt %g %g\n' % (u, 1 - v) for u, v in uv) + ''.join('f %s\n' % ' '.join('%d/%d' % (i + 1, i + 1) for i in f) for f in faces)).encode()


def export_file(name, d, folder):
    """One file in a form that other programs open; returns the path."""
    base = os.path.join(folder, *name.split('/')); os.makedirs(os.path.dirname(base), exist_ok=True); base = re.sub(r'\.gz$', '', base); stem, kind = os.path.splitext(base)
    if kind in ('.bmp', '.tga'):
        w, h, rows, p = picture(d); path = stem + '.png'
        if p: png(path, w, h, rows, p, 256)
        else: png_rgba(path, w, h, rows)
        return path
    if kind == '.akb':
        s = sound(d); path, d = (stem + '.ogg', s['data']) if s['kind'] == 5 else (stem + '.wav', wav(adpcm(s), s['channels'], s['rate']))
    elif kind == '.pkm': w, h, rows = pkm(d); path = stem + '_pkm.png'; png(path, w, h, rows); return path
    elif kind == '.tmb': path, d = stem + '.obj', obj(d)
    elif kind == '.flb':
        f = Film(d)
        for i in f.images: png_rgba('%s_image%03d.png' % (stem, i), *film_image(f, i))
        return stem
    else: path = base
    with open(path, 'wb') as f: f.write(d)
    return path


def png_rgba(path, w, h, rows):
    chunk = lambda t, d: struct.pack('>I', len(d)) + t + d + struct.pack('>I', zlib.crc32(t + d))
    with open(path, 'wb') as f: f.write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>2I5B', w, h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(b''.join(b'\0' + bytes(r) for r in rows), 6)) + chunk(b'IEND', b''))


def picture(d):
    """BMP with 4 or 8 bit, TGA type 1 (palette) and 2 (24 or 32 bit), uncompressed: rows from the top."""
    if d[:2] == b'BM':
        at, size, w, h, _, bits = struct.unpack_from('<2I2i2H', d, 10); n = struct.unpack_from('<I', d, 46)[0] or 256
        if bits not in (4, 8): raise ValueError('BMP with %d bit' % bits)
        p = [(d[k + 2], d[k + 1], d[k]) for k in range(14 + size, min(14 + size + 4 * n, at), 4)]; n = len(p); z = (w * bits + 31 >> 5) * 4; rows = [d[at + z * y:at + z * y + z] for y in range(abs(h))]
        if bits == 4: rows = [bytes(c for q in r for c in (q >> 4, q & 15)) for r in rows]
        rows = [r[:w] for r in rows]
        return w, abs(h), rows if h < 0 else rows[::-1], p + [(0, 0, 0)] * (256 - n)
    skip, kind, first, n, depth, w, h, bits, how = struct.unpack_from('<BxB2HB4x2H2B', d, 0); at = 18 + skip; z = depth + 7 >> 3; flip = not how & 32
    if kind == 1: p = [(d[k + 2], d[k + 1], d[k]) for k in range(at, at + z * n, z)]; at += z * n; rows = [d[at + w * y:at + w * y + w] for y in range(h)]; p = [(0, 0, 0)] * first + p; return w, h, rows[::-1] if flip else rows, p + [(0, 0, 0)] * (256 - len(p))
    if kind != 2: raise ValueError('TGA type %d' % kind)
    z = bits >> 3; rows = []
    for y in range(h):
        q = d[at + z * w * y:at + z * w * (y + 1)]; r = bytearray(b'\xff' * (4 * w)); r[0::4], r[1::4], r[2::4] = q[2::z], q[1::z], q[0::z]
        if z == 4: r[3::4] = q[3::4]
        rows.append(bytes(r))
    return w, h, rows[::-1] if flip else rows, None


def blend(planes, W, H, palettes, maths, main, sub):
    """ff6_snes_media.mix for planes that carry the number of their palette."""
    order = ((2, 1), (0, 1), (1, 1), (0, 0), (1, 0), (2, 0)); solid = bytes([0]) + b'\xff' * 255; out = []; seen = {}; ones = int.from_bytes(b'\1' * W, 'big'); back = palettes[0][0]
    L = [(l, k, 4 * k + l + 1, planes[l, p, k]) for l, p in order for k in range(len(palettes)) if (l, p, k) in planes]
    def screen(mask, y):
        col = lay = done = 0
        for l, _k, code, rows in L:
            if mask >> l & 1:
                r = rows[y]; o = int.from_bytes(r.translate(solid), 'big') & ~done; col |= int.from_bytes(r, 'big') & o; lay |= ones * code & o; done |= o
        return col.to_bytes(W, 'big'), lay.to_bytes(W, 'big')
    for y in range(H):
        a, la = screen(main, y); s, ls = screen(sub, y) if maths & 63 else (a, bytes(W)); row = bytearray()
        for key in zip(a, la, s, ls):
            q = seen.get(key)
            if q is None:
                c, l, d, k = key; q = palettes[l - 1 >> 2][c] if l else back
                if k and maths >> ((l - 1 & 3) if l else 5) & 1:
                    q = [x - z if maths & 0x80 else x + z for x, z in zip(q, palettes[k - 1 >> 2][d])]; q = [max(0, min(255, x // 2 if maths & 0x40 else x)) for x in q]
                q = seen[key] = bytes(q)
            row += q
        out.append(row)
    return out


def checks(r):
    """[(claim, hits, of)]"""
    b, o, M = r.b, r.obb, r.messages; out = []; add = lambda *a: out.append(a); F = r.files
    add('entries of the archive that start where one before ends', sum(o.e[i][0] >= o.e[i - 1][0] for i in range(1, len(o.e))), len(o.e) - 1)
    add('files named (the others: 215 saves and 37 without a name)', len(F), len(o.e))
    text = [t for t in (M.raw(i, l) for i in range(M.count) for l in range(M.languages)) if t]; add('texts that end with the end sign (14 are empty)', sum(t.endswith('\0\u0235') for t in text), len(text))
    n = m = 0
    for i in range(r.MAPS):
        f = r.map_file(i)
        if f: n += 1; m += f.get('end', f['size']) == f['size']
    add('map files read to their last byte', m, n)
    films = [v for v in F if v.endswith('.flb.gz')]; n = 0
    for v in films: f = Film(o.read(v)); n += all(len(q.steps) - 1 == q.frames for q in [f.main] + list(f.sprites.values()))
    add('FLB films whose time lines show the declared frames', n, len(films)); n = m = 0
    for v in F:
        if v.endswith('.akb'): s = sound(o.read(v)); n += 1; m += s['data'][:4] == b'OggS' if s['kind'] == 5 else len(s['data']) == s['block'] * -(-s['samples'] // ((s['block'] // s['channels'] - 7) * 2 + 2))
    add('sounds whose data have the declared length or an Ogg head', m, n); T = [v for v in F if '.tmb' in v]; add('models with a texture place for every corner', sum(len(p) == len(u) for _, p, u, _ in (model(o.read(v)) for v in T)), len(T))
    s = AndroidScript(r); seen, bad = s.walk(); e = len(s.entries()); add('event scripts without an unknown command, repairs included', e - len(bad), e); add('bytes the repairs change', sum(r.rom[i] != r.original[i] for p, e in r.repairs() for i in range(p, e)), 770)
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('obb'); A.add_argument('lib'); A.add_argument('--language', type=int, default=1); A.add_argument('--out')
    for q in ('--check', '--all', '--patches'): A.add_argument(q, action='store_true')
    A.add_argument('--files', nargs='?', const=''); A.add_argument('--file'); A.add_argument('--names'); A.add_argument('--map', type=int); a = A.parse_args(); r = Android(a.obb, a.lib, a.language)
    if a.names:
        for i, n in enumerate(r.names(a.names)): print(i, n)
    if a.files is not None:
        for v, i in sorted(r.files.items()):
            if a.files in v: print('%5d %s' % (i, v))
    if a.patches:
        for p, e in r.repairs(): print('%06X  %3d bytes' % (p, e - p))
    if a.check:
        for name, n, of in checks(r): print('%-82s %d of %d' % (name, n, of))
    if (a.file or a.map is not None or a.all) and not a.out: sys.exit('--out DIR is needed')
    if a.file: print(export_file(a.file, r.obb.read(a.file), a.out))
    for m in range(r.MAPS) if a.all else () if a.map is None else (a.map,): os.makedirs(os.path.join(a.out, 'maps'), exist_ok=True); w, h, rows = r.map_image(m); png(os.path.join(a.out, 'maps', '%03d.png' % m), w, h, rows)
    if a.all:
        for v, i in sorted(r.files.items()):
            if not v.startswith('field/map/') and not v.endswith(('.pvr', '.pvr.gz')): export_file(v, r.obb.read(i), a.out)
    return 0


if __name__ == '__main__': sys.exit(main())
