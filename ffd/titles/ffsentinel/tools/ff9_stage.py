#!/usr/bin/env python3
"""See any order of a battle of Final Fantasy IX for PlayStation as the game shows it: its own battle program runs on the bench of `psx_console.py`, with the files of your
disc, its figures, its camera and its shows, and the pictures are painted.

  python3 -B tools/ff9_stage.py DISC --order "black magic" 57 --out DIR       # Vivi casts a spell; every second picture as PNG
  python3 -B tools/ff9_stage.py DISC --order eidolons 0 --battle 303 --party 0,1,2,3 --every 4 --out DIR
  python3 -B tools/ff9_stage.py DISC --sweep "black magic"                    # runs all of a kind without pictures; says how long each lasts and what it reads
  python3 -B tools/ff9_stage.py DISC --check

Kinds: KINDS below. Figures: 0 to 3 the party, 4 to 7 the opponents. The numbers are rows of the table `actions` (items and throw: of `items`; commands: of `commands`;
opponents: their own attacks in the battle's record).
Evidence: docs/games/ff9-psx-shows.md. DIR must stay outside Git.
"""
import argparse, bisect, os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_battle as Z
import ff9_psx as X
import ff9_tables as Q
from psx_console import M, Console, Pause, Shelf, Refused, png, serve
from psx_voice import save

CHARACTERS = ('Zidane', 'Vivi', 'Garnet', 'Steiner', 'Freya', 'Quina', 'Eiko', 'Amarant', 'Beatrix')
#: kind -> {command of the battle: the character who gives it here}; their actions are in `command_lists` | HIGH: tables `commands`, `command_sets`, `trance_sets`
KINDS = {'black magic': {22: 1}, 'white magic': {17: 2, 19: 6}, 'eidolons': {16: 2, 20: 6, 18: 6}, 'blue magic': {24: 5}, 'skills': {25: 0}, 'Dyne': {26: 0}, 'Dragon': {27: 4}, 'Flair': {28: 7}, 'Elan': {29: 7}, 'Sword Art': {30: 3},
         'Sword Magic': {31: 3}, 'Seiken': {32: 8}, 'items': {14: 0}, 'throw': {15: 7}, 'attack': {1: 0}, 'commands': {}, 'opponents': {}}
ALONE = {2: 0, 3: 4, 4: 0, 7: 0, 8: 5, 9: 5, 11: 4, 13: 1}                                                          # commands without a list
LIBRARY = {'LoadImage': 0x80013350, 'StoreImage': 0x800133B0, 'MoveImage': 0x80013410, 'ClearImage': 0x80013228, 'DrawOTag': 0x80013698, 'DrawPrim': 0x8001363C, 'PutDrawEnv': 0x80013708, 'PutDispEnv': 0x800138D4, 'ClearOTag': 0x800134C8,
           'ClearOTagR': 0x80013590, 'nothing': (0x800130A4, 0x8001300C, 0x80012D28, 0x80012E9C, 0x80012FAC, 0x80015EA8, 0x80016C60, 0x80012CF8, 0x80012D08, 0x80012D18, 0x80022B18, 0x80022B28, 0x80023634, 0x80023580, 0x80021380, 0x800213A0,
           0x80019194,                                                                                                # the controllers: none
           0x800551F0, 0x80055210, 0x80055DF4, 0x80055E14, 0x800566D0, 0x80056644, 0x8005652C, 0x80056700)}
#: places of the program | HIGH: read in the battle program, and the battle runs with them
GAME, BATTLE = 0x8006794C, 2


class Stage(Console):
    """A battle that has begun and waits; `order` gives an order, `step` runs to the next picture."""
    def __init__(self, g, battle=67, party=(0, 1, 2, 3), say=None, ready=True, hardy=True, group=0):
        super().__init__(LIBRARY, say); self.g = g; self.battle, self.party = battle, tuple(party); m = self.m; H = m.hooks; self.frame = self.clock = self.every = 0; self.within = self._begun = self.menu = False
        self.reads, self.sounds, self.told, self.lives = [], [], [], {}; self.disc = disc_for(g, battle); m.io = self._chips
        m.load(0x80010000, self.disc.program()); m.r[28] = 0x80070514; sector = self.disc.start; m.write(0x80066660, struct.pack('<2h', 1024, 512))      # how large the chip's picture is: written by ResetGraph, asked for by SetDrawArea and SetDrawEnv (80014378)
        H[0x80022AC4] = lambda m: sector; H[0x8001E3C0] = lambda m: int(b'SLUS_012' in m.bytes(m.r[5], 24)); H[0x800230B8] = self._request; H[0x8005C8BC] = self._sound
        self.listen({0x800553EC: 0x2000, 0x8005546C: 0, 0x8005553C: 0, 0x80055D80: 'bank', 0x80055DF4: 0, 0x80055E14: 'size', 0x80056048: 'bank'})
        H[0x80015C58] = self._vsync; H[0x80015F38] = self._each_blank; H[0x800137C8] = self._list_and_place; H[0x80064738] = self._windows; H[0x80064644] = lambda m: 0; H[0x800646D8] = lambda m: 0; H[0x80064864] = lambda m: 0
        m.call(0x80016BB8); m.call(0x80016A28); m.call(0x8001CB78)                                                    # the geometry unit, the picture memory, the places of the game's state
        for a in (0x8001CB08, 0x8001D268): m.call(a, limit=1 << 28)                                                   # the lists of the disc, what is always needed
        G = m._get(GAME, 4); T = self.state_at = m._get(G + 0x1C, 4); m._put(G + 8, 1, BATTLE); m.call(0x80033690)    # a new game
        for i in range(4): m.call(0x80033AF4, i, self.party[i] if i < len(self.party) else -1)
        for f, n, a, b in ((Z.BATTLES, battle, 0x7FC, 0x804), (6, Z.ground_of(self.disc, battle), 0x800, 0x808)): first, many, _s = self.disc.folders[f].get(n) or self._gone(f, n); m._put(T + a, 4, first); m._put(T + b, 4, many)
        m._put(T + 0xE, 2, battle); m.call(0x80012900, BATTLE, limit=1 << 28); H[0x800C1184] = lambda m: 2             # neither side takes the other by surprise
        m._put(T + 0x848, 1, group)                                                                                   # which of the battle's groups comes (800C9600; -1: by chance)
        self.begun = []
        if ready: self.begin(); self.nourish(hardy); self.begun, self.calls = self.calls, []

    def _gone(self, folder, number): raise ValueError('the ground of this battle (file %d/%d) is on another disc' % (folder, number))

    # -- hooks ----------------------------------------------------------------------------------------------------------------------------------
    def _chips(self, address, size, value=None):
        if address == 0x1F801814: return 0x1C000000 | self.gpu.page & 0x7FF
        if 0x1F801C00 <= address < 0x1F802000 or 0x1F801040 <= address < 0x1F801130 or address in (0x1F8010A8, 0x1F801810): return 0      # sound, timers, controllers
        raise Refused('hardware at %08X' % address)

    def _request(self, m):
        """800230B8: what the disc shall do; reading (3) to one place or by a list of sizes and places."""
        a = m.r[4]; what, sector, n, rows, _a, _b, then = (m._get(a + 4 * i, 4) for i in range(7))
        if what & 255 == 3:
            b = self.disc.cd.read(sector, (n + 2047) // 2048 * 2048); name = self._file(sector - self.disc.start); self.reads.append((self.frame, name, n)); self.told.append('reads %s' % name)
            if rows == M: m.load(m._get(a + 0x20, 4), b)
            else:
                p = 0
                while p < n: k, to = m._get(rows, 4), m._get(rows + 4, 4); m.write(to, b[p:p + k]); p += k; rows += 8
        if then: self.inside(then)
        return 1

    def _file(self, sector):
        """The file a sector belongs to, and how far inside it."""
        if not hasattr(self, '_files'): self._files = sorted((first, many, f, n) for f, rows in enumerate(self.disc.folders) for n, (first, many, _s) in rows.items())
        i = bisect.bisect(self._files, (sector, 1 << 30)) - 1
        if i < 0 or sector >= sum(self._files[i][:2]): return 'sector %d' % sector
        first, _many, f, n = self._files[i]; return '%d/%d' % (f, n) + (' +%d' % (sector - first) if sector > first else '')

    def _sound(self, m):
        c = m.r[4]; v = [m._get(0x80080AA0 + 4 * i, 4) for i in range(4)]; self.sounds.append((self.frame, c, *v))
        if c in (0x20, 0x24): self.told.append('sound %d' % v[0] if v[0] < 0x10000 else 'sound of the show')
        return 0

    def _vsync(self, m):
        n = m.r[4]; n -= (n >> 31) << 32
        for _ in range(max(1, n) if n >= 0 and n != 1 else 0):
            self.clock += 1
            if self.every and not self.within: self.within = True; self.inside(self.every); self.within = False
        if n == 0 and 0x800E9EC4 <= m.r[31] < 0x800E9F3C and not self.within: self.frame += 1; m.r[2] = self.clock; raise Pause      # 800E9EC4: a round is over, its picture is painted next
        return self.clock

    def _each_blank(self, m): self.every = m.r[4]; return 0
    def _list_and_place(self, m): a, b = m.r[4:6]; m.r[4] = b; self._PutDrawEnv(m); m.r[4] = a; return self._DrawOTag(m)
    def _windows(self, m):
        """The windows are painted over the picture that is on show, at each blank; left out unless `menu` is set."""
        if m.r[5]: raise Refused('a list that goes on with %X' % m.r[5])
        if self.menu: self._DrawOTag(m)
        return 0

    def state(self): return super().state(), self.frame, self.clock, self.every, self._begun, 0x800EAAFC in self.m.hooks
    def restore(self, s):
        super().restore(s[0]); self.frame, self.clock, self.every, self._begun = s[1:5]; self.within = False; self.m.hooks.pop(0x800EAAFC, None)
        if s[5]: self.m.hooks[0x800EAAFC] = lambda m: 0

    # -- running ----------------------------------------------------------------------------------------------------------------------------------
    @property
    def fight(self): return self.m._get(self.state_at + 0x8E4, 4)

    def fighters(self):
        """{figure: place of its record} by the program's own row (state of the battle, 6F8h); the mark at B0h has one bit for each figure."""
        m = self.m; a = m._get(self.fight + 0x6F8, 4); out = {}
        while a: out[m._get(a + 0xB0, 2).bit_length() - 1] = a; a = m._get(a, 4)
        return out

    def step(self):
        """To the next picture; False when the battle is over."""
        m = self.m
        try:
            if self._begun: m.go(1 << 40)
            else: self._begun = True; m.call(0x800A859C, limit=1 << 40)
        except Pause: return True
        return False

    def begin(self, limit=900):
        """Until the opening is over; from there on nobody acts by himself."""
        self.blind = True
        while self.frame < limit and self.step() and self.m._get(self.fight + 0xD80, 1) != 4: pass
        self.m.hooks[0x800EAAFC] = lambda m: 0                                                                        # the bars stand still
        for _ in range(50): self.step()                                                                               # until the word "Back attack!" would be gone

    def nourish(self, hardy=True):
        """HP and MP that no show ends the battle and every order can be paid; 99 of every item, since an order for one that is not in the bag is passed over without a word (a new game's bag is empty)."""
        m = self.m; m.write(m._get(m._get(0x8006794C, 4) + 0x1C, 4) + 0x574, bytes(b for i in range(255) for b in (i, 99)) + b'\0\0')
        for i, a in self.fighters().items():
            most = m._get(a + 0x24, 4)
            if i < 4: m.write(most, struct.pack('<2H', 9999, 999)); m.write(a + 0x28, struct.pack('<2H', 9999, 999))
            elif hardy: m.write(most, struct.pack('<2H', 30000, 999)); m.write(a + 0x28, struct.pack('<2H', 30000, 999))

    def order(self, user, command, number, targets):
        """As the menu gives it: 800B1250(place of the order, command, number, targets, 1 = several); an opponent's by 800B1520, as his script asks for it."""
        m = self.m; f = self.fighters(); a = f[user]; mark = lambda i: m._get(f[i] + 0xB0, 2); at = sum(mark(i) for i in targets)
        if command == 0x2F: self.inside(0x800B1520, mark(user), at, 0x2F, number); return
        m._put(a + 0xB3, 1, 1); m._put(a + 0xCF, 1, 0); self._five(0x800B1250, m._get(a + 4, 4), command, number, at, int(len(targets) > 1))

    def _five(self, address, *a):
        """A call with a fifth value, which stands on the stack."""
        m = self.m; m._put((m.r[29] - 0x100 & M) + 16, 4, a[4]); return self.inside(address, *a[:4])

    def first(self, command): """The action of a command that has no list."""; return Q.Tables(self.disc).row('commands', command)['first']

    def busy(self): m = self.m; f = self.fight; return m._get(f + 0x1088, 4) != 0 or m._get(f + 0x1074, 4) != 0

    def name(self, i):
        if not hasattr(self, '_names'): self._names = {**{i: CHARACTERS[c] for i, c in enumerate(self.party)}, **{i: '%s (%d)' % (n, i) for i, n, _a in opponents(self.disc, self.battle)}}
        return self._names.get(i, 'figure %d' % i)

    def tell(self):
        """What has happened since the last call, in words: files, sounds, HP lost or won."""
        out, self.told = self.told, []; m = self.m
        for i, a in self.fighters().items():
            now = m._get(a + 0x28, 2); old = self.lives.get(i, now); self.lives[i] = now
            if old != now: out.append('%s %s %d HP' % (self.name(i), 'loses' if now < old else 'wins', abs(now - old)))
        return out

    def show(self, user, command, number, targets, limit=3000, tail=12):
        """Gives the order and yields at each picture until all is quiet again."""
        self.order(user, command, number, targets); began = self.frame; quiet = 0
        while self.frame - began < limit and self.step():
            yield self.frame - began
            quiet = 0 if self.busy() else quiet + 1
            if quiet > tail: return


def disc_for(g, battle):
    """The disc that has a battle and its ground: 130 of the 337 battles on disc 1 have theirs on another."""
    if not hasattr(g, 'discs'): return g
    on = [g.discs[n] for n in sorted(g.discs) if battle in g.discs[n].folders[Z.BATTLES]]; return next((d for d in on if ground_there(d, battle)), on[0])


def ground_there(g, battle): d = disc_for(g, battle); return Z.ground_of(d, battle) in d.folders[Z.GROUNDS]


def opponents(g, battle, group=0):
    """[(figure, name, [(number, name of the attack)])] of a battle's group."""
    b = Q.Tables(g).battle(battle); r = b['groups'][min(group, len(b['groups']) - 1)]; attacks = [(i, a['name']) for i, a in enumerate(b['attacks']) if a['name'] not in ('', 'None')]; many = len(b['monsters'])
    return [(4 + i, b['monsters'][p['kind']]['name'], attacks) for i, p in enumerate(r['places'][:r['monsters']]) if p['kind'] < many]


def actions(t, command):
    """The actions of a command, by `command_lists`."""
    c = t.rows('commands')[command]; rows = t.rows('command_lists'); return [rows[i]['action'] for i in range(c['first'], min(len(rows), c['first'] + c['many']))]


def names(g, kind, battle=67):
    """{number: name} of what can be ordered."""
    t = Q.Tables(g); row = lambda i: t.row('actions', i)['name']
    if kind == 'opponents': return dict(opponents(g, battle)[0][2])
    if kind == 'attack': return {1: 'Attack'}
    if kind == 'commands': return {c: t.row('commands', c)['name'] for c in ALONE}
    if kind == 'items': return {i: q['name'] for i, q in enumerate(t.rows('items')) if 224 <= i < 255 and q['name']}
    if kind == 'throw': return {i: t.row('items', i)['name'] for i in range(88)}
    return {i: row(i) for c in KINDS[kind] for i in actions(t, c) if row(i) != 'None'}


def giver(g, kind, number):
    """(command, character) that gives an order here."""
    if kind == 'commands': return number, ALONE[number]
    if len(KINDS[kind]) == 1: return next(iter(KINDS[kind].items()))
    t = Q.Tables(g); return next((c, who) for c, who in KINDS[kind].items() if number in actions(t, c))


def run(stage, kept, kind, number, user=0, targets=None, painted=None, limit=3000):
    """Yields (number of the picture, stage) of an order from the kept moment on; `painted(n)` says which pictures are wanted."""
    stage.restore(kept); stage.reads.clear(); stage.sounds.clear(); stage.calls.clear(); stage.told.clear(); stage.lives.clear(); stage.tell(); stage.blind = not (painted and painted(1))
    if kind == 'opponents': command = 0x2F
    else:
        command, who = giver(stage.disc, kind, number)
        if kind == 'commands': number = stage.first(command)
        if kind == 'attack': number = stage.first(1)
    for f in stage.show(user, command, number, targets if targets is not None else [4], limit):
        yield f, stage
        stage.blind = not (painted and painted(f + 1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument; A('disc', nargs='+'); A('--order', nargs=2, metavar=('KIND', 'NUMBER')); A('--battle', type=int, default=67); A('--group', type=int, default=0)
    A('--party', default='0,1,2,3'); A('--user', type=int); A('--at', default='4', help='0 to 3 the party, 4 to 7 the opponents; several with commas'); A('--every', type=int, default=2); A('--limit', type=int, default=3000); A('--out'); A('--sweep', choices=list(KINDS))
    A('--mortal', action='store_true', help='the opponents keep their own HP'); A('--windows', '--menu', dest='menu', action='store_true', help='with names, HP, MP and bars'); A('--wav', help='with --order: a file for its sounds (outside Git)'); A('--music', action='store_true', help='with --wav: the battle\'s song under them'); A('--serve', action='store_true', help='show orders for another program: see psx_console.serve'); A('--painters', type=int, help='with --serve: how many processes paint'); A('--shelf', help='with --serve: a folder that keeps the moments when battles have begun'); A('--check', action='store_true')
    a = ap.parse_args(); g = X.Game(a.disc) if len(a.disc) > 1 else X.Disc(a.disc[0])
    if a.serve: serve(lambda battle, party, hardy, **k: Stage(g, battle, party, hardy=hardy, **k), run, painters=a.painters, shelf=a.shelf and Shelf(a.shelf, [[os.path.abspath(d), os.path.getsize(d), os.path.getmtime(d)] for d in a.disc]), voice=['ff9', *a.disc]); return
    party = [int(x) for x in a.party.split(',')]; at = [int(x) for x in a.at.split(',')]; stages = {}
    def stage(kind, number):
        """A battle in which the one who gives the order stands, and his place."""
        who = None if kind == 'opponents' else giver(g, kind, number)[1]; p = party if who is None or who in party else [who] + [x for x in party if x != who][:3]; key = tuple(p)
        if key not in stages: s = Stage(g, a.battle, p, hardy=not a.mortal, group=a.group); s.menu = a.menu; stages[key] = s, s.state()
        return *stages[key], a.user if a.user is not None else 4 if who is None else p.index(who)
    if a.order:
        if a.out: os.makedirs(a.out, exist_ok=True)
        f = 0; s, k, user = stage(a.order[0], int(a.order[1], 0))
        first = 0
        for f, _s in run(s, k, a.order[0], int(a.order[1], 0), user, at, (lambda f: f % a.every == 0) if a.out else None, a.limit):
            first = first or s.clock
            for w in s.tell(): print('%4d  %s' % (f, w))
            if a.out and f % a.every == 0: png(os.path.join(a.out, '%04d.png' % f), *s.rows())
        print('%d pictures' % f)
        if a.wav: save(a.wav, ['ff9', *a.disc], s, first, a.music)
    for n, name in names(g, a.sweep, a.battle).items() if a.sweep else ():
        t = time.time(); f = 0
        try:
            s, k, user = stage(a.sweep, n); s.restore(k); hp = {i: s.m._get(q + 0x28, 2) for i, q in s.fighters().items()}
            for f, _s in run(s, k, a.sweep, n, user, at, None, a.limit): pass
            what = ' '.join(q for _f, q, _n in s.reads) + ' ' + ', '.join('%s %+d HP' % (s.name(i), s.m._get(q + 0x28, 2) - hp.get(i, 0)) for i, q in s.fighters().items() if s.m._get(q + 0x28, 2) != hp.get(i))
        except Exception as e: what = 'STOPPED at %d: %s: %s' % (f, type(e).__name__, e)
        print('%3d %-18s %4d pictures %5.1f s  %s' % (n, name, f, time.time() - t, what), flush=True)
    if a.check: sys.exit(0 if check(g) else 1)


def check(g):
    """A few orders, each of which must end, read a show and take HP from the one it is aimed at; an item is taken out of the bag."""
    ok = True; s = Stage(g); k = s.state()
    for kind, n, user, at in (('black magic', 25, 1, 4), ('attack', 1, 0, 4), ('opponents', 0, 4, 1), ('throw', 1, 0, 4), ('items', 236, 0, 0)):
        s.restore(k); hp = lambda: s.m._get(s.fighters()[at] + 0x28, 2); before = hp(); f = 0
        for f, _s in run(s, k, kind, n, user, [at]): pass
        read = [q for _f, q, _n in s.reads]; bag = s.m._get(s.m._get(0x8006794C, 4) + 0x1C, 4) + 0x575 + 2 * n if kind in ('items', 'throw') else None
        good = 20 < f < 2999 and (hp() < before or kind == 'items') and (bool(read) or kind in ('attack', 'opponents')) and (bag is None or s.m._get(bag, 1) == 98); ok &= good
        print('%s %s %d: %d pictures, read %s, HP lost %d' % ('ok  ' if good else 'BAD ', kind, n, f, ' '.join(read), before - hp()))
    return ok


if __name__ == '__main__': main()
