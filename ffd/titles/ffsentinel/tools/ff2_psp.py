"""Final Fantasy II, 20th Anniversary Edition: the PSP disc (Europe) and the old Android version 6.2.

    python3 tools/ff2_psp.py DISC.chd --files [PART] | --cat NAME OUT      the archive, a file of it unpacked
    python3 tools/ff2_psp.py DISC.chd --program APP.apk --check            what the page claims, counted
    python3 tools/ff2_psp.py CACHE.zip --program APP.apk --map 1 | --script 543 | --texts 700 720 | --shops
    python3 tools/ff2_psp.py CACHE.zip --program APP.apk --table monsters --rows 0 3 | --against DAWN.gba

The disc keeps texts, scripts, maps and pictures in the open and its tables in an encrypted program; the Android version has the same files in its
expansion file (.obb, or the .zip that holds it) and its program, in the clear, in the app (.apk). ``--program`` names the app. Places are in data/ff2_psp.json;
what is not said there is as in *Dawn of Souls* (tools/ff2_gba.py). Read-only; standard library only."""
import argparse, collections, json, os, re, struct, sys, threading, zipfile, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import chd, ff2_gba, ff2_psx
from ff2_wsc import SIZES

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff2_psp.json'), encoding='utf-8') as f: BOOK = json.load(f)
LETTERS = {'psp': {**{k: v for k, v in ff2_gba.LETTERS.items() if k < 0x80}, **{int(k, 16): v for k, v in BOOK['texts']['letters'].items()}}, 'android': {**{k: v for k, v in ff2_gba.LETTERS.items() if k < 16}, **{int(k, 16): v for k, v in BOOK['texts']['letters_android'].items()}}}
CODES = {int(k, 16): v for k, v in BOOK['texts']['codes'].items()}
LANGUAGES = {'en': ('US', 0), 'kana': ('JPK', 1), 'ja': ('JPH', 2), 'zh-Hans': ('CNS', 3), 'zh-Hant': ('CNT', 4), 'fr': ('FR', 5)}
number_ranges = lambda text: [n for part in text.split() for a, _, b in [part.partition('-')] for n in range(int(a), int(b or a) + 1)]


# ------------------------------------------------------------------ packing and the two archives
def sszl(b):
    """A file of the archive; SSZL is LZSS with a window of 4,096 bytes that begins at FEE."""
    if b[:4] != b'SSZL': return b
    _, packed, whole = struct.unpack_from('<3I', b, 4); out = bytearray(); i, end, flags = 16, 16 + packed, 0
    while i < end and len(out) < whole:
        flags >>= 1
        if not flags & 0x100: flags = b[i] | 0xFF00; i += 1
        if flags & 1: out.append(b[i]); i += 1; continue
        back = (len(out) + 0xFEE - (b[i] | (b[i + 1] & 0xF0) << 4) & 0xFFF) or 4096; n = (b[i + 1] & 15) + 3; i += 2
        if back <= len(out) and back >= n: p = len(out) - back; out += out[p:p + n]
        else:
            for _ in range(n): out.append(out[-back] if back <= len(out) else 0)
    if len(out) < whole: raise ValueError('packed file ends at %d of %d bytes' % (len(out), whole))
    return bytes(out[:whole])


def table_of(b):
    """{name: (place, bytes)} of an ARCV archive."""
    if b[:4] != b'ARCV': raise ValueError('no ARCV archive')
    out = {}
    for i in range(struct.unpack_from('<I', b, 4)[0]): at, size, name = struct.unpack_from('<2I48s', b, 64 + 64 * i); out[name.split(b'\0')[0].decode('latin1')] = at, size
    return out


def stream(seed, n, lanes=1 << 15):
    """``n`` bytes of the generator x = 41C64E6D x + 3039, its upper byte each; many steps at once in one long number."""
    A, C, M = 0x41C64E6D, 0x3039, 0xFFFFFFFF; first = []; x = seed & M; a, c = 1, 0
    for _ in range(min(lanes, n)): x = (x * A + C) & M; first.append(x); a, c = a * A & M, (c * A + C) & M
    m = len(first); row = lambda v: int.from_bytes(struct.pack('<Q', v) * m, 'little'); state = int.from_bytes(struct.pack('<%dQ' % m, *first), 'little'); mask, add = row(M), row(c); out = []; done = 0
    while done < n: out.append(state.to_bytes(8 * m, 'little')[3::8]); done += m; state = (state * a + add) & mask
    return b''.join(out)[:n]


def clear(b, seed): return (int.from_bytes(b, 'little') ^ int.from_bytes(stream(seed, len(b)), 'little')).to_bytes(len(b), 'little') if b else b


def gunzip(b):
    n = struct.unpack_from('>I', b)[0]; out = zlib.decompress(b[4:], 31)
    if len(out) != n: raise ValueError('a file of %d bytes says %d' % (len(out), n))
    return out


class Archive:
    """The files of a version, by name without regard to capitals. ``kind``: psp or android."""
    def __init__(self, path):
        self.path = path; self.lock = threading.Lock(); self.kept = {}; self.close = lambda: None
        with open(path, 'rb') as f: head = f.read(16)
        if head[:8] == b'MComprHD':
            self.kind = 'psp'; c = chd.Chd(path); self.close = c.close; at = next((l for p, l, s in chd.iso(c)[1] if p == BOOK['archives']['psp']['file']), None)
            if at is None: raise ValueError('not Final Fantasy II, 20th Anniversary Edition (PSP)')
            def read(o, n): first = o // 2048; b = c.read(at + first, n + o % 2048); return b[o % 2048:o % 2048 + n]
            self.read = read
        elif head[:4] == b'ARCV': self.kind = 'psp'; self._plain(open(path, 'rb'))
        else:
            self.kind = 'android'
            if head[:4] == b'PK\x03\x04':
                z = zipfile.ZipFile(path); name = next((n for n in z.namelist() if n.endswith('.obb') and 'finalfantasy2' in n), None)
                if name is None: raise ValueError('no expansion file of Final Fantasy II (Android)')
                self._plain(z.open(name)); self.close = z.close
            else: self._plain(open(path, 'rb'))
            key = BOOK['archives']['android']['key']; kind, size, at, n = struct.unpack('<4s3I', clear(self.read(0, 16), key))
            if kind != b'ARC1': raise ValueError('not Final Fantasy II (Android)')
            t = gunzip(clear(self.read(at, n), key + at)); self.outer = {}
            for i in range(struct.unpack_from('<I', t)[0]): name, p, q = struct.unpack_from('<3I', t, 4 + 12 * i); self.outer[t[name:t.index(0, name)].decode('latin1')] = p, q
            t = self.loose('data000.bin'); self.rows = {}; self.names = {}
            for i in range(struct.unpack_from('>I', t, 4)[0]): lot, k, name = struct.unpack_from('>3I', t, 12 + 12 * i); name = t[name:t.index(0, name)].decode('latin1'); self.rows[name.lower()] = lot, k; self.names[name.lower()] = name
            return
        n = struct.unpack('<4sI', self.read(0, 8))[1]; rows = table_of(self.read(0, 64 + 64 * n)); self.rows = {k.lower(): v for k, v in rows.items()}; self.names = {k.lower(): k for k in rows}

    def _plain(self, f):
        self.close = f.close
        def read(o, n):
            with self.lock: f.seek(o); return f.read(n)
        self.read = read

    def loose(self, name):
        """A file that stands in the expansion file by itself: songs, sounds, the packs of the others."""
        p, q = self.outer[name]; return gunzip(clear(self.read(p, q), BOOK['archives']['android']['key'] + p))

    def __contains__(self, name): return name.lower() in self.rows

    def __iter__(self): return iter(self.names.values())

    def raw(self, name):
        a, b = self.rows[name.lower()]
        if self.kind == 'psp': return self.read(a, b)
        with self.lock: pack = self.kept.get(a)
        if pack is None:
            pack = self.loose('data%03d.bin' % a)
            with self.lock:
                while len(self.kept) > 5: self.kept.pop(next(iter(self.kept)))
                self.kept[a] = pack
        p, q = (v & 0x7FFFFFFF for v in struct.unpack_from('>2I', pack, 4 * b + 4)); return gunzip(pack[p:q])

    def __getitem__(self, name): return sszl(self.raw(name))

    def pack(self, name):
        """{name: bytes} of the files in a pack (_sac), as they stand there."""
        b = self.raw(name); return {n: b[p:p + s] for n, (p, s) in table_of(b).items()}

    def listed(self, name): b = self.raw(name); return list(table_of(b))


# ------------------------------------------------------------------ the program
class Program:
    """``libff2.so`` as it lies in memory: segments in their places, words that lead somewhere filled in, names of its data."""
    def __init__(self, path):
        with open(path, 'rb') as f: b = f.read(4)
        if b == b'PK\x03\x04':
            with zipfile.ZipFile(path) as z:
                if BOOK['program']['file'] not in z.namelist(): raise ValueError('not Final Fantasy II (Android)')
                b = z.read(BOOK['program']['file'])
        else:
            with open(path, 'rb') as f: b = f.read()
        if b[:4] != b'\x7fELF' or len(b) != BOOK['program']['size'] or '%08x' % zlib.crc32(b) != BOOK['program']['crc32']: raise ValueError('not the program of version 6.2')
        table = struct.unpack_from('<I', b, 28)[0]; parts = [struct.unpack_from('<8I', b, table + 32 * i) for i in range(struct.unpack_from('<H', b, 44)[0])]; m = bytearray(max(p[2] + p[5] for p in parts if p[0] == 1))
        for p in parts:
            if p[0] == 1: m[p[2]:p[2] + p[4]] = b[p[1]:p[1] + p[4]]
        at = next(p[2] for p in parts if p[0] == 2); told = {}
        while True:
            k, v = struct.unpack_from('<2I', m, at); at += 8
            if not k: break
            told[k] = v
        names, words = told[6], told[5]; word = lambda p: struct.unpack_from('<I', m, p)[0]
        for q in range(told[17], told[17] + told[18], 8):
            p, i = struct.unpack_from('<2I', m, q)
            if i & 255 in (2, 21): struct.pack_into('<I', m, p, word(names + 16 * (i >> 8) + 4) + (word(p) if i & 255 == 2 else 0) & 0xFFFFFFFF)
        self.b = bytes(m); self.sym = {}
        for i in range(word(told[4] + 4)):                                 # as many as the table of names by their sum has
            n, v, _size, _info, _other, part = struct.unpack_from('<3I2BH', m, names + 16 * i)
            if part: self.sym[self.b[words + n:self.b.index(0, words + n)].decode('latin1')] = v


# ------------------------------------------------------------------ numbers beside Dawn of Souls
def here(kind, n):
    """The number of a thing, spell, use, line or script of *Dawn of Souls* in this version."""
    return next((n + add for a, z, add in BOOK['from_gba'][kind] if a <= n <= z), None)


def there(kind, n):
    """The number there of one of this version, ``None`` for what is new."""
    return next((n - add for a, z, add in BOOK['from_gba'][kind] if a <= n - add <= z), None)


class Game(ff2_gba.Rom):
    """The tables, texts, maps and scripts under the names of ff2_gba.Rom. ``program``: the app, or its library; without it tables, people and ways are missing."""
    def __init__(self, path=None, program=None, language='en'):
        self.files = Archive(path) if path else None; self.program = Program(program) if program else None; self.language = language; self._texts = {}; self._scripts = None; self._packs = {}
        self.script_file = self.files['Script_ein'] if self.files else b''
        self.b = self.program.b if self.program else None; self.known = True

    def u(self, p): return struct.unpack_from('<H', self.b, p)[0]

    def link(self, p): return self.u4(p)

    # ---- texts
    def messages(self, language=None):
        """(rows of words, their places, messages, their places) of a language."""
        name = LANGUAGES[language or self.language][0]
        if name not in self._texts: w, m, p = (self.files['mesdata_%s_%s' % (name, k)] for k in ('gat', 'ein', 'wbl')); self._texts[name] = w, struct.unpack_from('<%dI' % (struct.unpack_from('<I', w)[0] // 4), w), m, struct.unpack('<%dH' % (len(p) // 2), p)
        return self._texts[name]

    @property
    def letters(self): return LETTERS[self.files.kind]

    @property
    def lines_count(self): return len(self.messages()[3]) if self.files else 0

    def codes_of(self, i, language=None):
        words, rows, b, places = self.messages(language); letters = self.letters
        if not 0 <= i < len(places): raise IndexError('message %d' % i)
        p = places[i]; out = []; back = []
        while True:
            c = b[p]; p += 1
            if c == 0xFF:
                if not back: return out
                b, p = back.pop(); continue
            if c == 0xB2: n = struct.unpack_from('<H', b, p)[0]; back.append((b, p + 2)); b, p = words, rows[n]; continue
            if c >= 0xA0 and c not in letters: n = CODES.get(c, [0, 0])[1]; out.append((c, b[p] if n else None)); p += n
            else: out.append(c)

    def string(self, i, language=None):
        return ''.join(self.letters.get(x, '<%02X>' % x) if isinstance(x, int) else '<%02X%s>' % (x[0], '' if x[1] is None else ' %d' % x[1]) for x in self.codes_of(i, language))

    def wide(self, p, language=None):
        """A name in the program: six pointers, one a language, to wide letters with the high byte first."""
        if not p: return ''
        p = self.u4(p + 4 * LANGUAGES[language or self.language][1]); q = p
        while self.b[q:q + 2] != b'\0\0': q += 2
        return ''.join(chr(ord(c) - 0xFEE0) if '！' <= c <= '～' else ' ' if c == '\u3000' else c for c in self.b[p:q].decode('utf-16-be', 'replace')).strip()

    def names(self, which, i):
        t = BOOK['names'][which]; return '?' if not 0 <= i < t['count'] else self.wide(self.u4(int(t['at'], 16) + 4 * i)) if self.b else '%s %d' % (which[:-1], i)

    def text(self, name, i):
        """Entry ``i`` of a list: those of BOOK['texts']['lists'], the lists of names, or the 42 'spells'."""
        if name == 'spells': return self.names(*(('white', i - 21) if i >= 21 else ('black', i)))
        if name in BOOK['names']: return self.names(name, i)
        first, count, *_ = BOOK['texts']['lists'][name]; since, less = BOOK['texts']['lists_android']; first += less * (first >= since and self.files.kind == 'android')   # two lines fewer there
        if not 0 <= i < count: raise IndexError('%s %d' % (name, i))
        return self.string(first + i)

    def place(self, m, *_): return self.string(struct.unpack_from('<H', self.b, int(BOOK['tables']['map_place']['at'], 16) + 2 * m)[0]).replace('\n', ' ') if self.b and 0 <= m < BOOK['maps']['count'] else ''

    def line(self, i): return self.string(i) if 0 <= i < self.lines_count else '?'

    # ---- tables
    def count(self, table): return BOOK['tables'][table]['count']

    def record(self, table, i):
        t = BOOK['tables'][table]; p, size = int(t['at'], 16) + t['size'] * i, t['size']
        if table == 'uses' and i >= t['split'][0]: p = int(t['split'][1], 16) + size * (i - t['split'][0])
        return self.b[p:p + size]

    def row(self, table, i):
        if not 0 <= i < self.count(table): raise IndexError('%s %d' % (table, i))
        b = self.record(table, i); p = 0; out = {}
        for f, k in BOOK['tables'][table]['fields']: n = SIZES[k]; out[f] = int.from_bytes(b[p:p + n], 'little'); p += n
        return out

    # ---- the Arcane Labyrinth
    def word(self, n):
        """(group 0 to 3 or None, the word it goes with or None, {prize: points}) of a word 1 to 45, which opens map 402 + n."""
        L = BOOK['labyrinth']; at, across, long = int(L['groups'][0], 16), L['groups'][1] + 1, L['groups'][2]; k = self.b.find(bytes([n + 10]), at, at + across * long) - at
        spot = self.b.index(n, int(L['ring'], 16)) - int(L['ring'], 16) + 1; points = {}
        for tier in range(5):
            for prize in range(len(L['prizes'])):
                p = self.u4(self.u4(int(L['points'], 16) + 4 * tier) + 4 * prize)
                if spot in self.b[p:self.b.index(0x2E, p)]: points[prize] = tier + 1
        return (k // long if 0 <= k < across * long and k // long < 4 else None), next((a + b - n for a, b in L['pairs'] if n in (a, b)), None), points

    def change(self, before, n):
        """What going from the room of one word to that of another does to battles: 'none', 'neighbours', 'same' or 'pair'."""
        (a, goes, _), (b, _, _) = self.word(before), self.word(n)
        return 'pair' if goes == n else 'none' if a is None or b is None else 'same' if a == b else 'neighbours' if (a - b) % 4 in (1, 3) else 'none'

    def labyrinth_chests(self):
        """[[('thing' or 'gil', value)] * 4] of the chests on maps from 393 on, from chest 1: what is in it usually, and after a word that is a neighbour, the same or the partner (`change`)."""
        b = self.files[BOOK['labyrinth']['chests']['file']] if self.files else b''; R = [struct.unpack_from('<6H', b, p) for p in range(0, len(b), 12)]
        return [[('gil' if r[0] else 'thing', v) for v in r[1:5]] for r in R]

    def prize(self, words):
        """The thing that the last floor gives after these words: most points, the first of equals."""
        sums = [sum(self.word(n)[2].get(k, 0) for n in words) for k in range(len(BOOK['labyrinth']['prizes']))]; return BOOK['labyrinth']['prizes'][sums.index(max(sums))]

    def met(self, number, row=None, m=None):
        """(formation, whether its other line-up) of a number in a row of groups, or of a battle on map ``m`` (1A6B28)."""
        L = BOOK['labyrinth']['whole']; there = L['maps'].get(str(m), ()); whole = row is not None and any(a <= row < b for a, b in L['rows']) or there == 'all' or number in there
        return (number, False) if whole else (number & 127, number > 127)

    def named(self, table, i): t = BOOK['tables'][table]; f = t.get('from'); return self.name(t['new'][str(i)]) if str(i) in t.get('new', ()) else '' if not f else self.monster(i) if f == 'monsters' else self.name(f[1] + i) if f[1] + i < BOOK['names']['things']['count'] else ''

    # ---- maps
    def maps(self): return range(BOOK['maps']['count'])

    def header(self, m, which=0):
        M = BOOK['maps']; H = struct.unpack_from('<41H', self.b, int(M['at'], 16) + M['size'] * m)
        return dict(pictures=H[:16], colours=H[16:32], squares=H[32], lower=H[33], upper=H[34], does=H[35], moving=H[36], song=H[37] & 255, kind=H[37] >> 8, ground=H[38] >> 8, people=H[39], ways=H[40], width=M['side'], height=M['side'])

    def file_of(self, name, i): return self.b[(p := self.u4(int(BOOK['maps'][name], 16) + 4 * i)):self.b.index(0, p)].decode('latin1')

    def pack(self, m):
        """Names of the files in the pack of a map. The last six maps have none: their own files lie loose, the others are those of the map before them."""
        if m not in self._packs: self._packs[m] = self.files.listed('map_%03x_sac' % m if m else 'map_000_0_sac') if m < (P := BOOK['maps']['packs']) else [n.replace('_%03d_' % (P - 393), '_%03d_' % (m - 392)) if '_n_' in n else n for n in self.pack(P - 1)]
        return self._packs[m]

    def layer(self, m, name, which=0):
        """Rows of squares, or what they do; without the program the pack of the map says which files."""
        if not m: return self.world(name), None
        end = {'lower': '_pd1', 'upper': '_pd2', 'does': '_dtr'}[name]; b = self.files[next(n for n in self.pack(m) if n.lower().endswith(end))]
        v = struct.unpack('<%dH' % (len(b) // 2), b); w = BOOK['maps']['side']
        if name == 'does': v = [v[k ^ 1] for k in range(len(v))]
        return [list(v[w * y:w * y + w]) for y in range(w)], None

    def member_bytes(self, i): P = BOOK['party']; p = int(P['at'], 16) + P['size'] * i; return self.b[p:p + P['size']]

    def member_name(self, who): return self.names('members', who) if who < BOOK['names']['members']['count'] else '?'

    def world(self, name):
        W = BOOK['maps']['world']; n = W['side']
        if name != 'does':
            v = struct.unpack('<%dH' % (n * n), self.files['worldmap_zmd'][4:]); v = [x >> 8 if name == 'lower' else x & 255 for x in v]
            return [v[n * y:n * y + n] for y in range(n)]
        rows = [[0] * n for _ in range(n)]
        for i in range(256):
            p = self.u4(int(W['does'], 16) + 12 * i + 8); k = self.b[p]; names = struct.unpack_from('<%dH' % (k + 1), self.b, p + 1); half = self.b[p + 3 + 2 * k:p + 131 + 2 * k]
            c = [names[x] for b in half for x in (b & 15, b >> 4)] if k else [names[0]] * 256
            for y in range(16): rows[i // 16 * 16 + y][i % 16 * 16:i % 16 * 16 + 16] = c[16 * y:16 * y + 16]
        return rows

    def people(self, m, which=0):
        p = int(BOOK['maps']['people'], 16) + 8 * self.header(m)['people']; q, n = self.u4(p), self.b[p + 4]; out = []; none = lambda v: None if v == 0xFFFF else v
        for k in range(n):
            if any(self.b[q + 20 * k:q + 20 * k + 20]): r = struct.unpack_from('<8H2BH', self.b, q + 20 * k); out.append((None if r[0] & 255 == 255 else r[0], none(r[1]), *r[2:10], none(r[10])))      # one empty row stands for nobody
        many = len(self.scripts()) if self.files is not None else 1 << 16; return [p for p in out if p[10] is None or p[10] < many], q + 20 * n                    # the Android version has two people more, whose scripts the disc does not have

    def ways(self, m, which=0):
        p = int(BOOK['maps']['ways'], 16) + 8 * self.header(m)['ways']; q, n = self.u4(p), self.b[p + 4]; out = []
        for k in range(n):
            if not any(self.b[q + 12 * k:q + 12 * k + 12]): continue                                      # one empty row stands for none
            kind, _, x, y, what, value, there, _ = struct.unpack_from('<4B4H', self.b, q + 12 * k); out.append((kind, x, y, ff2_gba.WAYS.get(str(what), str(what)), value, there))
        return out, q + 12 * n

    def song_title(self, n):
        """The title of song ``n`` in the game's own player, whose list begins with the last song, 61."""
        S = BOOK['sound']; k = n - S['first']
        if not self.b or not 0 <= k < S['count']: return ''
        k = (k + 1) % S['count']
        p = self.u4(int(S['titles'], 16) + 24 * k + 4 * LANGUAGES[self.language][1]); return self.b[p:self.b.index(0, p)].decode('utf-8', 'replace')

    # ---- event scripts: places are of the file Script_ein, which the disc has too
    def scripts(self, group=None):
        if self._scripts is None: b = self.script_file; n = struct.unpack_from('<I', b)[0]; self._scripts = [4 + 4 * n + p for p in struct.unpack_from('<%dI' % n, b, 4)]
        return self._scripts

    def walk(self, base, starts):
        own = self.__dict__.get('_reader')
        if own is None: own = self._reader = _Scripts(self)
        return own.walk(base, starts)

    @staticmethod
    def psx_script(i): j = ff2_gba.Rom.psx_script(i); return None if j is None else here('scripts', j)

    @property
    def line_list(self): return 'lines' if self.files is None or self.files.kind == 'psp' else 'lines_android'

    def psx_line(self, i): j = ff2_gba.Rom.psx_line(i); return None if j is None else here(self.line_list, j)

    def dawn_line(self, i):
        """The number in *Dawn of Souls* of line ``i``, None for one that is new."""
        return there(self.line_list, i)


class _Scripts(ff2_gba.Rom):
    """The commands of ``Script_ein``, read as those of a cartridge."""
    def __init__(self, game): self.b = game.script_file


def alike(rom, op, v):
    """What a command does, as ``ff2_gba.alike`` tells it: scripts, lines and things under the numbers of *Dawn of Souls*, new ones far behind them."""
    def own(k, c, x):
        kind = 'scripts' if c == 's' else rom.line_list if op in (0x05, 0x5D) and k == 0 else 'things' if (op, k) in ((0x41, 1), (0x42, 0), (0x43, 0)) else None
        n = x if kind is None else there(kind, x); return 200000 + x if n is None else n
    return ff2_gba.alike(rom, op, [own(k, c, x) for k, (c, x) in enumerate(zip(rom.book['commands']['%02X' % op]['args'], v))])


# ------------------------------------------------------------------ checks and comparison
def checks(g):
    """[(what, how many, of how many)]: what the page of this game claims."""
    out = []; S, bad, _ = ff2_gba.read_scripts(g); n = sum(map(len, S.values())); out.append(('commands of %d scripts that can be read' % len(S), n, n + len(bad)))
    for k in ('en', 'ja', 'kana') + (('fr', 'zh-Hans', 'zh-Hant') if g.files.kind == 'android' else ()):
        if k in ('en', 'fr'): out.append(('messages in known letters (%s)' % k, sum(all(x in g.letters for x in g.codes_of(i, k) if isinstance(x, int)) for i in range(len(g.messages(k)[3]))), len(g.messages(k)[3])))
    said = [v[0] for i in S for op, v in S[i] if op in (0x05, 0x5D)]; out.append(('lines said whose message is there', sum(v < g.lines_count for v in said), len(said)))
    M = range(1, BOOK['maps']['count']); out.append(('layers of 48 by 48 squares', sum(len(g.files[n]) == 4608 for m in M for n in g.pack(m) if n.lower().endswith(('_pd1', '_pd2', '_dtr'))), 3 * len(M)))
    if not g.b: return out
    who = [p for m in g.maps() for p in g.people(m)[0]]; out.append(('people whose script is there', sum(p[10] is None or p[10] < len(S) for p in who), len(who)))
    ways = [w for m in g.maps() for w in g.ways(m)[0] if w[3].startswith('to a map')]; out.append(('ways to a map that is there', sum(w[4] & 0x3FFF < len(g.maps()) for w in ways), len(ways)))
    low = lambda n: n.lower(); same = 0
    for m in M:
        H, P = g.header(m), [low(n) for n in g.pack(m)]; same += all(low(g.file_of(k, H[h] & 0x7FFF)) in P for k, h in (('lower', 'lower'), ('upper', 'upper')))
    out.append(('maps whose pack has the layers that the program names', same, len(M)))
    out.append(('formations with monsters that are there', sum(all(g.row('formations', i)['monster_%d' % k] in (0, 255) or g.row('formations', i)['monster_%d' % k] < g.count('monsters') for k in range(4)) for i in range(g.count('formations'))), g.count('formations')))
    out.append(('things and spells that are told of', sum(bool(g.text('told', i)) for i in range(1, 250)), 249)); out.append(('formations drawn in a row of groups that are there', sum(g.met(v, i)[0] < g.count('formations') for i in range(g.count('groups')) for v in g.row('groups', i).values()), 8 * g.count('groups')))
    C = g.labyrinth_chests(); n = [w[4] for m in g.maps() if m >= BOOK['labyrinth']['chests']['from_map'] for w in g.ways(m)[0] if w[3] == 'chest']
    out.append(('chests of the labyrinth with something in all four cases', sum(1 <= i <= len(C) and all(k == 'gil' and v or g.name(v) for k, v in C[i - 1]) for i in n), len(n)))
    goods = [t for i in range(g.count('shops')) for t, _ in g.shop(i)[1]]; out.append(('goods of shops with a name', sum(bool(g.name(t)) for t in goods), len(goods))); return out


def against(g, r):
    """[(table, number, name, field, in Dawn of Souls, here)] of every row that differs; numbers of things and spells are put in those of this version first."""
    out = []; T = ff2_gba.BOOK['tables']; thing = lambda n: here('things', n) if n else n
    for t in T:
        if t in ('map_place', 'chests', 'shops', 'sales', 'gil'): continue
        for i in range(r.count(t)):
            j = here(t, i) if t in BOOK['from_gba'] else i
            if j is None or j >= g.count(t): continue
            a, b = r.row(t, i), g.row(t, j)
            for k, v in a.items():
                if (t, i) == ('acts', 27): own = v                              # the row of chances that a passing state ends
                else: own = here('uses', v) if (t, k) == ('weapons', 'use') or t == 'acts' else here('spells', v - 1) if (t, k) == ('uses', 'spell') else thing(v) if t == 'rewards' else None      # counted from 1 where 0 or FF is none
                own = v if own is None or (t, i) == ('acts', 27) else own + 1 if t == 'uses' else own
                if k in b and own != b[k]: out.append((t, i, g.named(t, j), k, v, b[k]))
    for i in range(BOOK['party']['count']):
        a, b = list(r.member_bytes(i)), list(g.member_bytes(i))
        if i < 13: a[0x23:0x2A] = map(thing, a[0x23:0x2A]); a[0x3A:0x4A] = [here('spells', x - 1) + 1 if x else 0 for x in a[0x3A:0x4A]]     # the last row is no member: its bytes there are something else
        if a[:len(b)] != b: out.append(('party', i, g.member_name(b[0] & 15), 'bytes', bytes(a).hex(), bytes(b).hex()))
    for i in range(r.count('chests')):
        a, b = r.row('chests', i), g.row('chests', i); v = a['value'] if a['what'] == 1 else thing(a['value'])
        if (a['what'], v) != (b['what'], b['value']): out.append(('chests', i, '', 'what is in it', (a['what'], a['value']), (b['what'], b['value'])))
    for i in range(r.count('shops')):
        a, b = [(thing(t), p) for t, p in r.shop(i)[1]], g.shop(i)[1]
        if a != b: out.append(('shops', i, '', 'goods', a, b))
    for i in range(16, r.count('sales')):
        if here('things', i) is not None and r.sale(i) != g.sale(here('things', i)): out.append(('sales', i, r.name(i), 'gil', r.sale(i), g.sale(here('things', i))))
    for m in r.maps():
        if r.ways(m)[0] != g.ways(m)[0]: out.append(('maps', m, r.place(m), 'ways', len(r.ways(m)[0]), len(g.ways(m)[0])))
        a, b = r.people(m)[0], g.people(m)[0]; none = lambda v: None if v is None else here('scripts', v)
        if [(*p[1:10], none(p[10])) for p in a] != [p[1:] for p in b]: out.append(('maps', m, r.place(m), 'people', len(a), len(b)))
        for k in ('lower', 'upper', 'does'):
            if r.layer(m, k)[0] != g.layer(m, k)[0] and m: out.append(('maps', m, r.place(m), k, '', ''))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('path'); add('--program', help='the app (.apk) or its libff2.so'); add('--files', nargs='?', const='', metavar='PART')
    add('--cat', nargs=2, metavar=('NAME', 'OUT')); add('--check', action='store_true'); add('--texts', type=int, nargs=2); add('--language', default='en', choices=LANGUAGES); add('--table', choices=BOOK['tables']); add('--rows', type=int, nargs=2, default=(0, 10 ** 6)); add('--shops', action='store_true')
    add('--map', type=int); add('--script', type=int); add('--against', metavar='DAWN'); a = p.parse_args(); g = Game(a.path, a.program, a.language)
    if a.files is not None: [print(n) for n in g.files if a.files.lower() in n.lower()]
    if a.cat:
        with open(a.cat[1], 'wb') as f: f.write(g.files[a.cat[0]])
    if a.check: [print('%-90s %d of %d' % x) for x in checks(g)]
    if a.texts: [print(i, repr(g.string(i))) for i in range(*a.texts)]
    if a.table: [print(i, g.named(a.table, i), g.row(a.table, i)) for i in range(a.rows[0], min(a.rows[1] + 1, g.count(a.table)))]
    if a.shops: [print(i, g.shop(i)[0], ', '.join('%s %d' % (g.name(t), n) for t, n in g.shop(i)[1])) for i in range(g.count('shops'))]
    if a.map is not None: print(g.place(a.map), g.header(a.map)); [print(' person', x) for x in g.people(a.map)[0]]; [print(' way', x) for x in g.ways(a.map)[0]]
    if a.script is not None: s = g.scripts()[a.script]; [print('%04X  %s' % (q, g.told(op, v))) for q, (op, v, _) in sorted(g.walk(s, [0])[0].items())]
    if a.against: [print(*x) for x in against(g, ff2_gba.Rom(a.against))]


if __name__ == '__main__': main()
