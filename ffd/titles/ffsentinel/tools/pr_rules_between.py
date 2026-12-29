#!/usr/bin/env python3
"""What stands between an act and its rule in the six Pixel Remasters (CalcControllerProvider): which routine a kind of act asks, with which columns, and what comes back.

    python3 -B tools/pr_rules.py GAME_FOLDER --only "calculator"                # one rule beside the program (docs/games/pr-rules.md)

The routines that work out an answer have rules of their own; here they only note what they were asked with. Every number that the act can bring carries a name instead of a value
('ability.standard_value', 'item.accuracy_rate', 'info.target_sum' ...), so a rule says where each number comes from. An answer is (asks, answer, hand):

    asks      [[routine, {what it is given: name}]]
    answer    [value, kind, count, conditions]: kind 0 hit, 1 critical, 2 miss, 4 healing, 8 and 9 (FF5) nothing drained; 'its ...': handed on as the routine gave it
    hand      which hand struck (FF2, FF3), or None"""
import os, random, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start

D, M = 'Last.Data.', 'Last.Data.Master.'
HIT, MISS, HEALING, FALLING = 0, 2, 4, -1                                 # FALLING: hit type -1, a life spell on the undead
KO, STONE, JUMP, CLOSED = 5, 11, 420, 12                                                         # condition types
ABSORBS = 4                                                               # what a target makes of an element
ACTS = {'fight': 'GetFightStatus', 'spell': 'GetMagicStatus', 'healing': 'GetRecoveryStatus', 'condition': 'GetAddConditionStatus', 'fixed healing': 'GetFixedRecoveryStatus', 'fixed': 'GetFixedStatus', 'word': 'GetUniqueStatus',
        'spell of a base': 'GetFixedBaseValueMagicStatus', 'healing of a base': 'GetFixedBaseValueRecoveryStatus', 'healing by a number': 'GetFixedResultValueRecoveryStatus', 'throw': 'GetThrowStatus', 'steal': 'GetStealStatus', 'life': 'GetRecoveryCondition', 'healing by a share': 'GetFixedRecoveryStatus'}
WHOLE = ['its value', 'its kind', 'its count', 'its conditions']


def cut(v, by=1): return int(v / by)


# -- the rules. m: the act, what it brings and whom it meets (case)

def nothing(kind=MISS): return [], [0, kind, 0, None], None


def thing(m, column, of_item=None, none=0):
    """A column of the ability, or, when an item is used, what the item has in its place."""
    if m['ability']: return m['set'].get('ability.' + column, 'ability.' + column)
    return 'item.' + (of_item or column) if m['item'] == 'item' and of_item != '' else none


def named(m, name): return m['set'].get(name, name)                       # a number that the case fixes, or the name of where it comes from


def laid(m): return ['KO' if m['condition'] == KO else 'condition']


def weapon(m, side, name): return name if m['given'][side] else 0            # what the act has in each hand


def share(m):
    """A part of what heals: counted as a hit, not as healing."""
    return [], [cut(m['set']['ability.standard_value'] if m['ability'] else m['set']['item.standard_value'] if m['item'] == 'item' else 0, m['share']), HIT, 0, None], None


def down(m, who='target'): return KO in m[who + ' conditions']


def between_1(K, m):
    """FINAL FANTASY. Out of reach: fallen, turned to stone or gone (condition.attack_target)."""
    act = m['act']; both = {'user': 'user', 'target': 'target'}; away = any(k in m['away'] for k in m['target conditions'])
    if act == 'fixed': return nothing('given')
    if act == 'word': return [['UniqueExection', dict(both, ability='ability')]], WHOLE, None
    if act not in ('fight', 'spell', 'healing', 'condition', 'fixed healing') or away: return nothing()
    if act == 'fight': return [['PhysicalExecution', dict(both, ability='ability' if m['ability'] else 0, weapon=weapon(m, 0, 'info.user_weapon'))]], WHOLE, None
    if act == 'spell':
        if m['set'].get('ability.attribute_id') == 9 and 5 not in m['races']: return nothing()                         # Dia and its kind: the undead alone
        return [['MagicExecution', dict(both, ability='ability')]], ['its value', HIT, 0, None], None
    if act == 'healing': return [['RecoveryExection', dict(both, baseValue=thing(m, 'standard_value'), rank='info.rank' if m['ability'] else 0)]], ['its value', HEALING, 0, None], None
    if act == 'fixed healing': return [], [thing(m, 'standard_value'), HEALING, 0, None], None
    if m['condition'] in m['target conditions'] and not m['overlaps']: return nothing()                            # it lies there already
    if not m['ability'] or m['set'].get('ability.system_id') == 2: return [], [0, HIT, 0, laid(m)], None      # a thing, or a spell that supports: always
    return [['AddConditionExection', dict(both, ability='ability', conditionId=laid(m)[0])]], [0, 'its value', 0, laid(m)], None

def between_2(K, m):
    """FINAL FANTASY II. Out of reach: fallen. What an ability or a thing brings is laid down beforehand (SetStatus); a spell that lays a condition on a target that absorbs its element works as a spell that hurts."""
    act = m['act']; both = {'user': 'user', 'target': 'target'}; wide = bool(m['ability'] and m['item']) or m['set'].get('info.target_sum', 99) > 1
    base, rank, chance, element, kind, times = (thing(m, 'standard_value'), thing(m, 'ability_lv', ''), thing(m, 'accuracy_rate'), thing(m, 'attribute_id'), thing(m, 'type_id', ''), thing(m, 'attack_count', ''))
    if act == 'fixed': return nothing('given')
    if act in ('throw', 'steal'): return nothing()
    if act in ('condition', 'word') and m['resists elements'].get(m['set'].get('ability.attribute_id')) == ABSORBS: act = 'spell'
    spell = lambda base, fixed: ['MagicExecution', dict(both, ability='ability' if m['ability'] else 0, targetMonster='info.target_monster', baseValue=base, accuracyRate=chance, attribute=element, typeId=kind, attackCount=times, isAllTarget=wide, fixType=fixed, isTargetMP=not fixed and bool(m['set'].get('info.is_target_mp')))]
    healing = lambda base, rank, fixed: ['RecoveryExection', dict(both, baseValue=base, rank=rank, accuracyRate=chance, attribute=element, typeId=kind, attackCount=times, isAllTarget=wide, fixType=fixed)]
    lay = ['AddConditionExection', dict(both, accuracyRate='ability.accuracy_rate', attribute=element, typeId=kind, attackCount=times, isAllTarget=wide)]
    if act == 'life':                                                     # on the undead: they fall, if a condition would hit
        if not (m['monster'] and m['undead']): return nothing()
        if m['ability'] and m['its kind'] == MISS: return [lay], [0, MISS, 0, None], None
        return [lay] if m['ability'] else [], [0, HIT, 0, ['KO']], None
    if act == 'condition': return [lay], [0, 'its value', 0, None], None
    if act == 'word': return [['UniqueExection', dict(both, command='word of ability', accuracyRate=chance, attribute=element, value1='ability.data_a', value2='ability.data_b', attackSum=named(m, 'info.target_sum'), isAllTarget=wide, isAttackMinwu=False, typeId=kind, abilityAttackCount=times)]], WHOLE, None        # Minwu is asked for by a field that nothing fills
    if down(m, 'user' if act == 'fight' else 'target'): return nothing()
    if act == 'fight':
        main = bool(m['set'].get('info.is_dominant_arm')); arm = m['arm'] if main else 3 - m['arm']                              # 1 right, 2 left
        place = 'info.user_left_weapon' if arm == 2 else 'info.user_right_weapon'; chance, blows = 'user.accuracy_rate', 'user.damage_diemeter'; staff = m['user member'] and m['given'][arm - 1] and m['word'] == 'HEALING_STAFF'
        if not main and m['user member']:                                 # the other hand: its own weapon's chance and skill
            chance = min((m['set']['weapon.accuracy_rate'] if m['given'][arm - 1] else 0) + m['set']['user.power'], K['MAX_ACCURACY_RATE_PERCENTAGE']); blows = 'level of skill %d' % {1: 0, 5: 1, 6: 2, 8: 3, 10: 4, 12: 5}.get(m['set']['weapon.category_type'] if m['given'][arm - 1] else 0, 7)
        return [['PhysicalExecution', dict(both, ownedCharacterData='user member' if m['user member'] else 0, isDomination=main, userCorpsId='info.user_corps_id', targetCorpsId='info.target_corps_id', accuracyRate=chance, attackCount=blows, isHealingStaff=staff, weapon=weapon(m, arm - 1, place) if m['user member'] else 0)]], WHOLE, ['', 'right', 'left'][arm] if m['user member'] else None
    if act == 'spell':
        if m['set'].get('ability.id') == GARLIC and not (m['monster'] and m['undead']): return nothing()
        return [spell(base, 0)], WHOLE[:3] + [None], None
    if act == 'healing': return [healing(base, rank, 0)], ['its value', HEALING, 0, None], None
    if act == 'fixed healing': return [], [base, HEALING, 0, None], None
    if act == 'healing by a share': return share(m)
    if act == 'spell of a base': return [spell('given', 1)], ['its value', 'its kind', 0, None], None
    if act == 'healing of a base': return [healing(rank, 'given', 1)], ['its value', HEALING, 0, None], None       # the two are handed over the wrong way round
    return [], ['given', HEALING, 0, None], None                          # healing by a number


def life(m):
    """A life spell on the undead (the third game on): they fall, unless something keeps them from it."""
    if not (m['monster'] and m['undead'] and m['condition'] == KO and KO not in m['resists conditions']): return nothing()
    return [], [0, FALLING, 0, ['KO']], None


def between_3(K, m):
    """FINAL FANTASY III. A blow fails if the one who strikes has fallen, everything else if the target has. knows: a scholar's hand on a thing (GetIsItemKnowledge)."""
    act = m['act']; both = {'user': 'user', 'target': 'target'}; job, theirs, many = 'info.user_job_level', 'info.target_job_level', named(m, 'info.target_sum'); is_thing = m['item'] == 'item'; place = thing(m, 'battle_renge_id')
    if act == 'fixed': return nothing('given')
    if act == 'life': return life(m)
    if act == 'word': return [['UniqueExection', dict(both, ability='ability', jobLevel=job, dataA='info.data_a', userCorpsId='info.user_corps_id', baseValue='ability.standard_value')]], WHOLE, None
    if act == 'steal': return [['StealExecution', {'user': 'user', 'jobLevel': job}]], [0, 'its kind', 0, None], 'steal'
    if act in ('fight', 'throw') and down(m, 'user') or act == 'healing by a share': return nothing()
    if act == 'fight':
        return [['PhysicalExecution', dict(both, ability='ability' if m['ability'] else 0, userJobLevel=job, targetJobLevel=theirs, rightArmSkillLevel='info.user_right_arm_skill_level', leftArmSkillLevel='info.user_left_arm_skill_level', targetSum=many, rightWeapon=weapon(m, 0, 'info.user_right_weapon'), leftWeapon=weapon(m, 1, 'info.user_left_weapon'),
                 userCorpsId='info.user_corps_id', targetCorpsId='info.target_corps_id', userJobId='user member.job' if m['user member'] else 0)]], WHOLE, 'both'
    if act == 'throw': return [['ThrowExecution', dict(both, jobLevel=job, attackPoint='weapon.attack' if m['item'] == 'weapon' else 0)]], ['its value', 'its kind', 0, None], None
    if down(m): return nothing()
    if act == 'condition':
        if m['condition'] in m['target conditions'] and not m['overlaps']: return nothing()
        if not m['ability'] or m['set'].get('ability.system_id') == 2: return [], [0, HIT, 0, None], None
        return [['AddConditionExection', dict(both, abilityType='ability.type_id', baseValue='ability.accuracy_rate', jobLevel=job, conditionId=laid(m)[0], isItemKnowledge=m['knows'], abilityId='ability.id')]], [0, 'its value', 0, None], None
    if act in ('spell', 'spell of a base'):
        ask = dict(both, baseValue=thing(m, 'standard_value') if act == 'spell' else 'given', AttributeId=thing(m, 'attribute_group_id', 'attribute_id'), jobLevel=job, typeId='item.id' if is_thing and act == 'spell' else 'ability.type_id' if m['ability'] else 0, targetJobLevel=theirs, targetSum=many, isItemKnowledge=m['knows'],
                   accuracyRate=thing(m, 'accuracy_rate'), rengeId=place, isItem=is_thing, isSummonMagic=bool(m['ability']) and m['chant'] == 3)                      # chanting.for_ai_type_id 3: a summon
        return [['MagicExecution', ask]], ['its value', HEALING if m['absorbs'] else 'its kind', 0, None], None
    if act == 'healing by a number': return [], ['given', HEALING, 0, None], None
    if act == 'fixed healing': return [['FixedRecoveryExection', {'baseValue': thing(m, 'standard_value'), 'jobLevel': job, 'isItemKnowledge': m['knows']}]], ['its value', HEALING, 0, None], None
    return [['RecoveryExection', dict(both, baseValue=thing(m, 'standard_value') if act == 'healing' else 'given', jobLevel=job, targetSum=many, isItemKnowledge=m['knows'], rengeId='ability.battle_renge_id' if m['ability'] else 0)]], ['its value', HEALING, 0, None], None


def between_4(K, m):
    """FINAL FANTASY IV. The rows do not count if each weapon worn (arrows aside) says so (weapon.long_range...); a bow brings its arrows along and the other way round. A flag for Yang's bangles asks for content 1, which is Gil: never."""
    act = m['act']; both = {'user': 'user', 'target': 'target'}; heads = {'isUserLeader': m['leads'][0], 'isTargetLeader': m['leads'][1]}; many, place = named(m, 'info.target_sum'), 'info.range_id'
    if act == 'fixed': return nothing('given')
    if act == 'life': return life(m)
    if act == 'word': return [['UniqueExection', dict(both, command='' if m['item'] and m['held'] else 'word of ability', **{'value%d' % (k + 1): 0 if m['item'] and m['held'] else 'ability.data_' + 'abc'[k] for k in range(3)})]], WHOLE, None          # with a thing in hand: no word
    if act == 'condition':
        if m['condition'] in m['resists conditions'] or m['condition'] in m['target conditions'] and not m['overlaps']: return nothing()
        if m['lays'] == 2: return [], [0, HIT, 0, None], None             # condition.type_id 2: always
        return [['AddConditionExection', dict(both, accuracyRate=thing(m, 'accuracy_rate'), attribute=thing(m, 'attribute_id'), typeId=0, attackCount=0, isUserLeader=False, isTargetLeader=False, isItemAbility=False, isEquipAbility=False)]], [0, 'its value', 0, None], None
    if down(m, 'user' if act in ('fight', 'throw', 'steal') else 'target') or act == 'healing by a share' and STONE in m['target conditions']: return nothing()
    if act == 'throw': return [['ThrowExecution', dict(both, attackPoint='weapon.attack' if m['item'] == 'weapon' else 0)]], ['its value', HIT, 0, None], None
    if act == 'steal': return [['StealExecution', both]], ['its value', 'its kind', 0, None], 'steal'
    if act == 'healing by a number': return [], ['given', HEALING, 0, None], None
    if act == 'healing by a share': return share(m)
    if act == 'fixed healing': return [], [thing(m, 'standard_value'), HEALING, 0, None], None
    if act == 'fight':
        right, left = m['hands']; bow = lambda x: x == 'bow'; arrow = lambda x: x == 'arrow'; given = [weapon(m, 0, 'info.user_right_weapon'), weapon(m, 1, 'info.user_left_weapon')]; worn = [x for x in m['hands'] if x]
        if m['user member'] and given[1] == 0 and bow(right) and arrow(left): given[1] = 'weapon in the left hand'
        elif m['user member'] and given[0] == 0 and given[1] and arrow(right) and bow(left): given[0] = 'weapon in the right hand'
        far = m['user member'] and bool([x for x in worn if not arrow(x)]) and all(m['far'][x] for x in worn if not arrow(x))
        return [['PhysicalExecution', dict(both, data='user member' if m['user member'] else 0, weapons=given, armors=['armour in the right hand' if m['user member'] else 0, 'armour in the left hand' if m['user member'] else 0], userCorpsId=m['rows'][0], targetCorpsId=m['rows'][1], **heads, isJumpAbility=JUMP in m['user conditions'],
                 isUserEquipYannBangles=False, isTargetEquipYannBangles=False, abilityTypeId='ability.type_id' if m['ability'] else 0, isIgnoreCorps=far, baseHitRate='info.base_hit_rate')]], ['its value', 'its kind', 0, 'its conditions'], None
    ask = dict(both, accuracyRate=thing(m, 'accuracy_rate'), attribute=thing(m, 'attribute_id'), typeId=thing(m, 'type_id', ''), attackCount=thing(m, 'attack_count', ''), **heads, isItemAbility=m['item'] == 'item' and not (act == 'spell' and m['ability']), isEquipAbility=m['item'] == 'weapon' and act in ('spell', 'healing'), numCount=many, rangeId=place)
    if act == 'spell': return [['MagicExecution', dict(ask, baseValue=thing(m, 'standard_value'), fixType=0, baseHitRate='given')]], WHOLE[:3] + [None], None
    if act == 'spell of a base': return [['MagicExecution', dict(ask, baseValue='given', fixType=1, baseHitRate=0)]], ['its value', 'its kind', 0, None], None
    return [['RecoveryExection', dict(ask, baseValue=thing(m, 'standard_value') if act == 'healing' else 'given', rank=thing(m, 'ability_lv', ''), fixType=int(act != 'healing'))]], ['its value', HEALING, 0, None], None


OVER = ('SET_HP', 'HEAL_ALL', 'DEATH_CLOW', 'TAIL_SCREW', 'FUSION', 'HUG', 'MAGIC_HAMMER')                         # FF5: words whose number may pass the limit of damage
SILENT = ('WYVERN_GRASS', 'UN_REVERSE', 'ATOMOS')                         # FF5: words that ask no routine here
BONE_MAIL = 225                                                           # FF5, content
ZERO, MP_HIT, HP_DRAINED, MP_DRAINED = 3, 5, 8, 9


def between_5(K, m):
    """FINAL FANTASY V. Every act is a word: all other questions are answered with a miss. What the routine gives back passes through here once more, and some words do something with it. deeds: what happens besides."""
    act = m['act']
    if act == 'fixed': return nothing('given')
    if act == 'condition':
        there = m['condition'] in m['target conditions']; kept = m['condition'] in m['resists conditions']
        if down(m) or there and not m['overlaps'] and not (m['erases'] and m['erases'][0] == m['erases'][1]): return nothing()                  # erase_condition_group: a line of type 4
        if kept and there and not m['monster'] and m['condition'] in m['worn resists']: kept = False                   # it is there and worn things keep it away: not asked again
        if m['condition'] == KO and m['fusion']: kept = False             # who gives itself away in a Transfusion falls
        return nothing() if kept else ([], [0, HIT, 0, laid(m)], None)
    if act != 'word': return nothing()
    if m['word'] in SILENT: return [], [0, HIT, 0, None], {'sub': [0, HIT], 'miss kind': 0}
    myself = m['myself'] and m['user member'] and not m['monster']; main = bool(m['set'].get('info.is_dominant_arm')); hands = ['thing in the right hand', 'thing in the left hand'] if m['user member'] else [0, 0]; weapon = m['hands'][0 if main else 1] if m['user member'] else None
    asks = [['MainExecution', {'user': 'user', 'target': 'target', 'ability': 'ability', 'characterData': 'user member' if m['user member'] else 0, 'targetCharaData': 0 if m['monster'] else 'target member', 'mainWeapon': 'weapon in the %s hand' % ('right' if main else 'left') if weapon else 0, 'userSlot1': hands[0], 'userSlot2': hands[1],
             'targetSlot': 0 if m['monster'] else 'what the target wears', 'targetMine': myself, 'item': 'thing' if m['item'] else 0, 'WeakMonsterCate': 'what it is weak to', 'targetAll': m['set'].get('info.target_sum', 99) > 1, 'userCorpsId': 'info.user_corps_id', 'targetCorpsId': 'info.target_corps_id'}]]
    value, kind, sub, sub_kind = m['number'], m['its kind'], m['second number'], m['second kind']; word = m['word']; deeds = {}
    if word in ('DRAIN', 'SUCKER'):
        if myself: value = sub = 0
        if kind == HIT:
            sub, sub_kind = value, HP_DRAINED
            if not value: kind = ZERO
    if word == 'ASPIL':
        if myself: value = sub = 0
        if kind == MP_HIT: sub, sub_kind = value, MP_DRAINED
    if word == 'SILPH' and kind == HIT and not all(m['party']): deeds['hit points'] = [['member %d' % k, cut(value, 4)] for k, closed in enumerate(m['party']) if not closed]                          # condition.recovery_invalid
    if word == 'SPEED': deeds['speed'] = 0.5
    if word.startswith('BREATH') and ABSORBS in [m['resists elements'].get(k) for k in m['own elements']]: deeds['hit points'] = [['user', value]]
    if word == 'ELEMENT' and kind == HEALING:
        if m['bone mail'] and not m['monster']: value, kind = 0, MISS
        else: deeds['fallen no more'] = True
    return asks, [value, kind, 0, 'its conditions'], dict({'sub': [sub, sub_kind], 'miss kind': 1}, **deeds, **({'may pass the limit': True} if word in OVER else {}))


def between_6(K, m):
    """FINAL FANTASY VI. exchange: nothing hurts or heals a target of stone (kind 3), and two rings stop damage of a fixed number."""
    act = m['act']; both = {'user': 'user', 'target': 'target'}; tops = {'userCharacterData': 'user member' if m['user member'] else 0, 'targetCharacterData': 0 if m['monster'] else 'target member', 'calcInfo': 'info'}; heads = {'isUserLeader': m['leads'][0], 'isTargetLeader': m['leads'][1]}
    worn = lambda who, *ids: who and any(x in ids for x in m['charms']); deeds = {}; ability = m['ability']; tool = bool(m['item'] and m['machine']); group = 'ability.content_flag_group_id' if ability else 0; many = max(m['staged'], 1) if named(m, 'ability.renge_id' if ability else 'item.battle_renge_id') in WIDE else 1
    exchange = lambda value, kind: [value, kind] if kind == MISS or STONE not in m['target conditions'] else [0, HEALING if kind == HEALING else ZERO]; late = ability and m['by level'] and not m['level fits']; kind = m['its kind']
    if act == 'fixed': return nothing('given')
    if act == 'life': return life(m)
    if act == 'word': return [['UniqueExection', dict(both, command='word of ability' if m['word'] != 'STONE' else 'STONE', value1='ability.data_a', value2='ability.data_b', value3='ability.data_c')]], [*exchange('its value', kind), 'its count', 'its conditions'], None
    if act == 'condition':
        if m['condition'] in m['resists conditions'] and not (m['condition'] == KO and ability and m['flag four']): return nothing()
        if not m['addable'] or late: return nothing()
        if m['golem']: return [], [0, MISS, 0, None], {'the golem was asked': True}
        if m['lays'] == 2 or INVISIBLE in m['target conditions'] and m['for ai'] == 2: return [], [0, HIT, 0, None], None                          # magic always finds the invisible
        return [['AddConditionExection', dict(both, accuracyRate=thing(m, 'accuracy_rate'), attribute=thing(m, 'attribute_id'), contentFlagGroupId=group)]], [0, 'its value', 0, None], None
    if down(m, 'user' if act in ('fight', 'throw', 'steal') else 'target') or late: return nothing()
    if act == 'throw':
        if INVISIBLE in m['target conditions']: return nothing()
        return [['ThrowExecution', dict(both, weapon='weapon' if m['item'] == 'weapon' else 0)]], [*exchange('its value', HIT), 0, None], None
    if act == 'steal': return [['StealExecution', dict(both, isStealItem=worn(m['user member'], THIEF))]], ['its value', 'its kind', 0, None], {'hand': 'steal'}
    if act == 'healing by a number': return [], [min(exchange(m['number'], HEALING)[0], 9999), HEALING, 0, None], None
    if act == 'healing by a share': asks, answer, _ = share(m); return asks, [exchange(answer[0], HIT)[0], HIT, 0, None], None
    if act == 'fixed healing':
        runic = ability and m['runic']; return [], [*exchange('what the runic blade took' if runic else thing(m, 'standard_value'), HEALING), 0, None], None
    if act in ('fight', 'spell') and ability and m['floats']: return nothing()
    if act == 'fight':
        if ability and m['set'].get('ability.id') == METEOR_STRIKE and not m['liftable']: return nothing()                         # a list of the game says what is too heavy
        hand = m['hands'][m['arm'] - 1] if m['user member'] else None; far = bool(hand and m['far'][hand]) or tool or ability and m['set'].get('ability.type_id') == BLITZ; fang = bool(m['fang']); value, kind = exchange('its value', kind)
        if fang and kind == HIT: value = 0                               # the hound takes the blow
        elif fang: deeds['the hound is free again'] = True
        if m['golem']: deeds['the golem steps in'] = True
        return [['PhysicalExecution', dict(both, **tops, **heads, ability='ability' if ability else 0, item='thing' if m['item'] else 0, mikiriBracelet=worn(not m['monster'], BEADS), isEquipmentUltimaWeapon=hand == 'sword', isValiantKnife=hand == 'bow', userCorpsId=m['rows'][0], targetCorpsId=m['rows'][1], isJumpAbility=JUMP in m['user conditions'],
                 abilityTypeId=thing(m, 'type_id', '') if ability else 0, isIgnoreCorps=far, contentFlagGroupId=group, attackPointCorrection=1.0, ignoreDefence=bool(m['item'] and m['pierces']), targetCount=many, isNotCorrectionAllAttackDamage=tool, isRampage=m['rampage'], isDefendInvoked=fang, isDefencedGolem=m['golem'])]], [value, kind, 0, 'its conditions'], deeds or None
    elements = [thing(m, 'attribute_group_id', 'attribute_id')] if named(m, 'ability.attribute_group_id') or not ability else ['ability.attribute_id']
    ask = dict(both, **tops, **heads, accuracyRate=thing(m, 'accuracy_rate'), typeId=thing(m, 'type_id', ''), attackCount=thing(m, 'attack_count', ''), numCount=many, contentFlagGroupId=group)
    if act in ('healing', 'healing of a base'):
        return [['RecoveryExection', dict(ask, attribute=elements, baseValue=thing(m, 'standard_value') if act == 'healing' else 'given', rank=thing(m, 'ability_lv', ''), isItemAbility=m['item'] == 'item', isEquipAbility=m['item'] == 'weapon' and act == 'healing', fixType=int(act != 'healing'),
                 forceApplyDefenseCorrection=act == 'healing' and ability and m['set'].get('ability.id') == RABBIT)]], [exchange('its value', kind)[0], HEALING, 0, None], None
    if act == 'spell':
        base = thing(m, 'standard_value') if not ability else (m['number'] or m['set']['ability.standard_value']) * (8 if m['word'] == 'STONE' and m['set']['user.level'] == m['set']['target.level'] else 1)                    # a stone from one's own level
        return [['MagicExecution', dict(ask, attributeArray=elements, standardValue=base, isItemAbility=not ability, isEquipAbility=ability and m['item'] == 'weapon', fixType=0, baseHitRate='given', isScrollItem=not ability and m['set'].get('item.id') in SCROLLS, ignoreDefence=not ability and m['pierces'], isRecover=False,
                 forceApplyDefenseCorrection=False, isCorpsCorrection=m['by weapon'] and m['rows'][0] == 2, isNotCorrectionAllMagicDamage=ability and (m['set'].get('ability.id') in METEORS or m['set'].get('ability.type_id') == TOOLS) or tool, damageFactor='given')]], [*exchange('its value', kind), 'its count', None], None
    value, kind = exchange('its value', kind)                            # spell of a base
    if m['fixed damage'] is not None and kind != MISS and worn(not m['monster'], *RINGS) and not (ability and m['set'].get('ability.id') == SELF_DESTRUCT): value, kind = 0, HEALING if kind == HEALING else ZERO
    return [['MagicExecution', dict(ask, attributeArray=elements, standardValue='given', isItemAbility=m['item'] == 'item', isEquipAbility=False, fixType=1, baseHitRate=0, isScrollItem=False, ignoreDefence=False, isRecover=False, forceApplyDefenseCorrection=False, isCorpsCorrection=False,
             isNotCorrectionAllMagicDamage=False, damageFactor=0)]], [value, kind, 0, None], None


WIDE = (1, 2, 3, 4, 5, 6, 7, 8, 9, 12, 14, 16, 20, 21)                                            # renge_id: whoever is on the stage is counted
INVISIBLE, METEOR_STRIKE, SELF_DESTRUCT, RABBIT, BLITZ, TOOLS = 604, 134, 163, 210, 602, 623                         # FF6: a condition, three abilities, two kinds of ability
METEORS, SCROLLS, RINGS, THIEF, BEADS = (59, 360, 1312, 1330), (25, 26, 27, 28, 29), (122, 123), 102, 115       # FF6: abilities; things; Memento Ring and Safety Bit, Thief's Bracer, Prayer Beads


GARLIC = 740                                                              # FF2

# -- the test against the program

def snake(s): return re.sub(r'(?<=[a-z0-9])(?=[A-Z])', '_', s).lower().replace('_i_d', '_id')


EXECUTE = {1: 'Last.Battle.CalcExecuteFF1', 2: 'Serial.FF2.Calc.CalcExecuteFF2', 3: 'Last.Battle.CalcExecuteFF3', 4: 'Last.Battle.ClacExecuteFF4', 5: 'Last.Battle.Calc.ClacExecuteFF5', 6: 'Last.Battle.CalcExecuteFF6'}
CLASS = {n: 'Serial.FF2.Calc.CalcControllerProvider' if n == 2 else 'Last.Systems.CalcControllerProvider' for n in range(1, 7)}
ROUTINES = ('PhysicalExecution', 'MagicExecution', 'RecoveryExection', 'AddConditionExection', 'UniqueExection', 'StealExecution', 'ThrowExecution', 'FixedRecoveryExection', 'MainExecution')


def methods(P, start, kept={}):
    """The methods whose name starts so, looked up once."""
    if (id(P), start) not in kept: kept[id(P), start] = [k for k in P.where if k.startswith(start)]
    return kept[id(P), start]


def parts(kind):
    """The fields of a ValueTuple<...>: [(kind, place, length)], and the length of the whole."""
    inner = kind[kind.index('<') + 1:-1]; names = []; deep = 0; name = ''
    for ch in inner:
        deep += (ch == '<') - (ch == '>')
        if ch == ',' and not deep: names.append(name.strip()); name = ''
        else: name += ch
    out = []; at = 0
    for k in [*names, name.strip()]: n = 1 if k == 'bool' else 4 if k.startswith('System.ValueTuple') else 8 if '<' in k or k.endswith('[]') or k.startswith(D) or k == 'string' else 4; at = -(-at // n) * n; out.append((k, at, n)); at += n
    top = max(n for _k, _at, n in out); return out, -(-at // top) * top


def number(n, kind): return 5 if n > 4 and kind == KO else kind + 100       # the number of a condition's row: not its kind, so that the two are not taken for each other (FF5 and FF6 ask for row 5, KO, by its number)


class Scene:
    """One act laid out in the world, with a number of its own for everything that has no value in the case; name(number) says whose it is."""

    def __init__(s, w, n, m):
        s.w, s.n, s.m, s.number, s.names = w, n, m, 1000, {}; s.asks = []; s.answer = None; s.hand = None; s.rows = {}; P = w.P; s.cls = CLASS[n]
        w.rule(M + 'MasterManager::GetData', lambda w, _: s.group if w.P.instance(w.tags[w.arg(2)][1])[2][-1] == M + 'FunctionGroup' else s.condition(signed(w.arg(1)))); w.rule(M + 'Condition::IsOverlaped', int(m['overlaps'])); w.rule(M + 'MasterManager::GetList', s.table)
        w.rule(D + 'User.OwnedCharacterData::GetDominantArm', m['arm']); w.rule('Last.Systems.ExpUtility::GetExpLevel', lambda w, _: signed(w.arg(1))); w.rule('Last.Systems.CalcResult::.ctor', 0)
        for k in ('ICalcResult', 'CalcResult'): w.rule('Last.Systems.%s::SetStatus' % k, s.answered)
        for k in ('IArmCalcResult', 'CalcResult'): w.rule('Last.Systems.%s::SetArmHit' % k, s.struck)
        w.rule(s.cls + '::GetIsItemKnowledge', int(m['knows'])); w.rule(s.cls + '::GetCorpsId', lambda w, _: m['rows'][w.arg(1) == s.target.at]); w.rule(s.cls + '::IsLeader', lambda w, _: int(m['leads'][w.arg(1) == s.target.at])); w.rule(s.cls + '::GetTargetNum', lambda w, _: s.fresh('target number'))
        for k in ('IStealCalcInfo', 'CalcResult'): w.rule('Last.Systems.%s::SetStealContentId' % k, s.stolen)
        for k in methods(P, EXECUTE[n] + '::'):
            if k.split('::')[1] in ROUTINES and P.find(k): w.rule(k, s.stub(k.split('::')[1], P.find(k)[0]))
            elif k.endswith('::.ctor'): w.rule(k, 0)
        s.flag = next((f[2] for f in P.fields(P.names.index[EXECUTE[n]]) if 'IsAbsorption' in f[0] or 'isAbsorption' in f[0]), None)
        s.member = s.owned('user member') if m['user member'] else None; s.other = s.owned('target member')
        s.user = s.body('user', 'PlayerCharacterParameter' if m['user member'] else 'EnemyCharacterParameter'); s.target = s.body('target', 'EnemyCharacterParameter' if m['monster'] else 'PlayerCharacterParameter')
        spot = next(f[2] for f in P.fields(P.names.index[D + 'PlayerCharacterParameter']) if f[1].endswith('User.OwnedCharacterData'))
        if s.member: w.write(s.user.at + spot, struct.pack('<Q', s.member.at))
        if not m['monster']: w.write(s.target.at + spot, struct.pack('<Q', s.other.at))
        s.ability = s.made('Ability', 'ability', ProcessProg=m['word'] if n == 5 or n == 6 and m['word'] == 'STONE' else 'word of ability') if m['ability'] else None
        s.item = {'item': lambda: w.new(D + 'User.OwnedItemData', Item=s.made('Item', 'item'), Count=3 * m['held'], IsMachine=int(m['machine']), Id=signed(s.m['set'].get('thing', 0)) or 41), 'weapon': lambda: w.new(D + 'User.OwnedItemData', Weapon=s.made('Weapon', 'weapon'), Count=3 * m['held'], IsMachine=int(m['machine']), Id=43)}.get(m['item'], lambda: None)()
        if s.item: s.names[s.item.at] = 'thing'
        if s.item and n > 4: w.write(s.item.at + 0x30, struct.pack('<i', m['set'].get('item.battle_renge_id', 0)))
        s.me = w.new(s.cls, 0x400, correctionValue=1.0); own = {f[0]: f for f in P.fields(P.names.index[s.cls])}
        for f in P.fields(P.names.index['Last.Systems.CalcInfo']): s.info(own['calcInfo'][2] + f[2] - 0x10, f)
        for k, kind in (('contentData', s.cls + '/ContentData'), ('calcExecuteFF%d' % n, EXECUTE[n])):
            if k in own: w.write(s.me.at + own[k][2], struct.pack('<Q', w.new(kind).at))
        if n == 5: s.fifth()
        if n == 6: s.sixth()
        if P.find(s.cls + '::SetStatus'): w.call(P.address(P.find(s.cls + '::SetStatus')[0]), s.me, s.user, s.target, s.ability or 0, s.item or 0, 0)

    def fifth(s):
        """What the fifth game asks besides: the party, the menu's list of resistances, the deeds of a word."""
        w, m, B, X = s.w, s.m, 'Last.Battle.', 'Serial.FF5.Management.SerialBattleUtility'; s.deeds = {}; w.plug = w.new(B + 'BattlePlugManager', isBattle=m['in battle'], isSpeed=False, ATBSpeed=1.0)
        unit = lambda who: w.new(B + 'BattleUnitData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=who)); party = []
        for k, closed in enumerate(m['party']): there = w.list([s.condition(100 + CLOSED)] if closed else []); th = w.new(D + 'PlayerCharacterParameter', 0x400, CurrentConditionList=there); w.write(th.at + 0x88, struct.pack('<Q', there.at)); s.names[th.at] = 'member %d' % k; party.append(unit(th))
        w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, _: w.u64(w.list(party).at + 0x10)); w.rule(s.cls + '::GetWeakCategori', lambda w, _: s.weak); th = w.new('System.Object'); s.weak = th.at; s.names[th.at] = 'what it is weak to'
        w.rule(B + 'BattleUtility::ChangeTemporaryParameter', lambda w, _: s.deeds.setdefault('hit points' if w.arg(1) & 0xFF == 2 else 'other', []).append([s.say(w.arg(0), 'object'), signed(w.arg(2))]) or 0); w.rule(B + 'BattleUtility::RemoveAllConditions', lambda w, _: s.deeds.__setitem__('fallen no more', w.arg(0) == w.u64(s.target.at + 0x88) and w.arg(1) & 0xFF == KO) or 0)
        w.rule('Last.Management.BattleProviderManager::get_Instance', lambda w, _: w.new('Last.Management.BattleProviderManager')); w.rule('Last.Management.BattleProviderManager::GetSerialBattleUtility', lambda w, _: w.new(X)); w.rule(X + '::IsFusionAbility', int(m['fusion'])); w.rule('UnityEngine.Debug::Log', 0)
        w.rule('Last.Systems.ResistanceUtility::GetResistance', lambda w, _: w.pointer({number(5, k): 1 for k in m['worn resists']}) if w.arg(1) & 0xFF == 1 else 0); w.rule(D + 'PlayerCharacterParameter::MenuResistanceCondtionList', lambda w, _: w.pointer({number(5, k): 1 for k in m['resists conditions']})); I = 'Last.Systems.%s::Set'
        for k in ('ICalcResult', 'CalcResult'):
            for x in ('SpCalcType', 'IsSpecies', 'IsProgCritical', 'IsDefend', 'IsNotReverseUndeadDamage'): w.rule(I % k + x, 0)
            w.rule(I % k + 'SubStatus', lambda w, _: s.deeds.__setitem__('sub', [signed(w.arg(1)), signed(w.arg(4 if w.arg(2) == w.arg(0) else 2))]) or 0); w.rule(I % k + 'MissType', lambda w, _: s.deeds.__setitem__('miss kind', signed(w.arg(1))) or 0)
        type(w).own(w, s.cls + '::.ctor'); w.call(w.P.address(w.P.find(s.cls + '::.ctor')[0]), s.me, 0)

    def sixth(s):
        """What the sixth game asks besides: the act on the stage, whoever steps in, the questions that have a routine of their own."""
        w, m, B, X = s.w, s.m, 'Last.Battle.', s.cls; s.deeds = {}; act = w.new(B + 'BattleActData', 0x200, isRampageAct=m['rampage'], isDefencedGolem=m['golem'] and m['act'] == 'fight', IsAddAbilityByWeapon=m['by weapon']); s.act = act
        unit = lambda who, functions: w.new('BattlePlayerData', BattleUnitDataInfo=w.new(B + 'BattleUnitDataInfo', Parameter=who, BattleConditionFunction=w.list(functions)))
        fang = w.new(B + 'WildFangConditionFunction', 0x200, ConditionType=618); runic = w.new(B + 'MagicSealSwordConditionFunction', 0x200, ConditionType=612, recoveryValue=s.fresh('what the runic blade took'), isTargeted=bool(m['runic'])); s.unit = unit(s.target, [x for x, there in ((fang, m['fang'] is not None), (runic, m['runic'] is not None)) if there])
        golem = w.new(B + 'GolemFieldConditionFunction', 0x200); w.plug = w.new(B + 'BattlePlugManager', 0x200, isBattle=True, BattleActExection=w.new(B + 'BattleActExection', 0x100, inStagingBattleActData=act), BattleFieldConditionController=w.new(B + 'BattleFieldConditionController', battleFieldConditionFunction={1: golem}),
            BattleExtraDescController=w.new(B + 'BattleExtraDescController', desc=w.new(B + 'BattleExtraDesc', 0x100))); desc = w.things[w.u64(w.u64(w.plug.at + 0x90) + 0x10)]; row = w.new(B + 'BattleExtraDesc/MonsterMeteorList', monster_id=s.target_monster, meteor_flg=int(m['liftable'])); w.write(desc.at + 0x40, struct.pack('<Q', w.u64(w.list([row]).at + 0x10)))
        w.call(w.P.address(w.P.find(X + '::.cctor')[0])); s.group = w.new(M + 'FunctionGroup', **{'Function%dId' % (k + 1): 33 if m['fixed damage'] == k else 8 for k in range(3)})
        C = B + 'CalcControllerSpecialConditions::'; w.rule(C + 'IsForceMissAbilityForLeviteto', int(m['floats'])); w.rule(C + 'IsLevelConditionAbility', int(m['by level'])); w.rule(C + 'IsAppliedLevelCondition', int(m['level fits']))
        w.rule(B + 'BattleActExection::GetStagingTarget', lambda w, _: m['staged']); w.rule(X + '::GetUnitData', lambda w, _: s.unit); w.rule(B + 'BattlePlugManager::GetPlayerUnits', lambda w, _: w.list([s.unit])); w.rule(B + 'BattleActData::GetFightAttackArmType', lambda w, _: m['arm']); w.rule(B + 'CalcExecuteCorrection::IsIgnoreDefenceItem', int(m['pierces'])); w.rule(B + 'WildFangConditionFunction::CheckDefendInvoke', int(bool(m['fang'])))
        w.rule(B + 'BattleUtility::IsDefencedGolem', int(m['golem'])); w.rule(B + 'WildFangConditionFunction::ResetDefendInvoked', lambda w, _: s.deeds.__setitem__('the hound is free again', True) or 0); w.rule(B + 'GolemFieldConditionFunction::UpdateDefendChara', lambda w, _: s.deeds.__setitem__('the golem steps in', True) or 0)
        w.rule(B + 'MagicSealSwordConditionFunction::ResetTargeted', 0); w.rule(D + 'CharacterParameterBase::IsAddable', int(m['addable'])); w.rule(B + 'BattleUtility::CheckHaveCondition', lambda w, _: int(signed(w.arg(1)) in [x.facts['ConditionType'] for x in w.items(w.arg(0))])); w.rule('Last.Systems.AbilityUtility::GetForAiType', m['for ai']); w.rule('UnityEngine.Debug::Log', 0)
        w.rule('Last.Systems.GroupMasterUtility::GetContentFlagList', lambda w, _: w.list([4] if m['flag four'] else [], 4)); w.rule('Last.Systems.GroupMasterUtility::GetActiveAttributeList', lambda w, _: w.list([signed(w.arg(0))], 4))
        for k in ('ICalcResult', 'CalcResult'): w.rule('Last.Systems.%s::SetSpCalcType' % k, 0); w.rule('Last.Systems.%s::SetIsDefend' % k, 0); w.rule('Last.Systems.%s::SetValue' % k, lambda w, _: s.answer.__setitem__(0, signed(w.arg(1))) or 0)

    def fresh(s, name): s.number += 1; s.names[s.number] = name; return s.number

    def value(s, name): v = s.m['set'].get(name); return s.fresh(name) if v is None else v

    def made(s, kind, name, **facts):
        for k in methods(s.w.P, M + kind + '::get_'):
            if k.split('::get_')[1] not in facts and s.w.P.find(k):
                p = k.split('::get_')[1]; r = s.w.P.returns(s.w.P.find(k)[0]); facts[p] = s.value(name + '.' + snake(p)) if r == 'int' else s.m['word'] if r == 'string' else 0
        th = s.w.new(M + kind, **facts); s.names[th.at] = name; return th

    def condition(s, k):
        """The row of a condition, by its number."""
        kind = KO if k == number(s.n, KO) else k - 100
        if k not in s.rows: s.rows[k] = s.w.new(M + 'Condition', Id=k, ConditionType=kind, AttackTarget=int(kind in s.m['away']), SystemType=s.m['lays'], EraseConditionGroupId=8, RecoveryInvalid=int(kind == CLOSED)); s.names[s.rows[k].at] = 'KO' if kind == KO else 'condition' if kind == s.m['condition'] else 'condition %d' % kind
        return s.rows[k]

    def table(s, w, _name):
        kind = w.P.instance(w.tags[w.arg(1)][1])[2][-1].split('.')[-1]
        if kind == 'Condition': return w.wide([(number(s.n, k), s.condition(number(s.n, k))) for k in (1, KO, 7)])
        if kind == 'EraseConditionGroup' and s.m['erases']: a, b = s.m['erases']; return w.wide([(1, w.new(M + kind, Id=1, GroupId=7, ConditionId=1, TypeId=4, EraseCondition=1)), (2, w.new(M + kind, Id=2, GroupId=8, ConditionId=1, TypeId=2, EraseCondition=1)), (3, w.new(M + kind, Id=3, GroupId=8, ConditionId=a, TypeId=4, EraseCondition=b))])
        if kind == 'Chanting': return w.wide([(1, w.new(M + 'Chanting', Id=1, AbilityTypeId=signed(s.ability.facts['TypeId']) if s.ability else 0, ForAiTypeId=s.m['chant'], BattleEffectAssetId=77))])
        return w.wide([])

    def owned(s, name):
        w = s.w; far = s.m['far']; hands = dict(zip((1, 2), s.m['hands'])); worn = {}
        for k in range(1, 7):
            what = hands.get(k); side = {1: ' in the right hand', 2: ' in the left hand'}.get(k, ' at place %d' % k); facts = dict(IsBow=what == 'bow', IsArrow=what == 'arrow', Id=50 + k)
            armor = w.new(M + 'Armor', Id=s.m['charms'][k - 5] if s.n == 6 and k > 4 else k); s.names[armor.at] = 'armour' + side
            if what: facts['Weapon'] = w.new(M + 'Weapon', Id={'sword': 30, 'bow': 11}.get(what, 60) if s.n == 6 else 60 + k, TypeId=2 if what == 'arrow' else 1, BackFlag=int(far[what])); s.names[facts['Weapon'].at] = 'weapon' + side
            worn[k] = w.new(D + 'User.OwnedItemData', Armor=armor, **facts); s.names[worn[k].at] = 'thing' + side
            if s.n == 5: row = w.new(M + 'Content', Id=BONE_MAIL if k == 4 and s.m['bone mail'] else 60 + k); w.write(worn[k].at + 0x88, struct.pack('<Q', row.at))
        th = w.new(D + 'User.OwnedCharacterData', 0x200, Id=7 if s.m['myself'] else s.fresh(name + '.id'), JobId=s.fresh(name + '.job'), characterStatusId=s.value(name + '.status id'), SkillLevelTargets={k: s.fresh('level of skill %d' % k) for k in range(12)}); s.names[th.at] = name
        at = w.pointer(worn); s.names[at] = 'what the target wears' if name == 'target member' else 'what the user wears'; w.write(th.at + next(f[2] for f in w.P.fields(w.P.names.index[th.kind]) if 'Equipment' in f[0]), struct.pack('<Q', at)); return th

    def body(s, name, kind):
        w, m = s.w, s.m; facts = {}
        for k in methods(w.P, D + 'CharacterParameterBase::'):
            if '::Confirmed' in k: p = k.split('::')[1]; facts[p] = s.value(name + '.' + snake(p[9:]))
        there = w.list([s.condition(number(s.n, k)) for k in m[name + ' conditions']]); facts.update(CurrentConditionList=there, ConfirmedConditionList=lambda w, _: w.list([s.condition(number(s.n, k)) for k in m[name + ' conditions']]), **({'BaseActiveAttributeList': m['own elements'][:1], 'TemporaryActiveAttributeList': m['own elements'][1:]} if name == 'user' and s.n == 5 else {}), ConfirmedRaceList=lambda w, _: w.list(m['races'], 4),
            ConfirmedResistanceAttributeList=lambda w, _: w.pointer({s.ability.facts['AttributeId'] if s.ability and k is None else k or 0: v for k, v in m['resists elements'].items()}), ConfirmedResistanceCondtionList=lambda w, _: w.pointer({number(s.n, k): 1 for k in m['resists conditions']}), IsUndead=int(m['undead']))
        th = w.new(D + kind, 0x400, **facts); s.names[th.at] = name; w.write(th.at + 0x88, struct.pack('<Q', there.at))
        if kind.startswith('Enemy'): w.write(th.at + 0x168, bytes([m['undead']]))
        return th

    def info(s, at, field):
        w = s.w; name = 'info.' + snake(field[0]); kind = field[1]; at += s.me.at
        if kind == 'bool': w.write(at, bytes([bool(s.m['set'].get(name))]))
        elif kind == 'int' or 'CorpsId' in kind: w.write(at, struct.pack('<i', s.value(name)))
        elif field[0] == 'userCharaData': w.write(at, struct.pack('<Q', s.member.at if s.member else 0))
        elif field[0] == 'targetCharaData': w.write(at, struct.pack('<Q', s.other.at))
        elif field[0] == 'targetMonster': th = s.made('Monster', 'monster'); s.target_monster = th.facts['Id']; s.names[th.at] = name; w.write(at, struct.pack('<Q', th.at))
        elif not kind.endswith('Weapon') or s.m['given'][field[0] == 'userLeftWeapon']: th = s.made('Weapon', 'weapon', ProcessProg=s.m['word']) if kind.endswith('Weapon') else w.new(kind); s.names[th.at] = name; w.write(at, struct.pack('<Q', th.at))

    def say(s, v, kind='int'):
        if kind.endswith('[]') and v in s.names: return s.names[v]
        if kind.endswith('[]'): return [s.say(s.w.u64(v + 0x20 + 8 * k), 'object') for k in range(s.w.i32(v + 0x18))] if v else 0
        if kind.endswith('.CalcInfo'): return 'info'
        if kind.endswith('DamageFactor'): v &= 0xFFFFFFFF
        if kind == 'bool': return bool(v & 0xFF)
        if kind == 'string': return s.w.said(v) if v else 0
        v = v & 0xFFFFFFFF if kind == 'int' or kind.split('.')[-1].endswith(('Id', 'Type')) else v
        return s.names.get(v) or signed(v)

    def stub(s, routine, i):
        P = s.w.P; back = P.returns(i); tuple_ = 'ValueTuple' in back; lay, size = parts(back) if tuple_ else ([], 0); where = next((k for k, x in enumerate(lay) if 'HitType' in x[0]), 1); hidden = int(tuple_ and size not in (1, 2, 4, 8)); first = hidden + (not P.is_static(i))
        def answer(w, _name):
            given = {}
            for k, (name, kind) in enumerate(P.parameters(i)): given[name] = round(w.real(first + k) if first + k < 4 else struct.unpack('<f', struct.pack('<I', w.arg(first + k) & 0xFFFFFFFF))[0], 4) if kind == 'float' else laid(s.m)[0] if name == 'conditionId' and signed(w.arg(first + k)) == number(s.n, s.m['condition']) else s.say(w.arg(first + k), kind)
            if s.m['absorbs'] and s.flag is not None: w.write(w.arg(hidden) + s.flag, b'\1')
            s.asks.append([routine, given]); kind = s.m['its kind']; value = s.fresh('its value')
            if not tuple_: return kind if s.m['its kind counts'] and routine == 'AddConditionExection' else value
            out = bytearray(max(size, 8))
            for k, (what, at, n) in enumerate(lay):
                if what == 'string': v = w.text(s.m['word'])
                elif n == 8: th = w.list([s.condition(177)]); s.names[th.at] = 'its conditions'; v = th.at
                else: v = value if k == 0 else (kind if s.m['its kind counts'] else s.fresh('its kind')) if k == where else 1 if n == 1 else s.fresh('its count')
                if s.n == 5: v = {0: s.m['number'], 4: kind, 0x20: s.m['second kind'], 0x24: s.m['second number'], 0x28: 1}.get(at, v)
                out[at:at + n] = (v & (1 << 8 * n) - 1).to_bytes(n, 'little')
            if hidden: w.write(w.arg(0), bytes(out)); return w.arg(0)
            return int.from_bytes(out[:8], 'little')
        return answer

    def answered(s, w, _name):
        o = 3 if w.arg(2) == w.arg(0) else 1; there = w.arg(o + 3); s.answer = [s.say(w.arg(1)), s.say(w.arg(o + 1)), s.say(w.arg(o + 2)), (s.names.get(there) or [s.say(int(x), 'object') for x in w.items(there)] or None) if there else None]; s.over = bool(w.arg(o + 4) & 0xFF)
        if s.n == 5 and s.over: s.deeds['may pass the limit'] = True
        return 0

    def stolen(s, w, _name): s.hand = 'steal'; return 0

    def struck(s, w, _name): right, left = w.arg(1) & 0xFF, w.arg(2) & 0xFF; s.hand = 'both' if right and left else 'right' if right else 'left' if left else None; return 0


def between_run(n):
    def run(w, case, chance):
        m = case[0]; start(w, case, chance); s = Scene(w, n, m); P = w.P; name = CLASS[n] + '::' + ACTS[m['act']]; i = next(i for i in P.find(name) if [k for k, _kind in P.parameters(i)] not in ([['conditionIds']] + [['denominator'], []][m['act'] == 'healing by a share':][:1] if len(P.find(name)) > 1 else [])); given = []
        for k, _kind in P.parameters(i): given.append(number(n, m['condition']) if k == 'conditionId' else m['share'] if k == 'denominator' else m['number'] if n == 6 and (k == 'standardValue' or m['act'] == 'healing by a number') else s.fresh('given'))
        w.call(P.address(i), s.me, *given, 0)
        if n == 5:
            if signed(w.i32(w.plug.at + 0x14)) != struct.unpack('<i', struct.pack('<f', 1.0))[0]: s.deeds['speed'] = struct.unpack('<f', w.read(w.plug.at + 0x14, 4))[0]
            s.hand = s.deeds or None
        if n == 6: s.hand = dict(s.deeds, **({'hand': s.hand} if s.hand else {}), **({'the golem was asked': True} if m['act'] == 'condition' and w.read(s.act.at + 0x74, 1)[0] else {})) or None
        return s.asks, s.answer, s.hand
    return run


def between_case(n):
    def case(seed):
        r = random.Random(seed * 7 + n); yes = lambda p=.5: r.random() < p; act = list(ACTS)[seed % len(ACTS)]; item = r.choice((None, 'item', 'weapon')); hand = lambda: r.choice((None, 'bow', 'arrow', 'sword', 'sword'))
        m = {'act': act, 'ability': item != 'item' or n == 2 and act == 'condition' or act == 'word' or yes(.4), 'item': item, 'monster': yes(.7), 'undead': yes(), 'races': r.choice(([], [5], [3], [5, 3])), 'user member': yes(.7), 'away': [KO, 11],
             'target conditions': r.sample((1, KO, 7, 11), r.choice((0, 0, 1, 2))), 'user conditions': r.sample((1, KO, JUMP), r.choice((0, 0, 1))), 'condition': r.choice((1, 7, KO, KO)), 'overlaps': yes(), 'resists conditions': r.sample((1, KO, 7), r.choice((0, 0, 1))),
             'resists elements': {} if yes(.6) else {None: r.choice((1, 4))}, 'arm': r.choice((1, 2)), 'knows': yes(), 'leads': [yes(), yes()], 'lays': r.choice((1, 2)), 'chant': r.choice((1, 3)), 'absorbs': yes(.3), 'hands': [hand(), hand()], 'far': {'bow': yes(.8), 'sword': yes(), 'arrow': yes()},
             'given': [yes(.7), yes(.7)], 'word': r.choice(('HEALING_STAFF', 'word')), 'its kind': r.choice((0, 1, 2)), 'its kind counts': False, 'share': r.choice((2, 4, 10)), 'held': yes(), 'myself': yes(.3), 'bone mail': yes(.3), 'in battle': yes(.7), 'erases': r.choice((None, (1, 1), (1, 2))), 'worn resists': r.sample((1, KO, 7), r.choice((0, 1, 2))), 'fusion': yes(.3), 'own elements': [], 'machine': yes(.2), 'staged': r.randint(0, 4), 'rows': [r.choice((1, 2)) for _ in range(2)], 'charms': [r.choice((7, 7, 115, 102, 122, 123)) for _ in range(2)], 'fixed damage': r.choice((None, None, 0, 1, 2)), 'rampage': yes(.2), 'by weapon': yes(.3), 'fang': r.choice((None, None, False, True)), 'runic': r.choice((None, False, True)), 'liftable': yes(), 'floats': yes(.1), 'by level': yes(.2), 'level fits': yes(), 'pierces': yes(.2), 'golem': yes(.2), 'addable': yes(.8), 'for ai': r.choice((1, 2)), 'flag four': yes(.3), 'set': {}}
        s = m['set']; s['info.is_dominant_arm'] = yes(); s['info.is_target_mp'] = yes(.3); 
        if yes(.3): s['info.target_sum'] = 1
        if n == 6:
            m.update({'its kind counts': act not in ('condition', 'steal'), 'its kind': r.choice((0, 0, 1, 2, 4)), 'number': r.choice((0, *[r.randint(20000, 29000)] * 4)) if act == 'spell' else r.randint(20000, 29000), 'word': r.choice(('word', 'word', 'STONE')), 'target conditions': r.sample((1, KO, 7, STONE, 604), r.choice((0, 0, 1, 2)))}); lv = r.randint(1, 99); s.update({'ability.standard_value': s.get('ability.standard_value', 21007), 'user.level': lv, 'target.level': r.choice((lv, 3))})
            for k, few in (('ability.id', (134, 134, 163, 210, 59, 1330)), ('ability.type_id', (602, 623)), ('ability.attribute_group_id', (0,)), ('item.id', (25, 29)), ('ability.renge_id', (1, 2, 3, 12, 13)), ('item.battle_renge_id', (5, 13, 14))):
                if yes(.35): s[k] = r.choice(few)
        if n == 5:
            if seed % 3: act = m['act'] = 'word' if seed % 3 == 1 else 'condition'
            m.update({'ability': True, 'word': r.choice(('DRAIN', 'SUCKER', 'ASPIL', 'SILPH', 'SPEED', 'BREATH1', 'BREATH2', 'BREATH3', 'ELEMENT', 'word', *OVER[:3], *SILENT)), 'its kind': r.choice((0, 0, 0, 1, 2, 4, 4, 5, 5)), 'number': r.choice((0, r.randint(20000, 29999))), 'second number': r.randint(0, 999), 'second kind': r.choice((-1, 0, 6)),
                      'party': [yes(.3) for _ in range(r.randint(1, 4))], 'own elements': r.sample((1, 2, 3), r.randint(0, 2)), 'resists elements': {k: r.choice((1, 4)) for k in r.sample((1, 2, 3), r.randint(0, 3))}})
        if act == 'healing by a share': s.update({'ability.standard_value': r.randint(20000, 40000), 'item.standard_value': r.randint(20000, 40000)})
        if n < 3 and act == 'spell' or n == 3 and act == 'throw': m['ability'] = True
        if n == 1 and yes(): s['ability.attribute_id'] = 9
        if n in (1, 3) and yes(.4): s['ability.system_id'] = 2
        if n == 2:
            if item == 'weapon': m['ability'] = True
            m['its kind counts'] = act == 'life'; s.update({'weapon.accuracy_rate': r.randint(0, 120), 'user.power': r.randint(1, 99), 'weapon.category_type': r.choice((1, 5, 6, 8, 10, 12, 43))})
            if yes(.4): s['ability.id'] = GARLIC
        return m, {}
    return case


TITLE = 'what an act asks and what comes back: the calculator'
RULES = {n: [(TITLE, [CLASS[n] + '::' + x for x in (*ACTS.values(), *more)], (*[CLASS[n] + '::' + x for x in (*ACTS.values(), 'SetStatus', *more)], CLASS[n] + '/*', '<PrivateImplementationDetails>::ComputeStringHash', 'Last.Battle.BattleUtility::IsMissTarget', 'Last.Battle.BattleUtility/*'), rule, between_case(n), between_run(n), lambda K, c, d, rule=rule: rule(K, c[0]))]
         for n, rule, more in ((1, between_1, ()), (2, between_2, ('GetParamFightStatus', 'GetUseEquipSlotType')), (3, between_3, ()), (4, between_4, ()), (5, between_5, ('.ctor',)), (6, between_6, ('ExchangeValueForCondition', 'ExchangeValueForEquipment', 'GetAbilityAttributeArray', 'IsDefencedGolemForAddCondition', '.cctor')))}
