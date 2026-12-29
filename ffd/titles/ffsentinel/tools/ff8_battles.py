#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the battles (`battle/0`, 1,024 records of 128 bytes), the level of a monster and who strikes first.

  python3 -B tools/ff8_battles.py DISC --list [--scene 20]      every battle: place, marks, who stands in it and at which level
  python3 -B tools/ff8_battles.py DISC --show 28                one battle in full
  python3 -B tools/ff8_battles.py DISC --bench [N]              levels and first strikes through the battle program's routines and through these rules

Evidence: docs/games/ff8-psx-battles.md.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
from ff8_junction import div
from ff8_battle import roll, FIGHTER, SIZE

COUNT, RECORD = 1024, 128
#: marks of a battle (byte 1) | by what the battle program does with each, see the document
MARKS = {1: 'no running away', 2: 'the music goes on, no fanfare', 4: 'ends when the countdown ends', 8: 'no experience', 0x10: 'no screen of results',
         0x20: 'the monsters strike first', 0x40: 'attacked from behind', 0x80: 'nobody strikes first'}
FIRST = ('nobody', 'Struck first!', 'Back attacked!', 'Chance for first strike!', 'Back attack!')
LEVELS = {0xFF: 'near the party', 0xFE: "the party's", 0xFD: 'any up to near the party', 0xFC: 'any', 0xFB: "the party's, 3 up or down, at most 65"}


class Battle:
    def __init__(self, number, b):
        self.number, self.b = number, b; self.scene, self.marks, self.camera = b[0], b[1], (b[2], b[3]); self.unseen, self.waiting, self.untouchable, self.there = b[4:8]
        self.slots = [{'slot': k, 'monster': b[0x38 + k] - 0x10, 'at': struct.unpack_from('<3h', b, 8 + 6 * k), 'level': b[0x78 + k], 'there': bool(self.there & 0x80 >> k), 'unseen': bool(self.unseen & 0x80 >> k),
                       'waiting': bool(self.waiting & 0x80 >> k), 'untouchable': bool(self.untouchable & 0x80 >> k), 'open': (struct.unpack_from('<H', b, 0x40 + 2 * k)[0], struct.unpack_from('<H', b, 0x50 + 2 * k)[0], struct.unpack_from('<H', b, 0x60 + 2 * k)[0], b[0x70 + k])} for k in range(8)]

    def monsters(self): return [s for s in self.slots if s['there']]


def battles(disc):
    b = disc.read('battle/0')
    if len(b) != COUNT * RECORD: raise ValueError('battle/0 has %d bytes' % len(b))
    return [Battle(i, b[i * RECORD:(i + 1) * RECORD]) for i in range(COUNT)]


def near(average, r):
    """800A6E2C: the party's average level, a fifth up or down by a bit of chance, from 1 to 100."""
    return max(1, min(100, average + (div(average, 5) if r & 1 else -div(average, 5))))


def level(code, levels, rs=()):
    """800A7154 with 800A7080: the level a monster gets. `levels`: those of the characters in the fight; `rs`: bytes of chance in the order the game draws them."""
    rs = list(rs); average = div(sum(levels), len(levels))
    if code <= 100: v = code
    elif code == 0xFF: v = near(average, rs.pop(0))
    elif code == 0xFE: v = average
    elif code == 0xFD: r = rs.pop(0); v = r % near(average, rs.pop(0)); v = 1 if v == 0 else min(100, v)
    elif code == 0xFC: v = rs.pop(0) % 100 + 1
    elif code == 0xFB: odd = rs.pop(0) & 1; step = rs.pop(0) % 4; v = max(1, min(65, average + (step if odd else -step)))
    elif 201 <= code <= 250: v = near(average, rs.pop(0)) - 200 + code
    else: v = min(code - 100, near(average, rs.pop(0)))                                                   # 101 to 200: near the party, but at most code - 100
    return min(100, v)


def first_strike(marks, monsters, alert, rs=()):
    """800A6C34: 0 nobody, 1 the monsters strike first, 2 the party is attacked from behind, 3 the party strikes first, 4 the party attacks from behind.
    `monsters`: byte FEh of each living monster's record; `alert`: the party ability."""
    rs = list(rs)
    if marks & 0x80: return 0
    if marks & 0x20: return 1
    if marks & 0x40: return 2
    v = (20 if all(m & 1 for m in monsters) else 0) - (20 if all(m & 2 for m in monsters) else 0) + rs.pop(0) - (20 if alert else 0)
    side = 0 if v < 20 else 1 if v < 236 else 2
    if alert and side == 2: side = 1
    if side == 0 and any(m & 4 for m in monsters): side = 1
    return 0 if side == 1 else (3 if roll(0x80, 0xFF, rs.pop(0)) else 4) if side == 0 else (1 if roll(0x80, 0xFF, rs.pop(0)) else 2)


def bench(disc, n=2000, say=print, seed=6):
    import ff8_battle
    B = ff8_battle.Bench(disc); m = B.m; rng = random.Random(seed); bad = 0; codes = sorted({s['level'] for b in battles(disc) for s in b.slots}) + list(range(101, 256))
    for k in range(n):
        code = rng.choice(codes); levels = [rng.randrange(1, 101) for _ in range(rng.randrange(1, 4))]; rs = [rng.randrange(256) for _ in range(3)]
        for i in range(3): f = FIGHTER + SIZE * i; m.write(f, bytes(SIZE)); m.b[m.at(f + 0xC3)] = 0 if i < len(levels) else 0xFF; m.b[m.at(f + 0xC4)] = levels[i] if i < len(levels) else rng.randrange(256)
        B.rs = list(rs); real = m.call(0x800A7154, code); B.rs = []; own = level(code, levels, rs); bad += real != own
        if real != own and bad < 5: say('level code %d of %s with %s: %d, ours %d' % (code, levels, rs, real, own))
    say('%s %d of %d levels of monsters as in the game' % ('BAD ' if bad else 'ok  ', n - bad, n)); ok = not bad; bad = 0; info = 0x801F1000
    for k in range(n):
        marks = rng.choice((0, 0, 0, 0, 1, 8, 0x20, 0x40, 0x80, rng.randrange(256))); count = rng.randrange(1, 5); alert = rng.random() < .4; rs = [rng.randrange(256) for _ in range(2)]; ms = []
        for i in range(3, 7):
            f = FIGHTER + SIZE * i; m.write(f, bytes(SIZE)); m.write(f + 8, struct.pack('<I', 0x801F0000 + 4 * i)); m.write(0x801F0000 + 4 * i, struct.pack('<I', info + 0x200 * i)); alive = i - 3 < count; byte = rng.choice((0, 1, 2, 3, 4, 5, 6, 7, rng.randrange(256)))
            m.b[m.at(info + 0x200 * i + 0xFE)] = byte; m.write(f + 0x88, struct.pack('<H', 0 if alive else 1)); ms += [byte] * alive
        m.write(0x80082C0A, struct.pack('<H', marks)); m.b[m.at(0x80078DF8)] = (1 if alert else 0) | rng.choice((0, 2, 4, 8)); B.rs = list(rs); real = m.call(0x800A6C34); B.rs = []; own = first_strike(marks, ms, alert, rs); bad += real != own
        if real != own and bad < 5: say('first strike marks %02X monsters %s alert %s chance %s: %d, ours %d' % (marks, ms, alert, rs, real, own))
    say('%s %d of %d first strikes as in the game' % ('BAD ' if bad else 'ok  ', n - bad, n)); return ok and not bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--list', action='store_true'); A.add_argument('--scene', type=int); A.add_argument('--show', type=int); A.add_argument('--bench', nargs='?', type=int, const=2000)
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.bench: return 0 if bench(d, a.bench) else 1
    import ff8_monsters
    names = {i: m.name for i, m in ff8_monsters.monsters(d)}; what = lambda c: str(c) if c <= 100 else LEVELS.get(c, 'near the party, %s' % ('%+d' % (c - 200) if c > 200 else 'at most %d' % (c - 100)))
    for b in battles(d):
        if a.list and a.scene in (None, b.scene): print('%4d scene %3d marks %02X  %s' % (b.number, b.scene, b.marks, ', '.join('%s (%s)' % (names.get(s['monster'], '?%d' % s['monster']), what(s['level'])) for s in b.monsters())))
        if a.show == b.number:
            print('battle %d: scene %d; cameras %d, %d; marks %s' % (b.number, b.scene, *b.camera, ', '.join(v for k, v in MARKS.items() if b.marks & k) or 'none'))
            for s in b.slots: print('  %d %-22s level %-28s at %s%s open %s' % (s['slot'], names.get(s['monster'], '-') if s['monster'] >= 0 else '-', what(s['level']), s['at'], ''.join(' ' + k for k in ('there', 'unseen', 'waiting', 'untouchable') if s[k]), s['open']))


if __name__ == '__main__':
    sys.exit(main())
