#!/usr/bin/env python3
"""FINAL FANTASY to FINAL FANTASY V (Pixel Remaster): what an ability with a word of its own does besides its answer, written out; pr_rules.py tests it.

    python3 -B tools/pr_rules.py GAME_FOLDER                  # the rules beside the program (docs/games/pr-rules.md)

Each game keeps these in a class UniqueUpdateParameterProvider; FF6's has a file of its own (pr_rules_ff6_words.py)."""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start

OWNER = 'Serial.FF%d.Calc.UniqueUpdateParameterProvider'                  # as the makers write it
WEAK, ABSORBS = 1, 4                                                      # what a target makes of an element; 0: nothing special, 2 half, 3 nothing at all
DEAD, LAMP = 5, 23                                                        # Last.Defaine.ConditionType: out of the fight; content id of the Magic Lamp
LAMPS = [654, 653, 695, 650, 649, 648, 647, 646, 645, 644, 643, 642, 641] + [640] * 19 + [576]      # its summons, one after the other


def dispel_1(K, s):
    """FINAL FANTASY, Dispel. s: born and now (elements {id: answer}: as born, and as things stand), marks [{kind, elements, conditions}] (what lies on the target, with what each brings), withstands {condition: answer}, group (conditions of the row the spell names)."""
    out = [('ends', m['kind']) for m in s['marks'] if any(v != WEAK for v in m['elements'].values())]
    for e, v in s['now'].items():                                         # weaknesses it was born with stay, everything that protects goes
        if s['born'].get(e, 0) == WEAK: out.append(('element', e, WEAK))
        elif v > 0: out.append(('element', e, 0))
    return out + [('ends', m['kind']) for m in s['marks'] if any(v != WEAK for v in m['conditions'].values())] + [('conditions', 7)]


def dispel_2(K, s):
    """FINAL FANTASY II, Dispel. s: as above; monster, level (of the spell), rank (the same for a spell on all), all, reach {level: elements}, bears (kinds of its conditions)."""
    level = max(1, min(8, s['rank'] - 1)) if s['all'] else s['level']; out = []; marks = [dict(m, elements=dict(m['elements'])) for m in s['marks']]; bears = list(s['bears'])
    for e in s['reach'][level]:                                           # the better the level, the more elements it reaches
        if s['monster'] and s['born'].get(e, 0) == ABSORBS: continue
        if s['now'].get(e, 0) == WEAK: new = WEAK                         # as things stand, not as it was born
        elif s['now'].get(e, 0) > 0: new = 0
        else: continue
        for m in marks:
            if m['elements'].get(e, 0) != new: m['elements'][e] = new
            if m['elements'] and not any(v > 0 for v in m['elements'].values()) and m['kind'] in bears: bears.remove(m['kind'])         # nothing left of it: the condition goes
        out.append(('element', e, new))
    return out, bears


def swap(K, user, target):
    """FINAL FANTASY II, Swap: the two change HP and MP; what is above one's own highest is lost."""
    return [min(target['hp'], user['max hp']), min(target['mp'], user['max mp'])], [min(user['hp'], target['max hp']), min(user['mp'], target['max mp'])]


def monsters_4(K, name, s):
    """FINAL FANTASY IV, two words. ENEMY_ARISE (Regenerate, Full-Life): the fallen stands up with all HP. BLACK_HOLE (Black Hole, Time Distortion): takes a group of conditions away.

    s: max hp, hp, bears (conditions by number, one may be there twice), group, heaps (those that may lie on somebody more than once), marks (the conditions at work). Returns (conditions, HP, conditions at work that count from now on)."""
    bears = list(s['bears'])
    if name == 'ENEMY_ARISE':
        if DEAD in bears: bears.remove(DEAD)
        return bears, s['max hp'], None
    for k in s['group']:
        if k in s['heaps']: bears = [x for x in bears if x != k]
        elif k in bears: bears.remove(k)
    return bears, s['hp'], [k for k in s['marks'] if k not in s['group']]


def meets(K, s, draw):
    """FINAL FANTASY V: whom an act meets, settled just before (FixedTarget). s: id and word of the ability (None: a thing alone), thing, raises (it brings the fallen back), party and targets [{fallen, row, out of reach}], first (the first target is a member).
    Returns what happens: the targets drawn, or which of the program's common ways sorts them: common (who can be met), guarded (somebody may step in between), raised (the fallen, or the condition 75 that a boss bears instead)."""
    out = []; party, targets, k = s['party'], s['targets'], s['id']; fallen = [('party', n) for n, x in enumerate(party) if x['fallen']]; stands = lambda: ('raised', 75 if any(x['bears 75'] for x in targets) else DEAD)
    if s['word'] == 'ATOMOS': return [('meets', fallen)]                  # Atomos pulls in the fallen
    if s['word'] == 'THROWING' and s['thing']: out.append(('without ability',)); k = None      # what is thrown acts by itself
    if k is None: return out + [stands() if s['raises'] else ('common',)]
    if k in (831, 832):                                                   # Blizzara for one row, the front or the back; if nobody stands there, one member by chance
        row = [('party', n) for n, x in enumerate(party) if x['row'] == k - 830 and not x['fallen']]
        return out + ([('meets', row)] if row else [('meets', ('party', draw(0, len(party)))), ('common',)])
    if k in (189, 667):                                                   # Flames of Rebirth: a fallen member, unless the first target is one
        return out + ([] if targets[0]['fallen'] or not fallen else [('meets', fallen[0])])
    out.append(stands() if s['raises'] else ('guarded',) if s['word'] in ('MONSTER1', 'MONSTER2') else ('common',))
    if k in (159, 304): near = [n for n, x in enumerate(targets) if not x['out of reach']]; out.append(('meets', [near[draw(0, len(near))]]))      # Meteor and Cave-In: one of the targets, drawn for each hit
    return out


def lamp(K, item, used):
    """FINAL FANTASY V, the Magic Lamp: which summon comes, by how often it was rubbed (scenario variable 0, which the save keeps), and the new count."""
    return (LAMPS[used] if used < len(LAMPS) else LAMPS[-1], used + 1) if item == LAMP else None


# -- the test against the program

def elements(r, most=8): return {e: r.choice((0, 1, 2, 3, 4)) for e in r.sample(range(1, 9), r.randint(0, most))}


def dispel_case(seed):
    r = random.Random(seed); pick = lambda *v: r.choice(v); marks = [{'kind': k, 'elements': elements(r, pick(0, 1, 2)), 'conditions': {c: pick(1, 1, 2) for c in r.sample(range(1, 9), pick(0, 0, 1, 2))}} for k in r.sample(range(20, 30), r.randint(0, 3))]
    now = elements(r); return {'born': elements(r), 'now': {**{e: 0 for e in range(1, 9)}, **now} if r.random() < .5 else now, 'marks': marks, 'withstands': {c: pick(0, 1, 2) for c in r.sample(range(1, 9), 2)}, 'group': r.sample(range(1, 9), 2), 'monster': r.random() < .5, 'level': r.randint(1, 8), 'rank': r.randint(1, 16), 'all': r.random() < .5,
                               'reach': {k: r.sample(range(1, 9), min(k, 8)) for k in range(1, 9)}, 'bears': sorted({m['kind'] for m in marks if r.random() < .8} | {7})}, {}


def target_of(w, s, number, game):
    """The target of a Dispel: the unit, what stands behind it, its numbers, and what lies on it with what each brings."""
    B = 'Last.Battle.'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); p = w.new('Last.Data.' + ('EnemyCharacterParameter' if s['monster'] else 'PlayerCharacterParameter'), ConfirmedResistanceAttributeList=dict(s['now']), ConfirmedResistanceCondtionList=dict(s['withstands']))
    at(p, 0x98, dict(s['born'])); rows = [w.new('Last.Data.Master.Condition', 0x40, Id=k + number, ConditionType=k) for k in s['bears']]; bears = w.list(rows); at(p, 0x88, bears); marks = []
    for m in s['marks']: f = w.new(B + 'BattleConditionFunction', ConditionType=m['kind']); w.write(f.at + 0x5c, struct.pack('<i', m['kind'])); at(f, 0x40, dict(m['elements'])); at(f, 0x48, dict(m['conditions'])); marks.append(f)
    info = w.new(B + 'BattleUnitDataInfo'); at(info, 0x10, p); at(info, 0x28, w.list(marks)); at(info, 0x48, w.new(B + 'BattleTempParameter')); u = w.new(B + 'BattleEnemyData' if s['monster'] else 'BattlePlayerData'); at(u, 0x28, info); return u, bears, marks


def common(w, out):
    B = 'Last.Battle.'; note = lambda *v: out.append(v) or 0
    for n, answer in {B + 'BattleTempParameter::SetTempAttribute': lambda w, n: note('element', signed(w.arg(1)), signed(w.arg(2))), B + 'BattleTempParameter::SetResistanceCondition': lambda w, n: note('conditions', signed(w.arg(1))), B + 'BattleConditionController::InterruptRemoveCondition': lambda w, n: note('ends', signed(w.arg(2))),
                      B + 'BattleStatusControl::UpdateTempParamter': 0, 'System.String::Format': lambda w, n: w.text(''), 'System.String::Concat': lambda w, n: w.text('')}.items(): w.rule(n, answer)
    for g in (1, 2): w.rule(OWNER % g + '::Log', 0)


def dispel_1_run(w, case, chance):
    s, tops = case; start(w, case, chance); out = []; common(w, out); U = OWNER % 1; u, _bears, _marks = target_of(w, s, 100, 1); w.write(w.plug.at + 0x68, struct.pack('<Q', w.new('Last.Battle.BattleConditionController').at)); me = w.new(U)
    w.rule('Last.Systems.GroupMasterUtility::GetResistanceConditionDic', lambda w, n: w.list([(k & 0xFFFFFFFF) | 1 << 32 for k in s['group']]))
    for n in ('DespelAttribute', 'DespelConditon'): w.call(w.P.address(w.P.find(U + '::' + n)[0]), me, u, 0)
    return out


def dispel_2_run(w, case, chance):
    s, tops = case; start(w, case, chance); out = []; common(w, out); U = OWNER % 2; M = 'Last.Data.Master.'; u, bears, marks = target_of(w, s, 100, 2); me = w.new(U, ability=w.new(M + 'Ability', Id=469, DataA=s['level'], AttackCount=s['rank'])); w.write(me.at + 0x1c, struct.pack('<i', 2 if s['all'] else 1))
    w.write(w.plug.at + 0x50, struct.pack('<Q', w.new('Last.Battle.BattleStatusControl').at)); w.rule('Last.Systems.GroupMasterUtility::GetResistanceAttributeDic', lambda w, n: w.list(s['reach'][signed(w.arg(0)) - 800], 4)); w.rule('Last.Battle.BattleUtility::GetUnitType', int(s['monster']))
    def put(w, n): d = w.things[w.u64(w.arg(0) + 0x40)].facts['pairs']; d[signed(w.arg(1))] = signed(w.arg(2)); return 0
    w.rule('Last.Battle.BattleConditionFunction::SetResistanceAttributeDic', put); w.rule('System.Collections.Generic.Dictionary`2::get_Keys', lambda w, n: w.list(list(w.things[w.arg(0)].facts['pairs']), 4))
    w.call(w.P.address(w.P.find(U + '::UpdateParameter')[1]), me, 0, u, w.text('WM_DISPEL'), 0); return out, [r.facts['ConditionType'] for r in w.things[bears.at].facts['items']]


def swap_case(seed):
    r = random.Random(seed); who = lambda: {'max hp': (a := r.randint(1, 9999)), 'hp': r.randint(0, a), 'max mp': (b := r.randint(0, 999)), 'mp': r.randint(0, b)}; return who(), who(), {}


def swap_run(w, case, chance):
    user, target, tops = case; start(w, case, chance); common(w, []); U = OWNER % 2; ps = []
    for x in (user, target): p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedMaxHp=x['max hp'], ConfirmedMaxMp=x['max mp']); w.set(p, 'currentHP', x['hp']); w.set(p, 'currentMP', x['mp']); ps.append(p)
    for n, place in (('HP', 0x14), ('MP', 0x18)): w.rule('Last.Data.CharacterParameterBase::set_Current' + n, lambda w, n, place=place: w.write(w.arg(0) + place, struct.pack('<i', signed(w.arg(1)))) or 0)
    w.rule('System.Int32::ToString', lambda w, n: w.text('')); w.call(w.P.address(w.P.find(U + '::UpdateParameter')[0]), w.new(U), ps[0], ps[1], w.text('WM_CHANGE'), 1, 0); return tuple([w.i32(p.at + 0x14), w.i32(p.at + 0x18)] for p in ps)


def monsters_4_case(seed):
    r = random.Random(seed); pool = [DEAD, 6, 8, 12, 20, 21, 22]; top = r.randint(1, 9999)
    return ('ENEMY_ARISE', 'BLACK_HOLE', 'BLACK_HOLE')[seed % 3], {'max hp': top, 'hp': r.randint(0, top), 'bears': [r.choice(pool) for _ in range(r.randint(0, 5))], 'group': r.sample(pool, r.randint(0, 5)), 'heaps': r.sample(pool, 3), 'marks': [r.choice(pool) for _ in range(r.randint(0, 4))]}, {}


def monsters_4_run(w, case, chance):
    name, s, tops = case; start(w, case, chance); P = w.P; U = OWNER % 4; M = 'Last.Data.Master.'; B = 'Last.Battle.'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); rows = {k: w.new(M + 'Condition', 0x40, Id=k, ConditionType=k, IsOverlaped=k in s['heaps']) for k in (DEAD, 6, 8, 12, 20, 21, 22)}
    p = w.new('Last.Data.EnemyCharacterParameter', ConfirmedMaxHp=s['max hp']); w.set(p, 'currentHP', s['hp']); bears = w.list([rows[k] for k in s['bears']]); at(p, 0x88, bears); marks = []; left = [None]
    for k in s['marks']: f = w.new(B + 'BattleConditionFunction', ConditionType=k); at(f, CONDITION_4, rows[k]); marks.append(f)
    info = w.new(B + 'BattleUnitDataInfo'); at(info, 0x10, p); at(info, 0x28, w.list(marks)); at(info, 0x48, w.new(B + 'BattleTempParameter')); u = w.new(B + 'BattleEnemyData'); at(u, 0x28, info)
    def clear(w, n): th = w.things[w.arg(0)]; th.facts['items'] = [x for x in th.facts['items'] if not w.invoke(w.arg(1), int(x)) & 0xFF]; w.laid(th); return 0
    for n, answer in {'Last.Systems.GroupMasterUtility::GetConditions': lambda w, n: w.list(s['group'], 4), M + 'MasterManager::GetList': lambda w, n: w.wide(rows.items()), 'System.Collections.Generic.List`1::RemoveAll': clear, B + 'BattlePlugManager::GetUnits': lambda w, n: w.list([u]), 'Last.Data.CharacterParameterBase::set_CurrentHP': lambda w, n: w.write(w.arg(0) + 0x14, struct.pack('<i', signed(w.arg(1)))) or 0,
                      B + 'BattleTempParameter::UpdateConditionParameter': lambda w, n: left.__setitem__(0, [w.things[int(f)].facts['ConditionType'] for f in w.items(w.arg(2))]) or 0}.items(): w.rule(n, answer)
    me = w.new(U, ability=w.new(M + 'Ability', Id=153, DataA=87)); w.call(P.address([i for i in P.find(U + '::UpdateParameter') if P.parameters(i)[0][0] == 'attack'][0]), me, 0, p, w.text(name), 0, 0); return [x.facts['Id'] for x in w.things[bears.at].facts['items']], w.i32(p.at + 0x14), left[0]


CONDITION_4 = 0x30                                                        # where a condition at work keeps its row


def meets_case(seed):
    r = random.Random(seed); who = lambda: {'fallen': r.random() < .4, 'row': r.choice((1, 2)), 'out of reach': r.random() < .3, 'bears 75': r.random() < .2}
    k, word = r.choice(((831, 'ELEMENT_DAMAGE'), (832, 'ELEMENT_DAMAGE'), (189, 'CURE_DEAD_MP'), (667, 'ELEMENT_DAMAGE'), (159, 'COMMET'), (304, 'COMMET'), (381, 'MONSTER1'), (489, 'MONSTER2'), (17, 'THROWING'), (1140, 'ATOMOS'), (None, ''), (5, 'X')))
    s = {'id': k, 'word': word, 'thing': k is None or r.random() < .5, 'raises': r.random() < .3, 'party': [who() for _ in range(r.randint(1, 4))], 'targets': [who() for _ in range(r.randint(1, 5))]}; s['targets'][0]['out of reach'] = False; return s, {}


def meets_run(w, case, chance):
    s, tops = case; start(w, case, chance); P = w.P; U = OWNER % 5; M = 'Last.Data.Master.'; B = 'Last.Battle.'; T = B + 'Function.TargetFunction::'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); names = {}; out = []; note = lambda *v: out.append(v) or 0; rows = {}
    def unit(x, name, member):
        row = lambda k: rows.setdefault(k, w.new(M + 'Condition', 0x40, Id=k, ConditionType=k)); bears = w.list([row(DEAD)] * x['fallen'] + [row(75)] * x['bears 75'] + [row(9)]); p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedConditionList=bears, CurrentConditionList=bears); at(p, 0x88, bears); info = w.new(B + 'BattleUnitDataInfo'); at(info, 0x10, p)
        u = w.new('BattlePlayerData' if member else B + 'BattleEnemyData'); at(u, 0x28, info); names[u.at] = name; w.far[u.at] = w.far[p.at] = x['out of reach']; w.down[p.at] = x['fallen']
        if member: at(u, 0x70, w.new('Last.Data.User.Corps', Id=x['row']))
        return u
    w.far, w.down = {}, {}; party = [unit(x, ('party', n), True) for n, x in enumerate(s['party'])]; targets = [unit(x, n, False) for n, x in enumerate(s['targets'])]; block = lambda us: w.u64(w.list(us).at + 0x10)
    act = w.new(B + 'BattleActData'); at(act, 0x18, 0); w.write(act.at + 0x18, struct.pack('<Q', block(targets))); ability = w.new(M + 'Ability', Id=s['id'], ProcessProg=s['word']) if s['id'] else None; held = w.list([ability] if ability else []); at(act, 0x58, held); thing = w.new('Last.Data.User.OwnedItemData', Id=1); at(thing, 0x48, w.new(M + 'Item', Id=1)); at(act, 0x60, w.list([thing] if s['thing'] else []))
    def bare(w, n): th = w.things[held.at]; th.facts['items'] = []; w.laid(th); return note('without ability')
    def meet(w, n): a = w.arg(1); return note('meets', names[a] if a in names else [names[int(u)] for u in w.items(a)])
    prog = w.new('System.Object'); w.rule('Last.Battle.Calc.CalcMaster::GetItemProg', lambda w, n: w.room(0x40))
    for n, answer in {B + 'BattlePlugManager::GetPlayerUnits': lambda w, n: block(party), B + 'BattleActData::ChangeTargetUnits': meet, B + 'BattleActData::RemoveAbility': bare, 'Last.Battle.Calc.CalcMaster::IsUnableFightRecovery': s['raises'], T + 'CommonExtractTarget': lambda w, n: note('common'), T + 'ProtectExtractTarget': lambda w, n: note('guarded'),
                      T + 'RecoveryConditionExtractTarget': lambda w, n: note('raised', signed(w.arg(1))), M + 'MasterManager::GetData': lambda w, n: rows.setdefault(75, w.new(M + 'Condition', 0x40, Id=75, ConditionType=75)), B + 'BattleUtility::IsNotTargeting': lambda w, n: w.far[w.arg(0)], 'Last.Systems.ConditionUtility::IsAttackTargetByUnit': lambda w, n: not w.down[w.arg(0)]}.items(): w.rule(n, answer)
    w.call(P.address(P.find(U + '::FixedTarget')[0]), w.new(U), act, w.text(s['word']), 0); return out


def lamp_case(seed): r = random.Random(seed); return r.choice((LAMP, LAMP, LAMP, 22)), r.randint(0, 40), {}


def lamp_run(w, case, chance):
    item, used, tops = case; start(w, case, chance); P = w.P; U = OWNER % 5; M = 'Last.Data.Master.'; B = 'Last.Battle.'; D = 'Last.Interpreter.DataStorage'; got = []; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v)))
    me = w.new(U); w.write(me.at + 0x20, struct.pack('<Q', w.u64(w.list(list(struct.unpack('<33i', P.block(198, 132))), 4).at + 0x10)))      # the program's own list, from the block that its constructor copies
    act = w.new(B + 'BattleActData'); thing = w.new('Last.Data.User.OwnedItemData', ContentId=item, Id=item); at(act, 0x60, w.list([thing])); at(act, 0x10, w.new('BattlePlayerData')); at(w.plug, 0x70, w.new(B + 'BattleActExection'))
    w.rule(D + '::Get', lambda w, n: used); w.rule(D + '::Set', lambda w, n: got.append(signed(w.arg(3))) or 0); w.rule(D + '::get_instance', lambda w, n: w.new(D)); w.rule(D + '::get_Instance', lambda w, n: w.new(D)); ids = []
    w.rule(M + 'MasterManager::GetData', lambda w, n: ids.append(signed(w.arg(1))) or w.new(M + 'Ability', Id=signed(w.arg(1)))); w.rule('Last.Battle.ActUtility::GetDefaultTarget', 0); w.rule(U + '::GetNextTargetType', 1); w.rule(B + 'BattleActData::.ctor', lambda w, n: w.write(w.arg(0) + 0x60, struct.pack('<Q', w.list([]).at)) or 0); w.rule(B + 'BattleActData::ChangeTargetUnits', 0); w.rule(B + 'BattleActExection::SetBattleActData', 0)
    w.rule(B + 'BattleActExection::IsStagingByUnit', 0)
    w.call(P.address(P.find(U + '::HitCalc')[0]), me, act, 0, w.text(''), 0); return (ids[0], got[0]) if got else None


own = lambda g, *more: (OWNER % g + '::*', OWNER % g + '/<>c::*', *['%s/<>c__DisplayClass%s::*' % (OWNER % g, x) for x in more])
RULES = {
    1: [('what Dispel takes away', [OWNER % 1 + '::DespelAttribute', OWNER % 1 + '::DespelConditon'], own(1, '16_0'), dispel_1, dispel_case, dispel_1_run, lambda K, c, d: dispel_1(K, c[0]))],
    2: [('what Dispel takes away', OWNER % 2 + '::UpdateDespel', own(2, '14_0', '20_0'), dispel_2, dispel_case, dispel_2_run, lambda K, c, d: dispel_2(K, c[0])),
        ('what Swap does', OWNER % 2 + '::UpdateParameter', own(2), swap, swap_case, swap_run, lambda K, c, d: swap(K, *c[:2]))],
    4: [('what Regenerate and Black Hole do', OWNER % 4 + '::UpdateParameter', own(4, '8_0', '8_1', '8_2', '8_3'), monsters_4, monsters_4_case, monsters_4_run, lambda K, c, d: monsters_4(K, *c[:2]))],
    5: [('what comes out of the Magic Lamp', OWNER % 5 + '::HitCalc', (OWNER % 5 + '::HitCalc',), lamp, lamp_case, lamp_run, lambda K, c, d: lamp(K, *c[:2])),
        ('whom an act meets', OWNER % 5 + '::FixedTarget', own(5, '11_0', '11_1', '11_2'), meets, meets_case, meets_run, lambda K, c, d: meets(K, c[0], d))],
}
