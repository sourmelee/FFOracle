#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: what a character is worth with junctioned magic, GFs and abilities, as rules that can be run.

  python3 -B tools/ff8_junction.py DISC --bench 2000      # characters made by chance through the game's own routines and through these
  python3 -B tools/ff8_junction.py DISC --magic            # what each spell gives where it is junctioned
  python3 -B tools/ff8_junction.py DISC --gfs              # each GF: HP and experience by level, the abilities it can learn and their AP

`work_out` does what 80022E08 and 800231E0 of the main program do for one character of the party; `gain_experience`, the `gf_` rules, `draw_amount` and
`stock` follow. `--bench` loads the programs of your disc into `r3000.py` and compares everything the game's routines write and return.
A character is the saved record of 152 bytes, a GF the saved record of 68 bytes (layouts below). Evidence: docs/games/ff8-psx-junction.md.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X

KERNEL = 0x80078E00                                    # where the kernel lies in memory | HIGH: 80020FBC adds its text places to it
CHARACTERS, GFS, PARTY, RESULT = 0x80077808, 0x800773C8, 0x80077E6C, 0x80078720
CHARACTER, GF, OUT = 0x98, 0x44, 0x1D0
STATS = ('hp', 'strength', 'vitality', 'magic', 'spirit', 'speed', 'evade', 'hit', 'luck')
#: the saved character: place of each junction (one byte, the number of a spell)
J = {'hp': 0x5C, 'strength': 0x5D, 'vitality': 0x5E, 'magic': 0x5F, 'spirit': 0x60, 'speed': 0x61, 'evade': 0x62, 'hit': 0x63, 'luck': 0x64, 'element_attack': 0x65, 'status_attack': 0x66, 'element_defence': 0x67, 'status_defence': 0x6B}
#: a spell of the kernel (60 bytes): what it gives at each junction, for 100 of it (HP: for one)
GIVES = {'hp': 0x17, 'strength': 0x18, 'vitality': 0x19, 'magic': 0x1A, 'spirit': 0x1B, 'speed': 0x1C, 'evade': 0x1D, 'hit': 0x1E, 'luck': 0x1F}
TEXT_OF = {**{i: i + 31 for i in range(10)}, **{i: i + 30 for i in range(11, 20)}, 21: 50, 22: 51, 24: 52, 25: 53, 28: 54}        # part of the kernel with the names of a table


def div(a, b):
    """Division as the processor does it: towards zero; by zero gives -1 (or 1 for a negative number)."""
    if b == 0: return 1 if a < 0 else -1
    q = abs(a) // abs(b); return q if (a < 0) == (b < 0) else -q


class Kernel:
    def __init__(self, b):
        self.b = b; n = struct.unpack_from('<I', b)[0]; self.at = list(struct.unpack_from('<%dI' % n, b, 4)) + [len(b)]; self.words = ()

    def part(self, i): return self.b[self.at[i]:self.at[i + 1]]
    def row(self, i, size, n): p = self.at[i] + size * n; return self.b[p:p + size]
    def magic(self, n): return self.row(1, 60, n)
    def gf(self, n): return self.row(2, 132, n)
    def weapon(self, n): return self.row(4, 12, n)
    def person(self, n): return self.row(6, 36, n)
    def command(self, n): return self.row(0, 8, n)
    def ability(self, n):
        """The record of 8 bytes of ability `n`: 0 to 13h junction, 14h to 26h commands, 27h to 39h percent, 3Ah to 4Dh character, 4Eh to 52h party, 53h to 5Bh GF, 5Ch on menu (800227F4)."""
        for part, first, count in ((11, 0, 20), (12, 0x14, 19), (13, 0x27, 19), (14, 0x3A, 20), (15, 0x4E, 5), (16, 0x53, 9)):
            if n - first < count: return self.row(part, 8, n - first)
        return self.row(17, 8, n - 0x5C)

    def name(self, part, place):
        if place == 0xFFFF: return ''
        t = self.at[TEXT_OF[part]] + place; return X.letters(self.b[t:], self.words)


def text(b): return X.letters(b)


# -- the rules ------------------------------------------------------------------------------------------------------
def amount(character, spell):
    """80021944: how many of a spell the character holds (32 places of spell and amount from 10h on); spell 0 is none."""
    if spell:
        for i in range(32):
            if character[0x10 + 2 * i] == spell: return character[0x11 + 2 * i]
    return 0


def experience_for(level, a, b): return a * level * 10 + (level * level * b >> 8)                      # 80021628: what `level` needs to be left behind


def level_of(K, character):
    """800217F4: 1 to 100; the character leaves a level when the experience reaches `experience_for` of it."""
    p = K.person(character[8]); exp = struct.unpack_from('<i', character, 4)[0]
    return next((l for l in range(1, 100) if exp < experience_for(l, p[6], p[7])), 100)


def to_next(K, character):
    p = K.person(character[8]); exp = struct.unpack_from('<i', character, 4)[0]; level = level_of(K, character)       # 80021894
    return 0 if level == 100 else experience_for(level, p[6], p[7]) - exp


def hp_of(K, character, level):
    """80021A64: HP before the percents of abilities. A junctioned spell gives its number for each one held, not for a hundred."""
    p = K.person(character[8]); s = character[J['hp']]
    return level * p[8] - div(level * level * 10, p[9]) + p[10] + struct.unpack_from('<H', character, 2)[0] + K.magic(s)[GIVES['hp']] * amount(character, s)


def weapon_of(character): return character[9]                    # 80021B58, outside the dream world


def value_of(K, character, level, which):
    """80021C10: strength (1), vitality, magic, spirit, speed (5) and luck (8) before the percents, at most 255."""
    name = STATS[which]; p = K.person(character[8]); c = p[12 + 4 * (which - 1 if which < 6 else 5):][:4]; s = character[J[name]]
    given = div(K.magic(s)[GIVES[name]] * amount(character, s), 100); bonus = character[0xA + (which - 1 if which < 6 else 5)]
    if which in (5, 8): own = level * c[0] + div(level, c[1]) + c[2] - div(level, c[3])
    else: own = div(div(level * c[0], 10) + div(level, c[1]) + c[2] - div(div(level * level, c[3]), 2), 4)
    return min(255, own + bonus + given + (K.weapon(weapon_of(character))[8] if which == 1 else 0))


def percent_of(K, character, stat):
    """800219E0: 100 and what the four abilities of the character add to value `stat` (0 HP to 8 luck); one byte."""
    return 100 + sum(K.ability(a)[6] for a in character[0x54:0x58] if 0x27 <= a < 0x3A and K.ability(a)[5] == stat) & 0xFF


class Result:
    """What the two routines leave for menu and battle."""

    def __init__(self):
        self.level = self.to_next = self.hp = self.hp_most = 0; self.values = {}; self.percents = [100] * 9; self.weapon = self.person = 0
        self.element_attack = (0, 0); self.element_defence = [800] * 8; self.status_attack = (0, 0, 100); self.status_defence = [100] * 13
        self.abilities = 0; self.commands = []; self.limit = (); self.gfs = []; self.magic = []; self.marks = 0


def work_out(K, character, gf_hp=(1,) * 16, party_abilities=None):
    """(Result, HP of the character afterwards) for a saved character. `gf_hp`: the HP of the 16 GFs (one at 0 is marked)."""
    R = Result(); m = character; level = R.level = level_of(K, m); R.to_next = to_next(K, m); R.person, R.weapon = m[8], weapon_of(m)
    R.percents = [percent_of(K, m, i) for i in range(9)]
    for a in m[0x54:0x58]:                                                                     # 80022B48: what the character's abilities switch on
        if 0x3A <= a < 0x4E: R.abilities |= int.from_bytes(K.ability(a)[5:8], 'little')
    held = struct.unpack_from('<H', m, 0x58)[0]
    R.gfs = [(0x40 + i, 1, K.gf(i)[8], K.gf(i)[9], 2 if gf_hp[i] == 0 else 0) for i in range(16) if held >> i & 1]
    def command(n, marks=0): c = K.command(n); return (n, c[5], c[6], marks)
    R.commands = [command(0xC if R.abilities & 1 else 1)]                                      # Mug takes the place of Attack
    for a in m[0x50:0x53]:
        if 0x14 <= a < 0x27:
            n = K.ability(a)[5]; c = K.command(n); marks = 8 if n == 0xD else 0
            if c[4] != 0xFF and K.row(10, 16, c[4])[6] & 0x80: marks |= 1
            R.commands.append(command(n, marks))
        else: R.commands.append((0, 0, 0, 0))
    R.limit = command(K.person(m[8])[4])
    R.marks = (1 if R.abilities & 0x20000 else 0) | (2 if any(c[0] == 6 for c in R.commands) else 0)
    # -- 800231E0 ---------------------------------------------------------------------------------------------
    junctions = m[0x5C:0x70]
    for i in range(32):
        s, n = m[0x10 + 2 * i], m[0x11 + 2 * i]; k = K.magic(s); R.magic.append((s, n, k[9], k[10], (1 if k[11] & 0x80 else 0) | (4 if s and s in junctions else 0)))
    R.hp_most = min(9999, div(R.percents[0] * hp_of(K, m, level), 100)) & 0xFFFF; hp = struct.unpack_from('<H', m)[0]
    if (R.hp_most ^ 0x8000) - 0x8000 < hp: hp = R.hp_most
    R.hp = hp
    def scaled(percent, v): return min(255, div(percent * v, 100)) & 0xFF
    for which in (1, 2, 3, 4, 5, 8): R.values[STATS[which]] = scaled(R.percents[which], value_of(K, m, level, which))
    s = m[J['hit']]; R.values['hit'] = scaled(R.percents[7], min(255, K.weapon(R.weapon)[7] + div(K.magic(s)[GIVES['hit']] * amount(m, s), 100)))
    s = m[J['evade']]; R.values['evade'] = scaled(R.percents[6], min(255, (R.values['speed'] >> 2) + div(K.magic(s)[GIVES['evade']] * amount(m, s), 100)))
    s = m[J['element_attack']]; R.element_attack = (K.magic(s)[0x20], div(K.magic(s)[0x21] * amount(m, s), 100) & 0xFF)
    for e in range(8):
        R.element_defence[e] = min(1000, 800 + sum(div(K.magic(s)[0x23] * amount(m, s), 100) for s in m[0x67:0x6B] if K.magic(s)[0x22] >> e & 1))
    s = m[J['status_attack']]; mask = struct.unpack_from('<H', K.magic(s), 0x26)[0]
    wide = (1 if mask & 0x80 else 0) | (4 if mask & 0x100 else 0) | (8 if mask & 0x200 else 0) | (0x200 if mask & 0x400 else 0) | (0x4000 if mask & 0x800 else 0) | (0x8000 if mask & 0x1000 else 0)
    R.status_attack = (mask & 0x7F, wide, div(K.magic(s)[0x24] * amount(m, s), 100) + 100)
    for e in range(13):
        R.status_defence[e] = min(200, 100 + sum(div(K.magic(s)[0x25] * amount(m, s), 100) for s in m[0x6B:0x6F] if struct.unpack_from('<H', K.magic(s), 0x28)[0] >> e & 1))
    return R


def gain_experience(K, character, amount, who=None):
    """8002257C, for a character in the party: (character afterwards, level). A level won with a Bonus ability raises a value for good: HP + 30, strength, vitality, magic, spirit + 1.
    The marks of level 99 are taken from the record of the character's *place among the saved ones* (`who`), not of the person; in the game the two are the same."""
    m = bytearray(character); p = K.person(m[8] if who is None else who); before = level_of(K, m); abilities = work_out(K, character).abilities
    struct.pack_into('<i', m, 4, struct.unpack_from('<i', m, 4)[0] + (amount & 0xFFFF)); after = level_of(K, m)
    if after > 99: after = 100; struct.pack_into('<i', m, 4, experience_for(99, p[6], p[7]))
    if before != 100:
        for _ in range(after - before):
            if abilities & 0x80: struct.pack_into('<H', m, 2, min(9999, struct.unpack_from('<H', m, 2)[0] + 30))
            for bit, place in ((0x100, 0xA), (0x200, 0xB), (0x400, 0xC), (0x800, 0xD)):
                if abilities & bit: m[place] = min(255, m[place] + 1)
    return bytes(m), after


def gf_level(K, i, exp): g = K.gf(i); return next((l for l in range(1, 100) if exp < experience_for(l, g[0x18], g[0x19])), 100)        # 800216B0


def gf_hp(K, i, level): g = K.gf(i); return g[0x16] + level * g[0x14] + div(level * level * 10, g[0x15])                                  # 8002172C


def gf_gain_experience(K, i, saved, amount):
    """8002274C: (saved GF afterwards, level)."""
    b = bytearray(saved); g = K.gf(i); exp = struct.unpack_from('<i', b, 0xC)[0] + (amount & 0xFFFF); level = gf_level(K, i, exp)
    if level > 99: exp, level = experience_for(99, g[0x18], g[0x19]), 100
    struct.pack_into('<i', b, 0xC, exp); return bytes(b), level


def gf_gain_ap(K, i, saved, amount):
    """8002293C: (saved GF afterwards, the ability that is learnt now or 0). The GF learns the ability at 40h; its AP so far is the byte at 24h + its place among
    the 21 abilities of the GF (kernel, from 1Eh, four bytes each). The AP stop at 255, and it is learnt when they reach byte 4 of the ability."""
    b = bytearray(saved); wanted = b[0x40]; g = K.gf(i)
    if not wanted: return saved, 0
    place = next((n for n in range(21) if g[0x1E + 4 * n] == wanted), None)
    if place is None: return saved, 0
    total = b[0x24 + place] + (amount & 0xFFFF); b[0x24 + place] = min(255, total)
    return bytes(b), wanted if total >= K.ability(wanted)[4] else 0


def draw_amount(drawer_level, target_level, magic, resist, hard, chance):
    """8009F718 of the battle program: how many of a spell a Draw brings, 0 (it fails) to 9. `magic` is the drawer's finished magic value, `resist` byte Ch of the spell,
    `hard` the second byte of the spell's entry in the monster's list of four (1 when it is not there), `chance` 1 to 32 (a byte of the battle's table of chance, % 32, + 1).
    Stock adds one at a time and stops at a hundred held; Cast needs the amount to be above 0."""
    return max(0, min(9, div((drawer_level - (target_level - 10) >> 1) + chance + magic - resist, 5) - hard))


def stock(spells, spell, amount):
    """800AF358, called once for each spell drawn: (list of 32 (spell, held) afterwards, how many came in)."""
    spells = [list(x) for x in spells]; got = 0
    for _ in range(amount):
        place = next((x for x in spells if x[0] == spell), None)
        if place is None:
            place = next((x for x in spells if x[0] == 0), None)
            if place is None: break
            place[0] = spell
        elif (place[1] ^ 0x80) - 0x80 > 99: break
        place[1] = place[1] + 1 & 0xFF; got += 1
    return [tuple(x) for x in spells], got


def compatibility(values, changes, have):
    """800AD5D4 of the battle program: how a character's 16 numbers for the GFs (saved character, 70h, two bytes each) move when the character acts.
    `changes` are 16 bytes, 100 for no change: of a GF called (its kernel record, 70h) or of a spell cast (its record, 2Ah). Only GFs the party has (saved GF, 11h, bit 0) move;
    a number stays between 1,000 and 6,000, and the lower the better: the bar of a summoning is given `number x (battle speed + 1) / 35`."""
    return [v if not h else max(1000, min(6000, v + c - 100 & 0xFFFF)) for v, c, h in zip(values, changes, have)]


# -- beside the game's own program ------------------------------------------------------------------------------------
class Bench:
    def __init__(self, disc):
        import r3000
        self.m = m = r3000.Machine(); m.load(0x80010000, disc.program()); m.write(0x8005F0F0, bytes(0x8008E958 - 0x8005F0F0)); self.kernel = disc.read('root/128'); m.write(KERNEL, self.kernel); m.r[28] = 0x8005EC24

    def work_out(self, character, gf_hp=(1,) * 16, who=0, slot=0):
        m = self.m; m.write(CHARACTERS + CHARACTER * who, character); m.write(PARTY, bytes([0xFF] * 4)); m.b[m.at(PARTY) + slot] = who; m.write(RESULT + OUT * slot, bytes(OUT))
        for i, hp in enumerate(gf_hp): m.write(GFS + GF * i + 0x12, struct.pack('<H', hp))
        m.call(0x80022E08, who, slot); m.call(0x800231E0, who, slot); return read(m.bytes(RESULT + OUT * slot, OUT)), m.bytes(CHARACTERS + CHARACTER * who, CHARACTER)


    def gain_experience(self, character, amount, who=0, slot=0):
        self.work_out(character, who=who, slot=slot); m = self.m; m.write(CHARACTERS + CHARACTER * who, character); level = m.call(0x8002257C, slot, amount); return m.bytes(CHARACTERS + CHARACTER * who, CHARACTER), level

    def gf(self, routine, i, saved, amount):
        m = self.m; m.write(GFS + GF * i, saved); out = m.call(routine, i, amount); return m.bytes(GFS + GF * i, GF), out


    def battle(self, disc):
        """Lay the battle program over the place where the game loads it."""
        if not getattr(self, 'in_battle', False): self.m.load(0x80098000, disc.read('root/25')); self.in_battle = True

    def draw(self, levels, magic, spell, entry, chance, drawer=0, target=3, tier=0):
        """8009F718 with the two fighters set up: `entry` is (place 0 to 3, spell, hard) of the monster's list or None."""
        m = self.m; fighter = lambda i: 0x800ED150 + 0xD0 * i; info, pointer = 0x801F1000, 0x801F0000; m.write(info, bytes(0x200)); m.write(pointer, struct.pack('<I', info))
        m.write(fighter(target) + 8, struct.pack('<I', pointer)); m.b[m.at(fighter(drawer) + 0xC4)], m.b[m.at(fighter(target) + 0xC4)] = levels; m.b[m.at(fighter(drawer) + 0xC7)] = magic; m.b[m.at(0x800EEACE + 0x47 * (target - 3))] = tier
        if entry: m.write(info + 0x104 + 8 * tier + 2 * entry[0], bytes(entry[1:]))
        m.hooks[0x8009B7BC] = lambda machine: chance
        try: return (m.call(0x8009F718, drawer, target, spell) ^ 0x80000000) - 0x80000000
        finally: del m.hooks[0x8009B7BC]

    def stock(self, spells, spell, amount, slot=0):
        m = self.m; m.write(PARTY, bytes([slot, 0xFF, 0xFF, 0xFF])); at = RESULT + OUT * slot + 0x82; got = 0
        for i, (s, n) in enumerate(spells): m.write(at + 5 * i, bytes((s, n, 0, 0, 0)))
        for _ in range(amount):
            if m.call(0x800AF358, slot, spell, 0): break
            got += 1
        return [tuple(m.bytes(at + 5 * i, 2)) for i in range(32)], got


    def compatibility(self, values, changes, have, who=0, slot=0):
        m = self.m; m.write(PARTY, bytes([0xFF] * 4)); m.b[m.at(PARTY) + slot] = who; m.write(CHARACTERS + CHARACTER * who + 0x70, struct.pack('<16H', *values)); m.write(0x801F2000, bytes(changes))
        for i, h in enumerate(have): m.b[m.at(GFS + GF * i + 0x11)] = h
        m.call(0x800AD5D4, slot, 0x801F2000); return list(struct.unpack('<16H', m.bytes(CHARACTERS + CHARACTER * who + 0x70, 32)))


def read(b):
    R = Result(); h = lambda p: struct.unpack_from('<H', b, p)[0]; R.hp, R.hp_most, R.to_next = h(0x172), h(0x174), struct.unpack_from('<i', b, 0x17C)[0]; R.level, R.weapon, R.person = b[0x1B8], b[0x1BA], b[0x1C3]
    R.values = dict(zip(('strength', 'vitality', 'magic', 'spirit', 'speed', 'luck', 'evade', 'hit'), b[0x1BB:0x1C3])); R.percents = list(b[0x1C7:0x1D0]); R.element_attack = (b[0x1C4], b[0x1C5]); R.element_defence = [h(0x194 + 2 * i) for i in range(8)]
    R.status_attack = (h(0x1B4), struct.unpack_from('<I', b, 0x18C)[0], h(0x1B6)); R.status_defence = list(b[0x1A4:0x1B1]); R.abilities = struct.unpack_from('<I', b, 0x190)[0]; R.marks = b[0x1C6]
    R.commands = [tuple(b[0x1E + 4 * i:0x22 + 4 * i]) for i in range(4)]; R.limit = tuple(b[0x2E:0x32]); R.gfs = [tuple(b[p:p + 5]) for p in range(0x122, 0x172, 5) if b[p]]; R.magic = [tuple(b[p:p + 5]) for p in range(0x82, 0x122, 5)]
    return R


def some_member(rng, K):
    """A saved character by chance: any spells, junctions and abilities, as no game has them."""
    b = bytearray(CHARACTER); who = rng.randrange(11); struct.pack_into('<HHi', b, 0, rng.randrange(10000), rng.choice((0, rng.randrange(3000))), rng.choice((0, rng.randrange(120000), rng.randrange(2000000)))); b[8] = who; b[9] = rng.randrange(33)
    b[0xA:0x10] = bytes(rng.choice((0, rng.randrange(60), rng.randrange(256))) for _ in range(6)); spells = rng.sample(range(1, 57), 32); full = rng.random()
    for i in range(32):
        if rng.random() < full: b[0x10 + 2 * i], b[0x11 + 2 * i] = spells[i], rng.choice((100, 100, rng.randrange(1, 101), rng.randrange(256)))
    have = [s for s in b[0x10:0x50:2] if s] or [0]
    for p in range(0x5C, 0x70): b[p] = rng.choice((0, rng.choice(have), rng.choice(have), rng.randrange(57)))
    for p in range(0x50, 0x53): b[p] = rng.choice((0, rng.randrange(0x14, 0x27), rng.randrange(0x14, 0x27), rng.randrange(116)))
    for p in range(0x54, 0x58): b[p] = rng.choice((0, rng.randrange(0x27, 0x3A), rng.randrange(0x27, 0x4E), rng.randrange(116)))
    struct.pack_into('<H', b, 0x58, rng.choice((0, rng.randrange(65536)))); return bytes(b)


def compare(a, b): return ['%s: game %s, rules %s' % (k, v, getattr(b, k)) for k, v in vars(a).items() if v != getattr(b, k)]


def bench(disc, cases, seed=8, say=print):
    B = Bench(disc); K = Kernel(B.kernel); rng = random.Random(seed); bad = 0
    for n in range(cases):
        character = some_member(rng, K); alive = [rng.choice((0, 1, 500)) for _ in range(16)]; who = rng.randrange(8); real, after = B.work_out(character, alive, who, rng.randrange(3)); own = work_out(K, character, alive); wrong = compare(real, own)
        if struct.unpack_from('<H', after)[0] != own.hp: wrong.append('HP kept: game %d' % struct.unpack_from('<H', after)[0])
        if wrong:
            bad += 1
            if bad < 6: say('case %d, character %s\n   %s' % (n, character.hex(), '\n   '.join(x[:600] for x in wrong[:5])))
    wrong = 0
    for n in range(cases):
        character = some_member(rng, K); who = rng.randrange(8); amount = rng.choice((1, rng.randrange(3000), rng.randrange(65536))); real, own = B.gain_experience(character, amount, who, rng.randrange(3)), gain_experience(K, character, amount, who); wrong += real != own
        if real != own and wrong < 4: say('experience %d for %s: game level %d %s, rules level %d %s' % (amount, character.hex(), real[1], real[0][:16].hex(), own[1], own[0][:16].hex()))
    say('%s %d of %d gains of experience come out as in the game' % ('BAD ' if wrong else 'ok  ', cases - wrong, cases)); bad += wrong; wrong = 0
    for n in range(cases):
        i = rng.randrange(16); g = K.gf(i); saved = bytearray(rng.randrange(256) for _ in range(GF)); struct.pack_into('<i', saved, 0xC, rng.choice((0, rng.randrange(40000), rng.randrange(900000)))); saved[0x40] = rng.choice((0, rng.randrange(116), g[0x1E + 4 * rng.randrange(21)], g[0x1E + 4 * rng.randrange(21)]))
        saved = bytes(saved); amount = rng.choice((1, rng.randrange(40), rng.randrange(65536))); level = rng.randrange(1, 101)
        real = (B.gf(0x8002274C, i, saved, amount), B.gf(0x8002293C, i, saved, amount), (B.m.call(0x8002172C, level, i) ^ 0x8000) - 0x8000); own = (gf_gain_experience(K, i, saved, amount), gf_gain_ap(K, i, saved, amount), gf_hp(K, i, level)); wrong += real != own
        if real != own and wrong < 4: say('GF %d, %d: game %s, rules %s' % (i, amount, [x[1] if isinstance(x, tuple) else x for x in real], [x[1] if isinstance(x, tuple) else x for x in own]))
    say('%s %d of %d GFs come out as in the game (experience, AP, HP)' % ('BAD ' if wrong else 'ok  ', cases - wrong, cases)); bad += wrong
    B.battle(disc); wrong = 0
    for n in range(cases):
        levels = (rng.randrange(1, 101), rng.randrange(1, 101)); magic = rng.choice((rng.randrange(256), rng.randrange(60))); spell = rng.randrange(1, 57); hard = rng.randrange(8); entry = rng.choice((None, (rng.randrange(4), spell, hard), (rng.randrange(4), rng.randrange(1, 57), hard)))
        chance = rng.randrange(1, 33); tier = rng.randrange(3); real = B.draw(levels, magic, spell, entry, chance, rng.randrange(3), rng.randrange(3, 11), tier)
        own = draw_amount(levels[0], levels[1], magic, K.magic(spell)[0xC], entry[2] if entry and entry[1] == spell else 1, chance)
        spells = [(rng.randrange(1, 57), rng.choice((1, 50, 95, 99, 100, rng.randrange(256)))) if rng.random() < .8 else (0, 0) for _ in range(32)]; a, b = B.stock(spells, spell, own), stock(spells, spell, own); wrong += real != own or a != b
        if (real != own or a != b) and wrong < 4: say('draw %s magic %d spell %d %s chance %d: game %d, rules %d; stock game %d, rules %d' % (levels, magic, spell, entry, chance, real, own, a[1], b[1]))
    say('%s %d of %d draws come out as in the game' % ('BAD ' if wrong else 'ok  ', cases - wrong, cases)); bad += wrong
    wrong = 0
    for n in range(cases):
        values = [rng.choice((1000, 6000, rng.randrange(1000, 6001), rng.randrange(65536))) for _ in range(16)]; i = rng.randrange(16); changes = rng.choice((K.gf(i)[0x70:0x80], K.magic(rng.randrange(1, 57))[0x2A:0x3A], bytes(rng.randrange(256) for _ in range(16))))
        have = [rng.choice((0, 1, 1, rng.randrange(256))) for _ in range(16)]; real = B.compatibility(values, changes, have, rng.randrange(8), rng.randrange(3)); own = compatibility(values, changes, [h & 1 for h in have]); wrong += real != own
        if real != own and wrong < 4: say('compatibility %s %s %s: game %s, rules %s' % (values, changes.hex(), have, real, own))
    say('%s %d of %d changes of compatibility come out as in the game' % ('BAD ' if wrong else 'ok  ', cases - wrong, cases)); bad += wrong
    say('%s %d of %d characters come out as in the game (%d steps of its program)' % ('BAD ' if bad else 'ok  ', cases - bad, cases, B.m.steps)); return not bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--bench', type=int, metavar='CASES'); A.add_argument('--magic', action='store_true'); A.add_argument('--gfs', action='store_true')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.bench: return 0 if bench(d, a.bench) else 1
    if a.magic:
        K = Kernel(d.read('root/128')); print('%-12s %s  element attack, defence; status attack, defence' % ('', ' '.join('%4s' % s[:4] for s in STATS)))
        for i in range(1, 57):
            k = K.magic(i); print('%-12s %s  %02X %3d%%, %02X %3d%%; %04X %3d%%, %04X %3d%%' % (K.name(1, struct.unpack_from('<H', k)[0]), ' '.join('%4d' % k[p] for p in GIVES.values()), k[0x20], k[0x21], k[0x22], k[0x23], *struct.unpack_from('<H', k, 0x26), k[0x24], *struct.unpack_from('<H', k, 0x28), k[0x25]))
    if a.gfs:
        K = Kernel(d.read('root/128'))
        def called(n):
            for part, first, count in ((11, 0, 20), (12, 0x14, 19), (13, 0x27, 19), (14, 0x3A, 20), (15, 0x4E, 5), (16, 0x53, 9), (17, 0x5C, 24)):
                if first <= n < first + count: return K.name(part, struct.unpack_from('<H', K.ability(n))[0])
            return '?'
        for i in range(16):
            g = K.gf(i); print('%2d %-12s HP %d at level 1, %d at 100; a level every %d experience (+ %d/256 x level squared)' % (i, K.name(2, struct.unpack_from('<H', g)[0]), gf_hp(K, i, 1), gf_hp(K, i, 100), g[0x18] * 10, g[0x19]))
            print('      ' + ', '.join('%s %d' % (called(g[p]), K.ability(g[p])[4]) for p in range(0x1E, 0x72, 4) if g[p]))


if __name__ == '__main__':
    sys.exit(main())
