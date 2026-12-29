#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA): what its monsters do and when, from four tables of monster.chaindata.

  python3 tools/ff4_nds_minds.py GAME.nds                     every monster's plan, what changes it, what it answers with
  python3 tools/ff4_nds_minds.py GAME.nds --monster NUMBER    one of them
  python3 tools/ff4_nds_minds.py GAME.nds --check [--cases N] every number leads to a row; the questions equal to the program's (overlay 1, 0212DBD4)

A monster has one row of monster_minds: a plan (up to ten steps, each a deed and at whom), up to four other plans that take its place while a question is fulfilled,
and up to five answers to what was just done. The first that is fulfilled counts, in the order of the row; a plan begins anew when it takes over. A question is a
number of 64 bits, each bit one thing that must be so (ASKS). Read-only on its input.
"""
import argparse
import os
import random
import re
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_nds as Q
import ff4_nds_rules as R

#: 0212DBD4: bit -> what is asked. "it" is the monster itself, "the deed" what was done last
ASKS = {0: 'it has fallen', 1: 'it is stone', 2: 'it is a toad', 3: 'it is silenced', 5: 'it is blind', 6: 'it is poisoned', 7: 'it is near death (Tornado)', 8: 'it is paralyzed', 9: 'it sleeps',
        10: 'it is confused', 11: 'it is turning to stone', 12: 'it is the last one standing', 13: 'its HP are at 30 in 100 or less', 14: 'a spell with Stop hit it', 15: 'Attack hit it',
        18: 'a summon hit it', 19: 'fire hit it', 20: 'ice hit it', 21: 'lightning hit it', 22: 'wind hit it', 23: 'earth hit it', 24: 'holy hit it', 25: 'its HP are at 60 in 100 or less',
        26: 'a spell without an element hit it', 28: 'Jump hit it', 29: 'its HP are 20,000 or less', 30: 'its own count of tenths of its HP has gone down (Demon Wall)', 31: 'nothing can reach it (mark 30)',
        32: 'its HP are 10,000 or less', 33: 'its stage is 1', 34: 'only its own kind stands', 35: 'a spell hit it', 36: 'it lost HP or MP', 37: 'no #165 stands', 38: 'its stage is 2',
        39: 'its second stage is 1', 40: 'its HP are 700 or less', 41: 'a blow hit it', 42: 'its HP are 100 or less', 43: 'a member has fallen', 44: 'Reflect lies on it', 45: 'its HP are 40,000 or less',
        46: 'its HP are 1 or less', 47: 'its stage is 0', 48: 'Steal hit it', 49: 'no other of its kind stands', 50: 'Doom lies on every member', 51: 'an element it is weak to hit it',
        52: 'no Reflect lies on it', 53: 'an order was given to it', 54: 'its HP are 1,000 or less', 55: 'its stage is not 2', 56: 'its HP are at 20 in 100 or less, or at 50 or more', 57: 'its HP are at 40 in 100 or less',
        58: 'its second stage is 0', 59: 'its HP are above 20 in 100', 60: 'its HP are at 80 in 100 or less', 61: 'a monster is stone', 62: 'its HP are at 20 in 100 or less'}
#: 0212D170; # and a number is a monster
WHOM = {0: '', 1: 'a member', 2: 'one of the monsters', 3: 'one of the monsters', 4: 'all members', 5: 'who did it', 6: 'the other monsters', 7: 'itself', 8: 'the fallen monsters', 9: '#174',
        10: 'everybody', 11: 'all monsters', 12: '#201'}
#: deeds that the game does not name, most of them the trick of one boss (0211FBF8 finds their routine in the list at 02145D24; read, HIGH). # and a number is a monster
TRICKS = {60: 'wait', 84: 'explode', 3000: 'drop tentacles until one fewer is left than tenths of its HP', 3001: 'turn into mist', 3002: 'take shape again', 3003: 'swell up (#234 with the same HP)',
          3004: 'tell the Skulnants to strike', 3005: 'become #171 with full HP', 3006: 'hide in the whirlwind', 3007: 'come out of the whirlwind', 3008: 'join into #179 (battle 929)', 3009: 'fall apart into six dolls (battle 928)',
          3010: 'a deed of Rydia in the battle with Golbez', 3011: 'nothing that is known', 3012: 'climb into #184 (battle 932)', 3013: 'become #185 with full HP', 3014: 'open its cloak', 3015: 'close its cloak',
          3016: 'show the skins of who they were', 3017: 'raise its sword', 3018: 'fall', 3019: 'come a step nearer', 3020: 'turn to the next face', 3021: 'turn to the face before', 3022: 'withdraw into its shell',
          3023: 'lose the water', 3024: 'give way to the next of the four fiends', 3025: 'come out of its shell and gather water', 3026: 'scan for intruders', 3027: 'change the colour of its eyes',
          3028: 'be weak to another of lightning, ice and fire and absorb all the rest', 3030: 'shake', 3031: 'show its true form (battle 953, full HP)', 3032: 'hatch', 3033: 'count down', 3034: 'give an order',
          3038: 'let #120 or #118 out, by even chance'}
#: 3032: what hatches from which egg; 3024: who comes after whom; 3006 and 3007: the monster that takes the place
HATCHES, AFTER, WIND = {228: 86, 229: 100, 230: 121, 231: 124, 232: 85, 233: 118}, {197: 199, 199: 200, 225: 200, 200: 198, 226: 198}, {175: 176, 200: 226}
SPELLS = (5, 6, 17, 65, 52)                                                # commands that cast: Black Magic, White Magic, Dualcast, Twincast, Recall
FALLEN = {0: 9, 1: 3, 2: 4, 3: 5, 5: 7, 6: 8, 7: 10, 8: 0, 9: 1, 10: 2, 11: 11}          # bits 0 to 11 -> the condition
ELEMENTS = {19: 0x20, 20: 0x10, 21: 8, 22: 0x200, 23: 0x80, 24: 0x100}
AT_MOST = {29: 20000, 32: 10000, 40: 700, 42: 100, 45: 40000, 46: 1, 54: 1000}


def of_most(most, tenths):
    """tenths / 10 of the HP as the program reckons them, in numbers of 32 bits with a point."""
    f32 = lambda x: struct.unpack('<f', struct.pack('<f', x))[0]
    return f32(f32(most) * f32(tenths / 10))


class Deed:
    """What was done last: by whom (a Battler), with which command, thing and spell, and what the battle calls it; whom it was aimed at; `back` for what Reflect sent on."""

    def __init__(self, by, command, thing=-1, spell=-1, action=0, at=(), back=False):
        self.by, self.command, self.thing, self.spell, self.action, self.at, self.back = by, command, thing, spell, action, at, back


class Minds:
    def __init__(self, game):
        self.game = game if isinstance(game, Q.Game) else Q.Game(game)
        self.plans = {r['number']: (r['by_chance'], [(r['does_%d' % k], r['whom_%d' % k]) for k in range(1, 11)]) for r in self.game.table('monster_plans')}
        self.when = {r['number']: (r['gives'], r['asks'] | r['asks_high'] << 32) for r in self.game.table('monster_when')}
        self.answers = {r['number']: [(r['does_%d' % k], r['whom_%d' % k], r['chance_%d' % k]) for k in (1, 2)] for r in self.game.table('monster_answers')}
        self.minds = {r['monster']: (r['plan'], [r['instead_%d' % k] for k in range(1, 5) if r['instead_%d' % k] >= 0], [r['answers_%d' % k] for k in range(1, 6) if r['answers_%d' % k] >= 0])
                      for r in self.game.table('monster_minds')}
        self.names, self.monsters = self.game.names(), self.game.monster_names()
        self.book = R.spells(self.game)
        self.things = {r['number']: r['casts'] for r in self.game.table('items')}
        self.flags = {r['number']: r['flags'] for r in self.game.table('ability')}

    def steps(self, plan):
        """The steps up to the end mark."""
        out = []
        for does, whom in self.plans[plan][1]:
            if does == -1: break
            out.append((does, whom))
        return out

    def _named(self, text):
        return re.sub(r'#(\d+)', lambda m: self.monsters.get(int(m.group(1)), 'monster ' + m.group(1)), text)

    def whom(self, w):
        """At whom a deed is aimed, '' where the deed says it itself."""
        return self._named(WHOM.get(w, 'whom %d' % w))

    def deed_name(self, does):
        return 'nothing' if does == 0 else self.names.get(does) or (self._named(TRICKS[does]) if does in TRICKS else 'trick %d' % does)

    def asked(self, bits):
        return self._named(' and '.join(ASKS.get(k, 'question %d' % k) for k in range(64) if bits >> k & 1)) or 'always'

    def plan_text(self, plan):
        by_chance = self.plans[plan][0]
        return ('one of: ' if by_chance and len(self.steps(plan)) > 1 else '') + ', '.join(self.deed_name(d) + (' at ' + self.whom(w) if d and w else '') for d, w in self.steps(plan)) or 'nothing'

    def tell(self, monster):
        """Lines that say what a monster does."""
        plan, instead, answers = self.minds[monster]
        out = [self.plan_text(plan)]
        for w in instead: out.append('when %s: %s' % (self.asked(self.when[w][1]), self.plan_text(self.when[w][0])))
        for w in answers:
            row = [(d, t, c) for d, t, c in self.answers[self.when[w][0]] if d != -1]
            out.append('answer when %s: %s' % (self.asked(self.when[w][1]), ', then '.join('%s%s%s' % (self.deed_name(d), ' at ' + self.whom(t) if t else '', '' if c >= 100 else ' (%d in 100)' % c) for d, t, c in row)))
        return out

    # the questions
    def fulfilled(self, k, me, deed=None, stage=(0, 0), out_of_reach=False):
        """One bit of a question, for all that one battler and one deed decide. None for the others."""
        hp, most = R.hp_of(me)
        if k in FALLEN: return bool(me.has(FALLEN[k]))
        if k in AT_MOST: return hp <= AT_MOST[k]
        if k in (13, 25, 57, 60, 62): return hp <= of_most(most, {13: 3, 25: 6, 57: 4, 60: 8, 62: 2}[k])
        if k == 56: return hp <= of_most(most, 2) or hp >= of_most(most, 5)
        if k == 59: return hp > of_most(most, 2)
        if k in (44, 52): return bool(me.has(R.REFLECT)) == (k == 44)
        if k in (33, 38, 47, 55): return stage[0] == {33: 1, 38: 2, 47: 0}[k] if k != 55 else stage[0] != 2
        if k in (39, 58): return stage[1] == (1 if k == 39 else 0)
        if k == 31: return out_of_reach
        if deed is None: return False if k in (14, 15, 18, 28, 35, 41, 48, 51, 53) or k in ELEMENTS or k == 26 else None
        other, there = deed.by.index != me.index, me.index in deed.at
        struck = there and not deed.back or deed.back
        if k in (15, 28, 48): return deed.action == {15: 1, 28: 31, 48: 7}[k] and there
        if k == 53: return deed.action == 3034 and there
        if k == 18: return other and deed.command == 13 and there
        if k == 41: return other and there and bool(self.flags.get(deed.action, 0) & 0x100)
        if k == 14:
            s = self.book.get(deed.spell)
            return bool(other and s and s['condition'] >> 16 & 1 and struck)
        if k == 51:
            s = self.book.get(deed.spell)
            return bool(struck and (s['element'] if s else R.attack_of(deed.by)['element']) & R.magic_of(me)['weak'])
        if k == 35 or k in ELEMENTS or k == 26:
            if not other: return False
            if deed.command == 4:
                casts = self.things.get(deed.thing, -1)
                s = self.book.get(casts)
                if casts < 0 or s is None or s['group'] == 4: return False
            elif deed.command in SPELLS: s = self.book.get(deed.spell)
            else: return False
            if k != 35 and (s is None or (s['element'] != 0 if k == 26 else not s['element'] & ELEMENTS[k])): return False
            return bool(struck)
        return None


def check(rom, cases=400, seed=7, say=print):
    m, bad = Minds(Q.Game(rom)), 0

    def ok(text, good):
        nonlocal bad
        say(('ok    ' if good else 'FAIL  ') + text); bad += not good
    used = {w for p, i, a in m.minds.values() for w in i} | set(), {w for p, i, a in m.minds.values() for w in a}
    ok('%d minds: every plan, question and answer is there' % len(m.minds), all(p in m.plans for p, i, a in m.minds.values()) and all(m.when[w][0] in m.plans for w in used[0]) and all(m.when[w][0] in m.answers for w in used[1]))
    deeds = {d for _c, p in m.plans.values() for d, _w in p} | {d for a in m.answers.values() for d, _w, _c in a}
    ok('every deed is a row of ability, 0 or the end mark; every target is one of the 13 kinds', deeds <= set(m.flags) | {0, -1} and {w for _c, p in m.plans.values() for _d, w in p} | {w for a in m.answers.values() for _d, w, _c in a} <= set(WHOM))
    ok('every bit of a question that is set has a meaning', all(not bits >> k & 1 or k in ASKS for _g, bits in m.when.values() for k in range(64)))
    f, rnd = R.Fight(rom), random.Random(seed)
    b, c = f.b, f.c
    row, battle, front = b.alloc(16), b.alloc(0x1300), b.alloc(0x40)
    c.hook(0x02099314, lambda c: row)
    asked = [k for k in ASKS if m.fulfilled(k, R.Battler(), Deed(R.Battler(index=1), 1)) is not None]
    wrong = None
    for i in range(cases * len(asked)):
        k = asked[i % len(asked)]
        me, by = R.anyone(rnd, 1), R.anyone(rnd)
        if rnd.random() < .5: me.conditions |= 1 << rnd.choice(sorted(FALLEN.values()) + [R.REFLECT])
        if k in AT_MOST: me.most = 100000; me.hp = max(1, AT_MOST[k] + rnd.randint(-2, 2))
        elif rnd.random() < .5: me.hp = max(1, me.most * rnd.choice((2, 3, 4, 5, 6, 8)) // 10 + rnd.randint(-1, 1))
        me.hp = min(me.hp, me.most)
        me.index, by.index = 7, rnd.choice((0, 1, 7))
        spell = rnd.choice(list(m.book))
        deed = Deed(by, rnd.choice((1, 4, 4, 13) + SPELLS), rnd.choice(list(m.things)), spell, rnd.choice((1, 1, 31, 7, 3034, 25, spell)), rnd.sample(range(11), rnd.randint(0, 7)), rnd.random() < .15)
        stage, away = (rnd.randrange(3), rnd.randrange(2)), rnd.random() < .3
        p, q = f.begin(i, me, by)
        c.write(front, f.vtable + 0x100); c.write(f.vtable + 0x100 - 0xC, p - front)
        c.put(row, struct.pack('<hhQxxxx', 1, 1, 1 << k))
        c.write(battle + 0x12A4, q); c.write(battle + 0x12A2, deed.action, 2)
        c.write(q + 0x1E8, deed.command, 2); c.write(q + 0x1EA, deed.thing, 2); c.write(q + 0x1EC, deed.spell, 2)
        for n in range(11): c.write(q + 0x1EE + 2 * n, deed.at[n] if n < len(deed.at) else 0xFFFF, 2)
        c.write(p + 0x168, 0xFFFFFFFF)
        c.write(p + 0x114, deed.back << 0x17 | away << 0x1E | c.read(p + 0x114))
        c.write(p + 0x1D0, stage[0]); c.write(p + 0x1D4, stage[1])
        got, want = c.call(0x0212DBD4, 0, 1, battle, front) != 0, m.fulfilled(k, me, deed, stage, away)
        if got != want: wrong = 'question %d (%s): program %s, rule %s; HP %d of %d, %r' % (k, ASKS[k], got, want, *R.hp_of(me), deed.__dict__); break
    ok('%d of %d questions equal to the program%s' % (len(asked), len(ASKS), ', %d cases each' % cases if not wrong else ': ' + wrong), not wrong)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom'); ap.add_argument('--monster', type=int); ap.add_argument('--check', action='store_true'); ap.add_argument('--cases', type=int, default=400)
    a = ap.parse_args()
    if a.check: sys.exit(1 if check(a.rom, a.cases) else 0)
    m = Minds(a.rom); names = m.game.monster_names()
    for k in [a.monster] if a.monster is not None else sorted(m.minds):
        print('%d %s' % (k, names.get(k, '')))
        for line in m.tell(k): print('  ' + line)


if __name__ == '__main__':
    main()
