#!/usr/bin/env python3
"""Final Fantasy IV Advance (USA, CRC32 feeebde4): tables, texts, event and monster scripts, maps.

  python3 -B tools/ff4_gba.py ROM --check                       # every format against the whole ROM
  python3 -B tools/ff4_gba.py ROM --table monsters              # one table (names: --tables)
  python3 -B tools/ff4_gba.py ROM --text 4000 4010              # strings
  python3 -B tools/ff4_gba.py ROM --script 12                   # a script in words; monsters: --monster 0
  python3 -B tools/ff4_gba.py ROM --map 30                      # header, people, chests, doors, encounters
  python3 -B tools/ff4_gba.py ROM --ruins                       # which maps each floor of the added dungeons may get
  python3 -B tools/ff4_gba.py ROM --compare SNES.sfc            # what differs from the Super Famicom cartridge

The program was written anew in C++ (after the WonderSwan Color version) and shares no table with the SNES. Every place, field and command
name is in data/ff4_gba.json; evidence in docs/games/ff4-gba.md. Pictures and sound: tools/ff4_gba_media.py. The ROM is only read. Standard library only.
"""
import argparse, json, os, re, struct, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)

SIZE = {'u8': 1, 'i8': 1, 'u16': 2, 'u32': 4, 'i32': 4}; CODE = {'u8': 'B', 'i8': 'b', 'u16': 'H', 'u32': 'I', 'i32': 'i'}


class Bits:
    """Bits from 32-bit words, highest first."""
    def __init__(self, b, p): self.b, self.p, self.v, self.n = b, p, 0, 0

    def __call__(self, k):
        while self.n < k: self.v = self.v << 32 | int.from_bytes(self.b[self.p:self.p + 4], 'little'); self.p += 4; self.n += 32
        self.n -= k; r = self.v >> self.n; self.v &= (1 << self.n) - 1; return r


def unpack70(b, p):
    """(bytes, place after them) of a block that starts with u32 size << 8 | 0x70 (routine 0xE7C). One byte says how: bits 0-2 the kind of copies,
    bits 3-4 canonical Huffman codes for nothing, nibbles or bytes, bits 5-7 running sums of nibbles, bytes, halfwords or byte pairs."""
    size = int.from_bytes(b[p + 1:p + 4], 'little'); g = Bits(b, p + 4); c = g(8); mode, huff, delta = c & 7, c >> 3 & 3, c >> 5; out = bytearray()
    if huff in (1, 2):
        w = 4 * huff; code = 0; T = {}
        for length in range(1, 2 * w + 1):
            code <<= 1
            for _ in range(g(w)): T[length, code] = g(w); code += 1

        def symbol():
            n = k = 0
            while n < 17:
                n += 1; k = k << 1 | g(1)
                if (n, k) in T: return T[n, k]
            raise ValueError('no such code')
        literal = (lambda: symbol() << 4 | symbol()) if huff == 1 else symbol
    else: literal = lambda: g(8)

    def distances(n):
        t = []; x = 1
        for _ in range(n): k = g(4) + 1; t.append((x, k)); x += 1 << k
        return t

    def copy(back, n):
        q = len(out) - back
        if q < 0: raise ValueError('copy from before the start')
        for i in range(n): out.append(out[q + i])

    def number(k):
        x = 0
        while True:
            x = x << k | g(k); more = x & 1; x >>= 1
            if not more: return x

    if mode == 4:
        for _ in range(size): out.append(literal())
    elif mode in (1, 2, 3):
        w, unit, low = (2, 1, 4) if mode == 1 else (3, 1, 4) if mode == 2 else (2, 2, 3); least = 2 if mode == 3 else 3; t = distances({1: 4, 2: 7, 3: 3}[mode])
        while len(out) < size:
            if not g(1):
                for _ in range(unit): out.append(literal())
                continue
            k = g(w); high = 0
            if mode != 1 and k == len(t):                                      # a long run: literals or a copy
                high = number(low)
                if not g(1):
                    for _ in range(unit * (high + 1)): out.append(literal())
                    continue
                k = g(w)
            x, n = t[k]; back = x + g(n); copy(unit * back, unit * ((high << low) + g(low) + least))
    else:
        t = distances(2)
        while len(out) < size:
            k = g(2)
            if k < 2: x, n = t[k]; back = x + g(n); copy(back, g(6) + 3)
            elif k == 2:
                for _ in range(g(6) + 1): out.append(literal())
            else: n = g(6) + 1; out.append(g(8)); copy(1, n)
    if len(out) != size: raise ValueError('%d bytes for %d' % (len(out), size))
    x = y = 0
    if delta == 1:
        for i, v in enumerate(out): h = (v >> 4) + x & 15; x = (v & 15) + h & 15; out[i] = h << 4 | x
    elif delta == 2:
        for i, v in enumerate(out): x = out[i] = x + v & 255
    elif delta == 3:
        for i in range(0, size - 1, 2): x = x + (out[i] | out[i + 1] << 8) & 0xFFFF; out[i], out[i + 1] = x & 255, x >> 8
    elif delta == 4:
        for i in range(0, size - 1, 2): x = out[i] = x + out[i] & 255; y = out[i + 1] = y + out[i + 1] & 255
    return bytes(out), g.p


def lz10(b, p):
    """(bytes, place after them) of the LZ77 of the console's BIOS."""
    size = int.from_bytes(b[p + 1:p + 4], 'little'); out = bytearray(); p += 4
    while len(out) < size:
        f = b[p]; p += 1
        for k in range(8):
            if len(out) >= size: break
            if f & 0x80 >> k:
                x = b[p] << 8 | b[p + 1]; p += 2; q = len(out) - (x & 0xFFF) - 1
                if q < 0: raise ValueError('copy from before the start')
                for i in range((x >> 12) + 3): out.append(out[q + i])
            else: out.append(b[p]); p += 1
    return bytes(out[:size]), p


class Rom:
    SCRIPTS, LENGTHS, ASSETS = 0x392A5C, 0xF3AB0, ((0, 0x400, 0xD2168), (0x400, 0x1000, 0xD5858), (0x1000, 0x2000, 0xD95A4))
    WORLDS = {0: 0, 1: 1, 2: 2, 350: 3}                                       # maps that are worlds: row of the table 0xF2560 (0x67EEC). Nothing was found that shows row 4, a small world

    def __init__(self, path=None, b=None):
        if b is None:
            with open(path, 'rb') as f: b = f.read()
        self.b = b
        if self.b[0xAC:0xB0] != b'BZ4E': raise ValueError('not Final Fantasy IV Advance (USA)')
        with open(os.path.join(HERE, '..', 'data', 'ff4_gba.json'), encoding='utf-8') as f: self.d = json.load(f)
        self.tables = {k: (int(t['at'], 16), t['size'], t['count'], t['fields']) for k, t in self.d['tables'].items()}
        self.commands = {int(k, 16): v for k, v in self.d['commands'].items()}; self.letters = {int(k): v for k, v in self.d['letters'].items()}
        n, = struct.unpack_from('<I', self.b, self.SCRIPTS); self.nscripts = n; self._offsets = struct.unpack_from('<%dI' % n, self.b, self.SCRIPTS + 4); self._scripts = self.SCRIPTS + 4 + 4 * n
        self._strings()

    def u(self, p, n=2): return int.from_bytes(self.b[p:p + n], 'little')

    def at(self, p):
        """The place a pointer at ``p`` names, or None."""
        x = self.u(p, 4) - 0x8000000; return x if 0 <= x < len(self.b) else None

    # -- tables -----------------------------------------------------------------------------------
    def row(self, table, i):
        at, size, count, fields = self.tables[table]
        if not 0 <= i < count: raise IndexError('%s %d' % (table, i))
        return {f[1]: struct.unpack_from('<' + CODE[f[2]], self.b, at + size * i + f[0])[0] for f in fields}

    def count(self, table): return self.tables[table][2]

    def bits(self, kind, v):
        w = self.d['bits'].get(kind, {}); get = (lambda k: w[k] if k < len(w) else '') if isinstance(w, list) else (lambda k: w.get(str(k), ''))
        return [get(k) or 'bit %d' % k for k in range(32) if v >> k & 1]

    def words(self, table, i):
        """A row with its references in words: {field: (value, words or None)}."""
        out = {}
        for f in self.tables[table][3]:
            v = struct.unpack_from('<' + CODE[f[2]], self.b, self.tables[table][0] + self.tables[table][1] * i + f[0])[0]; r = f[3] if len(f) > 3 else None
            if r in self.d['bits']: w = ', '.join(self.bits(r, v))
            elif r in self.d['kinds']: k = self.d['kinds'][r]; w = k.get(str(v)) if isinstance(k, dict) else k[v] if v < len(k) else None
            elif r in ('items', 'spells', 'monsters'): w = self.name(r, v)
            else: w = None
            out[f[1]] = v, w
        return out

    def equipment_row(self, item):
        """Row of ``equipment`` for an item, or None (routine 0x566A0)."""
        for a, z, first in ((0, 176, 0), (252, 269, 176), (278, 314, 193), (323, 325, 228)):                   # 323 shares the row of 313
            if a <= item < z: return first + item - a

    # -- text -------------------------------------------------------------------------------------
    def _strings(self):
        """TEXT container: u32 count << 8 | 1, u32 size, u32 offsets from four bytes before the magic. A string is a row of numbers in UTF-8, closed by
        12. The numbers follow how often a letter is used; which letter each one is was read from the texts (data/ff4_gba.json)."""
        p = int(self.d['text']['at'], 16); n, size = struct.unpack_from('<2I', self.b, p + 4); assert self.b[p:p + 4] == b'TEXT'; n >>= 8; o = struct.unpack_from('<%dI' % n, self.b, p + 12) + (size,)
        self.codes = [[ord(c) for c in self.b[p - 4 + a:p - 4 + z].decode('utf-8')] for a, z in zip(o, o[1:])]; self.text_end = p - 4 + size

    def text(self, i, plain=False):
        out = []
        for c in self.codes[i]:
            if c == 12: continue
            if c in self.letters or c == 0: out.append(self.letters.get(c, ' '))
            elif 0x158 <= c <= 0x163: out.append(self.text(244 + c - 0x158))      # the names the members have at the start
            elif c == 0x16C: out.append('' if plain else '{key}')
            elif 0x16D <= c <= 0x17A or c in (0x182, 0x183): out.append('' if plain else '{%X}' % c)
            else: out.append('{%X}' % c)
        return ''.join(out)

    def name(self, kind, i):
        base = self.d['text']['names'][kind]; n = {'items': 325, 'monsters': 283, 'spells': 174}.get(kind, 1 << 16)
        return re.sub(r'\s+', ' ', self.text(base + i, True)).strip() if 0 <= i < n else None

    def ascii(self, table, i, code='ascii'):
        p = self.at(self.tables[table][0] + 4 * i); return self.b[p:self.b.index(0, p)].decode(code, 'replace').strip()

    # -- scripts ----------------------------------------------------------------------------------
    def script_at(self, i): return self._scripts + self._offsets[i - 1]              # scripts count from 1

    SCRIPTS_END = 0x3CA6E2

    def _sweep(self, i):
        """[(offset, command or None, {argument: value})] of the whole area of a script. FF ends a part, more may follow. Where a jump lands inside
        what looks like a command, the bytes before it belong to nothing (command None)."""
        a = p = self.script_at(i); end = self._next[a]; b = self.b; out = []; marks = self._marks.get(i, ())
        while p < end:
            c = b[p]; n = 1 if c == 0xFF else b[self.LENGTHS + c] if c in self.commands else 0; stop = min([m + a for m in marks if p < m + a < p + n], default=0) if n > 1 else 0
            if stop or not n or p + n > end: stop = stop or p + 1; out += [(k - a, None, {'byte': b[k]}) for k in range(p, stop)]; p = stop; continue
            q = p + 1; d = {}
            for f in self.commands[c]['args'] if c != 0xFF else ():
                if f[1] == 'u16x32': d[f[0]] = [self.u(q + 2 * k) for k in range(32)]; q += 64; continue
                d[f[0]] = struct.unpack_from('<' + CODE[f[1]], b, q)[0]; q += SIZE[f[1]]
            if q - p != n: raise ValueError('length of command %02X' % c)
            out.append((p - a, c, d)); p = q
        return out

    def _read(self):
        """Every script, read until the places where jumps land no longer change."""
        s = sorted(set(self.script_at(i) for i in range(1, self.nscripts + 1))) + [self.SCRIPTS_END]; self._next = dict(zip(s, s[1:])); self._marks = {}; self._code = {}
        while True:
            self._code = {i: self._sweep(i) for i in range(1, self.nscripts + 1)}; new = {}
            for i in self._code:
                for _a, j, o in self.targets(i): new.setdefault(j, set()).add(o)
            for k in range(self.count('people')):
                for q in self.persons(k): new.setdefault(q['script'], set()).add(q['offset'])
            if new == self._marks: return
            self._marks = new

    def script(self, i):
        """([(offset, command, {argument: value})], length). The lengths of the commands are the program's own (0xF3AB0)."""
        if not hasattr(self, '_next'): self._read()
        return self._code[i], self._next[self.script_at(i)] - self.script_at(i)

    def targets(self, i):
        """[(offset, script, offset there)] of every jump."""
        for at, c, d in self.script(i)[0]:
            if c in (None, 0xFF): continue
            A = self.commands[c]['args']
            for k, f in enumerate(A):
                if len(f) < 3 or f[2] != 'jump': continue
                if f[1] == 'u16x32': yield from ((at, i, v) for v in d[f[0]] if v)
                else: yield (at,) + self.goal(i, d[f[0]], d[A[k + 1][0]] if k + 1 < len(A) and 'script' in A[k + 1][0] else 0xFFFF)

    @staticmethod
    def goal(here, place, script):
        """(script, offset) of a pair of words: script FFFF is the one that runs, 0 says that the first word is the number of a script (0x81744)."""
        return (here, place) if script == 0xFFFF else (place, 0) if script == 0 else (script, place)

    WAYS = ('up', 'up right', 'right', 'down right', 'down', 'down left', 'left', 'up left'); TESTS = ('is', 'is not', 'is over', 'is under', 'is at least', 'is at most')
    TARGETS = ('itself', 'as before', 'this monster', 'all monsters', 'any monster', 'a member', 'this monster', 'all monsters', 'front row', 'back row', 'a man', 'a woman', 'the action')
    VARIABLES = {0x20: 'state of the view', 0x23: 'map', 0x24: 'name of the place', 0x25: 'nothing', 0x2A: 'vehicle', 0x2D: 'figure of this person'}

    def word(self, kind, v):
        if kind == 'text': return '%d "%s"' % (v, self.text(v).replace('\n', ' / ')) if v < len(self.codes) else str(v)
        if kind in ('item', 'spell', 'monster'): return '%d %s' % (v, self.name(kind + 's', v) or '')
        if kind == 'member': return '%d %s' % (v, self.name('members', v) if v < 12 else {12: 'Cecil (paladin)', 13: 'Rydia'}.get(v, ''))
        if kind == 'way': return self.WAYS[v] if v < 8 else 'as moving' if v & 0x80 else str(v)
        if kind == 'test': return self.TESTS[v] if v < 6 else str(v)
        if kind == 'target': return self.TARGETS[v] if v < len(self.TARGETS) else str(v)
        if kind in ('status', 'element'): return ', '.join(self.bits(kind, v)) or 'none'
        if kind == 'person': return 'this person' if v == 0xFFFF else 'the party' if v == 0x8000 else 'added %d' % (v & 0x7FFF) if v & 0x8000 else 'person %d' % v
        if kind == 'song': return '%d %s' % (v, self.song_name(v))
        if kind == 'map': return '%d %s' % (v, self.place(v))
        if kind == 'var': return self.VARIABLES.get(v) or 'variable %X' % v
        if kind == 'jump': return '%d' % v
        if kind in ('script', 'other'): return 'this script' if v in (0, 0xFFFF) else 'script %d' % v
        return str(v)

    MUSIC, UNTITLED = 0x97, (177, 186, 195)                                      # first song; songs that the game's list of titles leaves out

    def song_name(self, v):
        """The English title from the game's own list, else the developers' name (0xC948C on, one for each song), else nothing."""
        k = v - self.MUSIC - sum(u < v for u in self.UNTITLED)
        if v >= self.MUSIC and v not in self.UNTITLED and k < self.count('song_names'): return self.ascii('song_names', k)
        k = v - self.MUSIC; p = 0xC948C
        if not 0 <= k < 47: return ''
        for _ in range(k): p = (self.b.index(0, p) + 4) & ~3
        return self.b[p:self.b.index(0, p)].decode('ascii')

    def listing(self, i):
        out = []
        for at, c, d in self.script(i)[0]:
            if c in (None, 0xFF): out.append((at, c, 'Byte without a use' if c is None else 'End of this part', ['%02X' % d['byte']] if d else [])); continue
            m = self.commands[c]; a = []
            for f in m['args']:
                v = d[f[0]]
                if 'script' in f[0]: continue
                k = [q for q in ('script', 'script_2', f[0] + '_script') if q in d and (q != 'script_2') == (f[0] != 'place_2')]
                if f[0] in ('to', 'place', 'place_2', 'right', 'wrong') and f[1] == 'u16' and c != 0x8C:
                    there, off = self.goal(i, v, d[k[0]] if k else 0xFFFF); a.append('%s %s%d' % (f[0].replace('_', ' '), 'script %d at ' % there if there != i else '', off)); continue
                if f[1] == 'u16x32': a.append('places ' + ' '.join(str(x) for x in v if x)); continue
                a.append('%s %s' % (f[0].replace('_', ' '), self.word(f[2] if len(f) > 2 else '', v)))
            out.append((at, c, m['words'], a))
        return out

    # -- battles ----------------------------------------------------------------------------------
    def formation(self, i):
        """[(monster, x, y, kind, last word)]"""
        p = self.at(self.tables['formation_monsters'][0] + 4 * i); out = []
        while self.u(p) != 0xFF: k, m, x, y, z = struct.unpack_from('<HHBBH', self.b, p); out.append((m, x, y, k, z)); p += 8
        return out

    def levels(self, m):
        """[row of 16 bytes] from the level the member starts at; ends where the next member's list begins."""
        t = self.tables['levels'][0]; a = [self.at(t + 4 * k) for k in range(14)]; end = min([x for x in a if x > a[m]] + [0xEBE14]); first = self.b[self.tables['first_levels'][0] + m]
        return [(first + k,) + struct.unpack_from('<4BI5b', self.b, p) for k, p in enumerate(range(a[m], end, 16))]

    def lists(self, m):
        """{list: (known at the start, [(level, spell)])}"""
        out = {}
        for k in range(4):
            p = self.at(self.tables['spell_lists'][0] + 16 * m + 4 * k); q = self.at(self.tables['spells_learnt'][0] + 16 * m + 4 * k); a = []; z = []
            if p:
                while self.b[p] != 0xFF: a.append(self.b[p]); p += 1
            if q:
                while self.b[q] != 0xFF:
                    level = self.b[q]; q += 1
                    while self.b[q]: z.append((level, self.b[q])); q += 1
                    q += 1
            if a or z: out[k] = a, z
        return out

    def shop(self, i):
        p = self.at(self.tables['shops'][0] + 4 * i); kind = self.u(p); out = []; p += 2
        while self.u(p) != 0xFF: out.append(self.u(p)); p += 2
        return kind, out

    # -- maps -------------------------------------------------------------------------------------
    def asset_at(self, i):
        for a, z, t in self.ASSETS:
            if a <= i < z: return self.at(t + 4 * (i - a))

    def asset(self, i, size=0x4000):
        p = self.asset_at(i); return unpack70(self.b, p)[0] if self.b[p] == 0x70 else self.b[p:p + size]

    def place(self, m): return re.sub(r'\s+', ' ', self.text(2327 + m, True)).strip().replace(' - ', ', ') if 0 <= m < 360 else ''

    def layout(self, m):
        """(width, height, [layers of squares], [floors])"""
        h = self.row('maps', m); d = self.asset(h['layout']); w, n = struct.unpack_from('<2H', d); k = w * n; L = [d[4 + k * i:4 + k * i + k] for i in range((len(d) - 4) // k)]
        if h['floor'] in (0, 0xFFFF): return w, n, L, []
        f = self.asset(h['floor']); return w, n, L, [f[k * i:k * i + k] for i in range(len(f) // k)]

    def people(self, m):
        return self.persons(self.row('maps', m)['people'])

    def persons(self, i):
        r = self.row('people', i); p = r['place'] - 0x8000000; out = []
        for k in range(r['count']):
            kind, figure, x, y, way, move, value, speed, place, script = struct.unpack_from('<BBbbBBBBHH', self.b, p + 12 * k)
            out.append({'kind': kind, 'figure': figure, 'x': abs(x), 'y': abs(y), 'floor': 2 if x < 0 and y < 0 else 1, 'way': way, 'move': move, 'value': value, 'speed': speed, 'script': self.goal(0, place, script)[0], 'offset': self.goal(0, place, script)[1]})
        return out

    def chests(self, m):
        r = self.row('chests', self.row('maps', m)['chests']) if self.row('maps', m)['chests'] else {'place': 0, 'count': 0}; out = []
        for k in range(r['count']):
            flag, item, value, tile, layer = struct.unpack_from('<HHIBB', self.b, r['place'] - 0x8000000 + 12 * k); d = {'flag': flag, 'square': 0x20 + k, 'open': tile, 'layer': layer}
            d.update({'gil': value} if item == 0xFFFF else {'item': item, 'formation': value or None}); out.append(d)
        return out

    def doors(self, m, floors=None):
        """[(number, map, x, y, way, name of the place, square when open, layer)] of the doors that stand on the floor of the map (numbers 0x40 and more)."""
        h = self.row('maps', m); p = h['doors'] - 0x8000000
        if not h['doors']: return []
        used = sorted({v for f in (self.layout(m)[3] if floors is None else floors) for v in f if v >= 0x40})
        return [(v,) + struct.unpack_from('<HBBHHBB', self.b, p + 12 * (v - 0x40)) for v in used]

    def encounters(self, m):
        p = self.row('maps', m)['encounters']
        return struct.unpack_from('<8HB', self.b, p - 0x8000000) if p else None

    ENTRANCES = {0: (0xF1E58, 0xF1F70), 1: (0xF1F70, 0xF1FB8), 2: (0xF1FB8, 0xF1FF8), 350: (0xF1FF8, 0xF2038)}     # map -> its list (0x35410, 0x6521C; the Moon's: 0x6DC8CC)
    AREAS = {0: ('encounters_overworld', 5, -13, 8), 1: ('encounters_underworld', 10, 6, 4), 2: ('encounters_moon', 0, 0, 1)}      # table, first square of the grid, columns

    def entrances(self, m):
        """[(x, y, width, height, map, x there, y there, way, name of the place)] of a world: 8 bytes u8 x, y, width, height, u32 row of 0xF2038 (12 bytes)."""
        p, end = self.ENTRANCES.get(m, (0, 0)); out = []
        while p < end and self.b[p]:
            x, y, w, h, i = struct.unpack_from('<4BI', self.b, p); p += 8; out.append((x, y, w, h) + struct.unpack_from('<HBBHH', self.b, 0xF2038 + 12 * i))
        return out

    def area(self, m, x, y):
        """(table, row, chance of 256 a step) of the fights at a square of a world (0x4E748, 0x4E7D4, 0x501AC): fields of 32 by 32 squares."""
        t, dx, dy, n = self.AREAS[m]
        if m == 2: return t, 0, 8
        row = (x - dx & 32 * n - 1) >> 5 | ((y - dy & 32 * n - 1) >> 5) * n; return t, row, self.b[self.tables['rates_overworld'][0] + row] if m == 0 else 8

    def ruins(self, place=0):
        """[(floor, [maps it may be])] of the Lunar Ruins (0) or the Cave of Trials (1): the program shuffles the maps of a pool over its floors when
        the place is entered (0x56860). Records of 24 bytes: u16 1, pool, floors closed by FFFF; or u16 0, map, floor; map FFFF ends."""
        p = (0xEBE44, 0xEC054)[place]; out = {}
        while True:
            w = struct.unpack_from('<12H', self.b, p); p += 24
            if not w[0] and w[1] == 0xFFFF: break
            if w[0]:
                q = self.at(0xEBE14 + 4 * w[1]); pool = []
                while self.u(q) != 0xFFFF: pool.append(self.u(q)); q += 2
                for k in w[2:]:
                    if k == 0xFFFF: break
                    if k: out[k] = pool
            else: out[w[2]] = [w[1]]
        return sorted(out.items())


CHANCE = (43, 43, 43, 43, 32, 32, 16, 4)                                      # of 256: which of the eight formations a fight takes (0xE5598)


def checks(r):
    """[(claim, hits, of)]"""
    out = []; b = r.b; say = lambda *a: out.append(a)
    say('strings closed by 12, not earlier', sum(c[-1] == 12 and 12 not in c[:-1] for c in r.codes), len(r.codes)); known = set(r.letters) | {0, 12}
    say('letters of the strings that are known', sum(c in known or c >= 0x156 for s in r.codes for c in s), sum(map(len, r.codes)))
    S = {i: r.script(i) for i in range(1, r.nscripts + 1)}; at = {i: {a for a, c, _d in q if c is not None} for i, (q, _n) in S.items()}
    lost = sum(c is None for q, _n in S.values() for _a, c, _d in q); area = r.SCRIPTS_END - r._scripts
    say('bytes of the script area that are commands', sum(n for _q, n in S.values()) - lost, area)
    J = [t for i in at for t in r.targets(i)]; say('jumps that land on a command', sum(o in at.get(s, ()) for _a, s, o in J), len(J))
    T = [v for q, _n in S.values() for _a, c, d in q for f, v in d.items() if f == 'text']; say('texts named by scripts that exist', sum(v < len(r.codes) for v in T), len(T))
    A = sorted(r.asset_at(i) for i in range(0x1000, 0x1380)); n = k = 0
    for p, q in zip(A, A[1:]):
        if b[p] == 0x70: n += 1; k += unpack70(b, p)[1] == q
    say('packed map blocks that end where the next begins', k, n)
    maps = [m for m in range(r.count('maps')) if r.row('maps', m)['layout']]; good = 0
    for m in maps:
        w, h, L, F = r.layout(m); f = r.row('maps', m)['flags']; good += bool(L) and len(L) >= 1 + (f >> 1 & 1) and 0 <= len(r.asset(r.row('maps', m)['layout'])) - 4 - w * h * len(L) < 2 and all(len(x) == w * h for x in F)
    say('maps whose layers and floors have their size (one byte may fill up)', good, len(maps)); P = [p for i in range(r.count('people')) for p in r.persons(i)]
    say('people whose script starts at a command', sum(p['offset'] in at.get(p['script'], (0,)) for p in P), len(P))
    F = [e for i in range(r.count('formations')) for e in r.formation(i)]; say('monsters of formations that exist', sum(e[0] < 283 for e in F), len(F))
    A = [(i, r.row('monster_reactions', i)) for i in range(283)]; A = [(i, a) for i, a in A if a['script']]
    say('answers of monsters to a hit that start at a command of their own script', sum(a['script'] == r.row('monster_scripts', i)['script'] and a['place'] in at[a['script']] for i, a in A), len(A))
    say('monsters with a battle script', sum(735 <= r.row('monster_scripts', i)['script'] <= 1030 for i in range(283)), 283)
    C = [c for m in range(r.count('maps')) for c in r.chests(m)]; say('chests with an item, gil or a fight that exist', sum(c.get('gil', 0) < 100000 and c.get('item', 1) < 325 and (c.get('formation') or 0) < 751 for c in C), len(C))
    D = [d for m in maps for d in r.doors(m)]; say('doors to a map that exists', sum(d[1] < r.count('maps') for d in D), len(D))
    E = [e for m in r.ENTRANCES for e in r.entrances(m)]; say('entrances of the worlds that lead to a map', sum(0 < e[4] < r.count('maps') and bool(r.row('maps', e[4])['layout']) for e in E), len(E))
    S = [x for i in range(r.count('shops')) for x in r.shop(i)[1]]; say('goods of shops with a price', sum(r.row('items', x)['price'] > 0 for x in S), len(S))
    return out


def compare(r, s):
    """[(what, equal, of, [(row, field, SNES, Advance)])] against the Super Famicom reader ``s`` (tools/ff4_snes_media.py)."""
    out = []
    def table(what, n, old, new):
        bad = [(i, k, old(i).get(k), v) for i in range(n) for k, v in new(i).items() if old(i).get(k) != v]; out.append((what, n - len({x[0] for x in bad}), n, bad))
    def monster(i):
        m = s.monster(i); d = {k: m[k] for k in ('level', 'hp', 'exp', 'gil', 'magic_power', 'race', 'drop_chance', 'resists', 'weak', 'immune', 'attack_status')}
        for k, t in (('attack', 'attack'), ('defence', 'defence'), ('magic_defence', 'magic_defence')): d[k + '_multiplier'], d[k + '_chance'], d[t] = m[k]
        d['slowest'], d['fastest'] = m['speed']; d.update(zip(('common', 'uncommon', 'rare', 'rarest'), m['drops'])); return d
    def advance(i):
        d = {**r.row('monsters', i), **r.row('monster_drops', i), **r.row('monster_elements', i)}; base = monster(i)
        return {k: v for k, v in d.items() if k in base}
    table('monsters', 224, monster, advance)
    def effect(row):
        d = {'element': 0, 'status': 0}; n = row['element_status']
        if n != 0x7F: p = s.table('element_status')[0] + 3 * n; d = {'element': s.b[p], 'status': s.u(p + 1)}
        return d
    names = ('strength', 'agility', 'vitality', 'wisdom', 'will')
    def gear(i):
        w = s.fields('weapons', i) if i < 97 else s.fields('armour', i - 97); d = {'price': s.price(i), 'race': w['race'], **effect(w)}
        if w['who'] < 32: j = s.fields('equip_sets', w['who'])['jobs']; d['who'] = sum(1 << r.d['bits']['member'].index(n) for k, n in enumerate(s.schema['bitsets']['job'][:14]) if j >> k & 1)
        d.update({'attack': w['attack'], 'hit': w['hit']} if i < 97 else {k: w[k] for k in ('defence', 'evasion', 'magic_defence', 'magic_evasion')}); return d
    def new_gear(i):
        e = r.row('equipment', i); f = r.row('equipment_effects', i); d = {'price': r.row('items', i)['price'], 'race': f['race'], 'element': f['element'], 'status': f['status'], 'who': e['who']}
        d.update({'attack': e['value'], 'hit': e['byte_2']} if i < 97 else {'defence': e['value'], 'evasion': e['byte_2'], 'magic_defence': e['byte_3'], 'magic_evasion': e['byte_4']}); return d
    table('weapons and armour', 176, gear, new_gear); table('prices of the other items', 80, lambda i: {'price': s.price(176 + i)}, lambda i: {'price': r.row('items', 176 + i)['price']})
    def spell(i): w = s.fields('spells', i); return {k: w[k] for k in ('mp', 'power', 'hit', 'casting_time')} | effect(w) | {'one_roll': w['one_roll'], 'targets': w['targets']}
    def new_spell(i): w = r.row('spells', i); return {k: w[k] for k in ('mp', 'power', 'hit', 'casting_time', 'element', 'status')} | {'one_roll': w['flags'] >> 4 & 1}
    table('spells and attacks', 176, spell, new_spell)
    def member(i): w = s.fields('members', i); return {k: w[k] for k in ('level', 'hp', 'mp', 'strength', 'agility', 'vitality', 'wisdom', 'will', 'exp')}
    return out


def show_map(r, m):
    h = r.row('maps', m); print('map %d %s: %s' % (m, r.place(m), ' '.join('%s=%s' % x for x in h.items())))
    if h['layout']: w, n, L, F = r.layout(m); print('  %d x %d squares, %d layers, %d floors' % (w, n, len(L), len(F)))
    for x, y, w, n, to, tx, ty, way, _n in r.entrances(m): print('  entrance at %d, %d (%d x %d) to %d %s at %d, %d' % (x, y, w, n, to, r.place(to), tx, ty))
    for p in r.people(m): print('  person ', ' '.join('%s=%s' % x for x in p.items()))
    for c in r.chests(m): print('  chest  ', '%d gil' % c['gil'] if 'gil' in c else r.name('items', c['item']), c)
    if h['layout']:
        for d in r.doors(m): print('  door    %02X to %d %s at %d, %d %s' % (d[0], d[1], r.place(d[1]), d[2], d[3], r.WAYS[d[4] & 7]))
    e = r.encounters(m)
    if e: print('  fights ', e[:8], 'chance %d of 256 a step' % e[8])


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom'); A.add_argument('--check', action='store_true'); A.add_argument('--tables', action='store_true'); A.add_argument('--table')
    A.add_argument('--text', type=int, nargs='+'); A.add_argument('--script', type=int); A.add_argument('--monster', type=int); A.add_argument('--map', type=int); A.add_argument('--ruins', action='store_true'); A.add_argument('--compare'); A.add_argument('--full', action='store_true', help='with --compare: every difference'); a = A.parse_args(); r = Rom(a.rom)
    if a.check:
        for name, n, of in checks(r): print('%-62s %d of %d' % (name, n, of))
    if a.tables:
        for k, (at, size, n, _f) in r.tables.items(): print('%-24s 0x%06X  %3d x %d' % (k, at, n, size))
    if a.table:
        for i in range(r.count(a.table)):
            base = r.name(a.table, i) if a.table in ('items', 'monsters', 'spells') else ''; print(i, base or '', ' '.join('%s=%s%s' % (k, v, ' (%s)' % w if w else '') for k, (v, w) in r.words(a.table, i).items()))
    if a.text:
        for i in range(a.text[0], (a.text[1] if len(a.text) > 1 else a.text[0]) + 1): print(i, r.text(i).replace('\n', ' / '))
    for i in ([a.script] if a.script else []) + ([r.row('monster_scripts', a.monster)['script']] if a.monster is not None else []):
        if not i: continue
        print('script %d' % i)
        for at, c, w, args in r.listing(i): print('  %4d  %s  %s%s' % (at, '--' if c is None else '%02X' % c, w, ': ' + ', '.join(args) if args else ''))
    if a.map is not None: show_map(r, a.map)
    if a.ruins:
        for k in (0, 1):
            for floor, maps in r.ruins(k): print(('Lunar Ruins', 'Cave of Trials')[k], floor, *maps)
    if a.compare:
        from ff4_snes_media import Media
        for what, n, of, bad in compare(r, Media(a.compare)):
            print('%-28s %d of %d rows equal, %d fields differ' % (what, n, of, len(bad)))
            for x in bad if a.full else bad[:12]: print('   ', *x)
    return 0


if __name__ == '__main__': sys.exit(main())
