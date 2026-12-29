#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: how a blow is worked out in battle, as rules that can be run.

  python3 -B tools/ff8_battle.py DISC --bench 2000      # blows made by chance through the battle program's own routines and through these
  python3 -B tools/ff8_battle.py DISC --magic           # every spell: power, the rule that works it out, element, statuses

The battle program is `root/25`, loaded at 80098000. `--bench` runs its routines on `r3000.py` with the fighters written into memory; the game's
source of chance (8009B15C) is replaced by a number we choose, and the routines that lay statuses on the target (8009C8B8, 8009DD2C) are switched
off while damage is compared. Terms and evidence: docs/games/ff8-psx-battle.md.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
from ff8_junction import div

FIGHTER, SIZE = 0x800ED150, 0xD0
#: a fighter's record: place of each value
AT = {'status32': 0x10, 'hp': 0x20, 'hp_most': 0x24, 'element_defence': 0x4C, 'marks': 0x84, 'status16': 0x88, 'status_defence': 0x98, 'level': 0xC4, 'strength': 0xC5, 'vitality': 0xC6, 'magic': 0xC7, 'spirit': 0xC8, 'speed': 0xC9, 'luck': 0xCA, 'evade': 0xCB, 'hit': 0xCC}
#: statuses named by the spells that give them (kernel, magic, 10h and 14h) | HIGH for the bit, the name is the spell's
SLEEP, HASTE, SLOW, STOP, REGEN, PROTECT, SHELL, REFLECT, AURA, FLOAT, CONFUSE, DRAIN, DOUBLE, TRIPLE, VIT0 = 1, 2, 4, 8, 0x10, 0x20, 0x40, 0x80, 0x100, 0x2000, 0x4000, 0x8000, 0x20000, 0x40000, 0x1000000
DEATH, POISON, PETRIFY, BLIND, SILENCE, BERSERK, ZOMBIE = 1, 2, 4, 8, 0x10, 0x20, 0x40                 # the seven of the short word
EVERYTHING = 0x4000000                                # bit of an attack's statuses: stone and the like do not stop it


def s32(v): return (v & 0xFFFFFFFF ^ 0x80000000) - 0x80000000        # the game counts in 32 bits: very large products turn round


def spread(r): return r % 33 + 1 + 0xEF               # 8009CF18: 240 to 272 parts of 256


def roll(a, b, r):
    """8009B74C: true when `r`, a byte of chance, is not above a x 255 / b; never when that is 0."""
    u = div(a * 255, b) & 0xFFFFFFFF; return bool(u) and not u < r


def hits(hit, blind, luck, evade, target_luck, r):
    """8009BEA4: hit is the attack's (255 for magic and most else: it cannot miss), quartered for a blind attacker."""
    return roll(max(0, (hit >> 2 if blind else hit) + (luck >> 1) - evade - target_luck), 100, r)


def critical(luck, bonus, r): return roll(luck + bonus, 255, r)                                         # 8009BE24; `bonus` is the weapon's


def element(mask): return next((i for i in range(16) if mask >> i & 1), 0)                             # 800A4FC4: the lowest element of an attack counts


def defence(t, e): return 700 if t.status16 & ZOMBIE and e == 7 else t.element_defence[e]             # 8009C598: a zombie is weak to the eighth element (Holy)


class Fighter:
    def __init__(self, **k):
        self.level = self.strength = self.vitality = self.magic = self.spirit = self.luck = self.evade = 0; self.hp = self.hp_most = 0; self.status32 = self.status16 = self.marks = 0
        self.element_defence = [800] * 8; self.status_defence = [100] * 40; self.character = True; self.__dict__.update(k)

    def soak(self, magic):
        """8009C300: vitality or spirit, 0 under Meltdown."""
        return 0 if self.status32 & VIT0 else self.spirit if magic else self.vitality


class Blow:
    """What 8009FE14 sets for an attack: element (bits), share of the element for a weapon (percent), statuses and their chance, and what GFs bring."""
    def __init__(self, **k):
        self.element = self.share = 0; self.statuses = 0; self.critical = False; self.kind = 0; self.shelled = True; self.a = self.b = self.c = 0; self.boost = 100; self.summon = 0; self.level_step = 1; self.__dict__.update(k)


def physical(a, t, power, blow, r):
    """8009CF38 and 8009CD78: (damage, healed instead). Kinds: 0 the usual, 13h past vitality, 1 a share of the target's HP, 3 five times the attacker's most HP."""
    k = blow.kind
    if k == 1: d = 0 if t.marks & 0x10000 else div(s32(t.hp * power), 16)
    elif k == 3: d = s32(a.hp_most * 5)
    else:
        s = a.strength; d = div(((s * s >> 4) + s) * (265 - (0 if k == 0x13 else t.soak(False))), 256) * power; d = div(div(d, 16) * spread(r), 256)
    if t.status32 & PROTECT and d: d >>= 1
    if t.status32 & 0x800000: d = s32(d << 1)        # the target's back is turned | MEDIUM: nothing in the kernel sets this bit
    if blow.critical: d = s32(d << 1)
    if t.status16 & ZOMBIE: d >>= 1
    if blow.element: d = s32(d + div(s32(d * blow.share * (800 - defence(t, element(blow.element)))), 10000))
    return abs(d), d < 0


def blocked(a, t, blow, cure=False):
    """8009D420, 8009D474, 8009D508: what stops magic outright."""
    if blow.statuses & EVERYTHING: return False
    if cure: return bool(t.status32 & 0x200000 or t.status16 & DEATH or blow.element & 8 and t.status32 & FLOAT)
    return bool(t.status16 & PETRIFY or t.status32 & 0x200800 or t.status16 & DEATH or blow.element & 8 and t.status32 & FLOAT)


def magical(a, t, power, blow, r):
    """8009D7D8: (damage, healed instead). Kinds: 0 the usual, 6 past spirit, Ah only when the target's level is a multiple of `level_step`, 1 a share of the target's HP,
    4 a share of its most HP, 2 a GF (5: past spirit). A monster's magic counts half."""
    if blocked(a, t, blow): return 0, False
    k = blow.kind; s = 0 if k in (5, 6) else t.soak(True)
    if k == 1: d = 0 if t.marks & 0x10000 else div(t.hp * power, 16)
    elif k == 4: d = 0 if t.marks & 0x10000 else div(t.hp_most * blow.c, blow.a - (blow.b - 100))
    elif k in (2, 5):
        d = div(div((blow.a + blow.b * blow.c // 10 + power) * (265 - s), 8) * power, 256); d = div(div(div(d * blow.boost, 100) * (blow.summon + 100), 100) * spread(r), 256)
    elif k in (0, 6, 10):
        if k == 10 and t.level % blow.level_step: return 0, False
        d = div(div((a.magic + power) * (265 - s), 4) * power, 256) * spread(r); d = d >> 8 if a.character else d >> 9
    else: d = 0
    if blow.shelled and d and t.status32 & SHELL: d >>= 1
    if t.status32 & 0x80000: d >>= 1
    if blow.element: d = div(s32(d * (900 - defence(t, element(blow.element)))), 100)
    return abs(d), d < 0


def healing(a, t, power, blow, r):
    """8009DEF0: (HP, whether it wounds instead: a zombie). Kind 7 by magic, 8 a share of the target's most HP."""
    if blocked(a, t, blow, cure=True): return 0, False
    d = div(a.magic + power, 2) * power * spread(r) >> 8 if blow.kind == 7 else div(t.hp_most * power, 16)
    if t.status32 & SHELL and d: d >>= 1
    if t.status16 & PETRIFY: d = 0
    return d, bool(t.status16 & ZOMBIE)


def status_takes(chance, attack, soak, resist, r, has=False):
    """8009C104: whether one status of an attack takes. `chance` is the attack's (FFh: always), `attack` the attacker's strength or magic, `soak` the target's
    vitality or spirit, `resist` the target's defence against this status (100 none; 200 and more: never)."""
    if has: return False
    if chance == 0xFF: return True
    if resist >= 200: return False
    x = chance + div(attack, 4) - resist - div(soak, 4)
    return x > 0 and (chance >= 250 or roll(div(x * 255, 100), 255, r))


def mends(a, t, power, kind, hit, r, item=False, doubled=False, hp_now=0):
    """8009E110, the cures that take no magic: None when it misses (a chance of 1 to 100 must be under `hit`; 255 never misses), else (HP, wounds a zombie instead).
    Kinds: Eh `power x 50`; Fh a share of the target's most HP; 9 what the user lacks to full HP. Twice as much when it is an item used (`item`) by a character
    whose abilities have bit 2 (`doubled`)."""
    if not r % 100 + 1 < hit: return None
    d = power * 50 if kind == 0xE else div(t.hp_most * power, 16) if kind == 0xF else a.hp_most - hp_now
    if item and a.character and doubled: d <<= 1
    return abs(d), bool(t.status16 & ZOMBIE) != (d < 0)


def fixed(t, power, kind, hit=0, c=0):
    """8009D6C4, damage that asks nobody: Bh `power x 100 - hit`, Ch all HP but one, Dh `c x power` rounded up to the next thousand, 12h one. Nothing to stone and long bit 800h."""
    if t.status16 & PETRIFY or t.status32 & 0x800: return 0
    return {0xB: power * 100 - hit, 0xC: t.hp - 1, 0xD: (div(c * power, 1000) + 1) * 1000, 0x12: 1}[kind]


#: the kind of an attack (byte 7 of a spell, and of the other tables that 8009FE14 reads): which rule works it out (8009F930) | HIGH: read from the switch
KINDS = {0: 'nothing but its statuses', 1: 'a blow', 2: 'magic', 3: 'a cure by magic', 4: 'mends power x 50', 5: 'life: an eighth of the most HP (a quarter by an item, with the ability)', 6: 'life: all HP',
         7: 'a blow for a share of the HP', 8: 'magic for a share of the HP', 9: 'a blow', 0xA: 'the stronger blow of 8009D228', 0xB: 'a GF', 0xC: 'shows the target (Scan)', 0xD: 'lowers the level', 0xF: 'a GF, past spirit',
         0x10: 'raises the level', 0x11: '8009EE44 (open)', 0x12: 'a blow of five times the most HP', 0x13: '8009F040 (open)', 0x14: 'magic for a share of the most HP', 0x15: 'a cure of a share of the most HP', 0x16: 'magic past spirit',
         0x17: '8009E95C (open)', 0x18: '8009EA08 (open)', 0x19: 'mends the user to full HP', 0x1A: 'magic by the level of the target', 0x1B: 'power x 100 less a number', 0x1C: 'all HP but one', 0x1D: 'a number x power, to the next thousand',
         0x20: 'mends a share of the most HP', 0x21: 'magic by a saved number', 0x22: 'a blow by a count of the character', 0x23: 'one', 0x24: 'a blow past vitality'}


def bar_full(battle_speed): return (battle_speed + 1) * 4000                                           # the player's setting, 0 to 4 (800A....: written to 18h of the fighter)


def bar_start(full, speed, r):
    """800A559C: where a fighter's bar of time stands when the battle begins."""
    return max(0, min(full, div(full, 100) * ((r & 0x7F) + (speed >> 2) - 34)))


def bar_step(bar, full, speed, status32, status16, pace=10):
    """800A5688, once a tick: (bar, whether it is full). Sleep, Stop and stone hold it; Haste runs it half again as fast, Slow half as fast.
    `pace` is byte 14 of part 29 of the kernel (10; 8007DADA)."""
    if status32 & (SLEEP | STOP) or status16 & PETRIFY: return bar, False
    bar += (speed + 30) * pace * (5 if status32 & SLOW else 15 if status32 & HASTE else 10) // 100
    return (full, True) if bar >= full else (bar, False)


def which_of_four(r, rare=False):
    """800AEEAC: which of a monster's four items is taken, by a byte of chance; `rare` is the party ability that favours the rarer ones."""
    return (0 if r < 128 else 1 if r < 242 else 2) if rare else 0 if r < 178 else 1 if r < 229 else 2 if r < 244 else 3


def steal(chance, speed, items, r1, r2, rare=False):
    """800AF134: None when the monster has nothing (chance 0), False when it fails, else (item, how many). `chance` is byte 14Ch of the monster's record,
    `items` its four pairs for the stage of its level (11Ch on)."""
    if not chance: return None
    return items[which_of_four(r2, rare)] if r1 <= chance + div(speed, 2) else False


TIMED = 'sleep', 'haste', 'slow', 'stop', 'regen', 'protect', 'shell', 'reflect', 'aura', 'curse', 'doom', 'invincible', 'petrifying', 'float'      # the statuses that end by themselves: bits 0 to 13 of the long ones
NEVER = -0x457                                                                                         # a clock that does not run


def status_time(base, battle_speed): return base * (battle_speed + 1) * 4                              # 800B0574; `base` is one of the first fourteen bytes of part 29 of the kernel


def pace_of(status32): return 1 if status32 & SLOW else 3 if status32 & HASTE else 2


def status_tick(status32, clocks):
    """800B09F0, one tick of a fighter who is neither fallen nor stone: (long statuses, clocks, what happens). A clock loses 2, 3 with Haste, 1 with Slow; asleep only Sleep's runs, stopped only Stop's. Regen mends each time its clock passes
    another sixty. Doom at its end is an order (the fighter falls), petrifying turns to stone. The number over a doomed head is (clock + 10) / 30."""
    clocks = list(clocks); said = []
    for k, left in enumerate(clocks):
        if left == NEVER: continue
        bit = 1 << k
        if left < 1:
            clocks[k] = NEVER; status32 &= ~bit
            if k == 10: said.append('falls'); break
            if k == 12: said.append('stone')
            continue
        step = pace_of(status32)
        if status32 & STOP and k != 3 or status32 & SLEEP and not status32 & STOP and k != 0: step = 0
        if k == 4 and step and left // step % (60 // step) == 0: said.append('mends')
        clocks[k] = left - step
    return status32, clocks, said


def summoning(compatibility, battle_speed): return compatibility * (battle_speed + 1) // 35            # 800A3xxx, order 3: how long the call of a GF takes; `compatibility` as it is kept (6,000 less what is shown x 10 or so: ff8_junction.py)


def summoning_tick(left, status32): return max(left - pace_of(status32), 0)                            # 800A53C4


def limit_stage(hp, hp_most, statuses, fallen, r, share=250, cursed=False):
    """800A21B0, asked anew each time the window of orders opens: 0 no limit, 1 to 4 its stage. `statuses`: the sum of bytes 16 to 47 of part 29 of the kernel over the statuses the character has (poison, blind, silence, petrifying, confusion 30, Slow 15,
    Doom 45, Aura 200); `fallen`: how many of the party are down; `share`: 250, only Seifer 100."""
    if cursed: return 0
    return min(max(div(statuses * 10 + fallen * 200 + 1600 - div(hp * share * 10, hp_most), r + 160) - 4, 0), 4)


def carded(hp, hp_most, usual, rare, r1, r2, held=0):
    """8009ED2C, the command Card: None when it cannot be (the monster has no card, F9h and FAh of its record; or you hold a hundred of it), False when it fails, else the card. The less of its HP is left the surer:
    2 in 256 at full HP. By 16 in 256 it is the rare one."""
    if usual == rare == 0xFF: return None
    if r1 > 0x100 - hp * 0xFF // hp_most: return False
    card = rare if r2 < 16 else usual; return None if card < 77 and held > 99 else card


def devoured(hp, target_hp, r):
    """8009F040, the command Devour: whether it works. Never on one with more HP than the user; else by `(user's HP - its HP) x 255 / user's HP` in 256. What it gives is a row of `devour` (FBh to FDh of its record by its stage, FFh: it cannot be eaten)."""
    share = (hp - target_hp) * 0xFF // hp if hp >= target_hp else 0; return share > 0 and r <= share


def searched(blanks, r):
    """8009E7B0, Angelo Search: the item. **Which group is no chance but the clock**: the low byte of the number of pictures shown since the console was switched on; `r` picks within the group."""
    first, many = next(g for end, g in ((0x80, (1, 8)), (0xA0, (101, 98)), (0xB0, (9, 23)), (0xC0, (66, 34)), (0xC8, (33, 32)), (0x100, (33, 7))) if blanks & 255 < end); return first + r % many


# -- beside the game's own program ------------------------------------------------------------------------------------
class Bench:
    def __init__(self, disc):
        import r3000
        self.m = m = r3000.Machine(); m.load(0x80010000, disc.program()); m.write(0x8005F0F0, bytes(0x8008E958 - 0x8005F0F0)); m.write(0x80078E00, disc.read('root/128')); m.load(0x80098000, disc.read('root/25')); m.r[28] = 0x8005EC24
        self.r = 0; self.rs = []; m.hooks[0x8009B15C] = lambda machine: self.rs.pop(0) if self.rs else self.r

    def put(self, i, f):
        m = self.m; b = bytearray(SIZE); struct.pack_into('<I', b, AT['status32'], f.status32); struct.pack_into('<ii', b, AT['hp'], f.hp, f.hp_most); struct.pack_into('<8H', b, AT['element_defence'], *f.element_defence)
        struct.pack_into('<I', b, AT['marks'], f.marks); struct.pack_into('<H', b, AT['status16'], f.status16); b[AT['status_defence']:AT['status_defence'] + 40] = bytes(f.status_defence)
        for name in ('level', 'strength', 'vitality', 'magic', 'spirit', 'luck', 'evade'): b[AT[name]] = getattr(f, name)
        m.write(FIGHTER + SIZE * i, bytes(b))

    def blow(self, blow, hit=255, bonus=0, chance=0):
        m = self.m; g = lambda a, v: m.write(a, bytes([v & 0xFF])); g(0x800EEBB8, blow.share); g(0x800EEBB9, blow.element); g(0x800EEBBA, chance); g(0x800EEBBB, hit); g(0x800EEBBC, bonus); g(0x800EEBBD, blow.a); g(0x800EEBBE, blow.b); g(0x800EEBBF, blow.c)
        m.write(0x800EEBC0, struct.pack('<H', blow.summon)); m.write(0x800EEBC4, struct.pack('<I', blow.statuses)); m.write(0x800EEBC8, struct.pack('<I', blow.boost)); g(0x800EE44F, blow.critical); g(0x800EE456, 1 if blow.shelled else 0); g(0x800EE4C1, 2); g(0x800EE4C5, 0); g(0x800EE4C6, 0)
        if blow.kind == 10: g(0x800EEBBB, blow.level_step)

    def run(self, routine, *args, quiet=()):
        m = self.m
        for a in quiet: m.hooks[a] = lambda machine: 0
        try: v = m.call(routine, *args)
        finally:
            for a in quiet: del m.hooks[a]
        return (v ^ 0x80000000) - 0x80000000, m.b[m.at(0x800EE4C6)]


def some_fighter(rng, character):
    f = Fighter(character=character); f.level = rng.randrange(1, 101)
    for name in ('strength', 'vitality', 'magic', 'spirit', 'luck', 'evade'): setattr(f, name, rng.choice((rng.randrange(256), rng.randrange(100))))
    f.hp_most = rng.randrange(1, 10000 if character else 400000); f.hp = rng.randrange(0, f.hp_most + 1); f.element_defence = [rng.choice((800, 800, 700, 900, 1000, 0, rng.randrange(1001))) for _ in range(8)]; f.status_defence = [rng.choice((100, 100, 0, 150, 200, 255, rng.randrange(256))) for _ in range(40)]
    f.status32 = sum(bit for bit in (PROTECT, SHELL, FLOAT, VIT0, 0x80000, 0x800000, 0x200000, 0x800) if rng.random() < .15); f.status16 = sum(bit for bit in (DEATH, PETRIFY, BLIND, ZOMBIE) if rng.random() < .1); f.marks = 0x10000 if rng.random() < .1 else 0
    return f


def bench(disc, cases, seed=5, say=print):
    B = Bench(disc); rng = random.Random(seed); total = 0
    def tried(name, n, bad):
        nonlocal total
        say('%s %d of %d %s come out as in the game' % ('BAD ' if bad else 'ok  ', n - bad, n, name)); total += bad
    bad = 0
    for n in range(cases):
        a, t = some_fighter(rng, True), some_fighter(rng, False); i, j = (rng.randrange(3), rng.randrange(3, 11)) if rng.random() < .5 else (rng.randrange(3, 11), rng.randrange(3)); a.character = i < 3; B.put(i, a); B.put(j, t); B.r = r = rng.randrange(256)
        hit, bonus = rng.choice((255, rng.randrange(256))), rng.randrange(60); B.blow(Blow(), hit, bonus); real = (B.run(0x8009BEA4, i, j)[0], B.m.call(0x8009BE24, i) and 0 or B.m.b[B.m.at(0x800EE44F)]); own = (int(hits(hit, a.status16 & BLIND, a.luck, t.evade, t.luck, r)), int(critical(a.luck, bonus, r)))
        bad += real[:2] != own[:2]
        if real[:2] != own[:2] and bad < 4: say('hit %d bonus %d chance byte %d: game %s, rules %s' % (hit, bonus, r, real[:2], own[:2]))
    tried('hits and critical blows', cases, bad); bad = 0
    for n in range(cases):
        a, t = some_fighter(rng, True), some_fighter(rng, False); i, j = rng.randrange(3), rng.randrange(3, 11); B.put(i, a); B.put(j, t); B.r = r = rng.randrange(256); reached = []
        chance, attack, soak, k = rng.choice((0xFF, 250, 200, 100, rng.randrange(256))), rng.randrange(256), rng.randrange(256), rng.choice((*range(7), *range(8, 40))); wide = k >= 8; bit = 1 << (k - 8 if wide else k); has = bool((t.status32 if wide else t.status16) & bit)
        B.m.hooks[0x8009BFE0] = B.m.hooks[0x8009C090] = lambda machine: reached.append(1) or 1
        try: B.m.call(0x8009C104, i, j, k, bit, int(wide), attack, soak, chance)
        finally: del B.m.hooks[0x8009BFE0], B.m.hooks[0x8009C090]
        own = status_takes(chance, attack, soak, t.status_defence[k], r, has); bad += bool(reached) != own
        if bool(reached) != own and bad < 4: say('status %d chance %d attack %d soak %d resist %d byte %d: game %s, rules %s' % (k, chance, attack, soak, t.status_defence[k], r, bool(reached), own))
    tried('statuses', cases, bad); bad = 0
    for n in range(cases):
        i, j = (rng.randrange(3), rng.randrange(3, 11)) if rng.random() < .6 else (rng.randrange(3, 11), rng.randrange(3)); a, t = some_fighter(rng, i < 3), some_fighter(rng, j < 3); B.put(i, a); B.put(j, t); B.r = r = rng.randrange(256); power = rng.choice((rng.randrange(1, 256), rng.randrange(1, 60)))
        blow = Blow(element=rng.choice((0, 0, 1 << rng.randrange(8), rng.randrange(256))), share=rng.choice((0, 50, 100, rng.randrange(256))), critical=rng.random() < .3, statuses=EVERYTHING if rng.random() < .1 else 0, shelled=rng.random() < .8)
        what = rng.randrange(3)
        if what == 0: blow.kind = rng.choice((0, 0, 0x13, 1, 3)); B.blow(blow); real = B.run(0x8009CF38, i, j, power, blow.kind, quiet=(0x8009C8B8,)); own = physical(a, t, power, blow, r)
        elif what == 1:
            blow.kind = rng.choice((0, 0, 6, 10, 1, 4, 2, 5)); blow.a, blow.b, blow.c = rng.randrange(1, 101), rng.randrange(256), rng.randrange(256); blow.boost, blow.summon, blow.level_step = rng.randrange(75, 251), rng.choice((0, 10, 40, 100)), rng.randrange(1, 6)
            if blow.kind == 4: blow.a, blow.b = rng.randrange(101, 256), rng.randrange(0, 100)
            B.blow(blow); real = B.run(0x8009D7D8, i, j, power, blow.kind, quiet=(0x8009C8B8, 0x8009D594)); own = magical(a, t, power, blow, r)
        else: blow.kind = rng.choice((7, 8)); B.blow(blow); real = B.run(0x8009DEF0, i, j, power, blow.kind, quiet=(0x8009DD2C, 0x8009D594)); own = healing(a, t, power, blow, r)
        same = real[0] == own[0] and (bool(real[1] & 1) == own[1] if what < 2 else bool(real[1] & 1) != own[1] or real[0] == 0 or bool(real[1] & 4))
        bad += not same
        if not same and bad < 6: say('%s kind %Xh power %d byte %d element %02X share %d, attacker %s, target %s: game %s, rules %s' % (('blow', 'magic', 'cure')[what], blow.kind, power, r, blow.element, blow.share, (i, a.strength, a.magic), (j, t.vitality, t.spirit, hex(t.status32), hex(t.status16), t.element_defence), real, own))
    tried('blows, spells and cures', cases, bad); bad = 0; m = B.m
    for n in range(cases):
        i = rng.randrange(11); f = some_fighter(rng, i < 3); speed = rng.randrange(256); f.status32 = sum(bit for bit in (SLEEP, HASTE, SLOW, STOP) if rng.random() < .2); B.put(i, f); m.b[m.at(FIGHTER + SIZE * i + AT['speed'])] = speed
        full = bar_full(rng.randrange(5)); bar = rng.randrange(full + 1); at = FIGHTER + SIZE * i + 0x18; B.r = r = rng.randrange(256); m.write(at, struct.pack('<ii', full, bar)); m.call(0x800A559C, i); real = [struct.unpack('<i', m.bytes(at + 4, 4))[0]]
        m.write(at, struct.pack('<ii', full, bar)); done = m.call(0x800A5688, i); real += [struct.unpack('<i', m.bytes(at + 4, 4))[0], bool(done)]; own = [bar_start(full, speed, r), *bar_step(bar, full, speed, f.status32, f.status16, m.b[m.at(0x8007DADA)])]
        j = rng.randrange(3, 11); chance, tier, rare = rng.choice((0, rng.randrange(256))), rng.randrange(3), rng.random() < .3; items = [(rng.randrange(1, 200), rng.randrange(1, 9)) for _ in range(4)]; info = 0x801F1000; m.write(0x801F0000, struct.pack('<I', info)); m.write(FIGHTER + SIZE * j + 8, struct.pack('<I', 0x801F0000))
        m.write(info, bytes(0x200)); m.b[m.at(info + 0x14C)] = chance; m.write(info + 0x11C + 8 * tier, bytes(x for t in items for x in t)); m.b[m.at(0x800EEACE + 0x47 * (j - 3))] = tier; m.b[m.at(0x80078DF8)] = 2 if rare else 0; r1, r2 = rng.randrange(256), rng.randrange(256); B.rs = [r1, r2]
        m.write(0x801F3000, bytes(8)); got = m.call(0x800AF134, j, 0x801F3000, 0x801F3004, speed); B.rs = []; real.append(None if got == 2 else False if got == 0 else (m.b[m.at(0x801F3000)], m.b[m.at(0x801F3004)])); own.append(steal(chance, speed, items, r1, r2, rare)); bad += real != own
        if real != own and bad < 5: say('time and theft: speed %d full %d bar %d byte %d, chance %d bytes %d %d: game %s, rules %s' % (speed, full, bar, r, chance, r1, r2, real, own))
    tried('bars of time and thefts', cases, bad); bad = 0
    for n in range(cases):
        i, j = rng.randrange(3), rng.randrange(11); a, t = some_fighter(rng, True), some_fighter(rng, j < 3); a = t if i == j else a; B.put(i, a); B.put(j, t); power = rng.randrange(1, 256); kind = rng.choice((0xE, 0xF, 9)); hit = rng.choice((255, rng.randrange(256))); r = rng.randrange(256)
        item, doubled = rng.random() < .5, rng.random() < .5; now = rng.randrange(0, 10000); result = 0x80078720 + 0x1D0 * i; m.write(result + 0x172, struct.pack('<H', now)); m.write(result + 0x190, struct.pack('<I', 2 if doubled else 0))
        B.blow(Blow(), hit, 0, 0); m.write(0x800EE456, bytes([2 if item else 1])); B.rs = [r, 99]; real = B.run(0x8009E110, i, j, power, kind, quiet=(0x8009DD2C,)); B.rs = []; own = mends(a, t, power, kind, hit, r, item, doubled, now)
        same = (own is None and real[1] & 4) or (own is not None and not real[1] & 4 and real[0] == own[0] and (bool(real[1] & 1) != own[1] or own[0] == 0))
        kind2 = rng.choice((0xB, 0xC, 0xD, 0x12)); c = rng.randrange(256); blow = Blow(c=c); B.blow(blow, hit); real2 = B.run(0x8009D6C4, i, j, power, kind2)[0]; own2 = fixed(t, power, kind2, hit, c); bad += not same or real2 != own2
        if (not same or real2 != own2) and bad < 5: say('mending kind %Xh power %d hit %d byte %d: game %s, rules %s; fixed kind %Xh: game %d, rules %d' % (kind, power, hit, r, real, own, kind2, real2, own2))
    tried('mendings and fixed damage', cases, bad); bad = 0; info = 0x801F1000; m.write(0x801F0000, struct.pack('<I', info)); blanks = [0]; m.hooks[0x80042634] = lambda machine: blanks[0]; m.hooks[0x800A4320] = m.hooks[0x800B0248] = m.hooks[0x800B02AC] = lambda machine: 0
    for n in range(cases):
        j, i = rng.randrange(3, 7), rng.randrange(3); most = rng.randrange(1, 60000); hp = rng.choice((most, rng.randrange(1, most + 1))); usual, rare = rng.choice(((255, 255), (rng.randrange(110), rng.randrange(110)))); r1, r2 = rng.randrange(256), rng.choice((rng.randrange(256), rng.randrange(20)))
        t = some_fighter(rng, False); t.hp, t.hp_most = hp, most; B.put(j, t); m.write(FIGHTER + SIZE * j + 8, struct.pack('<I', 0x801F0000)); m.write(info + 0xF9, bytes((usual, rare))); held = rng.choice((0, 99, 100)); card = rare if r2 < 16 else usual; m.write(0x80078658, bytes(0x80))
        if card < 77: m.write(0x80078658 + card, bytes((held,)))
        B.rs = [r1, r2]; m.b[m.at(0x800EE45D)] = 0; got = m.call(0x8009ED2C, j); B.rs = []; real = [None if not got else False if m.b[m.at(0x800EE45D)] == 255 else m.b[m.at(0x800EE45D)]]; own = [carded(hp, most, usual, rare, r1, r2, held)]
        a = some_fighter(rng, True); a.hp = rng.randrange(1, 10000); t.hp = rng.randrange(1, 12000); B.put(i, a); B.put(j, t); B.r = r1; m.call(0x8009F040, i, j, 0); real.append(bool(m.b[m.at(0x800EE46E)])); own.append(devoured(a.hp, t.hp, r1)); blanks[0] = rng.randrange(1 << 20); real.append(m.call(0x8009E7B0)); own.append(searched(blanks[0], r1)); bad += real != own
        if real != own and bad < 5: say('card, devour, search: HP %d of %d, cards %d %d, bytes %d %d, held %d; %d eats %d; blanks %d: game %s, rules %s' % (hp, most, usual, rare, r1, r2, held, a.hp, t.hp, blanks[0], real, own))
    tried('cards, meals and finds', cases, bad); bad = 0; said = []; hooks = {0x800A59AC: 'falls', 0x800A2520: 'stone', 0x800B095C: 'mends', **{a: None for a in (0x800B08AC, 0x8009AFF0, 0x800A1AB8, 0x800A1CFC, 0x8009AF98, 0x800A240C)}}
    for a, word in hooks.items(): m.hooks[a] = lambda machine, word=word: (said.append(word) if word else None) and 0 or 0
    for n in range(cases):
        i = rng.randrange(7); f = some_fighter(rng, i < 3); f.status16 = 0; f.status32 = rng.getrandbits(14) & (rng.getrandbits(14) if rng.random() < .7 else 0x3FFF); B.put(i, f); clocks = [rng.choice((NEVER, 0, rng.randrange(0, 200), 60 * rng.randrange(1, 12), rng.randrange(1, 3000))) for _ in range(14)]; at = 0x800ED1AC + SIZE * i
        m.write(at, struct.pack('<14h', *clocks)); said.clear(); m.call(0x800B09F0, i); real = [struct.unpack('<I', m.bytes(FIGHTER + SIZE * i + AT['status32'], 4))[0], list(struct.unpack('<14h', m.bytes(at, 28))), list(said)]; own = [*status_tick(f.status32, clocks)]
        c = rng.randrange(3); who = rng.randrange(11); most = rng.randrange(1, 10000); hp = rng.randrange(0, most + 1); s16, s32, down = rng.randrange(256) & rng.randrange(256), rng.getrandbits(24) & rng.getrandbits(24) & rng.getrandbits(24), [rng.random() < .3 for _ in range(3)]; res = 0x80078720 + 0x1D0 * c; settings = m.bytes(0x8007DACC, 60)
        for x in range(3): m.write(FIGHTER + SIZE * x, struct.pack('<I', 0)); m.write(0x800ED1D4 + SIZE * x, struct.pack('<I', 1)); m.write(0x80078720 + 0x1D0 * x + 0x1B2, struct.pack('<H', 1 if down[x] else 0))
        s16 = s16 & ~1 | down[c]; m.b[m.at(0x800ED213 + SIZE * c)] = who; m.write(res + 0x1B2, struct.pack('<H', s16)); m.write(res + 0x188, struct.pack('<I', s32)); m.write(res + 0x172, struct.pack('<2h', hp, most)); B.r = r = rng.randrange(256); real.append(m.call(0x800A21B0, c))
        own.append(limit_stage(hp, most, sum(settings[16 + b] for b in range(8) if s16 >> b & 1) + sum(settings[24 + b] for b in range(24) if s32 >> b & 1), sum(down), r, 100 if who == 6 else 250, bool(s32 & 0x200)))
        k, speed = rng.randrange(14), rng.randrange(5); m.b[m.at(0x80077E58)] = speed; m.call(0x800B0574, i, 1 << k); real.append(struct.unpack('<h', m.bytes(at + 2 * k, 2))[0]); own.append(status_time(m.b[m.at(0x8007DACC + k)], speed))
        left = rng.choice((0, 1, 2, rng.randrange(3000))); s32 = sum(bit for bit in (HASTE, SLOW) if rng.random() < .3); m.write(0x800ED1D4, bytes(4)); m.write(0x80078720 + 0x14, struct.pack('<H', left)); m.write(0x80078720 + 0x188, struct.pack('<I', s32)); m.call(0x800A53C4); real.append(struct.unpack('<H', m.bytes(0x80078734, 2))[0]); own.append(summoning_tick(left, s32)); bad += real != own
        if real != own and bad < 5: say('clocks: statuses %X %s, HP %d of %d, fallen %s, character %d, chance %d, statuses %X %X: game %s, rules %s' % (f.status32, clocks, hp, most, down, who, r, s16, s32, real, own))
    for a in hooks: del m.hooks[a]
    tried('clocks of the statuses and of a summons, and stages of the limits', cases, bad)
    say('(%d steps of the battle program)' % B.m.steps); return not total


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--bench', type=int, metavar='CASES'); A.add_argument('--magic', action='store_true')
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.bench: return 0 if bench(d, a.bench) else 1
    if a.magic:
        import ff8_junction as Jn
        K = Jn.Kernel(d.read('root/128'))
        for i in range(1, 57):
            k = K.magic(i); print('%-12s power %3d, %-34s element %02X, statuses %08X %04X chance %3d, draw resist %2d, hits %d' % (K.name(1, struct.unpack_from('<H', k)[0]), k[8], KINDS.get(k[7], '?'), k[0xE], struct.unpack_from('<I', k, 0x10)[0], struct.unpack_from('<H', k, 0x14)[0], k[0x16], k[0xC], k[0xD]))


if __name__ == '__main__':
    sys.exit(main())
