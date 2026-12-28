#!/usr/bin/env python3
"""Final Fantasy III for Nintendo DS (USA): rules written as plain Python, and a bench that runs the owner's program beside them.

  python3 tools/ff3_nds_rules.py GAME.nds --check [--cases N]   each rule against the program's own routine, N cases made by chance (default 500)
  python3 tools/ff3_nds_rules.py GAME.nds --member JOB LEVEL [RIGHT LEFT HEAD BODY ARMS]   a member's numbers (things by number, 0 for none)
  python3 tools/ff3_nds_rules.py GAME.nds --blow JOB LEVEL MONSTER [RIGHT LEFT HEAD BODY ARMS]   a blow tried 1,000 times

Rules so far (each is one routine of the program; places in docs/games/ff3-nds-rules.md):
  member_numbers   02016BA0             what job, level and equipment make of a member: five values, magic uses, both hands, defence
  gain_experience  0201763C             experience, the levels it brings, and what a level adds to the HP
  lay_state        overlay 0, 020FA4B8  the eleven states and how long three of them last
  Strike           overlay 0, 020DD510  an attack on every target of the list: what the marks of both sides make of the damage, draining weapons
  steal            overlay 0, 020FA168  what Steal takes
  run_away         overlay 0, 020FA2C4 and 020FA1F4  Run Away and a Thief's Flee
  Fight            every routine of command of a member whole (21 names in check_commands); what numbers do to HP (020DD3A4),
                   dividing monsters (020DDD10)
  magic_damage     overlay 0, 020FB4DC; magic_mending 020FB3AC; Magic: every class of spell on one target (020E3A54), a spell on all
                   its targets with what lasts and what Reflect sends back (020E3AF0), a thing used (020E2F24); lasting 020F0C34
  monster_choice   overlay 0, 020D3A70: what a monster does with an action; Fight.monster_act 020E5774: its blow (with Cover and
                   Retaliate), its special attack, its spell
  turn_order       overlay 0, 020D3268: who acts when in a turn
  turn_start       overlay 0, 020D3D54 with 020F184C, 020F1AA4, 020F09B4: what a turn's start does to each battler
  souleater_cost   overlay 0, 020E25AC  what Souleater takes from its user
  blow             overlay 0, 020FD608  one attack with what is in the hands (bare hands, weapons, bow and arrows, harp) or of a monster:
                                        tries, hits, the state a hit may lay, critical hit, damage

The bench (class Bench) lays the cartridge's program and overlay 0 into memory, lets the program's own loaders read the
three archives of tables, and calls a routine with battlers we build. The program's draws of chance (02034350) are answered
from a list that the rule uses too, so both must ask for the same draws in the same order. Read-only on its input.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds
import nds
try:
    import arm9                                           # only the bench needs it; the rules alone run without
except ImportError:
    arm9 = None

MEMBER = 0x2EC                # bytes of a member in the program's memory
JOBS = ['Freelancer', 'Onion Knight', 'Warrior', 'Monk', 'White Mage', 'Black Mage', 'Red Mage', 'Ranger', 'Knight', 'Thief', 'Scholar', 'Geomancer',
        'Dragoon', 'Viking', 'Dark Knight', 'Evoker', 'Bard', 'Black Belt', 'Devout', 'Magus', 'Summoner', 'Sage', 'Ninja']
#: places in a member: level F, experience 10, HP 18 and 1C, magic uses 20 (now, most; eight levels), the five values by job and level 38,
#: the same with equipment 3D, row 42 (1 back), states 43, right hand 4C, left hand 5C, defence 6C, weak elements and magic defence 80,
#: equipment 84 (right 86, left 8A, head 8E, body 92, arms 96; each a number and a byte that says it is there), job FC,
#: job levels 104 + 20 x job, skill of a hand 2DC + 3 x hand (level, ?, uses), battles of job change left 2E8


def clamp(v, lo, hi):
    return lo if v < lo else hi if v > hi else v


def tdiv(a, b):
    """Division that rounds towards zero, as the program's does."""
    q = abs(a) // abs(b)
    return q if (a < 0) == (b < 0) else -q


def f32(x):
    return struct.unpack('<f', struct.pack('<f', x))[0]


class Tables:
    """The tables the rules need, straight from the cartridge."""

    def __init__(self, game):
        g = self.game = game
        rows = lambda name: {struct.unpack_from('<h', r, 2)[0]: r for r in g.rows(name)}
        self.things = [rows(n) for n in ('items', 'weapons', 'armour', 'magic', 'key_items')]
        self.weapons, self.armour = self.things[1], self.things[2]
        self.job = g.rows('player_job_status_table')
        self.growth = g.raw('player_statusup_table')
        self.mp = [g.raw('mp%02d' % i) for i in range(1, 8)]
        self.exp = [x[0] for x in struct.iter_unpack('<I', g.raw('exp'))]
        self.monsters = {struct.unpack_from('<h', r, 8)[0]: r for r in g.rows('monster_parameter')}
        self.drops = {x[0]: list(x[1:]) for x in (struct.unpack('<9h', r) for r in g.rows('drop_item_table'))}
        self.specials = {struct.unpack_from('<h', r, 0)[0]: r for r in g.rows('monster_special_attack')}   # number, kind, six numbers
        self.effects = {struct.unpack_from('<h', r, 0)[0]: r for r in g.rows('monster_effects_info')}

    def kind(self, number):
        """0 thing, 1 weapon, 2 armour, 3 magic, 4 key item, -1 nothing (02017BD8)."""
        if number < 0: return -1
        for k, t in enumerate(self.things):
            if number in t: return k
        return -1

    def row(self, number):
        k = self.kind(number)
        return self.things[k][number] if k >= 0 else None


def member_numbers(T, m):
    """02016BA0: a member's bytes after the program has worked out its numbers. HIGH: equal to the routine on the bench."""
    m = bytearray(m)
    level, job = m[0xF], struct.unpack_from('<i', m, 0xFC)[0]
    for k in range(5):                                         # each value follows one of eight curves, chosen by the job
        m[0x38 + k] = T.growth[T.job[job][k] * 99 + level - 1]
    m[0x3D:0x42] = m[0x38:0x3D]
    uses = T.job[job][5]                                       # which table of magic uses, 0 for none
    for k in range(8):
        most = clamp(T.mp[uses - 1][(level - 1) * 8 + k], 0, 99) if uses else 0
        m[0x21 + 2 * k] = most
        m[0x20 + 2 * k] = min(m[0x20 + 2 * k], most) if uses else 0
    m[0x4C:0x6C] = bytes(32)
    right, left = struct.unpack_from('<h', m, 0x86)[0], struct.unpack_from('<h', m, 0x8A)[0]
    empty = lambda x: x == -99 or x < 1
    for hand, number in ((0, right), (1, left)):
        o = 0x4C + 16 * hand
        if empty(right) and empty(left):                       # bare hands: strength, and for Monk and Black Belt the job level on top
            a = clamp(m[0x3D], 0, 9999)
            if job in (3, 17): a = min(9999, a + m[0x104 + job * 0x14])
            struct.pack_into('<I', m, o, a)
            continue
        w = T.weapons[number] if not empty(number) and T.kind(number) == 1 else T.weapons[1000]   # a shield or nothing: the row "Unarmed"
        struct.pack_into('<I', m, o, clamp(struct.unpack_from('<h', w, 0x28)[0], 0, 9999))
        m[o + 4:o + 16] = w[0x2A:0x36]
    slots = [struct.unpack_from('<h', m, x)[0] for x in (0x8E, 0x92, 0x96, 0x86, 0x8A)]
    worn = [T.armour[i] for i in slots if i >= 0 and i in T.armour]
    defence = evade = weak = magic_defence = 0
    marks = [0, 0, 0, 0]
    for a in worn:
        defence = min(9999, defence + clamp(struct.unpack_from('<h', a, 0x28)[0], 0, 9999))
        evade += a[0x2E]
        for k, x in enumerate((0x30, 0x32, 0x36, 0x38)): marks[k] |= struct.unpack_from('<H', a, x)[0]
        weak |= struct.unpack_from('<H', a, 0x34)[0]
        magic_defence = (magic_defence + struct.unpack_from('<h', a, 0x2A)[0]) & 0xFFFF
    struct.pack_into('<II4H', m, 0x6C, defence, evade, *marks)
    m[0x7C:0x7E] = bytes(2)
    struct.pack_into('<HH', m, 0x80, weak, magic_defence)
    small = m[0x43] & 0x14                                     # toad or mini: strength and vitality are 1
    for i in slots:
        r = T.row(i)
        if r is None: continue
        for k in range(5):
            if small and k < 2: m[0x3D + k] = 1
            m[0x3D + k] = min(99, m[0x3D + k] + clamp(r[10 + k], 0, 99))
    if struct.unpack_from('<i', m, 0x2E8)[0] >= 1:             # while the new job is not yet settled: nine tenths
        for k in range(5): m[0x3D + k] = clamp(m[0x3D + k] * 90 // 100, 0, 99)
    if small: m[0x3D] = m[0x3E] = 1
    hp, most = struct.unpack_from('<ii', m, 0x18)
    if hp < most * 25 // 100: m[0x43] |= 0x80                  # below a quarter of the HP
    return bytes(m)


def gain_experience(T, m, amount, draw):
    """0201763C: experience won, and every level it brings. Returns (bytes of the member, whether a level was gained).
    HIGH: equal to the routine on the bench. A level adds to the most HP: a draw below half the vitality, plus the level left behind,
    plus the vitality (of that level and job, without equipment); the sum never passes 9,999."""
    m = bytearray(m)
    level = m[0xF]
    if level == 99: return bytes(m), 0
    exp = min(9999999, struct.unpack_from('<i', m, 0x10)[0] + clamp(amount, 0, 9999999))
    struct.pack_into('<i', m, 0x10, exp)
    job, gained = struct.unpack_from('<i', m, 0xFC)[0], 0
    uses = T.job[job][5]
    while level < 100:
        need = T.exp[level] if level < 99 else 0               # behind the 99 totals of the table lie zero bytes: see the page
        if exp < need: break
        for k in range(5): m[0x38 + k] = T.growth[T.job[job][k] * 99 + level - 1]
        for k in range(8):
            most = clamp(T.mp[uses - 1][(level - 1) * 8 + k], 0, 99) if uses else 0
            m[0x21 + 2 * k] = most
            m[0x20 + 2 * k] = min(m[0x20 + 2 * k], most) if uses else 0
        vitality = m[0x39]
        most = clamp(draw(vitality >> 1) + level + vitality + struct.unpack_from('<i', m, 0x1C)[0], 0, 999999)
        struct.pack_into('<i', m, 0x1C, min(most, 9999))
        level += 1
        gained = 1
    m[0xF] = clamp(level, 1, 99)
    return bytes(m), gained


class Battler:
    """One who fights, as the rules see it. kind 0 a member (bytes of the member), 1 a monster (its row)."""

    def __init__(self, T, kind, data, marks=0, marks2=0, states=None, guard=None):
        self.T, self.kind, self.marks, self.marks2, self.guard = T, kind, marks, marks2, guard
        self.hits, self.struck, self.slots, self.shown, self.flags = 0, [0, 0], None, None, None
        self.index, self.targets, self.times, self.fresh = 0, [-1] * 12, 0, [0, 0]
        self.changed, self.attack, self.thing, self.action, self.provoker = 0, 0, 0, 0, -1   # byte 5, words 7Ch, 84h, 8, B4h
        self.took, self.stolen, self.split = 0, -1, 0             # a member's word 164h; a monster's words 138h and 148h
        self.lasts, self.order, self.sent_to = [0] * 6, [0] * 7, 0   # words 9Ch (turns left of each mark at 3Ch), C4h (marks in the order laid), BCh
        self.actions = 1                                       # word 10h: actions in a turn
        self.old_target = 0                                    # word 34h: whom a monster aimed at before a member stepped in
        if kind == 0:
            self.m = bytearray(data)
            self.level = self.m[0xF]
            self.job = struct.unpack_from('<i', self.m, 0xFC)[0]
        else:
            self.row, self.row0 = bytearray(data), bytes(data)
            self.level = self.row[10]
            self.st6 = bytearray(6)
            self.st6[0] = states if states is not None else 0
            self.hp = [min(struct.unpack_from('<I', self.row, 0xC)[0], 999999)] * 2

    # the six bytes of states: [0] lasting, [1] of the battle, [2] steps towards stone, [3] turns of sleep, [4] of paralysis, [5] of confusion
    def st(self, i):
        return self.m[0x43 + i] if self.kind == 0 else self.st6[i]

    def set_st(self, i, v):
        if self.kind == 0: self.m[0x43 + i] = v & 0xFF
        else: self.st6[i] = v & 0xFF

    def get_hp(self):
        return list(struct.unpack_from('<ii', self.m, 0x18)) if self.kind == 0 else list(self.hp)

    def set_hp(self, v):
        if self.kind == 0: struct.pack_into('<i', self.m, 0x18, v)
        else: self.hp[0] = v

    def states(self):
        return self.st(0)

    def standing(self):                                        # the second routine of a battler's own table (020CF614, 020D2430)
        return not self.st(0) & 3

    def small(self):
        return self.states() & 0x14

    def values(self):                                          # 020F1794
        v = list(self.m[0x3D:0x42]) if self.kind == 0 else list(self.row[0x10:0x15])
        if self.small(): v = [1, 1] + [clamp(x, 0, 99) for x in v[2:]]
        return v

    def hand(self, i):                                         # 020F16CC: (attack, hit, chance of the state, ?, strong against, elements, state, ?)
        b = self.m[0x4C + 16 * i:0x5C + 16 * i] if self.kind == 0 else self.row[0x1C:0x2C]
        a, hit, chance, u6, strong, element, state, u14 = struct.unpack('<IBBHHHhH', b)
        if self.small(): a = 1
        return a, hit, chance, u6, strong, element, state, u14

    def hand_raw(self, i):
        b = self.m[0x4C + 16 * i:0x5C + 16 * i] if self.kind == 0 else self.row[0x1C:0x2C]
        return struct.unpack('<IBBHHHhH', b)

    def defence(self):                                         # 020F162C: (defence, evade, kinds, kinds it withstands, elements it withstands, states it withstands, ?)
        b = self.m[0x6C:0x7E] if self.kind == 0 else self.row[0x2C:0x3E]
        d = list(struct.unpack('<II5H', b))
        if self.small(): d[0] = 1
        return d

    def anew(self):
        """The first routine of a battler's own table (020CE30C, 020D1360): the numbers worked out anew, from level and
        equipment (a member, 02016BA0) or from the row (a monster). What magic added is gone."""
        if self.kind == 0: self.m = bytearray(member_numbers(self.T, self.m))
        else:
            keep = bytes(self.row)
            self.row = bytearray(self.row0)
            if self.split & 1: self.row[0x40:0x42] = keep[0x40:0x42]   # bit 1 of word 148h: its weak elements were changed and stay so

    def numbers(self):
        """The five values, both hands, the defence values, weak elements and magic defence, as the program holds them."""
        if self.kind == 0: return [bytes(self.m[a:b]) for a, b in ((0x3D, 0x42), (0x4C, 0x5C), (0x5C, 0x6C), (0x6C, 0x7E), (0x80, 0x84))]
        return [bytes(self.row[a:b]) for a, b in ((0x10, 0x15), (0x1C, 0x2C), (0x1C, 0x2C), (0x2C, 0x3E), (0x40, 0x44))]

    def add(self, what, percent):
        """Raise defence ('defence'), the attack of both hands ('attack') or agility by a percentage, as 020F0C34 does:
        through the numbers a toad or a small one fights with, which are a copy, so on them the gain is lost."""
        if self.small(): return
        if what == 'agility':
            o = 0x3F if self.kind == 0 else 0x12
            (self.m if self.kind == 0 else self.row)[o] = clamp((self.values()[2] + tdiv(self.values()[2] * percent, 100)) & 0xFF, 0, 99)
            return
        places = {('defence', 0): [0x6C], ('defence', 1): [0x2C], ('attack', 0): [0x4C, 0x5C], ('attack', 1): [0x1C]}[what, self.kind]
        d = self.m if self.kind == 0 else self.row
        for o in places:
            v = struct.unpack_from('<i', d, o)[0]
            struct.pack_into('<i', d, o, clamp(v + tdiv(s32(v * percent), 100), 0, 9999))

    def magic_defence(self):                                   # the word after the weak elements
        return struct.unpack_from('<h', self.m, 0x82)[0] if self.kind == 0 else struct.unpack_from('<h', self.row, 0x42)[0]

    def weak(self):
        return struct.unpack_from('<H', self.m, 0x80)[0] if self.kind == 0 else struct.unpack_from('<H', self.row, 0x40)[0]

    def job_level(self):                                       # 020F9B10
        if self.kind == 0: return self.m[0x104 + self.job * 0x14]
        return max(self.row[10] >> 1, 1)

    def skill(self, hand):                                     # 020F9B7C
        if self.kind == 0: return self.m[0x2DC + 3 * hand]
        return max(self.row[10] >> 1, 1)

    def weight(self):                                          # 020F9AAC
        if self.kind == 1: return self.row[0x17]
        w = 0
        for o in (0x8E, 0x92, 0x96, 0x86, 0x8A):
            if self.m[o + 2]:
                r = self.T.row(struct.unpack_from('<h', self.m, o)[0])
                if r is not None: w += r[0xF]
        return w

    # what a member holds
    def _weapon(self, o):
        """Kind of weapon in a hand, 20 for none (02019564)."""
        number = struct.unpack_from('<h', self.m, o)[0]
        if not self.m[o + 2] or number < 1 or self.T.kind(number) != 1: return 20
        return self.T.weapons[number][0]

    def armed_hands(self):                                     # 02019038
        return sum(1 for o in (0x86, 0x8A) if self.T.kind(struct.unpack_from('<h', self.m, o)[0]) == 1 and self.m[o + 2])

    def armed_hand(self):                                      # 02018FD8
        if self.T.kind(struct.unpack_from('<h', self.m, 0x86)[0]) == 1:
            return 0 if self.m[0x88] else -1
        if self.T.kind(struct.unpack_from('<h', self.m, 0x8A)[0]) == 1 and self.m[0x8C]: return 1
        return -1

    def thrown(self, hand):                                    # 020193DC: a weapon of kind 14 in this hand
        o = 0x86 + 4 * hand
        if not self.m[o + 2]: return False
        w = self.T.weapons.get(struct.unpack_from('<h', self.m, o)[0])
        return w is not None and w[0] == 14

    def way(self):
        """Which of the four routines a blow takes: 'bow', 'harp', 'bare', 'weapon' (020FD608)."""
        if self.kind == 1: return 'bare'
        kinds = [self._weapon(0x86), self._weapon(0x8A)]
        if 7 in kinds and 8 in kinds: return 'bow'
        if 16 in kinds: return 'harp'
        n = self.armed_hands()
        if n == 0 or (n == 1 and ((7 in kinds) != (8 in kinds))): return 'bare'
        return 'weapon'

    def tries_shown(self, v, hand):                            # 020CFF28
        if self.slots is None: self.slots, self.flags = [0, 0], [0, 0]
        if v == 0: v, f = 1, 1
        elif v < 6: f = 1 if v < 1 else 0
        else: v, f = 6, 0
        self.slots[hand], self.flags[hand] = v, f

    def hits_shown(self, v, hand):                             # 020CFF08
        if self.shown is None: self.shown = [0, 0]
        self.shown[hand] = 6 if v > 5 else v


def mult(a, weak, withstood, summon=False):
    """020F9A78: 2 against a weakness, 0 (which halves) against what is withstood, else 1. *Found:* while a Summon is carried
    out (byte 24h of the battle's settings, set by 020EA838 and cleared after the action by 020E0988) nothing is withstood."""
    if a & weak: return 2
    return 0 if a & withstood and not summon else 1


class Blow:
    """020FD608 and what it calls. `draw(n)` gives 0 to n - 1; `laid` collects the states a hit tries to lay; `most_hits` is the party's record."""

    def __init__(self, draw):
        self.draw, self.laid, self.most_hits = draw, [], 0
        self.apply = False                                     # True: a state that a hit lays is laid at once (lay_state), as in the program

    def guarded(self, t):
        d = tdiv(t.defence()[0] + t.values()[1], 2)
        if t.marks & 0x2000000 and t.guard is not None:        # B8h names another battler; that one's job level takes from the defence
            d -= tdiv(tdiv(d * t.guard.job_level(), 2), 100)
        return d

    def ratio(self, a, t):                                     # 020FBA04: attack over defence, at most 2.5, in 4096ths
        u = n = 0
        for hand in (0, 1):
            v = a.hand(hand)[0]
            if v <= 0: continue
            if a.kind == 0:
                k = a.armed_hands()
                if not (k == 2 or (k == 1 and a.armed_hand() == hand)): continue
            u += v; n += 1
        if n == 2: u = tdiv(u, 2)
        if n == 0 and u == 0: u = a.values()[0]
        d = t.defence()[0]
        if t.marks & 0x408000 and t.kind == 0: d += t.m[0x104 + t.job * 0x14]
        q = tdiv(u << 12, d) if d else u << 12
        return clamp(q, 0, 0x2800)

    def tries(self, a, hand):                                  # 020FCC14
        if a.kind == 0 and a.armed_hands() == 1 and a.armed_hand() != hand:
            a.tries_shown(-1, hand)
            return 0
        n = clamp(tdiv(a.job_level(), 14) + tdiv(a.skill(hand) - 1, 7) + 1 + a.values()[2] // 7 - tdiv(a.weight(), 6), 0, 99)
        if a.kind == 0:
            a.tries_shown(1 if a.thrown(hand) else clamp(n, 0, 16), hand)
            if n > 0: a.m[0x2DE + 3 * hand] = min(99, a.m[0x2DE + 3 * hand] + 3)
        return n

    def chance(self, a, t, hand):                              # 020FCB24
        p = a.values()[2] // 10 + tdiv(a.job_level(), 10) - t.values()[2] // 20 - tdiv(a.weight(), 6) + 80 + (a.hand(hand)[1] >> 1)
        if a.states() & 0x20: p = tdiv(p, 2)
        return clamp(p, 1, 95)

    def rolls(self, n, p):                                     # 020FCAD8
        if n == 1: p = 95
        return sum(1 for _ in range(n) if self.draw(101) < p)

    def lay(self, a, t, hand):                                 # 020FB884
        r = self.draw(101)
        h = a.hand(hand)
        if h[6] == 0 or h[2] < r: return
        self.laid.append(h[6])
        if self.apply:                                         # but the states the target withstands (0Eh of its defence values)
            gradual = a.kind == 0 and struct.unpack_from('<h', a.m, 0x86 + 4 * hand)[0] in GRADUAL
            lay_state(a, t, h[6], t.defence()[5], int(gradual), self.draw)

    def critical(self, a, t):                                  # 020FB9A8
        c = clamp(a.values()[2] - t.values()[2] + 5, 0, 10)
        return self.draw(101) < c

    def bare_base(self, a, t, hand):                           # 020FD3E4
        jl = a.job_level()
        if a.kind == 0 and a.job not in (3, 17): jl = 1
        d = self.guarded(t)
        r = self.ratio(a, t)
        el = 0 if a.kind == 0 else a.hand(hand)[5]
        if a.marks & 0x40000: el |= 0x200
        m = mult(el, t.weak(), t.defence()[4])
        s = jl + a.values()[0]
        if a.marks2 & 4: s = tdiv(s * 150, 100)
        if a.kind == 0:
            v = tdiv(r * (a.level // 9 + a.skill(hand) + s - d), 4096)
        else:
            v = a.skill(hand) + s - d + tdiv(a.level // 9 * r, 4096)
        v = tdiv(v, 2) if m == 0 else v * m
        return max(v, 0)

    def weapon_base(self, a, t, hand):                         # 020FCE14
        if a.kind == 0 and a.armed_hands() == 1 and a.armed_hand() != hand:
            a.tries_shown(-1, hand)
            return 0
        h = a.hand(hand)
        d = self.guarded(t)
        r = self.ratio(a, t)
        td = t.defence()
        kinds = mult(h[4], td[2], td[3])
        el = h[5] | (0x200 if a.marks & 0x40000 else 0)
        m = mult(el, t.weak(), td[4])
        v = tdiv(r * (tdiv(a.job_level(), 11) + tdiv(a.skill(hand), 9) + h[0] + a.values()[0] - d), 4096)
        v = tdiv(v, 2) if m == 0 else v * m
        v = tdiv(v, 2) if kinds == 0 else v * kinds
        if a.kind == 0 and not a.thrown(hand) and a.m[0x42] == 1: v = tdiv(v, 2)
        return max(v, 0)

    def bow_base(self, a, t):                                  # 020FC4E8
        h0, h1 = a.hand(0), a.hand(1)
        d = self.guarded(t)
        r = self.ratio(a, t)
        td = t.defence()
        kinds = mult(h0[4] | h1[4], td[2], td[3])
        m = mult(h0[5] | h1[5], t.weak(), td[4])
        v = tdiv(r * (a.values()[0] + h0[0] + h1[0] - d + tdiv(a.skill(0) + a.skill(1), 2)), 4096)
        v = tdiv(v, 2) if m == 0 else v * m
        v = tdiv(v, 2) if kinds == 0 else v * kinds
        return max(v, 0)

    def harp(self, a, t):                                      # 020FBC08, 020FC00C, 020FBE90: mind against mind and magic defence
        h0, h1 = a.hand(0), a.hand(1)
        magic_defence = struct.unpack_from('<h', t.m, 0x82)[0] if t.kind == 0 else struct.unpack_from('<h', t.row, 0x42)[0]
        base = h0[0] + h1[0] + a.values()[4] - t.values()[4] - magic_defence
        m = mult(h0[5] | h1[5], t.weak(), t.defence()[4])
        base = max(tdiv(base, 2) if m == 0 else base * m, 0)
        jl = a.job_level() if a.job == 16 else 1               # only a Bard's job level counts
        n = clamp(tdiv(a.skill(0) + a.skill(1) - 2, 14) + 1 + a.values()[2] // 6 + tdiv(jl, 22), 0, 99)
        right = a._weapon(0x86) == 16
        a.tries_shown(1 if right else -1, 0)
        a.tries_shown(-1 if right else 1, 1)
        if n > 0:
            for o in (0x2DC, 0x2DF): a.m[o + 2] = min(99, a.m[o + 2] + 3)
        if n == 0: return self.miss(a, t)
        p = clamp(a.values()[4] + 40 - t.values()[4], 1, 95)
        hits = clamp(sum(1 for _ in range(n) if self.draw(101) < p), 0, 99)
        if hits == 0: return self.miss(a, t)
        a.hits = clamp(hits, 0, 32)
        self.most_hits = max(self.most_hits, a.hits)
        a.hits_shown(1 if right else -1, 0)
        a.hits_shown(-1 if right else 1, 1)
        self.lay(a, t, 0); self.lay(a, t, 1)
        a.struck = [1, 0]
        f = f32(f32(self.draw(3) + 5) / f32(10.0))
        v = clamp(int(f32(f32(hits) * f32(f32(base) * f))), 1, 99999)
        return tdiv(v * 150, 100) if hits == 1 else v

    def miss(self, a, t):
        a.hits = 0
        t.marks |= 8
        return 0

    def damage(self, a, hits, base):
        """The sum of the hits: hits x base x 0.5, 0.6 or 0.7 in single-precision floats, cut to a whole number."""
        f = f32(f32(self.draw(3) + 5) / f32(10.0))
        v = int(f32(f32(hits) * f32(f32(base) * f)))
        if a.marks & 0x800: v = tdiv(v * 160, 100)
        return v

    def blow(self, a, t):
        way = a.way()
        if way == 'harp': return self.harp(a, t)
        if way == 'bow':
            base = self.bow_base(a, t)
            n = clamp(tdiv(a.job_level(), 14) + a.values()[2] // 9 + tdiv(a.skill(0) + a.skill(1) - 2, 14) + 1 - tdiv(a.weight(), 6), 0, 99)   # 020FC368
            arrows_right = a._weapon(0x86) == 8
            a.tries_shown(n if arrows_right else -1, 0)
            a.tries_shown(-1 if arrows_right else n, 1)
            if n > 0:
                for o in (0x2DC, 0x2DF): a.m[o + 2] = min(99, a.m[o + 2] + 3)
            if n == 0: return self.miss(a, t)
            p0, p1 = self.chance(a, t, 0), self.chance(a, t, 1)
            hits = self.rolls(n, p0)
            hits = clamp(hits + self.rolls(n, p1), 0, 99)
            if hits == 0: return self.miss(a, t)
            a.hits = clamp(hits, 0, 32)
            self.most_hits = max(self.most_hits, a.hits)
            a.hits_shown(a.hits if arrows_right else -1, 0)
            a.hits_shown(-1 if arrows_right else a.hits, 1)
            a.struck = [1, 0] if arrows_right else [0, 1]
            self.lay(a, t, 0); self.lay(a, t, 1)
            if self.critical(a, t): a.marks |= 0x800
            v = clamp(self.damage(a, hits, base), 1, 99999)
            return tdiv(v * 150, 100) if hits == 1 else v
        base_of = self.bare_base if way == 'bare' else self.weapon_base
        b0, b1 = base_of(a, t, 0), base_of(a, t, 1)
        n0, n1 = self.tries(a, 0), self.tries(a, 1)
        if n0 + n1 == 0: return self.miss(a, t)
        p0, p1 = self.chance(a, t, 0), self.chance(a, t, 1)
        h0 = clamp(self.rolls(n0, p0), 0, 99)
        if h0 > 0 and not a.marks & 0x80000: self.lay(a, t, 0)
        h1 = clamp(self.rolls(n1, p1), 0, 99)
        if h1 > 0 and not a.marks & 0x80000: self.lay(a, t, 1)
        hits = h0 + h1
        if hits == 0: return self.miss(a, t)
        if h0 > 0: a.struck[0] = 1
        if h1 > 0: a.struck[1] = 1
        two = a.kind == 0 and a.armed_hands() == 2
        if way == 'bare':
            if a.kind == 0: a.hits_shown(h0, 0); a.hits_shown(h1, 1)
            a.hits = clamp(hits, 0, 32)
        else:
            a.hits = clamp(hits, 0, 32 if two else 16)
            a.hits_shown(1 if a.thrown(0) else h0, 0); a.hits_shown(1 if a.thrown(1) else h1, 1)
        if a.kind == 0: self.most_hits = max(self.most_hits, a.hits)
        if self.critical(a, t): a.marks |= 0x800
        v = self.damage(a, hits, b0 + b1)
        if way == 'bare' and a.kind == 0 and a.m[0x42] == 1: v = tdiv(v, 2)
        v = clamp(v, 1, 99999)
        if hits == 1: v = tdiv(v * 150, 100)
        if way == 'weapon' and two: v = tdiv(v * 60, 100)
        return v


#: bits of a number of states (a weapon's row 32h, a thing's row 28h) | HIGH for the names: the things that mend or lay each say so
STATES = {0x001: 'paralysis', 0x002: 'sleep', 0x004: 'confusion', 0x008: 'petrification', 0x010: 'toad', 0x020: 'silence', 0x040: 'mini',
          0x080: 'blind', 0x100: 'poison', 0x200: 'KO', 0x400: 'near death'}
#: bits of elements (a weapon's row 30h, a monster's rows 26h, 38h and 40h) | HIGH for 8h and up: Study tells a weak element by
#: these names (020DD0B0, messages 128 to 135 of eureka_battle.msd); 4h by the weapons that have it; 1h is asked of the target only
ELEMENTS = {0x001: 'drain turns round (the undead; the bestiary shows it as light)', 0x004: 'drain', 0x008: 'lightning', 0x010: 'ice', 0x020: 'fire', 0x040: 'water', 0x080: 'earth',
            0x100: 'light', 0x200: 'wind', 0x400: 'dark blade'}
#: byte [0] of a battler's states: 01 KO, 02 stone, 04 toad, 08 silence, 10 mini, 20 blind, 40 poison, 80 near death;
#: byte [1]: 01 paralysis, 02 sleep, 04 confusion, 08 turning to stone


def lay_state(a, t, states, immune=0, gradual=0, draw=None):
    """Overlay 0, 020FA4B8: lay the states of the number `states` on t, but those of `immune`. HIGH: equal on the bench.
    Sleep, paralysis and confusion last intellect of a / mind of t + 2 turns, at most 3 (a mind of 0 leaves the intellect as the quotient)."""
    mind = t.values()[4]
    q = tdiv(a.values()[3], mind) if mind else a.values()[3]
    q = (q & 0xFF) - (0x100 if q & 0x80 else 0)
    turns = clamp(q + 2, 0, 3)
    for bit in range(11):
        b = 1 << bit
        if not states & b or immune & b: continue
        if b == 0x100: t.set_st(0, t.st(0) | 0x40); t.fresh[0] |= 0x40
        if b in (1, 2, 4):
            where, mark = {1: (4, 1), 2: (3, 2), 4: (5, 4)}[b]
            if t.st(where) == 0: t.set_st(where, turns)
            t.set_st(1, t.st(1) | mark); t.fresh[1] |= mark
            t.marks &= ~0x20002
        if b == 8:
            if not gradual:
                t.set_st(0, t.st(0) | 2)
                t.marks &= ~0x20002
            else:                                              # three such hits make stone (020189EC)
                t.set_st(1, t.st(1) | 8)
                t.set_st(2, t.st(2) + 1)
                if t.st(2) == 3:
                    t.set_st(0, t.st(0) | 2); t.set_st(1, t.st(1) & ~8); t.set_st(2, 0)
        if b == 0x10 and not t.st(0) & 0x10: t.fresh[0] |= 4    # toad, not on one who is small already; the state itself is set later
        if b == 0x20: t.set_st(0, t.st(0) | 8); t.fresh[0] |= 8
        if b == 0x40 and not t.st(0) & 4: t.fresh[0] |= 0x10    # mini, not on a toad
        if b == 0x80: t.set_st(0, t.st(0) | 0x20); t.fresh[0] |= 0x20
        if b == 0x400:                                         # near death: 1 to 9 HP are left, fewer for one who had fewer than 90
            hp, most = t.get_hp()
            t.set_st(0, t.st(0) | 0x80)
            t.set_hp(clamp(draw(clamp(tdiv(hp, 10), 1, 9)) + 1, 0, most))
        if b == 0x200: t.set_st(0, t.st(0) | 1); t.set_hp(0)


#: kind of action (word at 8 of a member's battler) -> (command, routine of overlay 0 that 020EC6B8 calls). HIGH: the menu's routine 020D4F38
#: turns the chosen row of player_ability_paramter into the kind. Kinds without a name here are set elsewhere (items, magic, landing).
ACTIONS = {1: ('Attack', 0x020EBDE0), 2: ('Run Away', 0x020EABF8), 3: ('Guard', 0x020EAB84), 5: ('Magic', 0x020EA838), 6: ('Magic', 0x020EA838), 7: (None, 0x020EA0A0),
           8: ('Steal', 0x020E9A38), 9: ('Flee', 0x020E9E70), 10: ('Berserk', 0x020EBDE0), 11: ('Advance', 0x020EBDE0), 12: ('Retaliate', 0x020E9260),
           13: ('Defend', 0x020E8FF0), 14: ('Study', 0x020E8C9C), 15: ('Gauge', 0x020E89B8), 16: ('Jump', 0x020E8798), 17: (None, 0x020E84B0),
           18: ('Souleater', 0x020E7E60), 19: ('Terrain', 0x020E61C0), 20: ('Sing', 0x020E5D38), 21: ('Boost', 0x020E7894), 22: (None, 0x020E68B8),
           23: ('Provoke', 0x020E7210), 24: ('Barrage', 0x020E6B88), 25: (None, 0x020EBDE0), 26: ('Line', 0x020E5A0C)}
#: marks at 38h of a battler -> who sets them
MARKS = {0x1: 'running away (Run Away, Flee)', 0x2: 'Guard', 0x8: 'missed', 0x80: 'the number is mending', 0x800: 'critical hit', 0x8000: 'Retaliate',
         0x20000: 'Defend', 0x40000: 'Jump, coming down (kind 17)', 0x80000: 'Souleater', 0x400000: 'set by 020E5368 before a second attack (open)',
         0x800000: 'Barrage', 0x2000000: 'provoked; B8h names the one who did it', 0x8000000: 'not struck again in this action',
         0x10000000: 'Advance', 0x20000000: 'Flee'}


def steal(thief, t, draw):
    """Overlay 0, 020FA168: what Steal takes from a monster: a thing's number, -1 for nothing, -2 when the monster has no table.
    HIGH: equal on the bench. The monster's drop table is also what can be stolen, but only its first four places: place 0 up to
    job level 30, places 0 and 1 up to 70, 0 to 2 up to 98, all four at 99. One draw of 0 to 100 is tried against the highest place
    first: it succeeds when not above job level / 5 + 30 + 19, 17, 15 or 12 (place 0 to 3). The routine around it (020E9A38) lets a
    monster be robbed once in a battle (word 138h of its battler)."""
    items = thief.T.drops.get(struct.unpack_from('<h', t.row, 0x56)[0])
    if items is None: return -2
    jl = thief.job_level()
    top = 0 if jl <= 30 else 1 if jl < 71 else 2 if jl < 99 else 3
    r = draw(101)
    for place in range(top, -1, -1):
        if r <= tdiv(jl, 5) + (19, 17, 15, 12)[place] + 30: return items[place]
    return -1


def run_away(levels, monster_levels, tries, draw, flee=None):
    """Overlay 0, 020FA2C4 (Run Away) and 020FA1F4 (a Thief's Flee, with flee = (level, job level) of the Thief).
    Returns (whether the party gets away, the count of failures after). HIGH: equal on the bench.
    levels: of the members present; monster_levels: of the monsters that stand. No running at all while the battle forbids it
    (word 8 of the battle's settings at 0209AD5C)."""
    highest = max(monster_levels, default=0)
    if flee is None:
        sure = min(levels + [99]) - highest > 0                # every member above every monster
        step = 30
    else:
        a = (draw(41) + 80) // 100                             # meant as 0.8 to 1.2, but kept whole: 0 or 1
        b = (draw(41) + 80) // 100
        sure = (flee[0] + (flee[1] >> 4)) * a - highest * b > 0
        step = 60
    if sure: return True, tries
    if (draw(101) & 0xFF) < tries * step: return True, tries
    return False, (tries + 1) & 0xFF


def throw_damage(a, number, draw):
    """Overlay 0, 020F9DE4: the damage of a thrown weapon: (attack x 2.5 + 100) x (job level + 100) / 99, times a draw of
    1.00 to 1.80. Nothing of the target counts. HIGH: equal on the bench."""
    w = a.T.weapons.get(number)
    if w is None: return 0
    x = tdiv(struct.unpack_from('<h', w, 0x28)[0] * 25, 10) + 100
    v = tdiv(s32(x * 10 * tdiv((a.job_level() + 100) * 100, 99)), 10)
    return ((tdiv(v, 10) * (draw(81) + 100)) & 0xFFFFFFFF) // 100


def throw_hits(a, draw):
    """Overlay 0, 020F9EC8: a throw hits when a draw of 0 to 100 is below 95 + job level / 20."""
    return draw(101) < tdiv(a.job_level(), 20) + 95


def terrain_pick(row, draw):
    """Overlay 0, 020E5F00: which attack Terrain makes on the ground of this battle: `row` is the row of geography.bbd,
    up to ten pairs of (attack, weight) from place 4. A draw of 0 to 100 goes to the first pair whose running sum of weights
    reaches it; None when no pair does (the battler then keeps the attack it had)."""
    pairs = [p for p in struct.iter_unpack('<hh', row[4:44]) if p[0] > 0]
    r, total = draw(101), 0
    for attack, weight in pairs:
        total += weight
        if r <= total: return attack
    return None


def after_damage(t):
    """Overlay 0, 020E2174: KO at 0 HP (the counts of sleep, paralysis and confusion are cleared), near death at a quarter or less."""
    hp, most = t.get_hp()
    if hp == 0:
        t.set_st(0, t.st(0) | 1)
        for i in (3, 4, 5): t.set_st(i, 0)
        t.changed = 1
    elif hp <= tdiv(most * 25, 100):
        t.set_st(0, t.st(0) | 0x80)


def terrain(a, number, battlers, draw):
    """Overlay 0, 020E22CC: the attack `number` of Terrain (a row of the magic part) on the attacker's targets.
    Returns (number shown by battler, the largest of them). HIGH: equal on the bench.
    Two attacks kill outright (6506 Whirlpool with 31 chances in 101, 6509 Black Hole with 81) unless the target is safe from KO
    (bit 200h of the states in its defence values). The others take (intellect + mind) x (the row's power at 2Ah + 2 x job level)
    x 0.80 to 1.00 from the HP: the whole sum of the two values for 6510 Shadowflare, a third of it for attacks on one monster
    (2 at 16h of the row), a quarter for attacks on all. Elements and the target's defence are not asked."""
    res, record = {}, 0
    row = a.T.things[3].get(number)
    for idx in a.targets:
        if idx < 0 or row is None: continue
        t = battlers[idx]
        if number in (0x196A, 0x196D):
            hit = draw(101) < (31 if number == 0x196A else 81)
            if not hit or t.defence()[5] & 0x200:
                t.marks = (t.marks | 8) & ~0x200
            else:
                t.set_st(0, t.st(0) | 1); t.set_hp(0)
                t.marks = (t.marks | 0x200) & ~8
        else:
            both = a.values()[3] + a.values()[4]
            if number != 0x196E: both = both // 3 if struct.unpack_from('<h', row, 0x16)[0] == 2 else both >> 2
            v = s32(((both * (struct.unpack_from('<h', row, 0x2A)[0] + a.job_level() * 2) * (draw(21) + 80)) & 0xFFFFFFFF) // 100)
            res[idx] = v
            hp, most = t.get_hp()
            taken = clamp(v, 0, most)
            t.set_hp(0 if hp < taken else hp - taken)
        after_damage(t)
        record = clamp(max(record, res.get(idx, 0)), 0, 9999999)
    return res, record


#: a member's weapons that turn to stone in three hits (020FB884 names them by number); a monster's blow does it at once
GRADUAL = {1125: 'Break Blade', 1209: 'Golem Staff', 1311: 'Omnirod', 1517: 'Medusa Arrow'}


def close_range(a):
    """02015E88: whether a member fights at close range: bare hands; or neither a bow in the right hand nor a harp in the left,
    unless the only weapon is in the left hand."""
    def weapon(o):
        return a.m[o + 2] and a.T.kind(struct.unpack_from('<h', a.m, o)[0]) == 1
    def row(o):
        return a.T.weapons.get(struct.unpack_from('<h', a.m, o)[0]) if a.m[o + 2] else None
    n = bool(weapon(0x86)) + bool(weapon(0x8A))
    if n == 0: return True
    right_is_weapon = a.T.kind(struct.unpack_from('<h', a.m, 0x86)[0]) == 1
    if n == 1 and not right_is_weapon and weapon(0x8A): return False
    r, l = row(0x86), row(0x8A)
    if r is not None and r[0] == 7: return False
    return not (l is not None and l[0] == 16)


def u32(x):
    return x & 0xFFFFFFFF


def div0(a, b):
    """0200FA04: the program's division; by 0 it gives back what was to be divided."""
    return tdiv(a, b) if b else a


def magic_chance(a, t, per_level, base, per_value, sure=False):
    """020FA7F0: the chance in 101 that magic takes: base + job level / per_level + (intellect of a - mind of t) / per_value,
    half for a blind caster."""
    p = base + div0(a.job_level(), per_level) + div0(a.values()[3] - t.values()[4], per_value)
    if a.st(0) & 0x20: p = tdiv(p, 2)
    return 100 if sure else p


def all_withstood(states, withstood):
    """020FA7A4: whether the target withstands every state of the number."""
    return not any(states & (1 << k) and not withstood & (1 << k) for k in range(11))


def miss(t):
    t.marks = (t.marks | 8) & ~0x200
    return 0


def magic_damage(a, t, number, count, draw, sure=False, summon=False):
    """Overlay 0, 020FB4DC: the number a spell of the damaging class (byte 2Dh of its row is 0) shows on one target.
    count: how many targets the caster's list holds. HIGH: equal on the bench (check_magic).
      power  = intellect x (power of the row + job level - magic defence of t - mind of t) / 3, not below 0
      full   = a draw of 0 to 100 is not above intellect - mind of t - 30 (halved for a blind caster); *found:* the two are
               compared as numbers without sign, so a caster whose intellect is below the target's mind + 30 always strikes full
      factor = 0.90 to 1.10 when full, 0.50 to 0.60 when not
      spread = 1 for a spell that only ever reaches a whole side (16h of the row: 8 or 200h alone) or one target,
               else 0.80 - 0.10 x targets
      element: twice against a weak element, half against one withstood
    Poison and Break first try their state (chance 30 + job level / 7 + intellect - mind) and show nothing when it fails
    and was not laid before; Break counts a step towards stone. Quake misses a monster that is weak to wind or withstands
    earth. Requiem takes (10 + job level / 11) percent of the HP the target has, 1 to 9999. Escape (4221) shows
    (job level + 50) / 3 x (intellect + mind) / 4 / 4 of the caster."""
    row = a.T.things[3][number]
    if number in (4105, 4110):
        states, withstood = struct.unpack_from('<h', row, 0x30)[0], t.defence()[5]
        r = draw(101)
        if all_withstood(states, withstood): return miss(t)
        if r < magic_chance(a, t, 7, 30, 1, sure):
            if number == 4105: lay_state(a, t, states, withstood, 0, draw)
            else: lay_state(a, t, 8, 0, 1, draw)
        elif not (t.fresh[0] & 0x40 if number == 4105 else t.fresh[1] & 8): return miss(t)
    if number == 4119 and t.kind == 1 and (t.weak() & 0x200 or t.defence()[4] & 0x80): return miss(t)
    jl = a.job_level()
    if number == 6004: return clamp(tdiv(s32(t.get_hp()[0] * (tdiv(jl * 10, 110) + 10)), 100), 1, 9999)
    if number == 4221: return tdiv(tdiv(jl + 50, 3) * ((a.values()[4] + a.values()[3]) >> 2), 4)
    power = struct.unpack_from('<h', row, 0x2A)[0]
    base = max(s32(tdiv(a.values()[3] * (power + jl - t.magic_defence() - t.values()[4]), 3) * 0x1000), 0)
    u = a.values()[3] - (t.values()[4] + 30)
    if a.st(0) & 0x20: u = tdiv(u, 2)
    full = draw(101) <= u32(u)
    factor = (draw(21) + 90) * 0x1000 // 100 if full else (draw(11) + 50) * 0x1000 // 100
    element = mult(struct.unpack_from('<h', row, 0x2E)[0], t.weak(), t.defence()[4], summon)
    reach = struct.unpack_from('<H', row, 0x16)[0]
    if reach & 0x208 and not reach & 0xDF7: spread = 0x1000
    elif count != 1: spread = tdiv((80 - count * 10) * 0x1000, 100)
    else: spread = 0x1000
    v = s32(tdiv(base, 0x1000) * factor)
    v = s32(spread * tdiv(v, 0x1000))
    v = u32(tdiv(v, 0x1000))
    return v >> 1 if element == 0 else u32(v * element)


def take(t, v):
    hp, most = t.get_hp()
    n = clamp(v, 0, most)
    t.set_hp(0 if hp < n else hp - n)


def give(t, v):
    hp, most = t.get_hp()
    n = clamp(v, 0, most)
    t.set_hp(most if most - n < hp else hp + n)


def passive(a, ability):
    """020196A4: whether the member's job has the passive ability (two words at 10h of the job's 20 bytes in the member)."""
    return a.kind == 0 and ability in struct.unpack_from('<2h', a.m, 0x114 + a.job * 0x14)


def magic_mending(a, t, number, count, draw, summon=False):
    """Overlay 0, 020FB3AC: the number a mending spell shows. power of the row x (mind / 2 + job level / 4 + vitality / 8) of the
    caster, less 0 to 9 percent, times the spread (0.90 - 0.10 x targets, as for damage) and the element: mending carries bit 1h,
    so on a target weak to it (the undead) it counts twice and hurts (mark 80h is taken away). Paeon gives (10 + job level / 11)
    percent of the most HP, 1 to 9999."""
    row = a.T.things[3][number]
    jl = a.job_level()
    if number == 6003: return clamp(tdiv(s32(t.get_hp()[1] * (tdiv(jl * 10, 110) + 10)), 100), 1, 9999)
    base = struct.unpack_from('<h', row, 0x2A)[0] * (a.values()[4] // 2 + tdiv(jl, 4) + (a.values()[1] >> 3))
    element = mult(struct.unpack_from('<h', row, 0x2E)[0], t.weak(), t.defence()[4], summon)
    if element == 2: t.marks &= ~0x80
    else: t.marks |= 0x80
    reach = struct.unpack_from('<H', row, 0x16)[0]
    if reach & 0x208 and not reach & 0xDF7: spread = 0x1000
    elif count != 1: spread = tdiv((90 - count * 10) * 0x1000, 100)
    else: spread = 0x1000
    r = draw(10)
    x = u32(tdiv(s32(base * 0x1000), 0x1000) * (100 - r)) // 100
    y = s32(x * element * 0x1000)
    return tdiv(s32(spread * tdiv(y, 0x1000)), 0x1000)


def takes_small(a, t, number, draw, state, sure=False):
    """020E2604 (mini, state 40h) and 020E2700 (toad, 10h): whether the spell turns the target, either way. Not one who has
    fallen; not one who withstands the state, unless to turn back; Esuna (4020) and Maiden's Kiss (5007, toad) only turn
    back; a toad cannot be made small nor a small one a toad. On one's own side it always takes, on the other with the
    chance 30 + job level / 7 + intellect - mind."""
    own, other = (0x10, 4) if state == 0x40 else (4, 0x10)
    if not t.standing(): return False
    if state == 0x10 and number == 5007 and not t.st(0) & own: return False
    if t.defence()[5] & state and not t.st(0) & own: return False
    if number == 4020 and not t.st(0) & own: return False
    if t.st(0) & other: return False
    if a.kind != t.kind: return draw(101) < magic_chance(a, t, 7, 30, 1, sure)
    return True


#: spells of the class of states (020FA884): number -> (base of the chance, what the difference of intellect and mind is divided by,
#: the fresh state (byte, bit) that lets a failed try still count as taken, or None). HIGH: read off the routine on the bench.
STATE_SPELLS = {4011: (25, 1, (1, 4)), 4012: (40, 2, (0, 8)), 4022: (40, 2, None), 4103: (25, 1, (1, 2)), 4106: (30, 1, (0, 0x20)),
                4112: (20, 1, (1, 1)), 4118: (20, 1, None), 4120: (10, 1, (0, 2)), 4123: (10, 1, (0, 1)), 4202: (25, 1, (1, 2)),
                4203: (20, 1, (1, 1)), 4207: (10, 1, (0, 2)), 4218: (10, 1, (0, 1)), 4226: (10, 1, (0, 1)), 6603: (25, 1, (1, 2)),
                6604: (25, 1, (1, 4)), 6605: (10, 1, None), 6607: (10, 1, (0, 2)), 6615: (10, 1, (0, 1)), 6644: (25, 1, (1, 2)),
                6645: (25, 1, (1, 4))}
#: marks at 3Ch of a battler, the place of each one's count of turns in `lasts`, and the spell that lays it (020F0C34; 40h elsewhere)
LASTING = {0x01: (0, 4015, 'Protect'), 0x02: (1, 4018, 'Haste'), 0x04: (2, 4208, 'a summon: attack'), 0x08: (3, 6001, 'Minne'),
           0x10: (4, 6002, 'Minuet'), 0x20: (5, 6005, 'Elegy'), 0x40: (None, 4021, 'Reflect')}


def lasting(t, number, jl):
    """Overlay 0, 020F0C34: what six spells add for some turns, each once while its mark at 3Ch is not set. jl: the caster's
    job level. Protect: defence and magic defence + 30 %, for 10 + jl / 12 turns. Haste: agility + 40 % (at most 99), for
    5 + jl / 24. 4208: the attack of both hands + 50 %, for 10 + jl / 12. Minne: defence + (20 + jl / 10) %, Minuet: attack
    + the same, Elegy: damage taken less (20 + job level of the target / 11) %; the songs for 2 turns.
    *Found:* defence, attack and agility are raised in the numbers a toad or a small one fights with, which are a copy
    made for the moment: on them the gain is lost while the mark and its turns are still set."""
    def lay(mark, turns, note=True):
        t.marks = (t.marks | 0x200) & ~8
        t.marks2 |= mark
        if note: t.order = [mark, t.order[0]] + t.order[1:6]
        t.lasts[LASTING[mark][0]] = turns
    if number == 4015 and not t.marks2 & 1:
        t.add('defence', 30)
        d, o = (t.m, 0x82) if t.kind == 0 else (t.row, 0x42)
        md = struct.unpack_from('<h', d, o)[0]
        struct.pack_into('<h', d, o, s16(md + s16(tdiv(md * 30, 100))))
        lay(1, tdiv(jl, 12) + 10)
    if number == 4018 and not t.marks2 & 2:
        t.add('agility', 40); lay(2, tdiv(jl, 24) + 5)
    if number == 4208 and not t.marks2 & 4:
        t.add('attack', 50); lay(4, tdiv(jl, 12) + 10, note=False)
    if number == 6001 and not t.marks2 & 8:
        t.add('defence', tdiv(jl * 10, 100) + 20); lay(8, 2)
    if number == 6002 and not t.marks2 & 0x10:
        t.add('attack', tdiv(jl * 10, 100) + 20); lay(0x10, 2)
    if number == 6005 and not t.marks2 & 0x20: lay(0x20, 2)


#: marks at 38h that the start of a turn takes away (020F1AA4); the others stay: 40000h (in the air), 80000h, 800000h, 1000000h ...
TURN_CLEARS = 0x72329FEF


def turn_start(b):
    """The start of a turn for one battler, as 020D3D54 does it for each monster and the members' routine (in 020D90EC)
    for each member: the counts of what lasts go down and a count that ends takes its mark at 3Ch (020F184C); most marks
    at 38h are taken away, so Guard, Defend, Retaliate, Advance and being provoked hold for one turn (020F1AA4); the
    numbers are worked out anew and the gains still marked are laid again (020F09B4). *Found:* they are laid again with the
    battler's own job level, not the caster's: after the first turn Minne and Minuet give (20 + own job level / 10) %.
    A monster that stands then gets its count of actions for the turn from 18h of its row and loses its targets."""
    for i in range(6):
        if b.lasts[i] > 0:
            b.lasts[i] -= 1
            if b.lasts[i] == 0: b.marks2 &= ~(1 << i)
    b.changed = 0 if b.standing() else 1
    b.marks &= ~TURN_CLEARS
    b.anew()
    jl = b.job_level()
    if b.marks2 & 1:
        b.add('defence', 30)
        d, o = (b.m, 0x82) if b.kind == 0 else (b.row, 0x42)
        md = struct.unpack_from('<h', d, o)[0]
        struct.pack_into('<h', d, o, s16(md + s16(tdiv(md * 30, 100))))
    if b.marks2 & 2: b.add('agility', 40)
    if b.marks2 & 4: b.add('attack', 50)
    if b.marks2 & 8: b.add('defence', tdiv(jl * 10, 100) + 20)
    if b.marks2 & 0x10: b.add('attack', tdiv(jl * 10, 100) + 20)
    if b.kind == 1:
        b.split &= ~2
        if b.standing():
            b.actions = struct.unpack_from('<h', b.row, 0x18)[0]
            b.targets = [-1] * 12


def free(b):
    """02018B64, 02018C3C: neither fallen nor stone nor toad, nor paralysed, asleep or confused."""
    return not b.st(0) & 7 and not b.st(1) & 7


def able(b):
    """02018C00: can take its turn: neither fallen nor stone, nor paralysed or asleep."""
    return not b.st(0) & 3 and not b.st(1) & 3


def usable(m, number):
    """020D12F0: a monster does not cast Protect, Haste or Reflect on itself a second time."""
    return not m.marks2 & {4015: 1, 4018: 2, 4021: 0x40}.get(number, 0)


def spell_of_list(special, draw):
    """020D39E8: one of the up to six spells of a special attack of kind 1, each as likely as the others (a draw of 0 to 100
    against steps of 100 / count + 1)."""
    spells = []
    for x in struct.unpack_from('<6h', special, 4):
        if x < 0: break
        spells.append(x)
    step, r = div0(100, len(spells)), draw(101)
    for k, x in enumerate(spells):
        if r < (k + 1) * (step + 1): return x
    return struct.unpack_from('<h', special, 4)[0]


def monster_choice(m, draw):
    """Overlay 0, 020D3A70: what a monster does with one action: sets its kind of action (1 a blow, 2 a special attack,
    3 a spell) and the attack. HIGH: equal on the bench. A monster has two special attacks (44h and 4Ch of its row: number,
    percent, share of HP). Each in turn: a draw of 0 to 100 not above the percent, and HP not above that share of the most
    HP, and it is taken. A number of white or black magic is cast as a spell (not while silenced); a row of
    monster_special_attack of kind 1 is a list of spells of which one is cast; any other is the monster's own attack.
    Only one special attack or spell in a turn (bit 2 of word 148h); a toad only strikes."""
    T = m.T
    m.marks &= ~0x800
    slots = [struct.unpack_from('<hhi', m.row0, 0x44 + 8 * k) for k in (0, 1)]
    m.action = 1
    if not any(s[0] for s in slots) or m.split & 2 or m.st(0) & 4: return
    hp, most = m.get_hp()
    for number, percent, share in slots:
        r = draw(101)
        if r > percent or hp > tdiv(s32(most * share), 100): continue
        row, special = T.things[3].get(number), T.specials.get(number)
        if row is not None and not m.st(0) & 8 and row[0] < 2 and usable(m, number):
            m.attack, m.action, m.split = number, 3, m.split | 2
            return
        if special is None: continue
        if struct.unpack_from('<h', special, 2)[0] == 1:
            spell = spell_of_list(special, draw)
            if usable(m, spell):
                m.attack, m.action, m.split = spell, 3, m.split | 2
                return
        elif row is not None and row[0] > 1 and usable(m, number):
            m.attack, m.action, m.split = number, 2, m.split | 2
            return
    m.attack = 0


#: kinds of action that are carried out before all others (020D3268): Guard, Retaliate, Defend, Sing, Provoke
FIRST = (3, 12, 13, 20, 23)


def order_number(b):
    """020FD7B0 (a member) and 020FD760 (a monster): the number a battler's place in the turn is drawn around:
    agility + 2 (a monster: + 1) less the weight of what is worn (a monster: its weight) less the slowness of what was
    chosen (byte 0Fh of the spell at 7Ch and of the thing at 84h), not below 0."""
    slow = 0
    row = b.T.things[3].get(b.attack)
    if row is not None: slow += row[0xF]
    row = b.T.things[0].get(b.thing)
    if row is not None: slow += row[0xF]
    return max(b.values()[2] + (2 if b.kind == 0 else 1) - b.weight() - slow, 0)


def turn_order(battlers, draw):
    """Overlay 0, 020D3268: the order in which the battlers of a turn act, as their numbers (0 to 3 members, 4 to 9 monsters).
    Each one present, fallen or not, gets its order_number plus a draw of 0 up to that number, so between the number and
    twice it; Guard, Retaliate, Defend, Sing and Provoke get 10,000 more and so come first. The highest acts first; of two
    equal ones the member, then the lower place. HIGH: equal on the bench."""
    order = []
    for i in sorted(battlers):
        b = battlers[i]
        base = order_number(b)
        n = base + draw(base + 1)
        if b.kind == 0 and b.action in FIRST: n += 10000
        at = next((k for k, (m, _) in enumerate(order) if n > m), len(order))
        order.insert(at, (n, i))
    return [i for _, i in order]


def s16(v):
    v &= 0xFFFF
    return v - 0x10000 if v & 0x8000 else v


def reaches_fallen(T, attack, thing, b, default):
    """020F1304: whether what an actor holds ready (the spell at 7Ch, the thing at 84h) may be aimed at one who has fallen:
    a spell or thing that takes away stone or KO may; a spell that mends HP may not, unless the one aimed at is undead;
    otherwise the actor's byte E0h decides (`default`)."""
    if thing < 1 and attack < 1: return False
    row = T.things[3].get(attack) if attack > 0 else None
    if row is not None and row[0x2D] & 1:
        elements, states = struct.unpack_from('<HH', row, 0x2E)
        if states & 0x208: return True
        if elements & 1 and not states & 0x200 and b is not None and not b.weak() & 1: return False
    row = T.things[0].get(thing) if thing > 0 else None
    if row is not None and struct.unpack_from('<H', row, 0x26)[0] & 1 and struct.unpack_from('<H', row, 0x28)[0] & 0x208: return True
    return default


class Magic:
    """What a spell does, by the class at 2Dh of its row (020E3A54): 0 damage (020E373C), 1 mending and the taking away of
    states (020E35B0), 2 states (020E34D8), 3 neither (020E34B8); `cast` is 020E3AF0, the spell on every target of the
    caster with what it adds for some turns and with the spell sent back. `res` holds the numbers shown by battler.
    HIGH: equal on the bench (check_magic, check_spells, check_casts)."""

    def __init__(self, draw, sure=False, forbidden=False, back=True):
        self.draw, self.sure, self.res, self.record = draw, sure, {}, 0
        self.forbidden, self.back = forbidden, back            # no running in this battle; spells are sent back (byte 23h of the settings is 0)
        self.summon = False                                    # a Summon is being carried out (byte 24h): nothing is withstood

    def states(self, a, t, number):
        """020E34D8 with 020FA884: a spell of the class of states. One draw of 0 to 100 against the chance
        base + job level / 7 + (intellect - mind) / n (STATE_SPELLS); a try that fails still counts when the state was laid
        on the target earlier in the action. Nothing is tried when the target withstands every state of the row."""
        row = a.T.things[3][number]
        states, withstood = struct.unpack_from('<h', row, 0x30)[0], t.defence()[5]
        r = self.draw(101)
        ok = False
        if number == 4008:                                     # Teleport: the party leaves, unless the battle forbids running
            ok = not self.forbidden
            if ok: t.marks |= 0x4000000
        elif number in (4021, 4206):                           # Reflect and a summon's wall: only on one who has none
            ok = not t.marks2 & 0x40
        elif number == 4114:                                   # Raze: fells whoever is at or below two thirds of the caster's level
            if not all_withstood(states, withstood) and t.level <= tdiv(a.level * 2, 3):
                ok = True
                lay_state(a, t, states, withstood, 0, self.draw)
        elif number == 4115:                                   # Erase: the marks at 3Ch and their turns go, the numbers are worked out anew
            if t.marks2:
                ok, t.marks2, t.lasts = True, 0, [0] * 6
                t.anew()
        elif number == 4123 and t.weak() & 1:                  # Death on the undead mends them instead
            t.marks &= ~0x208
            ok = None
        elif number in STATE_SPELLS:
            base, per, fresh = STATE_SPELLS[number]
            if not all_withstood(states, withstood):
                if r < magic_chance(a, t, 7, base, per, self.sure):
                    ok = True
                    lay_state(a, t, states, withstood, 0, self.draw)
                elif fresh is not None: ok = bool(t.fresh[fresh[0]] & fresh[1])
        if ok is not None: t.marks = (t.marks | 0x200) & ~8 if ok else (t.marks | 8) & ~0x200
        if t.weak() & 1 and number == 4123 and t.standing():
            self.res[t.index] = 9999
            t.marks |= 0x80
            give(t, 9999)

    def other(self, a, t, number):
        if number == 4010: t.marks |= 0x200                    # Libra; what it shows is the menu's

    def on(self, a, t, number):
        """020E3A54: the spell on one target, by its class."""
        (self.damage, self.mend, self.states, self.other)[a.T.things[3][number][0x2D]](a, t, number)

    def thing(self, a, t, number, alchemy):
        """020E2C94: a thing that casts no spell, on one target: the states of its row (28h) leave as by magic (Phoenix Down
        raises with a tenth of the most HP), then the HP at 24h of the row are given; twice with Alchemy. The undead are hurt
        by the same number. 9999 (Elixir) restores a member's HP and uses of magic, and takes 60 % of the most HP from the undead."""
        row = a.T.things[0][number]
        hp, _, states = struct.unpack_from('<hHh', row, 0x24)
        self.cure(a, t, states, number)
        self.revive(t, states, number)
        if hp < 1: return
        t.marks &= ~0x200
        undead = t.weak() & 1
        if hp == 9999 and not undead:
            t.marks |= 0x80
            self.res[t.index] = 9999
            t.set_hp(t.get_hp()[1])
            if t.kind == 0:
                for k in range(8): t.m[0x20 + 2 * k] = t.m[0x30 + k] = t.m[0x21 + 2 * k]
            return
        v = tdiv(t.get_hp()[1] * 60, 100) if hp == 9999 else hp
        if alchemy: v = s32(v << 1)
        self.res[t.index] = v
        if not undead:
            t.marks |= 0x80
            give(t, v)
        else:
            t.marks &= ~0x80
            take(t, v)
            if a.kind == 0: self.record = clamp(max(self.record, v), 0, 9999999)

    def use(self, a, battlers):
        """020E2F24: the thing at 84h of the user on each of its targets. A thing with a spell at 14h of its row casts it
        (as `cast`, with the user's job level); any other is `thing`."""
        row = a.T.things[0][a.thing]
        spell = struct.unpack_from('<h', row, 0x14)[0]
        if spell > 0: return self.cast(a, battlers, spell, of_thing=True, stale=a.attack)
        alchemy = passive(a, 28)
        for idx in list(a.targets):
            t = battlers.get(idx) if idx >= 0 else None
            if t is None or t.marks & 0x8040000: continue
            self.thing(a, t, a.thing, alchemy)
            lasting(t, a.thing, int(alchemy))
            after_damage(t)

    def cast(self, a, battlers, number, of_thing=False, stale=0):
        """020E3AF0: the spell on each target of the caster's list, but one marked 8000000h or a member in the air.
        A target with mark 40h at 3Ch (Reflect) sends a spell whose row has 1 at 33h to one of the other side picked
        at random, also to one who has fallen, unless the spell mends and the one picked is not undead (reaches_fallen).
        *Found:* for a thing's spell that test is made with the spell the user cast before (the word at 7Ch is only set
        to the thing's spell afterwards)."""
        row = a.T.things[3][number]
        jl = a.job_level()
        for idx in list(a.targets):
            t = battlers.get(idx) if idx >= 0 else None
            if t is None or t.marks & 0x8040000: continue
            if not (row[0x33] and t.marks2 & 0x40 and self.back):
                self.on(a, t, number)
                lasting(t, number, jl)
                after_damage(t)
                continue
            side = range(4, 10) if t.kind == 0 else range(0, 4)
            ok = []
            for i in side:
                b = battlers.get(i)
                if b is None: continue
                if not reaches_fallen(a.T, stale if of_thing else number, t.thing, b, True) and not b.standing(): continue
                if b.kind == 0 and b.marks & 0x40000: continue
                ok.append(i)
            if not ok: continue
            n = battlers[ok[self.draw(len(ok))]]
            t.sent_to = n.index
            self.on(a, n, number)
            if (n.fresh[0] or n.fresh[1]) and not of_thing:
                if number in (4105, 4110):
                    if n.marks & 8: n.marks &= ~0x208
                elif not n.marks & 0x200 and n.marks & 8: n.marks = (n.marks | 0x200) & ~8
            lasting(n, number, jl)
            after_damage(n)

    def damage(self, a, t, number):
        row = a.T.things[3][number]
        count = sum(1 for x in a.targets if x >= 0)
        self.res[t.index] = s32(self.res.get(t.index, 0) + magic_damage(a, t, number, count, self.draw, self.sure, self.summon))
        if a.kind == 0 and a.action == 7 and passive(a, 28): self.res[t.index] = s32(self.res[t.index] << 1)   # Alchemy: things twice
        v = self.res[t.index]
        if t.marks & 0x20000: v -= tdiv(s32((tdiv(t.job_level(), 5) + 40) * v), 100)                      # Defend
        if t.marks2 & 0x20: v -= tdiv(s32((tdiv(t.job_level() * 10, 110) + 20) * v), 100)
        self.res[t.index] = v
        if not struct.unpack_from('<H', row, 0x2E)[0] & 4:
            take(t, v)
            if a.kind == 0: self.record = clamp(max(self.record, v), 0, 9999999)
            return
        self.res[a.index] = v                                  # Drain: the caster joins its own targets
        if a.index not in a.targets: a.targets[a.targets.index(next(x for x in a.targets if x < 0))] = a.index
        a.marks |= 0x8000000
        if t.defence()[4] & 0x400:                             # one who withstands the dark blade: it turns round
            if t.index != a.index:
                t.marks |= 0x80
                give(t, v)
            take(a, v)
            return
        if t.index != a.index:
            a.marks |= 0x80
            give(a, v)
        take(t, v)
        if a.kind == 0: self.record = clamp(max(self.record, v), 0, 9999999)

    def cure(self, a, t, states, number):
        """020E29DC: the states of the number leave the target; mini and toad are turned (takes_small) and noted in the fresh states."""
        t.marks |= 0x280
        for bit, where in ((1, 4), (2, 3), (4, 5)):
            if states & bit: t.set_st(1, t.st(1) & ~bit); t.set_st(where, 0)
        if states & 0x20: t.set_st(0, t.st(0) & ~8)
        if states & 0x100: t.set_st(0, t.st(0) & ~0x40)
        if states & 0x80: t.set_st(0, t.st(0) & ~0x20)
        for state, fresh, quiet in ((0x40, 0x10, (4020,)), (0x10, 4, (4020, 5007))):
            if not states & state: continue
            if takes_small(a, t, number, self.draw, state, self.sure): t.fresh[0] |= fresh
            else:
                t.fresh[0] &= ~fresh
                if number not in quiet: miss(t)
        if states & 8: t.set_st(0, t.st(0) & ~2); t.set_st(1, t.st(1) & ~8); t.set_st(2, 0)

    def revive(self, t, states, number):
        """020E2824: a spell with the state KO (Raise, Arise): the undead fall by it; one who has fallen stands up with a tenth of
        the most HP, or with all of them by Arise (4023, shown as 9999); on anyone else nothing happens."""
        if not states & 0x200: return
        t.marks &= ~0x200
        if t.weak() & 1:
            t.marks = (t.marks & ~0x80) | 0x200
            self.res[t.index] = 0
            t.set_hp(0)
        elif not t.st(0) & 1:
            t.marks |= 0x200
        else:
            t.marks |= 0x80
            t.set_st(0, t.st(0) & ~1)
            most = t.get_hp()[1]
            self.res[t.index] = 9999 if number == 4023 else tdiv(most * 10, 100)
            t.set_hp(most if number == 4023 else clamp(self.res[t.index], 0, most))

    def mend(self, a, t, number):
        row = a.T.things[3][number]
        elements, states = struct.unpack_from('<Hh', row, 0x2E)
        self.cure(a, t, states, number)
        self.revive(t, states, number)
        if not elements & 1 or states & 0x200: return
        t.marks &= ~0x200
        if self.res.get(t.index, 0) != 0: return
        v = magic_mending(a, t, number, sum(1 for x in a.targets if x >= 0), self.draw, self.summon)
        if not t.marks & 0x80:                                 # it hurts (the undead)
            if t.marks & 0x20000: v -= tdiv(s32((tdiv(t.job_level() * 10, 110) + 10) * v), 100)
            self.res[t.index] = v
            take(t, v)
        else:
            self.res[t.index] = v
            give(t, v)


class Fight:
    """A battle as the routines of command see it: battlers by number (0 to 3 members, 4 to 9 monsters), the numbers shown
    (res), the party's stock {thing: count}, its record of the largest number, and what a command leaves for the battle's loop.
    Each command is one routine of overlay 0 (ACTIONS); HIGH where the bench runs the routine itself (check_commands)."""

    def __init__(self, T, battlers, stock=None, ground=None, forbidden=False, sure=False, tries=0):
        self.T, self.battlers, self.stock, self.ground = T, battlers, dict(stock or {}), ground
        self.res, self.record, self.skipped, self.divider, self.flags = {}, 0, False, None, 0
        self.forbidden, self.sure, self.tries, self.away, self.certain = forbidden, sure, tries, None, False
        self.total, self.laid, self.told, self.shown = {}, [], [], 0
        self.counters, self.covers = None, None                 # who strikes back next (word 30h), who covers (word 34h)
        for i, b in battlers.items(): b.index = i

    def toad(self, a):
        """Every command but the plain ones starts so: a toad does nothing (the routine leaves 4 in word 4 of the battle)."""
        self.skipped = bool(a.st(0) & 4)
        return self.skipped

    def standing(self, lo, hi):
        return [i for i in range(lo, hi) if i in self.battlers and self.battlers[i].standing()]

    def settle(self, a):
        """020DD3A4: the numbers in res leave or, with mark 80h on the target, come back to the HP of the attacker's targets."""
        for idx in a.targets:
            t = self.battlers.get(idx) if idx >= 0 else None
            if t is None: continue
            v = self.res.get(idx, 0)
            hp, most = t.get_hp()
            n = clamp(v, 0, most)
            if not t.marks & 0x80:
                if t.st(1) & 6: t.changed = 1
                t.set_hp(0 if hp < n else hp - n)
                if a.kind == 0: self.record = clamp(max(self.record, v), 0, 9999999)
            else:
                t.set_hp(most if most - n < hp else hp + n)
            after_damage(t)
            self.divides(a, t)
            if not t.marks & 0x80:
                if t.marks2 & 0x200: t.set_st(1, t.st(1) & ~2); t.set_st(3, 0)      # a blow wakes
                if t.marks2 & 0x800: t.set_st(1, t.st(1) & ~4); t.set_st(5, 0)      # and ends confusion

    def divides(self, a, t):
        """020DDD10: a monster with 1 at 1Ah of its row divides when a number above 0 is shown for it, it still stands and is
        free to act (no paralysis, sleep, confusion, toad or mini), at most two monsters stand, and a hand of the attacker that
        struck holds no dark blade (element bit 400h)."""
        if len(self.standing(4, 10)) > 2 or not t.standing() or t.st(1) & 7 or t.st(0) & 0x14: return False
        if t.kind != 1 or not struct.unpack_from('<h', t.row, 0x1A)[0] or self.res.get(t.index, 0) < 1: return False
        if not any(a.struck[h] and not a.hand(h)[5] & 0x400 for h in (0, 1)): return False
        self.divider, t.split = t.index, t.split | 4
        return True

    def use_up(self, a):
        """020CE814: what the action costs: one of the thing used or thrown (kinds 7 and 22; a count of 0 turns to 99), or one use
        of the magic's level (kinds 5 and 6; the level is byte 28h of the magic's row)."""
        if a.action in (7, 22):
            if a.T.kind(a.thing) >= 0 and a.thing in self.stock:
                c = (self.stock[a.thing] - 1) & 0xFF
                self.stock[a.thing] = c if c < 100 else 99
        elif a.action in (5, 6):
            row = a.T.things[3].get(a.attack)
            if row is not None:
                level = row[0x28]
                now = a.m[0x20 + 2 * level]
                cost = clamp(1, 0, a.m[0x21 + 2 * level])
                a.m[0x20 + 2 * level] = 0 if now < cost else now - cost
                a.m[0x30 + level] = a.m[0x20 + 2 * level]

    def throw(self, a, draw):
        """020E68B8 (Throw): one target; a miss marks it 8, a hit takes throw_damage and marks it 200h; the thing is used up."""
        if self.toad(a): return
        a.marks |= 0x1000000
        t = self.battlers.get(a.targets[0]) if a.targets[0] >= 0 else None
        if t is None:
            self.skipped = True
            return
        if not throw_hits(a, draw):
            t.marks = (t.marks & ~0x200) | 8
        else:
            self.res[t.index] = throw_damage(a, a.thing, draw)
            self.settle(a)
            t.marks |= 0x200
        self.use_up(a)

    def boost(self, a):
        """020E7894 (Boost): the count at 36h rises; the third time the member bursts and loses half of the HP it has."""
        if self.toad(a): return
        a.marks |= 0x100000
        a.targets = [-1] * 12
        a.times += 1
        if a.times > 2:
            a.marks |= 0x200000
            a.targets[0] = a.index
            hp, most = a.get_hp()
            self.res[a.index] = tdiv(hp, 2)
            n = clamp(self.res[a.index], 0, most)
            a.set_hp(0 if hp < n else hp - n)

    def one_of(self, a, lo, hi, draw, row):
        """020DF3EC and 020DF344: one of a side at random; one who provoked the actor (mark 2000000h, the number at B4h)
        is taken instead while he stands, unless byte 2Dh of the row is 1 or 2. Members in the air (mark 40000h) are passed
        over. *Found:* who may be picked is asked of the spell the actor chose last (the word at 7Ch), also when it now only
        strikes: after a spell that may be aimed at the fallen, a blow can be aimed at one who has fallen."""
        if a.marks & 0x2000000 and not (row is not None and 1 <= row[0x2D] <= 2):
            p = self.battlers.get(a.provoker)
            if p is not None and p.standing():
                a.targets = [a.provoker] + [-1] * 11
                return
        ok = [i for i in range(lo, hi) if self.valid(a, self.battlers.get(i))]   # also the fallen, for what may be aimed at them
        a.targets = [ok[draw(len(ok))] if ok else -1] + [-1] * 11

    def reach(self, a, draw):
        """020E5E48: the targets of Terrain and of a Summon, from 16h of the spell's row: 2 one monster at random, 80h one
        member, 200h every member who stands, anything else every monster who stands."""
        row = a.T.things[3][a.attack]
        a.targets = [-1] * 12
        kind = struct.unpack_from('<h', row, 0x16)[0]
        if kind == 2: self.one_of(a, 4, 10, draw, row)
        elif kind == 0x80: self.one_of(a, 0, 4, draw, row)
        elif kind == 0x200:
            for i in self.standing(0, 4):
                if not self.battlers[i].marks & 0x40000: a.targets[i] = i
        else:
            for i in self.standing(4, 10): a.targets[i - 4] = i

    def spell(self, a, draw, number, thing=False):
        m = Magic(draw, self.certain, self.forbidden)
        m.summon = a.action == 6 and not thing
        if thing: m.use(a, self.battlers)
        else: m.cast(a, self.battlers, number)
        self.res.update(m.res); self.record = max(self.record, m.record)

    def magic(self, a, draw):
        """020EA838 (Magic, kind 5, and Summon, kind 6). One who is silenced casts nothing, a toad only Toad. A Summon takes
        one of three effects (020CE574): the third for a Summoner (job 20), else the second when a draw of 0 to 100 is below
        51 and the first otherwise; the effect's spell is 10 x effect further on, and it finds its targets itself (reach).
        Then the spell on its targets (Magic.cast). Escape (4201) ends the battle unless running is forbidden, and so does
        Teleport through mark 4000000h on the caster. One use of the spell's level is spent."""
        if a.st(0) & 8 or (a.st(0) & 4 and a.attack != 4005):
            self.skipped = True
            return
        if a.action == 6:
            a.attack += 10 * (2 if a.job == 20 else int(draw(101) < 51))
            self.reach(a, draw)
        self.spell(a, draw, a.attack)
        self.away = False
        if (not self.forbidden or self.sure) and a.attack == 4201:
            self.away = True
            a.marks |= 1
            for idx in a.targets:
                if idx in self.battlers: self.battlers[idx].marks = (self.battlers[idx].marks | 0x200) & ~8
        if a.marks & 0x4000000:
            self.away = True
            a.marks |= 1
        self.use_up(a)

    def item(self, a, draw):
        """020EA0A0 (kind 7): the thing on its targets (Magic.use), and one of it leaves the stock. Nothing stops it: a toad
        and one who is silenced use things, also those that cast a spell."""
        self.spell(a, draw, 0, thing=True)
        spell = struct.unpack_from('<h', a.T.things[0][a.thing], 0x14)[0]
        a.attack = spell if spell > 0 else a.thing
        self.use_up(a)

    def terrain(self, a, draw):
        """020E61C0 (Terrain): the ground of the battle picks the attack (terrain_pick), the attack's row its targets (16h: 2 one
        monster at random, 80h one member, 200h every member who stands, anything else every monster who stands)."""
        if self.toad(a): return
        n = terrain_pick(self.ground, draw)
        if n is not None: a.attack = n
        self.reach(a, draw)
        res, record = terrain(a, a.attack, self.battlers, draw)
        self.res.update(res); self.record = max(self.record, record)

    def steal(self, a, draw):
        """020E9A38 (Steal): a monster is robbed once; what is taken goes to the party's stock."""
        if self.toad(a): return
        t = self.battlers[a.targets[0]]
        self.flags = (self.flags & ~0x20) | 8
        a.took = -1
        if t.stolen < 0:
            a.took = t.stolen = steal(a, t, draw)
            if a.T.kind(a.took) >= 0:
                if a.took != 1000: self.stock[a.took] = min(self.stock.get(a.took, 0) + 1, 99)
                self.flags |= 0x20

    def target_or_another(self, a, draw):
        if a.targets[0] < 0 or a.targets[0] not in self.battlers:
            self.one_of(a, 4, 10, draw, a.T.things[3].get(a.attack))

    def attack(self, a, draw):
        """020EBDE0 (Attack, Berserk, Advance, kind 25) for a member: a toad may only plainly attack; one whose target is gone
        takes another monster at random (not while confused); then the attack on all targets (Strike) and its numbers (settle).
        Mark 100h is left when no monster stands after it and the member fights at close range (02015E88: no bow in the right
        hand, no harp in the left, not a lone weapon in the left hand)."""
        if a.st(0) & 4 and a.action != 1:
            self.skipped = True
            return
        if not a.st(1) & 4: self.target_or_another(a, draw)
        a.marks &= ~0x800
        if a.action == 11: a.marks |= 0x10000000
        self.strike(a, draw)
        if not self.standing(4, 10) and close_range(a) and not a.st(0) & 4: a.marks |= 0x100
        else: a.marks &= ~0x100

    def strike(self, a, draw, sums=True):
        rule = Strike(draw)
        rule.apply = True
        res = rule.strike(a, self.battlers)
        self.res.update(res); self.laid = rule.laid
        if sums:
            for i, v in res.items(): self.total[i] = self.total.get(i, 0) + v   # 020DD324: the sums of the turn, word 88h and on
            if a.targets[0] == -1: self.total[11] = -1           # it also notes the first target, and with none writes over the last sum
        self.settle(a)

    # ------------------------------------------------------------ the monsters' side
    def valid(self, a, t):
        """020DE0D0: whether t may still be aimed at: one who stands (or is merely present, for what may be aimed at the
        fallen), and no member in the air."""
        if t is None: return False
        if not (reaches_fallen(a.T, a.attack, a.thing, t, False) or t.standing()): return False
        return not (t.kind == 0 and t.marks & 0x40000)

    def has_target(self, a, draw):
        """020DDFDC: whether the actor's list holds anyone valid; if not, a monster is picked at random and asked again."""
        ok = lambda: any(x >= 0 and self.valid(a, self.battlers.get(x)) for x in a.targets)
        if ok(): return True
        self.one_of(a, 4, 10, draw, a.T.things[3].get(a.attack))
        return ok()

    def new_monster(self, a, own_kind=False):
        """020DDBE4 (Multiply) and 020DDC70 (Summon): a monster may add another while fewer than three stand and it is free to
        act (no paralysis, sleep, confusion, toad or mini); the battle's next step is then 6, with this monster."""
        self.divider = None
        if len(self.standing(4, 10)) >= 3 or not a.standing() or a.st(1) & 7 or a.st(0) & 0x14: return False
        if own_kind and a.kind != 1: return False
        self.divider = a.index
        return True

    def cover(self, t, draw):
        """020CCDEC: a member near death is covered by another member whose job has Cover (ability 10) and who is free to act;
        of several, one at random."""
        if t.kind != 0 or not t.standing() or not t.st(0) & 0x80: return None
        ok = [i for i in range(4) if i != t.index and i in self.battlers and passive(self.battlers[i], 10) and self.battlers[i].standing() and free(self.battlers[i])]
        return self.battlers[ok[draw(len(ok))]] if ok else None

    def counter(self, a, t):
        """020DFBD4: one who Retaliates (mark 8000h), stands and is free to act strikes back next: one action of kind 25 on the attacker."""
        if t is None or not t.standing() or not free(t) or not t.marks & 0x8000: return
        self.counters = t.index
        t.actions, t.changed, t.targets = 1, 0, [a.index] + [-1] * 11
        if t.kind == 0: t.action = 25

    def monster_targets(self, a, draw):
        """020E43BC: whom a monster's spell or special attack reaches, from the row of magic: 40h at 16h itself; the side at
        18h (0 the party; 2 to 4 the monsters; Toad and Mini always the party); and one or all by what 16h allows
        (Erase always all): a spell that allows both goes to all or to one as a draw of two decides."""
        row = a.T.things[3][a.attack]
        number, reach, side = struct.unpack_from('<h', row, 2)[0], *struct.unpack_from('<Hh', row, 0x16)
        a.targets = [-1] * 12
        if reach & 0x40:
            a.targets[0] = a.index
            return
        if side == 0 or number in (4005, 4006): lo, hi = 0, 4
        elif 2 <= side <= 4: lo, hi = 4, 10
        else: return
        whole = number != 4008 and reach & 0x208 and not reach & 0x186
        single = number != 4008 and reach & 0x82 and not reach & 0x30C
        if not (whole or (lo == 0 and number == 4115)) and (single or not draw(2)):
            self.one_of(a, lo, hi, draw, row)
            return
        for i in self.standing(lo, hi):
            if not (lo == 0 and self.battlers[i].marks & 0x40000): a.targets[i - lo] = i

    def monster_act(self, a, draw):
        """020E5774: one action of a monster, after its choice (monster_choice). Nothing when it cannot take its turn, has
        nobody to aim at, or no member stands. Erase becomes a blow when no member has anything to erase; one who is
        silenced or confused only strikes, the confused at a monster; Multiply and Summon become a blow while three monsters stand."""
        if not able(a) or not self.has_target(a, draw) or not self.standing(0, 4):
            a.action = 0
            return
        row = a.T.things[3].get(a.attack)
        if a.action == 3 and a.attack == 4115 and not any(self.battlers[i].marks2 and not self.battlers[i].marks & 0x40000 for i in self.standing(0, 4)):
            a.action = 1
            self.one_of(a, 0, 4, draw, row)
        if a.st(1) & 4:
            a.action = 1
            self.one_of(a, 4, 10, draw, row)
        else:
            if a.st(0) & 8: a.action = 1
            self.one_of(a, 0, 4, draw, row)
        special = a.T.specials.get(a.attack) if a.action == 2 else None
        if special is not None:
            kind = struct.unpack_from('<h', special, 2)[0]
            if kind == 4 and not self.new_monster(a):
                a.action = 1
                self.one_of(a, 0, 4, draw, row)
            if kind == 5 and not self.new_monster(a, True):
                a.action = 1
                self.one_of(a, 0, 4, draw, row)
        if a.action == 1: self.monster_attack(a, draw)
        elif a.action == 2: self.monster_special(a, draw)
        elif a.action == 3: self.monster_spell(a, draw)
        else: self.skipped = True

    def monster_attack(self, a, draw):
        """020E5368: a monster's blow at one member picked at random (a confused monster: at a monster). A member near death
        may be covered: the blow then falls on the one who covers, marked 400000h. One who Retaliates is set to strike back."""
        row = a.T.things[3].get(a.attack)
        if a.st(1) & 4: self.one_of(a, 4, 10, draw, row)
        else: self.one_of(a, 0, 4, draw, row)
        t = self.battlers.get(a.targets[0]) if a.targets[0] >= 0 else None
        if t is None or t.marks & 0x40000:
            self.skipped = True
            return
        a.marks &= ~0x800
        self.shown &= ~0x400
        rule = Strike(draw)
        rule.apply = True
        coverer = self.cover(t, draw)
        self.covers = coverer.index if coverer is not None else None
        if coverer is None:
            self.res.update(rule.strike(a, self.battlers)); self.laid = rule.laid
            self.counter(a, t)
            self.settle(a)
        else:
            coverer.marks |= 0x400000
            a.old_target, a.targets[0] = a.targets[0], coverer.index
            self.res.update(rule.strike(a, self.battlers)); self.laid = rule.laid
            self.shown |= 0x400
            self.settle(a)
        self.shown &= ~0x10

    def monster_special(self, a, draw):
        """020E483C: a monster's own attack (a row of the magic part of kind 5, cast as magic on the targets it finds).
        Barrier Shift (6602) instead makes one of its listed elements the monster's only weakness and every other element
        withstood. Self-Destruct (6606) also fells the monster. Multiply and Summon ask for a new monster (new_monster)."""
        if a.st(0) & 4:
            self.skipped = True
            return
        number = a.attack
        self.monster_targets(a, draw)
        if not any(x >= 0 for x in a.targets):
            self.skipped = True
            return
        special = a.T.specials[number]
        kind = struct.unpack_from('<h', special, 2)[0]
        if kind == 0 and number == 6602:
            self.shown |= 4
            elements = []
            for x in struct.unpack_from('<6h', special, 4):
                if x < 0: break
                elements.append(x)
            e = elements[draw(len(elements))]
            struct.pack_into('<h', a.row, 0x40, e)
            if not a.small(): struct.pack_into('<h', a.row, 0x38, s16(0x7FF - e))
            a.split |= 1
        else:
            self.spell(a, draw, number)
        if number == 6606:
            if a.index not in a.targets: a.targets[a.targets.index(next(x for x in a.targets if x < 0))] = a.index
            a.set_st(0, a.st(0) | 1); a.set_hp(0)
            a.marks |= 0x200
        effects = a.T.effects.get(number)
        if effects is not None:
            if struct.unpack_from('<h', effects, 8)[0] < 1 and kind != 2: self.shown |= 0x28
            if kind == 5: self.new_monster(a, True)
            elif kind == 4: self.new_monster(a)

    def monster_spell(self, a, draw):
        """020E4B0C: a monster's spell: not while silenced, and a toad only Toad; the targets as monster_targets finds them."""
        if a.st(0) & 8 or (a.st(0) & 4 and a.attack != 4005):
            self.skipped = True
            return
        self.monster_targets(a, draw)
        if not any(x >= 0 for x in a.targets):
            self.skipped = True
            return
        self.spell(a, draw, a.attack)

    def guard(self, a):
        """020EAB84 (Guard): mark 2h, blows taken are halved. Nothing stops it."""
        a.marks |= 2

    def defend(self, a):
        """020E8FF0 (Defend): the routine does nothing but refuse a toad; mark 20000h is laid when the command is chosen."""
        self.toad(a)

    def retaliate(self, a):
        """020E9260 (Retaliate): mark 8000h."""
        if self.toad(a): return
        a.marks |= 0x8000

    def provoke(self, a, draw):
        """020E7210 (Provoke): takes when a draw of 0 to 100 is below 61 up to job level 20, 71 up to 40, 81 up to 80, 91 up to
        98, and always at 99. The target is marked 2000000h and remembers who did it (B4h, B8h); a failure clears both."""
        if self.toad(a): return
        t = self.battlers.get(a.targets[0]) if a.targets[0] >= 0 else None
        if t is not None:
            r, jl = draw(101), a.job_level()
            if jl >= 99 or r < (61 if jl <= 20 else 71 if jl <= 40 else 81 if jl <= 80 else 91):
                t.marks |= 0x2000200
                t.provoker, t.guard = a.index, a
            else:
                t.provoker, t.guard = -1, None
                t.marks = (t.marks & ~0x200) | 8
        a.marks |= 0x200

    def barrage(self, a, draw):
        """020E6B88 (Barrage): mark 800000h, always a monster picked at random, then the attack and its numbers."""
        if self.toad(a): return
        a.marks |= 0x800000
        if not self.standing(4, 10): a.marks |= 0x100
        else: a.marks &= ~0x100
        self.one_of(a, 4, 10, draw, a.T.things[3].get(a.attack))
        self.strike(a, draw)

    def line(self, a):
        """020E5A0C (Line, the commands Front and Rear): the member changes row (byte 42h). Nothing stops it."""
        a.m[0x42] = {0: 1, 1: 0}.get(a.m[0x42], a.m[0x42])

    def souleater(self, a, draw):
        """020E7E60 (Souleater): mark 80000h, the attack and its numbers, then the user joins its targets and pays (souleater_cost)."""
        if self.toad(a): return
        a.marks |= 0x80000
        self.strike(a, draw, sums=False)
        if a.index not in a.targets: a.targets[a.targets.index(next(x for x in a.targets if x < 0))] = a.index
        self.res[a.index] = souleater_cost(a)

    def land(self, a, draw):
        """020E84B0 (kind 17, the coming down of Jump): as Attack, with another monster when the target no longer stands.
        The taking off (kind 16, 020E8798) only shows; a toad cannot."""
        t = self.battlers.get(a.targets[0]) if a.targets[0] >= 0 else None
        if t is None or not t.standing(): self.one_of(a, 4, 10, draw, a.T.things[3].get(a.attack))
        rule = Strike(draw)
        rule.apply = True
        self.res.update(rule.strike(a, self.battlers)); self.laid = rule.laid
        self.settle(a)

    def study(self, a, gauge=False):
        """020E8C9C (Study) and 020E89B8 (Gauge): the target's weak elements are told (bits 8h to 400h of its first weak word as
        messages 80h to 87h, or 74h for none), its marks at 3Ch are cleared and its numbers worked out anew from level and
        equipment (a member) or from its row (a monster): what magic changed is undone. Study sets 2000h in word 1Ch of the battle."""
        if self.toad(a): return
        t = self.battlers[a.targets[0]]
        weak = t.weak() & ~7
        self.told = [0x80 + k for k in range(8) if weak & (8 << k)] or [0x74]
        if not gauge: self.shown |= 0x2000
        t.marks2 = 0
        t.anew()

    def gauge(self, a):
        self.study(a, True)

    def song(self, a):
        """020E5AC8 and 020E5A40 (Sing): the harp held, the right hand's first, names the song at 2Ch of its row; the song's row
        (16h) says whom it reaches: 8 every monster who stands, 200h every member who stands. The song itself is magic (020E3AF0)."""
        a.attack = -1
        for o in (0x86, 0x8A):
            w = a.T.weapons.get(struct.unpack_from('<h', a.m, o)[0]) if a.m[o + 2] else None
            if w is not None and w[0] == 16:
                if struct.unpack_from('<h', w, 0x2C)[0] > 0: a.attack = struct.unpack_from('<h', w, 0x2C)[0]
                break
        if a.attack < 0: return False
        row = a.T.things[3].get(a.attack)
        if row is None or row[0] != 3: return False
        kind = struct.unpack_from('<h', row, 0x16)[0]
        if kind == 8:
            a.targets = [-1] * 12
            for i in self.standing(4, 10): a.targets[i - 4] = i
        elif kind == 0x200:
            a.targets = [-1] * 12
            for i in self.standing(0, 4):
                if not self.battlers[i].marks & 0x40000: a.targets[i] = i
        return True

    def sing(self, a, draw):
        """020E5D38 (Sing): a toad cannot, and without a harp's song nothing is done; the song is cast as magic."""
        if self.toad(a): return
        self.song(a)
        if a.attack == -1: self.skipped = True
        else: self.spell(a, draw, a.attack)

    def flee(self, a, draw):
        """020E9E70 (Flee): as Run Away, but a toad cannot, and the Thief is marked 20000000h too: blows are not harder on him."""
        if self.toad(a): return
        self.run(a, draw)
        a.marks |= 0x20000000

    def run(self, a, draw):
        """020EABF8 (Run Away): see run_away; the one who tries is marked 1h, and takes blows 1.8 times as hard for it."""
        if self.sure: self.away = True
        elif self.forbidden: self.away = False
        else:
            self.away, self.tries = run_away([self.battlers[i].level for i in range(4) if i in self.battlers],
                                             [self.battlers[i].level for i in self.standing(4, 10)], self.tries, draw,
                                             (a.level, a.job_level()) if a.action == 9 else None)
        a.marks |= 1

    def snapshot(self):
        out = {}
        for i, b in self.battlers.items():
            out[i] = [b.marks, b.marks2, b.times, list(b.targets), bytes(b.st(k) for k in range(6)), b.get_hp()[0], b.changed, b.attack,
                      b.took if b.kind == 0 else (b.stolen, b.split), b.numbers(), list(b.lasts), bytes(b.m[0x20:0x38]) if b.kind == 0 else b'',
                      b.provoker, b.guard is not None, b.m[0x42] if b.kind == 0 else 0, b.action, b.actions, b.old_target]
        return ({i: self.res.get(i, 0) for i in range(12)}, self.skipped, self.divider, self.flags, self.record,
                {k: v for k, v in self.stock.items() if v}, bool(self.away), self.tries, out,
                {i: self.total.get(i, 0) for i in range(12)}, self.told, self.shown, self.counters, self.covers)


def souleater_cost(a):
    """Overlay 0, 020E25AC with 020FA030: what Souleater takes from the one who uses it, after the attack: a fifth of the HP it has
    then (so it never kills). Returns the number shown; the HP are lowered. HIGH: equal on the bench."""
    hp, most = a.get_hp()
    cost = tdiv(s32(hp * 20), 100)
    if hp <= cost: cost = hp - 1
    taken = clamp(cost, 0, most)
    a.set_hp(0 if hp < taken else hp - taken)
    return cost


class Strike(Blow):
    """Overlay 0, 020DD510: an attack on every target of the attacker's list, and what the marks of both make of the damage.
    HIGH: equal on the bench. `battlers` maps a number to a Battler. Returns the damage by number of the battler.
    Marks at 38h of a battler (named by the command whose routine sets them, see ACTIONS and MARKS):
      attacker  40000h Jump       damage x (1.5 + job level / 110), twice that against a target weak to wind (the blow counts as wind)
                80000h Souleater  to every other target a set number: 3 x (30 % of the own HP) + 5 x (attack of both weapons) + 10 x job level
                800000h Barrage   three, four or six tenths, by job level (to 20, to 70, above)
                10000000h Advance x (1.5 + job level / 330); the same mark on the target does the same
                8000h Retaliate   twice
                word 36h Boost    x (count + 1)
      target    1h running away   1.8 times, unless 20000000h (Flee) is set too
                2h Guard          half, at least 1
                20000h Defend     less (40 + job level / 5) percent
                back row          half (a member)
      target's 3Ch  20h           less (20 + job level / 11) percent"""

    def strike(self, a, battlers):
        res = {}
        a.struck = [0, 0]
        for i in range(12):
            t = battlers.get(a.targets[i]) if a.targets[i] >= 0 else None
            if t is None or t.marks & 0x8000000: continue
            if t.st(1) & 2: t.marks2 |= 0x200
            if t.st(1) & 4: t.marks2 |= 0x800
            v = self.blow(a, t)
            t.hits = a.hits
            w = s32                                            # the program multiplies in 32 bits, and large numbers turn round
            if t.marks & 1 and not t.marks & 0x20000000: v = tdiv(w(v * 180), 100)
            if t.marks & 2: v = max(tdiv(v, 2), 1)
            if a.marks & 0x40000:
                v = tdiv(w((tdiv(a.job_level() << 12, 110) + 0x1800) * v), 4096)
                if t.weak() & 0x200: v = w(v << 1)
            if a.marks & 0x80000 and a.index != t.index:
                v = w(tdiv(w(a.get_hp()[0] * 30), 100) * 3 + sum(self.held(a, h) for h in (0, 1)) * 5 + a.job_level() * 10)
                t.marks &= ~8
            if a.times > 0: v = w(v * (a.times + 1))
            if t.marks & 0x20000: v -= tdiv(w((tdiv(t.job_level(), 5) + 40) * v), 100)
            if a.marks & 0x800000:
                jl = a.job_level()
                v = tdiv(w((3 if jl <= 20 else 4 if jl < 71 else 6) * v), 10)
            for b in (a, t):
                if b.marks & 0x10000000: v = tdiv(w((tdiv(tdiv(b.job_level() << 12, 33), 10) + 0x1800) * v), 4096)
            if a.marks & 0x8000: v = w(v << 1)
            if t.kind == 0 and t.m[0x42] == 1: v = tdiv(w(v * 50), 100)
            if t.marks2 & 0x20: v -= tdiv(w((tdiv(t.job_level() * 10, 110) + 20) * v), 100)
            res[t.index] = v
            n = sum(1 for h in (0, 1) if a.hand_raw(h)[5] & 4)   # weapons that drain
            if n > 0 and not a.marks & 0x8080000:
                others = [battlers.get(x) for x in a.targets if x >= 0]
                if any(b is not None and b.standing() and b.index != a.index for b in others):
                    a.marks |= 0x8000000
                    if a.index not in a.targets: a.targets[a.targets.index(next(x for x in a.targets if x < 0))] = a.index
                    res[a.index] = tdiv(res[t.index] * n, 6)
                    if not t.weak() & 1:                       # the living: the attacker is mended by a sixth for each such weapon
                        a.marks = (a.marks | 0x80) & ~0x200
                    else:                                      # weak-element bit 01h (the undead): the attacker is hurt instead
                        a.marks &= ~0x200
                        pure = True
                        if a.kind == 0:
                            for o in (0x86, 0x8A):
                                w = self.T_weapon(a, o)
                                if w is not None and struct.unpack_from('<h', w, 2)[0] != 1000 and not struct.unpack_from('<H', w, 0x30)[0] & 4: pure = False
                        res[t.index] = res[t.index] * n
                        if pure: t.marks |= 0x80                # and the target is mended, when no other weapon is held
        return res

    @staticmethod
    def T_weapon(a, o):
        return a.T.weapons.get(struct.unpack_from('<h', a.m, o)[0])

    @staticmethod
    def held(a, hand):                                         # 020F9F14: the attack of the weapon in a member's hand, as its row has it
        if a.kind != 0: return 0
        o = 0x86 + 4 * hand
        if not a.m[o + 2]: return 0
        w = a.T.weapons.get(struct.unpack_from('<h', a.m, o)[0])
        return struct.unpack_from('<h', w, 0x28)[0] if w is not None else 0


# ---------------------------------------------------------------- for a calculator: the rules tried many times

def make_member(T, job, level, right=0, left=0, head=0, body=0, arms=0, job_level=1, back=False, skill=(1, 1), hp=None):
    """A member as the program holds it, with the numbers it gives it (member_numbers). Things by number, 0 for none.
    hp: (now, most); without it the most HP are left at 9999, since they come from the levels gained one by one."""
    m = bytearray(MEMBER)
    m[0], m[0xF], m[0x42] = 1, clamp(level, 1, 99), int(back)
    struct.pack_into('<i', m, 0xFC, job)
    for j in range(23): m[0x104 + j * 0x14] = 1
    m[0x104 + job * 0x14] = clamp(job_level, 1, 99)
    for o, v in zip((0x86, 0x8A, 0x8E, 0x92, 0x96), (right, left, head, body, arms)): struct.pack_into('<hB', m, o, v, 1 if v > 0 else 0)
    for h in (0, 1): m[0x2DC + 3 * h] = clamp(skill[h], 1, 99)
    struct.pack_into('<ii', m, 0x18, *(hp or (9999, 9999)))
    b = Battler(T, 0, bytearray(member_numbers(T, m)))
    for k in range(8): b.m[0x20 + 2 * k] = b.m[0x30 + k] = b.m[0x21 + 2 * k]
    return b


def clone(b):
    """A battler of its own, to try a rule on without changing the first."""
    import copy
    c = copy.copy(b)
    for name in ('m', 'row', 'st6', 'hp', 'targets', 'fresh', 'lasts', 'order', 'struck'):
        if hasattr(b, name): setattr(c, name, type(getattr(b, name))(getattr(b, name)))
    return c


def spread(values):
    """(least, mean, most) of a list of numbers."""
    return (min(values), sum(values) / len(values), max(values)) if values else (0, 0, 0)


def try_blows(a, t, n=1000, seed=1):
    """A blow of a on t, n times with draws of chance from a seed (020FD608 through `Blow`, and what the marks of both make of
    it through `Strike`). Returns {'damage': (least, mean, most) of the blows that hit, 'missed': share, 'critical': share,
    'hits': (least, mean, most), 'way': bare, weapon, bow or harp, 'states': share of blows that laid a state}."""
    rnd = random.Random(seed)
    damage, hits, missed, critical, laid = [], [], 0, 0, 0
    for _ in range(n):
        x, y = clone(a), clone(t)
        x.index, y.index, x.targets = 0, 4, [4] + [-1] * 11
        rule = Strike(lambda k: rnd.randrange(k) if k else 0)
        v = rule.strike(x, {0: x, 4: y}).get(4, 0)
        if y.marks & 8 or x.hits == 0: missed += 1
        else:
            damage.append(v); hits.append(x.hits)
            critical += bool(x.marks & 0x800); laid += bool(rule.laid)
    return {'damage': spread(damage), 'missed': missed / n, 'critical': critical / n, 'hits': spread(hits), 'way': a.way(), 'states': laid / n}


def try_spell(a, t, number, targets=1, n=1000, seed=1, summon=False):
    """A spell of a on t (one of `targets` targets), n times. Returns {'number': (least, mean, most) of what is shown when it
    takes, 'missed': share, 'mends': whether the number comes back as HP, 'class': 0 damage, 1 mending, 2 states, 3 neither}."""
    rnd = random.Random(seed)
    row = a.T.things[3][number]
    shown, missed, mends = [], 0, 0
    for _ in range(n):
        x, y = clone(a), clone(t)
        x.index, y.index = 0, 4
        x.targets = [4] + [5] * (targets - 1) + [-1] * (12 - targets)
        m = Magic(lambda k: rnd.randrange(k) if k else 0)
        m.summon = summon
        m.on(x, y, number)
        lasting(y, number, x.job_level())
        if y.marks & 8 and not y.marks & 0x200: missed += 1
        else:
            shown.append(m.res.get(4, 0)); mends += bool(y.marks & 0x80)
    return {'number': spread(shown), 'missed': missed / n, 'mends': mends * 2 > len(shown) if shown else False, 'class': row[0x2D]}


def chances(a, t, tries=0, levels=None):
    """What does not need trying: the chance in 101 of each rule that is one draw against a number.
    a: a member; t: a monster. levels: the levels of the party's members, for Run Away (else a's alone)."""
    jl = a.job_level()
    out = {'Provoke': 101 if jl >= 99 else 61 if jl <= 20 else 71 if jl <= 40 else 81 if jl <= 80 else 91,
           'Throw hits': min(tdiv(jl, 20) + 95, 101)}
    top = 0 if jl <= 30 else 1 if jl < 71 else 2 if jl < 99 else 3
    items = a.T.drops.get(struct.unpack_from('<h', t.row, 0x56)[0])
    out['Steal'] = None if items is None else [(items[k], min(tdiv(jl, 5) + (19, 17, 15, 12)[k] + 31, 101)) for k in range(top, -1, -1)]
    sure = min((levels or [a.level]) + [99]) > t.level
    out['Run Away'] = 101 if sure else min(tries * 30, 101)
    out['Flee'] = (20 / 41, 21 / 41 * 20 / 41, min(tries * 60, 101))   # the test lost outright, won outright, and the draw after a lost test
    return out


def state_chance(a, t, number):
    """The chance in 101 that a spell of the class of states takes on t, or None for a spell that is not one draw."""
    if number not in STATE_SPELLS and number not in (4105, 4110): return None
    base, per, _ = STATE_SPELLS.get(number, (30, 1, None))
    row = a.T.things[3][number]
    if all_withstood(struct.unpack_from('<h', row, 0x30)[0], t.defence()[5]): return 0
    return clamp(magic_chance(a, t, 7, base, per), 0, 101)


# ---------------------------------------------------------------- the bench

class Bench:
    ITEMS, PARTY, MONSTERS, BATTLE = 0x02098F3C, 0x020993D8, 0x020BD588, 0x0209AD5C
    RECORD = 0x0209AC98      # the party's records; most hits at +18h

    def __init__(self, rom, overlay=0):
        self.rom = rom = rom if isinstance(rom, nds.Rom) else nds.Rom(rom)
        c = self.c = arm9.Cpu()
        mem = bytearray(0x400000)
        for at, d in rom.program9()[0]:
            if at == 0x02000000: mem[:len(d)] = d
            elif at == 0x01FF8000: c.map(at, d)
            else: c.put(at, d)
        o = rom.overlays[overlay]
        d = rom.file(o[6])
        mem[o[1] - 0x02000000:o[1] - 0x02000000 + len(d)] = d
        c.map(0x02000000, mem)
        self.heap = 0x02200000
        self.draws = None
        c.hook(0x0202F0DC, lambda c: len(rom.file(self.text(c.r[1]))))           # length of a file by name
        c.hook(0x0202F190, lambda c: c.put(c.r[1], rom.file(self.text(c.r[2]))) or 1)   # read a file by name
        c.hook(0x02033F2C, lambda c: self.alloc(c.r[0]))
        c.hook(0x02033E50, lambda c: None)
        c.hook(0x02034350, lambda c: self.draws(c.r[0]))                         # a draw of chance
        c.call(0x02017D30, self.ITEMS)                                           # the program's own loaders
        c.call(0x0201AF74, self.PARTY)
        c.call(0x02050C8C, self.MONSTERS)

    def text(self, a):
        b = bytearray()
        while self.c.read(a, 1): b.append(self.c.read(a, 1)); a += 1
        return b.decode('ascii')

    def alloc(self, n):
        a = self.heap
        self.heap += (n + 0x1F) & ~0xF
        return a

    def counts(self):
        """Rows of each table as the program's loaders counted them."""
        c = self.c
        return [c.read(self.ITEMS + 4 * i) for i in range(5)], [c.read(self.MONSTERS + 0x1C + 4 * i) for i in range(6)]

    def member_numbers(self, m):
        at = 0x02300000
        self.c.put(at, bytes(m))
        self.c.call(0x02016BA0, at)
        return self.c.bytes(at, MEMBER)

    TABLES = {0: 0x020FF4E8, 1: 0x020FF71C}                    # a battler's own table of routines: members, monsters (overlay 0)

    def battler(self, at, b, index, member_at=None):
        """Lay a battler into memory the way the battle's set-up does (members: 020CD40C; monsters: the program's own 020D096C)."""
        c = self.c
        if b.kind == 0:
            m = member_at if member_at is not None else at + 0x400
            c.put(at, bytes(0x2D0))
            c.put(m, bytes(b.m))
            c.write(at + 4, 1, 1); c.write(at + 0x10, 1); c.write(at + 0x14, 0, 1)
            c.write(at + 0x188, m); c.write(at + 0xE4, b.m[0xF], 1)
            for o, v in ((0xEC, 0x18), (0xF0, 0x43), (0xF4, 0x38), (0xF8, 0x3D), (0xFC, 0x4C), (0x100, 0x5C), (0x104, 0x6C), (0x108, 0x80)):
                c.write(at + o, m + v)
        else:
            scratch = 0x02330000
            c.put(scratch, bytes(0xA00))
            c.write(scratch + 0x9F0, index, 2)
            c.call(0x020D096C, scratch, scratch + 0x9F0, struct.unpack_from('<h', b.row, 8)[0])
            c.put(at, c.bytes(scratch, 0x1A0))
            for o in (0xEC, 0xF0, 0xF4, 0xF8, 0xFC, 0x100, 0x104, 0x108): c.write(at + o, c.read(at + o) - scratch + at)
            c.put(at + 0x154, bytes(b.st6))
            c.write(at + 0x14C, b.hp[0]); c.write(at + 0x150, b.hp[1])
        b.index = index
        c.write(at, self.TABLES[b.kind]); c.write(at + 6, index, 2)
        c.write(at + 0x38, b.marks); c.write(at + 0x3C, b.marks2); c.write(at + 0x36, b.times, 2)
        for i, x in enumerate(b.targets): c.write(at + 0x1C + 2 * i, x & 0xFFFF, 2)
        c.put(at + 0x94, bytes(b.fresh))
        for i, x in enumerate(b.lasts): c.write(at + 0x9C + 4 * i, x)
        for i, x in enumerate(b.order): c.write(at + 0xC4 + 4 * i, x)

    def numbers(self, at):
        """The five values, both hands, the defence values, weak elements and magic defence a battler holds (Battler.numbers)."""
        c = self.c
        return [c.bytes(c.read(at + o), n) for o, n in ((0xF8, 5), (0xFC, 16), (0x100, 16), (0x104, 18), (0x108, 4))]

    def choice(self, m, draws):
        """Run 020D3A70 for a monster; returns (kind of action, attack, marks, word 148h)."""
        c = self.c
        self.block({4: m})
        at = self.place(m, 4)
        c.write(at + 0x148, m.split); c.write(at + 8, m.action); c.write(at + 0x7C, m.attack & 0xFFFF, 2)
        self.draws = draws
        c.call(0x020D3A70, 0x02302000, at)
        v = c.read(at + 0x7C, 2)
        return c.read(at + 8), v - 0x10000 if v & 0x8000 else v, c.read(at + 0x38), c.read(at + 0x148)

    def turn_order(self, battlers, draws):
        """Run 020D3268 for the battlers {place: Battler}; returns the places in the order of acting."""
        c = self.c
        self.block(battlers)
        for slot, b in battlers.items():
            at = self.place(b, slot)
            c.write(at + 8, b.action); c.write(at + 0x7C, b.attack & 0xFFFF, 2); c.write(at + 0x84, b.thing)
        turn = 0x02302000
        c.put(turn, bytes(0x100))
        self.draws = draws
        c.call(0x020D3268, turn, self.BLOCK)
        where = {self.place(b, slot): slot for slot, b in battlers.items()}
        return [where.get(c.read(self.BLOCK + 0x1994 + 4 * i)) for i in range(c.read(turn + 0xC))]

    def turn_start(self, battlers):
        """The start of a turn: 020D3D54 for the monsters; for the members the four routines it calls, in its order."""
        c = self.c
        c.hook(0x020D25E4, lambda c: None)
        self.block(battlers)
        for slot, b in battlers.items():
            if slot >= 4: c.write(self.place(b, slot) + 0x148, b.split); c.write(self.place(b, slot) + 0x10, 99)
        c.call(0x020D3D54, 0x02302000, self.BLOCK - 0x32C)
        out = {}
        for slot, b in battlers.items():
            at = self.place(b, slot)
            if slot < 4:
                c.call(0x020F184C, at); c.call(0x020F1AA4, at); c.call(0x020CE30C, at)
                c.call(0x020F09B4, at, c.call(0x020F9B10, 0x02302000, at))
            v = self.seen(at, b)
            out[slot] = [v[0], v[1], v[3], [c.read(at + 0x9C + 4 * i) for i in range(6)], c.read(at + 5, 1), self.numbers(at),
                         (c.read(at + 0x148), c.read(at + 0x10)) if slot >= 4 else None]
        return out

    def cast(self, a, battlers, number, draws, sure=False, forbidden=False, back=True, thing=False, summon=False):
        """Run 020E3AF0 (through 020DD38C) for the caster a and the battlers {place: Battler}; with thing, 020E2F24 (through
        020DD374) for the thing at 84h."""
        c = self.c
        c.hooks.pop(0x020FA4B8, None); c.hooks.pop(0x020DD38C, None)
        self.block(battlers)
        at = self.place(a, a.index)
        c.write(at + 0x7C, number, 2); c.write(at + 8, a.action)
        for slot, x in battlers.items(): c.write(self.place(x, slot) + 0x84, x.thing)
        c.write(self.BATTLE + 0x21, int(sure), 1); c.write(self.BATTLE + 8, int(forbidden)); c.write(self.BATTLE + 0x23, int(not back), 1); c.write(self.BATTLE + 0x24, int(summon), 1)
        c.write(self.RECORD + 0x14, 0)
        self.draws = draws
        c.call(0x020DD374 if thing else 0x020DD38C, self.FIGHT, at)
        out = {}
        for slot, b in battlers.items():
            p = self.place(b, slot)
            v = self.seen(p, b)
            out[slot] = [v[0], v[1], v[3], v[4], v[5], v[6], [c.read(p + 0x9C + 4 * i) for i in range(6)], [c.read(p + 0xC4 + 4 * i) for i in range(7)],
                         c.read(p + 0xBC), self.numbers(p), c.bytes(self.MEMBERS + slot * 0x300 + 0x20, 0x18) if slot < 4 else b'']
        return [arm9.s32(c.read(self.FIGHT + 0x58 + 4 * i)) for i in range(12)], c.read(self.RECORD + 0x14), out

    def seen(self, at, b):
        """What the program left in a battler: marks, hits, targets, the six bytes of states, the fresh states, HP."""
        c = self.c
        st = c.read(at + 0xF0)
        return [c.read(at + 0x38), c.read(at + 0x3C), c.read(at + 0x8C), [arm9.s32(c.read(at + 0x1C + 2 * i, 2) << 16) >> 16 for i in range(12)],
                c.bytes(st, 6), [c.read(at + 0x94, 1), c.read(at + 0x95, 1)], arm9.s32(c.read(c.read(at + 0xEC)))]

    def lay_state(self, a, t, states, immune, gradual, draws):
        c = self.c
        A, B = 0x02300000, 0x02301000
        self.battler(A, a, 0); self.battler(B, t, 1)
        self.draws = draws
        c.hooks.pop(0x020FA4B8, None)
        c.call(0x020FA4B8, 0x02302000, A, B, states, immune, gradual)
        return self.seen(B, t)

    BLOCK, FIGHT, MEMBERS = 0x02310000, 0x02320000, 0x02318000

    def place(self, b, slot):
        """Address of a slot of the battle's block of battlers: 0 to 3 the party, 4 to 9 the monsters."""
        return self.BLOCK + slot * 0x2D0 if slot < 4 else self.BLOCK + 0xFBC + (slot - 4) * 0x1A0

    def block(self, battlers):
        """Lay the battle's block: the given battlers {place: Battler}, and every other place empty but with its table of routines."""
        c = self.c
        c.put(self.BLOCK, bytes(0x1A00)); c.put(self.FIGHT, bytes(0x400)); c.put(self.BATTLE, bytes(0x30))
        for slot in range(10): c.write(self.place(None, slot), self.TABLES[0 if slot < 4 else 1])
        for slot, b in battlers.items(): self.battler(self.place(b, slot), b, slot, self.MEMBERS + slot * 0x300)
        c.write(self.FIGHT + 0x24, self.BLOCK)

    def steal(self, thief, t, draws):
        self.block({0: thief, 4: t})
        self.draws = draws
        return arm9.s32(self.c.call(0x020FA168, 0x02302000, self.place(thief, 0), self.place(t, 4)))

    def run_away(self, battlers, tries, draws, thief=None):
        c = self.c
        self.block(battlers)
        c.write(self.BLOCK + 0xFB2, tries, 1)
        self.draws = draws
        if thief is None: ok = c.call(0x020FA2C4, 0x02302000, self.BLOCK, self.BLOCK + 0xFBC)
        else: ok = c.call(0x020FA1F4, 0x02302000, self.place(thief, thief.index), self.BLOCK, self.BLOCK + 0xFBC)
        return bool(ok & 0xFF), c.read(self.BLOCK + 0xFB2, 1)

    QUIET = (0x020CFC00, 0x020CEE5C, 0x020CEEB8, 0x020DBB44, 0x020DB75C, 0x020E04AC, 0x020E5E08, 0x020D9C74,
             0x020CF01C, 0x020EB490, 0x0201DE78, 0x0201DF1C, 0x020CFDB8, 0x0203BB88, 0x0203C260, 0x020CEF28, 0x020DFCD4, 0x020DE090, 0x0201DA94, 0x020E0384)   # what only shows
    ACTION = 0x02320400

    def command(self, routine, f, a, draws):
        """Run a routine of command (ACTIONS) for the Fight f and its battler a; returns what Fight.snapshot gives."""
        c = self.c
        for at in self.QUIET: c.hook(at, lambda c: None)
        c.hooks.pop(0x020FA4B8, None); c.hooks.pop(0x020DD38C, None)
        self.block(f.battlers)
        for slot, b in f.battlers.items():
            at = self.place(b, slot)
            c.write(at + 8, b.action); c.write(at + 0x7C, b.attack & 0xFFFF, 2); c.write(at + 0x84, b.thing); c.write(at + 0xB4, b.provoker & 0xFFFFFFFF)
            c.write(at + 5, b.changed, 1); c.write(at + 0xB8, 0 if b.guard is None else self.place(b.guard, b.guard.index))
            c.write(at + 0x10, b.actions); c.write(at + 0x34, b.old_target & 0xFFFF, 2)
            if b.kind == 1: c.write(at + 0x148, b.split)
            for h in (0, 1): c.write(at + 0x9A + h, b.struck[h], 1)
            if b.kind == 1: c.write(at + 0x138, b.stolen & 0xFFFF, 2)
        stock = self.PARTY + 0xBB8
        c.put(stock, b'\xff\xff\0\0' * 0x180)
        for i, (thing, count) in enumerate(f.stock.items()): c.put(stock + 4 * i, struct.pack('<hBB', thing, count, 0))
        if f.ground is not None:
            if not getattr(self, 'ground', 0):
                self.ground = self.alloc(0x40)
                c.put(self.ground, bytes(0x40))
                c.call(0x0201B6F0, self.ground)
            c.write(self.FIGHT + 0x2C, self.ground); c.write(self.BATTLE + 0xC, struct.unpack_from('<i', f.ground)[0])
        c.write(self.BATTLE + 8, int(f.forbidden)); c.write(self.BATTLE + 0x20, int(f.sure), 1); c.write(self.BATTLE + 0x21, int(f.certain), 1)
        c.write(self.BLOCK + 0xFB2, f.tries, 1)
        at = self.place(a, a.index)
        c.put(self.ACTION, bytes(0x40))
        c.write(self.ACTION + 0x20, at); c.write(self.FIGHT + 0x20, at)
        c.write(self.RECORD + 0x14, 0)
        c.put(0x02101E40 + 0x964, bytes(4))
        self.draws = draws
        c.write(self.RECORD + 0x18, 0)
        c.call(routine, self.ACTION, self.FIGHT)
        s16 = lambda v: v - 0x10000 if v & 0x8000 else v
        out = {}
        for slot, b in f.battlers.items():
            at = self.place(b, slot)
            v = self.seen(at, b)
            out[slot] = [v[0], v[1], s16(c.read(at + 0x36, 2)), v[3], v[4], v[6], c.read(at + 5, 1), s16(c.read(at + 0x7C, 2)),
                         s16(c.read(at + 0x164, 2)) if b.kind == 0 else (s16(c.read(at + 0x138, 2)), c.read(at + 0x148)),
                         self.numbers(at), [c.read(at + 0x9C + 4 * i) for i in range(6)], c.bytes(self.MEMBERS + slot * 0x300 + 0x20, 0x18) if slot < 4 else b'',
                         arm9.s32(c.read(at + 0xB4)), c.read(at + 0xB8) != 0, c.read(self.MEMBERS + slot * 0x300 + 0x42, 1) if slot < 4 else 0,
                         c.read(at + 8), arm9.s32(c.read(at + 0x10)), s16(c.read(at + 0x34, 2))]
        who = lambda at: next((slot for slot, b in f.battlers.items() if self.place(b, slot) == at), None)
        divider = who(c.read(self.FIGHT + 0x38))
        left = {}
        for i in range(0x180):
            thing, count, _ = struct.unpack('<hBB', c.bytes(stock + 4 * i, 4))
            if thing > 0 and count: left[thing] = count
        away = bool(c.read(self.FIGHT + 0x18, 1))
        told = [c.read(self.FIGHT + 0x290 + 4 * i) for i in range(c.read(self.FIGHT + 0x2B8))]
        return ({slot: arm9.s32(c.read(self.FIGHT + 0x58 + 4 * slot)) for slot in range(12)}, c.read(self.FIGHT + 4) == 4, divider,
                c.read(self.ACTION + 4), c.read(self.RECORD + 0x14), left, away, c.read(self.BLOCK + 0xFB2, 1), out,
                {slot: arm9.s32(c.read(self.FIGHT + 0x88 + 4 * slot)) for slot in range(12)}, told, c.read(self.FIGHT + 0x1C),
                who(c.read(self.FIGHT + 0x30)), who(c.read(self.FIGHT + 0x34)))

    def magic(self, routine, a, t, number, draws, sure=False, res=0):
        """Run 020E373C (damage) or 020E35B0 (mending) for caster and target in places 0 and 1 of two blocks of their own."""
        c = self.c
        A, B = 0x02300000, 0x02301000
        self.battler(A, a, a.index)
        if a is t: B = A
        else: self.battler(B, t, t.index)
        c.write(A + 8, a.action)
        c.put(B + 0x94, bytes(t.fresh)); c.put(self.BATTLE, bytes(0x30)); c.write(self.BATTLE + 0x21, int(sure), 1)
        c.put(self.FIGHT, bytes(0x100)); c.write(self.FIGHT + 0x58 + 4 * t.index, res); c.write(self.RECORD + 0x14, 0)
        c.hooks.pop(0x020FA4B8, None)
        row = c.call(0x02017A18, self.ITEMS, number)
        self.draws = draws
        c.call(routine, self.FIGHT + 0x58, A, B, row)
        return ([arm9.s32(c.read(self.FIGHT + 0x58 + 4 * i)) for i in range(12)], c.read(self.RECORD + 0x14), self.seen(A, a), self.seen(B, t))

    def magic_damage(self, a, t, number, count, draws, sure=False):
        c = self.c
        A, B = 0x02300000, 0x02301000
        self.battler(A, a, 0); self.battler(B, t, 1)
        c.put(B + 0x94, bytes(t.fresh)); c.put(self.BATTLE, bytes(0x30)); c.write(self.BATTLE + 0x21, int(sure), 1)
        c.hooks.pop(0x020FA4B8, None)
        self.draws = draws
        v = c.call(0x020FB4DC, 0x02302000, number, A, B, count)
        return v, self.seen(B, t)

    def throw(self, a, number, draws):
        c = self.c
        self.block({0: a})
        c.write(self.place(a, 0) + 0x84, number)
        self.draws = draws
        v = c.call(0x020F9DE4, 0x02302000, self.place(a, 0))
        return v, bool(c.call(0x020F9EC8, 0x02302000, self.place(a, 0)) & 0xFF)

    def terrain_pick(self, ground, draws, before=0):
        """Run 020E5F00 for the ground `ground` (a row number of geography.bbd, loaded by the program's own 0201B6F0)."""
        c = self.c
        if not getattr(self, 'ground', 0):
            self.ground = self.alloc(0x40)
            c.put(self.ground, bytes(0x40))
            c.call(0x0201B6F0, self.ground)
        self.block({})
        c.write(self.FIGHT + 0x2C, self.ground); c.write(self.BATTLE + 0xC, ground)
        c.write(self.FIGHT + 0x130, self.place(None, 0)); c.write(self.place(None, 0) + 0x7C, before, 2)
        self.draws = draws
        c.call(0x020E5F00, self.FIGHT + 0x110, self.FIGHT)
        return c.read(self.place(None, 0) + 0x7C, 2)

    def terrain(self, a, number, battlers, draws):
        c = self.c
        self.block(battlers)
        at = self.place(a, a.index)
        c.write(at + 0x7C, number, 2); c.write(self.RECORD + 0x14, 0)
        self.draws = draws
        c.call(0x020E22CC, self.FIGHT + 0x58, self.BLOCK, at)
        res = {slot: arm9.s32(c.read(self.FIGHT + 0x58 + 4 * slot)) for slot in range(12)}
        return res, c.read(self.RECORD + 0x14), {slot: self.seen(self.place(b, slot), b) for slot, b in battlers.items()}

    def strike(self, a, battlers, draws):
        """Run 020DD510 with the battlers {slot: Battler}; a is one of them. Returns (damage by slot, what each battler shows after, states laid)."""
        c = self.c
        self.block(battlers)
        c.write(self.FIGHT + 0x24, self.BLOCK)
        c.write(self.RECORD + 0x18, 0)
        laid = []
        c.hook(0x020FA4B8, lambda c: laid.append(arm9.s32(c.r[3])))
        self.draws = draws
        c.call(0x020DD510, self.FIGHT, self.place(a, a.index))
        res = {slot: arm9.s32(c.read(self.FIGHT + 0x58 + 4 * slot)) for slot in range(12)}
        return res, {slot: self.seen(self.place(b, slot), b)[:4] for slot, b in battlers.items()}, laid

    def blow(self, a, t, draws):
        """Run 020FD608 for attacker and target; returns what the program left behind, in the shape of `outcome`."""
        c = self.c
        A, B = 0x02300000, 0x02301000
        self.battler(A, a, 0); self.battler(B, t, 1)
        for at, b in ((A, a), (B, t)): c.write(at + 0xB8, 0 if b.guard is None else A if b.guard is a else B)
        c.write(self.RECORD + 0x18, 0)
        c.put(self.BATTLE, bytes(0x30))
        laid = []
        c.hook(0x020FA4B8, lambda c: laid.append(s32(c.r[3])))
        self.draws = draws
        v = c.call(0x020FD608, 0x02302000, A, B)
        out = [arm9.s32(v), c.read(A + 0x38), c.read(B + 0x38), c.read(A + 0x8C), [c.read(A + 0x9A, 1), c.read(A + 0x9B, 1)], laid, c.read(self.RECORD + 0x18)]
        if a.kind == 0:
            out.append(c.bytes(A + 0x400 + 0x2DC, 6))
            out.append([arm9.s32(c.read(A + 0x148)), arm9.s32(c.read(A + 0x14C)), c.read(A + 0x158, 1), c.read(A + 0x159, 1), arm9.s32(c.read(A + 0x150)), arm9.s32(c.read(A + 0x154))])
        return out


def s32(x):
    x &= 0xFFFFFFFF
    return x - 0x100000000 if x & 0x80000000 else x


def outcome(rule, a, t, v):
    out = [v, a.marks, t.marks, a.hits, a.struck, rule.laid, rule.most_hits]
    if a.kind == 0:
        s, f, h = a.slots or [0, 0], a.flags or [0, 0], a.shown or [0, 0]
        out.append(bytes(a.m[0x2DC:0x2E2]))
        out.append([s[0], s[1], f[0], f[1], h[0], h[1]])
    return out


def some_member(T, rnd, bows=0.15, harps=0.1):
    """A member made by chance, with the numbers the program would give it."""
    m = bytearray(MEMBER)
    m[0] = 1; m[0xE] = rnd.randrange(4); m[0xF] = rnd.randrange(1, 100)
    struct.pack_into('<i', m, 0xFC, rnd.randrange(23))
    for j in range(23): m[0x104 + j * 0x14] = rnd.randrange(1, 100)
    weapons, armour = sorted(T.weapons), sorted(T.armour)
    shields = [i for i in armour if T.armour[i][0] == 0]
    plain = [i for i in weapons if T.weapons[i][0] not in (7, 8, 16)]

    def pick(pool, none=0.25):
        x = rnd.random()
        return -99 if x < none / 2 else 0 if x < none else rnd.choice(pool)
    if rnd.random() < bows:
        hands = [rnd.choice([i for i in weapons if T.weapons[i][0] == 7]), rnd.choice([i for i in weapons if T.weapons[i][0] == 8])]
        if rnd.random() < 0.5: hands.reverse()
    elif rnd.random() < harps:
        hands = [rnd.choice([i for i in weapons if T.weapons[i][0] == 16]), rnd.choice([-99, 0, 0] + shields[:2] + plain[:3])]
        if rnd.random() < 0.5: hands.reverse()
    else:
        hands = [pick(plain + shields[:4] + weapons[:6]), pick(plain + shields[:4] + weapons[:6])]
    for o, v in zip((0x86, 0x8A, 0x8E, 0x92, 0x96), hands + [pick(armour), pick(armour), pick(armour)]):
        struct.pack_into('<hB', m, o, v, 0 if rnd.random() < 0.1 else 1)
    m[0x42] = rnd.choice([0, 0, 1])
    m[0x43] = rnd.choice([0, 0, 0, 0, 4, 0x10, 0x20, 0x24, 1, 2, 0x40])
    struct.pack_into('<i', m, 0x2E8, rnd.choice([0, 0, 0, 1, 5]))
    most = rnd.randrange(1, 9999)
    struct.pack_into('<ii', m, 0x18, rnd.randrange(0, most + 1), most)
    for k in range(8): m[0x20 + 2 * k] = rnd.randrange(100)
    for h in (0, 1): m[0x2DC + 3 * h] = rnd.randrange(1, 100); m[0x2DE + 3 * h] = rnd.choice([0, 5, 98, 99])
    return m


def check_members(bench, T, cases, seed=5):
    rnd, bad = random.Random(seed), 0
    for _ in range(cases):
        m = some_member(T, rnd)
        for k in range(10): m[0x38 + k] = rnd.randrange(100)
        bad += bench.member_numbers(m) != member_numbers(T, m)
    return bad


def check_experience(bench, T, cases, seed=9):
    rnd, bad, levels = random.Random(seed), 0, 0
    for _ in range(cases):
        m = bytearray(member_numbers(T, some_member(T, rnd)))
        if rnd.random() < 0.15: m[0xF] = rnd.choice([97, 98, 99])
        struct.pack_into('<i', m, 0x10, T.exp[m[0xF] - 1] + rnd.randrange(50))
        amount = rnd.choice([0, 5, 300, 20000, 500000, 9999999, rnd.randrange(100000)])
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        draw = lambda r: (lambda k: r.randrange(k) if k else r.getrandbits(32))
        bench.c.put(0x02300000, bytes(m)); bench.draws = draw(r1)
        gained = bench.c.call(0x0201763C, 0x02300000, amount)
        want = gain_experience(T, m, amount, draw(r2))
        bad += (bench.c.bytes(0x02300000, MEMBER), gained) != want
        levels += want[0][0xF] - m[0xF]
    return bad, levels


def check_blows(bench, T, cases, seed=7, show=0):
    rnd, bad, skipped, ways = random.Random(seed), 0, 0, {}
    monsters = sorted(T.monsters)
    marks_a = [0, 0, 0, 0x40000, 0x80000, 0x800, 0x40800]
    marks_t = [0, 0, 0, 0x2000000, 0x8000, 0x400000, 0x2008000]

    def some(attacker):
        if rnd.random() < 0.5:
            m = bytearray(member_numbers(T, some_member(T, rnd)))
            return Battler(T, 0, m, rnd.choice(marks_a if attacker else marks_t), rnd.choice([0, 0, 4]) if attacker else 0)
        return Battler(T, 1, T.monsters[rnd.choice(monsters)], rnd.choice(marks_a if attacker else marks_t), rnd.choice([0, 0, 4]) if attacker else 0,
                       states=rnd.choice([0, 0, 0, 4, 0x10, 0x20]))
    for n in range(cases):
        a, t = some(True), some(False)
        t.guard = rnd.choice([None, a, t])
        ways[a.way()] = ways.get(a.way(), 0) + 1
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        got = bench.blow(a, t, lambda k: r1.randrange(k) if k else 0)
        rule = Blow(lambda k: r2.randrange(k))
        want = outcome(rule, a, t, rule.blow(a, t))
        if got != want:
            bad += 1
            if bad <= show: print('case', n, a.way(), a.kind, t.kind, '\n  program', got, '\n  rule   ', want)
    return bad, skipped, ways


def check_states(bench, T, cases, seed=11):
    rnd, bad = random.Random(seed), 0
    monsters = sorted(T.monsters)

    def some():
        if rnd.random() < 0.5:
            b = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))), rnd.choice([0, 2, 0x20000, 0x20002, 0x7FFFFFFF]))
            if rnd.random() < 0.2: b.m[0x41] = 0                # a mind of 0
        else:
            b = Battler(T, 1, T.monsters[rnd.choice(monsters)], rnd.choice([0, 2, 0x20000, 0x7FFFFFFF]), states=rnd.choice([0, 0, 4, 0x10, 0x20]))
        for i in range(1, 6): b.set_st(i, rnd.choice([0, 0, 1, 2, 3, 8]) if i != 1 else rnd.choice([0, 0, 1, 2, 4, 8]))
        return b
    for _ in range(cases):
        a, t = some(), some()
        states = rnd.choice([1 << rnd.randrange(11), rnd.randrange(0x800), 0x1FF])
        immune, gradual = rnd.choice([0, 0, rnd.randrange(0x800)]), rnd.choice([0, 1])
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        got = bench.lay_state(a, t, states, immune, gradual, lambda k: r1.randrange(k) if k else 0)
        lay_state(a, t, states, immune, gradual, lambda k: r2.randrange(k))
        want = [t.marks, t.marks2, 0, t.targets, bytes(t.st(i) for i in range(6)), t.fresh, t.get_hp()[0]]
        bad += got != want
    return bad


def check_souleater(bench, T, cases, seed=15):
    rnd, bad = random.Random(seed), 0
    for _ in range(cases):
        if rnd.random() < 0.7:
            a = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))))
            if rnd.random() < 0.2: a.set_hp(rnd.choice([0, 1, 4, 5, 6]))
        else:
            a = Battler(T, 1, T.monsters[rnd.choice(sorted(T.monsters))])
        slot = rnd.randrange(4) if a.kind == 0 else rnd.randrange(4, 10)
        c = bench.c
        c.put(bench.FIGHT, bytes(0x100))
        bench.battler(bench.place(a, slot), a, slot, bench.MEMBERS + slot * 0x300)
        c.call(0x020E25AC, bench.FIGHT + 0x58, bench.place(a, slot))
        got = (arm9.s32(c.read(bench.FIGHT + 0x58 + 4 * slot)), bench.seen(bench.place(a, slot), a)[6])
        want = (souleater_cost(a), a.get_hp()[0])
        bad += got != want
    return bad


def check_steal_and_running(bench, T, cases, seed=17):
    rnd, bad, got_away = random.Random(seed), [0, 0, 0], 0
    monsters = sorted(T.monsters)
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    for _ in range(cases):
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        thief = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))))
        if rnd.random() < 0.3: thief.m[0x104 + thief.job * 0x14] = rnd.choice([30, 31, 70, 71, 98, 99])
        t = Battler(T, 1, T.monsters[rnd.choice(monsters)])
        bad[0] += bench.steal(thief, t, draw(r1)) != steal(thief, t, draw(r2))
        battlers = {}
        for slot in rnd.sample(range(10), rnd.randrange(1, 8)):
            if slot < 4:
                m = some_member(T, rnd); m[0xF] = rnd.choice([1, 5, 20, 40, 99, rnd.randrange(1, 100)])
                b = Battler(T, 0, bytearray(member_numbers(T, m)))
            else:
                b = Battler(T, 1, T.monsters[rnd.choice(monsters)], states=rnd.choice([0, 0, 0, 1, 2, 4]))
            battlers[slot] = b
        tries = rnd.choice([0, 0, 1, 2, 3, 4, 9])
        members = [x for x in battlers if x < 4]
        use_flee = bool(members) and rnd.random() < 0.5
        thief = battlers[rnd.choice(members)] if use_flee else None
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        got = bench.run_away(battlers, tries, draw(r1), thief)
        want = run_away([b.level for x, b in battlers.items() if x < 4], [b.level for x, b in battlers.items() if x >= 4 and b.standing()], tries, draw(r2),
                        (thief.level, thief.job_level()) if use_flee else None)
        bad[2 if use_flee else 1] += got != want
        got_away += want[0]
    return bad, got_away


def check_throw_and_terrain(bench, T, cases, seed=19, show=0):
    rnd, bad, kills = random.Random(seed), [0, 0, 0], 0
    monsters, weapons = sorted(T.monsters), sorted(T.weapons)
    grounds = T.game.rows('geography')
    attacks = sorted({p[0] for g in grounds for p in struct.iter_unpack('<hh', g[4:44]) if p[0] > 0})
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    for n in range(cases):
        a = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))))
        if rnd.random() < 0.3: a.m[0x104 + a.job * 0x14] = rnd.choice([1, 19, 20, 98, 99])
        number = rnd.choice(weapons) if rnd.random() < 0.95 else 1
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        d2 = draw(r2)
        bad[0] += bench.throw(a, number, draw(r1)) != (throw_damage(a, number, d2), throw_hits(a, d2))
        g = rnd.choice(grounds)
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        want = terrain_pick(g, draw(r2))
        bad[1] += bench.terrain_pick(struct.unpack_from('<i', g)[0], draw(r1), 0x7777) != (0x7777 if want is None else want)
        battlers = {}
        for slot in rnd.sample(range(10), rnd.randrange(2, 6)):
            if slot < 4: b = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))))
            else: b = Battler(T, 1, T.monsters[rnd.choice(monsters)], states=rnd.choice([0, 0, 0, 1, 2, 4, 0x20]))
            if rnd.random() < 0.3: b.set_hp(rnd.randrange(1, 40))
            b.marks = rnd.choice([0, 0, 8, 0x200, 0x208])
            battlers[slot] = b
        slots = sorted(battlers)
        members = [x for x in slots if x < 4]
        a = battlers[rnd.choice(members) if members and rnd.random() < 0.8 else rnd.choice(slots)]
        if a.kind == 1: a.m_for_job = None
        picked = rnd.sample(slots, rnd.randrange(1, len(slots) + 1))
        a.targets = picked + [-1] * (12 - len(picked))
        number = rnd.choice(attacks)
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        if a.kind == 1: continue                                # the routine reads a member's job level: members only
        got = bench.terrain(a, number, battlers, draw(r1))
        res, record = terrain(a, number, battlers, draw(r2))
        want = ({slot: res.get(slot, 0) for slot in range(12)}, record,
                {slot: [b.marks, bytes(b.st(i) for i in range(6)), b.get_hp()[0]] for slot, b in battlers.items()})
        got = (got[0], got[1], {slot: [v[0], v[4], v[6]] for slot, v in got[2].items()})
        kills += number in (0x196A, 0x196D)
        if got != want:
            bad[2] += 1
            if bad[2] <= show: print('case', n, hex(number), '\n  program', got, '\n  rule   ', want)
    return bad, kills


def some_fighter(T, rnd, monsters, member=None):
    """A battler made at random, with states now and then."""
    if member if member is not None else rnd.random() < 0.5:
        b = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))))
        b.set_st(0, rnd.choice([0, 0, 0, 0, 0x20, 0x10, 4, 0x80, 0x40]))
        if rnd.random() < 0.2: b.m[0x104 + b.job * 0x14] = rnd.choice([1, 50, 98, 99])
    else:
        b = Battler(T, 1, T.monsters[rnd.choice(monsters)], states=rnd.choice([0, 0, 0, 0, 0x20, 0x10, 4, 0x40]))
    if rnd.random() < 0.3: b.set_hp(rnd.randrange(1, 300))
    return b


def check_magic(bench, T, cases, seed=29, show=0):
    rnd, bad, kinds = random.Random(seed), 0, {}
    monsters = sorted(T.monsters)
    spells = [n for n, r in T.things[3].items() if r[0x2D] == 0]
    special = [4105, 4110, 4119, 6004, 4221]
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    for n in range(cases):
        a, t = some_fighter(T, rnd, monsters), some_fighter(T, rnd, monsters)
        number = rnd.choice(special if rnd.random() < 0.35 else spells)
        t.fresh = [rnd.choice([0, 0, 0x40]), rnd.choice([0, 0, 8])]
        t.set_st(2, rnd.randrange(3))
        count, sure = rnd.choice([1, 1, 2, 3, 6]), rnd.random() < 0.05
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        got = bench.magic_damage(a, t, number, count, draw(r1), sure)
        v = magic_damage(a, t, number, count, draw(r2), sure)
        want = (u32(v), [t.marks, t.marks2, bytes(t.st(i) for i in range(6)), list(t.fresh), t.get_hp()[0]])
        got = (got[0], [got[1][0], got[1][1], got[1][4], got[1][5], got[1][6]])
        kinds[number in special] = kinds.get(number in special, 0) + 1
        if got != want:
            bad += 1
            if bad <= show: print('case', n, number, a.kind, t.kind, count, '\n  program', got, '\n  rule   ', want)
    return bad, kinds


def check_spells(bench, T, cases, seed=31, show=0):
    """The classes of magic whole: damage (020E373C) and mending (020E35B0), on one target."""
    rnd, bad, kinds = random.Random(seed), [0, 0], [0, 0]
    monsters = sorted(T.monsters)
    spells = [[n for n, r in T.things[3].items() if r[0x2D] == k] for k in (0, 1)]
    dark = [i for i, r in T.monsters.items() if struct.unpack_from('<H', r, 0x38)[0] & 0x400]
    undead = [i for i, r in T.monsters.items() if struct.unpack_from('<H', r, 0x40)[0] & 1]
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    shape = lambda b: [b.marks, b.marks2, list(b.targets), bytes(b.st(i) for i in range(6)), list(b.fresh), b.get_hp()[0]]
    for n in range(cases):
        for k in (0, 1):
            a = some_fighter(T, rnd, monsters)
            t = some_fighter(T, rnd, dark + undead if rnd.random() < 0.3 else monsters, member=None if rnd.random() < 0.7 else a.kind == 0)
            number = rnd.choice(spells[k]) if rnd.random() < 0.8 else rnd.choice([[4124, 4105, 4110], [4020, 4005, 4006, 4018, 4023, 6003]][k])
            a.index, t.index = (rnd.choice([0, 1, 2, 3]), rnd.choice([4, 5, 9])) if rnd.random() < 0.9 else (4, 4)
            if a.index == t.index: t = a
            a.targets = [t.index] + [rnd.choice([-1, -1, 6, 7]) for _ in range(11)]
            a.action = rnd.choice([5, 7])
            if a.kind == 0 and rnd.random() < 0.3: struct.pack_into('<h', a.m, 0x114 + a.job * 0x14 + 2 * rnd.randrange(2), 28)
            t.marks = rnd.choice([0, 0, 0x20000, 0x80, 0x208]); t.marks2 = rnd.choice([0, 0, 0x20])
            t.fresh = [rnd.choice([0, 0, 0x40, 0x14]), rnd.choice([0, 0, 8])]
            t.set_st(1, rnd.choice([0, 0, 1, 2, 4, 8, 15])); t.set_st(2, rnd.randrange(3)); t.set_st(3, rnd.randrange(4))
            if rnd.random() < 0.25: t.set_st(0, t.st(0) | rnd.choice([1, 2])); t.set_hp(0)
            before, sure = rnd.choice([0, 0, 0, 5]) if k else 0, rnd.random() < 0.05
            seed2 = rnd.getrandbits(32)
            r1, r2 = random.Random(seed2), random.Random(seed2)
            got = bench.magic((0x020E373C, 0x020E35B0)[k], a, t, number, draw(r1), sure, before)
            m = Magic(draw(r2), sure)
            m.res[t.index] = before
            (m.damage, m.mend)[k](a, t, number)
            want = ([m.res.get(i, 0) for i in range(12)], m.record, shape(a), shape(t))
            got = (got[0], got[1]) + tuple([v[0], v[1], v[3], v[4], v[5], v[6]] for v in got[2:])
            kinds[k] += 1
            if got != want:
                bad[k] += 1
                if sum(bad) <= show: print('case', n, number, 'kinds', a.kind, t.kind, a is t, '\n  program', got, '\n  rule   ', want)
    return bad, kinds


def check_casts(bench, T, cases, seed=37, show=0, things=False):
    """A spell on all its targets (020E3AF0): every class, what lasts, the spell sent back. With things: a thing used (020E2F24)."""
    rnd, bad, sent, by_class = random.Random(seed), 0, 0, [0, 0, 0, 0]
    stock = sorted(T.things[0])
    monsters = sorted(T.monsters)
    spells = sorted(T.things[3])
    undead = [i for i, r in T.monsters.items() if struct.unpack_from('<H', r, 0x40)[0] & 1]
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    shape = lambda b: [b.marks, b.marks2, list(b.targets), bytes(b.st(i) for i in range(6)), list(b.fresh), b.get_hp()[0], list(b.lasts), list(b.order),
                       b.sent_to, b.numbers(), bytes(b.m[0x20:0x38]) if b.kind == 0 else b'']
    for n in range(cases):
        battlers = {}
        for slot in rnd.sample(range(4), rnd.randrange(1, 5)) + rnd.sample(range(4, 10), rnd.randrange(1, 5)):
            b = some_fighter(T, rnd, undead if rnd.random() < 0.2 else monsters, member=slot < 4)
            b.marks = rnd.choice([0, 0, 0, 0x20000, 0x80, 0x208, 0x40000, 0x8000000])
            b.marks2 = rnd.choice([0, 0, 0, 0x40, 0x40, 0x20, 0x3F, 1, 2, 0x18])
            b.fresh = [rnd.choice([0, 0, 0, 0x40, 0x2B]), rnd.choice([0, 0, 0, 8, 7])]
            b.set_st(1, rnd.choice([0, 0, 0, 1, 2, 4, 8])); b.set_st(2, rnd.randrange(3))
            if rnd.random() < 0.2: b.set_st(0, b.st(0) | rnd.choice([1, 2])); b.set_hp(0)
            b.lasts = [rnd.randrange(4) for _ in range(6)]; b.order = [rnd.choice([0, 1, 2, 8]) for _ in range(7)]
            b.thing = rnd.choice([0, 0, 5001, 5010, 5006, 1001])
            battlers[slot] = b
        slots = sorted(battlers)
        a = battlers[rnd.choice(slots)]
        a.action = rnd.choice([5, 5, 6, 7])
        if a.kind == 0 and rnd.random() < 0.2: struct.pack_into('<h', a.m, 0x114 + a.job * 0x14, 28)
        number = rnd.choice(spells) if rnd.random() < 0.6 else rnd.choice([4015, 4018, 4208, 6001, 6002, 6005, 4021, 4115, 4114, 4123, 4008, 4010, 4020, 4022])
        picked = rnd.sample(slots, rnd.randrange(1, len(slots) + 1))
        a.targets = picked + [-1] * (12 - len(picked))
        rnd.shuffle(a.targets)
        sure, forbidden, back = rnd.random() < 0.05, rnd.random() < 0.2, rnd.random() < 0.9
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        if things:
            a.thing, a.action, a.attack = rnd.choice(stock), 7, number
            if rnd.random() < 0.3: a.thing = rnd.choice([5001, 5002, 5010, 5011, 5007, 5008, 5112])
            for b in battlers.values():
                if b.kind == 0 and rnd.random() < 0.5: b.m[0x20] = 0
        summon = rnd.random() < 0.15
        got = bench.cast(a, battlers, number, draw(r1), sure, forbidden, back, things, summon)
        m = Magic(draw(r2), sure, forbidden, back)
        m.summon = summon
        if things:
            m.use(a, battlers)
            number = max(struct.unpack_from('<h', T.things[0][a.thing], 0x14)[0], 0) or 4010
        else: m.cast(a, battlers, number)
        want = ([m.res.get(i, 0) for i in range(12)], m.record, {slot: shape(b) for slot, b in battlers.items()})
        by_class[T.things[3][number][0x2D]] += 1
        sent += any(b.sent_to for b in battlers.values())
        if got != want:
            bad += 1
            if bad <= show:
                print('case', n, number, 'caster', a.index, a.targets)
                for x, y in zip(got[:2], want[:2]):
                    if x != y: print('   program', x, '\n   rule   ', y)
                for slot in got[2]:
                    for k, (x, y) in enumerate(zip(got[2][slot], want[2][slot])):
                        if x != y: print('  ', slot, k, 'program', x, '\n        rule   ', y)
    return bad, sent, by_class


def check_monsters(bench, T, cases, seed=47, show=0):
    """How a monster chooses (020D3A70) and what it then does (020E5774), on battles made at random."""
    rnd, bad, kinds = random.Random(seed), [0, 0], {}
    monsters = sorted(T.monsters)
    special = [i for i, r in T.monsters.items() if struct.unpack_from('<h', r, 0x44)[0] or struct.unpack_from('<h', r, 0x4C)[0]]
    knights = lambda m: struct.pack_into('<h', m.m, 0x114 + m.job * 0x14, 10)
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    for n in range(cases):
        m = Battler(T, 1, T.monsters[rnd.choice(special if rnd.random() < 0.8 else monsters)], states=rnd.choice([0, 0, 0, 0, 4, 8, 0x10]))
        m.split, m.marks, m.marks2 = rnd.choice([0, 0, 0, 2, 1]), rnd.choice([0, 0x800, 0x808]), rnd.choice([0, 0, 1, 2, 0x40, 0x43])
        m.action, m.attack = rnd.choice([0, 1, 2, 3]), rnd.choice([0, 4101, 6601])
        if rnd.random() < 0.6: m.set_hp(rnd.randrange(1, m.get_hp()[1] + 1))
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        got = bench.choice(m, draw(r1))
        monster_choice(m, draw(r2))
        want = (m.action, m.attack, m.marks, m.split)
        if got != want:
            bad[0] += 1
            if sum(bad) <= show: print('choice, case', n, struct.unpack_from('<h', m.row, 8)[0], 'program', got, 'rule', want)
        # the action itself, in a battle
        battlers = {}
        slots = rnd.sample(range(4), rnd.randrange(1, 5)) + rnd.sample(range(4, 10), rnd.randrange(1, 5))
        for slot in slots:
            b = some_fighter(T, rnd, special if rnd.random() < 0.5 else monsters, member=slot < 4)
            b.set_st(1, rnd.choice([0, 0, 0, 0, 1, 2, 4])); b.set_st(3, rnd.randrange(4)); b.set_st(5, rnd.randrange(4))
            if rnd.random() < 0.3: b.set_hp(rnd.randrange(1, 60))
            if rnd.random() < 0.3: b.set_st(0, b.st(0) | 0x80)
            if rnd.random() < 0.1: b.set_st(0, b.st(0) | 1); b.set_hp(0)
            b.marks = rnd.choice([0, 0, 0, 0x8000, 0x8000, 0x40000, 0x2000000, 2, 0x20000] if slot < 4 else [0, 0, 0, 0x800, 0x2000000, 0x208])   # a monster never has a member's marks
            b.marks2 = rnd.choice([0, 0, 0, 0x40, 3, 0x20])
            b.provoker = rnd.choice(slots)
            b.struck = [0, 0]
            if slot < 4 and rnd.random() < 0.5: knights(b)
            if slot >= 4: b.split = rnd.choice([0, 0, 1, 2])
            battlers[slot] = b
        a = battlers[rnd.choice([x for x in slots if x >= 4])]
        if rnd.random() < 0.8: a.set_st(0, a.st(0) & ~3); a.set_st(1, a.st(1) & ~3)
        seed2 = rnd.getrandbits(32)
        r0 = random.Random(seed2)
        monster_choice(a, draw(r0))                        # what it would choose; or something set by hand
        if rnd.random() < 0.3:
            a.action = rnd.choice([1, 2, 3])
            a.attack = rnd.choice([x for x in T.specials if x in T.things[3]]) if a.action == 2 else rnd.choice([4101, 4115, 4015, 4005, 4008, 4020, 4001, 4123, 4107]) if a.action == 3 else 0
        a.targets = [rnd.choice(slots + [-1])] + [-1] * 11
        f = Fight(T, battlers)
        f.shown = 0
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        kind = a.action
        got = bench.command(0x020E5774, f, a, draw(r1))
        f.monster_act(a, draw(r2))
        want = f.snapshot()
        kinds[kind, a.action] = kinds.get((kind, a.action), 0) + 1
        if got != want:
            bad[1] += 1
            if sum(bad) <= show:
                print('action, case', n, 'monster at', a.index, 'kind', kind, 'attack', a.attack)
                for x, y in zip(got[:8] + got[9:], want[:8] + want[9:]):
                    if x != y: print('   program', x, '\n   rule   ', y)
                for slot in got[8]:
                    for k, (x, y) in enumerate(zip(got[8][slot], want[8][slot])):
                        if x != y: print('  ', slot, k, 'program', x, '\n        rule   ', y)
    return bad, kinds


def check_turn_order(bench, T, cases, seed=43, show=0):
    rnd, bad, first = random.Random(seed), 0, 0
    monsters, spells, things = sorted(T.monsters), sorted(T.things[3]), sorted(T.things[0])
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    for n in range(cases):
        battlers = {}
        for slot in rnd.sample(range(4), rnd.randrange(1, 5)) + rnd.sample(range(4, 10), rnd.randrange(1, 7)):
            b = some_fighter(T, rnd, monsters, member=slot < 4)
            if rnd.random() < 0.15: b.set_st(0, b.st(0) | 1)
            b.action = rnd.choice([1, 1, 1, 3, 5, 7, 12, 13, 20, 23, 8])
            b.attack = rnd.choice([0, 0] + spells)
            b.thing = rnd.choice([0, 0] + things + sorted(T.weapons)[:5])
            battlers[slot] = b
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        got, want = bench.turn_order(battlers, draw(r1)), turn_order(battlers, draw(r2))
        first += battlers[want[0]].kind == 0 and battlers[want[0]].action in FIRST
        if got != want:
            bad += 1
            if bad <= show: print('case', n, '\n  program', got, '\n  rule   ', want)
    return bad, first


def check_turn_start(bench, T, cases, seed=41, show=0):
    rnd, bad = random.Random(seed), 0
    monsters = sorted(T.monsters)
    for n in range(cases):
        battlers = {}
        for slot in rnd.sample(range(4), rnd.randrange(1, 5)) + rnd.sample(range(4, 10), rnd.randrange(1, 5)):
            b = some_fighter(T, rnd, monsters, member=slot < 4)
            b.marks, b.marks2 = rnd.getrandbits(32), rnd.choice([0, 1, 2, 4, 8, 0x10, 0x20, 0x40, 0x7F, rnd.getrandbits(7)])
            b.lasts = [rnd.choice([0, 1, 1, 2, 5]) for _ in range(6)]
            if rnd.random() < 0.2: b.set_st(0, b.st(0) | rnd.choice([1, 2]))
            b.targets = [rnd.choice([-1, 4, 0]) for _ in range(12)]
            if slot >= 4: b.split, b.actions = rnd.choice([0, 0, 2, 4, 6]), 99
            if slot < 4 and rnd.random() < 0.5:                 # numbers that magic raised before: they must not pile up
                struct.pack_into('<i', b.m, 0x6C, 500); b.m[0x3F] = 90
            battlers[slot] = b
        got = bench.turn_start(battlers)
        for b in battlers.values(): turn_start(b)
        want = {slot: [b.marks, b.marks2, list(b.targets), list(b.lasts), b.changed, b.numbers(), (b.split, b.actions) if slot >= 4 else None]
                for slot, b in battlers.items()}
        if got != want:
            bad += 1
            if bad <= show:
                for slot in got:
                    for k, (x, y) in enumerate(zip(got[slot], want[slot])):
                        if x != y: print('case', n, 'place', slot, k, 'program', x if k else hex(x), '\n        rule   ', y if k else hex(y))
    return bad


def check_commands(bench, T, cases, seed=23, show=0):
    """Whole routines of command: the program's against Fight's, on battles made at random."""
    rnd = random.Random(seed)
    monsters, weapons = sorted(T.monsters), sorted(T.weapons)
    dividers = [i for i, r in T.monsters.items() if struct.unpack_from('<h', r, 0x1A)[0]]
    harps = [i for i, w in T.weapons.items() if w[0] == 16]
    spells, things = sorted(T.things[3]), [n for n in sorted(T.things[0]) if n not in (5013, 5014)]   # Magic Key and Gysahl Greens have no row of show: not for battle
    summons = [n for n in spells if T.things[3][n][0] == 2 and n + 20 in T.things[3] and n - 10 not in T.things[3]]
    grounds = T.game.rows('geography')
    routines = {'Throw': 0x020E68B8, 'Boost': 0x020E7894, 'Terrain': 0x020E61C0, 'Steal': 0x020E9A38, 'Run Away': 0x020EABF8, 'Flee': 0x020E9E70,
                'Attack': 0x020EBDE0, 'Land': 0x020E84B0, 'Study': 0x020E8C9C, 'Gauge': 0x020E89B8, 'Sing': 0x020E5D38,
                'Magic': 0x020EA838, 'Summon': 0x020EA838, 'Item': 0x020EA0A0, 'Guard': 0x020EAB84, 'Defend': 0x020E8FF0, 'Retaliate': 0x020E9260,
                'Provoke': 0x020E7210, 'Barrage': 0x020E6B88, 'Line': 0x020E5A0C, 'Souleater': 0x020E7E60}
    bad, seen = {k: 0 for k in routines}, {k: 0 for k in routines}
    draw = lambda r: (lambda k: r.randrange(k) if k else 0)
    for n in range(cases):
        for name, routine in routines.items():
            battlers = {}
            slots = rnd.sample(range(4), rnd.randrange(1, 5)) + rnd.sample(range(4, 10), rnd.randrange(1, 3 if rnd.random() < 0.4 else 5))
            for slot in slots:
                if slot < 4:
                    b = Battler(T, 0, bytearray(member_numbers(T, some_member(T, rnd))))
                    b.set_st(0, rnd.choice([0, 0, 0, 0, 1, 2, 4, 0x10, 0x80]))
                else:
                    b = Battler(T, 1, T.monsters[rnd.choice(dividers if rnd.random() < 0.3 else monsters)], states=rnd.choice([0, 0, 0, 1, 2, 4, 0x10]))
                b.set_st(1, rnd.choice([0, 0, 0, 1, 2, 4, 6])); b.set_st(3, rnd.randrange(4)); b.set_st(5, rnd.randrange(4))
                if rnd.random() < 0.3: b.set_hp(rnd.randrange(1, 60))
                b.marks = rnd.choice([0, 0, 0, 8, 0x200, 0x80, 0x40000, 0x2000000])
                b.marks2 = rnd.choice([0, 0, 0x200, 0x800, 0xA00])
                b.struck = [rnd.randrange(2), rnd.randrange(2)]
                b.times = rnd.choice([0, 0, 1, 2, 3])
                b.provoker = rnd.choice(slots)
                if b.kind == 1 and rnd.random() < 0.2: b.stolen = rnd.choice([1, 2, 5, -2])
                battlers[slot] = b
            a = battlers[rnd.choice([x for x in slots if x < 4])]
            if rnd.random() < 0.85: a.set_st(0, a.st(0) & ~4)
            if rnd.random() < 0.3: a.m[0x104 + a.job * 0x14] = rnd.choice([1, 20, 30, 31, 70, 71, 98, 99])
            foes = [x for x in slots if x >= 4]
            a.targets = [rnd.choice(foes if rnd.random() < 0.9 else slots)] + [-1] * 11
            if name == 'Throw' and rnd.random() < 0.05: a.targets[0] = rnd.choice([-1, 11])
            if name == 'Steal': a.targets[0] = rnd.choice(foes)
            a.thing, a.action = rnd.choice(weapons), {'Throw': 22, 'Flee': 9, 'Land': 17, 'Attack': rnd.choice([1, 1, 10, 11, 25]), 'Magic': 5, 'Summon': 6, 'Item': 7}.get(name, 0)
            if name in ('Magic', 'Summon', 'Item'):
                picked = rnd.sample(slots, rnd.randrange(1, len(slots) + 1))
                a.targets = picked + [-1] * (12 - len(picked))
                a.attack = rnd.choice(summons) if name == 'Summon' else rnd.choice(spells + [4005, 4201, 4008, 4008])
                if name == 'Item': a.thing = rnd.choice(things)
                if rnd.random() < 0.15: a.set_st(0, a.st(0) | rnd.choice([4, 8]))
                if rnd.random() < 0.3: a.job = 20; struct.pack_into('<i', a.m, 0xFC, 20)
                for k in range(8): a.m[0x20 + 2 * k] = rnd.choice([0, 1, 5]); a.m[0x21 + 2 * k] = rnd.choice([0, 5, 9])
                for b in battlers.values(): b.marks2 = rnd.choice([0, 0, 0, 0x40, 0x20, 3])
            if name in ('Study', 'Gauge'): a.targets[0] = rnd.choice(slots)
            if name == 'Sing' and rnd.random() < 0.7:
                struct.pack_into('<hB', a.m, rnd.choice([0x86, 0x8A]), rnd.choice(harps), rnd.choice([1, 1, 1, 0]))
            if name == 'Provoke':
                for b in battlers.values(): b.guard = rnd.choice([None, a])
            if name in ('Barrage', 'Souleater'):
                battlers[rnd.choice(foes)].set_st(0, 0)
                for b in battlers.values(): b.struck = [0, 0]
                if name == 'Souleater': a.targets = rnd.sample(slots, rnd.randrange(1, len(slots) + 1)); a.targets += [-1] * (12 - len(a.targets))
            if name in ('Attack', 'Land'):
                if rnd.random() < 0.2: a.targets[0] = rnd.choice([-1, 11])
                if name == 'Land':
                    a.marks |= 0x40000
                    battlers[rnd.choice(foes)].set_st(0, 0)        # the battle is over before nobody stands
                for b in battlers.values(): b.struck = [0, 0]
            stock = {rnd.choice(weapons): rnd.randrange(1, 100) for _ in range(rnd.randrange(0, 5))}
            if rnd.random() < 0.8: stock[a.thing] = rnd.choice([1, 1, 2, 50, 99])
            if name == 'Item': stock[a.thing] = rnd.choice([1, 2, 99])
            f = Fight(T, battlers, stock, rnd.choice(grounds), forbidden=rnd.random() < 0.1, sure=rnd.random() < 0.1, tries=rnd.choice([0, 0, 1, 2, 3]))
            seed2 = rnd.getrandbits(32)
            r1, r2 = random.Random(seed2), random.Random(seed2)
            got = bench.command(routine, f, a, draw(r1))
            getattr(f, {'Run Away': 'run', 'Summon': 'magic'}.get(name, name.lower()))(*([a, draw(r2)] if name not in ('Boost', 'Study', 'Gauge', 'Guard', 'Defend', 'Retaliate', 'Line') else [a]))
            want = f.snapshot()
            seen[name] += 1
            if got != want:
                bad[name] += 1
                if sum(bad.values()) <= show:
                    print('case', n, name, 'actor', a.index, 'spell', a.attack, 'thing', a.thing, 'job', a.job if a.kind == 0 else None, a.targets)
                    for x, y in zip(got[:8] + got[9:], want[:8] + want[9:]):
                        if x != y: print('   program', x, '\n   rule   ', y)
                    for slot in got[8]:
                        if got[8][slot] != want[8][slot]: print('  ', slot, 'program', got[8][slot], '\n      rule   ', want[8][slot])
    return bad, seen


def check_strikes(bench, T, cases, seed=13, show=0):
    rnd, bad, drained = random.Random(seed), 0, 0
    monsters = sorted(T.monsters)
    drains = [i for i, w in T.weapons.items() if struct.unpack_from('<H', w, 0x30)[0] & 4]
    undead = [i for i, r in T.monsters.items() if struct.unpack_from('<H', r, 0x40)[0] & 1]
    marks_a = [0, 0, 0, 0x40000, 0x80000, 0x800000, 0x10000000, 0x8000, 0x808000, 0x8000000]
    marks_t = [0, 0, 0, 1, 2, 0x20000001, 0x20000, 0x10000000, 0x8000000, 0x20003]
    for n in range(cases):
        battlers = {}
        for slot in rnd.sample(range(10), rnd.randrange(2, 6)):
            if slot < 4:
                m = some_member(T, rnd)
                if rnd.random() < 0.3:                          # a weapon that drains
                    struct.pack_into('<hB', m, rnd.choice([0x86, 0x8A]), rnd.choice(drains), 1)
                b = Battler(T, 0, bytearray(member_numbers(T, m)))
            else:
                b = Battler(T, 1, T.monsters[rnd.choice(undead if rnd.random() < 0.3 else monsters)], states=rnd.choice([0, 0, 0, 1, 2, 4, 0x20]))
            b.set_st(1, rnd.choice([0, 0, 2, 4, 6]))
            battlers[slot] = b
        slots = sorted(battlers)
        members = [x for x in slots if x < 4]
        a_slot = rnd.choice(members) if members and rnd.random() < 0.7 else rnd.choice(slots)
        a = battlers[a_slot]
        for slot, b in battlers.items():
            b.marks = rnd.choice(marks_t) if b is not a else rnd.choice(marks_a)
            b.marks2 = rnd.choice([0, 0, 0x20]) if b is not a else rnd.choice([0, 0, 4])
        if a.kind == 1 and a.marks & 0x40000: a.marks = 0       # that mark reads a member's job level: members only
        a.times = rnd.choice([0, 0, 0, 1, 2])
        picked = rnd.sample(slots, rnd.randrange(1, len(slots) + 1))
        if rnd.random() < 0.6 and a_slot in picked and len(picked) > 1: picked.remove(a_slot)
        a.targets = picked + [-1] * (12 - len(picked))
        if rnd.random() < 0.2: a.targets[rnd.randrange(len(picked), 12)] = 11   # a number nobody has
        seed2 = rnd.getrandbits(32)
        r1, r2 = random.Random(seed2), random.Random(seed2)
        start = list(a.targets)
        got = bench.strike(a, battlers, lambda k: r1.randrange(k) if k else 0)
        rule = Strike(lambda k: r2.randrange(k))
        res = rule.strike(a, battlers)
        want = ({slot: res.get(slot, 0) for slot in range(12)}, {slot: [b.marks, b.marks2, b.hits, b.targets] for slot, b in battlers.items()}, rule.laid)
        drained += a.targets != start
        if got != want:
            bad += 1
            if bad <= show: print('case', n, 'attacker', a_slot, a.kind, hex(a.marks), '\n  program', got, '\n  rule   ', want)
    return bad, drained


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('rom')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--cases', type=int, default=500)
    ap.add_argument('--show', type=int, default=3, help='how many differing cases to print')
    ap.add_argument('--blow', nargs='+', type=int, metavar='N', help='JOB LEVEL MONSTER [RIGHT LEFT HEAD BODY ARMS]: a blow tried 1,000 times')
    ap.add_argument('--member', nargs='+', type=int)
    a = ap.parse_args()
    game = ff3_nds.Game(a.rom)
    T = Tables(game)
    if a.member:
        job, level, *things = a.member
        m = bytearray(MEMBER)
        m[0xF] = level
        struct.pack_into('<i', m, 0xFC, job)
        for o, v in zip((0x86, 0x8A, 0x8E, 0x92, 0x96), things + [0] * 5): struct.pack_into('<hB', m, o, v, 1 if v > 0 else 0)
        m = member_numbers(T, m)
        print(JOBS[job], 'level', level, 'values', list(m[0x3D:0x42]), 'magic uses', list(m[0x21:0x31:2]))
        for h, name in ((0, 'right'), (1, 'left')): print(' ', name, Battler(T, 0, m).hand(h))
        print('  defence', Battler(T, 0, m).defence(), 'weak', hex(struct.unpack_from('<H', m, 0x80)[0]), 'magic defence', struct.unpack_from('<h', m, 0x82)[0])
    if a.blow:
        job, level, monster, *things = a.blow
        m = make_member(T, job, level, *things[:5], job_level=level)
        print(JOBS[job], 'level', level, 'against', game.monster_names().get(monster), try_blows(m, Battler(T, 1, T.monsters[monster])))
    if a.check:
        bench = Bench(game.rom)
        fails = 0
        things, monsters = bench.counts()
        ok = things == [36, 132, 73, 127, 41] and monsters == [255, 22, 255, 60, 255, 29]
        print('ok  ' if ok else 'FAIL', "the program's own loaders count the rows as the schema does:", things, monsters); fails += not ok
        bad = check_members(bench, T, a.cases)
        print('ok  ' if not bad else 'FAIL', "a member's numbers: %d of %d cases equal" % (a.cases - bad, a.cases)); fails += bool(bad)
        bad, skipped, ways = check_blows(bench, T, a.cases, show=a.show)
        print('ok  ' if not bad else 'FAIL', 'a blow: %d of %d cases equal %s' % (a.cases - bad, a.cases, ways)); fails += bool(bad)
        bad, levels = check_experience(bench, T, a.cases)
        print('ok  ' if not bad else 'FAIL', 'experience and levels: %d of %d cases equal (%d levels gained)' % (a.cases - bad, a.cases, levels)); fails += bool(bad)
        bad = check_states(bench, T, a.cases)
        print('ok  ' if not bad else 'FAIL', 'laying states: %d of %d cases equal' % (a.cases - bad, a.cases)); fails += bool(bad)
        bad, away = check_steal_and_running(bench, T, a.cases)
        print('ok  ' if not any(bad) else 'FAIL', 'Steal, Run Away, Flee: %s of %d cases differ (%d times the party got away)' % (bad, a.cases, away)); fails += any(bad)
        bad, kills = check_throw_and_terrain(bench, T, a.cases, show=a.show)
        print('ok  ' if not any(bad) else 'FAIL', 'Throw, the choice of Terrain, Terrain: %s of %d cases differ (%d with an attack that kills)' % (bad, a.cases, kills)); fails += any(bad)
        n = max(a.cases // 5, 20)
        bad, seen = check_commands(bench, T, n, show=a.show)
        print('ok  ' if not any(bad.values()) else 'FAIL', 'whole commands (%s): %d of %d cases differ' % (', '.join(bad), sum(bad.values()), sum(seen.values()))); fails += any(bad.values())
        bad, kinds = check_magic(bench, T, a.cases, show=a.show)
        print('ok  ' if not bad else 'FAIL', "a damaging spell's number: %d of %d cases equal (%d of Poison, Break, Quake, Requiem, Escape)" % (a.cases - bad, a.cases, kinds.get(True, 0))); fails += bool(bad)
        bad, kinds = check_spells(bench, T, a.cases, show=a.show)
        print('ok  ' if not any(bad) else 'FAIL', 'magic on one target, damage and mending whole: %s of %s cases differ' % (bad, kinds)); fails += any(bad)
        for things in (False, True):
            bad, sent, classes = check_casts(bench, T, a.cases, show=a.show, things=things)
            print('ok  ' if not bad else 'FAIL', '%s on all its targets: %d of %d cases equal (%d sent back by Reflect)' % ('a thing' if things else 'a spell', a.cases - bad, a.cases, sent)); fails += bool(bad)
        bad, kinds = check_monsters(bench, T, a.cases, show=a.show)
        print('ok  ' if not any(bad) else 'FAIL', "a monster's choice and its action: %s of %d cases differ (%d blows, %d special attacks, %d spells)"
              % (bad, a.cases, sum(v for k, v in kinds.items() if k[1] == 1), sum(v for k, v in kinds.items() if k[1] == 2), sum(v for k, v in kinds.items() if k[1] == 3))); fails += any(bad)
        bad, first = check_turn_order(bench, T, a.cases, show=a.show)
        print('ok  ' if not bad else 'FAIL', 'the order of a turn: %d of %d cases equal (%d led by Guard, Retaliate, Defend, Sing or Provoke)' % (a.cases - bad, a.cases, first)); fails += bool(bad)
        bad = check_turn_start(bench, T, a.cases, show=a.show)
        print('ok  ' if not bad else 'FAIL', 'the start of a turn: %d of %d cases equal' % (a.cases - bad, a.cases)); fails += bool(bad)
        bad = check_souleater(bench, T, a.cases)
        print('ok  ' if not bad else 'FAIL', "Souleater's cost: %d of %d cases equal" % (a.cases - bad, a.cases)); fails += bool(bad)
        bad, drained = check_strikes(bench, T, a.cases, show=a.show)
        print('ok  ' if not bad else 'FAIL', 'an attack on all its targets: %d of %d cases equal (%d with the attacker drained or mended)' % (a.cases - bad, a.cases, drained)); fails += bool(bad)
        print('%d steps of the program' % bench.c.steps)
        sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
