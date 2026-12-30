#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the rules of characters, spoils and battle, run beside the program on a bench.

  python3 -B tools/ff9_rules.py DISC --bench [--cases 40]         rules against the program, by chance values: characters, equipment, every rule of battle
  python3 -B tools/ff9_rules.py DISC --character 0 --level 30        the values of a character of that level
  python3 -B tools/ff9_rules.py --rules                           what each rule of battle does
  python3 -B tools/ff9_rules.py DISC --vectors FILE [--cases 40]  deeds worked out by these rules, to compare another program with (they hold numbers of the game: outside Git)

A rule of battle is the number in an action's, an item's or a weapon's row (`rule`); `act` is the routine 800B44C0 of the battle program with its helpers 800B7954 to 800BF558.
Chance is one byte B of the program's row of chance bytes; where the program wants more than a byte it sets the same byte twice, B x 257, and takes the rest of a division: so "N in 100" is not
quite N in 100 (`odds`). Evidence: docs/games/ff9-psx-rules.md. Read-only.
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_tables as Q

PETRIFIED, VENOM, VIRUS, SILENCE, DARKNESS, TROUBLE, ZOMBIE, UNMOVED, DEAD, FEW, CONFUSED, BERSERK, STOP, AUTO_LIFE, TRANCE, DEFENDING = (1 << i for i in range(16))
POISON, SLEEP, REGEN, HASTE, SLOW, FLOAT, SHELL, PROTECT, HEAT, FREEZE, VANISH, DOOM, MINI, REFLECT, JUMPING, PETRIFYING = (1 << i for i in range(16, 32))
WORSE, BETTER = 0x9B130000, 0x24EC0000                                                                # which last longer with little, and with much spirit


def odds(n): return sum(b * 257 % 100 < n for b in range(256)) / 256


def s16(v): return (v + 0x8000 & 0xFFFF) - 0x8000


def half(v): v = s16(v); return s16((v + (v < 0)) >> 1)                                               # toward zero


def more(v): return s16(s16(v) * 3 >> 1)                                                              # one half more


def div(a, b): return int(a / b) if abs(a) < 1 << 50 else (abs(a) // abs(b)) * (1 if (a < 0) == (b < 0) else -1)


# -- characters ---------------------------------------------------------------------------------------------------------------------------------------
KEPT = ('speed', 'strength', 'magic', 'spirit')
WHO = {**{i: i for i in range(8)}, 16: 0, 8: 8, 9: 8, 17: 8, 10: 9, 11: 9, 18: 9, 12: 10, 13: 10, 19: 10, 14: 11, 15: 11}      # 80033964: command set -> row of base values


class Character:
    """What the rules need of a character's record of 90h bytes (the offsets stand in FIELDS)."""
    FIELDS = dict(marks=(0x0A, 'B'), level=(0x0B, 'B'), experience=(0x0C, 'I'), hp=(0x10, 'H'), mp=(0x12, 'H'), stones=(0x17, 'B'), hp_max=(0x18, 'H'), mp_max=(0x1A, 'H'), stones_max=(0x1F, 'B'), values=(0x24, '8B'), hp_own=(0x2C, 'H'), mp_own=(0x2E, 'H'),
                  own=(0x30, '4B'), looks=(0x34, 'I'), worn=(0x39, '5B'), kept=(0x3E, '5H'), points=(0x58, '48B'), support=(0x88, '2I'))

    def __init__(self, b=bytes(0x90)):
        for n, (at, f) in self.FIELDS.items(): v = struct.unpack_from('<' + f, b, at); setattr(self, n, list(v) if len(v) > 1 else v[0])

    def pack(self, b=bytes(0x90)):
        b = bytearray(b)
        for n, (at, f) in self.FIELDS.items(): v = getattr(self, n); struct.pack_into('<' + f, b, at, *(v if isinstance(v, list) else [v]))
        return bytes(b)

    @property
    def set(self): return self.looks >> 12 & 31

    def has(self, ability): n = ability - 192; return self.support[n >> 5] >> (n & 31) & 1


class Rules:
    """The tables as the rules read them."""
    def __init__(self, tables):
        t = self.t = tables; self.base = [tuple(r.values()) for r in t.rows('base')]; self.levels = [(r['hp'], r['mp']) for r in t.rows('levels')]; self.need = [r['experience'] for r in t.rows('experience')]
        F = {n: t.tables[n]['fields'] for n in t.tables}; raw = lambda n: [Q.values(F[n], t.bytes(n)[i * t.tables[n]['record']:]) for i in range(t.tables[n]['count'])]
        self.items, self.bonuses, self.defences, self.weapons, self.support, self.points, self.effects = map(raw, ('items', 'bonuses', 'defences', 'weapons', 'support', 'ability_points', 'effects'))
        self.actions, self.statuses = raw('actions'), raw('statuses'); self.sets = [r['statuses'] for r in raw('status_sets')]
        self.memory = t.bytes('status_sets')

    # levels: 80032C4C with 80034A64, 80034B50, 80034C64, 80034D78, 80034E80, 80034F7C, 80034FD4
    def level(self, m, level, full=False, earned=False):
        """The character reaches `level`; `earned` after a battle, when what is worn leaves its mark, else by the story. The program means the 3, 3, 1 and 5 for one who has no magic stone
        to spare, but it has set the stones to nothing just before it looks: everybody gets them."""
        if not earned and m.level != level: m.experience = self.need[level - 1]
        hp, mp = m.hp, m.mp; m.level = level; used = (m.stones_max - m.stones); base = self.base[WHO[m.set]]
        if earned:
            for i, n in enumerate(KEPT): m.kept[i] = m.kept[i] + sum(self.bonuses[self.items[w]['bonus']][n] for w in m.worn if w != 255) + (0, 3, 3, 1)[i] & 0xFFFF
            m.kept[4] = m.kept[4] + 5 & 0xFFFF
        m.own = [min(50, base[0] + level // 10 + (m.kept[0] >> 5)), min(99, base[1] + level * 3 // 10 + (m.kept[1] >> 5)), min(99, base[2] + level * 3 // 10 + (m.kept[2] >> 5)), min(50, base[3] + level * 3 // 20 + (m.kept[3] >> 5))]
        m.hp_own = m.hp_max = min(9999, self.levels[level - 1][0] * m.own[1] // 50); m.mp_own = m.mp_max = min(999, self.levels[level - 1][1] * m.own[2] // 100)
        m.stones_max = min(99, base[4] + level * 4 // 10 + (m.kept[4] >> 5)); m.hp = min(hp, m.hp_max); m.mp = s16(mp) if s16(mp) < s16(m.mp_max) else m.mp_max; m.stones = m.stones_max - used & 0xFF
        if full: m.hp, m.mp, m.stones = m.hp_max, m.mp_max, m.stones_max
        self.wear(m)
        if earned: m.hp = min(hp, m.hp_max); m.mp = s16(mp) if s16(mp) < s16(m.mp_max) else m.mp_max
        if m.stones_max < used: self.fit(m)

    # equipment: 80032E84 by way of 8003384C
    def wear(self, m):
        """The eight values and the most HP and MP, from the character's own values, what is worn and four support abilities."""
        v = list(m.own); guard = [0, 0, 0, 0]; hp, mp = m.hp_own, m.mp_own
        for w in m.worn[1:]:
            if 88 <= w < 224: guard = [a + b for a, b in zip(guard, self.defences[w - 88].values())]
        for w in m.worn:
            if w != 255: b = self.bonuses[self.items[w]['bonus']]; v = [a + b[n] & 0xFF for a, n in zip(v, KEPT)]
        if m.has(0xC5): hp += hp // 10
        if m.has(0xC6): hp += hp // 5
        if m.has(0xC7): mp += mp // 10
        if m.has(0xC8): mp += mp // 5
        m.values = [min(a, b) for a, b in zip(v, (50, 99, 99, 50))] + [min(g, 999) & 0xFF for g in guard]; m.hp_max = min(9999, hp & 0xFFFF); m.mp_max = min(999, mp & 0xFFFF); m.hp = min(m.hp, m.hp_max); m.mp = min(m.mp, m.mp_max)

    def fit(self, m):
        """80033DCC: support abilities are set anew one after the other as long as the magic stones last."""
        m.stones = m.stones_max
        for i, s in enumerate(self.support):
            if not m.has(192 + i): continue
            if m.stones < s['stones']: m.support[i >> 5] &= ~(1 << (i & 31))
            else: m.stones -= s['stones']

    # spoils: the program of folder 0, file 101
    def learn(self, m, points):
        """801F1A04: every worn item gives the points to each ability it teaches. The abilities now known."""
        out = []
        for w in m.worn:
            for a in self.items[w]['teaches'] if w != 255 else ():
                i = next((i for i in range(48) if self.points[m.set * 48 + i]['ability'] == a), None) if a else None
                if i is None: continue
                need = self.points[m.set * 48 + i]['points']
                if m.points[i] < need:
                    m.points[i] = min(need, m.points[i] + points)
                    if m.points[i] == need: out.append(a)
        return out


def share(experience, points, gil, characters):
    """801F0C0C, 801F26F8, 801F20A8, 801F2BBC: [(experience, points)] of the characters, and the gil. A character is (its support abilities, does it get anything: not who is dead, petrified, a zombie or has a virus); the experience is parted among those who do.
    Level Up brings a half more, Ability Up twice the points; Millionaire a half more gil, once, also from somebody who has fallen."""
    each = experience // max(1, sum(1 for _, ok in characters if ok))
    return [(each + (each >> 1 if 0xEB in have else 0), points * (2 if 0xEC in have else 1)) if ok else (0, 0) for have, ok in characters], gil + (gil >> 1 if any(0xED in have for have, _ in characters) else 0)


def leavings(leaves, card, chance, have_card=False):
    """800C12CC: what a beaten monster leaves: the first item always; besides it one of the others, the last 1 in 256, the third 32, the second 96; then a card, 32 in 256, if none has been won yet."""
    out = []; left = list(leaves)
    for i, n in ((3, 1), (2, 32), (1, 96)):
        if chance() < n and left[i] != 255: out.append(left[i]); break
    if left[0] != 255: out.append(left[0])
    return out, card if not have_card and card < 100 and chance() < 32 else None


# -- battle ----------------------------------------------------------------------------------------------------------------------------------------
class Unit:
    """One who fights. Values are the program's: `guard` 6C, `evade` 6D, `magic_guard` 6E, `magic_evade` 6F; `support` the two words of support abilities; `row` 1 in front, 0 behind (characters), `turned` the way it looks."""
    KEYS = dict(speed=0x30, strength=0x31, magic=0x32, spirit=0x33, guard=0x6C, evade=0x6D, magic_guard=0x6E, magic_evade=0x6F, none=0x70, absorbs=0x71, half=0x72, weak=0x73, trance=0x78, stronger=0x79, level=0x7A, tempo=0x2E)
    WORDS = dict(never=0x34, always=0x38, now=0x3C)
    HALVES = dict(hp=0x28, mp=0x2A, shown=0x7E, lost_hp=0x80, lost_mp=0x82)

    def __init__(self, **k):
        for n in list(self.KEYS) + list(self.WORDS) + list(self.HALVES): setattr(self, n, 0)
        self.hp_max = self.mp_max = 1; self.support = [0, 0]; self.weapon = dict(marks=0, statuses=0, rule=1, power=0, element=0, rate=0); self.character = True; self.number = 0; self.row = 1; self.turned = 0; self.family = 0; self.items = [255] * 4; self.wand = 1; self.group = 0
        self.gone = self.still = False; self.first_row = 1; self.ticks = [0, 0, 0]; self.last = [0] * 16; self.blue = 0
        for n, v in k.items(): setattr(self, n, v)

    def can(self, n): return self.support[n >> 5] >> (n & 31) & 1                                    # a support ability by its row
    def of(self, family): return 0 if self.character else self.family & family                         # 800C1E88


class Deed:
    """What is being done: `row` the action (or the item's effect), `command`, `number` the ability or item, `spread` 1 when it is aimed at a whole side, `marks` the other bits of its word."""
    def __init__(self, row, command=0, number=0, spread=0, marks=0, targets=1): self.row = row; self.command = command; self.number = number; self.spread = spread; self.marks = marks; self.targets = targets


class Result:
    """The program's work sheet: hit and evade in percent, power, guard, factor; `marks` 1 missed, 2 dodged, 4 pays MP, 8 absorbed, 40h does nothing, 80h leaves few HP, 100h adds the weapon's statuses;
    `their` and `own` parts: 1 HP, 2 HP rise, 4 critical, 8 MP, 10h MP rise."""
    def __init__(self): self.power = self.guard = self.evade = self.factor = self.hit = self.marks = self.own = self.their = self.own_hp = self.hp = self.own_mp = self.mp = 0


class Battle:
    """The state a rule looks at besides the two: chance, the others, what the party owns. `log` tells what else would happen (messages, commands)."""
    def __init__(self, rules, chance, units=(), gil=0, stock=None, frogs=0, thefts=0, dragons=0, unlike=0, marks=0, surprise=False, turn_level=1, clock=10):
        self.r = rules; self._chance = chance; self.units = list(units); self.gil = gil; self.stock = dict(stock or {}); self.frogs = frogs; self.thefts = thefts; self.dragons = dragons; self.marks = marks; self.surprise = surprise; self.combo = clock; self.log = []

    def byte(self): return self._chance()
    def two(self): return self._chance() * 257                                                      # one byte, twice
    def upto(self, n): return self.two() % n                                                         # 0 .. n - 1, uneven
    def percent(self): return self.two() % 100
    def owned(self, item): return self.stock.get(item, 0)
    def alive(self, character): return sum(1 for u in self.units if u.character == character and not u.gone and not u.now & DEAD)

    # -- statuses ------------------------------------------------------------------------------------------------------------------------------------
    def add(self, u, bit):
        """800BEDBC: 0 it cannot come, 1 it changes nothing, 2 it is there."""
        n = bit.bit_length() - 1
        if u.never & bit: return 0
        if u.always & bit: return 1
        if u.now & bit and bit & 0x8800FF7F: return 1
        against = 0
        for i in range(32):
            if u.now >> i & 1: against |= self.r.statuses[i]['prevents']
        if against & bit: return 1
        if not bit & (MINI | HASTE | SLOW | PETRIFIED): u.now |= bit
        if n == 0: u.now |= bit; self.log.append(('stone', u))
        elif bit == ZOMBIE:
            if u.character and not u.now & TRANCE: u.trance = 0
        elif bit == DEAD:
            if u.hp: u.shown |= 0x40; self.fall(u)
        elif bit in (HASTE, SLOW):
            other = SLOW if bit == HASTE else HASTE
            if u.now & other: self.remove(u, other); return 2
            u.tempo = self.combo; u.tempo = div(u.tempo * 3, 2) if bit == HASTE else div(u.tempo * 2, 3); u.now |= bit
        elif bit == MINI: u.now ^= bit
        self.take(u, self.r.statuses[n]['ends'])
        if bit & 0xEFFF0000: u.last[n - 16] = self.r.statuses[n]['lasts'] * ((60 - u.spirit) * 8 if bit & WORSE else u.spirit * 8 if bit & BETTER else (60 - u.spirit) * 4) & 0xFFFF
        if bit & (VENOM | POISON | REGEN): u.ticks[{1: 0, 16: 1, 18: 2}[n]] = self.r.statuses[n]['every'] * (u.spirit if bit != REGEN else 60 - u.spirit) * 4 & 0xFFFF
        return 2

    def give(self, u, bits):
        """800C0ACC: the best answer of several."""
        out = 0
        for i in range(32):
            if bits >> i & 1:
                a = self.add(u, 1 << i)
                if out == 0 and a or out == 1 and a > 1: out = a
        return out

    def remove(self, u, bit):
        """800BF558: 2 it was there and is gone."""
        if u.always & bit or not u.now & bit: return 1
        u.now &= ~bit
        if bit in (SLOW, HASTE): u.tempo = self.combo
        elif bit == TRANCE:
            u.trance = 0
            if u.now & JUMPING: self.remove(u, JUMPING)
        elif bit == DEAD and u.always & REGEN: u.ticks[2] = self.r.statuses[18]['every'] * (60 - u.spirit) * 4 & 0xFFFF
        return 2

    def take(self, u, bits): return max([1] + [self.remove(u, 1 << i) for i in range(32) if bits >> i & 1])                                                                                  # 800C0B6C
    def fall(self, u): u.hp = 0; self.log.append(('falls', u))                                      # 800B97A0

    # -- the steps the rules are made of: each is one helper of the program -------------------------------------------------------------------------
    def magic(self, by, on, d, w, of=8): f = by.magic + self.upto((by.level + by.magic) // of + 1); w.factor = f; w.power = d.row['power']; w.guard = on.magic_guard                              # 800B9F80
    def skill(self, by, on, d, w): w.factor = by.strength + self.upto((by.level + by.strength) // 8 + 1); w.power = by.weapon['power'] * d.row['power'] // 10; w.guard = on.guard                # 800BA094
    def strike(self, by, on, d, w): w.factor = by.strength + self.upto((by.level + by.strength) // 4 + 1); w.power = d.row['power']; w.guard = on.guard                                         # 800B9E88, 800BA1B4

    def weapon(self, by, on, w, kind):
        """800B87D0: the blow of a weapon: what its power is multiplied by."""
        more_ = self.upto((by.level + by.strength) // 8 + 1); w.power = by.weapon['power']; w.guard = on.guard
        if kind == 7: w.power += by.level
        if kind in (1, 7): w.factor = by.strength + more_
        elif kind in (2, 3, 4): w.factor = (by.strength + {2: by.spirit, 3: by.speed, 4: by.magic}[kind] >> 1) + more_
        elif kind == 5: w.factor = self.upto(by.strength) + more_

    def raging(self, by, w):
        if by.now & (BERSERK | TRANCE): w.factor = more(w.factor)
        if by.now & MINI: w.factor = 1

    def gamble(self, on, w):
        if on.can(26) and w.guard: w.guard = self.two() % (w.guard * 2)

    def sheltered(self, on, w):
        if on.now & (DEFENDING | PROTECT): w.factor = s16(w.factor) >> 1
        if on.now & (SLEEP | MINI): w.factor = more(w.factor)

    def small(self, by, w):
        if by.now & MINI: w.factor = half(w.factor)

    def shelled(self, on, w):
        if on.now & SHELL: w.factor = half(w.factor)

    def places(self, by, on, w):
        """800BA534: from behind one half more; half when both stand behind."""
        if by.turned == on.turned or self.surprise and on.character: w.factor = more(w.factor)
        if not (by.character and (by.can(11) or by.weapon['marks'] & 2)) and abs(by.row - on.row) > 1: w.factor = half(w.factor)

    def killers(self, by, on, w):
        """800B8A24: the seven killers against their kind, and MP Attack."""
        if not on.character and any(by.can(13 + i) and on.family >> (7 - i) & 1 for i in range(8)): w.factor = more(w.factor)
        if by.can(12) and s16(by.mp) > 0: w.factor = more(w.factor); w.marks |= 4

    def critical(self, by, w):
        n = by.spirit >> 2
        if n:
            r = self.two()
            if r % 100 < r % n: w.factor = s16(w.factor * 2); w.their |= 4

    def dearer(self, by, element, w):
        if by.stronger & element: w.factor = more(w.factor)

    def element(self, on, element, w):
        """800BA6A4, 800B8D58: what the element does to the target; False: nothing at all."""
        if on.none & element: w.marks |= 0x40; return False
        if on.half & element: w.factor = half(w.factor)
        if on.absorbs & element: w.guard = 0; w.marks |= 8
        if on.weak & element: w.factor = more(w.factor)
        if element & 0x12: self.remove(on, HEAT)
        if element & 1: self.remove(on, FREEZE)
        return True

    def spell_element(self, by, on, d, w): return True if by.can(32) else self.element(on, d.row['element'], w)

    def on_ground(self, on, d, w):
        """800BA7D0: earth does not reach what flies or floats."""
        if (on.now | on.always) & FLOAT or on.of(0x80):
            if d.row['element'] & 8: w.marks |= 1; return False
        return True

    def spread(self, d, w):
        """800BA858: half against several, for actions that can be aimed at one or all."""
        if d.spread == 1 and 3 <= (d.row['aim'] & 15) <= 5 and self.alive(d.targets >= 16 and False or d.targets < 16) > 1: w.factor = half(w.factor)

    def turned_over(self, w):
        if self.marks >> 10 & 1: w.power = 60 - w.power; w.power = 1 if s16(w.power) < 1 else w.power                                                                                               # 800BA938: Ipsen's Castle

    def product(self, w, least=True):
        n = s16(w.power) - s16(w.guard)
        if n < 1 and least: n = 1
        if s16(w.factor) < 1: w.factor = 1
        return n * s16(w.factor)

    def damage(self, d, w):
        """800BAA28."""
        n = self.product(w)
        if d.marks >> 10 & 1: n = div(n * 2, 3)
        w.their |= 1 | (2 if w.marks & 8 else 0); w.hp = min(9999, n)

    def blow(self, by, on, w):
        """800B8E9C: the damage of a weapon; a cure with the Healer ability or the healing racket [LOW: item 60]."""
        w.their |= 1; n = min(9999, self.product(w))
        if w.marks & 8: w.their |= 2
        elif by.character and (by.can(24) or by.wand == 0x3C) and not on.now & ZOMBIE and not on.of(0x10): w.their |= 2; on.turned = on.character << 11
        w.hp = n

    def portion(self, on, d, w):
        """800BAAE4: a share of the most HP."""
        w.factor = min(100, s16(w.factor)); n = div(on.hp_max * w.factor, 100)
        if d.marks >> 10 & 1: n = div(n * 2, 3)
        w.their |= 1 | (2 if w.marks & 8 else 0); w.hp = min(9999, n)

    def undead(self, on): return on.now & ZOMBIE or on.of(0x10)

    def cure(self, on, w):
        w.hp = min(9999, s16(w.power) * s16(w.factor)); w.their |= 1 | (0 if self.undead(on) else 2)                                                                                               # 800BA994

    def swap(self, on, w): w.their |= 1; w.own |= 1; (setattr(w, 'their', w.their | 2) if self.undead(on) else setattr(w, 'own', w.own | 2))                                                      # 800B9A5C

    def miss(self, w, n=1): w.marks |= n; return False
    def not_boss(self, on, w, n=1): return self.miss(w, n) if on.now & UNMOVED else True             # 800B9D34 (1), 800B9E50 (40h)
    def alive_(self, on, w): return self.miss(w) if on.now & (PETRIFIED | DEAD) else True           # 800B9DA4
    def character_(self, on, w): return True if on.character else self.miss(w)                             # 800B9D6C
    def raisable(self, on, w): return self.miss(w) if on.now & PETRIFIED or on.now & (DEAD | ZOMBIE) == DEAD | ZOMBIE else True                                                                    # 800B9DDC
    def another(self, by, on, w): return True if by is not on else self.miss(w)                      # 800B9E20

    def awake(self, on, w):
        """800B9418: a blow on somebody frozen: it breaks."""
        if on.now & (PETRIFIED | FREEZE) != FREEZE: return True
        self.fall(on); return False

    def aimed(self, on, w): w.hit = 100; w.evade = on.evade                                          # 800B9AE4
    def cast(self, by, on, d, w): w.hit = max(1, min(100, by.level + d.row['rate'] + (by.magic >> 2) - on.level)); w.evade = on.magic_evade                                                         # 800B9AFC

    def hits(self, by, on, d, w):
        """800B8390: does a blow meet: first the hand, then the target's evasion."""
        if by.now & (DARKNESS | CONFUSED): w.hit = half(w.hit)
        if by.now & (TRANCE | VANISH): w.evade = 0
        if on.can(10): w.hit = half(w.hit)
        if on.now & 0x2021417: w.evade = 0
        if on.now & DEFENDING: w.hit = half(w.hit)
        if on.now & VANISH: w.hit = 0
        if self.percent() >= s16(w.hit): return self.miss(w)
        if self.percent() < s16(w.evade):
            if on is by: return True
            w.marks |= 1 | (0 if on.still else 2); return False
        return True

    def lands(self, w):
        """800B8664: does magic meet."""
        if self.percent() < s16(w.hit) and s16(w.evade) <= self.percent(): return True
        return self.miss(w)

    def through_shell(self, on, w):
        if on.now & SHELL: w.hit = half(w.hit)                                                      # 800B9C30

    def thinner(self, d, w):
        if d.spread == 1 and 3 <= (d.row['aim'] & 15) <= 5: w.hit = half(w.hit)                      # 800B9C74

    def bring(self, on, d, w):
        """800BACB4: the statuses of the action."""
        s = self.r.sets[d.row['statuses']] | (PROTECT if not d.marks >> 10 & 1 and d.command == 0x14 else 0); a = self.give(on, s)
        if a < 2: w.marks |= 0x40 if a == 0 else 1

    def maybe(self, on, d, w):
        """800BABAC: the statuses that come with damage."""
        if self.percent() < d.row['rate']: self.give(on, self.r.sets[d.row['statuses']])

    def heal(self, on, bits, w):
        if self.take(on, bits) != 2: w.marks |= 1                                                    # 800BAD64, 800BADD4

    def kill(self, on, d, w):
        """800B8FF8: power 0 kills, else that many HP are left."""
        if d.row['power'] == 0: self.fall(on)
        elif not on.now & DEAD: w.marks |= 0x80; on.hp = d.row['power']; on.turned = on.character << 11
        else: w.marks |= 1

    def level_of(self, on, d, w): return True if on.level % d.row['rate'] == 0 else self.miss(w)     # 800B9CDC

    # -- the rules -----------------------------------------------------------------------------------------------------------------------------------
    def act(self, rule, by, on, d):
        """800B44C0: works the rule out and gives the target (and the user) what comes of it."""
        w = Result()
        if self.work(rule, by, on, d, w) is not None: self.apply(by, on, d, w)
        return w

    def work(self, rule, by, on, d, w):
        """The rule alone; None when it has applied its results itself."""
        P = d.row['power']; el = d.row['element']
        if rule in (1, 2, 3, 4, 5, 7):
            if not self.awake(on, w): return w
            self.aimed(on, w)
            if not by.can(9) and not self.hits(by, on, d, w): return w
            self.weapon(by, on, w, rule); self.killers(by, on, w); self.raging(by, w); self.gamble(on, w); self.sheltered(on, w)
            if by.now & TRANCE and by.number == 3: w.factor = s16(w.factor * 2)
            self.places(by, on, w); self.dearer(by, by.weapon['element'], w)
            if not self.element(on, by.weapon['element'], w): return w
            self.critical(by, w); self.turned_over(w); self.blow(by, on, w); self.trouble(on); self.pay(by, w)
            if by.can(25) and self.percent() < by.weapon['rate']: w.marks |= 0x100
        elif rule == 6:
            if not (self.another(by, on, w) and self.alive_(on, w) and self.awake(on, w)): return w
            self.aimed(on, w)
            if not by.can(9) and not self.hits(by, on, d, w): return w
            self.weapon(by, on, w, 1); self.killers(by, on, w); self.raging(by, w); self.gamble(on, w); self.sheltered(on, w); self.places(by, on, w); self.critical(by, w); self.turned_over(w); self.swap(on, w); w.own_hp = w.hp = min(9999, self.product(w)); self.pay(by, w)
        elif rule == 8:
            if not self.awake(on, w): return w
            self.aimed(on, w)
            if not self.hits(by, on, d, w): return w
            self.strike(by, on, d, w); self.raging(by, w); self.gamble(on, w); self.sheltered(on, w); self.places(by, on, w); self.dearer(by, el, w)
            if self.spell_element(by, on, d, w): self.critical(by, w); self.blow(by, on, w); self.trouble(on); self.maybe(on, d, w)
        elif rule == 9: self.magic(by, on, d, w); self.spell(by, on, d, w)
        elif rule == 10:
            self.magic(by, on, d, w)
            if by.can(33): w.factor = more(w.factor)
            self.small(by, w); self.spread(d, w); self.cure(on, w)
        elif rule in (11, 108, 109):
            if rule == 108 and not self.not_boss(on, w, 0x40): return w
            if rule == 109 and on.now & MINI: self.bring(on, d, w); return w
            self.cast(by, on, d, w); self.through_shell(on, w); self.thinner(d, w)
            if self.lands(w): self.bring(on, d, w)
        elif rule == 12: self.heal(on, self.r.sets[d.row['statuses']], w)
        elif rule == 13:
            if not self.raisable(on, w): return w
            if self.undead(on):
                self.cast(by, on, d, w)
                if self.lands(w): self.fall(on)
            elif self.character_(on, w): w.hp = min(9999, on.hp_max * (on.spirit + P) // (50 if by.can(33) else 100)); w.their |= 3; self.heal(on, self.r.sets[d.row['statuses']], w)
        elif rule == 14:
            if not self.not_boss(on, w, 0x40): return w
            if self.undead(on):
                if self.alive_(on, w): on.hp = on.hp_max
                return w
            self.cast(by, on, d, w)
            if self.lands(w): self.bring(on, d, w)
        elif rule == 15:
            if not (self.another(by, on, w) and self.alive_(on, w)): return w
            self.magic(by, on, d, w); self.small(by, w); self.shelled(on, w); w.their |= 8; w.own |= 8; n = 0
            if s16(w.power) - s16(w.guard) > 0: n = min(9999, self.product(w) >> 2)
            if self.undead(on): w.their |= 0x10; have = by.mp
            else: w.own |= 0x10; have = on.mp
            w.own_mp = w.mp = min(n, s16(have))
        elif rule == 16:
            if not (self.another(by, on, w) and self.alive_(on, w)): return w
            self.magic(by, on, d, w); self.small(by, w); self.shelled(on, w); self.swap(on, w)
            if s16(w.power) - s16(w.guard) > 0: w.own_hp = w.hp = min(9999, self.product(w))
        elif rule in (17, 91):
            if not self.not_boss(on, w): return w
            self.cast(by, on, d, w); self.through_shell(on, w); self.thinner(d, w)
            if not self.lands(w): return w
            w.factor = P; self.dearer(by, el, w)
            if not (self.spell_element(by, on, d, w) and self.on_ground(on, d, w)): return w
            if rule == 17: self.portion(on, d, w)
            else: w.factor = min(100, s16(w.factor)); w.hp = min(9999, div(on.hp * w.factor, 100)); w.their |= 3 if w.marks & 8 else 1
        elif rule == 18:
            if d.row['aim'] >> 8 & 0x1FF == 0x38 and self.byte() > 0xAA: self.miss(w); return w
            if d.number == 0x2E and d.marks >> 9 & 1: self.miss(w); return w
            w.factor = self.upto(by.magic + by.level); w.guard = 0; w.power = P; self.spell(by, on, d, w)
        elif rule == 19:
            self.skill(by, on, d, w); self.raging(by, w); self.sheltered(on, w); self.dearer(by, el, w)
            if self.element(on, by.weapon['element'], w): self.damage(d, w); self.maybe(on, d, w)
        elif rule == 20:
            self.skill(by, on, d, w); w.guard = on.magic_guard; self.small(by, w); self.shelled(on, w); self.dearer(by, el, w)
            if self.spell_element(by, on, d, w) and self.on_ground(on, d, w): self.damage(d, w); self.maybe(on, d, w)
        elif rule == 21:
            self.magic(by, on, d, w)
            if on.level == by.level: w.guard = 0; w.factor += by.level
            self.small(by, w); self.shelled(on, w); self.damage(d, w)
        elif rule == 22:
            if self.level_of(on, d, w) and self.alive_(on, w): self.kill(on, d, w)
        elif rule == 23:
            if not (self.level_of(on, d, w) and self.alive_(on, w)): return w
            self.magic(by, on, d, w); self.small(by, w); self.shelled(on, w); self.dearer(by, el, w)
            if self.spell_element(by, on, d, w): self.damage(d, w)
        elif rule == 24:
            if self.level_of(on, d, w) and self.alive_(on, w):
                if on.guard: on.guard = self.upto(on.guard)
                if on.magic_guard: on.magic_guard = self.upto(on.magic_guard)
        elif rule == 25:
            if self.not_boss(on, w) and self.alive_(on, w): self.kill(on, d, w)
        elif rule == 26 or rule == 28 and by.hp == 1: w.their = 1; w.hp = d.row['rate'] + P * 100
        elif rule == 28: self.miss(w)
        elif rule == 27:
            if not (self.not_boss(on, w) and self.alive_(on, w)): return w
            self.cast(by, on, d, w); self.through_shell(on, w)
            if self.lands(w): self.kill(on, d, w)
        elif rule == 29: w.their = 1; w.hp = by.hp_max - by.hp
        elif rule == 30: w.their = 1 if on.now & ZOMBIE else 3; w.hp = by.hp_max // 3
        elif rule == 31: w.their = 8; w.mp = self.two() % on.mp if on.mp else 0
        elif rule == 32:
            self.skill(by, on, d, w); self.dearer(by, el, w)
            if not self.spell_element(by, on, d, w): return w
            w.their |= 1
            if s16(w.power) - s16(w.guard) < 1: return w
            w.hp = min(9999, self.product(w)); w.own |= 1; w.own_hp = by.hp_max >> 3; w.their |= 3 if w.marks & 8 else 1
        elif rule in (33, 34, 35, 36):
            self.cast(by, on, d, w); self.through_shell(on, w)
            if not self.lands(w): return w
            if rule == 33: on.guard >>= 1
            if rule == 34: on.strength = on.strength * 3 >> 2
            if rule == 35: on.magic_guard >>= 1
            if rule == 36: on.magic = on.magic * 3 >> 2
        elif rule == 37: q = 50 if by.can(29) else 100; w.their = 0x1B; w.hp = on.hp_max * P // q; w.mp = on.mp_max * P // q
        elif rule == 38:
            n = P * by.level; w.their = 1; w.hp = (n * n // 10) * by.spirit // (self.gil + n)
            if d.command == 0x1D: w.hp //= self.alive(False)
            w.hp = min(9999, w.hp)
        elif rule == 39:
            self.skill(by, on, d, w); self.raging(by, w); self.sheltered(on, w); w.their |= 9
            if s16(w.power) - s16(w.guard) > 0: n = self.product(w); w.mp = 0x270 if n > 9999 else n >> 4; w.hp = min(9999, n)
        elif rule == 40:
            w.their = 1; w.hp = min(9999, on.hp_max - on.hp)
            for u in self.units:
                if not u.gone and not u.character: self.apply(by, u, d, w)
            return None
        elif rule == 41:
            if on.now & DEAD: self.miss(w); return w
            w.own = 0x18; w.own_mp = self.upto(on.level * 2)
            for u in self.units:
                if not u.gone and u.character: self.apply(u, on, d, w)
            return None
        elif rule == 42:
            if not self.awake(on, w): return w
            f = by.strength + self.upto((by.level + by.strength) // 8 + 1); w.factor = f * 3 >> 1 if by.can(28) else f; w.power = self.r.weapons[d.number]['power'] * 2; w.guard = on.guard; self.raging(by, w); self.sheltered(on, w)
            if on.of(0x80): w.factor = more(w.factor)
            self.blow(by, on, w)
        elif rule == 43: on.strength = min(99, on.strength + on.strength // P & 0xFF)
        elif rule == 44: on.magic = min(99, on.magic + on.magic // P & 0xFF)
        elif rule == 45:
            if on.now & DEAD or by.now & (DEAD | PETRIFIED): self.miss(w)
            else: on.hp = on.hp_max; on.mp = on.mp_max; by.mp = 0; self.fall(by)
        elif rule == 46:
            if not 7 <= by.wand < 16: self.miss(w); return w
            s = self.r.sets[by.weapon['statuses']]
            if s & DEAD and not self.not_boss(on, w, 0x40): return w
            a = self.give(on, s)
            if a < 2: w.marks |= 1 if a else 0x40
        elif rule in (48, 83):
            self.weapon(by, on, w, 1 if rule == 48 else 5); w.factor = s16(w.factor * 2) if by.can(21) else more(w.factor); self.small(by, w); self.sheltered(on, w)
            if rule == 48: self.blow(by, on, w)
            else: n = max(1, s16(w.power) - s16(w.guard)); w.their |= 1; w.factor = max(4, s16(w.factor)); w.hp = min(9999, n * w.factor // self.alive(False))
        elif rule == 49:
            i = 0x49 if on.character else 0x48; w.nested = self.act(13 if on.character else 9, by, on, Deed(self.r.actions[i], d.command, i, 0, d.marks & 0x400)); return None
        elif rule == 50:
            if not self.alive_(on, w): return w
            r = self.percent()
            if r < 30: on.hp = on.hp_max
            if r < 10 or 30 <= r < 50: on.mp = on.mp_max
            if 50 <= r < 65 or r >= 80: on.hp = 1
            if r >= 65: on.mp = 1
        elif rule == 51: on.weak |= el; on.none &= ~el; on.absorbs &= ~el; on.half &= ~el; self.log.append(('weak', on))
        elif rule == 52:
            if not self.owned(P): self.miss(w); return w
            w.nested = self.act(self.r.effects[P - 224]['rule'], by, on, Deed(self.r.actions[0], 0x0E, P)); self.log.append(('used', P)); return None
        elif rule == 53: w.their = 1; w.hp = (7, 77, 777, 7777)[self.byte() % 4] if by.hp % 10 == 7 else 1
        elif rule == 54:
            if not on.character and self.marks >> 2 & 1: self.miss(w); return w
            on.turned = by.character << 11
            if on.character and on.first_row != on.row: self.other_row(on)
        elif rule == 55: self.other_row(on)
        elif rule in (56, 57, 58, 59, 60, 61, 65, 106): self.deeds(rule, by, on, d, w); return None if rule == 61 else w
        elif rule in (62, 73):
            if rule == 62 and on.of(0x20):
                if self.alive_(on, w): self.fall(on); self.log.append(('says', 0x19))
            else: self.heal(on, self.r.effects[d.number - 224]['statuses'], w)
        elif rule == 63:
            w.factor = by.strength + self.upto((by.level + by.strength) // 8 + 1); w.power = by.weapon['power'] + P; w.guard = on.guard; self.dearer(by, el, w)
            if self.spell_element(by, on, d, w) and self.on_ground(on, d, w): self.damage(d, w)
        elif rule == 66: w.their = 1; w.hp = min(9999, self.frogs * by.level) if self.frogs else 1
        elif rule == 67: w.their = 1; w.hp = min(9999, div(self.thefts * by.speed, 2))
        elif rule == 68: w.their = 1; w.hp = min(9999, self.dragons * self.dragons)
        elif rule in (69, 70):
            w.factor = 30 if by.can(27) else 15; w.power = self.r.effects[d.number - 224]['power']; w.guard = 0
            if rule == 69: self.cure(on, w)
            else: w.mp = min(9999, w.power * w.factor); w.their = 8 if self.undead(on) else 0x18
        elif rule == 71:
            if not self.alive_(on, w): return w
            if self.undead(on): on.mp = 0; self.fall(on)
            else: on.hp = on.hp_max; on.mp = on.mp_max
        elif rule == 72:
            if not self.raisable(on, w): return w
            if self.undead(on):
                on.hp = self.byte() % 10
                if not on.hp: self.fall(on)
            elif self.character_(on, w):
                if on.now & DEAD: on.hp = self.byte() % 10 + 1
                self.heal(on, self.r.effects[d.number - 224]['statuses'], w)
        elif rule in (74, 75): w.their = 3 if rule == 74 else 1; w.hp = self.r.effects[d.number - 224]['power'] * (self.owned(d.number) + 1)
        elif rule == 76:
            w.their = 0x1B; w.hp = on.hp_max >> 1; w.mp = on.mp_max >> 1; e = self.r.effects[d.number - 224]
            if self.percent() > e['rate']: self.log.append(('says', 13)); self.give(on, e['statuses'])
        elif rule == 77:
            if self.alive_(on, w): w.hp = 9999; w.their |= 1
        elif rule == 84:
            self.cast(by, on, d, w); self.through_shell(on, w)
            if self.lands(w): self.log.append(('gets', 0xFE))
        elif rule == 85:
            self.magic(by, on, d, w); self.small(by, w); self.shelled(on, w); self.dearer(by, el, w)
            if not (self.spell_element(by, on, d, w) and self.on_ground(on, d, w)): return w
            if d.number in JEWELS: w.power += self.owned(JEWELS[d.number])
            elif d.number == 0x4A: w.power += by.level
            self.damage(d, w); self.maybe(on, d, w)
        elif rule == 86:
            if not self.not_boss(on, w): return w
            w.factor = P; self.dearer(by, el, w)
            if self.spell_element(by, on, d, w) and self.on_ground(on, d, w): w.factor += self.owned(0xE1); self.portion(on, d, w)
        elif rule == 87:
            if self.not_boss(on, w, 0x40):
                self.cast(by, on, d, w); w.hit += self.owned(0xFE) >> 1
                if self.lands(w): self.bring(on, d, w)
            if w.marks & 0x41 and by.can(60): w.marks &= 0xFFBE; self.magic(by, on, d, w); w.power = P + 100 - self.owned(0xFE); self.damage(d, w)
        elif rule == 88:
            w.their = 1
            if by.hp: by.lost_hp = by.hp; self.fall(by)
            w.hp = min(9999, s16(by.lost_hp)) & 0xFFFF
        elif rule == 89:
            if self.not_boss(on, w) and self.alive_(on, w): a, b = by.hp, on.hp; by.hp = min(b, by.hp_max); on.hp = min(a, on.hp_max)
        elif rule == 90: on.guard >>= 1; on.magic_guard >>= 1
        elif rule == 92: self.log.append(('gets', P))
        elif rule == 93:
            if self.not_boss(on, w) and self.alive_(on, w): w.marks |= 0x80; on.hp = self.byte() % 9 + 1; self.give(on, self.r.sets[d.row['statuses']])
        elif rule == 94: on.magic >>= 1; by.magic = min(255, by.magic * 2)
        elif rule == 95: on.strength >>= 1; by.strength = min(255, by.strength * 2)
        elif rule == 96: on.trance = 255; self.add(on, TRANCE)
        elif rule == 97:
            if on.group & 2: self.miss(w)
            else: self.bring(on, d, w)
        elif rule == 98:
            if on.group & 8: self.miss(w)
            else: self.strike(by, on, d, w); self.damage(d, w)
        elif rule == 99:
            self.cast(by, on, d, w); self.through_shell(on, w); self.thinner(d, w)
            if self.lands(w): w.their |= 1; w.hp = on.level * P
        elif rule in (100, 102, 107):
            if rule == 100 and not self.awake(on, w): return w
            self.strike(by, on, d, w); self.raging(by, w); self.gamble(on, w); self.sheltered(on, w); self.places(by, on, w)
            if rule == 102: self.damage(d, w); self.robs(d); return w
            self.dearer(by, el, w)
            if not self.spell_element(by, on, d, w): return w
            self.damage(d, w)
            if rule == 107 and on.row: self.other_row(on)
            self.maybe(on, d, w)
        elif rule == 101:
            self.aimed(on, w)
            if self.hits(by, on, d, w): self.robs(d)
            else: self.log.append(('says', 10))
        elif rule == 103: self.bring(on, d, w)
        elif rule == 104: w.their = 1; w.hp = 1 << self.surge - 1 if self.surge < 14 else 9999
        elif rule == 105:
            if not self.alive_(on, w): return w
            for i in range(32):
                if self.byte() >> 5: continue
                if 1 << i & 0x1B031D79: self.add(on, 1 << i)
                elif 1 << i == FEW and not on.now & DEAD: w.marks |= 0x80; on.hp = self.byte() % 9 + 1
        return w

    surge = 1

    def spell(self, by, on, d, w):
        self.small(by, w); self.shelled(on, w); self.spread(d, w); self.dearer(by, d.row['element'], w)
        if self.spell_element(by, on, d, w) and self.on_ground(on, d, w): self.damage(d, w); self.maybe(on, d, w)

    def trouble(self, on):
        if on.now & TROUBLE: on.shown |= 0x100

    def pay(self, by, w):
        """800BAE44: MP Attack takes an eighth of the most MP."""
        if w.marks & 4: n = by.mp_max >> 3; by.mp = by.mp - n if n and by.mp >= n else 0

    def other_row(self, on): on.row = 0 if on.row else 1; self.log.append(('row', on))

    def robs(self, d):
        item = d.row['rate']; self.log.append(('loses', item) if self.owned(item) else ('says', 10))

    def deeds(self, rule, by, on, d, w):
        if rule == 59:
            if self.not_boss(on, w): self.log.append(('scan', on))
        elif rule == 60: self.log.append(('detect', on))
        elif rule == 58: self.steal(by, on, w)
        elif rule == 65: self.eat(by, on, d, w)
        else: self.log.append((rule, on))

    def steal(self, by, on, w):
        """Rule 58 with 800B7F20."""
        if all(t == 255 for t in on.items): self.log.append(('says', 11)); return
        if not by.can(62):                                                                           # without Bandit
            r = self.two()
            if r % (by.level + by.spirit) < r % on.level: self.log.append(('says', 10)); return
        if not by.can(22): i = next((i for i, n in ((3, 1), (2, 16), (1, 64)) if self.byte() < n), 0)
        else: i = next((i for i, n in ((3, 32), (2, 32), (1, 64)) if on.items[i] != 255 and self.byte() < n), 0)      # Master Thief passes over what is not there
        item = on.items[i]
        if item == 255: self.log.append(('says', 10)); return
        on.items[i] = 255; self.thefts = min(9999, self.thefts + 1); self.log.append(('gets', item))
        if by.can(61): w.their |= 1; w.hp = self.two() % (by.level * on.level >> 1)
        if by.can(23): self.gil = min(9999999, self.gil + self.two() % ((by.level * on.level >> 2) + 1))

    def eat(self, by, on, d, w):
        """Rule 65: a monster weak enough is eaten; the action it teaches."""
        if not self.not_boss(on, w) or not self.alive_(on, w) or on.of(1): self.log.append(('says', 0x1D)); return
        if on.hp_max // d.row['power'] < on.hp: self.log.append(('says', 0x10)); return
        self.fall(on); self.log.append(('eaten', on.blue))

    # -- what comes of it ----------------------------------------------------------------------------------------------------------------------------
    def apply(self, by, on, d, w):
        """800B7954: takes and gives HP and MP; what changes in the target's statuses because it was struck."""
        if on.character and not by.character: self.answer(on, by, d)
        if w.marks & 0x40: on.shown |= 0x80; return
        if w.marks & 1:
            on.shown |= 0x20
            return
        how = d.row['how']
        if how & 8: self.remove(on, CONFUSED); self.remove(on, SLEEP)
        if how & 0x10: self.remove(on, VANISH)
        on.shown |= w.their
        if w.their & 1:
            if d.marks >> 7 & 3 == 1:
                n = w.hp * getattr(d, 'thrown_back', 0); w.hp = min(9999, n)
                if by.can(31): w.hp = min(9999, w.hp * 2)
            self.hurt(on, w.hp) if not w.their & 2 else self.mend(on, w.hp)
        if w.their & 8: self.points(on, w.mp, w.their & 0x10)
        by.shown |= w.own
        if w.own & 1: self.hurt(by, w.own_hp) if not w.own & 2 else self.mend(by, w.own_hp)
        if w.own & 8: self.points(by, w.own_mp, w.own & 0x10)
        s = self.r.sets[by.weapon['statuses']]
        if w.marks & 0x100 and on.hp and not (s & DEAD and on.now & UNMOVED): self.give(on, s)

    def answer(self, on, by, d):
        """800B065C: Counter (twice as often with Eye 4 Eye) and Return Magic; only the draw of chance is told."""
        if on.now & 0x42001103 or d.command > 0x2F: return
        if on.can(36) and d.row['how'] & 8:
            if self.percent() < on.spirit * (2 if on.can(39) else 1): self.log.append(('counter', on)); return
        if on.can(54) and d.row['how'] & 0x80: self.log.append(('returns', on))

    def hurt(self, u, n):
        """800BDB20."""
        if u.now & DEAD: u.shown = 0x20; return
        if u.now & PETRIFIED: u.lost_hp = 0; return
        u.turned = u.character << 11; u.hp = max(0, u.hp - s16(n)) if s16(n) < u.hp else 0; u.lost_hp = n & 0xFFFF
        if u.hp == 0: self.fall(u)

    def mend(self, u, n):
        """800BDC04."""
        if u.now & DEAD: u.shown = 0x20
        elif u.now & PETRIFIED: n = 0
        else: u.hp = min(u.hp_max, u.hp + s16(n))
        u.lost_hp = n & 0xFFFF

    def points(self, u, n, up):
        """800BDC64, 800BDCBC."""
        n = s16(n)
        if u.now & DEAD: u.shown = 0x20
        elif u.now & PETRIFIED: n = 0
        elif up: u.mp = u.mp + n if u.mp + n < u.mp_max else u.mp_max
        else: u.mp = u.mp - n if n < u.mp else 0
        u.lost_mp = n & 0xFFFF


JEWELS = {0x31: 0xE9, 0x33: 0xEA, 0x35: 0xE7, 0x3C: 0xE2, 0x3E: 0xE0, 0x40: 0xEB, 0x42: 0xE8, 0x43: 0xE8}


# -- the bench -------------------------------------------------------------------------------------------------------------------------------------
class Bench:
    """The program with made-up characters and monsters. What only draws, speaks or queues is stood in for by a note in `log`."""
    G, S, B, UNITS, DEED, CHANCE = 0x80140000, 0x80141000, 0x80144000, 0x80148000, 0x80150000, 0x8007B724

    def __init__(self, tables):
        from r3000 import Machine
        self.t = tables; self.r = Rules(tables); m = self.m = Machine(); m.load(0x80010000, tables.file('main')); m.load(Q.BATTLE, tables.file('0/11')); m.r[28] = 0x80070514; self.log = []
        note = lambda what, *regs: (lambda m: self.log.append((what,) + tuple(m.r[r] for r in regs)) or 0)
        m.hooks.update({0x800CD5C8: note('says', 4), 0x800EA1B0: note('gets', 4), 0x800EA164: note('loses', 4), 0x800CD75C: lambda m: 0, 0x800CD70C: lambda m: 0, 0x800EA0B4: lambda m: 0, 0x800C2250: lambda m: 0, 0x800CD808: note('scan', 4), 0x800CDC68: note('detect', 4),
                        0x800B1250: note('queue', 5), 0x8004AB7C: lambda m: 0, 0x800BCAA4: lambda m: 0, 0x800B81C4: lambda m: 0, 0x800CC044: lambda m: 0, 0x800C02D4: lambda m: 0, 0x800C0430: lambda m: 0, 0x800C0544: lambda m: 0, 0x800C0EC8: lambda m: 0, 0x800C1704: lambda m: 0,
                        0x800BD414: lambda m: 0, 0x800BD464: lambda m: 0, 0x800B3EF8: lambda m: 0, 0x800B3E7C: lambda m: 0, 0x800B4040: lambda m: 0, 0x800B41A4: lambda m: 0, 0x800B3DBC: lambda m: 0, 0x800B3D54: note('answers', 5), 0x80034070: lambda m: 0, 0x8004BF20: self.refill})
        m.hooks[0x8001D898] = lambda m: (m.write(m.r[4], bytes([m.r[5] & 255]) * m.r[6]), m.r[4])[1]                                 # the console's own memset
        self._w = lambda a, v: m._put(a, 4, v); self._h = lambda a, v: m._put(a, 2, v & 0xFFFF); self._b = lambda a, v: m._put(a, 1, v & 0xFF)

    def refill(self, m): raise RuntimeError('the chance bytes ran out')

    # characters
    def character(self, routine, m, *args, who=0):
        """Runs a routine on a character's record; the new record."""
        M = self.m; at = self.S + who * 0x90 + 0x3C; self._w(0x8006794C, self.G); self._w(self.G + 0x1C, self.S); M.write(at, m.pack()); M.call(routine, *args); return Character(M.bytes(at, 0x90))

    # battle
    def put(self, units, by, on, d, chance, battle):
        M = self.m; M.write(self.G, bytes(0xF000)); M.write(self.DEED, bytes(0x100)); w, h, b = self._w, self._h, self._b; w(0x8006794C, self.G); w(self.G + 0x1C, self.S); w(self.S + 0x8E4, self.B); w(self.B + 0x6F8, self.UNITS); w(self.G + 0x24, {8: 0, 10: 1, 14: 2}[battle.combo] << 8)
        w(self.B + 0x1330, self.DEED); w(self.B + 0x1088, self.DEED + 0x40); w(self.B + 0x11C0, self.B + 0x2400); w(self.B + 0x2400 + 0x28, self.B + 0x2500)
        M.write(self.B + 0x154C, self.t.bytes('statuses')); M.write(self.B + 0x16CC, self.t.bytes('actions')); M.write(self.B + 0x22CC, self.t.bytes('status_sets')); w(self.B + 0x132C, battle.marks); b(self.B + 0xD83, battle.surprise)
        w(self.S + 0x560, battle.gil); h(self.S + 0x568, battle.frogs); h(self.S + 0x56A, battle.thefts); h(self.S + 0x56C, battle.dragons); b(0x8007AFB0, battle.surge); M.write(self.S + 0x574, bytes(x for k, v in battle.stock.items() for x in (k, v)).ljust(512, b'\0'))
        for i, u in enumerate(units):
            a = self.UNITS + 0x400 * i; u.at = a; w(a, a + 0x400 if i + 1 < len(units) else 0); info = self.B + 0x488 + u.number * 0x18; mon = self.B + 0x4E8 + 0x50 * i
            for n, o in Unit.KEYS.items(): b(a + o, getattr(u, n))
            for n, o in Unit.WORDS.items(): w(a + o, getattr(u, n))
            for n, o in Unit.HALVES.items(): h(a + o, getattr(u, n))
            for j, o in enumerate((0x98, 0x9C, 0xA0, 0xA4, 0xC4, 0x74, 0x24)): w(a + o, a + 0x100 + 0x40 * j)
            w(a + 0x9C, a + 0x300); w(a + 0x350, a + 0x360); w(a + 0xA4, a + 0x280); w(a + 0xC4, a + 0x380); w(a + 0x380, u.support[0]); w(a + 0x384, u.support[1]); q = u.weapon; M.write(a + 0x240, struct.pack('<BBHBBBB', q['marks'], q['statuses'], 0, q['rule'], q['power'], q['element'], q['rate']))
            h(a + 0x280 - 0x40, u.weapon['marks'] | u.weapon['statuses'] << 8); h(a + 0x100 + 0x40 * 6, u.hp_max); h(a + 0x100 + 0x40 * 6 + 2, u.mp_max)
            w(a + 0x24, a + 0x390); h(a + 0x390, u.hp_max); h(a + 0x392, u.mp_max); w(a + 0x74, a + 0x3A0); M.write(a + 0x3A0, struct.pack('<BBHBBBB', q['marks'], q['statuses'], 0, q['rule'], q['power'], q['element'], q['rate']))
            w(a + 0x68, u.character | u.number << 1 | u.row << 8 | u.still << 25 | (not u.gone) << 28); h(a + 0x100 + 0x40 * 2 + 0x22, u.turned); h(a + 0xB0, 1 << i)
            w(info, mon); b(mon + 2, u.family); b(mon + 0x27, u.blue); M.write(info + 8, bytes(u.items)); b(self.S + u.number * 0x90 + 0x75, u.wand); w(self.S + u.number * 0x90 + 0x70, u.first_row << 9); b(self.S + u.number * 0x90 + 0x46, u.group)
        a = self.DEED; e = d.row; M.write(a + 0x20, struct.pack('<IBBBBBBBBHH', e['aim'], e.get('rule', 0), e['power'], e['element'], e['rate'], e.get('how', 0), e.get('statuses', 0) & 0xFF, 0, 0, 0, 0)); w(a + 4, by.at); w(a + 8, a + 0x20); h(a + 12, d.targets); b(a + 14, d.command); b(a + 15, d.number); w(a + 16, d.spread | d.marks)
        M.write(self.CHANCE, bytes(chance)); w(0x8007B720, self.CHANCE)

    def act(self, rule, units, by, on, d, chance, battle):
        """Runs 800B44C0; the units afterwards as plain values, how much chance was used."""
        self.log.clear(); self.put(units, by, on, d, chance, battle); self.m.call(0x800B44C0, by.at, on.at, self.DEED, rule); return [self.look(u) for u in units], self.m._get(0x8007B720, 4) - self.CHANCE

    def leavings(self, leaves, card, chance, have):
        """800C12CC on a monster's record of the battle state; the list of items and the card won."""
        M = self.m; a = self.UNITS; M.write(a, bytes(0x50)); M.write(a + 0x48, bytes(leaves)); self._w(a + 0x4C, card); M.write(0x800FDF30, bytes(12) + b'\xff' * 16); self._b(0x800FDF4C, 3 if have else 255); M.write(self.CHANCE, bytes(chance)); self._w(0x8007B720, self.CHANCE); M.call(0x800C12CC, a)
        got = M.bytes(0x800FDF3C, 16); won = M.bytes(0x800FDF4C, 1)[0]; return [x for x in got if x != 255], None if have or won == 255 else won

    def spoils(self, characters, points, experience, gil, alive):
        """The program 0/101: 801F0C0C, then for each its experience and points; what they learn."""
        M = self.m; M.load(Q.MENU, self.t.file('0/101')); M.hooks[0x800625F8] = lambda m: 0; M.hooks[0x801F21DC] = lambda m: self.log.append((m.r[4], m.r[5] & 255)) or 0; self._w(0x8006794C, self.G); self._w(self.G + 0x1C, self.S)
        for i, m in enumerate(characters): at = self.S + i * 0x90 + 0x3C; M.write(at, m.pack()); self._w(self.S + 0x54C + 4 * i, at)
        self._w(0x800FDF30, gil); self._w(0x800FDF34, experience); self._h(0x800FDF38, points); self._b(0x800FDF3A, sum(1 << i for i, x in enumerate(alive) if x)); M.write(0x800FDF3C, b'\xff' * 17); M.call(0x801F0C0C); M.call(0x801F2BBC); out = []; self.log.clear()
        for i in range(4):
            if alive[i]: a, b = M.call(0x801F26F8, i), M.call(0x801F20A8, i); M.call(0x801F1A04, i, b); out.append((a, b))
            else: out.append((0, 0))
        return out, M._get(0x801F7B18, 4), [Character(M.bytes(self.S + i * 0x90 + 0x3C, 0x90)).points for i in range(4)], list(self.log)

    def look(self, u):
        g = self.m._get; a = u.at; out = {n: g(a + o, 1) for n, o in Unit.KEYS.items()}; out.update({n: g(a + o, 4) for n, o in Unit.WORDS.items()}); out.update({n: g(a + o, 2) for n, o in Unit.HALVES.items()}); f = g(a + 0x68, 4)
        out['row'] = f >> 8 & 3; out['ticks'] = [g(a + 0x40 + 2 * i, 2) for i in range(3)]; out['last'] = [g(a + 0x46 + 2 * i, 2) for i in range(16)]; out['items'] = list(self.m.bytes(self.B + 0x488 + u.number * 0x18 + 8, 4)); return out


def plain(u): out = {n: getattr(u, n) & (0xFF if n in Unit.KEYS else 0xFFFF if n in Unit.HALVES else 0xFFFFFFFF) for t in (Unit.KEYS, Unit.WORDS, Unit.HALVES) for n in t}; out.update(row=u.row, ticks=u.ticks, last=u.last, items=u.items); return out


SAME = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 16, 17, 18, 19, 20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 39, 40, 41, 42, 43, 44, 45, 46, 48, 49, 50, 51, 52, 53, 54, 55, 58, 59, 60, 62, 63, 65, 66, 67, 68, 69, 70, 71, 72, 73, 74, 75, 76, 77, 83, 84, 85, 86, 87,
        88, 89, 90, 91, 92, 93, 94, 95, 96, 97, 98, 99, 100, 101, 102, 103, 104, 105, 107, 108, 109]


def someone(rng, R, i, character):
    pick = lambda *n: 0 if rng.random() < .6 else rng.choice(n); bits = lambda n, p: sum(1 << i for i in range(n) if rng.random() < p); hp = rng.choice([50, 400, 2500, 9999, 30000 if not character else 9999]); mp = rng.choice([0, 20, 300, 999]); s = rng.choice([0, .03, .08]); q = dict(rng.choice(R.weapons)); q['marks'] = rng.randrange(4)
    u = Unit(character=character, number=i, speed=rng.randrange(1, 51), strength=rng.randrange(1, 100), magic=rng.randrange(1, 100), spirit=rng.randrange(1, 51), guard=rng.randrange(0, 120), evade=rng.choice([0, 5, 30, 80]), magic_guard=rng.randrange(0, 120), magic_evade=rng.choice([0, 5, 30, 80]),
             none=pick(1, 8, 64), absorbs=pick(1, 2, 16), half=pick(1, 4, 255), weak=pick(1, 32, 255), stronger=pick(1, 255), trance=rng.randrange(255), level=rng.randrange(2, 100), tempo=10, never=bits(32, .04), always=bits(32, .02), now=bits(32, s), hp_max=hp, mp_max=mp, mp=rng.randrange(mp + 1),
             support=[bits(32, rng.choice([0, .15])), bits(32, rng.choice([0, .15]))] if character else [0, 0], weapon=q, row=rng.randrange(2), turned=rng.choice([0, 0x800]), family=pick(1, 2, 16, 32, 128), items=[rng.choice([255, 236, 1]) for _ in range(4)], wand=rng.choice([1, 8, 60]), group=rng.randrange(16), first_row=rng.randrange(2),
             still=rng.random() < .1, blue=rng.randrange(78, 100))
    u.hp = rng.randrange(1, hp + 1)
    if u.now & DEAD: u.hp = 0
    return u


def compare(tables, cases, seed=9, only=None, say=print):
    """[(what, first difference)] of the rules against the program."""
    import copy
    rng = random.Random(seed); T = Bench(tables); R = T.r; bad = {}; done = 0
    for case in range(cases if not only else 0):
        m = Character(); m.level = rng.randrange(1, 99); k = rng.randrange(20); m.looks = k << 12 | 0; m.worn = [rng.choice([255, rng.randrange(224)]) for _ in range(5)]; m.kept = [rng.choice([0, rng.randrange(400), rng.randrange(65536)]) for _ in range(5)]; m.support = [rng.choice([0, rng.getrandbits(32), 0x1E0]) for _ in range(2)]; m.stones_max = rng.randrange(100); m.stones = rng.randrange(m.stones_max + 1)
        m.hp = rng.randrange(1, 9999); m.mp = rng.randrange(999); m.hp_max = 9999; m.mp_max = 999; m.experience = rng.randrange(9999999); new = rng.randrange(1, 100)
        for earned in (0, 1):
            a = copy.deepcopy(m); R.level(a, new, earned=bool(earned)); b = T.character(0x80032C4C, m, 0, new, 0, earned); done += 1
            for n in Character.FIELDS:
                if getattr(a, n) != getattr(b, n): bad.setdefault('level %d' % earned, (n, getattr(b, n), getattr(a, n), m.set))
    for case in range(cases if not only else 0):
        leaves = [rng.choice([255, rng.randrange(256)]) for _ in range(4)]; card = rng.choice([255, rng.randrange(100)]); have = rng.random() < .3; chance = [rng.choice([0, 1, 31, 32, 95, 96, rng.randrange(256)]) for _ in range(524)]; done += 1
        a, b = T.leavings(leaves, card, chance, have), leavings(leaves, card, iter(chance).__next__, have)
        if a != b: bad.setdefault('leavings', (leaves, card, a, b))
        team = []; alive = [rng.random() < .8 for _ in range(4)]
        for i in range(4):
            m = Character(); m.looks = i | rng.randrange(16) << 12; m.level = 5; m.hp = 50; m.experience = 1000; m.worn = [rng.choice([255, rng.randrange(224)]) for _ in range(5)]; m.support = [rng.getrandbits(32), rng.getrandbits(32)]
            m.points = [rng.randrange(R.points[m.set * 48 + j]['points'] + 1) if rng.random() < .5 else 0 for j in range(48)]; team.append(m)
        experience, points, gil = rng.randrange(100000), rng.randrange(12), rng.randrange(60000); a = T.spoils(team, points, experience, gil, alive); shares, money = share(experience, points, gil, [({192 + n for n in range(64) if m.support[n >> 5] >> (n & 31) & 1}, x) for m, x in zip(team, alive)])
        known = [(i, q) for i, m in enumerate(team) if alive[i] for q in R.learn(m, shares[i][1])]
        if (a[0], a[1], a[2], a[3]) != (shares, money, [m.points for m in team], known): bad.setdefault('spoils', (a[:2], (shares, money), a[3], known))
    for rule in only or SAME:
        for case in range(cases):
            units = [someone(rng, R, i, i < 3) for i in range(6)]; by, on = rng.choice(units), rng.choice(units); by.now &= ~DEAD; by.hp = by.hp or 7; units[5].now &= ~DEAD; units[5].hp = units[5].hp or 9
            row = dict(rng.choice(R.actions)); row['rule'] = rule; row['rate'] = rng.choice([row['rate'], 40, 255, 3]) or 5; row['power'] = row['power'] or 3; number = rng.randrange(224, 254) if rule in (62, 69, 70, 71, 72, 73, 74, 75, 76, 77) else rng.randrange(88) if rule == 42 else rng.choice([0, 0x2E] + list(JEWELS) + [0x4A])
            if rule == 52: row['power'] = 247
            if rule == 18: row['aim'] = row['aim'] & ~0x1FF00 | rng.choice([0x3800, 0x100])
            d = Deed(row, rng.choice([1, 0x14, 0x1D, 0x31]), number, rng.randrange(3), rng.choice([0, 0x400, 0x200]), 1 << units.index(on)); chance = [rng.randrange(256) if rng.random() < .7 else rng.choice([0, 1, 9, 10, 15, 16, 17, 31, 32, 33, 63, 64, 96, 170, 171]) for _ in range(524)]
            state = dict(gil=rng.randrange(1000000), stock={247: 3, 224: 9, 225: 4, 233: 50, 254: 7}, frogs=rng.randrange(200), thefts=rng.randrange(300), dragons=rng.randrange(200), marks=rng.choice([0, 0x400, 4]), surprise=rng.random() < .3, clock=rng.choice([8, 10, 14])); surge = rng.randrange(1, 20)
            old = copy.deepcopy((units, d)); i, j = units.index(by), units.index(on); B = Battle(R, None, units, **state); B.surge = surge
            try: theirs, used = T.act(rule, units, by, on, d, chance, B)
            except Exception as e: bad.setdefault('rule %d' % rule, ('the program stopped', repr(e))); break
            stream = iter(chance); count = [0]
            def one(): count[0] += 1; return next(stream)
            units2, d2 = old; C = Battle(R, one, units2, **state); C.surge = surge; C.act(rule, units2[i], units2[j], d2); done += 1
            mine = [plain(u) for u in units2]; diff = [(q, n, a[n], b[n]) for q, (a, b) in enumerate(zip(theirs, mine)) for n in a if a[n] != b[n]]
            if used != count[0]: diff.append(('chance', used, count[0]))
            if T.m._get(T.S + 0x560, 4) != C.gil: diff.append(('gil', T.m._get(T.S + 0x560, 4), C.gil))
            if diff: bad.setdefault('rule %d' % rule, ('case %d, %d on %d' % (case, i, j), diff[:4])); break
    return bad, done


#: what a vector says of a fighter, in this order: before the deed all of it, afterwards from `speed` to `lost_mp`, then ticks, last, items and row
SAID = ('character', 'number', *Unit.KEYS, *Unit.WORDS, *Unit.HALVES, 'hp_max', 'mp_max', 'support', 'weapon', 'row', 'turned', 'family', 'items', 'wand', 'group', 'first_row', 'still', 'blue')


def vectors(rules, cases, seed=11, only=None):
    """Lines of whole numbers, one deed each, worked out by the reference rules, for a program that has them again (FFSeraph tests/neutral_ff9_blows.cpp): the rule, who, whom, command, number, spread, marks, targets; the row (aim, power, element, rate, how, statuses, mp);
    gil, frogs, thefts, dragons, marks of the battle, surprise, clock, surge; the bag (how many, item, count ...); the chance used (how many, bytes); how many fight and each of them (SAID); then what is left: gil and each of them again."""
    import copy
    rng = random.Random(seed); flat = lambda v: [int(x) for q in v for x in (flat(q) if isinstance(q, (list, tuple)) else flat(q.values()) if isinstance(q, dict) else [q])]
    for rule in only or SAME:
        for _ in range(cases):
            units = [someone(rng, rules, i, i < 3) for i in range(6)]; units[2].number = rng.choice([2, 3]); by, on = rng.choice(units), rng.choice(units); by.now &= ~DEAD; by.hp = by.hp or 7; units[5].now &= ~DEAD; units[5].hp = units[5].hp or 9
            row = dict(rng.choice(rules.actions)); row['rate'] = rng.choice([row['rate'], 40, 255, 3]) or 5; row['power'] = row['power'] or 3; row['how'] = rng.choice([row['how'], 0x88, 0]); number = rng.randrange(224, 254) if rule in (62, 69, 70, 71, 72, 73, 74, 75, 76, 77) else rng.randrange(88) if rule == 42 else rng.choice([0, 0x2E] + list(JEWELS) + [0x4A])
            if rule == 52: row['power'] = 247
            if rule == 18: row['aim'] = row['aim'] & ~0x1FF00 | rng.choice([0x3800, 0x100])
            d = Deed(row, rng.choice([1, 0x14, 0x1D, 0x31]), number, rng.randrange(2), rng.choice([0, 0x400, 0x200]), 1 << units.index(on)); state = dict(gil=rng.randrange(1000000), stock={247: 3, 224: 9, 225: 4, 233: 50, 254: 7}, frogs=rng.randrange(200), thefts=rng.randrange(300), dragons=rng.randrange(200), marks=rng.choice([0, 0x400, 4]), surprise=rng.random() < .3, clock=rng.choice([8, 10, 14]))
            surge = rng.randrange(1, 20); used = []; before = [flat(getattr(u, n) for n in SAID) for u in units]; i, j = units.index(by), units.index(on)
            def one(): used.append(rng.randrange(256) if rng.random() < .7 else rng.choice([0, 1, 9, 10, 15, 16, 17, 31, 32, 33, 63, 64, 96, 170, 171])); return used[-1]
            B = Battle(rules, one, units, **state); B.surge = surge; B.act(rule, by, on, d)
            out = [rule, i, j, d.command, number, d.spread, d.marks, d.targets, *(row[n] for n in ('aim', 'power', 'element', 'rate', 'how', 'statuses', 'mp')), state['gil'], state['frogs'], state['thefts'], state['dragons'], state['marks'], int(state['surprise']), state['clock'], surge,
                   len(state['stock']), *flat(state['stock'].items()), len(used), *used, len(units), *flat(before), B.gil]
            for u in units: p = plain(u); out += flat([[p[n] for n in (*Unit.KEYS, *Unit.WORDS, *Unit.HALVES)], u.ticks, u.last, u.items, u.row])
            yield ' '.join(map(str, out))


WORDS = {1: 'a blow with the weapon: strength', 2: 'a blow: strength and spirit, their mean', 3: 'a blow: strength and speed, their mean', 4: 'a blow: strength and magic, their mean', 5: 'a blow: anything up to the strength', 6: 'a blow that drains HP', 7: 'a blow whose power grows with the level', 8: 'a blow of a monster',
         9: 'magic', 10: 'a cure by magic', 11: 'brings statuses', 12: 'takes statuses away', 13: 'brings back to life: most HP x (spirit + power) in 100', 14: 'kills', 15: 'drains MP: a quarter of a spell', 16: 'drains HP', 17: 'a share of the most HP', 18: 'magic past the guard, of any strength up to magic and level',
         19: 'a skill: weapon x power / 10', 20: 'a skill against the magic guard', 21: 'magic; past the guard and stronger on somebody of the same level', 22: 'kills whose level can be divided by the rate', 23: 'magic on whose level can be divided by the rate', 24: 'lowers both guards of whose level can be divided', 25: 'kills, or leaves few HP; never misses',
         26: 'power x 100 + rate', 27: 'kills or leaves few HP, if it lands', 28: 'power x 100 + rate, only with 1 HP left', 29: 'the HP the user has lost', 30: 'a third of the most HP of the user, a cure', 31: 'takes any part of the MP', 32: 'a skill that costs an eighth of the most HP', 33: 'halves the guard', 34: 'strength down a quarter',
         35: 'halves the magic guard', 36: 'magic down a quarter', 37: 'mends a share of HP and MP', 38: 'by thrown gil: power, level, spirit and what is owned', 39: 'a skill that takes MP too', 40: 'the HP the target has lost, to every enemy', 41: 'MP for everybody, up to twice the level of the target', 42: 'a thrown weapon', 43: 'raises strength',
         44: 'raises magic', 45: 'gives itself up: all HP and MP to the others', 46: 'the statuses of the weapon', 48: 'the landing of a jump', 49: 'Phoenix: a blow on them, life for us', 50: 'the Six Dragons: chance fills or empties HP and MP', 51: 'a weakness to the element', 52: 'an item used on everybody', 53: 'Lucky Seven', 54: 'turns them round',
         55: 'the other row', 56: 'tries to flee', 57: 'flees', 58: 'steals', 59: 'shows HP, MP, weakness', 60: 'shows what it carries', 61: 'everybody with few HP strikes', 62: 'heals; breaks what is of stone', 63: 'sword and magic', 64: 'nothing', 65: 'eats', 66: 'frogs caught x level', 67: 'items stolen x half the speed', 68: 'dragons slain, squared',
         69: 'an item for HP', 70: 'an item for MP', 71: 'all HP and MP', 72: 'an item for life', 73: 'an item against statuses', 74: 'a jewel: power x how many are owned', 75: 'as 74, but hurts', 76: 'a tent: half of HP and MP, perhaps a bite', 77: '9999', 83: 'the landing of a jump on all', 84: 'finds ore', 85: 'a summon: a jewel each makes it stronger',
         86: 'Atomos', 87: 'Odin', 88: 'blows itself up', 89: 'the two change their HP', 90: 'halves both guards', 91: 'a share of the HP there are', 92: 'gives an item', 93: 'leaves 1 to 9 HP and brings statuses', 94: 'takes half the magic, doubles its own', 95: 'takes half the strength, doubles its own', 96: 'Trance', 97: 'statuses, but not for some',
         98: 'a blow, but not for some', 99: 'level x power', 100: 'a blow of a monster by strength', 101: 'steals from us', 102: 'a blow that steals', 103: 'brings statuses, always', 104: 'doubles each time', 105: 'any statuses, 1 in 8 each', 106: 'comes back', 107: 'a blow that throws into the other row', 108: 'as 11, not on bosses', 109: 'makes small or big again'}


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc', nargs='?'); A.add_argument('--bench', action='store_true'); A.add_argument('--cases', type=int, default=40); A.add_argument('--character', type=int); A.add_argument('--level', type=int, default=1); A.add_argument('--rules', action='store_true'); A.add_argument('--vectors', metavar='FILE', help='with --cases: deeds worked out by these rules, for another program that has them')
    a = A.parse_args()
    if a.rules:
        for n, w in WORDS.items(): print('%3d  %s' % (n, w))
    if not a.disc: return
    t = Q.Tables(X.Disc(a.disc))
    if a.bench: bad, done = compare(t, a.cases); print('\n'.join('%s: %s' % q for q in bad.items()) or 'ok: %d cases, %d rules of battle, levels, spoils and learning as in the program' % (done, len(SAME))); return bool(bad)
    if a.vectors:
        with open(a.vectors, 'w') as f: n = sum(1 for line in vectors(Rules(t), a.cases) if f.write(line + '\n'))
        print('%d deeds' % n); return
    if a.character is not None:
        R = Rules(t); m = Character(); m.looks = a.character << 12; m.worn = list(t.row('worn_at_first', a.character)['worn']); R.level(m, a.level, True)
        print('%s, level %d: HP %d, MP %d, stones %d; speed %d, strength %d, magic %d, spirit %d; defence %d, evade %d, magic defence %d, magic evade %d; wears %s' % (t.character(WHO[a.character]), a.level, m.hp_max, m.mp_max, m.stones_max, *m.values, ', '.join(map(t.item, m.worn))))


if __name__ == '__main__':
    sys.exit(main())
