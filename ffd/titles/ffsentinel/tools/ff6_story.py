#!/usr/bin/env python3
"""Final Fantasy VI: runs its event scripts on a copy of the saved work RAM, and the story as named checkpoints for tools/story.py (SNES, PlayStation, Advance).

  python3 -B tools/ff6_story.py ROM --new                       # the marks a new game begins with
  python3 -B tools/ff6_story.py ROM --check                     # check the steps of the named points
  python3 -B tools/ff6_story.py ROM --step "19:38,38" ...       # what steps change, one after the other from a new game
  python3 -B tools/ff6_story.py ROM --hold OBB                  # every checkpoint beside the developers' saved game it names (215 lie in the Android archive)

A step is what the player does: `MAP:X,Y` walks onto a square, `MAP:pN` speaks to person N of the map, `MAP:cN` to character N whom a script has put there, `timer:N` waits until clock N has run out, `MAP:enters` walks into it; `[1,0]` behind it the ways taken at the decisions of the script (choices of a question, lots, which way one looks), the first
one where none is given. `*opening` is the script of a new game; `party:0,4/1` puts together who goes where (numbers of the characters, a stroke between two parties), as the player does in the menu for it; `+2FB` is a flag that the battle program sets
(Gau comes back after a battle on the Veldt, C2/1EAB). The same steps lead through every edition; the addresses of the scripts differ. A battle is won. Read-only.
"""
import argparse, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
from story import Story, bits

RAM = 0x1600; FLAGS, FOUGHT, PARTIES, NUMBERS, ACTIVE, CASE = 0x1E80 - RAM, 0x1DC9 - RAM, 0x1850 - RAM, 0x1FC2 - RAM, 0x1A6D - RAM, 0x1EB4 - RAM
PEOPLE = 0x300                                                # the flags from here on say who stands on the maps (1EE0); a new game has 128 bytes of them from C0/E0A0 (C0/522A)
NEW = 0x2FE                                                   # set by the first menu for a new game (CA/0003 goes on by it)
VISIT = 0x1F0                                                 # sixteen flags for as long as one is on a map: cleared when a map is loaded (C0/BFB2)
MOMENT = {*range(0x1A0, 0x1D0), *range(VISIT, 0x200), 0x125, 0x126, 0x2BC, 0x2BD, 0x2FF}      # flags of the moment: the answer of the party (1A0 on), the way one looks and the buttons (1B0 on), those of a visit, a number one routine keeps for itself (CA/C65C), what a scene plays with
LOTS = {*range(0x1B0, 0x1B8), 0x1BE, 0x22F, 0x23F}            # flags the program sets anew at every step (C0/4A22 and others): a decision of the player, off unless the step says 1


class Stop(Exception):
    """A script that does not come to an end by itself."""


def clocks(made): return {q for q in made if isinstance(q, tuple) and isinstance(q[0], str)}      # what goes along to another map


class Machine:
    LIMIT = 4000
    def __init__(self, script): self.s = script; self.b = script.rom.b; self._kept = {}; self.asked = set()     # (flag, value) that would have turned a condition the other way

    def flag(self, d, n): return d[FLAGS + (n >> 3)] >> (n & 7) & 1

    def put(self, d, n, on):
        a = FLAGS + (n >> 3); d[a] = d[a] | 1 << (n & 7) if on else d[a] & ~(1 << (n & 7))

    def command(self, p, mode):
        k = self._kept.get((p, mode))
        if k is None: n = self.s.length(p, mode); k = self._kept[p, mode] = n, self.b[p:p + n]
        return k

    def go(self, d, entry, mode='field', ways=(), here=None, talk=False):
        """(work RAM afterwards, the map it ends on, the number of ways at each decision, what it has put on that map: numbers of people, (character, script) for one of the party who can be spoken to, ('timer 0', script) for a clock that runs, None for one that was stopped). ``ways``: which one is taken; 0 where none is left. ``talk``: stops at the first dialogue and returns its address (or None)."""
        d = bytearray(d); s, b = self.s, self.b; ways = list(ways); met = []; lots = {}; back = []; rounds = []; made = set(); p = entry; s.choices = 2; count = 0
        at = lambda raw, k: 0xA0000 + int.from_bytes(raw[k:k + 3], 'little'); word = lambda raw, k: raw[k] | raw[k + 1] << 8
        def pick(n): k = ways[len(met)] if len(met) < len(ways) else 0; met.append(n); return min(k, n - 1)
        def holds(v):
            n = v & 0x7FFF
            if n in LOTS and n not in lots: lots[n] = pick(2)
            x = lots[n] if n in LOTS else self.flag(d, n); self.asked.add((n, 1 - x)); return x == v >> 15
        def put(n, on):
            self.put(d, n, on)
            if n in LOTS: lots[n] = on
        def asked(raw, k): return [holds(word(raw, 1 + 2 * i)) for i in range(k)]
        while True:
            count += 1
            if count > self.LIMIT: raise Stop('the script at %06X does not end' % entry)
            n, raw = self.command(p, mode); c = raw[0]; p += n
            if mode == 'field':
                if c < 0x35:
                    for _k, x in s.object_steps(raw):
                        if 0xE1 <= x[0] <= 0xE6: put((x[0] - 0xE1) % 3 * 256 + x[1], x[0] < 0xE4)
                elif c == 0xFF or c in (0xAB, 0x4F): break                                                       # stands still; the menu of the saved games; back to the title
                elif c == 0xFE:
                    if not back: break
                    p, again, begin = back.pop()
                    if again > 1: back.append((p, again - 1, begin)); p = begin
                elif c == 0xB2: back.append((p, 1, None)); p = at(raw, 1)
                elif c == 0xB3: back.append((p, raw[1], at(raw, 2))); p = at(raw, 2)
                elif c == 0xB0: rounds.append([p, raw[1]])
                elif c == 0xB1 and rounds:
                    rounds[-1][1] -= 1
                    if rounds[-1][1] > 0: p = rounds[-1][0]
                    else: rounds.pop()
                elif c == 0xBC and rounds: rounds.pop()
                elif c == 0xBD: p = at(raw, 1) if pick(2) else p                                                   # by lot
                elif c == 0xB7: p = p if d[FOUGHT + (raw[1] >> 3)] >> (raw[1] & 7) & 1 else at(raw, 2)             # by a mark of the battles
                elif c in (0xB8, 0xB9): a, v = FOUGHT + (raw[1] >> 3), 1 << (raw[1] & 7); d[a] = d[a] | v if c == 0xB8 else d[a] & ~v
                elif c == 0xB6: p = at(raw, 1 + 3 * pick((len(raw) - 1) // 3))                                     # the answer to a question
                elif c == 0xBE:
                    hit = [v for v in (int.from_bytes(raw[k:k + 3], 'little') for k in range(2, len(raw), 3)) if self.flag(d, 0x1A0 + (v >> 20))]
                    if hit: back.append((p, 1, None)); p = 0xA0000 + (hit[0] & s.CASES & 0xFFFFF)
                elif 0xC0 <= c < 0xD0: T = asked(raw, (c & 7) + 1); p = at(raw, len(raw) - 3) if (any(T) if c < 0xC8 else all(T)) else p
                elif 0xD0 <= c <= 0xDD: put((c - 0xD0 >> 1) * 256 + raw[1], not c & 1)
                elif 0xDE <= c <= 0xE4: v = self.party(d, c); d[CASE], d[CASE + 1] = v & 255, v >> 8
                elif 0xE8 <= c <= 0xEB:
                    a = NUMBERS + 2 * raw[1]; v, w = word(d, a), word(raw, 2)
                    if c == 0xEB: d[CASE], d[CASE + 1] = 1 if v == w else 2 if v > w else 4, 0
                    else: v = (w if c == 0xE8 else v + w if c == 0xE9 else v - w) & 0xFFFF; d[a], d[a + 1] = v & 255, v >> 8
                elif c in (0x6A, 0x6B): w = word(raw, 1) & 0x1FF; here = w if w < 0x1FE else here; mode = s.world(raw, p); made = clocks(made); self.enter(d)
                elif c in (0x3D, 0x3E) and 0x10 <= raw[1] < 0x30: (made.add if c == 0x3D else made.discard)(raw[1] - 0x10)
                elif c in (0x48, 0x4B):
                    if talk: return p - n
                    s.choices = s.count(raw) or s.choices
                elif c == 0xA0: k = 'timer %d' % (raw[5] >> 2 & 3); made = {q for q in made if q != k and not (isinstance(q, tuple) and q[0] == k)} | {(k, 0xA0000 + (int.from_bytes(raw[3:6], 'little') & 0x3FFFF))}
                elif c == 0xA1: k = 'timer %d' % raw[1]; made = {q for q in made if not (isinstance(q, tuple) and q[0] == k)} | {(k, None)}
                elif c == 0x7A and raw[1] < 16: made = {q for q in made if not (isinstance(q, tuple) and q[0] == raw[1])} | {(raw[1], at(raw, 2))}
                elif c == 0x46: d[ACTIVE] = raw[1]; self.members(d)
                elif c == 0x3F and raw[1] < 16:
                    d[PARTIES + raw[1]] = d[PARTIES + raw[1]] & 0xE0 | raw[2]
                    self.members(d)
            else:
                if c == 0xFF: break
                if 0x80 <= c < 0xC0 and (mode == 'vehicle' or c >= 0xAC): T = asked(raw, (c & 7) + 1); p = at(raw, len(raw) - 3) if (any(T) if c < 0xB8 else all(T)) else p
                elif c in (0xC8, 0xC9): put(word(raw, 1), c == 0xC8)
                elif c in (0xD2, 0xD3): w = word(raw, 1) & 0x1FF; here = w if w < 0x1FE else here; mode = s.world(raw, p); self.enter(d)
        return None if talk else (d, here, met, made)

    @staticmethod
    def enter(d): d[FLAGS + (VISIT >> 3)] = d[FLAGS + (VISIT >> 3) + 1] = 0

    def members(self, d):
        """Refresh the party test after a change of party, before the next branch."""
        for i in range(16):
            self.put(d, 0x1A0 + i, bool(d[ACTIVE]) and (d[PARTIES + i] & 7) == d[ACTIVE])

    def party(self, d, c):
        """The answer of DE to E4, a bit for each of the sixteen: in the party in use; ever met (1EDC); available for one (1EDE); in it and in front; in any party; its leader."""
        if c in (0xE0, 0xE1): a = FLAGS + (0x5C if c == 0xE0 else 0x5E); return d[a] | d[a + 1] << 8
        P = d[PARTIES:PARTIES + 16]; now = d[ACTIVE]; test = {0xDE: lambda v: v & 7 == now, 0xE2: lambda v: v & 7 == now and not v & 0x18, 0xE3: lambda v: v & 7}.get(c, lambda v: v & 0x40)
        return 1 << now if c == 0xE4 else sum(1 << i for i, v in enumerate(P) if test(v))


class FF6(Story):
    """768 flags of the story and 1,024 of the people, one row of bits (1E80), with what else the scripts ask for: who is in which party (1850), numbers (1FC2), marks of the battles (1DC9). ``game``: a `ff6_script.Script` or the Advance's."""
    GAME = 'ff6'; SPLIT = re.compile(r'(\d+):(p\d+|c\d+|enters|\d+,\d+)(?:\[([\d,]*)\])?$')

    def __init__(self, game): super().__init__(game); self.machine = Machine(game)

    def marks(self, d, here=None, made=()):
        """``here``: the map one stands on; ``made``: whom a script has put there, whatever the flags say."""
        on = bits(d[FLAGS:], 0, 0x700); return {'ram': bytes(d), 'flags': {n for n in on if n < PEOPLE} - MOMENT, 'people': {n for n in on if n >= PEOPLE}, 'here': here, 'made': tuple(sorted(made, key=str))}

    def new(self):
        r = self.game.rom; d = bytearray(0xA00); at = r.at(0xE0A0); d[FLAGS + PEOPLE // 8:FLAGS + PEOPLE // 8 + 128] = r.b[at:at + 128]; self.machine.put(d, NEW, 1); return self.marks(d)

    def entry(self, step):
        """(map, kind, number, address, mode, flag of the person or None, ways) of a step."""
        if step == '*opening': return None, 'called', 0, 0xA0000 + int.from_bytes(self.game.rom.b[0xA0004:0xA0007], 'little'), 'field', None, ()      # CA/0003: calls the script of a new game
        if step[:6] == 'party:' or step[0] == '+': return None, 'menu' if step[0] == 'p' else 'battle', 0, None, '', None, ()
        if step[:6] == 'timer:': return None, 'timer', 'timer ' + step[6:], None, 'field', None, ()
        g = self.SPLIT.match(step)
        if not g: raise ValueError('no step: ' + step)
        m, what, ways = int(g[1]), g[2], tuple(map(int, g[3].split(','))) if g[3] else (); s = self.game
        if what == 'enters': return m, 'entrance', 0, s.start_event(m), 'field', None, ways
        if what[0] == 'c': return m, 'character', int(what[1:]), None, 'field', None, ways
        if what[0] == 'p': n = s.npcs(m)[int(what[1:])]; return m, 'person', int(what[1:]), n['event'], 'field', PEOPLE + n['flag'], ways
        t = next(t for t in s.triggers(m) if '%d,%d' % (t['x'], t['y']) == what); return m, 'square', what, t['event'], 'field' if m > 2 else 'foot', None, ways

    def places(self, step):
        try: return [self.entry(step)]
        except (ValueError, IndexError, StopIteration): return []

    def stopped(self, s, place):
        m, kind, n = place[:3]; s = self.walks(s, m) if kind == 'person' and m != s['here'] else s; here = s['made'] if m == s['here'] else ()
        if kind == 'timer': return '' if any(q[1] for q in s['made'] if isinstance(q, tuple) and q[0] == n) else n + ' does not run'
        if kind == 'character': return '' if any(isinstance(q, tuple) and q[0] == n for q in here) else 'character %d is not there' % n
        return 'person %d is not there' % n if kind == 'person' and place[5] not in s['people'] and n not in here else ''

    def enters(self, d, m, made=(), walked=False):
        """The marks once map m is loaded and its first script has run. ``walked``: through a door, else a script has loaded it; ``made``: what is there already."""
        d = bytearray(d)
        if walked: self.machine.enter(d)
        if m < self.game.maps:
            try: d, _here, _met, more = self.machine.go(d, self.game.start_event(m), here=m); made = self.later(made, more)
            except Stop: pass
        return self.marks(d, m, made)

    @staticmethod
    def later(was, now): new = {q[0] for q in now if isinstance(q, tuple)}; return {q for q in was if not (isinstance(q, tuple) and q[0] in new)} | set(now)

    def walks(self, s, m): return self.enters(s['ram'], m, clocks(s['made']), True)

    def run(self, s, step):
        """The marks after a step: one walks to its map if one is not there, the script runs, and so does the first script of the map it leads to."""
        m, kind, _n, at, mode, _flag, ways = self.entry(step)
        if kind == 'entrance': return self.walks(s, m)
        if kind in ('menu', 'battle'):
            d = bytearray(s['ram'])
            if kind == 'battle': self.machine.put(d, int(step[1:], 16), 1)
            else:
                for i in range(16): d[PARTIES + i] &= 0xF8
                for k, row in enumerate(step[6:].split('/')):
                    for i in row.split(','): d[PARTIES + int(i)] |= k + 1
                self.machine.members(d)
            return {**self.marks(d), 'here': s['here'], 'made': s['made']}
        if m is not None and m != s['here']: s = self.walks(s, m)
        if at is None: at = next((q[1] for q in s['made'] if isinstance(q, tuple) and q[0] == _n), None)
        if at is None: return s
        m = s['here'] if m is None else m; d, here, _met, made = self.machine.go(s['ram'], at, mode, ways, m)
        return self.enters(d, here, self.later(clocks(s['made']), made)) if here is not None and here != m else self.marks(d, m, self.later(s['made'], made))

    def check(self):
        out = super().check(); free = set(self.book.get('called', ()))
        for r, step, s in self.walk():
            if step not in free and step[:6] != 'party:' and self.places(step):
                after = self.run(s, step)
                if all(after[k] == s[k] for k in ('ram', 'made')): out.append((r['key'], step, 'changes nothing'))
        return out

    def row(self, s, event):
        """The first dialogue a script comes to with these marks (its address), None when it says nothing."""
        if event is None: return None
        try: return self.machine.go(s['ram'], event, talk=True)
        except (Stop, ValueError, IndexError): return None

    def stands(self, s, m): return [PEOPLE + n['flag'] in s['people'] for n in self.game.npcs(m)]

    def steps_of(self, m):
        """Every step a map has."""
        return ['%d:%d,%d' % (m, t['x'], t['y']) for t in self.game.triggers(m)] + ['%d:p%d' % (m, i) for i, n in enumerate(self.game.npcs(m)) if n['event'] is not None] + ['%d:enters' % m]

    def left(self):
        """Steps whose script can change marks and is begun by none of the list."""
        done = {self.entry(x)[3] for r in self.rows for x in r['run']}; out = []
        for m in range(self.game.maps):
            for x in self.steps_of(m):
                at, mode = self.entry(x)[3:5]
                if at not in done and self.writes(at, mode) - MOMENT: done.add(at); out.append(x)
        return out

    def writes(self, at, mode='field'):
        """The flags a script can change, whichever way it goes."""
        out = set(); s = self.game
        for p, (n, how) in s.walk([(at, mode)])[0].items():
            raw = s.rom.b[p:p + n]; c = raw[0]
            if how != 'field': out |= {raw[1] | raw[2] << 8} if c in (0xC8, 0xC9) else set()
            elif c < 0x35: out |= {(x[0] - 0xE1) % 3 * 256 + x[1] for _k, x in s.object_steps(raw) if 0xE1 <= x[0] <= 0xE6}
            elif 0xD0 <= c <= 0xDD: out.add((c - 0xD0 >> 1) * 256 + raw[1])
        return out

    @property
    def aboard(self):
        """The marks that say who sits in the airship: set anew by the first scripts of maps 7 and 11 whenever one comes in, so a saved game holds them as they were the last time."""
        return {n for m in (7, 11) for n in self.writes(self.game.start_event(m)) if n >= PEOPLE}

    def held(self, obb):
        """[(checkpoint, number of the saved game, marks only here, marks only there)] for the checkpoints that name one of the developers' saves."""
        import ff6_android, ff6_save; found = {i: self.marks(self.ram(q)) for i, q in ff6_save.states(ff6_android.Obb(obb))}; aboard = self.aboard; both = lambda s: (s['flags'] | s['people']) - aboard
        return [(r['key'], r['save'], both(self.state(r['key'])) - both(found[r['save']]), both(found[r['save']]) - both(self.state(r['key']))) for r in self.rows if r.get('save') in found]

    def saves(self, b):
        import ff6_save
        return [(q.title + ', ' + q.fields['time'], {**self.marks(self.ram(q)), 'here': q.fields['map'], 'map': q.fields['map']}) for q in ff6_save.read(b)[1] if q.sound]

    @staticmethod
    def ram(q): d = bytearray(q.d); d[ACTIVE] = q.fields['party_in_use']; return d              # the Advance and Android keep the number of the party in use elsewhere (1CF5)


def open_script(path):
    """The script reader for a cartridge of any edition; a disc of the PlayStation goes through ff6_psx."""
    with open(path, 'rb') as f: head = f.read(0xC0)
    if head[0xAC:0xB0] == b'BZ6E' or path.lower().endswith('.gba'): import ff6_gba; return ff6_gba.AdvanceScript(ff6_gba.Advance(path))
    import ff6_script, ff6_snes_media; return ff6_script.Script(ff6_snes_media.Media(path))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument
    A('rom'); A('--new', action='store_true'); A('--step', nargs='+'); A('--hold', metavar='OBB'); A('--check', action='store_true'); a = ap.parse_args(); t = FF6(open_script(a.rom)); s = t.new(); words = lambda q: ' '.join('%03X' % n for n in sorted(q)) or '-'
    if a.check:
        bad = t.check()
        print('%d checkpoints, %d steps, %d failures' % (len(t.rows), sum(len(r['run']) for r in t.rows), len(bad)))
        for row in bad: print('%s: %s: %s' % row)
        if bad: return 1
    if a.new: print('flags %s; people %s' % (words(s['flags']), words(s['people'])))
    for step in ['*opening'] + a.step if a.step else ():
        was = s; s = t.run(s, step); on = (s['flags'] | s['people']) - (was['flags'] | was['people']); off = (was['flags'] | was['people']) - (s['flags'] | s['people']); print('%s: on %s; off %s' % (step, words(on), words(off)))
    if a.hold:
        for key, no, more, less in t.held(a.hold): print('%-14s save %d: %s' % (key, no, 'the same' if not more and not less else 'more here %s; more there %s' % (words(more), words(less))))


if __name__ == '__main__': sys.exit(main())
