"""Final Fantasy II in Final Fantasy I & II: Dawn of Souls (Game Boy Advance, USA): texts, tables, maps, event scripts.

    python3 tools/ff2_gba.py CARTRIDGE --check                  what the page claims, counted
    python3 tools/ff2_gba.py CARTRIDGE --texts 700 720          messages by number
    python3 tools/ff2_gba.py CARTRIDGE --table monsters --rows 0 3 | --shops | --formations
    python3 tools/ff2_gba.py CARTRIDGE --map 1 | --script 543   a map in words, a script
    python3 tools/ff2_gba.py CARTRIDGE --against DISC           every difference to Final Fantasy Origins (PlayStation)

The game stands on the data of the PlayStation: rows, maps and scripts keep its numbers, new ones follow. Places are in
data/ff2_gba.json, names of commands in data/ff2_wsc.json and data/ff2_psx.json. Read-only; standard library only."""
import argparse, collections, json, os, struct, sys, unicodedata, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_psx
from ff2_wsc import SIZES
from ff4_gba import unpack70

with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff2_gba.json'), encoding='utf-8') as f: BOOK = json.load(f)
LETTERS = {int(k, 16): v for k, v in {**ff2_psx.BOOK['letters'], **BOOK['texts']['letters']}.items()}
WAYS = {**ff2_psx.BOOK['maps']['ways'], **BOOK['ways_new']}
CODES = {int(k, 16): v[1] for k, v in BOOK['texts']['codes'].items()}


class Rom(ff2_psx.Disc):
    """The tables, texts, maps and scripts under the names of ff2_psx.Disc."""

    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        if len(data) != BOOK['size'] or data[0xA0:0xB0] != (BOOK['title'] + BOOK['code']).encode(): raise ValueError('not Final Fantasy I & II: Dawn of Souls (USA)')
        self.b = data; self.known = '%08x' % zlib.crc32(data) == BOOK['crc32']; self._scripts = None

    def u4(self, p): return struct.unpack_from('<I', self.b, p)[0]

    def link(self, p):
        v = self.u4(p)
        if not 0x8000000 <= v < 0x8000000 + len(self.b): raise ValueError('no pointer at %X' % p)
        return v - 0x8000000

    # ---- texts
    def row_of_words(self, i): return self.link(int(BOOK['texts']['rows'], 16) + 4 * i)

    def codes_of(self, i):
        """[letter or (code, value)] of message ``i``, with the rows it takes in."""
        T = BOOK['texts']
        if not 0 <= i < T['count']: raise IndexError('message %d' % i)
        p = int(T['words'], 16) + 2 * self.u(int(T['index'], 16) + 2 * i); out = []; back = []
        while True:
            c = self.u(p); p += 2
            if c == 0x80FF:
                if not back: return out
                p = back.pop(); continue
            if c == 0x80FA: back.append(p + 2); p = self.row_of_words(self.u(p)); continue
            if c & 0x8000: n = CODES[c & 0xFF]; out.append((c & 0xFF, self.u(p) if n else None)); p += 2 * n
            else: out.append(c)

    def string(self, i):
        plain = {(0xF0, None): '\n', (0xF9, None): ' '}; out = []
        for x in self.codes_of(i): out.append(LETTERS.get(x, '<%02X>' % x) if isinstance(x, int) else plain.get(x, '<%02X%s>' % (x[0], '' if x[1] is None else ' %d' % x[1])))
        return ''.join(out)

    def wide(self, p):
        """A name in Shift-JIS with wide letters."""
        q = p
        while self.b[q]: q += 1
        return unicodedata.normalize('NFKC', self.b[p:q].decode('shift_jis', 'replace')).strip()

    def names(self, which, i): t = BOOK['names'][which]; return self.wide(self.link(int(t['at'], 16) + 4 * i)) if 0 <= i < t['count'] else '?'

    def text(self, name, i):
        """Entry ``i`` of a list: those of BOOK['texts']['lists'], the lists of names, or the forty 'spells'."""
        if name == 'spells': return self.names(*(('white', i - 20) if i >= 20 else ('black', i)))
        if name in BOOK['names']: return self.names(name, i)
        first, count, *_ = BOOK['texts']['lists'][name]
        if not 0 <= i < count: raise IndexError('%s %d' % (name, i))
        return self.string(first + i)

    def place(self, m, *_): return self.string(self.row('map_place', m)['text']).replace('\n', ' ') if 0 <= m < self.count('map_place') else ''

    def name(self, i): return self.names('things', i)

    def monster(self, i): return self.names('monsters', i)

    # ---- tables
    def count(self, table): return BOOK['tables'][table]['count']

    def record(self, table, i): t = BOOK['tables'][table]; p = int(t['at'], 16) + t['size'] * i; return self.b[p:p + t['size']]

    def row(self, table, i):
        if not 0 <= i < self.count(table): raise IndexError('%s %d' % (table, i))
        b = self.record(table, i); p = 0; out = {}
        for f, k in BOOK['tables'][table]['fields']: n = SIZES[k]; out[f] = int.from_bytes(b[p:p + n], 'little'); p += n
        return out

    def named(self, table, i): t = BOOK['tables'][table]; f = t.get('from'); return self.name(t['new'][str(i)]) if str(i) in t.get('new', ()) else '' if not f else self.monster(i) if f == 'monsters' else self.name(f[1] + i) if f[1] + i < BOOK['names']['things']['count'] else ''

    def price(self, i): return self.row('prices', i)['gil']

    def sale(self, i): return self.row('sales', i)['gil'] if 16 <= i < self.count('sales') else 0

    def shop(self, i): r = self.row('shops', i); return r['keeper'], [(r['thing_%d' % k], self.price(r['price_%d' % k])) for k in range(4) if r['thing_%d' % k]]

    # ---- maps
    def maps(self): return range(BOOK['maps']['count'])

    def header(self, m, which=0):
        M = BOOK['maps']; H = struct.unpack_from('<42H', self.b, int(M['at'], 16) + M['size'] * m)
        return dict(pictures=H[:16], colours=H[16:32], squares=H[32], lower=H[33], upper=H[34], does=H[35], moving=H[36], song=H[37] & 255, kind=H[37] >> 8, ground=H[38] >> 8, people=H[39], ways=H[40], width=M['side'], height=M['side'])

    def listed(self, name, i): return self.link(int(BOOK['maps'][name], 16) + 4 * i)

    def packed(self, p): got = unpack70(self.b, p); return got[0] if isinstance(got, tuple) else got

    def layer(self, m, name, which=0):
        """Rows of squares. A number with 8000 is the layer of an older map, drawn with other pictures. The world is kept in another way."""
        if not m: return self.world(name), None
        H = self.header(m); b = self.packed(self.listed(name, H[name] & 0x7FFF)); w = H['width']; v = struct.unpack('<%dH' % (len(b) // 2), b)
        if name == 'does': v = [v[k ^ 1] for k in range(len(v))]
        return [list(v[w * y:w * y + w]) for y in range(H['height'])], None

    def member_bytes(self, i): P = BOOK['party']; p = int(P['at'], 16) + P['size'] * i; return self.b[p:p + P['size']]

    def member(self, i):
        """A member as he joins, under the names of ff2_psx.Disc.member; levels as they stand here."""
        m = self.member_bytes(i); w = lambda a: m[a] | m[a + 1] << 8; who = m[0] & 15; worn = dict(zip(('right', 'left', 'head', 'body', 'arms'), m[0x23:0x28]))
        return {'who': who, 'name': self.member_name(who), 'left_handed': bool(m[0] & 0x80), 'front_row': not m[0] & 0x40, 'hp': w(0x12), 'most_hp': w(0x14), 'mp': w(0x16), 'most_mp': w(0x18), **dict(zip(('strength', 'agility', 'stamina', 'intelligence', 'spirit', 'magic_power'), m[0x1A:0x20])), **worn,
                'things': [x for x in m[0x28:0x2A] if x], 'spells': [(x, m[0x5B + 2 * k]) for k, x in enumerate(m[0x3A:0x4A]) if x], 'weapons': {k: v for k, v in sorted((W, m[0x4B + 2 * n]) for n, W in enumerate(ff2_psx.BOOK['tables']['party']['weapons'])) if v > 1}, 'evasion': m[0x7B] + 1, 'magic_defence': m[0x7D] + 1}

    def member_name(self, who): return self.wide(self.link(int(BOOK['party']['names'], 16) + 4 * who)) if who < 11 else '?'

    def song_entry(self, m):
        """The entry of the list of songs that a map plays, None where the older number has no partner there."""
        return dict(map(tuple, BOOK['sound']['older']['FF2'])).get(self.header(m)['song'])

    def world(self, name):
        """256 rows of 256 squares: ``lower`` and ``upper`` as numbers of the list of squares, ``does`` as the bits of the older versions."""
        W = BOOK['maps']['world']; n = W['side']
        if name != 'does':
            at, half = int(W[name], 16), name == 'lower'; v = struct.unpack_from('<%dH' % (n * n), self.b, int(W['layer'], 16)); of = [self.u(at + 2 * k) for k in range(max(x >> 8 if half else x & 255 for x in v) + 1)]
            return [[of[x >> 8 if half else x & 255] for x in v[n * y:n * y + n]] for y in range(n)]
        rows = [[0] * n for _ in range(n)]
        for i in range(256):
            p = self.link(int(W['does'], 16) + 12 * i + 8); k = self.b[p]; names = struct.unpack_from('<%dH' % (k + 1), self.b, p + 1); half = self.b[p + 3 + 2 * k:p + 131 + 2 * k]
            c = [names[x] for b in half for x in (b & 15, b >> 4)] if k else [names[0]] * 256
            for y in range(16): rows[i // 16 * 16 + y][i % 16 * 16:i % 16 * 16 + 16] = c[16 * y:16 * y + 16]
        return rows

    def people(self, m, which=0):
        """([(look, who, row of colours, stands, x, y, pose, way, picture, how he walks, script)], place behind) as on the PlayStation."""
        p = int(BOOK['maps']['people'], 16) + 8 * self.header(m)['people']; q, n = self.link(p), self.b[p + 4]; out = []; none = lambda v: None if v == 0xFFFF else v
        for k in range(n): r = struct.unpack_from('<8H2BH', self.b, q + 20 * k); out.append((None if r[0] & 255 == 255 else r[0], none(r[1]), *r[2:10], none(r[10])))
        return out, q + 20 * n

    def ways(self, m, which=0):
        p = int(BOOK['maps']['ways'], 16) + 8 * self.header(m)['ways']; q, n = self.link(p), self.b[p + 4]; out = []
        for k in range(n): kind, _, x, y, what, value, there, _ = struct.unpack_from('<4B4H', self.b, q + 12 * k); out.append((kind, x, y, WAYS.get(str(what), str(what)), value, there))
        return out, q + 12 * n

    # ---- event scripts
    def scripts(self, group=None):
        if self._scripts is None:
            S = BOOK['scripts']; at = int(S['at'], 16); n = self.u4(at); self._scripts = [at + 4 + 4 * n + self.u4(at + 4 + 4 * i) for i in range(n)]
        return self._scripts

    @staticmethod
    def psx_script(i):
        """The number here of a script of the PlayStation."""
        return next((i + add for a, z, add in BOOK['scripts']['from_psx'] if a <= i <= z), None)

    @staticmethod
    def psx_line(i):
        """The number here of a line that people or scenes of the PlayStation say."""
        return next((i + add for a, z, add in BOOK['lines_from_psx'] if a <= i <= z), None)

    def line(self, i): return self.string(i) if i < BOOK['texts']['count'] else '?'


def alike(rom, op, v):
    """What a command does, as ``ff2_psx.alike`` tells it, with the numbers of the WonderSwan Color wherever that version has the same line or script."""
    if not BACK: BACK.update({('line', Rom.psx_line(i)): i for a, z, _ in BOOK['lines_from_psx'] for i in range(a, z + 1)}); BACK.update({('script', Rom.psx_script(i)): i for a, z, _ in BOOK['scripts']['from_psx'] for i in range(a, z + 1)})
    own = lambda kind, x: BACK.get((kind, x), 100000 + x)
    return ff2_psx.alike(rom, op, [own('script', x) if c == 's' else own('line', x) if op in (0x05, 0x5D) and k == 0 else x for k, (c, x) in enumerate(zip(rom.book['commands']['%02X' % op]['args'], v))])


BACK = {}


# ------------------------------------------------------------------ checks and comparison
def read_scripts(r):
    """({script: its commands in order}, places that cannot be read, scripts that end where the next begins)"""
    out = {}; bad = []; S = r.scripts(); ends = 0
    for i, s in enumerate(S):
        seen, _, wrong = r.walk(s, [0]); out[i] = [seen[k][:2] for k in sorted(seen)]; bad += [(i, *x) for x in wrong]
        ends += i + 1 < len(S) and s + max(v[2] for v in seen.values()) == S[i + 1]
    return out, bad, ends


def checks(r):
    out = []; T = BOOK['texts']; plain = lambda i: all(x in LETTERS for x in r.codes_of(i) if isinstance(x, int))
    out.append(('messages in known letters', sum(plain(i) for i in range(T['count'])), T['count']))
    a, b = r.row_of_words(0), int(T['rows'], 16) + 4 * T['rows_count']; out.append(('the words of the first row stand behind the list of rows', int(a == b), 1))
    S, bad, ends = read_scripts(r); out += [('commands of %d scripts that can be read' % len(S), sum(map(len, S.values())), sum(map(len, S.values())) + len(bad))]
    who = [p for m in r.maps() for p in r.people(m)[0]]; out.append(('people whose script is there', sum(p[10] is None or p[10] < len(S) for p in who), len(who)))
    ways = [w for m in r.maps() for w in r.ways(m)[0] if w[3].startswith('to a map')]; out.append(('ways to a map that is there', sum(w[4] & 0x3FFF < BOOK['maps']['count'] for w in ways), len(ways)))
    P = BOOK['tables']['map_place']['count']; out.append(('maps whose name is a message', sum(bool(r.place(m)) for m in range(P)), P))
    good = sum(len(r.packed(r.listed(k, r.header(m)[k] & 0x7FFF))) == 4608 for m in r.maps() if m for k in ('lower', 'upper', 'does')); out.append(('layers of 48 by 48 squares', good, 3 * (BOOK['maps']['count'] - 1)))
    out.append(('goods of shops with a name', sum(r.name(t) not in ('', '?') for i in range(r.count('shops')) for t, _ in r.shop(i)[1]), sum(len(r.shop(i)[1]) for i in range(r.count('shops')))))
    return out


def same_scripts(r, d):
    """[(script of the PlayStation, its commands, here)]: numbers of texts and scripts are left out, since both are counted anew."""
    A = {i: [v[:2] for _, v in sorted(d.walk(s, [0])[0].items())] for i, s in enumerate(d.scripts())}; Z = read_scripts(r)[0]; C = d.book['commands']; out = []
    def plain(op, v): return (op, *(x for k, (c, x) in enumerate(zip(C['%02X' % op]['args'], v)) if c not in 'js' and not (op in (0x05, 0x5D) and k == 0)))
    for i, a in A.items():
        j = r.psx_script(i)
        if j is not None: out.append((i, [plain(*x) for x in a], [plain(*x) for x in Z[j]]))
    return out


def moved(r, d):
    """What stands elsewhere than on the PlayStation and must agree with it: [(what, how many agree, of how many)]."""
    P = [m for m in d.maps() if d.row('map_place', m)['text'] < len(d.strings)]; H = [(d.header(m), r.header(m)) for m in P if m]; W = {'camp': 'rebel camp', "castle kas'ion": 'kashuan keep', 'mysidian cave': 'cave of mysidia'}
    plain = lambda s: ''.join(c for c in s.lower().replace("'s ", ' ') if c.isalnum())
    def same(m):
        a = d.place(m)
        for k, v in W.items(): a = v + a[len(k):] if a.lower().startswith(k) else a
        return plain(a) == plain(r.place(m))
    out = [('maps with the name they have there', sum(map(same, P)), len(P)), ('grounds of battles', sum(a['grounds'][0] == b['ground'] for a, b in H), len(H)), ('songs of maps', sum(a['song'] == b['song'] for a, b in H), len(H))]
    keys = ('who', 'strength', 'agility', 'stamina', 'intelligence', 'spirit', 'magic_power', 'left', 'head', 'body', 'arms', 'things', 'evasion', 'magic_defence', 'left_handed', 'front_row'); out.append(('members with the same values and the same equipment', sum(all(d.member(i)[k] == r.member(i)[k] for k in keys) for i in range(10)), 10))
    return out


def against(r, d):
    """[(table, number, name, field, on the PlayStation, here)] of every row that differs."""
    out = []
    for t in ('monsters', 'weapons', 'armour', 'uses', 'spells', 'formations', 'groups', 'acts', 'rewards', 'gil', 'ranks', 'ready_first', 'world_zones', 'map_chance', 'map_group'):
        for i in range(min(r.count(t), d.count(t))):
            a, b = d.row(t, i), r.row(t, i)
            if t == 'acts' and not any(d.record(t, i)): continue
            out += [(t, i, r.named(t, i), k, a[k], b[k]) for k in a if k in b and a[k] != b[k]]
    for i in range(256):
        a, b = d.row('chests', i), r.row('chests', i)
        if (a['what'], a['value']) != (b['what'], b['value']): out.append(('chests', i, '', 'what is in it', (a['what'], a['value']), (b['what'], b['value'])))
    for i in range(28):
        if d.shop(i)[1] != r.shop(i)[1]: out.append(('shops', i, '', 'goods', d.shop(i)[1], r.shop(i)[1]))
    for m in sorted(d.maps()):
        x = [w for w in d.ways(m)[0]]; y = [w for w in r.ways(m)[0]]
        if x != y: out.append(('maps', m, d.place(m), 'ways', len(x), len(y)))
        if m and [list(q) for q in d.layer(m, 'does')[0]] != r.layer(m, 'does')[0]: out.append(('maps', m, d.place(m), 'what squares do', '', ''))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('cartridge'); p.add_argument('--check', action='store_true')
    p.add_argument('--texts', nargs=2, type=int, metavar=('FIRST', 'LAST')); p.add_argument('--table', choices=sorted(BOOK['tables'])); p.add_argument('--rows', nargs=2, type=int)
    p.add_argument('--shops', action='store_true'); p.add_argument('--formations', action='store_true'); p.add_argument('--map', type=int); p.add_argument('--script', type=int); p.add_argument('--against', metavar='DISC')
    a = p.parse_args(); r = Rom(a.cartridge)
    if a.check:
        for what, x, y in checks(r): print('%-80s %d of %d' % (what, x, y))
    if a.texts:
        for i in range(a.texts[0], a.texts[1] + 1): print(i, r.string(i).replace('\n', ' / '))
    if a.table:
        lo, hi = a.rows or (0, r.count(a.table) - 1)
        for i in range(lo, hi + 1): print(i, r.named(a.table, i), r.row(a.table, i))
    if a.shops:
        for i in range(r.count('shops')): k, s = r.shop(i); print(i, k, ', '.join('%s %d' % (r.name(t), v) for t, v in s))
    if a.formations:
        for i in range(r.count('formations')): print(i, *(('  or  ' if o else '') + ', '.join('%s %d to %d' % (r.monster(m), x, y) for m, x, y in r.formation(i, o)) for o in (False, True)))
    if a.map is not None:
        print(a.map, {k: v for k, v in r.header(a.map).items() if k not in ('pictures', 'colours')})
        for q in r.people(a.map)[0]: print('person', q)
        for q in r.ways(a.map)[0]: print('at %d, %d: %s %s %s' % (q[1], q[2], q[3], q[4] & 0x3FFF, '%d, %d' % (q[5] >> 8, q[5] & 255) if q[3].startswith('to a map') else ''))
    if a.script is not None:
        for q, (op, v, _) in sorted(r.walk(r.scripts()[a.script], [0])[0].items()): print('%04X  %s' % (q, r.told(op, v)))
    if a.against:
        d = ff2_psx.Disc(a.against); found = against(r, d)
        for x in found: print(*x)
        for what, x, y in moved(r, d): print('%s: %d of %d' % (what, x, y))
        same = same_scripts(r, d); print(len(found), 'differences', dict(collections.Counter(x[0] if x[0] != 'maps' else x[3] for x in found))); print('%d of %d scripts do the same' % (sum(x == y for _, x, y in same), len(same)))


if __name__ == '__main__': main()
