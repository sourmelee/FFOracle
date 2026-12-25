#!/usr/bin/env python3
"""Final Fantasy for i-mode phones (2004, four dumps): tables, texts, maps, scripts, chests, pictures, songs and saves. Page: docs/games/ff1-imode.md.

  python3 -B tools/ff1_imode.py DUMP.sp --check                             what the page claims
  python3 -B tools/ff1_imode.py DUMP.sp --table monsters [--row 5]          a table (names in data/ff1_imode.json)
  python3 -B tools/ff1_imode.py DUMP.sp --map 4                             a map: people, triggers, chests, scripts
  python3 -B tools/ff1_imode.py DUMP.sp --saves                             the saved games
  python3 -B tools/ff1_imode.py DUMP.sp --out DIR [--maps 0 4]              pictures and maps as PNG, songs and sounds as they are
  python3 -B tools/ff1_imode.py DUMP.sp --against OTHER.sp | GAME.wsc       what differs from another dump, or from the WonderSwan Color

The scratchpad (.sp, 64 bytes of the dump before it) holds three saves, the interrupted game and twelve lots: a .jar each with one file NAME.out of parts. The .jar beside it (same
name) holds the program; only the contents of the chests, the names of classes and a few constants come from there. Read-only, standard library only; keep the output local."""
import argparse, functools, glob, io, json, os, struct, sys, zipfile, zlib
from collections import namedtuple

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import jclass  # noqa: E402
from ff4_phone_media import image  # noqa: E402
from ff1_psx_media import Picture  # noqa: E402

with open(os.path.join(HERE, '..', 'data', 'ff1_imode.json'), encoding='utf8') as f: BOOK = json.load(f)
Map = namedtuple('Map', 'head squares triggers people scripts'); Person = namedtuple('Person', 'x y script facing look colours walks there')
CLEAR = bytes(4)


class Reader:
    """Big-endian values one after another, as Java's DataInputStream reads them."""
    def __init__(self, b, p=0): self.b, self.p = b, p

    def raw(self, n):
        if self.p + n > len(self.b): raise ValueError('ends at %d, wanted %d more at %d' % (len(self.b), n, self.p))
        self.p += n; return self.b[self.p - n:self.p]

    def u1(self): return self.raw(1)[0]
    def u2(self): return int.from_bytes(self.raw(2), 'big')
    def u4(self): return int.from_bytes(self.raw(4), 'big')
    def text(self): return self.raw(self.u2()).decode('cp932', 'backslashreplace')      # the first version has signs of the phone among the letters
    def utf(self): return self.raw(self.u2()).decode('utf8', 'replace')
    def value(self, kind): return {'u8': self.u1, 'u16': self.u2, 'u32': self.u4, 'text': self.text}[kind]()
    def lists(self): return [self.raw(self.u2()) for _ in range(self.u2())]

    def done(self, what=''):
        if self.p != len(self.b): raise ValueError('%s ends at %d of %d' % (what, self.p, len(self.b)))


def parts(b):
    """The parts of a file ``.out``: two bytes, u32 length of all parts, u16 how many, size of a length, the lengths, the parts."""
    r = Reader(b); r.raw(2); whole = r.u4(); n = r.u2(); size = r.u1(); L = [int.from_bytes(r.raw(size), 'big') for _ in range(n)]; out = [r.raw(k) for k in L]; r.done('parts')
    if sum(L) != whole: raise ValueError('parts of %d bytes, not %d' % (sum(L), whole))
    return out


def scratchpad(path):
    """The 400 KB of a dump without the 64 bytes before them (sizes of the scratchpads, FF where there is none)."""
    with open(path, 'rb') as f: b = f.read()
    if len(b) == 409664 and struct.unpack_from('<I', b)[0] == 409600: return b[64:]
    if len(b) == 409600: return b
    raise ValueError('no scratchpad of 400 KB')


def lots(pad, at):
    """[bytes of each .jar] of a directory that starts at ``at`` + 4: the head of a file of parts, whose parts are the lots."""
    r = Reader(pad, at + 4); r.raw(2); whole = r.u4(); n = r.u2(); size = r.u1(); L = [int.from_bytes(r.raw(size), 'big') for _ in range(n)]
    if not 0 < n < 100 or sum(L) != whole: raise ValueError('no lots at %d' % at)
    return [r.raw(k) for k in L]


def known(book, L):
    """[phone, version] of a dump by the check sum of its lots; None for one that is not in the schema."""
    return book['dumps'].get('%08x' % zlib.crc32(b''.join(L)))


def unzipped(b):
    with zipfile.ZipFile(io.BytesIO(b)) as z: name, = z.namelist(); return name, z.read(name)


class Anx:
    """A picture file (IAN): GIF pictures with one or more tables of colours, pieces cut from them, frames laid from pieces, courses of frames, and shows of courses."""
    def __init__(self, b):
        r = Reader(b); self.head = r.raw(3)
        if self.head != b'IAN': raise ValueError('no IAN')
        self.kind = r.u1(); self.name = ''                                 # 3 in the first game, 4 with a name in the second
        if self.kind == 4: self.name = r.raw(r.u1()).decode('latin1')
        used, room = r.u1(), r.u1(); self.images = [None] * (room % 255)
        for _ in range(used):
            k = r.u1(); b = r.raw(r.u4()); more = r.u1()
            if k >= len(self.images): self.images += [None] * (k + 1 - len(self.images))
            self.images[k] = [b] if not more else self._recoloured(b)
        self.pieces = [struct.unpack('>5h', r.raw(10)) for _ in range(r.u1())]
        self.frames = self._some(r, lambda: r.raw(r.u2())); self.courses = self._some(r, lambda: [tuple(r.raw(2)) for _ in range(r.u2())]); self.shows = self._some(r, lambda: r.raw(r.u2())); r.done('IAN'); self._cut = {}

    @staticmethod
    def _some(r, read):
        used, room = r.u1(), r.u1(); out = {}
        for _ in range(used): k = r.u1(); out[k] = read()
        return out

    @staticmethod
    def _recoloured(b):
        """One GIF, then tables of colours that replace its own."""
        r = Reader(b); first = r.raw(r.u2()); n = r.u1(); out = [first]
        for _ in range(n - 1): c = r.raw(r.u2()); out.append(first[:13] + c + first[13 + len(c):])
        if (len(r.b) - r.p) % (len(c) if n > 1 else 1 << 30): r.done('colours')     # one picture brings two tables more than it counts, without their lengths
        return out

    def picture(self, k, colours=0):
        if (k, colours) not in self._cut: v = self.images[k]; self._cut[k, colours] = image(v[min(colours, len(v) - 1)])
        return self._cut[k, colours]

    def steps(self, i, x=0, y=0, deep=0):
        """What frame ``i`` draws, frames within it laid out: ('piece', turned, piece, colours, x, y) or ('box', (r, g, b), x, y, w, h)."""
        r = Reader(self.frames[i]); s2 = lambda: struct.unpack('>h', r.raw(2))[0]
        while r.p < len(r.b):
            op = r.u1()
            if op == 0: turned, piece, colours = r.raw(3); yield 'piece', turned, piece, colours, x + s2(), y + s2()
            elif op == 1:
                k = r.u1(); a, b = s2(), s2()
                if deep < 8 and k in self.frames: yield from self.steps(k, x + a, y + b, deep + 1)
            elif op == 2: c = tuple(r.raw(3)); yield ('box', c, x + s2(), y + s2(), s2(), s2())
            elif op == 255: return
            else: raise ValueError('frame %d: step %d' % (i, op))

    def drawn(self, i, colours=None):
        """(Picture, x, y) of a frame: the picture and where its corner lies; ``colours``: a table for all pieces. None for an empty one."""
        S = [s for s in self.steps(i) if s[0] == 'box' or s[2] < len(self.pieces)]; box = lambda s: (s[2], s[3], s[4], s[5]) if s[0] == 'box' else (s[4], s[5], self.pieces[s[2]][3], self.pieces[s[2]][4]); B = [box(s) for s in S if min(box(s)[2:]) > 0]
        if not B: return None
        x0, y0 = min(b[0] for b in B), min(b[1] for b in B); to = Picture(max(b[0] + b[2] for b in B) - x0, max(b[1] + b[3] for b in B) - y0)
        for s in S:
            x, y, w, h = box(s); x -= x0; y -= y0
            if s[0] == 'box':
                for j in range(y, y + h): to.rows[j][4 * x:4 * (x + w)] = bytes((*s[1], 255)) * w
                continue
            _, turned, piece, own, _x, _y = s; k, u, v, w, h = self.pieces[piece]
            if k >= len(self.images) or not self.images[k]: continue
            g = self.picture(k, own if colours is None else colours); C = [bytes((*c, 255)) for c in g.palette]; C += [CLEAR] * (256 - len(C))
            if g.clear is not None: C[g.clear] = CLEAR
            for j in range(h):
                row = v + (h - 1 - j if turned in (2, 3) else j)               # 1 mirrored, 2 upside down, 3 both
                if not 0 <= row < g.h: continue
                line = g.dots[row * g.w + max(u, 0):row * g.w + min(u + w, g.w)]; line = line[::-1] if turned in (1, 3) else line; at = to.rows[y + j]
                for n, d in enumerate(line):
                    if C[d][3]: at[4 * (x + n):4 * (x + n) + 4] = C[d]
        return to, x0, y0


def program(path, jar=None):
    """The classes of ``jar``, or of the .jar beside a dump: that of the same name, else the only one there; None without one."""
    same = os.path.splitext(path)[0] + '.jar'; found = jar or (same if os.path.isfile(same) else None)
    if not found: L = glob.glob(os.path.join(glob.escape(os.path.dirname(path) or '.'), '*.jar')); found = L[0] if len(L) == 1 else None
    return jclass.Classes(found) if found else None


class Game:
    """A dump: ``path`` of the .sp; the .jar beside it, or ``jar``."""
    LOTS, book = 4010, BOOK

    def __init__(self, path, jar=None):
        self.path = path; self.pad = scratchpad(path); self.jar = program(path, jar); self.lots = {}
        L = lots(self.pad, self.at); self.known = known(BOOK, L)
        for b in L: name, data = unzipped(b); self.lots[name.removesuffix('.out')] = data
        self._parts = {}

    @functools.cached_property
    def at(self):
        """Where the length of the program's data stands: 4010, or 4001 in the first version."""
        for at in BOOK['lots_at']:
            try: lots(self.pad, at); return at
            except ValueError: pass
        raise ValueError('no lots of Final Fantasy for i-mode')

    def parts(self, name):
        if name not in self._parts: self._parts[name] = parts(self.lots[name])
        return self._parts[name]

    # ---- tables
    def count(self, table): return len(self._table(table))

    @functools.lru_cache(maxsize=None)
    def _table(self, name):
        t = BOOK['tables'][name]
        for fields in (t['fields'], t.get('older')):
            try:
                r = Reader(self.parts('common_parameter')[t['part']]); n = r.u2(); rows = []
                for _ in range(t.get('rows', n)): p = r.p; row = {f: r.value(k) for f, k in fields}; rows.append((row, r.b[p:r.p]))
                r.done(name); return rows
            except ValueError:
                if fields is not t['fields'] or 'older' not in t: raise

    def row(self, table, i): return dict(self._table(table)[i][0])
    def record(self, table, i): return self._table(table)[i][1]
    def name(self, i): return self.row('things', i)['name'].strip('\u3000 ') if 0 <= i < self.count('things') else ''
    def levels(self, who, level): return self.row('growth', 49 * who + level)

    def begins(self):
        """[what each of the six classes begins with], from the constants of the method that makes a member."""
        F = BOOK['begins']['fields']
        for c in self.jar.classes() if self.jar else ():
            for name, how, code in c.members[1]:
                if how.startswith('(I)L') and len(code) > 200:
                    found, last, twice, p = [], None, False, 0
                    while p < len(code):                                   # push a number, then putfield
                        op = code[p]
                        if 2 <= op <= 8: last = op - 3
                        elif op == 16: last = struct.unpack_from('b', code, p + 1)[0]
                        elif op == 17: last = struct.unpack_from('>h', code, p + 1)[0]
                        elif op == 90: twice = True                                 # one number for two fields: hit points and most hit points
                        elif op == 181 and last is not None: found.append((c.ref(code[p + 1] << 8 | code[p + 2])[1], last)); last, twice = last if twice else None, False
                        elif op not in (25, 42, 43, 44, 45): last = None
                        p += jclass.size(code, p)
                    at = [k for k, f in enumerate(found) if found and f[0] == found[0][0]]
                    if len(at) == 6: return [dict(zip(F, (v for _f, v in found[k:k + len(F)]))) for k in at]
        return []

    def words(self, c, n):
        """An array of ``n`` strings that class ``c`` of the program sets up, without those in Latin letters (names of files); [] without the program."""
        return next((v for (_f, h), v in self.jar.fields(c).items() if h == '[Ljava/lang/String;' and len(v) == n and not v[0].isascii()), []) if self.jar else []

    def class_names(self): return self.words('h', 12)

    def class_told(self, c): L = self.words('d', 18); return ''.join(L[3 * c:3 * c + 3]) if L else ''      # three short lines for each of the first six

    def levels_of(self, c):
        """[(level, experience in all, {what rises surely}, {level of spells: 1})] of class ``c``."""
        out = []
        for k in range(49): r = self.levels(c, k); out.append((k + 2, self.row('experience', k)['total'], {f: v for f, v in r.items() if v and f[:6] != 'charge'}, {int(f[7:]): v for f, v in r.items() if v and f[:6] == 'charge'}))
        return out

    def shop(self, kind, i): return [v for v in self.row(BOOK['shop_kinds'][str(kind)][0], i).values() if v]

    def thing_wsc(self, i): return i + 56 if 8 <= i < 48 else i + 63 if 49 <= i < 89 else i - 89 if i >= 90 else BOOK['wsc']['things'].get(str(i), 0)

    # ---- maps
    @functools.lru_cache(maxsize=None)
    def map(self, m):
        """head: set of tiles, its colours, colours of rooms, ground of a battle, row of groups (255: no battle). squares[y][x]; triggers [(x, y, script)]; people; scripts. The world is map 0."""
        r = Reader(self.parts('map_data')[m]); head = tuple(r.raw(5)); columns = [r.raw(r.u2()) for _ in range(r.u2())]; high = max(map(len, columns), default=0)
        squares = [bytes(c[y] if y < len(c) else 0 for c in columns) for y in range(high)]; triggers = [(r.u1(), r.u1(), r.u1() + 1) for _ in range(r.u4())]; people = [Person(*r.raw(8)) for _ in range(r.u4())]; scripts = r.lists(); r.done('map %d' % m)
        shift = max([t[2] for t in triggers], default=0) + 1; return Map(head, squares, triggers, [p._replace(script=p.script + shift) for p in people], scripts)

    def maps(self): return range(len(self.parts('map_data')) - 1)
    def common(self): r = Reader(self.parts('map_data')[-1]); out = r.lists(); r.done('common scripts'); return out

    def chests(self):
        """[(map, x, y, thing or None, gil or None)], from arrays of the program: a thing where the two lists differ, else a sum. Two are sums that do not fit a u16."""
        how = BOOK['chests']; F = [(h, v) for (_n, h), v in self.jar.fields(how['class']).items() if isinstance(v, list) and len(v) == how['count']]; big = how['sums']; out = []
        g = {**dict(zip(how['bytes'], [v for h, v in F if h == '[B'])), **dict(zip(how['shorts'], [v for h, v in F if h == '[S']))}
        for m, x, y, a, b in zip(g['map'], g['x'], g['y'], g['holds'], g['sum']):
            out.append((m & 255, x & 255, y & 255, a if a >= 0 and b == 1 else None, big[str(b)] if b < 0 else b if b != 1 else None))
        return out

    def place(self, m, x=0, y=0):
        """The name of a map; of the world the region."""
        at = next((v for (_n, h), v in self.jar.fields('h').items() if h == '[[B' and len(v) == len(self.maps())), []) if self.jar else []; names = [self.row('places', i) for i in range(self.count('places'))]
        if m == 0 or m >= len(at): return 'World' if not (x or y) else next((n['name'] for n in reversed(names) if n['left'] <= x <= n['right'] and n['top'] <= y <= n['bottom']), '')
        k, floor = at[m]; return names[k]['name'] + ('B%d' % -floor if floor < 0 else '%dF' % floor if floor else '')

    # ---- scripts
    def listing(self, code):
        """[(place, command, values)] of a script; raises when it does not end with its last byte."""
        r = Reader(code); out = []
        while r.p < len(code):
            p = r.p; op = r.u1()
            if op == 0 and r.p == len(code): out.append((p, 0, [])); break
            name = BOOK['commands'].get(str(op))
            if name is None: raise ValueError('command %d at %d' % (op, p))
            out.append((p, op, self._values(r, name[1])))
        return out

    def _values(self, r, how):
        if how == 'text': return [r.raw(r.u2()).decode('cp932')]
        if how == 'push' and r.u1() == 1: return [1, struct.unpack('>h', r.raw(2))[0]]
        if how in ('push', 'pop'): kind = r.u1(); return [0] * (how == 'push') + [kind, *r.raw(BOOK['variables'][str(kind)][1])]
        return [r.u2() if k == 'w' else r.u1() for k in how]

    def told(self, op, v):
        """A command in words."""
        name = BOOK['commands'][str(op)][0]
        if op == 10: return 'says ' + v[0].replace('\n', ' / ')
        var = lambda kind, at: BOOK['variables'][str(kind)][0] + (' %s' % ', '.join(map(str, at)) if at else '')
        if op == 11: return 'number %d' % v[1] if v[0] == 1 else 'value of ' + var(v[1], v[2:])
        if op == 12: return 'sets ' + var(v[0], v[1:])
        if op == 13: return BOOK['sums'][v[0]] if v[0] < len(BOOK['sums']) else 'sum %d' % v[0]
        if op == 6: return 'to map %d %s at %d,%d' % (v[0], self.place(v[0]), v[1], v[2])
        return name + (' ' + ', '.join(map(str, v)) if v else '')

    def lines(self):
        """[(map, script, text)] of everything that is said."""
        return [(m, i, v[0]) for m, S in [*((m, self.map(m).scripts) for m in self.maps()), (None, self.common())] for i, s in enumerate(S) for _p, op, v in self.listing(s) if op == 10]

    # ---- pictures and sound
    @functools.lru_cache(maxsize=None)
    def pictures(self, lot): return [Anx(b) if len(b) > 1 else None for b in self.parts(lot)]

    def tiles(self, m):
        """The two sheets of 16 by 16 dots a square of a map: outside, and inside rooms (from square 14 on), which the program shows when one is in there."""
        kind, a, b, *_ = self.map(m).head; P = self.pictures('map_chip')[kind]; return [P.drawn(0, a), P.drawn(0, b) if kind > 1 else None]

    def map_picture(self, m, x=0, y=0, w=None, h=None):
        """Rooms are shown lit, everything else as from outside."""
        M = self.map(m); sheets = [s and s[0] for s in self.tiles(m)]; w = w or len(M.squares[0]) - x; h = h or len(M.squares) - y; to = Picture(16 * w, 16 * h)
        for j in range(h):
            for i in range(w):
                t = M.squares[y + j][x + i]; s = sheets[1] if sheets[1] and t >= 14 and (M.head[0], t) not in ((6, 31), (4, 63)) else sheets[0]; u, v = t % 16 * 16, t // 16 * 16
                if v + 16 <= s.height:
                    for k in range(16): to.rows[16 * j + k][64 * i:64 * i + 64] = s.rows[v + k][4 * u:4 * u + 64]
        return to

    def songs(self): return self.parts('sound_bgm')
    def sounds(self): return self.parts('sound_se')

    # ---- saves
    def save(self, i):
        """Saved game 0 to 2 as a dictionary; no hit points in the first member: an empty place."""
        r = Reader(self.pad, 1 + 1000 * i); G = {'members': []}
        for _ in range(4):
            m = {'name': r.utf(), 'class': r.u2(), 'state': r.u1(), 'level': r.u1(), 'experience': r.u4(), 'hp': r.u2(), 'most_hp': r.u2()}
            m['charges'] = [(r.u1(), r.u1(), *r.raw(3)) for _ in range(8)]; m.update(zip(('strength', 'agility', 'intelligence', 'vitality', 'luck'), r.raw(5))); m.update({k: r.u2() for k in ('hit', 'evade', 'magic_defence')}); m['worn'] = list(r.raw(5)); G['members'].append(m)
        G['things'] = [tuple(r.raw(2)) for _ in range(86)]; G['story'] = list(r.raw(32)); r.u1(); G['gil'], G['seconds'], G['steps'] = r.u4(), r.u4(), r.u4(); G['map'] = r.u1(); G['at'] = tuple(r.raw(3)); r.raw(2); G['ship'] = tuple(r.raw(3)); G['airship'] = tuple(r.raw(3)); G['way'] = r.u1()
        G['flags'] = [k for k, v in enumerate(r.raw(50)) if v]; G['opened'] = [k for k, v in enumerate(r.raw(255)) if v]; G['last_x'], G['last_y'] = r.raw(2); G['settings'] = list(r.raw(5)); G['ways_back'] = [r.u2() for _ in range(36)]; G['back'] = r.u1(); G['bytes'] = r.p - 1 - 1000 * i; return G

    def saved(self): return [i for i in range(3) if self.save(i)['members'][0]['most_hp']]


def checks(g):
    """[(what, how many, of how many)]: what the page of this game claims."""
    out = []; T = BOOK['tables']; out.append(('tables read to their last byte', sum(g.count(t) > 0 for t in T), len(T))); M = [g.map(m) for m in g.maps()]; out.append(('maps read to their last byte', len(M), len(g.parts('map_data')) - 1))
    S = [(m, i, s) for m, x in enumerate(M) for i, s in enumerate(x.scripts)] + [('common', i, s) for i, s in enumerate(g.common())]; good = 0
    for _m, _i, s in S:
        try: g.listing(s); good += 1
        except ValueError: pass
    out.append(('scripts read to their last byte', good, len(S))); out.append(('lines said', len(g.lines()), len(g.lines())))
    out.append(('people whose script is there', sum(p.script < len(x.scripts) for x in M for p in x.people), sum(len(x.people) for x in M))); out.append(('triggers whose script is there', sum(t[2] < len(x.scripts) for x in M for t in x.triggers), sum(len(x.triggers) for x in M)))
    P = [a for lot in BOOK['pictures'] for a in g.pictures(lot) if a]; out.append(('pictures read to their last byte', len(P), sum(len(b) > 1 for lot in BOOK['pictures'] for b in g.parts(lot))))
    out.append(('formations whose monsters are there', sum(all(r['monster_%d' % k] in range(128) or r['monster_%d' % k] == 255 for k in range(4)) for i in range(g.count('formations')) for r in [g.row('formations', i)]), g.count('formations')))
    out.append(('songs and sounds that are MFi', sum(b[:4] == b'melo' for b in g.songs() + g.sounds()), sum(len(b) > 1 for b in g.songs() + g.sounds())))
    if g.jar: C = g.chests(); out.append(('chests on a map with a thing or a sum', sum(m < len(M) and (bool(t) and bool(g.name(t))) != bool(v) for m, _x, _y, t, v in C), len(C)))
    return out


def against(g, o):
    """[(table or 'map', number, field, here, there)] beside another dump."""
    out = []
    for t in BOOK['tables']:
        if g.count(t) != o.count(t): out.append((t, None, 'count', g.count(t), o.count(t)))
        for i in range(min(g.count(t), o.count(t))): a, b = g.row(t, i), o.row(t, i); out += [(t, i, k, a[k], b[k]) for k in a if k in b and a[k] != b[k]]
    for m in g.maps():
        a, b = g.map(m), o.map(m); out += [('map', m, k, x if k == 'head' else len(x), y if k == 'head' else len(y)) for k, x, y in zip(Map._fields, a, b) if x != y]
    out += [('common', i, 'script', g.listing(a), o.listing(b)) for i, (a, b) in enumerate(zip(g.common(), o.common())) if a != b]
    for lot in g.lots:
        if lot not in ('common_parameter', 'map_data'): out += [(lot, i, 'bytes', len(a), len(b)) for i, (a, b) in enumerate(zip(g.parts(lot), o.parts(lot))) if a != b]
    if g.jar and o.jar: out += [('chests', i, 'what', a, b) for i, (a, b) in enumerate(zip(g.chests(), o.chests())) if a != b]
    return out


def beside_wsc(g, w):
    """[(table, number, field, on the WonderSwan Color, here)]: every number of the tables that both have. Things, weapons and armour here are counted from 1 where 0 is none."""
    out = []
    def same(t, i, here, there, fields):
        out.extend((t, i, f, there[a], here[b]) for f, a, b in fields if there[a] != here[b])
    names = lambda t: [(f, f, f) for f, _k in BOOK['tables'][t]['fields']]
    for i in range(128): r = g.row('monsters', i); same('monsters', i, r, w.row('monsters', i), [n for n in names('monsters') if n[0] in w.row('monsters', i)])
    for t in ('weapons', 'armour'):
        for i in range(40): r = g.row(t, i + 1); x = {**w.row(t, i), **w.row(t + '_worn', i), **w.row(t[:-1] + '_prices' if t == 'weapons' else 'armour_prices', i)}; r['gil'] = g.row('things', BOOK['first'][t] + i)['price']; same(t, i, r, x, [n for n in [*names(t), ('gil', 'gil', 'gil')] if n[0] in x])
    for i in range(93): r = g.row('spells', i + 1); same('spells', i, r, w.row('spells', i), [n for n in names('spells') if n[0] in w.row('spells', i)])
    for i in range(64): r = g.row('spells', i + 1); same('spells', i, r, {**w.row('spells_learnt', i), **w.row('spell_prices', i)}, [('classes',) * 3, ('gil', 'gil', 'price')])
    for i in range(g.count('formations')): r = g.row('formations', i); same('formations', i, r, w.row('formations', BOOK['wsc']['formations'].get(str(i), i)), [n for n in names('formations') if n[0] in w.row('formations', i)])
    for i in range(44): r = g.row('acts', i); same('acts', i, r, w.row('acts', i), [n for n in names('acts') if n[0] in w.row('acts', i) and n[0][:4] != 'act_'] + [('act_chance',) * 3])
    for i in range(49): same('experience', i, g.row('experience', i), w.row('experience', i), names('experience'))
    for i, ((_m, _x, _y, thing, gil), n) in enumerate(zip(g.chests() if g.jar else (), BOOK['wsc']['chests'])):
        there, here = w.chest(n) if n is not None else ('', None), ('gil', gil) if gil is not None else ('thing', g.thing_wsc(thing))
        if tuple(there) != here: out.append(('chests', i, 'holds', tuple(there), here))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('path'); add('--jar'); add('--check', action='store_true'); add('--table'); add('--row', type=int); add('--map', type=int); add('--saves', action='store_true')
    add('--out'); add('--maps', type=int, nargs='*', default=[]); add('--against'); a = p.parse_args(); g = Game(a.path, a.jar)
    if a.check: [print('%-60s %d of %d' % x) for x in checks(g)]
    if a.table: [print(i, g.row(a.table, i)) for i in (range(g.count(a.table)) if a.row is None else [a.row])]
    if a.map is not None:
        M = g.map(a.map); print(a.map, g.place(a.map), M.head, '%d x %d' % (len(M.squares[0]), len(M.squares))); [print('person', q) for q in M.people]; [print('trigger', t) for t in M.triggers]; [print('chest', c[1:3], g.name(c[3]) if c[3] else '%s gil' % c[4]) for c in g.chests() if c[0] == a.map]
        for i, s in enumerate(M.scripts):
            print('script', i)
            for q, op, v in g.listing(s): print('   %04X  %s' % (q, g.told(op, v)))
    if a.saves:
        for i in g.saved(): s = g.save(i); print(i + 1, g.place(s['map'], *s['at'][:2]), '%d gil, %d:%02d' % (s['gil'], s['seconds'] // 3600, s['seconds'] // 60 % 60), [(m['name'], m['class'], m['level'], '%d/%d' % (m['hp'], m['most_hp'])) for m in s['members']])
    if a.against:
        if a.against.lower().endswith('.wsc'): import ff1_wsc; D = beside_wsc(g, ff1_wsc.Rom(a.against))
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
        for m in a.maps: save('map%02d.png' % m, g.map_picture(m).png())
        for n, L in (('song', g.songs()), ('sound', g.sounds())): [save('%s%02d.mld' % (n, i), b) for i, b in enumerate(L) if len(b) > 1]


if __name__ == '__main__': main()
