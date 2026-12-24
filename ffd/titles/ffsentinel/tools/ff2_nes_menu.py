#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): what things and spells do when used from the menu, outside battle.

  python3 -B tools/ff2_nes_menu.py ROM.nes --check               # the rules as written here beside the program on the 6502 bench
  python3 -B tools/ff2_nes_menu.py ROM.nes --check --cases 2000 --seed 5
  python3 -B tools/ff2_nes_menu.py ROM.nes --english PROTO.nes --things   # the twelve things and five spells of the menu, in words

The menu is in bank 0E (0E:ACC4). A thing is used by choosing it twice (0E:A8A6): things 10 to 1B work,
the books 98 to BF teach a spell, everything else is refused. Five spells work from the menu (0E:AB75).
``Model`` is the rules in plain Python on a memory of 64 KiB; ``Oracle`` runs the cartridge's own
routines for the same memory. Reads the owner's file only.
"""
import argparse, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes

DRAWS = 0x3F900                                                # 0F:F900: 256 numbers that 0F:C5AD draws from, by the place in F5 (F6 says which way it walks)
MASKS = 0x3A722                                                # 0E:A722: the states one cure-all spell takes away, by its level
CURES = (0x04, 0x40, 0x08, 0x20, 0x10, 0x02, 0x80)             # things 11 to 17: the state each takes away (0E:A9C1 to 0E:A9F7)
THING, CURE, LIFE, HEAL, WARP, COST, BUZZ = 0xA9AA, 0xA61B, 0xA6A5, 0xA6F4, 0xA83A, 0xAC85, 0xDE67
SPELLS = {0xD0: 'goes back as many maps as its level, in a map only and not where 19 is set, bit 7 of 00:9400 + map (0F:D134, 0E:AB7B, 0E:ABDB)', 0xD4: 'gives hit points (0E:AC16, 0E:A61B)', 0xD5: 'raises the dead (0E:AC2F, 0E:A6A5)',
          0xD7: 'takes states away, more of them with its level (0E:AC43, 0E:A6F4)', 0xE6: 'out to the world from a map, at the cost of hit points (0E:ABB3, 0E:A83A)'}
STATES = {0x02: 'blind', 0x04: 'poisoned', 0x08: 'cursed', 0x10: 'without memory of spells', 0x20: 'a toad', 0x40: 'stone', 0x80: 'dead'}


class Model:
    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def draw(self, mem):
        """0F:C5AD: the place walks up or down; when it comes round to 0 the way is turned (F6 + A0)."""
        mem[0xF5] = mem[0xF5] + (-1 if mem[0xF6] & 0x80 else 1) & 0xFF
        if not mem[0xF5]: mem[0xF6] = mem[0xF6] + 0xA0 & 0xFF
        return self.b[DRAWS + mem[0xF5]]

    def upto(self, mem, n):
        """0E:A7A3: n and up to n - 1 more."""
        return n + (n * self.draw(mem) >> 8) & 0xFF

    @staticmethod
    def word(mem, at): return mem[at] | mem[at + 1] << 8

    @staticmethod
    def put(mem, at, v): mem[at], mem[at + 1] = v & 0xFF, v >> 8 & 0xFF

    def more(self, mem, x, at, amount):
        """0E:A91F and 0E:A954: add to hit points (at = 8) or magic points (at = 0C), not past the most."""
        v = self.word(mem, 0x6100 + at + x) + amount & 0xFFFF; top = self.word(mem, 0x6102 + at + x); self.put(mem, 0x6100 + at + x, top if v >= top else v)

    def fill(self, mem, x, at): mem[0x6100 + at + x:0x6102 + at + x] = mem[0x6102 + at + x:0x6104 + at + x]

    def thing(self, mem, x, n):
        """0E:A9AA: thing 10 + n used on the member at 6100 + x. True when it is refused (the buzz); then nothing is used up."""
        state = mem[0x6101 + x]
        if n == 0 or n >= 8:
            if n == 0x0B:
                for y in range(0, 0x100, 0x40):
                    if not mem[0x6101 + y] & 0xC0: self.fill(mem, y, 0x0C); self.fill(mem, y, 8)
                return False
            if state & 0xC0: return True
            if n == 0: self.more(mem, x, 8, self.upto(mem, 0x1E))
            elif n == 8: self.fill(mem, x, 0x0C); self.fill(mem, x, 8)
            elif n == 9: self.more(mem, x, 0x0C, self.upto(mem, 0x14))
            else: self.more(mem, x, 8, self.upto(mem, 0x64))
            return False
        mask = CURES[n - 1]
        if not state & mask: return True
        mem[0x6101 + x] = state & ~mask & 0xFF
        if mask & 0x80: mem[0x6108 + x] = 1
        return False

    def level(self, mem, x, slot): return mem[0x6210 + x + 2 * slot]

    def there(self, mem, x): return not mem[0x6235 + x] & 0x80

    def cure(self, mem, x, slot, one, who=None):
        """0E:A61B: spell D4 cast by the member at x (its spell in ``slot``) on the member at ``who``, or on all. True when refused."""
        def give(y, base):
            if self.there(mem, y) and not mem[0x6101 + y] & 0xC0: self.more(mem, y, 8, self.upto(mem, base) * (self.level(mem, x, slot) + 1) & 0xFFFF)
        wants = lambda y: not mem[0x6101 + y] & 0xC0 and self.word(mem, 0x6108 + y) < self.word(mem, 0x610A + y)
        if one:
            if not wants(who): return True
            give(who, 0x28); return False
        if not any(wants(y) for y in (0, 0x40, 0x80) + (() if mem[0x62F5] & 0x80 else (0xC0,))): return True
        for y in range(0, 0x100, 0x40): give(y, 0x0A)
        return False

    def risen(self, mem, x, slot, y):
        """0E:A80E: the most hit points divided by 16 less the spell's level."""
        self.put(mem, 0x6108 + y, self.word(mem, 0x610A + y) // (16 - self.level(mem, x, slot)))

    def away(self, mem, y, mask):
        """0E:A744: the states of ``mask`` taken away; one who was dead has 1 in the low byte of the hit points."""
        if mem[0x6101 + y] & mask & 0x80: mem[0x6108 + y] = 1
        mem[0x6101 + y] &= ~mask & 0xFF

    def anyone(self, mem, mask):
        return bool((mem[0x6101] | mem[0x6141] | mem[0x6181] | (0 if mem[0x62F5] & 0x80 else mem[0x61C1])) & mask)

    def life(self, mem, x, slot, one, who=None):
        """0E:A6A5: spell D5. On one: must be dead. On all: every dead member who is there rises with half of it. True when refused."""
        if one:
            if not mem[0x6101 + who] & 0x80: return True
            self.away(mem, who, 0x80); self.risen(mem, x, slot, who); return False
        if not self.anyone(mem, 0x80): return True
        for y in range(0, 0x100, 0x40):
            if self.there(mem, y) and mem[0x6101 + y] & 0x80:
                mem[0x6101 + y] &= 0x7F; self.risen(mem, x, slot, y); self.put(mem, 0x6108 + y, self.word(mem, 0x6108 + y) >> 1)
        return False

    def heal(self, mem, x, slot, one, who=None):
        """0E:A6F4: spell D7. The states come from the list at 0E:A722: one place further for a single member than for all. True when refused."""
        mask = self.b[MASKS + self.level(mem, x, slot) + (2 if one else 1)]
        if one:
            if not mem[0x6101 + who] & mask: return True
            self.away(mem, who, mask); return False
        if not self.anyone(mem, mask): return True
        for y in (0, 0x40, 0x80) + (() if mem[0x62F5] & 0x80 else (0xC0,)):
            if mem[0x6101 + y] & mask: self.away(mem, y, mask)
        return False

    def warp(self, mem, x, slot):
        """0E:A83A: spell E6 leaves the caster the hit points divided by 16 less the level, 1 at least."""
        self.put(mem, 0x6108 + x, self.word(mem, 0x6108 + x) // (16 - self.level(mem, x, slot)) or 1)

    def cost(self, mem, x, slot):
        """0E:AC85: the level and one more in magic points; two points for the spell, and at 100 the next level (to 16 as shown)."""
        at = 0x6210 + x + 2 * slot; mem[0xE0] = 0x42; self.put(mem, 0x610C + x, self.word(mem, 0x610C + x) - mem[at] - 1 & 0xFFFF)
        points = mem[at + 1] + 2 & 0xFF
        if points < 100: mem[at + 1] = points
        elif mem[at] + 1 & 0xFF < 0x10: mem[at] += 1; mem[at + 1] = 0

    def enough(self, mem, x, slot):
        """0E:AB5E: may the spell be cast: the magic points are not below the level and one more (or 256 and more)."""
        return bool(mem[0x610D + x]) or mem[0x610C + x] >= self.level(mem, x, slot) + 1


class Oracle:
    """The program's own routines on the bench: bank 0E at 8000, the fixed bank at C000; the buzz is counted, not played."""
    KEPT = ((0x6000, 0x6300),)

    def __init__(self, rom):
        import mos6502
        self.rom = rom; self.b = mos6502.Bench(); self.b.lay(0xC000, rom.b[0x3C000:0x40000]); self.b.lay(0x8000, rom.b[0x38000:0x3C000]); self.buzzes = 0
        self.b.hooks[BUZZ] = lambda bench: setattr(self, 'buzzes', self.buzzes + 1)

    def run(self, at, mem, **zero):
        """Lay the memory and the given bytes of the zero page, run, and give (carry, the memory after)."""
        self.b.lay(0, mem[:0x8000])
        for k, v in zero.items(): self.b.mem[int(k[1:], 16)] = v
        c = self.b.call(at); return bool(c.c), bytearray(self.b.mem[0:0x10000])


def memory(rnd):
    mem = bytearray(0x10000); mem[0x6000:0x6300] = rnd.randbytes(0x300); mem[0xF5], mem[0xF6] = rnd.randrange(256), rnd.randrange(256)
    for x in range(0, 0x100, 0x40):
        top, mtop = rnd.choice((30, 200, 999, 4000, 9999)), rnd.choice((5, 40, 300, 999))
        Model.put(mem, 0x610A + x, top); Model.put(mem, 0x6108 + x, rnd.choice((0, 1, top // 3, top - 5 if top > 5 else top, top))); Model.put(mem, 0x610E + x, mtop); Model.put(mem, 0x610C + x, rnd.choice((0, mtop // 2, mtop - 3, mtop)))
        mem[0x6101 + x] = rnd.choice((0, 0, 0, 0x80, 0x40, 0x04, 0x02, 0x08, 0x20, 0x10, 0x06, 0xA4, rnd.randrange(256))); mem[0x6235 + x] = rnd.choice((0, 1, 1, 0x81 if x == 0xC0 else 0))
        for slot in range(16): mem[0x6210 + x + 2 * slot] = rnd.randrange(16); mem[0x6211 + x + 2 * slot] = rnd.choice((0, 50, 97, 98, 99, rnd.randrange(100), rnd.randrange(256)))
    return mem


def same(a, b): return a[0x6000:0x6300] == b[0x6000:0x6300] and a[0xF5:0xF7] == b[0xF5:0xF7]


def checks(rom, cases=300, seed=1):
    m, o, rnd = Model(rom), Oracle(rom), random.Random(seed); out = []; say = lambda *a: out.append(a)
    good = 0
    for i in range(cases):
        mem = memory(rnd); x = rnd.choice((0, 0x40, 0x80, 0xC0)); n = i % 12; mine = bytearray(mem)
        carry, theirs = o.run(THING, mem, z6E=x, z08=n); good += m.thing(mine, x, n) == carry and same(mine, theirs)
    say('a thing used from the menu (0E:A9AA, things 10 to 1B): refused or not, and the memory after', good, cases)
    for name, at, fn in (('Cure', CURE, m.cure), ('Life', LIFE, m.life), ('the spell that takes states away', HEAL, m.heal)):
        good = 0
        for i in range(cases):
            mem = memory(rnd); x, who = rnd.choice((0, 0x40, 0x80, 0xC0)), rnd.choice((0, 0x40, 0x80, 0xC0)); slot = rnd.randrange(16); one = bool(i & 1); mine = bytearray(mem)
            mem[0x79F0], mem[0x79F1] = 0, 0x10 if one else 0             # the cursor: on a member, or on all (0E:A61B)
            carry, o_mem = o.run(at, mem, z6E=who, z0A=x, z08=slot)
            good += fn(mine, x, slot, one, who) == carry and same(mine, o_mem)
        say('%s cast from the menu, on one member and on all (0E:%04X)' % (name, at), good, cases)
    good = 0
    for i in range(cases):
        mem = memory(rnd); x = rnd.choice((0, 0x40, 0x80, 0xC0)); slot = rnd.randrange(16); mine = bytearray(mem); mine2 = bytearray(mem)
        _c, theirs = o.run(WARP, mem, z6E=x, z0A=x, z08=slot); m.warp(mine, x, slot); ok = same(mine, theirs)
        _c, theirs = o.run(COST, mem, z6E=x, z80=slot); m.cost(mine2, x, slot); good += ok and same(mine2, theirs) and theirs[0xE0] == 0x42
    say('what the spell out of a map costs in hit points (0E:A83A), and what a spell cast from the menu costs and teaches (0E:AC85)', good, cases)
    masks = list(rom.b[MASKS:MASKS + 18])
    say('the list of states the cure-all takes away grows by one state a level up to the seventh, then stays (0E:A722)', masks == [0, 2, 6, 0x0E, 0x1E, 0x3E, 0x7E] + [0xFE] * 11, True)
    return out


def things(rom):
    """The menu's things and spells in words."""
    out = ['thing %02X %s: %s' % (0x10 + n, rom.name(0x10 + n), text) for n, text in enumerate((
        '30 to 59 hit points; not for the dead or stone', *('takes away: %s%s' % (STATES[c], '; the member rises with 1 hit point' if c == 0x80 else '') for c in CURES),
        'all hit points and magic points; not for the dead or stone', '20 to 39 magic points; not for the dead or stone', '100 to 199 hit points; not for the dead or stone',
        'all hit points and magic points for every member neither dead nor stone; on the world only'))]
    out.append('things 98 to BF: a book teaches the spell C0 to E7 of the same place to a member who has a free one of 16 places, does not know it and is not dead, stone, a toad or without memory')
    out += ['spell %02X %s: %s' % (k, rom.name(k), v) for k, v in SPELLS.items()]
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--english', metavar='PROTOTYPE')
    a.add_argument('--cases', type=int, default=300); a.add_argument('--seed', type=int, default=1); a.add_argument('--things', action='store_true')
    a = a.parse_args(); rom = ff2_nes.Rom(a.rom)
    if not rom.known: sys.exit('not the Japanese cartridge')
    if a.english: rom.other = ff2_nes.Rom(a.english)
    bad = 0
    if a.check:
        for what, good, of in checks(rom, a.cases, a.seed): bad += good != of; print('%s  %s  %s' % ('ok  ' if good == of else 'open', '%d of %d' % (good, of) if type(of) is int else '', what))
    if a.things:
        for line in things(rom): print(line)
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
