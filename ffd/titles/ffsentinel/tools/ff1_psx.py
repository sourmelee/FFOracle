#!/usr/bin/env python3
"""Final Fantasy of Final Fantasy Origins for PlayStation (USA, 2003): texts, tables, maps and event scripts of the owner's disc.

  python3 -B tools/ff1_psx.py DISC.chd --check                    # what is read whole, with counts
  python3 -B tools/ff1_psx.py DISC.chd --texts lines 0 9          # texts of a list (data/ff1_psx.json has them all)
  python3 -B tools/ff1_psx.py DISC.chd --table monsters [--rows 0 9]
  python3 -B tools/ff1_psx.py DISC.chd --shops | --chests | --levels 0
  python3 -B tools/ff1_psx.py DISC.chd --map 60                   # what stands on a map, its ways, its battles
  python3 -B tools/ff1_psx.py DISC.chd --script people 5011       # an event in words
  python3 -B tools/ff1_psx.py DISC.chd --against CARTRIDGE.wsc    # every row that differs from the WonderSwan Color
  python3 -B tools/ff1_psx.py DISC.chd --unpack DIR               # the files of FF1, unpacked, for work with a disassembler

DISC is a .chd, or a folder that holds the disc's files. Reads the owner's files; --unpack alone writes. The game is a port of the
WonderSwan Color's program, so this reader builds on ff1_wsc.py. Places and notes: data/ff1_psx.json; evidence: docs/games/ff1-psx.md."""
import argparse, collections, json, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff1_wsc
from ff1_wsc import KINDS, scripts_read
with open(os.path.join(HERE, '..', 'data', 'ff1_psx.json'), encoding='utf-8') as f: BOOK = json.load(f)
SIZES = {'u8': 1, 'u16': 2, 'u24': 3, 'u32': 4}; ROOM = 0x100000        # room for each file in the common row of bytes
OVERLAY = int(BOOK['overlay'], 16); START = 0x8000F800                   # where an overlay and the head of the program would lie in memory
LINK = {'b': 1, 'w': 2, 't': 2, 'a': 4, 'j': 4}


def unpack(b, p=0):
    """(bytes, the place behind them): 8001CA84. A byte of eight signs, lowest first: 1 a byte as it is, 0 two bytes (low 5 bits + 3 long, the
    others so many back; what lies before the start reads as 0)."""
    n = struct.unpack_from('<I', b, p)[0]; p += 4; out = bytearray(); signs = 0
    if not 0 < n < 0x400000: raise ValueError('no packed piece at %X' % (p - 4))
    while len(out) < n:
        signs >>= 1
        if not signs & 0x100: signs = b[p] | 0xFF00; p += 1
        if signs & 1: out.append(b[p]); p += 1; continue
        v = b[p] | b[p + 1] << 8; p += 2; back = v >> 5; size = (v & 31) + 3
        if 0 < back <= len(out) and back >= size: out += out[-back:len(out) - back + size]
        else:
            for _ in range(size): out.append(out[-back] if 0 < back <= len(out) else 0)
    return bytes(out[:n]), p


class Files:
    """The disc's files by name, from a .chd or a folder."""
    def __init__(self, path):
        self.path = str(path); self.found = None
        if not os.path.isdir(self.path):
            import chd
            self.chd = chd.Chd(self.path); self.found = {n: (at, size) for n, at, size in chd.iso(self.chd)[1]}

    def read(self, name, at=0, size=None):
        if self.found is None:
            with open(os.path.join(self.path, *name.split('/')), 'rb') as f: f.seek(at); return f.read() if size is None else f.read(size)
        first, whole = self.found[name]; size = whole - at if size is None else size
        if at % 2048: raise ValueError('reads begin at a sector')
        return self.chd.read(first + at // 2048, size)

    def names(self):
        if self.found is not None: return dict(self.found)
        return {os.path.relpath(os.path.join(d, n), self.path).replace(os.sep, '/'): (0, os.path.getsize(os.path.join(d, n))) for d, _, N in os.walk(self.path) for n in N}


class Disc(ff1_wsc.Rom):
    """The tables, texts and scripts under the names of ff1_wsc.Rom. The program and its overlays lie behind one another in ``b``, each with room for
    a mebibyte; ``at('MAP 34220')`` gives a place in it."""
    book = BOOK; order = list(BOOK['files'])

    def __init__(self, path):
        self.files = Files(path); names = self.files.names()
        if BOOK['serial'] not in names or 'FF1/MAP.DAT' not in names: raise ValueError('not Final Fantasy Origins (USA)')
        whole = bytearray(ROOM * len(self.order)); self.size = {}
        for i, (name, file) in enumerate(BOOK['files'].items()):
            raw = self.files.read(file); data = raw if name == 'START' else unpack(raw)[0]; self.size[name] = len(data); whole[ROOM * i:ROOM * i + len(data)] = data
        self.b = bytes(whole); self.letters = {int(k, 16): v for B in (ff1_wsc.BOOK, BOOK) for k, v in B['letters'].items()}; self.known = True; self._blocks = {}

    @classmethod
    def at(cls, place):
        name, _, offset = place.rpartition(' '); return (ROOM * cls.order.index(name) if name else 0) + int(offset, 16)

    def u4(self, p): return struct.unpack_from('<I', self.b, p)[0]

    def link(self, p, home=None):
        """The place that the address at ``p`` means: in the program, or in the overlay that ``p`` (or ``home``) lies in."""
        v = self.u4(p); home = p if home is None else home
        if START <= v < START + self.size['START']: return v - START
        if not OVERLAY <= v < OVERLAY + self.size[self.order[home // ROOM]]: raise ValueError('no address: %08X' % v)
        return home // ROOM * ROOM + v - OVERLAY

    def block(self, file, i):
        """The pieces of block ``i`` of a file of blocks."""
        if (file, i) not in self._blocks:
            count, sectors, _ = BOOK['blocks'][file]
            if not 0 <= i < count: raise IndexError('%s %d' % (file, i))
            raw = self.files.read(file, i * sectors * 2048, sectors * 2048); p = 0; out = []
            while p + 4 < len(raw) and struct.unpack_from('<I', raw, p)[0]: piece, p = unpack(raw, p); out.append(piece)
            self._blocks[file, i] = out, p, not any(raw[p:])
            if len(self._blocks) > 24: self._blocks.pop(next(iter(self._blocks)))
        return self._blocks[file, i][0]

    # ---- texts
    def text_at(self, name, i):
        t = BOOK['texts'][name]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (name, i))
        return self.link(self.at(t['at']) + t.get('step', 4) * i)

    def plain(self, name, i): return super().plain(name, i).strip() if i < BOOK['texts'][name]['count'] else ''

    def spell(self, i): return self.plain('spells', i) if i < 65 else self.plain('acts', i - 65) if i < 91 else self.name((0x23, 0x24, 0x25)[i - 91])

    # ---- tables
    def row(self, table, i):
        t = BOOK['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        p = self.at(t['at']) + t['size'] * i; out = {}
        for f, k in t['fields']: n = SIZES[k]; out[f] = int.from_bytes(self.b[p:p + n], 'little'); p += n
        return out

    def classes_of(self, table, i): return super().classes_of(table.removesuffix('_worn'), i)

    def start_values(self, c):
        """What class ``c`` (0 to 5) begins with. The program writes the numbers one by one, so they are read out of its commands."""
        S = BOOK['start']; p = self.link(self.at(S['places']) + 4 * c); known = {0: 0}; out = {}; after = None
        while True:
            w = self.u4(p); op, base, to, value = w >> 26, w >> 21 & 31, w >> 16 & 31, w & 0xFFFF; p += 4
            if op == 9 and not base: known[to] = value                                                  # a number into a register
            elif op in (0x28, 0x29) and to in known: out[S['fields'].get('%X' % value, value)] = known[to]   # one or two bytes into memory
            elif op in (9, 0x23): known.pop(to, None)
            elif op in (1, 3, 4, 5, 6, 7) or op == 0 and w & 63 in (8, 9): break
            if after is not None: p, after = after, None
            elif op == 2: after = p // ROOM * ROOM + ((w & 0x3FFFFFF) << 2 | 0x80000000) - OVERLAY
        return {k: v for k, v in out.items() if isinstance(k, str)}

    def famicom(self): return ff1_wsc.places(ff1_wsc.BOOK['maps'])                                      # maps, shops and chests keep the numbers of the WonderSwan Color

    def pairs(self, name): return ff1_wsc.places(ff1_wsc.BOOK[name])

    def price(self, i, easy=False):
        """What thing ``i`` costs in the normal or the easy game."""
        return self.row('prices_easy' if easy else 'prices', i)['gil'] if 0 < i < 152 else None

    def spell_price(self, i, easy=False): return self.row('spell_prices_easy' if easy else 'spell_prices', i - 1)['gil']

    def charges(self, c, level, easy=False):
        """What class ``c`` (6 to 11 the higher ones) gains for the eight levels of spells on reaching ``level``."""
        k = {6: 0, 7: 1, 3: 2, 9: 2, 4: 3, 10: 3, 5: 4, 11: 4}.get(c)
        if k is None: return [0] * 8
        v = self.row(*(('charges_easy', 99 * k + level - 1) if easy else ('charges', 50 * k + level - 1)))['adds']; return [v >> 2 * n & 3 for n in range(8)]

    def levels(self, c, easy=False):
        """[(level, experience in all, six bits of what rises, charges gained)] of class ``c``, the bits as on the WonderSwan Color."""
        out = []
        for i in range(98 if easy else 49):
            v = self.row('growth', 99 * (c % 6) + i)['rises']; out.append((i + 2, self.row('experience_easy' if easy else 'experience', i)['total'], int(format(v, '06b')[::-1], 2), self.charges(c, i + 2, easy)))
        return out

    # ---- shops, chests
    def shop(self, i):
        p = self.at(BOOK['shops']['list']) + 8 * i; k = self.b[p]; q = self.link(p + 4); return k >> 4, list(self.b[q:q + (k & 15)])

    # ---- maps
    def header(self, m): return m, m, m, self.b[self.at(BOOK['maps']['lit']) + m] if m < BOOK['maps']['count'] else 0

    def layout(self, m):
        """(width, height, rows of numbers of squares, place behind them in the first piece), None for what has no map."""
        if m >= BOOK['maps']['count']: return None
        o = self.block(BOOK['maps']['file'], m)[0]; p = 12 * (1024 if m == 0 else 512); w, h = struct.unpack_from('<2H', o, p); p += 4
        return w, h, [struct.unpack_from('<%dH' % w, o, p + 2 * w * y) for y in range(h)], p + 2 * w * h

    def elements(self, m):
        o = first = self.link(self.at(BOOK['maps']['elements']) + 4 * m); o += 8; out = []
        while self.u(o) != 0xFFFF:
            k = self.b[o + 2]
            if k not in (0, 1, 2, 3, 5): raise ValueError('kind %d at %X' % (k, o))
            n = 9 if k == 5 else 5; out.append((k, self.u(o), *self.b[o + 3:o + n], *(() if k == 5 else (None,) * 4))); o += n
        return out, first, o + 2

    def exits(self, m):
        a = self.at(BOOK['maps']['exits']); P = sorted({self.link(a + 4 * k) for k in range(BOOK['maps']['elements_count'])} | {a}); p = self.link(a + 4 * m)
        n = (min([q for q in P if q > p] or [p]) - p) // 5; return [tuple(self.b[p + 5 * k:p + 5 * k + 5]) for k in range(n)]

    def rates(self, m):
        E = BOOK['encounters']; k = self.b[self.at(E['rates_maps']) + m - 1]
        if not k: return []
        p = self.link(self.at(E['rate_rows']) + 4 * (k - 1)); return [self.u(p + 2 * i) for i in range(16)]

    def rates_world(self, ground):
        E = BOOK['encounters']; p = self.link(self.at(E['rate_rows']) + 4 * (self.b[self.at(E['rates_world']) + ground] - 1)); return [self.u(p + 2 * i) for i in range(16)]

    # ---- event scripts
    def script_at(self, number, group=None):
        S = BOOK['scripts']; G = {g[0]: g for g in S['groups']}
        if group is None:
            group = 'squares' if number >= 8000 else 'people' if number >= 5000 else 'common' if number >= 4000 else 'first'
            number = 4001 if 4500 <= number < 5000 else min(number, 1) if number < 4000 else number
        _, a, n, first = G[group]
        if not first <= number < first + n: raise IndexError('%s %d' % (group, number))
        return self.link(self.at(S['places']) + 4 * (a + number - first))

    def command(self, p):
        """(number, values, places it can jump to, next place) of the command at ``p``."""
        start = p; op = self.b[p]; p += 1; c = BOOK['commands'].get('%02X' % op); values = []; jumps = []
        if c is None: raise ValueError('no command %02X at %X' % (op, start))
        form = c['args']
        if 'sub' in c:
            s = self.b[p]; p += 1; values.append(s); form = c['sub'].get(str(s), c['sub'].get('else'))
            if form is None: raise ValueError('no form %02X of command %02X at %X' % (s, op, start))
        if form == 'M': form = 'bbb' if self.b[p + 1] == 1 else 'bbbbb'
        elif form == 'P': k = self.b[p + 3]; form = 'bbbb' + ('bb' if k == 0 else '' if k == 1 else 'b') + 'w'
        elif form == 'F': form = 'bb' + ('j' if self.b[p + 1] in (2, 3, 6, 7) else '')
        for f in form:
            n = LINK[f]; v = int.from_bytes(self.b[p:p + n], 'little')
            if f == 'j' and v: v = self.link(p, start); jumps.append(v)
            values.append(v); p += n
        return op, values, jumps, p


# ------------------------------------------------------------------ checks and comparison
def pieces(d):
    """[(file, blocks, pieces, whether nothing but 0 lies behind the pieces of each)]"""
    out = []
    for file, (count, sectors, _) in BOOK['blocks'].items():
        n = 0; clean = True
        for i in range(count): n += len(d.block(file, i)); clean &= d._blocks[file, i][2] or i == count - 1
        out.append((file, count, n, clean))
    return out


def gaps(d, cover):
    """[(first, behind the last, whether commands fill it)] of what no script reaches between the first and the last command."""
    out = []; p = min(cover); last = max(cover) + 1
    while p < last:
        if cover[p]: p += 1; continue
        q = p
        while q < last and not cover[q]: q += 1
        x = p
        try:
            while x < q: x = d.command(x)[3]
        except (ValueError, IndexError): x = -1
        out.append((p, q, x == q)); p = q
    return out


def checks(d):
    out = []; T = BOOK['texts']; b = d.b
    for name, file in BOOK['files'].items():
        if name != 'START': raw = d.files.read(file); _, p = unpack(raw); out.append(('packed file %s ends with its last byte but one FF' % file, int(raw[p:] == b'\xff'), 1))
    n = whole = 0
    for name in ('lines', 'items', 'items_told', 'spells', 'spells_told', 'monsters', 'acts', 'classes', 'states', 'plans', 'world', 'shops', 'settings', 'settings_easy', 'bestiary_places'):
        for i in range(T[name]['count']): n += 1; whole += '<' not in d.text(name, i).replace('<FC', '').replace('<FD', '')
    out.append(('texts in known letters', whole, n))
    P = pieces(d); out += [('blocks of %s with nothing but 0 behind their %d pieces' % (f, k), count if ok else 0, count) for f, count, k, ok in P]
    lays = [d.layout(m) for m in range(118)]; tail = [len(d.block('FF1/MAP.DAT', m)[0]) - lays[m][3] for m in range(118)]
    out.append(('maps whose squares end with the piece or with 512 bytes and rows of eighteen', sum(t == 0 or t >= 512 and (t - 512) % 18 == 0 for t in tail), 118))
    good = 0
    for m in range(124):
        e, first, end = d.elements(m); good += all(x[0] != 1 or x[1] < 252 for x in e)
    out.append(('lists of what stands on a map', good, 124))
    n, bad, twice, starts, cover = scripts_read(d); G = gaps(d, cover); out.append(('commands of scripts read', n, n + len(bad))); out.append(('bytes read in two ways, of %d commands from %d scripts' % (n, starts), twice, 0))
    out.append(('parts between them that nothing reaches: commands to the last byte, zeros, or the list of 438 bytes', sum(ok or not any(b[p:q]) or q - p == 438 for p, q, ok in G), len(G)))
    out.append(('shops with goods that have a price', sum(all((d.spell_price(g) if k in (4, 5) else d.price(g)) for g in goods) for k, goods in (d.shop(i) for i in range(40))), 40))
    out.append(('formations with monsters that have a name', sum(all(d.plain('monsters', x[0]) for x in d.formation(i)) for i in range(256)), 256))
    return out


def alike(op, v):
    """What a command does, the same tuple for either version: without places in the script or in memory. Poses and pictures have numbers of
    their own here, so of those only who and where is kept."""
    if op == 0x07: return (op, v[0], *v[2:])
    if op == 0x1F: return (op, v[0])
    if op == 0x23: return (op, *v[:2])
    return (op, *(x for x in v if x < 2000))


def same_scripts(d, w):
    """[(group, number, the commands there, here)] of all scripts, each command as ``alike`` gives it."""
    out = []
    for group, _, count, first in w.book['scripts']['groups']:
        for i in range(first, first + count):
            try: a, b = w.script_at(i, group), d.script_at(i, group)
            except IndexError: continue
            if a is None or b is None: continue
            a, b = w.walk([a])[0], d.walk([b])[0]; out.append((group, i, [alike(*a[x][:2]) for x in sorted(a)], [alike(*b[x][:2]) for x in sorted(b)]))
    return out


def against(d, w):
    """[(table, number, name, field, on the WonderSwan Color, here)] of every row that differs; ``w`` a Rom of ff1_wsc.py."""
    out = []
    def same(t, i, x, y, name):
        for k in x:
            if k in y and x[k] != y[k]: out.append((t, i, name, k, x[k], y[k]))
    for t in ('monsters', 'spells', 'spells_learnt', 'formations', 'acts'):
        for i in range(BOOK['tables'][t]['count']): same(t, i, w.row(t, i), d.row(t, i), d.named(t, i))
    for t in ('weapons', 'armour'):
        for i in range(40): same(t, i, {**w.row(t, i), **w.row(t + '_worn', i)}, d.row(t, i), d.named(t, i))
    for i in range(1, 152):
        x = w.price(i)
        if x is not None and x != d.price(i): out.append(('prices', i, d.name(i), 'gil', x, d.price(i)))
    for i in range(1, 65): same('spell_prices', i, w.row('spell_prices', i - 1), {'gil': d.spell_price(i)}, d.spell(i))
    for c in range(6):
        for (lv, need, rises, charges), (_, need2, rises2, adds) in zip(w.levels(c), d.levels(c)):
            if (need, rises) != (need2, rises2): out.append(('levels', c, d.text('classes', c), 'level %d' % lv, (need, rises), (need2, rises2)))
    for i in range(40):
        if w.shop(i) != d.shop(i): out.append(('shops', i, '', 'goods', w.shop(i), d.shop(i)))
    for i in range(252):
        if w.chest(i) != d.chest(i): out.append(('chests', i, '', 'what is in it', w.chest(i), d.chest(i)))
    if w.fees() != d.fees(): out.append(('fees', 0, '', '', w.fees(), d.fees()))
    for m in range(124):
        x, y = w.elements(m)[0], d.elements(m)[0]
        if x != y: out.append(('elements', m, d.plain('plans', m), 'what stands there', len(x), len(y)))
        if w.encounters(m) != d.encounters(m): out.append(('encounters', m, d.plain('plans', m), 'formations', w.encounters(m), d.encounters(m)))
        if 0 < m and w.rates(m) != d.rates(m): out.append(('rates', m, d.plain('plans', m), 'chances', w.rates(m)[:2], d.rates(m)[:2]))
        a, c = w.layout(m), d.layout(m)
        if a and c and m and (a[0], a[1], [list(r) for r in a[2]]) != (c[0], c[1], [list(r) for r in c[2]]): out.append(('layouts', m, d.plain('plans', m), 'squares', a[:2], c[:2]))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc')
    p.add_argument('--check', action='store_true'); p.add_argument('--texts', nargs=3, metavar=('LIST', 'FIRST', 'LAST')); p.add_argument('--table', choices=sorted(BOOK['tables'])); p.add_argument('--rows', nargs=2, type=int)
    p.add_argument('--shops', action='store_true'); p.add_argument('--chests', action='store_true'); p.add_argument('--levels', type=int, choices=range(12)); p.add_argument('--easy', action='store_true', help='the easy game, with --levels and --shops')
    p.add_argument('--map', type=int); p.add_argument('--script', nargs=2, metavar=('GROUP', 'NUMBER')); p.add_argument('--against', metavar='CARTRIDGE'); p.add_argument('--unpack', metavar='DIR')
    a = p.parse_args(); d = Disc(a.disc)
    if a.check:
        for what, x, y in checks(d): print('%-100s %d of %d' % (what, x, y))
    if a.texts:
        for i in range(int(a.texts[1]), int(a.texts[2]) + 1): print(i, d.text(a.texts[0], i).replace('\n', ' / '))
    if a.table:
        lo, hi = a.rows or (0, BOOK['tables'][a.table]['count'] - 1)
        for i in range(lo, hi + 1): print(i, d.named(a.table, i), d.row(a.table, i))
    if a.shops:
        for i in range(40): k, goods = d.shop(i); print(i, KINDS[k], ', '.join('%s %d' % ((d.spell(g), d.spell_price(g, a.easy)) if k in (4, 5) else (d.name(g), d.price(g, a.easy))) for g in goods))
    if a.chests:
        for i in range(252): k, v = d.chest(i); print(i, '%d gil' % v if k == 'gil' else d.name(v) if k == 'thing' else 'an event')
    if a.levels is not None:
        for lv, need, rises, charges in d.levels(a.levels, a.easy): print(lv, need, format(rises, '06b'), charges)
    if a.map is not None:
        m = a.map; lay = d.layout(m); print(m, d.plain('plans', m), lay[:2] if lay else 'no map', 'lit rooms' if d.header(m)[3] == 1 else '')
        for e in d.elements(m)[0]: print('  ', BOOK['maps']['kinds'][str(e[0])], *e[1:4], *(e[4:] if e[0] == 5 else ()))
        print('  ways', d.exits(m)); print('  battles', [(f, [(d.plain('monsters', x), lo, hi) for x, lo, hi in d.formation(f)]) for f in d.encounters(m)] if m else '', d.rates(m) if m else '')
    if a.script:
        todo = [d.script_at(int(a.script[1]), a.script[0])]; seen, bad = d.walk(todo)
        for q in sorted(seen): print('%X' % (q % ROOM), d.told(*seen[q][:2]))
        for q, e in bad: print('open', '%X' % (q % ROOM), e)
    if a.against:
        found = against(d, ff1_wsc.Rom(a.against))
        for x in found: print(*x)
        print(len(found), 'differences', dict(collections.Counter(x[0] for x in found)))
    if a.unpack:
        os.makedirs(a.unpack, exist_ok=True)
        for name, file in BOOK['files'].items():
            i = d.order.index(name); data = d.b[ROOM * i:ROOM * i + d.size[name]]
            with open(os.path.join(a.unpack, name + '.bin'), 'wb') as f: f.write(data)


if __name__ == '__main__': main()
