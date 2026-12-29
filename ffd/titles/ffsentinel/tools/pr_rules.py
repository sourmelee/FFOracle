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
import argparse, os, random, re, struct, sys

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
            if user.get('adds') and not added:                        # a monster whose blow carries a condition: each blow that lands tries, until one succeeds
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


POWER, VITALITY, DEFENSE, MAGIC_EVASION, ACCURACY, CRITICAL_RATE = 4, 5, 11, 13, 16, 19   # Last.Defaine.ParameterType
WARRIOR = 304                                                                # Last.Defaine.ConditionType, as the makers name it
KNIGHT_DEFENDS = 307
ACCUMULATE = 421
JUMPS, KICKS, SWEEPS, BARRAGE = 16, 28, 302, 303                                # type_id of the abilities that FF3's attack tells apart
ATTRACTS = 304                                                               # the abilityType that FF3's routine takes for the command
BARRIER_CHANGE = {310, 311, 312}                                             # the three conditions of the Barrier Shift (BarrierChangeWeak...)


def ff3_corrected(conditions, kind, value, defends=False):
    """FINAL FANTASY III: a number of a fighter as its conditions leave it (Last.Battle.CalcExecuteFF3::GetParameterCorrectionValue).

    conditions: the kinds of condition it bears. kind: which number (Last.Defaine.ParameterType). defends: the routine's isDefanse."""
    if SMALL & set(conditions) and kind in (POWER, VITALITY, DEFENSE): return 1         # small or a toad: strength, vitality and defense are 1
    if BLIND in conditions:
        if kind in (0, MAGIC_EVASION): value //= 2                     # 0 is how the routines ask for the chance of a spell
        if kind == ACCURACY: value = value * 2 if defends else value // 2   # the chance to hit: half for the one who strikes, double against the one struck
    if WARRIOR in conditions and kind == CRITICAL_RATE: return 0
    return value


def ff3_knowledge(base, level, on):
    """FINAL FANTASY III: what a thing is worth in learned hands (GetItemsKnowledge): twice, and more from job level 21 and from 51."""
    return int(single(base * (2.0 if level < 21 else 2.5 if level < 51 else 3.0))) if on else base


def ff3_recovery(K, user, target, spell, draw):
    """FINAL FANTASY III: how much healing gives back (Last.Battle.CalcExecuteFF3::RecoveryExection).

    user: spirit. target: vitality, conditions, undead (a monster that is). spell: base, level (the caster's job level), targets, knowledge,
    battle (False: cast from the menu). Returns the amount."""
    base = ff3_knowledge(spell['base'], spell['level'], spell['knowledge'])
    amount = (user['spirit'] // 2 + spell['level'] // 4 + ff3_corrected(target.get('conditions', []), VITALITY, target['vitality']) // 8) * base
    if not spell['battle']: return amount // spell['targets']
    luck = draw.real(single(.9), 1.0)
    return int(single(single(single(amount * luck) * (2.0 if target.get('undead') else 1.0)) / spell['targets']))


def ff3_share(targets, reach, one=1.0, two=.6, three=.5, more=.4):
    """FINAL FANTASY III: what is left of a spell for each of several targets (GetTargetSum). reach is the spell's renge_id."""
    return single(one if reach in (2, 4) or targets == 1 else two if targets == 2 else three if targets == 3 else more)


def ff3_magic(K, user, target, spell, draw):
    """FINAL FANTASY III: the damage of a spell (Last.Battle.CalcExecuteFF3::MagicExecution).

    user: spirit, intelligence, level, conditions. target: intelligence, spirit, agility, magic defense, magic evasion (in a hundred), job level,
    party, conditions, elements {element: how}. spell: base, element, level (the caster's job level), kind, targets, knowledge, accuracy, reach, item, summon.
    Returns (damage, kind of hit, whether the target absorbs it: the routine's isAbsorption)."""
    base = ff3_knowledge(spell['base'], spell['level'], spell['knowledge']); mine, theirs = user.get('conditions', []), target.get('conditions', [])
    evasions = int(single((target['intelligence'] + target['spirit']) * .03125 + target['agility'] * .03125))   # in reals: the two parts are added before the fraction is dropped
    mind = user['spirit'] if spell['kind'] == WHITE else user['intelligence']
    chance = ff3_corrected(mine, 0, spell['accuracy']) + mind // 2      # blindness halves the spell's own chance, not what the mind adds
    count = 1 + mind // 16 + (user['level'] - 1) // 16 + (spell['level'] - 1) // 32
    hits = sum(chance > draw(0, 100) for _ in range(count))
    evasion = ff3_corrected(theirs, MAGIC_EVASION, target['magic evasion'])
    dodged = sum(evasion > draw(0, 100) for _ in range(evasions))
    landed = max(1, hits - dodged) if spell['item'] else hits - dodged   # a thing that casts a spell never misses
    if landed <= 0: return 0, MISS, False
    basic = (base + mind // 2 - target['magic defense']) * landed
    how = target['elements'].get(spell['element'], 0)
    weight = single(.5 if how == HALF else 2.0 if how == WEAK else 1.0)
    share = ff3_share(spell['targets'], spell['reach'])
    luck = single(draw(10, 13) * single(.1))
    damage = int(single(single(single(basic * luck) * weight) * share))
    if KNIGHT_DEFENDS in theirs: damage -= damage * (40 + (target['job level'] if target['party'] else 0) // 5) // 100   # a knight's Defend, not the plain one
    if damage <= 0: damage = 1
    return damage, HIT, how == ABSORBS and not (spell['summon'] and BARRIER_CHANGE & set(theirs))   # what Barrier Shift made the target absorb, a summoned spell still harms


def ff3_condition(K, user, target, spell, draw):
    """FINAL FANTASY III: whether a spell lays its condition on the target (Last.Battle.CalcExecuteFF3::AddConditionExection).

    user: intelligence, level, monster, conditions. target: spirit, party, conditions, withstands (the conditions it resists).
    spell: kind (abilityType), base, level (the caster's job level), condition, knowledge, id (of the table ability). Returns the kind of hit."""
    if spell['condition'] in target.get('withstands', ()): return MISS
    level = user['level'] if user.get('monster') else spell['level']       # a monster's own level stands for the job level it does not have
    if spell['kind'] == ATTRACTS:                                      # the command that draws the enemy's blows: by job level alone
        job = spell['level']; return HIT if (60 if job <= 20 else 70 if job <= 40 else 80 if job <= 80 else 90 if job <= 98 else 100) >= draw(0, 100) else MISS   # the makers' note says below, the code takes equal too
    if spell['id'] in (10, 11) and target['party'] and not user.get('monster'): return HIT        # two spells that the party casts on its own never fail
    base = ff3_knowledge(spell['base'], spell['level'], spell['knowledge'])
    base = ff3_corrected(target.get('conditions', []), ACCURACY, ff3_corrected(user.get('conditions', []), ACCURACY, base), True)   # a blind caster: half; a blind target: double
    chance = base + level // 7 + user['intelligence'] - target['spirit']
    if spell['id'] in (17, 27): chance = int(single(chance * .5))
    return HIT if chance > draw(0, 101) else MISS


def ff3_steal(K, level, draw):
    """FINAL FANTASY III: which of a monster's four things a thief takes (Last.Battle.CalcExecuteFF3::StealExecution, IsSteal).

    level: the thief's job level. Returns (the place of the thing, 4 to 1, or 0; kind of hit)."""
    for place, least in ((4, 99), (3, 71), (2, 31), (1, 0)):           # the better places open with the job level, and the best is tried first
        if level >= least and 30 + K['MONSTER_STEAL_RATE_%d' % place] + level // 5 > draw(0, 101): return place, HIT
    return 0, MISS


def ff3_throw(K, level, attack, draw):
    """FINAL FANTASY III: the damage of a thrown weapon (Last.Battle.CalcExecuteFF3::ThrowExecution).

    level: the thrower's job level. attack: the weapon's attack. Returns (damage, kind of hit)."""
    # the routine sets its chance (95 + level / 22) against 0, not against a number drawn: a throw does not miss
    return int((attack * 2.5 + 100.0) * (100 + level) * 10.0 / 99.0 * draw.real(1.0, single(1.8))), HIT   # in reals of eight bytes


def ff3_adds(K, user, target, damage, draw):
    """FINAL FANTASY III: whether a monster's blow lays its condition as well (Last.Battle.CalcExecuteFF3::AdditionalAttack).

    user: adds (the monster's base_additional_attack, a condition). target: magic evasion, withstands {condition: how}. damage: what the blow took."""
    chance = max(0, (0 if target['withstands'].get(user['adds']) == 1 else 100) - target['magic evasion'])
    if damage == 0: chance += 1
    return chance >= draw(0, 201)


def ff3_built_up(conditions):
    """FINAL FANTASY III: what building up is worth (GetAccumulateCorrectionValue): twice after one turn, three times after more."""
    n = list(conditions).count(ACCUMULATE); return 1 if n <= 0 else 2 if n == 1 else 3


def ff3_word(K, user, target, spell, draw):
    """FINAL FANTASY III: the abilities told by a word (Last.Battle.CalcExecuteFF3::UniqueExection).

    user: hp, intelligence, spirit, attack, weapon attack, conditions, row (its corps: 2 is the rear). target: max hp, magic defense.
    spell: word (process_prog), base (baseValue), level (the user's job level), value (standard_value), over and under (data_a, data_b),
    divisor (the routine's dataA), accuracy, group [(condition, weight)] (the rows of condition_group that dataA names).
    Returns (amount, the second and third number of the routine's answer, the conditions it lays)."""
    word = spell['word']; level = spell['level']
    if word == 'SELF_DESTRUCT': return user['hp'] * 2, 0, 0, []
    if word == 'ESCAPEC': return (spell['base'] + user['intelligence'] + user['spirit']) * ((50 + level) // 30), 0, 0, []
    if word == 'INVINCIBLE': return target['max hp'] * spell['over'] // spell['under'], 0, 0, []
    if word == 'SG_HEAL': return target['max hp'] * (10 + level // 11) // 100, HEALS, 0, []
    if word == 'TERRIAN':
        whole = (spell['value'] + level // 2) * (user['intelligence'] + user['spirit'] - target['magic defense']); whole = abs(whole) // spell['divisor'] * (1 if whole >= 0 else -1)
        amount = int(single(whole * draw.real(single(.8), 1.0)))
        return (1 if amount < 0 else amount), 0, 0, []                  # below 0 becomes 1; 0 stays
    if word == 'RAND_CONDITION':                                       # one condition of a group, by the weights of its rows
        if not spell['accuracy'] > draw(0, 100): return 0, MISS, 0, []
        rows = spell['group']; number = draw(0, sum(rate for _c, rate in rows)); reached = 0; picked = rows[0][0]
        for condition, rate in rows:
            reached += rate
            if number < reached: picked = condition; break
        return (0, MISS, 0, []) if target.get('withstands', {}).get(picked) == 1 else (0, 0, 0, [picked])
    if word == 'KICK':
        # the makers' note says (attack + level x 10) x the number; the code multiplies the level's part alone
        amount = int(single(single(level * 10 * draw.real(single(.7), 1.0)) + (user['attack'] - user['weapon attack']))) * ff3_built_up(user.get('conditions', []))
        if user.get('row') == REAR: amount //= 2                         # from the rear row: half
        return amount, 0, 0, []
    return 0, 0, 0, []


def ff3_hand(weapon):
    """FINAL FANTASY III: what a hand holds, as the routine sorts it (GetPhysicalWeaponType): 2 nothing, 1 the row that stands for bare hands,
    3 a bow or an arrow, 4 a harp, 5 any other weapon. weapon: None or {kind (type_id), category (category_type), ...}."""
    if weapon is None: return 2
    if weapon['kind'] == 2: return 1
    return 3 if weapon['category'] in (12, 13) else 4 if weapon['category'] == 16 else 5


def ff3_attack(K, user, target, blow, draw):
    """FINAL FANTASY III: one attack with weapons (Last.Battle.CalcExecuteFF3::PhysicalExecution).

    user: monster, agility, level, attack, power, critical, intelligence, spirit, weight, accuracy (of what it wears: EquipAccuracyRate), conditions,
    job, row (2 is the rear), brings (the elements it adds of its own). target: agility, evasion, vitality, defense, spirit, magic defense, conditions,
    party, job level, row, elements {element: how}, immune.
    blow: kind (type_id of the ability), element, level (the user's job level), skills (right, left), right, left (None or a weapon).
    A weapon: kind, category, back (it reaches), suits and adds (elements: those of its weak_attribute and of its attribute_group_id).
    Returns (damage, kind of hit, blows landed, whether the right hand landed, whether the left hand did)."""
    if target.get('immune'): return 0, MISS, 0, False, False
    level = blow['level']; right, left = blow['right'], blow['left']; kinds = ff3_hand(right), ff3_hand(left); skills = blow['skills']; hands = right, left
    mine, theirs = user.get('conditions', []), target.get('conditions', []); act = blow['kind']; how = target['elements']
    swift = user['agility'] // 10 - target['agility'] // 20 + level // 10; top = K['MAX_ATTACK_SPEED']
    if user.get('monster'):
        mode = 0; chance = (165 + swift) // 2; tries = [1 + user['agility'] // 7 + (user['level'] - 1) // 10] * 2   # drawn for two hands, though only the first counts
    elif 4 in kinds:                                                   # a harp in either hand
        mode = 4; chance = user['intelligence'] - target['spirit'] + 40
        tries = [1 + user['agility'] // 6 + (skills[0] + skills[1] - 2) // 14 + level // 22] * 2
    elif kinds == (3, 3):                                              # bow and arrow
        mode = 3; chance = (80 + swift + user['accuracy'] // 2) // 2
        tries = [1 + user['agility'] // 9 + (skills[0] + skills[1] - 2) // 49 + level // 14] * 2
    else:
        mode = 5 if 5 in kinds or 3 in kinds else 1
        chance = (165 + swift) // 2 if mode == 1 else (80 + swift - user['weight'] // 6 + user['accuracy'] // max(1, sum(k in (3, 5) for k in kinds))) // 2
        tries = [1 + user['agility'] // 7 + level // 14 + skill // 33 - user['weight'] // 6 for skill in skills]
    tries = [max(0, min(top, n)) for n in tries]; speeds = tries
    if mode == 1 and kinds != (1, 1) and kinds != (2, 2): tries = [n if kinds[k] == 1 else 0 for k, n in enumerate(tries)]   # one fist and an empty hand: the fist alone tries
    chance = min(chance, K['MAX_ACCURACY_RATE'])
    if BLIND in mine: chance //= 2
    evasion = target['evasion'] // 2 if BLIND in theirs else target['evasion']
    hits = [sum(chance > draw(0, 100) for _ in range(n)) for n in tries]
    dodged = [sum(evasion > draw(0, 100) for _ in range(n)) for n in tries]
    landed = [max(0, h - d) for h, d in zip(hits, dodged)] + [0]
    used = [0] if mode == 0 else [0, 1] if mode in (3, 4) else [k for k in (0, 1) if kinds[k] in (3, 5)] if mode == 5 else ([k for k in (0, 1) if kinds[k] == 1] or [0, 1])   # the hands that strike
    landed = [landed[k] if k in used else 0 for k in (0, 1)]; count = sum(landed); struck = landed[0] > 0, landed[1] > 0
    if not count: return 0, MISS, 0, False, False
    critical = min(10, user['agility'] - target['agility'] + 5) + ff3_corrected(mine, CRITICAL_RATE, user['critical']) >= draw(0, 101)
    attack = user['attack']; power = ff3_corrected(mine, POWER, user['power'])
    if SMALL & set(mine): attack = 1; critical = False                 # small or a toad
    if act == SWEEPS: attack = int(single(attack * single(.4 if level < 21 else .6 if level < 51 else .8)))   # the command that strikes all
    if act == KICKS: attack = int(single(attack * single(.2)))
    guard = (ff3_corrected(theirs, VITALITY, target['vitality']) + ff3_corrected(theirs, DEFENSE, target['defense'])) // 2
    worth = lambda h: single({WEAK: 2.0, HALF: .5, ABSORBS: .5}.get(h, 1.0))   # an element that the target absorbs counts as halved here
    first = lambda kinds_: worth(next((h for e, h in how.items() if e in kinds_), 0))   # the first of the target's own list that is among them

    def added(weapon):                                                 # all elements that the weapon adds: two that pull apart cancel out, else the first counts
        got = [how[e] for e in (weapon or {}).get('adds', ()) if how.get(e)]
        return 1.0 if not got or len({WEAK, HALF, ABSORBS} & set(got)) > 1 else worth(got[0])

    def from_behind(amount, weapon): return amount // 2 if user.get('row') == REAR and act != KICKS and not (weapon or {}).get('back') else amount   # the rear row, without a weapon that reaches
    if mode == 0:
        base = max(0, int(single((user['level'] // 9 - guard + attack // 2 + power) * worth(how.get(blow['element'], 0)))))
        damage = int(single(single(base * 2 * single(draw(8, 11) * single(.1))) * count))
        if user.get('two heads'): damage *= 2
    else:
        both = len(used) == 2 and mode != 4
        if mode == 4:
            weapon = left if kinds[1] == 4 else right
            base = from_behind(max(0, int(single((attack + user['spirit'] - target['spirit'] - target['magic defense']) * first(user.get('brings', ()))))), weapon)
        elif mode == 3: base = sum(max(0, int((attack * .7 + power + sum(skills) // 33 - guard) * first(x.get('suits', ())) * added(x))) for x in hands)
        elif mode == 1:                                                # fists: the monk and the black belt alone put their attack in
            fist = lambda k: int(single(single(single(power + single(attack * single(.7))) + skills[k] // 33) - guard)) if user['job'] in (4, 10) else power // 4 + skills[k] // 33 - guard
            base = sum(from_behind(max(0, fist(k)), hands[k]) for k in used)
        else: base = sum(from_behind(max(0, int(single(single((attack + power + skills[k] // 11 - guard) * first(hands[k].get('suits', ()))) * added(hands[k])))), hands[k]) // len(used) for k in used)   # two weapons: half of each hand's
        if act == BARRAGE: count = min(count, 16)
        if sum(speeds) == 32: count += user['level'] // 9 if user['job'] == 9 else user['level'] // 3 if user['job'] == 1 else 0   # both hands as fast as can be: the ninja and the onion knight strike more often still
        damage = int(single(single(base * single(draw(7, 10) * single(.1))) * count))
        if both: damage = int(single(damage * single(.6)))
    if critical: damage = int(single(damage * single(1.6)))
    if count == 1: damage = int(single(damage + single(damage * single(.3))))   # a single blow that lands is worth three tenths more
    if KNIGHT_DEFENDS in theirs: damage -= damage * (40 + (target['job level'] if target['party'] else 0) // 5) // 100
    if act == BARRAGE: damage = int(single(damage * single(.4 if level < 21 else .5 if level < 71 else .6)))
    damage *= ff3_built_up(mine)
    if act == JUMPS: damage = int((single(level / 200) + 1.8) * damage * (2 if how.get(5) == WEAK else 1))   # what is weak to element 5 (wind) takes a jump twice as hard
    if DEFEND in theirs: damage //= 2
    if target.get('row') == REAR and act != KICKS: damage //= 2
    return max(1, damage), (CRITICAL if critical else HIT), count, *struck


def ff3_weapons_add(K, target, weapons, draw):
    """FINAL FANTASY III: the conditions that the weapons of a blow add (Last.Battle.CalcExecuteFF3::AdditionalCondition).

    target: conditions, withstands {condition: how}. weapons: right and left, each None or its group [(condition, chance in a hundred)].
    Returns (the conditions laid, whether one of them is new to the target)."""
    laid = []; new = False
    for group in weapons:
        if not group: continue
        condition, chance = group[0]                                   # only the first row of a group counts
        if condition in target['withstands']: break                    # to be in the list is enough, whatever the value; and the routine ends here, so that the left weapon adds nothing either
        if draw(0, 100) < chance: laid.append(condition); new = new or condition not in target['conditions']
    return laid, new


SUMMON, TWIN = 9, 22                                                      # type_id of FF4's summons and of its spells for two
STRUCK_ALWAYS, NEVER_DODGED, PAIRED = 443, 444, 430                       # Last.Defaine.ConditionType: on the caster, on the target, on both who cast together
FROG = 402                                                                # Last.Defaine.ConditionType: a frog does not dodge a spell


def ff4_chances(user, target, spell):
    """FINAL FANTASY IV: the chance of a spell, its tries, and the chance and the tries of the target's dodge (shared by MagicExecution and AddConditionExection)."""
    mine, theirs = user.get('conditions', []), target.get('conditions', [])
    mind = user['magic'] if user.get('monster') else user['spirit'] if spell['kind'] == WHITE else user['intelligence']
    chance = min(255, spell['accuracy'] + mind // 2)
    if BLIND in mine: chance = chance // 2 if chance >= 0 else -(-chance // 2)
    if spell.get('user leads'): chance = min(255, int(chance * 1.25))
    evasion = target['magic evasion'] // 2 if BLIND in theirs else target['magic evasion']
    if spell.get('target leads'): evasion = int(evasion * 1.25)
    return mind, chance, evasion


def ff4_condition(K, user, target, spell, draw):
    """FINAL FANTASY IV: whether a spell lays its condition (Last.Battle.ClacExecuteFF4::AddConditionExection).

    user: monster, magic, spirit, intelligence, conditions. target: party, magic evasion, conditions.
    spell: accuracy, kind (typeId), user leads, target leads, item, worn (isEquipAbility). Returns the kind of hit."""
    _mind, chance, evasion = ff4_chances(user, target, spell)
    hits = sum(chance > draw(0, 99) for _ in range(8 if spell.get('item') and not spell.get('worn') else 1))
    dodged = evasion > draw(0, 99) if target['party'] else 0                               # a monster does not dodge. A frog should not either: its tries are set to 0, but the loop looks at them after the first
    if bool(user.get('monster')) == (not target['party']): dodged = 0                              # one's own side: the dodge is drawn and does not count
    return HIT if hits > dodged else MISS


def ff4_adds(K, user, target, damage, draw):
    """FINAL FANTASY IV: whether a monster's blow lays its condition (Last.Battle.ClacExecuteFF4::AdditionalAttack)."""
    chance = max(0, (0 if target['withstands'].get(user['adds']) == 1 else 100) - target['magic defense'])
    if damage == 0: chance += 1
    return chance >= draw(0, 201)


def ff4_throw(K, level, attack, draw):
    """FINAL FANTASY IV: the damage of a thrown thing (Last.Battle.ClacExecuteFF4::ThrowExecution). level: the thrower's. attack: the thing's."""
    return min(9999, level * attack + draw(0, 99))


def ff4_steal(K, level, their_level, highest, draw):
    """FINAL FANTASY IV: Steal (Last.Battle.ClacExecuteFF4::StealExecution).

    level: the thief's. their_level: the monster's. highest: the highest HP that the counter-blow is worked out from.
    Returns (damage to the thief, the place of the thing taken or 0, kind of hit)."""
    chance = (level - their_level) * 4; chance = min(95, chance if chance >= 0 else 5)
    if chance >= draw(0, 101):
        rates = [K['MONSTER_STEAL_RATE_%d' % k] for k in (1, 2, 3)]; number = draw(0, sum(rates)); reached = 0
        for place, rate in enumerate(rates, 1):
            reached += rate
            if number < reached: return 0, place, HIT
        return 0, 1, HIT
    if draw(0, 101) < 10: return 0, 0, MISS                             # nothing taken, and nobody noticed
    part = highest // 256
    return next(d for least, d in ((32, 514), (16, 258), (2, 2), (0, 4)) if part >= least), 0, MISS


def ff4_magic(K, user, target, spell, draw):
    """FINAL FANTASY IV: the damage of a spell, and healing (Last.Battle.ClacExecuteFF4::MagicExecution; RecoveryExection only calls it).

    user: monster, magic, spirit, intelligence, conditions, partners [intelligence of those who cast with it]. target: party, magic evasion,
    magic defense, dodges (ConfirmedMagicDefenseCount), conditions, elements {element: how}, immune.
    spell: base, accuracy, element, kind (typeId), user leads, target leads, item, worn (isEquipAbility), targets (numCount), reach (rangeId),
    fix (0 none, 1 the base stands, 2 the result stands), mind (baseHitRate). Returns (damage, kind of hit, blows that landed)."""
    if target.get('immune'): return 0, MISS, 0
    mine, theirs = user.get('conditions', []), target.get('conditions', []); kind = spell['kind']
    own = user['intelligence'] + (sum(user.get('partners', ())) if kind == TWIN else 0)
    _m, chance, evasion = ff4_chances(dict(user, intelligence=own), target, spell)
    source = user['magic'] if user.get('monster') else user['spirit'] if kind == WHITE else own
    tries = 1 if spell.get('worn') else 8 if spell.get('item') else source // 4 + 1
    if STRUCK_ALWAYS in mine or NEVER_DODGED in theirs: chance = 100
    hits = sum(chance > draw(0, 99) for _ in range(tries))
    dodges = target['dodges'] if target['party'] and FROG not in theirs else 0
    if STRUCK_ALWAYS in mine or NEVER_DODGED in theirs: evasion = 0
    dodged = sum(evasion > draw(0, 99) for _ in range(max(1, dodges)))                            # the loop looks at its tries after the first: 0 of them are 1
    same = bool(user.get('monster')) == (not target['party'])
    landed = hits if same else hits - dodged
    if landed <= 0: return 0, MISS, 0
    fix = spell['fix']
    if fix == 2: return min(9999, spell['base']), HIT, landed
    damage = spell['base']
    if fix != 1: damage *= 8 if kind == SUMMON else 4; damage += draw(0, damage // 2 + 1)
    how = target['elements'].get(spell['element'], 0); absorbed = how in (4, 403)
    if how == 402: damage = 0
    elif how == HALF: damage //= 2
    elif absorbed: pass
    elif how == 401: damage *= 4
    elif how == WEAK: damage *= 2
    elif how == 3: return 0, MISS, 0
    if not same and fix != 1: damage -= target['magic defense']
    if fix == 1: landed = min(landed, 1)
    total = min(0xFFFF, min(0xFFFF, damage) * landed)
    if spell['reach'] not in (2, 4): total = int(total / spell['targets'])
    total = min(9999, max(1, total))
    return (-total if absorbed else total), HIT, landed


def ff4_word(K, user, target, move, draw):
    """FINAL FANTASY IV: the moves with a rule of their own (Last.Battle.ClacExecuteFF4::UniqueExection), by the word that the ability names.

    user: attack, meter (ConfirmedDamageDiemeter: how many blows the attacker strikes). target: defense, conditions, withstands.
    move: word, group [(condition, weight)], laid (the condition that the move names). Returns (damage, kind of hit, 0, conditions laid)."""
    word = move['word']
    if word == 'KICK':
        attack, defense = user['attack'], target['defense']
        blow = int(single(single(attack * single(user['meter'] * .5)) * .5)); blow += draw(0, attack + 1)
        return max(1, int(single(blow - single(single(user['meter'] * .5) * defense)))), HIT, 0, []         # the kicker's own number of blows, for the defense as well
    if word == 'RAND_CONDITION':
        if not move['group']: return 0, MISS, 0, []
        number = draw(0, sum(weight for _, weight in move['group'])); reached = 0
        for condition, weight in move['group']:
            reached += weight
            if number < reached: return (0, MISS, 0, []) if target['withstands'].get(condition) == 1 else (0, HIT, 0, [condition])
        return 0, MISS, 0, []
    if word == 'COVER': return (0, MISS, 0, []) if DOWN in target['conditions'] else (0, HIT, 0, [move['laid']])
    return 0, HIT if word in ('BLACK_HOLE', 'ENEMY_ARISE') else MISS, 0, []


def ff4_together(K, user, party, move, draw):
    """FINAL FANTASY IV: which spell two casters bring about together (Last.Battle.ClacExecuteFF4::UniqueExection, PAIR_SKILL_RAND).

    user: conditions. party: [{'paired' (condition 430), 'mp'}], the user first. move: busy (another move of theirs is waiting), group [(ability, the group of conditions that it is for, weight)],
    needs {group of conditions: [condition]}, costs {ability: MP}, else (the ability when it comes to nothing). Returns the ability, or 0 when nothing is started."""
    if not move['free'] or not move['group']: return 0
    two = [p for p in party if p['paired']]
    if len(two) < 2: return move['else'] if two else 0
    kinds = []
    for _, kind, _w in move['group']: kinds += [kind] if kind not in kinds else []
    mine = next((k for k in kinds if set(move['needs'].get(k, ())) & set(user['conditions'])), 0)
    rows = [row for row in move['group'] if row[1] == mine]; number = draw(0, sum(w for *_x, w in rows)); reached = found = 0
    for ability, _k, weight in rows:
        reached += weight
        if number < reached: found = ability; break
    if any(p['mp'] < move['costs'].get(found, 0) for p in two): return move['else']
    return found or move['else']


AIMED, DARKNESS = 18, 14                                                  # type_id of FF4's abilities whose blow does not miss, and that strike all with darkness
UNDEAD, SLIME = 4, 7                                                      # species_id of FF4
CHILD, BERSERK = 401, 410                                                 # Last.Defaine.ConditionType


def ff4_attack(K, user, target, blow, draw):
    """FINAL FANTASY IV: one attack with weapons (Last.Battle.ClacExecuteFF4::PhysicalExecution).

    user: monster, attack, accuracy, critical, tries (ConfirmedDamageDiemeter), luck, conditions, elements and races (a monster's own), weapons [None or
    {attack, elements, races, adds [(condition, weight)]}], armors [None or {defense}], hold ('two', 'bow' or '').
    target: party, hp, defense, dodges (ConfirmedDefenseCount), evasion, conditions, elements {element: how}, races, withstands, immune.
    blow: rear, their rear, leads, their lead, jumps, bangles, their bangles, kind (abilityTypeId), reaches (isIgnoreCorps), chance (baseHitRate).
    Returns (damage, kind of hit, blows that landed, conditions laid)."""
    mine, theirs = user['conditions'], target['conditions']; monster = bool(user.get('monster')); half = lambda v: 255 if v >= 0x200 else v // 2
    if target.get('immune'): return 0, MISS, 0, []
    chance = min(255, blow['chance'] or user['accuracy'])
    if BLIND in mine: chance = half(chance)
    near = not blow['reaches'] and not blow['jumps']
    if near and blow['rear']: chance = half(chance)
    if blow['leads']: chance = min(255, int(chance * 1.25))
    if near and blow['their rear']: chance = half(chance)
    sure = STRUCK_ALWAYS in mine or NEVER_DODGED in theirs
    if blow['kind'] == AIMED or sure: chance = 100
    hits = sum(chance > draw(0, 99) for _ in range(max(1, user['tries'])))
    evasion = 0 if blow['kind'] == AIMED or sure else target['evasion']
    if BLIND in theirs: evasion //= 2
    if blow['their lead']: evasion = int(evasion * 1.25)
    small = {CHILD, FROG} & set(theirs); defense = 0 if small else target['defense']
    dodged = sum(evasion > draw(0, 99) for _ in range(max(1, 0 if small else target['dodges'])))
    landed = hits - dodged
    if landed < 1: return 0, MISS, 0, []
    attack = user['attack']
    if blow['kind'] == DARKNESS:
        if SLIME in target['races']: return 0, MISS, 0, []
        damage = attack * user['tries'] // 2 + draw(0, attack + 1)
        if UNDEAD in target['races']: damage //= 4
        return (damage, HIT, 1, []) if damage > 0 else (0, MISS, 1, [])
    if BERSERK in mine: attack = int(attack * 1.5)
    if blow['jumps']: attack *= 2
    if ACCUMULATE in mine: attack *= 3 if blow['bangles'] else 2
    if CURSE in mine: attack //= 2
    if not blow['reaches'] and blow['their rear']: defense *= 2
    if CURSE in theirs: defense //= 2
    critical = False
    if {CHILD, FROG} & set(mine): attack = 1
    else: critical = user['critical'] * (1 if monster else 2 if user['hold'] else 3) > draw(0, 99)
    if DEFEND in theirs: defense *= 2
    if ACCUMULATE in theirs: defense = int(defense / (3 if blow['their bangles'] else 2))
    if small: attack *= 2
    damage = attack + draw(0, min(255, attack // 2) + 1)
    weapons = [w for w in user['weapons'] if w]
    elements = user['elements'] if monster else [e for w in weapons for e in w['elements']]; how = [v for e, v in target['elements'].items() if e in elements]
    if 1 in how: damage *= 2
    elif 401 in how or 403 in how: damage *= 4
    elif 402 in how: damage = 0
    elif 2 in how or 4 in how: damage //= 2
    if not monster and any(r in target['races'] for w in weapons for r in w['races']): damage *= 4
    elif monster and any(r in target['races'] for r in user['races']): damage //= 2
    if critical:
        if monster: damage *= 2
        elif user['hold']: damage += user['luck'] + sum(w['attack'] for w in user['weapons'][:2] if w) // 2
        else: damage += user['luck'] + (user['weapons'][1]['attack'] if user['weapons'][1] else user['armors'][1]['defense'] if user['armors'][1] else 0)
    damage = min(9999, max(1, (damage - defense) * landed)); laid = []
    if not monster:
        for w in weapons:
            for condition, weight in w['adds']:
                if condition not in target['withstands'] and weight > draw(0, 101): laid.append(condition)
    return damage, CRITICAL if critical else HIT, landed, laid


# -- the test against the program

def single(x):
    """A real as the programs keep it: four bytes. Each step of a sum in reals is rounded so, or the last digit differs from the program's."""
    return struct.unpack('<f', struct.pack('<f', x))[0]


class Chance:
    """Chance for both sides: the same numbers in the same order, and a note of what was asked and given."""
    def __init__(self, seed): self.r = random.Random(seed); self.asked = []; self.given = []
    def __call__(self, a, b): v = a + self.r.randrange(b - a) if b > a else a; self.asked.append((a, b)); self.given.append(v); return v
    def seed(self, x): self.asked.append(('seed', x))                    # the program sets its chance anew: noted, with no number handed out
    def real(self, a, b): v = single(a + (b - a) * self.r.random()); self.asked.append((a, b)); self.given.append(v); return v   # a real from a to b


class Again:
    """Chance as it fell once: the numbers of a kept case, handed out in their order."""
    def __init__(self, given): self.left = list(given)
    def __call__(self, a, b):
        if not self.left: raise ValueError('the rule asks for more chance than the program did')
        return self.left.pop(0)
    def seed(self, x): pass
    real = __call__


class Read(dict):
    """The game's own numbers, with a note of which were looked at."""
    def __init__(self, *a): super().__init__(*a); self.seen = set()
    def __getitem__(self, k): self.seen.add(k); return super().__getitem__(k)
    def get(self, k, other=None): return self[k] if k in self else other


def limits(K, tops):
    """The game's own numbers with those that a case sets otherwise."""
    if not isinstance(K, Read): return dict(K, **tops)
    out = Read({**K, **tops}); out.seen = K.seen; return out


def world(folder, own):
    """A world for the routines of one game: its own numbers, its lists, chance from us, and the makers' notes kept as they are written."""
    import pr_game, pr_oracle
    w = pr_oracle.World(folder, own=own); w.words(); w.lists(); rows = pr_game.Game(folder).table('game_constant_int').rows; w.own = w.K = {**{r['key_name']: r['value1'] for r in rows}, **{r['key_name'] + '/2': r['value2'] for r in rows if r['value2']}}      # a limit has up to three numbers: the second bears its number
    note = w.patterns[0][1]
    for n in w.P.where:
        if re.search(r'::(Log|PrintBattleLog)$', n): w.rule(n, note)
    w.rule('Last.Systems.GameConstantIntUtility::GetValue1ByKey', lambda w, n: w.K.get(w.said(w.arg(0)), 0))          # a limit that the game does not name is nought
    w.rule('Last.Systems.GameConstantIntUtility::GetValue2ByKey', lambda w, n: w.K.get(w.said(w.arg(0)) + '/2', 0))
    w.rule('Last.Battle.BattlePlugManager::Instance', lambda w, n: w.plug)
    w.rule('UnityEngine.Random::Range', lambda w, n: w.chance.real(w.real(0), w.real(1)) if w.P.parameters(w.target[0])[0][1] == 'float' else w.chance(w.arg(0) & 0xFFFFFFFF, w.arg(1) & 0xFFFFFFFF))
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


FF3 = 'Last.Battle.CalcExecuteFF3'


def ff3_start(w, case, chance, battle=True):
    """A fresh world for FF3's class: its constructor runs first (lists of spells and jobs, a table of reals)."""
    P = w.P; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **case[-1]); w.plug = w.new('Last.Battle.BattlePlugManager', isBattle=battle)
    w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new('Last.Data.Master.MasterManager'))
    w.disown(FF3 + '::GetJobLevel'); w.rule(FF3 + '::GetJobLevel', lambda w, n: w.things[w.arg(1)].facts.get('job level', 0))   # looked up among those in the battle: a monster has none
    start = P.address(P.find(FF3 + '::.ctor')[0]); w.let(start); me = w.new(FF3); w.call(start, me, 0); return me


def ff3_conditions(w, kinds): return [w.new('Last.Data.Master.Condition', 0x40, ConditionType=k, Id=k) for k in kinds]


def ff3_corrected_case(seed):
    r = random.Random(seed)
    return r.sample([1, 5, 7, 8, 9, 12, 304, 401, 402, 406], r.randint(0, 3)), r.choice(list(range(25)) + [202, 203, 204, -1, 4, 5, 11, 13, 16, 19]), r.choice((0, 1, 7, r.randint(0, 999))), r.random() < .5, {}


def ff3_corrected_run(w, case, chance):
    conditions, kind, value, defends, tops = case; me = ff3_start(w, case, chance); P = w.P
    who = w.new('Last.Data.PlayerCharacterParameter', ConfirmedConditionList=ff3_conditions(w, conditions))
    return signed(w.call(P.address(P.find(FF3 + '::GetParameterCorrectionValue')[0]), me, who, kind & 0xFFFFFFFF, value, defends, 0))


def ff3_recovery_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = {'spirit': pick(0, 1, r.randint(0, 99)), 'conditions': r.sample([9, 401, 402, 406, 7], r.randint(0, 2))}
    target = {'vitality': pick(0, 8, r.randint(0, 99)), 'conditions': r.sample([9, 401, 402, 406, 7], pick(0, 0, 1, 2)), 'party': r.random() < .6}
    if not target['party'] and r.random() < .5: target['undead'] = True
    return user, target, {'base': pick(0, 1, r.randint(0, 200)), 'level': pick(1, 20, 21, 50, 51, r.randint(1, 99)), 'targets': pick(1, 1, 2, 3, 4, r.randint(1, 9)), 'knowledge': r.random() < .3, 'battle': r.random() < .8, 'range': pick(0, 1, 2, 3)}, {}


def ff3_pair(w, user, target):
    D = 'Last.Data.'
    u = w.new(D + ('EnemyCharacterParameter' if user.get('monster') else 'PlayerCharacterParameter'), ConfirmedConditionList=ff3_conditions(w, user.get('conditions', [])),
              **{'Confirmed' + k.capitalize(): v for k, v in user.items() if k in ('spirit', 'intelligence', 'vitality', 'power', 'agility', 'level', 'luck')})
    bears = ff3_conditions(w, target.get('conditions', []))
    t = w.new(D + ('PlayerCharacterParameter' if target.get('party') else 'EnemyCharacterParameter'), ConfirmedConditionList=bears, CurrentConditionList=bears, IsUndead=bool(target.get('undead')),
              **({'job level': target.get('job level', 0)} if target.get('party') else {}),
              **{'Confirmed' + k.capitalize(): v for k, v in target.items() if k in ('spirit', 'intelligence', 'vitality', 'power', 'agility', 'level', 'luck')})
    return u, t


def ff3_recovery_run(w, case, chance):
    user, target, spell, tops = case; me = ff3_start(w, case, chance, spell['battle']); P = w.P; u, t = ff3_pair(w, user, target)
    return signed(w.call(P.address(P.find(FF3 + '::RecoveryExection')[0]), me, u, t, spell['base'], spell['level'], spell['targets'], spell['knowledge'], spell['range'], 0))


def ff3_magic_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = {'spirit': pick(0, 1, r.randint(0, 99)), 'intelligence': pick(0, 1, r.randint(0, 99)), 'level': pick(1, r.randint(1, 99))}
    target = {'intelligence': r.randint(0, 99), 'spirit': r.randint(0, 99), 'agility': r.randint(0, 99), 'magic defense': pick(0, r.randint(0, 60)), 'magic evasion': pick(0, 50, r.randint(0, 99)),
              'level': r.randint(1, 99), 'job level': r.randint(1, 99), 'party': r.random() < .5, 'elements': {e: r.randint(0, 5) for e in r.sample(range(1, 9), r.randint(0, 6))}}
    if r.random() < .5: user['conditions'] = r.sample([9, 401, 402, 406, 6, 12], r.randint(0, 2)); target['conditions'] = r.sample([1, 9, 401, 402, 406, 7, 307, 310, 311, 312], r.randint(0, 2))
    if r.random() < .25: user['monster'] = True
    return user, target, {'base': pick(0, 1, 10, r.randint(0, 200)), 'element': pick(0, 0, r.randint(1, 8)), 'level': pick(1, r.randint(1, 99)), 'kind': pick(1, 2, 2, 3), 'targets': pick(1, 1, 2, 3, r.randint(1, 9)),
                          'knowledge': r.random() < .2, 'accuracy': pick(0, 50, 100, r.randint(0, 120)), 'reach': pick(0, 1, 2, 3, 4, 5), 'item': r.random() < .2, 'summon': r.random() < .2, 'battle': r.random() < .85}, {}


def ff3_magic_run(w, case, chance):
    user, target, spell, tops = case; me = ff3_start(w, case, chance, spell['battle']); P = w.P; u, t = ff3_pair(w, user, target)
    w.set(t, 'ConfirmedAbilityDefense', target['magic defense']); w.set(t, 'ConfirmedAbilityEvasionRate', target['magic evasion']); w.set(t, 'ConfirmedResistanceAttributeList', dict(target['elements']))
    out = w.call(P.address(P.find(FF3 + '::MagicExecution')[0]), me, u, t, spell['base'], spell['element'], spell['level'], spell['kind'], target['level'], spell['targets'], spell['knowledge'], spell['accuracy'], spell['reach'], spell['item'], spell['summon'], 0)
    return signed(out), signed(out >> 32), bool(w.read(me.at + 0x48, 1)[0])


def ff3_condition_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = {'intelligence': pick(0, 1, r.randint(0, 99)), 'level': r.randint(1, 99), 'conditions': r.sample([9, 401, 402, 406, 6], pick(0, 0, 1, 2))}
    target = {'spirit': pick(0, r.randint(0, 99)), 'party': r.random() < .5, 'conditions': r.sample([1, 9, 401, 402, 7], pick(0, 0, 1, 2)), 'withstands': r.sample([7, 8, 9, 12, 304, 401, 402], pick(0, 0, 1, 3))}
    if r.random() < .4: user['monster'] = True
    return user, target, {'kind': pick(304, r.randint(0, 13), r.randint(0, 13)), 'base': pick(0, 50, r.randint(0, 120)), 'level': pick(1, 20, 21, 40, 41, 80, 81, 98, 99, r.randint(1, 99)), 'condition': pick(7, 8, 9, 12, 304, 401, 402),
                          'knowledge': r.random() < .2, 'id': pick(10, 11, 17, 27, 55, 55), 'battle': True}, {}


def ff3_condition_run(w, case, chance):
    user, target, spell, tops = case; me = ff3_start(w, case, chance, spell['battle']); P = w.P; u, t = ff3_pair(w, user, target)
    w.set(t, 'ConfirmedResistanceCondtionList', {k: 1 for k in target['withstands']})
    return signed(w.call(P.address(P.find(FF3 + '::AddConditionExection')[0]), me, u, t, spell['kind'], spell['base'], spell['level'], spell['condition'], spell['knowledge'], spell['id'], 0))


def ff3_steal_case(seed):
    r = random.Random(seed); return r.choice((1, 30, 31, 70, 71, 98, 99, r.randint(1, 99))), {'MONSTER_STEAL_RATE_%d' % k: r.choice((0, 12, r.randint(0, 60))) for k in (1, 2, 3, 4)}


def ff3_steal_run(w, case, chance):
    level, tops = case; me = ff3_start(w, case, chance); P = w.P
    out = w.call(P.address(P.find(FF3 + '::StealExecution')[0]), me, w.new('Last.Data.PlayerCharacterParameter', ConfirmedConditionList=[]), level, 0)
    return signed(out), signed(out >> 32)


def ff3_throw_case(seed):
    r = random.Random(seed); return r.choice((1, 21, 22, 99, r.randint(1, 99))), r.choice((0, 1, r.randint(0, 255))), {}


def ff3_throw_run(w, case, chance):
    level, attack, tops = case; me = ff3_start(w, case, chance); P = w.P; u, t = ff3_pair(w, {}, {})
    out = w.call(P.address(P.find(FF3 + '::ThrowExecution')[0]), me, u, t, level, attack, 0)
    return signed(out), signed(out >> 32)


def ff3_adds_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    return {'adds': pick(0, 7, 8, 9, 10), 'monster': r.random() < .8}, {'magic evasion': pick(0, 50, 100, r.randint(0, 130)), 'party': r.random() < .7, 'withstands': {k: r.randint(0, 2) for k in r.sample([0, 7, 8, 9, 10], r.randint(0, 4))}}, pick(0, 0, 1, r.randint(0, 999)), {}


def ff3_adds_run(w, case, chance):
    user, target, damage, tops = case; me = ff3_start(w, case, chance); P = w.P; u, t = ff3_pair(w, user, target)
    w.set(u, 'BaseAdditionalAttack', user['adds']); w.set(t, 'ConfirmedAbilityEvasionRate', target['magic evasion']); w.set(t, 'ConfirmedResistanceCondtionList', dict(target['withstands']))
    return bool(w.call(P.address(P.find(FF3 + '::AdditionalAttack')[0]), me, u, t, damage, 0) & 0xFF)


def ff3_word_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    attack = r.randint(0, 255)
    user = {'hp': r.randint(0, 9999), 'intelligence': r.randint(0, 99), 'spirit': r.randint(0, 99), 'attack': attack, 'weapon attack': pick(0, r.randint(0, attack)), 'row': pick(1, 2),
            'conditions': r.choices([ACCUMULATE, 9, 401, 406], k=pick(0, 0, 1, 2, 3))}
    target = {'max hp': r.randint(1, 9999), 'magic defense': pick(0, r.randint(0, 250)), 'defense': pick(0, r.randint(0, 250)), 'party': r.random() < .3, 'conditions': r.sample([1, 9, 401], pick(0, 0, 1))}
    target['withstands'] = {k: r.randint(0, 2) for k in r.sample([6, 7, 8, 9, 12], r.randint(0, 3))}
    return user, target, {'word': pick('SELF_DESTRUCT', 'ESCAPEC', 'INVINCIBLE', 'SG_HEAL', 'TERRIAN', 'TERRIAN', 'KICK', 'KICK', 'None', 'NOTHING', 'RAND_CONDITION', 'RAND_CONDITION', 'RAND_CONDITION'),
                          'accuracy': pick(0, 50, 100, r.randint(0, 100)), 'group': [(c, pick(1, 10, r.randint(1, 60))) for c in r.sample([6, 7, 8, 9, 12], r.randint(1, 5))], 'base': r.randint(0, 200), 'level': pick(1, 10, 11, 99, r.randint(1, 99)),
                          'value': r.randint(0, 120), 'over': r.randint(0, 9), 'under': r.randint(1, 9), 'divisor': r.randint(1, 9)}, {}


def ff3_word_run(w, case, chance):
    user, target, spell, tops = case; me = ff3_start(w, case, chance); P = w.P; u, t = ff3_pair(w, user, target); M = 'Last.Data.Master.'
    w.set(u, 'currentHP', user['hp']); w.set(u, 'ConfirmedAttack', user['attack']); w.set(u, 'EquipAttack', user['weapon attack']); w.set(t, 'ConfirmedMaxHp', target['max hp']); w.set(t, 'ConfirmedAbilityDefense', target['magic defense']); w.set(t, 'ConfirmedDefense', target['defense'])
    type(w).own(w, '<PrivateImplementationDetails>::ComputeStringHash'); w.rule('UnityEngine.Debug::LogError', 0)
    ability = w.new(M + 'Ability', Id=77, ProcessProg=spell['word'], StandardValue=spell['value'], DataA=spell['over'], DataB=spell['under'], AccuracyRate=spell['accuracy'], TypeId=3, AbilityLv=1)
    w.set(t, 'ConfirmedResistanceCondtionList', dict(target['withstands']))
    w.rule('Last.Systems.GroupMasterUtility::GetRecords', lambda w, n: w.list([w.new(M + 'ConditionGroup', 0x40, GroupId=spell['divisor'], ConditionId=c, InvocationRate=rate, TypeId=1) for c, rate in spell['group']]))
    w.rule(M + 'MasterManager::GetData', lambda w, n: w.new(M + 'Condition', 0x40, Id=signed(w.arg(1)), ConditionType=signed(w.arg(1))))
    out = w.room(0x40)
    w.call(P.address(P.find(FF3 + '::UniqueExection')[0]), out, me, u, t, ability, spell['level'], spell['divisor'], user['row'], spell['base'], 0)
    laid = w.things.get(w.u64(out + 0x10)); return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8)), [x.facts['Id'] for x in (laid.facts['items'] if laid else [])]


def ff3_weapon(r, kind='plain'):
    out = {'kind': 2 if kind == 'bare' else 1, 'category': {'bare': 43, 'bow': 12, 'arrow': 13, 'harp': 16}.get(kind, r.choice((1, 2, 5, 10))), 'attack': r.randint(0, 150), 'back': r.random() < .2}
    if r.random() < .4: out['suits'] = r.sample(range(1, 9), r.randint(1, 3))
    if r.random() < .4: out['adds'] = r.sample(range(1, 9), r.randint(1, 3))
    return out


def ff3_attack_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); plain = r.random() < .3      # three cases in ten without the finer points
    user = {'agility': pick(r.randint(0, 99), r.randint(70, 99)), 'level': r.randint(1, 99), 'attack': r.randint(0, 255), 'critical': pick(0, r.randint(0, 30)), 'intelligence': r.randint(0, 99), 'spirit': r.randint(0, 99),
            'weight': pick(0, 0, r.randint(0, 40)), 'accuracy': pick(0, r.randint(0, 100)), 'power': r.randint(0, 99), 'job': pick(5, 5, 1, 4, 9, 10), 'row': 1}
    target = {'agility': r.randint(0, 99), 'evasion': pick(0, 0, r.randint(0, 60)), 'vitality': r.randint(0, 60), 'defense': r.randint(0, 60), 'spirit': r.randint(0, 99), 'magic defense': r.randint(0, 60),
              'party': r.random() < .4, 'job level': r.randint(1, 99), 'elements': {}, 'row': 1}
    hands = pick(('plain', None), (None, 'plain'), ('plain', 'plain'), ('plain', 'plain'), ('plain', 'bare'), ('bare', 'plain'), (None, None), ('bare', 'bare'), (None, 'bare'), ('bare', None),
                 ('harp', None), (None, 'harp'), ('harp', 'bare'), ('bow', 'arrow'), ('arrow', 'bow'), ('bow', None), ('bow', 'bare'), ('plain', 'arrow'), ('harp', 'plain'))
    if r.random() < .15: user['monster'] = True; user['two heads'] = r.random() < .3; hands = pick((None, None), ('plain', None))
    blow = {'kind': 3, 'element': 0, 'level': r.randint(1, 99), 'skills': (r.randint(1, 99), r.randint(1, 99)), 'right': hands[0] and ff3_weapon(r, hands[0]), 'left': hands[1] and ff3_weapon(r, hands[1])}
    if not plain:
        blow['kind'] = pick(3, 3, 3, JUMPS, KICKS, SWEEPS, BARRAGE); blow['element'] = pick(0, r.randint(1, 8)); user['row'] = pick(1, 1, 2); target['row'] = pick(1, 1, 2)
        target['elements'] = {e: r.randint(0, 5) for e in r.sample(range(1, 9), r.randint(0, 8))}; user['brings'] = r.sample(range(1, 9), pick(0, 0, 1, 2))
        user['conditions'] = r.choices([BLIND, 401, WARRIOR, ACCUMULATE, ACCUMULATE, 406], k=pick(0, 0, 1, 2)); target['conditions'] = r.sample([DEFEND, BLIND, 402, KNIGHT_DEFENDS, 406], pick(0, 0, 1, 2))
        if r.random() < .03: target['immune'] = True
    return user, target, blow, {}


def ff3_attack_run(w, case, chance):
    user, target, blow, tops = case; me = ff3_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'; B = 'Last.Battle.'; u, t = ff3_pair(w, user, target)
    for k, v in (('ConfirmedAttack', user['attack']), ('ConfirmedCriticalRate', user['critical']), ('ConfirmedWeight', user['weight']), ('EquipAccuracyRate', user['accuracy']), ('ConfirmedActiveAttributeList', list(user.get('brings', ()))), ('BaseAdditionalAttack', 0)): w.set(u, k, v)
    for k, v in (('ConfirmedEvasionRate', target['evasion']), ('ConfirmedDefense', target['defense']), ('ConfirmedAbilityDefense', target['magic defense']), ('ConfirmedResistanceAttributeList', dict(target['elements'])), ('ConfirmedResistanceCondtionList', {}), ('ConfirmedRaceList', [])): w.set(t, k, v)
    for who in (u, t):                                                 # what the routine reads and the rule does not need
        for k in ('AccuracyRate', 'Power', 'Vitality', 'Agility', 'Level', 'Spirit', 'Intelligence', 'MaxHp', 'Luck', 'AccuracyCount', 'EvasionCount', 'AttackSpeed', 'DefenseCount', 'Magic', 'Attack', 'Defense', 'Weight', 'CriticalRate', 'EvasionRate', 'DamageDiemeter'):
            if 'Confirmed' + k not in who.facts: w.set(who, 'Confirmed' + k, 0)
    for name in ('AdditionalAttack', 'AdditionalCondition'): w.disown(FF3 + '::' + name)
    w.rule(FF3 + '::AdditionalAttack', False); w.rule(FF3 + '::AdditionalCondition', 0)

    def six(w, n):                                                     # the answer of six parts is written where the first argument points; three parts arrive on the stack
        at, sp = w.arg(0), w.reg('rsp'); w.write(at, struct.pack('<iii', signed(w.arg(1)), signed(w.arg(2)), signed(w.arg(3))))
        w.write(at + 0x10, struct.pack('<Q', w.u64(sp + 0x28))); w.write(at + 0x18, bytes([w.u64(sp + 0x30) & 1, w.u64(sp + 0x38) & 1])); return 0
    w.rule('System.ValueTuple`6::.ctor', six)
    w.rule(B + 'BattleUtility::HavePhysicalInvalidationCondition', bool(target.get('immune')))
    enemy = w.new(B + 'BattleEnemyData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=u), GetMonster=w.new(M + 'Monster', Id=222 if user.get('two heads') else 5))
    w.rule(B + 'BattlePlugManager::GetEnemyUnits', lambda w, n: w.list([enemy]))
    rows = {}

    def group(kinds):                                                  # elements of a weapon as rows of attribute_group
        if not kinds: return 0
        g = 100 + len(rows)
        for e in kinds: k = len(rows) + 1; rows[k] = w.new(M + 'AttributeGroup', 0x40, Id=k, GroupId=g, AttributeId=e, TypeId=0)
        return g

    def hand(x):
        if x is None: return 0
        return w.new(M + 'Weapon', 0x40, Id=5, TypeId=x['kind'], CategoryType=x['category'], Attack=x['attack'], BackFlag=int(x['back']), WeakAttribute=group(x.get('suits')), AttributeGroupId=group(x.get('adds')), AttributeId=0, EffectiveSpecies=0, AdditionalConditionGroupId=0)
    right, left = hand(blow['right']), hand(blow['left'])
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.pointer(dict(rows)) if P.instance(w.tags[w.arg(1)][1])[2][-1] == M + 'AttributeGroup' else w.wide([]))
    w.rule(M + 'MasterManager::GetData', lambda w, n: next(iter(rows.values()), 0))
    ability = w.new(M + 'Ability', Id=77, TypeId=blow['kind'], AttributeId=blow['element'], SystemId=1)
    out = w.room(0x40)
    w.call(P.address(P.find(FF3 + '::PhysicalExecution')[0]), out, me, u, t, ability, blow['level'], target['job level'], blow['skills'][0], blow['skills'][1], 1, right, left, user['row'], target['row'], user['job'], 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8)), bool(w.read(out + 0x18, 1)[0]), bool(w.read(out + 0x19, 1)[0])


def ff3_weapons_add_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); all_ = [7, 8, 9, 10, 12, 14, 15]
    group = lambda: pick(None, [], [(c, pick(0, 30, 50, 99, 100, r.randint(0, 100))) for c in r.sample(all_, r.randint(1, 3))], [(pick(*all_), pick(50, 60, 100))])
    return {'conditions': r.sample(all_, pick(0, 0, 1, 3)), 'withstands': {c: r.randint(0, 2) for c in r.sample(all_, pick(0, 0, 1, 3))}, 'party': r.random() < .5}, (group(), group()), {}


def ff3_weapons_add_run(w, case, chance):
    target, weapons, tops = case; me = ff3_start(w, case, chance); P = w.P; D = 'Last.Data.'; M = D + 'Master.'
    table = {c: w.new(M + 'Condition', 0x40, Id=c, ConditionType=c) for c in (7, 8, 9, 10, 12, 14, 15)}; rows = {}; hands = []; laid = []; flags = []
    for g, group in enumerate(weapons, 5):
        for c, rate in group or (): rows[len(rows) + 1] = w.new(M + 'ConditionGroup', 0x40, Id=len(rows) + 1, GroupId=g, ConditionId=c, InvocationRate=rate, TypeId=1)
        hands.append(0 if group is None else w.new(M + 'Weapon', 0x40, Id=g, AdditionalConditionGroupId=g if group else 0))
    t = w.new(D + ('PlayerCharacterParameter' if target['party'] else 'EnemyCharacterParameter'), ConfirmedConditionList=[table[c] for c in target['conditions']], ConfirmedResistanceCondtionList=dict(target['withstands']))
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.pointer(dict(rows))); w.rule(M + 'MasterManager::GetData', lambda w, n: (rows if P.instance(w.tags[w.arg(2)][1])[2][-1] == M + 'ConditionGroup' else table)[signed(w.arg(1))])
    w.disown(FF3 + '::SetTargetAdditionalConditionFlag'); w.rule(FF3 + '::SetTargetAdditionalConditionFlag', lambda w, n: flags.append(bool(w.arg(2) & 0xFF)) or 0)
    w.rule('Last.Battle.BattleUtility::AddCondition', lambda w, n: laid.append(signed(w.arg(1))) or 0)
    w.call(P.address(P.find(FF3 + '::AdditionalCondition')[0]), me, *hands, t, 0)
    return laid, flags[-1]


FF4 = 'Last.Battle.ClacExecuteFF4'                                        # as the makers write it


def ff4_start(w, case, chance):
    P = w.P; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **case[-1]); D = 'Last.Data.'
    w.plug = w.new('Last.Battle.BattlePlugManager')
    w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new(D + 'Master.MasterManager'))
    w.rule('System.Object::GetType', lambda w, n: w.new('System.RuntimeType', of=w.things[w.arg(0)].kind)); w.rule('System.Type::Equals', lambda w, n: w.things[w.arg(0)].facts['of'] == w.things[w.arg(1)].facts['of'])
    w.four = w.room(0x40)

    def four(w, n):                                                    # the answer of four parts is written where the first argument points; the fourth arrives on the stack
        at, sp = w.arg(0), w.reg('rsp'); w.write(at, struct.pack('<iii', signed(w.arg(1)), signed(w.arg(2)), signed(w.arg(3)))); w.write(at + 0x10, struct.pack('<Q', w.u64(sp + 0x28))); return 0
    w.rule('System.ValueTuple`4::.ctor', four)
    return w.new(FF4)


def ff4_pair(w, user, target):
    """Caster and target as the program keeps them, with every number that the case names."""
    D = 'Last.Data.'; names = {'magic': 'Magic', 'spirit': 'Spirit', 'intelligence': 'Intelligence', 'level': 'Level', 'attack': 'Attack', 'defense': 'Defense', 'agility': 'Agility', 'weight': 'Weight', 'meter': 'DamageDiemeter',
                               'magic evasion': 'AbilityEvasionRate', 'magic defense': 'AbilityDefense', 'dodges': 'MagicDefenseCount', 'max hp': 'MaxHp', 'power': 'Power', 'evasion': 'EvasionRate', 'evasions': 'DefenseCount', 'accuracy': 'AccuracyRate', 'swings': 'AttackSpeed'}
    facts = lambda who: {'Confirmed' + names[k]: v for k, v in who.items() if k in names}
    u = w.new(D + ('EnemyCharacterParameter' if user.get('monster') else 'PlayerCharacterParameter'), ConfirmedConditionList=ff3_conditions(w, user.get('conditions', [])), **facts(user))
    bears = ff3_conditions(w, target.get('conditions', []))
    t = w.new(D + ('PlayerCharacterParameter' if target.get('party') else 'EnemyCharacterParameter'), ConfirmedConditionList=bears, CurrentConditionList=bears, ConfirmedResistanceAttributeList=dict(target.get('elements', {})), ConfirmedResistanceCondtionList=dict(target.get('withstands', {})), **facts(target))
    return u, t


def ff4_magic_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    user = {'magic': r.randint(0, 99), 'spirit': r.randint(0, 99), 'intelligence': r.randint(0, 99), 'conditions': r.sample([BLIND, 401, 402, STRUCK_ALWAYS, PAIRED, 12], pick(0, 0, 0, 1, 2)), 'partners': [r.randint(0, 99) for _ in range(pick(0, 1, 1, 2))]}
    if r.random() < .4: user['monster'] = True
    target = {'party': r.random() < .5, 'magic evasion': pick(0, 20, 60, r.randint(0, 99)), 'magic defense': pick(0, r.randint(0, 60), r.randint(0, 250)), 'dodges': r.randint(0, 9), 'conditions': r.sample([BLIND, 401, 402, 403, NEVER_DODGED, 12], pick(0, 0, 0, 1, 2)),
              'elements': {e: pick(0, 1, 2, 3, 4, 5, 401, 402, 403) for e in r.sample(range(1, 9), r.randint(0, 6))}}
    if r.random() < .03: target['immune'] = True
    spell = {'base': pick(0, 1, 10, r.randint(0, 200), r.randint(0, 2000)), 'accuracy': pick(0, 50, 100, r.randint(0, 255)), 'element': pick(0, 0, r.randint(1, 8), r.randint(1, 8)), 'kind': pick(1, 2, 2, 3, SUMMON, TWIN), 'targets': pick(1, 1, 2, 3, r.randint(1, 8)), 'reach': pick(0, 1, 2, 3, 4, 5), 'fix': pick(0, 0, 0, 0, 1, 2)}
    for k, p in (('user leads', .15), ('target leads', .15), ('item', .15), ('worn', .1)):
        if r.random() < p: spell[k] = True
    return user, target, spell, {}


def ff4_magic_run(w, case, chance, name='MagicExecution'):
    user, target, spell, tops = case; me = ff4_start(w, case, chance); P = w.P; B = 'Last.Battle.'; u, t = ff4_pair(w, user, target); flag = lambda k: bool(spell.get(k))
    w.rule(B + 'BattleUtility::HaveMagicalInvalidationCondition', bool(target.get('immune')))
    unit = lambda who: w.new('BattlePlayerData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=who))
    others = [w.new('Last.Data.PlayerCharacterParameter', ConfirmedConditionList=ff3_conditions(w, [PAIRED]), ConfirmedIntelligence=v) for v in user['partners']] + [w.new('Last.Data.PlayerCharacterParameter', ConfirmedConditionList=[], ConfirmedIntelligence=77)]
    w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, n: w.list([unit(x) for x in ([] if user.get('monster') else [u]) + others]))
    values = [spell['base'], *([0] if name[0] == 'R' else []), spell['accuracy'], spell['element'], spell['kind'], 1, flag('user leads'), flag('target leads'), flag('item'), flag('worn'), spell['targets'], spell['reach'], spell['fix'], *([] if name[0] == 'R' else [0]), 0]
    out = w.room(0x40); w.call(P.address(P.find(FF4 + '::' + name)[0]), out, me, u, t, *values)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def ff4_condition_case(seed):
    user, target, spell, tops = ff4_magic_case(seed); target.pop('immune', None); del target['magic defense'], target['dodges'], target['elements'], user['partners']
    return user, target, {k: v for k, v in spell.items() if k in ('accuracy', 'kind', 'user leads', 'target leads', 'item', 'worn')}, tops


def ff4_condition_run(w, case, chance):
    user, target, spell, tops = case; me = ff4_start(w, case, chance); P = w.P; u, t = ff4_pair(w, user, target); flag = lambda k: bool(spell.get(k))
    return signed(w.call(P.address(P.find(FF4 + '::AddConditionExection')[0]), me, u, t, spell['accuracy'], 0, spell['kind'], 1, flag('user leads'), flag('target leads'), flag('item'), flag('worn'), 0))


def ff4_adds_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    return {'adds': pick(0, 7, 8, 9, 10)}, {'magic defense': pick(0, 50, 100, r.randint(0, 130)), 'party': r.random() < .7, 'withstands': {k: r.randint(0, 2) for k in r.sample([0, 7, 8, 9, 10], r.randint(0, 4))}}, pick(0, 0, 1, r.randint(0, 999)), {}


def ff4_adds_run(w, case, chance):
    user, target, damage, tops = case; me = ff4_start(w, case, chance); P = w.P; u, t = ff4_pair(w, dict(user, monster=True), target); w.set(u, 'BaseAdditionalAttack', user['adds'])
    return bool(w.call(P.address(P.find(FF4 + '::AdditionalAttack')[0]), me, u, t, damage, 0) & 0xFF)


def ff4_throw_case(seed): r = random.Random(seed); return r.choice((1, 99, r.randint(1, 99))), r.choice((0, 1, r.randint(0, 255))), {}


def ff4_throw_run(w, case, chance):
    level, attack, tops = case; me = ff4_start(w, case, chance); P = w.P; u, t = ff4_pair(w, {'level': level}, {})
    return signed(w.call(P.address(P.find(FF4 + '::ThrowExecution')[0]), me, u, t, attack, 0))


def ff4_steal_case(seed):
    r = random.Random(seed); level = r.randint(1, 99); near = level + r.randint(-20, 20)
    return level, r.choice((max(1, near), max(1, near), r.randint(1, 99))), r.choice((1, 511, 512, 4096, 8192, r.randint(1, 9999))), {'MONSTER_STEAL_RATE_%d' % k: r.randint(1, 80) for k in (1, 2, 3)}


def ff4_steal_run(w, case, chance):
    level, theirs, highest, tops = case; me = ff4_start(w, case, chance); P = w.P; u, t = ff4_pair(w, {'level': level, 'max hp': highest}, {'level': theirs, 'max hp': 9999})
    type(w).own(w, 'CommonUtility::GetRandWeight')
    w.rule('System.ValueTuple`3::.ctor', lambda w, n: w.write(w.arg(0), struct.pack('<iii', signed(w.arg(1)), signed(w.arg(2)), signed(w.arg(3)))) or 0)
    out = w.room(0x40); w.call(P.address(P.find(FF4 + '::StealExecution')[0]), out, me, u, t, 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def ff4_word_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v)
    ids = r.sample([5, 6, 7, 8, 9, 10, 11, 12], r.randint(0, 5))
    return ({'attack': pick(0, 1, r.randint(0, 255)), 'meter': pick(0, 1, 2, 2, r.randint(0, 9))}, {'defense': pick(0, r.randint(0, 100)), 'party': r.random() < .4, 'conditions': r.sample([DOWN, 7, 9], pick(0, 0, 1, 2)), 'withstands': {k: r.randint(0, 2) for k in r.sample([5, 6, 7, 8, 9, 10, 11, 12], r.randint(0, 6))}},
            {'word': pick('KICK', 'KICK', 'KICK', 'RAND_CONDITION', 'RAND_CONDITION', 'RAND_CONDITION', 'COVER', 'COVER', 'BLACK_HOLE', 'ENEMY_ARISE', 'NOTHING_OF_THE_KIND'), 'group': [(k, r.randint(1, 60)) for k in ids], 'laid': r.randint(20, 30)}, {})


def ff4_unique(w, me, u, t, word, *values):
    type(w).own(w, '<PrivateImplementationDetails>::ComputeStringHash'); w.rule('UnityEngine.Debug::LogError', 0)
    out = w.room(0x40); w.call(w.P.address(w.P.find(FF4 + '::UniqueExection')[0]), out, me, u, t, w.text(word), *values, 0); return out


def ff4_word_run(w, case, chance):
    user, target, move, tops = case; me = ff4_start(w, case, chance); M = 'Last.Data.Master.'; B = 'Last.Battle.'; u, t = ff4_pair(w, user, target)
    w.rule(M + 'MasterManager::GetData', lambda w, n: w.new(M + 'Condition', 0x40, Id=signed(w.arg(1))))
    w.rule('Last.Systems.GroupMasterUtility::GetRecords', lambda w, n: w.list([w.new(M + 'ConditionGroup', ConditionId=k, InvocationRate=v) for k, v in move['group']]))
    w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, n: w.list([w.new('BattlePlayerData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=t))]))
    w.rule(B + 'BattleUtility::CheckHaveCondition', lambda w, n: w.arg(1) in target['conditions']); w.rule(B + 'BattleConditionController::InterruptAddCondition', 0); w.set(w.plug, 'BattleConditionController', w.new(B + 'BattleConditionController'))
    out = ff4_unique(w, me, u, t, move['word'], 40, move['laid'], 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8)), [w.things[int(c)].facts['Id'] for c in w.items(w.u64(out + 0x10))]


def ff4_together_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); kinds = r.sample([1, 2, 3, 4], r.randint(1, 3))
    group = [(100 + k, r.choice(kinds), r.randint(1, 60)) for k in range(pick(0, 1, 2, 3, 6))]
    mine = r.sample([PAIRED, 7, 9, 21, 22], r.randint(0, 4))
    return {'conditions': mine}, [{'paired': PAIRED in mine if k == 0 else r.random() < .7, 'mp': r.randint(0, 99)} for k in range(r.randint(1, 5))], {'free': r.random() < .9, 'group': group, 'needs': {k: r.sample([PAIRED, 7, 9, 21, 22], r.randint(1, 2)) for k in kinds}, 'costs': {100 + k: pick(0, 5, r.randint(0, 60)) for k in range(6)}, 'else': 221}, {}


def ff4_together_run(w, case, chance):
    user, party, move, tops = case; me = ff4_start(w, case, chance); M = 'Last.Data.Master.'; B = 'Last.Battle.'; u, t = ff4_pair(w, user, {}); w.begun = 0
    unit = lambda who: w.new('BattlePlayerData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=who))
    w.set(u, 'currentMP', party[0]['mp']); others = [u] + [w.new('Last.Data.PlayerCharacterParameter', ConfirmedConditionList=ff3_conditions(w, [PAIRED] if p['paired'] else [9]), currentMP=p['mp']) for p in party[1:]]
    foe = w.list([w.new(B + 'BattleEnemyData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=t))]); w.rule('Last.Systems.ConditionUtility::IsAttackTargetByUnit', True)
    w.set(w.plug, 'BattleStatusControl', w.new(B + 'BattleStatusControl', BattleStatusControlInfo=w.new(B + 'BattleStatusControlInfo', battleEnemyDatas=foe))); w.set(w.plug, 'BattleActExection', w.new(B + 'BattleActExection'))
    w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, n: w.list([unit(x) for x in others]))
    w.rule(B + 'BattleActExection::IsStackActInterruptByUnit', not move['free'])
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.pointer({k + 1: w.new(M + 'AbilityRandomGroup', GroupId=g, AbilityId=a, InvocationRate=v, ConditionGroupId=c) for k, (g, a, c, v) in enumerate([(40, *row) for row in [(a, c, v) for a, c, v in move['group']]] + [(41, 150, 1, 50)])}))
    w.rule('Last.Systems.GroupMasterUtility::GetConditions', lambda w, n: w.list(move['needs'].get(signed(w.arg(0)), [])))
    w.rule(M + 'MasterManager::GetData', lambda w, n: w.new(M + 'Ability', Id=signed(w.arg(1)), AbilityLv=0, UseValue=move['costs'].get(signed(w.arg(1)), 0)) if signed(w.arg(1)) else 0)
    def begins(w, n): w.begun = w.things[int(w.items(w.u64(w.reg('rsp') + 0x28))[0])].facts['Id']; return 0
    w.rule(B + 'BattleActData::.ctor', begins); w.rule(B + 'BattleActExection::SetBattleActData', 0)
    ff4_unique(w, me, u, t, 'PAIR_SKILL_RAND', 40, move['else'], 0)
    return w.begun


def ff4_attack_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, p: r.sample(pool, pick(*p))
    monster = r.random() < .4
    weapon = lambda: None if r.random() < .35 else {'attack': pick(0, r.randint(0, 120)), 'elements': some(list(range(1, 9)), (0, 0, 1, 2)), 'races': some(list(range(1, 9)), (0, 0, 1, 2)), 'adds': [(k, r.randint(0, 100)) for k in some([5, 6, 7, 8, 9, 10, 11, 12], (0, 0, 1, 2, 3))]}
    user = {'attack': pick(0, 1, r.randint(0, 120), r.randint(0, 255), r.randint(0, 700)), 'accuracy': pick(99, 60, r.randint(0, 120), r.randint(0, 900)), 'critical': pick(0, 5, 20, 50, r.randint(0, 99)), 'tries': pick(0, 1, 2, 5, r.randint(0, 16)), 'luck': r.randint(0, 99),
            'conditions': some([BLIND, CHILD, FROG, CURSE, BERSERK, ACCUMULATE, STRUCK_ALWAYS, 12], (0, 0, 0, 1, 1, 2)), 'elements': some(list(range(1, 9)), (0, 1, 2)), 'races': some(list(range(1, 9)), (0, 0, 1, 2)), 'weapons': [None, None] if monster else [weapon(), weapon()], 'armors': [None if r.random() < .5 else {'defense': r.randint(0, 40)} for _ in range(5)], 'hold': '' if monster else pick('', '', 'two', 'bow')}
    if monster: user['monster'] = True
    target = {'party': r.random() < .5, 'hp': r.randint(1, 9999), 'defense': pick(0, r.randint(0, 80), r.randint(0, 255)), 'dodges': pick(0, 1, r.randint(0, 9)), 'evasion': pick(0, 20, r.randint(0, 99)), 'conditions': some([DEFEND, BLIND, CHILD, FROG, CURSE, ACCUMULATE, NEVER_DODGED, 12], (0, 0, 0, 1, 1, 2)),
              'elements': {e: pick(0, 1, 2, 3, 4, 401, 402, 403) for e in some(list(range(1, 9)), (0, 2, 4))}, 'races': some(list(range(1, 9)), (0, 0, 1, 2)), 'withstands': {k: r.randint(0, 2) for k in some([5, 6, 7, 8, 9, 10, 11, 12], (0, 0, 2, 4))}}
    if r.random() < .03: target['immune'] = True
    blow = {k: r.random() < p for k, p in (('rear', .3), ('their rear', .3), ('leads', .2), ('their lead', .2), ('jumps', .15), ('bangles', .4), ('their bangles', .4), ('reaches', .2))}; blow.update(kind=pick(0, 0, 0, 0, 3, AIMED, DARKNESS), chance=pick(0, 0, 0, r.randint(1, 400)))
    return user, target, blow, {}


def ff4_attack_run(w, case, chance):
    user, target, blow, tops = case; me = ff4_start(w, case, chance); P = w.P; M = 'Last.Data.Master.'; B = 'Last.Battle.'; S = 'Last.Systems.GroupMasterUtility::'
    names = {'critical': 'CriticalRate', 'luck': 'Luck', 'accuracy': 'AccuracyRate', 'tries': 'DamageDiemeter', 'evasion': 'EvasionRate', 'dodges': 'DefenseCount'}; extra = lambda who: {'Confirmed' + names[k]: v for k, v in who.items() if k in names}
    u, t = ff4_pair(w, dict(monster=user.get('monster'), attack=user['attack'], conditions=user['conditions']), {k: v for k, v in target.items() if k in ('party', 'defense', 'conditions', 'elements', 'withstands')})
    for th, who in ((u, user), (t, target)):
        for k, v in extra(who).items(): w.set(th, k, v)
    w.set(u, 'ConfirmedActiveAttributeList', w.list(user['elements'], 4)); w.set(u, 'ConfirmedRaceList', w.list(user['races'], 4)); w.set(t, 'ConfirmedRaceList', w.list(target['races'], 4)); w.set(t, 'BaseRaceList', w.list(target['races'][:1], 4)); w.set(t, 'TemporaryRaceList', w.list(target['races'][1:], 4)); w.set(t, 'currentHP', target['hp'])
    w.rule(B + 'BattleUtility::HavePhysicalInvalidationCondition', bool(target.get('immune')))
    groups = {}
    def group(kind, v): groups[len(groups) + 1] = v; return len(groups) if v else 0
    arms = [w.new(M + 'Weapon', Attack=x['attack'], WeakAttribute=group('e', x['elements']), EffectiveSpecies=group('r', x['races']), AdditionalConditionGroupId=group('c', x['adds'])) if x else 0 for x in user['weapons']]
    worn = [w.new(M + 'Armor', Defense=x['defense']) if x else 0 for x in user['armors']]
    of = lambda w, n: w.list(groups.get(signed(w.arg(0)), []), 4)
    w.rule(S + 'GetActiveAttributeList', of); w.rule(S + 'GetRaceList', of); w.rule(S + 'GetRecords', lambda w, n: w.list([w.new(M + 'ConditionGroup', ConditionId=k, InvocationRate=v) for k, v in groups[signed(w.arg(0))]]))
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.pointer({k: w.new(M + 'Condition', 0x40, Id=k, ConditionType=k) for k in range(1, 13)}))
    U = 'Last.Data.User.OwnedCharacterData'; data = 0 if user.get('monster') else w.new(U); w.rule(U + '::get_HasTwoSwordStyle', user['hold'] == 'two'); w.rule(B + 'BattleProvider::IsBowAndArrow', user['hold'] == 'bow'); w.rule(U + '::GetDominantArm', 1)
    array = lambda items: w.u64(w.list(items, 8).at + 0x10); out = w.room(0x40)
    w.call(P.address(P.find(FF4 + '::PhysicalExecution')[0]), out, me, u, t, data, array(arms), array(worn), 1 + blow['rear'], 1 + blow['their rear'], blow['leads'], blow['their lead'], blow['jumps'], blow['bangles'], blow['their bangles'], blow['kind'], blow['reaches'], blow['chance'], 0)
    return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8)), [w.things[int(c)].facts['Id'] for c in w.items(w.u64(out + 0x10))]


RULES = {4: [(title, FF4 + '::' + name, (FF4 + '::*', FF4 + '/<>c::*', FF4 + '/<>c__DisplayClass*'), rule, case, run, model) for title, name, rule, case, run, model in (
             ('one attack with weapons', 'PhysicalExecution', ff4_attack, ff4_attack_case, ff4_attack_run, lambda K, c, d: ff4_attack(limits(K, c[3]), *c[:3], d)),
             ('the damage of a spell', 'MagicExecution', ff4_magic, ff4_magic_case, ff4_magic_run, lambda K, c, d: ff4_magic(limits(K, c[3]), *c[:3], d)),
             ('whether a spell lays its condition', 'AddConditionExection', ff4_condition, ff4_condition_case, ff4_condition_run, lambda K, c, d: ff4_condition(limits(K, c[3]), *c[:3], d)),
             ('whether a monster\'s blow lays its condition', 'AdditionalAttack', ff4_adds, ff4_adds_case, ff4_adds_run, lambda K, c, d: ff4_adds(limits(K, c[3]), *c[:3], d)),
             ('Steal', 'StealExecution', ff4_steal, ff4_steal_case, ff4_steal_run, lambda K, c, d: ff4_steal(limits(K, c[3]), *c[:3], d)),
             ('the moves with a rule of their own', 'UniqueExection', ff4_word, ff4_word_case, ff4_word_run, lambda K, c, d: ff4_word(limits(K, c[3]), *c[:3], d)),
             ('which spell two cast together', 'UniqueExection', ff4_together, ff4_together_case, ff4_together_run, lambda K, c, d: ff4_together(limits(K, c[3]), *c[:3], d)),
             ('the damage of a thrown thing', 'ThrowExecution', ff4_throw, ff4_throw_case, ff4_throw_run, lambda K, c, d: ff4_throw(limits(K, c[2]), *c[:2], d)))],
         3: [('the conditions that weapons add', FF3 + '::AdditionalCondition', (FF3 + '::*', FF3 + '/<>c::*', FF3 + '/<>c__DisplayClass40_0::*'), ff3_weapons_add, ff3_weapons_add_case, ff3_weapons_add_run, lambda K, c, d: ff3_weapons_add(limits(K, c[2]), *c[:2], d)),
             ('one attack with weapons', FF3 + '::PhysicalExecution', (FF3 + '::*', FF3 + '/<>c::*', FF3 + '/<>c__DisplayClass30_0::*', FF3 + '/<>c__DisplayClass46_0::*', FF3 + '/<>c__DisplayClass56_0::*', FF3 + '/<>c__DisplayClass59_0::*'), ff3_attack, ff3_attack_case, ff3_attack_run, lambda K, c, d: ff3_attack(limits(K, c[3]), *c[:3], d)),
             ('the abilities told by a word', FF3 + '::UniqueExection', (FF3 + '::*', FF3 + '/<>c::*'), ff3_word, ff3_word_case, ff3_word_run, lambda K, c, d: ff3_word(limits(K, c[3]), *c[:3], d)),
             ('whether a monster\'s blow lays its condition', FF3 + '::AdditionalAttack', (FF3 + '::*', FF3 + '/<>c::*', FF3 + '/<>c__DisplayClass39_0::*'), ff3_adds, ff3_adds_case, ff3_adds_run, lambda K, c, d: ff3_adds(limits(K, c[3]), *c[:3], d)),
             ('the damage of a thrown weapon', FF3 + '::ThrowExecution', (FF3 + '::*', FF3 + '/<>c::*'), ff3_throw, ff3_throw_case, ff3_throw_run, lambda K, c, d: ff3_throw(limits(K, c[2]), *c[:2], d)),
             ('which thing a thief takes', FF3 + '::StealExecution', (FF3 + '::*', FF3 + '/<>c::*'), ff3_steal, ff3_steal_case, ff3_steal_run, lambda K, c, d: ff3_steal(limits(K, c[1]), c[0], d)),
             ('whether a spell lays its condition', FF3 + '::AddConditionExection', (FF3 + '::*', FF3 + '/<>c::*'), ff3_condition, ff3_condition_case, ff3_condition_run, lambda K, c, d: ff3_condition(limits(K, c[3]), *c[:3], d)),
             ('the damage of a spell', FF3 + '::MagicExecution', (FF3 + '::*', FF3 + '/<>c::*'), ff3_magic, ff3_magic_case, ff3_magic_run, lambda K, c, d: ff3_magic(limits(K, c[3]), *c[:3], d)),
             ('how much healing gives back', FF3 + '::RecoveryExection', (FF3 + '::*', FF3 + '/<>c::*'), ff3_recovery, ff3_recovery_case, ff3_recovery_run, lambda K, c, d: ff3_recovery(limits(K, c[3]), *c[:3], d)),
             ('a number as conditions leave it', FF3 + '::GetParameterCorrectionValue', (FF3 + '::*', FF3 + '/<>c::*'), ff3_corrected, ff3_corrected_case, ff3_corrected_run, lambda K, c, d: ff3_corrected(*c[:4]))],
         2: [('the spells and weapons told by a word', FF2 + '::UniqueExection', (FF2 + '::*', 'Last.Battle.BattleUtility::IsUnitHaveRecoveryCondition', 'Last.Battle.BattleUtility/<>c__DisplayClass89_0::*'), ff2_word, ff2_word_case, ff2_word_run, lambda K, c, d: ff2_word(limits(K, c[3]), *c[:3], d)),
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

import pr_rules_between, pr_rules_ff5, pr_rules_ff6, pr_rules_growth, pr_rules_learning, pr_rules_numbers, pr_rules_spoils, pr_rules_turns, pr_rules_words       # the fifth and the sixth game's rules have files of their own, and what words do besides their answer
RULES[5], RULES[6] = pr_rules_ff5.RULES, pr_rules_ff6.RULES
for _part in (pr_rules_words, pr_rules_numbers, pr_rules_turns, pr_rules_growth, pr_rules_between, pr_rules_spoils, pr_rules_learning):
    for _n, _more in _part.RULES.items(): RULES[_n] = RULES[_n] + _more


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
        w = world(folder, own); differ = 0; first = None; ran = set(); size = 0
        for e in {w.P.extent(at) or (at, at) for n in ([routine] if isinstance(routine, str) else routine) for k in ([n] if '*' not in n else [x for x in w.P.where if x.startswith(n.split('*')[0]) and x.endswith(n.split('*')[1])]) for at in [max(map(w.P.address, w.P.find(k)), key=lambda at: (lambda e: e[1] - e[0] if e else 0)(w.P.extent(at)))] if at}:         # of several with one name the longest
            size += e[1] - e[0]; w.uc.hook_add(__import__('unicorn').UC_HOOK_BLOCK, lambda uc, at, size, data: ran.update(range(at, at + size)), begin=e[0], end=max(e[0], e[1] - 1))
        for seed in range(cases) if tell is None else [tell]:
            c = case(seed); a, b = Chance(seed), Chance(seed); theirs = run(w, c, a); ours = model(w.own, c, b)
            if tell is not None: print(title, '\n  case', c, '\n  program', theirs, a.asked, '\n  rule   ', ours, b.asked); print('\n'.join('  | ' + l for l in w.notes()))
            if (theirs, a.asked) != (ours, b.asked):
                differ += 1; first = first or (seed, c, theirs, ours, a.asked[:6], b.asked[:6])
        out.append((title, routine, cases, differ, first, len(ran) / size))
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


def write(kept):
    """The kept cases, a case to a line, so that a change shows as one."""
    import json
    with open(VECTORS, 'w', encoding='utf8', newline='\n') as f:
        f.write('{\n' + ',\n'.join('"%s": {\n%s\n}' % (n, ',\n'.join(' %s: {"routine": %s, "numbers": %s, "cases": [\n%s\n ]}' % (json.dumps(t), json.dumps(v['routine']), json.dumps(v['numbers'], sort_keys=True), ',\n'.join('  ' + json.dumps(c) for c in v['cases'])) for t, v in sorted(rules.items()))) for n, rules in sorted(kept.items())) + '\n}\n')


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
        write(kept)
        print('kept %d rules of game %d in %s' % (len(kept[str(number(q.game))]), number(q.game), VECTORS)); return 0
    if q.tell is not None: test(q.game, tell=q.tell, only=q.only); return 0
    return check(q.game, q.cases, q.only)


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
