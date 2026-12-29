#!/usr/bin/env python3
"""Final Fantasy II of Final Fantasy Origins for PlayStation (USA, 2003): texts, tables, maps and event scripts of the owner's disc.

  python3 -B tools/ff2_psx.py DISC.chd --check                    # what is read whole, with counts
  python3 -B tools/ff2_psx.py DISC.chd --texts places 0 9         # texts of a list (data/ff2_psx.json has them all)
  python3 -B tools/ff2_psx.py DISC.chd --table monsters [--rows 0 9]
  python3 -B tools/ff2_psx.py DISC.chd --formations | --shops | --chests | --party
  python3 -B tools/ff2_psx.py DISC.chd --map 1                    # who stands on a map, its ways, its battles
  python3 -B tools/ff2_psx.py DISC.chd --script 543               # an event in words
  python3 -B tools/ff2_psx.py DISC.chd --against CARTRIDGE.wsc    # every row that differs from the WonderSwan Color
  python3 -B tools/ff2_psx.py DISC.chd --unpack DIR               # the 1,548 files of DATA.BIN and the program, for work with a disassembler

DISC is a .chd, or a folder that holds the disc's files. Reads the owner's files; --unpack alone writes. The data are those of the WonderSwan
Color's program in other forms, so this reader builds on ff2_wsc.py. Places and notes: data/ff2_psx.json; evidence: docs/games/ff2-psx.md."""
import argparse, collections, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff2_wsc
from ff1_psx import Files
from ff2_wsc import SIZES, STOPS, TESTS
with open(os.path.join(HERE, '..', 'data', 'ff2_psx.json'), encoding='utf-8') as f: BOOK = json.load(f)
WAYS = {'to a map': 0xFF01, 'door': 0xFF00}


def members(b, p=0):
    """[bytes] of an archive PK02."""
    if b[p:p + 4] != b'PK02': raise ValueError('no archive at %X' % p)
    n = struct.unpack_from('<I', b, p + 4)[0]; return [b[p + a:p + a + z] for a, z in (struct.unpack_from('<2I', b, p + 12 + 8 * i) for i in range(n))]



def alike(rom, op, v):
    """What a command does, the same list for either version: without places in the script, with the numbers of the WonderSwan Color, and
    times in sixtieths of a second (that one counts 75 pictures a second). ``rom``: whose command it is."""
    F = BOOK['from_wsc']; here = isinstance(rom, Disc); out = []
    if here and not BACK: BACK.update({('line', rom.wsc_line(i)): i for i in range(930)}); BACK.update({('script', rom.wsc_script(i)): i for i in [*range(541), *range(0x8000, 0x80C4)]}); BACK.update({('effect', a): b for a, b in F['effects']})
    own = lambda kind, x: BACK.get((kind, x), 'here %d' % x) if here else x
    for k, (c, x) in enumerate(zip(rom.book['commands']['%02X' % op]['args'], v)):
        if c == 'j': continue
        if c in 'vf': x = rom.wsc_value(x) or 'here %d' % x if here else x
        elif c == 's': x = own('script', x)
        elif op in (0x05, 0x5D) and k == 0: x = own('line', x)
        elif op == 0x92 and k: x = own('effect', x)
        elif op == 0x04: x = x if here or x < 3 else x * 4 // 5
        elif op in (0xA4, 0xA5): x &= 31                  # there the numbers start at 32
        elif op == 0x88 and k == 1: continue              # a place in the colours there
        elif c == 'w' and here and op not in (0x2D, 0x81): x = F['buttons'].get(str(x), x)
        out.append(x)
    return [op, *out]


BACK = {}


def same_scripts(d, w):
    """[(script there, its commands there, here)] of all that both versions have, each command as ``alike`` gives it."""
    S = d.scripts(); out = []
    for group, add in (('field', 0), ('people', 0x8000)):
        base = ff2_wsc.at(ff2_wsc.BOOK['scripts'][group]['at']) & ~0xFFFF
        for i, p in enumerate(w.scripts(group)):
            j = d.wsc_script(add + i)
            if j is None: continue
            a, b = w.walk(base, [p])[0], d.walk(S[j], [0])[0]; out.append((add + i, [alike(w, *a[x][:2]) for x in sorted(a)], [alike(d, *b[x][:2]) for x in sorted(b)]))
    return out

class Disc(ff2_wsc.Rom):
    """The tables, texts, maps and scripts under the names of ff2_wsc.Rom. ``b`` are the event scripts."""
    book = {**ff2_wsc.BOOK, 'commands': {**ff2_wsc.BOOK['commands'], **BOOK['commands']}}

    def __init__(self, path):
        self.files = Files(path); names = self.files.names(); D = BOOK['directory']
        if BOOK['serial'] not in names or BOOK['data'] not in names: raise ValueError('not Final Fantasy Origins (USA)')
        self.start = self.files.read(BOOK['start']); head = self.files.read(BOOK['data'], 0, 16384); self.places = [struct.unpack_from('<2I', head, D['at'] + 8 * i) for i in range(D['count'])]; self.known = True; self._files = {}; self._acts = None
        self.letters = {int(k, 16): v for k, v in BOOK['letters'].items()}; self.menu = self.letters; self.more = {int(k, 16): v[0] for k, v in BOOK['codes'].items()}
        self.b = self.file(BOOK['scripts']['file']); self.strings = self.file(BOOK['texts']['file']).split(b'\xff')[:-1]; self._maps = None

    def file(self, i):
        """The bytes of file ``i`` of DATA.BIN."""
        if i not in self._files:
            a, n = self.places[i]; self._files[i] = self.files.read(BOOK['data'], 2048 * (a - BOOK['directory']['first_sector']), n) if n else b''
            if len(self._files) > 40: self._files.pop(next(iter(self._files)))
        return self._files[i]

    def place(self, m, *_): return self.string(self.row('map_place', m)['text']) if m < 344 else ''

    def spot(self, where):
        """(bytes, offset) of a place such as 'START 85054' or '3 3D5E4'."""
        name, offset = where.split(' '); return self.start if name == 'START' else self.file(int(name)), int(offset, 16)

    # ---- texts
    def string(self, i): return self.words(self.strings[i]).strip()

    def words(self, raw, talk=True):
        out = []; i = 0
        while i < len(raw):
            c = raw[i]; i += 1; n = self.more.get(c, 0)
            if n: out.append('<%02X %s>' % (c, raw[i:i + n].hex().upper())); i += n
            else: out.append(self.letters.get(c, '<%02X>' % c))
        return ''.join(out)

    def words_only(self, raw):
        """The bytes of a text without what its codes carry."""
        out = []; i = 0
        while i < len(raw): out.append(raw[i]); i += 1 + self.more.get(raw[i], 0)
        return out

    def text(self, name, i):
        first, count, *_ = BOOK['texts']['lists'][name]
        if not 0 <= i < count: raise IndexError('%s %d' % (name, i))
        return self.string(first + i)

    def name(self, i): return self.text('monsters', i - 256) if 256 <= i < 384 else self.text('acts', i - 384) if i >= 384 else self.text('names', i) if i < 241 else self.text('keywords', i - 241)

    def line(self, i): return self.string(i) if i < len(self.strings) else '?'

    @staticmethod
    def wsc_line(i):
        """The number here of line ``i`` of the WonderSwan Color, None for the two that have none."""
        return next((i + add for a, z, add in BOOK['from_wsc']['lines'] if a <= i <= z), None)

    @staticmethod
    def wsc_script(i):
        """The number here of a script of the WonderSwan Color, from 8000 on those of people; None for one that was left out."""
        return BOOK['scripts']['people'] + (i & 0x7FFF) if i & 0x8000 else next((i + add for a, z, add in BOOK['from_wsc']['scripts'] if a <= i <= z), None)

    @classmethod
    def wsc_rewritten(cls, i):
        """The same, with the scripts that were written anew for the disc: found by their place in the row, by what calls them and by their lines."""
        n = cls.wsc_script(i); return n if n is not None else next((i + add for a, z, add in BOOK['from_wsc']['rewritten'] if a <= i <= z), None)

    @staticmethod
    def wsc_value(n):
        """Where the WonderSwan Color keeps value ``n`` of the scripts, None when it has none."""
        return next((int(at, 16) + 2 * (n - a) for a, z, at in BOOK['from_wsc']['values'] if a <= n <= z), None)

    # ---- tables
    def count(self, table): return BOOK['tables'][table]['count']

    def row(self, table, i):
        t = BOOK['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        b = self.record(table, i); p = 0; out = {}
        for f, k, *_ in t['fields']: n = SIZES[k]; out[f] = int.from_bytes(b[p:p + n], 'little'); p += n
        return out

    def named(self, table, i): f = BOOK['tables'][table].get('from'); return '' if not f else self.text('monsters', i) if f[0] == 'monsters' else self.name(f[1] + i) if f[1] + i < 414 else ''

    def acts(self, i):
        """(the four monsters' records, their eight acts) as formation ``i`` keeps them."""
        F = BOOK['formation']; b = self.file(F['first'] + i); return [b[F['monsters'] + 26 * k:F['monsters'] + 26 * k + 26] for k in range(4)], [b[F['acts'] + 8 * k:F['acts'] + 8 * k + 8] for k in range(4)]

    def record(self, table, i):
        """The bytes of a row."""
        t = BOOK['tables'][table]
        if table == 'acts': return self.acts_rows().get(i, bytes(8))
        if table == 'monsters': return members(self.file(BOOK['pictures']['monsters'] + i))[1]
        if table == 'formations': b, p = self.file(BOOK['formation']['first'] + i), BOOK['formation']['record']
        else: b, p = self.spot(t['at']); p += t['size'] * i + (t['gap'][1] if 'gap' in t and i >= t['gap'][0] else 0)
        return b[p:p + t['size']]

    def acts_rows(self):
        """{row of the acts that monsters name: its eight bytes}, gathered from the formations."""
        if self._acts is None:
            self._acts = {}
            for i in range(self.count('formations')):
                for m, a in zip(*self.acts(i)):
                    if any(m) and m[3] != 0xFF: self._acts.setdefault(m[3], a)
        return self._acts

    def shop(self, i): r = self.row('shops', i); return self.string(r['heading']), [(r['thing_%d' % k], self.price(r['price_%d' % k])) for k in range(4) if r['thing_%d' % k]]

    def member(self, i):
        t = BOOK['tables']['party']; b, p = self.spot(t['at']); m = b[p + t['size'] * i:p + t['size'] * (i + 1)]; w = lambda a: m[a] | m[a + 1] << 8
        return {'who': m[0] & 15, 'name': self.text('members', m[0] & 15), 'left_handed': bool(m[0] & 0x80), 'front_row': not m[0] & 0x40, 'hp': w(10), 'most_hp': w(12), 'mp': w(14), 'most_mp': w(16), **{k: m[18 + n] for n, k in enumerate(('strength', 'agility', 'stamina', 'intelligence', 'spirit', 'magic_power'))},
                'right': m[27], 'left': m[28], 'head': m[29], 'body': m[30], 'arms': m[31], 'things': [x for x in m[32:34] if x], 'spells': [(x, m[83 + 2 * k]) for k, x in enumerate(m[50:66]) if x], 'weapons': {k: v for k, v in sorted((W, m[67 + 2 * k]) for k, W in enumerate(t['weapons'])) if v > 1}, 'evasion': m[115] + 1, 'magic_defence': m[117] + 1}

    # ---- maps
    def maps(self):
        """{map: [(file, bytes of its first member, place of the map there)]}"""
        if self._maps is None:
            self._maps = {}; M = BOOK['maps']
            for n in range(M['count']):
                b = members(self.file(M['first'] + n))[0]
                for q in struct.unpack_from('<%dI' % struct.unpack_from('<I', b, 16)[0], b, 20): self._maps.setdefault(struct.unpack_from('<H', b, q)[0], []).append((M['first'] + n, b, q))
        return self._maps

    def header(self, m, which=0):
        file, b, p = self.maps()[m][which]; number, w, h, kind, song = struct.unpack_from('<3H2B', b, p); moving, rectangles, ways, colours = struct.unpack_from('<4H', b, p + 24)
        return dict(file=file, at=p, width=w, height=h, kind=kind, song=song, grounds=list(b[p + 8:p + 24]), moving=moving, rectangles=rectangles, ways=ways, colours=(colours >> 6) - 241, numbers=struct.unpack_from('<16H', b, p + 32), layers=struct.unpack_from('<3I', b, p + 64))

    def squares(self, b, p):
        """([pairs of numbers], place behind) of a layer."""
        each, size, n, long = struct.unpack_from('<4I', b, p); p += 16
        if each != 4 or size not in (1, 2): raise ValueError('no layer at %X' % (p - 16))
        N = b[p:p + n] if size == 1 else struct.unpack_from('<%dH' % n, b, p); p += n * size; L = [struct.unpack_from('<2H', b, p + 4 * k) for k in range(long // 4)]; return [L[k] for k in N], p + long

    def layer(self, m, name, which=0):
        """(rows of squares, place behind); the world has no upper layer: its one layer stands second."""
        H = self.header(m, which); b = self.maps()[m][which][1]; at = H['layers'][{'lower': 0, 'upper': 1, 'does': 2}[name]]
        if name != 'does' and not H['layers'][0]: at = H['layers'][1] if name == 'lower' else 0
        if not at: return [[0] * H['width'] for _ in range(H['height'])], 0
        N, end = self.squares(b, at); v = [x for pair in N for x in (pair[::-1] if name == 'does' else pair)]; w = H['width']; return [v[w * y:w * y + w] for y in range(H['height'])], end

    def people(self, m, which=0):
        """As ff2_wsc.Rom.people, the script as a number of this disc."""
        b = members(self.file(self.maps()[m][which][0]))[1]; P = dict(struct.unpack_from('<2I', b, 4 + 8 * k) for k in range(struct.unpack_from('<I', b, 0)[0])); p = P.get(m); out = []; none = lambda v: None if v == 0xFFFF else v
        if p is None: return [], None
        while b[p:p + 4] != b'\xff' * 4: r = struct.unpack_from('<2H8BH', b, p); out.append((None if r[0] & 255 == 255 else r[0] & 255, none(r[1]), *r[2:10], none(r[10]))); p += 14
        return out, p + 4

    def ways(self, m, which=0):
        """([(kind, x, y, what, value, place)], place behind)"""
        H = self.header(m, which); b = self.maps()[m][which][1]; p = H['at'] + 76 + 24 * H['moving'] + 12 * H['rectangles']; out = []
        for k in range(H['ways']): kind, _, x, y, what, value, there, _ = struct.unpack_from('<4B4H', b, p + 12 * k); out.append((kind, x, y, BOOK['maps']['ways'].get(str(what), str(what)), value, there))
        return out, p + 12 * H['ways']

    # ---- event scripts
    def scripts(self, group=None): S = BOOK['scripts']; return [S['data'] + v for v in struct.unpack_from('<%dI' % S['count'], self.b, 4)]

    def told(self, op, v):
        k = self.book['commands']['%02X' % op]['args']; s = self.book['commands']['%02X' % op]['name']; flag = lambda f, n: 'flag %d' % n if f == 127 else 'flag %d of %d' % (n, f)
        if op == 0x0F: return ('set ' if v[0] else 'clear ') + flag(v[1], v[2])
        if op == 0x36: return 'if %s is %s, to %04X' % (flag(v[1], v[2]), 'set' if v[0] else 'clear', v[3])
        if op in (0x01, 0x02, 0x03, 0x1E, 0x1F, 0x20): return '[%d] %s %s' % (v[0], ('=', '+=', '-=')[op - (1 if op < 4 else 0x1E)], '%d' % v[1] if op < 4 else '[%d]' % v[1])
        if op in (0x29, 0x2A): return 'if [%d] %s %s, to %04X' % (v[0], TESTS.get(v[1], '?%d' % v[1]), '%d' % v[2] if op == 0x29 else '[%d]' % v[2], v[3])
        if op in (0x05, 0x5D, 0x41, 0x42, 0x43, 0x30): return super().told(op, v)
        return s + (' ' + ', '.join('%04X' % x if c == 'j' else str(x) for c, x in zip(k, v)) if v else '')


# ------------------------------------------------------------------ checks and comparison
def scripts_read(d):
    """({place: (number, values, next)}, places that cannot be read, bytes read in two ways, [(first, behind the last)] of what no script reaches)"""
    seen = {}; bad = []; S = d.scripts()
    for s in S:
        for p, (op, v, q) in d.walk(s, [0])[0].items(): seen[s + p] = op, v, s + q
        bad += [(s, *x) for x in d.walk(s, [0])[2]]
    cover = collections.Counter(x for p, v in seen.items() for x in range(p, v[2])); rest = []; p = S[0]
    while p < len(d.b):
        if cover[p]: p += 1; continue
        q = p
        while q < len(d.b) and not cover[q]: q += 1
        rest.append((p, q)); p = q
    return seen, bad, sum(c > 1 for c in cover.values()), rest


def fills(d, p, q):
    try:
        while p < q: p = d.command(0, p)[4]
    except (ValueError, IndexError): return False
    return p == q


def checks(d):
    out = []; P = d.places; sectors = lambda n: (n + 2047) // 2048
    L = sorted(x for x in P if x[1]); out.append(('files of DATA.BIN that are not empty and begin on the sector behind another', sum(b[0] == a[0] + sectors(a[1]) for a, b in zip(L, L[1:])), len(L) - 1))
    good = n = 0
    for i in range(len(P)):
        b = d.file(i)
        if b[:4] == b'PK02': n += 1; e = [struct.unpack_from('<2I', b, 12 + 8 * k) for k in range(struct.unpack_from('<I', b, 4)[0])]; good += all(x + z <= y < x + z + 4 for (x, z), (y, _) in zip(e, e[1:])) and e[-1][0] + e[-1][1] <= len(b) < sum(e[-1]) + 4
    out.append(('archives whose members follow one another to their end', good, n))
    known = sum(not any(c not in d.letters and c not in d.more for c in d.words_only(s)) for s in d.strings); out.append(('texts in known letters (six of the menu have others)', known, len(d.strings) - 6))
    M = d.maps(); lists = [(m, k) for m, v in M.items() for k in range(len(v))]; good = ends = 0
    for m, k in lists:
        H = d.header(m, k); b = M[m][k][1]; L = [d.squares(b, a) for a in H['layers'] if a]; good += all(2 * len(x) == H['width'] * H['height'] for x, _ in L); e = d.ways(m, k)[1]; ends += e == len(b) or e in [x[2] for v in M.values() for x in v if x[0] == H['file']]
    out.append(('layers of %d maps (%d with the areas that repeat them) that fill their maps' % (len(M), len(lists)), good, len(lists))); out.append(('lists of ways that end where the next map begins', ends, len(lists)))
    ways = [w for m in M for w in d.ways(m)[0]]; out.append(('ways to a map that is there', sum(w[4] & 0x3FFF in M for w in ways if w[3] == 'to a map'), sum(w[3] == 'to a map' for w in ways))); out.append(('chests with a row of contents', sum(d.chest(w[4])[0] in ('gil', 'thing', 'guarded') for w in ways if w[3] == 'chest'), sum(w[3] == 'chest' for w in ways)))
    who = [p for m in M for p in d.people(m)[0]]; out.append(('people whose script is there', sum(p[10] is None or p[10] < BOOK['scripts']['count'] for p in who), len(who)))
    seen, bad, twice, rest = scripts_read(d); out.append(('places of the scripts that cannot be read, of %d commands (the jump of script 89 that lands two bytes early)' % len(seen), len(bad), 1)); out.append(('and bytes read in two ways, from the same jump', twice, 9)); out.append(('gaps between them that are commands to the last byte', sum(fills(d, *x) for x in rest), len(rest)))
    out.append(('shops with a name and a price for all goods', sum(all(v and d.name(t) for t, v in d.shop(i)[1]) for i in range(28)), 28))
    good = 0
    for i in range(128):
        r = d.row('formations', i); rec, acts = d.acts(i); good += all(rec[k] == members(d.file(150 + r['monster_%d' % k]))[1] for k in range(4) if r['monster_%d' % k] != 0xFF)
    out.append(('formations whose monsters are those of the list of monsters', good, 128)); return out


def against(d, w):
    """[(table, number, name, field, on the WonderSwan Color, here)] of every row that differs; ``w`` a Rom of ff2_wsc.py."""
    out = []; same = lambda t, i, x, y, name='': out.extend((t, i, name, k, x[k], y[k]) for k in x if k in y and x[k] != y[k])
    for t in ('weapons', 'armour', 'uses', 'spells', 'ranks', 'rewards', 'gil', 'groups', 'world_zones', 'ready_first', 'prices', 'sales', 'monsters', 'formations', 'map_chance', 'map_group'):
        for i in range(d.count(t)): same(t, i, w.row(t, i), d.row(t, i), d.place(i) if t.startswith('map') else d.named(t, i))
    acts = {}
    for i in range(128):
        for k in range(4): acts.setdefault(d.row('formations', i)['monster_%d' % k], d.acts(i)[1][k])
    for i in range(128):
        r = w.row('monsters', i)['acts']; a = bytes(8) if r == 0xFF else bytes(w.row('acts', r).values())
        if i in acts and acts[i] != a and r != 0xFF: out.append(('acts', i, d.name(256 + i), 'acts', a.hex(), acts[i].hex()))
    for i in range(256):
        if w.chest(i) != d.chest(i): out.append(('chests', i, '', 'what is in it', w.chest(i), d.chest(i)))
    for i in range(28):
        if w.shop(i)[1] != d.shop(i)[1]: out.append(('shops', i, '', 'goods', w.shop(i)[1], d.shop(i)[1]))
    for i in range(10): same('party', i, {k: v for k, v in w.member(i).items() if k != 'name'}, d.member(i), d.member(i)['name'])
    number = {v: k for k, v in (('chest', 0x4B), ('door', 0xFF00), ('to a map', 0xFF01), ('person 195', 0x80C3))}
    for m in sorted(d.maps()):
        name = d.place(m); x, y = w.header(m), d.header(m)
        if x['song'] != y['song']: out.append(('maps', m, name, 'song', x['song'], y['song']))
        if m:
            a, c = w.layer(m, 'does')[0], d.layer(m, 'does')[0]; n = sum(p != q for r, s in zip(a, c) for p, q in zip(r, s))
            if n: out.append(('maps', m, name, 'squares that do something else', 0, n))
        a = [tuple(None if v is None else 542 + (v & 0x7FFF) if k == 10 else v for k, v in enumerate(p)) for p in w.people(m)[0]]; c = d.people(m)[0]
        if [p[1:] for p in a] != [p[1:] for p in c]: out.append(('maps', m, name, 'people', len(a), len(c)))
        a = collections.Counter((k, x, y, number.get(s, 'script %02X' % s), v if s != 0xFF00 else 0, p if s != 0xFF00 else 0) for k, x, y, s, v, p in w.ways(m)[0]); c = collections.Counter(d.ways(m)[0]); a, c = a - c, c - a
        doors = sum(n for x, n in c.items() if x[3] == 'door')
        if a or sum(c.values()) > doors: out.append(('maps', m, name, 'ways', sorted(a), sorted(x for x in c if x[3] != 'door')))
        elif doors: out.append(('maps', m, name, 'doors more', 0, doors))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc'); p.add_argument('--check', action='store_true')
    p.add_argument('--texts', nargs=3, metavar=('LIST', 'FIRST', 'LAST')); p.add_argument('--table', choices=sorted(BOOK['tables'])); p.add_argument('--rows', nargs=2, type=int)
    for k in ('formations', 'shops', 'chests', 'party'): p.add_argument('--' + k, action='store_true')
    p.add_argument('--map', type=int); p.add_argument('--script', type=int); p.add_argument('--against', metavar='CARTRIDGE'); p.add_argument('--unpack', metavar='DIR'); a = p.parse_args(); d = Disc(a.disc)
    if a.check:
        for what, x, y in checks(d): print('%-100s %d of %d' % (what, x, y))
    if a.texts:
        for i in range(int(a.texts[1]), int(a.texts[2]) + 1): print(i, d.text(a.texts[0], i).replace('\n', ' / '))
    if a.table:
        lo, hi = a.rows or (0, d.count(a.table) - 1)
        for i in range(lo, hi + 1): print(i, d.named(a.table, i), d.member(i) if a.table == 'party' else d.row(a.table, i))
    if a.formations:
        for i in range(128): print(i, *(('  or  ' if o else '') + ', '.join('%s %d to %d' % (d.monster(m), x, y) for m, x, y in d.formation(i, o)) for o in (False, True)), '| nobody runs' if d.row('formations', i)['no_running'] else '')
    if a.shops:
        for i in range(28): k, s = d.shop(i); print(i, k, ', '.join('%s %d' % (d.name(t), v) for t, v in s))
    if a.chests:
        for i in range(256): k, v = d.chest(i); print(i, '%d gil' % v if k == 'gil' else d.name(v) + (' (guarded)' if k == 'guarded' else ''))
    if a.party:
        for i in range(10): print(i, d.member(i))
    if a.map is not None:
        h = d.header(a.map); print(a.map, d.place(a.map), 'file %d, song %d, chance %d, group %d' % (h['file'], h['song'], *d.chance(a.map)))
        for q in d.people(a.map)[0]: print('person at %d, %d: look %s, flag %s, script %s' % (q[4], q[5], q[0], q[1], q[10]))
        for k, x, y, s, v, w in d.ways(a.map)[0]: print('at %d, %d: %s' % (x, y, 'to map %d at %d, %d' % (v & 0x3FFF, w >> 8, w & 255) if s == 'to a map' else 'chest %d: %s' % (v, d.chest(v)) if s == 'chest' else '%s %d' % (s, v)), 'kind %d' % k)
    if a.script is not None:
        for q, (op, v, _) in sorted(d.walk(d.scripts()[a.script], [0])[0].items()): print('%04X  %s' % (q, d.told(op, v)))
    if a.against:
        found = against(d, ff2_wsc.Rom(a.against))
        for x in found: print(*x)
        print(len(found), 'differences', dict(collections.Counter(x[0] if x[0] != 'maps' else x[3] for x in found)))
        same = same_scripts(d, ff2_wsc.Rom(a.against)); print('%d of %d scripts do the same, command by command' % (sum(x == y for _, x, y in same), len(same)))
    if a.unpack:
        os.makedirs(a.unpack, exist_ok=True)
        with open(os.path.join(a.unpack, 'START.bin'), 'wb') as f: f.write(d.start)
        for i in range(len(d.places)):
            with open(os.path.join(a.unpack, '%04d.bin' % i), 'wb') as f: f.write(d.file(i))


if __name__ == '__main__': main()
