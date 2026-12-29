#!/usr/bin/env python3
"""FINAL FANTASY VI (Pixel Remaster): the abilities that the game knows by a word of its own (ProcessProg), written out; pr_rules.py tests them.

    python3 -B tools/pr_rules.py GAME_FOLDER                  # the rules beside the program (docs/games/pr-rules.md)
"""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import half, signed, start

OWNER = 'Serial.FF6.Calc.UniqueUpdateParameterProvider'                   # as the makers write it
NON, HIT, MISS, ZERO, GIVES = -1, 0, 2, 3, 4                              # Last.Systems.HitType: nothing to tell, hit, miss, no effect, healing
DEAD, STONE = 5, 11                                                       # Last.Defaine.ConditionType; the numbers below are of the same list
ROTTEN, SEIZED, VANISH, SKETCHED, CUT, SLAIN, REVIVED, ENOUGH = 34, 627, 604, 620, 660, 679, 680, 673
BERET, BALL = 23, 19                                                      # what doubles Sketch, in the place on the head; the super ball


def handed(value, kind, target):
    """What a stone target makes of an answer: nothing at all, but for a miss (ExchangeValueForCondition)."""
    return (0, kind if kind == GIVES else ZERO) if STONE in target['conditions'] and kind != MISS else (value, kind)


def word(K, name, s, draw):
    """What a word does (HitCalc): the answer for each fighter (value, kind of hit, blows), what else happens, and what the calculator of spells and blows is asked.

    s: user, targets, party (fighters {party, level, hp, max hp, mp, max mp, undead, conditions, withstands {condition: 1 = never}, elements, seized by, variables, silent}), ability {id, A, B, C, elements, flags},
    item (id of a thing used, or None), answers (those of the calculator, one after the other: (value, kind, blows)), steps, gil, lost gil, ..."""
    out, own, also, asked = {}, {}, [], []; user, targets, ability = s['user'], s['targets'], s['ability']; replies = iter(s['answers']); first = targets[0]
    def ask(*question): asked.append(question); return next(replies)
    def settle(who, value, kind, blows, target): out[who] = (*handed(value, kind, target), blows)
    dead = [DEAD in t['conditions'] for t in targets]; party = lambda k: user['party'] if k == 'user' else targets[k]['party']
    if name in ('SM_ERASER', 'WALK_COUNT'):                               # always lands: nothing, or a thirty-second of the steps walked
        v = cut(s['steps'], 32) if name == 'WALK_COUNT' else 0
        for k, t in enumerate(targets): settle(k, v, HIT, 0, t)
    elif name == 'CHADSWITCH': out[0] = (0, HIT, 0)
    elif name == 'GOLEM':
        for k in range(len(targets)): out[k] = (0, NON, 0)
    elif name == 'FLARE_STAR':                                            # the level of each target times eighty, shared among all of them
        for k, t in enumerate(targets):
            if dead[k]: out[k] = (0, NON, 0); continue
            v, answer = s['elements'][k]; settle(k, min(v, 9999), ZERO if answer == 3 else HIT, 1, t); also.append(('elements', k, cut(t['level'] * 80, len(targets)), ability['elements']))
    elif name == 'CHAKRA':                                                # the user's HP, shared among the others; hurts the undead
        share = cut(user['hp'], len(targets) - 1) if len(targets) > 1 else 0
        for k, t in enumerate(targets):
            if dead[k]: out['user' if t.get('self') else k] = (0, MISS, 0)
            elif t.get('self'): out['user'] = (0, NON, 0)
            else: settle(k, share, HIT if t['undead'] else GIVES, 1, t)
    elif name == 'ff6_ability_sketch':                                    # the better the level, the surer; then one of the monster's own moves
        chance = (user['level'] + 20 - first['level']) * 5 * (2 if user['party'] and s['beret'] else 1); monster = not first['party']
        if SKETCHED in first['withstands'] or monster and not first['group'] or VANISH in first['conditions'] or draw(0, 101) >= chance: settle(0, 0, MISS, 0, dict(first, conditions=[]))
        else:
            rows = [x for x in s['moves'] if monster and x['group'] == first['group']]; at = draw(0, sum(x['weight'] for x in rows)); pick = None
            for x in rows:
                at -= x['weight']
                if at < 0: pick = x; break
            aim = s['aims'] if pick else None
            if pick and pick['roulette']: aim = s['roulette']
            if pick and pick['ability'] == 1:
                also.append(('blow',))
                if aim is not None and user['party']: also.append(('weapon', first['monster'] + 50))
            if aim is not None: also.append(('acts', pick['ability'], aim))
    elif name == 'FixedDamage': _v, kind, blows = ask('spell', 0, 0, 0); settle(0, 1000, kind, blows, first)
    elif name in ('SM_RAGNAROK', 'SM_RAGNAROK_ITEM'):                     # turns a monster into a thing: each monster has its chance in percent
        row = None if first['party'] else s['melts'].get(first['monster'])
        if row is not None and draw(0, 10000) < row * 100: out[0] = (0, HIT, 1)
    elif name == 'DISCHORD':                                              # halves the level, but not of a target that withstands death
        _v, kind, blows = ask('spell', 0, 0, 0)
        if first['withstands'].get(DEAD) == 1: _v, kind, blows = ask('fixed', MISS)
        out[0] = (cut(first['level'], 2), kind, blows)
    elif name == 'DRAGON':                                                # drinks HP and MP: never more than one side has and the other can hold
        v, kind, _n = ask('spell', 0, ability['A'], 0)
        if kind == MISS: settle(0, 0, MISS, 0, first)
        else:
            sign = -1 if s['reversed'] else 1; giver, taker = (user, first) if s['reversed'] else (first, user); hp = sign * min(v, giver['hp'], taker['max hp'] - taker['hp'])
            v, kind2, blows2 = ask('spell', 100, ability['B'], 0); mp = sign * min(v, giver['mp'], taker['max mp'] - taker['mp'])
            other = {ZERO: GIVES, GIVES: ZERO}; empty = GIVES if s['reversed'] else ZERO
            out[0], out['user'] = ((hp, kind, _n), (-hp, kind, 1)) if hp else ((0, empty, 1), (0, other[empty], 1))
            own[0], own['user'] = ((mp, kind2, blows2), (-mp, kind2, 1)) if mp else ((0, empty, 1), (0, other[empty], 1))
    elif name == 'StealAttack':                                           # a blow that also steals
        v, kind, blows = ask('blow'); settle(0, v, kind, blows, first)
        if kind != MISS:
            _v, stolen, _n = ask('steal'); also.append(('steal', stolen != MISS))
            if s['takes'] == 1: also.append(('takes',))
    elif name == 'GIL_THROW':                                             # thirty gil for each level, twice as much in damage, shared
        purse = s['gil'] - s['lost gil'] if user['party'] else s['purse']; paid = min(purse, user['level'] * 30)
        if paid <= 0:
            for k in range(len(targets)): out[k] = (0, NON, 0)
        else:
            share = max(cut(paid * 2, len(targets)), 1)
            for k, t in enumerate(targets):
                if t['shuts out']: out[k] = (0, MISS, 0)
                else: settle(k, *ask('fixed spell', share), t)
            if any(kind == HIT for _v, kind, _n in out.values()): also.append(('pays', paid))
    elif name == 'GAST_SMOKE':                                            # makes a zombie, of the dead and the undead alone
        for k, t in enumerate(targets):
            if not (dead[k] or t['undead']) or not t['addable'] or 4 not in ability['flags'] and t['withstands'].get(ROTTEN) == 1: out[k] = (0, MISS, 0)
            else: out[k] = ask('fixed', HIT)
    elif name in ('SWORD_THAT_CUTS_IRON', 'ASSASIN_WEAPON'):              # one blow in four cuts apart: on top of the answers that the blow has given already
        for k, t in enumerate(targets):
            v, kind, blows = out[k] = s['struck'][k]
            if ability['id'] != 1 or name == 'SWORD_THAT_CUTS_IRON' and not (s['iron'] and user['party']) or kind == MISS: continue
            if name == 'ASSASIN_WEAPON':
                if t['withstands'].get(REVIVED if t['undead'] else SLAIN) == 1: continue
                if t['undead']: also += [('hp', k, t['max hp']), ('bears', k, REVIVED)]; continue
            if draw(0, 101) >= 25: continue
            answer = ask('condition', CUT if name == 'SWORD_THAT_CUTS_IRON' else DEAD)
            if answer[1] == MISS: continue
            out[k] = answer
            if t['party'] and name == 'SWORD_THAT_CUTS_IRON': also.append(('hp', k, 0)); continue
            if t['hp'] == 0: also.append(('hp', k, 1))
            also.append(('bears', k, CUT if name == 'SWORD_THAT_CUTS_IRON' else SLAIN))
    elif name == 'BARRIERCHANGE':                                         # one element weak, one drunk up, the others without effect
        for k, t in enumerate(targets):
            free = list(range(1, 9)); weak = free.pop(draw(0, 8)); drinks = free[draw(0, 7)]; now = dict(t['elements'], **{}); now.update({e: 3 for e in range(1, 9)}); now.update({weak: 1, drinks: 4}); also.append(('barrier', k, weak, now)); out['user'] = (0, NON, 0)
            if not t['party']: also.append(('variable', k, 7, 0))
            if t['walled'] and not t['party']: also.append(('clears', k))
    elif name == 'ForceField':                                            # another element shut out, until all eight are
        free = [e for e in range(1, 9) if e not in s['shut out']]; pick = draw(0, len(free))
        if s['field'] is False: also.append(('field',))
        if free:
            pick = free[pick]; also.append(('shuts out', pick))
            for k, t in enumerate(targets):
                out[k] = (0, HIT, 0)
                if t['weak'] == pick: also.append(('weak', k, -1))
    elif name == 'USE_HAMON_TARGET_HEIST_PLAYER':
        free = [k for k, t in enumerate(s['party']) if t['hasted']]
        if free: also.append(('acts', 159, ('party', free[draw(0, len(free))])))
        else: out['user'] = (0, NON, 0)
    elif name == 'THROW_PLAYER':                                          # lets go of whom the user holds
        for k, t in enumerate(s['party']):
            if t['held']: also += [('frees', ('party', k), SEIZED), ('targets', ('party', k))]; out['party', k] = (0, NON, 0)
        also += [('variable', 'user', k, 0) for k in (3, 4) if user['variables'][k]]; own['user'] = (0, NON, 0)
    elif name in VARIABLES or name in ('ATB_CHANGE', 'MOVE'):             # nothing to see: a number that the monster keeps, or its gauge
        (out if name == 'MOVE' else own)['user'] = (0, NON, 0); a, b, c = ability['A'], ability['B'], ability['C']; have = user['variables']
        new = {'CRANE_BATTLE_VARIABLE_CALC': {3: have[3] + 1}, 'VARGAS_BATTLE_VARIABLE_CALC': {2: have[2] + 1}, 'IFRIT_SHIVA_BATTLE_VARIABLE_CALC': {4: 0}, 'ADD_VARIABLE_CALC': {b: have[b] + c}, 'SET_VARIABLE_CALC': {b: c}}.get(name, {})
        if name == 'ADD_VARIABLE_CALC_TWO_DIMENTIONAL': new = {a: have[a] + c}; new[b] = new.get(b, have[b]) + c
        also += [('variable', 'user', k, v) for k, v in sorted(new.items()) if v != have[k]]
        if name == 'ATB_CHANGE': also.append(('gauge', min(max(a, 0), 100)))
    elif name in ('BATTLE_FORCE', 'BATTLE_FORCE_ON_SAVE'): also.append(('fight ends', name == 'BATTLE_FORCE_ON_SAVE'))
    if s['item'] == BALL:                                                 # the super ball bounces: 1 to 32 hits of 256, wherever they land
        balls = [0] * len(targets)
        for _ in range(draw(0, 32) + 1): balls[draw(0, len(targets))] += 1
        for k, n in enumerate(balls):
            spot = 'user' if targets[k].get('self') else k
            if n: settle(spot, *ask('fixed spell', n * 256), targets[k])
            else: out[spot] = (0, NON, 0)
        also.append(('targets', ['user' if targets[k].get('self') else k for k, n in enumerate(balls) if n]))
    return out, own, sorted(also, key=repr), asked


LOSES = ('WALK_COUNT', 'FixedDamage', 'GIL_THROW', 'FLARE_STAR', 'StealAttack')      # the target loses the answer in HP


def after(K, name, s, draw):
    """What a word leaves behind on one target, once its answers stand (UpdateParameter).

    s: user, target, mine and theirs (the answers for the two), mine too and theirs too (the second ones, of MP), things (what a monster can be turned into), item."""
    user, target, out = s['user'], s['target'], []; change = lambda who, what, v: out.append(('changes', who, what, v))
    if name in LOSES: change('target', 'hp', -s['theirs'])
    elif name == 'CHAKRA': change('target', 'hp', -s['theirs'] if target['undead'] else s['theirs'])
    elif name == 'DISCHORD': change('target', 'level', -s['theirs']); out.append(('keeps', 'target', 'level', -s['theirs']))
    elif name == 'DRAGON':
        for who, sign in (('user', -1), ('target', 1)): change(who, 'hp', sign * s['mine']); change(who, 'mp', sign * s['mine too'])
    elif name in ('SM_RAGNAROK', 'SM_RAGNAROK_ITEM'):                     # any of the four things; the ability of the sword gives the first or the third alone
        pool = s['things'] if name == 'SM_RAGNAROK' else [s['things'][0], s['things'][2]]; out.append(('drops', pool[draw(0, len(pool))], 1)); change('target', 'hp', -target['hp'])
    elif name == 'SM_ERASER':
        out.append(('hp', 'target', 0))
        if DEAD not in target['conditions']: out.append(('lays', 'target', DEAD))
    elif name == 'CHADSWITCH': out.append(('bears', 'user', ENOUGH))
    elif name == 'GAST_SMOKE' and target['withstands'].get(ROTTEN) != 1: out.append(('bears', 'target', ROTTEN))
    if s['item'] == BALL: change('target', 'hp', -s['theirs'])
    return sorted(out)


def before(K, name, s, draw):
    """What a word does before its answers are worked out (FixedTarget): whom it meets, what it sets up. s: user, enemies (those that cannot be aimed at are marked), random (the act aims by chance), A."""
    if name == 'StealAttack' and s['random']: free = [k for k, t in enumerate(s['enemies']) if not t['out of reach']]; return [('targets', free[draw(0, len(free))])]      # somebody has to be within reach: the program asks no further
    if name == 'GOLEM': return [('was there',)] * s['golem'] + [('golem', s['user']['hp'])]       # as many HP as the one who called him has now
    if name == 'MOVE': return [('stands', s['A'] + s['at'][0], *s['at'][1:])]
    return []


def levels(K, name, level, gil):
    """Whether a spell for levels strikes (IsAppliedLevelCondition): the level can be divided by the number in the word, or by the last digit of the party's gil."""
    by = gil % 10 if name == 'LEVEL_RANDOM_HOLY' else int(name[5:])
    return by > 0 and level % by == 0


def rises(K, s):
    """Whether what kills heals this undead target instead (CheckOverrideUnnableFightToUndead). s: undead, party, kinds (of its conditions), relics (their numbers among the armor), ability {id, type, word} or None, item or None."""
    a = s['ability']
    if not s['undead'] or a and (a['type'] == 3 or a['id'] in KILL_ALL): return False
    if a and a['word'] == 'LEVEL5' and s['party'] and ROTTEN not in s['kinds'] and LICH in s['relics']: return False       # who is undead by the ring alone dies of Lv. 5 Death
    return s['item'] not in KILL_TOO


def tentacle(K, who, party):
    """The word ALIVE_PLAYER_TO_USE_TAKOASHI: a tentacle is meant for one member (by number); it goes there if he can still fight, else where the act aims anyway (None)."""
    k = next((k for k, x in enumerate(party) if x['number'] == who), None)
    return None if k is None or party[k]['out'] else k


def cut(v, by): return int(v / by) if by else 0


KILL_ALL, KILL_TOO, LICH = (215, 216, 141, 20, 163, 205, 235, 236, 115), (33, 87), 124                         # abilities and things that kill the undead as well; number of the Lich Ring among the armor
VARIABLES = ('CRANE_BATTLE_VARIABLE_CALC', 'IFRIT_SHIVA_BATTLE_VARIABLE_CALC', 'VARGAS_BATTLE_VARIABLE_CALC', 'ADD_VARIABLE_CALC', 'ADD_VARIABLE_CALC_TWO_DIMENTIONAL', 'SET_VARIABLE_CALC')
WORDS = ('SM_ERASER', 'WALK_COUNT', 'CHADSWITCH', 'GOLEM', 'FLARE_STAR', 'CHAKRA', 'FixedDamage', 'SM_RAGNAROK', 'SM_RAGNAROK_ITEM', 'DISCHORD', 'DRAGON', 'StealAttack', 'GIL_THROW', 'GAST_SMOKE', 'SWORD_THAT_CUTS_IRON', 'ASSASIN_WEAPON', 'BARRIERCHANGE', 'ForceField',
         'USE_HAMON_TARGET_HEIST_PLAYER', 'THROW_PLAYER', 'ff6_ability_sketch', 'ff6_ability_sketch', 'ATB_CHANGE', 'MOVE', 'BATTLE_FORCE', 'BATTLE_FORCE_ON_SAVE', '') + VARIABLES


# -- the test against the program

def fighter(r, party=None):
    pick = lambda *v: r.choice(v); top, mtop = r.randint(1, 9999), r.randint(0, 999)
    return {'party': r.random() < .5 if party is None else party, 'level': r.randint(1, 99), 'max hp': top, 'hp': pick(top, 0, r.randint(0, top)), 'max mp': mtop, 'mp': pick(mtop, 0, r.randint(0, mtop)), 'undead': r.random() < .25,
            'conditions': r.sample([DEAD, STONE, VANISH, 9, 34], pick(0, 0, 0, 1, 1, 2)), 'withstands': {k: pick(0, 1, 2) for k in r.sample([DEAD, ROTTEN, SKETCHED, REVIVED, SLAIN], pick(0, 1, 2, 3))},
            'elements': {e: pick(0, 1, 2, 3, 4) for e in r.sample(range(1, 9), pick(0, 1, 4, 8))}, 'monster': r.randint(1, 5), 'weak': r.randint(0, 8), 'addable': r.random() < .8, 'shuts out': r.random() < .2, 'walled': r.random() < .3, 'held': r.random() < .4, 'hasted': r.random() < .5}


def word_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); p = lambda x: r.random() < x; name = WORDS[seed % len(WORDS)]; many = pick(1, 1, 2, 3, 4); monster = name in VARIABLES + ('THROW_PLAYER',)
    s = {'user': fighter(r, False if monster else None), 'targets': [fighter(r) for _ in range(many)], 'party': [fighter(r, True) for _ in range(pick(1, 2, 3, 4))], 'ability': {'id': pick(1, 1, 1, 2), 'A': r.randint(0, 7), 'B': r.randint(0, 7), 'C': r.randint(0, 50), 'elements': r.sample(range(1, 9), pick(1, 1, 2)), 'flags': r.sample([1, 2, 4, 5], pick(0, 1, 2))},
         'item': BALL if name == '' else pick(None, None, None, None, 5, BALL), 'answers': [(r.randint(0, 9999), pick(0, 0, 1, 2, 3, 4), pick(0, 1, 2)) for _ in range(12)], 'struck': [(r.randint(0, 9999), pick(0, 0, 0, 1, 2, 3), pick(1, 2)) for _ in range(many)], 'steps': r.randint(0, 9999999),
         'elements': [(r.randint(0, 20000), pick(0, 1, 2, 3)) for _ in range(many)], 'melts': {k: pick(0, 25, 50, 75, 100) for k in r.sample(range(1, 5), 3)}, 'reversed': p(.4), 'takes': pick(0, 1, 1, 2), 'gil': pick(0, r.randint(0, 5000), r.randint(0, 9999999)), 'lost gil': pick(0, 0, r.randint(0, 5000)), 'purse': pick(0, r.randint(0, 5000)), 'iron': p(.8), 'arm': pick(1, 2),
         'field': pick(False, True), 'beret': p(.4), 'aims': pick(None, 0, 1, 2), 'roulette': pick(None, 3), 'moves': [{'group': r.randint(1, 3), 'weight': pick(0, 25, 50, 100), 'ability': pick(1, 1, 5, 6), 'roulette': p(.2)} for _ in range(8)]}
    for x in s['moves']: x['roulette'] = x['ability'] == 6                # one ability, one way to aim
    s['shut out'] = sorted(r.sample(range(1, 9), pick(1, 2, 4, 7, 8))) if s['field'] else []; s['user']['variables'] = [r.randint(0, 20) for _ in range(8)]
    group = {k: r.randint(0, 3) for k in range(1, 6)}                     # of a monster, so the same for all of one kind
    for who in (s['user'], *s['targets'], *s['party']): who['group'] = group[who['monster']]
    if name == 'ATB_CHANGE': s['ability']['A'] = r.randint(-20, 130)
    if name == 'CHAKRA' and p(.8): s['targets'][0] = dict(s['user'], self=True)
    return name, s, {}


SPOTS = {'max hp': 'ConfirmedMaxHp', 'level': 'ConfirmedLevel', 'hp': 'currentHP', 'mp': 'currentMP', 'max mp': 'ConfirmedMaxMp', 'undead': 'IsUndead'}


def number(kind): return kind if kind == DEAD else kind + 1000            # the row of a condition has a number of its own; only that of KO is also its kind, and the program counts on it


def unit(w, who, name):
    """A fighter as the program keeps it: the unit, what stands behind it, and its numbers."""
    B = 'Last.Battle.'; M = 'Last.Data.Master.'; row = lambda k: w.rows.setdefault(k, w.new(M + 'Condition', 0x40, Id=number(k), ConditionType=k)); bears = w.list([row(k) for k in who['conditions']]); at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v)))
    p = w.new('Last.Data.' + ('PlayerCharacterParameter' if who['party'] else 'EnemyCharacterParameter'), **{SPOTS[k]: v for k, v in who.items() if k in SPOTS})
    for k, v in (('ConfirmedConditionList', bears), ('ConfirmedResistanceCondtionList', {number(k): v for k, v in who['withstands'].items()}), ('ConfirmedResistanceAttributeList', dict(who['elements'])), ('IsAddable', who['addable'])): w.set(p, k, v)
    at(p, 0x88, w.list([row(k) for k in who['conditions']])); at(p, 0x130, dict(who['elements'])); w.write(p.at + 0x138, struct.pack('<i', who['weak']))
    if 'variables' in who and not who['party'] or name != 'user' and not who['party']: at(p, 0x170, w.u64(w.list(who.get('variables', [9] * 8), 4).at + 0x10))
    kind = lambda k, about=0: w.new(B + 'BattleConditionFunction', ConditionType=k, IsInvalidAbility=about == 'shut', IsTargetedUnit=about == 'held'); marks = [kind(9)] + [kind(8, 'shut')] * who['shuts out'] + [kind(678)] * who['walled'] + [kind(SEIZED, 'held')] * who['held'] + [kind(SEIZED)] * (not who['held'])
    info = w.new(B + 'BattleUnitDataInfo', GetConfirmedConditionType=w.list([1, 15] if who['hasted'] else [1, 2], 4)); at(info, 0x10, p); at(info, 0x28, w.list(marks)); at(info, 0x48, w.new(B + 'BattleTempParameter'))
    u = w.new('BattlePlayerData' if who['party'] else B + 'BattleEnemyData'); at(u, 0x30, info)
    if not who['party']: w.monsters.append(w.new(M + 'Monster', Id=who['monster'], ReleaseAbilityRandomGroupId=who['group'])); at(u, 0x60, w.monsters[-1])
    for th in (u, p, info, *marks, info.at and w.things[w.u64(info.at + 0x48)]): w.named[th.at & 0xFFFFFFFF] = name
    return u


def word_run(w, case, chance):
    name, s, tops = case; start(w, case, chance); P = w.P; B = 'Last.Battle.'; I = 'Last.Systems.ICalcControllerProvider::'; Y = 'Last.Systems.ICalcResult::'; M = 'Last.Data.Master.'; S = 'Last.Systems.'; w.rows, w.named, w.monsters = {}, {}, []; also, asked = [], []; replies = iter(s['answers']); a = s['ability']
    at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); who = lambda k: w.named[w.arg(k) & 0xFFFFFFFF]; note = lambda *v: also.append(v) or 0
    ability = w.new(M + 'Ability', Id=a['id'], ProcessProg=name, DataA=a['A'], DataB=a['B'], DataC=a['C'], AttributeGroupId=1 if len(a['elements']) > 1 else 0, AttributeId=(a['elements'] or [0])[0], ContentFlagGroupId=1)
    item = w.new('Last.Data.User.OwnedItemData', Item=w.new(M + 'Item', Id=s['item'])) if s['item'] else None; me = w.new(OWNER, ability=ability); at(me, 0x18, ability); at(me, 0x20, item)
    user = unit(w, s['user'], 'user'); targets = [user if t.get('self') else unit(w, t, k) for k, t in enumerate(s['targets'])]; party = [unit(w, t, ('party', k)) for k, t in enumerate(s['party'])]; act = w.new(B + 'BattleActData', GetFightAttackArmType=s['arm']); block = lambda units: w.u64(w.list(units).at + 0x10)
    at(act, 0x10, user); at(act, 0x18, block(targets)); at(act, 0x58, w.list([ability])); at(act, 0x60, w.list([item] if item else [])); G = 'Last.Management.BattleControllerManagement'; R = S + 'CalcResult'; X = 'Last.Management.UserDataManager'; told = lambda k: lambda w, n: w.things[w.arg(0)].facts['told'][k]
    held = lambda word: w.new('Last.Data.User.OwnedItemData', Weapon=w.new(M + 'Weapon', ProcessProg=word)); hat = w.new('Last.Data.User.OwnedItemData'); w.write(hat.at + 0x1c, struct.pack('<i', BERET if s['beret'] else BERET + 1)); data = w.new('Last.Data.User.OwnedCharacterData')
    w.set(data, 'EquipmentData', w.wide([(k, held('SWORD_THAT_CUTS_IRON' if s['iron'] and k == s['arm'] else '')) for k in (1, 2)] + [(4, hat)])); user.facts['GetOwnedCharacterData'] = data if s['user']['party'] else None
    def settle(w, n): far = n.startswith(S + 'ICalc'); w.things[w.arg(0)].facts['told'] = tuple(signed(w.arg(k)) for k in ((1, 4, 5) if far else (1, 2, 3))); return 0
    def change(w, n): f = w.things[w.arg(0)].facts; f['told'] = (signed(w.arg(1)), *f['told'][1:]); return 0
    def ask(what, *places):
        def f(w, n): asked.append((what, *(signed(w.arg(k)) for k in places))); return w.new(R, told=next(replies))
        return f
    def lay(w, n): asked.append(('condition', next(k for k in w.rows if number(k) == signed(w.arg(1))))); return w.new(R, told=next(replies))
    def elements(w, n): t = who(3); arr = w.arg(2); also.append(('elements', t, signed(w.arg(1)), [w.i32(arr + 0x20 + 4 * k) for k in range(w.i32(arr + 0x18))])); v, answer = s['elements'][t]; return (v & 0xFFFFFFFF) | answer << 32
    def table(w, n):
        if 'AbilityRandomGroup' in str(w.P.instance(w.tags[w.arg(1)][1])): return w.wide([(k, w.new(M + 'AbilityRandomGroup', GroupId=x['group'], InvocationRate=x['weight'], AbilityId=x['ability'])) for k, x in enumerate(s['moves'])])
        return w.wide([(k, w.rows.setdefault(k, w.new(M + 'Condition', 0x40, Id=number(k), ConditionType=k))) for k in (1, DEAD, ROTTEN, SKETCHED, CUT, SLAIN, REVIVED)])
    def found(w, n):
        k = signed(w.arg(1))
        if 'Monster' in str(w.P.instance(w.tags[w.arg(2)][1])): return next(x for x in w.monsters if x.facts['Id'] == k)
        return w.new(M + 'Ability', Id=k, RengeId=15 if k == 6 else 2) if k else 0
    aimed = lambda k: 0 if k is None else w.aims.setdefault(k, w.room(0x30))
    def acts(w, n): w.picked = ([x.facts['Id'] for x in w.items(w.arg(4))][0], next((k for k, v in w.aims.items() if v == w.arg(2)), None) if w.arg(2) in w.aims.values() else w.named[w.items(w.arg(2))[0].at & 0xFFFFFFFF]); return 0
    w.aims = {}
    for n, answer in {R + '::.ctor': 0, R + '::SetStatus': settle, Y + 'SetStatus': settle, Y + 'GetHitType': told(1), Y + 'GetHitCount': told(2), Y + 'GetValue': told(0), Y + 'SetValue': change, OWNER + '::Log': 0, 'System.String::Format': lambda w, n: w.text(''), 'System.String::Concat': lambda w, n: w.text(''),
                      G + '::Instance': lambda w, n: w.new(G, currentProvider=w.new(S + 'CalcControllerProvider')), I + 'SetStatus': 0, I + 'GetMagicStatus': ask('spell', 1, 4, 5), I + 'GetFixedStatus': ask('fixed', 1), I + 'GetFixedBaseValueMagicStatus': ask('fixed spell', 1), I + 'GetAddConditionStatus': lay,
                      I + 'GetFightStatus': ask('blow'), I + 'GetStealStatus': ask('steal'), X + '::Instance': lambda w, n: w.new(X), X + '::get_Steps': s['steps'], X + '::get_OwendGil': s['gil'], B + 'CalcExecuteFF6::DamageAppliedResistanceAttribute': elements, S + 'GroupMasterUtility::GetActiveAttributeList': lambda w, n: w.list(a['elements'], 4),
                      S + 'GroupMasterUtility::GetContentFlagList': lambda w, n: w.list(a['flags'], 4), B + 'BattleEnemyData::GetHaveGil': s['purse'], B + 'BattleUtility::IsReverseRecovery': s['reversed'], B + 'BattleUtility::GetUnitType': lambda w, n: 0 if w.things[w.arg(0)].kind == 'BattlePlayerData' else 1,
                      M + 'MasterManager::GetList': table, M + 'MasterManager::GetData': found, B + 'BattleActData::.ctor': acts, 'Last.Battle.ActUtility::GetDefaultTarget': lambda w, n: aimed(s['aims']) if w.arg(0) else 0, 'Last.Battle.Function.TargetFunction::GetRouletteOfDeathTargetOnlyEnemy': lambda w, n: aimed(s['roulette']),
                      'Misc.MiscAssetDescAccessor::get_Desc': lambda w, n: w.desc, B + 'BattleStatusControl::UpdateWeapon': lambda w, n: note('weapon', w.i32(w.arg(1) + 0x78)),
                      'Last.Data.CharacterParameterBase::set_CurrentHP': lambda w, n: note('hp', who(0), signed(w.arg(1))), B + 'BattleActData::ChangeTargetUnits': lambda w, n: note('targets', who(1) if w.arg(1) & 0xFFFFFFFF in w.named else [w.named[int(u) & 0xFFFFFFFF] for u in w.items(w.arg(1))]), B + 'BattleUtility::RemoveAllConditions': lambda w, n: note('frees', who(0), signed(w.arg(1))),
                      B + 'BattlePlugManager::GetPlayerUnits': lambda w, n: block(party), B + 'BattleProgressATB::ChangeATBGaugeByUnitData': lambda w, n: note('gauge', int(w.real(2))), B + 'BattleEndJugment::Force': lambda w, n: note('fight ends', False), B + 'BattleEndJugment::ForceOnSave': lambda w, n: note('fight ends', True),
                      B + 'BattleAddExpPlug::AddPlayerSideLostGil': lambda w, n: note('pays', signed(w.arg(1))), B + 'BattleEnemyData::AddLostGil': lambda w, n: note('pays', signed(w.arg(1))), B + 'Function.BattleFunction52FF6::StealItem': lambda w, n: note('steal', bool(w.arg(0) & 0xFF)) or w.ragged, B + 'Function.BattleFunction52FF6::AddStealItem': lambda w, n: note('takes'),
                      B + 'BattleFieldConditionController::CheckEnableFieldCondition': s['field'], B + 'BattleFieldConditionController::Add': lambda w, n: note('field'), B + 'ForceFieldFieldConditionFunction::GetForceFieldInvalidAttribute': lambda w, n: w.list(s['shut out'], 4), B + 'ForceFieldFieldConditionFunction::AddForceFieldInvalidAttribute': lambda w, n: note('shuts out', signed(w.arg(1))),
                      B + 'BattleStatusControl::UpdateTempParamter': 0, B + 'BattleConditionFunction::ClearAttributeList': lambda w, n: note('clears', who(0)), 'Last.Data.EnemyCharacterParameter::ChangeResistanceAttributeList': 0, B + 'BattleTempParameter::SetTempAttribute': lambda w, n: w.barrier.setdefault(who(0), {}).__setitem__(signed(w.arg(1)), signed(w.arg(2))) or 0,
                      B + 'BattleActExection::SetBattleActData': lambda w, n: note('acts', *w.picked)}.items(): w.rule(n, answer)
    w.barrier = {}; w.ragged = w.room(0x20); w.write(w.ragged + 0x10, struct.pack('<i', s['takes'])); plug = w.plug
    desc = w.new(B + 'BattleExtraDesc'); at(desc, 0x38, w.list([w.new(B + 'BattleExtraDesc/MonsterExchangeItem', monster_id=k, weight_id=k + 10) for k in s['melts']])); at(desc, 0x30, w.list([w.new(B + 'BattleExtraDesc/MonsterExchangeWeight', weight_id=k + 10, weight=float(v)) for k, v in s['melts'].items()]))
    ec = w.new(B + 'BattleExtraDescController'); at(ec, 0x10, desc); at(plug, 0x90, ec); progress = w.new(B + 'BattleProgressATB'); at(plug, 0x78, progress); at(plug, 0xA8, w.new(B + 'BattleEndJugment')); exp = w.new(B + 'BattleAddExpPlug'); w.write(exp.at + 0x1c, struct.pack('<i', s['lost gil'])); at(plug, 0xC0, exp)
    field = w.new(B + 'BattleFieldConditionController'); at(field, 0x18, w.wide([(4, w.new(B + 'ForceFieldFieldConditionFunction'))])); at(plug, 0x88, field); at(plug, 0x70, w.new(B + 'BattleStatusControl')); at(plug, 0x98, w.new(B + 'BattleActExection'))
    w.desc = w.new('Misc.MiscAssetDesc'); at(w.desc, 0x100, w.list([w.new('Misc.MiscAssetDesc/LikeMonsterFightAttackParam', monster_id=k, weapon_id=k + 50) for k in range(1, 6)])); w.write(act.at + 0xa4, struct.pack('<i', 3))
    results, attacks = w.wide([]), w.wide([]); spot = w.room(16); w.write(spot, struct.pack('<QQ', results, attacks)); struck = [(u.at, w.new(R, told=v)) for u, v in zip(targets, s['struck'])]
    if name in ('SWORD_THAT_CUTS_IRON', 'ASSASIN_WEAPON'): w.things[results].facts['pairs'].update(dict(struck))
    w.static(OWNER, 0, w.u64(w.list(list(range(1, 9)), 4).at + 0x10)); keeps = [(k, w.u64(w.u64(w.u64(u.at + 0x30) + 0x10) + 0x170), t.get('variables', [9] * 8)) for k, u, t in [('user', user, s['user']), *zip(range(9), targets, s['targets'])] if not t['party']]
    w.call(P.address(P.find(OWNER + '::HitCalc')[0]), me, act, spot, spot + 8, w.text(name), 0); answers = lambda d: {w.named[k & 0xFFFFFFFF]: v.facts.get('told') for k, v in w.things[d].facts['pairs'].items()}
    if w.i32(act.at + 0xa4) == 0: also.append(('blow',))
    also += [('variable', k, n, w.i32(arr + 0x20 + 4 * n)) for k, arr, was in keeps for n in range(8) if w.i32(arr + 0x20 + 4 * n) != was[n]]
    also += [('barrier', k, w.i32(w.u64(w.u64(u.at + 0x30) + 0x10) + 0x138), w.barrier[k]) for k, u in enumerate(targets) if k in w.barrier] if name == 'BARRIERCHANGE' else [('weak', k, -1) for k, u in enumerate(targets) if w.i32(w.u64(w.u64(u.at + 0x30) + 0x10) + 0x138) == -1]
    for k, u in enumerate(targets): rows = w.things[w.u64(w.u64(w.u64(u.at + 0x30) + 0x10) + 0x88)].facts['items']; also += [('bears', k, r.facts['ConditionType']) for r in rows[len(s['targets'][k]['conditions']):]]
    return answers(results), answers(attacks), sorted(also, key=repr), asked


TYPES = {1: 'level', 2: 'hp', 3: 'mp'}                                    # Last.Defaine.ParameterType
LEAVES = LOSES + ('CHAKRA', 'DISCHORD', 'DRAGON', 'SM_RAGNAROK', 'SM_RAGNAROK_ITEM', 'SM_ERASER', 'CHADSWITCH', 'GAST_SMOKE', '', 'BARRIERCHANGE', 'MOVE')


def after_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); v = lambda: r.randint(-999, 9999); name = LEAVES[seed % len(LEAVES)]
    return name, {'user': fighter(r), 'target': fighter(r, False if 'RAGNAROK' in name else None), 'mine': v(), 'theirs': v(), 'mine too': v(), 'theirs too': v(), 'things': r.sample(range(1, 200), 4), 'item': BALL if name == '' else pick(None, None, 5)}, {}


def after_run(w, case, chance):
    name, s, tops = case; start(w, case, chance); P = w.P; B = 'Last.Battle.'; M = 'Last.Data.Master.'; S = 'Last.Systems.'; U = B + 'BattleUtility::'; w.rows, w.named, w.monsters = {}, {}, []; out = []; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); who = lambda k: w.named[w.arg(k) & 0xFFFFFFFF]; note = lambda *v: out.append(v) or 0
    s['user'].setdefault('group', 1); s['target'].setdefault('group', 1); units = {k: unit(w, s[k], k) for k in ('user', 'target')}; me = w.new(OWNER); at(me, 0x20, w.new('Last.Data.User.OwnedItemData', Item=w.new(M + 'Item', Id=s['item'])) if s['item'] else None); result = lambda v: w.new(S + 'CalcResult', told=v)
    dicts = [w.wide([(units['user'].at, result(s[a])), (units['target'].at, result(s[b]))]) for a, b in (('mine', 'theirs'), ('mine too', 'theirs too'))]; row = lambda k: w.rows.setdefault(k, w.new(M + 'Condition', 0x40, Id=number(k), ConditionType=k)); desc = w.new(B + 'BattleExtraDesc')
    x = w.new(B + 'BattleExtraDesc/MonsterExchangeItem', monster_id=s['target']['monster'], weight_id=1); at(x, 0x18, w.u64(w.list(s['things'], 4).at + 0x10)); at(desc, 0x38, w.list([x])); ec = w.new(B + 'BattleExtraDescController'); at(ec, 0x10, desc); at(w.plug, 0x90, ec); at(w.plug, 0xB8, w.new(B + 'BattleItemDropPlug')); at(w.plug, 0x80, w.new(B + 'BattleConditionController'))
    drop = lambda w, n: w.write(w.arg(0) + 0x10, struct.pack('<ii', signed(w.arg(1)), signed(w.arg(2)))) or 0
    for n, answer in {S + 'ICalcResult::GetValue': lambda w, n: w.things[w.arg(0)].facts['told'], U + 'ChangeTemporaryParameter': lambda w, n: note('changes', who(0), TYPES[signed(w.arg(1))], signed(w.arg(2))), B + 'BattleTempParameter::SetTempParameter': lambda w, n: note('keeps', who(0), TYPES[signed(w.arg(1))], signed(w.arg(2))), OWNER + '::Log': 0,
                      M + 'MasterManager::GetList': lambda w, n: w.wide([(k, row(k)) for k in (1, DEAD, ROTTEN, ENOUGH)]), 'Last.Data.CharacterParameterBase::set_CurrentHP': lambda w, n: note('hp', who(0), signed(w.arg(1))), B + 'BattleConditionController::InterruptAddCondition': lambda w, n: note('lays', who(1), signed(w.arg(2))),
                      'Last.Data.DropItemData::.ctor': drop, B + 'BattleItemDropPlug::SetLotData': lambda w, n: note('drops', w.i32(w.arg(1) + 0x10), w.i32(w.arg(1) + 0x14)), 'System.String::Format': lambda w, n: w.text(''), 'System.String::Concat': lambda w, n: w.text('')}.items(): w.rule(n, answer)
    w.call(P.address(P.find(OWNER + '::UpdateParameter', 5)[0]), me, units['user'], units['target'], dicts[0], dicts[1], w.text(name), 0)
    for k, u in units.items(): rows = w.things[w.u64(w.u64(w.u64(u.at + 0x30) + 0x10) + 0x88)].facts['items']; out += [('bears', k, x.facts['ConditionType']) for x in rows[len(s[k]['conditions']):]]
    return sorted(out)


def before_case(seed):
    r = random.Random(seed); names = ('StealAttack', 'GOLEM', 'MOVE', 'ULTIMA_WEAPON', 'CHAKRA', 'GAST_SMOKE', 'ff6_ability_sketch'); return names[seed % len(names)], {'user': fighter(r), 'enemies': [dict(fighter(r, False), **{'out of reach': k > 0 and r.random() < .4}) for k in range(r.randint(1, 6))], 'random': r.random() < .7, 'A': r.randint(-50, 50), 'at': [float(r.randint(-100, 100)) for _ in range(3)], 'golem': r.random() < .4}, {}


def before_run(w, case, chance):
    name, s, tops = case; start(w, case, chance); P = w.P; B = 'Last.Battle.'; M = 'Last.Data.Master.'; w.rows, w.named, w.monsters = {}, {}, []; out = []; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); note = lambda *v: out.append(v) or 0
    for x in (s['user'], *s['enemies']): x.setdefault('group', 1)
    user = unit(w, s['user'], 'user'); enemies = [unit(w, t, k) for k, t in enumerate(s['enemies'])]; act = w.new(B + 'BattleActData'); at(act, 0x10, user); w.write(act.at + 0xa4, struct.pack('<i', int(s['random']))); me = w.new(OWNER); at(me, 0x18, w.new(M + 'Ability', Id=1, DataA=s['A'])); at(w.things[w.u64(user.at + 0x30)], 0x18, w.new('UnityEngine.Component'))
    F = B + 'BattleFieldConditionController'; golem = w.new(B + 'GolemFieldConditionFunction'); field = w.new(F); at(field, 0x10, w.list([1, 4] if s['golem'] else [4], 4)); at(field, 0x18, w.wide([(1, golem)])); at(w.plug, 0x88, field); place = lambda w, n: w.write(w.arg(0), struct.pack('<3f', *s['at'])) or w.arg(0); w.gone = []
    for n, answer in {B + 'Function.TargetFunction::CommonExtractTarget': 0, B + 'BattlePlugManager::GetEnemyUnits': lambda w, n: w.u64(w.list(enemies).at + 0x10), B + 'BattleUtility::IsNotTargeting': lambda w, n: s['enemies'][w.named[w.arg(0) & 0xFFFFFFFF]]['out of reach'], B + 'BattleActData::ChangeTargetUnits': lambda w, n: note('targets', w.named[(w.arg(1) if w.arg(1) & 0xFFFFFFFF in w.named else int(w.items(w.arg(1))[0])) & 0xFFFFFFFF]),
                      F + '::Remove': lambda w, n: note('was there'), F + '::Add': lambda w, n: note('golem', w.i32(w.arg(2) + 0x10)), B + 'GolemFieldConditionFunction::SetParameter': 0, 'UnityEngine.Component::get_transform': lambda w, n: w.new('UnityEngine.Transform'), 'UnityEngine.Transform::get_localPosition': place,
                      'UnityEngine.Transform::set_localPosition': lambda w, n: note('stands', *struct.unpack('<3f', w.read(w.arg(1), 12))), 'Last.Battle.Calc.FieldConditionData::.ctor': 0, OWNER + '::Log': 0}.items(): w.rule(n, answer)
    w.call(P.address(P.find(OWNER + '::FixedTarget')[0]), me, act, w.text(name), 0); return out


OWN = (OWNER + '::*', OWNER + '/<>c::*', OWNER + '/<>c__DisplayClass17_0::*', OWNER + '/<>c__DisplayClass17_1::*', OWNER + '/<>c__DisplayClass19_0::*', OWNER + '/<>c__DisplayClass47_0::*', 'Last.Battle.BattleUtility::CheckHaveCondition', '<PrivateImplementationDetails>::ComputeStringHash')
def levels_case(seed): r = random.Random(seed); return r.choice(('LEVEL3', 'LEVEL4', 'LEVEL5', 'LEVEL_RANDOM_HOLY', 'LEVEL_RANDOM_HOLY')), r.choice((r.randint(1, 99), 60)), r.choice((0, 10, r.randint(0, 9999999))), {}


def levels_run(w, case, chance):
    name, level, gil, tops = case; start(w, case, chance); X = 'Last.Management.UserDataManager'; w.rule(X + '::Instance', lambda w, n: w.new(X)); w.rule(X + '::get_OwendGil', gil); w.rule('System.String::Substring', lambda w, n: w.text(w.said(w.arg(0))[signed(w.arg(1)):])); w.rule('System.Int32::Parse', lambda w, n: int(w.said(w.arg(0))))
    return bool(w.call(w.P.address(w.P.find(LEVEL)[0]), w.new('Last.Data.Master.Ability', Id=1, ProcessProg=name), w.new('Last.Data.EnemyCharacterParameter', ConfirmedLevel=level), 0) & 0xFF)


def rises_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); near = list(KILL_ALL)
    return {'undead': r.random() < .9, 'party': r.random() < .6, 'kinds': r.sample([ROTTEN, 7, 15], pick(0, 1, 1)), 'relics': [pick(None, LICH, LICH + 1), pick(None, LICH, LICH + 1)], 'ability': pick(None, *[{'id': pick(1, 300, *near), 'type': pick(2, 2, 2, 3, 4), 'word': pick('LEVEL5', 'LEVEL5', 'LEVEL4', '')}] * 4), 'item': pick(None, None, 33, 87, 5)}, {}


def rises_run(w, case, chance):
    s, tops = case; start(w, case, chance); P = w.P; M = 'Last.Data.Master.'; U = 'Last.Data.User.'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v)))
    for n in (KILLS.split('::')[0] + '::.cctor', 'Serial.FF6.Management.ParameterProvider::.cctor'): type(w).own(w, n); w.call(P.address(P.find(n)[0]))
    t = w.new('Last.Data.' + ('PlayerCharacterParameter' if s['party'] else 'EnemyCharacterParameter'), IsUndead=s['undead']); at(t, 0x88, w.list([w.new(M + 'Condition', 0x40, Id=number(k), ConditionType=k) for k in s['kinds']])); wears = []
    for k, v in enumerate(s['relics']): th = w.new(U + 'OwnedItemData'); at(th, 0x58, w.new(M + 'Armor', Id=v) if v else None); wears.append((5 + k, th))
    data = w.new(U + 'OwnedCharacterData'); at(data, 0x38, w.wide(wears)); at(t, 0x188, data) if s['party'] else None; a = s['ability']; item = None
    if s['item']: item = w.new(U + 'OwnedItemData'); at(item, 0x48, w.new(M + 'Item', Id=s['item']))
    return bool(w.call(P.address(P.find(KILLS)[0]), 0, 0, t, w.new(M + 'Ability', Id=a['id'], TypeId=a['type'], ProcessProg=a['word']) if a else 0, item or 0, 0) & 0xFF)


def tentacle_case(seed): r = random.Random(seed); return r.randint(1, 15), [{'number': n, 'out': r.random() < .4} for n in r.sample(range(1, 16), r.randint(1, 4))] , {}


def tentacle_run(w, case, chance):
    who, party, tops = case; start(w, case, chance); P = w.P; B = 'Last.Battle.'; M = 'Last.Data.Master.'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); units = []; got = []
    for x in party:
        u = w.new('BattlePlayerData'); p = w.new('Last.Data.PlayerCharacterParameter', out=x['out']); info = w.new(B + 'BattleUnitDataInfo'); at(info, 0x10, p); at(u, 0x30, info); at(u, 0x60, w.new('Last.Data.User.OwnedCharacterData', characterStatusId=x['number'])); units.append(u)
    act = w.new(B + 'BattleActData'); at(act, 0x58, w.list([w.new(M + 'Ability', Id=1, ProcessProg='ALIVE_PLAYER_TO_USE_TAKOASHI', DataC=who)])); w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, n: w.u64(w.list(units).at + 0x10))
    w.rule('Last.Systems.ConditionUtility::IsGameOverByUnit', lambda w, n: w.things[w.arg(0)].facts['out']); w.rule(B + 'BattleActData::ChangeTargetUnits', lambda w, n: got.append(next(k for k, u in enumerate(units) if u.at == w.arg(1))) or 0)
    w.call(P.address(P.find(AIMS)[0]), 0, act, 0); return got[0] if got else None


LEVEL, KILLS, AIMS = 'Last.Battle.CalcControllerSpecialConditions::IsAppliedLevelCondition', 'Serial.FF6.Battle.AddConditionFunctionSerial::CheckOverrideUnnableFightToUndead', 'Serial.FF6.Management.SerialBattleUtility::UniqueExtractTarget'
PARTS = [OWNER + '::HitCalc' + n for n in ('', 'AlwaysHit', 'AlwaysNon', 'BarrierChange', 'AssasinWeapon', 'GilThrow', 'ForceField', 'GastSmoke', 'SwordThatCutsIron', 'SuperBall', 'UseHamonTargetHeistPlayer')] + [OWNER + '::IsResistanceSketch', OWNER + '::ExchangeValueForCondition']
RULES = [
    ('the abilities with a word of their own', PARTS, OWN, word, word_case, word_run, lambda K, c, d: word(K, *c[:2], d)),
    ('what such a word leaves behind', [OWNER + '::UpdateParameter', OWNER + '::UpdateParameterGastSmoke'], OWN, after, after_case, after_run, lambda K, c, d: after(K, *c[:2], d)),
    ('what such a word does first', OWNER + '::FixedTarget', OWN, before, before_case, before_run, lambda K, c, d: before(K, *c[:2], d)),
    ('whether a spell for levels strikes', LEVEL, (LEVEL,), levels, levels_case, levels_run, lambda K, c, d: levels(K, *c[:3])),
    ('whether what kills heals the undead', KILLS, (KILLS, 'Last.Battle.BattleUtility::CheckHaveCondition'), rises, rises_case, rises_run, lambda K, c, d: rises(K, c[0])),
    ('whom a tentacle grasps', AIMS, (AIMS, AIMS.split('::')[0] + '/<>c__DisplayClass23_0::*'), tentacle, tentacle_case, tentacle_run, lambda K, c, d: tentacle(K, *c[:2])),
]
