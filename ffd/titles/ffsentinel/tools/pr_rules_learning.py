#!/usr/bin/env python3
"""What a member learns after a fight in the Pixel Remasters of FINAL FANTASY III to VI, written out; pr_rules.py tests it beside the program.

    python3 -B tools/pr_rules.py GAME_FOLDER --only "learns after a fight"      # beside the program (docs/games/pr-rules.md)

FINAL FANTASY has nothing of the kind (spells are bought), FINAL FANTASY II is in pr_rules_growth.py (one grows by what one does). The rows are the game's table ``learning``."""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start
from pr_rules_growth import CLASS, ESPERS, NAMES, STATS, camel

B, D, M = 'Last.Battle.', 'Last.Data.', 'Last.Data.Master.'
BY_LEVEL, BY_ESPER, DANCE, BY_GEAR, BY_JOB = 1, 2, 3, 4, 5                # learning, type_id
RIGHT, LEFT = 11, 10                                                      # FF3: the skill of each hand
FREE = {5, 9, 15, 16, 20, 39, 301, 306}                                   # FF3, kinds of ability that train the hands without a blow
SKILL = 16                                                                # FF3: the kind that counts even without a command
BEGINS = {*range(54, 62), 93, 94, 134, 138}                               # FF3: abilities that only begin another one (the eight calls of a summoner, Terrain, Boost), which counts instead
AN_ACT, STEP, MOST_BLOWS, STEP_SKILL = 20, 99, 33, 33                     # FF3: points for an act; points for a level of a job; points for a skill that one fight may bring; points for a level of a skill
WHOLE = 100                                                               # FF6: a spell is learned
LEARN = 74                                                                # FF5 "Learn", FF6 the first of its kind: who has it learns from monsters
MAGIC, DUALCAST = 7, 31                                                   # FF6: commands
GOGO, UMARO = 13, 14                                                      # FF6: rows of the characters
LORE = 504                                                                # FF6, FF5: the kind of blue magic


# -- the rules

def learns_3(K, m, draw):
    """FINAL FANTASY III: the level of the job, the skill of both hands, and what the job teaches (only a Bard, at the job levels 10, 20 and 30).

    m: acts [{own, kinds (of its abilities), first (number of the first ability, or 0), item, command, thrown (the act used a thing), struck (a hand struck)}], job, points (99 for a level), skills {11: points, 10: points}, setting (the
    player's factor), rows [{kind, at, job, ability}], known [abilities]."""
    own = [a for a in m['acts'] if a['own']]; top, most = STEP * 98, STEP_SKILL * 98; level = lambda p: min(p // STEP + 1, 99)
    acts = sum((any(k not in (6, 7) for k in a['kinds']) or a['item']) and a['first'] not in BEGINS for a in own); before = level(m['points'])
    room = (STEP * before if before < 99 else 0) - STEP * (before - 1)   # up to the next level at most; at the last level there is none
    points = min(m['points'] + min(acts * AN_ACT, max(room, 0)), top)
    blows = sum((SKILL in a['kinds'] or a['command']) and (bool(FREE & set(a['kinds'])) or a['thrown'] or a['met']) for a in own)      # both hands learn alike, whichever struck, and from spells too
    skills = {k: min(v + min(blows, MOST_BLOWS), most) for k, v in m['skills'].items()}; after = level(points)
    new = [r['ability'] for r in m['rows'] if after != before and r['kind'] == BY_JOB and r['job'] == m['job'] and before < r['at'] <= after]
    return {'points': points, 'skills': skills, 'known': m['known'] + new}                               # no look at what is known already


def learns_4(K, m, draw):
    """FINAL FANTASY IV: spells and the like by level. m: old, new (levels), job, rows, known."""
    return {'known': m['known'] + [r['ability'] for level in range(m['old'] + 1, m['new'] + 1) for r in m['rows'] if r['kind'] == BY_LEVEL and r['job'] == m['job'] and r['at'] == level]}      # nor here


def learns_5(K, m, draw):
    """FINAL FANTASY V. m: points (of the job, with those of this fight), gained (those of this fight), job, rows, taught [contents that the job has taught so far], known [abilities]; acts [{enemy, kinds: {ability: kind}, at me, hit (how
    it went for this member: 2 is a miss, None: no answer)}], turns {spell of a monster: the member's own}. ``taught`` holds contents, ``known`` abilities. Whoever has the ability Learn learns the blue spells of the table that a monster
    used on it without missing; being down does not matter."""
    level = lambda p: min(p // STEP + 1, 99); before, after = level(m['points'] - m['gained']), level(m['points']); taught = list(m['taught']); known = list(m['known'])
    for r in m['rows'] if after != before else (): taught += [r['ability'] + 1000] if r['kind'] == BY_JOB and r['job'] == m['job'] and before < r['at'] <= after and r['ability'] + 1000 not in taught else []
    blue = []
    for i, kind in m['spells'].items() if LEARN in known else ():
        if kind == LORE and any(a['enemy'] and a['at me'] and a['hit'] not in (None, 2) and i in a['uses'] for a in m['acts']) and m['turns'].get(i, i) not in blue: blue.append(m['turns'].get(i, i))
    return {'taught': taught, 'known': known + [i for i in blue if i not in known], 'job level': after if after != before else None}


def learns_6(K, m, draw):
    """FINAL FANTASY VI. m: old, new (levels), job, status (the member's row), esper, magic points (of the fight), gear [contents worn], factors {content: how fast it teaches}, ground (of the fight; None outside of one), rows, known {ability:
    hundredths}, order [contents (here the ability + 1000) in the order in which they came], commands; acts [{lore (somebody could learn from it), uses [abilities]}], spells {ability: kind}, turns {spell of a monster: the member's own}."""
    known, order, commands = dict(m['known']), list(m['order']), list(m['commands'])
    def more(i, by):
        """Whether the spell stands at the whole now."""
        if i not in known: known[i] = 0; order.append(i + 1000)
        known[i] += by
        if known[i] < WHOLE: return False
        known[i] = WHOLE; order.extend([] if i + 1000 in order else [i + 1000]); return True
    for level in range(m['old'] + 1, m['new'] + 1):
        for r in m['rows']:
            if r['kind'] == BY_LEVEL and r['job'] == m['job'] and r['at'] == level: more(r['ability'], WHOLE)
    for r in m['rows']:
        if r['kind'] == BY_ESPER and r['at'] == m['esper']: more(r['ability'], r['rate'] * m['magic points'])
    for r in m['rows'] if m['status'] not in (GOGO, UMARO) else ():       # neither of them learns from what he wears
        if r['kind'] == BY_GEAR and r['at'] in m['gear'] and more(r['ability'], m['factors'].get(r['at'], 0) * m['magic points']) and not {MAGIC, DUALCAST} & set(commands): commands.append(MAGIC)
    lores = [i for i, kind in m['spells'].items() if kind == LORE and any(a['lore'] and i in a['uses'] for a in m['acts'])] if LEARN in known else []
    for i in lores: known[m['turns'].get(i, i)] = WHOLE
    for r in m['rows']:
        if r['kind'] == DANCE and m['ground'] == r['at'] and r['job'] == m['job'] and r['ability'] in known: known[r['ability']] = WHOLE
    return {'known': known, 'order': order, 'commands': commands}


# -- the test against the program

def learn_case(n):
    def case(seed):
        r = random.Random(seed); v = lambda a, b: r.randint(a, b); job = v(1, 5); known = r.sample(range(601, 620), v(0, 4)); kinds = {3: (5, 5, 1), 4: (1, 1, 5), 5: (5, 5, 1), 6: (1, 2, 2, 3, 4, 4)}[n]
        old = v(1, 40); new = old + r.choice((0, 1, 1, 2, 4)); m = {'job': job, 'known': known}
        if n == 3:
            points = r.choice((0, v(0, 900), v(0, 9702), 9702)); near = points // STEP + 1
            m.update(points=points, skills={k: r.choice((v(0, 40), v(0, 3234), 3220)) for k in (RIGHT, LEFT) if r.random() < .9}, acts=[])
            for _ in range(v(0, 9)):
                ks = r.choice(([], [r.choice((1, 2, 5, 6, 7, 9, 14, 15, 16, 17, 20, 39, 40, 301, 306))], [6, 7], [r.choice((6, 7, 16)), v(1, 20)]))
                m['acts'].append({'own': r.random() < .8, 'kinds': ks, 'first': r.choice((v(1, 53), v(54, 61), 93, 134, v(62, 200))) if ks else 0, 'item': r.random() < .2, 'command': r.random() < .7, 'thrown': r.random() < .2, 'met': r.random() < .5})
        elif n == 4: m.update(old=old, new=new); near = old
        else:
            spells = {i: r.choice((LORE, LORE, 1)) for i in sorted(r.sample(range(501, 520), 6))}; near = old; m.update(spells=spells, turns={i: r.choice((v(521, 530), i + 100)) for i in spells if r.random() < .4}); some = lambda: r.sample(sorted(spells), r.choice((0, 1, 1, 2)))
            if r.random() < .6: known.insert(v(0, len(known)), LEARN)
            if n == 5:
                near = v(1, 12); gained = r.choice((0, v(1, 60), v(1, 300))); m.update(points=STEP * near + v(-60, 60) + gained, gained=gained, taught=[i + 1000 for i in r.sample(range(601, 640), v(0, 4))]); near = max(near - 1, 1)
                m['acts'] = [{'enemy': r.random() < .8, 'at me': r.random() < .8, 'hit': r.choice((1, 1, 2, 3, None)), 'uses': some()} for _ in range(v(0, 6))]
            else:
                esper = r.choice((0, *range(62, 89))); worn = r.sample(range(200, 212), v(0, 4)); known = {i: r.choice((0, v(1, 99), 100)) for i in known}
                m.update(old=old, new=new, status=r.choice((8, 8, GOGO, UMARO)), esper=esper, gear=worn, factors={i: v(1, 9) for i in range(200, 212)}, ground=r.choice((None, 3, 4)), known=known, order=[i + 1000 for i in known if r.random() < .8], commands=r.choice(([1, MAGIC], [1, 3], [DUALCAST], [3])))
                m['magic points'] = r.choice((0, v(1, 10), v(1, 40))); m['acts'] = [{'lore': r.random() < .7, 'uses': some()} for _ in range(v(0, 6))]
        if n == 6:
            m['rows'] = []
            for _ in range(v(0, 16)): k = r.choice(kinds); m['rows'].append({'kind': k, 'at': {1: near + v(-1, 4), 2: r.choice((m['esper'], v(62, 88))), 3: v(3, 5), 4: v(200, 212)}[k], 'rate': v(1, 20), 'job': r.choice((job, job, v(1, 5))), 'ability': v(601, 630)})
        else: m['rows'] = [{'kind': r.choice(kinds), 'at': near + v(-1, 4), 'job': r.choice((job, job, v(1, 5))), 'ability': v(601, 640)} for _ in range(v(0, 12))]
        return m, {}
    return case


def learn_run(n):
    def run(w, case, chance):
        m, tops = case; start(w, case, chance); P = w.P; X = CLASS[n]; C = D + 'User.OwnedCharacterData'; A = D + 'User.OwnedAbility'; S = 'Last.Management.'; find = lambda name, k=0: P.address(P.find(name)[k]); U = 'Last.Systems.ExpUtility::'
        spell = {}; content = {}
        def ability(i, kind=1):
            if i not in spell: spell[i] = w.new(M + 'Ability', Id=i, TypeId=kind, SystemId=3); content[i + 1000] = w.new(M + 'Content', Id=i + 1000, TypeId=4, TypeValue=i)
            return spell[i]
        def owned(i, skill=0): th = w.new(A, SkillLevel=skill); w.set(th, 'ability', ability(i)); w.set(th, 'content', content[i + 1000]); return th
        def made(w, _): th = w.things[w.arg(0)]; w.set(th, 'ability', w.things[w.arg(1)]); w.set(th, 'content', w.things.get(w.arg(2))); th.facts['SkillLevel'] = signed(w.arg(3)); return 0
        w.rule(A + '::.ctor', made); w.rule(A + '::set_SkillLevel', lambda w, _: w.things[w.arg(0)].facts.__setitem__('SkillLevel', signed(w.arg(1))) or 0)
        who = w.new(D + 'PlayerCharacterParameter', ConfirmedLevel=m.get('old', 5), **{'Addtional' + x: 0 for x in NAMES.values()}, ConfirmedVitality=1, NaturalVitality=1, NaturalMagic=1); have = w.list([owned(i, m['known'][i] if n == 6 else 0) for i in m['known']]); order = w.list(list(m.get('order', ())), 4)
        for x in (*NAMES.values(), 'Level'): w.rule(D + 'PlayerCharacterParameter::set_Addtional' + x, 0)
        for x in ('AddtionalMaxMpCountList', 'CurrentMpCountList'): w.set(who, x, {k: 0 for k in range(1, 9)})
        w.rule('UnityEngine.Random::InitState', 0); member = w.new(C, Id=3, JobId=m['job'], parameter=who, CurrentExp=0, characterStatusId=m.get('status', 3), GetExpTableGroupId=1, GetGrowthCurveGroupId=1)
        w.set(member, 'OwnedAbilityList', have); w.set(member, 'AdditionOrderOwnedAbilityIds', order)
        rows = {k: w.new(M + 'Learning', Id=k, TypeId=x['kind'], Value1=x['at'], Value2=x.get('rate', 0), JobId=x['job'], ContentId=x['ability'] + 1000) for k, x in enumerate(m['rows'], 1)}; [ability(x['ability']) for x in m['rows']]
        flat = lambda k: w.new(M + 'GrowthCurve', Id=k, GroupId=1, Lv=k, InsertType1=1, InsertType2=1, InsertType3=1, HpValue1=0, HpValue2=0, MpValue1=0, MpValue2=0, **{camel(s): 0 for s in STATS}, AccuracyRate=0, MagicEvasionRate=0, **{'MagicalTimes%d' % i: 0 for i in range(1, 9)})
        table = {M + 'Learning': rows, M + 'GrowthCurve': {k: flat(k) for k in range(m.get('old', 0) + 1, m.get('new', 0) + 1)}, M + 'Content': content, M + 'Ability': spell}
        kind = lambda w, k: w.P.instance(w.tags[w.arg(k)][1])[2][-1]
        w.rule(M + 'MasterManager::GetList', lambda w, _: w.pointer(table.get(kind(w, 1)) or {}) or w.wide([])); w.rule(M + 'MasterManager::GetData', lambda w, _: table.get(kind(w, 2), {}).get(signed(w.arg(1)), 0))
        w.rule(S + 'CheatSettingsClient::Instance', lambda w, _: w.new(S + 'CheatSettingsClient'))
        for x in ('Abp', 'MagicProficiency', 'JobProficiency'): w.rule(S + 'CheatSettingsClient::GetResult' + x, lambda w, _: signed(w.arg(1)))
        manager = w.new(S + 'UserDataManager'); w.rule(S + 'UserDataManager::Instance', manager); w.write(manager.at + 0xA0, w.new('System.Object').at.to_bytes(8, 'little')); w.rule('System.Collections.Generic.HashSet`1::Contains', 1)
        w.rule(U + 'GetExpLevel', lambda w, _: m.get('new', 5) if w.arg(2) & 0xFFFFFFFF == 1 else min(signed(w.arg(1)) // STEP + 1, 99)); logs = []
        if n == 3:
            w.rule('UnityEngine.Mathf::Max', lambda w, _: float(max(w.real(0), w.real(1)))); w.rule('UnityEngine.Mathf::CeilToInt', lambda w, _: int(-(-w.real(0) // 1)))
            job = w.new(D + 'User.OwnedJobData', Id=m['job'], Level=1, CurrentProficiency=m['points']); w.rule(D + 'User.OwnedJobData::set_CurrentProficiency', lambda w, _: job.facts.__setitem__('CurrentProficiency', signed(w.arg(1))) or 0); member.facts['OwnedJob'] = job
            skills = w.things[w.pointer(dict(m['skills']))] if m['skills'] else w.new('System.Object', pairs={}); w.set(member, 'SkillLevelTargets', skills)
            cheat = w.new('System.Object'); w.write(cheat.at + 0x34, struct.pack('<f', 1.0)); w.write(manager.at + 0xA8, cheat.at.to_bytes(8, 'little'))
            w.rule(U + 'GetLevelExp', lambda w, _: STEP * (signed(w.arg(0)) - 1)); w.rule(U + 'GetNextTotalExp', lambda w, _: 0 if signed(w.arg(1)) >= STEP * 98 else STEP * (signed(w.arg(1)) // STEP + 1))
            table[M + 'ExpTable'] = {k: w.new(M + 'ExpTable', Id=k, TypeId=t, GroupId=g, Lv=lv, TotalExp=e) for k, (t, g, lv, e) in enumerate(((101, m['job'], 99, STEP * 98), (101, m['job'], 5, 396), (101, 77, 99, 7), (201, 1, 99, STEP_SKILL * 98), (201, 1, 1, 0)), 1)}
            me = w.new('BattlePlayerData', ownedCharacterData=member); other = w.new('BattlePlayerData', ownedCharacterData=w.new(C, Id=8)); beast = w.new(B + 'BattleEnemyData')
            w.set(me, 'ownedCharacterData', member)
            for k, a in enumerate(m['acts']):
                list_ = [w.new(M + 'Ability', Id=a['first'] if j == 0 else 300 + j, TypeId=t) for j, t in enumerate(a['kinds'])]
                act = w.new(B + 'BattleActData', AttackUnitData=me if a['own'] else (other, beast)[k % 2], abilityList=w.list(list_), itemList=w.list([w.new(D + 'User.OwnedItemData')] if a['item'] else []), Command=w.new(M + 'Command') if a['command'] else None, CurrentUseType=2 if a['thrown'] else 1)
                logs.append(w.new(B + 'BattleActLogData', BattleActData=act, CalcResultList=w.list([w.new('Last.Systems.CalcResult')] if a['met'] else [])))
        if n in (5, 6):
            for i, k in m['spells'].items(): ability(i, k)
            for i in m['turns'].values(): ability(i, 2)
            me = w.new('BattlePlayerData'); w.set(me, 'ownedCharacterData', member); other = w.new('BattlePlayerData'); w.set(other, 'ownedCharacterData', w.new(C, Id=8)); w.rule(B + 'BattlePlugManager::GetPlayerUnits', w.list([other, me])); w.rule(S + 'UserDataClient::AddOwnedMagic', 0); gained = w.list([], 4); beast = w.new(B + 'BattleEnemyData')
            manage = w.new('Serial.ProviderManager'); T = 'Serial.Template.Management.'; w.rule('Serial.ProviderManager::get_Instance', manage); orders = w.list([w.new(M + 'Command', Id=c) for c in m.get('commands', ())]); w.set(member, 'CommandList', orders); table[M + 'Command'] = {c: w.new(M + 'Command', Id=c) for c in (1, 3, MAGIC, 17, DUALCAST)}
        if n == 5:
            job = w.new(D + 'User.OwnedJobData', Id=m['job'], Level=1, CurrentProficiency=m['points']); member.facts['OwnedJob'] = job; raised = []; w.rule(D + 'User.OwnedJobData::set_Level', lambda w, _: raised.append(signed(w.arg(1))) or 0)
            taught = w.list(list(m['taught']), 4); w.set(member, 'LearningAbilitys', taught); w.set(manage, 'BlueMagicProvider', w.new(T + 'BlueMagicProvider')); w.rule(T + 'BlueMagicProvider::GetLearningAbilityId', lambda w, _: m['turns'].get(signed(w.arg(1)), signed(w.arg(1))))
            w.rule('Last.Systems.ICalcResult::GetHitType', lambda w, _: w.things[w.arg(0)].facts['hit'])
            for a in m['acts']:
                act = w.new(B + 'BattleActData', AttackUnitData=beast if a['enemy'] else other, abilityList=w.list([spell[i] for i in a['uses']])); w.write(act.at + P.place(P.names.index[act.kind], 'TargetUnitDatas')[0], w.u64(w.list([other, me] if a['at me'] else [other]).at + 0x10).to_bytes(8, 'little'))
                answer = w.new('Last.Systems.CalcResult', hit=a['hit']); logs.append(w.new(B + 'BattleActLogData', BattleActData=act)); w.set(logs[-1], 'CalcResult', {other.at: w.new('Last.Systems.CalcResult', hit=1), **({me.at: answer} if a['hit'] is not None else {})})
        if n == 6:
            member.facts['MagicStoneId'] = m['esper']; w.set(member, 'EquipmentData', {k: w.new(D + 'User.OwnedItemData', ContentId=c) for k, c in enumerate(m['gear'], 1)} or w.things[w.wide([])])
            for k in ('MagicStoneProvider', 'EquipmentMagicProvider', 'GogoAbilityProvider', 'CommandSortProvider'): w.set(manage, k, w.new(T + k))
            w.rule(T + 'MagicStoneProvider::GetParameterType', 0); w.rule(T + 'MagicStoneProvider::GetParameterValue', 0); w.rule(T + 'MagicStoneProvider::GetLearnigValueMax', WHOLE); w.rule(T + 'GogoAbilityProvider::IsGogo', lambda w, _: signed(w.arg(1)) == GOGO)
            w.rule(T + 'EquipmentMagicProvider::GetAcquisitionMagnification', lambda w, _: m['factors'].get(signed(w.arg(1)), 0)); w.rule(T + 'CommandSortProvider::SortBattleCommand', 0); w.rule(S + 'OwnedCharacterClient::UpdateChangeCommandForAccessory', lambda w, _: w.arg(1))
            desc = w.new('Misc.MiscAssetDesc'); w.rule('Misc.MiscAssetDescAccessor::get_Desc', desc); pairs = []
            for a, b in m['turns'].items(): pairs.append(w.new('Misc.MiscAssetDesc/ExchangeLearningAbility')); w.write(pairs[-1].at + 0x10, struct.pack('<ii', a, b))
            w.write(desc.at + P.place(P.names.index[desc.kind], 'exchange_learning_ability')[0], w.u64(w.list(pairs).at + 0x10).to_bytes(8, 'little')); w.set(w.plug, 'isBattle', m['ground'] is not None)
            option = w.new(B + 'BattleOption'); w.write(option.at + 0x14, struct.pack('<i', m['ground'] or 0)); w.set(w.plug, 'BattleOption', option)
            for a in m['acts']: logs.append(w.new(B + 'BattleActLogData', BattleActData=w.new(B + 'BattleActData', AttackUnitData=beast, abilityList=w.list([spell[i] for i in a['uses']]), IsLearningAbility=a['lore'])))
        info = w.new(B + 'BattleSkillUpInformation', BattleActLogDataList=w.list(logs), AP=m.get('gained', 0), MagicPoint=m.get('magic points', 0)); i = P.find(X + '::Execution')[0]; me = w.new(X)
        if n != 4: type(w).own(w, X + '::.ctor') if P.extent(find(X + '::.ctor')) else w.let(find(X + '::.ctor'), find(X + '::.ctor') + 0x2F); w.call(find(X + '::.ctor'), me, 0)                  # which abilities and kinds it means stands there
        w.call(P.address(i), *([] if P.is_static(i) else [me]), member, 1, info, 0)
        out = {'known': [x.facts['ability'].facts['Id'] for x in w.items(have.at)]}
        if n == 5: out.update(taught=[signed(int(x)) for x in w.items(taught.at)]); out['job level'] = raised[-1] if raised else None
        if n == 6: out = {'known': {x.facts['ability'].facts['Id']: x.facts['SkillLevel'] for x in w.items(have.at)}, 'order': [signed(int(x)) for x in w.items(order.at)], 'commands': [x.facts['Id'] for x in w.items(orders.at)]}
        if n == 3: out.update(points=job.facts['CurrentProficiency'], skills=dict(skills.facts['pairs']))
        return out
    return run


LEARNS = 'what a member learns after a fight'
RULES = {n: [(LEARNS, [CLASS[n] + '::Execution'], (CLASS[n] + '::*', CLASS[n] + '/*', 'Last.Systems.GrowthCurveUtility::*', 'Last.Systems.ParameterUtility::SetGrowthParameter', *(['Serial.FF6.Management.MagicStoneData::*'] if n == 6 else [])), rule, learn_case(n), learn_run(n), lambda K, c, d, _r=rule: _r(K, c[0], d))] for n, rule in ((3, learns_3), (4, learns_4), (5, learns_5), (6, learns_6))}
