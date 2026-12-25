#!/usr/bin/env python3
"""Final Fantasy II for i-mode phones (two dumps): tables, texts, maps, scripts, chests, pictures, songs and saves. Page: docs/games/ff2-imode.md.

  python3 -B tools/ff2_imode.py DUMP.sp --check                             what the page claims
  python3 -B tools/ff2_imode.py DUMP.sp --table monsters [--row 5]          a table (names in data/ff2_imode.json)
  python3 -B tools/ff2_imode.py DUMP.sp --map 4                             a map: people, squares that act, chests, scripts
  python3 -B tools/ff2_imode.py DUMP.sp --saves                             the saved games
  python3 -B tools/ff2_imode.py DUMP.sp --out DIR [--maps 0 4]              pictures and maps as PNG, songs and sounds as they are
  python3 -B tools/ff2_imode.py DUMP.sp --against OTHER.sp | GAME.wsc | DAWN.gba    what differs from the other dump, the WonderSwan Color or Dawn of Souls

The scratchpad is laid out as that of the first game (tools/ff1_imode.py): three saves, the interrupted game, ten lots. Read-only, standard library only; keep the output local."""
import argparse, functools, json, os, struct, sys
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff1_imode  # noqa: E402
from ff1_imode import Reader, known, lots, parts, program, scratchpad, unzipped  # noqa: E402
from ff1_psx_media import Picture  # noqa: E402

with open(os.path.join(HERE, '..', 'data', 'ff2_imode.json'), encoding='utf8') as f: BOOK = json.load(f)
Map = namedtuple('Map', 'squares triggers kinds people scripts'); Person = namedtuple('Person', 'x y kind script flag facing look colours pace walks')
signed = lambda b: struct.unpack('b', b)[0]


class Anx(ff1_imode.Anx):
    """A picture file of the fourth kind: with a name, a picture's kind before its length, and bytes where the third has words."""
    def __init__(self, b):
        r = Reader(b); self.head = r.raw(3); self._cut = {}
        if self.head != b'IAN': raise ValueError('no IAN')
        self.kind = r.u1(); self.name = r.raw(r.u1()).decode('cp932'); used, room = r.u1(), r.u1(); self.images = [None] * room
        for _ in range(used): k, more = r.u1(), r.u1(); b = r.raw(r.u4()); self.images[k] = self._recoloured(b) if more else [b]
        self.pieces = [tuple(r.raw(5)) for _ in range(r.u1())]
        self.frames = self._some(r, lambda: r.raw(r.u2())); self.courses = self._some(r, lambda: [tuple(r.raw(2)) for _ in range(r.u1())]); self.shows = self._some(r, lambda: r.raw(r.u2())); r.done('IAN')

    def steps(self, i, x=0, y=0, colours=0, deep=0):
        r = Reader(self.frames[i])
        while r.p < len(r.b):
            op = r.u1()
            if op == 0: turned, piece, u, v = r.raw(4); yield 'piece', turned, piece, colours, x + u, y + v
            elif op == 1:
                c, k, u, v = r.raw(4)                                      # FF: the colours stay
                if deep < 8 and k in self.frames: yield from self.steps(k, x + u, y + v, colours if c == 255 else c, deep + 1)
            elif op == 2: c = tuple(r.raw(3)); u, v, w, h = r.raw(4); yield 'box', c, x + u, y + v, w, h
            elif op == 255: return
            else: raise ValueError('frame %d: step %d' % (i, op))


class Game:
    """A dump: ``path`` of the .sp. Of the .jar beside it, or ``jar``, only two short lists of sums are needed: those in chests and those that monsters leave."""
    book = BOOK

    def __init__(self, path, jar=None):
        self.path = path; self.pad = scratchpad(path); self.jar = program(path, jar); L = lots(self.pad, BOOK['lots_at'])
        if len(L) != len(BOOK['lots']): raise ValueError('no lots of Final Fantasy II for i-mode')
        self.known = known(BOOK, L); self.lots = {k: parts(unzipped(b)[1]) for k, b in zip(BOOK['lots'], L)}

    def parts(self, lot): return self.lots[lot]

    # ---- texts and tables
    @functools.cached_property
    def texts(self): r = Reader(self.lots['tables'][0]); r.u2(); n = r.u2(); r.u1(); out = [r.text() for _ in range(n)]; r.done('texts'); return out

    def count(self, table): return len(self._table(table))

    @functools.lru_cache(maxsize=None)
    def _table(self, name):
        """u16 fields, u16 rows, the kind of each field (2 s8, 3 u8, 4 s16, 5 u16), the rows."""
        t = BOOK['tables'][name]; r = Reader(self.lots['tables'][t['part']]); many, rows = r.u2(), r.u2(); how = [{2: ('b', 1), 3: ('B', 1), 4: ('>h', 2), 5: ('>H', 2)}[k] for k in r.raw(many)]; out = []
        if many != len(t['fields']): raise ValueError('%s has %d fields' % (name, many))
        for _ in range(rows): p = r.p; v = [struct.unpack(f, r.raw(n))[0] for f, n in how]; out.append((dict(zip(t['fields'], v)), r.b[p:r.p]))
        r.done(name); return out

    def row(self, table, i): return dict(self._table(table)[i][0])
    def record(self, table, i): return self._table(table)[i][1]

    @functools.cached_property
    def gil(self):
        """{'chests': ..., 'rewards': ...}: lists of sums out of the program; empty without it."""
        out = {}
        for name, (c, n) in BOOK['gil']['lists'].items(): out[name] = next((v for (_f, h), v in self.jar.fields(c).items() if h == '[S' and isinstance(v, list) and len(v) == n), []) if self.jar else []
        return out

    def reward(self, v): return ('nothing', 0) if not v else ('thing', v) if v < 240 else ('gil', (self.gil['rewards'] or [None] * 16)[v - 240])

    def said(self, table, i, field='name'): n = self.row(table, i)[field]; return self.texts[n] if n else ''
    def name(self, i): return self.said('things', i) if 0 < i < self.count('things') else ''
    def monster(self, i): return self.said('monsters', i) if 0 <= i < self.count('monsters') else ''
    def spell(self, i): return self.said('spells', i) if 0 < i < self.count('spells') else ''
    def formation(self, i): r = self.row('formations', i); return [(r['monster_%d' % k], r['number_%d' % k], r['other_%d' % k]) for k in range(4) if r['monster_%d' % k] != 255]

    def place(self, m, x=0, y=0):
        if m == 0: return 'World' if not (x or y) else self.texts[BOOK['place_names'] + self.row('regions', y // 4)['x_%d' % (x // 4)]]
        r = self.row('maps', m); f = r['floor']
        if r['place'] == 255: return ''
        name = self.texts[BOOK['place_names'] + r['place']]
        if f > 10: return name + 'の' + ('村' if m == 2 else self.texts[BOOK['rooms'] + f])     # a town, or what one does in a room of it
        return name + (' %dF' % f if f > 0 else ' B%d' % -f if f else '')

    def _member(self, r):
        out = {}
        for name, kind, n in BOOK['member']: v = [r.value(kind) for _ in range(n)]; out[name] = v[0] if n == 1 else v
        return out

    def members(self):
        r = Reader(self.lots['tables'][BOOK['members']['part']]); r.raw(6); n = r.u2(); size = r.u1(); L = [int.from_bytes(r.raw(size), 'big') for _ in range(n)]; out = []        # as a file of parts, but for a length of 0
        for k in L: p = r.p; out.append(self._member(r)); assert r.p == p + k
        r.done('members'); return out

    # ---- maps
    @functools.lru_cache(maxsize=None)
    def layout(self, n):
        """squares[y][x] (bit 7: a sign over it); triggers [(x, y, script)]; kinds; people; scripts."""
        r = Reader(self.lots['maps'][n]); w, h = r.u2(), r.u2(); C = [r.raw(h) for _ in range(w)]; squares = [bytes(c[y] for c in C) for y in range(h)]; triggers = [(r.u1(), r.u1(), signed(r.raw(1))) for _ in range(r.u1())]
        kinds = [tuple(r.raw(6)) for _ in range(r.u1())]; first = max([t[2] for t in triggers], default=0); first = max(first, 0) + 1; people = []
        for _ in range(r.u1()): x, y, k = r.raw(3); f, facing, look, colours, pace, walks = kinds[k]; people.append(Person(x, y, k, first + k, f, facing, -1 if look == 255 else look, colours, pace, walks))
        scripts = r.lists(); r.done('map'); return Map(squares, triggers, kinds, people, scripts)

    def map(self, m): return self.layout(self.row('maps', m)['layout'])
    def maps(self): return range(self.count('maps'))
    def common(self): return self.layout(len(self.lots['maps']) - 1).scripts

    def chests(self):
        """[(map, x, y, thing or None, gil or None)]."""
        n = BOOK['gil']['lists']['chests'][1]; G = self.gil['chests'] or [None] * n; return [(r['map'], r['x'], r['y'], None if r['holds'] >= 256 - n else r['holds'], G[255 - r['holds']] if r['holds'] >= 256 - n else None) for r in (self.row('chests', i) for i in range(self.count('chests')))]

    def guard(self, i): n = i - BOOK['guards_from']; return n if n >= 0 else None      # the formation that jumps out of chest ``i``

    # ---- scripts
    def listing(self, code):
        """[(place, command, values)] of a script; raises when it does not end with its last byte. Jumps are given as the place they lead to."""
        r = Reader(code); out = []
        while r.p < len(code):
            p = r.p; op = r.u1(); name = BOOK['commands'].get(str(op))
            if name is None: raise ValueError('command %d at %d' % (op, p))
            how = name[1]
            if how == 'text': v = [r.text()]
            elif how == 'read' or how == 'write': k = r.u1(); v = [k, *r.raw(BOOK['values_' + ('read' if how == 'read' else 'written')][str(k)][1])]
            elif how == 'walks': v = [(r.u1(), list(r.raw(r.u1()))) for _ in range(r.u1())]
            elif how == 'j': n = r.u2(); v = [r.p + (n - 65536 if n > 32767 else n)]
            else: v = [r.u2() if k == 'w' else signed(r.raw(1)) if k == 's' else r.u1() for k in how]
            out.append((p, op, v))
        return out

    def told(self, op, v):
        """A command in words."""
        name = BOOK['commands'][str(op)][0]
        if op == 10: return 'says ' + v[0].replace('%n', ' / ').replace('%c', ' // ')
        if op in (13, 14): what, _n = BOOK['values_' + ('read' if op == 13 else 'written')][str(v[0])]; return ('value of ' if op == 13 else 'sets ') + what + (' %s' % ', '.join(map(str, v[1:])) if v[1:] else '')
        if op == 12: return 'number %d' % v[0]
        if op == 15: return BOOK['sums'][v[0]]
        if op == 4: return 'to map %d %s at %d,%d' % (v[0], self.place(v[0]), v[1], v[2])
        if op == 5: return 'battle with ' + ', '.join(self.monster(k) for k, *_n in self.formation(v[1])) + ' (formation %d, ground %d)' % (v[1], v[0])
        if op == 6: r = self.row('shops', v[0]); return 'shop %d: ' % v[0] + ', '.join(self.name(x) for x in r.values() if x)
        if op in (19, 20): return name + ' ' + self.name(v[0]) + (' x %d' % v[1] if op == 20 else '')
        return name + (' ' + ', '.join(map(str, v)) if v else '')

    def lines(self): return [(m, i, v[0]) for m in range(len(self.lots['maps'])) for i, s in enumerate(self.layout(m).scripts) for _p, op, v in self.listing(s) if op == 10]

    # ---- pictures and sound
    @functools.lru_cache(maxsize=None)
    def pictures(self, lot): return [Anx(b) if len(b) > 1 else None for b in self.lots[lot]]

    def tiles(self, m): t = self.row('tile_sets', self.row('maps', m)['squares']); return self.pictures('tiles')[t['sheet']].drawn(t['frame'])

    def map_picture(self, m, x=0, y=0, w=None, h=None):
        S = self.map(m).squares; sheet, x0, y0 = self.tiles(m); w = w or len(S[0]) - x; h = h or len(S) - y; to = Picture(16 * w, 16 * h)
        for j in range(h):
            for i in range(w):
                t = S[y + j][x + i] & 127; u, v = t % 16 * 16 - x0, t // 16 * 16 - y0
                if 0 <= u and u + 16 <= sheet.width and 0 <= v and v + 16 <= sheet.height:
                    for k in range(16): to.rows[16 * j + k][64 * i:64 * i + 64] = sheet.rows[v + k][4 * u:4 * u + 64]
        return to

    def songs(self): return self.lots['songs']
    def sounds(self): return self.lots['sounds']

    def word(self, n): return self.texts[BOOK['words']['first'] + n - 1]                          # a word to learn, 1 to 15

    # ---- saves
    def save(self, i):
        """Saved game 0 to 2 as a dictionary (3: the interrupted one)."""
        S = BOOK['save']; r = Reader(self.pad, (*S['at'], S['interrupted'])[i]); G = {'members': [self._member(r) for _ in range(5)]}; G['things'] = [tuple(r.raw(2)) for _ in range(188)]
        G['gil'], G['steps'], G['seconds'] = r.u4(), r.u4(), r.u4(); G['words'] = list(r.raw(15)); G['map'] = r.u2(); G['zone'] = r.u1(); G['places'] = [tuple(r.raw(3)) for _ in range(4)]; G['travels'] = r.u1()
        bits = lambda: [k for n in range(32) for k in range(8 * n, 8 * n + 8) if w[n] >> k % 8 & 1]; w = [r.u2() for _ in range(32)]; G['flags'] = bits(); w = [r.u2() for _ in range(32)]; G['opened'] = bits(); G['settings'] = r.u2(); G['name'] = r.text()
        G['party'] = r.u1(); G['ways_back'] = [tuple(r.raw(3)) for _ in range(22)]; G['last'] = [signed(r.raw(1)), r.u1(), r.u4()]; return G

    def saved(self): return [i for i in range(3) if any(self.pad[BOOK['save']['at'][i]:][:1200])]


def checks(g):
    """[(what, how many, of how many)]: what the page of this game claims."""
    T = BOOK['tables']; out = [('tables read to their last byte', sum(g.count(t) > 0 for t in T) + 2, len(g.lots['tables'])), ('texts', len(g.texts), len(g.texts)), ('members read to their last byte', len(g.members()), len(g.members()))]; M = [g.layout(i) for i in range(len(g.lots['maps']))]
    assert len(g.texts) and len(M); out.append(('layouts read to their last byte', len(M), len(g.lots['maps']))); S = [s for m in M for s in m.scripts]; good = 0
    for s in S:
        try: L = g.listing(s); good += {v[0] for _p, op, v in L if op in (16, 17, 29)} <= {p for p, *_ in L} | {len(s)}
        except ValueError: pass
    out += [('scripts read to their last byte, jumps on commands', good, len(S)), ('lines said', len(g.lines()), len(g.lines()))]
    out.append(('people whose script is there', sum(p.script < len(m.scripts) for m in M[:-1] for p in m.people), sum(len(m.people) for m in M[:-1])))     # the others stand silent: figures of the party in scenes, keepers, dancers
    out.append(('squares whose script is there', sum(-1 <= t[2] < len(m.scripts) for m in M[:-1] for t in m.triggers), sum(len(m.triggers) for m in M[:-1])))
    P = [a for lot in BOOK['pictures'] for a in g.pictures(lot) if a]; [list(a.steps(k)) for a in P for k in a.frames]; out.append(('pictures read to their last byte', len(P), sum(len(b) > 1 for lot in BOOK['pictures'] for b in g.lots[lot])))
    C = g.chests(); out.append(('chests on a square of their kind', sum(0 <= y < len(g.map(m).squares) and x < len(g.map(m).squares[0]) and g.map(m).squares[y][x] == 2 for m, x, y, *_ in C), len(C)))
    out.append(('songs and sounds that are MFi', sum(b[:4] == b'melo' for b in g.songs() + g.sounds()), sum(len(b) > 1 for b in g.songs() + g.sounds()))); return out


def against(g, o):
    """[(table or lot, number, field, here, there)] beside the other dump."""
    out = [('texts', i, 'text', a, b) for i, (a, b) in enumerate(zip(g.texts, o.texts)) if a != b]
    for t in BOOK['tables']: out += [(t, i, k, g.row(t, i)[k], o.row(t, i)[k]) for i in range(min(g.count(t), o.count(t))) for k in g.row(t, i) if g.row(t, i)[k] != o.row(t, i)[k]]
    return out + [(lot, i, 'bytes', len(a), len(b)) for lot in BOOK['lots'] for i, (a, b) in enumerate(zip(g.lots[lot], o.lots[lot])) if a != b]


def beside(g, w):
    """[(table, number, field, there, here)]: every number of the tables that a WonderSwan Color cartridge or Dawn of Souls (ff2_gba) has too, what chests hold and what things cost."""
    out = []
    for t in ('monsters', 'formations', 'weapons', 'armour', 'spells', 'uses', 'acts', 'rewards', 'groups'):
        first = t == 'spells'
        for i in range(min(w.count(t), g.count(t) - first)):
            there, here = w.row(t, i), g.row(t, i + first)
            out += [(t, i, k, there[k], here[k]) for k in there if k in here and here[k] != there[k]]
    for i in range(64): out += [('zones', i, k, w.row('world_zones', i + n)['group'], g.row('zones', i)[k]) for k, n in (('group', 0), ('group_later', 64)) if w.row('world_zones', i + n)['group'] != g.row('zones', i)[k]]
    here, there = ({}, {})
    for i, (m, _x, _y, thing, gil) in enumerate(g.chests()): here.setdefault(BOOK['maps_from_wsc'].get(str(m), m), []).append((('thing', thing) if gil is None else ('gil', gil), g.guard(i)))
    for m in range(1, g.count('maps')):
        for way in w.ways(m)[0]:
            if way[3] in (75, 'chest'): v = w.chest(way[4]); there.setdefault(m, []).append((('thing', v[1]) if v[0] == 'guarded' else tuple(v[:2]), None if way[4] < 224 else way[4] - 224))
    for m in sorted({*here, *there}):
        a, b = sorted(there.get(m, []), key=str), sorted(here.get(m, []), key=str)
        if a != b: out.append(('chests', m, 'hold', a, b))
    asked = {t: p for s in range(w.count('shops')) for t, p in w.shop(s)[1] if t}
    return out + [('prices', t, 'gil', p, 2 * g.row('things', t)['price']) for t, p in sorted(asked.items()) if t < g.count('things') and p != 2 * g.row('things', t)['price']]


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('path'); add('--check', action='store_true'); add('--table'); add('--row', type=int); add('--map', type=int); add('--saves', action='store_true')
    add('--out'); add('--maps', type=int, nargs='*', default=[]); add('--against'); a = p.parse_args(); g = Game(a.path)
    if a.check: [print('%-60s %d of %d' % x) for x in checks(g)]
    if a.table:
        for i in range(g.count(a.table)) if a.row is None else [a.row]: r = g.row(a.table, i); print(i, {k: g.texts[v] if k in ('name', 'told', 'told_long', 'told_more') else v for k, v in r.items()})
    if a.map is not None:
        M = g.map(a.map); print(a.map, g.place(a.map), g.row('maps', a.map), '%d x %d' % (len(M.squares[0]), len(M.squares))); [print('person', *q) for q in M.people]; [print('square', *t) for t in M.triggers]
        [print('chest', c[1], c[2], g.name(c[3]) if c[3] is not None else '%s gil' % c[4]) for c in g.chests() if c[0] == a.map]
        for i, s in enumerate(M.scripts):
            print('script', i); [print('   %04X  %s' % (q, g.told(op, v))) for q, op, v in g.listing(s)]
    if a.saves:
        for i in g.saved(): s = g.save(i); print(i + 1, g.place(s['map']), '%d gil, %d:%02d' % (s['gil'], s['seconds'] // 3600, s['seconds'] // 60 % 60), [(m['name'], '%d/%d' % tuple(m['hp'])) for m in s['members'][:s['party']]])
    if a.against:
        if a.against.lower().endswith('.wsc'): import ff2_wsc; D = beside(g, ff2_wsc.Rom(a.against))
        elif a.against.lower().endswith('.gba'): import ff2_gba; D = beside(g, ff2_gba.Rom(a.against))
        else: D = against(g, Game(a.against))
        [print(*[str(x)[:120] for x in d]) for d in D]; print(len(D), 'differences')
    if a.out:
        os.makedirs(a.out, exist_ok=True)
        def save(name, b):
            with open(os.path.join(a.out, name), 'wb') as f: f.write(b)
        for lot in BOOK['pictures']:
            for i, x in enumerate(g.pictures(lot)):
                for k in x.frames if x else ():
                    d = x.drawn(k)
                    if d: save('%s_%02d_%03d.png' % (lot, i, k), d[0].png())
        for m in a.maps: save('map%03d.png' % m, g.map_picture(m).png())
        for n, L in (('song', g.songs()), ('sound', g.sounds())): [save('%s%02d.mld' % (n, i), b) for i, b in enumerate(L) if len(b) > 1]


if __name__ == '__main__': main()
