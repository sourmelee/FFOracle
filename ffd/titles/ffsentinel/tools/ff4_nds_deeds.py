#!/usr/bin/env python3
"""Final Fantasy IV for Nintendo DS (USA, YF4E): the commands that are neither a blow nor a spell, and what time does in battle.

Second half of the rules of battle (ff4_nds_rules.py has numbers, blows, spells and things). Each rule names the routine of the owner's program that it
follows; --check lays the same case before both. `draws(n)` gives a number from 0 to n - 1. HP and MP are whole, times are counted in beats of 4096.

    python3 tools/ff4_nds_deeds.py GAME.nds --twincast [NAME]        what each pair of members casts together
    python3 tools/ff4_nds_deeds.py GAME.nds --recall                 what Recall brings to mind, in a hundred
    python3 tools/ff4_nds_deeds.py GAME.nds --lasting                how long each condition lies, in beats, and who may lay it
    python3 tools/ff4_nds_deeds.py GAME.nds --check [--cases N]
"""
import argparse
import os
import random
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_nds as Q
import ff4_nds_rules as U
from ff4_nds_rules import BERSERK, KO, MOST, ONE, STONE, hp_of, tdiv

SILENCE, SLEEP, POISON, TURNING, STOP, SLOW, HASTE, REFLECT, ANTHEM, HASTEMARCH, RIME, SAP, DOOM, REVERSE, HIDE = 5, 1, 8, 11, 16, 17, 18, 20, 26, 27, 28, 32, 37, 38, 25
PIERCING_MAGIC, HALF_MP = 78, 81
CURAGA, PROTECT_, RAISE, ASURA, SYLPH = 4003, 4012, 4006, 1515, 1512
DOWN = 1 << KO | 1 << STONE | 1 << HIDE


# ---------------------------------------------------------------- commands

def pray(draws, own):
    """02123B38. 90 in 100; each of one's own side who can be reached then gets 10 to 15 hundredths of his most HP and 5 to 10 of his most MP.
    `own`: [(most HP, most MP)]. None when nobody listens."""
    if draws(100) >= 90: return None
    out = []
    for hp, mp in own:
        v = hp * (draws(6) + 10)
        out.append((U.s16(tdiv(v, 100)), tdiv(mp * (draws(6) + 5), 100)))
    return out


def recall(draws, book, silenced=False):
    """02122FF8. One draw in a hundred over the list battle_recall; the first row is nothing. Gives the number of the spell, or None."""
    n = draws(100)
    if silenced: return None
    for r in book:
        if n < r['chance']: return r['spell'] or None
        n -= r['chance']
    raise ValueError('the chances end below 100')


def closeness(a, b):
    """020EDFE8, what makes a Twincast good: 1 for shares of HP that lie within a fifth of each other, 1 more for shares of MP. `a`, `b`: (HP, most, MP, most)."""
    near = lambda x, most_x, y, most_y: abs((x << 12) // most_x - (y << 12) // most_y) <= 0x333
    return near(a[0], a[1], b[0], b[1]) + near(a[2], a[3], b[2], b[3])


def twincast(pair, close):
    """0212281C: (spell, MP that each pays) of the pair's row in battle_twincast; spell 0, nothing, when the two are not alike at all."""
    return ((0, 0), (pair['spell_1'], pair['cost_1']), (pair['spell_2'], pair['cost_2']))[close]


def price(cost, half=False):
    """020F88A8: MP of a deed, half with ability 81."""
    return (cost << 15 & 0xFFFFFFFF) >> 16 if half else cost


def asura(draws):
    """02122C34: she casts Curaga, Protect or Raise on all of one's own, each once in three."""
    return (CURAGA, PROTECT_, RAISE)[draws(3)]


def darkness_costs(w):
    """020EDB80: what a blow under Darkness takes from who strikes: a tenth of his most HP, but it leaves him 1."""
    hp, most = hp_of(w)
    return min(tdiv(most, 10), hp - 1)


def drains(dealt):
    """020E3490 with 020E341C, a blow of a weapon with the element drain: a tenth of what each target loses goes to who strikes; the undead, and who is healed
    by the blow, take it from him instead. `dealt`: [(number, heals, undead)]. Gives (number, heals) for who strikes; None when nothing flows."""
    whole = sum(-(n // 10) if heals or undead else n // 10 for n, heals, undead in dealt)
    return (abs(whole), whole >= 0) if whole else None


def turned_back(spell, d, piercing=False, rule_14=False):
    """020E1EFC: does Reflect send a spell back. Asura never is; Piercing Magic and a battle that the scenes put under rule 14 go through."""
    return bool(spell['number'] != ASURA and spell['flags_20'] & 2 and d.has(REFLECT) and not piercing and not rule_14)


def reversed_(number, heals, falls, down):
    """021245A4, after every deed, for each on whom Reverse lies: what heals harms and what harms heals; a deed that fells him gives him 9,999 HP instead
    (`falls`: it lays KO; `down`: he lies already). Gives (number, heals, falls)."""
    if falls: number, heals, falls = (number, heals, False) if down else (MOST, False, False)
    return number, not heals, falls


# ---------------------------------------------------------------- time

LASTS_AS_THE_SONG = (ANTHEM, HASTEMARCH, RIME)
SONG = 450                                                                  # beats that a bard sings Life's Anthem, Hastemarch or Hero's Rime (0211BF6C)
POISON_TURN, BLESS_TURN, ANTHEM_TURN, STONE_AFTER, DOOM_FROM = 60, 45, 15, 300, 10      # beats; Doom counts from ten, one for 15 beats


def lies_for(k, rows, thing=None):
    """020E3D58: beats that a condition lies, -1 for good. The Silver Hourglass stops twice, the Gold one three times as long as the Bronze one."""
    n = rows[k]['lasts']
    return n * {5054: 2, 5055: 3}.get(thing, 1) if k == STOP else n


def poison_takes(w):
    """020EDF98, each 60 beats: a hundredth of the most HP, 1 at least."""
    return max(hp_of(w)[1] // 100, 1)


def anthem_gives(w):
    """021231B4, deed 25h, each 15 beats while somebody sings Life's Anthem: a twentieth of the most HP, 1 at least."""
    return hp_of(w)[1] // 20 or 1


def bless_gives(draws):
    """021231B4, deed 49h, each 45 beats after Bless: 5 to 10 MP for each of one's own."""
    return draws(6) + 5


class Clock:
    """What time does to one battler. `left`: 4096ths of a beat that each condition still lies (Turning to stone counts up); `poison`, `sap`, `doom`: their counters."""

    def __init__(self, **k):
        self.left, self.poison, self.sap, self.doom = [0] * 39, 0, 0, DOOM_FROM * ONE
        self.__dict__.update(k)

    def beat(self, w, length, rows, keeps_one=False):
        """One beat (020EE684): 020E5284, 020E392C, 020E4CAC, 020E4F50, 020E5BE0, 020E5A9C. `length`: ONE x the speed of battle. Changes `w`; gives what happened:
        'falls', 'poison' (he will take a turn of it), 'stone'. Whoever hides or is in the air is left alone by all of it."""
        said = []
        if w.has(HIDE): return said
        for k in range(39):
            if k not in (TURNING, ANTHEM) and self.left[k] > 0: self.left[k] = max(self.left[k] - length, 0)
        if w.has(DOOM):
            v = tdiv(length, 15)
            if w.has(HASTEMARCH): v += tdiv(length * 5, 15)
            if w.has(SLOW): v >>= 1
            if w.has(HASTE): v += v >> 1
            self.doom -= v
            if self.doom <= 0: said.append('falls')
        if not w.has(SAP): self.sap = 0
        else:
            self.sap += length >> 1                                         # half an HP in a beat
            if self.sap >= ONE:
                w.conditions &= ~(1 << SLEEP)
                n, self.sap = self.sap >> 12, self.sap & 0xFFF
                hp, most = hp_of(w)
                w.hp = min(hp + min(n, most), most) if w.has(REVERSE) else max(hp - min(n, most), 0)
                if not w.hp and keeps_one: w.hp = 1
                if not w.hp: said.append('falls')
        for k in range(39):
            if k in (TURNING,) + LASTS_AS_THE_SONG or k == BERSERK and w.raging or rows[k]['lasts'] <= 0: continue
            if not w.has(k): self.left[k] = 0
            elif not self.left[k]: w.conditions &= ~(1 << k)
        if w.has(TURNING) and self.left[TURNING] >= STONE_AFTER * ONE:
            w.conditions = w.conditions & ~(rows[STONE]['clears'] | rows[STONE]['clears_2'] << 32) | 1 << STONE
            said.append('stone')
        if w.has(TURNING): self.left[TURNING] += length
        if w.has(POISON):
            self.poison += length
            if self.poison >= POISON_TURN * ONE: self.poison = 0; said.append('poison')
        return said


# ---------------------------------------------------------------- the check

def check(rom, cases=200, seed=6, say=print):
    """Every rule against the routine it stands for. Gives the number of lines that failed."""
    import arm9
    f, R, bad = U.Fight(rom), random.Random(seed), 0
    game = Q.Game(rom)
    c, b = f.c, f.b
    rows = game.table('condition_parameter')
    shuts, unwanted = U.condition_rules(game)
    book = U.spells(game)

    def same(name, fn):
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

    # what the battle would answer: who stands at a place, methods that only show something
    team, nothing = [], 0x027E8900
    c.hook(0x020EAA0C, lambda c: f.where[U.s16(c.r[1])] if 0 <= U.s16(c.r[1]) < len(team) else 0)
    c.hook(nothing, lambda c: 0)
    fell = []
    method = lambda slot, fn: c.hook(0x027E8000 + slot, fn)
    method(0x68, lambda c: fell.append(c.r[0]) or 0)
    method(0x34, lambda c: 0); method(0x44, lambda c: 0); method(0x18, lambda c: 0); method(0x1C, lambda c: 0)
    for at in (0x02127178, 0x02126FBC, 0x02127040, 0x020E6CE8, 0x02122498, 0x0212F13C, 0x020674C4, 0x020674A0, 0x02067468, 0x020E473C, 0x020EABAC, 0x02122498): c.hook(at, lambda c: 0)
    c.hook(0x021215E0, lambda c: 1)
    of_member = c.hooks[0x027E8000 + 0x2C]
    while len(f.where) < 11: f.where.append(b.alloc(0x700))
    deed = b.alloc(0x2000)
    number_of = lambda p, slot=0: struct.unpack('<iB', c.bytes(p + 0xF0 + 8 * slot, 5))

    def lay(i, *who):
        team[:] = who; del fell[:]
        f.chance, f.asked = random.Random(i), []
        c.write(f.MARKS + 0xAC, 0); c.put(deed, bytes(0x2000))
        return [f.lay(k, w) for k, w in enumerate(who)]

    mp = {}
    method(0xD0, lambda c: mp[c.r[0]][1]); method(0xCC, lambda c: mp[c.r[0]][0])

    def praying(i):
        who = [U.anyone(R, 0) for _ in range(R.randint(1, 5))] + [U.anyone(R, 1)]
        at = lay(i, *who)
        for p in at: mp[p] = (0, R.randint(0, 999))
        want, used = replay(i, lambda draws: pray(draws, [(hp_of(w)[1], mp[p][1]) for w, p in zip(who, at) if w.side == 0]))
        c.call(0x02123B38, deed, at[0])
        failed = c.read(at[0] + 0x114) >> 8 & 1
        got = None if failed else [(number_of(p)[0], number_of(p, 1)[0]) for w, p in zip(who, at) if w.side == 0]
        return got, want, f.asked, used

    minds = game.table('battle_recall')
    b.c.write(f.MARKS + 0x10, b.alloc(0x100)); c.put(c.read(f.MARKS + 0x10), b''.join(game.rows('battle_recall')))
    found = []

    def recalling(i):
        w = U.anyone(R, 0); p, = lay(i, w); del found[:]
        hooks = {0x02121B8C: lambda c: found.append(c.r[2]) or 0}
        for k, fn in hooks.items(): c.hook(k, fn)
        want, used = replay(i, lambda draws: recall(draws, minds, w.has(SILENCE)))
        c.call(0x02122FF8, deed, p)
        # the routine asks 02121B8C for targets with the number that it wrote or took from the list
        return (found[0] if found else None), want, f.asked, used

    def alike(i):
        a, d = U.anyone(R, 0), U.anyone(R, 0); p, q = lay(i, a, d); seen = []
        for w, at in ((a, p), (d, q)):
            most = R.randint(1, 999); v = R.choice((R.randint(0, most), most)); one = b.alloc(16) if at not in points else points[at]
            points[at] = one; c.put(one, struct.pack('<ii', v, most)); c.write(at + 0x178, one)
            if R.random() < .5: w.hp = hp_of(w)[1]; c.write(at + 0x20, w.hp)
            seen.append((*hp_of(w), v, most))
        c.write(f.vtable - 0xC, 0)
        return c.call(0x020EDFE8, 0, p, q), closeness(*seen), [], []
    points = {}

    def poisoned(i):
        w = U.anyone(R); p, = lay(i, w)
        return f.signed(0x020EDF98, 0, p), poison_takes(w), [], []

    def under_darkness(i):
        w = U.anyone(R); p, = lay(i, w)
        return f.signed(0x020EDB80, 0, p), darkness_costs(w), [], []

    def draining(i):
        a = U.anyone(R, 0); a.attack['element'] |= 4; who = [U.anyone(R, 1) for _ in range(R.randint(1, 4))]
        if a.has(U.TOAD) or a.has(U.PIG): a.conditions &= ~(1 << U.TOAD | 1 << U.PIG)
        a.index = 0
        for k, w in enumerate(who): w.index = k + 1
        at = lay(i, a, *who); dealt = []
        method(0x74, lambda c: 1)
        for k in range(11): c.write(at[0] + 0x1EE + 2 * k, k + 1 if k < len(who) else -1, 2)
        undead = {p: R.random() < .3 for p in at[1:]}
        c.hook(0x020E559C, lambda c: undead.get(c.r[0], 0))
        for p in at[1:]:
            n, heals = R.choice((R.randint(0, 9999), R.randint(0, 9))), R.random() < .2
            c.write(p + 0xF0, n); c.write(p + 0xF4, heals, 1); dealt.append((n, heals, undead[p]))
        c.call(0x020E3490, 0, c.read(0x0214DB28), at[0])
        n, heals = number_of(at[0])
        flows = c.read(at[0] + 0x114) >> 0x1A & 1
        return ((n, bool(heals)) if flows else None), drains(dealt), [], []

    def bounced(i):
        a, d = U.anyone(R), U.anyone(R); s = book[R.choice([k for k in book if k > 0] + [ASURA] * 9)]; pierce, rule = R.random() < .2, R.random() < .1
        if R.random() < .6: d.conditions |= 1 << REFLECT
        p, q = lay(i, a, d); c.write(p + 0x1EC, s['number'], 2); c.write(f.MARKS + 0xAC, rule << 14)
        a.abilities = frozenset([PIERCING_MAGIC] if pierce else [])
        return c.call(0x020E1EFC, 0, p, q, c.call(0x020802E8, U.Bench.ABILITIES, s['number'])), int(turned_back(s, d, pierce, rule)), [], []

    def turned_over(i):
        w = U.anyone(R); p, = lay(i, w)
        w.conditions |= 1 << REVERSE; c.put(p + 0x680, struct.pack('<Q', w.conditions))
        n, heals, falls = R.randint(1, 9999), R.randrange(2), R.randrange(2)
        c.write(p + 0xF0, n); c.write(p + 0xF4, heals, 1); c.put(p + 0x160, struct.pack('<Q', falls << KO))
        want = reversed_(n, bool(heals), bool(falls), bool(w.has(KO)))
        c.call(0x021245A4, 0)
        n, heals = number_of(p)
        return (n, bool(heals), bool(c.read(p + 0x160) >> KO & 1)), want, [], []

    def on_all(kind, slot):
        def one(i):
            who = [U.anyone(R, R.choice((0, 0, 1))) for _ in range(R.randint(1, 6))]; who[0].side = 0
            for w in who: w.conditions &= ~(1 << REVERSE)                  # a rule of its own, which the same routine asks at its end
            at = lay(i, *who)
            mine = [k for k, w in enumerate(who) if w.side == 0 and not w.conditions & DOWN]
            want, used = replay(i, lambda draws: {k: anthem_gives(who[k]) if kind == 0x25 else bless_gives(draws) for k in mine})
            for p in at: c.write(p + 0x1E8, 1, 2)                           # Bless has already ended as a command of his
            c.hook(0x0211E8E4, lambda c: at[0])
            c.call(0x021231B4, deed, kind, at[0])
            return {k: number_of(p)[0] for k, p in enumerate(at) if number_of(p)[1]}, want, f.asked, used
        return one

    speeds = [6144, 5120, 4096, 3072, 2048, 1024]

    def time_goes(i):
        side = R.randrange(2); w = U.anyone(R, side)
        for k in (POISON, SAP, DOOM, TURNING):
            if R.random() < .4: w.conditions |= 1 << k
        w.conditions &= ~(1 << KO | (1 << HIDE if R.random() < .95 else 0))
        w.hp = min(w.hp, hp_of(w)[1]); p, = lay(i, w)
        method(0x2C, lambda c: 0)
        f.beat = R.choice(speeds); left = [max(R.randint(-2, 8), 0) * R.choice((ONE, 700)) for _ in range(39)]
        if R.random() < .5: left[TURNING] = STONE_AFTER * ONE - R.randint(-3000, 9000)
        t = Clock(left=left[:], poison=POISON_TURN * ONE - R.randint(0, 9000), sap=R.randint(0, 4095), doom=R.randint(1, 3000) if R.random() < .5 else DOOM_FROM * ONE)
        c.put(p + 0x4C, struct.pack('<39i', *left)); c.write(p + 0x1C, t.poison); c.write(p + 0x2BC, t.sap); c.write(p + 0x2B8, t.doom)
        keeps = R.random() < .2
        c.write(0x18, nothing)                                              # the member's part is no object here: its method answers nothing
        got, want = [], []
        for _ in range(R.randint(1, 6)):
            said = t.beat(w, f.beat, rows, keeps); want.append(sorted(said))
            if keeps: c.write(p + 0x114, 1 << 12 | c.read(p + 0x114))
            stone = struct.unpack('<Q', c.bytes(p + 0x680, 8))[0] >> STONE & 1
            for at in (0x020E5284, 0x020E392C, 0x020E4CAC, 0x020E4F50, 0x020E5BE0): c.call(at, p)
            turn = c.call(0x020E5A9C, p)
            now, = struct.unpack('<Q', c.bytes(p + 0x680, 8))
            heard = ['falls'] * len(fell) + ['poison'] * turn + ['stone'] * (now >> STONE & 1 and not stone or 'stone' in said and stone); del fell[:]
            got.append(sorted(heard))
            if 'falls' in said: break
        c.write(0x18, 0)
        method(0x2C, of_member)
        state = (list(struct.unpack('<39i', c.bytes(p + 0x4C, 156))), c.read(p + 0x1C), arm9.s32(c.read(p + 0x2B8)), struct.unpack('<Q', c.bytes(p + 0x680, 8))[0], c.read(p + 0x20) if w.has(SAP) else w.hp)
        f.beat = ONE
        return (got, state), (want, (t.left, t.poison, t.doom, w.conditions, w.hp)), [], []

    same('Pray', praying)
    same('Recall', recalling)
    same('how alike two are who cast together', alike)
    same('what Darkness costs', under_darkness)
    same('a blow that drains', draining)
    same('a turn of poison', poisoned)
    same("Life's Anthem", on_all(0x25, 0))
    same('Bless', on_all(0x49, 0))
    same('Reflect', bounced)
    same('Reverse', turned_over)
    same('beats: conditions that end, Doom, Sap, poison, turning to stone', time_goes)
    return bad


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom')
    ap.add_argument('--twincast', nargs='?', const='', metavar='NAME'); ap.add_argument('--recall', action='store_true'); ap.add_argument('--lasting', action='store_true')
    ap.add_argument('--check', action='store_true'); ap.add_argument('--cases', type=int, default=200)
    a = ap.parse_args()
    if a.check: sys.exit(1 if check(a.rom, a.cases) else 0)
    game = Q.Game(a.rom); names, who = game.names(), game.schema['characters']
    if a.twincast is not None:
        for r in game.table('battle_twincast'):
            pair = [who[r['member_1']], who[r['member_2']]]
            if any(a.twincast.lower() in x.lower() for x in pair): print('%-40s alike in HP or MP: %s (%d MP each); in both: %s (%d MP each)' % (' and '.join(pair), names[r['spell_1']], r['cost_1'], names[r['spell_2']], r['cost_2']))
    elif a.recall:
        for r in game.table('battle_recall'): print('%3d in 100  %s' % (r['chance'], names[r['spell']] if r['spell'] else 'nothing comes to mind'))
    elif a.lasting:
        for r in game.table('condition_parameter'):
            k = r['number']; name = ', '.join(game.conditions(1 << k & 0xFFFFFFFF, 1 << k >> 32))
            print('%2d %-22s %s' % (k, name, 'as long as the song, %d beats' % SONG if k in LASTS_AS_THE_SONG else 'for good' if r['lasts'] < 0 else '%d beats' % r['lasts']))
    else: print(__doc__)


if __name__ == '__main__':
    main()
