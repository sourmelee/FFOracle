#!/usr/bin/env python3
"""See any order of a battle of Final Fantasy VIII for PlayStation as the game shows it: its own battle program runs on the bench of `psx_console.py`, with the files of your
disc, its figures, its camera and its shows, and the pictures are painted.

  python3 -B tools/ff8_stage.py DISC --order magic 1 --out DIR                # Squall casts Fire; every second picture as PNG
  python3 -B tools/ff8_stage.py DISC --order GFs 0 --battle 28 --party 0,1,2 --user 0 --at 3 --every 4 --out DIR
  python3 -B tools/ff8_stage.py DISC --sweep magic                            # runs all of a kind without pictures; says how long each lasts and what it reads
  python3 -B tools/ff8_stage.py DISC --check

Kinds: KINDS below. Figures: 0 to 2 the party, 3 to 6 the opponents. Evidence: docs/games/ff8-psx-shows.md. DIR must stay outside Git.
"""
import argparse, os, struct, sys, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_battles as B
import ff8_monsters as M
import ff8_psx as E
import ff8_tables as T
from psx_console import Console, Pause, Shelf, Refused, png, serve
from psx_voice import save

#: kind -> (command of the order, table of the kernel with the names, first and last number)
KINDS = {'magic': (2, 'magic', 1, 56), 'GFs': (0xFE, 'gfs', 0, 15), 'items': (4, 'items', 1, 32), 'attack': (1, 'commands', 1, 1), 'blue magic': (15, 'blue_magic', 0, 15), 'commands': (None, 'commands', 23, 34), 'limits': (None, None, 0, 0), 'opponents': (8, None, 0, 15)}
#: limits with what the player's buttons and chance would decide: number here -> (character, command of the order, its number, its fifth byte, table and row of the name) | HIGH: 800A3xxx, the start of an order
LIMITS = {0: (0, 5, 0, 0, 'commands', 5), **{1 + i: (0, 5, 0, 0, 'finishers', i) for i in range(4)}, **{10 + i: (1, 11, 0, 0, 'duels', i) for i in range(10)}, **{20 + i: (2, 14, 101 + i, 0, 'shots', i) for i in range(8)},
          **{30 + i: (4, 19, 0, i, 'rinoa_limits', i) for i in range(5)}, **{40 + i: (5, 16, 51 + i, 0, 'magic', 51 + i) for i in (0, 1, 2, 5)}, **{50 + i: (who, command, i, 0, 'guest_limits', i) for i, (who, command) in enumerate(((6, 17), (7, 18), (8, 20), (9, 21), (10, 22)))}}
DUEL = {6: 24, 7: 13, 8: 11, 9: 16}                                                                                # Duel's last blows -> their row in the table of what may follow what (8007D7F8, four bytes: blow, three rows)
LIBRARY = {'LoadImage': 0x80048EFC, 'StoreImage': 0x80048F5C, 'MoveImage': 0x80048FBC, 'ClearImage': 0x80048DD4, 'DrawOTag': 0x80049244, 'DrawPrim': 0x800491E8, 'PutDrawEnv': 0x800492B4, 'PutDispEnv': 0x80049480, 'ClearOTag': 0x80049074,
           'ClearOTagR': 0x8004913C, 'nothing': (0x8004D174, 0x800499AC, 0x80048C50, 0x800488D4, 0x80048A48, 0x80048BB8, 0x80048B58, 0x80048AA4, 0x80042844, 0x80042938, 0x800428D4, 0x800428A4, 0x80042874, 0x80042908, 0x80042968, 0x800471D4,
           0x8003F41C, 0x80042A54, 0x800472E4, 0x800472F4, 0x80038668, 0x80014834, 0x80012CC8, 0x80012D08, 0x80013A5C, 0x80014860, 0x80027448, 0x80013CA4, 0x800131A8)}
#: places of the program | HIGH: read in the battle program, and the battle runs with them
FIGHTERS, FIGHTER, WAITING, FAR = 0x800ED150, 0xD0, 0x800EE38C, 0x800ED14C


class Stage(Console):
    """A battle that has begun and waits; `order` gives an order, `step` runs to the next picture."""
    def __init__(self, g, battle=15, party=(0, 1, 2), say=None, ready=True, hardy=True):
        super().__init__(LIBRARY, say); self.g = g; self.battle, self.party = battle, tuple(party); m = self.m; H = m.hooks; self.frame = self.clock = 0; self.reading = None; self.live = False; self.menu = False
        self.reads, self.sounds, self.told, self.lives, self.threads, self.running, self.next = [], [], [], {}, {}, None, 0xFF000001; self.by = {s: n for n, (s, _l) in g.files.items()}; m.io = self._chips
        m.load(0x80010000, g.program()); m.write(0x8005F0F0, bytes(0x8008E958 - 0x8005F0F0)); m.r[28] = 0x8005EC24
        H[0x80038760] = self._read; H[0x800393C8] = self._poll; H[0x80042634] = self._vsync; H[0x8004D4F0] = self._register; H[0x8004D268] = self._over; H[0x80049A14] = self._area
        H[0x8001302C] = lambda m: self._sound('sound %d' % m.r[4]); H[0x8001307C] = lambda m: self._sound('sound of the show')
        self.listen({0x8001302C: 0, 0x8001307C: 0x2000, 0x8001313C: 0, 0x80014034: 'bank', 0x80014094: 'bank', 0x80014400: 'set', 0x80013A5C: 'bank', 0x80014348: 0, 0x80014368: 0, 0x800144E4: 0, 0x80013300: 0, 0x8001336C: 0})
        H[0x80026EC4] = self._opened; H[0x80026F14] = lambda m: self.threads.pop(m.r[4], None) and 0; H[0x80026FE0] = self._change
        for a in (0x80011E18, 0x80011BA8, 0x80011D0C, 0x80011B60, 0x80011D3C): m.call(a, limit=1 << 28)              # list of files, letters, pictures of windows
        m.write(0x80078E00, g.read('root/128')); m.write(0x800773C8, g.read('root/22')); m.write(0x800780B0, bytes((self.party + (255,) * 4)[:4]))      # the kernel, and a new game; who is shown
        for to, name in ((0x80077390, 0x8005F0E3), (0x8007739C, 0x8005F0D1), (0x800773A8, 0x8005EFF9)): m.write(to, bytes(m.bytes(name, 12)).split(b'\0')[0])      # Squall, Rinoa and Angelo are named by the player: the names the game proposes
        free = [r for r in range(8) if r not in self.party]; self.records = [who if who < 8 else free.pop(0) for who in self.party]; m.write(0x80077E6C, bytes((self.records + [255] * 4)[:4]))
        for who, r in zip(self.party, self.records):
            if who > 7: m.write(0x80077810 + 0x98 * r, bytes((who, who + 22)))                                              # Laguna, Kiros and Ward have no record: in a dream they wear another's, which says whom it plays (80037C30) and his weapon (rows 30 to 32)
            m.write(0x80077808 + 0x98 * r, struct.pack('<2H', 9999, 9999))                                                # HP, and what was won on top: a full 9,999
        for slot, r in enumerate(self.records): m.call(0x80022E08, r, slot); m.call(0x800231E0, r, slot)          # what a character is worth: ff8_junction.py
        m._put(0x80082C08, 2, battle); m._put(0x8005F158, 1, 3); m.call(0x80023D60, 0, limit=1 << 28); m._put(0x8005F146, 1, 0); self.threads.clear()      # the whirl before a battle is passed over
        m.write(0x80098000, bytes(0xA4000)); m.load(0x80098000, g.read('root/25')); H[0x800D0714] = self._flip; H[0x8009B690] = self._poll; self.live = True; self._begun = False
        self.begun = []
        if ready: self.begin(); self.nourish(hardy); self.begun, self.calls = self.calls, []

    # -- hooks ----------------------------------------------------------------------------------------------------------------------------------
    def _chips(self, address, size, value=None):
        if address == 0x1F801814: return 0x1C000000 | self.gpu.page & 0x7FF
        if 0x1F801C00 <= address < 0x1F802000 or 0x1F801040 <= address < 0x1F801130: return 0                       # sound, timers, controllers
        raise Refused('hardware at %08X' % address)

    def _register(self, m): g = self.gpu; return {2: g.window, 3: g.area[0] | g.area[1] << 10, 4: g.area[2] | g.area[3] << 10, 5: g.offset[0] & 0x7FF | (g.offset[1] & 0x7FF) << 11}[m.r[4]]

    def _area(self, m):
        """SetDrawArea: writes the two words that say where may be painted. The windows' own routines (main program) get a place nobody sees unless `menu` is set: the name of the order stands in the picture's own list."""
        a = m.r[4]; x, y, w, h = self._rect(m.r[5]); word = lambda kind, x, y: kind << 24 | min(max(x, 0), 1023) | min(max(y, 0), 511) << 10; m._put(a + 3, 1, 2)
        if m.r[31] < 0x80098000 and not self.menu: x, y, w, h = 1023, 511, 1, 1
        m._put(a + 4, 4, word(0xE3, x, y)); m._put(a + 8, 4, word(0xE4, x + w - 1, y + h - 1)); return a

    def _over(self, m):
        """The windows are painted over the picture that is on show, between two others; left out unless `menu` is set."""
        if m.r[5] & 0xFFFFFF: raise Refused('a list that goes on with %X' % m.r[5])
        if self.menu: self._DrawOTag(m)
        return 0

    def _sound(self, words): self.sounds.append((self.frame, words)); self.told.append(words); return 0

    def _fetch(self, kind, sector, n, to, then):
        name = self.by.get(sector, sector); self.reads.append((self.frame, name, n)); self.told.append('reads %s' % name); b = self.g.cd.read(sector, n); self.m.load(to, E.lzs(b) if kind == 7 else b)
        if then: self.inside(then)

    def _read(self, m):
        kind, sector, n, to = m.r[4:8]; then = m._get(m.r[29] + 16, 4)
        while self.reading: self._poll(m)
        self.reading = [kind & 255, sector, n, to, then, 0]; return 0

    def _poll(self, m):
        p = self.reading
        if p is None: return 0
        p[5] += 1
        if p[5] < 8: return p[0]
        self.reading = None; self._fetch(*p[:5]); return self.reading[0] if self.reading else 0

    def _blank(self):
        self.clock += 1
        if self.reading: self.reading[5] += 2
        if self.live: self.live = False; self.inside(0x8001167C); self.live = True                                  # what the program does at each blank

    def _vsync(self, m):
        n = m.r[4]; n -= (n >> 31) << 32
        for _ in range(max(1, n) if n >= 0 and n != 1 else 0): self._blank()
        return self.clock

    # threads: the program lets a second one paint the windows at each blank; it runs until it hands back
    def _opened(self, m): n = self.next; self.next += 1; r = [0] * 32; r[28] = m.r[28]; r[29] = m.r[5] & ~3; self.threads[n] = [r, 0, 0, m.r[4]]; return n

    def _change(self, m):
        if self.running is not None: raise Pause
        t = self.threads.get(m.r[4])
        if t is None: return 0
        keep = list(m.r), m.hi, m.lo; m.r[:] = t[0]; m.hi, m.lo = t[1:3]; self.running = m.r[4]
        try: m._run(t[3], 1 << 26); raise Refused('a thread came to its end')
        except Pause: t[:] = [list(m.r), m.hi, m.lo, m.pc]
        finally: m.r[:] = keep[0]; m.hi, m.lo = keep[1:]; self.running = None
        return 0

    def _flip(self, m):
        """800D0714: hands a finished picture to the blank and waits until it is on show."""
        m._put(0x800FB440, 4, m.r[4]); m._put(0x800FB438, 4, m.r[5]); m._put(0x800FB43C, 4, m.r[6]); n = 0
        while m._get(0x800FB438, 4):
            self._blank(); n += 1
            if n > 99: raise Refused('a picture is never shown')
        self.frame += 1; m.r[2] = 0; raise Pause

    def state(self): return super().state(), self.frame, self.clock, list(self.reading) if self.reading else None, self.live, self._begun, 0x8009AB98 in self.m.hooks, {k: [list(t[0]), *t[1:]] for k, t in self.threads.items()}, self.next

    def restore(self, s):
        super().restore(s[0]); self.m.hooks.pop(0x800AB9B4, None); [self.m.hooks.pop(a, None) for a in self.pressed]; self.pressed = []; self.frame, self.clock, self.reading, self.live, self._begun = s[1], s[2], list(s[3]) if s[3] else None, s[4], s[5]; self.m.hooks.pop(0x8009AB98, None); self.threads = {k: [list(t[0]), *t[1:]] for k, t in s[7].items()}; self.next = s[8]
        if s[6]: self.m.hooks[0x8009AB98] = lambda m: 0

    # -- running ----------------------------------------------------------------------------------------------------------------------------------
    def step(self):
        """To the next picture; False when the battle is over."""
        m = self.m
        try:
            if self._begun: m.go(1 << 40)
            else: self._begun = True; m.call(0x80099D30, limit=1 << 40)
        except Pause: return True
        return False

    def begin(self, limit=900):
        """Until the opening is over; from there on nobody acts by himself."""
        self.blind = True; self.m.hooks[0x8009AB98] = lambda m: 0                                                    # the bars stand still
        while self.frame < limit and self.step() and self.m._get(FAR, 4) != 4: pass
        for _ in range(30): self.step()

    def nourish(self, hardy=True):
        """HP that no show ends the battle."""
        for i in range(7):
            a = FIGHTERS + FIGHTER * i
            if i > 2 and self.m._get(a + 0x24, 4) and hardy: self.m.write(a + 0x20, struct.pack('<2I', 500000, 500000))

    def order(self, user, command, number, targets, fifth=0): self.m.write(WAITING + 0x18 * user, struct.pack('<H6B', sum(1 << t for t in targets), user, command, number, fifth, 0, 1))

    def press(self, limit, shots=3):
        """What the player's buttons and chance would do in a limit: the finishing blow of Renzokuken (800A2310 whether, 800A2EB8 which), the blows of Duel (800A2E04 the first row, 800EE437 the next; 255: the time is up), how often a shot is fired."""
        m = self.m; H = m.hooks; self.pressed = []; _who, command, _n, _f, table, row = LIMITS[limit]; left = [shots]
        def put(a, f): H[a] = f; self.pressed.append(a)
        if command == 5: put(0x800A2310, lambda m: int(table == 'finishers')); put(0x800A2EB8, lambda m: row)
        if command == 11:
            rows = m.at(0x8007D7F8); put(0x800A2E04, lambda m: 0 if row in DUEL else next(i for i in range(25) if m.b[rows + 4 * i] == row))
            put(0x800DEAA4, lambda m: m._put(0x800EE437, 1, DUEL.get(row, 255)) or 0); put(0x800DEA58, lambda m: m._put(0x800EE437, 1, 255) or 0)
        if command == 14:
            m.write(0x80077EBC, bytes((101 + row, 100)))                                                           # the ammunition, in the first place of the items
            def fire(m): left[0] -= 1; self.inside(0x800A64E4, int(left[0] < 0), 1 << self.aimed); return 0
            put(0x800E1880, fire); put(0x800E1850, fire)

    def stock(self, user, spell):
        """100 of a spell in the first place of the user's stock, as he carries it in a battle: 80078720 + 1D0h a character, list at 82h, five bytes each."""
        self.m.write(0x80078720 + 0x1D0 * user + 0x82, bytes((spell, 100)))

    def turn(self, user, entry, targets):
        """An opponent's turn with one attack of his list (his record, 34h): he gets a script of our own, "aim at n" or "at the whole party", "attack k", in the place of his (800AB9B4, the reader of the scripts)."""
        m = self.m; at = 0x801FFF40; m.write(at, (bytes((0x2B, targets[0])) if len(targets) == 1 else b'\x04\xCC') + bytes((0x0C, entry, 0)))
        def script(m):
            a = m.r[4], at, m.r[6], m.r[7]; f = m.hooks.pop(0x800AB9B4); self.inside(0x800AB9B4, *a); return 0
        m.hooks[0x800AB9B4] = script; a = FIGHTERS + FIGHTER * user + 0x84; m._put(a, 4, m._get(a, 4) | 0x200)

    def busy(self):
        m = self.m; return self.reading is not None or m._get(0x800ED148, 4) != 0 or any(m._get(WAITING + 0x18 * i + 7, 1) for i in range(3)) or any(m._get(0x800EE248 + i, 1) != 0xFF for i in range(3)) or 0x800AB9B4 in m.hooks

    def name(self, i): return self.g_names()[i]

    def g_names(self):
        if not hasattr(self, '_names'): self._names = {**{i: CHARACTERS[c] for i, c in enumerate(self.party)}, **{i: '%s (%d)' % (n, i) for i, n, _a in opponents(self.g, self.battle)}}
        return self._names

    def tell(self):
        """What has happened since the last call, in words: files, sounds, HP lost or won."""
        out, self.told = self.told, []; m = self.m
        for i in range(7):
            now = m._get(FIGHTERS + FIGHTER * i + 0x20, 4); old = self.lives.get(i, now); self.lives[i] = now
            if old != now: out.append('%s %s %d HP' % (self.g_names().get(i, 'figure %d' % i), 'loses' if now < old else 'wins', abs(now - old)))
        return out

    pressed, aimed = (), 3

    def show(self, user, command, number, targets, limit=3000, tail=12, fifth=0):
        """Gives the order and yields at each picture until all is quiet again."""
        self.aimed = targets[0]; (self.order(user, command, number, targets, fifth) if user < 3 else self.turn(user, number, targets)); began = self.frame; quiet = 0
        while self.frame - began < limit and self.step():
            yield self.frame - began
            quiet = 0 if self.busy() else quiet + 1
            if quiet > tail: return


CHARACTERS = ('Squall', 'Zell', 'Irvine', 'Quistis', 'Rinoa', 'Selphie', 'Seifer', 'Edea', 'Laguna', 'Kiros', 'Ward')


def opponents(g, battle):
    """[(figure, name, [(entry, name of the attack)])] of a battle, by the list of the first stage of their level."""
    t = T.Tables(g); out = []; table = {2: 'magic', 4: 'items', 8: 'enemy_attacks'}
    for i, q in enumerate(B.Battle(battle, g.read('battle/0')[128 * battle:128 * battle + 128]).monsters()):
        mon = M.monster(g, q['monster'])
        if mon is None: out.append((3 + i, 'monster %d' % q['monster'], [])); continue
        out.append((3 + i, mon.name, [(k, t.row(table[a[0]], a[2])['name'] or 'attack %d' % a[2]) for k, a in enumerate(mon.attacks[0]) if a[0] in table and a[2]]))
    return out


def names(g, kind, battle=15):
    """{number: name} of what can be ordered; of the opponents: the first one's attacks."""
    if kind == 'opponents': return dict(opponents(g, battle)[0][2])
    if kind == 'limits': t = T.Tables(g); return {i: t.row(table, row)['name'] for i, (_w, _c, _n, _f, table, row) in LIMITS.items()}
    _c, table, first, last = KINDS[kind]; t = T.Tables(g); return {i: t.row(table, i)['name'] for i in range(first, last + 1)}


def run(stage, kept, kind, number, user=0, targets=None, painted=None, limit=3000):
    """Yields (number of the picture, stage) of an order from the kept moment on; `painted(n)` says which pictures are wanted."""
    stage.restore(kept); stage.reads.clear(); stage.sounds.clear(); stage.calls.clear(); stage.told.clear(); stage.lives.clear()
    if kind == 'commands' and number == 29:                                                                         # Card: nearly always works on one who is almost beaten
        for t in targets if targets is not None else [3]:
            if t > 2: stage.m.write(FIGHTERS + FIGHTER * t + 0x20, struct.pack('<I', 1))
    stage.tell(); stage.blind = not (painted and painted(1)); command = KINDS[kind][0]; fifth = 0
    if kind == 'limits': stage.press(number); _who, command, number, fifth, _t, _r = LIMITS[number]
    elif command is None: command, number = number, 0
    if kind == 'magic': stage.stock(user, number); limit = min(limit, 300) if number == 50 else limit                     # Scan turns the one it looks at until the player presses a button
    if kind == 'GFs': number += 0x40                                                                                # the call itself (3) only starts the bar of the GF; FEh is the GF's turn
    for f in stage.show(user, command, number, targets if targets is not None else [3], limit, fifth=fifth):
        yield f, stage
        stage.blind = not (painted and painted(f + 1))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument; A('disc', nargs='+'); A('--order', nargs=2, metavar=('KIND', 'NUMBER')); A('--battle', type=int, default=15); A('--party', default='0,1,2')
    A('--user', type=int, default=0); A('--at', default='3', help='0 to 2 the party, 3 to 6 the opponents; several with commas'); A('--every', type=int, default=2); A('--limit', type=int, default=3000); A('--out'); A('--sweep', choices=list(KINDS)); A('--mortal', action='store_true', help='leave everybody the HP that he has')
    A('--windows', action='store_true', help='with names, HP and numbers of damage'); A('--wav', help='with --order: a file for its sounds (outside Git)'); A('--music', action='store_true', help='with --wav: the battle\'s song under them'); A('--serve', action='store_true', help='show orders for another program: see psx_console.serve'); A('--painters', type=int, help='with --serve: how many processes paint'); A('--shelf', help='with --serve: a folder that keeps the moments when battles have begun'); A('--check', action='store_true'); a = ap.parse_args(); g = E.Disc(a.disc[0])
    if a.serve: serve(lambda battle, party, hardy, **k: Stage(g, battle, party, hardy=hardy, **k), run, painters=a.painters, shelf=a.shelf and Shelf(a.shelf, [[os.path.abspath(d), os.path.getsize(d), os.path.getmtime(d)] for d in a.disc]), voice=['ff8', *a.disc]); return
    party = [int(x) for x in a.party.split(',')]; s = Stage(g, a.battle, party, hardy=not a.mortal); k = s.state(); s.menu = a.windows; at = [int(x) for x in a.at.split(',')]
    if a.order:
        if a.out: os.makedirs(a.out, exist_ok=True)
        f = 0
        first = 0
        for f, _s in run(s, k, a.order[0], int(a.order[1], 0), a.user, at, (lambda f: f % a.every == 0) if a.out else None, a.limit):
            first = first or s.clock
            for w in s.tell(): print('%4d  %s' % (f, w))
            if a.out and f % a.every == 0: png(os.path.join(a.out, '%04d.png' % f), *s.rows())
        print('%d pictures' % f)
        if a.wav: save(a.wav, ['ff8', *a.disc], s, first, a.music)
    for n, name in names(g, a.sweep, a.battle).items() if a.sweep else ():
        t = time.time(); f = 0
        try:
            if a.sweep == 'limits' and LIMITS[n][0] != s.party[0]: s = Stage(g, a.battle, [LIMITS[n][0]] + [x for x in party if x != LIMITS[n][0]][:2], hardy=not a.mortal); k = s.state()
            for f, _s in run(s, k, a.sweep, n, a.user, at, None, a.limit): pass
            what = ' '.join(str(q) for _f, q, _s in s.reads) + ' ' + ', '.join(w for w in s.tell() if ' HP' in w)
        except Exception as e: what = 'STOPPED at %d: %s: %s' % (f, type(e).__name__, e)
        print('%3d %-16s %4d pictures %5.1f s  %s' % (n, name, f, time.time() - t, what), flush=True)
    if a.check: sys.exit(0 if check(g, s, k) else 1)


def check(g, s, k):
    """A few orders, each of which must end, read a show and take HP from the one it is aimed at."""
    ok = True
    for kind, n, user, at in (('magic', 1, 0, 3), ('attack', 1, 0, 3), ('opponents', 1, 3, 1)):
        s.restore(k); hp = lambda: s.m._get(FIGHTERS + FIGHTER * at + 0x20, 4); before = hp(); f = 0
        for f, _s in run(s, k, kind, n, user, [at]): pass
        read = [q for _f, q, _s in s.reads]; good = 20 < f < 2999 and hp() < before and (bool(read) or kind != 'magic'); ok &= good
        print('%s %s %d: %d pictures, read %s, HP lost %d' % ('ok  ' if good else 'BAD ', kind, n, f, ' '.join(str(q) for q in read), before - hp()))
    return ok


if __name__ == '__main__': main()
