#!/usr/bin/env python3
"""Final Fantasy II for WonderSwan Color (Japan, 2001): texts, tables, maps and event scripts of the owner's cartridge.

  python3 -B tools/ff2_wsc.py ROM.wsc --check                    # what is read whole, with counts
  python3 -B tools/ff2_wsc.py ROM.wsc --texts lines 0 9          # texts of a list (data/ff2_wsc.json has them all)
  python3 -B tools/ff2_wsc.py ROM.wsc --table monsters [--rows 0 9]
  python3 -B tools/ff2_wsc.py ROM.wsc --formations | --shops | --chests | --party
  python3 -B tools/ff2_wsc.py ROM.wsc --map 1                    # who stands on a map, its ways, its battles
  python3 -B tools/ff2_wsc.py ROM.wsc --script field 75          # an event in words; people for those that are spoken to
  python3 -B tools/ff2_wsc.py ROM.wsc --save GAME.sav            # a save of the cartridge
  python3 -B tools/ff2_wsc.py ROM.wsc --against FAMICOM.nes      # every row that differs from the Famicom

Reads the owner's files and writes nothing. Places, letters and notes: data/ff2_wsc.json; evidence and what is open: docs/games/ff2-wsc.md."""
import argparse, collections, json, os, re, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
with open(os.path.join(HERE, '..', 'data', 'ff2_wsc.json'), encoding='utf-8') as f: BOOK = json.load(f)
SIZES = {'u8': 1, 'u16': 2}; at = lambda v: int(v, 16)
VALUES = dict(b=1, w=2, v=2, j=2, s=2, f=2, P=32); STOPS = (0x00, 0x14, 0x40, 0x61, 0x8A)            # the script ends or goes on elsewhere
TESTS = {1: 'is', 2: 'is not', 3: 'is below', 4: 'is above', 5: 'is not above', 6: 'is not below'}


class Rom:
    book = BOOK

    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        self.known = '%08x' % zlib.crc32(data) == self.book['crc32']
        if len(data) != self.book['size'] or data[0x3D25A2:0x3D25A8] != bytes.fromhex('6B775465F178'): raise ValueError('not Final Fantasy II (Japan) for WonderSwan Color')
        self.b = data; self.letters = {at(k): v for k, v in self.book['letters'].items()}; self.menu = {**self.letters, **{at(k): v for k, v in self.book['letters_menu'].items()}}
        self.more = {at(k): v[0] for k, v in self.book['codes'].items()}; self.kept = {}

    def u(self, p): return self.b[p] | self.b[p + 1] << 8

    def far(self, p): return ((self.u(p + 2) >> 8 & 0x3F) << 16) + self.u(p)                          # u16 place, u16 bank with the bank in its high half

    # ---- texts
    def text_at(self, name, i):
        t = self.book['texts'][name]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (name, i))
        a = at(t['at']); return (a & ~0xFFFF) + self.u(a + 2 * i)

    def raw(self, name, i):
        """The bytes of a text without the FF that ends it."""
        p = q = self.text_at(name, i); talk = 'code' in self.book['texts'][name]
        while self.b[q] != 0xFF: q += 1 + (self.more.get(self.b[q], 0) if talk else 0)
        return self.b[p:q]

    def words(self, raw, talk=True):
        out = []; i = 0
        while i < len(raw):
            c = raw[i]; i += 1; n = self.more.get(c, 0) if talk else 0
            if c == 0xE8 and talk: out.append('\n\n')
            elif n: out.append('<%02X %s>' % (c, raw[i:i + n].hex().upper())); i += n
            else: out.append((self.letters if talk else self.menu).get(c, '<%02X>' % c))
        return ''.join(out)

    def text(self, name, i): return self.words(self.raw(name, i), 'code' in self.book['texts'][name])

    def name(self, i): return self.text('names', i).replace('\u3000', ' ')

    def line(self, i): return self.text('lines', i) if i < self.book['texts']['lines']['count'] else '?'

    # ---- tables
    def count(self, table): return self.book['tables'][table]['count']

    def row(self, table, i):
        t = self.book['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        p = at(t['at']) + t['size'] * i; out = {}
        for f, k, *_ in t['fields']: n = SIZES[k]; out[f] = int.from_bytes(self.b[p:p + n], 'little'); p += n
        return out

    def named(self, table, i): f = self.book['tables'][table].get('from'); return self.name(f[1] + i) if f else ''

    def monster(self, i): return self.name(256 + i)

    def formation(self, i, other=False):
        """[(monster, fewest, most)]; ``other`` takes the second row of numbers and turns the order round, as on the Famicom."""
        r = self.row('formations', i); out = [(r['monster_%d' % k], n & 15, n >> 4) for k in range(4) for n in [r[('other_%d' if other else 'number_%d') % k]] if n and r['monster_%d' % k] != 0xFF]
        return out[::-1] if other else out

    def price(self, i): return self.row('prices', i)['gil']

    def sale(self, i): """What thing ``i`` brings, 0 for what is no thing."""; return self.row('sales', i)['gil'] if i < self.count('sales') else 0

    def shop(self, i): """(keeper, [(thing, gil)])"""; r = self.row('shops', i); return r['keeper'], [(r['thing_%d' % k], self.price(r['price_%d' % k])) for k in range(4) if r['thing_%d' % k]]

    def chest(self, i):
        """('gil', sum), ('thing', number) or ('guarded', number)."""
        r = self.row('chests', i); return {1: 'gil', 2: 'thing', 4: 'guarded'}.get(r['what'], 'kind %d' % r['what']), r['value']

    def member(self, i):
        t = self.book['tables']['party']; p = at(t['at']) + t['size'] * i; m = self.b[p:p + t['size']]; w = lambda a: m[a] | m[a + 1] << 8
        return {'who': m[0] & 15, 'left_handed': bool(m[0] & 0x80), 'front_row': not m[0] & 0x40, 'name': self.words(bytes(c for c in m[2:8] if c != 0xFF), False), 'hp': w(8), 'most_hp': w(10), 'mp': w(12), 'most_mp': w(14),
                'strength': m[16], 'agility': m[17], 'stamina': m[18], 'intelligence': m[19], 'spirit': m[20], 'magic_power': m[21], 'head': m[22], 'body': m[23], 'arms': m[24], 'right': m[25], 'left': m[26], 'things': [v for v in m[27:29] if v],
                'spells': [(v, m[62 + 2 * k] + 1) for k, v in enumerate(m[29:45]) if v], 'weapons': {k: m[46 + 2 * k] + 1 for k in range(8) if m[46 + 2 * k]}, 'evasion': m[94] + 1, 'magic_defence': m[96] + 1}

    # ---- maps
    def listed(self, name, i): a, n = self.book['maps']['lists'][name]; return self.far(at(a) + 4 * i)

    def header(self, m):
        H = self.book['maps']['header']; p = self.far(at(self.book['maps']['headers']) + 4 * m); u = self.u; r = lambda k: [u(p + H[k][0] + 2 * i) for i in range(H[k][1])]
        return dict(at=p, tiles=r('tiles'), colours=r('colours'), **{k: u(p + H[k]) for k in ('fixed', 'squares', 'lower', 'upper', 'does', 'patterns')}, song=self.b[p + H['song']], kind=self.b[p + H['kind']], ground=self.b[p + H['ground']])

    def chunk(self, layer, p):
        """(256 squares, the place behind them) of a chunk: B000:8F21 (lower), 9062 (upper)."""
        b = self.b; n = b[p]; p += 1; out = []
        if not n: return [self.u(p)] * 256, p + 2
        for _ in range(n + 1):
            if layer == 'lower': v = b[p] | b[p + 1] << 8 | b[p + 2] << 16; p += 3; out += [v >> 10 & 1023, v & 1023] * ((v >> 20) + 1)
            else: v = self.u(p); p += 2; out += [v & 1023] * ((v >> 10) + 1)
        return out, p

    def deeds(self, p):
        """(what each of 256 squares does, the place behind them): B000:8B3E."""
        n = self.b[p]; p += 1
        if not n: return [self.u(p)] * 256, p + 2
        w = [self.u(p + 2 * i) for i in range(n + 1)]; p += 2 * (n + 1); half = [x for c in self.b[p:p + 128] for x in (c & 15, c >> 4)]
        if max(half) > n: raise ValueError('a kind that is not there at %X' % p)
        return [w[x] for x in half], p + 128

    def layer(self, m, name, later=()):
        """(rows of squares, [(place, squares, place behind)] of its chunks): 48 by 48 of a map, 256 by 256 of the world (map 0). ``later``: numbers of
        the ten chunks of the world that take another shape in the story."""
        H = self.header(m); read = self.deeds if name == 'does' else lambda p: self.chunk(name if m else 'lower', p); ends = []
        if m: a = self.listed(name, H[name]); order = self.b[at(self.book['maps']['chunks']):][:16]; many = 3; places = [[a + 2 * order[4 * y + x] for x in range(3)] for y in range(3)]; places = [[q + self.u(q) for q in r] for r in places]
        else:
            a = 0x310000 + self.u(at(self.book['maps']['lists'][name][0])); many = 16; other = self.b[at(self.book['maps']['world']['other']):][:10]
            places = [[self.far(a + 4 * (256 + other.index(c) if c in other and other.index(c) in later else c)) for c in range(16 * y, 16 * y + 16)] for y in range(16)]
        rows = [[0] * (16 * many) for _ in range(16 * many)]
        for cy in range(many):
            for cx in range(many):
                c, e = read(places[cy][cx]); ends.append((places[cy][cx], len(c), e))
                for i, v in enumerate(c[:256]): rows[16 * cy + (i >> 4)][16 * cx + (i & 15)] = v
        return rows, ends

    def people(self, m):
        """([(look or None, kind or None, row of colours, how it stands, x, y, pose, way, picture, walks, script or None)], the place behind the end mark)"""
        p = self.listed('people', m); out = []; none = lambda v: None if v == 0xFFFF else v
        while self.u(p) != 0xFFFF or self.u(p + 2) != 0xFFFF: b = self.b[p:p + 14]; out.append((None if b[0] == 0xFF else b[0], none(self.u(p + 2)), *b[4:12], none(self.u(p + 12)))); p += 14
        return out, p + 4

    def ways(self, m):
        """([(kind, x, y, script, value, place)], the place behind the end mark)"""
        p = self.listed('ways', m); out = []
        while self.b[p] != 0xFF: out.append((*self.b[p:p + 3], self.u(p + 3), self.u(p + 5), self.u(p + 7))); p += 9
        return out, p + 4

    def chance(self, m): return self.row('map_chance', m)['below'], self.row('map_group', m)['group']

    def place(self, m, x=0, y=0): P = self.book['maps']['places']; return self.text('places', self.b[at(P['maps']) + m] if m else self.b[at(P['world']) + (y >> 2) * 64 + (x >> 2)])

    def famicom(self):
        """{map: the map of the Famicom that is the same place}; the first map here that a map there has comes first in number."""
        return {int(a): int(b) for a, b in (x.split('=') for x in self.book['maps']['famicom'].split())}

    # ---- event scripts
    def scripts(self, group): """Places of the scripts in their bank."""; G = self.book['scripts'][group]; return [self.u(at(G['at']) + 2 * i) for i in range(G['count'])]

    def command(self, base, p):
        """(number, values, places it can jump to, scripts it calls, next place) of the command at ``p`` of the bank at ``base``."""
        op = self.b[base + p]; c = self.book['commands'].get('%02X' % op); p += 1; values = []; jumps = []; calls = []
        if c is None: raise ValueError('no command %02X at %04X' % (op, p - 1))
        for k in c['args']:
            n = VALUES[k]; v = self.b[base + p] if k == 'b' else self.u(base + p) if k != 'P' else self.b[base + p:base + p + 32].hex(); p += n; values.append(v)
            if k == 'j' and v: jumps.append(v)
            if k == 's': calls.append(v)
        return op, values, jumps, calls, p

    def walk(self, base, starts):
        """({place: (number, values, next)}, scripts called, [places that cannot be read]) of everything that ``starts`` lead to."""
        seen = {}; todo = list(starts); bad = []; called = set()
        while todo:
            p = todo.pop()
            while p not in seen:
                try: op, values, jumps, calls, q = self.command(base, p)
                except (ValueError, IndexError) as e: bad.append((p, str(e))); break
                seen[p] = op, values, q; todo += jumps; called |= set(calls)
                if op in STOPS: break
                p = q
        return seen, called, bad

    def told(self, op, v):
        """A command in words."""
        s = self.book['commands']['%02X' % op]['name']; k = self.book['commands']['%02X' % op]['args']; flag = lambda f, n: 'flag %d' % n if f == 0x091C else 'flag %d of %04X' % (n, f)
        if op in (0x05, 0x5D): return 'line %d: %s' % (v[0], self.line(v[0]).replace('\n', ' / '))
        if op == 0x0F: return ('set ' if v[0] else 'clear ') + flag(v[1], v[2])
        if op == 0x36: return 'if %s is %s, to %04X' % (flag(v[1], v[2]), 'set' if v[0] else 'clear', v[3])
        if op in (0x01, 0x02, 0x03, 0x1E, 0x1F, 0x20): return '[%04X] %s %s' % (v[0], {1: '=', 2: '+=', 3: '-='}[(op - 1) % 29 % 3 + 1 if op < 4 else op - 0x1D], '%d' % v[1] if op < 4 else '[%04X]' % v[1])
        if op in (0x29, 0x2A): return 'if [%04X] %s %s, to %04X' % (v[0], TESTS.get(v[1], '?%d' % v[1]), '%d' % v[2] if op == 0x29 else '[%04X]' % v[2], v[3])
        if op in (0x42, 0x43): return s + ' ' + self.name(v[0])
        if op == 0x41: return 'if %s is %s, to %04X' % (self.name(v[1]), 'held' if v[0] else 'not held', v[2])
        if op == 0x30: return 'battle: formation %d, song %d%s' % (v[0], v[3], '' if v[4] == 255 else ', ground %d' % v[4])
        return s + (' ' + ', '.join('%04X' % x if c in 'vjf' else str(x) for c, x in zip(k, v)) if v else '')


def scripts_read(r, group):
    """(commands, places that cannot be read, bytes read in two ways, scripts, [(first, behind the last, bytes)] of what no script reaches)"""
    base = at(BOOK['scripts'][group]['at']); st = r.scripts(group); seen, called, bad = r.walk(base, st); cover = collections.Counter(x for p, v in seen.items() for x in range(p, v[2])); last = max(cover) + 1; p = 2 * len(st); rest = []
    while p < last:
        if cover[p]: p += 1; continue
        q = p
        while q < last and not cover[q]: q += 1
        rest.append((p, q, r.b[base + p:base + q])); p = q
    return seen, bad, sum(c > 1 for c in cover.values()), st, rest


def fills(r, group, p, q):
    base = at(BOOK['scripts'][group]['at'])
    while p < q: p = r.command(base, p)[4]
    return p == q


def checks(r):
    out = []; T = BOOK['texts']; n = BOOK['maps']['count']
    for t in T: c = [r.text(t, i) for i in range(T[t]['count'])]; out.append(('texts of %s without an unknown letter' % t, sum(not re.search('<..>', x) for x in c), len(c)))
    for name in ('lower', 'upper', 'does'):
        good = a = 0
        for i in range(1, BOOK['maps']['lists'][name][1]):
            base = r.listed(name, i); q = [base + 2 * k + r.u(base + 2 * k) for k in range(9)]; read = r.deeds if name == 'does' else lambda p: r.chunk(name, p); c = [read(p) for p in q]
            good += all(len(x) == 256 for x, _ in c) and all(e == z for (_, e), z in zip(c, q[1:])) and q[0] == base + 18; a += 1
        out.append(('layers %s: nine chunks of 256 squares, one behind the other' % name, good, a))
    for name in ('lower', 'upper', 'does'): c = r.layer(0, name)[1]; out.append(('world %s: chunks of 256 squares' % name, sum(x[1] == 256 for x in c), len(c)))
    starts = [r.header(m)['at'] for m in range(n)]; P = [r.people(m)[1] for m in range(n)]; W = [r.ways(m)[1] for m in range(n)]
    out.append(('lists of people that end where the ways of the map begin (one has a second end mark)', sum(P[m] in (r.listed('ways', m), r.listed('ways', m) - 4) for m in range(n)), n)); out.append(('lists of ways that end where the next map begins', sum(W[m] == starts[m + 1] for m in range(n - 1)), n - 1))
    ways = [w for m in range(n) for w in r.ways(m)[0]]; exits = [w for w in ways if w[3] == 0xFF01]
    out.append(('ways that lead to a map', sum(w[4] & 0x3FFF < n for w in exits), len(exits))); out.append(('chests that have a row of contents', sum(r.chest(w[4])[0] in ('gil', 'thing', 'guarded') for w in ways if w[3] == 0x4B), sum(w[3] == 0x4B for w in ways)))
    for g in ('people', 'field'):
        seen, bad, twice, st, rest = scripts_read(r, g); out.append(('event scripts of %s: places that cannot be read, of %d commands from %d scripts' % (g, len(seen), len(st)), len(bad), 0)); out.append(('and bytes read in two ways', twice, 0))
        out.append(('and gaps between them that are commands to the last byte (one 00, but for five)', sum(fills(r, g, *x[:2]) for x in rest), len(rest)))
    S = [r.shop(i) for i in range(r.count('shops'))]; out.append(('shops with a name and a price for all goods', sum(all(v and r.name(t) for t, v in s[1]) for s in S), len(S)))
    return out


# ---- a save of the cartridge
def save_read(r, d):
    """[(slot, the sum is right, {'party', 'guests', 'gil', 'things', 'mode', 'map'})] of the 32 KiB the cartridge keeps."""
    S = BOOK['save']; w = lambda p: d[p] | d[p + 1] << 8; out = []
    if d[16:16 + len(S['sign_text'])] != S['sign_text'].encode(): raise ValueError('no save of this game')
    def member(m):
        return {'who': m[0] & 15, 'name': r.words(bytes(c for c in m[1:7] if c != 0xFF), False), 'states': m[7], 'hp': m[8] | m[9] << 8, 'most_hp': m[10] | m[11] << 8, 'mp': m[12] | m[13] << 8, 'most_mp': m[14] | m[15] << 8, 'numbers': list(m[16:22]),
                'worn': [r.name(v) if v else '' for v in m[25:30]], 'things': [r.name(v) for v in m[30:32] if v], 'spells': [(r.name(191 + v), m[0x51 + 2 * k]) for k, v in enumerate(m[48:64]) if v], 'weapons': [m[0x41 + 2 * k] for k in range(8)], 'evasion': m[0x71], 'magic_defence': m[0x73]}
    for n in range(S['count']):
        a = at(S['first']) + at(S['step']) * n
        if d[a - 2] != 1: continue
        total = sum(w(a + 2 * i) for i in range(at(S['sum'][n == S['quick']]))) & 0xFFFF; world = a + 348 + 696; f = world + 464; v = lambda p: world + p - 0x7D0; m = lambda k: member(d[a + 116 * k:a + 116 * k + 116])
        out.append((n, total == w(a - 4), {'party': [m(k) for k in range(3)], 'guest': d[a - 1] & 15, 'guests': [m(3 + k) for k in range(6)], 'gil': w(v(0x7D8)) | w(v(0x7DA)) << 16, 'mode': d[v(0x7D4)], 'things': [r.name(t) for t in d[v(0x7DC):v(0x7DC) + 63] if t], 'map': w(f + 0x1C)}))
    return out


# ---- beside the Famicom
def against(r, f):
    """[(table, row, name, field, Famicom, here)] for tables that both have, ``f`` a Rom of tools/ff2_nes.py."""
    out = []; same = lambda t, i, a, c, name='': out.extend((t, i, name, k, a[k], c[k]) for k in c if k in a and a[k] != c[k])
    for t in ('weapons', 'armour', 'uses', 'spells', 'ranks', 'acts', 'rewards', 'groups', 'ready_first', 'world_zones'):
        for i in range(min(f.count(t), r.count(t))): same(t, i, f.row(t, i), r.row(t, i), r.named(t, i))
    for i in range(128):
        a = f.monster(i); a['acts'] = 0xFF if a['acts'] is None else a['acts']; same('monsters', i, a, r.row('monsters', i), r.monster(i)); x, y = f.row('formations', i), r.row('formations', i); same('formations', i, x, y)
        for o in (False, True):
            if f.formation(i, o) != r.formation(i, o): out.append(('formations', i, '', 'second numbers' if o else 'numbers', f.formation(i, o), r.formation(i, o)))
        if (x['flags'] >> 3 & 1) != y['no_running']: out.append(('formations', i, '', 'no_running', x['flags'] >> 3 & 1, y['no_running']))
    for i in range(256):
        v = f.row('chest_things', i)['thing']; k, w = r.chest(i); x = ('gil', f.gil(v & 15)) if v >= 0xF0 else ('thing', v)
        if x != (k if k != 'guarded' else 'thing', w): out.append(('chests', i, '', 'what is in it', x, (k, w)))
    for i in range(28):
        x = f.row('shops', i); a = [(x['thing_%d' % k], f.price(x['price_%d' % k])) for k in range(4) if x['thing_%d' % k]]
        if a != r.shop(i)[1]: out.append(('shops', i, '', 'wares', a, r.shop(i)[1]))
    out += [('sales', i, r.name(i), 'gil', f.price(i), r.sale(i)) for i in range(r.count('sales')) if f.price(i) != r.sale(i)]
    things = {'': 0}; things.update({f.name(i): i for i in range(1, 192)}); spells = {f.name(192 + i): 1 + i for i in range(40)}
    for i in range(9):
        x, y = f.party(i), r.member(i)
        for k in y:
            if k in ('name', 'who') or k not in x: continue
            v = [things[t] for t in x[k]] if k == 'things' else [(spells[t], n) for t, n in x[k]] if k == 'spells' else things[x[k]] if k in ('head', 'body', 'arms', 'right', 'left') else x[k]
            if v != (0 if k in ('right', 'left') and y[k] == 48 else y[k]): out.append(('party', i, y['name'], k, v, y[k]))
    return out


def maps_against(r, f):
    """[(maps of the Famicom with one layout, maps here, contents of chests only there, only here)] of the places that have chests, ``f`` a Rom of tools/ff2_nes.py."""
    import ff2_nes_media
    maps = ff2_nes_media.Maps(f); one = collections.defaultdict(list); out = []; P = r.famicom()
    for k in range(256): one[tuple(map(tuple, maps.squares(k)))].append(k)
    def famicom(n): v = f.row('chest_things', n)['thing']; return ('gil', f.gil(v & 15)) if v >= 0xF0 else ('thing', v)
    def value(t): return ('gil' if t[0] == 'gil' else 'thing', t[1])
    for K in one.values():
        M = [m for m, k in P.items() if k in K]; a = collections.Counter(map(famicom, {n for k in K for _, _, w, n in maps.marks(k) if w == 'chest' and n})); b = collections.Counter(value(r.chest(c)) for c in {w[4] for m in M for w in r.ways(m)[0] if w[3] == 0x4B})
        if a or b: out.append((K, M, dict(a - b), dict(b - a)))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('rom'); T = BOOK['tables']
    a.add_argument('--check', action='store_true'); a.add_argument('--texts', nargs=3, metavar=('LIST', 'FIRST', 'LAST')); a.add_argument('--table', choices=[k for k in T if k != '_']); a.add_argument('--rows', nargs=2, type=int)
    for k in ('formations', 'shops', 'chests', 'party'): a.add_argument('--' + k, action='store_true')
    a.add_argument('--map', type=int); a.add_argument('--script', nargs=2, metavar=('GROUP', 'NUMBER')); a.add_argument('--against', metavar='FAMICOM'); a.add_argument('--save'); a = a.parse_args(); r = Rom(a.rom)
    if not r.known: print('note: not the copy the tables were read from', file=sys.stderr)
    if a.check:
        ok = True
        for what, x, y in checks(r): print('%-110s %d of %d' % (what, x, y) if y else '%-110s %d' % (what, x)); ok &= x == y
        return 0 if ok else 1
    if a.texts:
        for i in range(int(a.texts[1]), int(a.texts[2]) + 1): print(i, r.text(a.texts[0], i))
    if a.table:
        for i in range(*((a.rows[0], a.rows[1] + 1) if a.rows else (0, r.count(a.table)))):
            v = r.member(i) if a.table == 'party' else r.row(a.table, i); hexed = {x[0] for x in T[a.table]['fields'] if len(x) > 2}; print(i, r.named(a.table, i), ' '.join('%s=%s' % (k, '%02X' % x if k in hexed else x) for k, x in v.items()))
    if a.formations:
        for i in range(r.count('formations')): print(i, *(('  or  ' if o else '') + ', '.join('%s %d to %d' % (r.monster(m), x, y) for m, x, y in r.formation(i, o)) for o in (False, True)), '| nobody runs' if r.row('formations', i)['no_running'] else '')
    if a.shops:
        for i in range(r.count('shops')): k, s = r.shop(i); print(i, 'keeper', k, ', '.join('%s %d' % (r.name(t), v) for t, v in s))
    if a.chests:
        for i in range(256): k, v = r.chest(i); print(i, '%d gil' % v if k == 'gil' else r.name(v) + (' (guarded)' if k == 'guarded' else ''))
    if a.party:
        for i in range(r.count('party')): print(i, r.member(i))
    if a.map is not None:
        h = r.header(a.map); print(r.place(a.map) if a.map else 'the world'); print('song %d, kind %d, ground %d, chance %d, group %d' % (h['song'], h['kind'], h['ground'], *r.chance(a.map)))
        for p in r.people(a.map)[0]: print('person at %d, %d: look %s, flag %s, colours %d, script %s' % (p[4], p[5], p[0], p[1], p[2], None if p[10] is None else '%04X' % p[10]))
        for k, x, y, s, v, w in r.ways(a.map)[0]: print('at %d, %d: %s' % (x, y, 'to map %d at %d, %d (%X)' % (v & 0x3FFF, w >> 8, w & 255, v >> 14) if s == 0xFF01 else 'door' if s == 0xFF00 else 'chest %d: %s' % (v, r.chest(v)) if s == 0x4B else 'script %04X, %04X %04X' % (s, v, w)), 'kind %d' % k)
    if a.script:
        g = a.script[0]; seen, called, bad = r.walk(at(BOOK['scripts'][g]['at']), [r.scripts(g)[int(a.script[1])]])
        for p, (op, v, q) in sorted(seen.items()): print('%04X  %s' % (p, r.told(op, v)))
    if a.save:
        with open(a.save, 'rb') as f: d = f.read()
        for n, good, g in save_read(r, d): print('slot %d%s' % (n + 1, '' if good else ', the sum is wrong'), json.dumps(g, ensure_ascii=False))
    if a.against:
        import ff2_nes
        f = ff2_nes.Rom(a.against)
        for x in against(r, f): print('%s %s %s: %s %s here %s' % x)
        for K, M, x, y in maps_against(r, f): print('maps %s there, %s here: %s' % (K, M, 'the same in their chests' if not x and not y else 'chests only there %s, only here %s' % (x, y)))
    return 0


if __name__ == '__main__': sys.exit(main())
