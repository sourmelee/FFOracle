#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): its rules of battle, and the bench on which the cartridge's own program proves them.

  python3 tools/ff4_nds_rules.py GAME.nds --check [--cases N]      every rule against the program's routine, with battlers and chances drawn at random
  python3 tools/ff4_nds_rules.py GAME.nds --member WHO LEVEL [RIGHT LEFT HEAD BODY ARMS]      a member's numbers (things by number, 0 for nothing)
  python3 tools/ff4_nds_rules.py GAME.nds --member ... --blow MONSTER [--spell NUMBER]        1,000 tries at a monster

  from ff4_nds_rules import Bench
  b = Bench('GAME.nds'); b.start(); b.new_game()          # the program's own start: tables read, a new game laid into memory

Rules (HIGH: each is one routine of overlay 1, equal to it in every case tried; places in docs/games/ff4-nds-rules.md). All sums are of whole numbers;
4096 stands for 1 where the program multiplies by a fraction. A Battler holds the five numbers, the attack, defence and magic records and the marks; `draws` is a
function n -> 0 .. n - 1 and is asked in the program's order.

class Bench lays the program (and an overlay when asked) into the memory of tools/arm9.py, answers the console's own services (files, memory, chance), and runs
the program's routines there. Nothing of the program is kept or written anywhere. Read-only on its input.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_nds as Q
try:
    import arm9
except ImportError:                                                         # without the bench the rules alone
    arm9 = None


# ---------------------------------------------------------------- numbers as the program reckons them

ONE = 0x1000
TOAD, MINI, BLIND, KO, PIG, CURSE, FLOAT, PROTECT, SHELL, DARKNESS, RIME, CRY, NULL_PHYSICAL, BUBBLE, BRAVERY, FAITH = 4, 6, 7, 9, 12, 13, 15, 21, 22, 23, 28, 29, 31, 34, 35, 36
LAST_STAND, ADRENALINE, SURE = 55, 167, 170                         # abilities: two that ask whether a quarter of the HP or less is left; one that never misses
DRAIN, HEAL, FIRE, DARK, UNDEAD = 4, 1, 0x20, 0x400, 0x100
AIM, JUMP, LOVE = 25, 31, 178                                                 # commands: always hits; the gift that counts Whyt's battles
MOST = 9999


def clamp(v, low, high):
    return low if v < low else high if v > high else v


def tdiv(a, b):
    """Division that rounds towards zero."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def part(v, by):
    """v times by / 4096, the rest cut off below."""
    return v * by >> 12


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


class Battler:
    """`five`: strength, stamina, speed, intellect, spirit. `attack` {attack, hit, element, front, back, laid [(conditions, chance)] x 2, hurts};
    `defence` {defence, evasion, absorbs, halves, immune, less}; `magic` {weak, defence, evasion}."""

    def __init__(self, **k):
        self.side, self.index, self.level, self.number = 0, 0, 1, 0
        self.five = [1] * 5
        self.attack = {'attack': 1, 'hit': 100, 'element': 0, 'front': ONE, 'back': ONE, 'laid': [(0, 0), (0, 0)], 'hurts': 0}
        self.defence = {'defence': 0, 'evasion': 0, 'absorbs': 0, 'halves': 0, 'immune': 0, 'less': 0}
        self.magic = {'weak': 0, 'defence': 0, 'evasion': 0}
        self.hp = self.most = 100
        self.conditions, self.kinds, self.abilities, self.back, self.command = 0, 0, frozenset(), 0, 1
        self.element = -1                                           # what Upgrade and the like lay on the weapon, -1 nothing
        self.twice_intellect = 0                                    # the mark at 2C8h, Bluff
        self.whyt = 0                                               # battles fought by Whyt, for the command LOVE
        self.stance = self.charge = self.blinks = 0                 # Defend and the like; times of Focus; images left by Blink
        self.raging = 0                                             # holds the axe that lays Berserk on its bearer for good
        self.spell = -1                                             # the number of the spell or thing that the command uses
        self.__dict__.update(k)

    def has(self, condition):
        return self.conditions >> condition & 1


# ---------------------------------------------------------------- a battler's numbers with what lies on him

def hp_of(b):
    """(HP, most HP) (020E6FBC): Bubble doubles, Curse leaves nine tenths; a member has 9,999 at most."""
    most = b.most
    if b.has(BUBBLE): most *= 2
    if b.has(CURSE): most = most * 90 // 100
    if b.side == 0: most = min(most, MOST)
    most = clamp(most, 0, 999999)
    return clamp(b.hp, 0, most), most


def low(b):
    """A quarter of the HP or less is left."""
    hp, most = hp_of(b)
    return hp <= tdiv(most * 25, 100)


def five_of(b):
    """020E6284: Hero's Rime a tenth more, Bravery and Faith a fifth more strength and intellect, Curse half of all; a toad and a small one have strength and stamina 1."""
    v = list(b.five)
    if b.has(RIME): v = [clamp(part(x, 0x119A) & 0xFF, 0, 99) for x in v]
    if b.has(BRAVERY): v[0] = clamp(part(v[0], 0x1333) & 0xFF, 0, 99)
    if b.has(FAITH): v[3] = clamp(part(v[3], 0x1333) & 0xFF, 0, 99)
    if b.has(CURSE): v = [clamp(part(x, 0x800), 0, 99) for x in v]
    if b.twice_intellect: v[3] = clamp((v[3] & 0x7F) << 1, 0, 99)
    if b.has(TOAD) or b.has(MINI): v[0] = v[1] = 1
    return v


def attack_of(b):
    """020E669C: a toad and a small one have attack 1; a toad and a pig no element and no conditions to lay."""
    a = dict(b.attack)
    if b.has(TOAD) or b.has(MINI): a['attack'] = 1
    if b.element != -1: a['element'] = a['element'] & DRAIN | b.element & 0xFFFF
    if b.has(TOAD) or b.has(PIG): a['element'], a['laid'] = 0, [(c, 0) for c, _chance in a['laid']]
    return a


def defence_of(b):
    """020E68D8: who gathers his strength with Focus has defence 1."""
    d = dict(b.defence)
    v = d['defence']
    if LAST_STAND in b.abilities and low(b): v = clamp(v << 1, 0, MOST)
    if b.has(CRY): v = clamp(v >> 1, 0, MOST)
    if b.has(PROTECT): v = clamp(tdiv(v * 0x1800, ONE), 0, MOST)
    if b.has(TOAD) or b.has(MINI): v = 1
    if b.charge: v = 1
    d['defence'] = v
    return d


def magic_of(b):
    """020E6B54."""
    m = dict(b.magic)
    v = m['defence']
    if LAST_STAND in b.abilities and low(b): v = s16(v << 1)
    if b.has(CRY): v >>= 1
    if b.has(SHELL): v = s16(tdiv(v * 0x1800, ONE))
    m['defence'] = v
    return m


# ---------------------------------------------------------------- a blow

def factor(bits, more, less, up, down, absorbed):
    """020EDEB8: for each bit of an attack times `up` where the target is weak and times `down` where it withstands; one who absorbs withstands with what he is weak to."""
    v = ONE
    if absorbed: less = more
    for k in range(16):
        if bits >> k & 1:
            if more >> k & 1: v = part(v, up)
            if less >> k & 1: v = part(v, down)
    return v


def by_element(element, weak, halves, absorbed):
    """020EDF20: 1.5 and 0.5; 2 and 0.25 for a target whose bit 1000h of `halves` is set. Healing, poison, drain and bit 800h count for nothing here."""
    up, down = (0x2000, 0x400) if halves & 0x1000 else (0x1800, 0x800)
    return factor(element & 0xE7F8, weak, halves, up, down, absorbed)


def absorbs(element, absorbed):
    """020EDFC8."""
    return bool(element & absorbed & 0xF7F8)


def chance_to_hit(a, d):
    """020ECED0, in a hundred."""
    v = attack_of(a)['hit'] + five_of(a)[2] + 20 - (defence_of(d)['evasion'] + five_of(d)[2])
    if a.has(BLIND): v = tdiv(v, 10)
    return clamp(v, 0, 100)


def critical(a, d, draws):
    """020ECF6C: 5 in a hundred and one more for each point of speed above the target's, twice as much with Adrenaline; 25 at most."""
    v = five_of(a)[2] - five_of(d)[2] + 5
    if ADRENALINE in a.abilities and low(a): v *= 2
    return draws(100) < clamp(v, 0, 25)


def rows(a, d, record, jumping=False):
    """020ECE64: a row that is not the front one counts with the part the attack record gives, for him who strikes and for him who is struck."""
    if jumping: return ONE
    return (record['front'] if a.back == 1 else ONE) * (record['back'] if d.back == 1 else ONE) >> 12


def blow(a, d, draws, oil=False, jumping=False):
    """020ECA98: level x strength x attack over the target's stamina, level and defence, times 1 to 1.3, then element, kind and row."""
    r, t = attack_of(a), defence_of(d)
    fa, fd = five_of(a), five_of(d)
    luck = part_of_thousand(draws(301))
    element = r['element']
    if a.has(DARKNESS) and hp_of(a)[0] > 1 and a.index != d.index: element |= DARK
    absorbed = absorbs(element, t['absorbs']) or bool(d.kinds & UNDEAD and element & DRAIN)
    attack = r['attack']
    if a.command == LOVE: attack = min(attack + a.whyt, 999)
    elemental = by_element(element, magic_of(d)['weak'], t['halves'], absorbed)
    kind = factor(r['hurts'] & 0xFFFF, d.kinds, t['less'], 0x1800, 0x800, absorbed)
    v = tdiv(fa[0] * a.level * attack, fd[1] + d.level + t['defence'])
    v = tdiv(v * luck, ONE)
    for by in (elemental, kind, 0x1800 if oil and element & FIRE else ONE, 0x2000 if ADRENALINE in a.abilities and low(a) else ONE, rows(a, d, r, jumping)): v = part(v, by)
    return max(v, 0)


def fight(a, d, draws, conditions=(), oil=False, jumping=False, struck_out=False, all_succeed=False):
    """020EC8E8, a whole blow: does it hit, how much, is it critical, what does it lay. Gives (damage or None for a miss, critical, conditions laid).
    `struck_out`: the target cannot be hit (bit 4 of a monster's own marks)."""
    if not (a.command == JUMP and d.number in (176, 226)):
        hit = chance_to_hit(a, d)
        if struck_out or a.command != AIM and SURE not in a.abilities and hit <= draws(100): return None, False, 0
    damage = blow(a, d, draws, oil, jumping)
    hard = critical(a, d, draws)
    if hard: damage = tdiv(damage * 120, 100)
    return max(damage, 1), hard, laid_by_blow(a, d, draws, conditions, all_succeed)


def may_lay(d, condition, table, all_succeed=False):
    """020EDE18: not when the target withstands it, and not when a condition lies on him that shuts it out (condition_parameter, 10h)."""
    if not all_succeed and defence_of(d)['immune'] >> condition & 1: return False
    return not table[condition] & d.conditions


def laid_by_blow(a, d, draws, table, all_succeed=False):
    """020ED020: two lots of conditions, each with a chance of its own; the draw is asked for even where there is nothing to lay. The program hands the lot on as a
    signed number of 16 bits: a lot with Float (bit 15) stands for every condition from 15 to 31, and what lies in the bits above 15 alone is never laid."""
    out = 0
    for conditions, chance in attack_of(a)['laid']:
        n = draws(100)
        conditions = s16(conditions) & 0xFFFFFFFF
        if conditions and (n < chance or all_succeed):
            for k in range(32):
                if conditions >> k & 1 and may_lay(d, k, table, all_succeed): out |= 1 << k
    return out


# ---------------------------------------------------------------- spells

FLARE, QUAKE, TREMOR, SYLPH, EARTHQUAKE, BLADE, GIL, CURAJA, TSUNAMI, RETREAT, TELEPORT, SMOKE = 4523, 4520, 4909, 1512, 115, 6004, 4221, 4004, 74, 128, 4022, 4904
MANY = [0x1000, 0x1000, 0xCCD, 0xB33, 0x99A, 0x800] + [0x666] * 6         # 021453B0: a condition's chance by the number of targets
SPREAD = 0x40                                                               # flags_20: the more targets, the less for each


def share(spell, targets, base):
    """020ED9D8: 80 (healing 90) less 10 for each target, in a hundred; one target takes all."""
    if spell is not None and not spell['flags_20'] & SPREAD or targets == 1: return ONE
    return tdiv((base - 10 * targets) * ONE, 100)


def spell_damage(a, d, spell, draws, targets=1, times=1, oil=False):
    """020ED0C8 with 020ED44C: power x level x intellect (white magic: spirit) over the target's spirit, level and magic defence, times 1 to 1.3."""
    number, element, t = spell['number'], spell['element'], defence_of(d)
    absorbed = absorbs(element, t['absorbs']) or d.number == 0xD3 and number == FLARE
    if number != SYLPH and d.kinds & UNDEAD and element & DRAIN: absorbed = True
    if number in (QUAKE, EARTHQUAKE, TREMOR) and d.side == 1 and t['halves'] & 0x80: return 0
    if number == BLADE: return 1
    if number == GIL:
        v = five_of(a)
        return (v[4] + v[3] >> 2) * 16 >> 2
    m, five = magic_of(d), five_of(a)
    own = five[4] if spell['group'] == 0 else five[3]
    v = tdiv(own * a.level * spell['power'], five_of(d)[4] + d.level + m['defence'])
    v = max(v * part_of_thousand(draws(301)) >> 12, 0)
    strong = 0x2000 if ADRENALINE in a.abilities and low(a) else ONE
    for by in (share(spell, targets, 80), by_element(element, m['weak'], t['halves'], absorbed), 0x1800 if oil and element & FIRE else ONE, strong): v = part(v, by)
    return 0 if d.has(NULL_PHYSICAL) and spell['ability_flags'] & 0x100 else v * times


def spell_healing(a, d, spell, draws, targets=1, times=1):
    """020ED3A4 with 020ED59C: power x (an eighth of the target's stamina + half of the caster's spirit), 91 to 100 in a hundred of it; Curaja fills one target up."""
    v = spell['power'] * ((five_of(d)[1] >> 3) + five_of(a)[4] // 2)
    by = share(spell, targets, 90)
    v = tdiv(v * (100 - draws(10)) // 100 * by, ONE) * times
    return max(v, hp_of(d)[1]) if spell['number'] == CURAJA and targets == 1 else v


def chance_to_lay(a, d, chance, targets=1, spread=False):
    """020ED668: chance + intellect - the target's spirit and magic evasion, less for each of several targets."""
    return (chance + five_of(a)[3] - five_of(d)[4] - magic_of(d)['evasion']) * (MANY[targets] if spread else ONE) >> 12


def laid_by_spell(a, d, spell, draws, table, bad, targets=1):
    """020ED714: the conditions of a spell. Only a bad one (`bad`: condition_parameter 4, bit 200h) asks for luck, and never Toad, Pig and Mini among friends.
    What lies already in the way of Float, Pig, Toad and Mini is laid again, which takes it away. Gives the conditions laid."""
    if spell['number'] == TSUNAMI:
        gap = s16(a.level - d.level) * 10
        return 1 << KO if s16(gap) > draws(100) and may_lay(d, KO, table) else 0
    out = 0
    for k in range(39):
        if not (spell['condition'] | spell['condition_high'] << 32) >> k & 1: continue
        if not (k in (FLOAT, PIG, TOAD, MINI) and d.has(k) or may_lay(d, k, table)): continue
        friends = a.side == d.side and k in (TOAD, PIG, MINI)
        if not friends and bad[k]:
            n = draws(100)
            if chance_to_lay(a, d, spell['chance'], targets, bool(spell['flags_20'] & SPREAD)) <= n: continue
        out |= 1 << k
    return out


def part_of_thousand(n):
    """1 and n thousandths, in 4096ths."""
    return (n << 12) // 1000 + ONE


# ---------------------------------------------------------------- the whole action on one target

HALVED, QUARTERED, COVERING, COUNTERING = 1, 2, 4, 8                        # Battler.stance: Defend, Brace, stands before a friend, mark 6 (x 1.8)
CHARGE = [0x1000, 0x2000, 0x34CD, 0x4800]                                   # 02145384: Focus not at all, once, twice, three times
KICK = [0x1000, 0x1000, 0x99A, 0x800, 0x666, 0x4CD, 0x333]                  # by the number of targets
BERSERK, BLINK, CONFUSE, REFLECT = 14, 24, 2, 20
NEEDLES, PINCERS, KICKS, ITEMS, TWINCAST, LIMIT_BREAK, TWIN_METEOR = 134, 62, 68, 4, 65, 72, 4526


def cap(a, v):
    """020E3E6C: nobody deals more than 9,999, but for Limit Break and Twin Meteor, 99,999."""
    return min(v, 99999 if LIMIT_BREAK in a.abilities or a.spell == TWIN_METEOR else MOST)


def strike(a, d, draws, table, oil=False, jumping=False, targets=1, beyond=False, **how):
    """021246F4, Attack and every command that strikes. Gives a dict: number, heals (it gives HP: the target absorbs), missed, critical, laid (conditions), blinked."""
    out = {'number': 0, 'heals': False, 'missed': False, 'critical': False, 'laid': 0}
    damage, out['critical'], out['laid'] = fight(a, d, draws, table, oil, jumping, **how)
    missed, v = damage is None, damage or 0
    if d.stance & COUNTERING: v = part(v, 0x1CCD)
    if d.stance & HALVED and v: v = max(v >> 1, 1)
    if d.stance & COVERING: v = max(v * 3 >> 2, 1)
    if d.stance & QUARTERED: v = max(v >> 2, 1)
    if a.has(BERSERK): v = part(v, 0x1800)
    for number in (NEEDLES, PINCERS):
        if a.command == number: v = part(v, 0x2000)
    if jumping: v = part(v, 0x2000)
    if a.has(DARKNESS) and hp_of(a)[0] >= 2 and a.index != d.index: v = part(v, 0x2000)
    if a.charge: v = part(v, CHARGE[a.charge])
    if a.command == KICKS: v = part(v, KICK[targets]) or 1
    if beyond: missed = True                                                # mark 1Eh
    out['heals'] = absorbs(attack_of(a)['element'], defence_of(d)['absorbs'])
    if d.has(NULL_PHYSICAL): v = 0
    if d.has(BLINK): missed = True
    out['number'], out['missed'] = cap(a, v), missed
    if missed: out['number'], out['laid'], out['critical'] = 0, 0, False
    if missed and d.has(BLINK) and d.blinks <= 1: out['laid'] = 1 << BLINK  # what lies already and is laid again goes: the last image is gone
    return out


def cast(a, d, spell, draws, table, bad, targets=1, times=1, oil=False, undead=None, alive=True, untouched=False, lore=False, partner=None):
    """020E21F4, a spell that harms, with what follows: Defend and Brace, who absorbs, Death on the undead, Float, the most that can be dealt, the conditions.
    `undead`: by default a monster of that kind; `untouched`: nothing can touch him (bit 5 of the marks, or mark 1Eh); `lore`: a member with Item Lore."""
    if undead is None: undead = d.side == 1 and bool(d.kinds & UNDEAD)      # 020E559C
    out = {'number': 0, 'heals': False, 'mp': False, 'missed': False, 'nothing': False, 'laid': 0}
    if spell['power'] >= 1:
        out['mp'] = bool(spell['element'] & 0x800)
        if spell['number'] in (QUAKE, EARTHQUAKE, TREMOR) and d.side == 1 and defence_of(d)['halves'] & 0x80: out['missed'] = True
        v = spell_damage(a, d, spell, draws, targets, times, oil)
        if a.command == ITEMS and a.side == 0 and lore: v = part(v, 0x2000)
        if d.stance & QUARTERED and v: v = max(v >> 2, 1)
        if d.stance & HALVED and v: v = max(v >> 1, 1)
        if absorbs(spell['element'], defence_of(d)['absorbs']) or d.number == 0xD3 and spell['number'] == FLARE: out['heals'] = True
        if spell['condition'] >> KO & 1 and undead and alive: v, out['heals'] = MOST, True
        if d.has(FLOAT) and spell['flags_20'] & 4: v, out['nothing'] = 0, True
        v = max(cap(a, v), cap(partner, v)) if a.command == TWINCAST and partner else cap(a, v)
        out['number'] = 0 if untouched else v
    if spell['number'] in (RETREAT, TELEPORT, SMOKE): laid = True
    elif untouched: laid = 0
    else: laid = out['laid'] = laid_by_spell(a, d, spell, draws, table, bad, targets)
    if spell['power'] == 0: out['missed'], out['nothing'] = not laid, bool(laid) and not out['laid'] >> KO & 1
    return out


RAISE, ARISE, PHOENIX_DOWN, REGENERATE, RERAISE = 4006, 4007, 5008, 57, 152


def raised(d, number, undead, out):
    """020E2DA0: the fallen get up with a tenth of their HP (Raise, Phoenix Down) or with 9,999 (Arise, Reraise). The undead fall by it, or where they withstand KO lose
    5 or 10 hundredths of what HP they have."""
    if number not in (RAISE, ARISE, PHOENIX_DOWN, REGENERATE, RERAISE): return out
    if number in (REGENERATE, RERAISE): out['missed'] = True                # mark 8 is set even for one who gets up
    whole = number not in (RAISE, PHOENIX_DOWN)
    if undead and number not in (REGENERATE, RERAISE):
        out['heals'] = False
        if defence_of(d)['immune'] >> KO & 1: out['number'] = tdiv(hp_of(d)[0] * (10 if whole else 5), 100)
        else: out['cured'] |= 1 << KO
    elif d.has(KO):
        out['cured'] |= 1 << KO
        out['number'] = MOST if whole else tdiv(hp_of(d)[1] * 10, 100)
    else: out['missed'] = True
    return out


def mend(a, d, spell, draws, targets=1, times=1, undead=None):
    """020E26D0, a spell that heals: conditions it takes away, HP given; the undead lose what others gain. In `cured` KO stands for one who gets up, or for one of the
    undead who falls by it: the program lays what is there to take it away."""
    if undead is None: undead = d.side == 1 and bool(d.kinds & UNDEAD)
    out, late = {'number': 0, 'heals': True, 'missed': False, 'cured': 0}, 0
    for k in range(39):
        if k != KO and (spell['condition'] | spell['condition_high'] << 32) >> k - late & 1 and d.has(k):
            if k == BERSERK and d.raging: late = 1                          # who holds the Avenger stays enraged, and the program forgets to go on to the next bit
            else: out['cured'] |= 1 << k
    if spell['condition'] >> KO & 1: return raised(d, spell['number'], undead, out)
    if spell['power'] == 0: return out
    out['number'], out['heals'] = cap(a, spell_healing(a, d, spell, draws, targets, times)), not undead
    return out


ELIXIR, MEGALIXIR, BOMB_CORE, FANGS, BOOKS = 5006, 5007, 5045, (5035, 5036, 5037), (5030, 5031, 5061)


def used(a, d, thing, gives, oil=False, undead=None, untouched=False, lore=False):
    """020E2924, a thing used on a target where the thing casts no spell of its own (`casts` 0; one that does goes the way of the spell). `gives`: (HP, MP) of its row in
    thing_mends; `lore`: a member with Item Lore. No luck is asked. Gives what `mend` gives, with `mp` (the number is MP), `more_mp` (MP beside the HP) and `spent`
    (what the user loses): a Bomb Core deals the HP that he has and takes them, a fang deals half of them with its element."""
    if undead is None: undead = d.side == 1 and bool(d.kinds & UNDEAD)
    number, has = thing['number'], hp_of(a)[0]
    out = {'number': 0, 'heals': False, 'mp': False, 'more_mp': 0, 'missed': False, 'cured': 0, 'spent': 0}
    if number == BOMB_CORE: return dict(out, number=0 if untouched else cap(a, has), spent=has)
    if number in BOOKS: return out
    if number in FANGS:
        t = defence_of(d)
        v = part(part(tdiv(has, 2), by_element(thing['element'], magic_of(d)['weak'], t['halves'], False)), 0x1800 if oil and thing['element'] & FIRE else ONE)
        return dict(out, number=0 if untouched else cap(a, v), heals=absorbs(thing['element'], t['absorbs']))
    out['heals'] = True
    out['cured'] = sum(1 << k for k in range(32) if k != KO and thing['cures'] >> k & 1 and d.has(k) and not (k == BERSERK and d.raging))
    if thing['cures'] >> KO & 1: raised(d, number, undead, out)
    if number in (ELIXIR, MEGALIXIR): return dict(out, number=MOST, heals=not undead, more_mp=999999)
    if gives[0] > 0: out['number'], out['heals'] = gives[0], not undead
    elif gives[1] > 0: out['number'], out['heals'], out['mp'] = gives[1], True, True
    if lore: out['number'] = part(out['number'], 0x2000)
    return out


# ---------------------------------------------------------------- the menu

TENT, COTTAGE, STONE = 5020, 5021, 3
MORE = {5026: ('own_hp', 100, MOST), 5027: ('own_hp', 50, MOST), 5028: ('own_mp', 10, 999)}    # Golden Apple, Silver Apple, Soma Drop


class Party(list):
    """Members in the menu, each a dict: hp, most, mp, most_mp, conditions, five (with gear), own_hp and own_mp (his most without gear)."""


def lifts(m, bits, shuts):
    """0207F6E4 and 0207FD9C with 0207F650: what heals takes conditions away, but for a thing Toad, Mini and Pig not while the member is stone. Gives whether any went.
    The program makes its mask for 64 bits from a number of 32: no condition from 32 on is ever lifted, and 31 is as soon as the spell names one of them."""
    done = False
    for k in range(32):
        if (bits >> k & 1 or k == 31 and bits >> 32) and m['conditions'] >> k & 1 and not (shuts and k in (TOAD, MINI, PIG) and m['conditions'] >> STONE & 1):
            m['conditions'] &= ~(1 << k); done = True
    return done


def thing_in_menu(party, thing, gives, place=0, everyone=False):
    """0207EFC4, a thing used in the menu on the member at a place or on all: changes them and gives whether it did anything. Things whose element is not healing
    are another matter (0207F6E4 lays what they name); in the program only Gnomish Bread is one, and the menu gives that a way of its own."""
    number, done = thing['number'], False
    for m in party if everyone else [party[place]]:
        any_ = False
        if thing['element'] & 1:
            if thing['cures'] >> KO & 1 and m['conditions'] >> KO & 1:      # 0207F88C
                m['conditions'] &= ~(1 << KO); any_ = True
                if number not in (TENT, COTTAGE): m['hp'] = min(m['hp'] + clamp(tdiv(m['most'] * 10, 100), 0, m['most']), m['most'])
        any_ |= lifts(m, thing['cures'], True)
        if thing['element'] & 1:
            down = m['conditions'] >> STONE & 1 or m['conditions'] >> KO & 1
            if number != PHOENIX_DOWN and m['hp'] < m['most'] and not down and (gives[0] or m['hp'] == 0) and (m['hp'] or number in (TENT, COTTAGE)):      # 0207F2E0
                m['hp'] = min(m['hp'] + clamp(gives[0], 0, m['most']), m['most']); any_ = True
            if gives[1] and m['mp'] < m['most_mp'] and m['hp'] and not down:                                                                       # 0207F4EC
                m['mp'] = min(m['mp'] + clamp(gives[1], 0, m['most_mp']), m['most_mp']); any_ = True
        if number in MORE and m[MORE[number][0]] < MORE[number][2]:
            key, more, top = MORE[number]; m[key] = min(m[key] + more, top); any_ = True
        done |= any_
    return done


def spell_in_menu(party, spell, caster, place=0, everyone=False):
    """0207F9AC, a spell that heals, cast in the menu: as in battle, but no luck, and each of several targets costs 5 hundredths of 90 instead of the table of battle."""
    done = False
    stands = lambda m: m['hp'] and not m['conditions'] >> KO & 1 and not m['conditions'] >> STONE & 1
    seen = party if everyone else [party[place]]
    bits = spell['condition'] | spell['condition_high'] << 32
    for m in seen:                                                          # 0207FD9C
        if lifts(m, bits, False):
            done = True
            if spell['number'] == RAISE: m['hp'] = min(m['most'] // 10, m['most'])
            elif spell['number'] == ARISE: m['hp'] = m['most']
    if not (spell['element'] & 1 and not bits >> KO & 1): return done
    n = sum(1 for m in party if stands(m)) if everyone else 1
    left = 0
    for m in seen:                                                          # 0207FA68, 0207FC30
        if not stands(m) or m['hp'] >= m['most']: left += 1; continue
        v = spell['power'] * ((m['five'][1] >> 3) + (party[caster]['five'][4] >> 1))
        v = v * (ONE if n == 1 else tdiv((90 - 5 * n) * ONE, 100)) >> 12
        if v: m['hp'] = min(m['hp'] + min(v, m['most']), m['most'])
        if not everyone: return done or bool(v)
    return done or left < len(seen)


# ---------------------------------------------------------------- a member's numbers

FISTS, ONION = 6000, {6020: 'sword', 8013: 'shield', 8121: 'helm', 8228: 'armour', 8321: 'gloves'}
BOW, ARROWS, YANG, REACH = 9, 10, 10, 171                                    # kinds of weapon (first byte of a row), a member's number, an ability
FIVE = ('strength', 'stamina', 'speed', 'intellect', 'spirit')


def things(game):
    """Number of a weapon or a piece of armour -> its row; `armour` tells which. The word at 40h is a gift of HP."""
    out = {}
    for t in ('weapons', 'armour'):
        for r in game.table(t): out.setdefault(r['number'], dict(r, armour=t == 'armour', hp=struct.unpack('<i', bytes.fromhex(r['rest']['40']))[0]))
    return out


def of_thing(r, what, level):
    """What a thing gives (0207E93C, 0207E98C, 0207E9E0, 0207EA7C, 0207EAE0, 0207EB74, 0207EBD8 to 0207ED58): the Onion set grows with him who wears it."""
    o = ONION.get(r['number'])
    if o and what == {'sword': 'strength', 'shield': 'stamina', 'helm': 'speed', 'armour': 'intellect', 'gloves': 'spirit'}[o]: return level // 3
    if o == 'sword' and what == 'attack': return 2 * level
    if o == 'sword' and what == 'hit': return level + 50
    if o in ('shield', 'helm') and what == 'defense' or o == 'helm' and what == 'magic_defense': return level // 10
    if o == 'armour' and what in ('defense', 'magic_defense'): return level
    if o == 'gloves' and what in ('evasion', 'magic_evasion'): return level // 5
    return r[what]


def member(T, who, level, five, worn, abilities=()):
    """Five numbers, attack, defence and magic of a member (0206C518, 0206C71C, 0206CBB0, 0206CD08). `five` without gear; `worn` the numbers of the things in the right
    hand, the left hand, on head, body and arms (0 or less for nothing). Gives a dict of the fields of a Battler."""
    right, left, head, body, arms = (T.get(k) if k > 0 else None for k in worn)
    kind = lambda r: r['kind'] if r is not None and not r['armour'] else None
    v = list(five)
    seen = [head, body, arms] + ([] if kind(right) == BOW and kind(left) != ARROWS else [right, left])
    for r in seen:
        if r: v = [clamp(x + of_thing(r, name, level), 0, 99) for x, name in zip(v, FIVE)]

    a, b = (r if kind(r) is not None else None for r in (right, left))
    if kind(a) == BOW and kind(b) != ARROWS:                                # a bow without arrows and arrows without a bow count for nothing
        if b is None: a = None
        b = None
    elif kind(b) == ARROWS and kind(a) != BOW: b = None
    attack = {'attack': 0, 'hit': 0, 'element': 0, 'front': ONE, 'back': ONE, 'laid': [(0, 0), (0, 0)], 'hurts': 0}
    held = [r for r in (a, b) if r]
    if not held: attack['hit'], attack['front'] = of_thing(T[FISTS], 'hit', level), 0x800
    else:
        attack['attack'] = clamp(sum(of_thing(r, 'attack', level) for r in held), 0, MOST)
        attack['hit'] = tdiv(sum(of_thing(r, 'hit', level) for r in held), len(held))
        for r in held:
            if not r['reach'] & 2: attack['front'] -= 0x800 // len(held)
    for i, r in enumerate((a, b)):
        if r:
            attack['element'] |= r['element']; attack['hurts'] |= r['hurts']
            attack['laid'][i] = (r['condition'] | r['condition_high'] << 32, r['condition_chance'])
    if who == YANG: attack['attack'] = clamp(attack['attack'] + level * 3 // 2, 0, MOST)
    if REACH in abilities: attack['front'] = ONE

    shield = {'defence': 0, 'evasion': 0, 'absorbs': 0, 'halves': 0, 'immune': 0, 'less': 0}
    seen = [head, body, arms, right] + ([] if right and right['kind'] == BOW else [left])
    turned = any(r and r['armour'] and r['halves'] & DRAIN for r in (right, left, head, body, arms))
    for r in seen:
        if not r: continue
        shield['defence'] = clamp(shield['defence'] + of_thing(r, 'defense', level), 0, MOST)
        shield['evasion'] += of_thing(r, 'evasion', level)
        if r['armour']:
            shield['less'] |= r['kinds_less']
            shield['immune'] |= r['prevents'] | r['prevents_high'] << 32
            shield['absorbs' if turned else 'halves'] |= r['halves']        # the Cursed Ring: what the rest of the gear halves is absorbed
        else: shield['less'] |= r['hurts']
    magic = {'weak': 0, 'defence': 0, 'evasion': 0}
    for r in (head, body, arms, right, left):
        if r and r['armour']:
            magic['defence'] += of_thing(r, 'magic_defense', level); magic['evasion'] += of_thing(r, 'magic_evasion', level)
    return {'five': v, 'attack': attack, 'defence': shield, 'magic': magic}


# ---------------------------------------------------------------- the gauge

FULL = 0x64000                                                               # a gauge is 100 in 4096ths
SLOW, HASTE, HASTEMARCH = 17, 18, 27


def gauge_step(b, beat):
    """020E3884: what a gauge gains with one beat of the clock: a 32nd more for each point of speed; Hastemarch, Slow (a half less) and Haste (a half more)."""
    v = (five_of(b)[2] * ONE >> 5) + ONE
    if b.has(HASTEMARCH): v += beat * 5
    if b.has(SLOW): v -= v >> 1
    if b.has(HASTE): v += v >> 1
    return tdiv(v * beat, ONE)


def monster_step(b, rate, beat):
    """020EF43C: the same for a monster, whose own rate (drawn once between gauge_least and gauge_most, 020EF1BC) stands before it; Hastemarch does nothing for him."""
    v = rate * ((five_of(b)[2] * ONE >> 5) + ONE)
    step = part(v, 1) - (v >> 13 if b.has(SLOW) else 0)
    if b.has(HASTE): step += step >> 1
    return tdiv(step * beat, ONE)


NORMAL, FIRST_STRIKE, AMBUSH = 0, 1, 2


def gauge_at_start(side, start, draws):
    """020F9790 and 020F0978: 45 to 65 of 100 for everybody; full for the one side and empty for the other when a battle starts with a first strike or an ambush."""
    if start == NORMAL: return (draws(21) + 45) * ONE
    return FULL if (start == FIRST_STRIKE) == (side == 0) else 0


def casting(ability, fast=False):
    """020E7758: how far the second gauge runs before a command is carried out; Fast Talker needs half of it for spells."""
    return ability['wait'] * ONE >> (1 if fast else 0)


def steals(thief, row, draws, had=False):
    """020EDAAC, Steal: his speed in a hundred, then a second draw through the three things of the monster (steal, steal_2, steal_3). Gives the thing or -1; `had`: already robbed."""
    things_there = [(row['steal'], row['steal_chance']), (row['steal_2'], row['steal_2_chance']), (row.get('steal_3', -1), row.get('steal_3_chance', 0))]
    if had or all(t < 0 for t, _c in things_there): return -1
    if five_of(thief)[2] <= draws(100): return -1
    n = draws(100)
    for t, c in things_there:
        if n < c: return t
        n -= c
    return -1


def thrown(thing, level, draws):
    """020EDD14, the damage of Throw: who throws counts for nothing but with the Onion Sword. A quarter of ten times the attack and 100, all but doubled by chance."""
    v = (of_thing(thing, 'attack', level) * 25 // 10 + 100) * 1010 // 10
    return v // 10 * (draws(81) + 100) // 100


MOST_SPOILS = 9999999


def spoils(beaten, draws, hunter=False):
    """020F21E4: `beaten` a list of (row of monster_parameter, how many). Gives (experience in all, gil in all, the thing left or -1): one of the fallen is drawn and its
    four things are asked from the rarest on with one draw of 4,096; Treasure Hunter doubles each chance."""
    experience = gil = 0
    for r, n in beaten:
        experience = clamp(experience + max(r['experience'], 0) * n, 0, MOST_SPOILS)
        gil = clamp(gil + max(r['gil'], 0) * n, 0, MOST_SPOILS)
    k = draws(sum(n for _r, n in beaten))
    for r, n in beaten:
        if k < n: break
        k -= n
    left = draws(0x1000)
    for i in (4, 3, 2, 1):
        chance = r['drop_%d_chance' % i] << hunter
        if left < chance: return experience, gil, r['drop_%d' % i]
        left -= chance
    return experience, gil, -1


def shared(experience, able, lust=False):
    """020EAC0C: what each member gains who can (`able` of them; the fallen and the stone get nothing, and their part goes to the others); Level Lust half as much again."""
    return (experience * 3 // 2 if lust else experience) // able


def earned(gil, farmer=False):
    """020EC188: Gil Farmer half as much again."""
    return gil * 3 // 2 if farmer else gil


def gets_away(members, monsters, draws):
    """020EDA40, asked each 45 beats while the party runs: 49 in a hundred, and 89 for a party whose mean level is below the monsters'."""
    return draws(100) > (10 if tdiv(sum(members), len(members)) < tdiv(sum(monsters), len(monsters)) else 50)


# ---------------------------------------------------------------- battlers from the tables

def member_at(game, who, level, worn=(0, 0, 0, 0, 0), abilities=(), **more):
    """A member as the growth table makes him at a level (levels above 70 also gain by the commands that are set, growth_by_ability; that is not counted here).
    HP is the mean of what chance gives (02081120)."""
    rows = game.table('growth_%02d' % who)[:level]
    hp = sum(r['hp_least'] for r in rows) + sum(r['hp_most'] - r['hp_least'] for r in rows) // 2
    T = things(game)
    most = clamp(hp + sum(T[n]['hp'] for n in worn if n > 0), 0, MOST)
    got = member(T, who, level, [rows[-1][k] for k in FIVE], worn, abilities)
    return Battler(side=0, index=who, number=-1, level=level, hp=most, most=most, kinds=1, abilities=frozenset(abilities), raging=int(worn[0] == 6015 or worn[1] == 6015), **dict(got, **more))


def monster_at(game, number, **more):
    """A monster of monster_parameter."""
    r = next(x for x in game.table('monster_parameter') if x['number'] == number)
    laid = [(r['attack_condition'] | r['attack_condition_high'] << 32, r['attack_condition_chance']), (r['second_condition'] | r['second_condition_high'] << 32, r['second_condition_chance'])]
    return Battler(**dict(dict(side=1, index=7, number=number, level=r['level'], hp=r['hp'], most=r['hp'], five=[r[k] for k in FIVE], kinds=r['kind'],
                               attack={'attack': r['attack'], 'hit': r['hit'], 'element': r['attack_element'], 'front': r['part_front'], 'back': r['part_other'], 'laid': laid, 'hurts': r['kind']},
                               defence={'defence': r['defense'], 'evasion': r['evasion'], 'absorbs': r['absorbs'], 'halves': r['halves'], 'immune': r['immune'] | r['immune_high'] << 32, 'less': r['kinds_less']},
                               magic={'weak': r['weak'], 'defence': r['magic_defense'], 'evasion': r['magic_evasion']}), **more))


def tried(fn, times=1000, seed=1):
    """fn(draws) many times: hits in a hundred, least, mean and most of the number, critical hits in a hundred, how often each condition is laid."""
    R = random.Random(seed)
    out = [fn(R.randrange) for _ in range(times)]
    hits = [o['number'] for o in out if not o.get('missed') or o['number']]
    return {'hits': 100 * len(hits) / times, 'least': min(hits, default=0), 'mean': sum(hits) / max(len(hits), 1), 'most': max(hits, default=0), 'heals': any(o.get('heals') for o in out),
            'critical': 100 * sum(bool(o.get('critical')) for o in out) / times,
            'laid': {k: 100 * sum(o.get('laid', 0) >> k & 1 for o in out) / times for k in range(39) if any(o.get('laid', 0) >> k & 1 for o in out)}}


class Bench:
    """Addresses of the American cartridge."""
    GAME, SHARED, PARTY, ITEMS, MAGIC, ABILITIES, FLAGS, GIFTS = 0x020D60A0, 0x020D1FD0, 0x020CCCC0, 0x020D12BC, 0x020D9EA4, 0x020D12EC, 0x020CBDAC, 0x020D9E6C
    BUILDERS = 0x020A72BC                                                   # the list of routines that build the program's fixed objects

    def __init__(self, rom, overlay=None):
        self.rom = rom = rom if isinstance(rom, Q.Rom) else Q.Rom(rom)
        c = self.c = arm9.Cpu()
        memory = bytearray(0x3DF000)
        for at, d in rom.program9()[0]:
            if at == 0x02000000: memory[:len(d)] = d
            elif at == 0x01FF8000: c.map(at, d)
            else: c.put(at, d)
        if overlay is not None:
            at, d = rom.overlays[overlay][1], rom.overlay(overlay)
            memory[at - 0x02000000:at - 0x02000000 + len(d)] = d
        c.map(0x02000000, memory)
        c.map(0x027FF000, 0x1000); c.write(0x027FFCE4, 1)                   # what the console knows of its owner: language 1, English
        self.floor = self.heap = 0x02200000
        self.draws, self.files = lambda n: 0, {}
        for at, fn in ((0x0203A6B4, lambda c: self.alloc(c.r[0])), (0x0203A72C, lambda c: self.alloc(c.r[0])), (0x0203A958, lambda c: self.alloc(c.r[0])), (0x0203A974, lambda c: self.alloc(c.r[0])),
                       (0x0203A6F8, lambda c: 0), (0x0203A80C, lambda c: 0), (0x0203A990, lambda c: 0),
                       (0x0203AD80, lambda c: self.draws(c.r[0])), (0x0203AD4C, lambda c: self.draws(c.r[0])),      # two sources of chance: 0 to n - 1
                       (0x020461AC, lambda c: 0), (0x020461B8, lambda c: 0), (0x020461DC, self._find), (0x02046224, self._read),
                       (0x02048128, lambda c: len(self.file(self.text(c.r[1])))), (0x02048060, lambda c: c.put(c.r[1], self.file(self.text(c.r[2]))) or 1)):
            c.hook(at, fn)

    def alloc(self, n):
        a = self.heap
        self.heap += (n + 0x1F) & ~0xF
        if self.heap > 0x023D0000: self.heap, a = self.floor + ((n + 0x1F) & ~0xF), self.floor
        return a

    def text(self, a):
        b = bytearray()
        while self.c.read(a, 1): b.append(self.c.read(a, 1)); a += 1
        return b.decode('latin-1')

    def file(self, name):
        name = name.lstrip('./').lstrip('/')
        for n in (name, name + '.lz'):
            if n in self.rom.ids: return self.rom.get(n)
        raise arm9.Stop('no file %s' % name)

    def _find(self, c):
        """020461DC(file, its measures, name): 0 when it is there."""
        d = self.files[c.r[0]] = self.file(self.text(c.r[2]))
        c.put(c.r[1], struct.pack('<4I', 0, 0, len(d), 0))
        return 0

    def _read(self, c):
        c.put(c.r[1], self.files[c.r[0]])
        return 4

    def start(self):
        """The part of 0205C15C that lays out the game: fixed objects, tables, members."""
        c, at = self.c, self.BUILDERS
        while c.read(at): c.call(c.read(at)); at += 4
        c.call(0x0208187C, self.GAME)
        c.call(0x02082970, self.SHARED)
        c.call(0x020801CC, self.ABILITIES)
        c.call(0x0207E4C0, self.ITEMS)
        c.call(0x02084170, self.MAGIC)
        c.call(0x020831B0, self.GIFTS)
        c.call(0x0206ED6C, self.PARTY)
        c.call(0x0206E894, self.PARTY)
        c.call(0x0206E94C, self.PARTY, 0)
        self.floor = self.heap
        return self

    def new_game(self):
        """0208476C, the choice New Game in the title."""
        self.c.call(0x0208476C, limit=20000000)
        return self

    def live(self, who):
        """Where a member stands in memory."""
        return self.PARTY + 0x28 + 0x178 * who


# ---------------------------------------------------------------- the check

class Fight:
    """Overlay 1 on the bench with battlers of our own: blocks of the program's shape whose virtual methods answer from a Battler."""
    MARKS, LINK = 0x0214DEA0, 0x020DA1B0                                    # marks of the battle (word at ACh); 13h of LINK: a battle against another console

    def __init__(self, rom):
        self.b = b = Bench(rom, 1).start().new_game()
        c = self.c = b.c
        self.of, self.asked = {}, []
        b.draws = self._draw
        table = self.vtable = b.alloc(0x200)
        reply = {0x00: lambda p, who: who.number, 0x08: lambda p, who: who.raging, 0x2C: lambda p, who: p + 0x690, 0x54: lambda p, who: p + 0x680, 0x58: lambda p, who: p + 0x600, 0x5C: lambda p, who: p + 0x610, 0x60: lambda p, who: p + 0x640,
                 0x64: lambda p, who: p + 0x660, 0x74: lambda p, who: self.alive, 0xAC: lambda p, who: who.kinds, 0xD8: lambda p, who: int(SURE in who.abilities), 0xDC: lambda p, who: int(c.r[1] in who.abilities), 0xE0: lambda p, who: who.back}
        for slot in range(0, 0x100, 4):
            at = 0x027E8000 + slot
            c.write(table + slot, at)
            fn = reply.get(slot)
            c.hook(at, (lambda fn: lambda c: fn(c.r[0], self.of[c.r[0]]))(fn) if fn else (lambda slot: lambda c: self._unknown(slot))(slot))
        self.rate = ONE
        for slot, fn in ((0x0C, lambda c: c.r[0]), (0x14, lambda c: 0), (0x84, lambda c: self.where[0] + 0x680), (0x9C, lambda c: self.where[0] + 0x680), (0xA8, lambda c: self.rate)):
            c.write(table + 0x100 + slot, 0x027E8800 + slot); c.hook(0x027E8800 + slot, fn)      # the part of a battler that is a monster or a member of its own
        c.hook(0x02070338, lambda c: 1)                                     # may he act
        c.map(0, 0x40)                                                      # numbers without a row of spells read from address 0; what they read is not used
        c.hook(0x020E6610, lambda c: self.of[c.r[0]].level)
        self.alive, self.targets, self.undead, self.untouched, self.lore = 1, 1, 0, 0, 0
        self.reach, self.beat = 0, ONE
        c.hook(0x0206ACE0, lambda c: self.reach)                            # has a member an ability set; asked here for Reach alone
        c.hook(0x0212F0F0, lambda c: self.beat)
        c.hook(0x0206B298, lambda c: self.lore)                             # does a member's ability 30, Item Lore, stand
        c.hook(0x020E74BC, lambda c: 0)                                     # bits 4 and 5 of a monster's own marks: cannot be hit, cannot be touched by magic
        c.hook(0x020E750C, lambda c: self.untouched)
        c.hook(0x020E559C, lambda c: self.undead)                           # a monster of the undead
        c.hook(0x020E558C, lambda c: self.targets)
        self.where = [b.alloc(0x700) for _ in range(2)]
        self.floor = b.heap

    def _unknown(self, slot):
        raise arm9.Stop('virtual method %Xh' % slot)

    def _draw(self, n):
        v = self.chance.randrange(n)
        self.asked.append((n, v))
        return v

    def lay(self, i, who):
        c, p = self.c, self.where[i]
        c.put(p, bytes(0x700))
        a, d, m = who.attack, who.defence, who.magic
        c.write(p, self.vtable)
        c.put(p + 0x20, struct.pack('<3i', who.hp, who.most, who.most)); c.write(p + 0x3C, who.element, 2)
        c.write(p + 0x100, 1, 1); c.write(p + 0x102, who.index, 2); c.write(p + 0x108, who.side, 1); c.write(p + 0x110, who.charge, 1); c.write(p + 0x2A0, who.blinks, 1); c.write(p + 0x1EC, who.spell, 2)
        c.put(p + 0x680, struct.pack('<Q', who.conditions)); c.write(p + 0x1E8, who.command, 2); c.write(p + 0x114, sum(1 << m for bit, m in ((1, 1), (2, 2), (4, 0), (8, 6)) if who.stance & bit)); c.write(p + 0x2C8, who.twice_intellect, 1)
        c.put(p + 0x600, bytes(who.five))
        c.put(p + 0x610, struct.pack('<ihHiiQHxxQHxxH', a['attack'], a['hit'], a['element'], a['front'], a['back'], a['laid'][0][0], a['laid'][0][1], a['laid'][1][0], a['laid'][1][1], a['hurts']))
        c.put(p + 0x640, struct.pack('<iiHHQH', d['defence'], d['evasion'], d['absorbs'], d['halves'], d['immune'], d['less']))
        c.put(p + 0x660, struct.pack('<Hhh', m['weak'], m['defence'], m['evasion']))
        if i == 0: c.write(Bench.SHARED + 0x30, who.whyt, 2); c.write(self.LINK + 0x53, who.whyt & 0xFF, 1)
        self.of[p] = who
        return p

    def begin(self, seed, *who):
        self.chance, self.asked = random.Random(seed), []
        self.c.write(self.MARKS + 0xAC, 0); self.c.write(self.LINK + 0x13, 0, 1)
        return [self.lay(i, w) for i, w in enumerate(who)]

    def signed(self, *a):
        return arm9.s32(self.c.call(*a))


def anyone(R, side=None):
    """A battler drawn at random, with everything that a rule asks about."""
    some = lambda bits, n: sum({1 << R.randrange(bits) for _ in range(R.randrange(n))})
    seen = [k for k in range(39) if R.random() < 0.06]
    most = R.choice((R.randint(1, 60), R.randint(60, 9999), R.randint(9999, 120000)))
    laid = [(some(39, 3), R.randint(0, 100)) for _ in range(2)]
    return Battler(side=R.randrange(2) if side is None else side, index=R.randrange(3), level=R.randint(1, 99), number=R.choice((1, 2, 0xD3, 176, 226)), five=[R.randint(1, 99) for _ in range(5)],
                   attack=dict(attack=R.randint(0, 255), hit=R.randint(0, 120), element=some(16, 4), front=R.choice((ONE, 0x800, 0xC00)), back=R.choice((ONE, 0x800, 0x555)), laid=laid, hurts=some(16, 4)),
                   defence=dict(defence=R.randint(0, 200), evasion=R.randint(0, 60), absorbs=some(16, 3), halves=some(16, 5), immune=some(39, 8), less=some(16, 3)),
                   magic=dict(weak=some(16, 5), defence=R.randint(0, 150), evasion=R.randint(0, 40)), hp=R.randint(1, most) if R.random() < .7 else max(1, most // 5), most=most, conditions=sum(1 << k for k in seen),
                   kinds=some(16, 4), abilities=frozenset(x for x in (LAST_STAND, ADRENALINE, LIMIT_BREAK, SURE) if R.random() < .25), back=R.randrange(2), command=R.choice((1, 1, 1, AIM, JUMP, LOVE, NEEDLES, PINCERS, KICKS)),
                   element=R.choice((-1, -1, -1, some(15, 3))), twice_intellect=int(R.random() < .1), charge=R.choice((0, 0, 0, 0, 0, 1, 2, 3)),
                   stance=R.choice((0, 0, 0, 1, 2, 4, 8, 3, 5)), blinks=R.randrange(3), raging=int(R.random() < .1), spell=R.choice((-1, -1, TWIN_METEOR)))


def condition_rules(game):
    """(what shuts each condition out, which conditions are bad) from condition_parameter."""
    rows = [struct.unpack('<hhHHIIII', r) for r in game.rows('condition_parameter')]
    return [r[6] | r[7] << 32 for r in rows], [bool(r[2] & 0x200) for r in rows]


def spells(game):
    """Rows of magic_parameter by number, each with the flags of its ability."""
    flags = {r['number']: r['flags'] for r in game.table('ability')}
    return {r['number']: dict(r, ability_flags=flags.get(r['number'], 0)) for r in game.table('magic_parameter') if r['number'] != -1}


def check(rom, cases=300, seed=4, say=print):
    """Every rule against the routine it stands for. Gives the number of lines that failed."""
    f, R, bad = Fight(rom), random.Random(seed), 0
    game = Q.Game(rom)
    shuts, unwanted = condition_rules(game)
    book = spells(game)
    c, at = f.c, f.where

    def same(name, fn, cases=cases):
        nonlocal bad
        wrong = None
        for i in range(cases):
            got, want, asked, used = fn(i)
            if (got, asked) != (want, used): wrong = '%d: program %r %r, rule %r %r' % (i, got, asked, want, used); break
        say('%s  %s: %s' % ('FAIL' if wrong else 'ok  ', name, wrong or '%d cases equal' % cases))
        bad += wrong is not None

    def replay(i, rule):
        chance, used = random.Random(i), []

        def draws(n):
            used.append((n, chance.randrange(n)))
            return used[-1][1]
        return rule(draws), used

    def numbers(i):
        w = anyone(R); p, = f.begin(i, w)
        five = list(c.bytes(c.call(0x020E6284, p), 5))
        q = c.call(0x020E669C, p); got = struct.unpack('<ihHiiQHxxQHxxH', c.bytes(q, 0x2A))
        q = c.call(0x020E68D8, p); shield = struct.unpack('<iiHHQH', c.bytes(q, 0x16))
        q = c.call(0x020E6B54, p); spell = struct.unpack('<Hhh', c.bytes(q, 6))
        a, d, m = attack_of(w), defence_of(w), magic_of(w)
        want = (a['attack'], a['hit'], a['element'], a['front'], a['back'], *a['laid'][0], *a['laid'][1], a['hurts'])
        return (five, got, shield, spell), (five_of(w), want, tuple(d[k] for k in ('defence', 'evasion', 'absorbs', 'halves', 'immune', 'less')), (m['weak'], m['defence'], m['evasion'])), [], []

    def life(i):
        w = anyone(R); p, = f.begin(i, w)
        return struct.unpack('<ii', c.bytes(c.call(0x020E6FBC, p), 8)), hp_of(w), [], []

    def hit(i):
        a, d = anyone(R), anyone(R); p, q = f.begin(i, a, d)
        return f.signed(0x020ECED0, 0, p, q), chance_to_hit(a, d), [], []

    def one_blow(i):
        a, d = anyone(R), anyone(R); a.whyt = R.randint(0, 900) if a.side == 0 else R.randint(0, 255)
        oil, jumping = R.random() < .3, R.random() < .2
        p, q = f.begin(i, a, d)
        c.write(f.MARKS + 0xAC, oil << 15)
        if jumping: c.write(p + 0x114, 1 << 0x15 | c.read(p + 0x114))
        want, used = replay(i, lambda draws: fight(a, d, draws, shuts, oil, jumping))
        got = f.signed(0x020EC8E8, 0, p, q)
        missed, hard = c.read(q + 0x114) >> 8 & 1, bool(c.read(p + 0x114) >> 15 & 1)
        laid, = struct.unpack('<Q', c.bytes(q + 0x160, 8))                  # 160h: what the action will lay; the conditions that lie on him are elsewhere
        return (None if missed else got, hard, laid), want, f.asked, used

    damaging = list(book.values()) + [book[k] for k in (QUAKE, FLARE, SYLPH)] * 5 + [{'number': k, 'element': 0} for k in (GIL, BLADE)] * 3

    def whole_strike(i):
        a, d = anyone(R), anyone(R); oil, jumping, beyond, f.targets = R.random() < .3, R.random() < .1, R.random() < .05, R.randint(1, 6)
        p, q = f.begin(i, a, d)
        c.write(f.MARKS + 0xAC, oil << 15)
        if jumping: c.write(p + 0x114, 1 << 0x15 | c.read(p + 0x114))
        if beyond: c.write(q + 0x114, 1 << 0x1E | c.read(q + 0x114))
        want, used = replay(i, lambda draws: strike(a, d, draws, shuts, oil, jumping, f.targets, beyond))
        c.call(0x021246F4, 0, p, q)
        number, heals = struct.unpack('<iB', c.bytes(q + 0xF0, 5))
        marks, = struct.unpack('<Q', c.bytes(q + 0x114, 8))
        got = {'number': number, 'heals': bool(heals), 'missed': bool(marks >> 8 & 1), 'critical': bool(marks >> 0x1F & 1), 'laid': struct.unpack('<Q', c.bytes(q + 0x160, 8))[0]}
        return got, want, f.asked, used

    def whole_cast(i):
        a, d = anyone(R), anyone(R); s = R.choice(harmful); f.targets, times, oil = R.randint(1, 6), R.choice((1, 1, 2)), R.random() < .3
        a.command, f.lore = R.choice((5, 5, ITEMS)), int(R.random() < .5)
        f.undead, f.alive, f.untouched, beyond = int(d.side and R.random() < .3), int(R.random() < .8), int(R.random() < .05), R.random() < .05
        p, q = f.begin(i, a, d)
        c.write(f.MARKS + 0xAC, oil << 15)
        if beyond: c.write(q + 0x114, 1 << 0x1E | c.read(q + 0x114))
        want, used = replay(i, lambda draws: cast(a, d, s, draws, shuts, unwanted, f.targets, times, oil, f.undead, f.alive, f.untouched or beyond, f.lore))
        c.call(0x020E21F4, 0, p, q, c.call(0x020802E8, Bench.ABILITIES, s['number']), times)
        number, heals, mp = struct.unpack('<iBB', c.bytes(q + 0xF0, 6))
        marks, = struct.unpack('<Q', c.bytes(q + 0x114, 8))
        got = {'number': number, 'heals': bool(heals), 'mp': bool(mp), 'missed': bool(marks >> 8 & 1), 'nothing': bool(marks >> 0xD & 1), 'laid': struct.unpack('<Q', c.bytes(q + 0x160, 8))[0]}
        f.undead = f.untouched = 0; f.alive = 1
        return got, want, f.asked, used

    def whole_mend(i):
        a, d = anyone(R), anyone(R); s = R.choice(mending_spells); f.targets, times, f.undead = R.randint(1, 6), R.choice((1, 1, 2)), int(R.random() < .3)
        p, q = f.begin(i, a, d)
        want, used = replay(i, lambda draws: mend(a, d, s, draws, f.targets, times, f.undead))
        c.call(0x020E26D0, 0, p, q, c.call(0x020802E8, Bench.ABILITIES, s['number']), times)
        number, heals = struct.unpack('<iB', c.bytes(q + 0xF0, 5))
        f.undead = 0
        return {'number': number, 'heals': bool(heals), 'missed': bool(c.read(q + 0x114) >> 8 & 1), 'cured': struct.unpack('<Q', c.bytes(q + 0x160, 8))[0]}, want, f.asked, used

    given = {r['number']: (r['hp'], r['mp']) for r in game.table('thing_mends')}
    own = [r for r in game.table('items') if not r['casts']]

    def a_thing(i):
        a, d = anyone(R), anyone(R); r = R.choice(own + [r for r in own if r['number'] in FANGS + (BOMB_CORE, PHOENIX_DOWN)] * 4)
        oil, lore, f.undead, f.untouched, beyond = R.random() < .3, R.random() < .3, int(R.random() < .3), int(R.random() < .05), R.random() < .05
        if R.random() < .4: d.conditions |= r['cures']
        p, q = f.begin(i, a, d)
        c.write(f.MARKS + 0xAC, oil << 15)
        if beyond: c.write(q + 0x114, 1 << 0x1E | c.read(q + 0x114))
        want = used(a, d, r, given.get(r['gives'], (0, 0)), oil, f.undead, f.untouched or beyond, lore)
        c.call(0x020E2924, 0, p, q, r['number'], int(lore))
        number, heals, mp = struct.unpack('<iBB', c.bytes(q + 0xF0, 6))
        got = {'number': number, 'heals': bool(heals), 'mp': bool(mp), 'more_mp': f.signed(0x020E41D0, q, 1) and c.read(c.call(0x020E41D0, q, 1)), 'missed': bool(c.read(q + 0x114) >> 8 & 1),
               'cured': struct.unpack('<Q', c.bytes(q + 0x160, 8))[0], 'spent': c.read(p + 0x1E4)}
        f.undead = f.untouched = 0
        return got, want, f.asked, []

    stuff = things(game)
    by_slot = {k: [n for n, r in stuff.items() if n in (6000, 8000) or r['slot'] & k] + [0] for k in (1, 2, 4, 8, 16)}

    def member_numbers(i):
        who, level, five = R.randrange(14), R.randint(1, 99), [R.randint(1, 99) for _ in range(5)]
        worn = [R.choice(by_slot[k]) for k in (1, 2, 4, 8, 16)]
        if R.random() < .3: worn[0], worn[1] = R.choice([n for n, r in stuff.items() if r['kind'] == BOW]), R.choice([n for n, r in stuff.items() if r['kind'] == ARROWS])
        if R.random() < .3: worn = [w if R.random() < .5 else k for w, k in zip(worn, ONION)]
        f.reach = R.random() < .1
        p = f.b.live(who)
        c.write(p + 0x9C, who)
        record = c.call(0x0206B408, p)
        c.write(record, level, 1); c.put(record + 0x1B6, bytes(five))
        gear = c.read(p + 0xAC)
        for k, w in enumerate(worn): c.write(gear + 2 * k, w, 2)
        for at in (0x0206D1A8, 0x0206CD78, 0x0206CE4C, 0x0206CEC8): c.call(at, p)
        a, d, m = struct.unpack('<ihHiiQHxxQHxxH', c.bytes(p + 0xD8, 0x2A)), struct.unpack('<iiHHQH', c.bytes(p + 0x104, 0x16)), struct.unpack('<Hhh', c.bytes(p + 0x11C, 6))
        w = member(stuff, who, level, five, worn, (REACH,) if f.reach else ())
        x, y, z = w['attack'], w['defence'], w['magic']
        f.reach = 0
        return (list(c.bytes(p + 0xA0, 5)), a, d, m), (w['five'], (x['attack'], x['hit'], x['element'], x['front'], x['back'], *x['laid'][0], *x['laid'][1], x['hurts']),
                                                      tuple(y[k] for k in ('defence', 'evasion', 'absorbs', 'halves', 'immune', 'less')), (z['weak'], z['defence'], z['evasion'])), worn, worn

    def gauge(i):
        w = anyone(R); p, = f.begin(i, w)
        f.beat = R.choice((2048, 4096, 5000, 8192))
        return f.signed(0x020E3884, p), gauge_step(w, f.beat), [], []

    def monster_gauge(i):
        w = anyone(R, 1); p, = f.begin(i, w)
        q, rate = f.where[1], R.randint(300, 6000)
        f.beat, start = R.choice((2048, 4096, 5000, 8192)), R.randrange(FULL)
        f.rate = rate
        c.write(q, f.vtable + 0x100); c.write(f.vtable + 0x100 - 0xC, p - q)
        c.write(p + 4, start); c.write(p + 0xC, 0)
        full = c.call(0x020EF43C, q)
        after = min(start + monster_step(w, rate, f.beat), FULL)
        return (c.read(p + 4), full), (after, int(after == FULL)), [], []

    def at_start(i):
        side, start = R.randrange(2), R.randrange(3)
        w = anyone(R, side); p, = f.begin(i, w)
        q = f.where[1]
        c.write(q, f.vtable + 0x100); c.write(f.vtable + 0x100 - 0xC, p - q)
        want, used = replay(i, lambda draws: gauge_at_start(side, start, draws))
        c.call(0x020F0978 if side else 0x020F9791, q, start)
        return c.read(p + 4), want, f.asked, used

    monsters, raw = game.table('monster_parameter'), game.rows('monster_parameter')
    rows_at = [f.b.alloc(0x98) for _ in range(6)]
    beaten_at = f.b.alloc(0x3C0); fight_at = f.b.alloc(0x1C00)

    def what_is_left(i):
        f.begin(i, anyone(R))
        some = [(R.randrange(len(monsters)), R.randint(1, 4)) for _ in range(R.randint(1, 6))]
        hunter = R.randrange(2)
        for k, (m, n) in enumerate(some):
            c.put(rows_at[k], raw[m]); c.write(beaten_at + 0x384 + 8 * k, rows_at[k]); c.write(beaten_at + 0x388 + 8 * k, n, 1)
        c.write(beaten_at + 0x3B4, len(some))
        want, used = replay(i, lambda draws: spoils([(monsters[m], n) for m, n in some], draws, hunter))
        c.call(0x020F21E4, beaten_at, hunter)
        thing = c.read(beaten_at + 0x378, 2)
        return (c.read(beaten_at + 0x380), c.read(beaten_at + 0x37C), thing - 0x10000 if thing & 0x8000 else thing), want, f.asked, used

    def stolen(i):
        w = anyone(R); m = R.randrange(len(monsters)); had = R.random() < .1
        p, q = f.begin(i, w, anyone(R, 1))
        me, it = f.b.alloc(0x40), f.b.alloc(0x40)
        for own, who, at in ((me, p, 0x140), (it, q, 0x160)): c.write(own, f.vtable + at); c.write(f.vtable + at - 0xC, who - own)
        c.put(rows_at[0], raw[m]); c.write(it + 0x34, rows_at[0])
        if had: c.write(q + 0x114, 1 << 0x11 | c.read(q + 0x114))
        want, used = replay(i, lambda draws: steals(w, monsters[m], draws, had))
        return f.signed(0x020EDAAC, 0, me, it), want, f.asked, used

    can_throw = [n for n, r in stuff.items() if not r['armour']]

    def throws(i):
        w = anyone(R, 0); p, = f.begin(i, w); thing = R.choice(can_throw + [6020] * 9)
        me = f.b.alloc(0x40)
        c.write(me, f.vtable + 0x100); c.write(f.vtable + 0x100 - 0xC, p - me)
        c.write(p + 0x1EA, thing, 2)
        c.write(c.call(0x0206B408, f.b.live(0)), w.level, 1); c.write(f.b.live(0) + 0x9C, 0)
        want, used = replay(i, lambda draws: thrown(stuff[thing], w.level, draws))
        return c.call(0x020EDD14, 0, me), want, f.asked, used

    def what_each_gains(i):
        whole, able, lust = R.choice((R.randrange(1000), R.randrange(2000000))), R.randint(1, 5), R.randrange(2)
        c.write(fight_at + 0x1818 + 0x380, whole)
        c.hook(0x020FAB38, lambda c: able); c.hook(0x020FA6E0, lambda c: lust)
        return c.call(0x020EAC0C, fight_at), shared(whole, able, lust), [], []

    kinds = {struct.unpack_from('<h', r)[0]: r[0x14] for r in game.rows('magic_parameter')}
    harmful, mending_spells = ([r for k, r in book.items() if kinds[k] == n] for n in (0, 1))

    def magic(i):
        a, d = anyone(R), anyone(R); s = R.choice(damaging)
        n, times, oil = R.randint(1, 6), R.choice((1, 1, 2)), R.random() < .3
        p, q = f.begin(i, a, d)
        c.write(f.MARKS + 0xAC, oil << 15)
        want, used = replay(i, lambda draws: spell_damage(a, d, s, draws, n, times, oil))
        return f.signed(0x020ED0C8, 0, s['number'], p, q, n, times), want, f.asked, used

    def mending(i):
        a, d = anyone(R), anyone(R); s = book[R.choice((4001, 4002, 4003, 4004, 4004, 4005))]
        n, times = R.randint(1, 6), R.choice((1, 1, 2))
        p, q = f.begin(i, a, d)
        want, used = replay(i, lambda draws: spell_healing(a, d, s, draws, n, times))
        return f.signed(0x020ED3A4, 0, s['number'], p, q, n, times), want, f.asked, used

    def in_the_menu(i, spell):
        f.begin(i, anyone(R)); f.reach = 0
        hooks = {k: c.hooks.pop(k) for k in (0x0206ACE0, 0x0206B298) if k in c.hooks}
        party = Party(); own = [f.b.live(R_who) for R_who in range(5)]
        for k, p in enumerate(own):
            c.write(p, 1, 1); c.write(p + 0x9C, k); c.write(Bench.PARTY + 0x14 + 4 * k, p)
            record = c.call(0x0206B408, p)
            c.write(record, R.randint(1, 60), 1); c.write(record + 0xA, R.choice((R.randint(1, 9999), 9950, 9999)), 2); c.write(record + 0x1BC, R.choice((R.randint(0, 999), 995, 999)), 2)
            c.put(record + 0x1B6, bytes(R.randint(1, 99) for _ in range(5)))
            c.put(c.call(0x0206B3D4, p), bytes(8))
            c.call(0x0206D3DC, p)
            hp, mp = c.call(0x0206B350, p), c.call(0x0206B37C, p)
            seen = sum(1 << x for x in range(39) if R.random() < .15) & ~(1 << TOAD | 1 << MINI if spell else 0)
            c.write(hp, 0 if seen >> KO & 1 else R.randint(1, max(c.read(hp + 4), 1)) if R.random() < .8 else c.read(hp + 4)); c.write(mp, R.randint(0, max(c.read(mp + 4), 0)))
            c.put(c.call(0x0206B3D4, p), struct.pack('<Q', seen))

        def state():
            for p in own:
                hp, mp, record = c.call(0x0206B350, p), c.call(0x0206B37C, p), c.call(0x0206B408, p)
                yield dict(hp=c.read(hp), most=c.read(hp + 4), mp=c.read(mp), most_mp=c.read(mp + 4), conditions=struct.unpack('<Q', c.bytes(c.call(0x0206B3D4, p), 8))[0],
                           own_hp=c.read(record + 0xA, 2), own_mp=c.read(record + 0x1BC, 2), five=list(c.bytes(c.call(0x0206B440, p), 5)))
        party.extend(state())
        place, caster, everyone = R.randrange(5), R.randrange(5), R.randrange(2)
        if spell:
            s = R.choice([s for s in mending_spells if s['group'] == 0 and s['element'] & 1]); want = spell_in_menu(party, s, caster, place, everyone)
            got = c.call(0x0207F9AC, 0, s['number'], caster, place, everyone)
        else:
            r = R.choice([r for r in own_healing]); want = thing_in_menu(party, r, given.get(r['gives'], (0, 0)), place, everyone)
            got = c.call(0x0207EFC4, 0, r['number'], place, everyone)
        after = [dict(m) for m in state()]
        for m, w in zip(after, party):
            if not spell and r['number'] in MORE: m['most'], m['most_mp'] = w['most'], w['most_mp']         # what the menu makes of the new most is a member's numbers
            m['five'] = w['five']                                           # toad and mini change them
        c.hooks.update(hooks)
        return (bool(got), after), (bool(want), list(party)), [], []

    own_healing = [r for r in own if r['element'] & 1]
    layers = [k for k, r in book.items() if r['condition'] or r['condition_high']] + [TSUNAMI] * 3

    def lays(i):
        a, d = anyone(R), anyone(R); s = book[R.choice(layers)]; n = R.randint(1, 6)
        p, q = f.begin(i, a, d)
        want, used = replay(i, lambda draws: laid_by_spell(a, d, s, draws, shuts, unwanted, n))
        c.call(0x020ED714, 0, c.call(0x020802E8, Bench.ABILITIES, s['number']), p, q, n)
        return struct.unpack('<Q', c.bytes(q + 0x160, 8))[0], want, f.asked, used

    same('a member\'s numbers with what he wears', member_numbers)
    same('what a gauge gains', gauge)
    same("what a monster's gauge gains", monster_gauge)
    same('gauges when a battle starts', at_start)
    same('numbers of a battler with what lies on him', numbers)
    same('HP and most HP', life)
    same('chance to hit', hit)
    same('a whole blow', one_blow)
    same('Attack and all that strikes, whole', whole_strike)
    same('damage of a spell', magic)
    same('healing', mending)
    same('conditions of a spell', lays)
    same('a spell that harms, whole', whole_cast)
    same('a spell that heals, whole', whole_mend)
    same('a thing used on a target', a_thing)
    same('a thing used in the menu', lambda i: in_the_menu(i, False), min(cases, 40))          # half a second each: the program computes five members
    same('a spell that heals, cast in the menu', lambda i: in_the_menu(i, True), min(cases, 40))
    same('Steal', stolen)
    same('Throw', throws)
    same('experience, gil and the thing left', what_is_left)
    same("each member's part of the experience", what_each_gains)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom'); ap.add_argument('--check', action='store_true'); ap.add_argument('--cases', type=int, default=300)
    ap.add_argument('--member', nargs='+', type=int, metavar='N', help='WHO LEVEL [RIGHT LEFT HEAD BODY ARMS]')
    ap.add_argument('--blow', type=int, metavar='MONSTER', help='with --member: 1,000 blows of the member at the monster and of the monster at him')
    ap.add_argument('--spell', type=int, metavar='NUMBER', help='with --member and --blow: the spell instead of the weapon')
    a = ap.parse_args()
    if a.check: sys.exit(1 if check(a.rom, a.cases) else 0)
    if not a.member: return print(__doc__)
    game = Q.Game(a.rom)
    who, level = a.member[:2]
    m = member_at(game, who, level, (a.member[2:] + [0] * 5)[:5])
    print('%s, level %d: HP %d, %s' % (game.schema['characters'][who], level, m.most, ', '.join('%s %d' % (k, v) for k, v in zip(FIVE, m.five))))
    print('attack %(attack)d, hit %(hit)d;' % m.attack, 'elements', ', '.join(game.elements(m.attack['element'])) or 'none', '; defence %(defence)d, evasion %(evasion)d;' % m.defence, 'magic defence %(defence)d, evasion %(evasion)d' % m.magic)
    if a.blow is None: return
    e = monster_at(game, a.blow)
    shuts, unwanted = condition_rules(game)
    tell = lambda t, r: print('%s: hits %.0f in 100, %d to %d, mean %.0f, critical %.0f in 100%s%s' % (t, r['hits'], r['least'], r['most'], r['mean'], r['critical'], ', heals' if r['heals'] else '',
                                                                                                       ''.join('; %s %.0f in 100' % (', '.join(game.conditions(1 << k & 0xFFFFFFFF, 1 << k >> 32)), v) for k, v in r['laid'].items())))
    name = game.monster_names()[a.blow]
    if a.spell is not None:
        s = spells(game)[a.spell]
        fn = (lambda draws: mend(m, m, s, draws)) if s['way'] == 1 else (lambda draws: cast(m, e, s, draws, shuts, unwanted))
        return tell('%s at %s' % (game.names()[a.spell], name if s['way'] != 1 else 'himself'), tried(fn))
    tell('He strikes ' + name, tried(lambda draws: strike(m, e, draws, shuts)))
    tell(name + ' strikes him', tried(lambda draws: strike(e, m, draws, shuts)))


if __name__ == '__main__':
    main()
