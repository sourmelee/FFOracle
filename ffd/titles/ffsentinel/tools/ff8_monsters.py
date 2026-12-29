#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the monsters (`battle/167` to `battle/310`) and what a level makes of them.

  python3 -B tools/ff8_monsters.py DISC --list [--level 30]     every monster: HP and values at a level, what it gives
  python3 -B tools/ff8_monsters.py DISC --show 20               one monster in full
  python3 -B tools/ff8_monsters.py DISC --bench                 every monster at ten levels through the battle program's routines and through these rules

A monster's file is the number 11 and the places of eleven parts; part 7 is its record of 380 bytes, read here (the other parts: body, motions, pictures, sounds,
its script and texts, are open). Evidence: docs/games/ff8-psx-monsters.md.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
from ff8_junction import div
from ff8_battle import which_of_four, FIGHTER, SIZE

FIRST, COUNT, RECORD = 167, 144, 380
VALUES = ('strength', 'vitality', 'magic', 'spirit', 'speed', 'evade')
#: where the 19 defences against statuses of the record (168h on) go among a fighter's 40 (800A7EE0); the others are 100
STATUS_PLACES = (0, 1, 2, 3, 4, 5, 6, 8, 9, 10, 11, 12, 15, 18, 20, 21, 22, 23, 24)


class Monster:
    def __init__(self, record, words=()):
        self.b = b = record; self.name = X.letters(b[:24], words); self.hp_bytes = b[0x18:0x1C]; self.curves = [b[0x1C + 4 * i:0x20 + 4 * i] for i in range(6)]
        self.attacks = [[struct.unpack_from('<BBH', b, 0x34 + 0x40 * t + 4 * k) for k in range(16)] for t in range(3)]          # (kind, how it is shown, number) for each stage
        self.renzokuken = struct.unpack_from('<8H', b, 0x150); self.stage_levels = b[0xF4], b[0xF5]; self.marks = b[0xF7]; self.card = b[0xF8]; self.devour = tuple(b[0xFB:0xFE]); self.marks2 = b[0xFE]; self.experience, self.experience_hurt = struct.unpack_from('<2H', b, 0x100)
        pairs = lambda at: [[(b[at + 8 * t + 2 * k], b[at + 8 * t + 2 * k + 1]) for k in range(4)] for t in range(3)]
        self.draws, self.steals, self.drops = pairs(0x104), pairs(0x11C), pairs(0x134); self.steal_chance, self.drop_chance, self.ap = b[0x14C], b[0x14D], b[0x14F]; self.elements = list(b[0x160:0x168]); self.statuses = list(b[0x168:0x17B])

    # -- the rules --------------------------------------------------------------------------------
    def stage(self, level):
        """800A7C64: 0 under the first mark, 1 under the second, else 2. Attacks, draws, steals and drops have a list for each stage."""
        return 0 if level < self.stage_levels[0] else 1 if level < self.stage_levels[1] else 2

    def hp(self, level):
        """800A7CEC"""
        a, b, c, d = self.hp_bytes; return div(level * level * a, 20) + level * a + b * 10 + level * c * 100 + d * 1000

    def value(self, which, level, tenths=10):
        """800A7D8C and 800A82A0: strength and magic by one curve, the others by a second, at most 255; then `tenths` of it (10 unless a script of the fight changes it)."""
        a, b, c, d = self.curves[which]
        v = div(div(level * a, 10) + div(level, b) + c - div(div(level * level, d), 2), 4) if which in (0, 2) else level * a + div(level, b) + c - div(level, d)
        return min(255, div(tenths * min(255, v), 10))

    def element_defence(self, e): return self.elements[e] * 10                                        # 800A7FB4: 800 none, 900 nothing, 1,000 heals

    def status_defence(self):
        """800A7EE0: the fighter's 40 defences."""
        out = [100] * 40
        for place, v in zip(STATUS_PLACES, self.statuses): out[place] = v
        return out

    def experience_for(self, level, killer_level):
        """800AF9E8: what the one who kills it wins: more for a monster above the killer's level, at least 1."""
        e = self.experience
        return 0 if not e else max(1, div(level * e * 5, killer_level) - e) & 0xFFFF

    def drop(self, level, r1, r2, robbed=False, rare=False):
        """800AEF34: (item, how many) left behind, or None. A robbed monster leaves nothing."""
        return None if robbed or r1 > self.drop_chance else self.drops[self.stage(level)][which_of_four(r2, rare)]

    def card_left(self, r):
        """800AF068: its card, by 9 chances in 256, always with bit 80h of FEh; FFh is no card."""
        return self.card if (r <= (255 if self.marks2 & 0x80 else 8)) and self.card != 0xFF else None


def monster(disc, i):
    """The Monster of one file, or None where a stand-in lies."""
    name = 'battle/%d' % (FIRST + i); at, size = disc.files[name]
    if size < 52 or struct.unpack('<I', disc.cd.read(at, 4))[0] != 11: return None
    b = disc.read(name); p = struct.unpack_from('<12I', b, 4)
    if p[7] - p[6] != RECORD: raise ValueError('%s: record of %d bytes' % (name, p[7] - p[6]))
    return Monster(b[p[6]:p[7]], disc.words)


def monsters(disc):
    """[(number of the file, Monster)] for every monster that is there."""
    return [(i, m) for i, m in ((i, monster(disc, i)) for i in range(COUNT)) if m]


def bench(disc, say=print, seed=4):
    import ff8_battle
    B = ff8_battle.Bench(disc); m = B.m; rng = random.Random(seed); bad = n = 0; info = 0x801F1000; m.write(0x801F0000, struct.pack('<I', info))
    for number, mon in monsters(disc):
        m.write(info, mon.b)
        for level in [1, 100] + [rng.randrange(1, 101) for _ in range(8)]:
            i = rng.randrange(3, 11); f = FIGHTER + SIZE * i; m.write(f, bytes(SIZE)); m.write(f + 8, struct.pack('<I', 0x801F0000)); m.b[m.at(f + 0xC4)] = level; tenths = [rng.choice((10, 10, rng.randrange(1, 31))) for _ in range(6)]; m.write(0x800EE9F3 + 0x47 * i, bytes(tenths))
            real = [m.call(0x800A7CEC, level, info)]; m.call(0x800A8320, i); real += [m.b[m.at(f + p)] for p in (0xC5, 0xC6, 0xC7, 0xC8, 0xC9, 0xCB)]; m.call(0x800A7C64, i, level); real.append(m.b[m.at(0x800EEACE + 0x47 * (i - 3))])
            real += [m.call(0x800A7FB4, info, e) for e in range(8)] + [m.call(0x800A7EE0, info, k) & 0xFF for k in range(40)]; killer = rng.randrange(1, 101); real.append(m.call(0x800AF9E8, i, killer))
            r1, r2, robbed, rare = rng.randrange(256), rng.randrange(256), rng.random() < .2, rng.random() < .3; m.write(f + 0x84, struct.pack('<I', 0x800 if robbed else 0)); m.b[m.at(0x80078DF8)] = 2 if rare else 0; m.b[m.at(0x800EE442)] = 0; m.write(0x80078D00, b'\xee\xee'); B.rs = [r1, r2]; m.call(0x800AEF34, i); B.rs = []
            real.append(tuple(m.bytes(0x80078D00, 2)) if m.b[m.at(0x800EE442)] else None); B.r = r = rng.randrange(256); m.b[m.at(0x800EE45E)] = 0; m.call(0x800AF068, i); real.append(m.b[m.at(0x80078D30)] if m.b[m.at(0x800EE45E)] else None)
            own = [mon.hp(level)] + [mon.value(k, level, tenths[k]) for k in range(6)] + [mon.stage(level)] + [mon.element_defence(e) for e in range(8)] + mon.status_defence() + [mon.experience_for(level, killer), mon.drop(level, r1, r2, robbed, rare), mon.card_left(r)]
            n += 1; bad += real != own
            if real != own and bad < 5: say('%s level %d: %s' % (mon.name, level, [(k, a, b) for k, (a, b) in enumerate(zip(real, own)) if a != b][:6]))
    say('%s %d of %d monsters at a level come out as in the game (HP, six values, stage, defences, experience, what is left)' % ('BAD ' if bad else 'ok  ', n - bad, n)); return not bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--list', action='store_true'); A.add_argument('--level', type=int, default=20); A.add_argument('--show', type=int); A.add_argument('--bench', action='store_true')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.bench: return 0 if bench(d) else 1
    for number, mon in monsters(d):
        if a.list: print('%3d %-24s HP %7d  %s  exp %d, AP %d, card %s' % (number, mon.name, mon.hp(a.level), ' '.join('%s %3d' % (v[:3], mon.value(k, a.level)) for k, v in enumerate(VALUES)), mon.experience, mon.ap, mon.card if mon.card != 255 else '-'))
        if a.show == number:
            print('%s: HP %s; stages from level %d and %d; marks %02X %02X; steal %d, drop %d of 256; devour %s' % (mon.name, ', '.join('%d at %d' % (mon.hp(l), l) for l in (1, 20, 50, 100)), *mon.stage_levels, mon.marks, mon.marks2, mon.steal_chance, mon.drop_chance, mon.devour))
            print('elements %s; statuses %s' % ([mon.element_defence(e) for e in range(8)], mon.statuses))
            for t in range(3): print(' stage %d: attacks %s; draws %s; steals %s; drops %s' % (t, [x for x in mon.attacks[t] if any(x)], [x for x in mon.draws[t] if x[0]], mon.steals[t], mon.drops[t]))


if __name__ == '__main__':
    sys.exit(main())
