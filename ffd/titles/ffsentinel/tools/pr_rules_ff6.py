#!/usr/bin/env python3
"""The rules of battle of FINAL FANTASY VI (Pixel Remaster), written out; pr_rules.py tests them against the program and keeps cases of them.

    python3 -B tools/pr_rules.py GAME_FOLDER                  # the rules beside the program (docs/games/pr-rules.md)
"""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pr_rules_ff6_words
from pr_rules_ff5 import half, signed, single, start

FF6 = 'Last.Battle.CalcExecuteFF6'                                        # as the makers write it
HIT, CRITICAL, MISS, ZERO = range(4)                                      # Last.Systems.HitType; -1: none
WEAK, HALVES, IMMUNE, ABSORBS = 1, 2, 3, 4                                # Last.Defaine.ResistanceAttributeType
ORDER = [4, 3, 402, 403, 2, 401, 1]                                       # which of several answers to several elements counts (Last.Systems.ResistanceUtility)
HASTE = 15
SHELL, UNTOUCHED = 412, 656                                               # Last.Defaine.ConditionType: Shell, NoDamage
TRANCE, SURE, LUCKY, HINDERED = (621, 684), (7, 11, 603, 17, 604), (12, 630, 34, 9, 602, 16), (407, 4, 10, 15)
#            in Trance; asleep, stone, frozen, stopped, vanished; confused, charmed, zombie, blind, Reraise, slow; sap, near death, poisoned, hasted
BLIND, DEFENDS, CHARGED, CURSED, BERSERK, PROTECT, SMALL, FROG, AIMED_AT = 9, 1, 421, 406, 410, 19, 401, 402, 615
FALLEN, ROTTEN, POISON = (7, 11, 603, 17), 34, 10                         # who cannot dodge a blow; a zombie, whose blows poison and blind
FIGHT, LANDS, AIM, CAPTURE, THROWS = 4, 16, 18, 608, 609                  # Last.Defaine.Master.AbilityType: Fight, coming down from a jump, Aim, Mug, Throw
ROWLESS = (124, 127, 130, 1383, 1384, 1385, 1386, 1387, 1388)            # ability ids that strike as hard from the back row
MP_HIT = 5
NEVER_MISSES, ALWAYS_HIT = 443, 444                                       # of the one who acts, of the target
EARRINGS = (98, 104)                                                      # content ids of what strengthens magic: a quarter each


def cut(v, by=256):
    """A whole number divided as the program does it: towards 0."""
    return int(v / by)


# -- the rules

def element(K, damage, attributes, target, forbidden):
    """What the elements of a blow make of its damage on this target (DamageAppliedResistanceAttribute): (damage, kind of answer).

    target: elements {id: answer}, weak (the element that WallChange opens, or 0); forbidden: the elements that a force field keeps out, or None."""
    best, kind = 9999, 0
    for e, v in target['elements'].items():
        if e not in attributes: continue
        place = ORDER.index(v) if v in ORDER else -1
        if place < best: best = place; kind = v
    if kind != ABSORBS and target['weak'] in attributes: return damage * 2, WEAK
    if forbidden is not None and kind < 3 and set(forbidden) & set(attributes): return 0, IMMUNE
    if kind == WEAK: return damage * 2, WEAK
    if kind == HALVES: return half(damage), HALVES
    if kind in (IMMUNE, 402): return 0, kind
    if kind in (ABSORBS, 403): return -damage, kind
    return damage, 0


def evades(K, chance, flags, target, draw):
    """Whether a spell that only lays a condition gets through (AddConditionExection): the kind of hit."""
    chance = 255 if 1 in flags else min(chance, 255)
    if chance >= 255: return HIT
    p = cut((128 - target['magic evasion']) * 2 * chance)
    return HIT if cut(draw(0, 256) * 100) < p else MISS


def spell(K, s, draw):
    """The damage of a spell, or how much healing gives back (MagicExecution; RecoveryExection hands over to it): (damage, kind of hit, whether it landed).

    s: user {party, level, magic, power, conditions, earrings}, target {party, level, magic, power, conditions, elements, weak, magic defense, magic evasion}, base, chance, elements (None: none asked), flags, fix (0, 1: as it is, 2: base damage only), by strength,
    sketch, all targets (how many), only all (the range takes in everybody only), corps, scroll, pierces, heals, defended, whole, in battle, critical, field (what a force field keeps out, or None), immune."""
    u, t, flags = s['user'], s['target'], s['flags']; mine, theirs = set(u['conditions']), set(t['conditions'])
    if s['immune']: return 0, MISS, 0
    if UNTOUCHED in theirs: return 0, ZERO, 0
    who = t if s['sketch'] else u; power = who['power' if s['by strength'] else 'magic']
    if not s['sketch'] and not u['party']: v = cut(int(single(single(who['level']) * single(single(power * s['base']) * 1.5))), 32)
    else: v = cut(who['level'] * power * s['base'], 32)
    v = min(v + s['base'] * 4, 0xFFFF)
    if s['corps']: v = int(v * .5)
    if u['earrings']: v = int(single(single(v) * single(single(u['earrings'] * .25) + 1)))
    if mine & set(TRANCE): v *= 2
    chance = 255 if 1 in flags or s['scroll'] else min(s['chance'], 255); landed = 0
    if chance < 255:
        evasion = t['magic evasion']
        if NEVER_MISSES in mine or ALWAYS_HIT in theirs or theirs & set(SURE): chance = 255; evasion = 0
        else:
            if theirs & set(LUCKY): chance = min(255, int(chance * 1.25))
            if theirs & set(HINDERED): chance = min(255, int(chance * .75))
        p = cut((128 - evasion) * 2 * chance); landed = int(cut(draw(0, 256) * 100) < p)
    if chance >= 255: landed = 1
    if not landed: return 0, MISS, 0
    if s['fix'] == 2: return min(v, 9999), HIT, landed
    pierced = False
    if s['fix'] == 0:
        v = cut(v * (draw(0, 32) + 224)) + 1
        pierced = 5 in flags or s['pierces'] or s['heals'] and not s['defended']
        if not pierced:
            v = cut(v * (255 - t['magic defense'])) + 1
            if v and SHELL in theirs: v = cut(v * 170) + 1
        if s['critical']: v *= 2
        if u['party'] and t['party'] and not s['heals']: v = int(v * .5)
    elif s['fix'] == 1: v = s['base']
    if not pierced and theirs & set(TRANCE): v = half(v)
    if s['elements'] is not None: v = element(K, v, s['elements'], t, s['field'])[0]
    v = min(v, 0xFFFF)
    if (2 in flags or s['whole']) and v > 0: v = max(v, 1)
    elif s['targets'] == 1: pass
    elif s['targets'] > 1 and v: v = max(int(v * .5), 1) if v > 0 else min(int(v * .5), -1)
    v = min(v, 9999)
    return v, HIT if v else ZERO, landed


def tapir(K, s, draw):
    """Tapir, the word BAKU (UniqueExection): (what it gives back, kind of hit), and the conditions it takes away.

    s: bears (condition ids of the target), wakes (the condition that it is about: sleep), max hp, value (of the ability), group (condition ids that it takes away), kind (what a fixed healing says about this target)."""
    asleep = s['wakes'] in s['bears']
    if not asleep and HASTE not in s['bears']: v, kind = 0, MISS
    else: v, kind = (s['value'] if asleep else int(s['max hp'] * .125)), s['kind']
    gone = [c for c in s['bears'] if c in s['group']]
    if gone: kind = 4 if kind == 4 else HIT
    return (v, kind), sorted(gone)


def throw(K, level, weapon, target, forbidden, draw):
    """A weapon thrown (ThrowExecution)."""
    v = weapon['attack'] * level + draw(0, 99)
    return min(element(K, v, [weapon['element']], target, forbidden)[0], 9999)


def steal(K, mine, theirs, glove, draw):
    """Steal (StealExecution): (0, which of the three things, kind of hit)."""
    chance = single(single(single(single(mine) + 50) - single(theirs)) / 99); chance = single(chance * 100); number = draw(0, 101)
    if glove: chance = single(chance + chance)
    if not chance > number: return 0, 0, -1
    rates = [K['MONSTER_STEAL_RATE_%d' % k] for k in (1, 2, 3)]; left = draw(0, sum(rates))
    for k, v in enumerate(rates):
        left -= v
        if left < 0: return 0, k + 1, HIT
    return 0, len(rates), HIT


def blow(K, s, draw):
    """One blow (PhysicalExecution): (damage, kind of hit, 1 if it came to a blow, conditions laid), and what else changes.

    s: user {party, level, attack, armed attack, power, critical, armed critical, accuracy, armed accuracy, conditions, hp, max hp, mp, max mp, species, both hands, elements}, target {party, attack, level, defense, evasion, conditions, elements, species, hp, max hp, mp, max mp, undead,
    withstands, addable}, ability {id (0: none, a thing is used), word, A, base, type}, item (None or {base, weapon attack, accuracy, machine, element, weapon element}), arm {elements, species, dice, heals, drains, drains mp, mp critical}, flags, plain (an ordinary attack), weapon move, sketch, bracelet, ultima, knife,
    rear, their rear, jump, ignores rows, correction, pierces, targets, whole, rampage, turned away, golem, side, accessories [factor of three kinds], hawk (0 to 3), jump factor, in battle."""
    u, t, a, item, arm, flags = s['user'], s['target'], s['ability'], s['item'], s['arm'], s['flags']; mine, theirs = set(u['conditions']), set(t['conditions']); also = {}; laid = []
    kind_of = a['type']; throws = kind_of == THROWS; plain, move = s['plain'], s['weapon move']; sure = False
    chance = min(u['accuracy'], 255); nameless = a['id'] == 0; base = (item['base'] if item else 0) if nameless else a['base']; critical = u['critical']; sketch = s['sketch'] and s['in battle']; elements = []
    if sketch: plain = move = False
    elif u['party']:
        chance = min(u['armed accuracy'], 255); critical = u['armed critical']
        if plain and not s['rampage']: elements = list(arm['elements'])
    if item and item['machine']: chance = min(item['accuracy'], 255); critical = 0; sure = True
    if throws: chance = 255
    if chance == 255: sure = True
    if UNTOUCHED in theirs: return (0, ZERO, 0, []), also
    if s['turned away']: return (0, HIT, 0, []), also
    hawk = 1.0
    if move:
        if arm['dice'] is not None:
            v = arm['dice']; return (int(v * 1.5) if BERSERK in mine else v, HIT, 1, []), also
        hawk = {2: 1.5, 3: 3.0}.get(s['hawk'], 1.0)
    if kind_of == CAPTURE and arm['dice'] is not None: return (0, MISS, 1, []), also
    # the damage to begin with
    level = t['level'] if sketch else u['level']
    if u['party']:
        if sketch: attack = t['attack'] + base; power = 2 * (draw(0, 8) + 56)
        else:
            attack = base; power = 2 * u['power']
            if throws: attack += item['weapon attack'] if item else 0
            elif plain: attack += u['attack'] if u['both hands'] else u['armed attack']
        power = min(power, 255)
        v = single(single(single(single(level * level) * single(power + attack)) * .00390625) * 1.5); v = int(single(single(v % 65536) + single(attack)))
    else:
        attack = u['attack'] + base; power = draw(0, 8) + 56
        v = int(single(single(single(power + attack * 4) * single(single(level) ** 2)) * .00390625))
    if not s['ignores rows'] and not s['jump'] and s['rear'] and a['id'] not in ROWLESS and not throws: v = int(v * .5)
    times = lambda f: int(single(single(v) * f)); certain = False; first, second, third = [single(x) for x in s['accessories']]
    if first > 0 and kind_of == FIGHT: v = times(first); certain = True
    if second > 0 and kind_of == FIGHT: v = times(second)
    if third > 0: v = times(third)
    if hawk > 1: v = times(hawk)
    if s['jump factor'] > 1: v = times(s['jump factor'])
    ultima = move and s['ultima']
    if not ultima:
        if mine & set(TRANCE): v *= 2
        if BERSERK in mine: v = int(v * 1.5)
    if a['word'] == 'multiply': v = int(a['A'] * v * .01)
    # does it land
    if BLIND in mine and not sure: chance = half(chance)
    if s['bracelet'] and not sure: chance = half(chance)
    evasion = 0 if kind_of == AIM else t['evasion']
    if certain or NEVER_MISSES in mine or AIMED_AT in mine or ALWAYS_HIT in theirs or 1 in flags or theirs & set(FALLEN) or s['side']: chance = 255; evasion = 0
    elif not sure:
        if theirs & set(LUCKY): chance = min(255, int(chance * 1.25))
        if theirs & set(HINDERED): chance = min(255, int(chance * .75))
    if CHARGED in mine: v *= 2
    if CURSED in mine: v = half(v)
    r = draw(0, 32) + 224; q = cut(v); v = int(single(single(single((v - 256 * q) * r) * .00390625) + single(q * r)))
    if chance < 255:
        p = cut((128 - evasion) * 2 * chance)
        if cut(draw(0, 256) * 100) >= p: return (0, MISS, 0, []), also
    # what the target sets against it
    if not (ultima or 5 in flags or move and s['knife'] or s['pierces']):
        if PROTECT in theirs: q = cut(v); v = cut((v - 256 * q) * 170) + q * 170
        if not arm['heals'] and not throws: v = cut(v * (255 - t['defense'])) + 1
        if not s['ignores rows'] and s['their rear']: v = int(v * .5)
        if DEFENDS in theirs: v = int(v * .5)
        if u['party'] and t['party']: v = int(v * .5)
        if s['side']: v = int(v * 1.5)
    if theirs & {SMALL, FROG}: v *= 2
    if u['party']: bears = [item['weapon element'] if throws else item['element']] if item else elements
    else: bears = u['elements']
    how = {v_ for e, v_ in t['elements'].items() if e in bears}; own_kind = not u['party'] and set(u['species']) & set(t['species']); bane = u['party'] and not nameless and kind_of in (LANDS, FIGHT) and set(arm['species']) & set(t['species'])
    if ABSORBS in how: v = -v
    elif IMMUNE in how: return (0, ZERO, 1, []), also
    elif HALVES in how: v = half(v)
    elif WEAK in how: v *= 2
    elif bane: pass
    elif own_kind: v = half(v)
    if ultima:
        f = single(single((cut(u['hp']) + 1) * u['level']) / single(cut(u['max hp']) + 1)) % 256; q = cut(v); low = int(single(single(v - 256 * q) * f)); high = int(single(single(q) * f)) + cut(low); v = cut(high * 256 + low - 256 * cut(low), 64) + 1
    # a critical blow
    kind = HIT; hard = False
    if plain and not certain and arm['mp critical'] is not None: also['mp'] = u['mp'] - arm['mp critical']; hard = True
    elif bane or a['word'] == 'IMP_CRITICAL': hard = True
    else: hard = critical > draw(0, 100)
    if hard: v *= 2; kind = CRITICAL
    if move and s['knife']: v -= int((u['max hp'] - u['hp']) * -1.2)
    v = int(single(single(v) * single(s['correction'])))
    if s['whole'] or 2 in flags and v > 0: v = max(v, 1)
    elif s['targets'] > 1 and v > 0: v = max(int(v * .5), 1)
    v = max(-9999, min(v, 9999))
    if move and not nameless:
        if arm['heals'] and v >= 0: v = -v
        if arm['drains'] and a['id'] != 9:
            who = t if t['undead'] else u; v = min(v, who['max hp'] - who['hp'])
        if arm['drains mp']:
            giver, taker = (u, t) if t['undead'] else (t, u); v = min(v, giver['mp'])
            if taker['max mp'] == taker['mp']: v = 0
            kind = MP_HIT
    if v == 0: kind = ZERO
    if move and ROTTEN in mine:
        for c in (POISON, BLIND):
            if draw(0, 16) == 0 and t['withstands'].get(c, 0) != 1 and t['addable']: laid.append(c)
    if s['golem']: also['golem'] = v; v = 0; laid = []; kind = HIT
    if throws: v = int(single(single(v) + single(v)))
    return (v, kind, 1, laid), also


SCROLL, GENJI, STRONG, GAUNTLET = (114,), (112,), (99, 104), (111,)       # content ids: Master's Scroll, Genji Glove, Gigas Glove and Hero's Ring, Gauntlet
MP_WEAPONS, HEALING, DRILLS, BARE = (29, 28, 14, 25, 61), (53,), (35, 33), 93       # weapon ids: Ragnarok, Lightbringer, Rune Blade, Organyx, Punisher; Healing Rod; item ids of two machines; content id of an empty hand
NO_MP_BLOW = (9, 21, 22, 104, 246, 253)                                   # ability ids that never pay MP for a critical blow


def helper(K, name, s, draw):
    """The small questions that a blow asks (Last.Battle.CalcExecuteCorrection).

    s: hands [what the right and the left hold: None or {weapon id, word, content id, category, both hands}], arm (1 right, 2 left), wears (content ids of the two relics), level, mp, commands, esper, ability, second (the second strike of two), landing, item."""
    held = s['hands'][s['arm'] - 1] if s['arm'] in (1, 2) else None; weapon = held['weapon'] if held else None; count = lambda ids: sum(x in ids for x in s['wears'])
    if name == 'dice':
        n = {'DICE': 2, 'CHEAT_DICE': 3}.get(held['word'] if held else '', 0)
        if not n: return False, 0
        eyes = [draw(1, 7) for _ in range(n)]; v = 1
        for x in eyes: v *= x
        if len(set(eyes)) == 1: v = eyes[0] ** (n + 1)
        return True, min(v * s['level'] * 2, 9999)
    if name == 'mp':
        if weapon not in MP_WEAPONS or not (s['esper'] or {7, 31} & set(s['commands'])) or s['ability'] in NO_MP_BLOW: return False, 0
        cost = draw(0, 11) + 10; return s['mp'] >= cost, cost
    if name == 'relic':
        kind = s['kind']
        if not count((SCROLL, GENJI, STRONG, GAUNTLET)[kind]): return 0.0
        if kind == 0: return .5
        if kind == 1: return .75 if s['second'] else 0.0
        if kind == 2: return 1.25
        a, b = s['hands']; full = b if a and a['content'] == BARE else a if b and b['content'] == BARE else None
        return 2.0 if full and full['both hands'] and full['content'] != BARE else 0.0
    if name == 'jump': return (2.0 if held and held['category'] == 6 else 1.5) if s['landing'] else 1.0
    if name == 'heals': return bool(s['plain'] and weapon in HEALING and s['ability'] != 9)
    if name == 'pierces': return s['item'] in DRILLS
    return s['ability'] in ROWLESS


# -- the test against the program

LISTS = {'max hp': 'MaxHp', 'level': 'Level', 'magic': 'Magic', 'power': 'Power', 'magic defense': 'AbilityDefense', 'magic evasion': 'AbilityEvasionRate'}


def person(w, who):
    M = 'Last.Data.Master.'; row = lambda k: w.new(M + 'Condition', 0x40, Id=k, ConditionType=k); bears = w.list([row(k) for k in who.get('conditions', [])])
    th = w.new('Last.Data.' + ('PlayerCharacterParameter' if who['party'] else 'EnemyCharacterParameter'), **{'Confirmed' + LISTS[k]: v for k, v in who.items() if k in LISTS})
    for k, v in (('ConfirmedConditionList', bears), ('CurrentConditionList', bears), ('ConfirmedResistanceAttributeList', dict(who.get('elements', {}))), ('ConfirmedResistanceCondtionList', dict(who.get('withstands', {}))), ('BarrierChangeWeakResistanceAttributeId', who.get('weak', 0))): w.set(th, k, v)
    if 'hp' in who: w.set(th, 'currentHP', who['hp'])
    return th


def begin(w, case, chance, s):
    """The world of a fight, with the constants of the two classes made by the program itself."""
    start(w, case, chance); P = w.P; B = 'Last.Battle.'; F = 'Last.Systems.GroupMasterUtility::'
    for n in (FF6 + '::.cctor', B + 'CalcExecuteCorrection::.cctor', 'Last.Systems.ResistanceUtility::.cctor'):
        if P.find(n): type(w).own(w, n); w.call(P.address(P.find(n)[0]))
    field = s.get('field'); act = w.new(B + 'BattleActData', UseActAbilityType=3 if s.get('sketch') else 0, IsCriticalMagic=bool(s.get('critical'))); w.set(w.plug, 'isBattle', s.get('in battle', True))
    w.set(w.plug, 'BattleActExection', w.new(B + 'BattleActExection', inStagingBattleActData=act)); w.act = act
    f = w.new(B + 'BattleFieldConditionController', battleFieldConditionFunction={4: w.new(B + 'ForceFieldFieldConditionFunction')}); w.set(w.plug, 'BattleFieldConditionController', f)
    w.rule(B + 'BattleFieldConditionController::CheckEnableFieldCondition', lambda w, n: field is not None and w.arg(1) == 4); w.rule(B + 'ForceFieldFieldConditionFunction::GetForceFieldInvalidAttribute', lambda w, n: w.list(field, 4))
    w.rule(F + 'GetContentFlagList', lambda w, n: w.list(s.get('flags', []), 4)); w.rule(B + 'BattleUtility::HaveMagicalInvalidationCondition', bool(s.get('immune')))
    w.rule('Last.Systems.BattleTargetSelectUtility::IsAllOnly', bool(s.get('only all'))); w.rule(B + 'CalcExecuteCorrection::GetEquipAccessoryNum', lambda w, n: s['user'].get('earrings', 0))
    return w.new(FF6)


def four(w, out): return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def target_case(r):
    pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, pick(*n)); els = list(range(1, 9))
    return {'party': r.random() < .4, 'level': r.randint(1, 99), 'magic': r.randint(1, 128), 'power': r.randint(1, 128), 'magic defense': pick(0, 255, r.randint(0, 255), r.randint(0, 255)), 'magic evasion': pick(0, 0, r.randint(0, 128), r.randint(0, 128)), 'conditions': some([SHELL, UNTOUCHED, 621, 684, 7, 604, 3, 5, 9, 443, 444, 12, 407], 0, 0, 0, 1, 1, 2),
            'elements': {e: pick(0, 1, 2, 3, 4, 1, 2, 3, 4, 401, 402, 403) for e in some(els, 0, 2, 4, 8)}, 'weak': pick(0, 0, 0, r.randint(1, 8))}


def element_case(seed):
    r = random.Random(seed); els = list(range(1, 9))
    return r.choice((r.randint(0, 9999), r.randint(-999, 99))), r.sample(els, r.choice((0, 1, 1, 2, 3))), target_case(r), None if r.random() < .7 else r.sample(els, r.randint(0, 5)), {}


def element_run(w, case, chance):
    damage, attributes, target, field, tops = case; me = begin(w, case, chance, {'field': field, 'user': {}}); t = person(w, target)
    v = w.call(w.P.address(w.P.find(FF6 + '::DamageAppliedResistanceAttribute')[0]), me, damage, w.u64(w.list(attributes, 4).at + 0x10), t); return signed(v), signed(v >> 32)


def evades_case(seed):
    r = random.Random(seed); return r.choice((0, 50, 100, 255, 256, r.randint(0, 300))), r.sample([1, 2, 5], r.choice((0, 0, 1))), {'party': False, 'magic evasion': r.randint(0, 128)}, {}


def evades_run(w, case, chance):
    rate, flags, target, tops = case; me = begin(w, case, chance, {'flags': flags, 'user': {}}); return signed(w.call(w.P.address(w.P.find(FF6 + '::AddConditionExection')[0]), me, 0, person(w, target), rate, 0, 5, 0))


def spell_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, pick(*n)); p = lambda x: r.random() < x; els = list(range(1, 9))
    user = {'party': p(.6), 'level': r.randint(1, 99), 'magic': r.randint(1, 128), 'power': r.randint(1, 128), 'conditions': some([621, 684, 443, 444, 7, 604, 12, 630, 9, 407, 10, 15, 3], 0, 0, 0, 1, 2), 'earrings': pick(0, 0, 0, 1, 2)}
    s = {'user': user, 'target': target_case(r), 'base': pick(0, 1, r.randint(1, 60), r.randint(1, 255)), 'chance': pick(0, 100, 150, 255, 255, r.randint(0, 300)), 'elements': None if p(.2) else some(els, 0, 1, 1, 2), 'flags': some([1, 2, 5, 3], 0, 0, 0, 1, 2), 'fix': pick(0, 0, 0, 0, 0, 1, 2, 3),
         'targets': pick(1, 1, 1, 2, 3, 4, 0), 'field': None if p(.8) else some(els, 0, 2, 4), 'heals': p(.2)}
    for k, q in (('by strength', .1), ('sketch', .1), ('only all', .1), ('corps', .15), ('scroll', .1), ('pierces', .15), ('defended', .3), ('whole', .15), ('critical', .15), ('immune', .03)): s[k] = p(q)
    s['in battle'] = p(.85)
    if not s['in battle']: s['sketch'] = False
    return s, {}


def spell_run(w, case, chance):
    s, tops = case; me = begin(w, case, chance, s); P = w.P; u, t = person(w, s['user']), person(w, s['target']); data = w.new('Last.Data.User.OwnedCharacterData'); out = w.room(0x40); info = w.room(0x90)
    w.write(info + 0x28, struct.pack('<ii', s['targets'] if not s['in battle'] else 77, 6)); els = w.u64(w.list(s['elements'], 4).at + 0x10) if s['elements'] is not None else 0
    w.call(P.address(P.find(FF6 + '::MagicExecution')[0]), out, me, u, t, data, data, s['base'], info, s['chance'], els, 2, 1, 0, 0, 0, 0, s['targets'] if s['in battle'] else 77, s['fix'], 0, 5, s['scroll'], s['pierces'], s['heals'], s['defended'], s['corps'], s['whole'], int(s['by strength']))
    return four(w, out)


def heal_case(seed):
    s, tops = spell_case(seed); s.update({'heals': True, 'by strength': False, 'corps': False, 'scroll': False, 'pierces': False, 'whole': False}); return s, tops


def heal_run(w, case, chance):
    s, tops = case; me = begin(w, case, chance, s); P = w.P; u, t = person(w, s['user']), person(w, s['target']); data = w.new('Last.Data.User.OwnedCharacterData'); out = w.room(0x40); info = w.room(0x90)
    w.write(info + 0x28, struct.pack('<ii', s['targets'] if not s['in battle'] else 77, 6)); els = w.u64(w.list(s['elements'], 4).at + 0x10) if s['elements'] is not None else 0
    w.call(P.address(P.find(FF6 + '::RecoveryExection')[0]), out, me, u, t, data, data, info, s['base'], 0, s['chance'], els, 2, 1, 0, 0, 0, 0, s['targets'] if s['in battle'] else 77, s['fix'], 5, s['defended'])
    return four(w, out)


def throw_case(seed):
    r = random.Random(seed); return r.randint(1, 99), {'attack': r.randint(0, 255), 'element': r.randint(0, 8)}, target_case(r), None if r.random() < .8 else r.sample(range(1, 9), 3), {}


def throw_run(w, case, chance):
    level, weapon, target, field, tops = case; me = begin(w, case, chance, {'field': field, 'user': {}}); u = person(w, {'party': True, 'level': level})
    return signed(w.call(w.P.address(w.P.find(FF6 + '::ThrowExecution')[0]), me, u, person(w, target), w.new('Last.Data.Master.Weapon', Attack=weapon['attack'], AttributeId=weapon['element'], AttributeGroupId=weapon['element']), 0))


def steal_case(seed):
    r = random.Random(seed); return r.randint(1, 99), r.randint(1, 99), r.random() < .3, {}


def steal_run(w, case, chance):
    mine, theirs, glove, tops = case; me = begin(w, case, chance, {'user': {}}); type(w).own(w, 'CommonUtility::GetRandWeight'); out = w.room(0x20)
    w.rule('System.Net.DateTimeResult::SetDate', 0)
    w.call(w.P.address(w.P.find(FF6 + '::StealExecution')[0]), out, me, person(w, {'party': True, 'level': mine}), person(w, {'party': False, 'level': theirs}), glove, 0); return signed(w.i32(out)), signed(w.i32(out + 4)), signed(w.i32(out + 8))


def blow_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); some = lambda pool, *n: r.sample(pool, pick(*n)); p = lambda x: r.random() < x; els = list(range(1, 9)); top, mtop = r.randint(1, 9999), r.randint(0, 999); etop, emtop = r.randint(1, 65000), r.randint(0, 9999)
    user = {'party': p(.7), 'level': r.randint(1, 99), 'attack': r.randint(0, 255), 'armed attack': r.randint(0, 255), 'power': r.randint(0, 128), 'critical': pick(0, 3, 50, 100), 'armed critical': pick(0, 3, 50, 100), 'accuracy': pick(100, 150, 255, 300, r.randint(0, 255)), 'armed accuracy': pick(100, 150, 180, 255, 300, r.randint(0, 255)),
            'conditions': some([621, 684, 443, 444, 410, 421, 406, 9, 34, 615, 12, 7, 3], 0, 0, 1, 1, 2, 3), 'max hp': top, 'hp': pick(top, r.randint(0, top)), 'max mp': mtop, 'mp': pick(mtop, r.randint(0, mtop)), 'species': some(els, 0, 1, 2), 'both hands': p(.3), 'elements': some(els, 0, 0, 1, 2)}
    target = {'party': p(.3), 'attack': r.randint(0, 255), 'level': r.randint(1, 99), 'defense': pick(0, 255, r.randint(0, 255), r.randint(0, 255)), 'evasion': pick(0, 0, r.randint(0, 128)), 'conditions': some([19, 1, 401, 402, 656, 7, 17, 443, 444, 615, 12, 34, 407, 10, 604, 432, 3], 0, 0, 1, 1, 2, 3), 'elements': {e: r.randint(0, 4) for e in some(els, 0, 2, 4, 8)},
              'species': some(els, 0, 1, 1, 2), 'max hp': etop, 'hp': pick(etop, r.randint(1, etop)), 'max mp': emtop, 'mp': pick(emtop, r.randint(0, emtop)), 'undead': p(.3), 'withstands': {k: pick(0, 1, 2) for k in some([10, 9], 0, 0, 1, 2)}, 'addable': p(.8)}
    kind = pick(4, 4, 4, 16, 18, 608, 609, 7, 9); item = {'base': r.randint(0, 255), 'weapon attack': r.randint(0, 255), 'accuracy': pick(255, 300, r.randint(0, 255)), 'machine': p(.4), 'element': r.randint(0, 8), 'weapon element': r.randint(0, 8)} if kind == 609 or p(.15) else None
    arm = {'elements': some(els, 0, 0, 1, 2), 'species': some(els, 0, 0, 1, 2), 'dice': r.randint(1, 5000) if p(.06) else None, 'heals': p(.1), 'drains': p(.12), 'drains mp': p(.12), 'mp critical': r.randint(12, 21) if p(.15) else None}
    s = {'user': user, 'target': target, 'ability': {'id': pick(1, 1, 1, 9, 5, 124, 1385), 'word': pick('', '', '', 'multiply', 'IMP_CRITICAL'), 'A': pick(50, 150, 300, r.randint(0, 900)), 'base': pick(0, 0, r.randint(0, 255)), 'type': kind}, 'item': item, 'arm': arm, 'flags': some([1, 2, 5, 3], 0, 0, 0, 0, 1, 2), 'correction': pick(1.0, 1.0, 1.0, .5, 1.5, .75),
         'accessories': [pick(0, 0, 0, 0, .5, 1.0), pick(0, 0, 0, 0, .75), pick(0, 0, 0, 1.25, 1.5)], 'hawk': pick(0, 0, 1, 2, 3), 'jump factor': pick(1.0, 1.0, 1.0, 1.5, 2.0), 'targets': pick(1, 1, 1, 2, 4, 0)}
    for k, q in (('plain', .7), ('weapon move', .7), ('sketch', .05), ('bracelet', .15), ('ultima', .12), ('knife', .12), ('rear', .3), ('their rear', .3), ('jump', .15), ('ignores rows', .2), ('pierces', .15), ('whole', .15), ('rampage', .1), ('turned away', .03), ('golem', .06), ('side', .12), ('in battle', .9), ('only all', .1)): s[k] = p(q)
    if item and p(.3): s['ability'].update(id=0, word='', base=0)
    return s, {}


def blow_run(w, case, chance):
    s, tops = case; me = begin(w, case, chance, dict(s, critical=False)); P = w.P; B = 'Last.Battle.'; M = 'Last.Data.Master.'; U = 'Last.Data.User.'; C = B + 'CalcExecuteCorrection::'; PC = 'Last.Data.PlayerCharacterParameter::'; user, target, a, i, arm = s['user'], s['target'], s['ability'], s['item'], s['arm']; also = {}
    u = person(w, {k: v for k, v in user.items() if k != 'elements'}); t = person(w, target); own = lambda name, v: w.rule(name, v)
    for th, who in ((u, user), (t, target)):
        for k, field in (('attack', 'Attack'), ('max mp', 'MaxMp'), ('critical', 'CriticalRate'), ('accuracy', 'AccuracyRate'), ('defense', 'Defense'), ('evasion', 'EvasionRate')):
            if k in who: w.set(th, 'Confirmed' + field, who[k])
        w.set(th, 'currentMP', who['mp']); w.set(th, 'ConfirmedRaceList', w.list(who['species'], 4)); w.set(th, 'ConfirmedDamageDiemeter', 1); w.set(th, 'IsUndead', who.get('undead', False))
    w.set(u, 'ConfirmedActiveAttributeList', w.list(user['elements'], 4)); w.act.facts['GetFightAttackArmType'] = 1; w.write(w.act.at + 0x88, struct.pack('<i', s['hawk']))
    own(PC + 'GetArmConfirmedAccuracyRate', user['armed accuracy']); own(PC + 'GetArmConfirmedCriticalRate', user['armed critical']); own(PC + 'GetArmConfirmedAttack', user['armed attack']); own(PC + 'GetArmConfirmedActiveAttributeList', lambda w, n: w.list(arm['elements'], 4)); own(PC + 'GetArmConfirmedActiveRaceList', lambda w, n: w.list(arm['species'], 4))
    G = 'Last.Management.BattleProviderManager'; S = 'Serial.FF6.Management.SerialBattleUtility'; own(G + '::get_Instance', lambda w, n: w.new(G)); own(G + '::GetSerialBattleUtility', lambda w, n: w.new(S)); own(S + '::IsNormalAttackAbility', s['plain']); own(S + '::IsAttackToWeaponCorrectAbility', s['weapon move'])
    own(C + 'IsDiceWeapon', lambda w, n: w.write(w.arg(2), struct.pack('<i', arm['dice'] or 0)) or arm['dice'] is not None); real = lambda v: struct.unpack('<I', struct.pack('<f', v))[0]
    own(C + 'GetAccessoryPhysicalCorrectionValue', lambda w, n: w.reg('xmm0', real(s['accessories'][w.arg(0) & 0xFF])) or 0); own(C + 'GetJumpAbilityDamageRate', lambda w, n: w.reg('xmm0', real(s['jump factor'])) or 0)
    own(C + 'IsNomarlAttackHealWeapon', arm['heals']); own(C + 'IsEquipWeaponsById', lambda w, n: arm['drains'] if signed(w.arg(1)) == 112 else arm['drains mp'] if signed(w.arg(1)) == 116 else None)
    own(C + 'IsUseMpCriticalOccurrence', lambda w, n: w.write(w.arg(3), struct.pack('<i', arm['mp critical'] or 0)) or arm['mp critical'] is not None)
    own('Last.Data.CharacterParameterBase::set_CurrentMP', lambda w, n: also.update(mp=signed(w.arg(1))) or 0); own('Last.Data.CharacterParameterBase::IsAddable', target['addable']); own(B + 'BattleFieldConditionController::CalcUpdate', lambda w, n: also.update(golem=signed(w.arg(1))) or 0)
    row = {k: w.new(M + 'Condition', 0x40, Id=k, ConditionType=k) for k in (9, 10, 11)}; own(M + 'MasterManager::GetList', lambda w, n: w.wide(row.items()))
    own('Last.Data.User.OwnedCharacterData::get_HasTwohand', user['both hands']); own('Last.Data.User.OwnedItemData::get_IsMachine', bool(i and i['machine']))
    own('System.String::Format', lambda w, n: w.text('')); data = w.new(U + 'OwnedCharacterData', Parameter=u); w.write(data.at + 0x88, struct.pack('<Q', u.at)); ability = w.new(M + 'Ability', Id=a['id'], ProcessProg=a['word'], DataA=a['A'], StandardValue=a['base'], TypeId=a['type']) if a['id'] else 0
    item = w.new(U + 'OwnedItemData', Item=w.new(M + 'Item', StandardValue=i['base'], AccuracyRate=i['accuracy'], AttributeId=i['element']), Weapon=w.new(M + 'Weapon', Attack=i['weapon attack'], AttributeId=i['weapon element'], AttributeGroupId=i['weapon element'])) if i else 0
    info = w.room(0x90); w.write(info + 0x2c, struct.pack('<i', 6)); w.write(info + 0x78, bytes((s['side'],))); out = w.room(0x40); corps = lambda rear: 2 if rear else 1
    w.call(P.address(P.find(FF6 + '::PhysicalExecution')[0]), out, me, u, t, data, data, info, ability, item, s['bracelet'], s['ultima'], s['knife'], corps(s['rear']), corps(s['their rear']), 0, 0, s['jump'], a['type'], s['ignores rows'], 5, real(s['correction']), s['pierces'], s['targets'], s['whole'], s['rampage'], s['turned away'], s['golem'])
    laid = [w.things[int(c)].facts['Id'] for c in w.items(w.u64(out + 0x10))]; return (*four(w, out), laid), also


def tapir_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); pool = [7, 15, 9, 10, 16, 20]
    return {'bears': r.sample(pool, pick(0, 1, 1, 2, 3)), 'wakes': pick(7, 7, 9), 'max hp': r.randint(1, 9999), 'value': pick(9999, r.randint(0, 9999)), 'group': r.sample(pool, pick(0, 1, 2, 4)), 'kind': pick(4, 4, 0, 2, 3)}, {}


def tapir_run(w, case, chance):
    s, tops = case; me = begin(w, case, chance, {'user': {}}); P = w.P; M = 'Last.Data.Master.'; row = {k: w.new(M + 'Condition', 0x40, Id=k, ConditionType=k) for k in (7, 15, 9, 10, 16, 20)}; stopped = []
    u = person(w, {'party': True, 'level': 1}); t = person(w, {'party': True, 'max hp': s['max hp']}); bears = w.list([row[k] for k in s['bears']]); w.set(t, 'CurrentConditionList', bears); w.write(w.act.at + 0x58, struct.pack('<Q', w.list([w.new(M + 'Ability', Id=191, StandardValue=s['value'])]).at))
    groups = {k: w.new(M + 'ConditionGroup', GroupId=5 if v in s['group'] else 6, ConditionId=v) for k, v in enumerate(row)}; w.rule(M + 'MasterManager::GetList', lambda w, n: w.wide(groups.items())); w.rule(M + 'MasterManager::GetData', lambda w, n: row[signed(w.arg(1))])
    G = 'Last.Management.BattleControllerManagement'; I = 'Last.Systems.ICalcControllerProvider::'; w.rule(G + '::Instance', lambda w, n: w.new(G, currentProvider=w.new('Last.Systems.CalcControllerProvider'))); w.rule(I + 'SetStatus', 0); w.rule(I + 'GetFixedStatus', lambda w, n: w.new('Last.Systems.CalcResult')); w.rule('Last.Systems.ICalcResult::GetHitType', s['kind'])
    w.rule('Last.Battle.BattleUtility::IsUnitHaveRecoveryCondition', lambda w, n: signed(w.arg(1)) in s['bears'])
    w.rule('Last.Battle.BattleUtility::CheckAndStopDamageConditionForRecovery', lambda w, n: stopped.append(w.arg(2)) or 0); out = w.room(0x40)
    w.call(P.address(P.find(FF6 + '::UniqueExection')[0]), out, me, u, t, 'BAKU', s['wakes'], 5, 0); v, kind, _n = four(w, out)
    return (v, kind), sorted(set(s['bears']) - {w.things[int(c)].facts['Id'] for c in w.items(bears.at)})


def helper_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); names = ('dice', 'dice', 'mp', 'mp', 'relic', 'relic', 'jump', 'heals', 'pierces', 'rows')
    hand = lambda: pick(None, {'weapon': pick(29, 28, 14, 25, 61, 53, 1, 2), 'word': pick('DICE', 'CHEAT_DICE', 'HAWK_EYE', ''), 'content': pick(50, 60), 'category': pick(6, 1, 2), 'both hands': r.random() < .6}, {'weapon': None, 'word': '', 'content': pick(BARE, BARE, 200), 'category': 0, 'both hands': False})
    hands = [hand(), hand()]
    if r.random() < .5:
        for h in hands:
            if h and h['weapon']: h['weapon'] = pick(*MP_WEAPONS, *HEALING); h['word'] = pick('DICE', 'CHEAT_DICE')
    return names[seed % len(names)], {'hands': hands, 'arm': pick(1, 1, 2, 2, 0), 'wears': [pick(None, 114, 112, 99, 104, 111, 98, 5) for _ in range(2)], 'level': r.randint(1, 99), 'mp': pick(r.randint(0, 25), r.randint(0, 999)), 'commands': r.sample([7, 31, 1, 2, 3], pick(1, 2, 3)), 'esper': pick(0, 0, 5), 'ability': pick(1, 5, 9, 21, 124, 1388),
                                      'second': r.random() < .5, 'landing': r.random() < .7, 'plain': r.random() < .8, 'item': pick(33, 35, 34, None), 'kind': r.randint(0, 3)}, {}


def helper_run(w, case, chance):
    name, s, tops = case; begin(w, case, chance, {'user': {}}); P = w.P; B = 'Last.Battle.'; M = 'Last.Data.Master.'; U = 'Last.Data.User.'; C = B + 'CalcExecuteCorrection::'; at = lambda n, k=0: P.address(P.find(C + n)[k]); del w.rules[C + 'GetEquipAccessoryNum']; type(w).own(w, C + 'GetEquipAccessoryNum')
    w.rule('System.Linq.Enumerable::Distinct', lambda w, n: w.list(list(dict.fromkeys(w.items(w.arg(0)))), 4))
    def held(h):
        if h is None: return 0
        return w.new(U + 'OwnedItemData', Id=h['content'], ContentId=h['content'], ItemId=h['content'], Weapon=w.new(M + 'Weapon', Id=h['weapon'], ProcessProg=h['word'], CategoryType=h['category'], TwoHandedFlag=int(h['both hands'])) if h['weapon'] else None)
    wears = [(5 + k, w.new(U + 'OwnedItemData', ItemId=v, Id=v, ContentId=v) if v else 0) for k, v in enumerate(s['wears'])]; me = person(w, {'party': True, 'level': s['level']}); w.set(me, 'currentMP', s['mp'])
    data = w.new(U + 'OwnedCharacterData', MagicStoneId=s['esper'], CommandList=w.list([w.new(M + 'Command', Id=k) for k in s['commands']])); w.write(data.at + 0x88, struct.pack('<Q', me.at)); w.set(data, 'EquipmentData', w.wide([(k + 1, held(h)) for k, h in enumerate(s['hands'])] + wears))
    ability = w.new(M + 'Ability', Id=s['ability'], TypeId=16 if s['landing'] else 4); spot = w.room(0x10); G = 'Last.Management.BattleProviderManager'; S = 'Serial.FF6.Management.SerialBattleUtility'
    w.rule(G + '::get_Instance', lambda w, n: w.new(G)); w.rule(G + '::GetSerialBattleUtility', lambda w, n: w.new(S)); w.rule(S + '::IsNormalAttackAbility', s['plain']); w.rule(S + '::IsSecondlyAttack', s['second']); w.rule('System.Enum::ToString', lambda w, n: w.text(''))
    w.rule('System.Math::Pow', lambda w, n: w.reg('xmm0', struct.unpack('<Q', struct.pack('<d', struct.unpack('<d', struct.pack('<Q', w.reg('xmm0') & 0xFFFFFFFFFFFFFFFF))[0] ** struct.unpack('<d', struct.pack('<Q', w.reg('xmm1') & 0xFFFFFFFFFFFFFFFF))[0]))[0]) or 0)
    if name == 'dice': v = w.call(at('IsDiceWeapon'), data, s['arm'], spot, 0); return bool(v & 0xFF), signed(w.i32(spot))
    if name == 'mp': v = w.call(at('IsUseMpCriticalOccurrence'), data, ability, s['arm'], spot, 0); return bool(v & 0xFF), signed(w.i32(spot))
    if name == 'relic': return w.call(at('GetAccessoryPhysicalCorrectionValue'), s['kind'], data, 0, real=True)
    if name == 'jump':
        w.set(w.act, 'AttackUnitData', w.new('BattlePlayerData', GetOwnedCharacterData=data)); w.write(w.act.at + 0x58, struct.pack('<Q', w.list([ability]).at)); return w.call(at('GetJumpAbilityDamageRate'), s['arm'], 0, real=True)
    if name == 'heals': return bool(w.call(at('IsNomarlAttackHealWeapon'), data, ability, s['arm'], 0) & 0xFF)
    if name == 'pierces': return bool(w.call(at('IsIgnoreDefenceItem'), w.new(U + 'OwnedItemData', Item=w.new(M + 'Item', Id=s['item'])) if s['item'] else 0, 0) & 0xFF)
    return bool(w.call(at('IsIgnoreRearguardAttackAbility'), s['ability'], 0) & 0xFF)


OWN = (FF6 + '/<>c::*', FF6 + '/<>c__DisplayClass*', 'Last.Battle.BattleUtility::CheckHaveCondition')
RULES = [
    ('what elements make of the damage', FF6 + '::DamageAppliedResistanceAttribute', (FF6 + '::DamageAppliedResistanceAttribute',) + OWN, element, element_case, element_run, lambda K, c, d: element(K, *c[:4])),
    ('whether a spell lays its condition', FF6 + '::AddConditionExection', (FF6 + '::AddConditionExection',) + OWN, evades, evades_case, evades_run, lambda K, c, d: evades(K, *c[:3], d)),
    ('the damage of a spell', FF6 + '::MagicExecution', (FF6 + '::MagicExecution', FF6 + '::DamageAppliedResistanceAttribute') + OWN, spell, spell_case, spell_run, lambda K, c, d: spell(K, c[0], d)),
    ('how much healing gives back', FF6 + '::RecoveryExection', (FF6 + '::RecoveryExection', FF6 + '::MagicExecution', FF6 + '::DamageAppliedResistanceAttribute') + OWN, spell, heal_case, heal_run, lambda K, c, d: spell(K, c[0], d)),
    ('the damage of a thrown weapon', FF6 + '::ThrowExecution', (FF6 + '::ThrowExecution', FF6 + '::DamageAppliedResistanceAttribute') + OWN, throw, throw_case, throw_run, lambda K, c, d: throw(K, *c[:4], d)),
    ('one blow', FF6 + '::PhysicalExecution', (FF6 + '::PhysicalExecution', FF6 + '::AddConditionWithProbability') + OWN, blow, blow_case, blow_run, lambda K, c, d: blow(K, c[0], d)),
    ('what a blow asks about weapon and relics', ['Last.Battle.CalcExecuteCorrection::' + n for n in ('IsDiceWeapon', 'IsUseMpCriticalOccurrence', 'GetAccessoryPhysicalCorrectionValue', 'GetJumpAbilityDamageRate', 'IsNomarlAttackHealWeapon', 'IsIgnoreDefenceItem', 'IsIgnoreRearguardAttackAbility')],
     ('Last.Battle.CalcExecuteCorrection::*', 'Last.Battle.CalcExecuteCorrection/<>c::*'), helper, helper_case, helper_run, lambda K, c, d: helper(K, *c[:2], d)),
    ('Tapir', FF6 + '::UniqueExection', (FF6 + '::UniqueExection',) + OWN, tapir, tapir_case, tapir_run, lambda K, c, d: tapir(K, c[0], d)),
    ('Steal', FF6 + '::StealExecution', (FF6 + '::StealExecution',) + OWN, steal, steal_case, steal_run, lambda K, c, d: steal(K, *c[:3], d)),
] + pr_rules_ff6_words.RULES
