#!/usr/bin/env python3
"""The rules of battle of the Pixel Remasters, written out, and tested against the program of the Steam version: each rule here is run
beside the routine of the game (tools/pr_oracle.py) on cases drawn by chance, and both must give the same answer after asking for the
same chance in the same order. Page: docs/games/pr-rules.md.

  python3 -B tools/pr_rules.py GAME_FOLDER                         the rules of this game, each with its test
  python3 -B tools/pr_rules.py GAME_FOLDER --cases 2000            more cases per rule (300 unless said)
  python3 -B tools/pr_rules.py GAME_FOLDER --tell 17               case 17 of each rule: what went in, what came out, and the notes that
                                                                   the makers left in the routine, as it writes them during the run
  python3 -B tools/pr_rules.py GAME_FOLDER --vectors 40            keep 40 cases of each rule with the program's answers (data/pr_rule_vectors.json)
  python3 -B tools/pr_rules.py replay                              the rules against the kept cases: no game, no emulator

A rule is a plain function of numbers and lists; nothing of the game is kept here. The numbers that a game sets for itself (the highest
attack, the highest chance to hit) are read from its own table ``game_constant_int``. Needs Unicorn for the test, nothing for the rules."""
import argparse, os, random, re, sys

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

DEFEND, DOWN, SLEEP, PARALYSIS, BLIND = 1, 5, 7, 8, 9                        # Last.Defaine.ConditionType
HIT, CRITICAL, MISS, ZERO = 0, 1, 2, 3
HEALS, MP_HIT = 4, 5                             # Last.Systems.HitType
RESISTS = (1,)
HALF = 2
ABSORBS = 4
WHITE, BLACK = 1, 2                                                        # Last.Defaine.Master.AbilityType
OF_THE_GROUND, FLIES, OF_THE_WATER = 6, 7, 8                                 # flags of a monster (monster_flag_group.monster_flag_id), as FF2's routine reads them
QUAKE, CYCLONE, TSUNAMI = (721, 782), (722, 781), (703,)                     # rows of FF2's table ability that its routine names by number
CURSE = 406
SMALL = {401, 402}                                                    # made small, made a toad
REAR = 2                                                              # Last.Defaine.CorpsId
BY_ELEMENT, BY_CONDITION = 1, 2                                       # Last.Defaine.Master.ConditionResistanceDeisionType
WEAK = 1                                                              # how a target stands to an element, in its list of elements: 1 is "weak to it"


def within(v, top): return max(0, min(v, top))


def ff1_attack(K, user, target, weapon, draw):
    """FINAL FANTASY: one attack with a weapon or bare hands (Last.Battle.CalcExecuteFF1::PhysicalExecution).

    user:   attack, critical, accuracy, multiplier, speed, conditions, races (the kinds of foe it is strong against), elements (of its blows);
            a monster also: adds (the condition that its blow carries, 0 for none)
    target: evasion, defense, conditions, races (what it is), elements {element: how it stands to it}; against a monster that adds a
            condition also: withstands {condition: how}, magic evasion
    weapon: elements (the elements of the weapon's group of weak points)
    draw(a, b): a whole number from a up to, not including, b. Returns (damage, kind of hit, blows that landed, conditions added)."""
    top_hit, top_attack, top_evasion, top_damage = K['MAX_ACCURACY_RATE'], K['MAX_ATTACK'], K['MAX_EVASION_RATE'], K['MAX_HIT_VALUE']
    hit = min(top_hit, 205); attack = user['attack']; evasion = target['evasion']
    if BLIND in user['conditions']: hit = within(hit - 40, top_hit); evasion = within(evasion + 40, top_evasion)
    if BLIND in target['conditions']: hit = within(hit + 40, top_hit); evasion = within(evasion - 40, top_evasion)
    elements = weapon['elements'] + user['elements']
    if any(r in target['races'] for r in user['races']) or any(e in elements for e, how in target['elements'].items() if how == WEAK):
        hit = within(hit + 40, top_hit); attack += 4
    if SLEEP in target['conditions'] or PARALYSIS in target['conditions']: attack = attack * 5 // 4
    else: hit = within(hit + user['accuracy'] - evasion, top_hit)
    hit = max(hit, 1); chance = min(user['critical'], hit)             # never no chance at all; and no surer of a critical blow than of a blow
    total = landed = 0; critical = False; added = []
    for _ in range(max(1, user['multiplier'] * user['speed'])):
        a = draw(0, 201); blow = within(attack + draw(0, attack + 1), top_attack)
        if hit >= a:
            damage = max(1, blow - target['defense']); landed += 1
            if chance >= a: damage += blow; critical = True
            total = within(total + damage, top_damage)
            if user.get('adds'):                                      # a monster whose blow carries a condition
                rate = (0 if target['withstands'].get(user['adds']) in RESISTS else 100) - target['magic evasion']
                if max(rate, 1) >= draw(0, 201): added.append(user['adds'])
    if DEFEND in target['conditions']: total = max(1, total // 2)
    return total, (MISS if not landed else CRITICAL if critical else HIT), landed, added


def ff1_magic(K, user, target, spell, draw):
    """FINAL FANTASY: the damage of a spell (Last.Battle.CalcExecuteFF1::MagicExecution).

    user: intelligence, luck. target: magic evasion, elements {element: how it stands to it}, party (true for a member of the party).
    spell: power (standard_value), hit (adding_hit_rate), weak hit (weak_hit_rate), resisted hit (valid_hit_rate), element. Returns the damage."""
    mind, luck = user['intelligence'], user['luck']; top = K['MAX_HIT_VALUE']
    damage = within(max(1, mind // 10) if mind < 50 else (mind - 50) // 16 + 5, top)
    damage = within(damage * spell['power'], top); damage = within(damage + (mind + luck) // 2, top); damage = within(damage + draw(0, luck + 1) // 2, top)
    rate = 148 + spell['hit'] - target['magic evasion']; how = target['elements'].get(spell['element'], 0)
    if how == WEAK: rate += spell['weak hit']
    elif how == HALF: rate = min(rate, spell['resisted hit'])
    if rate > draw(0, 201): damage = within(damage + mind // 5, top)
    if how == WEAK: damage = within(damage * 3 // 2, top)
    elif how == HALF: damage //= 2
    if target.get('party'):                                           # a member of the party is spared a share by magic evasion
        evasion = target['magic evasion']; damage -= damage // (8 if evasion < 100 else 4 if evasion < 200 else 2)
    return within(max(1, damage), top)


def ff1_recovery(K, user, target, spell, draw):
    """FINAL FANTASY: how much a spell of healing gives back (Last.Battle.CalcExecuteFF1::RecoveryExection).

    user: intelligence. target: luck. spell: base (the routine's baseValue), rank. Returns the amount."""
    return (spell['base'] + user['intelligence']) * spell['rank'] + draw(0, target['luck'] + 1) // 2 - 1


def ff1_condition(K, target, spell, condition, draw):
    """FINAL FANTASY: whether a spell lays a condition on its target (Last.Battle.CalcExecuteFF1::AddConditionExection).

    target: magic evasion, elements {element: how}, withstands {condition: how}. spell: hit (adding_hit_rate), element.
    condition: id, decided by (its resistance_decision: 1 by the element of the spell, 2 by the target's list of conditions). Returns the kind of hit."""
    rate = 148
    if condition['decided by'] == BY_ELEMENT:
        how = target['elements'].get(spell['element'], 0)
        if how == WEAK: rate += 40
        elif how == HALF: rate -= 148
    elif condition['decided by'] == BY_CONDITION and target['withstands'].get(condition['id']) in RESISTS: rate -= 148
    return HIT if rate + spell['hit'] - target['magic evasion'] >= draw(0, 201) else MISS


WORDS = {'BM_STUN': PARALYSIS, 'BM_KILL': DOWN, 'BM_BLIND': BLIND}       # the three spells with a rule of their own, told by process_prog


def ff1_word(K, target, spell, conditions, draw):
    """FINAL FANTASY: the spells told by a word: three that ask only how much life is left, and one more (Last.Battle.CalcExecuteFF1::UniqueExection).

    target: hp, has (it already bears the condition), elements {element: how}, withstands {condition: how}, magic evasion.
    spell: word (process_prog), element, hit.
    conditions: {kind: (id, piles up, decided by)} of the game's table. Returns (kind of hit, kinds of condition added)."""
    if spell['word'] == 'WM_DISPEL': return ff1_condition(K, target, spell, {'id': 0, 'decided by': 0}, draw), []   # a fourth word: the chance of a condition, with no condition
    kind = WORDS.get(spell['word'])
    if kind is None: return HIT, []
    number, piles, decided = conditions[kind]
    if target['has'] and not piles: return MISS, []
    how = target['elements'].get(spell['element'], 0)
    if (decided == BY_ELEMENT and how == HALF) or (decided == BY_CONDITION and target['withstands'].get(number) in RESISTS): return MISS, []
    return (HIT, [kind]) if target['hp'] <= 300 else (MISS, [])


def ff2_attack(K, user, target, blow, draw):
    """FINAL FANTASY II: one attack with a weapon (Serial.FF2.Calc.CalcExecuteFF2::PhysicalExecution).

    blow: accuracy (in a hundred), count (tries), attack (what GetAttackPoint gives for the hand of a member of the party; a monster's own attack),
          races, elements, weapon attack and reach (of the weapon handed over, if one is), main (it is the weapon of the leading hand), staff (the staff that heals).
    user: speed, intelligence, boost (to attack, for the time being), conditions, races (it is strong against), elements (of its blows), row, party. target: evasion (in a hundred),
    evasions (tries), defense, conditions, races, elements {element: how}, row, party (true for a member of the party).
    Returns (damage, kind of hit, blows that landed)."""
    accuracy, evasion, defense = min(blow['accuracy'], 255), target['evasion'], target['defense']; attack = min(K['MAX_ATTACK'], blow['attack'] + blow.get('weapon attack', 0) + user['boost']) if user['party'] else blow['attack']; mine, theirs = user['conditions'], target['conditions']
    if target.get('immune'): return 0, MISS, 0
    main = user['party'] and blow.get('main')                          # only the weapon of the leading hand brings its element and the kinds it is strong against
    races, elements = user['races'] + (blow.get('races', []) if main else []), user['elements'] + (blow.get('elements', []) if main else [])
    if BLIND in mine: accuracy //= 2
    if BLIND in theirs: evasion //= 2
    if any(r in target['races'] for r in races) or any(e in elements for e, how in target['elements'].items() if how == WEAK): attack += 20
    if CURSE in mine: attack //= 2
    if CURSE in theirs: defense //= 2
    if DEFEND in theirs: defense *= 2
    tries = 0 if SMALL & set(mine) else max(1, blow['count'] + user['speed'] - 20)
    hits = sum(accuracy > draw(0, 101) for _ in range(tries))
    dodged = sum(evasion > draw(0, 101) for _ in range(0 if SMALL & set(theirs) else target['evasions']))
    landed = max(0, hits - dodged)
    if landed and (SLEEP in theirs or PARALYSIS in theirs or target['party'] == (user['intelligence'] != 0)): landed = max(landed, blow['count'])
    reached = landed > 0
    if reached and blow.get('staff') and target['party']: landed = blow['count']   # the staff that heals: once it reaches a friend, every blow of the count does
    total = 0; critical = False
    for _ in range(landed):
        damage = max(0, attack + draw(0, attack + 1) - defense)
        if not (blow.get('reach') and 'elements' in blow) and not (user['party'] == target['party'] and user['row'] == target['row'] == REAR):   # two of one side, both in the rear, stand beside each other
            for row in (user['row'], target['row']):
                if row == REAR: damage //= K['BATTLE_REAR_GUARD_CORRECTION']
        if 5 > draw(0, 101): damage += attack; critical = True       # the rows do not weaken what a critical blow adds
        total += damage
    if blow.get('staff'): return 0, (ZERO if reached else MISS), landed   # ... and it does no harm; what it gives back is worked out elsewhere
    return total, (MISS if not landed else ZERO if not total else CRITICAL if critical else HIT), landed


def ff2_adds(K, target, blow, groups, draw):
    """FINAL FANTASY II: the conditions that a blow adds (Serial.FF2.Calc.CalcExecuteFF2::AdditionalAttack).

    blow: group (the group of conditions of the weapon handed over, or a monster's own), hits (the blows that landed), conditions (of the attacker).
    target: magic evasions (tries), magic evasion (in a hundred), withstands {condition: how}. groups: [(group, condition)] of the game's table.
    Returns the conditions added."""
    if not blow['group']: return []
    dodged = sum(target['magic evasion'] > draw(0, 101) for _ in range(target['magic evasions']))
    if blow['hits'] - dodged <= 0: return []
    return [c for g, c in groups if g == blow['group'] and target['withstands'].get(c) not in RESISTS]


def ff2_hand(K, hands, lead, strength, fist, leading):
    """FINAL FANTASY II: the attack that a hand brings, before the weapon's own (Serial.FF2.Calc.CalcExecuteFF2::GetAttackPoint).

    hands: {1: kind, 2: kind} with the kinds 'weapon', 'empty' (the weapon that stands for no weapon), 'shield', 'none' (the armour that
    stands for no armour). lead: the slot of the leading arm. strength, fist (the level of the skill with bare hands).
    leading: the routine's isDomination, true for the blow of the leading hand. Returns the attack."""
    kinds = set(hands.values()); bare = strength // 2 + 8 * fist
    if 'weapon' in kinds:
        other = hands[2] if hands[1] == 'weapon' else hands[1]
        if other in ('weapon', 'shield'): return strength // 4 if leading else strength // 8      # both hands full
        return strength // 2 if hands[lead] == 'weapon' else strength // 4                          # one weapon: is it in the leading hand?
    if 'shield' in kinds or kinds == {'none'}: return bare // 2
    return bare


def ff2_magic(K, user, target, spell, draw):
    """FINAL FANTASY II: the damage of a spell (Serial.FF2.Calc.CalcExecuteFF2::MagicExecution).

    user: spirit, intelligence, hindered (ConfirmedAbilityDisturbedRate), conditions. target: magic evasions (tries), magic evasion (in a hundred),
    elements {element: how}, conditions, party, flags (the flags of a monster, table monster_flag_group).
    spell: id (of the table ability), base, accuracy, count, kind (the routine's typeId), element, all (it is cast on all), fix, mp.
    Returns (damage, kind of hit, the third number of the routine's answer)."""
    flags = target.get('flags', ()); told = spell.get('id')
    if FLIES in flags and told in QUAKE: return 0, MISS, 0             # an earthquake does not reach what flies
    if target.get('immune'): return 0, MISS, 0
    mind = user['spirit'] if spell['kind'] == WHITE else user['intelligence'] if spell['kind'] == BLACK else 0
    chance = spell['accuracy'] + max(0, mind - user['hindered']); base = spell['base'] + mind // 2
    if user.get('monster'): chance, base = min(spell['accuracy'], 255), spell['base']      # a monster casts with the spell's own numbers
    if spell['all']: chance //= 2; base //= 4                          # cast on all: half as sure, a quarter as strong
    mine, theirs = user.get('conditions', []), target.get('conditions', [])
    if BLIND in mine: chance //= 2
    if CURSE in mine: base //= 2
    how = target['elements'].get(spell['element'], 0); small = bool(SMALL & set(mine))
    hits = 0 if small else sum(chance > draw(0, 101) for _ in range(spell['count']))          # one made small or a toad has no tries, and nothing is dodged
    evasion = target['magic evasion'] // 2 if BLIND in theirs else target['magic evasion']
    dodged = 0 if how == ABSORBS or small else sum(evasion > draw(0, 101) for _ in range(target['magic evasions'] // 2 if CURSE in theirs and not target['party'] else target['magic evasions']))   # what it absorbs it does not try to dodge
    if how == WEAK: hits, dodged = spell['count'], 0                   # against a weak point every try counts and no dodge does, though all are drawn
    total = 0
    for _ in range((0 if how == HALF else max(0, hits - dodged)) + spell['count']):   # against an element that is halved no try counts
        damage = base + draw(0, base + 1)
        if 5 > draw(0, 101): damage += base                          # the base once more; the answer does not call it critical
        total += damage
    for flag, spells in ((OF_THE_GROUND, QUAKE), (FLIES, CYCLONE), (OF_THE_WATER, TSUNAMI)):
        if flag in flags and told in spells and how != ABSORBS: total *= 2   # three spells of things strike one kind of monster twice as hard, unless it absorbs their element
    if how == WEAK: total *= 2
    elif how == HALF: total //= 2
    elif how == ABSORBS: total = -total
    return total, (ZERO if not total else MP_HIT if spell['mp'] else HIT), 0


def ff2_recovery(K, user, target, spell, draw):
    """FINAL FANTASY II: how much healing gives back (Serial.FF2.Calc.CalcExecuteFF2::RecoveryExection).

    user: spirit, intelligence, hindered, conditions. target: conditions, party. spell: base, rank, accuracy, count, kind, element, all, fix.
    Returns (amount, kind of hit, the third number of the routine's answer)."""
    if target.get('immune'): return 0, MISS, 0
    mind = user['spirit'] if spell['kind'] == WHITE else user['intelligence']                     # unlike the damage of a spell: any other kind takes intelligence
    chance = spell['accuracy'] + max(0, mind - user['hindered']); base = spell['base'] + mind // 2
    if user.get('monster'): chance, base = min(spell['accuracy'], 255), spell['base']      # a monster casts with the spell's own numbers
    if spell['all']: chance //= 2; base //= 4
    mine = user.get('conditions', [])
    if BLIND in mine: chance //= 2
    if CURSE in mine: base //= 2
    hits = 0 if SMALL & set(mine) else sum(chance > draw(0, 101) for _ in range(spell['count']))
    total = 0
    for _ in range(hits + spell['count']):
        amount = base + draw(0, base + 1)
        if 5 > draw(0, 101): amount += base
        total += amount
    return total, HIT, 1


def ff2_condition(K, user, target, spell, draw):
    """FINAL FANTASY II: by how much a spell that lays a condition gets through (Serial.FF2.Calc.CalcExecuteFF2::AddConditionExection).

    user, target as for the damage of a spell. spell: accuracy, count, kind, element, all.
    Returns the tries that counted less the dodges that counted."""
    mind = user['spirit'] if spell['kind'] == WHITE else user['intelligence']
    chance = spell['accuracy'] + max(0, mind - user['hindered'])
    if user.get('monster'): chance = min(spell['accuracy'], 255)
    if spell['all']: chance //= 2
    mine, theirs = user.get('conditions', []), target.get('conditions', [])
    if BLIND in mine: chance //= 2
    how = target['elements'].get(spell['element'], 0); small = bool(SMALL & set(mine))
    hits = 0 if small else sum(chance > draw(0, 101) for _ in range(spell['count']))
    evasion = target['magic evasion'] // 2 if BLIND in theirs else target['magic evasion']
    dodged = 0 if small else sum(evasion > draw(0, 101) for _ in range(target['magic evasions']))
    if how in (HALF, ABSORBS): hits = 0                                # an element that the target halves or absorbs: never
    if how == WEAK: hits, dodged = spell['count'], 0                   # a weak point: every try counts, no dodge does
    return HIT if hits > dodged else MISS


def ff2_word(K, user, target, spell, draw):
    """FINAL FANTASY II: the spells and weapons told by a word (Serial.FF2.Calc.CalcExecuteFF2::UniqueExection).

    user, target as for the damage of a spell; user also: skills {kind: level} (Last.Defaine.SkillLevelTarget), spells [(kind, level)], monster.
    spell: word (process_prog) and, by the word: accuracy, count, kind, element, all; value (value1); minwu; cures (the conditions of the
    game's group 28) and down (the condition of the kind "down"); landed and dealt (the blows that the attack before it landed, and what they took).
    Returns (amount, kind of hit, the third number of the routine's answer)."""
    word = spell['word']
    if word == 'WM_ESUNA16':                                           # hits if the target bears anything that it could take away
        return 0, (HIT if set(target.get('conditions', [])) & (set(spell['cures']) | {spell['down']}) else MISS), 0
    if word in ('WM_DISPEL', 'WM_CHANGE'): return 0, ff2_condition(K, user, target, spell, draw), 0
    if word == 'WM_ULTIMA':
        if spell['minwu']: base = (100 + user['spirit']) * 3 * spell['value']
        else:
            levels = [] if user.get('monster') else [v for k, v in sorted(user['skills'].items()) if k not in (8, 9)] + [v for k, v in user['spells'] if k in (WHITE, BLACK)]
            mean = sum(levels) // len(levels) if levels else 0          # weapons, shield, bare hands and both arms, and every white and black spell: the mean level
            base = 100 + int(max((mean * 1.5) ** 2, 1.0)) * spell['value']
        if spell['all']: base //= 4
        if CURSE in user.get('conditions', []): base //= 2
        amount = max(0, base + draw(0, base + 1))
        if 5 > draw(0, 101): amount += base
        return max(0, amount), HIT, 0
    if word == 'RIPPER_KNIFE': amount = spell['value'] * spell['landed']; return amount, (HIT if amount > 0 else MISS), 0
    if word == 'HEALING_STAFF':
        if not spell['landed']: return 0, MISS, 0
        return spell['dealt'] + sum(draw(30, 61) for _ in range(spell['landed'])), HEALS, 0
    return 0, MISS, 0


# -- the test against the program

class Chance:
    """Chance for both sides: the same numbers in the same order, and a note of what was asked and given."""
    def __init__(self, seed): self.r = random.Random(seed); self.asked = []; self.given = []
    def __call__(self, a, b): v = a + self.r.randrange(b - a) if b > a else a; self.asked.append((a, b)); self.given.append(v); return v


class Again:
    """Chance as it fell once: the numbers of a kept case, handed out in their order."""
    def __init__(self, given): self.left = list(given)
    def __call__(self, a, b):
        if not self.left: raise ValueError('the rule asks for more chance than the program did')
        return self.left.pop(0)


class Read(dict):
    """The game's own numbers, with a note of which were looked at."""
    def __init__(self, *a): super().__init__(*a); self.seen = set()
    def __getitem__(self, k): self.seen.add(k); return super().__getitem__(k)


def limits(K, tops):
    """The game's own numbers with those that a case sets otherwise."""
    if not isinstance(K, Read): return dict(K, **tops)
    out = Read({**K, **tops}); out.seen = K.seen; return out


def world(folder, own):
    """A world for the routines of one game: its own numbers, its lists, chance from us, and the makers' notes kept as they are written."""
    import pr_game, pr_oracle
    w = pr_oracle.World(folder, own=own); w.words(); w.lists(); w.own = w.K = {r['key_name']: r['value1'] for r in pr_game.Game(folder).table('game_constant_int').rows}
    note = w.patterns[0][1]
    for n in w.P.where:
        if re.search(r'::(Log|PrintBattleLog)$', n): w.rule(n, note)
    w.rule('Last.Systems.GameConstantIntUtility::GetValue1ByKey', lambda w, n: w.K[w.said(w.arg(0))])
    w.rule('Last.Battle.BattlePlugManager::Instance', lambda w, n: w.plug)
    w.rule('UnityEngine.Random::Range', lambda w, n: w.chance(w.arg(0) & 0xFFFFFFFF, w.arg(1) & 0xFFFFFFFF))
    return w


def signed(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v


def ff1_attack_case(seed):
    r = random.Random(seed); some = lambda pool, most: r.sample(pool, r.randint(0, most)) if r.random() < .5 else []
    user = dict(attack=r.choice([0, 1, 3, 20, 60, 120, 250, 255, 300]) if r.random() < .3 else r.randint(0, 260), critical=r.randint(0, 210) if r.random() < .5 else r.randint(0, 30), accuracy=r.randint(0, 255) if r.random() < .7 else 0, multiplier=r.randint(0, 4), speed=r.randint(1, 3) if r.random() < .9 else 0,
                conditions=some([BLIND, SLEEP, DEFEND, 10, 12], 2), races=some([1, 2, 3, 4, 5, 6, 7, 8], 3), elements=some([1, 2, 3, 4, 5, 6, 7, 8], 3))
    target = dict(evasion=r.randint(0, 255) if r.random() < .8 else r.randint(0, 400), defense=r.randint(0, 80) if r.random() < .7 else r.randint(0, 300), conditions=some([DEFEND, SLEEP, PARALYSIS, BLIND, 10, 17], 3), races=some([1, 2, 3, 4, 5, 6, 7, 8], 3),
                  elements={e: r.randint(0, 4) for e in some([1, 2, 3, 4, 5, 6, 7, 8], 4)})
    if r.random() < .4: user['adds'] = r.choice([4, 7, 8, 9, 10, 11]); target['withstands'] = {c: r.randint(0, 4) for c in some([4, 7, 8, 9, 10, 11], 4)}; target['magic evasion'] = r.choice([0, 0, r.randint(0, 120), r.randint(0, 255)])
    tops = {k: r.choice(v) for k, v in (('MAX_ACCURACY_RATE', (150, 204, 230)), ('MAX_HIT_VALUE', (300, 1000)), ('MAX_ATTACK', (100, 999)), ('MAX_EVASION_RATE', (40, 100))) if r.random() < .5} if r.random() < .25 else {}   # the game's own numbers, set otherwise: the rule must hold for them too
    return user, target, dict(group=r.randint(1, 9), elements=some([1, 2, 3, 4, 5, 6, 7, 8], 3)), tops


def ff1_attack_run(w, case, chance):
    """The routine of the game on one case: (damage, kind of hit, blows that landed)."""
    user, target, weapon, tops = case; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **tops); w.plug = w.new('Last.Battle.BattlePlugManager'); P = w.P
    cond = lambda kinds: [w.new('Last.Data.Master.Condition', 0x40, ConditionType=k, Id=k) for k in kinds]
    w.rule('Last.Systems.GroupMasterUtility::GetActiveAttributeList', lambda w, n: w.list(weapon['elements'] if w.arg(0) == weapon['group'] else [], 4))
    monster = 'adds' in user; w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new('Last.Data.Master.MasterManager')); w.rule('Last.Data.Master.MasterManager::GetData', lambda w, n: w.new('Last.Data.Master.Condition', 0x40, ConditionType=w.arg(1) & 0xFFFF, Id=w.arg(1) & 0xFFFF))
    u = w.new('Last.Data.EnemyCharacterParameter' if monster else 'Last.Data.PlayerCharacterParameter', BaseAdditionalAttack=user.get('adds', 0), ConfirmedAttack=user['attack'], ConfirmedCriticalRate=user['critical'], ConfirmedAccuracyRate=user['accuracy'], ConfirmedDamageDiemeter=user['multiplier'], ConfirmedAttackSpeed=user['speed'],
              ConfirmedConditionList=cond(user['conditions']), ConfirmedActiveRaceList=w.list(user['races'], 4), ConfirmedActiveAttributeList=w.list(user['elements'], 4))
    t = w.new('Last.Data.PlayerCharacterParameter' if monster else 'Last.Data.EnemyCharacterParameter', ConfirmedResistanceCondtionList=dict(target.get('withstands', {})), ConfirmedAbilityEvasionRate=target.get('magic evasion', 0), ConfirmedEvasionRate=target['evasion'], ConfirmedDefense=target['defense'], ConfirmedConditionList=cond(target['conditions']), ConfirmedRaceList=w.list(target['races'], 4), ConfirmedResistanceAttributeList=dict(target['elements']))
    me = w.new('Last.Battle.CalcExecuteFF1'); out = w.room(0x40); i = P.find('Last.Battle.CalcExecuteFF1::PhysicalExecution')[0]
    w.call(P.address(i), out, me, u, t, w.new('Last.Data.Master.Ability'), w.new('Last.Data.Master.Weapon', WeakAttribute=weapon['group']), 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8)), [x.facts['Id'] for x in w.items(w.u64(out + 0x10))]


def ff1_magic_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = dict(intelligence=pick(0, 1, 9, 10, 49, 50, 65, 66, 99, 255, r.randint(0, 120), r.randint(0, 120)), luck=pick(0, 1, r.randint(0, 99), r.randint(0, 99)))
    target = {'magic evasion': pick(0, r.randint(0, 255), r.randint(0, 255)), 'elements': {e: r.randint(0, 5) for e in r.sample(range(1, 9), r.randint(0, 4))}}
    spell = {'power': pick(0, 1, r.randint(0, 60), r.randint(0, 400)), 'hit': pick(0, r.randint(0, 107), r.randint(-40, 120)), 'weak hit': pick(0, 40, r.randint(0, 80)), 'resisted hit': pick(0, 0, r.randint(0, 200)), 'element': r.randint(0, 8)}
    if r.random() < .4: target['party'] = True
    return user, target, spell, ({'MAX_HIT_VALUE': pick(0, 5, 50, 200, 1000)} if r.random() < .25 else {})


def ff1_magic_run(w, case, chance):
    user, target, spell, tops = case; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **tops); w.plug = w.new('Last.Battle.BattlePlugManager'); P = w.P
    u = w.new('Last.Data.PlayerCharacterParameter', ConfirmedIntelligence=user['intelligence'], ConfirmedLuck=user['luck'])
    t = w.new('Last.Data.PlayerCharacterParameter' if target.get('party') else 'Last.Data.EnemyCharacterParameter', ConfirmedAbilityEvasionRate=target['magic evasion'], ConfirmedResistanceAttributeList=dict(target['elements']))
    a = w.new('Last.Data.Master.Ability', StandardValue=spell['power'], AddingHitRate=spell['hit'], WeakHitRate=spell['weak hit'], ValidHitRate=spell['resisted hit'], AttributeId=spell['element'])
    return signed(w.call(P.address(P.find('Last.Battle.CalcExecuteFF1::MagicExecution')[0]), w.new('Last.Battle.CalcExecuteFF1'), u, t, a, 0))


def ff1_recovery_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    return {'intelligence': pick(0, 1, 99, r.randint(0, 120))}, {'luck': pick(0, 1, 2, r.randint(0, 99))}, {'base': pick(0, 1, r.randint(0, 300)), 'rank': pick(0, 1, 2, 3, r.randint(0, 8))}, ({'MAX_HIT_VALUE': pick(0, 50, 200)} if r.random() < .25 else {})


def ff1_recovery_run(w, case, chance):
    user, target, spell, tops = case; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **tops); w.plug = w.new('Last.Battle.BattlePlugManager'); P = w.P
    u = w.new('Last.Data.PlayerCharacterParameter', ConfirmedIntelligence=user['intelligence']); t = w.new('Last.Data.PlayerCharacterParameter', ConfirmedLuck=target['luck'])
    return signed(w.call(P.address(P.find('Last.Battle.CalcExecuteFF1::RecoveryExection')[0]), w.new('Last.Battle.CalcExecuteFF1'), u, t, spell['base'], spell['rank'], 0))


def ff1_condition_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    target = {'magic evasion': pick(0, r.randint(0, 255), r.randint(0, 255)), 'elements': {e: r.randint(0, 5) for e in r.sample(range(0, 9), r.randint(0, 5))}, 'withstands': {c: r.randint(0, 2) for c in r.sample([4, 7, 8, 9, 10, 11], r.randint(0, 4))}}
    return target, {'hit': pick(0, r.randint(0, 107), r.randint(-40, 120)), 'element': r.randint(0, 8), 'weak hit': pick(0, 40, 77), 'resisted hit': pick(0, 33)}, {'id': pick(4, 7, 8, 9, 10, 11), 'decided by': pick(0, 1, 1, 2, 2, 3)}, {}


def ff1_condition_run(w, case, chance):
    target, spell, condition, tops = case; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **tops); w.plug = w.new('Last.Battle.BattlePlugManager'); P = w.P
    w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new('Last.Data.Master.MasterManager')); w.rule('Last.Data.Master.MasterManager::GetData', lambda w, n: w.new('Last.Data.Master.Condition', 0x40, ConditionType=w.arg(1) & 0xFFFF, Id=w.arg(1) & 0xFFFF, ResistanceDecision=condition['decided by']))
    t = w.new('Last.Data.EnemyCharacterParameter', ConfirmedAbilityEvasionRate=target['magic evasion'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedResistanceCondtionList=dict(target['withstands']))
    a = w.new('Last.Data.Master.Ability', AddingHitRate=spell['hit'], AttributeId=spell['element'], WeakHitRate=spell['weak hit'], ValidHitRate=spell['resisted hit'])
    return signed(w.call(P.address(P.find('Last.Battle.CalcExecuteFF1::AddConditionExection')[0]), w.new('Last.Battle.CalcExecuteFF1'), w.new('Last.Data.PlayerCharacterParameter'), t, a, condition['id'], 0))


def ff1_word_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    conditions = {k: (100 + k, r.random() < .4, pick(0, 1, 2, 2, 3)) for k in (DOWN, SLEEP, PARALYSIS, BLIND)}
    target = {'hp': pick(0, 1, 299, 300, 301, r.randint(0, 999)), 'has': r.random() < .3, 'elements': {e: r.randint(0, 5) for e in r.sample(range(0, 9), r.randint(0, 6))}, 'withstands': {100 + c: r.randint(0, 2) for c in r.sample([DOWN, SLEEP, PARALYSIS, BLIND], r.randint(0, 3))}, 'magic evasion': pick(0, r.randint(0, 255))}
    return target, {'word': pick('BM_STUN', 'BM_KILL', 'BM_BLIND', 'BM_STUN', 'BM_KILL', 'BM_BLIND', 'WM_DISPEL', 'WM_DISPEL', 'BM_OTHER', ''), 'element': r.randint(0, 8), 'hit': pick(0, r.randint(-40, 120))}, conditions, {}


def ff1_word_run(w, case, chance):
    target, spell, conditions, tops = case; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **tops); w.plug = w.new('Last.Battle.BattlePlugManager'); P = w.P
    rows = {n: w.new('Last.Data.Master.Condition', 0x40, ConditionType=k, Id=n, IsOverlaped=piles, ResistanceDecision=decided) for k, (n, piles, decided) in conditions.items()}
    w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new('Last.Data.Master.MasterManager')); w.rule('Last.Data.Master.MasterManager::GetList', lambda w, n: dict(rows)); w.rule('Last.Data.Master.MasterManager::GetData', lambda w, n: rows.get(w.arg(1) & 0xFFFFFFFF))
    w.rule('Last.Battle.BattleUtility::IsUnitHaveRecoveryCondition', lambda w, n: target['has']); w.rule('UnityEngine.Debug::LogError', 0)
    t = w.new('Last.Data.EnemyCharacterParameter', currentHP=target['hp'], ConfirmedAbilityEvasionRate=target['magic evasion'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedResistanceCondtionList=dict(target['withstands']))
    a = w.new('Last.Data.Master.Ability', ProcessProg=spell['word'], AttributeId=spell['element'], AddingHitRate=spell['hit'], Id=55); out = w.room(0x40)
    w.call(P.address(P.find('Last.Battle.CalcExecuteFF1::UniqueExection')[0]), out, w.new('Last.Battle.CalcExecuteFF1'), w.new('Last.Data.PlayerCharacterParameter'), t, a, 0)
    return signed(w.i32(out + 4)), [x.facts['ConditionType'] for x in w.items(w.u64(out + 0x10))]


FF2 = 'Serial.FF2.Calc.CalcExecuteFF2'


def ff2_start(w, case, chance):
    """A fresh world for FF2's class: its constructor runs first (a list in a field); the attack of the hand is answered, not worked out."""
    P = w.P; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **case[-1]); w.plug = w.new('Last.Battle.BattlePlugManager')
    w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new('Last.Data.Master.MasterManager')); w.disown(FF2 + '::GetAttackPoint')
    start = P.address(P.find(FF2 + '::.ctor')[0]); w.let(start); me = w.new(FF2); w.call(start, me, 0); return me


def ff2_attack_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = {'speed': pick(0, 0, 1, 16, 20, 24, r.randint(-5, 30)), 'intelligence': pick(0, 1, r.randint(0, 99)), 'party': r.random() < .5}
    target = {'evasion': pick(0, 50, 99, 100, r.randint(0, 110)), 'evasions': pick(0, 1, 2, r.randint(0, 8)), 'defense': pick(0, r.randint(0, 60), r.randint(0, 255)), 'party': r.random() < .5}
    some = lambda pool, most: r.sample(pool, r.randint(0, most)) if r.random() < .4 else []
    user.update(conditions=some([BLIND, CURSE, 401, 402, DEFEND, SLEEP, 10], 2), races=some(list(range(1, 9)), 3), elements=some(list(range(1, 9)), 3), row=pick(0, 1, 1, 2))
    target.update(conditions=some([BLIND, CURSE, 401, 402, DEFEND, SLEEP, PARALYSIS, 10], 3), races=some(list(range(1, 9)), 3), elements={e: r.randint(0, 4) for e in some(list(range(1, 9)), 4)}, row=pick(0, 1, 1, 2))
    blow = {'accuracy': pick(0, 50, 99, 100, r.randint(0, 110), r.randint(200, 300)), 'count': pick(0, 1, 2, r.randint(0, 16)), 'attack': pick(0, 1, r.randint(0, 99), r.randint(0, 255))}
    if r.random() < .3: blow.update({'elements': [r.randint(1, 8)], 'races': some(list(range(1, 9)), 3), 'weapon attack': pick(0, r.randint(0, 80))})
    user['boost'] = pick(0, 0, r.randint(0, 40), r.randint(0, 120)); blow['reach'] = r.random() < .25; blow['main'] = r.random() < .6
    if r.random() < .08: target['immune'] = True
    if r.random() < .1: blow['staff'] = True
    return user, target, blow, dict(({'BATTLE_REAR_GUARD_CORRECTION': 3} if r.random() < .5 else {}), **({'MAX_ATTACK': 100} if r.random() < .15 else {}))


def ff2_attack_run(w, case, chance):
    user, target, blow, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'
    w.disown(FF2 + '::AdditionalAttack'); w.rule(FF2 + '::AdditionalAttack', lambda w, n: w.list([], 4))   # what a blow adds has a routine, and will have a rule, of its own
    w.rule(FF2 + '::GetAttackPoint', blow['attack']); w.rule('Last.Battle.BattleUtility::HavePhysicalInvalidationCondition', bool(target.get('immune'))); w.rule('Last.Systems.GroupMasterUtility::GetRaceList', lambda w, n: w.list(blow.get('races', []) if w.arg(0) == 77 else [], 4)); w.rule('Serial.ProviderManager::get_Instance', lambda w, n: w.new('Serial.ProviderManager'))
    cond = lambda kinds: [w.new(D + 'Master.Condition', 0x40, ConditionType=k, Id=k) for k in kinds]
    lists = lambda who: dict(ConfirmedConditionList=cond(who['conditions']), TemporaryActiveAttributeList=list(who['elements']) if who is user else [], BaseActiveAttributeList=[], TemporaryActiveRaceList=list(who['races']) if who is user else [], BaseActiveRaceList=[])
    u = w.new(D + ('PlayerCharacterParameter' if user['party'] else 'EnemyCharacterParameter'), ConfirmedAttackSpeed=user['speed'], ConfirmedIntelligence=user['intelligence'], ConfirmedAttack=blow['attack'], TemporaryAttack=user['boost'], **lists(user))
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedEvasionRate=target['evasion'], ConfirmedEvasionCount=target['evasions'], ConfirmedDefense=target['defense'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedRaceList=list(target['races']), **lists(target))
    item = w.new('Last.Data.User.OwnedItemData', Weapon=w.new(D + 'Master.Weapon', BackFlag=blow['reach'])); owned = w.new('Last.Data.User.OwnedCharacterData', EquipmentData={1: item}, GetDominantArm=1) if user['party'] else 0; out = w.room(0x40)   # a monster owns nothing: its attack is its own
    weapon = w.new(D + 'Master.Weapon', AttributeId=blow['elements'][0], EffectiveSpecies=77, Attack=blow['weapon attack'], BackFlag=blow['reach']) if 'elements' in blow else 0
    if weapon and blow['main'] and owned: w.set(item, 'Weapon', weapon)
    w.call(P.address(P.find(FF2 + '::PhysicalExecution')[0]), out, me, u, t, owned, 0, user['row'], target['row'], blow['accuracy'], blow['count'], bool(blow.get('staff')), weapon, 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def ff2_adds_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    groups = [(pick(7, 7, 9), c) for c in r.sample(range(101, 112), r.randint(0, 6))]
    target = {'magic evasions': pick(0, 1, 2, r.randint(0, 8)), 'magic evasion': pick(0, 50, 100, r.randint(0, 110)), 'withstands': {c: r.randint(0, 2) for c in r.sample(range(101, 112), r.randint(0, 5))}, 'party': r.random() < .5}
    return target, {'group': pick(0, 7, 7, 9, 5), 'hits': pick(0, 1, 2, r.randint(0, 8)), 'monster': r.random() < .5, 'damage': pick(0, 1, r.randint(0, 500)), 'conditions': r.sample([401, 402, 9, 10, 406], r.randint(0, 2)) if r.random() < .4 else []}, groups, {}


def ff2_adds_run(w, case, chance):
    target, blow, groups, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; w.let(P.address(P.find(FF2 + '::AdditionalAttack')[0]))
    rows = {k: w.new(M + 'ConditionGroup', 0x40, Id=k, GroupId=g, ConditionId=c) for k, (g, c) in enumerate(groups, 1)}
    w.rule(M + 'MasterManager::GetList', lambda w, n: dict(rows) if rows else w.wide([])); w.rule(M + 'MasterManager::GetData', lambda w, n: w.new(M + 'Condition', 0x40, Id=signed(w.arg(1)), ConditionType=signed(w.arg(1))))
    mine = [w.new(M + 'Condition', 0x40, ConditionType=k, Id=k) for k in blow['conditions']]
    u = w.new(D + 'EnemyCharacterParameter', BaseAdditionalAttackGroup=blow['group'], ConfirmedConditionList=mine) if blow['monster'] else w.new(D + 'PlayerCharacterParameter', ConfirmedConditionList=mine)
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedMagicDefenseCount=target['magic evasions'], ConfirmedResistanceCondtionList=dict(target['withstands']), ConfirmedConditionList=[], **{'ConfirmedAbilityDefense' if target['party'] else 'ConfirmedAbilityDefenseRate': target['magic evasion']})   # the chance is asked of a member of the party under one name and of a monster under another
    weapon = 0 if blow['monster'] else w.new(M + 'Weapon', AdditionalConditionGroupId=blow['group'])
    return [signed(int(x)) for x in w.items(w.call(P.address(P.find(FF2 + '::AdditionalAttack')[0]), me, u, t, blow['damage'], blow['hits'], weapon, 0))]


def ff2_hand_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); kinds = ('weapon', 'weapon', 'empty', 'shield', 'none')
    return {1: pick(*kinds), 2: pick(*kinds)}, pick(1, 2), pick(0, 1, 7, r.randint(0, 99), r.randint(0, 255)), pick(0, 1, r.randint(0, 16)), r.random() < .5, {'skills': {k: r.randint(0, 16) for k in range(12)}, 'kinds': [pick(1, 5, 6, 8, 10, 12), pick(1, 5, 6, 8, 10, 12)], 'two': r.random() < .3}, {}


def ff2_hand_run(w, case, chance):
    hands, lead, strength, fist, leading, more, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; O = D + 'User.'; w.let(P.address(P.find(FF2 + '::GetAttackPoint')[0]))
    w.rule('Last.Systems.ExpUtility::GetExpLevel', lambda w, n: signed(w.arg(1)))                 # the level of a skill is handed over as it is: how it comes from practice is another table
    def item(slot):                                                                                # ListTypeId is the weapon's or the armour's own type (1 a real one, 2 the one that stands for none); TypeId the kind of content (2 weapon, 3 armour)
        kind = hands[slot]; real = kind in ('weapon', 'shield')
        if kind in ('weapon', 'empty'): return w.new(O + 'OwnedItemData', ListTypeId=1 if real else 2, TypeId=2, Weapon=w.new(M + 'Weapon', CategoryType=more['kinds'][slot - 1] if real else 43, TwoHandedFlag=more['two'] and real))
        return w.new(O + 'OwnedItemData', ListTypeId=1 if real else 2, TypeId=3, Armor=w.new(M + 'Armor'))
    owned = w.new(O + 'OwnedCharacterData', EquipmentData={1: item(1), 2: item(2)}, SkillLevelTargets={**more['skills'], 7: fist}, parameter=w.new(D + 'PlayerCharacterParameter', ConfirmedPower=strength), GetDominantArm=lead)
    return signed(w.call(P.address(P.find(FF2 + '::GetAttackPoint')[0]), me, owned, leading, 0))


def ff2_magic_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = {'spirit': pick(0, 1, r.randint(0, 99)), 'intelligence': pick(0, 1, r.randint(0, 99)), 'hindered': pick(0, 0, r.randint(0, 60))}
    target = {'magic evasions': pick(0, 1, 2, r.randint(0, 8)), 'magic evasion': pick(0, 50, r.randint(0, 110)), 'party': r.random() < .5, 'elements': {e: r.randint(0, 5) for e in r.sample(range(1, 9), r.randint(0, 6))}}
    if r.random() < .06: target['immune'] = True
    if r.random() < .3: user['monster'] = True
    if not target['party'] and r.random() < .5: target['flags'] = sorted(r.sample([2, 6, 7, 8, 9], r.randint(0, 3)))
    if r.random() < .4: user['conditions'] = r.sample([BLIND, CURSE, 401, 402, 6, 12], r.randint(0, 2)); target['conditions'] = r.sample([BLIND, CURSE, 401, 402, DEFEND, SLEEP], r.randint(0, 2))
    return user, target, {'base': pick(0, 1, 10, r.randint(0, 200)), 'accuracy': pick(0, 50, 100, r.randint(0, 120)), 'count': pick(0, 1, 2, r.randint(0, 16)), 'kind': pick(0, 1, 2, 3), 'element': pick(0, 0, r.randint(1, 8)), 'all': r.random() < .3, 'fix': pick(0, 0, 1, 2), 'mp': r.random() < .2, 'id': pick(55, 55, 703, 721, 722, 781, 782)}, {}


def ff2_magic_run(w, case, chance):
    user, target, spell, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; B = 'Last.Battle.'; w.let(P.address(P.find(FF2 + '::MagicExecution')[0]))
    sprite = w.new(B + 'BattleSpriteEntity'); w.rule(B + 'BattleUtility::GetUnitData', lambda w, n: w.new(B + 'BattleUnitData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', BattleSpriteEntity=sprite)))
    def lists(w, n):                                                   # the flags of all monsters: this one's group and another's
        if P.instance(w.tags[w.arg(1)][1])[2][-1] != M + 'MonsterFlagGroup' or 'flags' not in target: return w.wide([])
        return w.pointer({k + 1: w.new(M + 'MonsterFlagGroup', GroupId=g, MonsterFlagId=f) for k, (g, f) in enumerate([(3, f) for f in target['flags']] + [(4, 6), (4, 7), (4, 8)])})
    w.rule(M + 'MasterManager::GetList', lists); w.rule(B + 'BattleUtility::HaveMagicalInvalidationCondition', bool(target.get('immune')))
    cond = lambda who: [w.new(M + 'Condition', 0x40, ConditionType=k, Id=k) for k in who.get('conditions', [])]
    u = w.new(D + ('EnemyCharacterParameter' if user.get('monster') else 'PlayerCharacterParameter'), ConfirmedSpirit=user['spirit'], ConfirmedIntelligence=user['intelligence'], ConfirmedAbilityDisturbedRate=user['hindered'], ConfirmedConditionList=cond(user))
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedMagicDefenseCount=target['magic evasions'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedConditionList=cond(target), **{'ConfirmedAbilityDefense' if target['party'] else 'ConfirmedAbilityDefenseRate': target['magic evasion']})
    out = w.room(0x40)
    w.call(P.address(P.find(FF2 + '::MagicExecution')[0]), out, me, w.new(M + 'Ability', Id=spell['id']), u, t, (w.new(M + 'Monster', MonsterFlagGroupId=3) if 'flags' in target else 0), spell['base'], spell['accuracy'], spell['element'], spell['kind'], spell['count'], spell['all'], spell['fix'], spell['mp'], 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def ff2_recovery_case(seed):
    user, target, spell, tops = ff2_magic_case(seed); r = random.Random(seed + 7)
    spell['rank'] = r.choice((0, 1, 2, r.randint(0, 16))); del spell['mp'], spell['id']; target.pop('flags', None)
    return user, target, spell, tops


def ff2_recovery_run(w, case, chance):
    user, target, spell, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; B = 'Last.Battle.'; w.let(P.address(P.find(FF2 + '::RecoveryExection')[0]))
    sprite = w.new(B + 'BattleSpriteEntity'); w.rule(B + 'BattleUtility::GetUnitData', lambda w, n: w.new(B + 'BattleUnitData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', BattleSpriteEntity=sprite)))
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.wide([])); w.rule(B + 'BattleUtility::HaveMagicalInvalidationCondition', bool(target.get('immune')))
    cond = lambda who: [w.new(M + 'Condition', 0x40, ConditionType=k, Id=k) for k in who.get('conditions', [])]
    u = w.new(D + ('EnemyCharacterParameter' if user.get('monster') else 'PlayerCharacterParameter'), ConfirmedSpirit=user['spirit'], ConfirmedIntelligence=user['intelligence'], ConfirmedAbilityDisturbedRate=user['hindered'], ConfirmedConditionList=cond(user))
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedMagicDefenseCount=target['magic evasions'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedConditionList=cond(target), **{'ConfirmedAbilityDefense' if target['party'] else 'ConfirmedAbilityDefenseRate': target['magic evasion']})
    out = w.room(0x40)
    w.call(P.address(P.find(FF2 + '::RecoveryExection')[0]), out, me, u, t, spell['base'], spell['rank'], spell['accuracy'], spell['element'], spell['kind'], spell['count'], spell['all'], spell['fix'], 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def ff2_condition_case(seed):
    user, target, spell, tops = ff2_magic_case(seed); target.pop('flags', None)
    for k in ('mp', 'fix', 'base', 'id'): del spell[k]
    return user, target, spell, tops


def ff2_condition_run(w, case, chance):
    user, target, spell, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; B = 'Last.Battle.'; w.let(P.address(P.find(FF2 + '::AddConditionExection')[0]))
    sprite = w.new(B + 'BattleSpriteEntity'); w.rule(B + 'BattleUtility::GetUnitData', lambda w, n: w.new(B + 'BattleUnitData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', BattleSpriteEntity=sprite)))
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.wide([])); w.rule(B + 'BattleUtility::HaveMagicalInvalidationCondition', bool(target.get('immune')))
    cond = lambda who: [w.new(M + 'Condition', 0x40, ConditionType=k, Id=k) for k in who.get('conditions', [])]
    u = w.new(D + ('EnemyCharacterParameter' if user.get('monster') else 'PlayerCharacterParameter'), ConfirmedSpirit=user['spirit'], ConfirmedIntelligence=user['intelligence'], ConfirmedAbilityDisturbedRate=user['hindered'], ConfirmedConditionList=cond(user))
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedMagicDefenseCount=target['magic evasions'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedConditionList=cond(target), **{'ConfirmedAbilityDefense' if target['party'] else 'ConfirmedAbilityDefenseRate': target['magic evasion']})
    return signed(w.call(P.address(P.find(FF2 + '::AddConditionExection')[0]), me, u, t, spell['accuracy'], spell['element'], spell['kind'], spell['count'], spell['all'], 0) & 0xFFFFFFFF)


def ff2_word_case(seed):
    user, target, spell, tops = ff2_magic_case(seed); r = random.Random(seed + 11); pick = lambda *v: r.choice(v)
    for k in ('mp', 'fix', 'base', 'id'): del spell[k]
    target.pop('flags', None)
    spell.update(word=pick('WM_ESUNA16', 'WM_DISPEL', 'WM_ULTIMA', 'WM_ULTIMA', 'WM_CHANGE', 'RIPPER_KNIFE', 'HEALING_STAFF', 'WM_NOTHING'), value=pick(0, 1, r.randint(0, 40)), minwu=r.random() < .2,
                 cures=r.sample([6, 7, 8, 9, 12, 401, 402, 406], r.randint(0, 3)), down=DOWN, landed=pick(0, 1, 2, r.randint(0, 16)), dealt=pick(0, r.randint(0, 900)))
    user['skills'] = {k: r.randint(1, 16) for k in r.sample(range(12), r.randint(1, 12))}; user['skills'].setdefault(r.randint(0, 7), 1)
    user['spells'] = [(r.randint(1, 4), r.randint(1, 16)) for _ in range(r.randint(0, 6))]
    if r.random() < .5: target['conditions'] = r.sample([DOWN, 6, 7, 8, 9, 12, 401, 402, 406], r.randint(0, 3))
    return user, target, spell, tops


def ff2_word_run(w, case, chance):
    user, target, spell, tops = case; me = ff2_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; B = 'Last.Battle.'; U = D + 'User.'; w.let(P.address(P.find(FF2 + '::UniqueExection')[0]))
    sprite = w.new(B + 'BattleSpriteEntity'); w.rule(B + 'BattleUtility::GetUnitData', lambda w, n: w.new(B + 'BattleUnitData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', BattleSpriteEntity=sprite)))
    table = {k: w.new(M + 'Condition', 0x40, ConditionType=k, Id=k) for k in (1, DOWN, 6, 7, 8, 9, 12, 401, 402, 406)}

    def lists(w, n):
        tag = w.tags.get(w.arg(1)); return w.pointer(dict(table)) if tag and P.instance(tag[1])[2][-1] == M + 'Condition' else w.wide([])
    w.rule(M + 'MasterManager::GetList', lists); w.rule(B + 'BattleUtility::HaveMagicalInvalidationCondition', bool(target.get('immune')))
    w.rule('Last.Systems.GroupMasterUtility::GetConditions', lambda w, n: w.list(list(spell['cures']), 4))
    w.rule('Last.Systems.ExpUtility::GetExpLevel', lambda w, n: w.arg(1) & 0xFFFFFFFF)                 # the test hands levels over as they are
    w.rule('Last.Systems.AbilityUtility::GetForAiType', lambda w, n: 2 if w.things[w.arg(0)].facts['TypeId'] in (WHITE, BLACK) else 1)   # the game's table chanting: white and black magic are 2
    cond = lambda who: [table[k] for k in who.get('conditions', [])]
    u = w.new(D + ('EnemyCharacterParameter' if user.get('monster') else 'PlayerCharacterParameter'), ConfirmedSpirit=user['spirit'], ConfirmedIntelligence=user['intelligence'], ConfirmedAbilityDisturbedRate=user['hindered'], ConfirmedConditionList=cond(user))
    if not user.get('monster'):
        w.set(u, 'parent', w.new(U + 'OwnedCharacterData', SkillLevelTargets=dict(user['skills']),
                                 OwnedAbilityList=[w.new(U + 'OwnedAbility', ability=w.new(M + 'Ability', TypeId=k), saveData=w.new(U + 'OwnedAbilitySaveData', skillLevel=v)) for k, v in user['spells']]))
    bears = cond(target)
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedMagicDefenseCount=target['magic evasions'], ConfirmedResistanceAttributeList=dict(target['elements']), ConfirmedConditionList=bears, CurrentConditionList=bears, **{'ConfirmedAbilityDefense' if target['party'] else 'ConfirmedAbilityDefenseRate': target['magic evasion']})
    w.set(me, 'prevHitCount', spell['landed']); w.set(me, 'prevTotalDamage', spell['dealt'])
    out = w.room(0x40)
    w.call(P.address(P.find(FF2 + '::UniqueExection')[0]), out, me, u, t, w.text(spell['word']), spell['accuracy'], spell['element'], spell['value'], 0, 0, spell['all'], spell['minwu'], spell['kind'], spell['count'], 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


RULES = {2: [('the spells and weapons told by a word', FF2 + '::UniqueExection', (FF2 + '::*', 'Last.Battle.BattleUtility::IsUnitHaveRecoveryCondition', 'Last.Battle.BattleUtility/<>c__DisplayClass89_0::*'), ff2_word, ff2_word_case, ff2_word_run, lambda K, c, d: ff2_word(limits(K, c[3]), *c[:3], d)),
             ('by how much a spell that lays a condition gets through', FF2 + '::AddConditionExection', (FF2 + '::*',), ff2_condition, ff2_condition_case, ff2_condition_run, lambda K, c, d: ff2_condition(limits(K, c[3]), *c[:3], d)),
             ('how much healing gives back', FF2 + '::RecoveryExection', (FF2 + '::*',), ff2_recovery, ff2_recovery_case, ff2_recovery_run, lambda K, c, d: ff2_recovery(limits(K, c[3]), *c[:3], d)),
             ('the damage of a spell', FF2 + '::MagicExecution', (FF2 + '::*',), ff2_magic, ff2_magic_case, ff2_magic_run, lambda K, c, d: ff2_magic(limits(K, c[3]), *c[:3], d)),
             ('the attack that a hand brings', FF2 + '::GetAttackPoint', (FF2 + '::*',), ff2_hand, ff2_hand_case, ff2_hand_run, lambda K, c, d: ff2_hand(limits(K, c[-1]), *c[:5])),
             ('the conditions that a blow adds', FF2 + '::AdditionalAttack', (FF2 + '::*',), ff2_adds, ff2_adds_case, ff2_adds_run, lambda K, c, d: ff2_adds(limits(K, c[3]), *c[:3], d)),
             ('one attack with a weapon', FF2 + '::PhysicalExecution', (FF2 + '::*',), ff2_attack, ff2_attack_case, ff2_attack_run, lambda K, c, d: ff2_attack(limits(K, c[3]), *c[:3], d))],
         1: [('the spells told by a word', 'Last.Battle.CalcExecuteFF1::UniqueExection', ('Last.Battle.CalcExecuteFF1::*',), ff1_word, ff1_word_case, ff1_word_run, lambda K, c, d: ff1_word(limits(K, c[3]), *c[:3], d)),
             ('whether a spell lays a condition on its target', 'Last.Battle.CalcExecuteFF1::AddConditionExection', ('Last.Battle.CalcExecuteFF1::*',), ff1_condition, ff1_condition_case, ff1_condition_run, lambda K, c, d: ff1_condition(limits(K, c[3]), *c[:3], d)),
             ('how much healing gives back', 'Last.Battle.CalcExecuteFF1::RecoveryExection', ('Last.Battle.CalcExecuteFF1::*',), ff1_recovery, ff1_recovery_case, ff1_recovery_run, lambda K, c, d: ff1_recovery(limits(K, c[3]), *c[:3], d)),
             ('the damage of a spell', 'Last.Battle.CalcExecuteFF1::MagicExecution', ('Last.Battle.CalcExecuteFF1::*',), ff1_magic, ff1_magic_case, ff1_magic_run, lambda K, c, d: ff1_magic(limits(K, c[3]), *c[:3], d)),
             ('one attack with a weapon', 'Last.Battle.CalcExecuteFF1::PhysicalExecution', ('Last.Battle.CalcExecuteFF1::*',), ff1_attack, ff1_attack_case, ff1_attack_run, lambda K, c, d: ff1_attack(limits(K, c[3]), *c[:3], d))]}


def number(folder):
    """Which of the six games a folder holds."""
    import pr_program
    for n in sorted(RULES, reverse=True):
        if os.path.isdir(os.path.join(folder, 'FINAL FANTASY%s_Data' % ('', ' II', ' III', ' IV', ' V', ' VI')[n - 1])): return n
    return next((n for n in range(6, 0, -1) if os.path.isdir(os.path.join(folder, 'FINAL FANTASY%s_Data' % ('', ' II', ' III', ' IV', ' V', ' VI')[n - 1]))), 0)


def test(folder, cases=300, tell=None, only=''):
    """[(rule, routine, cases, cases that differ, first difference, share of the routine's bytes that ran)]"""
    out = []
    for title, routine, own, _rule, case, run, model in RULES.get(number(folder), []):
        if only not in title: continue
        w = world(folder, own); differ = 0; first = None; e = w.P.extent(w.P.address(w.P.find(routine)[0])); ran = set()
        w.uc.hook_add(__import__('unicorn').UC_HOOK_BLOCK, lambda uc, at, size, data: ran.update(range(at, at + size)), begin=e[0], end=e[1] - 1)
        for seed in range(cases) if tell is None else [tell]:
            c = case(seed); a, b = Chance(seed), Chance(seed); theirs = run(w, c, a); ours = model(w.own, c, b)
            if tell is not None: print(title, '\n  case', c, '\n  program', theirs, a.asked, '\n  rule   ', ours, b.asked); print('\n'.join('  | ' + l for l in w.notes()))
            if (theirs, a.asked) != (ours, b.asked):
                differ += 1; first = first or (seed, c, theirs, ours, a.asked[:6], b.asked[:6])
        out.append((title, routine, cases, differ, first, len(ran) / (e[1] - e[0])))
    return out


VECTORS = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'pr_rule_vectors.json')


def vectors(folder, cases=40):
    """Cases with what the program answered, to keep: {rule: {routine, numbers, cases: [[case, chance as it fell, answer]]}}. A case is made up
    by us, the answer is a few numbers: nothing of the game is in it but the handful of its own limits that the rule reads."""
    out = {}
    for title, routine, own, _rule, case, run, model in RULES.get(number(folder), []):
        w = world(folder, own); K = Read(w.own); rows = []
        for seed in range(cases):
            c = case(seed); a, b = Chance(seed), Chance(seed); theirs = run(w, c, a); ours = model(K, c, b)
            if (theirs, a.asked) != (ours, b.asked): raise ValueError('%s: case %d differs, nothing is kept' % (title, seed))
            rows.append([repr(c), a.given, repr(theirs)])
        out[title] = {'routine': routine, 'numbers': {k: K[k] for k in sorted(K.seen)}, 'cases': rows}
    return out


def replay(path=VECTORS):
    """The rules against the kept cases, with no game and no emulator: [(game, rule, cases, cases that differ)]."""
    import ast, json
    with open(path, encoding='utf8') as f: kept = json.load(f)
    out = []
    for n, rules in sorted(kept.items()):
        for title, _routine, _own, _rule, _case, _run, model in RULES.get(int(n), []):
            v = rules.get(title)
            if v is None: out.append((int(n), title, 0, 1)); continue
            differ = 0
            for c, given, answer in v['cases']:
                again = Again(given)
                try: differ += model(v['numbers'], ast.literal_eval(c), again) != ast.literal_eval(answer) or bool(again.left)
                except (ValueError, KeyError): differ += 1
            out.append((int(n), title, len(v['cases']), differ))
    return out


def check(folder, cases=300, only=''):
    bad = 0
    for title, routine, n, differ, first, share in test(folder, cases, only=only):
        print('%s  %s (%s): %d cases, %d differ; %d%% of the routine ran' % ('PASS' if not differ else 'FAIL', title, routine, n, differ, round(100 * share))); bad += bool(differ)
        if first: print('   first: case %d %r\n   program %r %r\n   rule    %r %r' % (first[0], first[1], first[2], first[4], first[3], first[5]))
    return 1 if bad else 0


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('--cases', type=int, default=300); a.add_argument('--tell', type=int); a.add_argument('--only', default='', help='only the rules with this in their name'); a.add_argument('--vectors', type=int, metavar='N', help='keep N cases of each rule with the program\'s answers in data/pr_rule_vectors.json'); q = a.parse_args()
    if q.game == 'replay':
        bad = 0
        for n, title, cases, differ in replay(): print('%s  FF%d %s: %d kept cases, %d differ' % ('PASS' if cases and not differ else 'FAIL', n, title, cases, differ)); bad += bool(differ or not cases)
        return 1 if bad else 0
    if q.vectors:
        import json
        kept = json.load(open(VECTORS, encoding='utf8')) if os.path.isfile(VECTORS) else {}
        kept[str(number(q.game))] = vectors(q.game, q.vectors)
        with open(VECTORS, 'w', encoding='utf8', newline='\n') as f:                                # a case to a line, so that a change shows as one
            f.write('{\n' + ',\n'.join('"%s": {\n%s\n}' % (n, ',\n'.join(' %s: {"routine": %s, "numbers": %s, "cases": [\n%s\n ]}' % (json.dumps(t), json.dumps(v['routine']), json.dumps(v['numbers'], sort_keys=True), ',\n'.join('  ' + json.dumps(c) for c in v['cases'])) for t, v in sorted(rules.items()))) for n, rules in sorted(kept.items())) + '\n}\n')
        print('kept %d rules of game %d in %s' % (len(kept[str(number(q.game))]), number(q.game), VECTORS)); return 0
    if q.tell is not None: test(q.game, tell=q.tell, only=q.only); return 0
    return check(q.game, q.cases, q.only)


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
