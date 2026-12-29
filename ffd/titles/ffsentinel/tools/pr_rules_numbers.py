#!/usr/bin/env python3
"""The numbers that go into the rules of battle of the six Pixel Remasters: attack, blows, accuracy, evasion and the like from what a member is and wears, written out; pr_rules.py tests them.

    python3 -B tools/pr_rules.py GAME_FOLDER                  # the rules beside the program (docs/games/pr-rules.md)

Each game works them out in a class of its own (Serial.FFn.Management.ParameterProvider); FF2's bears the fourth game's name in the makers' source.
A member here is a plain dictionary: strength, agility, vitality, magic, weight, level, job ..., the sums that the pieces worn bring ('worn attack' ...), and the pieces themselves."""
import os, random, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from pr_rules_ff5 import signed, start

PROVIDER = {n: 'Serial.FF%d.Management.ParameterProvider' % (4 if n == 2 else n) for n in range(1, 7)}
RIGHT, LEFT, BODY, HEAD, HANDS = 1, 2, 3, 4, 5                            # places for equipment
MONK, MASTER, WARRIORS = 3, 9, (3, 6, 9, 12)                              # FF1's jobs: Monk, Master; Monk, Black Mage and what they become
MONK_3, BLACK_BELT, HAMMER, STAFF = 4, 10, 9, 10                          # FF3's jobs and kinds of weapon
NINJA, MONK_4, BOW, ARROW, CLAWS = 5, 11, 12, 13, 18                      # FF4's jobs and kinds of weapon
CHICKEN_KNIFE, BRAVE_BLADE, BONE_MAIL, RELIEF = 14, 37, 225, 5                         # FF5: two weapons, and the content id of the mail that makes undead
IMP_WEAPON, IMP_ARMOR, LICH, IMP = 38, (16, 46, 71), 124, 601             # FF6: Impartisan; Tortoise Shield, Saucer, Reed Cloak; Lich Ring; the condition
NOTHING = 2                                                               # what an empty place keeps as its kind of list


def cut(v, by=1): return int(v / by)


# -- the rules

def member_1(K, name, m):
    """FINAL FANTASY. m: job, level, strength, agility, vitality, weight, worn attack, accuracy (born, added), evasion (born, added), magic evasion (born, added), added agility, magic defense, weapons {place: has one}, wears {place: has something}."""
    armed = m['weapons'].get(RIGHT) or m['weapons'].get(LEFT); fists = m['job'] in (MONK, MASTER)
    if name == 'attack':
        if armed: return cut(m['strength'], 2) + m['worn attack'] + (m['job'] in WARRIORS)
        if m['job'] == MONK: return int(m['strength'] * .5 + m['vitality'] * .75)
        if m['job'] == MASTER: return int(m['strength'] * .5 + m['vitality'])
        return cut(m['strength'], 2) + m['worn attack']
    if name == 'defense':                                                 # a Monk or Master is hard where he wears nothing
        if not fists: return 0
        bare = lambda place: not m['wears'].get(place)
        return sum(int(m['vitality'] * f) for place, f in ((HEAD, .125), (BODY, .375 if m['job'] == MONK else .5), (HANDS, .125)) if bare(place))
    if name == 'blows':
        n = cut(m['accuracy'], 32) + 1
        return min(n * 2, 16) if fists and not m['weapons'].get(RIGHT) else min(n, 8)
    if name == 'evasion': return m['evasion'][0] + m['evasion'][1] + m['agility'] + m['added agility'] - m['weight']
    if name == 'critical': return m['level'] if fists and not m['weapons'].get(RIGHT) else 0
    if name == 'accuracy rate': return m['born accuracy'] + m['added accuracy'] + m['agility']
    if name == 'magic evasion': return sum(m['magic evasion'])
    return m['magic defense']


CATEGORY = {1: 0, 5: 1, 6: 2, 8: 3, 10: 4, 12: 5}                         # FF2: a weapon's category to the skill it trains: sword, knife, spear, axe, staff, bow
SHIELDS, FISTS = 6, 7                                                     # the skills with a shield and with bare hands


def arm_2(m, shield_first=False, by_nature=False):
    """FF2: the hand that counts (GetDominantArm). hands: {RIGHT, LEFT: None (empty) or {shield, ...}}; m['arm']: 1 right-handed, 2 left-handed, 3 both."""
    r, l = m['hands'][RIGHT], m['hands'][LEFT]; guard = lambda h: bool(h and h['shield']); nature = {1: RIGHT, 2: LEFT}.get(m['arm'], RIGHT)
    if guard(l) and not r: return LEFT if shield_first else RIGHT
    if guard(r) and not l: return RIGHT if shield_first else LEFT
    if guard(r) and not guard(l) and not by_nature: return LEFT
    if guard(l) and not guard(r) and not by_nature: return RIGHT
    if not r: return nature if not l else LEFT
    return nature if l else RIGHT


def skill_2(hand): return FISTS if not hand else SHIELDS if hand['shield'] else CATEGORY.get(hand['category'], FISTS)


def member_2(K, name, m):
    """FINAL FANTASY II. m: hands {place: None or {shield, category, attack, accuracy, evasion}}, arm, strength, agility, vitality, magic, weight, worn attack, worn evasion, skills {skill: level}, dodges and guards (skill points; born; added), bare accuracy (of the row that stands for an empty hand)."""
    r, l = m['hands'][RIGHT], m['hands'][LEFT]; guard = lambda h: bool(h and h['shield']); level = lambda h: m['skills'][skill_2(h)]; fists = m['skills'][FISTS] * 8 + cut(m['strength'], 2)
    if name == 'attack':
        if guard(r) and (guard(l) or not l) or guard(l) and not r: return cut(fists, 2)            # with shields alone half of what bare hands do
        if not r and not l: return fists
        if r and l:                                                       # two things: the hands share the strength, 1/4 and 1/8 of it
            a = arm_2(m, by_nature=True); b = LEFT if a == RIGHT else RIGHT; hit = lambda h: 0 if m['hands'][h]['shield'] else m['hands'][h]['attack']
            return cut(m['strength'], 8) + hit(b) + cut(m['strength'], 4) + hit(a)
        good = m['arm'] == 3 or m['arm'] == (1 if r else 2)
        return cut(m['strength'], 2 if good else 4) + m['worn attack']    # half the strength in the good hand, a quarter in the other
    if name == 'blows':
        if guard(r) and guard(l) or {skill_2(r), skill_2(l)} >= {SHIELDS, FISTS}: return m['skills'][FISTS]
        return level(m['hands'][arm_2(m)])
    if name == 'accuracy': return m['strength'], (m['bare accuracy'] if guard(r) and guard(l) else (lambda h: m['bare accuracy'] if not h else 0 if h['shield'] else h['accuracy'])(m['hands'][arm_2(m)]))
    if name == 'evasion':
        base = m['agility'] - m['weight']
        if not r and not l: return base
        if r and l: return base + sum((level(h) + 1) * h['evasion'] for h in (r, l)) - m['worn evasion']
        return base + level(m['hands'][arm_2(m, shield_first=True)]) * m['worn evasion']
    if name == 'magic defense': return cut(m['vitality'] + m['magic'], 2)
    points, born, added = m['dodges' if name == 'dodges' else 'guards']; return cut(points, 100) + born + added


def ladder(points): return min(99, 1 + points // 7)                       # stands for the table that turns points of practice into a level (group 1): the test only needs one


def member_3(K, name, m):
    """FINAL FANTASY III. m: job, job level, level, strength, agility, vitality, intelligence, spirit, worn attack, worn accuracy, worn weight, bare (nothing in either hand), category (of the weapon in the right hand), practice {arm: points}, guards (born, added)."""
    J, S, A = m['job level'], m['strength'], m['agility']; plain = m['worn attack'] + cut(J - 1, 4) + cut(S, 4)
    if name == 'attack':
        if m['bare'] and m['job'] == MONK_3: return plain + int((m['level'] - 1) * 1.5 + 2)
        if m['bare'] and m['job'] == BLACK_BELT: return int((J + S) * 1.5)
        return plain
    if name == 'defense': return cut(m['vitality'], 2)
    if name == 'accuracy': return min(95, m['worn accuracy'] + 80 + cut(A, 10) - cut(cut(m['worn weight'], 6), 2))
    if name == 'evasion': return cut(A, 4)
    if name == 'magic evasion': return cut(m['intelligence'] + m['spirit'], 2)
    if name == 'guards': return sum(m['guards'])
    if m['category'] in (HAMMER, STAFF):                                  # both arms' practice, and then once more through the table
        skill = ladder(cut(m['practice'][10] - 2 + ladder(m['practice'][11]), 14))
        return 1 + skill + (cut(J, 14) + cut(A, 9) if m['category'] == HAMMER else cut(J, 22) + cut(A, 6))
    return 1 + cut(ladder(m['practice'][m['arm']]) - 1, 7) + cut(J, 14) + cut(A, 7) - cut(m['worn weight'], 6)


def member_4(K, name, m):
    """FINAL FANTASY IV. m: job, level, strength, agility, vitality, intelligence, spirit, worn attack, worn accuracy, critical (born, added), hands {place: None (empty) or {weapon: category or None (a shield), attack, accuracy}}, wears {BODY, HEAD, HANDS: has something}.

    'accuracy' gives (accuracy, what then stands as the accuracy of the pieces worn)."""
    L, S, A = m['level'], m['strength'], m['agility']; held = [h for h in (m['hands'][RIGHT], m['hands'][LEFT]) if h]; arms = [h for h in held if h['weapon'] is not None]; kinds = [h['weapon'] for h in arms]; bow, arrow = BOW in kinds, ARROW in kinds
    if name == 'attack':
        if m['job'] == NINJA and len(arms) == 2: return cut(L, 2) + cut(S, 2) + m['worn attack']
        if m['job'] == MONK_4: return L * 2 + cut(S, 4) + 2
        if bow != arrow: return cut(S, 4) + cut(L, 4) + 1                 # a bow without arrows or arrows without a bow
        if bow: return cut(next(h['attack'] for h in reversed(arms) if h['weapon'] == BOW), 2) + next(h['attack'] for h in reversed(arms) if h['weapon'] == ARROW) + cut(S, 4)
        return cut(S, 4) + cut(L, 4) + m['worn attack']
    if name == 'accuracy':
        if len(arms) == 2 and (m['job'] == NINJA or m['job'] == MONK_4 and kinds == [CLAWS, CLAWS]): return cut(L, 4), cut(sum(h['accuracy'] for h in arms), 2)
        if bow and arrow: return cut(L, 4), next(h['accuracy'] for h in arms if h['weapon'] == BOW)
        if bow != arrow: return cut(L, 4), cut(L, 4) + 50
        return cut(L, 4) + (0 if arms else 50), m['worn accuracy']
    if name == 'blows': return 1 + cut(S, 8) + cut(A, 16)
    if name == 'dodges': return cut(A, 8) + (cut(L, 16) if len(held) > len(arms) else 0)             # with a shield the level counts too
    if name == 'guards': return cut(A, 32) + cut(m['intelligence'] + m['spirit'], 32)
    if name == 'evasion': return sum(10 for place in (BODY, HEAD, HANDS) if not m['wears'][place])   # ten for each part of the body that wears nothing
    if name == 'magic evasion': return cut(m['intelligence'] + m['spirit'], 8)
    if name == 'defense': return cut(m['vitality'], 2)
    return sum(m['critical'])


def member_5(K, name, m):
    """FINAL FANTASY V, where attack is what the weapons bring and nothing else (the formulas do the rest). m: hands {place: None (nothing at all), or {empty, id, attack}}, fled, brave (times fled that the Brave Blade counts), relief, top (MAX_ATTACK), standard (the Brave Blade's own attack), contents (what is worn)."""
    def bite(h):
        if h is None: return 0
        if h['id'] == CHICKEN_KNIFE: return min(h['attack'] + cut(m['fled'], 2), int(m['top'] * .5))
        if h['id'] == BRAVE_BLADE: return min(max(h['attack'] + m['relief'] // RELIEF - m['brave'], 0), m['standard'])
        return h['attack']
    if name == 'undead': return BONE_MAIL in m['contents']
    r, l = m['hands'][RIGHT], m['hands'][LEFT]; real = lambda h: h is not None and not h['empty']
    if real(r) and real(l): return bite(r) + bite(l)
    if real(l) or r is None and l is not None: return bite(l)
    return bite(r)


def member_6(K, name, m):
    """FINAL FANTASY VI. m: born {attack, defense, evasion, magic defense, magic evasion}, level, agility, imp, hands {place: {empty, id, attack, accuracy, critical} or None (a shield there)}, armor [six of {id, defense}: right, left, head, body, relics], relics (numbers among the armor)."""
    def fits(value, ok):                                                  # an imp is at home in an imp's things alone, and nobody else is
        return value if value <= 0 or ok == m['imp'] else 1
    weapon = lambda h: 0 if h is None else fits(h['attack'], h['id'] == IMP_WEAPON)
    r, l = m['hands'][RIGHT], m['hands'][LEFT]
    if name == 'attack': return m['born']['attack'] + ((1 if m['imp'] else 10) if r and l and r['empty'] and l['empty'] else 0)
    if name == 'weapons': return weapon(r) + weapon(l)
    if name == 'weapon': return weapon(m['hands'][m['arm']])
    if name in ('accuracy', 'critical'): h = m['hands'][m['arm']]; return h[name] if h else 0
    if name == 'armor': return sum(fits(a['defense'], a['id'] in IMP_ARMOR) for a in m['armor'])
    if name == 'dodges': return cut(m['agility'], 8) + (cut(m['level'], 16) if m['shield'] else 0)         # as in the fourth game; nothing in FF6 asks for it
    if name == 'undead': return LICH in m['relics']
    return m['born'][name]


BY_POINTS = {'strength': 'MAX_STRNGTH', 'vitality': 'MAX_VITALITY', 'agility': 'MAX_AGILITY', 'magic': 'MAX_MAGIC', 'intelligence': 'MAX_INTELIGENCE', 'spirit': 'MAX_SPRIT', 'luck': 'MAX_LUCK', 'hit points': 'MAX_HP', 'magic points': 'MAX_MP'}
BY_POWER = {'attack': 'MAX_ATTACK', 'defense': 'MAX_DEFENSE', 'magic defense': 'MAX_ABILITY_DEFENSE'}
BY_RATE = {'accuracy': 'MAX_ACCURACY_RATE', 'evasion': 'MAX_EVASION_RATE', 'magic evasion': 'MAX_ABILITY_EVASION_RATE', 'critical': 'MAX_CRITICAL_RATE', 'hindered': 'MAX_ABILITY_DISTURBED_RATE'}
BY_COUNT = {'accuracy count': 'MAX_ACCURACY_TIMES', 'dodges': 'MAX_EVASION_TIMES', 'guards': 'MAX_ABILITY_DEFENSE_TIMES'}
NO_NUMBER = -1 << 31                                                      # what the program makes of nought in nought


def sums(n):
    """The frame around the numbers above, the same code in all six games but for a few lines: what is born, grown, brought by the job, worn and lent for the battle is added up, and stopped at the game's limits.
    m: born, grown (kept in the save), job, now (lent in battle), worn, brought (the answer of member_n), arms (what its weapons or armor bring besides), skill (the answer of passive_n), both (one weapon in two hands: how many times), raw (a rate as it is, or turned into so many in a hundred)."""
    def rule(K, name, m):
        def top(key): return K[key] if key in K else 0                    # a limit that the game does not name counts as nought
        def within(v, key): return min(max(v, 0), top(key))
        def hundredth(v, key):
            if m['raw'] and name != 'critical': return v
            whole = top(key); part = real4(real4(v / whole) * 100) if whole else 100 if v else None
            return min(NO_NUMBER if part is None else int(min(part, 100)), top(key + '_PERCENTAGE'))
        now, worn = m['now'], m['worn']
        if name in ('hit points', 'magic points'): key = BY_POINTS[name]; return min(within(m['born'] + m['grown'], key) + now + worn + m['skill'], top(key))
        if name in BY_POINTS:
            key = BY_POINTS[name]; v = within(m['born'] + m['grown'] + (m['job'] if name in ('strength', 'vitality', 'agility', 'magic') else 0), key) + now + worn
            if n == 6 and name == 'strength' and m['skill']: v = int(v * 1.5)
            return within(v, 'MAX_ABILITY_ATTACK' if name == 'magic' and n != 5 else key)
        if name in BY_POWER:
            key = BY_POWER[name]
            if name == 'attack' and n == 6: return max((min(within(m['brought'], key) + now, top(key)) + m['arms']) * m['both'], 0)            # FF6 stops before the weapon is added, and never after
            return within((within(m['brought'], key) + now + (worn if name == 'magic defense' else m['arms'])) * (m['both'] if name == 'attack' else 1), key)
        if name == 'open attack': return max((within(m['brought'], 'MAX_ATTACK') + now + m['arms']) * m['both'], 0)                      # FF5 alone: with no limit at the end
        if name in BY_RATE:
            key = BY_RATE[name]; v = min(m['brought'], top(key)) if name == 'evasion' else within(m['born'] + m['grown'] if name == 'hindered' else m['brought'], key)
            if name in ('critical', 'hindered', 'magic evasion'): v = hundredth(v, key)       # turned into so many in a hundred here, and once more below
            return hundredth(within(v + now + worn + (m['skill'] if n in (3, 5, 6) and name == 'magic evasion' else 0), key), key)
        if name in BY_COUNT:
            v = m['born'] + m['grown'] + now if name == 'accuracy count' else m['brought'] + now + (worn if name == 'dodges' else m['grown']); most = top(BY_COUNT[name])
            return min(v, most) if most else v
        if name == 'armor count': return m['brought'] + m['grown'] + now
        if name == 'blows': return m['brought'] + now + worn
        if name == 'level': return min(m['grown'] + now, top('MAX_LV'))
        if name == 'steps': return min(m['grown'] + now, top('MAX_LV_PROG'))                                                               # FF5: the level that the formulas count with
        return m['born'] + m['grown'] + now + worn                        # weight
    return rule


MORE_LIFE, MORE_MAGIC = {328: 1.1, 329: 1.2, 330: 1.3}, {331: 1.1, 332: 1.3}                # FF5: HP +10%, +20%, +30%; MP +10%, +30%
HYPER_WRIST = 113                                                         # FF6


def passive_5(K, name, m):
    """FF5: how many hit points or magic points the abilities set add: each multiplies what the one before it left."""
    v = m['natural']
    for a in m['abilities']: v = int(real4(v * real4((MORE_LIFE if name == 'hit points' else MORE_MAGIC).get(a, 1))))
    return v - m['natural']


def real4(x): return struct.unpack('<f', struct.pack('<f', x))[0]


# -- the test against the program

SAVED = 'Last.Data.User.PlayerCharacterParameterSaveData'
PLACES = {'strength': ('Power', 0x28, 0x34, 0xc4, 0x28, 0x28), 'vitality': ('Vitality', 0x2c, 0x38, 0xc8, 0x2c, 0x2c), 'agility': ('Agility', 0x30, 0x3c, 0xcc, 0x30, 0x30), 'magic': ('Magic', 0x50, 0x5c, 0xec, 0x50, 0x50), 'intelligence': ('Intelligence', 0x38, 0x44, 0xd4, 0x38, 0), 'spirit': ('Spirit', 0x3c, 0x48, 0xd8, 0x3c, 0), 'luck': ('Luck', 0x54, 0x60, 0xf0, 0x54, 0),
          'hit points': ('MaxHp', 0x1c, 0x2c, 0xbc, 0x14, 0), 'magic points': ('MaxMp', 0x20, 0x30, 0xc0, 0x18, 0), 'weight': ('Weight', 0x34, 0x40, 0xd0, 0x34, 0), 'level': ('Level', 0, 0x28, 0xb8, 0, 0), 'steps': ('ProgLevel', 0, 0x28, 0xb8, 0, 0),
          'attack': ('Attack', 0, 0, 0xdc, 0, 0), 'open attack': ('AttackNoUpperLimit', 0, 0, 0xdc, 0, 0), 'defense': ('Defense', 0, 0, 0xe0, 0, 0), 'magic defense': ('AbilityDefense', 0, 0, 0xe4, 0x48, 0), 'accuracy': ('AccuracyRate', 0, 0, 0xf4, 0x58, 0), 'evasion': ('EvasionRate', 0, 0, 0xf8, 0x5c, 0), 'magic evasion': ('AbilityEvasionRate', 0, 0, 0xe8, 0x4c, 0),
          'critical': ('CriticalRate', 0, 0, 0x100, 0x64, 0), 'hindered': ('AbilityDisturbedRate', 0x60, 0x6c, 0xfc, 0x60, 0), 'accuracy count': ('AccuracyCount', 0x7c, 0x7c, 0x118, 0, 0), 'dodges': ('EvasionCount', 0, 0, 0x120, 0x70, 0), 'guards': ('MagicDefenseCount', 0, 0x88, 0x110, 0, 0), 'armor count': ('DefenseCount', 0, 0x84, 0x10c, 0, 0), 'blows': ('DamageDiemeter', 0, 0, 0x104, 0x68, 0)}
BRINGS = {'attack': 'GetOffensivePower', 'open attack': 'GetOffensivePower', 'defense': 'GetDefensePower', 'magic defense': 'GetMagicDefense', 'accuracy': 'GetAccuracyRate', 'evasion': 'GetEvasionRate', 'magic evasion': 'GetMagicEvasionRate', 'critical': 'GetCriticalRate', 'dodges': 'GetEvasionCount', 'guards': 'GetMagicDefenseCount', 'armor count': 'GetDefenseCount', 'blows': 'GetDamageDiemeter'}
ARMS = {'attack': 'GetWeaponOffensivePower', 'open attack': 'GetWeaponOffensivePower', 'defense': 'GetArmorDefence'}                          # besides, what the pieces themselves bring


def sums_case(n):
    def case(seed):
        r = random.Random(seed); names = [k for k in PLACES if n == 5 or k not in ('open attack', 'steps')]; name = names[seed % len(names)]; big = 9999 if name in ('hit points', 'magic points') else r.choice((12, 60, 99, 300))
        v = lambda low=0: r.choice((0, r.randint(low, big), r.randint(low, big // 3))); less = -(big // 3)
        return name, {'born': v(), 'grown': v(), 'job': v(less), 'now': v(less), 'worn': v(less if r.random() < .3 else 0), 'brought': v(less), 'arms': v(), 'skill': r.choice((0, 0, 1)) if name == 'strength' else r.choice((0, 0, v())), 'both': r.choice((1, 1, 2)), 'raw': r.random() < .4}, {}
    return case


def replaceable(w, kind, answers):
    """An object whose replaceable methods, found at the places that a class of the game gives them, answer what we say; every other one answers 0."""
    from pr_oracle import STUBS
    table = w.room(0x1000); names = [None if x is None else w.P.method_name(x).split('::')[1] for x in w.P.table(w.P.names.index[kind])]
    for k, x in enumerate(names):
        ours = 'ours: ' + str(x)
        if ours not in w.asks: w.asks.append(ours)
        w.rule(ours, answers.get(x, 0)); w.write(table + 0x130 + 16 * k, struct.pack('<QQ', STUBS + 0xE000 + 16 * w.asks.index(ours), 0))
    at = w.room(0x40); w.write(at, struct.pack('<Q', table)); return at


def sums_run(n):
    def run(w, case, chance):
        name, m, tops = case; start(w, case, chance); what, born, grown, now, worn, job = PLACES[name]; put = lambda at, v: w.write(at, struct.pack('<i', v))
        saved, gear, trade = w.new(SAVED), w.new('Last.Data.ParameterBase'), w.new('Last.Data.ParameterBase'); own = w.new('Last.Data.User.OwnedCharacterData')
        who = w.new('Last.Data.PlayerCharacterParameter', saveData=saved, parent=own, Parameters=w.things[w.wide([(4, gear), (5, trade)])])
        for th, place, v in ((who, born, m['born']), (saved, grown, m['grown']), (who, now, m['now']), (gear, worn, m['worn']), (trade, job, m['job'])):
            if place: put(th.at + place, v)
        S = 'Serial.Template.Management.'; answers = {BRINGS[name]: m['brought']} if name in BRINGS else {}
        if name in ARMS: answers[ARMS[name]] = m['arms']
        hub = w.new('Serial.ProviderManager', PassiveAbilityProvider=w.new(S + 'PassiveAbilityProvider'), EquipmentAbilityProvider=w.new(S + 'EquipmentAbilityProvider')); w.write(hub.at + w.P.place(w.P.names.index[hub.kind], 'ParameterProvider')[0], struct.pack('<Q', replaceable(w, PROVIDER[n], answers)))
        for x, answer in {'Serial.ProviderManager::get_Instance': hub, S + 'PassiveAbilityProvider::GetValue': m['skill'], S + 'PassiveAbilityProvider::GetPowerValue': lambda w, _: int(signed(w.arg(2)) * 1.5) if m['skill'] else signed(w.arg(2)), S + 'EquipmentAbilityProvider::GetTwoHandedMagnification': m['both'], 'Last.Data.User.OwnedCharacterData::get_HasTwohand': 1,
                          'Last.Management.SystemConfig::Instance': lambda w, _: w.new('Last.Management.SystemConfig'), 'Last.Management.SystemConfig::GetSerialType': n}.items(): w.rule(x, answer)
        i = w.P.find('Last.Data.PlayerCharacterParameter::Confirmed' + what)[0]; more = (int(m['raw']),) if w.P.parameters(i) else (); return signed(w.call(w.P.address(i), who, *more, 0))
    return run


def passive_5_case(seed):
    r = random.Random(seed); return ('hit points', 'magic points')[seed % 2], {'natural': r.randint(0, 9999), 'abilities': [r.choice((0, 5, 328, 329, 330, 331, 332)) for _ in range(r.randint(0, 5))]}, {}


def passive_5_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); d = w.new('Last.Data.User.OwnedCharacterData'); at8 = lambda at, v: w.write(at, struct.pack('<Q', w.pointer(v))); at8(d.at + 0x80, w.new('Last.Data.PlayerCharacterParameter')); at8(d.at + 0x70, w.list(list(m['abilities']), 4))
    for x in ('NaturalMaxHp', 'NaturalMaxMp'): w.rule('Last.Data.PlayerCharacterParameter::' + x, m['natural'])
    return signed(w.call(w.P.address(w.P.find(PASSIVE_5 + 'GetValue')[0]), w.new(PASSIVE_5[:-2]), d, 2 if name == 'hit points' else 3, 0))


PASSIVE_5 = 'Serial.FF5.Management.PassiveAbilityData::'

ASKS_1 = {'attack': 'GetOffensivePower', 'defense': 'GetDefensePower', 'blows': 'GetDamageDiemeter', 'evasion': 'GetEvasionRate', 'critical': 'GetCriticalRate', 'accuracy rate': 'GetAccuracyRate', 'magic evasion': 'GetMagicEvasionRate', 'magic defense': 'GetMagicDefense'}


def member_1_case(seed):
    r = random.Random(seed); some = lambda: r.random() < .5; names = list(ASKS_1)
    m = {'job': r.choice((1, 2, 3, 3, 4, 5, 6, 7, 8, 9, 9, 10, 12)), 'level': r.randint(1, 99), 'strength': r.randint(0, 99), 'agility': r.randint(0, 99), 'vitality': r.randint(0, 99), 'weight': r.randint(0, 120), 'worn attack': r.randint(0, 120), 'accuracy': r.randint(0, 255), 'born accuracy': r.randint(0, 255), 'added accuracy': r.randint(0, 9),
         'evasion': (r.randint(0, 60), r.randint(0, 9)), 'magic evasion': (r.randint(0, 200), r.randint(0, 9)), 'added agility': r.randint(0, 9), 'magic defense': r.randint(0, 200), 'weapons': {RIGHT: some(), LEFT: r.random() < .2}, 'wears': {k: some() for k in (BODY, HEAD, HANDS)}}
    return names[seed % len(names)], m, {}


def data(w, m, worn, param):
    """A member as the program keeps it: the pieces worn by place, the numbers behind it."""
    at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); d = w.new('Last.Data.User.OwnedCharacterData', JobId=m.get('job', 0)); at(d, 0x30, w.wide(worn)); at(d, 0x78, param); return d


def piece(w, weapon=None, armor=None, bare=False, **facts):
    th = w.new('Last.Data.User.OwnedItemData', **facts); w.write(th.at + 0x18, struct.pack('<i', NOTHING if bare or not (weapon or armor) else 1))
    for place, v, kind in ((0x50, weapon, 'Weapon'), (0x58, armor, 'Armor')): w.write(th.at + place, struct.pack('<Q', w.new('Last.Data.Master.' + kind, **v).at if v is not None else 0))
    return th


def ask(w, owner, name, d, *more):
    """One question to the program's provider of numbers."""
    at = w.P.address(w.P.find(owner + '::' + name)[0])
    if w.P.extent(at) is None: w.let(at)                                  # so short that it stands in no table of functions
    return signed(w.call(at, w.new(owner), d, *more, 0))


GIVES = {'weapon': dict(MaxHpUp=2, MaxMpUp=3, Strength=4, Vitality=5, Agility=6, Weight=7, Intelligence=8, Spirit=9, Magic=14, AccuracyRate=16, EvasionRate=17, AbilityDisturbedRate=18, CriticalRate=19),
         'armor': dict(MaxHpUp=2, MaxMpUp=3, Strength=4, Vitality=5, Agility=6, Weight=7, Intelligence=8, Spirit=9, Defense=11, AbilityDefense=12, AbilityEvasionRate=13, Magic=14, EvasionRate=17, AbilityDisturbedRate=18)}
"""What a piece gives to whoever wears it: column of the table -> Last.Defaine.ParameterType. `OwnedCharacterData::UpdateEquipParameter` adds this up over every piece worn, a shield like any other; the weapon's attack goes by `Weapon::ConfirmAttack`."""


def gives(w):
    """GIVES as the program has it: `ParameterUtility::GetValue(Weapon or Armor, kind of number)` is asked for each kind with a piece whose columns all differ (w: a world of pr_rules.world)."""
    out = {}
    for i in w.P.find('Last.Systems.ParameterUtility::GetValue'):
        kind = w.P.parameters(i)[0][1].split('.')[-1]
        if kind not in ('Weapon', 'Armor'): continue
        start(w, ({}, {}), None); at = w.P.address(i); w.let(at, at + 0x130); w.rule('Last.Data.Master.Weapon::ConfirmAttack', 0); got = {}
        columns = {k: n for n, k in enumerate(('Attack', 'AccuracyRate', 'EvasionRate', 'Strength', 'Vitality', 'Agility', 'Intelligence', 'Spirit', 'Magic', 'Weight', 'CriticalRate', 'AbilityDisturbedRate', 'Defense', 'AbilityDefense', 'AbilityEvasionRate', 'MaxHpUp', 'MaxMpUp'), 101)}
        for t in range(1, 32):
            v = signed(w.call(at, w.new('Last.Data.Master.' + kind, **columns), t, 0))
            if v: got[next(k for k, n in columns.items() if n == v)] = t
        out[kind.lower()] = got
    return out


def member_1_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); U = PROVIDER[1]
    p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedPower=m['strength'], ConfirmedVitality=m['vitality'], ConfirmedAgility=m['agility'], ConfirmedWeight=m['weight'], ConfirmedLevel=m['level'], ConfirmedAccuracyRate=m['accuracy'], ConfirmedAbilityEvasionRate=m['magic defense'], EquipAttack=m['worn attack'],
              AddtionalEvasionRate=m['evasion'][1], AddtionalAgility=m['added agility'], AddtionalAccuracyRate=m['added accuracy'], AddtionalAbilityEvasionRate=m['magic evasion'][1])
    for place, v in ((0x5c, m['evasion'][0]), (0x58, m['born accuracy']), (0x4c, m['magic evasion'][0])): w.write(p.at + place, struct.pack('<i', v))
    worn = [(k, piece(w, weapon={'Id': 1} if has else None)) for k, has in m['weapons'].items()] + [(k, piece(w, armor={'Id': 1} if has else None)) for k, has in m['wears'].items()]
    return ask(w, U, ASKS_1[name], data(w, m, worn, p))


ASKS_2 = {'attack': 'GetOffensivePower', 'blows': 'GetDamageDiemeter', 'accuracy': 'GetAccuracyRate', 'evasion': 'GetEvasionRate', 'magic defense': 'GetMagicDefense', 'dodges': 'GetEvasionCount', 'guards': 'GetMagicDefenseCount'}


def member_2_case(seed):
    r = random.Random(seed); names = list(ASKS_2); n = lambda a, b: r.randint(a, b)
    def hand(): return r.choice((None, dict(shield=True, category=0, attack=0, accuracy=0, evasion=n(0, 9)), *[dict(shield=False, category=r.choice((1, 5, 6, 8, 10, 12, 3)), attack=n(0, 200), accuracy=n(0, 99), evasion=n(0, 9))] * 3))
    return names[seed % len(names)], {'hands': {RIGHT: hand(), LEFT: hand()}, 'arm': r.choice((1, 1, 2, 3)), 'strength': n(0, 99), 'agility': n(0, 99), 'vitality': n(0, 99), 'magic': n(0, 99), 'weight': n(0, 99), 'worn attack': n(0, 200), 'worn evasion': n(0, 30), 'bare accuracy': n(0, 50), 'skills': {k: n(1, 16) for k in range(10)}, 'dodges': (n(0, 1600), n(0, 9), n(0, 9)), 'guards': (n(0, 1600), n(0, 9), n(0, 9))}, {}


def member_2_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); U = PROVIDER[2]; asked = []
    p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedPower=m['strength'], ConfirmedVitality=m['vitality'], ConfirmedAgility=m['agility'], ConfirmedWeight=m['weight'], ConfirmedMagic=m['magic'], EquipAttack=m['worn attack'], EquiplEvasionRate=m['worn evasion'], AddtionalEvasionCount=m['dodges'][2], AddtionalAbilityDefense=m['guards'][2])
    for place, v in ((0x84, m['dodges'][1]), (0x48, m['guards'][1])): w.write(p.at + place, struct.pack('<i', v))
    empty = lambda: piece(w, bare=True, TypeId=2, ItemId=1, weapon=dict(Id=1, CategoryType=0, Attack=0, AccuracyRate=m['bare accuracy'], EvasionRate=0))       # an empty hand holds a weapon called Empty
    def hand(h): return empty() if not h else piece(w, TypeId=3, armor=dict(Id=1, EvasionRate=h['evasion'])) if h['shield'] else piece(w, TypeId=2, weapon=dict(Id=1, CategoryType=h['category'], Attack=h['attack'], AccuracyRate=h['accuracy'], EvasionRate=h['evasion']))
    d = data(w, m, [(k, hand(h)) for k, h in m['hands'].items()], p); d.facts['GetDominantArm'] = m['arm']; points = {**{k: v * 100 for k, v in m['skills'].items()}, 8: m['dodges'][0], 9: m['guards'][0]}
    w.write(d.at + 0x58, struct.pack('<Q', w.pointer(points))); w.rule('Last.Systems.ExpUtility::GetExpLevel', lambda w, n: cut(signed(w.arg(1)), 100)); X = 'Last.Management.UserDataManager'; w.rule(X + '::Instance', lambda w, n: w.new(X)); w.rule(X + '::GetOwnedItemsClone', lambda w, n: w.list([empty()]))
    w.rule('Last.Data.PlayerCharacterParameter::set_EquipAccuracyRate', lambda w, n: asked.append(signed(w.arg(1))) or 0)
    v = ask(w, U, ASKS_2[name], d); return (v, asked[0]) if name == 'accuracy' else v


ASKS_3 = {'attack': 'GetOffensivePower', 'defense': 'GetDefensePower', 'blows': 'GetDamageDiemeter', 'accuracy': 'GetAccuracyRate', 'evasion': 'GetEvasionRate', 'magic evasion': 'GetMagicEvasionRate', 'guards': 'GetMagicDefenseCount'}


def member_3_case(seed):
    r = random.Random(seed); names = [*ASKS_3, 'blows', 'attack']; n = lambda a, b: r.randint(a, b)
    return names[seed % len(names)], {'job': r.choice((1, 2, 4, 4, 10, 10, 14)), 'job level': n(1, 99), 'level': n(1, 99), 'strength': n(0, 99), 'agility': n(0, 99), 'vitality': n(0, 99), 'intelligence': n(0, 99), 'spirit': n(0, 99), 'worn attack': n(0, 200), 'worn accuracy': n(0, 60), 'worn weight': n(0, 99), 'bare': r.random() < .5,
                                      'category': r.choice((1, 2, 9, 9, 10, 10, 12)), 'practice': {10: n(0, 900), 11: n(0, 900)}, 'arm': r.choice((10, 11)), 'guards': (n(0, 9), n(0, 9))}, {}


def member_3_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); U = PROVIDER[3]
    p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedPower=m['strength'], ConfirmedVitality=m['vitality'], ConfirmedAgility=m['agility'], ConfirmedIntelligence=m['intelligence'], ConfirmedSpirit=m['spirit'], ConfirmedLevel=m['level'], EquipAttack=m['worn attack'], EquipAccuracyRate=m['worn accuracy'], EquipWeight=m['worn weight'], AddtionalMagicDefenseCount=m['guards'][1]); w.write(p.at + 0x74, struct.pack('<i', m['guards'][0]))
    held = lambda: piece(w, bare=m['bare'], weapon=dict(Id=1, CategoryType=m['category'])); d = data(w, m, [(RIGHT, held()), (LEFT, held())], p); w.write(d.at + 0x58, struct.pack('<Q', w.pointer(dict(m['practice'])))); w.rule('Last.Systems.ExpUtility::GetExpLevel', lambda w, n: ladder(signed(w.arg(1)))); w.rule('Last.Battle.BattleUtility::GetJobLevel', m['job level'])
    return ask(w, U, ASKS_3[name], d, m['arm']) if name == 'blows' else ask(w, U, ASKS_3[name], d)


ASKS_4 = {'attack': 'GetOffensivePower', 'accuracy': 'GetAccuracyRate', 'blows': 'GetDamageDiemeter', 'dodges': 'GetDefenseCount', 'guards': 'GetMagicDefenseCount', 'evasion': 'GetEvasionRate', 'magic evasion': 'GetMagicEvasionRate', 'defense': 'GetDefensePower', 'critical': 'GetCriticalRate'}


def member_4_case(seed):
    r = random.Random(seed); names = [*ASKS_4, 'attack', 'attack', 'accuracy', 'accuracy']; n = lambda a, b: r.randint(a, b)
    def hand(): return r.choice((None, None, dict(weapon=None, attack=0, accuracy=0), *[dict(weapon=r.choice((1, 4, 6, 12, 12, 13, 13, 18, 18)), attack=n(0, 200), accuracy=n(0, 99))] * 6))
    return names[seed % len(names)], {'job': r.choice((1, 2, 5, 5, 11, 11, 14)), 'level': n(1, 99), 'strength': n(0, 99), 'agility': n(0, 99), 'vitality': n(0, 99), 'intelligence': n(0, 99), 'spirit': n(0, 99), 'worn attack': n(0, 200), 'worn accuracy': n(0, 99), 'critical': (n(0, 9), n(0, 9)), 'hands': {RIGHT: hand(), LEFT: hand()}, 'wears': {k: r.random() < .5 for k in (BODY, HEAD, HANDS)}}, {}


def member_4_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); U = PROVIDER[4]; worn = [m['worn accuracy']]; none = dict(Id=1, TypeId=2, CategoryType=0, Attack=0, AccuracyRate=0); bare = dict(Id=1, TypeId=2)      # the rows that stand for nothing are of type 2
    p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedPower=m['strength'], ConfirmedVitality=m['vitality'], ConfirmedAgility=m['agility'], ConfirmedIntelligence=m['intelligence'], ConfirmedSpirit=m['spirit'], ConfirmedLevel=m['level'], EquipAttack=m['worn attack'], AddtionalCriticalRate=m['critical'][1]); w.write(p.at + 0x64, struct.pack('<i', m['critical'][0]))
    w.rule('Last.Data.PlayerCharacterParameter::set_EquipAccuracyRate', lambda w, n: worn.__setitem__(0, signed(w.arg(1))) or 0)
    def held(h): return piece(w, bare=True, weapon=none) if not h else piece(w, armor=dict(Id=5, TypeId=1)) if h['weapon'] is None else piece(w, weapon=dict(Id=5, TypeId=1, CategoryType=h['weapon'], Attack=h['attack'], AccuracyRate=h['accuracy']))
    d = data(w, m, [(k, held(h)) for k, h in m['hands'].items()] + [(k, piece(w, armor=dict(Id=5, TypeId=1) if has else bare)) for k, has in m['wears'].items()], p); v = ask(w, U, ASKS_4[name], d); return (v, worn[0]) if name == 'accuracy' else v


ASKS_5 = {'attack': 'GetWeaponOffensivePower', 'undead': 'IsUndead'}
ASKS_6 = {'attack': 'GetOffensivePower', 'weapons': 'GetWeaponOffensivePower', 'weapon': 'GetWeaponOffensivePower', 'armor': 'GetArmorDefence', 'accuracy': 'GetWeaponAccuracyRate', 'critical': 'GetWeaponCriticalRate', 'defense': 'GetDefensePower', 'evasion': 'GetEvasionRate', 'magic defense': 'GetMagicDefense', 'magic evasion': 'GetMagicEvasionRate', 'dodges': 'GetDefenseCount', 'undead': 'IsUndead'}


def member_5_case(seed):
    r = random.Random(seed); n = lambda a, b: r.randint(a, b)
    def hand(): return r.choice((None, dict(empty=True, id=1, attack=n(0, 3)), *[dict(empty=False, id=k, attack=150 if k == BRAVE_BLADE else n(0, 120)) for k in (CHICKEN_KNIFE, BRAVE_BLADE, 5, 6)]))
    return ('attack', 'attack', 'attack', 'undead')[seed % 4], {'hands': {RIGHT: hand(), LEFT: hand()}, 'fled': n(0, 400), 'brave': n(0, 200), 'relief': n(0, 500), 'top': r.choice((255, 201)), 'standard': 150, 'contents': r.sample((BONE_MAIL, 10, 11, 12), 2)}, {}


def member_5_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); U = PROVIDER[5]; X = 'Last.Management.UserDataManager'; Z = 'Serial.FF5.Management.SerialBattleUtility'; G = 'Last.Management.BattleProviderManager'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v)))
    d = w.new('Last.Data.User.OwnedCharacterData'); worn = []
    for k, h in m['hands'].items(): worn.append((k, piece(w, weapon=None if h is None else dict(Id=h['id'], TypeId=2 if h['empty'] else 1, Attack=h['attack']))))
    for k, v in zip((3, 4), m['contents']): th = piece(w); at(th, 0x88, w.new('Last.Data.Master.Content', Id=v)); worn.append((k, th))
    at(d, 0x38, w.wide(worn))
    for n, answer in {X + '::Instance': lambda w, n: w.new(X), X + '::get_EscapeCount': m['fled'], X + '::get_BraveBladeEscapeCount': m['brave'], G + '::get_Instance': lambda w, n: w.new(G), G + '::GetSerialBattleUtility': lambda w, n: w.new(Z), Z + '::GetBraveBladeRemediesValue': m['relief'] // RELIEF, Z + '::GetStandardBraveBladeAttackValue': m['standard'],
                      'Last.Systems.GameConstantIntUtility::GetValue1ByKey': m['top'], 'UnityEngine.Mathf::FloorToInt': lambda w, n: int(w.real(0) // 1)}.items(): w.rule(n, answer)
    me = w.new(U); w.write(me.at + 0x20, struct.pack('<i', BONE_MAIL)); U += '::'
    if name == 'undead': return bool(w.call(w.P.address(w.P.find(U + 'IsUndead')[0]), me, d, 0) & 0xFF)
    return signed(w.call(w.P.address(w.P.find(U + 'GetWeaponOffensivePower')[0]), me, 0, d, 0))


def member_6_case(seed):
    r = random.Random(seed); n = lambda a, b: r.randint(a, b); names = [*ASKS_6, 'attack', 'weapons', 'weapon', 'armor', 'armor']
    def hand(): return r.choice((None, dict(empty=True, id=93, attack=0, accuracy=n(0, 200), critical=n(0, 9)), *[dict(empty=False, id=k, attack=n(0, 250), accuracy=n(0, 200), critical=n(0, 99)) for k in (IMP_WEAPON, 5, 6)]))
    return names[seed % len(names)], {'born': {k: n(0, 99) for k in ('attack', 'defense', 'evasion', 'magic defense', 'magic evasion')}, 'level': n(1, 99), 'agility': n(0, 99), 'imp': r.random() < .4, 'hands': {RIGHT: hand(), LEFT: hand()}, 'arm': r.choice((RIGHT, LEFT)), 'shield': r.random() < .5,
                                      'armor': [{'id': r.choice((*IMP_ARMOR, 1, 2, 3)), 'defense': n(0, 60)} for _ in range(6)], 'relics': [r.choice((LICH, 5, 6)), r.choice((LICH, 5, 6))]}, {}


def member_6_run(w, case, chance):
    name, m, tops = case; start(w, case, chance); P = w.P; U = PROVIDER[6]; M = 'Last.Data.Master.'; B = 'Last.Battle.'; at = lambda th, place, v: w.write(th.at + place, struct.pack('<Q', w.pointer(v))); type(w).own(w, U + '::.cctor'); w.call(P.address(P.find(U + '::.cctor')[0]))
    p = w.new('Last.Data.PlayerCharacterParameter', ConfirmedAgility=m['agility'], ConfirmedLevel=m['level'], ConfirmedAbilityEvasionRate=0); at(p, 0x88, w.list([w.new(M + 'Condition', 0x40, Id=IMP, ConditionType=IMP)] if m['imp'] else []))
    for place, k in ((0x40, 'attack'), (0x44, 'defense'), (0x5c, 'evasion'), (0x48, 'magic defense'), (0x4c, 'magic evasion')): w.write(p.at + place, struct.pack('<i', m['born'][k]))
    row = lambda h: None if h is None else dict(Id=h['id'], TypeId=2 if h['empty'] else 1, Attack=h['attack'], AccuracyRate=h['accuracy'], CriticalRate=h['critical']); armor = [dict(Id=a['id'], TypeId=1, Defense=a['defense']) for a in m['armor']]
    if name == 'dodges': armor[:2] = [dict(Id=1, TypeId=1 if m['shield'] else 2), dict(Id=1, TypeId=2)]
    if name == 'undead': armor[4:] = [dict(Id=k, TypeId=1) for k in m['relics']]
    d = w.new('Last.Data.User.OwnedCharacterData'); at(d, 0x38, w.wide([(k + 1, piece(w, weapon=row(m['hands'].get(k + 1)), armor=a)) for k, a in enumerate(armor)])); at(d, 0x88, p); at(w.plug, 0x98, w.new(B + 'BattleActExection')); me = w.new(U); ways = {len(P.parameters(i)): P.address(i) for i in P.find(U + '::' + ASKS_6[name])}; call = lambda *a: signed(w.call(ways[len(a)], me, *a, 0))
    if name in ('weapons', 'armor'): return call(0, d)
    if name in ('weapon', 'accuracy', 'critical'): return call(0, d, m['arm'])
    v = call(d); return bool(v & 0xFF) if name == 'undead' else v


own = lambda n: (PROVIDER[n] + '::*', PROVIDER[n] + '/<>c::*')
RULES = {
    1: [('what a member brings: attack, blows, evasion ...', [PROVIDER[1] + '::' + x for x in ASKS_1.values()], own(1), member_1, member_1_case, member_1_run, lambda K, c, d: member_1(K, *c[:2]))],
    2: [('what a member brings: attack, blows, evasion ...', [PROVIDER[2] + '::' + x for x in (*ASKS_2.values(), 'GetDominantArm', 'GetTwoHandOffensivePower', 'GetTwoHandEvasionRate', 'CommonEvasionRate', 'CommonAccuracyRate', 'GetBareHandOffensivePower')], own(2), member_2, member_2_case, member_2_run, lambda K, c, d: member_2(K, *c[:2]))],
    3: [('what a member brings: attack, blows, evasion ...', [PROVIDER[3] + '::' + x for x in (*ASKS_3.values(), 'CommonOffensivePower', 'GetMonkOffensivePower')], own(3), member_3, member_3_case, member_3_run, lambda K, c, d: member_3(K, *c[:2]))],
    4: [('what a member brings: attack, blows, evasion ...', [PROVIDER[4] + '::' + x for x in (*ASKS_4.values(), 'GetTwoHandAccuracyRate', 'GetBowAndArrowOffensivePower', 'IsHitEquipWeaponCategory')], own(4), member_4, member_4_case, member_4_run, lambda K, c, d: member_4(K, *c[:2]))],
    5: [('what weapons and mail bring', [PROVIDER[5] + '::' + x for x in ('GetWeaponOffensivePower', 'GetWeaponAttack', 'IsUndead')], own(5), member_5, member_5_case, member_5_run, lambda K, c, d: member_5(K, *c[:2]))],
    6: [('what a member brings: attack, armor, an imp ...', [PROVIDER[6] + '::' + x for x in ('GetOffensivePower', 'GetWeaponOffensivePower', 'GetArmorDefence', 'GetDefenseCount', 'IsUndead')], own(6) + ('Last.Battle.BattleUtility::CheckHaveCondition',), member_6, member_6_case, member_6_run, lambda K, c, d: member_6(K, *c[:2]))],
}
for _n in RULES:
    RULES[_n] = RULES[_n] + [('what the parts add up to, and where they stop', ['Last.Data.PlayerCharacterParameter::Confirmed' + v[0] for k, v in PLACES.items() if _n == 5 or k not in ('open attack', 'steps')], ('Last.Data.PlayerCharacterParameter::Confirmed*', 'Last.Data.PlayerCharacterParameter::Natural*', 'Last.Data.CharacterParameterBase::GetValueLimit'),
                              sums(_n), sums_case(_n), sums_run(_n), lambda K, c, d, _r=sums(_n): _r(K, *c[:2]))]
RULES[5] = RULES[5] + [('abilities that bring more hit points and magic points', [PASSIVE_5 + 'GetValue'], (PASSIVE_5 + '*',), passive_5, passive_5_case, passive_5_run, lambda K, c, d: passive_5(K, *c[:2]))]
