#!/usr/bin/env python3
"""How a member grows in the six Pixel Remasters, written out; pr_rules.py tests it beside the program.

    python3 -B tools/pr_rules.py GAME_FOLDER --only "level"                     # one rule beside the program (docs/games/pr-rules.md)

Each game does it in a class of its own (StatusUpProvider). A member here is what it has grown so far (strength, hit points ...); the rows are the game's table growth_curve.
Chance is seeded anew at each level from the level, the number of the character and a seed that the game hands over: ``draw.seed(x)`` stands for that."""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start

D, M = 'Last.Data.', 'Last.Data.Master.'
STATS = ('strength', 'vitality', 'agility', 'intelligence', 'spirit', 'magic', 'luck')
FIXED, RANGE, FORMULA = 1, 2, 3                                           # growth_curve, insert_type_1 to 3: the number itself; one between two (or a set drawn from a table); a formula
ESPERS = {62: ('vitality', 1), 64: ('hit points', 10), 65: ('magic', 1), 66: ('strength', 1), 69: ('magic', 1), 70: ('hit points', 10), 71: ('magic points', 10), 73: ('strength', 2), 74: ('vitality', 2), 75: ('magic', 2), 77: ('agility', 1), 78: ('magic points', 30), 79: ('magic', 2), 80: ('hit points', 30),
          81: ('vitality', 2), 82: ('strength', 2), 84: ('agility', 2), 85: ('hit points', 50), 87: ('magic points', 50), 88: ('agility', 2)}          # FF6: what an esper (content 62 to 88) brings with a level; Kirin, Shiva, Unicorn, Carbuncle, Seraph, Phoenix and Ragnarok nothing
KNIGHT, NINJA, MOST_SPELLS = 7, 8, 4                                      # FF1


def cut(v, by=1): return int(v / by)


# -- the rules

def levels(m):
    """Each level gained with the seed of its chance."""
    gained = m['new'] - m['old']; seed = m['seed'] * m['old'] * m['id']
    for i in range(gained): seed += gained; yield m['old'] + i + 1, signed(seed), m['rows'][m['old'] + i + 1]


def grow_1(K, m, draw):
    """FINAL FANTASY. m: old, new (levels), id, seed, job, vitality (without what is grown), grown {strength ..., hit points, accuracy, magic evasion, spells {1 to 8: uses}}, rows {level: row}."""
    out = dict(m['grown'], spells=dict(m['grown']['spells'])); either = lambda v: v or int(draw(1, 8) == 1)                # what does not rise for sure rises by 1 once in seven
    for level, seed, row in levels(m):
        kind = row['kinds'][0]
        if kind == FIXED: out['hit points'] += row['hit points'][0]
        if kind == RANGE: draw.seed(seed); out['hit points'] += draw(row['hit points'][0], row['hit points'][1] + 1)
        if kind == FORMULA:
            draw.seed(seed); gain = cut(m['vitality'] + out['vitality'], 4) + 1; lucky = draw(1, 8) == 1
            out['hit points'] += gain + (draw(20, 25) if lucky or row['hit points'][0] == 1 else 0)                        # a strong level
        kind = row['kinds'][1]
        if kind != RANGE:
            for k in STATS: out[k] += row[k] if kind == FIXED else either(row[k])
        kind = row['kinds'][2]
        if kind != RANGE:
            for k in ('accuracy', 'magic evasion'): out[k] += row[k] if kind == FIXED else either(row[k])
        for k in range(1, 9): out['spells'][k] = min(out['spells'][k] + row['spells'][k - 1], MOST_SPELLS) if m['job'] in (KNIGHT, NINJA) else row['spells'][k - 1]
    return out


def grow_3(K, m, draw):
    """FINAL FANTASY III. The strength and all of its kind are set to the row's, not raised; hit points alone add up. grown['left']: the uses that are left today."""
    out = dict(m['grown'], spells=dict(m['grown']['spells']))
    for level, seed, row in levels(m):
        kind = row['kinds'][0]
        if kind == FIXED: out['hit points'] += row['hit points'][0]
        if kind == RANGE: draw.seed(seed); out['hit points'] += draw(row['hit points'][0], row['hit points'][1] + 1)
        if kind == FORMULA: draw.seed(seed); v = m['vitality'] + out['vitality']; out['hit points'] += level - 1 + v + draw(0, cut(v, 2))
        for k in STATS: out[k] = row[k]
        out['spells'] = {k: row['spells'][k - 1] for k in range(1, 9)}; out['left'] = {k: min(v, out['spells'][k]) for k, v in out['left'].items()}
    return out


def grow_4(K, m, draw):
    """FINAL FANTASY IV. sets: the rows of parameter_set of this curve, one of which is drawn where the kind is RANGE (above level 70)."""
    out = dict(m['grown'])
    draw.seed(m['seed'])
    for level, seed, row in levels(m):
        kind = row['kinds'][0]
        if kind == FIXED: out['hit points'] += row['hit points'][0]; out['magic points'] += row['magic points'][0]
        if kind == RANGE:
            for k in ('hit points', 'magic points'): draw.seed(seed); out[k] += draw(row[k][0], row[k][1] + 1)
        if kind == FORMULA:
            gain = cut(m['vitality'] + out['vitality'], 4) + 1; lucky = draw(1, K.get('STATUS_UP_RANDOM', 0)) == 1; out['hit points'] += gain + (draw(20, 25) if lucky or row['hit points'][0] == 1 else 0)
        kind = row['kinds'][1]
        if kind == FIXED:
            for k in STATS: out[k] += row[k]
        if kind == RANGE and m['sets']:
            draw.seed(seed); one = m['sets'][draw(0, len(m['sets']))]
            for k in STATS: out[k] += one[k]
        if kind == FORMULA:
            for k in STATS: out[k] += row[k] or int(draw(1, K.get('STATUS_UP_RANDOM', 0)) == 1)
    return out


def grow_5(K, m, draw):
    """FINAL FANTASY V. Hit points and magic points are worked out anew from the row of the level, vitality and magic, not added up. sets: as in the fourth game, but the last one is never drawn; the game uses none."""
    out = dict(m['grown']); draw.seed(m['seed'])
    for level, seed, row in levels(m):
        kind = row['kinds'][0]
        if kind == FORMULA:
            for k, by in (('hit points', 'vitality'), ('magic points', 'magic')): out[k] = row[k][0] + cut(row[k][0] * (m[by] + out[by]), 32)
        for k in ('hit points', 'magic points'):
            if kind == FIXED: out[k] += row[k][0]
            if kind == RANGE: draw.seed(seed); out[k] += draw(row[k][0], row[k][1] + 1)
        kind = row['kinds'][1]; add = row if kind == FIXED else None
        if kind == RANGE and m['sets']: draw.seed(seed); add = m['sets'][draw(0, len(m['sets']) - 1)]
        for k in STATS if add else (): out[k] += add[k]
    return out


def grow_6(K, m, draw):
    """FINAL FANTASY VI. esper: the content number of the esper worn, or 0. Its hit points and magic points are hundredths of what the level brings."""
    out = dict(m['grown']); draw.seed(m['seed']); what, value = ESPERS.get(m['esper'], (None, 0))
    for level, seed, row in levels(m):
        for k in ('hit points', 'magic points'): out[k] += row[k][0] + (cut(row[k][0] * value, 100) if what == k else 0)
        if what in STATS: out[what] += value
    return out


WEAPONS = {1: 0, 5: 1, 6: 2, 8: 3, 10: 4, 12: 5, 43: 7}                   # FF2: a weapon's category to the skill it trains: sword, knife, spear, axe, staff, bow, bare hands (the weapon "Empty")
SHIELD, FISTS = 6, 7


def level_of(points, ladder): return sum(points >= x for x in ladder)


def next_total(points, ladder): return next((x for x in ladder if x > points), 0)                    # 0: there is no higher level


def practice_2(K, name, m, draw):
    """FINAL FANTASY II, where one grows by what one does. After a fight, for each member that acted:

    'weapons': m: logs [{right, left: category of the weapon there, 'shield' or None (nothing at all), hit: 'right', 'left' or None}], points {skill: points}, rank (the monsters' average), ladder (points for each level). Gives the new points.
    'spell': m: uses, points, rank, ladder; 'menu': the same for one use outside a fight. 'dodges', 'guards': m: count (blows, or spells, that met the member), points, now (the count that it has now), most, rank, sure (a member that the fight names gets one point and nothing else).
    'hit points': m: hurt (all damage taken), highest, vitality, natural (highest hit points and vitality without equipment), fights, by fights (a setting of the player's). 'magic points': m: spent, highest, magic, natural.
    'strength', 'intelligence', 'spirit': m: acts (blows, black spells, white spells), natural. 'agility': m: evasion, natural."""
    if name == 'weapons':
        used = {}; add = lambda k: used.__setitem__(k, used.get(k, 0) + 1)
        for log in m['logs']:
            kinds = [SHIELD if log[k] == 'shield' else WEAPONS.get(log[k], FISTS) for k in ('right', 'left')]
            if kinds == [SHIELD, SHIELD]: add(FISTS)                      # behind two shields the bare hands learn, besides one shield
            hit = kinds[0] if log['hit'] == 'right' else kinds[1] if log['hit'] == 'left' else 0      # a result that names no hand (whoever struck has fallen meanwhile) counts for swords
            if hit == FISTS and SHIELD not in kinds and kinds != [FISTS, FISTS]: continue                          # the bare hand beside a weapon learns nothing
            add(hit)
            if hit != SHIELD and SHIELD in kinds: add(SHIELD)             # a shield learns with every act of the weapon beside it
        out = dict(m['points'])
        for k, n in used.items():
            have = out.get(k, 0); top = next_total(have, m['ladder']); gain = n - level_of(have, m['ladder']) + m['rank']
            if top and gain > 0: out[k] = min(have + gain + 10, top)
        return out
    if name == 'menu': top = next_total(m['points'], m['ladder']); return min(m['points'] + 2, top) if top else m['points']
    if name == 'spell':
        top = next_total(m['points'], m['ladder']); gain = max(m['uses'] - level_of(m['points'], m['ladder']) + m['rank'] + 2, 0)
        return min(m['points'] + gain, top) if top else m['points']
    if name in ('dodges', 'guards'):
        if name == 'dodges' and m['sure']: return m['points'] + 1
        if name == 'guards' and not m['count']: return m['points']
        level = cut(m['points'], 100) + 1
        if level >= m['most'] or m['now'] >= m['most']: return m['points']
        gain = max(m['count'] - level + m['rank'] + (-3 if name == 'dodges' else 4), 0); return m['points'] + min(gain, 100 - m['points'] % 100)            # never past the next level
    if name == 'hit points':
        luck = m['hurt'] > 0 and draw(0, 10) >= cut(m['highest'], m['hurt']); fights = m['fights']
        if not luck:
            if not m['by fights']: return 0, 0, fights
            fights += 1
            if fights < 10: return 0, 0, fights
            fights = 0
        return min(m['vitality'], 99) if m['natural'][0] < K['MAX_HP'] else 0, int(luck and m['natural'][1] < K['MAX_VITALITY']), fights
    if name == 'magic points':
        if m['spent'] <= 0 or draw(0, 10) < cut(m['highest'], m['spent']): return 0, 0
        return min(m['magic'], 99) if m['natural'][0] < K['MAX_MP'] else 0, int(m['natural'][1] < K['MAX_MAGIC'])
    limit, least = {'strength': ('MAX_STRNGTH', 45), 'intelligence': ('MAX_INTELIGENCE', 25), 'spirit': ('MAX_SPRIT', 15), 'agility': ('MAX_AGILITY', 255)}[name]
    if name == 'agility': return int(m['natural'] < K[limit] and cut(m['evasion'], 4) > draw(0, least + 1))
    return int(m['natural'] < K[limit] and m['acts'] > draw(0, min(m['natural'], least) + 1))


# -- the test against the program

NAMES = {'strength': 'Power', 'vitality': 'Vitality', 'agility': 'Agility', 'intelligence': 'Intelligence', 'spirit': 'Spirit', 'magic': 'Magic', 'luck': 'Luck', 'hit points': 'MaxHp', 'magic points': 'MaxMp', 'accuracy': 'AccuracyRate', 'magic evasion': 'AbilityEvasionRate'}
CLASS = {1: 'Serial.FF1.Management.StatusUpProvider', 3: 'Serial.FF3.Management.StatusUpProvider', **{n: 'Last.Systems.StatusUpProvider' for n in (2, 4, 5, 6)}}


def grow_case(n):
    def case(seed):
        r = random.Random(seed); v = lambda a, b: r.randint(a, b); old = v(1, 90); few = lambda: r.choice((0, 0, 1, 2)); kinds = {1: ((3, 3, 3, 2, 1), (3, 3, 3, 1, 2), (1, 1, 3, 2)), 3: ((3, 3, 2, 1), (1,), (1,)), 4: ((2, 2, 2, 1), (1, 2, 2), (1,)), 5: ((3, 3, 3, 1, 2), (1, 1, 2), (1,)), 6: ((1,), (1,), (1,))}[n]
        row = lambda: {'kinds': tuple(r.choice(k) for k in kinds), 'hit points': r.choice(((0, 0), (1, 0), (12, 20))), 'magic points': (v(0, 5), v(5, 9)), **{k: few() for k in STATS}, 'accuracy': v(0, 3), 'magic evasion': v(0, 3), 'spells': [r.choice((0, 0, 1)) for _ in range(8)]}
        new = old + r.choice((0, 1, 1, 1, 2, 4)); m = {'old': old, 'new': new, 'id': v(1, 14), 'seed': r.choice((v(1, 99), v(0, 1 << 30))), 'job': v(1, 12), 'vitality': v(1, 60), 'grown': {**{k: v(0, 40) for k in STATS}, 'hit points': v(0, 500), 'magic points': v(0, 90), 'accuracy': v(0, 90), 'magic evasion': v(0, 90), 'spells': {k: v(0, 4) for k in range(1, 9)}}, 'rows': {k: row() for k in range(old + 1, new + 1)}}
        if n in (4, 5): m['sets'] = [{k: v(-1, 3) for k in STATS} for _ in range(r.choice((0, 3, 8)))]
        if n == 5: m['magic'] = v(1, 60)
        if n == 6: m['esper'] = r.choice((0, *range(62, 89)))
        if n == 3: m['grown']['left'] = {k: v(0, 4) for k in range(1, 9)}
        return m, {}
    return case


def camel(k): return ''.join(x.capitalize() for x in k.split('_'))


ENOUGH = 'the levels are done, what follows is another matter'


def enough(w, name): raise ValueError(ENOUGH)


def grow_run(n):
    def run(w, case, chance):
        m, tops = case; start(w, case, chance); X = CLASS[n]; who = w.new(D + 'PlayerCharacterParameter', ConfirmedLevel=m['old']); P = D + 'PlayerCharacterParameter::'; O = D + 'User.OwnedCharacterData'
        for k, name in NAMES.items(): who.facts['Addtional' + name] = m['grown'].get(k, 0); w.rule(P + 'set_Addtional' + name, lambda w, _, name=name: who.facts.__setitem__('Addtional' + name, signed(w.arg(1))) or 0)
        for x in ('ConfirmedVitality', 'NaturalVitality'): who.facts[x] = lambda w, _: m['vitality'] + who.facts['AddtionalVitality']
        who.facts['NaturalMagic'] = lambda w, _: m['magic'] + who.facts['AddtionalMagic']
        w.rule(P + 'set_AddtionalLevel', lambda w, _: who.facts.__setitem__('AddtionalLevel', signed(w.arg(1))) or 0); w.rule('UnityEngine.Random::InitState', lambda w, _: w.chance.seed(signed(w.arg(0))) or 0)
        spells = w.things[w.pointer(dict(m['grown']['spells']))]; w.set(who, 'AddtionalMaxMpCountList', spells); left = w.things[w.pointer(dict(m['grown'].get('left', {})))]; w.set(who, 'CurrentMpCountList', left); member = w.new(O, Id=m['id'], JobId=m['job'], parameter=who, CurrentExp=0, characterStatusId=1, GetExpTableGroupId=1, GetGrowthCurveGroupId=1)
        w.rule('Last.Systems.ExpUtility::GetExpLevel', m['new']); w.rule(M + 'MasterManager::GetData', 0)
        table = {k: w.new(M + 'GrowthCurve', Id=k, GroupId=1, Lv=k, InsertType1=x['kinds'][0], InsertType2=x['kinds'][1], InsertType3=x['kinds'][2], HpValue1=x['hit points'][0], HpValue2=x['hit points'][1], MpValue1=x['magic points'][0], MpValue2=x['magic points'][1], **{camel(s): x[s] for s in STATS}, AccuracyRate=x['accuracy'], MagicEvasionRate=x['magic evasion'], **{'MagicalTimes%d' % i: c for i, c in enumerate(x['spells'], 1)}) for k, x in m['rows'].items()}
        sets = {k: w.new(M + 'ParameterSet', Id=k, GrowthCurveGroupId=1, **{camel(s): x[s] for s in STATS}) for k, x in enumerate(m.get('sets', ()), 1)}; which = {M + 'GrowthCurve': table, M + 'ParameterSet': sets}
        w.rule(M + 'MasterManager::GetList', lambda w, _: w.pointer(which.get(w.P.instance(w.tags[w.arg(1)][1])[2][-1]) or {}) or w.wide([])); S = 'Last.Management.CheatSettingsClient'
        w.rule(S + '::Instance', lambda w, _: w.new(S))
        for x in ('Abp', 'MagicProficiency', 'JobProficiency'): w.rule(S + '::GetResult' + x, lambda w, _: signed(w.arg(1)))                # the multipliers that a player may set
        w.rule(O + '::get_OwnedJob', lambda w, _: w.new(D + 'User.OwnedJobData', Id=1, Level=1, CurrentProficiency=0))
        if n == 3: w.disown(X + '::GetActionCount'); w.rule(X + '::GetActionCount', enough)
        if n == 5: w.rule(O + '::get_OwnedJob', enough)
        if n == 6: asked = []; w.rule(O + '::get_characterStatusId', lambda w, name: enough(w, name) if asked else asked.append(1) or 1)
        T = 'Serial.Template.Management.'
        if n in (5, 6):                                                   # what the game asks through a go-between, answered by the class behind it
            real = {5: 'JobInfomation', 6: 'MagicStone'}[n]; behind = 'Serial.FF%d.Management.%sData' % (n, real); made = w.new(behind); w.rule('Serial.ProviderManager::get_Instance', lambda w, _: w.new('Serial.ProviderManager', **{real + 'Provider': w.new(T + real + 'Provider')}))
            if n == 6: w.call(w.P.address(w.P.find(behind + '::.ctor')[0]), made, 0); member.facts['MagicStoneId'] = m['esper']
            for name in ('GetFormulaHp', 'GetFormulaMp') if n == 5 else ('GetParameterType', 'GetParameterValue'):
                w.rule(T + real + 'Provider::' + name, lambda w, _, name=name: w.call(w.P.address(w.P.find(behind + '::' + name)[0]), made, w.arg(1), w.arg(2), 0) if name != 'GetParameterType' else w.call(w.P.address(w.P.find(behind + '::' + name)[0]), made, w.arg(1), 0))
        i = w.P.find(X + '::Execution')[0]; args = [member, m['seed'], w.new('Last.Battle.BattleSkillUpInformation')]
        try: w.call(w.P.address(i), *([] if w.P.is_static(i) else [w.new(X, KnightMaxMagticCount=4, NinjaMaxMagicCount=4)]), *args, 0)
        except Exception as e:
            if ENOUGH not in str(e): raise
        return {**{k: who.facts['Addtional' + name] for k, name in NAMES.items()}, 'spells': dict(spells.facts['pairs']), **({'left': dict(left.facts['pairs'])} if n == 3 else {})}
    return run


LADDER = [0, *range(25, 850, 55)]                                         # FF2: made-up points for the levels 1 to 16 of a skill (the game's own stand in its table exp_table)
USE = 'Last.Systems.StatusUpProvider'


def practice_2_case(seed):
    r = random.Random(seed); v = lambda a, b: r.randint(a, b); name = ('weapons', 'weapons', 'spell', 'dodges', 'guards', 'hit points', 'magic points', 'strength', 'intelligence', 'spirit', 'agility', 'menu')[seed % 12]
    if name == 'weapons':
        hand = lambda: r.choice(('shield', None, 43, 1, 5, 6, 8, 10, 12, 1, 43)); logs = [{'right': hand(), 'left': hand()}]
        for _ in range(v(0, 5)): logs.append(dict(logs[0]) if r.random() < .8 else {'right': hand(), 'left': hand()})
        for x in logs: x['hit'] = r.choice(('right', 'left', 'right', None))
        m = {'logs': logs, 'points': {k: r.choice((0, 24, 25, 79, 500, 794, 795)) for k in range(8)}, 'rank': v(0, 7), 'ladder': LADDER}
    elif name == 'menu': m = {'points': r.choice((0, 24, 78, v(0, 794), 795)), 'ladder': LADDER}
    elif name == 'spell': m = {'uses': v(1, 12), 'points': r.choice((0, v(0, 794), 795)), 'rank': v(0, 7), 'ladder': LADDER}
    elif name in ('dodges', 'guards'): m = {'count': v(0, 12), 'points': v(0, 1600), 'now': v(0, 17), 'most': 16, 'rank': v(0, 7), 'sure': r.random() < .2}
    elif name == 'hit points': m = {'hurt': r.choice((0, v(1, 400), v(1, 2000))), 'highest': v(20, 3000), 'vitality': v(1, 120), 'natural': (r.choice((500, 9999)), r.choice((40, 99))), 'fights': v(0, 9), 'by fights': r.random() < .5}
    elif name == 'magic points': m = {'spent': r.choice((0, v(1, 60), v(1, 300))), 'highest': v(5, 900), 'magic': v(1, 120), 'natural': (r.choice((300, 999)), r.choice((40, 99)))}
    elif name == 'agility': m = {'evasion': v(0, 200), 'natural': r.choice((v(1, 98), 99))}
    else: m = {'acts': v(0, 40), 'natural': r.choice((v(1, 98), 99))}
    return name, m, {}


def practice_2_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); P = D + 'PlayerCharacterParameter::'; O = D + 'User.OwnedCharacterData'; S = 'Last.Management.CheatSettingsClient'; got = {}; E = 'Last.Systems.ExpUtility::'; I = 'Last.Systems.IArmCalcResult::'; find = lambda x: w.P.address(w.P.find(USE + '::' + x)[0])
    who = w.new(D + 'PlayerCharacterParameter'); member = w.new(O, Id=1, characterStatusId=1, parameter=who, NumberOfButtles=m.get('fights', 0)); me = w.new(USE, skillMaxPhysicalAvoidance=m.get('most', 0), skillMaxAbilityAvoidance=m.get('most', 0)); type(w).own(w, USE + '::.cctor'); w.call(find('.cctor'))
    for x in ('MaxHp', 'MaxMp', 'Power', 'Vitality', 'Agility', 'Intelligence', 'Spirit', 'Magic'): who.facts['Addtional' + x] = 0; w.rule(P + 'set_Addtional' + x, lambda w, _, x=x: got.__setitem__(x, signed(w.arg(1))) or 0)
    w.rule(S + '::Instance', lambda w, _: w.new(S))
    for x in ('ParameterUpValue', 'LearningProficiency', 'MagicLearningProficiency'): w.rule(S + '::GetResult' + x, lambda w, _: signed(w.arg(1)))
    w.rule(E + 'GetNextTotalExp', lambda w, _: next_total(signed(w.arg(1)), LADDER)); w.rule(E + 'GetExpLevel', lambda w, _: level_of(signed(w.arg(1)), LADDER))
    def log(kind, right=None, left=None, hit=None, **more):
        result = w.new('System.Object', hit=hit); act = w.new('Last.Battle.BattleActData', abilityList=w.list([w.new(M + 'Ability', TypeId=kind, Id=more.get('id', 5), SystemId=more.get('system', 3), UseValue=0)]))
        thing = lambda h: 0 if h is None else w.new(D + 'User.OwnedItemData', Armor=w.new(M + 'Armor', TypeId=1, Id=5, Defense=1)) if h == 'shield' else w.new(D + 'User.OwnedItemData', Weapon=w.new(M + 'Weapon', TypeId=1, Id=5, CategoryType=h))
        out = w.new('Last.Battle.BattleActLogData', BattleActData=act, CalcResultList=w.list([result])); [w.set(out, k, thing(h)) for k, h in (('RightItem', right), ('LeftItem', left)) if h is not None]; return out
    w.rule(I + 'IsRightArmHit', lambda w, _: int(w.things[w.arg(0)].facts['hit'] == 'right')); w.rule(I + 'IsLeftArmHit', lambda w, _: int(w.things[w.arg(0)].facts['hit'] == 'left'))
    if name in ('weapons', 'dodges', 'guards'): points = w.things[w.pointer(dict(m['points']) if name == 'weapons' else {8: m['points'], 9: m['points']})]; w.set(member, 'SkillLevelTargets', points)
    if name == 'weapons': w.call(find('ExecutionSkillUpWeapon'), me, member, w.list([log(4, x['right'], x['left'], x['hit']) for x in m['logs']]), m['rank'], 0); return dict(points.facts['pairs'])
    if name in ('spell', 'menu'):
        spell = w.new(D + 'User.OwnedAbility', ability=w.new(M + 'Ability', Id=5), SkillLevel=m['points']); w.set(member, 'OwnedAbilityList', w.list([spell])); w.rule(D + 'User.OwnedAbility::set_SkillLevel', lambda w, _: spell.facts.__setitem__('SkillLevel', signed(w.arg(1))) or 0); w.rule('Misc.MiscAssetDescAccessor::get_Desc', enough)
        try:
            if name == 'menu': X = 'Last.Management.UserDataManager'; w.rule(X + '::Instance', lambda w, _: w.new(X)); w.rule('Last.Management.OwnedCharacterClient/IOwnedCharacterClient::GetOwnedCharacterList', lambda w, _: w.list([member])); w.call(find('SkillUpAbilityUsedInMenu'), me, 1, spell.facts['ability'], 0)
            else: w.call(find('ExecutionSkillUpMagic'), me, member, w.list([log(1 + k % 2) for k in range(m['uses'])]), m['rank'], 0)
        except Exception as e:
            if ENOUGH not in str(e): raise
        return spell.facts['SkillLevel']
    if name in ('dodges', 'guards'):
        who.facts.update(ConfirmedEvasionCount=m['now'], ConfirmedMagicDefenseCount=m['now']); logs = w.list([log(4 if name == 'dodges' else 13) for _ in range(m['count'])] + [log(9)] * 2)
        w.call(find('ExecutionSkillUp' + ('PhysicalAvoidance' if name == 'dodges' else 'AbilityAvoidance')), me, member, logs, m['rank'], *([int(m['sure'])] if name == 'dodges' else []), 0); return points.facts['pairs'][8 if name == 'dodges' else 9]
    if name == 'hit points':
        who.facts.update(ConfirmedMaxHp=m['highest'], ConfirmedVitality=m['vitality'], NaturalMaxHp=m['natural'][0], NaturalVitality=m['natural'][1]); X = 'Last.Management.UserDataManager'; w.rule(X + '::Instance', lambda w, _: w.new(X, CheatSettingsData=w.new(D + 'CheatSettingsData', isHpIncreaseByFightCount=m['by fights'])))
        w.call(find('ExecutionParameterUpHp'), me, member, m['hurt'], 0); return got.get('MaxHp', 0), got.get('Vitality', 0), w.i32(member.at + 0x98)
    if name == 'magic points': who.facts.update(ConfirmedMaxMp=m['highest'], ConfirmedMagic=m['magic'], NaturalMaxMp=m['natural'][0], NaturalMagic=m['natural'][1]); w.call(find('ExecutionParameterUpMp'), me, member, m['spent'], 0); return got.get('MaxMp', 0), got.get('Magic', 0)
    A = 'Last.Battle.DamageAggregater'; full = {'strength': 'Power', 'intelligence': 'Intelligence', 'spirit': 'Spirit', 'agility': 'Agility'}
    A = next(k for k in w.P.where if k.endswith('DamageAggregater::Instance')).rsplit('::', 1)[0]; w.rule(A + '::Instance', lambda w, _: w.new(A)); w.rule(A + '::GetDamageByCharaId', 0); w.rule(A + '::GetMPDamageByCharaId', 0)
    for k, x in full.items(): who.facts['Natural' + x] = m['natural'] if k == name else 99                                # the others stand at their limit and ask for no chance
    who.facts['ConfirmedEvasionRate'] = m.get('evasion', 0); w.call(find('ExecutionParameterUp'), me, member, w.list([log({'strength': 4, 'intelligence': 2, 'spirit': 1, 'agility': 9}[name]) for _ in range(m.get('acts', 0))] + [log(9)]), 0); return got.get(full[name], 0)


GROW = 'what a member gains with a level'
RULES = {n: [(GROW, [CLASS[n] + '::Execution'], (CLASS[n] + '::*', CLASS[n] + '/*', 'Last.Systems.GrowthCurveUtility::*', 'Last.Systems.ParameterUtility::SetGrowthParameter', 'Serial.FF5.Management.JobInfomationData::GetFormulaHp', 'Serial.FF5.Management.JobInfomationData::GetFormulaMp', 'Serial.FF5.Management.JobInfomationData/*', 'Serial.FF6.Management.MagicStoneData::*'), rule, grow_case(n), grow_run(n), lambda K, c, d, _r=rule: _r(K, c[0], d))] for n, rule in ((1, grow_1), (3, grow_3), (4, grow_4), (5, grow_5), (6, grow_6))}
RULES[2] = [('what a member learns by doing', [USE + '::' + x for x in ('ExecutionSkillUpWeapon', 'GetSkillUpWeaponTarget', 'ExecutionSkillUpMagic', 'SkillUpAbilityUsedInMenu', 'ExecutionSkillUpPhysicalAvoidance', 'ExecutionSkillUpAbilityAvoidance', 'ExecutionParameterUp', 'ExecutionParameterUpHp', 'ExecutionParameterUpMp', 'CalcAdditionalParameterValue')], (USE + '::*', USE + '/*'), practice_2, practice_2_case, practice_2_run, lambda K, c, d: practice_2(K, *c[:2], d))]
