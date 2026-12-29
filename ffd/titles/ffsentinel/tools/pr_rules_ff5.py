#!/usr/bin/env python3
"""The rules of battle of FINAL FANTASY V (Pixel Remaster), written out; pr_rules.py tests them against the program and keeps cases of them.

The fifth game works by words. Each weapon, ability and thing names a word (``process_prog``), and the program has for each word a line of
formulas: one for the attack, the defense, the chance to hit, the dodge and the number by which the blow is multiplied, and then what else
happens. The formulas are the functions of ``FORMULAS``; the lines are read from the owner's own program (``words``), not kept here.

    python3 -B tools/pr_rules_ff5.py GAME_FOLDER              # the words of this game with their formulas, read from the program
    python3 -B tools/pr_rules.py GAME_FOLDER                  # the rules beside the program (docs/games/pr-rules.md)
"""
import os, random, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

CALC = 'Last.Battle.Calc.'                                                # as the makers write it
RUNES, PUNCH = 'RUNE_AXE', 'GOBLIN_PUNCH'                                 # the two words that a formula asks for


def single(v): return struct.unpack('<f', struct.pack('<f', v))[0]
def signed(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v


# -- the rules

def odd_up(v): return v + (v & 1)


FORMULAS = {
    # s: user {level, power, agility, magic, attack, open attack, hp, max hp, mp, blows, party}, target {level, defense, magic defense, evasion, magic evasion},
    # weapon {attack, plain}, A, B, C (three numbers of the ability, weapon or thing), word, critical, remedies, escapes, top. What a formula changes it changes in s.
    'NoParam': lambda s, draw: 0,
    'Attack1': lambda s, draw: s['user']['attack'] + draw(0, s['user']['attack'] // 8 + 1),
    'Attack2': lambda s, draw: s['user']['attack'] * 8 + draw(0, s['user']['attack'] // 8 + 1),
    'Attack3': lambda s, draw: s['user']['attack'] + s['B'],
    'Attack3_23': lambda s, draw: runes(s, draw),
    'Attack8': lambda s, draw: s['user']['open attack' if s['word'] == PUNCH else 'attack'],
    'Attack9': lambda s, draw: s['user']['level'] * 2 + s['weapon']['attack'] + draw(0, s['user']['level'] // 4 + 1),
    'Attack10': lambda s, draw: s['user']['level'] + 10,
    'Attack11': lambda s, draw: (s['user']['max hp'] - s['user']['hp']) // 2,
    'Attack13': lambda s, draw: s['weapon']['plain'],
    'Attack16': lambda s, draw: s['weapon']['attack'] + draw(0, 4),
    'Attack17': lambda s, draw: s['weapon']['attack'] + draw(0, s['weapon']['attack'] // 8 + 1),
    'Attack19': lambda s, draw: s['A'],
    'Attack20': lambda s, draw: s['B'] + draw(0, s['B'] + 1),
    'Attack21_a': lambda s, draw: s['B'] + draw(0, s['B'] // 8 + 1),
    'Attack21_b': lambda s, draw: s['B'] + draw(0, s['B'] // 32 + 1),
    'Attack22_a': lambda s, draw: 50 + draw(0, 151),
    'Attack22_b': lambda s, draw: 10 + draw(0, 91),
    'Attack23': lambda s, draw: draw(s['weapon']['attack'] // 2, s['weapon']['attack'] + s['weapon']['attack'] // 2 + 1),
    'Attack24': lambda s, draw: draw(0, s['weapon']['attack'] * 2 + 1),
    'Attack25': lambda s, draw: min(max(0, s['weapon']['attack'] + s['remedies'] - s['escapes']), s['top']),
    'Attack26': lambda s, draw: min(s['weapon']['plain'] + s['escapes'] // 2, s['top'] // 2),
    'Defense1': lambda s, draw: 0,
    'Defense2': lambda s, draw: s['target']['defense'],
    'Defense3': lambda s, draw: s['target']['defense'] // 4,
    'MagicDefense1': lambda s, draw: s['target']['magic defense'],
    'MagicDefense2': lambda s, draw: s['target']['magic defense'] // 32,
    'Accuracy1': lambda s, draw: 100,
    'Accuracy4': lambda s, draw: s['user']['level'] + s['A'] - s['target']['level'],
    'Accuracy5': lambda s, draw: s['A'],
    'Accuracy6': lambda s, draw: 128,
    'Accuracy7': lambda s, draw: s['A'],
    'Avoidance1': lambda s, draw: 0,
    'Avoidance4': lambda s, draw: s['target']['evasion'],
    'Avoidance5': lambda s, draw: s['target']['evasion'] // 2,
    'MagicAvoidance1': lambda s, draw: s['target']['magic evasion'],
    'Multiply1_a': lambda s, draw: 1,
    'Multiply1_b': lambda s, draw: 2,
    'Multiply4': lambda s, draw: grown(s, 'agility') + grown(s, 'magic') + 2,
    'Multiply5': lambda s, draw: grown(s, 'magic', 256) + 4,
    'Multiply6_a': lambda s, draw: grown(s, 'power') + 2 + (grown(s, 'magic') if s['word'] == RUNES and s['critical'] else 0),
    'Multiply6_b': lambda s, draw: grown(s, 'power', 256) + 2 + (grown(s, 'magic') if s['word'] == RUNES and s['critical'] else 0),
    'Multiply7': lambda s, draw: grown(s, 'power') + grown(s, 'agility') + 2,
    'Multiply8': lambda s, draw: max(1, odd_up(grown(s, 'power'))),
    'Multiply9': lambda s, draw: s['user']['blows'],
    'Multiply10': lambda s, draw: grown(s, 'power') + 2,
    'Multiply11': lambda s, draw: s['user']['level'] // 8 + 2,
    'Multiply13': lambda s, draw: s['B'],
    'Multiply14': lambda s, draw: grown(s, 'power') + grown(s, 'agility') + 2,
    'Multiply6_9': lambda s, draw: grown(s, 'power') + 2 if s['user']['party'] else s['user']['blows'],
    'Multiply8_14': lambda s, draw: odd_up(grown(s, 'power')),
    'Multiply6_14': lambda s, draw: grown(s, 'power') + 2,
    'Multiply15': lambda s, draw: grown(s, 'magic', 256) + 2,
    'Multiply16': lambda s, draw: max(1, grown(s, 'power') + s['user']['level'] * s['user']['agility'] % 256 // 128 + 2),      # the product of level and agility is cut to one byte first
}


def grown(s, what, part=128): return s['user']['level'] * s['user'][what] // part


def runes(s, draw):
    """The Rune Axe: with the MP for it (C) the blow is a critical one and B stronger, and the MP is gone."""
    w = s['weapon']['attack']; attack = draw(w // 2, w + w // 2 + 1)
    if s['user']['mp'] >= s['C']: attack += s['B']; s['user']['mp'] -= s['C']; s['critical'] = True
    return attack


def formula(K, name, s, draw):
    """FINAL FANTASY V: one formula by the makers' number (the classes Last.Battle.Calc.CalcStatus*::Calculation). Returns (the number, MP left, critical)."""
    s = dict(s, user=dict(s['user'])); v = FORMULAS[name](s, draw); return v, s['user']['mp'], bool(s['critical'])


HIT, CRITICAL, MISS, ZERO, HEALS, MP_HIT, MP_HEALS, CURES, HP_DRAIN, MP_DRAIN, GOLEM, ROTS = range(12)      # Last.Systems.HitType; -1: none
ENDED, HARP, HORN, SPEAR, JUMP, FENIX = 517, 16, 17, 6, 607, 11           # the condition under which moves that lean on a weapon fail; categories of weapons; the ability that comes down after a jump; the thing that wakes the fallen


def half(v): return int(v / 2)


def action(K, s, draw):
    """FINAL FANTASY V: one action on one target (Last.Battle.Calc.ClacExecuteFF5::MainExecution). The formulas, the effects of a word, SpCalc and
    GolemCalc are routines of their own: here their answers are given.

    s: ability {id, word, A, B, C, system, accuracy, ai}, weapon and item (the same or None), fists (the weapon of an empty hand), user, target, numbers [attack, defense, chance, dodge, multiplier],
    effects [{how, fixed, conditions, sub, sub kind, breath, heals all}], beside (the answer of SpCalc), golem (that of GolemCalc), guards [(turns it away, blink)],
    own side, all, in battle, leans, magic weapon, silent (abilities that a harp does not play), critical (of a formula).
    Returns ((damage, kind of hit, multiplier, conditions, word, second kind, second value, kind of miss), what SpCalc is handed, what the effects are handed, the target after it, marks)."""
    ability, weapon, item, user = s['ability'], s['weapon'] or s['fists'], s['item'], s['user']
    target = dict(s['target'], bears=list(s['target']['bears']), attack=0, grown=0, guard=0, magic_guard=0); marks = {'kept': False, 'magic': False, 'blink': False}; handed = None; values = []
    hit, damage, settled, laid, check, reverse, drains, by_weapon, sure, sub, sub_kind, missed = HIT, 0, False, [], True, False, False, False, False, 0, -1, 0
    def end(damage, hit, count, missed, sub=0, kind=-1):
        after = tuple(target[k] for k in ('hp', 'attack', 'grown', 'guard', 'magic_guard')) + (list(target['bears']),)
        return (damage, hit, count, list(laid), word, kind, sub, missed), handed, values, after, (marks['kept'], marks['magic'], marks['blink'])
    # which word
    word = ability['word']; numbers = ability
    if word in ('', 'None'):
        if item: numbers = item; word = item['word']
        else:
            if weapon['word'] is None: return end(0, MISS, 0, 0)
            numbers = weapon; word = weapon['word']; by_weapon = True
    if item and item['id'] == 23: return end(0, HIT, 0, 0)
    # what cannot be done at all
    if ENDED in user['conditions'] and s['leans']:
        if weapon['category'] in (HARP, HORN) and weapon['id'] not in (111, 112): return end(0, MISS, 0, 0)
    if weapon['category'] == HARP and ability['id'] in s['silent']: return end(0, MISS, 0, 0)
    fallen = 34 in target['conditions']
    if item and item['id'] == FENIX:
        if s['in battle']:
            if target['party'] and target['undead'] and word == 'HEAL_AND_CURE' and 34 in target['bears']: marks['kept'] = True
        elif not fallen: return end(0, MISS, 0, 0)
    if word == '': return end(0, hit, 0, 0)
    attack, defense, chance, dodge, count = s['numbers']
    if word in ('HEALING_STAFF', 'NO_ACT') and target['party']: chance = 128; sure = True
    shield = 0
    for piece in s['target']['pieces'] or ():
        if piece: shield += piece['evasion'] if ability['ai'] == 1 or ability['ai'] < 0 else piece['magic evasion']
    if chance == 0: chance = ability['accuracy']
    # what else the word does
    undead = kills = False
    for e in s['effects']:
        values.append({'BREATH1': target['max hp'], 'BREATH2': user['hp'], 'BREATH3': user['hp'], 'MAGIC_HAMMER': target['mp'], 'MARGIN_DAMAGE': 0}.get(word, target['hp']))
        how = e['how']; last = False
        if how in (3, 14): hit = MISS; return end(0, MISS, 0, 0, sub, sub_kind)
        if how == 12: return end(damage, hit, 0, 0, sub, sub_kind)
        if how in (1, 4, 5, 11, 15, 16, 17, 18, 19, 20): damage = e['fixed']
        if how in (1, 11, 15, 16, 17, 18, 19, 20): settled = True
        if how in (2, 6, 15, 17, 18, 19, 20) or how == 1 and target['undead'] and not s['all'] and e['heals all']: check = False
        hit = {2: HIT, 4: HEALS, 5: HEALS, 6: MP_HEALS, 7: MP_HIT, 11: HEALS, 13: HIT, 15: HEALS, 16: MP_HEALS, 17: CURES, 18: HEALS, 19: HIT, 20: CURES}.get(how, hit)
        if how in (9, 10): undead = True
        if how == 10: kills = True
        if how == 18: last = True
        laid += e['conditions']
        if e['sub kind'] == 2: sub_kind = MP_HEALS; sub = e['sub']
        if word == 'FUSION': damage = e['fixed']; settled = True
        if last: break
        if e['breath']: marks['kept'] = True
    if kills: target['hp'] = 0
    handed = (hit, chance, dodge, attack, defense, count, shield, by_weapon, sure)
    b = s['beside']; attack, defense, chance, dodge, count, shield, missed = b['attack'], b['defense'], b['chance'], b['dodge'], b['count'], b['shield'], b['missed']; laid += b['conditions']; kind = b['kind']
    if kind == 1: laid[:] = s['golem'][0] or laid; return end(0, ZERO, 0, missed, sub, sub_kind)
    if kind == 2: hit = CRITICAL
    elif kind == 3: reverse = not fallen
    elif kind == 4: hit = HIT; drains = True; undead = target['undead']
    elif kind == 5: hit = MP_HIT; settled = True; drains = True; undead = target['undead']
    elif kind == 6: laid.append(75); return end(0, hit, 0, missed, sub, sub_kind)
    elif kind == 7: laid.append('kind 10')
    elif kind == 8: laid.append(112)
    elif kind == 9: laid.append('kind 7')
    elif kind == 10: laid.append(98 if not target['party'] else 'kind 11')
    elif kind == 11: return end(0, MISS, 0, missed, sub, sub_kind)
    if s['own side'] and kind in (4, 5): settled = True; damage = sub = 0
    # does it land
    if check and chance < 128:
        if draw(0, 101) > chance: hit = MISS
        elif draw(0, 101) < dodge: hit = MISS
        elif draw(0, 101) < shield: hit = MISS
    if hit != MISS:
        guards = [blink for turned, blink in s['guards'] if turned]
        if guards: hit = MISS; marks['blink'] = all(guards)
    if hit == MISS: return end(0, MISS, count, 2 if ability['id'] == 11 else missed, sub, sub_kind)
    if kind == 10 and not target['party']: target['hp'] = 0
    if word == 'GUARD_OFF' and hit == HIT:
        B, C = numbers['B'], numbers['C']
        if B == 2: target['attack'] -= C
        elif B == 4: target['bears'].append('kind 106'); target['attack'] += C
        elif B == 8: target['bears'].append('kind 525'); target['grown'] -= C
        elif B == 16: target['bears'].append('kind 524'); target['grown'] += C
        elif B == 32: target['bears'] += ['kind 526', 'kind 527']; target['guard'] -= target['defense'] // 2; target['magic_guard'] -= target['magic defense'] // 2
        elif B in (64, 128): target['bears'].append('kind 525'); target['grown'] -= target['level'] // 2
    if settled:
        if word == 'MARGIN_DAMAGE' and damage == 0: hit = ZERO
    else:
        damage = max(0, attack - defense) * count
        if damage == 0 and (attack or defense) and ability['system'] in (1, 3):
            if word == 'DESION' and target['safe'] or word != 'DESION' and not drains: hit = ZERO
        elif word == 'DESION' and target['safe']: hit = ZERO
        if ability['id'] in (479, 759): missed = 2
    if undead: damage = -damage
    if reverse: damage = -damage
    if word == 'ASPIL': damage = min(damage, target['mp'])
    if drains:
        if hit != MP_HIT: sub_kind = HP_DRAIN; sub = damage
        else: sub_kind = MP_DRAIN; damage = sub = target['mp'] // 4 if undead == reverse else -(target['mp'] // 4)
    if word == 'ZOMBIE_BREATH' and hit == HIT: hit = ROTS
    laid[:] = s['golem'][0] or laid; damage = damage if s['golem'][1] is None else s['golem'][1]
    number = ability['id']; arm = weapon['word'] if by_weapon else None
    if number == JUMP and user['party'] and weapon['category'] == SPEAR and weapon['id'] != 44: damage *= 2
    if b['times'] != 1: damage = int(single(damage * single(b['times'])))
    turned = arm == 'GRAVITON' or arm == 'AQ_BREATH' and weapon['id'] == 103
    if number == 18:
        if turned: hit = MISS
        else:
            if draw(0, 100) < 60: damage = half(damage); laid.append('kind 8')
            if s['magic weapon']: marks['magic'] = True
    if number == 12 and s['magic weapon']: hit = MISS
    if number == 22 and turned: hit = MISS
    if number == 290 and draw(0, 100) < 50: laid.append('kind 9')
    if not s['in battle']:
        if hit == HEALS:
            wakes = bool(item) and item['id'] == FENIX
            if 34 in target['bears'] and not wakes: hit = MISS
            elif target['hp'] == target['max hp']:
                if sub_kind == MP_HEALS: hit = HEALS if target['mp'] != target['max mp'] or wakes else MISS
                else: hit = HEALS if wakes else MISS
        elif hit == MP_HEALS and target['mp'] == target['max mp']: hit = MISS
    if word == 'HEAL_ALL':
        if target['undead'] and not s['all']: missed = 2
    elif word in ('SET_HP', 'DEATH_CLOW', 'TAIL_SCREW', 'FUSION', 'HUG') and hit == HIT: missed = 2
    return end(damage, hit, count, missed, sub, sub_kind)


FROG, SMALL, FURY, WARDED, HELD = 402, 401, 410, (412, 610), (7, 8, 12, 17)          # Last.Defaine.ConditionType: a frog, small, berserk, shell and its like, those who cannot dodge (sleep, ...)
BLIND, SHIELDED, ENDS, RAISED, WIELDS, DOLL = 9, 19, 1, 503, 507, 419
BARE = ((16, 27, 303, 515), (1, 12, 18, 524, 556, 1163))                              # type_id and id of the abilities that a bare hand strikes with
BRAWL, TWO_HANDS, HERBS, CATCH = 333, 334, 336, 73                                    # content ids of abilities: bare-handed, both hands, medicine, the blade caught
DODGES = ((262, 33), (91, 25), (64, 25), (75, 25))                                    # content ids of what lets one step aside, and how often in 101
CAPE, GLOVES, THIRD = 183, 260, 28


def beside(K, s, draw):
    """FINAL FANTASY V: what weapons, conditions, equipment and learned abilities make of the numbers (Last.Battle.Calc.ClacExecuteFF5::SpCalc).

    s: ability {id, word, system, ai, accuracy, type, element, elements, range, flags}, word, A, critical, weapon {word, flags, attack, category, element, species, plain} (word None: the ability has a word of its own), item (None or
    {element, attack}), user {party, level, power, agility, conditions, wears, ids, abilities, corps, races, weapon races}, target {party, conditions, wears, abilities, defense, level, elements, races, safe, corps, stopped, shell}, chance, dodge, attack, defense, count,
    shield, leans, magic weapon, own side, all, in battle, weak (the category a monster is weak to), weak to, by weapon, sure, times, gil, kept (gil), actor {ids, abilities}, enhances {content id: [elements]}, field, sword (None or {id, word, element, on}), hands, arms, locked.
    Returns ((kind, attack, defense, chance, dodge, multiplier, shield, factor, kind of miss), marks)."""
    a, u, t, weapon, item, word = s['ability'], s['user'], s['target'], s['weapon'], s['item'], s['word']; mine, theirs = set(u['conditions']), set(t['conditions'])
    attack, defense, chance, dodge, count, shield, times = s['attack'], s['defense'], s['chance'], s['dodge'], s['count'], s['shield'], s['times']
    kind = missed = 0; raised = fury = guards = False; marks = {'species': False, 'gil': None, 'skipped': 0, 'slept': False, 'woken': False}
    strikes = not s['magic weapon'] and (a['ai'] == 1 or s['leans']); first = chance; sure = a['accuracy'] >= 128 or chance >= 128; coin = a['word'] == 'COIN_ATTACK'; arm = weapon['word']
    if not strikes:
        if FROG in theirs: defense = 0
        shell = t['shell'] and 610 in theirs and 412 not in theirs
        if not shell and theirs & set(WARDED) and a['system'] in (3, 5) and a['word'] != 'GOBLIN_PUNCH' and a['ai'] != 4: chance = half(chance); count = half(count)
        if RAISED in mine and (a['element'] or arm == 'ELEMENT_DAMAGE' or item and (item['element'] or word == 'ELEMENT_DAMAGE')): attack = int(attack * 1.5); raised = True
        if theirs & {7, 8}: dodge = shield = 0
        if s['in battle'] and CAPE in t['wears'] and a['system'] in (3, 5) and a['word'] != 'LIBRARY' and not t['stopped'] and draw(0, 101) < 33 and not s['own side']: kind = 11; guards = True
    else:
        if not coin and FROG in mine: attack = 3
        if FROG in theirs: shield = dodge = defense = 0
        if BLIND in mine and a['id'] != 17 and not s['magic weapon'] and weapon['flags'] != 13: chance = int(chance / 4)
        if not coin and SMALL in mine: attack = 3
        if SMALL in theirs: defense = 0; dodge = min(99, dodge * 2)
        if theirs & set(HELD): dodge = shield = 0
        elif not s['sure']:
            for thing, often in DODGES:
                if thing in t['wears'] and not t['stopped'] and a['system'] == 3 and a['ai'] == 1 and draw(0, 101) < often: kind = 11; guards = True
        if FURY in mine: attack = int(attack * 1.5); fury = True
        if SHIELDED in theirs and a['ai'] != 4: count = half(count)
        if a['type'] == 303:
            count = half(count)
            if weapon['category'] not in (10, 11): defense = dodge = 0
    if not t['party'] and not coin:
        if s['weak'] and s['weak'] in s['weak to']: count *= 2; chance = 128
    elif coin:
        cost = u['level'] * s['A']
        if s['gil'] - s['kept'] >= cost: marks['gil'] = cost
        else: kind = 1
    if s['own side']: chance = 128
    actor = s['actor']; brawls = BRAWL in actor['ids'] or BRAWL in actor['abilities']
    if (a['type'] in BARE[0] or a['id'] in BARE[1]) and arm == 'PUNCH' and (not fury or u['party']) and not brawls: attack = weapon['attack'] + draw(0, u['level'] // 4 + 1); count = 2
    if strikes and draw(0, 100) < s['critical']: attack *= 2; defense = 0; kind = 2
    if s['in battle'] and (HERBS in u['abilities'] or HERBS in u['ids']) and (a['word'] in ('HEALING_POTION', 'ETHER') or item and item['word'] in ('HEALING_POTION', 'ETHER')): attack *= 2
    if not s['sure'] and not theirs & set(HELD) and strikes and CATCH in t['abilities'] and draw(0, 101) < 25: kind = 11; missed = 1
    throws = a['word'] == 'THROWING'
    if throws:
        if item: attack = (draw(0, item['attack'] // 8) + item['attack']) * 2
        count = u['level'] * u['power'] // 128 + u['level'] * u['agility'] // 128 + 2; defense = t['defense']
    if TWO_HANDS in u['ids'] and (strikes or a['type'] == 27) and not throws and not coin:
        right, left = s['hands']
        if right in s['arms'] and left == 1 or left in s['arms'] and right == 1: attack *= 2
    if a['id'] == 22: chance = 128
    if a['type'] == 27: times = 2.0
    if 6 in a['flags'] and 1 in t['races']: attack *= 2
    if 7 in a['flags']: count = half(count)
    if 8 in a['flags']: count *= 2
    if 9 in a['flags']: attack *= 2
    if ENDS in theirs and strikes and word != 'MON_ATTACK': count = half(count)
    if 11 in a['flags']: defense = 0
    if 12 in a['flags']: attack = int(single(attack * 1.5))
    if s['by weapon'] and word != 'AQ_BREATH' and set(t['races']) & set(u['races']):
        marks['species'] = not u['party'] or bool(set(t['races']) & set(u['worn races'])) or bool(set(t['races']) & set(weapon['species']))
        if marks['species']: defense = 0; attack *= 2
    if s['all']:
        if (a['system'] == 3 and a['ai'] == 1 or a['system'] == 5 and a['type'] in (1, 2)) and a['id'] not in s['whole']: chance = half(chance) or 1
        if a['range'] == 6: times = .5
    if strikes and THIRD in u['pieces']: chance *= 2
    if GLOVES in u['wears'] and word == 'PUNCH' and brawls: attack += 50; count = u['level'] * u['power'] // 256 + 2
    if a['id'] == 556:
        attack *= 2
        if not s['magic weapon']: count *= 2
    if not raised:
        bears = a['elements'] + ([item['element']] if item and word == 'ELEMENT_DAMAGE' else [])
        for thing in u['wears']:
            if set(s['enhances'].get(thing, ())) & set(bears): attack = int(single(attack * 1.5)); break
    if arm == 'HARP' and 2 in s['field']: kind = 11
    if a['id'] != 607 and a['system'] == 3 and a['ai'] == 1 and a['id'] != 7 and word not in ('THROWING', 'COIN_ATTACK', 'MON_ATTACK') and not weapon['back']:
        if u['corps'] == 2: count = half(count)
        if t['corps'] == 2: count = half(count)
        if count == 0: count = 1
    sword = s['sword']
    if sword and sword['on'] and WIELDS in mine and s['takes']:
        if a['word'] != 'STEAL':
            how = [v for e, v in t['elements'].items() if e == sword['element']]; laid = s['lays']
            if sword['word'] in ('MAGIC_SWORD1', 'MAGIC_SWORD2'):
                if laid != kind and not (laid == 7 and sword['word'] == 'MAGIC_SWORD1'):
                    kind = laid
                    if laid == 9 and sword['word'] == 'MAGIC_SWORD2': marks['slept'] = True
                else:
                    if laid == 7 and sword['word'] == 'MAGIC_SWORD1': kind = 7
                    if 1 in how: attack *= 2 if sword['word'] == 'MAGIC_SWORD1' else 3
                    elif 4 in how: kind = 3; defense = 0
                    elif 3 in how: kind = 1
                    elif 2 in how: count = half(count)
            elif sword['word'] == 'MAGIC_SWORD3':
                if 1 in how:
                    if not t['party'] and t['safe']: attack *= 4
                    else: kind = 6
                elif 4 in how: kind = 3; defense = 0
                elif 3 in how: kind = 1
                elif 2 in how: count = half(count)
                if sword['id'] == 106: attack += 100; defense = int(defense / 4)
                elif sword['id'] == 99: kind = 4
                if sword['id'] == 107: kind = 5
    else:
        bears = a['elements'] if not (s['by weapon'] or a['id'] == 1) else weapon['elements']; how = [v for e, v in t['elements'].items() if e in bears]
        if word not in ('BREATH1', 'BREATH2', 'BREATH3', 'MAGIC_SWORD1', 'MAGIC_SWORD2', 'MAGIC_SWORD3'):
            if 4 in how: kind = 3; defense = 0; marks['skipped'] += 1
            elif 3 in how: kind = 1; marks['skipped'] += 1
            elif 2 in how: count = half(count)
            elif 1 in how: attack *= 2; defense = 0
    if strikes and word != 'MON_ATTACK' and DOLL in theirs: kind = 1
    if word == 'MON_ATTACK' and FROG in mine: kind = 1
    if word == 'AQ_BREATH':
        if 4 in t['races']: attack *= 8
        if s['by weapon'] and set(t['races']) & set(weapon['species']): attack *= 8
    if a['id'] == 400 and u['level'] == t['level']: attack *= 8; defense = 0
    if sure: chance = first if first >= 128 else a['accuracy']
    if not s['in battle']: chance = 128
    if a['word'] == 'ZOMBIE': missed = 2; marks['woken'] = 5 in theirs and 134 not in t['withstands']
    return (kind, attack, defense, chance, dodge, count, shield, times, missed), (guards, bool(marks['species']), marks['gil'], marks['skipped'], marks['slept'], marks['woken'])


# -- the test against the program

def digit(hp, draw):
    """What brings somebody down to one digit: (kind, damage)."""
    if hp <= 1: return 3, 0
    return 1, hp - 1 if hp < 10 else hp - draw(0, 9) - 1


EFFECTS = ('AllHit', 'AllHitZeroDamage', 'Breath', 'BreathReturn', 'Capture', 'CureDead', 'CureDeadMp', 'Drug', 'Dying', 'Element', 'Elixir', 'FixedDamage', 'Fusion', 'Golem', 'GrandCross', 'GrowthPotion', 'Heal', 'HealAll', 'HealMp', 'Heap', 'HpRatio', 'Hug', 'Level',
           'Leviteto', 'Margin', 'MpHit', 'Mute', 'PlayerUndead', 'Recover', 'Requiem', 'Return', 'Safety', 'Silph', 'Static', 'TailScrew', 'Undead', 'UndeadHeal', 'Zombie')


def effect(K, name, s, draw):
    """FINAL FANTASY V: what a word does besides its damage (Last.Battle.Calc.AddCalc*::execute, one class for each).

    s: A, B, C, value (what MainExecution hands over), own (the number that the object itself holds), ability (its id), word, elements, user {level, max hp, hp, elements}, target {party, hp, max hp, plain max hp, max mp, undead, safe, level, bears, elements, withstands, wears},
    bearer {max hp, hp}, all, in battle, field, conditions {id: type}, group [ids], turned (ids that somebody else's routine turns away).
    Returns ((kind of answer, damage, conditions or None, second value, second kind), what else changes)."""
    t = s['target']; hp, top, undead, safe = t['hp'], t['max hp'], t['undead'], t['safe']; A, B, C = s['A'], s['B'], s['C']; kind = fixed = sub = sub_kind = 0; laid = None; also = {}
    plain = {'Silph': 13, 'AllHit': 2, 'AllHitZeroDamage': 19, 'Heal': 4, 'HealMp': 6, 'MpHit': 7, 'Return': 12}
    sixteenth = lambda v: int(v / 16)
    fallen = [k for k, v in s['conditions'].items() if v == 5]; has = [k for k in fallen if k in t['bears']]
    if name in plain: kind = plain[name]
    elif name == 'Undead': kind = 9 if undead else 0
    elif name == 'PlayerUndead': kind = 9 if t['party'] and undead else 0
    elif name == 'Requiem': kind = 2 if undead else 3
    elif name == 'FixedDamage': kind = 1; fixed = s['own']
    elif name == 'Recover': kind = 1; fixed = s['user']['hp']
    elif name == 'Static': kind = 1; fixed = C * 256 + B
    elif name == 'Drug': also.update({'magic': C} if C else {})
    elif name == 'Margin': kind = 1; fixed = s['bearer']['max hp'] - s['bearer']['hp']
    elif name == 'GrowthPotion': also['max hp'] = top; also['hp'] = hp * 2
    elif name == 'Zombie': kind = 20; fixed = sixteenth(top * C)
    elif name == 'UndeadHeal':
        if undead: kind = 11; fixed = top
    elif name == 'Mute': also['field'] = [('add', 2)]
    elif name == 'Heap': kind = 3 if 2 in s['field'] else 0
    elif name == 'HpRatio':
        if safe and s['own'] & 0xFF: kind = 3
        else: kind = 1; fixed = sixteenth(B * s['value'])
    elif name == 'Capture': kind = 2 if single(hp / t['plain max hp']) <= (.5 if 266 in t['wears'] else .125) else 3
    elif name == 'Level':
        if s['ability'] == s['own'] and undead: kind = 18; fixed = top
        else: kind = 3 if t['level'] % A else 2
    elif name == 'Leviteto': kind = 14 if 409 in [s['conditions'].get(k, k) for k in t['bears']] else 0
    elif name == 'Safety':
        if safe: kind = {1: 1, 2: 14}.get(s['own'], 0)
    elif name == 'TailScrew':
        if draw(0, 101) >= A: kind = 2; laid = [102]
        elif safe: kind = 3
        else: kind = 1; fixed = hp - draw(0, 9) - 1
    elif name == 'Golem': kind = 2; also['field'] = [('remove', 1)] * (1 in s['field']) + [('add', 1, s['user']['level'] * B + 1000)]
    elif name == 'BreathReturn': kind = 1; fixed = int(single(single(s['value'] * .0625) * B))
    elif name == 'Breath':
        kind = 1; fixed = int(single(single(s['value'] * .0625) * B)); how = [v for e, v in t['elements'].items() if e in s['elements'] + s['user']['elements']]
        if 4 in how: kind = 15
        elif 3 in how: kind = 3; fixed = 0
        elif 2 in how: fixed = int(fixed / 2)
        elif 1 in how: fixed *= 2
        if s['own'] & 0xFF and s['word'] == 'BREATH2' and safe: kind = 3; fixed = 0
    elif name == 'Dying': kind, fixed = digit(hp, draw)
    elif name == 'Hug':
        if t['party']: kind = 15; fixed = top - hp
        elif undead: kind, fixed = (3, 0) if safe else digit(hp, draw)
    elif name == 'HealAll':
        if s['all']: pass                                              # on everybody at once the word adds nothing
        elif undead and s['in battle']: kind, fixed = (3, 0) if safe else digit(hp, draw)
        else: kind = 1; fixed = top
    elif name == 'Fusion':
        if not undead: kind = 15; fixed = top - hp
        elif safe: kind = 6; fixed = t['max mp']
        else:
            kind, fixed = digit(hp, draw)
            if kind == 1: kind = 2
        if kind != 6: sub_kind = 2; sub = t['max mp']
    elif name == 'Elixir':
        if A == 1:
            kind = 15; fixed = top
            if undead and safe and s['in battle']: kind = 3; fixed = 0
        elif A == 2: kind = 16; fixed = t['max mp']
        elif A == 3: kind = 15; fixed = top // 2; sub_kind = 2; sub = t['max mp'] // 2
        elif A == 4:
            if not (undead and s['in battle']): kind = 15; fixed = top; sub_kind = 2; sub = t['max mp']
            elif safe: kind = 3
            else: kind, fixed = digit(hp, draw); sub_kind = 2; sub = t['max mp']
    elif name == 'GrandCross':
        laid = []; one = s['group'][draw(0, len(s['group']))]
        if s['conditions'][one] == 4: kind, fixed = digit(hp, draw)
        elif one in s['turned']: kind = 3
        else: laid = [one]
    elif name == 'Element':
        first = next(k for k, v in s['conditions'].items() if v == 34)
        if not has: kind = 3
        elif draw(0, 101) < A and first not in t['withstands']: laid = [first]; also['shown'] = 219
        else: kind = 15; fixed = sixteenth(top * C)
    elif name == 'CureDead':
        laid = []
        if hp > 0:
            if undead and s['in battle']:
                if safe or draw(0, 100) >= A: kind = 3
                else: kind = 10 if t['withstands'].get(5, 0) != 1 or 225 in t['wears'] else 3
            elif not has: kind = 3
        elif not has or undead and s['in battle']: kind = 3
        else: laid = has; kind = 17; fixed = sixteenth(top * C)
    elif name == 'CureDeadMp':
        laid = []
        if hp > 0 and s['in battle']:
            if undead:
                if safe: kind = 1
                elif draw(0, 100) >= A: kind = 3
                else: laid = [k for k in fallen if t['withstands'].get(k, 0) != 1 and (k in t['bears'] or 225 in t['wears'])]; kind = 10 if laid else 3
        elif not has: kind = 1
        elif undead and s['in battle']: kind = 3
        else: laid = has; kind = 17; fixed = sixteenth(top * C); sub_kind = 2; sub = t['max mp']
    return (kind, fixed, laid, sub, sub_kind), also


SWORDS = {93: (7, 10), 94: (8, 112), 95: (9, 7), 100: (10, 11)}                       # magic on a blade that lays a condition: ability id -> (kind of the answer, id of the condition)


def question(K, name, s, draw):
    """FINAL FANTASY V: the four small questions of the two big routines.

    'laid': may the magic on a blade lay its condition? -> (kind, whether the target resists it). 'held': is somebody unable to move (sleep, stop, ...)? 'golem': who takes a blow while a golem stands -> (conditions, damage, what the golem takes, its mark).
    'weak': the kind of monster that an ability is strong against, by the last line of the table that names it."""
    if name == 'laid':
        kind, condition = SWORDS.get(s['sword'], (s['kind'], None))
        return (s['kind'], True) if condition in s['withstands'] else (kind, False)
    if name == 'held': return any(c in HELD for c in s['conditions'])
    if name == 'weak': return ([v for k, v in s['table'] if k == s['ability']] or [0])[-1]
    if 1 not in s['field'] or not s['covered'] or s['word'] == 'MON_ATTACK': return s['conditions'], s['damage'], None, False
    if not s['user party'] and s['ai'] == 1 and s['system'] == 3: return [], 0, s['damage'], True
    return s['conditions'], 0 if s['word'] == 'GOLEM' else s['damage'], None, False


def start(w, case, chance):
    """A fresh world; the table of formulas is made by the program itself."""
    P = w.P; w.reset(); w.log = []; w.chance = chance; w.K = dict(w.own, **case[-1]); w.plug = w.new('Last.Battle.BattlePlugManager')
    w.rule('System.SingletonMonoBehaviour`1::get_Instance', lambda w, n: w.new('Last.Data.Master.MasterManager'))


NAMES = {'level': 'Level', 'power': 'Power', 'agility': 'Agility', 'attack': 'Attack', 'open attack': 'AttackNoUpperLimit', 'max hp': 'MaxHp', 'blows': 'DamageDiemeter', 'magic': 'ProgMagic',
         'defense': 'Defense', 'magic defense': 'AbilityDefense', 'evasion': 'EvasionRate', 'magic evasion': 'AbilityEvasionRate'}


def person(w, who, party):
    """Attacker or target as the program keeps them, with every number that the case names."""
    th = w.new('Last.Data.' + ('PlayerCharacterParameter' if party else 'EnemyCharacterParameter'), **{'Confirmed' + NAMES[k]: v for k, v in who.items() if k in NAMES})
    for k, field in (('hp', 'currentHP'), ('mp', 'currentMP')):
        if k in who: w.set(th, field, who[k])
    return th


def table(w):
    """{name: the object that works it out} and {word: [names]}: what the program lays out when it first asks for a formula."""
    made = []; C = CALC + 'CalcMaster::.cctor'; D = 'System.Collections.Generic.Dictionary`2::'
    for n in [n for n in w.P.where if n.startswith(CALC) and n.endswith('::.ctor')]: type(w).own(w, n)
    put = w.rules[D + 'Add']; w.rule(D + 'Add', lambda w, n: made.append((w.said(w.arg(1)), w.arg(2))) or 0); type(w).own(w, C)
    try: w.call(w.P.address(w.P.find(C)[0]))
    except Exception as e:
        if len(made) < 200: raise                                      # the last step hands the third list over to the collector of garbage, which nobody answers
    w.rule(D + 'Add', put); things = {}; words = {}
    for name, at in made:
        th = w.things.get(at)
        if th is not None and th.kind == 'array': words[name] = [w.said(w.u64(at + 0x20 + 8 * k)) for k in range(w.u64(at + 0x18))]
        elif th is not None: things[name] = (th.kind, [w.i32(at + (0x60 if 'AddCalc' in th.kind else 0x40) + 4 * k) for k in range(2)])
    return things, words


def formula_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); names = sorted(FORMULAS)
    user = {'level': pick(1, 99, r.randint(1, 99)), 'power': r.randint(0, 99), 'agility': r.randint(0, 99), 'magic': r.randint(0, 99), 'attack': r.randint(0, 255), 'open attack': r.randint(0, 999), 'max hp': r.randint(1, 9999), 'blows': r.randint(0, 40), 'mp': pick(0, 5, r.randint(0, 999)), 'party': r.random() < .6}
    user['hp'] = r.randint(0, user['max hp'])
    target = {'level': r.randint(1, 99), 'defense': r.randint(0, 255), 'magic defense': r.randint(0, 255), 'evasion': r.randint(0, 99), 'magic evasion': r.randint(0, 99)}
    s = {'user': user, 'target': target, 'weapon': {'attack': r.randint(0, 255), 'plain': r.randint(0, 255)}, 'A': r.randint(0, 255), 'B': r.randint(0, 255), 'C': pick(0, 5, r.randint(0, 99)), 'word': pick('SWORD', RUNES, PUNCH), 'critical': r.random() < .3,
         'remedies': r.randint(0, 50), 'escapes': r.randint(0, 300), 'top': r.randint(50, 255)}
    return names[seed % len(names)], s, {}


def situation(w, s):
    """The user, the target, the weapon and the three numbers as the program keeps them."""
    M = 'Last.Data.Master.'; B = 'Last.Management.'
    u, t = person(w, s['user'], s['user']['party']), person(w, s['target'], False); arm = w.new(M + 'Weapon', Attack=s['weapon']['plain'])
    w.rule(M + 'Weapon::GetCalcAttack', s['weapon']['attack']); data = w.new(CALC + 'ClacExecuteFF5/CalcData', Prog=s['word'], DataA=s['A'], DataB=s['B'], DataC=s['C'])
    w.rule(B + 'UserDataManager::Instance', lambda w, n: w.new(B + 'UserDataManager', BraveBladeEscapeCount=s['escapes'], EscapeCount=s['escapes'])); w.rule(B + 'BattleProviderManager::get_Instance', lambda w, n: w.new(B + 'BattleProviderManager'))
    w.rule(B + 'BattleProviderManager::GetSerialBattleUtility', lambda w, n: w.new('Serial.FF5.Management.SerialBattleUtility')); S = 'Serial.FF5.Management.SerialBattleUtility::'
    w.rule(S + 'GetBraveBladeRemediesValue', s['remedies']); w.rule(S + 'GetStandardBraveBladeAttackValue', s['top']); w.K['MAX_ATTACK'] = s['top']
    w.rule('Last.Data.CharacterParameterBase::set_CurrentMP', lambda w, n: w.set(w.things[w.arg(0)], 'currentMP', signed(w.arg(1))) or 0); w.rule('UnityEngine.Mathf::FloorToInt', lambda w, n: int(w.real(0) // 1))
    return u, t, arm, data


def formula_run(w, case, chance):
    name, s, tops = case
    if not hasattr(w, 'formulas'): start(w, case, chance); w.formulas, w.lines = table(w)
    start(w, case, chance); u, t, arm, data = situation(w, s); kind, numbers = w.formulas[name]
    f = w.new(kind, user=u, target=t, ability=0, weapon=arm, calData=data, isCritical=bool(s['critical']))
    for k, v in enumerate(numbers): w.write(f.at + 0x40 + 4 * k, struct.pack('<i', v))
    at = w.P.address(w.P.find(kind + '::Calculation')[0])
    if w.P.extent(at) is None: w.let(at, at + 0x10)                     # a body of two instructions, shared with others
    got = signed(w.call(at, f, 0)); return got, w.i32(u.at + w.P.place(w.P.names.index[u.kind], 'currentMP')[0]), bool(w.read(f.at + 0x38, 1)[0])



WORDS = ('SWORD', 'HEAL', 'GRAVITON', 'AQ_BREATH', 'BREATH1', 'BREATH2', 'BREATH3', 'MAGIC_HAMMER', 'MARGIN_DAMAGE', 'DESION', 'FUSION', 'REQUIEM', 'ZOMBIE_BREATH', 'ASPIL', 'GUARD_OFF', 'GUARD_OFF', 'GUARD_OFF', 'HEALING_STAFF', 'NO_ACT', 'HEAL_ALL', 'SET_HP', 'DEATH_CLOW',
         'TAIL_SCREW', 'HUG', 'HEAL_AND_CURE', '')


def action_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, pick(*n)); few = lambda top: pick(0, 0, r.randint(0, top)); word = lambda: pick(*WORDS) if r.random() < .8 else 'SWORD'
    three = lambda: {'A': r.randint(0, 200), 'B': pick(1, 2, 4, 8, 16, 32, 64, 128, r.randint(0, 200)), 'C': r.randint(0, 40)}
    ability = dict(three(), id=pick(5, 5, 11, 12, 18, 18, 22, 290, 479, 607, 607, 759), word=pick('', 'None', word(), word(), word()), system=pick(0, 1, 2, 3), accuracy=r.randint(0, 130), ai=pick(-1, 0, 1, 2))
    if ability['word'] == 'GUARD_OFF': ability['id'] = 5
    weapon = lambda: dict(three(), id=pick(3, 44, 103, 111, 112), category=pick(1, 6, 6, 16, 17), word=pick(None, word(), word(), 'GRAVITON', 'AQ_BREATH', 'SWORD', 'SWORD'), critical=r.randint(0, 40))
    item = None if r.random() < .75 else dict(three(), id=pick(5, 11, 11, 23), word=word(), accuracy=r.randint(0, 130))
    level, top, mtop = r.randint(1, 99), r.randint(1, 9999), r.randint(0, 999)
    target = {'party': r.random() < .5, 'level': level, 'max hp': top, 'hp': pick(top, r.randint(0, top)), 'max mp': mtop, 'mp': pick(mtop, r.randint(0, mtop)), 'bears': some([34, 34, 7, 9], 0, 0, 1), 'undead': r.random() < .3, 'safe': r.random() < .3, 'defense': r.randint(0, 200),
              'magic defense': r.randint(0, 200), 'pieces': [None if r.random() < .4 else {'evasion': r.randint(0, 40), 'magic evasion': r.randint(0, 40)} for _ in range(2)] if r.random() < .5 else None}
    target['conditions'] = target['bears'] + some([34, 7, 8], 0, 0, 1) if target['party'] else list(target['bears'])      # what a member wears may add conditions; a monster has one list
    effect = lambda: {'how': r.randint(0, 20), 'fixed': pick(0, r.randint(-900, 900)), 'conditions': some([20, 21, 22, 23], 0, 0, 1, 2), 'sub': r.randint(0, 99), 'sub kind': pick(0, 0, 1, 2), 'breath': r.random() < .15}
    effects = [dict(e, **{'heals all': not e['breath'] and r.random() < .3}) for e in [effect() for _ in range(pick(0, 0, 1, 1, 2, 3))]]
    beside = {'kind': pick(0, 0, 0, 0, 0, r.randint(1, 11)), 'attack': pick(0, r.randint(0, 300)), 'defense': pick(0, r.randint(0, 250)), 'chance': pick(0, 50, 100, 127, 128, r.randint(0, 150)), 'dodge': few(99), 'count': r.randint(0, 30), 'shield': few(80), 'times': pick(1.0, 1.0, 1.0, 1.5, .5, 2.0), 'missed': pick(0, 0, 1, 2), 'conditions': some([30, 31], 0, 0, 1)}
    golem = ([], None) if r.random() < .8 else (some([40, 41], 0, 1), r.randint(0, 500))
    return {'ability': ability, 'weapon': None if r.random() < .1 else weapon(), 'fists': dict(three(), id=1, category=2, word=pick('PUNCH', None), critical=0), 'item': item, 'user': {'party': r.random() < .6, 'hp': r.randint(0, 9999), 'conditions': some([ENDED, 7], 0, 0, 0, 1)}, 'target': target,
            'numbers': [r.randint(0, 300), r.randint(0, 250), pick(0, 0, 50, 128, r.randint(0, 150)), r.randint(0, 99), r.randint(0, 30)], 'effects': effects, 'beside': beside, 'golem': golem, 'guards': [(r.random() < .5, r.random() < .5) for _ in range(pick(0, 0, 0, 1, 2))],
            'own side': r.random() < .3, 'all': r.random() < .4, 'in battle': r.random() < .7, 'leans': r.random() < .6, 'magic weapon': r.random() < .5, 'silent': some([5, 12, 18, 607, 0], 0, 1, 3)}, {}


def action_run(w, case, chance):
    s, tops = case; start(w, case, chance); P = w.P; M = 'Last.Data.Master.'; B = 'Last.Battle.'; U = 'Last.Data.User.'; F = CALC + 'ClacExecuteFF5'; G = 'Last.Management.BattleProviderManager'; S = 'Serial.FF5.Management.SerialBattleUtility'
    handed = []; values = []; laid = lambda ks: w.list([w.new(M + 'Condition', 0x40, Id=k, ConditionType=k) for k in ks])
    user, target = s['user'], s['target']; u = person(w, dict(user, **{'max hp': 9999}), user['party'])
    t = person(w, {k: v for k, v in target.items() if k in NAMES or k in ('hp', 'mp')}, target['party']); w.set(u, 'CurrentConditionList', laid(user['conditions'])); w.set(u, 'ConfirmedConditionList', laid(user['conditions'])); bears = laid(target['bears'])
    for k, v in (('ConfirmedConditionList', laid(target['conditions'])), ('CurrentConditionList', bears), ('ConfirmedMaxMp', target['max mp']), ('IsUndead', target['undead']), ('IsAnzen', target['safe'])): w.set(t, k, v)
    a = s['ability']; ability = w.new(M + 'Ability', Id=a['id'], ProcessProg=a['word'], SystemId=a['system'], DataA=a['A'], DataB=a['B'], DataC=a['C'], AccuracyRate=a['accuracy'])
    arm = lambda x: w.new(M + 'Weapon', Id=x['id'], CategoryType=x['category'], CriticalRate=x['critical'], TypeId=2); weapon = arm(s['weapon']) if s['weapon'] else 0; x = s['weapon'] or s['fists']; i = s['item']
    item = w.new(U + 'OwnedItemData', ContentId=i['id'], Id=i['id'], Item=w.new(M + 'Item', AccuracyRate=i['accuracy'], Id=i['id'])) if i else 0
    lists = {'Weapon': {1: arm(s['fists'])}, 'Condition': {k: w.new(M + 'Condition', 0x40, Id=k if k == 112 else 'kind %d' % k, ConditionType=k) for k in (7, 8, 9, 10, 11, 106, 112, 524, 525, 526, 527)}}
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.wide(lists[P.instance(w.tags[w.arg(1)][1])[2][-1].split('.')[-1]].items())); w.rule(M + 'MasterManager::GetData', lambda w, n: w.new(M + 'Condition', 0x40, Id=signed(w.arg(1)), ConditionType=0))
    w.rule(F + '::GetWeakCategori', 9); w.rule(B + 'BattleUtility::GetReplaceEquipmentPercent', lambda w, n: w.arg(3)); C = CALC + 'CalcMaster::'
    w.rule(C + 'GetWeaponProg', lambda w, n: w.new(B + 'BattleExtraDesc/WeaponProgList', weapon_prog=x['word'], data_a=x['A'], data_b=x['B'], data_c=x['C']) if x['word'] is not None else 0)
    w.rule(C + 'GetItemProg', lambda w, n: w.new(B + 'BattleExtraDesc/ItemProgList', item_prog=i['word'], data_a=i['A'], data_b=i['B'], data_c=i['C']))
    formulas = [w.new(CALC + 'CalcStatusFixedValue') for _ in s['numbers']]; [w.write(f.at + 0x40, struct.pack('<i', v)) for f, v in zip(formulas, s['numbers'])]; at = P.address(P.find(CALC + 'CalcStatusFixedValue::Calculation')[0]); w.let(at, at + 0x10)
    effects = [w.new(CALC + ('AddCalcBreath' if e['breath'] else 'AddCalcHealAll' if e['heals all'] else 'AddCalcAllHit'), what=e) for e in s['effects']]; array = lambda items: w.u64(w.list(items, 8).at + 0x10)
    w.rule(C + 'GetProgList', lambda w, n: w.write(w.arg(0), struct.pack('<QQ', array(formulas), array(effects))) or w.arg(0)); w.rule(CALC + 'StatusFomulaBase::SetParameter', 0)
    def effect(w, n):
        th = w.things[w.arg(0)]; e = th.facts['what']; values.append(signed(w.i32(th.at + 0x48))); return w.new(CALC + 'AddStatusCalcResultData', calcType=e['how'], Fixeddamage=e['fixed'], conditions=laid(e['conditions']) if e['conditions'] else None, subValue=e['sub'], subCalcType=e['sub kind'])
    for k in ('AddCalcBreath', 'AddCalcHealAll', 'AddCalcAllHit'): w.rule(CALC + k + '::execute', effect)
    b = s['beside']
    def beside(w, n):
        g = lambda o: signed(w.i32(w.reg('rsp') + 8 + o)); q = lambda o: bool(g(o) & 0xFF); handed.append((g(0x30), g(0x78), g(0x80), g(0x88), g(0x90), g(0x98), g(0xA0), q(0xE0), q(0xE8)))
        w.write(w.arg(0), struct.pack('<8ifiQ', b['kind'], b['attack'], b['defense'], b['chance'], b['dodge'], b['count'], b['shield'], 0, b['times'], b['missed'], laid(b['conditions']).at)); return w.arg(0)
    w.rule(F + '::SpCalc', beside)
    def golem(w, n): sp = w.reg('rsp') + 8; conds, damage = s['golem']; w.write(w.arg(0), struct.pack('<Qi', laid(conds).at if conds else w.u64(sp + 0x30), signed(w.i32(sp + 0x38)) if damage is None else damage)); return w.arg(0)
    w.rule(F + '::GolemCalc', golem); w.rule(G + '::get_Instance', lambda w, n: w.new(G)); w.rule(G + '::GetSerialBattleUtility', lambda w, n: w.new(S)); w.rule(S + '::IsWeaponDependentAbility', s['leans']); w.rule(S + '::IsMagicAttackWeapon', s['magic weapon'])
    guards = [w.new(B + ('BlinkConditionFunction' if blink else 'BattleConditionFunction'), turns=turns) for turns, blink in s['guards']]
    w.rule(B + 'BattleUtility::GetUnitData', lambda w, n: w.new(B + 'BattleUnitData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', BattleConditionFunction=w.list(guards)))); w.rule(B + 'BattleConditionFunction::IsInvalidAbility', lambda w, n: w.things[w.arg(0)].facts['turns'])
    w.set(w.plug, 'isBattle', s['in battle']); act = w.new(B + 'BattleActExection'); data = w.room(0x100); w.write(act.at + 0x18, struct.pack('<Q', data)); w.set(w.plug, 'BattleActExection', act); w.rule('Last.Systems.AbilityUtility::GetForAiType', lambda w, n: a['ai'] & 0xFFFFFFFF)
    w.rule('Last.Data.CharacterParameterBase::set_CurrentHP', lambda w, n: w.set(w.things[w.arg(0)], 'currentHP', signed(w.arg(1))) or 0); type(w).own(w, 'CommonUtility::GetBoolRand')
    w.rule('System.Nullable`1::get_Value', lambda w, n: signed(w.i32(w.arg(0)))); w.rule('System.Boolean::ToString', lambda w, n: w.text('')); w.rule('System.Enum::ToString', lambda w, n: w.text(''))
    def eight(w, n): sp = w.reg('rsp') + 8; w.write(w.arg(0), struct.pack('<iiiiQQiii', signed(w.arg(1)), signed(w.arg(2)), signed(w.arg(3)), 0, w.u64(sp + 0x20), w.u64(sp + 0x28), signed(w.i32(sp + 0x30)), signed(w.i32(sp + 0x38)), signed(w.i32(sp + 0x40)))); return 0
    w.rule(F + '/CalcData::.ctor', 0); w.rule('System.ValueTuple`8::.ctor', eight); pieces = w.wide([(k + 1, w.new(U + 'OwnedItemData', Armor=w.new(M + 'Armor', EvasionRate=p['evasion'], AbilityEvasionRate=p['magic evasion'])) if p else 0) for k, p in enumerate(target['pieces'])]) if target['pieces'] else 0
    me = w.new(F); w.static(F, 8, w.u64(w.list(s['silent'], 4).at + 0x10))           # the static list of what a harp does not play
    out = w.room(0x80); w.call(P.address(P.find(F + '::MainExecution')[0]), out, me, u, t, ability, 0, 0, weapon, 0, 0, pieces, s['own side'], item, 0, s['all'], 1, 1, 0)
    ids = [w.things[int(c)].facts['Id'] for c in w.items(w.u64(out + 0x10))]; place = lambda k: signed(w.i32(t.at + P.place(P.names.index[t.kind], k)[0])); had = [w.things[int(c)].facts['Id'] for c in w.items(bears.at)]
    after = tuple(place(k) for k in ('currentHP', 'TemporaryAttack', 'TemporaryLevel', 'TemporaryDefense', 'TemporaryAbilityDefense')) + (had,)
    return (signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8)), ids, w.said(w.u64(out + 0x18)), signed(w.i32(out + 0x20)), signed(w.i32(out + 0x24)), signed(w.i32(out + 0x28))), handed[0] if handed else None, values, after, (bool(w.read(me.at + 0x17, 1)[0]), bool(w.read(data + 0xB0, 1)[0]), bool(w.read(data + 0xB1, 1)[0]))




def beside_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, min(len(pool), pick(*n))); p = lambda x: r.random() < x; els = list(range(1, 9))
    words = ('PUNCH', 'PUNCH', 'SWORD', 'HARP', 'ELEMENT_DAMAGE', 'AQ_BREATH', 'MON_ATTACK', 'GOBLIN_PUNCH', 'THROWING', 'COIN_ATTACK', 'BREATH1', 'MAGIC_SWORD1')
    own = pick('', '', '', 'HEALING_POTION', 'ETHER', 'THROWING', 'THROWING', 'COIN_ATTACK', 'COIN_ATTACK', 'STEAL', 'LIBRARY', 'GOBLIN_PUNCH', 'ZOMBIE', 'ELEMENT_DAMAGE', 'MAGIC_SWORD1')
    a = {'id': pick(1, 1, 1, 7, 12, 17, 18, 22, 100, 100, 400, 524, 556, 607), 'word': own, 'system': pick(1, 2, 3, 3, 3, 5), 'ai': pick(1, 1, 1, 0, 2, 4), 'accuracy': pick(0, 100, 100, 128, r.randint(0, 200)), 'type': pick(1, 2, 16, 27, 303, 5), 'element': pick(0, 0, r.randint(1, 8)),
         'elements': some(els, 0, 1, 1, 2), 'range': pick(1, 6), 'flags': some([6, 7, 8, 9, 11, 12, 13], 0, 0, 0, 1, 2)}
    party = p(.65); foe = p(.7); races = some(els, 0, 1, 1, 2, 3); level = r.randint(1, 99)
    weapon = {'word': pick(*words), 'flags': pick(0, 13), 'attack': r.randint(0, 150), 'category': pick(1, 10, 11), 'elements': some(els, 0, 1, 2), 'species': some(els, 0, 0, 1, 2), 'back': p(.3)}
    user = {'party': party, 'level': level, 'power': r.randint(1, 99), 'agility': r.randint(1, 99), 'conditions': some([FROG, SMALL, FURY, BLIND, RAISED, WIELDS, WIELDS, 3], 0, 0, 1, 1, 2, 3), 'wears': [], 'ids': [], 'abilities': [], 'pieces': [], 'corps': pick(1, 1, 2), 'races': some(els, 0, 0, 1, 2, 3), 'worn races': some(els, 0, 0, 1)}
    if party: user.update(wears=[pick(260, 50, 51, 52) for _ in range(6)], ids=some([333, 334, 336, 9], 0, 1, 2, 3), abilities=some([333, 336, 8], 0, 0, 1), pieces=[pick(28, 1, 2, 3, 4) for _ in range(3)])
    target = {'party': not foe, 'level': pick(level, r.randint(1, 99)), 'conditions': some([FROG, SMALL, 412, 610, 7, 8, 12, 17, SHIELDED, ENDS, DOLL, 5, 3], 0, 0, 0, 1, 1, 2), 'wears': [] if foe else some([183, 262, 91, 64, 75, 9], 0, 1, 2, 3), 'abilities': [] if foe else some([73, 5], 0, 1), 'defense': r.randint(0, 255), 'races': some(els, 0, 1, 1, 2, 3),
              'elements': {e: r.randint(0, 5) for e in some(els, 0, 2, 4, 8)}, 'safe': p(.5), 'corps': pick(1, 1, 2), 'stopped': p(.2), 'shell': p(.5), 'withstands': some([134, 7], 0, 0, 1)}
    item = {'element': pick(0, r.randint(1, 8)), 'attack': r.randint(0, 200), 'word': pick('HEALING_POTION', 'ETHER', 'SWORD')} if p(.45) or own == 'THROWING' and p(.7) else None
    return {'ability': a, 'word': pick(*words, own or 'SWORD'), 'A': r.randint(0, 80), 'critical': pick(0, 0, 10, 50, r.randint(0, 100)), 'weapon': weapon, 'item': item, 'user': user, 'target': target, 'chance': pick(0, 50, 100, 127, 128, r.randint(0, 200)), 'dodge': pick(0, 10, r.randint(0, 99)), 'attack': pick(0, r.randint(0, 300), r.randint(0, 2000)),
            'defense': r.randint(0, 255), 'count': pick(0, 1, 2, r.randint(0, 60)), 'shield': pick(0, r.randint(0, 60)), 'leans': p(.5), 'magic weapon': p(.35), 'own side': p(.15), 'all': p(.3), 'in battle': p(.85), 'weak': pick(0, 1, 2, 3), 'weak to': some([1, 2, 3], 0, 1, 2), 'by weapon': p(.5), 'sure': p(.15), 'times': 1.0,
            'gil': r.randint(0, 9000), 'kept': pick(0, r.randint(0, 500)), 'actor': {'ids': some([333, 7], 0, 0, 1), 'abilities': some([333, 8], 0, 0, 1)}, 'enhances': {k: some(els, 1, 2) for k in (50, 51)}, 'field': some([1, 2, 3], 0, 0, 1), 'whole': some([1, 100, 7, 22], 0, 0, 1),
            'sword': {'id': pick(50, 50, 106, 99, 107), 'word': pick('MAGIC_SWORD1', 'MAGIC_SWORD2', 'MAGIC_SWORD3', 'MAGIC_SWORD3'), 'element': r.randint(1, 8), 'on': p(.85)} if party and p(.7) else None, 'takes': p(.85), 'lays': pick(0, 0, 7, 8, 9, 10), 'hands': (pick(0, 1, 1, 30, 31), pick(0, 1, 1, 30, 31)), 'arms': some([30, 31, 32], 0, 1, 2, 3)}, {}


def beside_run(w, case, chance):
    s, tops = case; start(w, case, chance); P = w.P; M = 'Last.Data.Master.'; B = 'Last.Battle.'; U = 'Last.Data.User.'; F = CALC + 'ClacExecuteFF5'; G = 'Last.Management.'; S = 'Serial.FF5.Management.SerialBattleUtility'; Y = 'Last.Systems.GroupMasterUtility::'
    a, user, target, x, i = s['ability'], s['user'], s['target'], s['weapon'], s['item']; laid = lambda ks: w.list([row.get(k) or w.new(M + 'Condition', 0x40, Id=k + 100, ConditionType=k) for k in ks]); numbers = lambda v: w.list(v, 4); groups = {}; row = {k: w.new(M + 'Condition', 0x40, Id=k + 100, ConditionType=k) for k in (5, 34)}
    def group(v): groups[len(groups) + 1] = v; return len(groups)
    of = lambda w, n: numbers(groups.get(signed(w.arg(0)), [])); w.rule(Y + 'GetActiveAttributeList', of); w.rule(Y + 'GetContentFlagList', of); w.rule(Y + 'GetSpeciesList', of)
    u = person(w, {k: v for k, v in user.items() if k in ('level', 'power', 'agility')}, user['party']); t = person(w, {k: v for k, v in target.items() if k in ('level', 'defense')}, target['party']); bears = laid(target['conditions'])
    for th, who, conds in ((u, user, laid(user['conditions'])), (t, target, bears)):
        for k in ('ConfirmedConditionList', 'CurrentConditionList'): w.set(th, k, conds)
    w.set(u, 'ConfirmedActiveRaceList', numbers(user['races'])); w.set(u, 'ConfirmedActiveRaceListExceptWeapon', numbers(user['worn races'])); w.set(t, 'ConfirmedRaceList', numbers(target['races'])); w.set(t, 'IsAnzen', target['safe'])
    w.set(t, 'ConfirmedResistanceAttributeList', dict(target['elements'])); w.set(t, 'ConfirmedResistanceCondtionList', {k: 1 for k in target['withstands']})
    ability = w.new(M + 'Ability', Id=a['id'], ProcessProg=a['word'], SystemId=a['system'], AccuracyRate=a['accuracy'], TypeId=a['type'], AttributeId=a['element'], AttributeGroupId=group(a['elements']), RengeId=a['range'], ContentFlagGroupId=group(a['flags']))
    species = group(x['species']); arm = w.new(M + 'Weapon', Id=5, Attack=x['attack'], CategoryType=x['category'], AttributeGroupId=group(x['elements']), EffectiveSpecies=species, BackFlag=x['back'])
    item = w.new(U + 'OwnedItemData', Id=7, ContentId=7, Item=w.new(M + 'Item', AttributeId=i['element'], Id=7), Weapon=w.new(M + 'Weapon', Attack=i['attack'])) if i else 0
    thing = lambda k, piece=None: w.new(U + 'OwnedItemData', Id=k, ContentId=k, Armor=w.new(M + 'Armor', EquipJobGroupId=piece) if piece is not None else None); known = lambda ids: w.list([w.new(U + 'OwnedAbility', ability=w.new(M + 'Ability', Id=k), content=w.new(M + 'Content', Id=k)) for k in ids])
    owned = lambda who: w.new(U + 'OwnedCharacterData', EquipmentAbilitys=numbers(who['ids']), OwnedAbilityList=known(who['abilities'])); wears = lambda ks, pieces=(): w.wide([(k + 1, thing(v, pieces[k - 2] if 2 <= k < 2 + len(pieces) else None)) for k, v in enumerate(ks)])
    data = owned(user) if user['party'] else 0
    if data: w.set(data, 'EquipmentData', wears(user['wears'], user['pieces']))
    other = owned(dict(target, ids=[])) if target['party'] else 0; hand = lambda k: w.new(U + 'OwnedItemData', Weapon=w.new(M + 'Weapon', Id=k)) if k else 0
    lists = {'WeaponGroup': {k: w.new(M + 'WeaponGroup', GroupId=2 if k in s['arms'] else 1, WeaponId=k) for k in (30, 31, 32)}, 'SpeciesGroup': {k: w.new(M + 'SpeciesGroup', GroupId=g, SpeciesId=v) for k, (g, v) in enumerate([(species, v) for v in x['species']] + [(species + 50, v) for v in range(1, 9)])},
             'Condition': row}
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.wide(lists[P.instance(w.tags[w.arg(1)][1])[2][-1].split('.')[-1]].items()))
    prog = w.new(B + 'BattleExtraDesc/WeaponProgList', weapon_prog=x['word'], content_flag_group_id=x['flags']); w.rule(CALC + 'CalcMaster::GetItemProg', lambda w, n: w.new(B + 'BattleExtraDesc/ItemProgList', item_prog=i['word']) if i else 0)
    calc = w.new(F + '/CalcData', Prog=s['word'], DataA=s['A'], CriticalRate=s['critical'])
    w.rule(G + 'BattleProviderManager::get_Instance', lambda w, n: w.new(G + 'BattleProviderManager')); w.rule(G + 'BattleProviderManager::GetSerialBattleUtility', lambda w, n: w.new(S)); w.rule(S + '::IsWeaponDependentAbility', s['leans']); w.rule(S + '::IsMagicAttackWeapon', s['magic weapon'])
    w.rule('Last.Systems.AbilityUtility::GetForAiType', a['ai']); w.rule(F + '::IsStopCondition', target['stopped']); w.rule(F + '::CheckMagicSwordForAddCondition', s['lays'])
    w.rule(G + 'UserDataManager::Instance', lambda w, n: w.new(G + 'UserDataManager', OwendGil=s['gil'])); lost = []; w.set(w.plug, 'BattleAddExpPlug', w.new(B + 'BattleAddExpPlug', lostGil=s['kept'])); w.rule(B + 'BattleAddExpPlug::SetLostGil', lambda w, n: lost.append(signed(w.arg(1))) or 0)
    w.set(w.plug, 'isBattle', s['in battle']); skipped = w.list([], 8); act = w.new(B + 'BattleActData', AttackUnitData=w.new('BattlePlayerData', GetOwnedCharacterData=owned(s['actor'])), skipAddConditionUnitData=skipped); w.set(w.plug, 'BattleActExection', w.new(B + 'BattleActExection', inStagingBattleActData=act))
    desc = w.new(B + 'BattleExtraDesc', attribute_enhancement_weapon=None); w.write(desc.at + 0x70, struct.pack('<Q', w.u64(w.list([w.new(B + 'BattleExtraDesc/AttributeEnhancementWeapon', content_id=k, attribute_ids=None, bears=v) for k, v in s['enhances'].items()]).at + 0x10)))
    for k in w.items(w.u64(desc.at + 0x70)): w.write(k.at + 0x18, struct.pack('<Q', w.u64(numbers(k.facts['bears']).at + 0x10)))
    w.set(w.plug, 'BattleExtraDescController', w.new(B + 'BattleExtraDescController', desc=desc)); w.set(w.plug, 'BattleFieldConditionController', w.new(B + 'BattleFieldConditionController', currentfieldConditionList=numbers(s['field'])))
    k = s['sword']; swords = [w.new(B + 'MagicSwordConditionFunction', MsAbility=w.new(M + 'Ability', Id=k['id'], ProcessProg=k['word'], AttributeId=k['element']), isEnableUseContentFlagGroup=k['on'])] if k else []
    unit = lambda who, functions: w.new('BattlePlayerData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=who, BattleConditionFunction=w.list(functions, 8))); w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, n: w.list([unit(u, swords)] if user['party'] else [unit(t, [])]))
    w.rule(B + 'BattleUtility::GetUnitData', lambda w, n: unit(t, [w.new(B + 'BattleConditionFunction', ConditionType=610, IsLimitationCondition=True)] if target['shell'] else []))
    w.rule('System.Object::Equals', lambda w, n: w.arg(0) == w.arg(1)); w.rule('Serial.ProviderManager::get_Instance', lambda w, n: w.new('Serial.ProviderManager', MagicSwordProvider=w.new('Serial.Template.Management.MagicSwordProvider'))); w.rule('Serial.Template.Management.MagicSwordProvider::IsUseMagicSwordWeapon', s['takes'])
    w.set(w.plug, 'BattleConditionController', w.new(B + 'BattleConditionController')); w.rule(B + 'BattleConditionController::CalcEndUpdate', 0); type(w).own(w, 'CommonUtility::GetBoolRand')
    w.rule('System.ValueTuple`3::.ctor', lambda w, n: w.write(w.arg(0), struct.pack('<fiQ', w.real(1), signed(w.arg(2)), w.arg(3))) or 0)
    def eight(w, n): sp = w.reg('rsp') + 8; w.write(w.arg(0), struct.pack('<7ii', signed(w.arg(1)), signed(w.arg(2)), signed(w.arg(3)), *[signed(w.i32(sp + 0x20 + 8 * k)) for k in range(4)], 0) + w.read(w.u64(sp + 0x40), 16)); return 0
    w.rule('System.ValueTuple`8::.ctor', eight); me = w.new(F); w.static(F, 0, w.u64(numbers(s['whole']).at + 0x10)); out = w.room(0x80); weak = w.u64(numbers(s['weak to']).at + 0x10)
    w.call(P.address(P.find(F + '::SpCalc')[0]), out, me, u, t, ability, item, 0, data, other, arm, hand(s['hands'][0]), hand(s['hands'][1]), wears(target['wears']) if target['party'] else 0, user['corps'], target['corps'], s['chance'], s['dodge'], s['attack'], s['defense'], s['count'], s['shield'], calc, s['own side'], s['all'], prog, s['weak'], weak,
           struct.unpack('<I', struct.pack('<f', s['times']))[0], s['by weapon'], s['sure'], 0)
    flag = lambda k: bool(w.read(me.at + k, 1)[0]); got = [signed(w.i32(out + 4 * k)) for k in range(7)]
    return (*got, struct.unpack('<f', w.read(out + 0x20, 4))[0], signed(w.i32(out + 0x24))), (flag(0x16), flag(0x14), lost[0] if lost else None, len(w.items(skipped.at)), bool(w.read(act.at + 0x74, 1)[0]), 5 in target['conditions'] and len(w.items(bears.at)) < len(target['conditions']))



def effect_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, pick(*n)); p = lambda x: r.random() < x; els = list(range(1, 9)); name = EFFECTS[seed % len(EFFECTS)]; top = pick(1, 9, r.randint(1, 9999)); id_ = pick(5, 77, 100)
    conditions = {5: 5, 34: 34, 50: pick(5, 6), 60: 4, 61: 7, 62: 8, 409: 409}; mtop = r.randint(0, 999)
    target = {'party': p(.5), 'level': r.randint(1, 99), 'max hp': top, 'plain max hp': pick(top, r.randint(1, 9999)), 'hp': pick(0, 0, 1, r.randint(2, 9), 10, top, r.randint(0, top)), 'max mp': mtop, 'undead': p(.5), 'safe': p(.4), 'bears': some([5, 50, 34, 61, 409], 0, 1, 1, 2), 'elements': {e: r.randint(0, 5) for e in some(els, 0, 2, 4)},
              'withstands': {k: pick(0, 1, 1, 2) for k in some([5, 50, 34, 61], 0, 1, 2)}, 'wears': some([225, 266, 9], 0, 1, 1, 2)}
    return name, {'A': pick(1, 2, 3, 4, r.randint(1, 120)), 'B': r.randint(0, 99), 'C': r.randint(0, 40), 'value': r.randint(0, 9999), 'own': pick(0, 1, 2, id_), 'ability': id_, 'word': pick('BREATH2', 'BREATH1'), 'elements': some(els, 0, 1, 2), 'user': {'level': r.randint(1, 99), 'hp': r.randint(0, 9999), 'max hp': 9999, 'elements': some(els, 0, 0, 1)},
                  'target': target, 'bearer': {'hp': r.randint(0, 5000), 'max hp': r.randint(5000, 9999)}, 'all': p(.4), 'in battle': p(.75), 'field': some([1, 2, 3], 0, 1, 2), 'conditions': conditions, 'group': some([60, 61, 62, 34], 1, 2, 4), 'turned': some([61, 62, 34], 0, 1)}, {}


def effect_run(w, case, chance):
    name, s, tops = case; start(w, case, chance); P = w.P; M = 'Last.Data.Master.'; U = 'Last.Data.User.'; B = 'Last.Battle.'; user, target = s['user'], s['target']; also = {}; field = []; kind = CALC + 'AddCalc' + name
    row = {k: w.new(M + 'Condition', 0x40, Id=k, ConditionType=v) for k, v in {**s['conditions'], 102: 900}.items()}; laid = lambda ks: w.list([row[k] for k in ks])
    u = person(w, {k: user[k] for k in ('level', 'hp', 'max hp')}, True); t = person(w, {k: target[k] for k in ('level', 'hp', 'max hp')}, target['party']); parameter = person(w, s['bearer'], True)
    for k, v in (('ConfirmedMaxMp', target['max mp']), ('IsUndead', target['undead']), ('IsAnzen', target['safe']), ('BaseMaxHp', target['plain max hp']), ('ConfirmedProgLevel', target['level']), ('CurrentConditionList', laid(target['bears'])), ('ConfirmedResistanceAttributeList', dict(target['elements'])), ('ConfirmedResistanceCondtionList', dict(target['withstands']))): w.set(t, k, v)
    w.set(u, 'BaseActiveAttributeList', w.list(user['elements'], 4)); w.set(u, 'TemporaryActiveAttributeList', w.list([], 4))
    w.rule('Last.Systems.GroupMasterUtility::GetActiveAttributeList', lambda w, n: w.list(s['elements'], 4)); data = w.new(CALC + 'ClacExecuteFF5/CalcData', Prog=s['word'], DataA=s['A'], DataB=s['B'], DataC=s['C'])
    worn = w.new(U + 'OwnedCharacterData', EquipmentData=w.wide([(k + 1, w.new(U + 'OwnedItemData', Id=v, ContentId=v, content=w.new(M + 'Content', Id=v))) for k, v in enumerate(target['wears'])]))
    e = w.new(kind, user=u, target=t, targetCharaData=worn, attackCharaData=worn, ability=w.new(M + 'Ability', Id=s['ability'], AttributeGroupId=1), targetAll=s['all'], calData=data, parameterValue=s['value'], parameter=parameter); w.write(e.at + 0x60, struct.pack('<i', s['own']))
    lists = {'Condition': row, 'ConditionGroup': {k: w.new(M + 'ConditionGroup', GroupId=220 if v in s['group'] else 7, ConditionId=v) for k, v in enumerate(s['group'] + [k for k in (60, 61) if k not in s['group']])}}
    w.rule(M + 'MasterManager::GetList', lambda w, n: w.wide(lists[P.instance(w.tags[w.arg(1)][1])[2][-1].split('.')[-1]].items())); w.rule(M + 'MasterManager::GetData', lambda w, n: row[signed(w.arg(1))])
    f = w.new(B + 'BattleFieldConditionController', currentfieldConditionList=w.list(s['field'], 4), battleFieldConditionFunction={1: w.new(B + 'BattleFieldConditionFunction', other=0)}); w.set(w.plug, 'BattleFieldConditionController', f); w.set(w.plug, 'isBattle', s['in battle'])
    told = w.new('BattlePlayerData'); w.set(w.plug, 'BattleActExection', w.new(B + 'BattleActExection', inStagingBattleActData=w.new(B + 'BattleActData', AttackUnitData=told)))
    def add(w, n): d = w.things[w.arg(2)]; field.append(('add', signed(w.arg(1))) + ((signed(w.i32(d.at + 0x10)),) if name == 'Golem' else ())); return 0
    w.rule(B + 'BattleFieldConditionController::Add', add); w.rule(B + 'BattleFieldConditionController::Remove', lambda w, n: field.append(('remove', signed(w.arg(1)))) or 0)
    w.rule('Last.Data.CharacterParameterBase::set_CurrentHP', lambda w, n: also.update(hp=signed(w.arg(1))) or 0); G = 'Last.Management.BattleControllerManagement'; w.rule(G + '::Instance', lambda w, n: w.new(G, currentProvider=w.new('Last.Systems.CalcControllerProvider')))
    w.rule('Last.Systems.ICalcControllerProvider::GetAddConditionStatus', lambda w, n: w.new('Last.Systems.CalcResult', turned=signed(w.arg(1)) in s['turned'])); w.rule('Last.Systems.ICalcResult::GetHitType', lambda w, n: 2 if w.things[w.arg(0)].facts['turned'] else 0)
    out = w.call(P.address(P.find(kind + '::execute')[0]), e, 0); place = lambda k: signed(w.i32(out + k)); conds = w.u64(out + 0x18)
    grown = signed(w.i32(u.at + 0xEC)), signed(w.i32(t.at + 0xBC))
    if grown[0]: also['magic'] = grown[0]
    if grown[1]: also['max hp'] = grown[1]
    if field: also['field'] = field
    if w.i32(told.at + 0x44): also['shown'] = w.i32(told.at + 0x44)
    return (place(0x10), place(0x14), [w.things[int(c)].facts['Id'] for c in w.items(conds)] if conds else None, place(0x20), place(0x24)), also


def question_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, pick(*n)); name = ('laid', 'held', 'golem', 'weak')[seed % 4]
    return name, {'sword': pick(93, 94, 95, 100, 96, 106), 'kind': pick(0, 2, 5), 'withstands': some([10, 112, 7, 11, 5], 0, 1, 2), 'conditions': some([7, 8, 12, 17, 9, 402, 1, 5], 0, 1, 2), 'field': some([1, 2, 3], 0, 1, 2, 3), 'covered': r.random() < .8, 'user party': r.random() < .3, 'word': pick('SWORD', 'SWORD', 'GOLEM', 'MON_ATTACK', 'BREATH1'),
                  'ai': pick(1, 1, 0, 2), 'system': pick(3, 3, 1, 5), 'damage': r.randint(0, 9999), 'ability': pick(5, 6, 7), 'table': [(pick(5, 6, 7, 8), r.randint(1, 3)) for _ in range(pick(0, 1, 4))]}, {}


def question_run(w, case, chance):
    name, s, tops = case; start(w, case, chance); P = w.P; M = 'Last.Data.Master.'; B = 'Last.Battle.'; F = CALC + 'ClacExecuteFF5'; me = w.new(F); laid = lambda ks: w.list([w.new(M + 'Condition', 0x40, Id=k, ConditionType=k) for k in ks]); at = lambda n: P.address(P.find(F + '::' + n)[0])
    t = person(w, {}, name == 'golem'); w.set(t, 'ConfirmedConditionList', laid(s['conditions'])); w.set(t, 'ConfirmedResistanceCondtionList', {k: 1 for k in s['withstands']})
    if name == 'laid': two = w.call(at('CheckMagicSwordForAddCondition'), me, s['sword'], s['kind'], t); return signed(two), bool(two >> 32 & 0xFF)
    if name == 'held': return bool(w.call(at('IsStopCondition'), me, t) & 0xFF)
    ability = w.new(M + 'Ability', Id=s['ability'], SystemId=s['system'])
    if name == 'weak':
        desc = w.new(B + 'BattleExtraDesc'); rows = []
        for k, v in s['table']: th = w.new(B + 'BattleExtraDesc/AbilityProgList'); w.write(th.at + 0x10, struct.pack('<ii', k, v)); rows.append(th)
        w.write(desc.at + 0x20, struct.pack('<Q', w.u64(w.list(rows, 8).at + 0x10))); w.set(w.plug, 'BattleExtraDescController', w.new(B + 'BattleExtraDescController', desc=desc)); return signed(w.call(at('GetWeakCategori'), me, ability))
    u = person(w, {}, s['user party']); taken = []; act = w.new(B + 'BattleActData'); w.set(w.plug, 'BattleActExection', w.new(B + 'BattleActExection', inStagingBattleActData=act))
    stands = w.new(B + 'BattleFieldConditionFunction', targets=w.list([t] if s['covered'] else [], 8)); w.set(w.plug, 'BattleFieldConditionController', w.new(B + 'BattleFieldConditionController', currentfieldConditionList=w.list(s['field'], 4), battleFieldConditionFunction={1: stands}))
    w.rule(B + 'BattleFieldConditionController::CalcUpdate', lambda w, n: taken.append(signed(w.arg(1))) or 0); w.rule(B + 'BattleUtility::GetUnitType', lambda w, n: 0 if w.things[w.arg(0)].kind.endswith('PlayerCharacterParameter') else 1); w.rule('Last.Systems.AbilityUtility::GetForAiType', s['ai'])
    w.rule('System.Threading.CancellationCallbackCoreWorkArguments::.ctor', lambda w, n: w.write(w.arg(0), struct.pack('<Qi', w.arg(1), signed(w.arg(2)))) or 0)     # the pair of the answer shares its code with this one
    data = w.new(F + '/CalcData', Prog=s['word']); out = w.room(0x20); w.call(at('GolemCalc'), out, me, u, t, data, ability, laid(s['conditions']), s['damage'])
    return [w.things[int(c)].facts['Id'] for c in w.items(w.u64(out))], signed(w.i32(out + 8)), taken[0] if taken else None, bool(w.read(act.at + 0xB8, 1)[0])


RULES = [
    ('a number by its formula', [CALC + n + '::Calculation' for n in ('CalcStatus*',)], (CALC + 'CalcStatus*',), formula, formula_case, formula_run, lambda K, c, d: formula(K, *c[:2], d)),
    ('what weapons, conditions, equipment and abilities do to the numbers', CALC + 'ClacExecuteFF5::SpCalc', (CALC + 'ClacExecuteFF5::SpCalc', CALC + 'ClacExecuteFF5/<>c::*', CALC + 'ClacExecuteFF5/<>c__DisplayClass27*'), beside, beside_case, beside_run, lambda K, c, d: beside(K, c[0], d)),
    ('what a word does besides its damage', CALC + 'AddCalc*::execute', (CALC + 'AddCalc*', CALC + 'AddStatus*', 'Last.Battle.BattleUtility::GetOneDigitDamageResult'), effect, effect_case, effect_run, lambda K, c, d: effect(K, c[0], c[1], d)),
    ('four small questions: a condition on a blade, who cannot move, the golem, what an ability is strong against', [CALC + 'ClacExecuteFF5::' + n for n in ('CheckMagicSwordForAddCondition', 'IsStopCondition', 'GolemCalc', 'GetWeakCategori')],
     tuple(CALC + 'ClacExecuteFF5' + n for n in ('::CheckMagicSwordForAddCondition', '::IsStopCondition', '::GolemCalc', '::GetWeakCategori', '/<>c__DisplayClass33*')), question, question_case, question_run, lambda K, c, d: question(K, c[0], c[1], d)),
    ('one action on one target', CALC + 'ClacExecuteFF5::MainExecution', (CALC + 'ClacExecuteFF5::MainExecution', CALC + 'ClacExecuteFF5/<>c::*', CALC + 'ClacExecuteFF5/<>c__DisplayClass26*'), action, action_case, action_run, lambda K, c, d: action(K, c[0], d)),
]


def lines(P):
    """{word: [names of its formulas and effects]} read out of the program without running it (P: pr_program.Program): the texts that CalcMaster lays into its lists, in their order. Each is looked at twice, once for its kind and once to lay it down."""
    at, end = P.extent(P.address(P.find(CALC + 'CalcMaster::.cctor')[0])); code = P.b[P.off(at):P.off(at) + end - at]; out = {}; held = []; key = False
    for m in re.finditer(rb'[\x48\x4c]\x8b[\x05\x0d\x15\x1d\x25\x2d\x35\x3d]', code):             # a slot of the program is loaded
        k = m.start(); found = P.slot(at + k + 7 + struct.unpack_from('<i', code, k + 3)[0])
        if not found: continue
        what, x = found
        if what == 'instance' and x.endswith('::Add'): key = True
        elif what == 'class' and x == 'string[]': held = []
        elif what == 'text' and key:                                      # what follows Add is the word
            if held:
                if held[::2] != held[1::2]: raise ValueError('%s: its list is not laid down as expected' % x)
                out[x] = held[::2]
            held = []; key = False
        elif what == 'text': held.append(x)
    return out


def main():
    if len(sys.argv) != 2 or sys.argv[1].startswith('-'): print(__doc__); return 2
    import pr_rules
    w = pr_rules.world(sys.argv[1], ()); start(w, ({},), None); things, words = table(w)
    for k, v in words.items(): print('%-20s %s' % (k, '  '.join(v)))
    print('%d words, %d formulas and effects' % (len(words), len(things))); return 0


if __name__ == '__main__': sys.exit(main())
