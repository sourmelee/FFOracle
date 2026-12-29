#!/usr/bin/env python3
"""Who acts when in the six Pixel Remasters: who is caught unawares, whether running succeeds, the order of a turn, and the gauge, written out; pr_rules.py tests them.

    python3 -B tools/pr_rules.py GAME_FOLDER --only "unawares"                  # one rule beside the program (docs/games/pr-rules.md)

FF1, FF2 and FF3 go by turns (Last.Battle.BattleProgressTurn), FF4, FF5 and FF6 by a gauge (Last.Battle.BattleProgressATB and its FF6 kind). All six programs hold both; which one runs is the game's."""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start

B, D, M = 'Last.Battle.', 'Last.Data.', 'Last.Data.Master.'
PLAIN, FIRST_STRIKE, BACK_ATTACK, THEY_STRIKE_FIRST, PINCER, SIDE_ATTACK = range(6)                      # how a fight begins
COLUMN = (1, 5, 2, 6, 3, 4)                                               # which battle_pattern of a formation speaks of each beginning
STATES = ('NORMAL', 'PREEMPTIVE_ATTACK', 'BACK_ATTACK', 'ENEMY_PREEMPTIVE_ATTACK', 'CROSS_FIRE', 'SIDE_ATTACK')
ALARM_EARRING, GALE_HAIRPIN, GODDESS = 324, 325, 470                       # FF6: two relics (contents), and the one formation in which a member alone may stand on both sides
VIGILANCE, KEEN = 77, 78                                                  # FF5: the abilities Vigilance and First Strike
SWIFT = (11, 304, 305)                                                    # FF3: kinds of ability that go first
GUARD = 5                                                                 # the kind of ability that defends


def lots(weights, draw):
    """One of several, each as likely as its weight: a number below their sum, then down the list until it is spent."""
    n = draw(0, sum(weights))
    for k, w in enumerate(weights):
        n -= w
        if n < 0: return k
    return len(weights) - 1


# -- the rules

def ambush(K, ours, theirs, may, draw, sixth=None, owned=()):
    """How a fight begins, all six games. ours, theirs: the levels of both sides; may: battle_pattern1 to 6 of the formation, 0 where a beginning is not allowed.

    sixth: FF6 alone: formation, spared (the formations on which the Alarm Earring has no hold), wears (contents worn by the party). owned: FF5 alone: the abilities that the members own."""
    quick = sum(ours) / len(ours) > sum(theirs) / len(theirs)
    weights = [K.get('%s_WALKING_%s' % ('HIGH' if quick else 'LOW', s), 0) * min(may[c - 1], 1) for s, c in zip(STATES, COLUMN)]
    if VIGILANCE in owned: weights[BACK_ATTACK] = 0
    if KEEN in owned: weights[FIRST_STRIKE] *= 3
    if sixth:
        if len(ours) == 1 and sixth['formation'] != GODDESS: weights[SIDE_ATTACK] = 0                   # one alone cannot stand on both sides of the others ...
        if len(theirs) == 1: weights[PINCER] = 0                          # ... and neither can one monster
        if ALARM_EARRING in sixth['wears'] and sixth['formation'] not in sixth['spared']: weights[BACK_ATTACK] = weights[PINCER] = 0
        if GALE_HAIRPIN in sixth['wears'] and may[COLUMN[FIRST_STRIKE] - 1] == 1: weights[PLAIN] = max(weights[PLAIN] - 13, 0); weights[FIRST_STRIKE] = min(weights[FIRST_STRIKE] + 13, 100)
    return lots(weights, draw) if any(weights) else PLAIN


def escape(K, ours, theirs, fear, draw, rate=None):
    """Whether one who runs gets away, where the formation leaves it to chance. ours, theirs: the levels of both sides; fear: the number of that name of whoever runs; rate: FF5's own chance for the formation, from its list (the first line of the list for a formation that is not in it)."""
    fell = draw(0, 101); chance = (K['HIGH_GETAWAY_PROBABILISTIC' if sum(ours) / len(ours) >= sum(theirs) / len(theirs) else 'GETAWAY_PROBABILITY_IS_LOW'] if rate is None else rate) + fear
    return fell <= min(chance, K['MAX_GETAWAY_PROBABILITY_RATE'])                                    # 0 to 100 are 101 numbers: a chance of 50 is 51 in 101


def turn(K, acts, able, row, state, draw, swift=False):
    """FF1, FF2, FF3: the order in which the acts of a turn are done. acts: [{monster, agility, kind (of its ability)}] as they were chosen; able: monsters that can act; row: monsters that acted one after the other up to now. Gives (numbers of the acts in their order, the new row)."""
    speed = [min(a['agility'] + draw(0, 41), 255) for a in acts]
    order = sorted(range(len(acts)), key=lambda k: -speed[k])
    if swift:                                                             # FF3: some kinds of ability go before the rest, in the order of speed; the place counts on from the last one, and starts at the front again when the list is not longer than that
        first = [k for k in order if acts[k]['kind'] in SWIFT]; order = [k for k in order if acts[k]['kind'] not in SWIFT]
        place = 0
        for k in first: place = place if len(order) > place else 0; order.insert(place, k); place += 1
    guards = [k for k in order if acts[k]['kind'] == GUARD]; order = guards[::-1] + [k for k in order if acts[k]['kind'] != GUARD]            # whoever defends goes before all, the last of them first
    out = []; most = K.get('ENEMY_CONTINUOUS_ACT_TIMES_LIMIT_%d' % able, 0)
    for k in order:
        if not acts[k]['monster']: row = 0
        elif row >= most: continue                                        # too many monsters in a row: this act is lost
        else: row += 1
        out.append(k)
    return out, row if state in (BACK_ATTACK, THEY_STRIKE_FIRST) else 0


def real4(x): return struct.unpack('<f', struct.pack('<f', x))[0]


def gauge(n):
    """FF4, FF5, FF6: how much the gauge of one figure grows in a stretch of time; at 100 it may act. m: agility, weight, monster, boss, speeds (what Haste and Slow bring), pace (the speed of battle that the player set), time (seconds). Reals of four bytes, as in the program."""
    def rule(K, m):
        v = real4(real4((m['agility'] - m['weight']) / K['ATP_COEFFICIENT']) + 1)
        if m['monster'] and n == 4: v = real4(v / K['ENEMY_ATP_COEFFICIENT'])
        if m['monster'] and n == 5: v = real4(v * real4(K['ENEMY_ATP_COEFFICIENT_BOSS' if m['boss'] else 'ENEMY_ATP_COEFFICIENT'] * real4(.01)))
        if m['monster'] and n == 6: v = real4(v / real4(K['ENEMY_ATP_COEFFICIENT'] / 10))
        speed = max(min(100 + sum(m['speeds']), 100 + K['MAX_HIGH_SPEED']), 100 - K['MAX_LOW_SPEED'])
        out = real4(real4(real4(real4(m['time'] * 30) * v) * m['pace']) * real4(speed / 100))
        return real4(out * real4(100 / K['ATB_TOTAL_AMOUNT'])) if n == 6 else out
    return rule


def wait_6(K, m):
    """FF6: the seconds between choosing and doing, which run at the pace of battle once more when they are counted down. m: member, wait (ability_wait), kind (15 and 16: up and down with Jump), tool (the wait of the command's own ability where the command is Tools), agility, quick, slow, sword (a sword technique, which takes its time from nobody), pace."""
    if not m['member'] and m['kind'] not in (15, 16): return 0.0
    wait = m['wait'] if m['tool'] is None else m['tool']; haste = (2 if m['quick'] else 1) * (.5 if m['slow'] else 1)
    if m['sword']: return real4(wait * 20 / real4(20 * m['pace']))
    return real4(wait * 20 / real4(real4(real4(m['agility'] * .5 + 20) * haste) * m['pace']))


def gauge_start(K, state, ours, theirs, own, draw):
    """FF4, FF5, FF6: where the gauges stand when a fight begins. ours: [{first (FF5: wears what lets one act at once), held (cannot act)}]; theirs: [number of the monster]; own: FF4: {monster: (from, to)}, monsters with a start of their own."""
    out = []
    for side, who in (('', ours), ('ENEMY_', theirs)):
        low, high = (K.get('%sACCUMULATION_ATB_%s%s' % (side, STATES[state], x), 0) for x in ('', '/2')); some = low or high
        for x in who:
            v = draw(low, high + 1) if some else None
            out.append(100 if v is not None and not side and x['first'] and not x['held'] else v)                                  # None: the gauge is left as it was, which is empty
    for i, x in enumerate(theirs, len(ours)):
        if x in own: out[i] = draw(own[x][0], own[x][1] + 1)
    return out


def gauge_limit(K, members, able, acts, row, spared, wait, sixth=False):
    """FF4, FF5, FF6: monsters whose gauges are full one after the other. members: [(gauge, can act)] of the party; able: monsters that can act; acts: [{monster, kind, ability}] now ready; row: monsters that acted since a member was last ready; spared: (kinds, abilities) that are put off instead of lost, by wait seconds.
    Gives (acts that go ahead, acts put off with their wait, acts lost: that gauge starts from 0, the new row). FF6 (sixth) puts nothing off, counts on when some members cannot act, and gives room for acts that go on by themselves (kind of act 8)."""
    most = K.get('ENEMY_CONTINUOUS_ACT_TIMES_LIMIT_%d' % able, 0); go, later, lost = [], [], []
    if sixth:
        if row >= most if not any(can for _g, can in members) else any(g >= 100 for g, _can in members): row = 0
        going = sum(a['goes on'] for a in acts); most += going - 1 if going else 0; spared = ((), ())
    elif any(g >= 100 or not can for g, can in members): row = 0
    for k, a in enumerate(acts):
        if not a['monster']: go.append(k); continue
        row += 1
        if row <= most: go.append(k)
        elif a['kind'] in spared[0] or a['ability'] in spared[1]: later.append((k, wait))
        else: lost.append(k)
    return go, later, lost, row


# -- the test against the program

def people(w, numbers, monsters=False, fact='Level'):
    out = []
    for a in numbers:
        info = w.new(B + 'BattleUnitDataInfo'); unit = w.new(B + 'BattleEnemyData' if monsters else 'BattlePlayerData', BattleUnitDataInfo=info); th = w.new(D + ('EnemyCharacterParameter' if monsters else 'PlayerCharacterParameter'), **{'Confirmed' + fact: a})
        w.write(info.at + 0x10, struct.pack('<Q', th.at)); unit.facts['numbers'] = th; out.append(unit)
    return out


def both_sides(r): return {'ours': [r.randint(0, 99) for _ in range(r.randint(1, 5))], 'theirs': [r.randint(0, 99) for _ in range(r.randint(1, 8))]}


def ambush_case(seed):
    r = random.Random(seed); return {**both_sides(r), 'may': [r.choice((0, 1, 1, 3)) for _ in range(6)] if r.random() < .9 else [0] * 6}, {}


def ambush_6_case(seed):
    r = random.Random(seed); m = ambush_case(seed)[0]; m['ours'] = m['ours'][:4]
    if r.random() < .3: m['ours'] = m['ours'][:1]
    if r.random() < .3: m['theirs'] = m['theirs'][:1]
    return {**m, 'sixth': {'formation': r.choice((GODDESS, 5, 6, 7)), 'spared': [6, 9], 'wears': [r.choice((ALARM_EARRING, GALE_HAIRPIN, 1, 2)) for _ in range(r.randint(0, 3))]}}, {}


def ambush_5_case(seed):
    r = random.Random(seed); return {**ambush_case(seed)[0], 'owned': [r.choice((VIGILANCE, KEEN, 5, 6)) for _ in range(r.randint(0, 3))]}, {}


def mean(w, name):
    out = [signed(w.invoke(w.arg(1), int(x))) for x in w.items(w.arg(0))]; w.reg('xmm0', struct.unpack('<Q', struct.pack('<d', sum(out) / len(out)))[0]); return 0


def ambush_run(w, case, chance):
    m, tops = case; start(w, case, chance); X = B + 'BattlePopPlug'; w.rule('System.Linq.Enumerable::Average', mean); w.rule('System.Type::GetTypeFromHandle', 0); w.rule('UnityEngine.Debug::LogWarning', 0)
    def box(v): at = w.room(0x20); w.write(at, struct.pack('<QQi', w.klass(X + '/PreeMptiveState'), 0, v)); w.boxes.add(at); return at
    w.rule('System.Enum::GetNames', lambda w, n: w.list([0] * 7)); w.rule('System.Enum::GetValues', lambda w, n: w.list([box(v) for v in (0, 1, 2, 3, 4, 5, -1)]))
    six = m.get('sixth'); party = w.new(M + 'MonsterParty', Id=six['formation'] if six else 1, **{'BattlePattern%d' % (k + 1): v for k, v in enumerate(m['may'])}); C = 'Last.Management.PassiveContentManagement'; hub = w.new(C); w.write(hub.at + 0x10, struct.pack('<Q', w.new('Last.Management.PassiveContentProvider').at)); w.rule(C + '::Instance', hub); w.rule('Last.Management.IPassiveContentProvider::GetPreeMptiveWeight', lambda w, n: signed(w.arg(3)))
    plug = w.new(X); w.write(plug.at + 0x10, struct.pack('<ii', 0, -1)); ours = people(w, m['ours'])
    if six:
        real = w.P.find('Serial.FF6.Management.PassiveContentProvider::GetPreeMptiveWeight')[0]; w.rule('Last.Management.IPassiveContentProvider::GetPreeMptiveWeight', lambda w, n: signed(w.call(w.P.address(real), 0, w.arg(1), w.arg(2) & 0xFFFFFFFF, w.arg(3) & 0xFFFFFFFF, w.arg(4), w.arg(5) & 0xFF, 0)))
        desc = w.new('Misc.MiscAssetDesc'); w.write(desc.at + 0x190, struct.pack('<Q', w.list([w.new('Misc.MiscAssetDesc/ExceptAlarmEarringsMonsterParty', monster_party_id=k) for k in six['spared']]).at)); w.rule('Misc.MiscAssetDescAccessor::get_Desc', desc)
        S = 'Last.Management.SystemConfig'; w.rule(S + '::Instance', lambda w, n: w.new(S)); w.rule(S + '::GetSerialType', 6); one, two = w.new('System.Object'), w.new('System.Object'); w.write(w.plug.at + 0x58, struct.pack('<Q', one.at)); w.write(one.at + 0x38, struct.pack('<Q', two.at)); w.write(two.at + 0x10, struct.pack('<Q', party.at))
        for k, unit in enumerate(ours):
            d = w.new('Last.Data.User.OwnedCharacterData'); w.write(d.at + 0x38, struct.pack('<Q', w.wide([(p + 5, w.new('Last.Data.User.OwnedItemData', ContentId=c)) for p, c in enumerate(six['wears']) if p // 2 == k or k == 0 and p // 2 >= len(ours)]))); w.set(unit, 'ownedCharacterData', d)
    if 'owned' in m:
        real = w.P.find('Serial.FF6.Management.PassiveContentProvider::GetPreeMptiveWeight')[0]; w.rule('Last.Management.IPassiveContentProvider::GetPreeMptiveWeight', lambda w, n: signed(w.call(w.P.address(real), 0, w.arg(1), w.arg(2) & 0xFFFFFFFF, w.arg(3) & 0xFFFFFFFF, 0)))          # the fifth game's bears the sixth's name in the makers' source
        for k, unit in enumerate(ours): w.set(unit, 'ownedCharacterData', w.new('Last.Data.User.OwnedCharacterData', OwnedAbilityList=w.list([w.new('Last.Data.User.OwnedAbility', ability=w.new(M + 'Ability', Id=a)) for i, a in enumerate(m['owned']) if min(i, len(ours) - 1) == k])))
    return signed(w.call(w.P.address(w.P.find(X + '::Calculation')[0]), plug, party, w.list(ours), w.list(people(w, m['theirs'], True)), 0))


def escape_case(seed):
    r = random.Random(seed); return {**both_sides(r), 'fear': r.choice((0, 0, r.randint(-30, 80)))}, {}


def escape_5_case(seed): r = random.Random(seed); return {**escape_case(seed)[0], 'rate': r.randint(0, 100), 'first': r.randint(0, 100), 'listed': r.random() < .7}, {}


def escape_run(w, case, chance):
    m, tops = case; start(w, case, chance); X = _RUN; w.rule('System.Linq.Enumerable::Average', mean); ours, theirs = people(w, m['ours']), people(w, m['theirs'], True); ours[0].facts['numbers'].facts['ConfirmedFear'] = m['fear']; P = B + 'BattlePlugManager::'
    w.rule(P + 'GetPlayerUnits', lambda w, n: w.list(ours)); w.rule(P + 'GetEnemyUnits', lambda w, n: w.list(theirs)); w.rule(B + 'BattleUtility::GetUnitType', 0); w.rule(B + 'BattleActData::GetAttackParameter', ours[0].facts['numbers'])
    if 'rate' in m:
        S = 'Last.Management.SystemConfig'; w.rule(S + '::Instance', lambda w, n: w.new(S)); w.rule(S + '::GetSerialType', 5); X5 = B + 'BattleExtraDesc'; w.rule(B + 'InstantiateManager::GetMonsterParty', lambda w, n: w.new(M + 'MonsterParty', Id=7))
        desc = w.new(X5, getaway_probability_list=w.list([w.new(X5 + '/GetawayProbabilityList', monster_party_id=7 if k == 1 and m['listed'] else 90 + k, escape_rate=m['rate'] if k == 1 else m['first']) for k in range(3)]))
        w.set(w.plug, 'InstantiateManager', w.new(B + 'InstantiateManager')); w.set(w.plug, 'BattleExtraDescController', w.new(X5 + 'Controller', desc=desc))
    me = w.new(X); w.write(me.at + w.P.place(w.P.names.index[X], 'battleActData')[0], struct.pack('<Q', w.new(B + 'BattleActData', AttackUnitData=ours[0], TargetUnitDatas=w.list([ours[0]])).at)); return bool(w.call(w.P.address(w.P.find(X + '::IsEscape')[0]), me, 0) & 0xFF)


def turn_case(seed):
    r = random.Random(seed); acts = [{'monster': r.random() < .6, 'agility': r.choice((r.randint(0, 99), r.randint(200, 255))), 'kind': r.choice((1, 1, 1, 2, 3, GUARD, 11, 304, 305))} for _ in range(r.randint(1, 12))]; seats = [a for a in acts if a['monster']]
    return {'acts': acts, 'able': r.randint(1, 9), 'row': r.choice((0, 0, 1, 3)), 'state': r.randint(0, 5)}, {}


def turn_run(w, case, chance):
    m, tops = case; start(w, case, chance); X = B + 'BattleProgressTurn'; acts = []
    for a in m['acts']:
        unit = people(w, [a['agility']], a['monster'], 'Agility')[0]; w.rule(B + 'BattleActData::GetAttackParameter', lambda w, n: w.things[w.things[w.arg(0)].facts['AttackUnitData'].at].facts['numbers'])
        acts.append(w.new(B + 'BattleActData', AttackUnitData=unit, abilityList=w.list([w.new(M + 'Ability', TypeId=a['kind'])])))
    foes = lambda w, n: w.list(people(w, [1] * m['able'], True)); w.rule(B + 'BattlePlugManager::GetEnemyUnits', foes); w.rule(B + 'BattleStatusControlInfo::get_BattleEnemyDatas', foes); w.rule(B + 'BattleUtility::GetUnitType', lambda w, n: int(w.things[w.arg(0)].kind.endswith('EnemyData'))); w.rule(X + '::IfNeededStagingEnd', 0)
    ui = w.new('System.Object'); w.write(ui.at + 0x18, struct.pack('<Q', w.new(B + 'BattleStatusControlInfo').at)); w.disown(X + '::IfNeededStagingEnd')
    w.set(w.plug, 'BattleStatusControl', ui)
    w.rule('Serial.ProviderManager::get_Instance', lambda w, n: w.new('Serial.ProviderManager', BattleTurnProvider=w.new('Serial.Template.Battle.BattleTurnProvider')))
    first = 'Serial.FF3.Battle.BattleTurn::SetHighPriorityAction'; w.rule(B + 'BattleUtility::IsNotFight', 0)
    if w.P.find(first): w.rule('Serial.Template.Battle.BattleTurnProvider::SetHighPriorityAction', lambda w, n: w.call(w.P.address(w.P.find(first)[0]), 0, w.arg(1), 0))
    me = w.new(X, preeMptiveState=m['state'], isStaging=True, limitEnemyNowCount=m['row'], readyActStack_=w.list(acts))
    out = w.call(w.P.address(w.P.find(X + '::GetStackBattleActDatas')[0]), me, 0); at = {a.at: k for k, a in enumerate(acts)}; return [at[int(x)] for x in w.items(out)], w.i32(me.at + 0x28)


def gauge_case(seed):
    r = random.Random(seed); return {'agility': r.randint(0, 255), 'weight': r.choice((0, r.randint(0, 99))), 'monster': r.random() < .5, 'boss': r.random() < .4, 'speeds': [r.choice((50, -50, 100, 33, -25)) for _ in range(r.randint(0, 3))], 'pace': r.choice((1.0, .5, 1.5, .75)), 'time': r.choice((real4(1 / 60), real4(1 / 30), real4(r.random() / 10)))}, {}


def gauge_run(n):
    X = B + 'BattleProgressATB' + ('FF6' if n == 6 else 'FF0')
    def run(w, case, chance):
        m, tops = case; start(w, case, chance); K = w.K; me = w.new(X, ATBCalcCoefficient=float(K['ATP_COEFFICIENT']), ATBCalcEnemyCoefficient=K['ENEMY_ATP_COEFFICIENT']); unit = people(w, [m['agility']], m['monster'], 'Agility')[0]; unit.facts['numbers'].facts['ConfirmedWeight'] = m['weight']
        if n == 5: w.set(me, 'ATBCalcBossEnemyCoefficient', K['ENEMY_ATP_COEFFICIENT_BOSS']); w.rule(M + 'Monster::IsBoss', m['boss']); w.set(unit, 'MonsterMaster', w.new(M + 'Monster')) if m['monster'] else None
        if n == 6: w.set(me, 'ATBTotalCoefficient', real4(100 / K['ATB_TOTAL_AMOUNT']))
        w.write(w.plug.at + 0x14, struct.pack('<f', m['pace']))
        info = unit.facts['BattleUnitDataInfo']; H = B + 'HeistConditionFunction'; marks = []
        for v in m['speeds']: th = w.new(H); w.write(th.at + SPEED_AT[n], struct.pack('<i', v)); marks.append(th)
        w.write(info.at + 0x28, struct.pack('<Q', w.list(marks).at)); w.rule('UnityEngine.Time::get_deltaTime', m['time']); w.rule(B + 'IATBSpeedDiameter::GetSpeedDiameter', lambda w, _: signed(w.i32(w.arg(0) + SPEED_AT[n])))
        return real4(w.call(w.P.address(w.P.find(X + '::ATBCalc')[0]), me, unit, 0, real=True))
    return run


def wait_6_case(seed):
    r = random.Random(seed); return {'member': r.random() < .8, 'wait': r.choice((0, 1, 2, 3, 5, 9, 15, 30)), 'kind': r.choice((1, 2, 15, 16)), 'tool': r.choice((None, None, r.randint(0, 9))), 'agility': r.randint(0, 255), 'quick': r.random() < .3, 'slow': r.random() < .3, 'sword': r.random() < .2, 'pace': r.choice((1.0, .5, 1.5, .75))}, {}


def wait_6_run(w, case, chance):
    m, tops = case; start(w, case, chance); X = B + 'BattleProgressATBFF6'; w.write(w.plug.at + 0x14, struct.pack('<f', m['pace'])); unit = people(w, [m['agility']], not m['member'], 'Agility')[0]; S = 'Serial.Template.Management.KillingSwordProvider'
    unit.facts['numbers'].facts['ConfirmedConditionList'] = w.list([w.new(M + 'Condition', 0x40, Id=k, ConditionType=k) for k, on in ((15, m['quick']), (16, m['slow'])) if on]); w.rule('Serial.ProviderManager::get_Instance', lambda w, n: w.new('Serial.ProviderManager', KillingSwordProvider=w.new(S)))
    for name in w.P.where:
        if name.startswith(S + '::Is'): w.rule(name, int(m['sword']))
    w.rule('Last.Data.Master.MasterManager::GetData', lambda w, n: w.new(M + 'Ability', Id=9, TypeId=623, AbilityWait=m['tool']) if m['tool'] is not None else 0)
    act = w.new(B + 'BattleActData', AttackUnitData=unit, Command=w.new(M + 'Command', Id=1, UseValue=9, AbilityId=9), abilityList=w.list([w.new(M + 'Ability', Id=3, TypeId=m['kind'], AbilityWait=m['wait'])]))
    return real4(w.call(w.P.address(w.P.find(X + '::GetChantingTime')[0]), w.new(X), act, 0, real=True))


def gauge_start_case(n):
    def case(seed):
        r = random.Random(seed); return {'state': r.choice((0, 1, 2, 3) if n == 4 else (0, 1, 2) if n == 5 else (0, 1, 2, 4, 5)), 'ours': [{'first': n == 5 and r.random() < .4, 'held': r.random() < .2} for _ in range(r.randint(1, 5))], 'theirs': [r.randint(1, 5) for _ in range(r.randint(1, 6))], 'own': {2: (90, 100), 4: (0, 5)} if n == 4 else {}}, {}
    return case


def gauge_start_run(n):
    X = B + 'BattleProgressATB'
    def run(w, case, chance):
        m, tops = case; start(w, case, chance); P = B + 'BattlePlugManager::'; C = B + 'BattleStatusControlInfo::'; ours, theirs = people(w, [1] * len(m['ours'])), people(w, [1] * len(m['theirs']), True)
        for x, unit in zip(m['ours'], ours):
            w.set(unit, 'actNotPossibleCounter', int(x['held'])); w.set(unit, 'ownedCharacterData', w.new('Last.Data.User.OwnedCharacterData')); w.write(unit.facts['ownedCharacterData'].at + 0x38, struct.pack('<Q', w.wide([(k, w.new('Last.Data.User.OwnedItemData', ContentId=MASAMUNE if k == 1 and x['first'] else 5)) for k in (1, 2)])))
        for x, unit in zip(m['theirs'], theirs): w.set(unit, 'MonsterMaster', w.new(M + 'Monster', Id=x))
        for x, who in (('Player', ours), ('Enemy', theirs)):
            w.rule(P + 'Get%sUnits' % x, lambda w, _, who=who: w.u64(w.list(who).at + 0x10)); w.rule(C + 'get_Battle%sDatas' % x, w.rules[P + 'Get%sUnits' % x])                # arrays
        pop = w.new(_POP); w.rule(_POP + '::Calculation', m['state']); w.rule(B + 'InstantiateManager::GetMonsterParty', lambda w, _: w.new(M + 'MonsterParty')); T = 'Misc.MiscAssetDesc'; ui = w.new('System.Object'); w.write(ui.at + 0x18, struct.pack('<Q', w.new(B + 'BattleStatusControlInfo').at))
        if n == 4: w.rule('Misc.MiscAssetDescAccessor::get_Desc', w.new(T, special_accumulation_atb_monster=w.list([w.new(T + '/SpecialAccumulationATBMonster', **dict(zip(('monster_id', 'min_atb', 'max_atb'), (k, *v)))) for k, v in m['own'].items()])))
        for name, v in (('InstantiateManager', w.new(B + 'InstantiateManager')), ('BattlePopPlug', pop), ('BattleStatusControl', ui)): w.set(w.plug, name, v)
        table = w.new('System.Object', pairs={}, real=True); me = w.new(X, gaugeStatusDictionary=table); w.call(w.P.address(w.P.find(X + '::SetPreeMptive')[0]), me, 0); return [None if (v := table.facts['pairs'].get(u.at, table.facts['pairs'].get(u))) is None else int(v) for u in (*ours, *theirs)]
    return run


def gauge_limit_case(seed):
    r = random.Random(seed); able = r.choice((.93, .93, .93, .5, 0)); return {'members': [(r.choice((0, 40, 99, 100)) if r.random() < .4 else 50, r.random() < able) for _ in range(r.randint(1, 5))], 'able': r.randint(1, 9), 'acts': [{'monster': r.random() < .8, 'kind': r.choice((1, 2, 7)), 'ability': r.choice((10, 11, 12)), 'goes on': r.random() < .15} for _ in range(r.randint(0, 9))], 'row': r.choice((0, 0, 1, 2, 5)), 'spared': ([7], [12]), 'wait': 1.5}, {}


def gauge_limit_run(w, case, chance):
    m, tops = case; start(w, case, chance); X = B + 'BattleProgressATB'; P = B + 'BattlePlugManager::'; C = B + 'BattleStatusControlInfo::'; T = 'Misc.MiscAssetDesc'; E = 'System.Linq.Enumerable::'; L = 'System.Collections.Generic.List`1::'
    ours, foes = people(w, [1] * len(m['members'])), people(w, [1] * m['able'], True); table = w.new('System.Object', pairs={}, real=True); acts = []; chants = w.new('System.Object'); later = []
    for (g, can), u in zip(m['members'], ours): table.facts['pairs'][u.at] = float(g); w.set(u, 'actNotPossibleCounter', int(not can))
    for a in m['acts']: acts.append(w.new(B + 'BattleActData', AttackUnitData=people(w, [1], a['monster'])[0], CurrentActType=8 if a['goes on'] else 0, abilityList=w.list([w.new(M + 'Ability', TypeId=a['kind'], Id=a['ability'])])))
    for x, who in (('Player', ours), ('Enemy', foes)):
        w.rule(P + 'Get%sUnits' % x, lambda w, _, who=who: w.u64(w.list(who).at + 0x10)); w.rule(C + 'get_Battle%sDatas' % x, w.rules[P + 'Get%sUnits' % x])
    w.rule(B + 'BattleUtility::IsNotFight', 0); w.rule(B + 'BattleUtility::GetUnitType', lambda w, _: int(w.things[w.arg(0)].kind.endswith('EnemyData'))); ui = w.new('System.Object'); w.write(ui.at + 0x18, struct.pack('<Q', w.new(B + 'BattleStatusControlInfo').at)); w.set(w.plug, 'BattleStatusControl', ui)
    if T + '/AbilityNoContinuouseActTimesLimit' in w.P.names.index: w.rule('Misc.MiscAssetDescAccessor::get_Desc', w.new(T, ability_no_continuous_act_times_limit=w.new(T + '/AbilityNoContinuouseActTimesLimit', type_ids=w.list(list(m['spared'][0]), 4), ability_ids=w.list(list(m['spared'][1]), 4), retry_ability_wait=m['wait'])))
    if not hasattr(w, 'plain'): w.plain = w.rules[E + 'FirstOrDefault'], w.rules[L + 'Add'], w.rules[L + 'Remove']
    first, add, gone = w.plain                # the list of those who still speak their spell holds pairs, not objects
    w.rule(E + 'FirstOrDefault', lambda w, n: (w.write(w.arg(0), bytes(16)), w.arg(0))[1] if w.arg(1) == chants.at else first(w, n)); w.rule(L + 'Remove', lambda w, n: 1 if w.arg(0) == chants.at else gone(w, n))
    w.rule(L + 'Add', lambda w, n: later.append((w.u64(w.arg(1)), struct.unpack('<f', w.read(w.arg(1) + 8, 4))[0])) or 0 if w.arg(0) == chants.at else add(w, n))
    me = w.new(X, gaugeStatusDictionary=table, limitUnit=m['row'], readyAct=w.list(acts), chantingInfo=chants); w.call(w.P.address(w.P.find(X + '::ActLimitEnemey')[0]), me, 0)
    at = {a.at: k for k, a in enumerate(acts)}; place = lambda name: w.P.place(w.P.names.index[X], name)[0]
    return [at[int(x)] for x in w.items(w.u64(me.at + place('readyAct')))], [(at[a], s) for a, s in later], [k for k, a in enumerate(acts) if a.facts['AttackUnitData'].at in table.facts['pairs']], w.i32(me.at + place('limitUnit'))


MASAMUNE = 124                                                            # FF5, a content
SPEED_AT = {4: 0xb0, 5: 0xc0, 6: 0xb8}                                    # where a condition that quickens or slows keeps its number


_POP, _TURN, _RUN = B + 'BattlePopPlug', B + 'BattleProgressTurn', B + 'Function.BattleFucntion16'
_AMBUSH = ('how a fight begins: who is caught unawares', [_POP + '::Calculation', _POP + '::GetWeight'], (_POP + '::*', _POP + '/*', 'CommonUtility::GetRandWeight', 'Serial.FF6.Management.PassiveContentProvider::GetPreeMptiveWeight', 'Serial.FF6.Management.PassiveContentProvider/<>c::*'), ambush, ambush_case, ambush_run, lambda K, c, d: ambush(K, *c[0].values(), d))
_ESCAPE = ('whether one who runs gets away', [_RUN + '::IsEscape', _RUN + '::GetIsEscape'], (_RUN + '::*', _RUN + '/*', 'CommonUtility::GetRandPlus'), escape, escape_case, escape_run, lambda K, c, d: escape(K, *c[0].values(), d))
_ORDER = ('the order of a turn', [_TURN + '::GetStackBattleActDatas', _TURN + '::ActDefance', _TURN + '::ActLimitEnemey'], (_TURN + '::*', _TURN + '/*', 'Serial.FF3.Battle.BattleTurn::*', 'Serial.FF3.Battle.BattleTurn/*'), turn, turn_case, turn_run, lambda K, c, d: turn(K, *c[0].values(), d))
RULES = {1: [_AMBUSH, _ESCAPE, _ORDER], 2: [_AMBUSH, _ESCAPE, _ORDER], 3: [_AMBUSH, _ESCAPE, _ORDER[:-1] + (lambda K, c, d: turn(K, *c[0].values(), d, True),)], 4: [_AMBUSH, _ESCAPE], 5: [_ESCAPE[:4] + (escape_5_case, escape_run, lambda K, c, d: escape(K, *list(c[0].values())[:3], d, c[0]['rate' if c[0]['listed'] else 'first'])), _AMBUSH[:4] + (ambush_5_case, ambush_run, lambda K, c, d: ambush(K, *list(c[0].values())[:3], d, None, c[0]['owned']))], 6: [_AMBUSH[:4] + (ambush_6_case, ambush_run, lambda K, c, d: ambush(K, *list(c[0].values())[:3], d, c[0]['sixth']))]}
for _n in (4, 5, 6):
    _X = B + 'BattleProgressATB' + ('FF6' if _n == 6 else 'FF0')
    RULES[_n] = RULES[_n] + [('how fast the gauge fills', [_X + '::ATBCalc'], (_X + '::ATBCalc', _X + '/<>c::*'), gauge(_n), gauge_case, gauge_run(_n), lambda K, c, d, _r=gauge(_n): _r(K, c[0])),
                              ('where the gauges stand at the start', [B + 'BattleProgressATB::SetPreeMptive'], (B + 'BattleProgressATB::SetPreeMptive', B + 'BattleProgressATB/*', 'CommonUtility::GetRandPlus'), gauge_start, gauge_start_case(_n), gauge_start_run(_n), lambda K, c, d: gauge_start(K, *c[0].values(), d)),
                              ('monsters one after the other', [B + 'BattleProgressATB::ActLimitEnemey'], (B + 'BattleProgressATB::ActLimitEnemey', B + 'BattleProgressATB/*'), gauge_limit, gauge_limit_case, gauge_limit_run, lambda K, c, d, _r=_n == 6: gauge_limit(K, *c[0].values(), _r))]
RULES[6] = RULES[6] + [('the wait between choosing and doing', [B + 'BattleProgressATBFF6::GetChantingTime'], (B + 'BattleProgressATBFF6::GetChantingTime', B + 'BattleUtility::CheckHaveCondition'), wait_6, wait_6_case, wait_6_run, lambda K, c, d: wait_6(K, c[0]))]
