#!/usr/bin/env python3
"""What a fight brings in the six Pixel Remasters, written out; pr_rules.py tests it beside the program.

    python3 -B tools/pr_rules.py GAME_FOLDER --only "a fight brings"            # beside the program (docs/games/pr-rules.md)

Two steps: ``fallen_brings`` (what the fallen monsters bring together: experience, gil, things) and ``shared`` (who gets how much of it)."""
import os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start

B, D, M = 'Last.Battle.', 'Last.Data.', 'Last.Data.Master.'
ESCAPED, KO, GHOST = 3, 5, 608                                            # kinds of condition
NO_GIL, EDWARD_ALONE = 12, 13                                             # kinds of battle flag
GIL, EDWARD = 1, 7                                                        # a content that is money; FF4: the status row of the one who alone gets experience under that flag
EXP_EGG, CAT_HOOD = 327, 239                                              # FF6: contents


def cut(v, by=1): return int(v / by)


# -- the rules

def fallen_brings(K, n, m, draw):
    """m: fallen [{id, exp, gil, drop rate, drops [(content, how many)] x 8}], flags (kinds of battle flag), stolen (gil that the party stole), lost (gil that the party lost), party {ability points, magic points} (of the formation);
    FF5 'bare': gil without what was stolen; FF6 'most' {monster: how often it counts for experience}."""
    things = []
    for foe in m['fallen']:                                               # one draw for each monster, one of its eight places at most
        if not draw(0, 100) < foe['drop rate']: continue
        weights = [K.get('MONSTER_DROP_RATE_%d' % k, 0) for k in range(1, 9)]; left = draw(0, sum(weights)); place = 7
        for k, w in enumerate(weights):
            left -= w
            if left < 0: place = k; break
        content, many = foe['drops'][place]
        if content != GIL and any(c == content for c, _n in things): things = [(c, x + many if c == content else x) for c, x in things]
        elif content: things.append((content, many))                      # money is kept apart, monster by monster
    exp = 0; seen = {}
    for foe in m['fallen']:
        seen[foe['id']] = seen.get(foe['id'], 0) + 1
        if seen[foe['id']] <= m.get('most', {}).get(foe['id'], 1 << 30): exp += foe['exp']
    gil = 0 if NO_GIL in m['flags'] else sum(foe['gil'] for foe in m['fallen'])
    if NO_GIL not in m['flags'] and not m.get('bare'): gil = gil + m['stolen'] - (m['lost'] if n in (3, 6) else 0); gil = max(gil, 0) if n in (3, 5, 6) else gil       # FF5 keeps what was lost apart (GetLostGil)
    return {'experience': exp, 'gil': gil, 'money among the things': sum(x for c, x in things if c == GIL), 'things': things, **{k: m['party'][k] for k in ('ability points', 'magic points')}}


def shared(K, n, m, draw):
    """Who gets how much. m: experience, gil (as they came), things [(content, how many, is it money)], members [{id, status, conditions (kinds), had, gear [contents]}] of the party, absent (FF2 and FF4: those who are not in it), flags;
    FF5 'ability points' and 'job' (what each has in its job), FF6 'magic points', 'arena' (the Colosseum: nobody grows), 'shape' and 'most' (the gauge of Terra's other shape), FF3 'setting' (the player's factor for experience). Gives the sums that are
    shown, among how many it was shared, and what each has afterwards, in the order in which they grow."""
    away = {KO} if n in (2, 4, 5) else {KO, ESCAPED} | ({GHOST} if n == 6 else set()); up = [x for x in m['members'] if not away & set(x['conditions'])]; one = cut(m['experience'], len(up) or 1); grown = {}
    if n == 3 and m['setting']: one = one or 1
    if n == 5: one = (one or 1) if m['experience'] else 0
    money = m['gil'] + (sum(x for _c, x, coin in m['things'] if coin) if n == 2 else 0)
    if n == 6 and any(CAT_HOOD in x['gear'] for x in m['members']): money *= 2
    for x in [] if n == 6 and m['arena'] else m['members'] + (m['absent'] if n in (2, 4) else []):
        if x in m['members'] and x not in up:
            if n in (5, 6): grown[x['id']] = [x['had'], x['job' if n == 5 else 'shape']]         # looked through as well, for what it has learned (FF5: at no gain; FF6: only that)
            continue
        gain = 0 if n == 4 and EDWARD_ALONE in m['flags'] and x['status'] != EDWARD else one * 2 if n == 6 and EXP_EGG in x['gear'] else one; grown[x['id']] = [x['had'] + gain]
        if n == 5: grown[x['id']].append(x['job'] + m['ability points'])
        if n == 6: grown[x['id']].append(min(x['shape'] + m['magic points'], m['most']))
    return {'experience': m['experience'], 'gil': money, 'among': len(up), 'grown': grown}


# -- the test against the program

ROW = {'exp': 'Exp', 'gil': 'Gill', 'drop rate': 'DropRate'}
WOUNDS = {n: 0x88 for n in range(1, 7)}


def fallen_case(n):
    def case(seed):
        r = random.Random(seed); v = lambda a, b: r.randint(a, b)
        foe = lambda k: {'id': k, 'exp': r.choice((0, v(1, 200), v(1, 9000))), 'gil': r.choice((0, v(1, 500))), 'drop rate': r.choice((0, 5, 50, 100, 100)), 'drops': [(r.choice((0, 1, v(2, 9), v(2, 400))), v(1, 300)) for _ in range(8)]}
        kinds = [foe(k) for k in r.sample(range(1, 400), v(1, 3))]; fallen = [r.choice(kinds) for _ in range(v(0, 9))]
        m = {'fallen': fallen, 'flags': r.choice(([], [], [], [NO_GIL], [v(1, 11)])), 'stolen': r.choice((0, 0, v(1, 900))), 'lost': r.choice((0, 0, v(1, 2000))), 'party': {'ability points': v(0, 30), 'magic points': v(0, 9)}}
        if n == 5: m['bare'] = r.random() < .3
        if n == 6: m['most'] = {k['id']: v(1, 3) for k in kinds if r.random() < .5} if r.random() < .5 else {}
        return m, {**{'MONSTER_DROP_RATE_%d' % k: w for k, w in enumerate(r.choice(((100,) + (0,) * 7, (20, 20, 20, 10, 10, 10, 5, 5), (43, 31, 19, 7, 0, 0, 0, 0), (0, 0, 0, 0, 0, 0, 0, 9))), 1)}}
    return case


def fallen_run(n):
    def run(w, case, chance):
        m, tops = case; start(w, case, chance); P = w.P; plug = w.new(B + 'BattleAddExpPlug'); items = w.new(B + 'BattleItemDropPlug'); find = lambda name: P.address(P.find(name)[0])
        w.call(find(B + 'BattleAddExpPlug::.ctor'), plug, 0); w.call(find(B + 'BattleItemDropPlug::.ctor'), items, 0); rows = {}
        for foe in m['fallen']: rows.setdefault(foe['id'], w.new(M + 'Monster', Id=foe['id'], **{x: foe[k] for k, x in ROW.items()}, **{'DropContentId%d' % k: c for k, (c, _n) in enumerate(foe['drops'], 1)}, **{'DropContentId%dValue' % k: x for k, (_c, x) in enumerate(foe['drops'], 1)}))
        got = w.things[w.u64(plug.at + 0x10)]; lot = w.things[w.u64(items.at + 0x10)]
        for foe in m['fallen']: got.facts['items'].append(rows[foe['id']]); lot.facts['items'].append(rows[foe['id']])
        w.laid(got); w.laid(lot)
        for k, v in (('stealGil', m['stolen']), ('lostGil', m['lost']), ('enemyLostGil', m['lost'])):
            if P.place(P.names.index[plug.kind], k): w.set(plug, k, v)
        w.rule(B + 'BattlePlugManager::IsMatchBattleFlagTypes', lambda w, _: signed(w.arg(1)) in m['flags'])
        w.rule(B + 'InstantiateManager::GetMonsterParty', w.new(M + 'MonsterParty', GetAp=m['party']['ability points'], GetValue=m['party']['magic points']))
        if n == 6:
            X = 'Misc.MiscAssetDesc'; array = lambda few: w.u64(w.list(few).at + 0x10); desc = w.new(X)
            limits = [w.new(X + '/CallMonsterMaxExpValue', monster_id=k, max_value=v) for k, v in m['most'].items()]; one = w.new(X + '/MonsterPartyGetMaxExp', monster_party_id=7 if m['most'] else 8)
            for th, field, few in ((one, 'monster_max_exp_value', limits), (desc, 'monster_party_max_exp', [one])): w.write(th.at + P.place(P.names.index[th.kind], field)[0], array(few).to_bytes(8, 'little'))
            w.rule('Misc.MiscAssetDescAccessor::get_Desc', desc)
        w.set(w.plug, 'InstantiateManager', w.new(B + 'InstantiateManager'))
        w.call(find(B + 'BattleItemDropPlug::LotGilIndividualDropItem'), items, 0); money = signed(w.call(find(B + 'BattleItemDropPlug::GetDropGils'), items, 0))
        things = [(w.i32(int(x) + 0x10), w.i32(int(x) + 0x14)) for x in w.items(w.u64(items.at + 0x18))]
        return {'experience': signed(w.call(find(B + 'BattleAddExpPlug::GetExp'), plug, *([7] if n == 6 else []), 0)), 'gil': signed(w.call(find(B + 'BattleAddExpPlug::GetGil'), plug, *([int(m['bare'])] if n == 5 else []), 0)),
                'money among the things': money, 'things': things, 'ability points': signed(w.call(find(B + 'BattleAddExpPlug::GetAp'), plug, 0)), 'magic points': signed(w.call(find(B + 'BattleAddExpPlug::GetMagicValue'), plug, 0))}
    return run


def shared_case(n):
    def case(seed):
        r = random.Random(seed); v = lambda a, b: r.randint(a, b); ids = r.sample(range(1, 15), 9); most = v(20, 90)
        one = lambda i: {'id': i, 'status': r.choice((EDWARD, i)), 'conditions': r.sample((ESCAPED, KO, GHOST, 6, 7, 9), r.choice((0, 0, 0, 1, 2))), 'had': r.choice((0, v(1, 99999))), 'gear': [r.choice((EXP_EGG, CAT_HOOD, v(1, 400))) for _ in range(v(0, 3))],
                         **({'job': v(0, 500)} if n == 5 else {}), **({'shape': v(0, most)} if n == 6 else {})}
        k = v(1, 5); m = {'experience': r.choice((0, v(1, 4), v(1, 9999), v(1, 99999))), 'gil': r.choice((0, v(1, 9999))), 'things': [(v(2, 300), v(1, 400), r.random() < .3) for _ in range(v(0, 4))], 'members': [one(i) for i in ids[:k]],
                          'absent': [one(i) for i in ids[5:5 + v(0, 4)]] if n in (2, 4) else [], 'flags': r.choice(([], [EDWARD_ALONE], [NO_GIL]))}
        if n == 3: m['setting'] = r.choice((0, 1, 1))
        if n == 5: m['ability points'] = v(0, 30)
        if n == 6: m.update({'magic points': v(0, 9), 'arena': r.random() < .2, 'most': most})
        return m, {}
    return case


def shared_run(n):
    def run(w, case, chance):
        m, tops = case; start(w, case, chance); P = w.P; X = RESULT[n]; C = D + 'User.OwnedCharacterData'; S = 'Last.Management.'; find = lambda name: P.address(P.find(name)[0]); grown = {}
        def person(x):
            more = w.new(D + 'PlayerCharacterParameter', CurrentConditionList=w.list([w.new(M + 'Condition', ConditionType=c, Id=900 + c) for c in x['conditions']])); at = P.place(P.names.index[more.kind], 'CurrentConditionList')
            if at is None: w.write(more.at + WOUNDS[n], int(more.facts['CurrentConditionList']).to_bytes(8, 'little'))
            th = w.new(C, size=0x200, Id=x['id'], characterStatusId=x['status'], AdditionalExp=x['had'], parameter=more, JobId=1)
            if n == 5: job = w.new(D + 'User.OwnedJobData', Id=1, CurrentProficiency=x['job']); th.facts['OwnedJob'] = job; w.rule(D + 'User.OwnedJobData::set_CurrentProficiency', lambda w, _: w.things[w.arg(0)].facts.__setitem__('CurrentProficiency', signed(w.arg(1))) or 0)
            if n == 6: th.facts['MagicLearningValue'] = x['shape']; w.set(th, 'EquipmentData', {k: w.new(D + 'User.OwnedItemData', ContentId=c) for k, c in enumerate(x['gear'], 1)} or w.things[w.wide([])])
            return th
        party, others = [person(x) for x in m['members']], [person(x) for x in m['absent']]
        def copied(w, _):
            if w.arg(1) not in w.things: return 0
            new, old = w.things[w.arg(0)], w.things[w.arg(1)]; w.write(new.at, w.read(old.at, 0x200)); new.facts.update(old.facts); return 0
        w.rule(C + '::.ctor', copied); w.rule(D + 'BattleResultData/BattleResultCharacterData::.ctor', 0)
        for k in ('AdditionalExp', 'MagicLearningValue'): w.rule(C + '::set_' + k, lambda w, _, k=k: w.things[w.arg(0)].facts.__setitem__(k, signed(w.arg(1))) or 0)
        def grow(w, _): f = w.things[w.arg(1)].facts; grown[f['Id']] = [f['AdditionalExp'], *([f['OwnedJob'].facts['CurrentProficiency']] if n == 5 else [f['MagicLearningValue']] if n == 6 else [])]; return w.arg(1)
        w.rule('Last.Systems.IStatusUpProvider::Execution', grow); w.rule('Last.Systems.IStatusUpProvider::ExecutionLearning', grow)
        w.rule(S + 'StatusUpProviderInstanceManager::Instance', lambda w, _: w.new(S + 'StatusUpProviderInstanceManager', currentProvider=w.new('Last.Systems.StatusUpProvider' if n != 3 and n != 1 else 'Serial.FF%d.Management.StatusUpProvider' % n)))
        w.rule(S + 'CheatSettingsClient::Instance', lambda w, _: w.new(S + 'CheatSettingsClient'))
        for x in ('Exp', 'Gil', 'Abp', 'MagicProficiency'): w.rule(S + 'CheatSettingsClient::GetResult' + x, lambda w, _: signed(w.arg(1)))
        w.rule('System.DateTime::get_Now', 0); w.rule('System.DateTime::get_Millisecond', 5); w.rule(S + 'OwnedCharacterClient::SetOwnedCharacter', 0); w.rule(X + '::IsShowABP', 0)
        manager = w.new(S + 'UserDataManager'); w.rule(S + 'UserDataManager::Instance', manager); w.rule(S + 'UserDataManager::GetOwnedCharactersClone', lambda w, _: w.list([*party, *others]))
        if n == 3: cheat = w.new('System.Object'); w.write(cheat.at + 0x14, __import__('struct').pack('<f', m['setting'])); w.write(manager.at + 0xA8, cheat.at.to_bytes(8, 'little'))
        w.rule(B + 'BattlePlugManager::IsMatchBattleFlagTypes', lambda w, _: signed(w.arg(1)) in m['flags']); w.rule(B + 'BattlePlugManager::IsColosseumBattle', lambda w, _: int(m['arena']))
        things = [w.new(D + 'DropItemData', ContentId=c, DropValue=x) for c, x, _coin in m['things']]
        w.rule('Last.Management.ListItemFormatter::GetContentDataList', lambda w, _: w.list([w.things[w.pointer(w.new('Last.UI.ItemListContentData', ItemType=5 if coin else 1, Count=x))] for _c, x, coin in m['things']]))
        if n == 6:
            behind = w.new('Serial.FF6.Management.PassiveContentProvider'); w.rule(S + 'PassiveContentManagement::Instance', lambda w, _: w.new(S + 'PassiveContentManagement', provider=behind, currentProvider=behind))
            for x in ('GetExp', 'GetGil'): w.rule('Last.Management.IPassiveContentProvider::' + x, lambda w, _, x=x: w.call(find(behind.kind + '::' + x), behind, w.arg(1), w.arg(2), 0))
        info = w.new(B + 'BattleSkillUpInformation', AP=m.get('ability points', 0), MagicPoint=m.get('magic points', 0)); me = w.new(X); w.write(me.at + 0x10, m.get('most', 0).to_bytes(4, 'little'))
        out = w.call(find(X + '::Genelate'), me, w.list(party), m['experience'], m['gil'], w.list(things), info, 0); read = lambda k: w.i32(out + P.place(P.names.index[D + 'BattleResultData'], k)[0])
        return {'experience': read('GetExp'), 'gil': read('GetGil'), 'among': read('DistributionExpCount'), 'grown': grown}
    return run


BRING, SHARE = 'what a fight brings: the fallen', 'what a fight brings: who gets how much'
RESULT = {n: 'Serial.FF5.Management.BattleResultProvider' if n == 5 else 'Last.Systems.BattleResultProvider' for n in range(1, 7)}
RULES = {n: [(BRING, [B + 'BattleItemDropPlug::' + x for x in ('Lot', 'SetLotData', 'GetDropGils', 'LotGilIndividualDropItem')] + [B + 'BattleAddExpPlug::' + x for x in ('GetExp', 'GetGil', 'GetAp', 'GetMagicValue')],
              (B + 'BattleItemDropPlug::*', B + 'BattleItemDropPlug/*', B + 'BattleAddExpPlug::*', B + 'BattleAddExpPlug/*', 'CommonUtility::*', 'Last.Data.DropItemData::*'), fallen_brings, fallen_case(n), fallen_run(n), lambda K, c, d, _n=n: fallen_brings(dict(K, **c[1]), _n, c[0], d)),
             (SHARE, RESULT[n] + '::Genelate', (RESULT[n] + '::Genelate', RESULT[n] + '/*', B + 'BattleUtility::IsGetExp', B + 'BattleUtility/*', 'Serial.FF6.Management.PassiveContentProvider::GetExp', 'Serial.FF6.Management.PassiveContentProvider::GetGil', 'Serial.FF6.Management.PassiveContentProvider/*', D + 'BattleResultData::.ctor', D + 'DropItemData::*'), shared, shared_case(n), shared_run(n), lambda K, c, d, _n=n: shared(K, _n, c[0], d))] for n in range(1, 7)}
