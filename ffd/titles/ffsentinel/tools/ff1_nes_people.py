#!/usr/bin/env python3
"""Final Fantasy, Famicom and NES: what each of the 208 kinds of person says and does, read out of their routines and run beside the program itself.

  python3 -B tools/ff1_nes_people.py ROM.nes --check             # every kind in many states, compared with the cartridge's own routine on the bench
  python3 -B tools/ff1_nes_people.py ROM.nes --kind 07           # one kind in words; "all" for every kind
  python3 -B tools/ff1_nes_people.py JAPAN.nes --english USA.nes --kind all

A kind has a routine (the list at 0E:90D3, 42 different ones) and four bytes (0E:95D5): usually the lines 1 to 3 at places 1 to 3 and a number of its own
at place 0. The routines are short and were read by hand into RULES below; the bench shows that nothing was missed. Evidence: docs/games/ff1-nes.md."""
import argparse, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_nes

COUNT, LIST, ROWS = 208, 0x390D3, 0x395D5
#: what is meant: P12 person 12 is there, M04 person 4's own mark (bit 1 of its byte), H21 the byte 6021 is not 0; P=, M=, H= take the number from place 0 of the row (H= a thing: 6020 + the number); ! turns it round.
#: effects: +21 one more in 6021, -21 one less, 0C=0 the byte becomes 0; leave, come, mark with a person; battle; way; weapon 27 into a free place; classes; jingle.
#: a rule: conditions, the place of the line in the row (or a fixed line), effects. The first rule whose conditions hold is taken.
ALL = 'H32 H33 H34 H35'
RULES = {
    0x9297: [('!P12', 1, ''), ('H08', 3, ''), ('', 2, '+08 jingle')], 0x92B1: [('', 1, 'leave02 battle7F')], 0x92BE: [('', 1, 'leave03 come12 way3F')],
    0x92D0: [('!M04', 1, 'mark04 battle7E'), ('!H00', 2, '+00 come3F come40 come41 jingle'), ('', 3, '')], 0x9301: [('M06', 3, ''), ('!H24', 1, ''), ('', 2, '-24 mark06 jingle')],
    0x931E: [('!M06', 3, ''), ('H25', 2, ''), ('', 1, '+25 jingle')], 0x9338: [('!H22', 1, ''), ('', 2, '+23 leave07 battle7D jingle')], 0x9352: [('!H26', 1, ''), ('', 2, '-26 0C=0 leave08 jingle')],
    0x936C: [('M09', 3, ''), ('!H27', 1, ''), ('!room', 'line 3A', ''), ('', 2, 'weapon27 mark09 -27 jingle')], 0x9398: [('H24', 3, ''), ('H23', 2, '+24 -23 jingle'), ('M06', 3, ''), ('', 1, '')],
    0x93BA: [('M0B', 3, ''), ('!H28', 1, ''), ('', 2, '-28 mark0B jingle')], 0x93D7: [('', 1, 'leave0C battle7C')], 0x93E4: [('H2A', 2, ''), ('P0C', 2, ''), ('', 1, '+2A jingle')],
    0x93FB: [('M0E', 3, ''), ('!H2D', 1, ''), ('', 2, '-2D mark0E classes jingle')], 0x941B: [('P=', 2, ''), ('', 1, '')], 0x9428: [('!H30', 1, ''), ('', 2, 'leave10')],
    0x9438: [('H2E', 2, ''), ('', 1, '+2E jingle')], 0x9448: [('H21', 2, ''), ('', 1, '+21 jingle')], 0x9458: [('H30', 2, ''), ('', 1, '+30 jingle')], 0x9468: [('!H29', 1, ''), ('', 2, '-29 leave14 jingle')],
    0x947D: [('H12', 2, ''), ('!H35', 2, ''), ('', 1, '+12 jingle')], 0x9492: [('', 1, '')], 0x9495: [('', 1, 'leave= come3')], 0x94A2: [('', 1, 'leave=')], 0x94AA: [('', 1, 'leave= battle3')],
    0x94B8: [('H=', 1, ''), ('', 2, '')], 0x94C5: [('P12', 2, ''), ('H21', 2, ''), ('', 1, '')], 0x94D7: [('H08', 1, ''), ('', 2, '')], 0x94E2: [('M=', 2, ''), ('', 1, '')], 0x94F0: [('!P12', 2, ''), ('H08', 2, ''), ('', 1, '')],
    0x9502: [(ALL, 1, 'leaveCA jingle'), ('', 2, '')], 0x951F: [(ALL, 1, ''), ('', 2, '')], 0x9533: [('H12', 1, ''), ('', 2, '')], 0x953E: [('!H0C', 1, ''), ('', 2, '')], 0x9549: [('H25 !H26', 1, ''), ('', 2, '')],
    0x9559: [('P0C', 2, ''), ('H35', 2, ''), ('', 1, '')], 0x956B: [('!H04', 1, ''), ('', 2, '')], 0x9576: [('H35 !H32', 1, ''), ('', 2, '')], 0x9586: [('H2E', 2, ''), ('', 1, '+2E')],
    0x9594: [('!M0B', 3, ''), ('H2C', 2, ''), ('', 1, '+2C jingle')], 0x9296: [('', None, '')], 0x94B7: [('', None, '')]}
#: bytes of 6000 to 603F by what they are; 21 to 31 are the things of the story 01 to 11
BYTES = {0x00: 'the ship', 0x04: 'the airship', 0x08: 'the bridge', 0x0C: 'the canal, not dug yet', 0x12: 'the canoe', 0x32: 'the light of the fire crystal', 0x33: 'the light of the water crystal', 0x34: 'the light of the wind crystal', 0x35: 'the light of the earth crystal'}


class People:
    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def routine(self, k): return self.b[LIST + 2 * k] | self.b[LIST + 2 * k + 1] << 8

    def row(self, k): return self.b[ROWS + 4 * k:ROWS + 4 * k + 4]

    def rules(self, k):
        """[(conditions, line, effects)] of kind ``k``, with the numbers of its row put in: conditions (what, number, wanted), effects (what, number)."""
        row = self.row(k); out = []
        for conds, line, effects in RULES[self.routine(k)]:
            C = []
            for c in conds.split():
                want = c[0] != '!'; c = c.lstrip('!'); C.append(('room', 0, want) if c == 'room' else (c[0], (row[0] + 0x20 if c[0] == 'H' else row[0]) if c[1] == '=' else int(c[1:], 16), want))
            E = []
            for e in effects.split():
                if e == '0C=0': E.append(('zero', 0x0C))
                elif e[0] in '+-': E.append((e[0], int(e[1:], 16)))
                elif e in ('jingle', 'classes'): E.append((e, 0))
                else: what = e.rstrip('=0123456789ABCDEF'); n = e[len(what):]; E.append((what, row[0] if n == '=' else row[3] if n == '3' else int(n, 16)))
            if self.routine(k) == 0x9502 and self.rom.latin and E: E.append(('jingle', 0))        # the American version counts 7D up twice here: the jingle of a chest
            out.append((C, int(line[5:], 16) if isinstance(line, str) else row[line] if line else None, E))
        return out

    # ---- in words
    def byte(self, n): return BYTES.get(n) or self.rom.name(n - 0x20)

    def condition(self, c):
        what, n, want = c
        if what == 'room': return 'a member has %s free place for a weapon' % ('a' if want else 'no')
        if what == 'P': return 'person %02X is %s' % (n, 'there' if want else 'away')
        if what == 'M': return "person %02X's own matter is %s" % (n, 'done' if want else 'not done')
        return '%s %s' % ('the party has' if want else 'the party does not have', self.byte(n))

    def effect(self, e):
        what, n = e
        return {'+': lambda: 'the party gets %s' % self.byte(n), '-': lambda: '%s is taken' % self.byte(n), 'zero': lambda: 'the canal is dug', 'leave': lambda: 'person %02X leaves' % n, 'come': lambda: 'person %02X comes' % n,
                'mark': lambda: "person %02X's own matter is done" % n, 'battle': lambda: 'a battle with formation %d' % (n & 0x7F), 'way': lambda: 'through way %d into another map' % n, 'weapon': lambda: 'a member gets the weapon %s' % self.rom.name(0x1B + n),
                'classes': lambda: 'every member changes its class for the higher one (the number of the class + 6)', 'jingle': lambda: 'jingle'}[what]()

    def words(self, k):
        out = []; R = self.rules(k)
        for conds, line, effects in R:
            pad = '' if len(R) == 1 else '  '
            if len(R) > 1: out.append(('if ' + ' and '.join(self.condition(c) for c in conds) if conds else 'else') + ':')
            out += [pad + self.effect(e) for e in effects] + [pad + ('says line %d %s' % (line, self.rom.said('lines', line)) if line is not None else 'returns without a line of its own')]
        return out


class Model:
    """The rules done on a copy of the memory."""

    def __init__(self, rom): self.p = People(rom)

    @staticmethod
    def holds(mem, c):
        what, n, want = c
        if what == 'room': return want == any(not mem[0x6100 + 0x40 * m + 0x18 + i] for m in range(4) for i in range(4))
        return want == bool(mem[0x6000 + n] if what == 'H' else mem[0x6200 + n] >> (what == 'M') & 1)

    def speak(self, kind, mem, x):
        """Person ``kind``, who stands at place ``x`` (a multiple of 16) of the fifteen at 6F00. Gives the line."""
        for conds, line, effects in self.p.rules(kind):
            if all(self.holds(mem, c) for c in conds): break
        for what, n in effects:
            if what == '+': mem[0x6000 + n] = mem[0x6000 + n] + 1 & 0xFF
            elif what == '-': mem[0x6000 + n] = mem[0x6000 + n] - 1 & 0xFF
            elif what == 'zero': mem[0x6000 + n] = 0
            elif what == 'leave': mem[0x6200 + n] &= 0xFE; mem[0x6F00 + x] = 0
            elif what == 'come':
                mem[0x6200 + n] |= 1; at = next((i for i in range(0, 0xF0, 16) if mem[0x6F0A + i] == n), None)
                if at is not None: mem[0x6F00 + at] = n
            elif what == 'mark': mem[0x6200 + n] |= 2
            elif what == 'battle': mem[0x6A] = n; mem[0x44] = 0x20
            elif what == 'way': mem[0x45] = n; mem[0x44] = 0x80
            elif what == 'weapon': at = next(0x6100 + 0x40 * m + 0x18 + i for m in range(4) for i in range(4) if not mem[0x6100 + 0x40 * m + 0x18 + i]); mem[at] = n
            elif what == 'classes':
                for m in range(4): mem[0x6100 + 0x40 * m] = mem[0x6100 + 0x40 * m] + 6 & 0xFF
                mem[0x56] = mem[0x56] + 1 & 0xFF
            elif what == 'jingle': mem[0x7D] = mem[0x7D] + 1 & 0xFF
        return line


class Oracle:
    KEPT = ((0x6000, 0x6400), (0x6F00, 0x6FF0)); SINGLE = (0x44, 0x45, 0x56, 0x6A, 0x7D)

    def __init__(self, rom):
        import mos6502
        self.b = mos6502.Bench(); self.b.lay(0xC000, rom.b[0x3C000:0x40000]); self.b.lay(0x8000, rom.b[0x38000:0x3C000])

    def speak(self, mem, x): self.b.lay(0, mem[:0x8000]); c = self.b.call(0x902B, x=x); return c.a, bytearray(self.b.mem[0:0x8000])

    @classmethod
    def same(cls, a, b): return all(a[lo:hi] == b[lo:hi] for lo, hi in cls.KEPT) and all(a[i] == b[i] for i in cls.SINGLE)


def memory(rnd, kind, x):
    mem = bytearray(0x10000); full = rnd.random()
    for i in range(0x40): mem[0x6000 + i] = rnd.randrange(1, 4) if rnd.random() < full else 0
    for i in range(0x32, 0x36): mem[0x6000 + i] = min(mem[0x6000 + i], 1)      # the program joins the four with AND; they are only ever 0 or 1 (0F:CE14 to 0F:CE40)
    for i in range(256): mem[0x6200 + i] = rnd.randrange(8)
    for m in range(4):
        mem[0x6100 + 0x40 * m] = rnd.randrange(12)
        for i in range(8): mem[0x6118 + 0x40 * m + i] = rnd.randrange(1, 40) if rnd.random() < 0.95 else 0
    for i in range(0, 0xF0, 16): mem[0x6F00 + i] = mem[0x6F0A + i] = rnd.randrange(208)
    mem[0x6F00 + x] = mem[0x6F0A + x] = kind; return mem


def checks(rom, cases=40, seed=1):
    out = []; P = People(rom); R = random.Random(seed); say = lambda what, good, of: out.append((what, good, of)); model = Model(rom); real = Oracle(rom); good = n = 0; taken = set()
    say('kinds whose routine is one of the 42 that were read', sum(P.routine(k) in RULES for k in range(COUNT)), COUNT)
    for k in range(COUNT):
        for _ in range(cases):
            x = 16 * R.randrange(15); mem = memory(R, k, x); mine = bytearray(mem); line = model.speak(k, mine, x); a, after = real.speak(mem, x); n += 1
            good += Oracle.same(mine, after) and (line is None or line == a); taken.add((P.routine(k), next(i for i, r in enumerate(P.rules(k)) if all(model.holds(mem, c) for c in r[0]))))
    say('cases in which the line and the memory after are those of the program', good, n)
    say('rules that were taken at least once', len(taken), sum(len(RULES[a]) for a in {P.routine(k) for k in range(COUNT)}))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--english', metavar='USA.nes'); a.add_argument('--check', action='store_true'); a.add_argument('--cases', type=int, default=40); a.add_argument('--seed', type=int, default=1); a.add_argument('--kind')
    a = a.parse_args(); rom = ff1_nes.Rom(a.rom); bad = 0
    if a.english: rom.other = ff1_nes.Rom(a.english)
    if a.check:
        for what, good, of in checks(rom, a.cases, a.seed): bad += good != of; print('%s  %d of %d  %s' % ('ok  ' if good == of else 'open', good, of, what))
    P = People(rom)
    for k in range(COUNT) if a.kind == 'all' else [int(a.kind, 16)] if a.kind else []: print('person %02X, routine 0E:%04X, row %s' % (k, P.routine(k), P.row(k).hex(' '))); print('\n'.join('  ' + t for t in P.words(k)))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
