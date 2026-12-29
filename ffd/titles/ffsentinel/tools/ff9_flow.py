#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the flow of a battle, run beside the program on a bench: the bar of time, what statuses do with every tick, Trance, answers, who has the first turn.

  python3 -B tools/ff9_flow.py DISC --bench [--cases 400]         the flow against the program
  python3 -B tools/ff9_flow.py [--speed 20] [--spirit 20]         how long bars, poison, regen and the statuses take

One tick is one round of the battle's loop, 15 a second; bars fill 60 times a second. Units and statuses are those of `ff9_rules.py`. Evidence: docs/games/ff9-psx-flow.md. Read-only.
"""
import argparse
import copy
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_rules as R
import ff9_tables as Q
from ff9_rules import PETRIFIED, VENOM, DEAD, FEW, CONFUSED, BERSERK, STOP, TRANCE, POISON, SLEEP, REGEN, HASTE, SLOW, FREEZE, DOOM, JUMPING, PETRIFYING, ZOMBIE

TICKS, PICTURES = 15, 60                                                                               # a second: rounds of the loop (statuses, motions), pictures of the television (bars)
STEPS = 8, 10, 14                                                                                     # what the bar grows by in a tick: slow, middle, fast (the setting "battle speed")
STANDS = JUMPING | STOP | DEAD | PETRIFIED                                                            # the bar stands still
WAITS = VENOM | SLEEP | FREEZE                                                                        # the bar fills, but no turn comes
HIGH_TIDE, ALERT, INITIATIVE = 35, 41, 42


def bar(speed): return (60 - speed) * 160


def surprise(byte, scripted=False, turned=False, alert=False, first=False):
    """800C1184: 0 from behind, 1 the party strikes first, 2 neither. `scripted`, `turned`: bits 0 and 1 of the battle's marks (as the program turns them, bits 2 and 3)."""
    if scripted: return 0 if turned else 2
    if byte() < (0 if alert else 255 if turned else 24): return 0
    return 1 if byte() < (85 if first else 16) else 2


def begins(kind, full, character, byte):
    """How full a bar is at the start (800BB4A0, 800BB974)."""
    return 0 if character and kind == 0 else full - 1 if character and kind == 1 else byte() * 257 % full


def group(byte, weights):
    """800C9600: which group of monsters comes; the weights add up to 100."""
    v = byte() * 100 >> 8; n = 0; total = weights[0]
    while total <= v: n += 1; total += weights[n]
    return n


class Flow(R.Battle):
    """A battle whose time runs."""
    def add(self, u, bit):
        n = super().add(u, bit)
        if n == 2:
            if bit == DEAD: u.bar = 0
            if u.now & STANDS: u.goes = False
        return n

    def remove(self, u, bit):
        n = super().remove(u, bit)
        if n == 2 and bit == JUMPING: u.bar = 0; u.waiting = False; u.goes = True
        return n

    @staticmethod
    def has(u, bits): return (u.now | u.always) & bits                                                # 800C09A4

    def tick(self, u, runs=True, jump=False):
        """800BFAF4 for one unit. `runs`: time runs (800EA038: not in the setting "wait" while a menu is open); `jump`: somebody is already coming down."""
        if u.now & (DEAD | PETRIFIED): return
        if not u.now & STANDS: u.goes = True
        if not runs: return
        if not u.goes:
            if u.now & JUMPING and not jump:
                u.last[14] = u.last[14] - u.tempo & 0xFFFF
                if u.last[14] & 0x8000: self.log.append(('lands', u))
            return
        for i, bit, there in (0, VENOM, u.now), (1, POISON, u.now), (2, REGEN, u.now | u.always):
            if not there & bit: continue
            if R.s16(u.ticks[i]) < 1:
                u.ticks[i] = self.r.statuses[(1, 16, 18)[i]]['every'] * (u.spirit if i < 2 else 60 - u.spirit) * 4 & 0xFFFF
                if i < 2: self.bite(u)
                else: self.regen(u)
                if not i: self.dry(u)
            else: u.ticks[i] = u.ticks[i] - u.tempo & 0xFFFF
        for i in range(16):
            bit = 0x10000 << i
            if not u.now & bit & 0xEFFF0000: continue
            u.last[i] = u.last[i] - u.tempo & 0xFFFF
            if not u.last[i] & 0x8000: continue
            if bit == PETRIFYING:
                if self.add(u, PETRIFIED) != 2: self.remove(u, PETRIFYING); u.shown |= 0x20
            elif bit == DOOM: self.add(u, DEAD)
            else: self.remove(u, bit)

    def bite(self, u):
        """800BDD24: venom and poison take a sixteenth of the most HP."""
        n = u.hp_max >> 4
        if n < u.hp: u.hp -= n
        else: self.fall(u)

    def dry(self, u): n = u.mp_max >> 4; u.mp = u.mp - n if n < u.mp else 0                          # 800BDE78: venom, of the MP too
    def regen(self, u):
        """800BDDA0: a sixteenth of the most HP; it hurts the undead and zombies."""
        n = u.hp_max >> 4
        if u.now & ZOMBIE or u.of(16):
            if n < u.hp: u.hp -= n
            else: self.fall(u)
        else: u.hp = min(u.hp_max, u.hp + n)

    def bars(self, u):
        """800EAAFC: the bar of one unit in a tick; what happens when it is full."""
        if u.waiting or u.ready or not u.hp or not u.goes: return
        u.bar += u.tempo
        if u.bar < bar(u.speed): return
        u.bar = bar(u.speed)
        if self.has(u, WAITS): return
        if not u.character: u.waiting = True; self.log.append(('its turn', u))
        elif self.has(u, CONFUSED | BERSERK): u.waiting = True; self.log.append(('strikes by itself', u))
        else: u.ready = True

    def rage(self, by, on):
        """800B81C4 for a character struck by a monster: the gauge of Trance grows by up to its spirit (by all of it with High Tide)."""
        if not on.character or by.character or not on.trances or not on.hp or on.now & (FREEZE | TRANCE | STOP | DEAD | ZOMBIE | VENOM | PETRIFIED): return
        n = on.spirit if on.can(HIGH_TIDE) else self.upto(on.spirit)
        if n + on.trance < 255: on.trance += n
        else: on.trance = 255; self.add(on, TRANCE)

    def acted(self, u, command):
        """800B2988: after an action the bar is empty (not after the commands 3 and 0Ch); in Trance it costs the gauge (300 - level) / spirit x 10, half for the commands 15h and 17h; Trance ends when not enough is left."""
        if command not in (3, 0x0C): u.bar = 0; u.waiting = False
        if not u.now & TRANCE or command in (3, 0x0C): return
        n = (300 - u.level) // u.spirit * 10 & 0xFF
        if command in (0x15, 0x17): n >>= 1
        if n < u.trance: u.trance -= n
        else: self.remove(u, TRANCE)


R.Unit.goes = False; R.Unit.waiting = R.Unit.ready = False; R.Unit.bar = 0; R.Unit.trances = True


class Bench(R.Bench):
    def __init__(self, tables):
        super().__init__(tables); h = self.m.hooks; h.pop(0x800B81C4, None); note = lambda what: (lambda m: self.log.append((what, m.r[4])) or 0)
        for a in (0x800BFF20, 0x800CC1A0, 0x800BCEF0, 0x800B0D4C, 0x800B0E04, 0x800B440C, 0x800B4320, 0x800B4434, 0x800BC78C, 0x800C2344): h[a] = lambda m: 0
        h[0x800EA038] = lambda m: self.runs; h[0x800B3D54] = note('lands'); h[0x800EB358] = lambda m: (self._b(m.r[4] + 0xCF, 1), 0)[1]; h[0x8004AB7C] = lambda m: (self.log.append(('its turn', m.r[5])), 1)[1]; h[0x800B3B5C] = note('strikes by itself'); self.runs = 1

    def ready(self, units, chance, battle):
        """The units of `ff9_rules` with what the flow needs besides."""
        self.log.clear(); d = R.Deed(self.r.actions[1]); self.put(units, units[0], units[0], d, chance, battle)
        for u in units:
            a = u.at; f = self.m._get(a + 0x68, 4); self._w(a + 0x68, f | u.goes << 16 | u.trances << 30); self._h(a + 0x2C, u.bar); self._b(a + 0xB3, u.waiting); self._b(a + 0xCF, u.ready); self._h(a + 0x392 + 2, bar(u.speed)); self._w(a + 0x10, a + 0x3C0); self._w(a + 0xC, a + 0x3C0)
            for i, v in enumerate(u.ticks): self._h(a + 0x40 + 2 * i, v)
            for i, v in enumerate(u.last): self._h(a + 0x46 + 2 * i, v)
        self._w(0x80104F88, 0x80152000); self._b(0x80152000 + 0x12B6, 5); self._w(0x8006794C, self.G)

    def more(self, u): g = self.m._get; out = self.look(u); out.update(bar=g(u.at + 0x2C, 2), waiting=g(u.at + 0xB3, 1), ready=g(u.at + 0xCF, 1), goes=g(u.at + 0x68, 4) >> 16 & 1); return out


def plain(u): out = R.plain(u); out.update(bar=u.bar, waiting=int(u.waiting), ready=int(u.ready), goes=int(u.goes)); return out


def compare(tables, cases, seed=5):
    """[(what, first difference)] of the flow against the program, and how many cases ran."""
    rng = random.Random(seed); T = Bench(tables); rules = T.r; bad = {}; done = 0
    for case in range(cases):
        units = [R.someone(rng, rules, i, i < 3) for i in range(6)]; tempo = rng.choice(STEPS); chance = [rng.randrange(256) for _ in range(520)]
        for u in units:
            u.tempo = tempo * 3 // 2 if u.now & HASTE else tempo * 2 // 3 if u.now & SLOW else tempo; u.ticks = [rng.choice([0, 1, 5, 400, 65530]) for _ in range(3)]; u.last = [rng.choice([0, 3, 9, 14, 30, 5000]) for _ in range(16)]; u.goes = rng.random() < .8; u.bar = rng.choice([0, bar(u.speed) - 5, bar(u.speed) - 400]); u.waiting = rng.random() < .1; u.ready = rng.random() < .1; u.trances = rng.random() < .8; u.trance = rng.choice([0, 100, 240, 254])
            if u.last[14] and rng.random() < .3: u.now |= JUMPING
        state = dict(clock=tempo); j = rng.randrange(6); by, on = units[rng.randrange(6)], units[j]
        for what in ('tick', 'bars', 'rage', 'cost'):
            old = copy.deepcopy(units); T.runs = int(rng.random() < .9); B = Flow(rules, None, old, **state); B.surge = 1; T.ready(units, chance, B)
            for a, b in zip(units, old): b.at = a.at
            try:
                if what == 'tick': T.m.call(0x800BFAF4, on.at)
                elif what == 'bars': T.m.call(0x800EAAFC)
                elif what == 'cost':
                    command = rng.choice([1, 2, 3, 0xC, 0x15, 0x17, 0x14]); w = T.B + 0xE200; T._w(T.B + 0x1088, w); T._w(w + 4, on.at); T._b(w + 0xE, command); T._w(on.at + 4, w); T._w(on.at + 0x10, w + 0x40); T._w(on.at + 0x14, w + 0x40); T.m.call(0x800B2988, T.B)
                else: w = T.B + 0xE000; T._w(w, by.at); T._w(w + 4, on.at); T._w(w + 8, T.DEED); T.m.call(0x800B81C4, w, 1)
            except Exception as e: bad.setdefault(what, ('the program stopped', repr(e))); continue
            C = Flow(rules, iter(chance).__next__, old, **state)
            if what == 'tick': C.tick(old[j], bool(T.runs))
            elif what == 'bars': [C.bars(u) for u in old if T.runs]
            elif what == 'cost': C.acted(old[j], command)
            else: C.rage(old[units.index(by)], old[j])
            done += 1; diff = [(q, n, a[n], b[n]) for q, (a, b) in enumerate(zip([T.more(u) for u in units], [plain(u) for u in old])) for n in a if a[n] != b[n]]; mine = sum(1 for k in C.log if k[0] in ('lands', 'its turn', 'strikes by itself')); theirs = sum(1 for k in T.log if k[0] in ('lands', 'its turn', 'strikes by itself'))
            if mine != theirs: diff.append(('told', T.log[:3], [k[0] for k in C.log][:3]))
            if diff: bad.setdefault(what, ('case %d, unit %d' % (case, j), diff[:4]))
        # the first turn, and the groups
        marks = rng.randrange(4); alert, first = rng.random() < .3, rng.random() < .3; T.m.write(T.CHANCE, bytes(chance)); T._w(0x8007B720, T.CHANCE); T.m.hooks[0x800B0CF8] = lambda m: int({0x200: alert, 0x400: first}[m.r[5]]); T._w(T.B + 0xE100, marks << 2); a = T.m.call(0x800C1184, T.B + 0xE100); b = surprise(iter(chance).__next__, bool(marks & 1), bool(marks & 2), alert, first); done += 1
        if a != b: bad.setdefault('surprise', (marks, alert, first, a, b))
    return bad, done


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc', nargs='?'); A.add_argument('--bench', action='store_true'); A.add_argument('--cases', type=int, default=400); A.add_argument('--speed', type=int, default=20); A.add_argument('--spirit', type=int, default=20)
    a = A.parse_args(); t = Q.Tables(X.Disc(a.disc)) if a.disc else None
    if a.bench:
        if not t: A.error('--bench needs a disc')
        bad, done = compare(t, a.cases); print('\n'.join('%s: %s' % q for q in bad.items()) or 'ok: %d cases, the flow as in the program' % done); return bool(bad)
    print('speed %d: a bar takes %s seconds (slow, middle, fast)' % (a.speed, ', '.join('%.1f' % (-(-bar(a.speed) // s) / PICTURES) for s in STEPS)))
    if t:
        import ff9_text
        for i, s in enumerate(t.rows('statuses')):
            bit = 1 << i; k = a.spirit; n = s['lasts'] * ((60 - k) * 8 if bit & R.WORSE else k * 8 if bit & R.BETTER else (60 - k) * 4) if i > 15 else 0; e = s['every'] * (k if bit != REGEN else 60 - k) * 4
            if n or e: print('status %2d, spirit %d: %s%s' % (i, k, 'lasts %.1f seconds at the middle speed' % (n // 10 / TICKS) if n else '', '%severy %.1f seconds' % ('; ' if n else '', (e // 10 + 1) / TICKS) if e else ''))


if __name__ == '__main__': sys.exit(main())
