#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: Selphie's Slot: which spell comes and how many times (800A9084 of the battle program; parts 26 and 27 of the kernel).

  python3 -B tools/ff8_slot.py DISC --sets                       # the sixteen sets of eight spells
  python3 -B tools/ff8_slot.py DISC --odds [--level 50 --stage 4]  # the chance of every spell in one spin
  python3 -B tools/ff8_slot.py DISC --best 56                    # the chance of a spell by level and stage of the limit
  python3 -B tools/ff8_slot.py DISC --bench [--cases 5000]       # beside the program's routine

Four bytes of chance: the first (its rest by 5), her level / 10 and the stage of the limit (1 to 4) less one make the column, the second the row of five; there stands the number of the set; the third picks one of its eight spells, the fourth how many times (1 up to
the number beside it). **A slip**: a row has twelve columns, but the sum goes up to 17, and what is past the end is the beginning of the next row, where the poor sets stand.
"""
import argparse
import fractions
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
import ff8_tables as T

ROWS, SETS, WIDE = 26, 27, 12                     # parts of the kernel; columns of a row
BOUNDS = (39, 159, 209, 249)                      # the second byte of chance: 39, 120, 50, 40 and 7 of 256 for the rows 0 to 4


class Slot:
    def __init__(self, disc):
        b = disc.read('root/128'); at = struct.unpack_from('<%dI' % struct.unpack_from('<I', b)[0], b, 4); self.b = b[at[ROWS]:]; self.sets = [[(b[at[SETS] + 16 * s + 2 * k], b[at[SETS] + 16 * s + 2 * k + 1]) for k in range(8)] for s in range(16)]

    def set_of(self, level, stage, a, b): return self.b[sum(b >= x for x in BOUNDS) * WIDE + level // 10 + a % 5 + stage - 1]

    def spin(self, level, stage, chance):
        """(spell, how many times). `chance` gives 0 to 255."""
        a, b, c, d = chance(), chance(), chance(), chance(); spell, most = self.sets[self.set_of(level, stage, a, b)][c % 8]; return spell, d % most + 1

    def odds(self, level, stage):
        """{spell: chance in one spin}, exact."""
        out = {}
        for r, many in enumerate((39, 120, 50, 40, 7)):
            for rest in range(5):
                share = fractions.Fraction(many * (52 if rest == 0 else 51), 65536)
                for spell, _most in self.sets[self.b[r * WIDE + level // 10 + rest + stage - 1]]: out[spell] = out.get(spell, 0) + share / 8
        return out


def bench(disc, cases=5000, seed=3):
    """[what differs] between `Slot.spin` and 800A9084."""
    import ff8_battle
    s = Slot(disc); m = ff8_battle.Bench(disc).m; m.write(0x80078E00, disc.read('root/128')); rnd = random.Random(seed); bad = []
    m.write(0x80078720 + 0x1C3, bytes((5,)))                                                   # the first in the fight is the fifth of the cast
    for n in range(cases):
        level, stage = rnd.randrange(1, 101), rnd.randrange(1, 5); draws = [rnd.randrange(256) for _ in range(4)]; a, b = iter(draws), iter(draws); m.hooks[0x8009B15C] = lambda _m: next(a)
        m.write(0x800ED214, bytes((level,))); m.write(0x800ED222, bytes((stage,))); m.call(0x800A9084, 0x801F0000, 0x801F0001); got = tuple(m.bytes(0x801F0000, 2)); ours = s.spin(level, stage, lambda: next(b))
        if got != ours: bad.append((level, stage, draws, got, ours))
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--sets', action='store_true'); ap.add_argument('--odds', action='store_true'); ap.add_argument('--bench', action='store_true')
    ap.add_argument('--best', type=int); ap.add_argument('--level', type=int, default=50); ap.add_argument('--stage', type=int, default=4); ap.add_argument('--cases', type=int, default=5000); a = ap.parse_args(); disc = X.Disc(a.disc); s = Slot(disc); t = T.Tables(disc)
    name = lambda n: t.row('magic', n)['name'] or 'spell %d' % n
    if a.sets:
        for i, row in enumerate(s.sets): print('%2d ' % i, ', '.join('%s x%d' % (name(n), k) for n, k in row))
        print('rows of sets:'); [print('  ', ' '.join('%2d' % v for v in s.b[WIDE * r:WIDE * r + WIDE])) for r in range(5)]
    if a.odds:
        for spell, c in sorted(s.odds(a.level, a.stage).items(), key=lambda x: -x[1]): print('%-14s %6.2f in 100' % (name(spell), 100 * c))
    if a.best is not None:
        print('%s, in 10,000 spins, by the level of Selphie; stages 1 to 4 of the limit' % name(a.best))
        for level in range(0, 101, 10): print('%4d to %-3d' % (max(level, 1), min(level + 9, 100)), ' '.join('%7.1f' % (10000 * s.odds(level, g).get(a.best, 0)) for g in (1, 2, 3, 4)))
    if a.bench: bad = bench(disc, a.cases); print('%d cases, %d differ' % (a.cases, len(bad)), bad[:3]); sys.exit(bool(bad))


if __name__ == '__main__': main()
