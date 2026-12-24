#!/usr/bin/env python3
"""Final Fantasy, Famicom and NES: magic, things, equipment, shops and the save outside battle, written down and run beside the program on the 6502 bench.

  python3 -B tools/ff1_nes_menu.py ROM.nes --check [--cases 300]
  python3 -B tools/ff1_nes_menu.py ROM.nes --findings
  python3 -B tools/ff1_nes_menu.py ROM.nes --read GAME.sav          # what a save holds (8 KiB, 6000 to 7FFF)

The program's places are kept: members from 6100, magic from 6300, the purse at 601C, things from 6020. Evidence: docs/games/ff1-nes.md."""
import argparse, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_nes, mos6502

MEMBERS, MAGIC, GIL, CLOCK = 0x6100, 0x6300, 0x601C, 0xF0            # F0 counts the pictures of the screen; the menu takes its numbers by chance from it
#: magic that works outside battle: number of the spell -> (routine in bank 0E, what). The rest says that it cannot be used here (0E:AF67).
SPELLS = {0x00: (0xAF6F, 'one', 0x10, 0x0F), 0x10: (0xAF77, 'one', 0x20, 0x1F), 0x20: (0xAF7F, 'one', 0x40, 0x3F), 0x30: (0xAFC0, 'full',), 0x13: (0xAFEF, 'all', 0x10, 0x07), 0x23: (0xAFF8, 'all', 0x20, 0x0F), 0x33: (0xB001, 'all', 0x40, 0x1F),
          0x18: (0xB090, 'state', 3), 0x28: (0xB0BA, 'state', 2), 0x21: (0xB02B, 'life', 1), 0x38: (0xB05A, 'life', 0), 0x26: (0xB0E4, 'back one map'), 0x29: (0xB105, 'out to the world')}
#: things: place of the count -> (routine, what)
THINGS = {0x36: (0xB297, 'rest', 30), 0x37: (0xB2B4, 'rest', 60), 0x38: (0xB2D1, 'house', 120), 0x39: (0xB314, 'one', 30), 0x3A: (0xB34B, 'state', 3), 0x3B: (0xB373, 'state', 2)}


class Model:
    def __init__(self, rom, mem): self.rom = rom; self.b = rom.b; self.mem = mem

    def word(self, at): return self.mem[at] | self.mem[at + 1] << 8

    def put(self, at, v): self.mem[at] = v & 0xFF; self.mem[at + 1] = v >> 8 & 0xFF

    def down(self, m): return self.mem[MEMBERS + 0x40 * m + 1] in (1, 2)

    def give(self, m, hp):
        """0E:B569: hit points for one who is neither dead nor stone, up to its most."""
        a = MEMBERS + 0x40 * m
        if not self.down(m): self.put(a + 10, min(self.word(a + 10) + hp, self.word(a + 12)))

    def spell(self, number, slot, m):
        """Magic ``number`` paid for with ``slot`` (a place from 6320), aimed at member ``m``. Gives whether it was done: aimed wrongly it costs nothing."""
        what = SPELLS[number]; a = MEMBERS + 0x40 * m; M = self.mem
        if what[1] == 'one':
            if self.down(m): return False
            self.give(m, what[2] | M[CLOCK] & what[3])
        elif what[1] == 'full': self.put(a + 10, self.word(a + 12))                          # nobody asks for the state: a dead member gets its hit points and stays dead
        elif what[1] == 'all':
            for i in range(4): self.give(i, what[2] + (M[CLOCK] & what[3]))
        elif what[1] in ('state', 'life'):
            if M[a + 1] != (what[2] if what[1] == 'state' else 1): return False
            M[a + 1] = 0
            if what[1] == 'life': self.put(a + 10, self.word(a + 12)) if not what[2] else M.__setitem__(a + 10, 1)
        M[MAGIC + slot] = M[MAGIC + slot] - 1 & 0xFF; return True

    def thing(self, at, m, save=True):
        """A thing; tent, cabin and house give hit points to all, then ask whether to save."""
        what = THINGS[at]; M = self.mem; a = MEMBERS + 0x40 * m
        if what[1] == 'one':
            if self.down(m): return False
            self.give(m, what[2])
        elif what[1] == 'state':
            if M[a + 1] != what[2]: return False
            M[a + 1] = 0
        else:
            if M[0x2D] & 1: return False                                                    # only on the world
        M[0x6000 + at] -= 1
        if what[1] in ('rest', 'house'):
            for i in range(4): self.give(i, what[2])
            if save: self.save()
            if what[1] == 'house' and save: self.charges()
        return True

    def points(self):
        """0E:ABE5."""
        for m in range(4):
            if not self.down(m): self.put(MEMBERS + 0x40 * m + 10, self.word(MEMBERS + 0x40 * m + 12))

    def charges(self):
        """0E:AC06."""
        for m in range(4):
            if not self.down(m): a = MAGIC + 0x40 * m; self.mem[a + 0x20:a + 0x28] = self.mem[a + 0x28:a + 0x30]

    def save(self):
        """0E:AB7C: 6000 to 63FF go to 6400, with 55 AA at 64FE and a byte at 64FD that makes the sum FF."""
        M = self.mem; M[0x6010], M[0x6011], M[0x6014] = M[0x27], M[0x28], M[0x42]; M[0x6400:0x6800] = M[0x6000:0x6400]; M[0x64FE], M[0x64FF], M[0x64FD] = 0x55, 0xAA, 0; M[0x64FD] = ~total(M[0x6400:0x6800]) & 0xFF

    # ---- equipment
    def kind(self, armour): return self.b[self.rom.fixed('armour_kinds') + armour - 1]                          # body, shield, head, hand

    def wear(self, page, m, slot):
        """0E:BBBA: put on or take off what lies at ``slot`` (0 to 3) of weapons (18) or armour (1C). Gives whether it was allowed."""
        M = self.mem; a = MEMBERS + 0x40 * m; at = a + page + slot; v = M[at]
        if not v: return False
        if not v & 0x80:
            mask = self.word_at(self.rom.fixed('class_bits') + 2 * M[a]); forbids = self.word_at((0x3BF50 if page == 0x18 else 0x3BFA0) + 2 * (v - 1))
            if mask & forbids: return False
        self.strip(page)
        if v & 0x80: M[at] = v & 0x7F
        else:
            for i in range(4):
                o = a + page + i
                if M[o] & 0x80 and (page == 0x18 or self.kind(M[o] & 0x7F) == self.kind(v)): M[o] &= 0x7F
            M[at] = v | 0x80
        self.dress(page); return True

    def word_at(self, o): return self.b[o] | self.b[o + 1] << 8

    def worn(self, page, m): return [self.mem[MEMBERS + 0x40 * m + page + i] & 0x7F for i in range(4) if self.mem[MEMBERS + 0x40 * m + page + i] & 0x80]

    def change(self, m, page, sign):
        M = self.mem; a = MEMBERS + 0x40 * m
        for v in self.worn(page, m):
            if page == 0x18: hit, damage = self.b[0x30000 + 8 * (v - 1):][:2]; M[a + 0x21] = M[a + 0x21] + sign * hit & 0xFF; M[a + 0x20] = M[a + 0x20] + sign * damage & 0xFF
            else:
                weight, absorb, keeps = self.b[0x30140 + 4 * (v - 1):][:3]; M[a + 0x23] = M[a + 0x23] - sign * weight & 0xFF
                if sign > 0: M[a + 0x22] = M[a + 0x22] + absorb & 0xFF; M[a + 0x24] |= keeps

    def strip(self, page):
        """0F:EE21: what is worn is taken off all four in numbers."""
        for m in range(4):
            a = MEMBERS + 0x40 * m; self.change(m, page, -1)
            if page != 0x18: self.mem[a + 0x22] = self.mem[a + 0x24] = 0
            elif self.mem[a] in (2, 8): self.mem[a + 0x20] = 0

    def dress(self, page):
        """0F:EEAA: and put on again; the bare hands of classes 2 and 8 count by level."""
        M = self.mem
        for m in range(4):
            a = MEMBERS + 0x40 * m; self.change(m, page, 1)
            if M[a] not in (2, 8): continue
            if page == 0x18: M[a + 0x20] = M[a + 0x20] + (M[a + 0x10] >> 1) + (M[a + 0x10] & 1) & 0xFF if M[a + 0x20] else 2 * (M[a + 0x26] + 1) & 0xFF
            elif not M[a + 0x22]: M[a + 0x22] = M[a + 0x26] + 1 & 0xFF

    def learn(self, m, number):
        """0E:AAF2: a spell from a shop. Gives 'class', 'known', 'full' or None when it is learnt (three a level)."""
        M = self.mem; level, i = number >> 3, number & 7; at = self.word_at(self.rom.fixed('may_learn') + 2 * M[MEMBERS + 0x40 * m]) - 0x8000 + 0x38000
        if self.b[at + level] & 0x80 >> i: return 'class'
        a = MAGIC + 0x40 * m + 4 * level
        if i + 1 in M[a:a + 3]: return 'known'
        for k in range(3):
            if not M[a + k]: M[a + k] = i + 1; return None
        return 'full'


def total(data):
    """The sum of the 1,024 bytes as the program makes it (0E:ABB9, 0F:C88E): byte x of all four pages, then byte x + 1; a carry goes into the next addition, the last one is lost."""
    s = c = 0
    for x in range(256):
        for p in range(4): s += data[256 * p + x] + c; c = s >> 8; s &= 0xFF
    return s


class Oracle:
    QUIET = (0xB413, 0xB93E, 0xB93A, 0xB626, 0xAEAA, 0xB130, 0xB13C, 0xB15B, 0xC43C, 0xB638, 0xB78C, 0xDB1A, 0xFE00, 0xAA6E)

    def __init__(self, rom):
        self.rom = rom; self.b = b = mos6502.Bench(); b.lay(0xC000, rom.b[0x3C000:0x40000])
        for at in self.QUIET: b.hooks[self.place(at)] = lambda bench: None
        b.hooks[0xFE03] = lambda bench: self.bank(bench.cpu.a & 15); b.hooks[self.place(0xB3B3)] = self.choose; self.tried = False

    def place(self, at):
        """The American version has the same routines a little further down: 13 (hex) bytes in bank 0E, by its own amounts in bank 0F."""
        if not self.rom.latin: return at
        return {0xDB1A: 0xDB26, 0xEE21: 0xED92, 0xEEAA: 0xEE1B, 0xC88A: 0xC888}.get(at, at - 0x13 if 0xA000 <= at < 0xC000 else at)

    def bank(self, n): self.b.lay(0x8000, self.rom.b[n * 0x4000:(n + 1) * 0x4000])

    def choose(self, bench):
        """The choice of a member: the one in 62 at first; asked again, the player leaves (carry set)."""
        c = bench.cpu; c.c = 1 if self.tried else 0; self.tried = True

    def run(self, at, mem, a=0, x=0, y=0): self.bank(0x0E); self.b.lay(0, mem[:0x8000]); self.tried = False; c = self.b.call(self.place(at), a, x, y); return c, bytearray(self.b.mem[:0x8000])


def party(rnd):
    mem = bytearray(0x8000); pick = lambda *v: rnd.choice(v)
    for m in range(4):
        a = MEMBERS + 0x40 * m; most = pick(1, 30, 200, 300, 999); mem[a] = rnd.randrange(12); mem[a + 1] = pick(0, 0, 0, 1, 2, 3); mem[a + 12], mem[a + 13] = most & 0xFF, most >> 8; hp = rnd.randint(0, most); mem[a + 10], mem[a + 11] = hp & 0xFF, hp >> 8
        if mem[a + 1] == 1: mem[a + 10] = mem[a + 11] = 0
        for i in range(0x10, 0x15): mem[a + i] = rnd.randint(1, 99)
        for i in (0x20, 0x21, 0x22, 0x23, 0x24, 0x25): mem[a + i] = rnd.randrange(200)
        mem[a + 0x26] = rnd.randrange(50)
        for i in range(8): mem[a + 0x18 + i] = pick(0, rnd.randint(1, 40))
        for page in (0x18, 0x1C):
            i = rnd.randrange(4); mem[a + page + i] |= 0x80 if mem[a + page + i] and rnd.random() < 0.6 else 0
        for i in range(32): mem[MAGIC + 0x40 * m + i] = pick(0, 0, rnd.randint(1, 8)) if i & 3 < 3 else 0
        for i in range(8): mem[MAGIC + 0x40 * m + 0x28 + i] = rnd.randint(1, 9); mem[MAGIC + 0x40 * m + 0x20 + i] = rnd.randint(1, 9)
    for i in range(0x20, 0x40): mem[0x6000 + i] = rnd.randint(1, 99)
    mem[CLOCK] = rnd.randrange(256); mem[0x27], mem[0x28], mem[0x42] = rnd.randrange(256), rnd.randrange(256), pick(1, 4, 8); mem[0x601C] = rnd.randrange(256); return mem


def checks(rom, cases=300, seed=1):
    rnd = random.Random(seed); real = Oracle(rom); out = []; say = lambda *a: out.append(a); same = lambda a, b: a[0x6000:0x6800] == b[0x6000:0x6800]
    spells = [n for n, v in SPELLS.items() if v[1] in ('one', 'full', 'all', 'state', 'life')]; good = done = 0
    for k in range(cases):
        n = spells[k % len(spells)]; m = rnd.randrange(4); mem = party(rnd)
        if rnd.random() < 0.6 and SPELLS[n][1] in ('state', 'life'): mem[MEMBERS + 0x40 * m + 1] = SPELLS[n][2] if SPELLS[n][1] == 'state' else 1
        slot = 0x40 * rnd.randrange(4) + 0x20 + (n >> 3); mem[0x65] = slot; mem[0x62] = m; mem[0x20] = 0x80; _c, after = real.run(SPELLS[n][0], mem); model = Model(rom, bytearray(mem)); done += model.spell(n, slot, m); good += same(model.mem, after)
    say('magic outside battle, eleven spells: the memory after is that of the program (%d were done, the rest aimed at the wrong one)' % done, good, cases); good = done = 0
    for k in range(cases):
        at = sorted(THINGS)[k % 6]; m = rnd.randrange(4); mem = party(rnd); mem[0x62] = m; mem[0x2D] = rnd.random() < 0.2; save = rnd.random() < 0.7; mem[0x20] = 0x80 if save else 0x40
        if rnd.random() < 0.6 and THINGS[at][1] == 'state': mem[MEMBERS + 0x40 * m + 1] = THINGS[at][2]
        _c, after = real.run(THINGS[at][0], mem); model = Model(rom, bytearray(mem)); done += model.thing(at, m, save); good += same(model.mem, after)
    say('things outside battle, six of them, with the save after a rest (%d were done)' % done, good, cases); good = done = 0
    for k in range(cases):
        page = rnd.choice((0x18, 0x1C)); m = rnd.randrange(4); slot = rnd.randrange(4); mem = party(rnd); model = Model(rom, bytearray(mem)); allowed = model.wear(page, m, slot); done += allowed; v = mem[MEMBERS + 0x40 * m + page + slot]; mem[0x66] = page; mem[0x62] = 4 * m + slot
        for i in range(16): mem[0x300 + i] = mem[MEMBERS + 0x40 * (i >> 2) + page + (i & 3)]
        c = None; after = mem
        if v and not v & 0x80: c, after = real.run(0xBC1D, mem, v)
        if v and (v & 0x80 or not c.c):
            _c, after = real.run(0xEE21, after); after[0x300 + 4 * m + slot] ^= 0x80
            for i in range(16): after[MEMBERS + 0x40 * (i >> 2) + page + (i & 3)] = after[0x300 + i]
            _c, after = real.run(0xEEAA, after)
        good += same(model.mem, after)
    say('weapons and armour put on and taken off (%d allowed): who may, what goes off for it, and the numbers after' % done, good, cases); good = done = 0; real.b.hooks[real.place(0xA378)] = lambda bench: None
    for k in range(cases):
        m = rnd.randrange(4); n = rnd.randrange(64); mem = party(rnd); model = Model(rom, bytearray(mem)); answer = model.learn(m, n); mem[0x30A] = 0x40 * m; mem[0x30C] = 0xB0 + n; mem[0x400:0x404] = bytes([0x20, real.place(0xAAF2) & 0xFF, real.place(0xAAF2) >> 8, 0x60]); _c, after = real.run(0x400, mem)
        if after[0x30B]: after[MAGIC + after[0x30A]] = after[0x30B]
        done += answer is None; good += same(model.mem, after)
    del real.b.hooks[real.place(0xA378)]; say('spells learnt in a shop (%d learnt): the class, one of three places a level, none twice' % done, good, cases); good = 0
    for k in range(cases):
        mem = party(rnd); model = Model(rom, bytearray(mem)); model.points(); model.charges(); model.save(); after = mem
        for at in (0xABE5, 0xAC06, 0xAB7C): _c, after = real.run(at, after)
        c, _m = real.run(0xC88A, after); good += same(model.mem, after) and not c.c
    say('a night at the inn: hit points, charges, and a save that the program itself takes as good (0F:C88A)', good, cases); return out


def findings(rom, cases=60, seed=1):
    rnd = random.Random(seed); real = Oracle(rom); out = []
    def house():
        mem = party(rnd); mem[0x20] = 0x80; mem[0x2D] = 0
        for m in range(4): mem[MEMBERS + 0x40 * m + 1] = 0; mem[MAGIC + 0x40 * m + 0x20:MAGIC + 0x40 * m + 0x28] = bytes(8)
        _c, after = real.run(0xB2D1, mem); return after[0x6320] == after[0x6328] and not any(after[0x6720 + i] for i in range(8))
    out.append(('a House fills the magic after it has saved, so the save holds the empty charges (0E:B2DB, 0E:B2E5)', sum(house() for _ in range(cases)), cases))
    def full():
        mem = party(rnd); mem[0x62] = 0; mem[0x65] = 0x20; mem[MEMBERS + 1] = 1; mem[MEMBERS + 10] = mem[MEMBERS + 11] = 0; _c, after = real.run(0xAFC0, mem); return after[MEMBERS + 1] == 1 and after[MEMBERS + 10:MEMBERS + 12] == mem[MEMBERS + 12:MEMBERS + 14]
    out.append(('the fourth cure gives a dead member all hit points and leaves it dead (0E:AFD0)', sum(full() for _ in range(cases)), cases)); return out


def read(rom, data):
    """What a save of 8 KiB says, from the copy at 6400."""
    d = data[0x400:0x800]; ok = d[0xFE] == 0x55 and d[0xFF] == 0xAA and total(d) == 0xFF; out = {'good': ok, 'place': (d[0x10] + 7 & 0xFF, d[0x11] + 7 & 0xFF), 'gil': int.from_bytes(d[0x1C:0x1F], 'little'), 'things': [(rom.name(i), d[0x20 + i]) for i in range(1, 0x1C) if d[0x20 + i]], 'members': []}
    for m in range(4):
        a = d[0x100 + 0x40 * m:][:0x40]; q = d[0x300 + 0x40 * m:][:0x40]; what = lambda i, first: rom.name(first + (i & 0x7F)) + (' (worn)' if i & 0x80 else '')
        out['members'].append({'class': rom.name(0xF0 + a[0]), 'name': rom.words(bytes(a[2:6])).strip('\u3000 '), 'level': a[0x26] + 1, 'hp': (a[10] | a[11] << 8, a[12] | a[13] << 8), 'experience': int.from_bytes(a[7:10], 'little'), 'strength': a[16], 'agility': a[17], 'intelligence': a[18], 'vitality': a[19], 'luck': a[20],
                               'weapons': [what(i, 0x1B) for i in a[0x18:0x1C] if i], 'armour': [what(i, 0x43) for i in a[0x1C:0x20] if i], 'magic': [rom.name(0xB0 + 8 * (k >> 2) + v - 1) for k, v in enumerate(q[:32]) if v], 'charges': ['%d/%d' % (q[0x20 + i], q[0x28 + i]) for i in range(8)]})
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--cases', type=int, default=300); a.add_argument('--findings', action='store_true'); a.add_argument('--read', metavar='GAME.sav'); a = a.parse_args(); rom = ff1_nes.Rom(a.rom); bad = 0
    for on, f in ((a.check, lambda: checks(rom, a.cases)), (a.findings, lambda: findings(rom))):
        if on:
            for what, good, of in f(): bad += good != of; print('%s  %d of %d  %s' % ('ok  ' if good == of else 'open', good, of, what))
    if a.read:
        d = read(rom, open(a.read, 'rb').read())
        for k, v in d.items():
            if k != 'members': print('%s: %s' % (k, v))
        for m in d['members']: print('; '.join('%s %s' % kv for kv in m.items()))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
