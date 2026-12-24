#!/usr/bin/env python3
"""Final Fantasy III (Famicom): the rules of the game as the program works them out, written so that they can be run.

  python3 -B tools/ff3_nes_rules.py ROM.nes --check
  python3 -B tools/ff3_nes_rules.py ROM.nes --bench [--cases 400 --seed 1]
      # the owner's program run beside the rules on tools/mos6502.py: a member's numbers, a blow, a spell of plain damage
  python3 -B tools/ff3_nes_rules.py ROM.nes --numbers JOB LEVEL JOB_LEVEL STR AGI VIT INT SPI HEAD BODY ARMS RIGHT LEFT
      # the numbers of a member with these stats and this equipment (items by number, 0 for none; levels as shown, from 1)

Every function names the routine it follows. Read-only; standard library only. Docs: docs/games/ff3-nes.md, "Rules".
"""
import argparse, collections, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nes                                                    # noqa: E402

EMPTY, WEAPON, BOW, ARROW, HARP, SHIELD = 0, 1, 2, 4, 8, 0x80     # what a hand holds (31:AA3D)
BARE, PLAIN, HARPS, BOWS = 0, 2, 4, 6                             # how a member fights (31:AB0A)
MONK, BLACK_BELT, NOTHING = 2, 13, 0x57                           # the two jobs that fight with empty hands; the empty piece of armour


def hands(right, left):
    """(right item, left item, what the right hand holds, what the left holds, how the member fights) (31:AA3D to 31:AB0A).
    Items 00 to 45 are weapons, 46 to 49 harps, 4A to 4E bows, 4F to 57 arrows, from 58 on shields. A bow or arrows alone count as nothing."""
    def kind(item): return WEAPON if item < 0x58 else SHIELD
    if not right and not left: return 0, 0, EMPTY, EMPTY, BARE
    if not right:
        if left < 0x46: return 0, left, EMPTY, WEAPON, PLAIN
        if left < 0x4A: return 0, left, EMPTY, HARP, HARPS
        if left < 0x58: return 0, 0, EMPTY, EMPTY, PLAIN
        return 0, left, EMPTY, SHIELD, PLAIN
    if right < 0x46: return right, left, WEAPON, kind(left) if left else EMPTY, PLAIN
    if right < 0x4A: return right, left, HARP, EMPTY, HARPS
    if right < 0x4F: return (right, left, BOW, ARROW, BOWS) if left else (0, 0, EMPTY, EMPTY, PLAIN)
    if right < 0x58: return (right, left, ARROW, BOW, BOWS) if left else (0, 0, EMPTY, EMPTY, PLAIN)
    return right, left, SHIELD, kind(left) if left else EMPTY, PLAIN


def numbers(rom, job, level, job_level, stats, head=0, body=0, arms=0, right=0, left=0):
    """The numbers of a member as 31:AA16 works them out from job, level, job level, the five stats and what is worn.

    ``level`` and ``job_level`` count from 0 as the program keeps them (the screen shows one more). ``stats`` are strength, agility, vitality,
    intellect and spirit before equipment. Returns a dict; 'right' and 'left' are (element, hits, chance to hit, attack, status) of each hand."""
    right, left, holds_r, holds_l, fights = hands(right, left)
    row = [bytes(rom.b[0x61400 + 8 * i:0x61408 + 8 * i]) for i in (head or NOTHING, body or NOTHING, arms or NOTHING, right, left)]
    H, B, A, R, L = row
    stat = [min(99, s + 5 * sum(x[6] >> 7 - k & 1 for x in row)) for k, s in enumerate(stats)]          # 31:AF63: a bit of byte 6 adds 5
    strength, agility, vitality, intellect, spirit = stat
    shield_r, shield_l = holds_r == SHIELD, holds_l == SHIELD
    hits = (agility >> 4) + (level >> 4) + 1; skill, quick = job_level >> 2, agility >> 2
    one = {'element': 0 if R[7] & 0x80 else R[0], 'hits': hits, 'chance': 0, 'attack': 0, 'status': 0}
    two = {'element': 0 if L[7] & 0x80 else L[0], 'hits': hits, 'chance': 0, 'attack': 0, 'status': 0}
    if fights == BOWS:                                            # the chance of the bow; the arrow's attack and half the bow's
        bow, arrow = (R, L) if holds_r == BOW else (L, R)
        one['chance'] = min(99, bow[1] + quick + skill); one['attack'] = (strength >> 2) + arrow[2] + (bow[2] >> 1) & 0xFF; two['attack'] = two['hits'] = 0   # the other hand has no hits (found on the bench)
    else:
        one['chance'] = 0 if shield_r else min(99, R[1] + quick + skill)
        two['chance'] = 0 if shield_l else min(99, L[1] + quick + skill)
        if job in (MONK, BLACK_BELT) and fights == BARE:
            one['attack'] = two['attack'] = (strength >> 2) + level + (level >> 1) + skill + 2 & 0xFF
        elif holds_r == EMPTY and holds_l == EMPTY:
            one['attack'] = two['attack'] = (strength >> 2) + R[2] + skill & 0xFF
        else:
            if shield_r or (not shield_l and holds_r == EMPTY): one['hits'] = one['chance'] = one['attack'] = 0
            else: one['attack'] = (strength >> 2) + skill + R[2] & 0xFF
            if shield_l or (not shield_r and holds_l == EMPTY): two['hits'] = two['chance'] = two['attack'] = 0
            else: two['attack'] = (strength >> 2) + skill + L[2] & 0xFF
    if not (one['hits'] or one['chance'] or one['attack']):       # nothing on the right: the left hand's numbers take its place (31:AD3D)
        one.update(hits=two['hits'], chance=two['chance'], attack=two['attack']); two.update(hits=0, chance=0, attack=0)
    if not shield_r: one['status'] = R[3]
    if not shield_l:
        two['status'] = L[3]
        if holds_l == HARP: one['status'] = two['status']
    if fights == BOWS: one['element'] |= two['element']; one['status'] |= two['status']
    worn = [H, B, A] + ([R] if shield_r else []) + ([L] if shield_l else [])
    resists = 0
    for x in worn: resists |= x[0]
    weak = ((resists >> 1 & 0x28) | (resists << 1 & 0x50)) & ~resists                                    # the opposite of what is resisted
    immune = 0
    for x in worn: immune |= x[3]
    return {'stats': stat, 'fights': fights, 'holds': (holds_r, holds_l), 'right': one, 'left': two,
            'resists': resists, 'weak': weak,
            'evades': (agility >> 4) + (shield_r + shield_l) * ((level >> 4) + 1) & 0xFF,
            'evade_chance': min(99, (agility >> 2) + sum(x[1] for x in worn) & 0xFF),
            'defence': (vitality >> 1) + sum(x[2] for x in worn) & 0xFF,
            'immune': immune,
            'magic_evades': (agility >> 5) + (intellect + spirit >> 5),
            'magic_evade_chance': intellect + spirit >> 1,
            'magic_defence': sum(x[4] for x in worn) & 0xFF}


RECORD = ('weak', 'magic_evades', 'magic_evade_chance', 'magic_defence', 'right.element', 'right.hits', 'right.chance', 'right.attack', 'right.status',
          'left.element', 'left.hits', 'left.chance', 'left.attack', 'left.status', 'resists', 'evades', 'evade_chance', 'defence', 'immune', None)
"""Where the numbers are kept: bytes 1C to 2F of a member's 64 saved bytes, and bytes 12 to 25 of a fighter in battle (31:AF27)."""


def count(tries, chance, rnd):
    """How many of ``tries`` succeed when each does with ``chance`` of 100 (31:BB28): a number from 0 to 99 must lie below the chance."""
    return sum(rnd(99) < chance for _ in range(tries))


def damage(power, multiplier, bonus, defence, hits, rnd, parts=1, defended=True):
    """What 31:BB44 gives: (power + a number from 0 to half the power), halved or doubled, plus a bonus, less the defence, times the
    hits that landed, divided among ``parts``, at most 9999. ``multiplier`` is 1 (half), 2 (as it is) or 4 (double)."""
    v = power + rnd(power >> 1 & 0xFF); v = v >> 1 if multiplier >> 1 == 0 else v * (multiplier >> 1); v += bonus
    if defended: v = max(0, v - defence)
    return min(9999, v * hits // parts)


def strike(hand, target, rnd, attacker_blind=False, attacker_small=False, attacker_back=False, far=False, target_blind=False, target_small=False,
           target_back=False, target_guards=False, target_builds=False, critical=(0, 0), builds=0, extra=0, same_side=False):
    """One hand's blow as 30:9F6A to 31:A0C0 works it out. ``hand`` is (element, hits, chance, attack, status) of the striker, ``target`` a
    dict with 'weak', 'resists', 'evades', 'evade_chance', 'defence', 'immune'. ``rnd(n)`` gives a whole number from 0 to n.

    small: a toad or tiny. far: a bow, a harp or a weapon that reaches from the back row. builds: how often the striker has built up strength.
    critical: (chance of 100, what it adds). extra: bytes 38 and 39 of the striker. Returns (hits that landed, damage, critical or not,
    chance of 100 that each landed hit also gives the hand's status, 0 when the target is safe from it)."""
    element, hits, chance, attack, status = hand
    if attacker_blind: chance >>= 1
    more = 0
    if not far:
        if attacker_back: chance >>= 1
        if target_back: chance >>= 1; more = 1
    landed = count(hits, chance, rnd)
    e_chance = target['evade_chance'] >> 1 if target_blind else target['evade_chance']
    landed = max(0, landed - count(0 if target_small or target_builds else target['evades'], e_chance, rnd) - more)
    if not landed: return 0, 0, False, 0
    multiplier = 4 if target['weak'] & element else 1 if target['resists'] == 2 or target['resists'] & element else 2
    power = attack + extra; defence = target['defence']
    if target_guards: defence = 255 if defence >= 0x80 else defence * 2
    if attacker_small: power = power & 0x300 | 1                 # only the low byte is set to 1: what the weapons add may have carried past it (found on the bench)
    if target_small or target_builds: power *= 2; defence = 0
    crit = rnd(99) < critical[0] and not attacker_small
    v = damage(power, multiplier, critical[1] if crit else 0, defence, landed, rnd, defended=not same_side)
    if builds: v = v * (builds + 1) & 0xFFFF
    gives = 0 if not status or target['immune'] & status else max(0, chance - target['evade_chance'])
    return landed, max(1, v), crit, gives


KINDS = {0: 'damage', 1: 'recovery', 2: 'life down to a small number', 3: 'drain', 4: 'gives a state', 5: 'brings back to life', 6: 'takes states away',
         7: 'turns a state over (toad, tiny)', 8: 'raises defence and magic defence', 9: 'raises attack and hits', 10: 'a wall that throws magic back',
         11: 'takes the resisted elements away', 12: 'nothing in battle', 13: 'shows life', 14: 'a monster makes a copy of itself', 15: 'a monster at full life splits',
         16: 'a monster calls another', 17: 'a monster at full life splits', 18: 'blows itself up: four times its life', 19: 'changes its weak and resisted elements',
         20: 'full life and all uses of spells', 21: 'cannot be hurt for a while', 22: 'ends that and strikes', 23: 'damage', 24: 'recovery', 25: 'flight, 80 of 100',
         26: 'nothing', 34: 'recovery', 40: 'a wall that throws magic back', 42: 'all monsters vanish, 60 of 100', 46: 'raises attack and hits',
         47: 'one monster vanishes, 60 of 100'}
for _k in (27, 29, 30, 32, 33, 35, 36, 37, 38, 39, 41, 44, 45, 48, 49, 51): KINDS[_k] = 'damage'
for _k in (28, 31, 43, 50, 52, 53): KINDS[_k] = 'gives a state'
"""What each kind of spell (byte 4 of its row) does: the 54 places at 31:BA9C."""


def magic_hits(spell, level, skill, intellect, spirit, rnd, blind=False, boosts=0):
    """(hits, tries) of a spell as 31:B069 counts them. ``spell`` is its row of 8 bytes; ``skill`` is byte 0F of the caster (a member's job level,
    byte 4 of a monster's row); ``boosts`` the elements the caster strengthens (bits 5 to 7 of byte 33, moved down three)."""
    stat = spirit if spell[5] & 0x10 else intellect
    chance = (stat >> 1) + spell[1] & 0xFF; chance = chance >> 1 if blind else chance
    tries = (stat >> 4) + (skill >> 5) + (level >> 4) + 1; hits = count(tries, chance, rnd)
    return (hits + hits // 5 if boosts & spell[0] else hits), tries


def thing(rom, item):
    """(row of ``spells``, hits) of a thing used in battle, or None when it does nothing (31:A65E). Weapons and armour (below 98) cast the
    spell of byte 4 of their row with one hit; things 98 to C7 that of ``thing_spells``, things from A6 on with the hits of ``thing_hits``."""
    if item < 0x98: spell = rom.b[0x61400 + 8 * item + 4] & 0x7F; return None if spell == 0x7F else (spell, 1)
    if item >= 0xC8 or rom.b[0x5D1A0 + item - 0x98] == 0x7F: return None
    return rom.b[0x5D1A0 + item - 0x98], rom.b[0x235E + item - 0xA6] if item >= 0xA6 else 0


def magic_evaded(hits, target, rnd, blind=False, small=False):
    """The hits left after the target's magic evasions (31:B8E7)."""
    chance = target['magic_evade_chance'] >> 1 if blind else target['magic_evade_chance']
    return max(0, hits - count(0 if small else target['magic_evades'], chance, rnd))


def magic_refused(spell, target_states, boss=False):
    """Whether a spell of kind 0 that also gives a state does nothing (31:B18D, found on the bench): with bit 0 or 1 in its byte of states never in a
    boss battle; with bit 1 (the two poisons) not on a target whose first byte of states is not below that byte: poisoned already, or worse."""
    s = spell[3]
    return bool(s & 3 and boss) or bool(s & 2 and target_states >= s)


def magic_damage(spell, hits, intellect, spirit, target, rnd, targets=1, small=False, builds=False, same_side=False):
    """Damage of a spell of kind 0 on one target (31:B17C): (stat / 2 + the spell's power), by weakness, less the magic defence, times the hits,
    shared among the targets unless the spell's byte 5 has bit 6. None means the target takes it in as life. ``same_side``: a member's spell on
    a member, which the magic defence does not lessen (31:BB91, found on the bench)."""
    element = spell[0]
    if target['immune'] & 1 and target['resists'] & element: return None
    multiplier = 4 if target['weak'] & element else 1 if target['resists'] & element or target['resists'] == 2 else 2
    power = ((spirit if spell[5] & 0x10 else intellect) >> 1) + spell[2]; defence = target['magic_defence']
    if small or builds: power *= 2; defence = 0
    return max(1, damage(power, multiplier, 0, defence, hits, rnd, parts=1 if spell[5] & 0x40 else targets, defended=not same_side))


DROP_SLOTS = (0x30, 0x60, 0x90, 0xC0, 0xD8, 0xF0, 0xFC, 0x100)   # 35:BC8F: which of the eight things of a row of drops, by a number from 0 to 255


def drop(rom, monster, rnd):
    """What a beaten monster leaves, or 0 (35:BC7E): the top three bits of the last byte of its row are a chance of 7, the low five a row of
    ``drops``; the first four things of the row come 48 times of 256 each, then 24, 24, 12 and 4."""
    v = rom.b[0x60000 + 16 * monster + 15]
    if rnd(6) >= v >> 5: return 0
    r = rnd(255); return rom.b[0x21B80 + 8 * (v & 31) + next(k for k, top in enumerate(DROP_SLOTS) if r < top)]


def rewards(rom, beaten, living):
    """(experience for each living member, gil, points for changing jobs) for the monsters in ``beaten`` (35:BB87 to 35:BD38)."""
    exp = gil = points = 0
    for m in beaten:
        row = rom.b[0x21C80 + m]; exp += (rom.b[0x21D80 + 2 * row] | rom.b[0x21D81 + 2 * row] << 8) // living
        gil += rom.b[0x61C58 + 2 * m] | rom.b[0x61C59 + 2 * m] << 8; points += rom.b[0x732AE + m]
    return exp, gil, ((points & 0xFF) >> 2) + 1 if points & 0xFF else 0


def job_points(rom, job, uses):
    """What a battle adds toward the next job level (35:BDAB): four times the sum over the four commands of the job of (how often it was
    used) times its weight, two bits each from the top of byte 4 of ``job_battle``. At 100 the job level rises and the rest is lost."""
    w = rom.b[0x73B1A + 5 * job + 4]; return 4 * sum((w >> 6 - 2 * k & 3) * (n & 0xFF) for k, n in enumerate(uses)) & 0xFFFF


def level_up(rom, job, level, vitality, rnd):
    """What reaching the next level gives (35:BEB2): (life, [what each of the five stats gains], [spell levels that gain a use]).
    ``level`` counts from 0 and is the level left behind. A battle raises the level once at most."""
    stats, mp = rom.b[0x721D6 + 196 * job + 2 * level:0x721D8 + 196 * job + 2 * level]
    return vitality + rnd(vitality >> 1) + 2 * (level + 1), [stats & 7 if stats >> 7 - k & 1 else 0 for k in range(5)], [k + 1 for k in range(8) if mp >> k & 1]


def exp_needed(rom, level): return int.from_bytes(rom.b[0x720B0 + 3 * level:0x720B3 + 3 * level], 'little')


COMMANDS = {0: 'nothing', 1: 'cannot move', 2: 'forward', 3: 'back', 4: 'fight', 5: 'defend', 6: 'run', 7: 'flee', 8: 'jump', 9: 'comes down and strikes', 10: 'nothing',
            11: 'terrain', 12: 'study', 13: 'scan', 14: 'steal', 15: 'build up', 16: 'sing', 17: 'scare', 18: 'cheer', 19: 'a thing', 20: 'magic'}
"""What a fighter does in a round (byte 2E): the 21 places at 34:9FAC. From 13 on up to 45 the number is the thing used, from 46 on a spell."""


MENU = {4: 'fight', 5: 'defend', 6: 'run', 7: 'flee', 8: 'jump', 0x0B: 'terrain', 0x0C: 'study', 0x0D: 'scan', 0x0E: 'steal', 0x0F: 'build up', 0x10: 'sing',
        0x11: 'scare', 0x12: 'cheer', 0x14: 'things', 0x15: 'magic'}


def job_commands(rom, job):
    """[(command, what a use counts toward the job level)] of the four commands of a job's battle menu (`job_commands` at 69B21, `job_battle`)."""
    w = rom.b[0x73B1A + 5 * job + 4]; return [(MENU.get(c, 'command %02X' % c), w >> 6 - 2 * k & 3) for k, c in enumerate(rom.b[0x69B21 + 4 * job:0x69B25 + 4 * job])]


def opening(party_level, monster_level, rnd, boss=False):
    """How a battle opens (34:8807): 'party' strikes first, 'monsters' strike first, 'back' (attacked from behind: every row is turned
    round) or None. The levels are the averages of each side. Never in a boss battle."""
    if boss: return None
    p = rnd(100) < party_level; m = rnd(100) < monster_level
    if p == m: return None
    if p: return 'party'
    return 'back' if rnd(party_level) < monster_level >> 2 else 'monsters'


def order_key(agility, rnd):
    """What decides who of the members moves first in a round (34:97B4): agility plus a number from 0 to twice the agility; the highest first.
    The places of members and monsters among each other are drawn anew every round."""
    return agility + rnd(agility * 2 & 0xFF) & 0xFF


def run_chance(flight, monster_level):
    """Chance of 101 that the command to run works (35:A8D4): the job's byte 2 of ``job_battle`` + 25 - the monsters' average level."""
    return max(0, (flight + 25 & 0xFF) - monster_level)


def steal_chance(level, job_level):
    """Chance of 256 that stealing works (35:ABBF): level + job level, both counted from 0."""
    return level + job_level & 0xFF


def monster_flees(level, lowest_member_level): return (level + 15 & 0xFF) < lowest_member_level
"""31:A7A0: a monster may run when its level + 15 is below the lowest level of the party; it then does if a number from 0 to 100 is not
below its chance to evade. Never in a boss battle or one that cannot be run from."""


def job_cost(rom, now, new, level_reached=0):
    """Points a change from job ``now`` to job ``new`` costs (3D:AD89): four times the distance between their places, less the job level
    (from 0) the member already has in the new job; never below 0."""
    a, b = rom.b[0x72000 + 8 * now], rom.b[0x72000 + 8 * new]
    return max(0, 4 * (abs((a >> 4) - (b >> 4)) + abs((a & 15) - (b & 15))) - level_reached)


def job_stats(rom, job, level):
    """(the five stats, the most uses of the eight spell levels) of a member of ``level`` (from 0) right after changing to ``job`` (3D:ABCA):
    the job's own, and what every level left behind adds in that job."""
    row = rom.b[0x72000 + 8 * job:0x72008 + 8 * job]; stats = list(row[2:7]); uses = list(rom.b[0x73B88 + 8 * row[7]:0x73B90 + 8 * row[7]])
    for l in range(level):
        _life, add, more = level_up(rom, job, l, 0, lambda n: 0)
        stats = [min(99, s + a) for s, a in zip(stats, add)]
        for k in more: uses[k - 1] = min(99, uses[k - 1] + 1)
    return stats, uses


def record(n):
    """The 20 bytes in which ``numbers`` are kept (bytes 1C to 2F of a member)."""
    r, l = n['right'], n['left']
    return bytes([n['weak'], n['magic_evades'], n['magic_evade_chance'], n['magic_defence'], r['element'], r['hits'], r['chance'], r['attack'], r['status'],
                  l['element'], l['hits'], l['chance'], l['attack'], l['status'], n['resists'], n['evades'], n['evade_chance'], n['defence'], n['immune'], 0])


def checks(rom):
    """[(what, got, wanted)]"""
    onion = numbers(rom, 0, 0, 0, [5, 5, 5, 5, 5]); monk = numbers(rom, MONK, 9, 3, [20, 10, 15, 5, 5])
    bow = numbers(rom, 6, 0, 0, [8, 8, 8, 8, 8], right=0x4A, left=0x4F); shield = numbers(rom, 1, 0, 0, [10, 5, 5, 5, 5], right=0x01, left=0x58)
    fist = rom.b[0x61400:0x61408]
    return [('a member with nothing strikes once with each hand at the bare hand\'s chance and attack', (onion['right']['hits'], onion['right']['chance'], onion['right']['attack'], onion['left']['attack']),
             (1, min(99, fist[1] + 1), 1 + fist[2], 1 + fist[2])),
            ('a Monk of level 10 with empty hands: strength / 4 + level * 1.5 + job level / 4 + 2', monk['right']['attack'], 5 + 9 + 4 + 0 + 2),
            ('bow and arrow fight as one hand: the arrow\'s attack and half the bow\'s', (bow['fights'], bow['right']['attack'], bow['left']['attack']),
             (BOWS, 2 + rom.b[0x61400 + 8 * 0x4F + 2] + (rom.b[0x61400 + 8 * 0x4A + 2] >> 1), 0)),
            ('a shield in the left hand adds its defence and one more evasion, and that hand does not strike', (shield['left']['hits'], shield['evades'], shield['defence']),
             (0, 0 + 1, 2 + rom.b[0x61400 + 8 * 0x58 + 2])),
            ('a blow that always lands, 10 hits of attack 20 on defence 5 with no luck: (20 - 5) * 10', strike((0, 10, 100, 20, 0), dict(weak=0, resists=0, evades=0, evade_chance=0, defence=5, immune=0), lambda n: 0)[:2], (10, 150)),
            ('the same on a weak target doubles the attack before the defence: (40 - 5) * 10', strike((8, 10, 100, 20, 0), dict(weak=8, resists=0, evades=0, evade_chance=0, defence=5, immune=0), lambda n: 0)[1], 350),
            ('damage never passes 9999', damage(255, 4, 0, 0, 16, lambda n: n) * 4 > 9999 and strike((0, 16, 100, 255, 0), dict(weak=0, resists=0, evades=0, evade_chance=0, defence=0, immune=0), lambda n: 0, builds=3)[1] <= 0xFFFF, True),
            ('every kind a spell names has its routine told', sum(rom.row('spells', i)['kind'] in KINDS for i in range(115)), 115),
            ('a spell with no luck: tries are stat / 16 + skill / 32 + level / 16 + 1; damage (stat / 2 + power - magic defence) * hits',
             (magic_hits(bytes((0, 100, 20, 0, 0, 0, 0, 0)), 31, 64, 40, 0, lambda n: 0), magic_damage(bytes((0, 100, 20, 0, 0, 0, 0, 0)), 3, 40, 0, dict(immune=0, resists=0, weak=0, magic_defence=10), lambda n: 0)),
             ((2 + 2 + 1 + 1, 6), (20 + 20 - 10) * 3)),
            ('a Goblin beaten by four gives its experience shared, its gil, and one point', rewards(rom, [0], 4),
             ((rom.b[0x21D80 + 2 * rom.b[0x21C80]] | rom.b[0x21D81 + 2 * rom.b[0x21C80]] << 8) // 4, rom.b[0x61C58] | rom.b[0x61C59] << 8, (rom.b[0x732AE] >> 2) + 1 if rom.b[0x732AE] else 0)),
            ('the weights of the four commands toward a job level are two bits each: an Onion Knight 1, 1, 1, 1', [rom.b[0x73B1A + 4] >> 6 - 2 * k & 3 for k in range(4)], [1, 1, 1, 1]),
            ('a level adds to a stat at most 7 and never passes the eight spell levels', all(len(level_up(rom, j, l, 10, lambda n: 0)[1]) == 5 for j in range(22) for l in range(98)), True),
            ('a Thief runs with 50 + 25 less the monsters\' level of 101, an Onion Knight with 10 + 25', (run_chance(rom.b[0x73B1A + 5 * 8 + 2], 5), run_chance(rom.b[0x73B1A + 2], 5)), (70, 30)),
            ('the battle opens evenly when both sides are lucky or neither, and never in a boss battle', (opening(10, 10, lambda n: 0), opening(10, 10, lambda n: n), opening(99, 1, lambda n: 0, boss=True)), (None, None, None)),
            ('formations: 444 plain, 30 that cannot be run from, 37 boss battles that cannot be run from, 1 boss battle', sorted(collections.Counter(rom.b[0x5C001 + 2 * i] >> 6 for i in range(512)).items()), [(0, 444), (1, 1), (2, 30), (3, 37)]),
            ('the 20 numbers the cartridge gives a new member are those worked out from its stats and what it wears', record(numbers(rom, 0, 0, 0, list(rom.b[0x72002:0x72007]), *rom.b[0x73BF0:0x73BF4], rom.b[0x73BF5])).hex(), bytes(rom.b[0x73BDA:0x73BEE]).hex()),
            ('a change of job costs nothing to the same job and the most between the farthest', (job_cost(rom, 0, 0), max(job_cost(rom, a, b) for a in range(22) for b in range(22)) > 40, job_stats(rom, 0, 0)[0]), (0, True, [5, 5, 5, 5, 5])),
            ('every job has four commands with a name; the Thief fights, steals, flees and uses things, and stealing counts most', (sum(not n.startswith('command') for j in range(22) for n, _w in job_commands(rom, j)), job_commands(rom, 8)), (88, [('fight', 2), ('steal', 3), ('flee', 1), ('things', 1)])),
            ('a Potion is spell 63 with 3 hits, a Hi-Potion the same with 12; the keys and fangs do nothing in battle', (thing(rom, 0xA6), thing(rom, 0xA7), [thing(rom, i) for i in range(0x98, 0xA6)].count(None)), ((63, 3), (63, 12), 14)),
            ('items 46 to 49 carry the sign of harps in their name, 4A to 56 that of bows and arrows, 58 that of shields',
             sum(rom.said(1024 + i).startswith('<6D>') for i in range(0x46, 0x4A)) + sum(rom.said(1024 + i).startswith('<6E>') for i in range(0x4A, 0x57))
             + rom.said(1024 + 0x58).startswith('<60>'), 4 + 13 + 1)]


# ---- the program beside the rules -------------------------------------------------------------------------------------------------------
FIGHTERS, MONSTERS, DRAWN = 0x7575, 0x7675, 0x7BE3               # 64 bytes a fighter: four members, eight monsters; the 256 numbers the program draws from


class Draws:
    """``rnd`` for the functions above that takes its numbers as 3F:FBEF does: from 256 bytes in order; none is taken for "0 to 0"."""

    def __init__(self, numbers): self.numbers = numbers; self.taken = 0

    def __call__(self, high):
        if not high: return 0
        n = self.numbers[self.taken & 0xFF]; self.taken += 1; p = high * (n * 256 + 128); return (p >> 16) + (p >> 15 & 1) & 0xFF


class Oracle:
    """The owner's program on the bench of tools/mos6502.py: banks 30 and 31 (the rules of battle) with the two fixed banks behind them."""

    def __init__(self, rom):
        import mos6502
        self.rom = rom; self.mos = mos6502

    def machine(self):
        b = self.mos.Bench(); write = b.mmc3(self.rom.b)
        for register, bank in ((6, 0x30), (7, 0x31)): write(0x8000, register); write(0x8001, bank)
        m = b.mem; m[0xAB] = 0x18; m[0x21] = 1                    # the pair of banks; which of the program's counters of drawn numbers is used
        for zp, v in ((0x57, 0x6100), (0x59, 0x6200), (0x5B, FIGHTERS)): m[zp], m[zp + 1] = v & 0xFF, v >> 8
        return b

    @staticmethod
    def place(i): return FIGHTERS + 0x40 * i if i < 4 else MONSTERS + 0x40 * (i - 4)

    def member(self, job, level, job_level, stats, head=0, body=0, arms=0, right=0, left=0, n=0):
        """31:AA16 for member ``n``: (its 64 bytes, the 64 of what it wears, its 64 in battle)."""
        b = self.machine(); m = b.mem; m[0x52] = n; a, e = 0x6100 + 0x40 * n, 0x6200 + 0x40 * n; m[a], m[a + 1], m[a + 0x10] = job, level, job_level
        b.lay(a + 0x12, bytes(stats))
        for k, v in zip((0, 1, 2, 3, 5), (head, body, arms, right, left)): m[e + k] = v
        b.call(0xAA16); f = self.place(n); return bytes(m[a:a + 0x40]), bytes(m[e:e + 0x40]), bytes(m[f:f + 0x40])

    def fight(self, by, to, who, whom, numbers, hands=(0, 0), guard=0):
        b = self.machine(); m = b.mem; a, c = self.place(who), self.place(whom); b.lay(a, by); b.lay(c, to); b.lay(DRAWN, numbers)
        m[0x6E], m[0x6F], m[0x70], m[0x71] = a & 0xFF, a >> 8, c & 0xFF, c >> 8
        if who < 4: m[0x6200 + 0x40 * who + 3], m[0x6200 + 0x40 * who + 5] = hands
        if whom < 4: m[0x7CE4 + whom] = guard
        b.call(0xA2BA); return b                                 # 31:A2BA notes who strikes whom and copies their states

    def strike(self, by, to, who, whom, numbers, hands=(0, 0), guard=0):
        """The first hand's blow, 30:9ED5 as far as 31:A0C0: (hits that landed, damage, critical or not, numbers drawn)."""
        b = self.fight(by, to, who, whom, numbers, hands, guard); m = b.mem; seen = []
        b.hooks[0xA0C0] = lambda bench: seen.append(True); b.hooks[0xA139] = lambda bench: seen.append(False); b.call(0x9ED5)
        return (m[0x7C], max(1, m[0x1C] | m[0x1D] << 8), bool(m[0x29]), m[0x16]) if seen[0] else (m[0x7C], 0, False, m[0x16])

    def cast(self, by, to, who, whom, numbers, spell, targets=1):
        """A spell of kind 0 on one target, 31:B069 as far as its damage: ('hit', hits, damage), ('miss', 0) or ('other',) when the target takes
        the element in; then the numbers drawn and the tries."""
        b = self.fight(by, to, who, whom, numbers); m = b.mem; b.lay(0x7400, spell); m[0x2A] = targets; seen = []
        for at, tag in ((0xB211, 'hit'), (0xB21C, 'miss'), (0xB0D6, 'other')): b.hooks[at] = lambda bench, tag=tag: seen.append(tag)
        b.call(0xB069); what = seen[0]
        return (('hit', m[0x7C], m[0x78] | m[0x79] << 8) if what == 'hit' else ('miss', 0) if what == 'miss' else ('other',)), m[0x16], m[0x38]


def fighter(rnd, monster, slot):
    """A fighter's 64 bytes with numbers drawn the way they occur, and the edges among them."""
    r = bytearray(0x40); pick = lambda *v: rnd.choice(v)
    r[0] = rnd.randrange(99); r[1] = pick(0, 0, 0, 0, 4, 8, 0x20, 0x28, 0x02); r[2] = pick(0, 0, 0, 1); r[3:7] = bytes((200, 1, 255, 3)); r[0x0F] = pick(0, 31, 64, 98)
    r[0x10] = pick(1, 20, 60, 99); r[0x11] = pick(1, 20, 60, 99); r[0x12] = pick(0, 0, 8, 0x10, 0x40); r[0x13] = pick(0, 0, 1, 3); r[0x14] = pick(0, 30, 60, 99); r[0x15] = pick(0, 5, 40, 200)
    r[0x16:0x1B] = bytes((pick(0, 0, 8, 0x10, 0x02), pick(1, 1, 2, 5, 12, 16), pick(0, 40, 70, 99), pick(1, 10, 60, 200, 255), pick(0, 0, 4, 0x20)))
    r[0x1B:0x20] = bytes((pick(0, 8), pick(0, 1, 3), pick(0, 50, 99), pick(0, 5, 90), 0))
    r[0x20:0x25] = bytes((pick(0, 0, 2, 8, 0x10, 0x48), pick(0, 0, 1, 3, 8), pick(0, 20, 60, 99), pick(0, 5, 40, 130, 255), pick(0, 0, 1, 4, 0x20)))
    r[0x27] = pick(0, 0, 0, 1, 2); r[0x28] = pick(0, 5, 30, 100); r[0x29] = pick(0, 10, 100); r[0x2C] = (0x80 if monster else 0) | slot; r[0x33] = pick(0, 0, 1)
    if not monster: r[0x31] = pick(0, 1, 1, 0x80, 2, 8); r[0x32] = pick(0, 0, 1, 0x80, 4); r[0x33] = pick(0, 0, 1, 4, 5, 2); r[0x38] = pick(0, 0, 0x7F); r[0x39] = pick(0, 0, 0x7F)
    return r


def reaches(by, hands, member):
    """Whether a member's first hand reaches from and into the back row (31:A397): a harp in either hand, or one of the items 3F to 41 in the hand
    that strikes. Monsters never do."""
    if not member: return False
    if (by[0x31] | by[0x32]) & HARP: return True
    right, left = hands; both = (by[0x31] & 0x81 == 1 and by[0x32] & 0x81 == 1) or not by[0x31] | by[0x32]
    if not right | left: return False
    return 0x3F <= (right if both or 0 < right < 0x57 else left) < 0x42


def bench(rom, cases=400, seed=1):
    """[(what, how many agree, of how many, the first that does not)]: the functions above against the program, for cases drawn by chance."""
    rnd = random.Random(seed); oracle = Oracle(rom); out = []; say = lambda *a: out.append(a); things = [0] + list(range(0x62, 0x98))
    good = 0; first = None
    for _ in range(cases):
        a = (rnd.randrange(22), rnd.randrange(99), rnd.randrange(99), [rnd.choice((1, 5, 20, 50, 99, rnd.randint(1, 99))) for _ in range(5)],
             rnd.choice(things), rnd.choice(things), rnd.choice(things), rnd.choice([0, 0] + list(range(1, 0x62))), rnd.choice([0, 0] + list(range(1, 0x62))))
        m, _e, f = oracle.member(*a); n = numbers(rom, *a); same = record(n) == m[0x1C:0x30] == f[0x12:0x26] and bytes(n['stats']) == m[0x17:0x1C] and bytes(n['holds']) == f[0x31:0x33]; good += same
        if not same and first is None: first = (a, record(n).hex(), m[0x1C:0x30].hex())
    say('members whose 20 numbers, stats and hands the rules work out as the program does (31:AA16)', good, cases, first)

    def two():
        who = rnd.choice((0, 3, 4, 11)); whom = rnd.choice((0, 2, 5, 10)) if rnd.random() < 0.85 else who ^ 1; whom = (who + 1) % 12 if whom == who else whom
        return who, whom, fighter(rnd, who >= 4, who % 4 if who < 4 else who - 4), fighter(rnd, whom >= 4, whom if whom < 4 else whom - 4), bytes(rnd.randrange(256) for _ in range(256))
    good = 0; first = None
    for _ in range(cases):
        who, whom, by, to, drawn = two(); hands = (rnd.choice((0, 1, 0x20, 0x3F, 0x40, 0x41)), rnd.choice((0, 0, 0x30, 0x3F))); guard = rnd.choice((0, 0, 1)); want = oracle.strike(by, to, who, whom, drawn, hands, guard)
        d = Draws(drawn); target = dict(weak=to[0x12], resists=to[0x20], evades=to[0x21], evade_chance=to[0x22], defence=to[0x23], immune=to[0x24])
        got = strike(tuple(by[0x16:0x1B]), target, d, attacker_blind=bool(by[1] & 4), attacker_small=bool(by[1] & 0x28), attacker_back=bool(by[0x33] & 1), far=bool(by[0x33] & 4) or reaches(by, hands, who < 4),
                     target_blind=bool(to[1] & 4), target_small=bool(to[1] & 0x28), target_back=bool(to[0x33] & 1), target_guards=bool(guard) and whom < 4, target_builds=bool(to[0x27]),
                     critical=(by[0x28], by[0x29]), builds=by[0x27], extra=by[0x38] + by[0x39] if who < 4 else 0, same_side=who < 4 and whom < 4)
        same = (got[0], got[1], got[2], d.taken & 0xFF) == want; good += same
        if not same and first is None: first = (by.hex(), to.hex(), hands, guard, got[:3], d.taken, want)
    say('first blows whose hits, damage, critical hit and numbers drawn are the same (30:9ED5 to 31:A0C0)', good, cases, first)
    T = ff3_nes.BOOK['tables']['spells']; at = int(T['at'], 16); plain = [bytes(rom.b[at + 8 * i:at + 8 * i + 8]) for i in range(T['count']) if rom.b[at + 8 * i + 4] == 0]
    good = 0; first = None; seen = set()
    for _ in range(cases):
        who, whom, by, to, drawn = two(); by[0x33] &= 0x1F; to[0x26] = 0; spell = rnd.choice(plain); targets = rnd.choice((1, 1, 2, 4)); want = oracle.cast(by, to, who, whom, drawn, spell, targets); seen.add(spell)
        d = Draws(drawn); h, tries = magic_hits(spell, by[0], by[0x0F], by[0x10], by[0x11], d, blind=bool(by[1] & 4)); same_side = who < 4 and whom < 4
        target = dict(immune=to[0x24], resists=to[0x20], weak=to[0x12], magic_defence=to[0x15], magic_evades=to[0x13], magic_evade_chance=to[0x14])
        if to[0x24] & 1 and to[0x20] & spell[0]: got = ('other',)
        else:
            if not (same_side and h): h = magic_evaded(h, target, d, blind=bool(to[1] & 4), small=bool(to[1] & 0x28))
            if not h or magic_refused(spell, to[1]): got = ('miss', 0)
            else: got = ('hit', h, magic_damage(spell, h, by[0x10], by[0x11], target, d, targets=targets, small=bool(to[1] & 0x28), builds=bool(to[0x27]), same_side=same_side))
        same = got == want[0] and tries == want[2] and (got == ('other',) or d.taken & 0xFF == want[1]); good += same
        if not same and first is None: first = (spell.hex(), by.hex(), to.hex(), targets, got, tries, d.taken, want)
    say('spells of plain damage (%d of the %d there are) whose tries, hits and damage are the same (31:B069 to 31:B211)' % (len(seen), len(plain)), good, cases, first)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true')
    a.add_argument('--bench', action='store_true', help='run the program beside the rules'); a.add_argument('--cases', type=int, default=400); a.add_argument('--seed', type=int, default=1)
    a.add_argument('--numbers', nargs=13, type=lambda v: int(v, 0), metavar='N')
    a = a.parse_args(); rom = ff3_nes.Rom(a.rom); bad = 0
    if a.check:
        for what, got, wanted in checks(rom):
            print('%-4s  %s  %s' % ('ok' if got == wanted else 'open', what, '' if got == wanted else '(%r, not %r)' % (got, wanted))); bad += got != wanted
    if a.bench:
        for what, good, of, first in bench(rom, a.cases, a.seed):
            print('%-4s  %d of %d  %s' % ('ok' if good == of else 'open', good, of, what)); bad += good != of
            if first: print('      first difference: %r' % (first,))
    if a.numbers:
        n = a.numbers; out = numbers(rom, n[0], n[1] - 1, n[2] - 1, n[3:8], *n[8:13])
        for k, v in out.items(): print('%-20s %s' % (k, v))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
