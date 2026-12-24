#!/usr/bin/env python3
"""Final Fantasy, Famicom and NES: the rules of battle and of rising levels, written down and run beside the program itself on a 6502 bench.

  python3 -B tools/ff1_nes_rules.py ROM.nes --check [--cases 400]      # rounds, members' numbers, rising levels: model against program
  python3 -B tools/ff1_nes_rules.py ROM.nes --findings                 # what the rules do that nobody would expect, each shown on the bench

`Model` keeps the places of the program's memory, so both sides can be compared byte by byte: members' 64 bytes from 6100, their magic from 6300, the four who fight
from 6800 (18 bytes each), the kinds of the nine monsters at 6BB7, the nine monsters from 6BD3 (20 bytes each), the four orders at 688F. Evidence: docs/games/ff1-nes.md."""
import argparse, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_nes, mos6502

MEMBERS, MAGIC, FIGHTERS, KINDS, MONSTERS, ORDERS, TURNS = 0x6100, 0x6300, 0x6800, 0x6BB7, 0x6BD3, 0x688F, 0x6848
DEAD, STONE, POISON, DARK, STUNNED, ASLEEP, MUTE, CONFUSED = (1 << i for i in range(8))
DRAWN = 0x688A                                                        # how many numbers by chance were drawn
least = lambda v: max(v, 0)
byte = lambda v: min(v, 0xFF)


def numbers_at(rom):
    """The 256 numbers by chance lie behind their routine, which 0F:F227 jumps to (0F:FCE6; 0F:FCF1 in the American version)."""
    at = rom.b[0x3F228] | rom.b[0x3F229] << 8; return at + 10


class Over(Exception):
    """A round that ends before everyone had a turn: 1 all members are down, 2 all monsters are, 3 the party has run."""


class Model:
    def __init__(self, rom, mem, numbers=None):
        self.rom = rom; self.b = rom.b; self.mem = mem; self.numbers = numbers or rom.b[0x30000 + numbers_at(rom):][:256]; self.said = []

    # ---- small things
    def word(self, at): return self.mem[at] | self.mem[at + 1] << 8

    def put(self, at, v): self.mem[at] = v & 0xFF; self.mem[at + 1] = v >> 8 & 0xFF

    def number(self): v = self.numbers[self.mem[DRAWN]]; self.mem[DRAWN] = self.mem[DRAWN] + 1 & 0xFF; return v

    def chance(self, lo, hi): return lo + (self.number() * (hi - lo + 1 & 0xFF) >> 8) & 0xFF           # 0C:AE5D: lo to hi, both may come up

    @staticmethod
    def member(m): return MEMBERS + 0x40 * m

    @staticmethod
    def fighter(m): return FIGHTERS + 0x12 * m

    @staticmethod
    def monster(n): return MONSTERS + 0x14 * n

    def row(self, n): at = self.mem[self.monster(n)] | self.mem[self.monster(n) + 1] << 8; return self.b[0x30000 + at - 0x8000:][:20]     # a monster keeps the place of its row

    def there(self, n): return self.mem[KINDS + n] != 0xFF

    def down(self, m): return bool(self.mem[self.member(m) + 1] & (DEAD | STONE))

    def cancel(self, m): self.mem[ORDERS + 4 * m] = 0

    # ---- before the battle
    def ready(self, m):
        """0C:ACFF: what a member goes into battle with."""
        M = self.mem; a = self.member(m); f = self.fighter(m)
        for to, of in ((1, 0), (2, 1), (3, 0x0A), (4, 0x0B), (5, 0x21), (6, 0x25), (7, 0x23), (8, 0x22), (9, 0x20), (10, 0x24)): M[f + to] = M[a + of]
        M[f] = m; M[f + 0x0B] = 1; M[f + 0x0C] = (M[a + 0x21] >> 5) + 1; M[f + 0x0D] = M[f + 0x0E] = 0       # what the weapon is strong against would belong here: it is always 0
        weapon = next((M[a + i] & 0x7F for i in range(0x18, 0x1C) if M[a + i] & 0x80), 0); M[f + 0x0F] = weapon; M[f + 0x10] = 0
        if weapon: r = self.b[0x30000 + 8 * (weapon - 1):][:8]; M[f + 0x11] = r[7]; M[f + 0x10] = r[6]
        if M[a] in (2, 8) and not M[f + 0x10]: M[f + 0x10] = 0xAC; M[f + 0x11] = 0x28; M[f + 0x0F] = M[a + 0x26] << 1 & 0xFF; M[f + 0x0C] = M[f + 0x0C] << 1 & 0xFF

    def field(self, n, kind):
        """0C:AF71: monster ``kind`` takes place ``n``."""
        M = self.mem; a = self.monster(n); place = 0x8520 + 20 * kind; self.put(a, place); r = self.row(n); M[KINDS + n] = kind
        for of, to in ((4, 2), (5, 3), (9, 4), (6, 9), (8, 10), (12, 11), (7, 12), (0, 13), (1, 14), (2, 15), (3, 16), (4, 18)): M[a + to] = r[of]
        M[a + 5] = 1; M[a + 6] = M[a + 7] = M[a + 8] = 0; M[a + 17] = kind

    def first(self):
        """0C:93D0: who begins. Gives 'monsters', 'party' or None."""
        M = self.mem
        if M[0x6D91] & 1: return None
        v = min(least((M[self.member(0) + 0x11] + M[self.member(0) + 0x14] & 0xFF) // 8 + self.chance(0, 100) - M[0x6D90]), 0xFF)
        return 'monsters' if v <= 10 else 'party' if v >= 90 else None

    # ---- striking
    def strikes(self, s):
        """0C:A67B: ``s`` holds the numbers of the one who strikes and of the one who is struck; hit points and state in it change."""
        base = 0xA8 - (0x28 if s['by_state'] & DARK else 0) + (0x28 if s['state'] & DARK else 0); harm = s['damage']; critical = s['critical']
        if s['against'] & s['kinds'] or s['element'] & s['weak']: base = byte(base + 0x28); harm = byte(harm + 4)
        if s['state'] & (STUNNED | ASLEEP): harm = byte(harm + (harm >> 2))                                # and neither accuracy nor evade counts
        else: base = least(byte(base + s['hit']) - s['evade'])
        base = max(base, 1); critical = min(critical, base); times = s['times'] * s['hits'] & 0xFF or 1
        if s['state'] & (DEAD | STONE): self.said.append(0x21); return
        total = hit = criticals = 0
        for _ in range(times):
            roll = self.chance(0, 200)
            if roll == 200: continue
            now = byte(self.chance(0, harm) + harm); done = 0
            if base >= roll: done = least(now - s['absorb']) or 1; hit += 1
            if critical >= roll: done = min(done + now, 0xFFFF); criticals += 1
            total = min(total + done, 0xFFFF)
            if s['monster'] and s['touch'] and hit:
                keep = 0 if s['resists'] & s['element'] else 100; keep = least(keep - s['magic_defence']) or 1; roll = self.chance(0, 200)
                if roll != 200 and keep >= roll:
                    new = s['touch'] & ~s['state']
                    for bit, what in ((0x80, 0x13), (0x40, 7), (0x20, 4), (0x10, 0x17), (8, 9), (4, 0x14), (2, 0x2F), (1, 0x20)):
                        if new & bit:
                            self.said.append(what)
                            if bit in (0x20, 0x10, 2, 1): self.cancel(s['member'])
                            if bit == 1: s['hp'] = 0; s['state'] |= s['touch']; return
                    s['state'] |= s['touch']
        if criticals: self.said.append(0x2C)
        s['hp'] = least(s['hp'] - total)
        if s['hp'] & 0x8000: s['hp'] = 0
        if not s['hp']: s['state'] = DEAD; self.said.append(0x20 if s['monster'] else 0x3F)

    def attack(self, m, n):
        """0C:A4BA: member ``m`` strikes monster ``n``."""
        M = self.mem; f = self.fighter(m); a = self.monster(n); r = self.row(n)
        s = {'monster': False, 'damage': M[f + 9], 'against': M[f + 13], 'element': M[f + 14], 'hit': M[f + 5], 'times': M[f + 11], 'hits': M[f + 12], 'critical': M[f + 15], 'by_state': M[self.member(m) + 1],
             'state': M[a + 6], 'kinds': r[16], 'weak': r[18], 'evade': M[a + 10], 'absorb': M[a + 4], 'hp': self.word(a + 2)}
        self.strikes(s); M[a + 6] = s['state']; self.put(a + 2, s['hp']); M[f + 2] = s['by_state']; self.now = (s['state'], n, 0)

    def bite(self, n, m):
        """0C:A581: monster ``n`` strikes member ``m``."""
        M = self.mem; f = self.fighter(m); a = self.monster(n); r = self.row(n); own = self.member(m)
        s = {'monster': True, 'member': m, 'damage': M[a + 11], 'against': r[16], 'element': r[18], 'hit': r[11], 'times': M[a + 5], 'hits': r[10], 'critical': r[13], 'touch': r[15], 'by_state': M[a + 6],
             'state': M[own + 1], 'kinds': M[f + 13], 'weak': M[f + 14], 'evade': M[f + 7], 'absorb': M[f + 8], 'magic_defence': M[f + 6], 'resists': M[f + 10], 'hp': self.word(own + 10)}
        self.strikes(s); self.put(f + 3, s['hp']); self.put(own + 10, s['hp']); M[own + 1] = M[f + 2] = s['state']; self.now = (s['state'], m, 1)

    # ---- magic
    def spell(self, number):
        return self.b[0x301E0 + 8 * number:][:8]

    def cast(self, row, s):
        """0C:B7CD: a spell of ``row`` on ``s``, whose numbers change."""
        chance, power, element, _whom, kind = row[:5]; C8 = 200
        weak, keeps = bool(element & s['weak']), bool(element & s['resists'])
        def roll(base, harm=0):
            """0C:B82D: gives (the sum the number must not pass, the harm, the number)."""
            base = least(min(base + chance, 0xFFFF) - s['magic_defence']); harm += self.chance(0, harm & 0xFF); return base, harm, self.chance(0, C8)
        def takes(): base, _h, r = roll(0 if keeps and not weak else 0x28 if keeps else 0xBC if weak else 0x94); return r != C8 and base >= r
        worked = True
        if kind in (1, 2):
            base, harm = 0x94, power
            if kind == 1:
                if keeps: base = 0; harm >>= 1
                if weak: base += 0x28; harm += harm >> 1
            base, harm, r = roll(base, harm)
            if kind == 2 and not s['kinds'] & 8: worked = False
            else:
                if r != C8 and base >= r: harm *= 2
                s['hp'] = least(s['hp'] - harm)
        elif kind == 3:
            worked = takes()
            if worked: self.said += [4] * bool(s['state'] & power); s['state'] |= power          # 'no effect' when it is there already, and yet it counts as done
        elif kind == 4:
            worked = takes()
            if worked: s['times'] = least(s['times'] - 1)
        elif kind == 5:
            worked = takes()
            if worked: s['morale'] = least(s['morale'] - power)
        elif kind in (6, 7):
            if not s['state'] & DEAD: s['hp'] = min(s['hp'] + byte(self.chance(0, power) + power), 0xFFFF); s['hp'] = min(s['hp'], s['most'])
        elif kind == 8:
            worked = bool(s['state'] & power); s['state'] &= ~power & 0xFF
        elif kind == 9: s['absorb'] = byte(s['absorb'] + power)
        elif kind == 10: s['resists'] |= power
        elif kind == 11: s['damage'] = byte(s['damage'] + power)
        elif kind == 12: s['times'] += 1; worked = s['times'] < 3; s['times'] = min(s['times'], 2)
        elif kind == 13: s['damage'] = byte(s['damage'] + power)                          # and the accuracy of the one who casts, which is not kept
        elif kind == 14: takes(); worked = False                                          # the evade is never lowered: the program returns before that
        elif kind == 15: s['hp'] = s['most']; s['state'] = 0
        elif kind == 16: s['evade'] = byte(s['evade'] + power)
        elif kind == 17:
            base = 0xBC if weak else 0 if keeps else 0x94; base = least(base + chance - s['magic_defence']); r = self.chance(0, C8); worked = r != C8 and base >= r
            if worked: s['resists'] = 0
        elif kind == 18:
            worked = not keeps and s['hp'] <= 300
            if worked: self.said += [4] * bool(s['state'] & power); s['state'] |= power          # 'no effect' when it is there already, and yet it counts as done
        else: worked = False
        self.said.append(('spell', worked))
        if not s['hp'] or s['hp'] & 0x8000: s['state'] |= DEAD

    def at_monster(self, row, n):
        """0C:B593."""
        M = self.mem; a = self.monster(n); r = self.row(n)
        s = {'hp': self.word(a + 2), 'most': r[4] | r[5] << 8, 'times': M[a + 5], 'state': M[a + 6], 'kinds': r[16], 'magic_defence': r[17], 'weak': r[18], 'resists': r[19], 'morale': M[a + 9], 'absorb': r[9], 'evade': M[a + 10], 'damage': M[a + 11]}
        self.cast(row, s); self.put(a + 2, s['hp']); M[a + 4] = s['absorb']; M[a + 5] = s['times']; M[a + 6] = s['state']; M[a + 9] = s['morale']; M[a + 10] = s['evade']; M[a + 11] = s['damage']      # what it keeps off is not written back
        if s['state'] & (DEAD | STONE): M[KINDS + n] = 0xFF; self.now = (s['state'], n, 0)

    def at_member(self, row, m):
        """0C:B5AD."""
        M = self.mem; f = self.fighter(m); a = self.member(m)
        s = {'hp': self.word(a + 10), 'most': self.word(a + 12), 'times': M[f + 11], 'state': M[a + 1], 'kinds': M[a], 'magic_defence': M[f + 6], 'weak': M[f + 14], 'resists': M[f + 10], 'morale': 0, 'absorb': M[f + 8], 'evade': M[f + 7], 'damage': 0}
        self.cast(row, s); M[a + 1] = s['state']; M[a + 0x25] = s['magic_defence']; self.put(a + 10, s['hp']); M[f + 10] = s['resists']; M[f + 11] = s['times']; M[f + 8] = s['absorb']; M[f + 7] = s['evade']     # a rise of the damage is not kept
        if s['state'] & 0x33: self.now = (s['state'] & 0x33, m | 0x80, 1); self.cancel(m)

    def nothing(self, how): self.said.append(0x15 if how == 2 else 0x13)

    def member_casts(self, m, number, target, how=0):
        """0C:B3B5 (what a weapon or armour casts, ``how`` 2), 0C:B3BD (a thing, 1), 0C:B3C5 (magic, 0)."""
        self.now = (0, 0, 0)
        if self.mem[self.member(m) + 1] & MUTE: self.said.append(3); return
        if number == 0xFF or not self.spell(number)[4]: self.nothing(how); return
        row = self.spell(number); whom = row[3]
        if whom & 1:
            for n in range(9):
                if self.there(n): self.at_monster(row, n)
        elif whom & 2:
            if self.there(target): self.at_monster(row, target)
            else: self.said.append(4)
        elif whom & 4: self.at_member(row, m)
        elif whom & 8:
            for t in range(4):
                if self.down(t): self.said.append(4)
                else: self.at_member(row, t)
        elif whom & 16:
            if self.down(target & 3): self.said.append(4)
            else: self.at_member(row, target & 3)
        else: self.at_member(row, m)

    def one_member(self):
        """0C:B325: the first is chosen in 4 of 8 cases, the second in 2, the third and the fourth in 1 each; who is down is passed over by drawing again."""
        while True:
            r = self.number(); m = 0 if r >= 0x80 else 1 if r >= 0x40 else 2 if r >= 0x20 else 3
            if not self.down(m): return m

    def one_monster(self):
        while True:
            n = self.chance(0, 8)
            if self.there(n): return n

    def monster_casts(self, n, number):
        """0C:B4D5."""
        if number == 0xFF or not self.spell(number)[4]: self.nothing(0); return
        if self.mem[self.monster(n) + 6] & MUTE: self.said.append(4); return
        row = self.spell(number); whom = row[3]; self.now = (0, 0, 0)
        if whom & 1:
            for m in range(4):
                if not self.down(m): self.at_member(row, m)
        elif whom & 2: self.at_member(row, self.one_member())
        elif whom & 4: self.at_monster(row, n)
        elif whom & 8:
            for o in range(9):
                if o != n and self.there(o): self.at_monster(row, o)                       # all the others: never itself
        else: self.at_monster(row, self.one_monster())

    # ---- a turn
    def monster_acts(self, n):
        """0C:B197."""
        M = self.mem; a = self.monster(n); state = M[a + 6]
        if state & (STUNNED | ASLEEP):
            if state & ASLEEP:
                # the hit points it had at first, less 0 to 80, would decide; the program takes the 0 to 80 from another number, so only the sign of byte 19 counts, which nobody sets
                self.chance(0, 80)
                if M[a + 19] & 0x80: self.said.append(2)
                else: M[a + 6] &= 0xDF; self.said.append(0x0F)
            elif self.number() < 0x19: M[a + 6] &= 0xEF; self.said.append(0x10)
            else: self.said.append(1)
            return
        if state & CONFUSED:
            if self.number() < 0x40: M[a + 6] &= 0x7F; self.said.append(0x0D)
            else: self.at_monster(self.spell(4), self.one_monster()); self.now = (0, 0, 0)     # it throws FIRE at one of its own side
            return
        away = M[a + 9] - (M[MEMBERS + 0x26] << 1 & 0xFF)
        if away >= 0: away += self.chance(0, 50)
        if away < 80:
            self.said.append(0); M[a + 6] = 1; self.now = (1, n, 0); M[KINDS + n] = 0xFF
            for i in range(13, 17): M[a + i] = 0                                             # it takes its experience and gil along
            return
        acts = self.row(n)[7]
        if acts != 0xFF:
            r = self.b[0x31020 + 16 * acts:][:16]
            if self.chance(0, 128) < r[0]: self.monster_casts(n, self.next(a + 7, r, 7, 2)); return
            if self.chance(0, 128) < r[1]: self.monster_casts(n, 0x42 + self.next(a + 8, r, 3, 11) & 0xFF); return
        self.bite(n, self.one_member())

    def next(self, at, row, mask, first):
        """The list is gone through in order, from the front again after its end (FF)."""
        while True:
            i = self.mem[at] & mask; self.mem[at] = i + 1
            if row[first + i] != 0xFF: return row[first + i]
            self.mem[at] = 0

    def member_acts(self, m):
        """0C:A357."""
        M = self.mem; what, x, y = M[ORDERS + 4 * m:][:3]; a = self.member(m)
        if what & 0x04: self.attack(m, y)
        elif what & 0x08: M[0x6039 + M[0x68A7 + m]] = M[0x6039 + M[0x68A7 + m]] - 1 & 0xFF; self.member_casts(m, x, y, 1)
        elif what & 0x10: self.member_casts(m, x, y, 2)
        elif what & 0x20: self.run(m)
        elif what & 0x40: M[0x6320 + M[0x68A7 + m]] = M[0x6320 + M[0x68A7 + m]] - 1 & 0xFF; self.member_casts(m, x, y, 0)
        elif M[a + 1] & ASLEEP:
            if least(self.word(a + 12) - self.chance(0, 80)): self.wake(m, ASLEEP); self.said.append(0x27)
            else: self.said.append(0x28)
        elif M[a + 1] & STUNNED:
            if self.number() & 3: self.said.append(0x2A)
            else: self.wake(m, STUNNED); self.said.append(0x29)

    def wake(self, m, state): self.mem[self.fighter(m) + 2] &= ~state & 0xFF; self.mem[self.member(m) + 1] &= ~state & 0xFF

    def run(self, m):
        """0C:A3D8. The level is meant, but the program reads byte 26 (hex) of the fighter's 18 bytes: the state of the fighter two places on, or for the last two what lies behind."""
        if not self.mem[0x6BAE]:
            luck = self.mem[self.member(m) + 0x14]
            if self.mem[0x6D91] & 1 or not least(luck - self.chance(0, self.mem[self.fighter(m) + 0x26] + 0x0F & 0xFF)): self.said.append(0x24); return
        self.said.append(0x26); self.mem[0x6B86] = 3; raise Over(3)

    # ---- a round
    def order(self):
        M = self.mem; M[TURNS:TURNS + 13] = bytes([0, 1, 2, 3, 4, 5, 6, 7, 8, 0x80, 0x81, 0x82, 0x83])
        for _ in range(17): i = self.chance(0, 12); j = self.chance(0, 12); M[TURNS + i], M[TURNS + j] = M[TURNS + j], M[TURNS + i]

    def over(self):
        if all(self.down(m) for m in range(4)): self.mem[0x6B86] = self.mem[0x6B86] + 1 & 0xFF; raise Over(1)
        if not any(self.there(n) for n in range(9)): self.mem[0x6B86] = 2; raise Over(2)

    def round(self):
        """0C:A169."""
        M = self.mem; M[0x6B86] = 0; self.order()
        try:
            for i in range(13):
                who = M[TURNS + i]
                if who < 0x80 and (not self.there(who) or M[0x6BAE]): continue
                self.now = (0, 0, 0)                                                    # state, number and side (1 member) of the last who was struck
                if who < 0x80: self.monster_acts(who)
                else: self.member_acts(who & 3)
                state, target, member = self.now
                if state & (DEAD | STONE):
                    if member: self.cancel(target & 3)
                    else: M[KINDS + target] = 0xFF
                    self.over()
            M[0x6BAE] = 0; self.after()
        except Over as e: return e.args[0]
        return 0

    def after(self):
        """0C:A2A6: poison takes 2, monsters that regenerate get 3."""
        M = self.mem
        for m in range(4):
            a = self.member(m)
            if M[a + 1] & POISON:
                self.put(a + 10, least(self.word(a + 10) - 2))
                if not self.word(a + 10): M[a + 1] = DEAD; self.cancel(m)
        for n in range(M[0x6C93]):
            r = self.row(n)
            if r[16] & 0x80: self.put(self.monster(n) + 2, min(self.word(self.monster(n) + 2) + 3, r[4] | r[5] << 8))
        self.over()

    # ---- after the battle
    def share(self):
        """0B:9B2C: the experience of all monsters that did not run, divided among those who stand; at least 1."""
        total = sum(self.word(self.monster(n) + 13) for n in range(9)) & 0xFFFF; return total // sum(not self.down(m) for m in range(4)) or 1

    def wins(self, m, share):
        """0B:9BB0: a member gets its experience and rises by one level at most."""
        M = self.mem; a = self.member(m)
        if M[a + 1] & 3 in (1, 2): pass
        else:
            v = int.from_bytes(M[a + 7:a + 10], 'little') + share; v = 999999 if v >= 1000000 else v; M[a + 7:a + 10] = v.to_bytes(3, 'little')
            if v >= self.needs(M[a + 0x26]) and M[a + 0x26] != 49: self.rises(m)
        if M[a + 0x26] == 49: M[a + 0x16] = M[a + 0x17] = 0
        else: self.put(a + 0x16, self.needs(M[a + 0x26]) - int.from_bytes(M[a + 7:a + 10], 'little') & 0xFFFF)

    def needs(self, level): return int.from_bytes(self.b[0x2D000 + 3 * level:][:3], 'little')

    def rises(self, m):
        """0B:9C14."""
        M = self.mem; a = self.member(m); c = M[a]; row = 2 * M[a + 0x26]; M[a + 0x26] += 1
        at = 0x2C000 + (self.b[0x2DDF4 + 2 * c] | self.b[0x2DDF5 + 2 * c] << 8) - 0x8000 + row; rises, charges = self.b[at], self.b[at + 1]; up = lambda i, by, most: M.__setitem__(a + i, min(M[a + i] + by, most))
        up(0x21, self.b[0x2DDDC + c], 200); up(0x25, self.b[0x2DDE8 + c], 200)
        if c not in (0, 1):
            for i in range(8):
                q = MAGIC + 0x40 * m + 0x28 + i; M[q] += charges >> i & 1
                if M[q] == (5 if c in (6, 7) else 10): M[q] -= 1
        gain = (M[a + 0x13] >> 2) + 1 + (self.chance(20, 25) if rises & 0x20 else 0); v = self.word(a + 12) + gain; self.put(a + 12, 999 if v >= 1000 else v); rose = []
        for i in range(5):
            r = 1 if rises & 0x10 >> i or not self.number() & 3 else 0; rose.append(r)
            if M[a + 0x10 + i] + r != 100: M[a + 0x10 + i] += r
        if rose[0] and not M[a + 0x10] & 1: up(0x20, 1, 200)
        if rose[1]: up(0x23, 1, 200)
        if c in (2, 8) and not any(M[a + i] & 0x80 for i in range(0x18, 0x1C)): M[a + 0x22] = M[a + 0x26] + 1; M[a + 0x20] = 2 * (M[a + 0x26] + 1)


class Oracle:
    """The program itself on the bench. Bank 0C (or 0B) at 8000, the fixed bank at C000; what only draws, waits or sounds is left out."""
    SHOW = (0xFE00, 0xA07C, 0xF218, 0xF20F, 0xF21E, 0xF230, 0xF22A, 0xF22D, 0x9E70, 0xBEB8, 0xBBFA, 0xBBFF, 0xAB2F, 0xA0FC, 0xA0E6, 0xAA50, 0xB0CD, 0xB0B4, 0xB074, 0xB05E, 0xB042)

    def __init__(self, rom):
        self.rom = rom; self.b = b = mos6502.Bench(); b.lay(0xC000, rom.b[0x3C000:0x40000]); self.said = []; quiet = lambda bench: None
        for at in self.SHOW: b.hooks[at] = quiet
        b.hooks[0xAA50] = lambda bench: self.standing(); b.hooks[0xA09D] = lambda bench: self.said.append(bench.cpu.a)
        b.hooks[0xB0F2] = lambda bench: self.message(); b.hooks[0xB13D] = lambda bench: self.said.append(('spell', bool(bench.mem[0x685C])))
        for at in (0x9FFF, 0xA0A2): b.hooks[at] = quiet

    def message(self):
        c = self.b.cpu; back = self.b.mem[0x100 + (c.sp + 1 & 0xFF)] | self.b.mem[0x100 + (c.sp + 2 & 0xFF)] << 8
        if not 0xBAF8 <= back <= 0xBB3F: self.said.append(c.a)                              # the words for each new state (0C:BAF8) are not compared

    def standing(self):
        """What 0C:980C notes for the screen and the choice of a target uses: who is dead, who is stone."""
        m = self.b.mem; m[0x6AD1] = sum((m[0x6101 + 0x40 * i] & 1) << i for i in range(4)); m[0x6AD2] = sum((m[0x6101 + 0x40 * i] >> 1 & 1) << i for i in range(4))

    def run(self, bank, at, mem, numbers=None, a=0, x=0, y=0):
        b = self.b; b.lay(0x8000, self.rom.b[bank * 0x4000:(bank + 1) * 0x4000]); b.lay(0, mem[:0x8000]); b.lay(numbers_at(self.rom), numbers or self.rom.b[0x30000 + numbers_at(self.rom):][:256]); self.said = []; self.standing()
        b.call(at, a, x, y); return bytearray(b.mem[:0x8000])

def battle(rom, rnd):
    """A battle drawn by chance: four members with numbers as they occur, one to nine monsters, orders, and states."""
    mem = bytearray(0x8000); numbers = bytes(rnd.randrange(256) for _ in range(256)); model = Model(rom, mem, numbers); pick = lambda *v: rnd.choice(v); mem[DRAWN] = rnd.randrange(256)
    state = lambda: pick(0, 0, 0, 0, 0, POISON, DARK, STUNNED, ASLEEP, MUTE, DEAD, STONE, POISON | DARK, STUNNED | POISON)
    for m in range(4):
        a = model.member(m); mem[a] = rnd.randrange(12); most = pick(1, 30, 120, 500, 999); model.put(a + 12, most); mem[a + 1] = state(); model.put(a + 10, 0 if mem[a + 1] & DEAD else rnd.randint(1, most))
        for i in range(5): mem[a + 0x10 + i] = pick(1, 5, 12, 40, 99)
        mem[a + 0x26] = pick(0, 1, 5, 20, 48, 49); level = mem[a + 0x26]; model.put(a + 7, rnd.randrange(0x10000)); mem[a + 9] = pick(0, 1, 5, 14)
        for i, v in ((0x20, pick(1, 10, 60, 200)), (0x21, pick(5, 40, 90, 160, 200)), (0x22, pick(0, 10, 50, 120)), (0x23, pick(20, 53, 90, 180)), (0x24, pick(0, 0, 0x10, 0x72, 0xFF)), (0x25, pick(10, 20, 80, 160, 200))): mem[a + i] = v
        for i in range(4): mem[a + 0x18 + i] = pick(0, rnd.randint(1, 40)); mem[a + 0x1C + i] = pick(0, rnd.randint(1, 40))
        if mem[a + 0x18] and rnd.random() < 0.7: mem[a + 0x18] |= 0x80
        for i in range(8): mem[MAGIC + 0x40 * m + 0x20 + i] = mem[MAGIC + 0x40 * m + 0x28 + i] = rnd.randint(1, 9)
    mem[0x6039] = mem[0x603A] = 9; many = rnd.randint(1, 9); mem[0x6C93] = many
    for n in range(9): mem[KINDS + n] = 0xFF
    for n in range(many): mem[KINDS + n] = rnd.randrange(128)
    mem[0x6D91] = pick(0, 0, 0, 1); mem[0x6D90] = pick(0, 4, 40, 90); return mem, numbers, model


def orders(rom, mem, rnd):
    for m in range(4):
        a = MEMBERS + 0x40 * m; o = ORDERS + 4 * m
        if mem[a + 1] & (DEAD | STONE | STUNNED | ASLEEP): mem[o:o + 3] = bytes([mem[a + 1] & 3, 0, 0]); continue
        what = rnd.choice((4, 4, 4, 8, 0x10, 0x20, 0x40, 0x40, 0x40)) if rnd.random() < 0.97 else 0; there = [n for n in range(9) if mem[KINDS + n] != 0xFF]; mem[o] = what
        if what == 4: mem[o + 1:o + 3] = bytes([0, rnd.choice(there)])
        elif what == 8: i = rnd.randrange(2); mem[o + 1:o + 3] = bytes([0x40 + i, 0x80 | rnd.randrange(4)]); mem[0x68A7 + m] = i; mem[0x68A3 + m] = 2
        elif what in (0x10, 0x40):
            i = rnd.randrange(64); whom = rom.b[0x301E0 + 8 * i + 3]; mem[o + 1:o + 3] = bytes([i, 0xFF if whom & 1 else rnd.choice(there) if whom & 2 else 0x80 | m if whom & 4 else 0xFE if whom & 8 else 0x80 | rnd.randrange(4)])
            if what == 0x10 and rnd.random() < 0.1: mem[o + 1] = 0xFF                          # a piece that casts nothing
            mem[0x68A7 + m] = 0x40 * m + i // 8


def places(a, b): return ['%04X: %02X, program %02X' % (i, a[i], b[i]) for lo, hi in ((0x6000, 0x6400), (FIGHTERS, FIGHTERS + 0x55), (DRAWN, DRAWN + 1), (ORDERS, ORDERS + 16), (KINDS, KINDS + 9), (MONSTERS, MONSTERS + 180), (0x6B86, 0x6B87)) for i in range(lo, hi) if a[i] != b[i]]


def checks(rom, cases=400, seed=1):
    rnd = random.Random(seed); real = Oracle(rom); out = []; tried = set(); ends = {}
    good = [0] * 6; first = [None] * 6
    def judge(i, mine, after, extra=True, note=None):
        d = places(mine, after)
        if not d and extra: good[i] += 1
        elif first[i] is None: first[i] = (d[:8], note)
    for _ in range(cases):
        mem, numbers, model = battle(rom, rnd)
        after = real.run(0x0C, 0xACEB, mem, numbers)
        for m in range(4): model.ready(m)
        judge(0, mem, after)
        before = bytearray(mem); kinds = [mem[KINDS + n] for n in range(mem[0x6C93])]; after = real.run(0x0C, 0xAF64, before, numbers)
        for n, k in enumerate(kinds): model.field(n, k)
        judge(1, mem, after)
        for n in range(mem[0x6C93]):                                                        # wounded, changed and fallen monsters
            a = MONSTERS + 20 * n; hp = model.word(a + 2)
            if rnd.random() < 0.4: model.put(a + 2, rnd.randint(1, hp))
            if rnd.random() < 0.3: mem[a + 6] = rnd.choice((POISON, DARK, STUNNED, ASLEEP, MUTE, CONFUSED, MUTE | DARK))
            if rnd.random() < 0.2: mem[a + 9] = rnd.choice((0, 60, 100, 255))
            if rnd.random() < 0.1: mem[a + 5] = rnd.choice((0, 2))
            if n and rnd.random() < 0.15: mem[KINDS + n] = 0xFF; mem[a + 6] = 1
        if all(model.down(m) for m in range(4)): mem[MEMBERS + 1] = mem[FIGHTERS + 2] = 0; model.put(MEMBERS + 10, 1)
        orders(rom, mem, rnd); mem[0x6BAE] = rnd.random() < 0.1
        start = bytearray(mem); model.said = []; end = model.round(); after = real.run(0x0C, 0xA169, start, numbers); ends[end] = ends.get(end, 0) + 1
        judge(2, mem, after, model.said == real.said, (end, model.said, real.said)); tried |= {w for w in model.said if type(w) is int}
        # winning
        for m in range(4):
            if rnd.random() < 0.5: v = max(model.needs(min(mem[MEMBERS + 0x40 * m + 0x26], 48)) - rnd.choice((1, 5, 200)), 0); mem[MEMBERS + 0x40 * m + 7:MEMBERS + 0x40 * m + 10] = v.to_bytes(3, 'little')
        if not all(model.down(m) for m in range(4)):
            share = model.share(); mem[0x6878] = share & 0xFF; mem[0x6879] = share >> 8; start = bytearray(mem); b = real.b
            for m in range(4): model.wins(m, share)
            for at in (0x9DC5, 0x9F57, 0x9F66, 0x9F78): b.hooks[at] = lambda bench: None
            after = start
            for m in range(4): after = real.run(0x0B, 0x9B7F, after, numbers, m)
            for at in (0x9DC5, 0x9F57, 0x9F66, 0x9F78): del b.hooks[at]
            judge(3, mem, after); good[4] += 1
    out.append(('members ready for battle as in the program (0C:ACEB)', good[0], cases, first[0])); out.append(('monsters put in place as in the program (0C:AF64)', good[1], cases, first[1]))
    out.append(('rounds that leave the same memory, say the same and draw as many numbers (0C:A169); ends %s' % dict(sorted(ends.items())), good[2], cases, first[2]))
    out.append(('parties of which each gets its experience and rises as in the program (0B:9B7F)', good[3], good[4], first[3])); return out


def findings(rom, cases=200, seed=1):
    """What the rules do that a player would not expect, each tried on the program itself: [(what, cases that show it, cases)]."""
    rnd = random.Random(seed); real = Oracle(rom); out = []
    def fresh(kind=0, many=2):
        mem, numbers, model = battle(rom, rnd); mem[0x6D91] = mem[0x6D90] = 0
        for m in range(4): a = model.member(m); mem[a + 1] = 0; model.put(a + 12, 500); model.put(a + 10, 500); mem[a] = 0; mem[a + 0x18:a + 0x20] = bytes(8)
        for n in range(9): mem[KINDS + n] = kind if n < many else 0xFF
        mem[0x6C93] = many
        for m in range(4): model.ready(m)
        for n in range(many): model.field(n, kind)
        return mem, numbers, model
    def turn(at, mem, numbers, a=0, x=0, y=0): return real.run(0x0C, at, mem, numbers, a, x, y)
    say = lambda what, f: out.append((what, sum(bool(f()) for _ in range(cases)), cases))

    def weapon():
        mem, numbers, model = fresh(); w = rnd.randint(1, 40); mem[MEMBERS + 0x18] = 0x80 | w; after = turn(0xACEB, mem, numbers); return after[FIGHTERS + 13] == after[FIGHTERS + 14] == 0 and after[FIGHTERS + 15] == w
    say("a weapon goes into battle without what it is strong against and without its elements, and its number in the list of weapons is taken for its critical value (0C:AD79, 0C:AD9C)", weapon)

    def sleeper():
        mem, numbers, model = fresh(rnd.randrange(128)); mem[MONSTERS + 6] = ASLEEP; return not turn(0xB197, mem, numbers)[MONSTERS + 6] & ASLEEP
    say('a monster that sleeps wakes at its next turn, whatever number is drawn (0C:B1D4 takes the number from the wrong place)', sleeper)

    def cast(number, of, side=0x80):
        mem, numbers, model = fresh(); mem[FIGHTERS + 5] = 200; after = turn(0xB3C5, mem, numbers, number, side); lo = FIGHTERS if side & 0x80 else MONSTERS
        return mem[lo:lo + of] == after[lo:lo + of] and mem[MEMBERS:MEMBERS + 0x100] == after[MEMBERS:MEMBERS + 0x100]
    kinds = {k: [i for i in range(64) if rom.row('spells', i)['kind'] == k] for k in range(19)}
    say('the spells that raise the damage of a member (kinds 11 and 13) leave all its numbers as they were', lambda: all(cast(i, 0x48) for i in kinds[11] + kinds[13]))
    say('the spells that would lower the evade of monsters (kind 14) change nothing', lambda: all(cast(i, 40, 0) for i in kinds[14]))
    say('the spell that takes away what a monster keeps off (kind 17) says so and changes nothing that is kept', lambda: all(cast(i, 40, 0) for i in kinds[17]))

    def touch():
        k = rnd.choice([i for i in range(128) if rom.row('monsters', i)['touch'] == POISON and not rom.row('monsters', i)['weak'] & 2]); mem, numbers, model = fresh(k); ends = []
        for keeps in (0, rom.row('monsters', k)['touch_element']): mem[FIGHTERS + 10] = keeps; ends.append(turn(0xA581, mem, numbers)[MEMBERS + 1])
        return ends[0] == ends[1]
    say('who keeps off the element of a monster\'s touch (byte 14) is poisoned as easily as anyone: the touch is held against the monster\'s own weakness (0C:A5BA)', touch)

    def running():
        mem, numbers, model = fresh(); mem[0x300:0x304] = bytes([0x20, 0xD8, 0xA3, 0x60]); mem[MEMBERS + 0x14] = 15; numbers = bytes([rnd.randrange(16, 240)]) * 256; ends = []      # a call of 0C:A3D8, which returns past its caller
        for level, state in ((0, 0), (49, 0), (0, 0xC0)): mem[MEMBERS + 0x26] = level; mem[FIGHTERS + 0x26] = state; after = turn(0x300, mem, numbers); ends.append((after[0x6B86], after[0x6858]))
        return ends[0] == ends[1] and ends[0] != ends[2]
    say('the level does not count when a member runs; the state of the member two places on does (0C:A3EB reads the wrong record)', running)

    def mute():
        mem, numbers, model = fresh(); mem[MEMBERS + 1] = MUTE; after = turn(0xB3BD, mem, numbers, 0x40, 0x81, 0); return real.said == [3] and after[MEMBERS:MEMBERS + 0x100] == mem[MEMBERS:MEMBERS + 0x100]
    say('a mute member cannot use a thing either (0C:B3EF)', mute)

    def rise():
        mem, numbers, model = fresh(); mem[MEMBERS + 0x26] = 0; mem[MEMBERS + 7:MEMBERS + 10] = bytes(3); mem[0x6878], mem[0x6879] = 0x50, 0xC3
        for at in (0x9DC5, 0x9F57, 0x9F66, 0x9F78): real.b.hooks[at] = lambda bench: None
        after = real.run(0x0B, 0x9B7F, mem, numbers, 0)
        for at in (0x9DC5, 0x9F57, 0x9F66, 0x9F78): del real.b.hooks[at]
        return after[MEMBERS + 0x26] == 1 and model.needs(1) < 50000
    say('a battle gives one level at most, even with 50,000 experience at level 1 (0B:9C14)', rise)

    def mind():
        ends = []; mem, numbers, model = fresh(); i = rnd.randrange(64)
        for v in (1, 99): mem[MEMBERS + 0x12] = v; after = turn(0xB3C5, mem, numbers, i, 0); after[MEMBERS + 0x12] = 0; ends.append(after[0x6000:0x6400] + after[0x6800:0x6848] + after[KINDS:MONSTERS + 180])
        return ends[0] == ends[1]
    say('intelligence changes nothing about any of the 64 spells', mind)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--findings', action='store_true'); a.add_argument('--cases', type=int, default=400); a.add_argument('--seed', type=int, default=1)
    a = a.parse_args(); rom = ff1_nes.Rom(a.rom); bad = 0
    if a.check:
        for what, good, of, first in checks(rom, a.cases, a.seed):
            bad += good != of; print('%s  %d of %d  %s' % ('ok  ' if good == of else 'open', good, of, what))
            if first and good != of: print('      first difference: %s' % (first,))
    if a.findings:
        for what, good, of in findings(rom, min(a.cases, 200), a.seed): bad += good != of; print('%s  %d of %d  %s' % ('ok  ' if good == of else 'open', good, of, what))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
