#!/usr/bin/env python3
"""Final Fantasy IV for WonderSwan Color (Japan, CRC32 f699d6d1): tables, texts, packed files, maps.

  python3 -B tools/ff4_wsc.py ROM --check                 # the formats read so far
  python3 -B tools/ff4_wsc.py ROM --table monsters        # one table (data/ff4_wsc.json has them all)
  python3 -B tools/ff4_wsc.py ROM --text 0 10             # texts (--battle: those of the battle)
  python3 -B tools/ff4_wsc.py ROM --map 30                # header, people, chests, doors, encounters
  python3 -B tools/ff4_wsc.py ROM --script 3C151B         # an event script in words, by its place; monsters: --monster 200
  python3 -B tools/ff4_wsc.py ROM --shops --formations --levels --names items
  python3 -B tools/ff4_wsc.py ROM --save GAME.sav         # a save of the cartridge
  python3 -B tools/ff4_wsc.py ROM --compare GBA.gba       # what differs from the Advance version

Evidence and open points: docs/games/ff4-wsc.md. The ROM is only read. Standard library only.
"""
import argparse, difflib, json, os, struct, sys, zlib
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
CODE = {'u8': 'B', 'i8': 'b', 'u16': 'H', 'u32': 'I', 'i32': 'i', 'far': 'I'}; SIZE = {'u8': 1, 'i8': 1, 'u16': 2, 'u32': 4, 'i32': 4, 'far': 4}


def unlz(b, p):
    """(bytes, place after them), routine 2000:3A50. 0 ends; 1-7F: so many bytes follow; 80 and more: repeat (low 7 bits + 3) bytes from (next byte + 1) back."""
    out = bytearray()
    while True:
        c = b[p]; p += 1
        if not c: return bytes(out), p
        if c < 0x80: out += b[p:p + c]; p += c; continue
        back = b[p] + 1; p += 1
        if back > len(out): raise ValueError('copy from before the start')
        for _ in range((c & 0x7F) + 3): out.append(out[-back])


class Rom:
    TEXTS, BATTLE, BATTLE_END = 1541, 0x1814, 0x1A0A

    def __init__(self, path):
        with open(path, 'rb') as f: self.b = f.read()
        if zlib.crc32(self.b) != 0xF699D6D1: raise ValueError('not Final Fantasy IV (Japan) for WonderSwan Color')
        with open(os.path.join(HERE, '..', 'data', 'ff4_wsc.json'), encoding='utf-8') as f: self.d = json.load(f)
        self.letters = {int(k, 16): v for k, v in self.d['letters'].items()}

    def u(self, p): return self.b[p] | self.b[p + 1] << 8

    @staticmethod
    def place(offset, segment):
        """Segments 4000 on are the last 768 KiB of the ROM; lower ones in lists of texts name banks 0 to 3."""
        a = (segment << 4) + offset; return a + 0x300000 if a >= 0x40000 else a

    def count(self, table): return self.d['tables'][table]['count']

    def row(self, table, i):
        t = self.d['tables'][table]
        if not 0 <= i < t['count']: raise IndexError('%s %d' % (table, i))
        return {n: struct.unpack_from('<' + CODE[k], self.b, int(t['at'], 16) + t['size'] * i + o)[0] for o, n, k in t['fields']}

    def string(self, p):
        """A text up to its 0. After 3 comes the number of a member, which may be 0."""
        q = p
        while self.b[q]: q += 2 if self.b[q] == 3 or self.b[q] > 0xE0 or 0x80 < self.b[q] < 0xA0 else 1
        return self.b[p:q]

    def text_at(self, i): return self.place(self.u(4 * i), self.u(4 * i + 2))

    def text(self, i): return self.words(self.string(self.text_at(i)))

    def battle_text(self, i): p = self.u(self.BATTLE + 2 * i); return '' if p == 0xFFFF else self.words(self.string(p))

    @staticmethod
    def words(s):
        """Shift-JIS; 1 starts a line, 3 names a member; other bytes below 20 are codes."""
        out = []; i = 0
        while i < len(s):
            c = s[i]; n = 2 if c == 3 or c > 0xE0 or 0x80 < c < 0xA0 else 1
            out.append('\n' if c == 1 else '{member %d}' % s[i + 1] if c == 3 else '{%X}' % c if c < 32 else s[i:i + n].decode('cp932', 'replace')); i += n
        return ''.join(out)

    # -- names and lists of the battle ------------------------------------------------------------
    NAMES = {'monsters': (0xF0000, 224), 'items': (0x386AB2, 256), 'spells': (0x383D65, 173)}      # u16 pointers into their bank; 02, letters, FF
    KNOWN, LEARNT, LEVELS, FIRST, SHOPS, FORMATIONS, SQUADS = 0x3843DF, 0x384480, 0x38033E, 0x38035A, 0x34869D, 0xF2E00, 512

    def name(self, kind, i):
        at, n = self.NAMES[kind]; o = self.u(at + 2 * i); p = (at & ~0xFFFF) + o
        if not o: return ''
        if self.b[p] != 2: return self.string(p).decode('ascii', 'replace')   # spell 0 is "none"
        return ''.join(self.letters.get(c, '{%02X}' % c) for c in self.b[p + 1:self.b.index(0xFF, p)]).rstrip()

    def levels(self, m):
        """[(level, hp least, most, mp least, most, experience in all, five attributes)]; 13 bytes a level up to 99."""
        p = 0x380000 + self.u(self.LEVELS + 2 * m); first = self.b[self.FIRST + m]; return [(first + k,) + struct.unpack_from('<4BI5b', self.b, p + 13 * k) for k in range(100 - first)]

    def lists(self, m):
        """{list: (known at the start, [(level, spell)])}"""
        out = {}
        for k in range(4):
            p, q = (self.u(t + 8 * m + 2 * k) for t in (self.KNOWN, self.LEARNT)); a = []; z = []
            if p:
                p += 0x380000
                while self.b[p] != 0xFF: a.append(self.b[p]); p += 1
            if q:
                q += 0x380000
                while self.b[q] != 0xFF:
                    level = self.b[q]; q += 1
                    while self.b[q]: z.append((level, self.b[q])); q += 1
                    q += 1
            if a or z: out[k] = a, z
        return out

    PLACES, NPLACES = 0x3711DE, 122                                            # u16 places in bank 37; the routine before the list reads it (3711B5: mov di, cs:[bx+11DE])

    def place_name(self, i):
        """Name of a place, as doors and entrances of worlds number it: 0 is unused text, 1 to 3 the three worlds, 4 to 35 floors and rooms that many places have, 36 on places of their own."""
        return self.words(self.string(0x370000 + self.u(self.PLACES + 2 * i)))

    def shop(self, i): p = 0x340000 + self.u(self.SHOPS + 2 * i); return self.b[p], list(self.b[p + 1:self.b.index(0xFF, p + 1)])

    def formation(self, i):
        """(background, u16 flags, u8 more flags, [(group, monster, x, y)], length) or None"""
        p = self.u(self.FORMATIONS + 2 * i)
        if not p: return None
        p += 0xF0000; q = p + 4; out = []
        while self.b[q] != 0xFF: out.append(tuple(self.b[q:q + 4])); q += 4
        return self.b[p], self.u(p + 1), self.b[p + 3], out, q + 1 - p

    ENTRANCES = (0x376D98, 0x376E43, 0x376E70, 0x376E94)

    def entrances(self, m):
        """([(x, y, width, height, map, x there, y there, way, name of the place)] of a world, place of the 0 that ends it). The underworld's list has no 0: the
        program (376CF9) goes on into the Moon's."""
        p = self.ENTRANCES[m]; out = []
        while self.b[p] and (m != 1 or p < self.ENTRANCES[2]): x, y, w, h, i = self.b[p:p + 5]; p += 5; out.append((x, y, w, h) + struct.unpack_from('<HBBBH', self.b, self.ENTRANCES[3] + 9 * i))
        return out, p

    def asset_at(self, i):
        """Place of a file (routine 2000:524A); records of 5 bytes: bank, u16 offset, 0, low nibble of the bank << 4."""
        for first, at, n in self.d['assets']:
            if first <= i < first + n: p = int(at, 16) + 5 * (i - first); return ((self.b[p] | self.b[p + 4] >> 4) & 0x3F) << 16 | self.u(p + 1)

    def layout(self, m):
        """(width, height, rest of the unpacked layout, unpacked floor)"""
        h = self.row('maps', m); d = unlz(self.b, self.asset_at(h['layout']))[0]; f = b'' if h['floor'] in (0, 0xFFFF) else unlz(self.b, self.asset_at(h['floor']))[0]
        return self.pair(d) + (d[4:], f)

    @staticmethod
    def pair(d): return struct.unpack_from('<2H', d)

    def people(self, m):
        h = self.row('maps', m); p = self.place(h['people'], h['people_segment']); out = []
        if not h['people_segment']: return out
        while self.b[p] != 0xFF: out.append(dict(zip(('kind', 'figure', 'x', 'y', 'way', 'move', 'value', 'speed', 'script', 'segment'), struct.unpack_from('<BBbb4B2H', self.b, p)))); p += 12
        return out

    def chests(self, m, squares):
        """Chests stand on squares 20 to 3E of the floor."""
        h = self.row('maps', m); p = self.place(h['chests'], h['chests_segment'])
        return [dict(zip(('flag', 'item', 'value', 'open', 'layer'), struct.unpack_from('<HBIBB', self.b, p + 9 * k))) for k in squares] if h['chests_segment'] else []

    def doors(self, m, squares):
        """[(map, x, y, way, name of the place, square when open, layer)] of the floor's squares 40 on."""
        p = self.row('maps', m)['doors']; return [struct.unpack_from('<HBBBHBB', self.b, 0x370000 + p + 9 * k) for k in squares] if p else []

    def encounters(self, m): p = self.row('maps', m)['encounters']; return struct.unpack_from('<9H', self.b, 0x370000 + p) if p else None


    # -- scripts ----------------------------------------------------------------------------------
    MONSTERS, ANSWERS, END = 0x397E90, 0x398050, {'event': (0x05, 0x17, 0x18, 0x19, 0x3D), 'battle': (0x00, 0x02, 0x03, 0x04, 0x20, 0x21)}

    def command(self, machine, p):
        """(number, {argument: value}, length) or None. A far pointer becomes a place in the ROM."""
        c = self.b[p]
        if machine == 'event' and c == 0xFF: return c, {}, 1
        m = self.d[machine + '_commands'].get('%02X' % c)
        if not m: return None
        q = p + 1; a = {}
        if m['args'] and m['args'][0][1] == 'list': return c, a, 1
        for f in m['args']:
            v = struct.unpack_from('<' + CODE[f[1]], self.b, q)[0]; q += SIZE[f[1]]; a[f[0]] = self.place(v & 0xFFFF, v >> 16) if f[1] == 'far' and v >> 16 else v
        return c, a, q - p

    def next(self, machine, p, c, a):
        """Places where a command may go on besides the one after it."""
        for f in self.d[machine + '_commands']['%02X' % c]['args'] if c != 0xFF else ():
            v = a.get(f[0])
            if len(f) > 2 and f[2] == 'jump' and f[1] == 'u16': yield (p & ~0xFFFF) + v
            elif len(f) > 2 and f[2] == 'script' and f[1] == 'far' and v and a.get('kind') != 8: yield v

    def ends(self, machine, c, a): return c == 0xFF or c in self.END[machine] or c == 0x55 and machine == 'event' and a['person'] == 0xFFFF

    def read(self, machine, starts):
        """({place: (command, arguments, length)}, [(place, where it came from)] of what is no command). Event scripts: every part closed by FF or by a command that
        never comes back. The list of command 08 of the battle has no length: it ends before the first place that another command uses."""
        seen = {}; loose = []; turns = {}; todo = [(p, None) for p in starts]
        while todo:
            p, why = todo.pop()
            while p not in seen:
                x = self.command(machine, p)
                if not x or not 0x340000 <= p < 0x400000: loose.append((p, why)); break
                c, a, n = x; seen[p] = c, a, n; todo += [(q, p) for q in self.next(machine, p, c, a)]
                if machine == 'battle' and c == 8:
                    turns[p] = []; q = p + 1; stop = p & ~0xFFFF | 0xFFFF
                    while q < stop and q not in seen:
                        v = (p & ~0xFFFF) + self.u(q)
                        if not 0x398210 <= v < 0x39AD6E: break
                        turns[p].append(v); q += 2
                        if v > p: stop = min(stop, v)
                    todo += [(v, p) for v in turns[p]]; break
                if self.ends(machine, c, a): break
                why = p; p += n
        S = sorted(seen)
        for p, L in turns.items():                                             # now that all places are known
            q = [x for x in S if x > p]; k = min(len(L), (q[0] - p - 1) // 2) if q else len(L); seen[p] = 8, {'places': L[:k]}, 1 + 2 * k
        return seen, loose

    def event_starts(self):
        """Scripts of people. Kind 8 names a routine instead."""
        return sorted({self.place(p['script'], p['segment']) for m in range(self.count('maps')) for p in self.people(m) if p['segment'] and p['kind'] != 8})

    def monster(self, i):
        """(script, place where its answer to a hit begins or None)"""
        a = self.u(self.ANSWERS + 2 * i); return 0x390000 + self.u(self.MONSTERS + 2 * i), 0x390000 + a if a else None

    def monster_starts(self): return sorted({p for i in range(224) for p in self.monster(i) if p})

    def part(self, machine, p, limit=2000):
        """The commands from ``p`` to the first that ends a script."""
        out = []
        while len(out) < limit:
            x = self.command(machine, p)
            if not x: break
            out.append((p,) + x); p += x[2]
            if self.ends(machine, x[0], x[1]) or machine == 'battle' and x[0] == 8: break
        return out

    def line(self, machine, p, c, a):
        if c == 0xFF: return '%06X  FF  End of this part' % p
        m = self.d[machine + '_commands']['%02X' % c]; w = []
        for f in m['args']:
            v = a.get(f[0]); k = f[2] if len(f) > 2 else ''
            if k == 'list' or v is None: continue
            if k == 'jump' and isinstance(v, int): v = '%06X' % ((p & ~0xFFFF) + v)
            elif k == 'jump': v = ' '.join('%06X' % x for x in v)
            elif f[1] == 'far': v = '%06X' % v + (' "%s"' % self.words(self.string(v)) if k == 'text' else '')
            elif k == 'text': v = '%d "%s"' % (v, (self.text if machine == 'event' else self.battle_text)(v))
            w.append('%s %s' % (f[0].replace('_', ' '), v))
        return ('%06X  %02X  %s%s' % (p, c, m['words'], ': ' + ', '.join(w) if w else '')).replace('\n', ' / ')


def maps(r): return [m for m in range(r.count('maps')) if r.row('maps', m)['layout']]


def checks(r):
    out = []; T = sorted((r.text_at(i), len(r.string(r.text_at(i))) + 1) for i in range(r.TEXTS)); say = lambda *a: out.append(a)
    U = sorted(set(T)); say('texts that end where the next begins, or at the end of a bank', sum(a + n == c or a >> 16 != c >> 16 for (a, n), (c, _n) in zip(U, U[1:])), len(U) - 1)
    A = sorted({r.asset_at(i) for i in range(0x1000, 0x1282)}); good = 0; packed = 0
    for i in maps(r):
        h = r.row('maps', i)
        for x in {h['layout'], h['floor']} - {0, 0xFFFF}:
            p = r.asset_at(x); e = unlz(r.b, p)[1]; packed += 1; good += e in A or e + 1 in A and e & 1 or p == A[-1] or not any(q >> 16 == p >> 16 and q > p for q in A)
    say('layouts and floors that end where another file begins', good, packed); n = k = 0
    for m in maps(r):
        w, h, d, f = r.layout(m); flags = r.row('maps', m)['flags']; n += 1; k += len(d) in (w * h, 2 * w * h) and len(d) >= w * h * ((flags & 1) + (flags >> 1 & 1)) and len(f) in (0, w * h, 2 * w * h)
    say('maps with one or two layers and floors of their size', k, n)
    for machine, starts, what in (('event', r.event_starts(), 'events'), ('battle', r.monster_starts(), 'monsters')):
        C, loose = r.read(machine, starts); S = sorted(C); say('commands of %s that do not run into another' % what, sum(a + C[a][2] <= z for a, z in zip(S, S[1:])) + 1, len(S)); say('  places that hold no command', len(loose), len(S))
        T = [a['text'] for c, a, _n in C.values() if 'text' in a and a['text'] < 0x10000]; say('  texts that exist', sum(t < (r.TEXTS if machine == 'event' else 251) for t in T), len(T))
    F = [(r.u(r.FORMATIONS + 2 * i), r.formation(i)) for i in range(r.SQUADS)]; F = [x for x in F if x[1]]; Q = {p for p, _f in F}; say('formations that end where another begins', sum(p + f[4] in Q or p == max(Q) for p, f in F), len(F))
    P = [r.u(r.SHOPS + 2 * i) for i in range(40)]; say('shops that end where another begins', sum(p + len(r.shop(i)[1]) + 2 in P or p == max(P) for i, p in enumerate(P)), 40); X = [r.entrances(m)[1] + (m != 1) for m in range(3)]; say('entrances of worlds that end where the next list begins', sum(a == z for a, z in zip(X, r.ENTRANCES[1:])), 3)
    N = [r.name(k, i) for k in r.NAMES for i in range(r.NAMES[k][1])]; say('names in known letters', sum('{' not in n for n in N), len(N))
    Q = [0x370000 + r.u(r.PLACES + 2 * i) for i in range(r.NPLACES)]; E = [q + len(r.string(q)) + 1 for q in Q]; M = int(r.d['tables']['maps']['at'], 16)
    say('names of places that end where the next begins (the fourth ends at their list, the last four bytes FF before the table of maps)', sum(e == z for e, z in zip(E, Q[1:])), r.NPLACES)
    say('  and those two end as said', (E[3] == r.PLACES) + (E[-1] + 4 == M and r.b[E[-1]:M] == b'\xff' * 4), 2)
    D = [d[4] for m in maps(r) for d in r.doors(m, sorted({v - 0x40 for v in r.layout(m)[3] if v >= 0x40}))] + [e[8] for k in range(3) for e in r.entrances(k)[0]]
    say('doors and entrances that name one of them', sum(x < r.NPLACES for x in D), len(D))
    E = [r.encounters(m) for m in range(r.count('maps'))]; E = [e for e in E if e]; say('encounters below 512', sum(x < 512 for e in E for x in e[:8]), 8 * len(E))
    return out


def compare(r, g):
    """[(what, equal rows, rows, [(row, field, here, Advance)])]"""
    out = []; pairs = {'monster_speed': 'monsters', 'monster_pictures': 'pictures'}
    for t in r.d['tables']:
        if t in ('maps', 'monster_pictures', 'members'): continue
        n = r.count(t); bad = []
        for i in range(n):
            a = r.row(t, i); c = g.row(pairs.get(t, t), i); bad += [(i, k, v, c[k]) for k, v in a.items() if k in c and v != c[k]]
        out.append((t, n - len({x[0] for x in bad}), n, bad))
    bad = []; n = r.count('maps')
    for m in range(n):
        a, c = r.row('maps', m), g.row('maps', m); bad += [(m, k, a[k], c[k]) for k in ('look', 'layout', 'floor', 'outside', 'flags') if a[k] != c[k]]
    out.append(('map headers', n - len({x[0] for x in bad}), n, bad)); bad = [(m, 'encounters', r.encounters(m), g.encounters(m)) for m in range(n) if r.encounters(m) != g.encounters(m)]; out.append(('encounters of maps', n - len(bad), n, bad))
    bad = []; k = 0
    for m in range(n):
        if not g.row('maps', m)['layout'] or not r.row('maps', m)['doors']: continue
        D = g.doors(m); mine = r.doors(m, [d[0] - 0x40 for d in D]); k += len(D); bad += [((m, d[0]), 'door', a, d[1:]) for a, d in zip(mine, D) if a != d[1:]]
    out.append(('doors of maps', k - len(bad), k, bad)); bad = []; k = 0
    for m in range(n):
        C = g.chests(m); mine = r.chests(m, range(len(C))); k += len(C)
        for a, c in zip(mine, C):
            want = (0xFF, c['gil']) if 'gil' in c else (c['item'], c['formation'] or 0)
            if (a['item'], a['value']) != want: bad.append(((m, c['square']), 'chest', (a['item'], a['value']), want))
        if len(mine) != len(C): bad += [((m, c['square']), 'chest', None, c) for c in C]
    out.append(('chests of maps', k - len(bad), k, bad))
    def lines(what, mine, other): bad = [(i, '', a, c) for i, (a, c) in enumerate(zip(mine, other)) if a != c]; n = max(len(mine), len(other)); out.append((what, min(len(mine), len(other)) - len(bad), n, bad))
    lines('members at the start', [r.row('members', i) for i in range(14)], [{k: g.row('members', i).get(k, r.row('members', i)[k]) for k in r.row('members', i)} for i in range(14)])
    for m in range(14): lines('levels of member %d' % m, r.levels(m), g.levels(m))
    lines('spells of members', [r.lists(m) for m in range(14)], [g.lists(m) for m in range(14)]); lines('shops', [r.shop(i) for i in range(40)], [g.shop(i) for i in range(40)])
    F = [(i, r.formation(i)) for i in range(r.SQUADS)]; lines('formations: monsters and places', [[x[1:] for x in f[3]] for _i, f in F if f], [[x[:3] for x in g.formation(i)] for i, f in F if f])
    lines('formations: background and flags', [f[:3] for _i, f in F if f], [tuple(g.row('formations', i).values()) for i, f in F if f])
    for m in range(3): lines('entrances of world %d' % m, r.entrances(m)[0], g.entrances(m))
    return out


ALIAS = {'done': 'pass', 'done_go_on': 'pass'}; OWN = {0x28: 'say', 0x1E: 'action'}       # battle commands that Advance has in one


def _walk(start, get):
    """[(name, arguments)] in the order of the flow, so that the order of the parts in the ROM does not matter."""
    out = []; seen = set(); todo = [start]
    while todo:
        q = todo.pop(0)
        while q is not None and q not in seen:
            seen.add(q); v = get(q)
            if v is None: out.append(('?', {})); break
            n, a, after, T = v
            if n in ('jump', 'jump_pause') and T: q = T[0]; continue
            out.append((n, a)); todo += [t for t in T if t not in todo]; q = None if n in ('pass', 'end', 'stay', 'by_turn') else after
    return out


def monster_flow(r, g, p):
    C, _loose = r.read('battle', [p]); keep = lambda a: {k: v for k, v in a.items() if k not in ('to', 'places', 'routine', 'script')}
    def get(q):
        if q not in C: return None
        c, a, n = C[q]; m = r.d['battle_commands']['%02X' % c]; name = g.commands[int(m['advance'], 16)]['name'] if 'advance' in m else OWN.get(c, m['name'])
        return ALIAS.get(name, name), keep(a), q + n, list(dict.fromkeys(a['places'])) if c == 8 else list(r.next('battle', q, c, a))
    return _walk(p, get)


def advance_flow(g, script, offset):
    L = {}; T = {}
    def get(k):
        if (k[0], 0) not in L:
            K = g.script(k[0])[0]
            for (q, c, x), n in zip(K, [q for q, _c, _x in K[1:]] + [None]): L[k[0], q] = c, x, (k[0], n) if n is not None else None
            for a, t, o in g.targets(k[0]): T.setdefault((k[0], a), []).append((t, o))
        if k not in L or L[k][0] in (None, 0xFF): return None
        c, x, n = L[k]; name = g.commands[c]['name']; return ALIAS.get(name, name), {a: v for a, v in x.items() if a not in ('to', 'places', 'routine', 'script')}, n, list(dict.fromkeys(T.get(k, [])))
    return _walk((script, offset), get)


def compare_monsters(r, g):
    """[(monster, 0 script or 1 answer, [what differs])]. Numbers that only moved do not count: texts +266, pictures and new shapes +62, groups of status."""
    out = []; moved = {('text', 266), ('picture', 62), ('monster', 62)}; group = {39: 0, 40: 2, 41: 1}
    for i in range(224):
        a = g.row('monster_reactions', i)
        for w, (p, q) in enumerate(zip(r.monster(i), ((g.row('monster_scripts', i)['script'], 0), (a['script'], a['place'])))):
            if not p and not q[0]: continue
            if not p or not q[0]: out.append((i, w, ['only one has it'])); continue
            A, Z = monster_flow(r, g, p), advance_flow(g, *q); a_, z_ = [x[0] for x in A], [x[0] for x in Z]
            if a_ != z_: d = ['-[%s] +[%s]' % (' '.join(a_[i1:i2]), ' '.join(z_[j1:j2])) for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a_, z_, False).get_opcodes() if t != 'equal']
            else: d = ['%s %s %s here, %s Advance' % (x[0], k, v, y[1][k]) for x, y in zip(A, Z) for k, v in x[1].items() if k in y[1] and v != y[1][k] and (k, y[1][k] - v) not in moved and not (k == 'group' and group.get(v) == y[1][k]) and k != 'bits']
            out.append((i, w, d))
    return out


# -- scripts of people ----------------------------------------------------------------------------
def _event_line(r, g, p):
    """Commands to the end of the part under Advance's names; window, text, key and wait together are one message."""
    out = []
    for q, c, a, _n in r.part('event', p):
        k = 0xFF if c == 0xFF else int(r.d['event_commands']['%02X' % c].get('advance', '1000'), 16)
        if 8 <= k <= 0x14: out += [] if out and out[-1][0] == 'message' else [('message', q, {}, c)]
        elif k != 0xFF: out.append((g.commands[k]['name'] if k in g.commands else 'own %02X' % c, q, a, c))
    while out and out[-1][0] == 'stay': out.pop()
    return out


def _advance_line(g, script, offset, cache):
    if script not in cache: cache[script] = g.script(script)[0]
    out = []
    for q, c, a in cache[script]:
        if q < offset: continue
        if c in (None, 0xFF, 0xA5): break
        if 8 <= c <= 0x14: out += [] if out and out[-1][0] == 'message' else [('message', q, {}, c)]
        else: out.append((g.commands[c]['name'], q, a, c))
        if c in (0x05, 0x0F, 0x10, 0x1D, 0x43): break
    while out and out[-1][0] == 'stay': out.pop()
    return out


def compare_events(r, g):
    """[(place, (script, offset) of Advance, (map, person) it was reached from, [what differs])]: pairs start at the same person of the same map and go on along jumps that both have."""
    todo = []; out = []; seen = set(); cache = {}
    for m in range(r.count('maps')): todo += [(r.place(x['script'], x['segment']), (y['script'], y['offset']), (m, i)) for i, (x, y) in enumerate(zip(r.people(m), g.people(m))) if x['segment'] and x['kind'] != 8]
    while todo:
        p, q, whence = todo.pop(0)
        if p in seen: continue
        seen.add(p); A, Z = _event_line(r, g, p), _advance_line(g, *q, cache); d = []
        for t, i1, i2, j1, j2 in difflib.SequenceMatcher(None, [x[0] for x in A], [x[0] for x in Z], False).get_opcodes():
            if t != 'equal': d.append('-[%s] +[%s]' % (' '.join(x[0] for x in A[i1:i2]), ' '.join(x[0] for x in Z[j1:j2]))); continue
            for x, y in zip(A[i1:i2], Z[j1:j2]):
                if x[0] == 'message': continue
                args = g.commands[y[3]]['args']
                for f in r.d['event_commands']['%02X' % x[3]]['args']:
                    v = x[2].get(f[0]); k = next((k for k, h in enumerate(args) if h[0] == f[0] and len(h) > 2 and h[2] == 'jump' and h[1] != 'u16x32'), None)
                    if len(f) < 3 or f[2] not in ('jump', 'script') or not v or k is None: continue
                    todo.append(((x[1] & ~0xFFFF) + v if f[1] == 'u16' else v, g.goal(q[0], y[2][f[0]], y[2][args[k + 1][0]] if k + 1 < len(args) and 'script' in args[k + 1][0] else 0xFFFF), whence))
        out.append((p, q, whence, d))
    return out


class Save:
    """The 32 KiB of the cartridge's memory (code 3233EC, 32346E, 323540): four games of 0x807 bytes from 2250, the console's memory 1C8B to 2491 as it is; the
    interrupted game 426C (the same and 2724 to 2AE9 at 75B6); u32 sums of the bytes at 797C (games) and 798C (426C to 797B), 0 = empty, FFFFFFFF = broken; 7990 the last game."""
    SIZE, FIRST, MEMBERS, NAMES, MEMBER = 0x807, 0x2250, 0x12, 0x34E, 0x45

    def __init__(self, b):
        if len(b) != 0x8000: raise ValueError('a save has 32768 bytes')
        self.b = b

    def state(self, i):
        want = struct.unpack_from('<I', self.b, 0x797C + 4 * i)[0]; p, e = (self.FIRST + self.SIZE * i, self.FIRST + self.SIZE * (i + 1)) if i < 4 else (0x426C, 0x797C)
        return 'empty' if not want else 'good' if want == sum(self.b[p:e]) else 'broken'

    def game(self, i):
        p = self.FIRST + self.SIZE * i; d = self.b[p:p + self.SIZE]; u = lambda o, n=2: int.from_bytes(d[o:o + n], 'little'); M = []
        for k in range(12):
            q = self.MEMBERS + self.MEMBER * k; M.append({'hp': u(q), 'hp_most': u(q + 2), 'mp': u(q + 4), 'mp_most': u(q + 6), 'member': d[q + 10], 'level': d[q + 11], 'attributes': tuple(d[q + 12:q + 17]), 'equipment': tuple(d[q + 35:q + 45]), 'exp': u(q + 0x3F, 4)})
        return {'party': tuple(d[2:7]), 'gil': u(0x6F3, 4), 'map': u(0x636), 'items': [(d[o], d[o + 1]) for o in range(0x536, 0x636, 2) if d[o]], 'flags': d[0x6F7:0x807], 'members': M}


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom'); A.add_argument('--check', action='store_true'); A.add_argument('--table')
    A.add_argument('--script', type=lambda x: int(x, 16)); A.add_argument('--monster', type=int); A.add_argument('--text', type=int, nargs='+'); A.add_argument('--battle', action='store_true'); A.add_argument('--map', type=int); A.add_argument('--compare'); A.add_argument('--full', action='store_true')
    A.add_argument('--save'); A.add_argument('--shops', action='store_true'); A.add_argument('--formations', action='store_true'); A.add_argument('--levels', action='store_true'); A.add_argument('--names', choices=sorted(Rom.NAMES)); a = A.parse_args(); r = Rom(a.rom)
    if a.check:
        for name, n, of in checks(r): print('%-68s %d of %d' % (name, n, of))
    if a.table:
        for i in range(r.count(a.table)): print(i, ' '.join('%s=%s' % x for x in r.row(a.table, i).items()))
    if a.text:
        for i in range(a.text[0], a.text[-1] + 1): print(i, (r.battle_text if a.battle else r.text)(i).replace('\n', ' / '))
    if a.map is not None:
        m = a.map; print(r.row('maps', m)); f = b''
        if r.row('maps', m)['layout']: w, h, _d, f = r.layout(m); print('%d x %d squares' % (w, h))
        for p in r.people(m): print('  person', p)
        for c in r.chests(m, sorted({v - 0x20 for v in f if 0x20 <= v < 0x3F})): print('  chest ', c)
        for d in r.doors(m, sorted({v - 0x40 for v in f if v >= 0x40})): print('  door  ', d)
        print('  fights', r.encounters(m))
    if a.script or a.monster is not None:
        machine, starts = ('event', [a.script]) if a.script else ('battle', [p for p in r.monster(a.monster) if p]); C, _l = r.read(machine, starts)
        for p in sorted(C): print(r.line(machine, p, C[p][0], C[p][1]))
    item = lambda i: r.name('items', i)
    if a.names:
        for i in range(r.NAMES[a.names][1]): print(i, r.name(a.names, i))
    if a.shops:
        for i in range(40): k, L = r.shop(i); print(i, 'kind %d:' % k, ', '.join(map(item, L)))
    if a.formations:
        for i in range(r.SQUADS):
            f = r.formation(i)
            if f: print(i, 'background %d, flags %04X %02X:' % f[:3], ', '.join('%s (group %d; %d, %d)' % (r.name('monsters', m), k, x, y) for k, m, x, y in f[3]))
    if a.levels:
        for m in range(14):
            print('member', m, r.row('members', m), {k: (v[0], v[1]) for k, v in r.lists(m).items()})
            for x in r.levels(m): print('  ', *x)
    if a.save:
        with open(a.save, 'rb') as f: v = Save(f.read())
        for i in range(5):
            print('game %d' % i if i < 4 else 'interrupted game', v.state(i))
            if i < 4 and v.state(i) == 'good':
                for k, x in v.game(i).items(): print('  ', k, x.hex() if isinstance(x, bytes) else x)
    if a.compare:
        from ff4_gba import Rom as Advance
        for what, n, of, bad in compare(r, Advance(a.compare)):
            print('%-22s %d of %d equal, %d fields differ' % (what, n, of, len(bad)))
            for x in bad if a.full else bad[:9]: print('   ', *x)
        g = Advance(a.compare); M = compare_monsters(r, g); E = compare_events(r, g)
        for what, L in (('scripts of monsters', [('%d %s%s' % (i, r.name('monsters', i), ' (answer)' * w), d) for i, w, d in M]), ('parts of event scripts', [('%06X = %d+%d, map %d person %d' % ((p,) + q + w), d) for p, q, w, d in E])):
            bad = [x for x in L if x[1]]; print('%-22s %d of %d equal' % (what, len(L) - len(bad), len(L)))
            for x in bad if a.full else bad[:9]: print('   ', x[0] + ':', '; '.join(x[1])[:400])
    return 0


if __name__ == '__main__': sys.exit(main())
