#!/usr/bin/env python3
"""See any order of a battle of Final Fantasy VII for PlayStation as the game shows it: its own battle program runs on the bench of `psx_console.py`, with the files of your
disc, its figures, its camera and the shows of `MAGIC/`, and the pictures are painted.

  python3 -B tools/ff7_stage.py DISC --order magic 27 --out DIR              # Cloud casts Fire; every second picture as PNG
  python3 -B tools/ff7_stage.py DISC --order summons 1 --battle 300 --party 0,1,3 --user 0 --at 4,5 --every 4 --out DIR
  python3 -B tools/ff7_stage.py DISC --sweep summons                         # runs all of a kind without pictures; says how long each lasts and what it reads
  python3 -B tools/ff7_stage.py DISC --check

Kinds: magic, summons, enemy skills, limits, items, attack, commands (Steal and the like), enemies (number of the attack; the user is an opponent, 4 to 9). Evidence: docs/games/ff7-psx-shows.md.
DIR must stay outside Git. A picture takes about 0.4 seconds, a moment without one 0.1.
"""
import argparse, os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F
from psx_console import Console, Pause, Shelf, Refused, png, serve
from psx_voice import save

#: kind -> (command of the order, first number of it among the attacks, how many)
KINDS = {'magic': (2, 0, 54), 'summons': (3, 56, 16), 'enemy skills': (13, 72, 24), 'limits': (20, 128, 72), 'items': (4, 0, 105), 'attack': (1, 0, 1), 'commands': (None, 5, 23), 'enemies': (32, 0, 1024)}
COMMANDS = 5, 6, 7, 8, 9, 10, 11, 17, 19, 24, 25, 26, 27                  # those that show something of their own
#: what the slots of Cait Sith stop at: limit -> three pictures (list at 800E7BA4; 1 1 1, his "Slots" here, calls a summon by chance) | HIGH: 800A9C24
SLOTS = {60: (0, 0, 0), 61: (0, 0, 1), 58: (2, 2, 2), 59: (3, 3, 3), 57: (4, 4, 4), 56: (5, 5, 5), 44: (1, 1, 1)}
LIBRARY = {'LoadImage': 0x80044000, 'StoreImage': 0x80044064, 'MoveImage': 0x800440C8, 'ClearImage': 0x80043F6C, 'DrawOTag': 0x8004433C, 'PutDrawEnv': 0x800443B0, 'PutDispEnv': 0x800444AC, 'ClearOTag': 0x8004418C,
           'ClearOTagR': 0x80044244, 'nothing': (0x80043DD8, 0x80043938, 0x80043D3C, 0x80043CE0, 0x80043C14, 0x8002DF88, 0x80042AF0, 0x80042B00)}


class Stage(Console):
    """A battle that has begun and waits; `order` gives an order, `step` runs to the next picture."""
    def __init__(self, g, battle=300, party=(0, 1, 3), say=None, ready=True, hardy=True):
        super().__init__(LIBRARY, say); self.g = g; self.battle = battle; self.party = tuple(party); m = self.m; self.frame = self.clock = 0; self.menu = self.look = False; self.panes = []; self.reading = None; self.live = self.within = False; self.pad = 0; self.sounds = []; self.reads = []; self.told = []; self.lives = {}
        self.disc = g.files.disc if hasattr(g.files, 'disc') else None
        if self.disc is None: raise ValueError('a .chd is needed: the program asks for places of the disc')
        self.by = {l: n for n, (l, _s) in g.files.at.items()}; m.r[28] = 0x80062D44; m.load(0x80010000, g.main); base, b, clear = g.program('BATTLE/BATTLE.X'); m.load(base, b + bytes(clear)); H = m.hooks
        for a, packed, now in ((0x80033E34, 0, 0), (0x80033E74, 1, 0), (0x80033F40, 0, 1), (0x80033FC4, 1, 1)): H[a] = self._read(packed, now)
        H[0x80034B44] = self._poll; H[0x80015CA0] = self._unzip; H[0x8003CEDC] = self._vsync; H[0x800D8A88] = self._flip; H[0x8002DA7C] = self._sound; H[0x800429E0] = self._failed; H[0x800155A4] = self._failed
        self.listen({0x8002DA7C: self._asked}); H[0x8001C808] = lambda m: self.pad; H[0x800484A8] = H[0x80048540] = lambda m: 0
        m.write(0x80048D84, g.read('INIT/YAMADA.BIN')); m.call(0x800148B4); m.call(0x80014934)                      # the kernel, and a new game's characters
        for who in {6, 7} & set(party): m.write(0x8009C738 + 0x84 * who, g.read('MENU/NAMEMENU.MNU')[0x904C + 0x84 * who:][:0x84])      # in their places a new game keeps young Cloud and Sephiroth; the menu of names gives them their own when they join
        m.write(0x8009CBDC, bytes((tuple(party) + (255, 255, 255))[:3])); m.call(0x800260DC); m.call(0x80026090)    # the party: its values, faces and limits
        m.write(0x80062C04, struct.pack('<2h', 1024, 512))                                                          # how large the chip's picture is: written by ResetGraph, asked for by SetDrawEnv (80044DC0)
        H[0x800484A8] = lambda m: 0 if self.menu or self.look else 0xFFFFFFFF; H[0x800485A0] = self._pane             # BreakDraw: said to have no time, so nobody makes the windows, unless they are wanted
        m._put(0x800707BC, 2, battle); m._put(0x800707BE, 2, 0); self._begun = False
        self.begun = []
        if ready: self.begin(); self.nourish(hardy); self.begun, self.calls = self.calls, []

    # -- hooks ----------------------------------------------------------------------------------------------------------------------------------
    def _failed(self, m): raise Refused('the program reports an error: %s from %08X' % (' '.join('%X' % v for v in m.r[4:7]), m.r[31]))
    def _sound(self, m):
        c, *v = struct.unpack('<4I', m.bytes(0x8009A000, 16)); self.sounds.append((self.frame, c, *v)); heard = [x for x in v[1:] if x]                                    # 20h to 23h: where from (64 is the middle), then the numbers of the big list
        self.told.append('sound ' + ' and '.join(str(x) for x in heard) if 0x20 <= c < 0x24 and heard else 'sound command %02Xh: %d %d' % (c, v[0], v[1])); return 0

    def _asked(self, m):
        """What a request to the sound program is made of: five numbers, and the song or sound they point to."""
        out = [(0x8009A000, m.bytes(0x8009A000, 24))]; at = m._get(0x8009A004, 4)
        if 0x80010000 <= at < 0x80200000: out.append((at, m.bytes(at, min(0x10000, 0x80200000 - at))))
        return out

    def _unzip(self, m): a, to = m.r[4:6]; n, clear = struct.unpack('<2I', m.bytes(a, 8)); out, _end = F.unzip(m.bytes(a, min(0x40000, 0x80200000 - a)), 8); m.load(to, out[:n] + bytes(clear)); return 0

    def _fetch(self, sector, n, to, then, packed):
        self.reads.append((self.frame, self.by.get(sector, sector), n)); self.told.append('reads %s' % self.by.get(sector, sector)); b = self.disc.read(sector, n); self.m.load(to, F.lzs(b) if packed else b)
        if then: self.inside(then)

    def _read(self, packed, now):
        """Reading takes time, as on the disc: the program goes on painting from what it read before."""
        def f(m):
            while self.reading: self._poll(m)
            if now: self._fetch(*m.r[4:8], packed)
            else: self.reading = [*m.r[4:8], packed, 0]
            return 0
        return f

    def _poll(self, m):
        p = self.reading
        if p is None: return 0
        p[5] += 1
        if p[5] < 40: return 3
        self.reading = None; self._fetch(*p[:5]); return 3 if self.reading else 0

    def _vsync(self, m):
        n = m.r[4]; n -= (n >> 31) << 32
        for _ in range(max(1, n) if n >= 0 and n != 1 else 0):
            self.clock += 1; m._put(0x80051568, 4, self.clock)
            if self.reading: self.reading[5] += 10
            if self.live and not self.within: self.within = True; self.inside(0x800D8D78); self.within = False      # what the program does at each blank: paint, read the pad, its clock
        return self.clock

    def _pane(self, m):
        """ContinueDraw: a list of the windows, which the game paints over the picture on show, below the battle. It is kept, and painted when the next picture is ready: one picture later than on the console."""
        p = m.r[4] & 0xFFFFFF; w = m.w; pieces = []
        while p != 0xFFFFFF and p:
            i = (p & 0x1FFFFF) >> 2; k = w[i] >> 24
            if k: pieces.append(w[i + 1:i + 1 + k].tolist())
            p = w[i] & 0xFFFFFF
        self.panes = ([] if m.r[31] == 0x800D8F14 else self.panes[-1:]) + [pieces]; return 0

    def _paint_panes(self):
        """The windows' part of the picture that was just finished: lines 166 to 239 of its half; the whole of it is the picture then."""
        g = self.gpu; keep = g.area, g.offset, g.page, g.window, g.mark; x, y, w, _h = self.drawn; top = y - y % 240 + 166
        for pieces in self.panes:
            for q in pieces: g.send([0xE3000000 | x | top << 10, 0xE4000000 | x + w - 1 | top + 73 << 10, 0xE5000000 | x | top << 11, *q[3:]] if q[0] >> 24 == 0xE3 else q)
        g.area, g.offset, g.page, g.window, g.mark = keep; self.drawn = x, top - 166, w, 240

    def _flip(self, m):
        self.live = True; f = m.hooks.pop(0x800D8A88); self.inside(0x800D8A88); m.hooks[0x800D8A88] = f; self.frame += 1
        if self.menu: self._paint_panes()
        raise Pause

    def state(self): return super().state(), self.frame, self.clock, list(self.reading) if self.reading else None, self.live, self._begun, 0x800A38FC in self.m.hooks

    def restore(self, s):
        super().restore(s[0]); self.frame, self.clock, self.reading, self.live, self._begun = s[1], s[2], list(s[3]) if s[3] else None, s[4], s[5]; self.m.hooks.pop(0x800A38FC, None)
        if s[6]: self.m.hooks[0x800A38FC] = lambda m: 0

    # -- running ----------------------------------------------------------------------------------------------------------------------------------
    def step(self):
        """To the next picture; False when the battle is over."""
        m = self.m
        try:
            if self._begun: m.go(1 << 40)
            else: self._begun = True; m.call(0x800A1158, limit=1 << 40)
        except Pause: return True
        return False

    def begin(self, limit=400):
        """Until the opening is over and the figures wait for orders; from there on nobody acts by himself."""
        self.blind = True
        while self.frame < limit and self.step():
            if self.m._get(0x80163C7C, 1) == 4 or self.m._get(0x80163C7C, 1) == 7: break
        self.m.hooks[0x800A38FC] = lambda m: 0                                                                        # the bars stand still
        for _ in range(4): self.step()

    def nourish(self, hardy=True):
        """Enough MP for every order, and HP that no show ends the battle (`hardy`); the tables of the ten figures are at 800F83E0, 68h bytes each: MP at 28h, HP at 2Ch."""
        for i in range(10):
            a = 0x800F83E0 + 0x68 * i
            if not self.m._get(a + 0x30, 4): continue
            self.m.write(a + 0x28, struct.pack('<2H', 999, 999))
            if hardy: self.m.write(a + 0x2C, struct.pack('<2I', *((9999, 9999) if i < 3 else (500000, 500000))))
        self.look = True
        for _ in range(2): self.step()                                                                                # the windows of the first picture
        self.look = False; self.first = self.panes

    def teach(self, user, limit):
        """Puts the limits of the level that has ``limit`` into the user's list (8009D8F8: three numbers, 8009D900: their records), as the program of the limit menu does (801D11A8), and
        what the player's button would have stopped: Tifa's reels (80163778, seven: 0 miss, 1 hit, 2 "Yeah!") and those of the slots (80163774, three)."""
        m = self.m; reels = SLOTS.get(limit); limit = 44 if reels else limit
        own = [n - 128 if n != 255 else 127 for n in self.g.fields('growth', self.party[user])['limits']]
        if limit not in own: raise ValueError('%s does not know this limit' % F.CHARACTERS[self.party[user]])
        f, at, _n = self.g.LIMITS; b = self.g.read(f); a = 0x8009D8F8 + 0x440 * user; k = own.index(limit); first = 0 if self.party[user] == 2 else k // 3 * 3
        for i, n in enumerate(own[first:first + 3]): m.write(a + i, bytes([n])); m.write(a + 8 + 28 * i, b[at + 28 * n:at + 28 * n + 28])
        if self.party[user] == 2:                                                                                    # 800A8E84, case 13h: a move for each reel, of the limits learnt; the order is always the first of them, whose motion brings the program of them all
            m._put(m._get(0x800F5E60 + 0x34 * user, 4) + 0x22, 2, 1 | 1 << k); m.write(0x80163778, bytes((1, int(k > 0), 0, 0, 0, 0, 0))); limit = own[0]
        m.write(0x80163774, bytes(reels or (0xFF, 0xFF, 0xFF))); return limit

    def order(self, user, command, number, targets): self.inside(0x800A3E98, user, 2, command, number, sum(1 << t for t in targets))
    def busy(self): """Orders wait or are being carried out."""; m = self.m; return self.reading is not None or m.b[m.at(0x800F6934)] != 255 or any(m.b[m.at(0x8015190A) + 0xB9C * i] == 0 for i in range(10)) or bool(m._get(0x80162080, 2))

    def name(self, i): return F.CHARACTERS[self.party[i]] if i < 3 and i < len(self.party) else next(('%s (%d)' % (n, i) for k, n, _a in opponents(self.g, self.battle) if k == i), 'figure %d' % i)

    def tell(self):
        """What has happened since the last call, in words: files, sounds, HP and MP lost or won."""
        out, self.told = self.told, []; m = self.m
        for i in range(10):
            a = 0x800F83E0 + 0x68 * i; now = m._get(a + 0x2C, 4), m._get(a + 0x28, 2); old = self.lives.get(i, now); self.lives[i] = now
            out += ['%s %s %d %s' % (self.name(i), 'loses' if n < o else 'wins', abs(n - o), what) for o, n, what in ((old[0], now[0], 'HP'), (old[1], now[1], 'MP')) if o != n]
        return out

    def show(self, user, command, number, targets, limit=3000, tail=12):
        """Gives the order and yields at each picture until all is quiet again."""
        self.order(user, command, number, targets); began = self.frame; quiet = 0
        while self.frame - began < limit and self.step():
            yield self.frame - began
            quiet = 0 if self.busy() else quiet + 1
            if quiet > tail: return


def names(g, kind, battle=300):
    """{number: name} of what can be ordered; the attacks of opponents are those of the battle."""
    _c, first, n = KINDS[kind]
    if kind == 'attack': return {0: 'Attack'}
    if kind == 'commands': return {i: g.names('commands')[i].strip() for i in COMMANDS}
    if kind == 'items': return {i: g.names('items')[i].strip() for i in range(n) if g.names('items')[i].strip()}
    if kind == 'enemies': return {i: name for i, (name, _r) in g.attacks_of(battle // 4).items()}
    a = g.names('attacks'); return {i: a[first + i].strip() for i in range(n) if first + i < len(a)}


def owners(g):
    """{limit: character} of the limits that can be shown."""
    out = {n - 128: c for c in range(9) for n in g.fields('growth', c)['limits'] if n != 255}; out.update(dict.fromkeys(SLOTS, 6)); return out


def opponents(g, battle):
    """[(figure, name, [numbers of the attacks he knows and has a motion for])] of a battle."""
    out = []; b = g.battle(battle)
    for i, p in enumerate(b['places']):
        k = next((k for k in range(3) if F.u16(g.scenes[b['scene']], 2 * k) == p['monster']), 0); m = g.part(b['scene'], 'monsters', k)
        out.append((4 + i, g.monster(p['monster'])['name'].strip(), [a for a, motion in zip(m['attacks'], m['motions']) if a != 0xFFFF and motion != 0xFF]))
    return out


def run(stage, kept, kind, number, user=0, targets=None, painted=None, limit=3000):
    """Yields (number of the picture, stage) of an order from the kept moment on; `painted(n)` says which pictures are wanted."""
    stage.restore(kept); stage.panes = stage.first; stage.reads.clear(); stage.sounds.clear(); stage.calls.clear(); stage.told.clear(); stage.lives.clear(); stage.tell(); stage.blind = not (painted and painted(1))
    at = targets if targets is not None else [4]
    if kind == 'enemies': number = [F.u16(stage.g.scenes[stage.battle // 4], 0x840 + 2 * i) for i in range(32)].index(number)      # the order wants the place among the scene's 32 attacks (800B11B4)
    if kind == 'limits': number = stage.teach(user, number)
    command = KINDS[kind][0]
    if command is None: command, number = number, 129 if number == 8 else 0         # Throw: a Mythril Saber (only weapons without the mark 8 in `not_allowed` can be thrown)
    for f in stage.show(user, command, number, at, limit):
        yield f, stage
        stage.blind = not (painted and painted(f + 1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument; A('disc'); A('--order', nargs=2, metavar=('KIND', 'NUMBER')); A('--battle', type=int, default=300); A('--party', default='0,1,3')
    A('--user', type=int, default=0); A('--at', default='4', help='0 to 2 the party, 4 to 9 the opponents; several with commas'); A('--every', type=int, default=2); A('--limit', type=int, default=3000); A('--out'); A('--sweep', choices=list(KINDS)); A('--mortal', action='store_true', help='leave everybody the HP that he has'); A('--windows', action='store_true', help='with the windows below: names, HP, MP, bars'); A('--music', action='store_true', help='with --wav: the battle\'s song under the sounds'); A('--wav', help='with --order: a file for its sounds (outside Git)'); A('--serve', action='store_true', help='show orders for another program: see psx_console.serve'); A('--painters', type=int, help='with --serve: how many processes paint'); A('--shelf', help='with --serve: a folder that keeps the moments when battles have begun'); A('--check', action='store_true'); a = ap.parse_args()
    g = F.Game(a.disc)
    if a.serve: serve(lambda battle, party, hardy, **k: Stage(g, battle, party, hardy=hardy, **k), run, painters=a.painters, shelf=a.shelf and Shelf(a.shelf, [[os.path.abspath(d), os.path.getsize(d), os.path.getmtime(d)] for d in [a.disc]]), voice=['ff7', *[a.disc]]); return
    s = Stage(g, a.battle, [int(x) for x in a.party.split(',')], hardy=not a.mortal); k = s.state(); s.menu = a.windows; at = [int(x) for x in a.at.split(',')]
    if a.order:
        if a.out: os.makedirs(a.out, exist_ok=True)
        first = 0
        for f, _s in run(s, k, a.order[0], int(a.order[1], 0), a.user, at, (lambda f: f % a.every == 0) if a.out else None, a.limit):
            first = first or s.clock
            if a.out and f % a.every == 0: png(os.path.join(a.out, '%04d.png' % f), *s.rows())
        print('%d pictures; read: %s' % (f, ', '.join(str(n) for _f, n, _s in s.reads)))
        if a.wav: save(a.wav, ['ff7', *[a.disc]], s, first, a.music)
    for n, name in names(g, a.sweep, a.battle).items() if a.sweep else ():
        t = time.time(); f = 0
        try:
            if a.sweep == 'limits':                                                                           # its owner must stand there
                c = owners(g).get(n)
                if c is None: continue
                if c not in s.party: s = Stage(g, a.battle, [c] + [x for x in (0, 1, 3) if x != c][:2]); k = s.state()
                a.user = s.party.index(c)
            for f, _s in run(s, k, a.sweep, n, a.user, at, None, a.limit): pass
            what = ' '.join(str(q).replace('MAGIC/', '') for _f, q, _s in s.reads)
        except Exception as e: what = 'STOPPED at %d: %s: %s' % (f, type(e).__name__, e)
        print('%3d %-16s %4d pictures %5.1f s  %s' % (n, name, f, time.time() - t, what), flush=True)
    if a.check: sys.exit(0 if check(g, s, k) else 1)


def check(g, s, k):
    """A few orders, each of which must end, read its own show and change what it says it changes."""
    import ff7_shows; ok = True; shows = ff7_shows.Shows(g); hp = lambda i: s.m._get(0x800F840C + 0x68 * i, 4)
    for kind, n, at in (('magic', 27, [4]), ('magic', 0, [0]), ('summons', 1, [4, 5])):
        f = 0; s.restore(k); before = [hp(i) for i in at]
        for f, _s in run(s, k, kind, n, 0, at): pass
        want = shows.list(kind)[g.fields('attacks', KINDS[kind][1] + n)['show']]; read = [q for _f, q, _s in s.reads]; good = want in read and 20 < f < 2999 and (n == 0 or all(hp(i) < b for i, b in zip(at, before))); ok &= good
        print('%s %s %d: %d pictures, read %s, HP lost %s' % ('ok  ' if good else 'BAD ', kind, n, f, ' '.join(str(q) for q in read), [b - hp(i) for i, b in zip(at, before)]))
    return ok


if __name__ == '__main__': main()
