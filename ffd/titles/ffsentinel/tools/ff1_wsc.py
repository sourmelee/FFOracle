#!/usr/bin/env python3
"""Final Fantasy for WonderSwan Color (Japan, 2000): texts, tables, maps and event scripts of the owner's cartridge.

  python3 -B tools/ff1_wsc.py ROM.wsc --check                    # what is read whole, with counts
  python3 -B tools/ff1_wsc.py ROM.wsc --texts lines 0 9          # texts of a list (data/ff1_wsc.json has them all)
  python3 -B tools/ff1_wsc.py ROM.wsc --table monsters [--rows 0 9]
  python3 -B tools/ff1_wsc.py ROM.wsc --shops | --chests | --levels 0
  python3 -B tools/ff1_wsc.py ROM.wsc --map 60                   # what stands on a map, its ways, its battles
  python3 -B tools/ff1_wsc.py ROM.wsc --script squares 8000      # an event in words; or --script at 5327
  python3 -B tools/ff1_wsc.py ROM.wsc --save GAME.sav            # a save of the cartridge
  python3 -B tools/ff1_wsc.py ROM.wsc --against FAMICOM.nes      # every row that differs from the Famicom

Reads the owner's files and writes nothing. Places, letters and notes: data/ff1_wsc.json; evidence and what is open: docs/games/ff1-wsc.md."""
import argparse, collections, json, os, sys, zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
with open(os.path.join(HERE, '..', 'data', 'ff1_wsc.json'), encoding='utf-8') as f: BOOK = json.load(f)
SIZES = {'u8': 1, 'u16': 2, 'u24': 3}; at = lambda v: int(v, 16)
KINDS = {1: 'weapons', 2: 'armour', 3: 'things', 4: 'white magic', 5: 'black magic', 6: 'caravan'}


def unpack(b, p):
    """(bytes, the place behind them): 7000:107C."""
    n = b[p + 4] | b[p + 5] << 8; q = p + 8; out = bytearray()
    while len(out) < n:
        signs = b[q]; q += 1
        for k in range(8):
            if len(out) >= n: break
            if signs >> k & 1: out.append(b[q]); q += 1; continue
            v = b[q] | b[q + 1] << 8; q += 2; back = (v & 0xFFF) + 1
            if back > len(out): raise ValueError('a copy from before the start at %X' % q)
            for _ in range((v >> 12) + 3): out.append(out[-back])
    return bytes(out[:n]), q


def places(book):
    """{number here: number on the Famicom} as a part of the JSON lists them."""
    return {int(a): int(b) for a, b in (x.split('=') for x in book['famicom'].split())}


class Rom:
    book = BOOK                             # a later edition with the same tables has a book of its own

    @staticmethod
    def at(place): return int(place, 16)

    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        if len(data) != self.book['size'] or data[0x3F1080:0x3F108B] != b'FF1_SAVE_VE': raise ValueError('not Final Fantasy (Japan) for WonderSwan Color')
        self.b = data; self.known = '%08x' % zlib.crc32(data) == self.book['crc32']; self.letters = {self.at(k): v for k, v in self.book['letters'].items()}

    def u(self, p): return self.b[p] | self.b[p + 1] << 8

    # ---- texts
    def text_at(self, name, i):
        t = self.book['texts'][name]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (name, i))
        a = self.at(t['at']); return (a & ~0xFFFF) + self.u(a + 2 * i)

    def end(self, p):
        """The place behind the FF that ends a text; FC, FD and EF at the start take the next byte with them."""
        while self.b[p] != 0xFF: p += 2 if self.b[p] in (0xFC, 0xFD) else 1
        return p + 1

    def words(self, raw):
        out = []; i = 0
        while i < len(raw):
            c = raw[i]; i += 1
            if c in (0xFC, 0xFD): out.append('<%02X %02X>' % (c, raw[i] if i < len(raw) else 0)); i += 1
            else: out.append('\n' if c == 0xFE else self.letters.get(c, '<%02X>' % c))
        return ''.join(out)

    def text(self, name, i): p = self.text_at(name, i); return self.words(self.b[p:self.end(p) - 1])

    def plain(self, name, i):
        """A name without the small picture before it and the blank for one."""
        s = self.text(name, i); return (s[7:] if s.startswith('<FC') else s).strip('\u3000 ')

    def name(self, i): return self.plain('items', i)

    def spell(self, i):
        """Name of row ``i`` of the spells, from 1; rows 65 on are what monsters do and three things."""
        return self.plain('spells', i) if i < 65 else 'act %d' % (i - 65) if i < 91 else self.name((0x23, 0x24, 0x25)[i - 91])

    def place(self, m): return self.plain('plans', m).replace('\u3000', ' ')

    # ---- tables
    def count(self, table): return self.book['tables'][table]['count']

    def row(self, table, i):
        t = self.book['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        p = self.at(t['at']) + t['size'] * i; out = {}
        for f, k in t['fields']: n = SIZES[k]; out[f] = int.from_bytes(self.b[p:p + n], 'little'); p += n
        return out

    def named(self, table, i):
        f = self.book['tables'][table].get('from')
        return '' if not f else self.spell(i + 1) if table == 'spells' else self.plain(f[0], f[1] + i)

    def price(self, i):
        """What thing ``i`` costs, None where the program has no price: 7000:006A."""
        for table, first, n in (('weapon_prices', 0x40, 40), ('armour_prices', 0x70, 40), ('story_prices', 1, 17), ('thing_prices', 0x20, 6)):
            if first <= i < first + n: return self.row(table, i - first)['gil']
        return None

    def classes_of(self, table, i): v = self.row(table, i)['classes']; return [c for c in range(6) if v >> c & 1] + [6 + c for c in range(6) if v >> 8 + c & 1]

    def formation(self, i): r = self.row('formations', i); return [(r['monster_%d' % k], r['fewest_%d' % k], r['most_%d' % k]) for k in range(4) if r['monster_%d' % k] != 0xFF]

    def acts(self, i):
        r = self.row('acts', i); return r['spell_chance'], r['act_chance'], [r['spell_%d' % k] for k in range(8) if r['spell_%d' % k] != 0xFF], [r['act_%d' % k] for k in range(4) if r['act_%d' % k] != 0xFF]

    def levels(self, c):
        out = []
        for i in range(49): g = self.row('growth', 49 * c + i); out.append((i + 2, self.row('experience', i)['total'], g['rises'], g['charges']))
        return out

    # ---- shops, chests
    def shop(self, i):
        """(kind 1 to 6, goods): numbers of things, or of spells for kinds 4 and 5."""
        p = 0x380000 + self.u(self.at(self.book['shops']['list']) + 2 * i); k = self.b[p]; return k >> 4, list(self.b[p + 1:p + 1 + (k & 15)])

    @staticmethod
    def shop_of(m, x=0, later=False):
        """The shop on map ``m`` for one who stands at ``x``, or None: F000:650D. ``later``: a flag of the caravan's town (0631, bit 2) is set."""
        v = m + 1 if 9 <= m < 12 else (m ^ 1) + 1 if 12 <= m < 16 else m + 7 if 19 <= m < 22 else m - 0x1C if 49 <= m < 54 else m - 0x3C if 60 <= m < 65 else (0x1D if x < 14 else 0x1E) if m == 73 else 0x1F if m == 74 else \
            (0x21 if x < 14 else 0x23) if m == 75 else m - 0x5F if 100 <= m < 105 else m - 0x5B if 108 <= m < 112 else (0x24 if x <= 13 else 0x25) if m == 113 else 0x26 + later if m == 115 else 0x20 if m == 116 else 0x22 if m == 117 else None
        return v

    def fees(self):
        """[(map, 'inn' or 'church', gil)]"""
        S = self.book['shops']; return [(self.at(m), k, self.u(self.at(S[s]['at']) + 2 * i)) for s, k in (('inns', 'inn'), ('churches', 'church')) for i, m in enumerate(S[s]['maps'])]

    def chest(self, i):
        """('thing', number), ('gil', sum) or ('event', 0)."""
        C = self.book['chests']; v = self.u(self.at(C['at']) + 2 * i); return ('gil', self.u(self.at(C['gil']) + 2 * (v - 256))) if v > 255 else ('thing', v) if v else ('event', 0)

    # ---- maps
    def header(self, m): p = self.at(self.book['maps']['headers']) + 4 * m; return tuple(self.b[p:p + 4])

    def layout(self, m):
        """(width, height, rows of squares, the place behind the last byte read), or None for the scenes that have none."""
        M = self.book['maps']; p = self.at(M['layouts']) + 4 * self.header(m)[0]; p0, bank = self.u(p), self.u(p + 2)
        if not bank: return None
        a = ((bank & 0x3F) << 16) + p0; w, h = self.u(a), self.u(a + 2); base = a + 4; rows = []; last = base + 2 * h
        for y in range(h):
            q = base + self.u(base + 2 * y); row = bytearray()
            while len(row) < w:
                n = self.b[q]; q += 1
                if n & 0x80: row += bytes([self.b[q]]) * ((n & 0x7F) + 1); q += 1
                else: row += self.b[q:q + n + 1]; q += n + 1
            rows.append(bytes(row)); last = max(last, q)
        return w, h, rows, last

    def elements(self, m):
        """([(kind, number, x, y, look, way, walks, lit only)], first place, place behind the end mark); the last four are None but for people."""
        M = self.book['maps']; o = first = (M['elements_bank'] << 16) + self.u(self.at(M['elements']) + 2 * self.header(m)[2]); o += 8; out = []
        while self.u(o) != 0xFFFF:
            k = self.b[o + 2]
            if k not in (0, 1, 2, 3, 5): raise ValueError('kind %d at %X' % (k, o))
            n = 9 if k == 5 else 5; out.append((k, self.u(o), *self.b[o + 3:o + n], *(() if k == 5 else (None,) * 4))); o += n
        return out, first, o + 2

    def exits(self, m):
        """[(map, x, y, way, lit)] of the ways of map ``m``, by number from 1; as many as lie before those of the next map."""
        a = self.at(self.book['maps']['exits']); p = self.u(a + 2 * m); n = min([self.u(a + 2 * k) for k in range(self.book['maps']['count']) if self.u(a + 2 * k) > p] or [p])
        if n == p and m < 118: n = 0x4AE1
        return [tuple(self.b[0x3F0000 + q:0x3F0000 + q + 5]) for q in range(p, n, 5)]

    def encounters(self, m):
        """Eight formations of a map; the first four come 12 times of 64 each, then 6, 6, 3 and 1."""
        a = self.at(self.book['encounters']['maps']) + 8 * m; return list(self.b[a:a + 8])

    def zone(self, which, x, y):
        """Formations of set ``which`` ("0" plains, "3" and "4") for the field of the world that square x, y lies in; "1" river, "2" sea."""
        a, n = self.book['encounters']['sets'][which]; return list(self.b[self.at(a) + 8 * ((y >> 5) * 8 + (x >> 5) if n > 1 else 0):][:8])

    def rates(self, m):
        """Sixteen chances of 1024, one for each step since the last battle, on map ``m``."""
        E = self.book['encounters']; k = self.b[self.at(E['rates_maps']) + m - 1]
        if not k: return []
        p = 0x370000 + self.u(self.at(E['rate_rows']) + 2 * (k - 1)); return [self.u(p + 2 * i) for i in range(16)]

    def rates_world(self, ground):
        """The same for a kind of ground of the world, 0 to 11: 7000:48F0."""
        p = 0x370000 + self.u(self.at(self.book['encounters']['rates_world']) + 2 * ground); return [self.u(p + 2 * i) for i in range(16)]

    def song(self, m): return self.b[self.at(self.book['maps']['music']) + m]

    def famicom(self):
        """{map: the map of the Famicom that is the same place}; the first map here that a map there has comes first in number."""
        return places(self.book['maps'])

    def pairs(self, name):
        """{number here: number there} of the shops or chests that are the same on the Famicom."""
        return places(self.book[name])

    # ---- event scripts
    def script_at(self, number, group=None):
        """Place in bank 1D of the script that the number of an element starts: F000:3DAE."""
        G = {g[0]: g for g in self.book['scripts']['groups']}
        if group is None:
            if number >= 8000: group = 'squares'
            elif number >= 5000: group = 'people'
            elif number >= 4500: number, group = 4001, 'common'
            elif number >= 4000: group = 'common'
            else: number, group = min(number, 1), 'first'
        _, a, n, first = G[group]
        if not first <= number < first + n: raise IndexError('%s %d' % (group, number))
        return self.u(0x1D0000 + self.at(a) + 2 * (number - first))

    def command(self, p):
        """(number, values, places it can jump to, next place) of the command at ``p`` of bank 1D."""
        B = 0x1D0000; op = self.b[B + p]; p += 1; c = self.book['commands'].get('%02X' % op)
        if c is None: raise ValueError('no command %02X at %04X' % (op, p - 1))
        form = c['args']; values = []; jumps = []; u = lambda: self.u(B + p)
        if 'sub' in c:
            s = self.b[B + p]; p += 1; values.append(s); S = c['sub']; form = S[str(s)] if str(s) in S else S.get('else')
            if form is None: raise ValueError('no form %02X of command %02X at %04X' % (s, op, p - 2))
        if form == 'M': form = 'bbb' if self.b[B + p + 1] == 1 else 'bbbbb'
        elif form == 'P': k = self.b[B + p + 3]; form = 'bbbb' + ('bb' if k == 0 else '' if k == 1 else 'b') + 'w'
        elif form == 'F': form = 'bb' + ('j' if self.b[B + p + 1] in (2, 3, 6, 7) else '')
        for f in form:
            if f == 'b': values.append(self.b[B + p]); p += 1
            else:
                v = u(); values.append(v); p += 2
                if f == 'j' and v: jumps.append(v)
        return op, values, jumps, p

    def walk(self, starts):
        """({place: (number, values, next)}, [places that cannot be read]) of everything that ``starts`` lead to."""
        seen = {}; todo = list(starts); bad = []
        while todo:
            p = todo.pop()
            while p not in seen:
                try: op, values, jumps, q = self.command(p)
                except (ValueError, IndexError) as e: bad.append((p, str(e))); break
                seen[p] = op, values, q; todo += jumps
                if op in (0, 0x0C): break
                p = q
        return seen, bad

    def starts(self):
        """{place: [(group, number)]}"""
        out = collections.OrderedDict()
        for g, _, n, first in self.book['scripts']['groups']:
            for i in range(first, first + n): out.setdefault(self.script_at(i, g), []).append((g, i))
        return out

    def told(self, op, values):
        """A command in words."""
        c = self.book['commands']['%02X' % op]; s = c['name']; v = values
        if op == 5: return 'say line %d: %s' % (v[0], self.text('lines', v[0]).replace('\n', ' / ') if v[0] < self.book['texts']['lines']['count'] else '?')
        if op == 3 and v[0]: return 'go to map %d (%s) at %d, %d' % (v[1], self.place(v[1]), v[2], v[3])
        if op == 0x2D: return ('set flag %d', 'clear flag %d', 'if flag %d is not set, to ', 'if flag %d is set, to ', 'set passing flag %d', 'clear passing flag %d', 'if passing flag %d is not set, to ', 'if passing flag %d is set, to ')[v[1] & 7] % v[0] + ('%04X' % v[2] if len(v) > 2 else '')
        if op == 0x2B: return 'battle %d: formation %d' % (v[0], self.b[self.at(self.book['encounters']['fixed']) + 2 * v[0]])
        if op == 0x37: return ('get ' if not v[0] else 'lose ') + self.name(v[1])
        if op in (0x0C, 0x48): return '%s %04X' % (s, v[0])
        return s + (' ' + ', '.join('%d' % x if x < 4096 else '%04X' % x for x in v) if v else '')


def scripts_read(r):
    """(commands, places that cannot be read, bytes covered twice, scripts started)"""
    st = r.starts(); seen, bad = r.walk(st); cover = collections.Counter(x for p, v in seen.items() for x in range(p, v[2])); return len(seen), bad, sum(c > 1 for c in cover.values()), len(st), cover


def gaps(r, cover):
    """[(first, behind the last, whether commands fill it)] of what no script reaches, without the lists of places."""
    lists = {x for _, a, n, _ in BOOK['scripts']['groups'] for x in range(at(a), at(a) + 2 * n)}; out = []; p = min(cover); last = max(cover) + 1
    while p < last:
        if cover[p] or p in lists: p += 1; continue
        q = p
        while q < last and not cover[q] and q not in lists: q += 1
        x = p
        try:
            while x < q: x = r.command(x)[3]
        except (ValueError, IndexError): x = -1
        out.append((p, q, x == q)); p = q
    return out


def checks(r):
    b = r.b; out = []; T = BOOK['texts']
    for n in ('lines', 'items', 'spells', 'monsters', 'classes', 'plans'):
        c = [r.text(n, i) for i in range(T[n]['count'])]; out.append(('texts of %s without an unknown letter' % n, sum('<' not in s.replace('<FC', '').replace('<FD', '') for s in c), len(c)))
    L = [r.layout(m) for m in range(BOOK['maps']['count'])]; have = [m for m, x in enumerate(L) if x]
    out.append(('maps whose rows are as wide as they say', sum(all(len(q) == L[m][0] for q in L[m][2]) for m in have), len(have)))
    begins = sorted({((r.u(p + 2) & 0x3F) << 16) + r.u(p) for m in have for p in [at(BOOK['maps']['layouts']) + 4 * r.header(m)[0]]} | {(at(BOOK['maps']['high_bits']))}); ends = {L[m][3] for m in have}
    follow = [e for e in ends if e in begins]; out.append(('layouts that end where another begins, or are the last of their bank', len(follow) + sum(not any(x > e and x >> 16 == e >> 16 for x in begins) for e in ends - set(follow)), len(ends)))
    E = [r.elements(m) for m in range(BOOK['maps']['count'])]; out.append(('lists of what stands on a map that end where the next begins', sum(E[i][2] == E[i + 1][1] for i in range(len(E) - 1)), len(E) - 1))
    chests = [e[1] for m in E for e in m[0] if e[0] == 1]; out.append(('chests on the maps that have a row of contents', sum(c < BOOK['chests']['count'] for c in chests), len(chests)))
    ways = [(m, e[1]) for m, x in enumerate(E) for e in x[0] if e[0] == 0 and 0 < e[1] < 3999]; out.append(('ways that lead to a square of a map', sum(way_ok(r, L, m, n) for m, n in ways), len(ways)))
    n, bad, twice, st, cover = scripts_read(r); out.append(('event scripts: places that cannot be read', len(bad), 0)); out.append(('and bytes read in two ways, of %d commands from %d scripts' % (n, st), twice, 0))
    rest = gaps(r, cover); out.append(('parts between them that nothing reaches and that are commands to the last byte', sum(e[2] for e in rest), len(rest)))
    packed = [p for i in range(49) if i not in (46, 47) for p in set_places(r, i)]; good = 0
    for p in packed:
        try: good += len(unpack(b, p)[0]) > 0
        except (ValueError, IndexError): pass
    out.append(('packed pictures of maps', good, len(packed)))
    out.append(('shops with prices for all goods', sum(all((r.row('spell_prices', g - 1)['gil'] if r.shop(i)[0] in (4, 5) else r.price(g)) for g in r.shop(i)[1]) for i in range(BOOK['shops']['count'])), BOOK['shops']['count']))
    return out


def way_ok(r, L, m, n):
    x = r.exits(m)
    if n > len(x): return False
    e = x[n - 1]; return e[0] == 0 or bool(L[e[0]]) and e[1] < L[e[0]][0] and e[2] < L[e[0]][1] or not L[e[0]]


def set_places(r, i):
    p = at(BOOK['maps']['sets']) + 12 * i; v = [r.u(p + 2 * k) for k in range(6)]; bank = (v[5] & 0x3F) << 16; return [bank + v[k] for k in (0, 1, 2, 4) if v[k] != 0xFFFF]


# ---- beside the Famicom
def thing_there(n):
    """Number in this version of the thing that the Famicom calls ``n`` in its prices and chests; None for a sum of gil."""
    return n if n < 0x16 else 0x20 + n - 0x16 if n < 0x1C else 0x40 + n - 0x1C if n < 0x44 else 0x70 + n - 0x44 if n < 0x6C else None


def spell_there(i): return (i >> 3) * 4 + (i & 7) + 1 if i & 7 < 4 else 32 + (i >> 3) * 4 + (i & 7) - 3


def against(r, f):
    """[(table, row, name, field, Famicom, here)] for tables that both have, ``f`` a Rom of tools/ff1_nes.py."""
    out = []
    for i in range(128):
        a, c = f.row('monsters', i), r.row('monsters', i); out += [('monsters', i, r.plain('monsters', i), k, a[k], c[k]) for k in c if k in a and a[k] != c[k]]
    for t in ('weapons', 'armour'):
        for i in range(40):
            a, c = f.row(t, i), r.row(t, i); first = {'weapons': 0x40, 'armour': 0x70}[t]
            for k in c:
                if k in a:
                    x = a[k] if k != 'casts' or not a[k] else spell_there(a[k] - 1)
                    if x != c[k]: out.append((t, i, r.name(first + i), k, x, c[k]))
            x, y = f.usable(t, i), r.classes_of(t + '_worn', i)
            if x != y: out.append((t, i, r.name(first + i), 'who', x, y))
    for i in range(64):
        n = spell_there(i); a, c = f.row('spells', i), r.row('spells', n - 1); out += [('spells', n, r.spell(n), k, a[k], c[k]) for k in c if k in a and a[k] != c[k]]
        x, y = f.learnable(i), r.classes_of('spells_learnt', n - 1)
        if x != y: out.append(('spells', n, r.spell(n), 'who', x, y))
        x, y = f.price(0xB0 + i), r.row('spell_prices', n - 1)['gil']
        if x != y: out.append(('spells', n, r.spell(n), 'gil', x, y))
    for i in range(44):
        x, y = f.acts(i), r.acts(i); who = ', '.join(r.plain('monsters', m) for m in range(128) if r.row('monsters', m)['acts'] == i)
        for k, v, w in zip(('spell_chance', 'act_chance', 'spells', 'acts'), (*x[:2], [spell_there(n) for n in x[2]], [n - 0x42 for n in x[3]]), y):
            if v != w: out.append(('acts', i, who, k, v, w))
    for i in range(0x6C):
        n = thing_there(i); x, y = f.price(i), r.price(n)
        if y is not None and x != y: out.append(('prices', n, r.name(n), 'gil', x, y))
    for i in range(256):
        g = sorted(x for x in f.formation(i) if x[2]); h = sorted(x for x in r.formation(i) if x[2])
        if g != h: out.append(('formations', i, '', 'monsters', g, h))
    for c in range(6):
        for a, z in zip(f.levels(c), r.levels(c)):
            if a != z: out.append(('levels', a[0], r.plain('classes', c), 'experience, rises, charges', a[1:], z[1:]))
    return out


def chests_against(r, f):
    """(sorted contents there, sorted contents here) of all chests, as (kind, number)."""
    A = collections.Counter(); B = collections.Counter(r.chest(i) for i in range(BOOK['chests']['count']))
    for i in range(f.count('chests')):
        v = list(f.row('chests', i).values())[0]; n = thing_there(v); A[('gil', f.price(v)) if n is None else ('thing', n) if n else ('event', 0)] += 1
    return A, B


def maps_against(r, f):
    """[(map of the Famicom, maps here, contents of chests only there, only here)] of the places that have chests, ``f`` a Rom of tools/ff1_nes.py."""
    import ff1_nes_media
    maps = ff1_nes_media.Maps(f); there = collections.defaultdict(list); out = []
    for m, k in r.famicom().items(): there[k].append(m)
    def famicom(n): v = list(f.row('chests', n).values())[0]; t = thing_there(v); return ('gil', f.price(v)) if t is None else ('thing', t)
    for k in range(61):
        a = collections.Counter(famicom(n) for _, _, w, n in maps.marks(k) if w == 'chest'); b = collections.Counter(r.chest(e[1]) for m in there[k] for e in r.elements(m)[0] if e[0] == 1)
        if a or b: out.append((k, there[k], dict(a - b), dict(b - a)))
    return out


def shops_against(r, f):
    """{shop here: shop of the Famicom with the same goods}; of two with the same goods both take them in order."""
    there = collections.defaultdict(list); out = {}
    import ff1_nes
    for n in range(ff1_nes.BOOK['values']['shops']['count']):
        kind, goods, price = f.shop(n)
        if price is None and goods: there[tuple(sorted(spell_there(g - 0xB0) + 1000 if g >= 0xB0 else thing_there(g) for g in goods))].append(n)
    for i in range(BOOK['shops']['count']):
        k, goods = r.shop(i); same = there.get(tuple(sorted(g + 1000 if k in (4, 5) else g for g in goods)))
        if same: out[i] = same.pop(0)
    return out


def chests_paired(r, f):
    """{chest here: chest of the Famicom} by place and contents; equal ones of a place in their order, a sum that changed with the one that is left."""
    import ff1_nes_media
    maps = ff1_nes_media.Maps(f); there = collections.defaultdict(list); out = {}
    for m, k in r.famicom().items(): there[k].append(m)
    def famicom(n): v = list(f.row('chests', n).values())[0]; t = thing_there(v); return ('gil', f.price(v)) if t is None else ('thing', t)
    for k in range(61):
        a = [n for _, _, w, n in maps.marks(k) if w == 'chest']; b = [e[1] for m in there[k] for e in r.elements(m)[0] if e[0] == 1]
        for same in (lambda x, y: x == y, lambda x, y: x[0] == y[0] == 'gil', lambda x, y: y[0] == 'event'):
            for n in list(b):
                q = next((x for x in a if same(famicom(x), r.chest(n))), None)
                if q is not None and n not in out: out[n] = q; a.remove(q)
    return out


def save_read(r, d):
    """[(name of the game, sum right, {what: value}, [members])] of a save of the cartridge."""
    S = BOOK['save']; u = lambda p: d[p] | d[p + 1] << 8; out = []; first, size, n = at(S['games'][0]), S['games'][1], S['games'][2]; T = [('game %d' % (i + 1), first + size * i, size, at(S['sums']['games']) + 2 * i) for i in range(n)]
    for what, p, size, s in T + [('interrupted', at(S['interrupted'][0]), S['interrupted'][1], at(S['sums']['interrupted']))]:
        if d[p:p + 2] != b'F1': continue
        g = lambda a: p + 2 + a - 0x600; members = []
        for m in range(4):
            q = g(0x75B) + 0x58 * m; members.append((r.plain('classes', d[q]) if d[q] < 16 else '?', r.words(d[q + 0x16:q + 0x1A]), 'level %d' % d[q + 3], 'experience %d' % int.from_bytes(d[q + 4:q + 8], 'little'), 'hit points %d of %d' % (u(q + 8), u(q + 10)), [r.name(v) for v in d[q + 0x2B:q + 0x30] if v]))
        out.append((what, sum(u(k) for k in range(p, p + size, 2)) & 0xFFFF == u(s), {'map': d[g(0x602)], 'at': tuple(d[g(0x604):g(0x606)]), 'gil': int.from_bytes(d[g(0x73D):g(0x741)], 'little'), 'chests open': sum(bin(v).count('1') for v in d[g(0x60C):g(0x62C)]), 'things': [(r.name(d[g(0x691) + 2 * k]), d[g(0x692) + 2 * k]) for k in range(86) if d[g(0x691) + 2 * k]]}, members))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('rom')
    a.add_argument('--check', action='store_true'); a.add_argument('--texts', nargs=3, metavar=('LIST', 'FIRST', 'LAST')); a.add_argument('--table'); a.add_argument('--rows', nargs=2, type=int)
    a.add_argument('--shops', action='store_true'); a.add_argument('--chests', action='store_true'); a.add_argument('--levels', type=int); a.add_argument('--map', type=int); a.add_argument('--script', nargs=2, metavar=('GROUP', 'NUMBER')); a.add_argument('--against'); a.add_argument('--save')
    o = a.parse_args(); r = Rom(o.rom)
    if o.check:
        ok = True
        for what, x, y in checks(r): print('%-78s %d of %d' % (what, x, y)); ok &= x == y
        return 0 if ok else 1
    if o.texts:
        for i in range(int(o.texts[1]), int(o.texts[2]) + 1): print('%3d  %s' % (i, r.text(o.texts[0], i).replace('\n', ' / ')))
    if o.table:
        x, y = o.rows or (0, r.count(o.table) - 1)
        for i in range(x, y + 1): print('%3d %s  %s' % (i, r.named(o.table, i), ', '.join('%s %d' % z for z in r.row(o.table, i).items())))
    if o.shops:
        rooms = {}
        for m in range(118):
            for x in (0, 20):
                s = r.shop_of(m, x)
                if s is not None: rooms.setdefault(s - 10 if False else s, set()).add(m)
        for i in range(BOOK['shops']['count']):
            k, g = r.shop(i); print('%2d %-11s %s' % (i, KINDS[k], ', '.join('%s %d' % ((r.spell(n), r.row('spell_prices', n - 1)['gil']) if k in (4, 5) else (r.name(n), r.price(n))) for n in g)))
        for m, k, v in r.fees(): print('%-6s %s %d' % (k, r.text('places', m), v))
    if o.chests:
        where = {e[1]: (m, e[2], e[3]) for m in range(118) for e in r.elements(m)[0] if e[0] == 1}
        for i in range(BOOK['chests']['count']): k, v = r.chest(i); w = where.get(i); print('%3d  %-24s %s' % (i, r.name(v) if k == 'thing' else '%d gil' % v if v else 'event', '%s %d, %d' % (r.place(w[0]), w[1], w[2]) if w else 'on no map'))
    if o.levels is not None:
        for l, e, x, c in r.levels(o.levels): print('%2d  %7d  rises %02X  charges %02X' % (l, e, x, c))
    if o.map is not None:
        L = r.layout(o.map); print(r.place(o.map), L and '%d by %d squares' % L[:2])
        for e in r.elements(o.map)[0]: print('  %-34s %5d  at %d, %d%s' % (BOOK['maps']['kinds'][str(e[0])], e[1], e[2], e[3], '  look %d, way %d, walks %d%s' % (e[4], e[5], e[6], ', lit only' if e[7] else '') if e[0] == 5 else ''))
        for i, e in enumerate(r.exits(o.map)): print('  way %d to %s %d, %d' % (i + 1, r.place(e[0]) if e[0] else 'the way it came', e[1], e[2]))
        if r.rates(o.map): print('  battles', r.encounters(o.map), 'chances of 1024 by step', r.rates(o.map))
    if o.script:
        p = at(o.script[1]) if o.script[0] == 'at' else r.script_at(int(o.script[1]), o.script[0]); seen, bad = r.walk([p])
        for q in sorted(seen): print('%s%04X  %s' % ('>' if q == p else ' ', q, r.told(*seen[q][:2])))
        for q, e in bad: print('? %04X  %s' % (q, e))
    if o.save:
        with open(o.save, 'rb') as f: d = f.read()
        for what, right, values, members in save_read(r, d):
            print(what, '' if right else '(the sum is wrong)', values)
            for m in members: print('  ', *m)
    if o.against:
        import ff1_nes
        f = ff1_nes.Rom(o.against)
        for t, i, n, k, x, y in against(r, f): print('%-10s %3d %s  %s: %s, here %s' % (t, i, n, k, x, y))
        A, B = chests_against(r, f); print('chests only there', dict(A - B)); print('chests only here', dict(B - A))
        for k, here, x, y in maps_against(r, f): print('map %d there, %s here: %s' % (k, here, 'the same in its chests' if not x and not y else 'chests only there %s, only here %s' % (x, y)))
    return 0


if __name__ == '__main__': sys.exit(main())
