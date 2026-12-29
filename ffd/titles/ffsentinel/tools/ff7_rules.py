#!/usr/bin/env python3
"""Rules of Final Fantasy VII (PlayStation, USA) as the programs reckon them, with the numbers of your own disc.

  python3 -B tools/ff7_rules.py DISC --check                 # the new game must agree with the curves, commands with their steps
  python3 -B tools/ff7_rules.py DISC --growth 0              # experience and curves of a character (0 Cloud ... 8 Cid)
  python3 -B tools/ff7_rules.py DISC --commands              # what each command does, step by step
  python3 -B tools/ff7_rules.py DISC --materia               # every Materia in words
  python3 -B tools/ff7_rules.py DISC --extras                # attacks with one of the 36 extra effects

Every formula names the routine it was read from. BATRES.X: 801B...; BATTLE.X: 800A... and 800B...; the main program: 8001... .
Evidence: docs/games/ff7-psx-rules.md. Read-only.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F

s16 = lambda b, p: struct.unpack_from('<h', b, p)[0]
STATS = ('strength', 'vitality', 'magic', 'spirit', 'dexterity', 'luck')


# -- levels (BATRES.X) ----------------------------------------------------------------------------
def column(level):
    """Which of the eight pairs of a curve a level reads (801B1320)."""
    return 0 if level <= 0 else (level - 1) // 10 if level < 61 else (level - 61) // 20 + 6


class Growth:
    def __init__(self, g, character):
        self.g, self.character = g, character; self.row = g.fields('growth', character); b, at, _r, _n = g.table('curves'); self.b, self.at = b, at
        self.gains = [g.fields('growth_steps', i)['gain'] for i in range(3)]

    def pair(self, curve, level):
        """Past level 100 (who joins a party of 99s may be brought to 101) the game reads on into the next curve; where a module's table ends, its own last pair stands for that."""
        p = self.at + 16 * curve + 2 * column(level); p -= 2 * (p + 1 >= len(self.b)); return self.b[p], self.b[p + 1] - 256 * (self.b[p + 1] > 127)

    def experience(self, level):
        """All the experience a character needs to leave ``level`` (801B1320): the sum of c * i * i / 10, c from the column of this level."""
        c = self.pair(self.row['exp_curve'], level)[0]; return sum(c * i * i // 10 for i in range(1, level + 1))

    def level_at(self, exp):
        n = 1
        while n < 99 and exp >= self.experience(n): n += 1
        return n

    def aim(self, name, level):
        """Where the curve of a value stands at a level (801B1448, 14AC, 1500)."""
        a, b = self.pair(self.row[name + '_curve'], level)
        if name == 'hp': return a * level + 40 * b
        if name == 'mp': return int(a * level / 10) + 2 * b
        return a * level // 100 + b

    def after(self, name, value, level, chance):
        """Value after the step from ``level`` to the next; ``chance`` 0 to 7. The column is that of the level left (801B1564, 15E4, 16D8)."""
        a, b = self.pair(self.row[name + '_curve'], level); at = lambda n: a * n + 40 * b if name == 'hp' else int(a * n / 10) + 2 * b if name == 'mp' else a * n // 100 + b
        if name in ('hp', 'mp'):
            now, new = at(level), at(level + 1); k = max(0, min(11, chance + 1 + int(100 * now / value) - 100)); return min(9999 if name == 'hp' else 999, value + int((new - now) * self.gains[1 + (name == 'mp')][k] / 100))
        return min(100, value + self.gains[0][max(0, min(11, chance + 1 + at(level + 1) - value))])


# -- battle ---------------------------------------------------------------------------------------
def tick(battle_speed): return 65536 // (((battle_speed * 480 >> 8) + 120) * 2)                    # 801B085C


def turn_gauge(battle_speed, dexterity, party_dexterity, character=True, haste=False, slow=False, stop=False):
    """How much of 65,536 a fighter's turn gauge gains each time (800AE954)."""
    t = 0 if stop else tick(battle_speed) * (1 if slow else 4 if haste else 2)
    return t * (dexterity + 50 * character) // (party_dexterity + 50)


def limit_gauge(gauge, damage, hp_max, divisor, fury=False, sadness=False):
    """Limit gauge (0 to 255) after a hit from an enemy (800AD0FC)."""
    return min(255, gauge + damage * 300 // hp_max * (512 if fury else 128 if sadness else 256) // divisor)


def steal_chance(level, target_level, rate, glove=False):
    """Of 64: an item is taken when a chance number 0 to 63 is not above this (800A2974, 800B0F04)."""
    k = level - target_level + 40
    if glove and k < 100: k = 100
    return int((rate & 63) * int((k << 9) / 100) / 256)


def manipulate_chance(level, target_level, glove=False): return max(100 if glove else 0, level - target_level + 50)      # 800B0910, in percent


STEPS = {0x00: 'the spell that was chosen', 0x01: 'the summon that was chosen', 0x02: 'takes the item from the bag', 0x03: 'the enemy skill that was chosen', 0x04: 'changes the row',
         0x05: '(nothing: defending is done when it is chosen)', 0x06: 'the limit break; empties the gauge, counts the use', 0x07: 'the own attack of the monster', 0x08: 'says a text',
         0x09: 'acts on the targets, shows it, takes MP', 0x0A: 'settles the targets', 0x0B: 'on itself', 0x0C: 'power, rule and effects from the attack', 0x0D: 'power and effects from the item',
         0x0E: 'power and effects from the weapon', 0x0F: 'only the motion', 0x10: 'four times', 0x11: 'runs an own event of the scripts of the targets', 0x12: 'twice', 0x13: 'damage of poison',
         0x14: 'waits for the shows', 0x15: '(for the arena)', 0x16: 'tells names, level, HP, MP and what they are weak to; not above 29,999 HP', 0x17: 'does again what it did last',
         0x18: 'kills when it hits; half the hit chance, always critical', 0x19: 'takes the weapon out of the bag; attack of the weapon + strength', 0x1A: 'controls the target',
         0x1B: 'hit chance / 3, always critical', 0x1C: 'power 2', 0x1D: 'gil thrown / 10 is the power', 0x1E: 'targets of the weapon'}

EXTRAS = {0x00: '{v} times, each at a target by chance', 0x01: 'kills whom it can; when none can be killed, attack 97 (Gunge Lance) comes instead', 0x02: '{v} of 256: attack 96 (Fat Chocobo) comes instead',
          0x03: 'the character becomes the beast {v}: values and HP rise, out of control until it falls', 0x04: 'only the row {v} is hit', 0x05: 'the party leaves the battle, if it is allowed',
          0x06: 'takes 20 gil for each level', 0x07: 'takes an item', 0x08: 'power and show by chance: 32 to 88', 0x09: 'damage x 8 when the levels are the same',
          0x0A: 'damage x (1 + near death, poison, sadness, silence, slow, darkness, and 2 each for slow-numb, death sentence)', 0x0B: 'damage x 2 near death, x 4 under death sentence',
          0x0C: 'damage x (1 + characters who have fallen)', 0x0D: 'power = average level of the enemies aimed at', 0x0E: 'revives all fallen characters with all their HP', 0x0F: 'the three reels decide which attack comes',
          0x10: 'the characters become one giant: sums of HP and MP, averages of the values and more', 0x11: 'takes the target out of the battle', 0x12: 'throws the target out for good (no experience, nothing won)',
          0x13: 'all limit breaks the character knows, one after the other', 0x14: 'fills the limit gauges of the others', 0x15: 'attack, defence, magic attack and magic defence + {p} %', 0x16: 'defence + {p} %',
          0x17: 'attack + {p} %', 0x18: 'takes the enemies away, then attack {v}', 0x19: 'puts the target into the other row', 0x1A: 'attack {v} at the other side as well', 0x1B: 'leaves the battle',
          0x1C: 'defence and magic defence + {p} %', 0x1D: 'puts the target to one side', 0x1E: 'power x 3 x HP / most HP + 1', 0x1F: 'power x 3 x MP / most MP + 1',
          0x20: 'power / 16 x (AP of the Materia on the weapon / 10,000) + 1', 0x21: 'power / 16 x (enemies beaten / 128) + 10', 0x22: 'power / 16 x (limit gauge x limit level / 16) + 1',
          0x23: 'takes the target out of the battle; no experience, but counted as beaten'}
#: damage rule A0 to A8 of a weapon -> extra effect
WEAPON_EXTRAS = {0: 0x0A, 1: 0x0B, 2: 0x0C, 3: 0x0D, 4: 0x1E, 5: 0x1F, 6: 0x20, 7: 0x21, 8: 0x22}

SUPPORT = {0x51: 'All: aims the magic beside it at all, as often as its level', 0x54: 'Command Counter: answers a hit with the command beside it', 0x55: 'Magic Counter: answers a hit with the magic beside it',
           0x56: 'Sneak Attack: begins the battle with it', 0x57: 'Final Attack: does it when the character falls', 0x58: 'MP Turbo: MP and power + 10 % each level', 0x59: 'MP Absorb', 0x5A: 'HP Absorb',
           0x5C: 'Added Cut: a blow behind it', 0x5D: 'Steal as well', 0x5E: 'Elemental', 0x5F: 'Added Effect', 0x63: 'Quadra Magic: four times at half the damage'}
INDEPENDENT = {0x00: 'strength', 0x01: 'vitality', 0x02: 'magic', 0x03: 'spirit', 0x04: 'speed', 0x05: 'luck', 0x06: 'attack', 0x07: 'defence', 0x08: 'HP', 0x09: 'MP', 0x0A: 'experience', 0x0B: 'cover'}
PARTY = {0: 'gil won + {} sixteenths, at most double', 1: 'battles on the way + {} sixteenths', 2: 'Chocobos on the way + {}', 3: 'chance to act first + {} of 256 (16 without), at most 85'}
SINGLE = {0x50: 'Long Range: from any row, at any row', 0x0C: 'Underwater: breathes under water', 0x62: 'HP<->MP: the two change places, at most 999 and 9,999', 0x53: 'answers a hit with Attack'}


def materia_words(g, i):
    """(kind, what it does) of a Materia (800197B8 and the routines it calls)."""
    r = g.fields('materia', i); k = r['kind'] & 15; sub = r['kind'] >> 4; v = r['values']; atk = g.names('attacks'); cmd = g.names('commands'); pct = lambda a: '/'.join(str(x) for x in a if x != 255)
    if k == 0 and v[0] in SINGLE: return 'independent', SINGLE[v[0]] + (', %s %%' % pct(v[1:]) if v[0] == 0x53 else '')
    if k == 0 and v[0] == 0x0A: return 'independent', 'experience x %s sixteenths, at most 32' % pct(v[1:])
    if k == 0: return 'independent', '%s + %s %%' % (INDEPENDENT.get(v[0], '?'), pct(v[1:]))
    if k == 1: return 'independent', ('battles on the way - {} sixteenths' if i == 7 else PARTY.get(v[0], '?')).format(pct(v[1:]))
    if k == 2: return 'command', 'more blows in place of Attack: ' + ', '.join(cmd[x] for x in v if x < 32)
    if k == 3: return 'command', {0x15: 'two spells at once', 0x16: 'two summons at once', 0x17: 'two items at once'}.get(v[0], '?')
    if k == 4: return 'independent', 'Mega All: every command and spell reaches all, as often as its level'
    if k == 5: return 'support', SUPPORT.get(v[0], '?')
    if k == 6: return 'command', ', '.join(cmd[x] or '#%d' % x for x in v if x < 32)
    if k == 7: return 'command', 'Enemy Skill: 24 bits of its AP say which it knows'
    if k == 8: return 'command', 'every command Materia at once'
    if k == 9: return 'magic', ', '.join('%d %s' % (n + 1, atk[x]) for n, x in enumerate(v) if x < 128)
    if k == 10: return 'magic', 'every spell'
    if k == 11: return 'summon', '%s, once each level' % atk[v[0]]
    if k == 12: return 'summon', 'every summon'
    return '?', 'kind %d.%d' % (k, sub)


def command_steps(g):
    """[(name, motion, rule, flags, steps)] of the 36 orders, from BATTLE.X (800A0000, 800A0098; run by 800A1798)."""
    b = g.program('BATTLE/BATTLE.X')[1]; names = g.names('commands')[:32] + ['(monster)', '(text)', '(own event)', '(poison)']; out = []; p = 0x98
    for i in range(36):
        steps = []
        while b[p] != 0x1F: steps.append(b[p]); p += 1
        p += 1; motion, rule, flags = struct.unpack_from('<BBH', b, 4 * i); out.append((names[i], motion, rule, flags, steps))
    return out


def extra_words(kind, value): return EXTRAS.get(kind, '?').format(v=value, p=value - 100)


def check(g):
    ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    r = g.kernel[3][:132]; G = Growth(g, 0); level, exp = r[1], struct.unpack_from('<I', r, 0x3C)[0]
    say(G.level_at(exp) == level, 'Cloud begins at level %d with %d experience, as his curve says; level 99 needs %d' % (level, exp, G.experience(98)))
    far = []
    for i in range(9):                                    # with middling luck all values must follow the curves up to 99
        G = Growth(g, i); v = {k: max(1, G.aim(k, 1)) for k in STATS + ('hp', 'mp')}
        for n in range(1, 99):
            for k in v: v[k] = G.after(k, v[k], n, 3)
        far += ['%s %s %d, curve %d' % (F.CHARACTERS[i], k, v[k], G.aim(k, 99)) for k in v if abs(v[k] - G.aim(k, 99)) > max(4, G.aim(k, 99) * .06)]
    say(not far, 'nine characters raised from 1 to 99 end near their curves' + ('' if not far else ': ' + '; '.join(far)))
    c = command_steps(g); say(all(s in STEPS for _n, _m, _r, _f, st in c for s in st), '%d orders of 31 kinds of steps' % len(c))
    m = [materia_words(g, i) for i in range(96)]; used = [i for i, x in enumerate(g.names('materia')) if x]; say(all('?' not in m[i][1] for i in used), '%d Materia in words' % len(used))
    e = {g.fields('attacks', i)['extra'] for i in range(128)} | {r['extra'] for s in range(256) for _n, r in g.attacks_of(s).values()} | {g.fields('items', i)['extra'] for i in range(128)}; e.discard(255)
    say(e <= set(EXTRAS), '%d of 36 extra effects used by attacks and items' % len(e))
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc')
    ap.add_argument('--check', action='store_true'); ap.add_argument('--growth', type=int); ap.add_argument('--commands', action='store_true'); ap.add_argument('--materia', action='store_true'); ap.add_argument('--extras', action='store_true')
    a = ap.parse_args(); g = F.Game(a.disc)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.growth is not None:
        G = Growth(g, a.growth); print('%s\n%5s %10s %6s %5s  %s' % (F.CHARACTERS[a.growth], 'level', 'experience', 'HP', 'MP', '  '.join('%4s' % s[:4] for s in STATS)))
        for n in list(range(1, 100, 7)): print('%5d %10d %6d %5d  %s' % (n, G.experience(n - 1) if n > 1 else 0, G.aim('hp', n), G.aim('mp', n), '  '.join('%4d' % G.aim(s, n) for s in STATS)))
    if a.commands:
        for i, (n, m, r, f, st) in enumerate(command_steps(g)): print('%02X %-10s motion %02X rule %02X flags %04X  %s' % (i, n, m, r, f, '; '.join(STEPS[s] for s in st)))
    if a.materia:
        for i, n in enumerate(g.names('materia')):
            if n: k, w = materia_words(g, i); print('%2d %-18s %-11s %s' % (i, n, k, w))
    if a.extras:
        for i, n in enumerate(g.names('attacks')[:128]):
            r = g.fields('attacks', i)
            if r['extra'] != 255: print('%3d %-20s %s' % (i, n or '-', extra_words(r['extra'], r['extra_value'])))
        for i, n in enumerate(g.names('weapons')):
            r = g.fields('weapons', i)
            if r['damage_rule'] >> 4 == 10: print('    %-20s %s' % (n, extra_words(WEAPON_EXTRAS[r['damage_rule'] & 15], 0)))


if __name__ == '__main__': main()
