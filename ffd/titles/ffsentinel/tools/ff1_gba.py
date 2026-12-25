"""Final Fantasy in Final Fantasy I & II: Dawn of Souls (Game Boy Advance, USA): texts, tables, maps, event scripts.

    python3 tools/ff1_gba.py CARTRIDGE --check                  what the page claims, counted
    python3 tools/ff1_gba.py CARTRIDGE --texts 1 20             lines by number
    python3 tools/ff1_gba.py CARTRIDGE --table monsters --rows 0 3 | --formations | --chests
    python3 tools/ff1_gba.py CARTRIDGE --map 58 | --script 5011 a map in words, a script
    python3 tools/ff1_gba.py CARTRIDGE --against DISC           every difference to Final Fantasy Origins (PlayStation)

Monsters, spells, weapons, maps and scripts keep the numbers of the WonderSwan Color and the PlayStation. Places are in
data/ff1_gba.json, names of commands in data/ff1_wsc.json. Read-only; standard library only."""
import argparse, collections, json, os, re, struct, sys, unicodedata, zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_psx, ff1_wsc
from ff5_gba_media import lz77

SIZES = {'u8': 1, 'u16': 2, 'u32': 4, 's32': 4}; KINDS = {0: 'key', 1: 'thing', 2: 'weapon', 3: 'armour'}; OLD = 0x54; FIRST = {'keys': 0, 'items': 0x100, 'weapons': 0x200, 'armour': 0x300}; THERE = {0: 'keys', 1: 'items', 2: 'weapons', 3: 'armour'}     # commands from OLD on are not those of the WonderSwan Color
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff1_gba.json'), encoding='utf-8') as f: BOOK = json.load(f)


class Rom:
    book = BOOK; BASE = 0x8000000; SCRIPTS = 0x8000200, 0x8012000                                   # another version of the program may stand elsewhere and have a book of its own

    def __init__(self, path=None, data=None):
        if data is None:
            with open(path, 'rb') as f: data = f.read()
        if len(data) != BOOK['size'] or data[0xA0:0xB0] != (BOOK['title'] + BOOK['code']).encode(): raise ValueError('not Final Fantasy I & II: Dawn of Souls (USA)')
        self.b = data; self.known = '%08x' % zlib.crc32(data) == BOOK['crc32']

    def u(self, p): return self.b[p] | self.b[p + 1] << 8

    def u4(self, p): return struct.unpack_from('<I', self.b, p)[0]

    def link(self, p):
        """The place that the pointer at ``p`` names, None for 0."""
        v = self.u4(p)
        if v and not self.BASE <= v < self.BASE + len(self.b): raise ValueError('no pointer at %X' % p)
        return v - self.BASE if v else None

    # ---- texts
    def wide(self, p):
        """(words, place behind) of Shift-JIS with wide letters; other bytes stay as <XX>."""
        out = []; b = self.b
        while b[p]:
            c = b[p]
            if c >= 0x81:
                try: out.append(unicodedata.normalize('NFKC', b[p:p + 2].decode('shift_jis'))); p += 2; continue
                except UnicodeDecodeError: pass
            out.append('\n' if c == 10 else chr(c) if 32 <= c < 127 else '<%02X>' % c); p += 1
        return ''.join(out), p + 1

    def text(self, name, i):
        t = self.book['texts'][name]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (name, i))
        p = self.link(int(t['at'], 16) + t.get('step', 4) * i); return self.wide(p)[0] if p is not None else ''

    def told(self, i): return self.wide(self.link(int(self.book['texts']['spells']['at'], 16) + 8 * i + 4))[0]

    def monster(self, i): return self.text('monsters', i)

    def spell(self, i): return re.sub(r'^(<[0-9A-F]{2}>)?[MN]?(?=[A-Z])', '', self.text('spells', i)) if i < 65 else 'act %d' % (i - 65)

    def place(self, m): p = self.header(m)['name']; return self.wide(p)[0].replace('\n', ' ').strip() if p is not None else ''

    # ---- tables
    def count(self, table): return self.book['tables'][table]['count']

    def row(self, table, i):
        t = self.book['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        p = int(t['at'], 16) + t['size'] * i; out = {}
        for f, k in t['fields']: n = SIZES[k]; out[f] = int.from_bytes(self.b[p:p + n], 'little', signed=k[0] == 's'); p += n
        return out

    def named(self, table, i): f = self.book['tables'][table].get('from'); return '' if not f else self.monster(i) if f == 'monsters' else self.spell(i) if f == 'spells' else self.thing(f, i)

    def thing(self, kind, i): return re.sub(r'^<87>.', '', self.text(kind, i)).replace('−', '-')           # without the sign before it

    def shop(self, i):
        """(what it sells, [(list of names, number)])"""
        S = self.book['shops']; p = int(S['at'], 16) + 8 * i; k = self.b[p]; q = self.link(p + 4); of = {1: 'weapons', 2: 'armour', 3: 'items', 4: 'keys' if i == 38 else 'items', 5: 'spells', 6: 'spells'}[k >> 4]; out = []
        while len(out) < k & 15:
            v = self.b[q]; q += 1
            if v in (0xFC, 0xFD, 0xFE): of = {0xFC: 'armour', 0xFD: 'weapons', 0xFE: 'items'}[v]
            else: out.append((of, v))
        return S['kinds'][str(k >> 4)], out

    def goods(self, i): return [self.spell(n) if of == 'spells' else self.thing(of, n) for of, n in self.shop(i)[1]]

    def formation(self, i):
        r = self.row('formations', i); return [(r['monster_%d' % k], r['fewest_%d' % k], r['most_%d' % k]) for k in range(4) if r['monster_%d' % k] != 0xFF and r['most_%d' % k]]

    def chest(self, i): return self.held(int(self.book['tables']['chests']['at'], 16) + 4 * i)

    def held(self, p):
        return (KINDS.get(self.b[p], 'kind %d' % self.b[p]), self.b[p + 1]) if self.u(p + 2) == 0x8000 else ('gil', self.u4(p))

    # ---- things under one number, so that a list can hold all kinds: 0 the story, 100 things, 200 weapons, 300 armour (hexadecimal)
    def number(self, kind, i): return FIRST[kind] + i

    def split(self, n): kind = max((k for k in FIRST if FIRST[k] <= n), key=FIRST.get); return kind, n - FIRST[kind]

    def name(self, n): return self.thing(*self.split(n))

    def told_of(self, n):
        """What the menu says about a thing."""
        kind, i = self.split(n); t = self.book['texts'][kind]; p = self.link(int(t['at'], 16) + t['step'] * i + 8); return self.wide(p)[0] if p is not None else ''

    def price(self, n):
        """(what it costs, what it sells for); None for things of the story."""
        kind, i = self.split(n)
        if kind == 'keys' or not 0 < i < self.count(kind): return None
        r = self.row(kind, i); return r['price'], r['sells_for']

    def from_wsc(self, n):
        """The number of thing ``n`` of the WonderSwan Color, or None."""
        return next((FIRST[k] + v[str(n)] for k, v in self.book['from_wsc'].items() if k in FIRST and str(n) in v), None)

    def does(self, i):
        """The row of the spells that thing ``i`` does in battle, or None."""
        t = self.book['item_spells']; n = self.u(int(t['at'], 16) + 2 * (i - 1)) if 0 < i <= t['count'] else 255; return n if n != 255 else None

    def classes_of(self, table, i): v = self.row(table, i)['classes']; return [c for c in range(6) if v >> c & 1] + [6 + c for c in range(6) if v >> 8 + c & 1]

    def acts(self, i): r = self.row('acts', i); return r['spell_chance'], r['act_chance'], [r['spell_%d' % k] for k in range(8) if r['spell_%d' % k] != 0xFF], [r['act_%d' % k] for k in range(4) if r['act_%d' % k] != 0xFF]

    def levels(self, c): return [(i + 2, self.row('experience', i)['total'], self.row('growth', 99 * c + i)['rises']) for i in range(98)]

    def fixed(self, n):
        """(formation, ground) of the battle that a script begins by number."""
        p = int(self.book['fixed_battles']['at'], 16) + 4 * n; return self.u(p), self.b[p + 2]

    def story_thing(self, n): p = int(self.book['story_things']['at'], 16) + 2 * n; return self.number(THERE[self.b[p]], self.b[p + 1])

    # ---- maps
    def header(self, m):
        M = self.book['maps']; p = int(M['at'], 16) + M['size'] * m
        return dict(layer=self.link(p), tileset=self.u4(p + 4), kind=self.u4(p + 8), name=self.link(p + 12), name_2=self.link(p + 16), name_3=self.link(p + 20), list=self.link(p + 24), list_length=self.u4(p + 28))

    def song(self, m): return self.u(int(self.book['ways']['at'], 16) + 8 * m + 4)

    def chance(self, m): return self.b[int(self.book['ways']['at'], 16) + 8 * m + 6]

    def way(self, m, n):
        """(map, way he looks, x, y in squares, kind) of way ``n`` (1 and on) of a map."""
        to, looks, x, y, kind, _ = struct.unpack_from('<2I2H2I', self.b, self.link(int(self.book['ways']['at'], 16) + 8 * m) + self.book['ways']['size'] * (n - 1)); return to, looks, x >> 4, y >> 4, kind

    def rates(self, m):
        """Sixteen chances of 1024, one for each step since the last battle; none where a map has no battles."""
        k = self.chance(m); return list(struct.unpack_from('<16H', self.b, self.link(int(self.book['rates']['maps'], 16) + 4 * (k - 1)))) if m and k else []

    def rates_world(self, ground): return list(struct.unpack_from('<16H', self.b, self.link(int(self.book['rates']['world'], 16) + 4 * ground)))

    def dungeon(self, m):
        """(number of the dungeon of Soul of Chaos, whether it is one of its fixed floors) of a map from 135 on."""
        m = self.book['chaos']['forms'].get(str(m), m)
        for d in range(4):
            r = self.row('dungeons', d)
            if r['first_fixed'] <= m < r['first_fixed'] + r['fixed']: return d, True
            if r['first_drawn'] <= m < r['first_drawn'] + r['drawn']: return d, False
        return None

    def depth(self, m):
        """The floor that a fixed map of Soul of Chaos always is, counted from 1; None for all others."""
        found = self.dungeon(m)
        if not found or not found[1]: return None
        r = self.row('dungeons', found[0]); return self.b[r['places'] - self.BASE + m - r['first_fixed']]

    def floor(self, m):
        """dict(kind, ways [(x, y)], chests [(x, y, inside a room)]) of a floor of Soul of Chaos: where one may come in, where chests may stand."""
        if not 0 <= m - self.book['chaos']['first'] < self.count('floors'): return dict(kind=None, ways=[], chests=[])
        r = self.row('floors', m - self.book['chaos']['first']); p, q = (r[k] - self.BASE for k in ('ways', 'chests'))
        ways = [struct.unpack_from('<I2HI', self.b, p + 12 * i) for i in range(r['ways_in'])] if p > 0 else []
        return dict(kind=r['line_up'], ways=[(x >> 4, y >> 4) for _, x, y, _ in ways], chests=[(*self.b[q + 4 * i:q + 4 * i + 2], bool(self.b[q + 4 * i + 2])) for i in range(r['most'])] if q > 0 else [])

    def hoard(self, d, floor):
        """What the chests on a floor (0 the first) of a dungeon hold: [('gil', sum) or (kind, number)]; none on a floor that is fixed."""
        p = self.link(self.row('dungeons', d)['list'] - self.BASE + 4 * floor); return [] if p is None else [self.held(p + 4 * i) for i in range((4, 5, 10, 10)[d])]

    def battles(self, m):
        """[eight formations] of a map: one row, or for a floor of Soul of Chaos one for each ten floors of its dungeon, for its two worlds one for the land and one for rivers."""
        C = self.book['chaos']; row = lambda p: list(struct.unpack_from('<8H', self.b, p))
        if m < C['first']: return [list(self.row('encounters', m).values())] if m and self.chance(m) else []
        found = self.dungeon(m); p = C['own'].get(str(m)) or C['sets'].get(str(self.floor(m)['kind']))
        if p is None or not (self.chance(m) or str(m) in C['own'] and m in (149, 198, 210, 211)): return []
        d = self.row('dungeons', found[0]) if found else None; return [row(int(p, 16) + 16 * i) for i in range(2 if m in (149, 210, 211) else (d['fixed'] + d['drawn'] + 9) // 10)]

    def world_does(self):
        """255 rows of what the squares of the world do."""
        p = int(self.book['world_battles']['squares'], 16); w, h = self.u(p), self.u(p + 2); return [self.b[p + 4 + w * y:p + 4 + w * y + w] for y in range(h)]

    def world_battles(self, does, x, y):
        """(ground, eight formations, one entry for each of the 64 numbers that are drawn) or None where nobody attacks."""
        W = self.book['world_battles']; at = lambda k: int(W[k], 16)
        if not 1 <= does <= 12: return None
        r = at('kinds') + W.get('kind_size', 4) * (2 * does if does < 3 else does + 3); zone = (x + 7 >> 5) + 8 * (y + 7 >> 5); a = {0: at('zones') + 8 * zone, 1: at('river'), 2: at('river') + 16, 3: at('river') + 24 + 8 * zone, 4: at('zones') + 0x418 + 8 * zone}[self.b[r + 1]]
        return self.b[r], list(self.b[a:a + 8]), list(self.b[at('drawn'):at('drawn') + 64])

    def tileset(self, t): M = self.book['maps']; p = int(M['tilesets'], 16) + M['tileset_size'] * t; return [self.link(p + 4 * k) for k in range(9)]

    def layer(self, m):
        """Rows of squares, 0 to 255; those of kind 0 are the world, floors 149 (with its other forms 210 and 211) and 198 of Soul of Chaos."""
        b = lz77(self.b, self.header(m)['layer']); b = b[0] if isinstance(b, tuple) else b; _, w, h = struct.unpack_from('<I2H', b, 0); v = struct.unpack_from('<%dH' % (w * h), b, 8); return [v[w * y:w * y + w] for y in range(h)]

    def elements(self, m):
        """([(kind, values…)], place behind the end mark)."""
        p = self.link(int(self.book['maps']['elements'], 16) + 4 * m); out = []; long = {0: 5, 1: 4, 2: 8, 3: 4, 4: 4, 5: 4}
        while self.u(p) != 0xFFFF:
            k = self.u(p)
            if k not in long: raise ValueError('kind %d at %X' % (k, p))
            out.append(struct.unpack_from('<%dH' % long[k], self.b, p)); p += 2 * long[k]
        return out, p + 2

    # ---- event scripts
    def script_at(self, number, group=None):
        """The place of a script; None for a free number, whose row holds the number itself."""
        S = self.book['scripts']
        if group == 'enter': return self.link(int(S['enter'], 16) + 4 * number)
        for first, many, at, name in reversed(S['groups']):
            if first <= number < first + S['counts'][name]: v = self.u4(int(at, 16) + 4 * (number - first)); return v - 0x8000000 if v >= 0x8000000 else None
        raise IndexError('script %d' % number)

    def starts(self):
        """{(group, number): place} of every script that has a number."""
        S = self.book['scripts']; out = {('enter', m): self.script_at(m, 'enter') for m in range(self.book['maps']['count'])}
        for first, _, _, name in S['groups']: out.update({(name, first + i): self.script_at(first + i) for i in range(S['counts'][name]) if self.script_at(first + i) is not None})
        return out

    def command(self, p):
        """(number, its values as bytes, places that it names, next place)."""
        op, n = self.b[p], self.b[p + 1]
        if op and (n < 4 or n & 3 or n > 64): raise ValueError('length %d at %X' % (n, p))
        return op, self.b[p + 2:p + n], self.named_in(self.b[p + 4:p + n], 0), p + n

    @classmethod
    def named_in(cls, v, first=2):
        """Every place in the scripts that the values of a command name."""
        return [x - 0x8000000 for k in range(first, len(v) - 3, 4) for x in [int.from_bytes(v[k:k + 4], 'little')] if cls.SCRIPTS[0] <= x < cls.SCRIPTS[1]]

    def walk(self, starts):
        """({place: (number, values, next)}, [places that cannot be read])"""
        seen = {}; bad = []; todo = list(starts)
        while todo:
            p = todo.pop()
            while p not in seen:
                try: op, v, jumps, q = self.command(p)
                except (ValueError, IndexError) as e: bad.append((p, str(e))); break
                seen[p] = op, v, q; todo += jumps
                if op == 0: break
                p = q
        return seen, bad

    def deed(self, op, v):
        """What a command does to the story as (what, values), None for one that only shows something. Things have the numbers of ``number``."""
        w = lambda i: v[i] | v[i + 1] << 8
        if op in (0x05, 0x29): return ('says' if op == 5 else 'asks', w(0))
        if op == 0x2D: return ('flag', v[0], v[1])
        if op == 0x2B: return ('battle', v[0])
        if op == 0x37: return ('thing', v[0] & 0x7F, self.story_thing(v[1]))
        if op == 0x03: return ('goes', v[1], w(2), w(4)) if v[0] else ('goes on',)
        if op in (0x2E, 0x36): return ('takes away' if op == 0x2E else 'takes all away', w(0))
        if op == 0x2F: return ('puts', w(0), v[3], v[4])
        return None

    def say(self, op, v):
        """A command in words."""
        name = self.book['commands'].get('%02X' % op) or (ff1_wsc.BOOK['commands'].get('%02X' % op, {}).get('name', '?') if op < OLD else 'new %02X' % op); d = self.deed(op, v)
        if d and d[0] in ('says', 'asks'): return '%s line %d: %s' % (*d, self.text('lines', d[1]).replace('\n', ' / ') if d[1] < self.book['texts']['lines']['count'] else '?')
        if op == 0x2D: return ('%s flag %d' % (('set', 'clear', 'if clear', 'if set')[d[2] & 3], d[1])) + ('' if d[2] < 4 else ', one that passes' if d[2] < 8 else ', of the third set') + (', to %05X' % (self.at(v)) if d[2] & 2 else '')
        if d and d[0] == 'battle': return 'battle %d, on ground %d' % self.fixed(d[1])
        if d and d[0] == 'thing': return ('gets %s' if d[1] < 2 else 'if the party has no %s') % self.name(d[2])
        if d and d[0] == 'goes': return 'goes to map %d at %d, %d' % d[1:]
        if d: return d[0] + ' ' + ', '.join(map(str, d[1:]))
        p = self.at(v); return name + (' to %05X' % p if p is not None and op in (0x0C, 0x48, 0xBE) else ' ' + v.hex(' ') if v.strip(b'\xff') else '')

    @classmethod
    def at(cls, v):
        """The first place that the values of a command name."""
        return next(iter(cls.named_in(v)), None)


def read_scripts(r): return r.walk(r.starts().values())


def deeds_there(op, v):
    """The same as ``Rom.deed`` for a command of the PlayStation or the WonderSwan Color; things have their numbers there."""
    if op in (0x05, 0x29): return ('says' if op == 5 else 'asks', v[0])
    if op == 0x2D: return ('flag', *v[:2])
    if op == 0x2B: return ('battle', v[0])
    if op == 0x37: return ('thing', *v[:2])
    if op == 0x03: return ('goes', *v[1:4]) if v[0] else ('goes on',)
    if op in (0x2E, 0x36): return ('takes away' if op == 0x2E else 'takes all away', v[0])
    if op == 0x2F: return ('puts', v[3], *v[1:3])
    return None


def same_deeds(r, d):
    """[(group, number, deeds on the PlayStation, here)] of every script that both have."""
    out = []
    for (g, i), p in r.starts().items():
        if g == 'more' or g == 'enter' and i >= 124: continue
        a = [x for _, v in sorted(d.walk([d.script_at(i, g) if g == 'enter' else d.script_at(i)])[0].items()) for x in [deeds_there(*v[:2])] if x]
        a = [('thing', x[1], r.from_wsc(x[2])) if x[0] == 'thing' else x for x in a]; out.append((g, i, a, [x for _, v in sorted(r.walk([p])[0].items()) for x in [r.deed(*v[:2])] if x]))
    return out


def checks(r):
    out = []; M = BOOK['maps']['count']; lines = [r.text('lines', i) for i in range(2560)]; out.append(('lines whose letters are all known', sum('<' not in s for s in lines), 2560))
    out.append(('of them with words, not their own number or a note that they are not used', sum(not re.fullmatch(r'\s*[0-9A-Fa-f]{1,3}\s*|NOT USED.*', s) for s in lines), 2560))
    good = 0
    for m in range(1, M): g = r.layer(m); good += max(max(x) for x in g) < (256 if r.header(m)['kind'] else 512)
    out.append(('maps whose layer fills its size with squares 0 to 255 (511 for those of kind 0)', good, M - 1)); ends = [r.elements(m) for m in range(M)]; at = {r.link(int(BOOK['maps']['elements'], 16) + 4 * m) for m in range(M)}
    out.append(('lists of what stands on a map that end where another begins', sum((e + 3 & ~3) in at or e in at for _, e in ends), M)); S = r.starts(); who = [x for v, _ in ends for x in v if x[0] in (2, 4) and x[1] not in (0, 16)]
    known = {n for k, n in S if k != 'enter'}; out.append(('people and squares with a number whose script is there', sum(x[1] in known for x in who), len(who)))
    seen, bad = read_scripts(r); out.append(('commands of %d scripts that can be read' % len(S), len(seen), len(seen) + len(bad)))
    out.append(('formations of monsters that are there', sum(all(m < r.count('monsters') for m, _, _ in r.formation(i)) for i in range(r.count('formations'))), r.count('formations')))
    goods = [g for i in range(BOOK['shops']['count']) for g in r.goods(i)]; out.append(('goods of the shops that have a name', sum(bool(g) for g in goods), len(goods)))
    ways = [(m, x[1]) for m, (v, _) in enumerate(ends[:M]) for x in v if x[0] == 1 and 0 < x[1] < 500]; to = [r.way(m, n) for m, n in ways]
    out.append(('ways that lead onto a map, inside of it', sum(t[0] < M and t[2] < len(r.layer(t[0])[0]) and t[3] < len(r.layer(t[0])) for t in to), len(to)))
    F = BOOK['chaos']['first']; rows = [f for m in range(F, M) for x in r.battles(m) for f in x]; out.append(('formations met in Soul of Chaos that are there', sum(0 <= f < r.count('formations') for f in rows), len(rows)))
    hoard = [x for d, n in enumerate((5, 10, 20, 40)) for f in range(n) for x in r.hoard(d, f)]; out.append(('things in its chests that have a name', sum(k == 'gil' or bool(r.name(r.number(THERE[next(a for a, b in KINDS.items() if b == k)], v))) for k, v in hoard), len(hoard)))
    shops = [x[1] for v, _ in ends[:M] for x in v if x[0] == 5 and x[1] < 0xFFFF]; out.append(('shops 0 to 38 that stand on one map each', sum(shops.count(i) == 1 for i in range(39)), 39)); return out


def against(r, d):
    """[(table, number, name, field, on the PlayStation, here)] of every row that differs. Things and armour are numbered anew."""
    out = []
    for t, first in (('monsters', 0), ('weapons', 1), ('spells', 1), ('spells_learnt', 0), ('formations', 0), ('acts', 0)):
        for i in range(d.count(t)):
            a, b = d.row(t, i), r.row(t, i + first); out += [(t, i + first, r.named(t, i + first), k, a[k], b[k]) for k in a if k in b and a[k] != b[k]]
    for i in range(252):
        k, v = d.chest(i); n = r.from_wsc(v) if k == 'thing' else None; x = (k, v) if n is None else (next(a for b, a in KINDS.items() if THERE[b] == r.split(n)[0]), r.split(n)[1])
        if x != r.chest(i) and not (k == 'event' and not r.chest(i)[1]): out.append(('chests', i, '', 'what is in it', x, r.chest(i)))
    for m in range(1, 118):
        a, c = d.layout(m), r.layer(m)
        if a and (a[0], a[1]) != (len(c[0]), len(c)): out.append(('maps', m, r.place(m), 'size', a[:2], (len(c[0]), len(c))))
        if d.encounters(m) != list(r.row('encounters', m).values()): out.append(('encounters', m, r.place(m), 'formations', d.encounters(m), list(r.row('encounters', m).values())))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('cartridge'); p.add_argument('--check', action='store_true')
    p.add_argument('--texts', nargs=2, type=int, metavar=('FIRST', 'LAST')); p.add_argument('--table', choices=sorted(BOOK['tables'])); p.add_argument('--rows', nargs=2, type=int)
    p.add_argument('--formations', action='store_true'); p.add_argument('--chests', action='store_true'); p.add_argument('--map', type=int); p.add_argument('--script', type=int); p.add_argument('--against', metavar='DISC')
    a = p.parse_args(); r = Rom(a.cartridge)
    if a.check:
        for what, x, y in checks(r): print('%-80s %d of %d' % (what, x, y))
    if a.texts:
        for i in range(a.texts[0], a.texts[1] + 1): print(i, r.text('lines', i).replace('\n', ' / '))
    if a.table:
        lo, hi = a.rows or (0, r.count(a.table) - 1)
        for i in range(lo, hi + 1): print(i, r.named(a.table, i), r.row(a.table, i))
    if a.formations:
        for i in range(r.count('formations')): print(i, ', '.join('%s %d to %d' % (r.monster(m), x, y) for m, x, y in r.formation(i)))
    if a.chests:
        for i in range(r.count('chests')): print(i, *r.chest(i))
    if a.map is not None:
        g = r.layer(a.map); print(a.map, r.place(a.map), '%d by %d squares' % (len(g[0]), len(g)))
        for x in r.elements(a.map)[0]: print('  ', *x)
        for q, (op, v, _) in sorted(r.walk([r.script_at(a.map, 'enter')])[0].items()): print('%05X  %s' % (q, r.say(op, v)))
    if a.script is not None:
        for q, (op, v, _) in sorted(r.walk([r.script_at(a.script)])[0].items()): print('%05X  %s' % (q, r.say(op, v)))
    if a.against:
        found = against(r, ff1_psx.Disc(a.against))
        for x in found: print(*x)
        print(len(found), 'differences', dict(collections.Counter(x[0] if x[0] != 'maps' else x[3] for x in found)))


if __name__ == '__main__': main()
