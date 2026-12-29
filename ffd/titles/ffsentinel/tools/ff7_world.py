#!/usr/bin/env python3
"""The world map of Final Fantasy VII for PlayStation: land, pictures, scripts, ways into places, battles on the way, figures, songs.

  python3 -B tools/ff7_world.py DISC --check
  python3 -B tools/ff7_world.py DISC --picture 0 OUT.png [--dots 32] [--change 0 to 4]  # map from above: 0 land, 2 under water, 3 snow field
  python3 -B tools/ff7_world.py DISC --script 0 [--entry 6]                 # scripts of a map in words; --old: the .EV files, which nothing loads
  python3 -B tools/ff7_world.py DISC --battles                              # what one meets where
  python3 -B tools/ff7_world.py DISC --ground                               # who may go where
  python3 -B tools/ff7_world.py DISC --exits                                # FIELD.TBL: field, place and facing for each way in
  python3 -B tools/ff7_world.py DISC --figure 0 1 OUT.png                   # a figure of a set (0 to C) or of WM3.BSZ

Read in WORLD.BIN: 800A0D2C loads, 800BCBE8 paints the land, 800AB6E4 to 800AC700 run scripts, 800B7C7C finds battles.
Commands: data/ff7_world_commands.json. Evidence: docs/games/ff7-psx-world.md.
"""
import argparse, collections, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_field as W
import ff7_models as M
import ff7_psx as F
import psx_3d as D
from ff7_psx import u16, s16, u32
LANGUAGE = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'ff7_world_commands.json'), encoding='utf-8')); COMMANDS = {int(k, 16): v for k, v in LANGUAGE['commands'].items()}; ROLE_NAMES = {int(k): v for k, v in LANGUAGE['figures'].items()}

BLOCK = 0xB800                                           # a square of 4 x 4 pieces in .MAP and .BOT
#: .TXZ sets as 800A460C chooses them; 1 to 8 by what has happened (800B717C); each has a smaller file with S that leaves the memory of a battle alone
SETS_OF = {'0': 'land, before the first ship', **{c: 'land, stage %s of the story' % c for c in '12345678'}, '9': 'land, first times (36 to 39)', 'A': 'land, first times, later', 'B': 'under water', 'C': 'snow field'}
WIDE = {0: 9, 2: 3, 3: 2}                                # squares across; map 0 has 63 and six that take the place of others
ROWS = {0: 7, 2: 4, 3: 2}
CHANGED = {50: (1, 63), 41: (2, 64), 42: (2, 65), 60: (3, 66), 47: (4, 67), 48: (4, 68)}   # square: after which change of the land, which other square (800A54D0)
#: kinds of ground, 0 to 31: from where they lie on the map and from who may go there (HIGH for those with a rule or a place of their own)
GROUND = {0: 'grass', 1: 'forest', 2: 'mountain', 3: 'sea', 4: 'ford', 5: 'river', 6: 'shallow water', 7: 'swamp', 8: 'desert', 9: 'wasteland', 10: 'snow', 11: 'river bank', 12: 'cliff', 13: 'bridge at Corel', 14: 'bridge at Wutai', 15: 'steep sea bed', 16: 'hill side', 17: 'beach', 18: 'dock of the submarine', 19: 'canyon', 20: 'mountain pass', 21: 'below a bridge', 22: 'waterfall', 24: 'desert round the Gold Saucer', 25: 'jungle', 26: 'dock in the sea', 27: 'northern crater', 28: 'edge of the desert', 29: 'end of a bridge', 30: 'back door'}
#: who may go where: one bit for each kind of ground (800A1710; the chocobos of one's own at 800C6614)
WALKS = {'on foot': 0x721B6F83, 'chocobo (caught)': 0x321B6F83, 'chocobo, yellow': 0x321B6F83, 'chocobo, green': 0x321B6F87, 'chocobo, blue': 0x321B6FF3, 'chocobo, black': 0x325B7FF7, 'chocobo, gold': 0x375B7FFF, 'buggy': 0x331B6F13, 'Tiny Bronco': 0x70, 'Tiny Bronco, getting out': 0x20800, 'submarine': 0x04048008, 'Highwind, landing': 1}
TEXTS = 0x800BE5F0
ROLES = 0x800C7114                                       # which figure of a set plays which of 32 roles
BATTLES, YUFFIE, CHOCOBOS, SETS, YUFFIE_CHANCE = 0x800BD9E8, 0x800BD948, 0x800BD968, 0x800C72B4, 0x800C72F4


class Map:
    def __init__(self, g, i): self.g, self.i = g, i; self.b = g.read('WORLD/WM%d.MAP' % i); self.count = len(self.b) // BLOCK; self.wide = WIDE[i]

    def piece(self, square, k):
        """(triangles [(corners, ground, script, [places], picture, region)], corners [(x, y, z)], directions)"""
        o = square * BLOCK; b = F.lzs(self.b, o + u32(self.b, o + 4 * k)); return parse_piece(b)

    @property
    def pictures(self): return self.g.pictures({0: '0', 2: 'B', 3: 'C'}[self.i])


def parse_piece(b):
    nt, nv = u16(b, 0), u16(b, 2); p = 4; tri = []
    for _ in range(nt):
        c = b[p:p + 12]; w = u16(c, 10); tri.append(((c[0], c[1], c[2]), c[3] & 31, c[3] >> 5, [(c[4], c[5]), (c[6], c[7]), (c[8], c[9])], w & 511, w >> 9)); p += 12
    pts = [struct.unpack_from('<3h', b, p + 8 * i) for i in range(nv)]; p += 8 * nv; dirs = [struct.unpack_from('<3h', b, p + 8 * i) for i in range(nv)]; p += 8 * nv
    if p != len(b): raise ValueError('piece: %d of %d bytes' % (p, len(b)))
    return tri, pts, dirs


def chain(b, p):
    """Pictures one behind the other: length, x, y, w, h, dots; ends with 0. [(x, y, w, h, place)], place behind"""
    out = []
    while u32(b, p): n = u32(b, p); x, y, w, h = struct.unpack_from('<4H', b, p + 4); out.append((x, y, w, h, p + 12)); p += n & ~3
    return out, p + 4


class Pictures:
    """WMn.TXZ: a length, then places counted from byte 4: figures, their pictures, pictures of the land, pictures that move, a copy of the scripts, six songs."""
    def __init__(self, g, name):
        self.b = b = F.lzs(g.read('WORLD/' + name)); n = u32(b, 4); self.at = [u32(b, 4 + 4 * i) + 4 for i in range(n // 4)]; p = self.at[2]; self.table = [struct.unpack_from('<2H', b, p + 4 * i) for i in range(512)]; self.chain, self.end = chain(b, p + 2048)
        q = self.at[3]; self.moving = [struct.unpack_from('<IH2B', b, q + 4 + 8 * i) for i in range(u32(b, q))] if self.at[3] != self.at[4] else []

    def part(self, i): e = [x for x in self.at if x > self.at[i]] + [len(self.b)]; return self.b[self.at[i]:min(e)]

    def memory(self):
        m = D.Memory()
        for x, y, w, h, at in self.chain: m.put(x, y, w, h, self.b, at)
        return m


def above(m, dots=32, change=0):
    """RGBA picture of a map seen from above; ``dots`` for each piece."""
    pic = m.pictures; mem = pic.memory(); W_, H = m.wide * 4 * dots, ROWS[m.i] * 4 * dots; out = bytearray(W_ * H * 4); cache = {}
    for s in range(m.wide * ROWS[m.i]):
        other = CHANGED.get(s, (9, 0)) if m.i == 0 else (9, 0)
        for k in range(16):
            tri, pts, _d = m.piece(other[1] if change >= other[0] else s, k); ox, oy = ((s % m.wide) * 4 + k % 4) * dots, ((s // m.wide) * 4 + k // 4) * dots; f = dots / 8192
            for idx, _g, _s, uv, tex, _r in sorted(tri, key=lambda t: max(-pts[i][1] for i in t[0]), reverse=True):
                (x0, _a, y0), (x1, _b, y1), (x2, _c, y2) = (pts[i] for i in idx); x0, x1, x2, y0, y1, y2 = x0 * f, x1 * f, x2 * f, y0 * f, y1 * f, y2 * f; area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
                if abs(area) < 1e-9: continue
                clut, page = pic.table[tex]; (u0, v0), (u1, v1), (u2, v2) = uv
                for y in range(max(0, int(min(y0, y1, y2))), min(dots - 1, int(max(y0, y1, y2))) + 1):
                    for x in range(max(0, int(min(x0, x1, x2))), min(dots - 1, int(max(x0, x1, x2))) + 1):
                        px, py = x + .5, y + .5; b = ((px - x0) * (y2 - y0) - (x2 - x0) * (py - y0)) / area; c = ((x1 - x0) * (py - y0) - (px - x0) * (y1 - y0)) / area; a = 1 - b - c
                        if a < -1e-6 or b < -1e-6 or c < -1e-6: continue
                        key = (page, clut, int(a * u0 + b * u1 + c * u2), int(a * v0 + b * v1 + c * v2)); q = cache.get(key)
                        if q is None: q = cache[key] = bytes((*D.rgb(mem.texel(*key)), 255))
                        o = 4 * ((oy + y) * W_ + ox + x); out[o:o + 4] = q
    return W_, H, bytes(out)


class Scripts:
    """WMn.EV: 256 times (key, place), then the language from byte 1,024 on in numbers of 16 bits. Keys: n a script of the system, 4000 + figure x 256 + n, 8000 + (row x 36 + column) x 16 + n for a piece of ground."""
    def __init__(self, b): self.keys = [struct.unpack_from('<2H', b, 4 * i) for i in range(256)]; self.keys = [k for i, k in enumerate(self.keys) if k != (0xFFFF, 0)]; self.code = struct.unpack_from('<%dH' % ((len(b) - 1024) // 2), b, 1024)

    @staticmethod
    def who(n): return '%s%s' % (n, ' (%s)' % ROLE_NAMES[int(n)] if n.isdigit() and int(n) in ROLE_NAMES else '')

    @staticmethod
    def key_words(k): return 'system %d' % k if k < 0x4000 else 'figure %s, script %d' % (Scripts.who(str(k >> 8 & 63)), k & 255) if k < 0x8000 else 'piece %d across, %d down, script %d' % ((k >> 4 & 1023) % 36, (k >> 4 & 1023) // 36, k & 15)

    def walk(self, at):
        """{place: (number, operand or None)} of everything a script can reach."""
        seen = {}; todo = [at]
        while todo:
            p = todo.pop()
            while p not in seen:
                c = self.code[p]; two = 0x110 <= c < 0x120 or c in (0x200, 0x201); seen[p] = c, self.code[p + 1] if two else None
                if not two and c not in COMMANDS and not 0x204 <= c < 0x300: raise ValueError('unknown %03X at %X' % (c, p))
                if c == 0x200: p = self.code[p + 1]; continue
                if c == 0x201: todo.append(self.code[p + 1])
                if c == 0x203: break
                p += 2 if two else 1
        return seen

    def words(self, at, texts=None):
        out = []; stack = []; code = self.walk(at)
        for p in sorted(code):
            c, v = code[p]
            if c == 0x100: stack = []; continue
            if c == 0x110: stack.append(str(v - 0x10000 if v >= 0x8000 else v)); continue
            if 0x110 < c < 0x120:
                where = c & 3
                if where == 3: stack.append('[%s]' % LANGUAGE['values'].get(str(v), v)); continue
                name = ('saved ', 'world ', 'here ')[where]; stack.append({0x114: '%s%d bit %d' % (name, v >> 3, v & 7), 0x118: '%s%d' % (name, v), 0x11C: '%s%d+' % (name, v)}.get(c & 0xFFC, '?')); continue
            if 0x204 <= c < 0x300: out.append((p, 'runs script %d of figure %s' % (c - 0x204, self.who(stack.pop()) if stack else '?'))); continue
            e = COMMANDS[c]; n = e['takes']; a = [stack.pop() if stack else '?' for _ in range(n)][::-1]; w = e['words'].format(*(self.who(x) if c in (0x300, 0x330, 0x333, 0x343, 0x346, 0x347) and k == 0 else x for k, x in enumerate(a)))
            if c == 0x325 and texts and a[0].isdigit(): w += ': ' + ' / '.join(texts[int(a[0])].split('\n'))
            if c == 0x201: w = 'if %s: goes to' % a[0][4:] if a[0].startswith('not ') else 'unless %s: goes to' % a[0].strip('()')
            if c < 0xE0 or c in (0x18, 0x19, 0x1A, 0x1B): stack.append(w)
            else: out.append((p, w + (' %X' % v if v is not None else '')))
        return out


def battle_table(g):
    """[[set of four] of 16 regions]: chance, six battles (of 64), two from behind, one from the side, one from both sides, four with a chocobo."""
    a, b, _c = g.program('WORLD/WORLD.BIN'); at = BATTLES - a; out = []
    for r in range(16):
        out.append([])
        for k in range(4): p = at + 128 * r + 32 * k; out[-1].append((b[p], b[p + 1], [(x & 1023, x >> 10) for x in struct.unpack_from('<14H', b, p + 2)]))
    return out


def ground_sets(g): a, b, _c = g.program('WORLD/WORLD.BIN'); return [tuple(b[SETS - a + 4 * r:SETS - a + 4 * r + 4]) for r in range(16)]


def yuffie(g): a, b, _c = g.program('WORLD/WORLD.BIN'); return [struct.unpack_from('<2H', b, YUFFIE - a + 4 * i) for i in range(8)], list(b[YUFFIE_CHANCE - a:YUFFIE_CHANCE - a + 16])


def chocobos(g): a, b, _c = g.program('WORLD/WORLD.BIN'); return [struct.unpack_from('<2H', b, CHOCOBOS - a + 4 * i) for i in range(32)]


def exits(g):
    """64 x two ways in: (x, y, triangle, field, facing); the second after a change of the story."""
    b = g.read('WORLD/FIELD.TBL'); return [[struct.unpack_from('<2h2H4B', b, 24 * i + 12 * k) for k in (0, 1)] for i in range(64)]


class Figures:
    """Figures in the form of the fields' people: a number, for each a head of 36 bytes as the program keeps it, then the bodies."""
    def __init__(self, b, p):
        self.b = b; n = u32(b, p); self.models = []; q = p + 12
        self.count, self.size = n, u32(b, p + 8); head = u32(b, p + 4) & 0x7FFFFFFF
        for i in range(n):
            h = q + 36 * i; nb, np, nm = b[h + 2:h + 5]; off_p, off_m, at = u16(b, h + 0x18), u16(b, h + 0x1A), u32(b, h + 0x1C) & 0x7FFFFFFF; at -= head - q; self.models.append((nb, np, nm, at, off_p, off_m, head - q))

    def model(self, i):
        nb, np, nm, at, off_p, off_m, shift = self.models[i]; b = self.b; parts = [M.Part(b, at + off_p + 32 * k, shift) for k in range(np)]; moves = [M.Motion(b, at + off_m + 16 * k, nb, shift) for k in range(nm)]
        return M.Model(M.bones(b, at, nb), parts, moves)


def people(g, name):
    """(models, picture memory) of a set 0 to C or of WMn.BSZ (Cloud, Tifa, Cid; 3: all nine characters and two chocobos)."""
    if name.endswith('BSZ'): b = F.lzs(g.read('WORLD/' + name)); at = [u32(b, 4 + 4 * i) + 4 for i in range(u32(b, 0))]; mem = D.Memory()
    else: z = g.pictures(name); b, at, mem = z.b, z.at, z.memory()
    f = Figures(b, at[0]); t = at[1]
    for k in range(u16(b, t + 4)): w, h, x, y, p = struct.unpack_from('<4HI', b, t + 8 + 12 * k); mem.put(x, y, w, h, b, t + p)
    return [f.model(i) for i in range(f.count)], mem


class Game(M.Game):
    def world(self, i): return self.kept('world %d' % i, lambda: Map(self, i))

    def pictures(self, name): return self.kept('world pictures ' + name, lambda: Pictures(self, 'WM%s.TXZ' % name))

    def world_scripts(self, i): return self.kept('world scripts %d' % i, lambda: Scripts(self.world(i).pictures.part(4)))

    def old_scripts(self, i): return Scripts(self.read('WORLD/WM%d.EV' % i))

    @property
    def world_texts(self):
        a, b, _c = self.program('WORLD/WORLD.BIN'); p = TEXTS - a; return [F.letters(b, p + u16(b, p + 2 + 2 * i))[0] for i in range(u16(b, p))]

    def roles(self, name): a, b, _c = self.program('WORLD/WORLD.BIN'); p = ROLES - a + 32 * '0123456789ABC'.index(name); return [x - 1 if 0 < x < 128 else None for x in b[p:p + 32]]


def check(g):
    ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    for i in (0, 2, 3):
        m = g.world(i); n = v = 0; kinds = collections.Counter(); names = collections.Counter(); have = set()
        for s in range(m.count):
            for k in range(16):
                o = s * BLOCK; raw = F.lzs(m.b, o + u32(m.b, o + 4 * k)); have.add(raw); t, p, _d = parse_piece(raw); n += len(t); v += len(p); kinds.update(x[1] for x in t); names.update(x[4] for x in t)
        b = g.read('WORLD/WM%d.BOT' % i); same = all(F.lzs(b, o + u32(b, o + 4 * k)) in have for o in range(0, len(b), BLOCK) for k in range(16)); tab = m.pictures.table
        say(same and all(tab[x] != (0, 0) for x in names), 'map %d: %d squares, %d triangles, %d corners, %d kinds of ground, %d pictures; .BOT has %d squares made of the same pieces' % (i, m.count, n, v, len(kinds), len(names), len(b) // BLOCK))
        z = m.pictures; say(z.end <= z.at[3], 'map %d: %d stretches of pictures end where the moving ones begin; %d songs' % (i, len(z.chain), sum(z.b[x:x + 4] == b'AKAO' for x in z.at)))
        e = g.world_scripts(i); used = collections.Counter(); bad = []
        for k, at in e.keys:
            try: used.update(c for c, _v in e.walk(at).values()); e.words(at)
            except (ValueError, IndexError) as x: bad.append('%04X: %s' % (k, x))
        say(not bad, 'map %d: %d scripts, %d kinds of commands%s' % (i, len(e.keys), len(used), '' if not bad else ' ' + '; '.join(bad[:4])))
    land = [g.pictures(c) for c in '0123456789A']; say(all(z.part(4) == land[0].part(4) for z in land), 'all 11 sets of the land have the same scripts')
    for i in range(4):
        e = g.old_scripts(i); print('     WM%d.EV: %d scripts of an older state' % (i, len(e.keys)))
    a, b, _c = g.program('WORLD/WORLD.BIN'); say([u32(b, 0x800C6614 - a + 4 * i) for i in range(5)] == [WALKS['chocobo, ' + c] for c in ('yellow', 'green', 'blue', 'black', 'gold')] and len(g.world_texts) == 62, '62 texts; five kinds of chocobo and where they go')
    n = c = 0
    for name in list('0123456789ABC') + ['WM%d.BSZ' % i for i in range(4)]:
        for m in people(g, name)[0]: n += 1; c += sum(len(list(x.polygons())) for x in m.parts); [m.motions[k].bone(j, f) for k in range(len(m.motions)) for j in range(len(m.bones)) for f in range(m.motions[k].frames)]
    say(n == 140, '%d figures in 13 sets and 4 files of characters: %d polygons' % (n, c))
    t = battle_table(g); used = [x for r in t for x in r if x[0]]; say([sum(w for _b, w in x[2][:6]) for x in used if sum(w for _b, w in x[2][:6]) != 64] == [56] and all(b < g.BATTLES and g.battle(b)['places'] for x in used for b, w in x[2] if w), '%d of 64 lists of battles in use, each adds up to 64 (one to 56, a slip of the makers), every battle is there' % len(used))
    f = [x for e in exits(g) for x in e if x[3]]; say(all(x[3] < W.FIELDS and g.field(x[3]).there for x in f), '%d ways into %d fields' % (len(f), len({x[3] for x in f}))); return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--picture', nargs=2); ap.add_argument('--dots', type=int, default=32); ap.add_argument('--change', type=int, default=0); ap.add_argument('--script', type=int); ap.add_argument('--old', action='store_true'); ap.add_argument('--entry', type=lambda x: int(x, 16)); ap.add_argument('--battles', action='store_true'); ap.add_argument('--exits', action='store_true'); ap.add_argument('--figure', nargs=3); ap.add_argument('--ground', action='store_true'); a = ap.parse_args(); g = Game(a.disc)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.picture: w, h, d = above(g.world(int(a.picture[0])), a.dots, a.change); W.png(a.picture[1], w, h, d)
    if a.script is not None:
        e = g.old_scripts(a.script) if a.old else g.world_scripts(a.script)
        for k, at in e.keys:
            if a.entry in (None, k): print('%04X %s' % (k, e.key_words(k))); print('\n'.join('  %04X  %s' % x for x in e.words(at, g.world_texts)))
    if a.battles:
        s = ground_sets(g)
        for r, row in enumerate(battle_table(g)):
            for k, (on, chance, v) in enumerate(row):
                if on: print('region %2d %-10s chance %3d: %s' % (r, GROUND.get(s[r][k], s[r][k]), chance, '; '.join('%s%d %s' % ('' if i < 6 else 'behind ' if i < 8 else 'side ' if i == 8 else 'both ' if i == 9 else 'chocobo ', b, g.battle_name(b)) for i, (b, w) in enumerate(v) if w)))
        l, c = yuffie(g); print('Yuffie by level: %s; chance by region of 256: %s' % (l, c))
    if a.ground:
        for k, m in WALKS.items(): print('%-26s %s' % (k, ', '.join(GROUND.get(i, str(i)) for i in range(32) if m >> i & 1)))
    if a.exits:
        for i, e in enumerate(exits(g)): print('%2d  %s' % (i + 1, '   '.join('%s %d,%d triangle %d facing %d' % (g.fields_list()[x[3]], x[0], x[1], x[2], x[4]) for x in e if x[3])))
    if a.figure:
        models, mem = people(g, a.figure[0]); m = models[int(a.figure[1])]; move = next((i for i, x in enumerate(m.motions) if x.frames), 0)
        root = D.turn(0, int(-30 * 4096 / 360), 0), (0, 0, 0); ps = M.polygons(g, m, move, 0, root, light=False); pts = [p for q in ps for p in q.at]; k, x, y = D.fit(pts, 256, 256); c = D.Canvas(256, 256)
        for q in ps: q.at = [(k * p[0] + x, k * p[1] + y, p[2]) for p in q.at]
        c.paint(ps, mem); W.png(a.figure[2], c.w, c.h, c.rows())


if __name__ == '__main__': main()
