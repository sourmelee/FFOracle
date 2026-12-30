#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: what the menus do with a character: items and spells used outside battle, support abilities set and taken off, equipment changed, somebody who joins, the levels a battle brings.

  python3 -B tools/ff9_use.py DISC --bench [--cases 400]      these rules beside the program's own routines, chance included
  python3 -B tools/ff9_use.py DISC --list                     what can be used, cast and worn, and what a new game begins with
  python3 -B tools/ff9_use.py --sounds                        the sounds the menus ask for by number

An item and a spell go through one routine of the main program, 800654F8 (who, on whom, the row, its rule, whether it is for everybody): a smaller sister of the rules of battle under the same numbers.
The menus are programs of folder 0: 51 abilities and equipment, 55 items. Evidence: docs/games/ff9-psx-menus.md. Read-only.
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
import ff9_text as T

STATUSES = 'Petrify', 'Venom', 'Virus', 'Silence', 'Darkness', 'Trouble', 'Zombie'                    # the bits of 38h that outlast a battle, in the order of the statuses
PETRIFIED, SILENT, ZOMBIE = 1, 8, 0x40
PLACES = 0x80, 0x20, 0x40, 0x10, 0x08                                                                   # 801F8948 (0/51): the bit of an item's `kind` for weapon, head, wrist, body, extra
FROM_MENU, SUMMON = 1, 4                                                                                # of an action's `use`
FIRST_EFFECT, GYSAHL = 224, 0x121                                                                       # the first item with a row of `effects`; the show of the greens, which call a chocobo on the world map
#: what a menu asks the sound program for (8002F488) [HIGH: read in 0/51 and 0/55]
SOUNDS = {'move': 0x67, 'ok': 0x67, 'refused': 0x66, 'back': 0x65, 'used': 0x6A, 'worn': 0x6B}
BY_LEVEL_OF_OTHERS = 10, 11                                                                             # 800333B0: the bodies of Eiko; she joins at the average of the others even where that is below her own


class Character(R.Character):
    """A character's record with the statuses that outlast a battle, too."""
    FIELDS = dict(R.Character.FIELDS, status=(0x38, 'B'))

    @property
    def number(self): return self.looks & 15
    @property
    def guest(self): return self.marks >> 4 & 1
    @property
    def row(self): return self.number + (3 if self.number == 8 or self.guest and self.number > 4 else 0)   # 80033A1C with 8006CAB8: who it is among the twelve (Quina's place is Cinna's, Eiko's Marcus's, Amarant's Blank's; the last is Beatrix)
    @property
    def learns(self): return not self.guest and self.set < 8                                            # 80034A30
    @property
    def body(self): return self.looks >> 4 & 31


class Menus:
    """The rules, on the tables as `ff9_rules.Rules` holds them. `chance` gives a byte."""
    def __init__(self, rules): self.r = rules

    # -- used outside battle: 800654F8 -----------------------------------------------------------------------------------------------------------------
    def stands(self, m): return not m.status & (PETRIFIED | ZOMBIE) and m.hp != 0                      # 800657F0
    def raisable(self, m): return not m.status & (PETRIFIED | ZOMBIE) and m.hp == 0                    # 80065850

    def clear(self, m, bits): had = m.status & bits; m.status &= ~bits & 0xFF; return bool(had)        # 8005398C

    def work(self, by, on, row, bits, everybody, chance):
        """One target; whether it did something. `bits`: the statuses an item's row or a spell's set stands for, the lowest eight."""
        rule, power, hp, mp = row['rule'], row['power'], 0, 0
        if rule in (10, 69, 70, 71, 76) and not self.stands(on): return False
        if rule in (13, 72) and not self.raisable(on): return False
        if rule == 10:
            if on.hp == on.hp_max: return False
            f = by.values[2] + chance() * 257 % ((by.level + by.values[2] >> 3) + 1)
            if by.has(0xE1): f = R.s16(R.s16(f) * 3 >> 1)
            if everybody and 3 <= row['aim'] & 15 <= 5: f = R.half(f)
            hp = min(9999, R.s16(power * f))
        elif rule == 12: return self.clear(on, bits)
        elif rule == 13: hp = min(9999, on.hp_max * (on.values[3] + power) // (50 if by.has(0xE1) else 100))
        elif rule in (62, 73): return row['aim'] >> 8 & 0x1FF != GYSAHL and self.clear(on, bits)
        elif rule == 69:
            if on.hp == on.hp_max: return False
            hp = min(9999, power * 10)
        elif rule == 70:
            if on.mp == on.mp_max: return False
            mp = min(9999, power * 10)
        elif rule == 71:
            if (on.hp, on.mp) == (on.hp_max, on.mp_max): return False
            on.hp, on.mp = on.hp_max, on.mp_max
        elif rule == 72: on.hp = chance() % 10 + 1
        elif rule == 76: hp, mp = on.hp_max >> 1, on.mp_max >> 1
        if not on.status & PETRIFIED:                                                                     # 80065D90, 80065DF4
            if hp > 0: on.hp = min(on.hp_max, on.hp + hp & 0xFFFF)
            if mp > 0: on.mp = min(on.mp_max, on.mp + mp)
        return True

    def offers(self, item): return bool(self.r.items[item]['kind'] & 1) and item >= FIRST_EFFECT       # 801F10C4 (0/55)
    def effect(self, item): return self.r.effects[item - FIRST_EFFECT]
    def item(self, item, on, chance): e = self.effect(item); return self.work(on, on, e, e['statuses'] & 0xFF, False, chance)

    def casts(self, action): return bool(self.r.actions[action]['use'] & FROM_MENU)
    def spreads(self, action): return 3 <= self.r.actions[action]['aim'] & 15 <= 5                      # 801F0E64
    def cost(self, action, dear=False): a = self.r.actions[action]; return a['mp'] << 2 if a['use'] & SUMMON and dear else a['mp']      # 801F1018: while the byte 18 of the scripts' memory is set, eidolons cost four times as much
    #: 80012798: the spells know their statuses by the number of their set, and only these six
    def cured(self, action): n = self.r.actions[action]['statuses']; return (0, 0, 0, 2, 1, 24)[n] if n < 6 else 0

    def cast(self, action, by, targets, everybody, chance, dear=False):
        """801EED10 (0/51): the MP are paid once if anybody had something of it."""
        if by.status & (PETRIFIED | SILENT) or by.hp == 0 or not self.casts(action) or by.mp < self.cost(action, dear): return False
        done = [self.work(by, on, self.r.actions[action], self.cured(action), everybody, chance) for on in targets]
        if any(done): by.mp -= self.cost(action, dear)
        return any(done)

    # -- abilities: 0/51 ---------------------------------------------------------------------------------------------------------------------------------
    def teaching(self, m): return {a for w in m.worn if w != 255 for a in self.r.items[w]['teaches'] if a}
    def list(self, m): return self.r.points[m.set * 48:m.set * 48 + 48] if m.set < 16 else []
    def known(self, m, ability):
        """Whether the character can do it now: something worn teaches it, or it is learnt; who does not learn has all of the list."""
        if ability in self.teaching(m): return True
        i = next((i for i, a in enumerate(self.list(m)) if a['ability'] == ability), None)
        return i is not None and (not m.learns or m.points[i] != 0 and self.list(m)[i]['points'] <= m.points[i])

    def state(self, m, ability):
        """801F0CC4: 0 not there, 2 too few stones left, 3 it can be set, 4 it is set."""
        if ability < 192: return 0
        if m.has(ability): return 4
        return 0 if not self.known(m, ability) else 3 if self.r.support[ability - 192]['stones'] <= m.stones else 2

    def mark(self, m, ability, on): n = ability - 192; m.support[n >> 5] = m.support[n >> 5] | 1 << (n & 31) if on else m.support[n >> 5] & ~(1 << (n & 31))

    def switch(self, m, ability):
        """801EFE2C: set what is not, take off what is; the most HP and MP are reckoned anew."""
        now = self.state(m, ability)
        if now < 3: return False
        self.mark(m, ability, now == 3); s = self.r.support[ability - 192]['stones']; m.stones = m.stones + (-s if now == 3 else s) & 0xFF; self.r.wear(m); return True

    # -- equipment: 0/51 ---------------------------------------------------------------------------------------------------------------------------------
    def may_wear(self, row, place, item):
        """`row` among the twelve; a weapon must stay in the hand (801F31B0)."""
        if item == 255: return place != 0
        i = self.r.items[item]; return bool(i['kind'] & PLACES[place] and i['worn_by'] & 0x800 >> row)

    def changed(self, m):
        """801F32E0, 801F26C4: something else is worn: what only the old thing gave is taken off, then the values are reckoned."""
        if m.learns:
            there = self.teaching(m)
            for i, a in enumerate(self.list(m)):
                n = a['ability']
                if n < 192 or not m.has(n) or n in there or m.points[i] >= a['points']: continue
                self.mark(m, n, False); s = self.r.support[n - 192]['stones']; m.stones = m.stones_max if m.stones_max - m.stones < s else m.stones + s & 0xFF
        self.r.wear(m)

    # -- joining: 800333B0, a new game: 80032B08, 80033690 ------------------------------------------------------------------------------------------------
    def join(self, m, levels):
        """Somebody comes along: at the average of those who are known, never below their own level but for Eiko."""
        level = sum(levels) // len(levels) if levels else 1
        self.r.level(m, level if m.body in BY_LEVEL_OF_OTHERS else max(level, m.level))

    def earn(self, m, experience):
        """801F2560 with 801F29BC (0/101): the experience of a battle, at most 9,999,999 in all, and level after level that it brings. How many."""
        if not experience: return 0
        if m.experience >= 9999999: m.experience = 9999999; return 0
        m.experience = min(9999999, m.experience + experience); was = m.level
        while m.level < 99 and self.r.need[m.level] <= m.experience: self.r.level(m, m.level + 1, earned=True)
        return m.level - was

    def new(self, looks, marks, worn):
        m = Character(); m.looks, m.marks, m.worn = looks, marks, list(worn); m.level = 0; m.stones_max = m.stones = 0; self.r.level(m, 1, full=True); return m


class Start:
    """What the main program has for a new game: `looks` and `marks` of the nine places (8006CA78, 8006CACC), the twelve names (80010DC4), `gil` (80033690)."""
    def __init__(self, tables):
        b = tables.file('main'); at = lambda a, n: b[a - 0x80010000:a - 0x80010000 + n]
        self.looks = struct.unpack('<9I', at(0x8006CA78, 36)); self.kinds = at(0x8006CACC, 12); self.marks = [self.kinds[R.WHO[l >> 12 & 31]] for l in self.looks]; self.worn = [tuple(at(0x8006CAD8 + 5 * i, 5)) for i in range(16)]
        many, = struct.unpack('<H', at(0x80010DC4, 2)); self.names = [T.words(b, 0xDC8 + (struct.unpack('<I', at(0x80010DC8 + 4 * i, 4))[0] & 0xFFFF), None, True) for i in range(many)]; self.gil = 500


# -- the bench --------------------------------------------------------------------------------------------------------------------------------------------
class Bench:
    """The main program with the menu of abilities and equipment over it; what draws and sounds is left out."""
    G, S = 0x80140000, 0x80141000

    def __init__(self, tables):
        from r3000 import Machine
        self.t = tables; m = self.m = Machine(); m.load(0x80010000, tables.file('main')); m.load(Q.MENU, tables.file('0/51')); m.r[28] = 0x80070514; put = m._put; self.sounds = []
        m.hooks[0x8001D898] = lambda m: (m.write(m.r[4], bytes([m.r[5] & 255]) * m.r[6]), m.r[4])[1]; m.hooks[0x8002F488] = lambda m: self.sounds.append(m.r[4]) or 0
        for a in (0x80028D08, 0x8002EDFC, 0x80063118, 0x801F0410, 0x801F1048): m.hooks[a] = lambda m: 0
        m.hooks[0x8002BD54] = lambda m: m.r[4]                                                             # copies a name, for which it asks the font which letters are wide
        put(0x8006794C, 4, self.G); put(self.G + 0x1C, 4, self.S); put(self.G + 8, 1, 1)

    def at(self, who): return self.S + 0x3C + 0x90 * who
    def lay(self, team): [(self.m.write(self.at(m.number), m.pack()), self.m._put(self.S + 0x54C + 4 * i, 4, self.at(m.number))) for i, m in enumerate(team)]; [self.m._put(self.S + 0x54C + 4 * i, 4, 0) for i in range(len(team), 4)]
    def look(self, m): return Character(self.m.bytes(self.at(m.number), 0x90))
    def chance(self, row): self.m.write(R.Bench.CHANCE, bytes(row)); self.m._put(0x8007B720, 4, R.Bench.CHANCE)
    def drawn(self): return self.m._get(0x8007B720, 4) - R.Bench.CHANCE

    def item(self, item, on): a = 0x8006B1F4 + 12 * (item - FIRST_EFFECT); return self.m.call(0x800654F8, self.at(on.number), self.at(on.number), a, self.m._get(a + 4, 1), 0) & 0xFF

    def cast(self, action, team, by, on, dear):
        """The page of spells with its hand on one: 801EED10 does it all."""
        p = self.m._put; p(0x801FBF84, 1, 0); p(0x801FBF85, 1, 4); p(0x801FBF86, 1, by); p(0x801FBF87, 1, 0x80 if on is None else on); p(0x801FC5EC, 1, action); p(0x8007AF02, 1, dear); [p(0x801FBF91 + i, 1, 0) for i in range(3)]; self.sounds.clear()
        self.m.call(0x801EED10); return self.sounds[-1] == SOUNDS['used']

    def ready(self, action, who):
        """801EFB8C after the page was opened: 3 it can be cast."""
        self.m.call(0x801EF900, who, 0); return self.m.call(0x801EFB8C, action, self.m._get(self.S + 0x54C + 4 * who, 4)) == 3

    def earn(self, m, experience):
        """The program of the spoils, folder 0, file 101, laid where the menus lie."""
        q = self.m; q.load(Q.MENU, self.t.file('0/101')); q.write(0x801F7AB8, bytes(12)); q._put(0x801F7CE4, 1, 0); q._put(0x801F7BD4, 4, 0); q.forget(); self.lay([m]); q.call(0x801F2560, 0, experience); q.load(Q.MENU, self.t.file('0/51')); q.forget()

    def switch(self, ability, who):
        self.m.call(0x801EF900, who, 0); many = self.m._get(0x801FC6EE, 1); listed = list(self.m.bytes(0x801FC6AC, many))
        if ability not in listed: return None
        i = listed.index(ability); p = self.m._put; p(0x801FBF84, 1, 1); p(0x801FBF9E, 1, 1); p(0x801FBFA1, 1, 0); p(0x801FBFA2, 1, i // 2); p(0x801FBFA3, 1, i % 2); self.sounds.clear(); self.m.call(0x801EFE2C); return self.sounds[-1] == SOUNDS['worn']


def someone(rng, rules, who, real=True):
    """A made-up character: what is worn could be worn, some things learnt, some support abilities set, a few statuses."""
    m = Character(); guest = who >= 9 or (who == 8); row = who if who < 8 else rng.randrange(8, 12); number = row if row < 8 else {8: 5, 9: 6, 10: 7, 11: 8}[row]; kind = row if row < 8 else {8: 8, 9: 10, 10: 12, 11: 14}[row] + rng.randrange(2)
    m.looks = number | rng.choice([0, 3, 9, 10, 11]) << 4 | 0x800 | kind << 12; m.marks = 0x15 if row >= 8 else 5; M = Menus(rules)
    m.worn = [rng.choice([i for i in range(224 if p < 4 else 256) if M.may_wear(row, p, i)] or [255]) if p == 0 or rng.random() < .7 else 255 for p in range(5)]
    m.kept = [rng.choice([0, rng.randrange(500)]) for _ in range(5)]; rules.level(m, rng.randrange(1, 100), full=True); m.points = [0 if rng.random() < .4 else a['points'] if rng.random() < .6 else rng.randrange(a['points'] + 1) for a in M.list(m)]
    for a in M.list(m):
        if a['ability'] >= 192 and rng.random() < .3 and M.state(m, a['ability']) == 3: M.switch(m, a['ability'])
    m.hp = rng.choice([0, 1, m.hp_max, m.hp_max, rng.randrange(m.hp_max + 1)]); m.mp = rng.choice([0, m.mp_max, rng.randrange(m.mp_max + 1)]); m.status = rng.choice([0, 0, 0, 1 << rng.randrange(7), rng.randrange(128)]); return m


def compare(tables, cases, seed=11):
    """[(what, first difference)] and how many cases ran."""
    rng = random.Random(seed); rules = R.Rules(tables); M = Menus(rules); B = Bench(tables); bad = {}; done = 0
    same = lambda a, b: next(((n, getattr(b, n), getattr(a, n)) for n in Character.FIELDS if getattr(a, n) != getattr(b, n)), None)
    items = [i for i in range(FIRST_EFFECT, 255) if M.effect(i)['rule'] in (62, 69, 70, 71, 72, 73, 76) and M.effect(i)['aim'] >> 8 & 0x1FF != GYSAHL]; spells = [i for i in range(192) if M.casts(i)]      # the greens ask the program of the world map
    for case in range(cases):
        team = [someone(rng, rules, w) for w in rng.sample(range(9), 4)]; numbers = {}
        team = [numbers.setdefault(m.number, m) for m in team if m.number not in numbers]; row = [rng.randrange(256) for _ in range(524)]
        def one(what, mine, theirs, who, drawn=None):
            nonlocal done; done += 1; d = same(who, B.look(who))
            if mine != theirs: bad.setdefault(what, (case, 'program', theirs, 'here', mine))
            elif d: bad.setdefault(what, (case,) + d)
            elif drawn is not None and B.drawn() != drawn: bad.setdefault(what, (case, 'chance', B.drawn(), drawn))
        for i in items:                                                                                   # an item on somebody
            m = copy.deepcopy(rng.choice(team)); B.lay([m]); B.chance(row); stream = iter(row); n = [0]
            def chance(): n[0] += 1; return next(stream)
            theirs = bool(B.item(i, m)); one('item %d' % i, M.item(i, m, chance), theirs, m, n[0])
        for a in spells:                                                                                  # a spell on one or on everybody
            mine = copy.deepcopy(team); by = rng.randrange(len(mine)); on = None if M.spreads(a) and len(mine) > 1 and rng.random() < .5 else rng.randrange(len(mine)); dear = rng.randrange(2); B.lay(mine); B.chance(row); stream = iter(row); n = [0]
            def chance(): n[0] += 1; return next(stream)
            known = M.known(mine[by], a); ready = B.ready(a, by); may = known and not mine[by].status & 9 and mine[by].mp >= M.cost(a, dear)
            if any(x['ability'] == a for x in M.list(mine[by])) and not dear and ready != may: bad.setdefault('may cast %d' % a, (case, ready, may))
            if mine[by].status & 9 or mine[by].hp == 0 or mine[by].mp < M.cost(a, dear): continue           # the page does not get that far
            theirs = B.cast(a, mine, by, on, dear); ours = M.cast(a, mine[by], mine if on is None else [mine[on]], on is None, chance, dear)
            for m in mine: one('spell %d' % a, ours, theirs, m, n[0])
        m = copy.deepcopy(rng.choice(team))                                                               # support abilities, one after the other
        for a in rng.sample([x['ability'] for x in M.list(m) if x['ability'] >= 192] or [0], 5 if m.set < 16 and any(x['ability'] >= 192 for x in M.list(m)) else 1):
            if not a: continue
            B.lay([m]); theirs = B.switch(a, 0); one('support %d' % a, M.switch(m, a), theirs, m)
        for p in range(5):                                                                                # something else worn
            choice = [i for i in range(256) if M.may_wear(m.row, p, i)]
            if not choice: continue
            m.worn[p] = rng.choice(choice); B.lay([m]); B.m.call(0x801F32E0, B.at(m.number)); M.changed(m); there = B.look(m); m.looks = there.looks; one('worn', True, True, m)
        m = copy.deepcopy(rng.choice(team)); others = [rng.randrange(1, 100) for _ in range(rng.randrange(8))]   # somebody joins
        B.m.write(B.S + 0x3C, bytes(0x90 * 9)); B.lay([m]); spare = [i for i in range(9) if i != m.number]
        for i, l in zip(spare, others): B.m._put(B.at(i) + 0x34, 4, 0x800); B.m._put(B.at(i) + 0x0B, 1, l)
        B.m._put(0x8007AEF0, 2, 0); look = m.body; B.m.hooks[0x80033280] = lambda q, look=look: look; B.m.call(0x800333B0, m.number, 1, 255); del B.m.hooks[0x80033280]; B.m.forget(); M.join(m, others); one('joins', True, True, m)
        m = copy.deepcopy(rng.choice(team)); m.experience = rules.need[m.level - 1] + rng.randrange(rules.need[m.level] - rules.need[m.level - 1]) if m.level < 99 else rng.randrange(rules.need[98], 10000000)
        much = rng.choice([0, 1, rng.randrange(500), rng.randrange(60000), rng.randrange(3000000)]); B.lay([m]); B.earn(m, much); M.earn(m, much); one('earns', True, True, m)
    start = Start(tables)
    for i in range(9):                                                                                     # a new game
        B.m.write(B.S, bytes(0x900)); B.m.call(0x80032B08, i); there = Character(B.m.bytes(B.at(i), 0x90)); mine = M.new(start.looks[i], start.marks[i], start.worn[R.WHO[start.looks[i] >> 12 & 31]]); mine.looks = there.looks; done += 1; d = same(mine, there)
        if d: bad.setdefault('new %d' % i, d)
    return bad, done


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc', nargs='?'); a.add_argument('--bench', action='store_true'); a.add_argument('--cases', type=int, default=100); a.add_argument('--list', action='store_true'); a.add_argument('--sounds', action='store_true'); a = a.parse_args()
    if a.sounds: print('\n'.join('%-8s %d' % q for q in SOUNDS.items())); return 0
    t = Q.Tables(X.Disc(a.disc)); M = Menus(R.Rules(t)); s = Start(t)
    if a.bench: bad, done = compare(t, a.cases); print('%d cases, %d kinds of differences' % (done, len(bad))); [print(' ', k, v) for k, v in bad.items()]; return bool(bad)
    if a.list:
        print('used from the menu:', ', '.join(t.item(i) for i in range(255) if M.offers(i))); print('cast from the menu:', ', '.join('%s (%d MP)' % (t.ability(i), M.cost(i)) for i in range(192) if M.casts(i)))
        for i, n in enumerate(s.names): print('%2d %-10s wears at first %s' % (i, n, ', '.join(t.item(w) for w in s.worn[i])))
        print('a new game: %d gil; the nine places: %s' % (s.gil, ', '.join('%d (set %d)' % (l & 15, l >> 12 & 31) for l in s.looks)))
    return 0


if __name__ == '__main__': sys.exit(main())
