#!/usr/bin/env python3
"""A blow and a spell in a Pixel Remaster, reckoned from names: a character with a level and what is worn, a monster, a spell. The numbers come from the owner's own game (its tables), the
rules from tools/pr_rules*.py, which were run beside the program; this file only hands the one to the other.

    python3 -B tools/pr_calc.py GAME_FOLDER --who Cecil --level 30 --foe "Mist Dragon" --right "Shadowblade" [--left ..] [--wear .. ..] [--spell Fira]
    python3 -B tools/pr_calc.py GAME_FOLDER --people | --foes | --weapons | --armor | --spells            what can be named

Page: docs/games/pr-rules.md, "From names to numbers". The rules are HIGH; which column feeds which number is HIGH where the bench asked for it by name (the columns of a spell or a weapon), and
so is what is gathered from what is worn (OwnedCharacterData::UpdateEquipParameter sums every piece). Not reckoned: who leads the party, relics and abilities that change a blow, weapons and
spells told by a word of their own (process_prog; FF5's words are, but for their effects). Standard library only, read-only."""
import argparse, collections, functools, json, os, random, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pr_game, pr_program, pr_rules, pr_rules_ff5, pr_rules_ff6, pr_rules_growth, pr_rules_numbers  # noqa: E402

R, F5, F6, NUM = pr_rules, pr_rules_ff5, pr_rules_ff6, pr_rules_numbers
RIGHT, LEFT, BODY, HEAD, HANDS, RELIC = 1, 2, 3, 4, 5, 6
STATS = ('strength', 'vitality', 'agility', 'intelligence', 'spirit', 'magic', 'luck')
HAS = {1: ('strength', 'vitality', 'agility', 'intelligence', 'luck'), 2: ('strength', 'vitality', 'agility', 'intelligence', 'spirit', 'magic'), 3: ('strength', 'vitality', 'agility', 'intelligence', 'spirit'),
       4: ('strength', 'vitality', 'agility', 'intelligence', 'spirit', 'luck'), 5: ('strength', 'vitality', 'agility', 'magic'), 6: ('strength', 'vitality', 'agility', 'magic')}
KINDS = {0: 'hit', 1: 'critical', 2: 'miss', 3: 'nothing', 4: 'healing'}
DAMAGE, HEALING, LAYS, LAYS_SEVERAL, LAYS_BY_CHANCE = 3, 1, 9, 10, 66     # functions of battle (data/pr_columns.json)
FIGHT = {3: 4, 4: 4, 6: 4}                                                # ability.type_id of an ordinary attack


class Reals(random.Random):
    """Chance as the rules ask for it: draw(a, b) gives a to b - 1."""
    def __call__(self, a, b): return a + self.randrange(b - a) if b > a else a
    def real(self, a, b): return pr_rules.single(a + (b - a) * self.random())
    def seed(self, *a): return None                                       # the program sets its chance anew at each level: nothing to do here


class Calc:
    """A game's numbers and rules. A member is a dictionary: who (row of character_status), job, level, the values of HAS without what is worn, right and left (None, ('weapon', number) or ('armor', number)), wear [numbers of armor],
    job level (FF3), skill (FF2: level of the weapon's skill or of the spell, FF3: of the hand; fist, shield, dodges, guards: FF2), rear, conditions [kinds]. A foe: number (row of monster), rear, conditions."""

    def __init__(self, game):
        self.g, self.n = game, game.number; g = game
        self.K = collections.defaultdict(int, {r['key_name']: r['value1'] for r in g.table('game_constant_int').rows}); K = self.K
        for r in g.table('game_constant_int').rows: K[r['key_name'] + '/2'] = r['value2']
        self.sums = pr_rules_numbers.sums(self.n)
        gather = lambda table, key, *more: {i: [(r[key], *(r[m] for m in more)) for r in rows] for i, rows in g.group(table).items()} if table in g.tables else {}
        self.elements = gather('attribute_group', 'attribute_id', 'type_id'); self.species = gather('species_group', 'species_id'); self.laid = gather('condition_group', 'condition_id', 'type_id', 'invocation_rate')
        self.flags = {i: [r['monster_flag_id'] for r in rows] for i, rows in g.group('monster_flag_group').items()} if 'monster_flag_group' in g.tables and 'monster_flag_id' in g.table('monster_flag_group').columns else {}

    # -- names
    def title(self, table, i): return pr_game.plain(self.g.title(table, i)).split('>')[-1].strip()

    @functools.cached_property
    def people(self):
        """{row of character_status: name}, one of each: those with a number of their own; in FF1 the six classes."""
        out = {}
        for r in self.g.table('character_status').rows:
            name = self.title('character_status', r['id']); name = name if name and not name.startswith('MSG_') else self.title('job', r['job_id'])
            if name and not name.strip('?'): name = pr_game.plain(self.g.text('MSG_CHAR_NAME_%02d' % r['id']) or '') or name   # nobody knows it yet; the list of names does
            twin = next((i for i, x in out.items() if x == name), None)     # FF4's Cecil stands there twice, as a dark knight and as a paladin
            if name and twin is None: out[r['id']] = name
            elif name and self.g.rows('character_status')[twin]['job_id'] != r['job_id']: out[r['id']] = '%s (%s)' % (name, self.title('job', r['job_id']))
            if self.n == 3: break                                         # four orphans, one like the other
        return out

    @functools.cached_property
    def jobs(self): return {r['id']: self.title('job', r['id']) or 'job %d' % r['id'] for r in self.g.table('job').rows}

    def named(self, table):
        """{number: name} of the weapons, armor, spells or monsters that have a name; those that stand for nothing are left out."""
        return {r['id']: self.title(table, r['id']) for r in self.g.table(table).rows if self.title(table, r['id']) and (table not in ('weapon', 'armor') or r['type_id'] == 1)}

    def spells(self):
        """{number: (name, function)} of the abilities that hurt, heal or lay a condition by a rule."""
        fg = self.g.rows('function_group'); out = {}
        for r in self.g.table('ability').rows:
            f = fg.get(r['battle_function_group_id'], {}).get('function1_id'); name = self.title('ability', r['id'])
            if self.n == 5:
                line = self.words_5.get(r['process_prog'], ()); told = len(line) >= 5 and set(line[5:]) <= {'Add_Heal', 'Add_Undead', 'Add_Leviteto'}
                f = None if not told or self.reads_as(r) == 1 else HEALING if 'Add_Heal' in line else DAMAGE if line[0] != 'NoParam' else LAYS if self.lays_5(r) and line[2] != 'NoParam' else None
            if name and f in (DAMAGE, HEALING, LAYS, LAYS_SEVERAL, LAYS_BY_CHANCE): out[r['id']] = name, f
        return out

    def places(self, table, i):
        """Where a weapon or a piece of armor can be worn: 1 right hand, 2 left hand, 3 body, 4 head, 5 hands (FF5, FF6: whatever else), 6 a second of those (FF6)."""
        r = self.g.rows(table).get(i, {}); p = self.g.rows('parts_group').get(r.get('parts_group_id'), {}); return [k for k in range(1, 7) if p.get('equip%d_possible' % k)]

    def may(self, table, i, job):
        """Whether a job may wear a piece or use a spell; what names no group is for nobody."""
        r = self.g.rows(table).get(i, {}); group = self.g.rows('job_group').get(r.get('equip_job_group_id') or r.get('use_job_group_id'), {}); return bool(group.get('job%d_accept' % job))

    # -- a member
    def member(self, who, level=None, job=None, **more):
        """Somebody as the game would have him at a level, with nothing on: born, and grown by the rule of levels (its mean where chance is in it)."""
        born = self.g.rows('character_status')[who]; start = born['lv'] or 1; job = job or born['job_id']; level = max(start, min(99, level or start)); own = {k: born.get(k) or 0 for k in STATS}
        m = {'who': who, 'job': job, 'level': level, **{k: own[k] for k in STATS}, 'right': None, 'left': None, 'wear': [], 'job level': 1, 'skill': 1, 'fist': 1, 'shield': 1, 'rear': False, 'conditions': [], 'grown': {}, 'dodges': born.get('dodge_times') or 0, 'guards': 1}
        curve = self.curve(who, job)
        if curve and self.n in (1, 3, 4):
            rule = getattr(pr_rules_growth, 'grow_%d' % self.n); tries = 1 if self.n == 3 else 40; total = collections.Counter(); nothing = {**dict.fromkeys(STATS, 0), 'hit points': 0, 'magic points': 0, 'accuracy': 0, 'magic evasion': 0, 'spells': {k: 0 for k in range(1, 9)}}
            if self.n == 3: nothing['left'] = dict(nothing['spells'])
            if self.n == 3 and level > 1 or level > start:
                ask = {'old': 0 if self.n == 3 and start == 1 and 1 in curve else start, 'new': level, 'id': who, 'seed': 1, 'job': job, 'vitality': own['vitality'], 'magic': own['magic'], 'rows': curve, 'sets': self.sets(who, job), 'esper': 0}
                for t in range(tries):
                    chance = Reals(t); random.Random.seed(chance, t); out = rule(self.K, dict(ask, grown=nothing), chance)
                    for k in (*STATS, 'accuracy', 'magic evasion', 'hit points'): total[k] += out[k]
                grown = {k: round(total[k] / tries) for k in total}; m['grown'] = grown
                for k in STATS: m[k] = own[k] + grown[k]
        if self.n == 5:
            r = self.g.rows('job').get(job, {})
            for k in ('strength', 'vitality', 'agility', 'magic'): m[k] = own[k] + (r.get(k) or 0)
        return dict(m, **more)

    def curve(self, who, job):
        """{level: row} of the curve by which somebody grows in a job, as the rule of levels takes it."""
        g = self.g; found = next((r for r in g.table('intermediate_growth_curve').rows if r['job_id'] == job and r['character_id'] == who), None) if 'intermediate_growth_curve' in g.tables else None
        number = found['growth_curve_group_id'] if found else job if self.n in (1, 3) else g.rows('character_status')[who].get('growth_curve_group_id')
        return {r['lv']: {'kinds': (r['insert_type_1'], r['insert_type_2'], r['insert_type_3']), 'hit points': (r['hp_value1'], r['hp_value2']), 'magic points': (r['mp_value1'], r['mp_value2']), **{k: r[k] for k in STATS}, 'accuracy': r['accuracy_rate'], 'magic evasion': r['magic_evasion_rate'],
                          'spells': [r['magical_times%d' % k] for k in range(1, 9)]} for r in g.group('growth_curve').get(number, ())} if 'growth_curve' in g.tables else {}

    def sets(self, who, job):
        number = self.g.rows('character_status')[who].get('growth_curve_group_id'); return [r for r in self.g.table('parameter_set').rows if r['growth_curve_group_id'] == number] if 'parameter_set' in self.g.tables else []

    def gear(self, m):
        """[(place, table, row)] of what is worn."""
        out = [(place, *m[hand]) for place, hand in ((RIGHT, 'right'), (LEFT, 'left')) if m[hand]] + [((self.places('armor', i) or [RELIC])[0], 'armor', i) for i in m['wear']]
        return [(place, table, self.g.rows(table)[i]) for place, table, i in out]

    def sheet(self, m):
        """The numbers of a member in battle: strength ... with what is worn, attack, blows, accuracy, evasion, defense ..., by the rules of what a member brings and of what the parts add up to."""
        n, K, g = self.n, self.K, self.g; gear = self.gear(m); arms = {p: r for p, t, r in gear if t == 'weapon'}; mail = [(p, r) for p, t, r in gear if t == 'armor']; every = [r for _p, _t, r in gear]
        worn = lambda key, rows=every: sum(r.get(key) or 0 for r in rows); born = g.rows('character_status')[m['who']]; got = m['grown']
        add = lambda name, **k: self.sums(K, name, {**dict(born=0, grown=0, job=0, now=0, worn=0, brought=0, arms=0, skill=0, both=1, raw=n not in (3, 4)), **k})
        s = {k: add(k, born=m[k], worn=worn(k)) for k in HAS[n]}; s.update({k: 0 for k in STATS if k not in s}); s['level'] = m['level']; s['arms'] = [arms.get(RIGHT), arms.get(LEFT)]; shield = next((r for p, r in mail if p in (RIGHT, LEFT)), None)
        weight = worn('weight'); hold = {p: arms.get(p) for p in (RIGHT, LEFT)}; brings = functools.partial(getattr(NUM, 'member_%d' % n), K)
        base = {'job': m['job'], 'level': m['level'], **{k: s[k] for k in STATS}, 'worn attack': worn('attack', arms.values()), 'weight': weight}
        if n == 1:
            acc = lambda total: dict(base, **{'accuracy': total, 'born accuracy': born['accuracy_rate'] or 0, 'added accuracy': got.get('accuracy', 0), 'evasion': (born['evasion_rate'] or 0, 0), 'magic evasion': (born['magic_evasion_rate'] or 0, got.get('magic evasion', 0)), 'added agility': 0, 'magic defense': 0,
                                              'agility': m['agility'], 'weapons': {p: bool(r) for p, r in hold.items()}, 'wears': {p: True for p, _r in mail}})
            s['accuracy'] = add('accuracy', brought=brings('accuracy rate', acc(0)), worn=worn('accuracy_rate')); f = acc(s['accuracy'])
            s.update({'attack': add('attack', brought=brings('attack', f)), 'defense': add('defense', brought=brings('defense', f), arms=worn('defense', [r for _p, r in mail])), 'blows': brings('blows', f), 'critical': add('critical', brought=brings('critical', f), worn=worn('critical_rate')),
                      'evasion': add('evasion', brought=brings('evasion', f), worn=worn('evasion_rate')), 'magic evasion': add('magic evasion', brought=brings('magic evasion', f), worn=worn('ability_evasion_rate'))})
        elif n == 2:
            hand = lambda p: {'shield': False, 'category': hold[p]['category_type'], 'attack': hold[p]['attack'], 'accuracy': hold[p]['accuracy_rate'], 'evasion': hold[p]['evasion_rate']} if hold[p] else next(({'shield': True, 'category': 0, 'attack': 0, 'accuracy': 0, 'evasion': r['evasion_rate']} for q, r in mail if q == p), None)
            level = {**{k: m['skill'] for k in range(6)}, NUM.SHIELDS: m['shield'], NUM.FISTS: m['fist']}; empty = next((r for r in g.table('weapon').rows if r['type_id'] == 2), {}); hands = {p: hand(p) for p in (RIGHT, LEFT)}
            f = dict(base, hands=hands, arm=born['dominant_arm'], skills=level, dodges=(0, m['dodges'], 0), guards=(0, 0, 0), **{'worn evasion': worn('evasion_rate'), 'bare accuracy': empty.get('accuracy_rate') or 0})
            strength, own = brings('accuracy', f)
            s.update({'hands': hands, 'lead': NUM.arm_2(f), 'arm': born['dominant_arm'], 'attack': add('attack', brought=brings('attack', f)), 'defense': add('defense', arms=worn('defense', [r for _p, r in mail])), 'blows': max(1, brings('blows', f)), 'accuracy': add('accuracy', brought=strength, worn=own),
                      'evasion': add('evasion', brought=brings('evasion', f), worn=worn('evasion_rate')), 'dodges': add('dodges', brought=brings('dodges', f)), 'guards': add('guards', brought=m['guards']), 'magic defense': add('magic defense', brought=brings('magic defense', f), worn=worn('ability_defense')),
                      'hindered': add('hindered', worn=worn('ability_disturbed_rate'))})
        elif n == 3:
            f = dict(base, **{'job level': m['job level'], 'worn accuracy': worn('accuracy_rate', arms.values()), 'worn weight': weight, 'bare': not arms and not shield, 'category': (hold[RIGHT] or {}).get('category_type') or 0, 'practice': {10: 0, 11: 0}, 'guards': (0, 0), 'arm': 10})
            s.update({'attack': add('attack', brought=brings('attack', f)), 'defense': add('defense', brought=brings('defense', f), arms=worn('defense', [r for _p, r in mail])), 'accuracy': f['worn accuracy'], 'weight': weight, 'evasion': add('evasion', brought=brings('evasion', f), worn=worn('evasion_rate')),
                      'magic defense': add('magic defense', worn=worn('ability_defense')), 'magic evasion': add('magic evasion', brought=brings('magic evasion', f)), 'critical': 0})
        elif n == 4:
            piece = lambda p: {'weapon': hold[p]['category_type'], 'attack': hold[p]['attack'], 'accuracy': hold[p]['accuracy_rate']} if hold[p] else {'weapon': None, 'attack': 0, 'accuracy': 0} if any(q == p for q, _r in mail) else None
            f = dict(base, hands={p: piece(p) for p in (RIGHT, LEFT)}, wears={p: any(q == p for q, _r in mail) for p in (BODY, HEAD, HANDS)}, critical=(0, 0), **{'worn accuracy': worn('accuracy_rate', arms.values())})
            own, of_arms = brings('accuracy', f)
            s.update({'attack': add('attack', brought=brings('attack', f)), 'defense': add('defense', brought=brings('defense', f), arms=worn('defense', [r for _p, r in mail])), 'blows': brings('blows', f), 'accuracy': add('accuracy', brought=own, worn=of_arms), 'evasion': add('evasion', brought=brings('evasion', f), worn=worn('evasion_rate')),
                      'dodges': brings('dodges', f), 'guards': brings('guards', f), 'magic evasion': add('magic evasion', brought=brings('magic evasion', f), worn=worn('ability_evasion_rate')), 'magic defense': add('magic defense', worn=worn('ability_defense')), 'critical': 0,
                      'hold': 'bow' if BOW in [r['category_type'] for r in arms.values()] else 'two' if any(r['two_handed_flag'] for r in arms.values()) else ''})
        elif n == 5:
            f = dict(base, hands={p: {'empty': False, 'id': hold[p]['id'], 'attack': hold[p]['attack']} if hold[p] else None if any(q == p for q, _r in mail) else {'empty': True, 'id': 1, 'attack': self.g.rows('weapon')[1]['attack']} for p in (RIGHT, LEFT)}, fled=0, brave=0, relief=0, top=K['MAX_ATTACK'], standard=K['MAX_ATTACK'], contents=[])
            s.update({'attack': add('attack', arms=brings('attack', f)), 'defense': add('defense', arms=worn('defense', [r for _p, r in mail])), 'accuracy': 0, 'evasion': add('evasion', worn=worn('evasion_rate')), 'magic defense': add('magic defense', worn=worn('ability_defense')), 'magic evasion': add('magic evasion', worn=worn('ability_evasion_rate')),
                      'critical': add('critical', worn=worn('critical_rate')), 'pieces': [{'evasion': r['evasion_rate'], 'magic evasion': r['ability_evasion_rate']} for p, r in mail if p in (RIGHT, LEFT)]})
        elif n == 6:
            both = any(r['two_handed_flag'] for r in arms.values() if 'two_handed_flag' in r); own = lambda k: born.get(k) or 0
            f = dict(base, born={'attack': own('attack'), 'defense': own('defense'), 'evasion': own('evasion_rate'), 'magic defense': own('ability_defense'), 'magic evasion': own('magic_evasion_rate')}, imp=False, hands={p: ({'empty': False, 'id': 0, 'attack': hold[p]['attack'], 'accuracy': hold[p]['accuracy_rate'], 'critical': hold[p]['critical_rate']} if hold[p] else None if any(q == p for q, _r in mail) else {'empty': True, 'id': 0, 'attack': 0, 'accuracy': 100, 'critical': 0}) for p in (RIGHT, LEFT)},
                     armor=[], relics=[], arm=RIGHT if hold[RIGHT] or not hold[LEFT] else LEFT, shield=bool(shield))
            s.update({'attack': add('attack', brought=brings('attack', f), arms=brings('weapons', f)), 'armed attack': add('attack', brought=brings('attack', f), arms=brings('weapon', f)), 'defense': add('defense', brought=brings('defense', f), arms=worn('defense', [r for _p, r in mail])), 'accuracy': brings('accuracy', f), 'critical': brings('critical', f),
                      'evasion': add('evasion', brought=brings('evasion', f), worn=worn('evasion_rate')), 'magic defense': add('magic defense', brought=brings('magic defense', f), worn=worn('ability_defense')), 'magic evasion': add('magic evasion', brought=brings('magic evasion', f), worn=worn('ability_evasion_rate')), 'both': both, 'arm': hold[f['arm']]})
        s['elements'] = {e: how for r in [r for _p, r in mail] for e, how in self.elements.get(r.get('resistance_attribute'), ())}
        s['withstands'] = {c: how for r in [r for _p, r in mail] for c, how, *_x in self.laid.get(r.get('resistance_condition'), ())}
        return s

    # -- a monster
    def foe(self, number, rear=False, conditions=()):
        """A monster's numbers, under the names that a member's have."""
        r = self.g.rows('monster')[number]; v = lambda k: r.get(k) or 0
        return {'number': number, 'rear': rear, 'conditions': list(conditions), 'monster': True, 'level': v('lv'), 'hp': v('hp'), **{k: v(k) for k in STATS}, 'attack': v('attack'), 'blows': v('attack_count'), 'accuracy': v('accuracy_rate'), 'critical': v('critical_rate'), 'defense': v('defense'), 'dodges': v('dodge_times'), 'evasion': v('evasion_rate'),
                'magic defense': v('ability_defense'), 'magic defense rate': v('ability_defense_rate'), 'magic evasion': v('magic_evasion_rate'), 'races': [x for x, in self.species.get(r['species'], ())], 'elements': dict((e, how) for e, how in self.elements.get(r['resistance_attribute'], ())),
                'withstands': dict((c, how) for c, how, *_x in self.laid.get(r.get('resistance_condition'), ())), 'flags': self.flags.get(r.get('monster_flag_group_id'), []), 'adds': [x for x in self.laid.get(r.get('attack_plus_group'), ())], 'boss': bool(r['boss']), 'brings': [e for e, _how in self.elements.get(r.get('attack_attribute'), ())]}

    # -- a weapon as the rules take it
    def weapon(self, r):
        """Elements it changes, kinds it is strong against, conditions its blow may lay."""
        if not r: return None
        strong = [e for e, _how in self.elements.get(r['weak_attribute'], ())]; group = [e for e, _how in self.elements.get(r['attribute_group_id'], ())]
        blow = {2: [r['attribute_id']] * bool(r['attribute_id']), 5: group, 6: group}.get(self.n, strong)      # which column the game's own routine reads
        return {'id': r['id'], 'kind': r['type_id'], 'category': r['category_type'], 'attack': r['attack'], 'back': bool(r.get('back_flag')), 'elements': blow, 'suits': strong, 'adds elements': group, 'races': [x for x, in self.species.get(r.get('effective_species'), ())], 'lays': [(c, rate) for c, _t, rate in self.laid.get(r.get('additional_condition_group_id'), ())]}

    # -- acts. Each gives a function of chance that answers (damage, kind, blows that landed, conditions laid)
    def blow(self, m, foe):
        """An ordinary attack of a member on a monster."""
        n, K = self.n, self.K; s, t = self.sheet(m), foe; arms = [self.weapon(r) for r in s['arms']]; first = next((a for a in arms if a), None); mine = m['conditions']
        if n == 1:
            user = dict(attack=s['attack'], critical=s['critical'], accuracy=s['accuracy'], multiplier=s['blows'], speed=1, conditions=mine, races=[x for a in arms if a for x in a['races']], elements=[x for a in arms if a for x in a['suits']])
            return lambda d: R.ff1_attack(K, user, self.target_1(t), {'elements': first['elements'] if first else []}, d)
        if n == 2:
            lead = s['lead']; hands = {p: 'weapon' if h and not h['shield'] else 'shield' if h else 'empty' for p, h in s['hands'].items()}; out = []
            for p in (lead, 3 - lead):
                a = arms[p - 1]
                if p != lead and not a: continue                          # the other hand strikes only with a weapon
                blow = {'accuracy': s['accuracy'] if p == lead else min((s['hands'][p] or {}).get('accuracy', 0) + s['strength'], K['MAX_ACCURACY_RATE_PERCENTAGE']), 'count': s['blows'] if p == lead else max(1, m['skill']), 'attack': R.ff2_hand(K, hands, lead, s['strength'], m['fist'], p == lead), 'main': p == lead}
                if a: blow.update({'weapon attack': a['attack'], 'races': a['races'], 'elements': a['elements'], 'reach': a['back']})
                out.append(blow)
            user = {'speed': K['BATTLE_ATTACK_SPEED_BASIC_VALUE'], 'intelligence': max(1, s['intelligence']), 'boost': 0, 'conditions': mine, 'races': [], 'elements': [], 'row': 2 if m['rear'] else 1, 'party': True}
            target = {'evasion': t['evasion'], 'evasions': t['dodges'], 'defense': t['defense'], 'conditions': t['conditions'], 'races': t['races'], 'elements': t['elements'], 'row': 2 if t['rear'] else 1, 'party': False}
            return lambda d: joined([R.ff2_attack(K, user, target, b, d) for b in out])
        if n == 3:
            user = {'monster': False, 'level': m['level'], 'attack': s['attack'], 'power': s['strength'], 'agility': s['agility'], 'critical': s['critical'], 'intelligence': s['intelligence'], 'spirit': s['spirit'], 'weight': s['weight'], 'accuracy': s['accuracy'], 'conditions': mine, 'job': m['job'], 'row': 2 if m['rear'] else 1, 'brings': [x for a in arms if a for x in a['suits']]}
            hand = lambda a: {'kind': a['kind'], 'category': a['category'], 'back': a['back'], 'suits': a['suits'], 'adds': a['adds elements']} if a else None; empty = next((r for r in self.g.table('weapon').rows if r['type_id'] == 2), None); bare = hand(self.weapon(empty))
            held = [hand(a) or (None if any(p == k for p, tb, _r in self.gear(m) if tb == 'armor') else bare) for k, a in ((RIGHT, arms[0]), (LEFT, arms[1]))]
            blow = {'kind': FIGHT[3], 'element': 0, 'level': m['job level'], 'skills': (m['skill'], m['skill']), 'right': held[0], 'left': held[1]}
            return lambda d: R.ff3_attack(K, user, self.target_3(t), blow, d)[:3]
        if n == 4:
            gear = {p: r for p, tb, r in self.gear(m) if tb == 'armor'}
            user = {'monster': False, 'attack': s['attack'], 'accuracy': s['accuracy'], 'critical': s['critical'], 'tries': s['blows'], 'luck': s['luck'], 'conditions': mine, 'elements': [], 'races': [], 'weapons': [{'attack': a['attack'], 'elements': a['elements'], 'races': a['races'], 'adds': a['lays']} if a else None for a in arms] + [None] * 3,
                    'armors': [{'defense': gear[p]['defense']} if p in gear else None for p in (RIGHT, LEFT, BODY, HEAD, HANDS)], 'hold': s['hold']}
            far = bool(first) and all(r['back_flag'] for r in s['arms'] if r and r['category_type'] != ARROW)
            return lambda d: R.ff4_attack(K, user, self.target_4(t), self.blow_4(m['rear'], t['rear'], far), d)
        if n == 6:
            a = self.weapon(s['arm'])
            user = dict(self.person_6(s, m, True), **{'attack': s['attack'], 'armed attack': s['armed attack'], 'accuracy': s['accuracy'], 'armed accuracy': s['accuracy'], 'critical': s['critical'], 'armed critical': s['critical'], 'both hands': s['both'], 'species': [], 'elements': []})
            return lambda d: trimmed_6(F6.blow(K, self.blow_6(user, self.person_6(t, t, False), a, m['rear'], t['rear']), d))
        out = [self.act_5(dict(s, party=True, conditions=mine, rear=m['rear']), dict(t, party=False), 1, a) for a in arms if a] or [self.act_5(dict(s, party=True, conditions=mine, rear=m['rear']), dict(t, party=False), 1, self.weapon(g_row(self.g, 1)))]
        return lambda d: joined([x(d)[:3] for x in out])                    # two weapons strike one after the other

    def struck(self, foe, m):
        """An ordinary attack of a monster on a member."""
        n, K = self.n, self.K; s, t = self.sheet(m), foe; mine = m['conditions']
        if n == 1:
            row = self.g.rows('monster')[t['number']]; user = dict(attack=t['attack'], critical=t['critical'], accuracy=t['accuracy'], multiplier=t['blows'], speed=1, conditions=t['conditions'], races=[], elements=t['brings'], adds=row['attack_plus'] or 0)
            target = {'evasion': s['evasion'], 'defense': s['defense'], 'conditions': mine, 'races': [], 'elements': s['elements'], 'withstands': s['withstands'], 'magic evasion': s['magic evasion']}
            return lambda d: R.ff1_attack(K, user, target, {'elements': []}, d)
        if n == 2:
            user = {'speed': K['BATTLE_ATTACK_SPEED_BASIC_VALUE'], 'intelligence': 0, 'boost': 0, 'conditions': t['conditions'], 'races': [], 'elements': [], 'row': 2 if t['rear'] else 1, 'party': False}
            target = {'evasion': s['evasion'], 'evasions': s['dodges'], 'defense': s['defense'], 'conditions': mine, 'races': [], 'elements': s['elements'], 'row': 2 if m['rear'] else 1, 'party': True}
            return lambda d: R.ff2_attack(K, user, target, {'accuracy': t['accuracy'], 'count': t['blows'], 'attack': t['attack']}, d)
        if n == 3:
            user = {'monster': True, 'level': t['level'], 'attack': t['attack'], 'power': t['strength'], 'agility': t['agility'], 'critical': t['critical'], 'intelligence': t['intelligence'], 'spirit': t['spirit'], 'weight': 0, 'accuracy': t['accuracy'], 'conditions': t['conditions'], 'job': 0, 'row': 2 if t['rear'] else 1}
            target = {'agility': s['agility'], 'evasion': s['evasion'], 'vitality': s['vitality'], 'defense': s['defense'], 'spirit': s['spirit'], 'magic defense': s['magic defense'], 'conditions': mine, 'party': True, 'job level': m['job level'], 'row': 2 if m['rear'] else 1, 'elements': s['elements']}
            return lambda d: R.ff3_attack(K, user, target, {'kind': FIGHT[3], 'element': 0, 'level': 1, 'skills': (1, 1), 'right': None, 'left': None}, d)[:3]
        if n == 4:
            user = {'monster': True, 'attack': t['attack'], 'accuracy': t['accuracy'], 'critical': t['critical'], 'tries': t['blows'], 'luck': 0, 'conditions': t['conditions'], 'elements': t['brings'], 'races': t['races'], 'weapons': [None] * 5, 'armors': [None] * 5, 'hold': ''}
            target = {'party': True, 'hp': 9999, 'defense': s['defense'], 'dodges': s['dodges'], 'evasion': s['evasion'], 'conditions': mine, 'elements': s['elements'], 'races': [x for _p, tb, r in self.gear(m) if tb == 'armor' for x, in self.species.get(r.get('resistance_species'), ())], 'withstands': s['withstands']}
            return lambda d: R.ff4_attack(K, user, target, self.blow_4(t['rear'], m['rear'], False), d)
        if n == 6:
            user = dict(self.person_6(t, t, False), **{'attack': t['attack'], 'armed attack': 0, 'accuracy': t['accuracy'], 'armed accuracy': 0, 'critical': t['critical'], 'armed critical': 0, 'both hands': False, 'elements': []})
            return lambda d: trimmed_6(F6.blow(K, self.blow_6(user, self.person_6(s, m, True), None, t['rear'], m['rear']), d))
        return self.act_5(dict(t, party=False), dict(s, party=True, conditions=mine, rear=m['rear']), next(r['id'] for r in self.g.table('ability').rows if r['process_prog'] == 'MONSTER1'), None)

    def cast(self, m, spell, foe, targets=1):
        """A spell of a member on a monster, or on a member of the party (himself) if it heals."""
        s = self.sheet(m); return self._spell(spell, dict(s, party=True, conditions=m['conditions'], **{'job level': m['job level']}), dict(foe, party=False), targets, m)

    def leaves(self, monster):
        """{(content, how many): chance} of what a monster leaves when it falls (the draws of pr_rules_spoils.fallen_brings)."""
        r = self.g.rows('monster')[monster]; w = [self.K['MONSTER_DROP_RATE_%d' % k] for k in range(1, 9)]; out = {}
        for k, x in enumerate(w, 1):
            if r['drop_content_id%d' % k] and x: at = r['drop_content_id%d' % k], r['drop_content_id%d_value' % k] or 1; out[at] = out.get(at, 0) + r['drop_rate'] / 100 * x / sum(w)
        return {k: v for k, v in out.items() if v}

    def suffered(self, foe, spell, m, targets=1):
        """The same spell cast by a monster on a member."""
        s = self.sheet(m); return self._spell(spell, dict(foe, party=False), dict(s, party=True, conditions=m['conditions'], monster=False, races=[], **{'job level': m['job level']}), targets, m)

    def _spell(self, number, u, t, targets, m):
        n, K = self.n, self.K; a = self.g.rows('ability')[number]; f = self.g.rows('function_group')[a['battle_function_group_id']]; act = f['function1_id']; element = a['attribute_id'] or 0; mine = u['conditions']; first = [e for e, _h in self.elements.get(a.get('attribute_group_id'), ())] or [element] * bool(element)
        if act == HEALING: t = dict(u, **{k: v for k, v in u.items()})                                                                       # healing is reckoned on the one who casts it
        what = {LAYS: [f['function1_value1']], LAYS_BY_CHANCE: [f['function1_value1']], LAYS_SEVERAL: [c for c, *_x in self.laid.get(f['function1_value1'], ())]}.get(act, []); rows = self.g.rows('condition'); kinds = [rows[c]['condition_type'] for c in what if c in rows]
        each = lambda ask: lambda d: (0, *landed(ask, d, what, kinds))
        if n == 1:
            if act == DAMAGE: return lambda d: (R.ff1_magic(K, u, {'magic evasion': t['magic evasion'], 'elements': t['elements'], 'party': t['party']}, {'power': a['standard_value'], 'hit': a['adding_hit_rate'], 'weak hit': a['weak_hit_rate'], 'resisted hit': a.get('valid_hit_rate') or 0, 'element': element}, d), 0, 1, [])
            if act == HEALING: return lambda d: (R.ff1_recovery(K, u, t, {'base': a['standard_value'], 'rank': a['ability_lv'] or 1}, d), 4, 1, [])
            return each(lambda d, c: R.ff1_condition(K, {'magic evasion': t['magic evasion'], 'elements': t['elements'], 'withstands': t['withstands']}, {'hit': a['adding_hit_rate'], 'element': element}, {'id': c, 'decided by': rows[c]['resistance_decision']}, d))
        if n == 2:
            who = {'spirit': u['spirit'], 'intelligence': u['intelligence'], 'hindered': u.get('hindered', 0), 'conditions': mine}; who.update({'monster': True} if not u['party'] else {})
            whom = {'magic evasions': t['guards'] if t['party'] else t['dodges'], 'magic evasion': t['magic defense'] if t['party'] else t['magic defense rate'], 'elements': t['elements'], 'conditions': t['conditions'], 'party': t['party'], **({} if t['party'] else {'flags': t['flags']})}
            spell = {'id': number, 'base': a['standard_value'], 'accuracy': a['accuracy_rate'], 'count': (m['skill'] if u['party'] else a['attack_count']) or 1, 'kind': a['type_id'], 'element': element, 'all': targets > 1, 'fix': 0, 'mp': False, 'rank': 1}
            if act == DAMAGE: return lambda d: (*R.ff2_magic(K, who, whom, spell, d), [])
            if act == HEALING: return lambda d: (lambda x: (x[0], 4 if x[1] == 0 else x[1], x[2], []))(R.ff2_recovery(K, who, {'conditions': mine, 'party': u['party']}, spell, d))
            return each(lambda d, c: 0 if R.ff2_condition(K, who, whom, spell, d) > 0 and t['withstands'].get(c) not in (2, 4) else 2)
        if n == 3:
            who = {'spirit': u['spirit'], 'intelligence': u['intelligence'], 'level': u['level'], 'monster': not u['party'], 'conditions': mine}; rank = u.get('job level', 1)
            if act == DAMAGE: return lambda d: (*R.ff3_magic(K, who, {**{k: t[k] for k in ('intelligence', 'spirit', 'agility', 'magic defense', 'magic evasion', 'elements', 'conditions', 'party')}, 'job level': t.get('job level', 1)}, {'base': a['standard_value'], 'element': element, 'level': rank, 'kind': a['type_id'], 'targets': targets, 'knowledge': False,
                                                              'accuracy': a['accuracy_rate'], 'reach': a['battle_renge_id'], 'item': False, 'summon': False}, d)[:2], 1, [])
            if act == HEALING: return lambda d: (R.ff3_recovery(K, who, {'vitality': u['vitality'], 'conditions': mine, 'undead': False}, {'base': a['standard_value'], 'level': rank, 'targets': targets, 'knowledge': False, 'battle': True}, d), 4, 1, [])
            return each(lambda d, c: R.ff3_condition(K, who, {'spirit': t['spirit'], 'party': t['party'], 'conditions': t['conditions'], 'withstands': list(t['withstands'])}, {'kind': a['type_id'], 'base': a['accuracy_rate'], 'level': rank, 'condition': c, 'knowledge': False, 'id': number}, d))
        if n == 4:
            who = {'monster': not u['party'], 'magic': u['magic'], 'spirit': u['spirit'], 'intelligence': u['intelligence'], 'conditions': mine}; whom = {'party': t['party'], 'magic evasion': t['magic evasion'], 'magic defense': t['magic defense'], 'dodges': t.get('guards', 0), 'conditions': t['conditions'], 'elements': t['elements']}
            spell = {'base': a['standard_value'], 'accuracy': a['accuracy_rate'], 'element': element, 'kind': a['type_id'], 'targets': targets, 'reach': a['battle_renge_id'], 'fix': 0, 'mind': 0}
            if act == DAMAGE: return lambda d: (*R.ff4_magic(K, who, whom, spell, d), [])
            if act == HEALING: return lambda d: (lambda x: (x[0], 4 if x[1] == 0 else x[1], x[2], []))(R.ff4_magic(K, who, dict(whom, party=u['party'], elements={}, conditions=mine), spell, d))
            return each(lambda d, c: R.ff4_condition(K, who, whom, spell, d) if t['withstands'].get(c) != 1 else 2)
        if n == 6:
            flags = []; s = {'user': self.person_6(u, u, u['party']), 'target': self.person_6(t, t, t['party']), 'base': a['standard_value'], 'chance': a['accuracy_rate'], 'elements': first, 'flags': flags, 'fix': 0, 'targets': targets, 'field': None, 'heals': act == HEALING, 'in battle': True, **dict.fromkeys(('by strength', 'sketch', 'only all', 'corps', 'scroll', 'pierces', 'defended', 'whole', 'critical', 'immune'), False)}
            if act == DAMAGE: return lambda d: (*F6.spell(K, s, d), [])
            if act == HEALING: return lambda d: (lambda x: (x[0], 4 if x[1] == 0 else x[1], x[2], []))(F6.spell(K, dict(s, target=s['user'], chance=255, elements=None), d))
            return each(lambda d, c: 2 if c in t['withstands'] else F6.evades(K, a['accuracy_rate'], flags, {'magic evasion': t['magic evasion']}, d))
        do = self.act_5(dict(u, rear=False), dict(t, rear=False), number, None, targets > 1); lays = [c for c in self.lays_5(a) if c not in t['withstands']]; kinds = [rows[c]['condition_type'] for c in lays if c in rows]
        def tell(d): damage, kind, came, _laid = do(d); return damage, kind if lays or not self.lays_5(a) else 2, came, kinds if kind != 2 else []
        return tell

    # -- FINAL FANTASY V: one routine and a line of formulas for each word
    @functools.cached_property
    def words_5(self):
        """{word: names of its formulas and effects}, read out of the owner's own program."""
        return F5.lines(pr_program.Program(self.g.folder))

    @functools.cached_property
    def extra_5(self):
        """What the game's battle_extra_data.json says of weapons (word, three numbers, flags, kind) and of monsters (kinds of weapon they are weak to)."""
        d = json.loads(self.g.words('Assets/GameAssets/Serial/Data/BattleExtraData/battle_extra_data.json')); return {r['weapon_id']: r for r in d['weapon_prog_list']}, {r['monster_id']: r['weak_category'] for r in d['monster_prog_list']}

    @functools.cached_property
    def reading(self): return {r['ability_type_id']: r['for_ai_type_id'] for r in self.g.table('chanting').rows}

    def reads_as(self, a): return self.reading.get(a['type_id'], 0)          # 1 a blow, 2 magic, 3 a summons

    def lays_5(self, a):
        """The conditions that an ability's functions lay."""
        f = self.g.rows('function_group').get(a['battle_function_group_id'], {}); out = []
        for k in (1, 2, 3):
            what, v = f.get('function%d_id' % k), f.get('function%d_value1' % k); out += [v] if what in (LAYS, LAYS_BY_CHANCE) else [c for c, *_x in self.laid.get(v, ())] if what == LAYS_SEVERAL else []
        return out

    def act_5(self, u, t, number, arm, several=False):
        """One action of the fifth game on one target: the formulas of its word, what stands beside them, the routine itself."""
        K = self.K; a = self.g.rows('ability')[number]; weapons, weak = self.extra_5; flags = self.content_flags; own = weapons.get(arm['id'] if arm else 1, {}); word = a['process_prog'] or own.get('weapon_prog') or ''; line = self.words_5.get(word)
        if not word: return lambda d: (0, 0, 0, [])                       # three weapons of no word: the action ends before anything is reckoned
        if not line: raise ValueError('the word %r has no line in this program' % word)
        three = {'A': a['data_a'] or 0, 'B': a['data_b'] or 0, 'C': a['data_c'] or 0} if a['process_prog'] else {'A': own.get('data_a', 0), 'B': own.get('data_b', 0), 'C': own.get('data_c', 0)}; side = 1 if u['party'] == t['party'] else 0; by_weapon = not a['process_prog']
        person = lambda x: {'level': x['level'], 'power': x['strength'], 'agility': x['agility'], 'magic': x['magic'], 'attack': x['attack'], 'open attack': x['attack'], 'max hp': x.get('hp', 9999), 'hp': x.get('hp', 9999), 'blows': x.get('blows', 1), 'mp': 999, 'party': x['party'], 'defense': x['defense'], 'magic defense': x['magic defense'], 'evasion': x['evasion'], 'magic evasion': x['magic evasion']}
        strike = {'attack': arm['attack'] if arm else 0, 'plain': arm['attack'] if arm else 0}; say = dict(three, user=person(u), target=person(t), weapon=strike, word=word, remedies=0, escapes=0, top=K['MAX_ATTACK']); elements = [e for e, _how in self.elements.get(a['attribute_group_id'], ())] or [a['attribute_id']] * bool(a['attribute_id'])
        ability = dict(three, id=number, word=a['process_prog'] or '', system=a['system_id'], ai=self.reads_as(a), accuracy=a['accuracy_rate'], type=a['type_id'], element=a['attribute_id'] or 0, elements=elements, range=a['renge_id'], flags=flags.get(a['content_flag_group_id'], []))
        held = {'word': own.get('weapon_prog', 'PUNCH'), 'flags': own.get('content_flag_group_id', 0), 'attack': strike['attack'], 'category': arm['category'] if arm else 43, 'elements': arm['elements'] if arm else [], 'species': arm['races'] if arm else [], 'back': bool(arm and arm['back'])}
        user = {'party': u['party'], 'level': u['level'], 'power': u['strength'], 'agility': u['agility'], 'conditions': u['conditions'], 'wears': [], 'ids': [], 'abilities': [], 'pieces': [], 'corps': 2 if u['rear'] else 1, 'races': held['species'] if u['party'] else u['races'], 'worn races': []}
        target = {'party': t['party'], 'level': t['level'], 'conditions': t['conditions'], 'wears': [], 'abilities': [], 'defense': t['defense'], 'races': t.get('races', []), 'elements': t['elements'], 'safe': bool(t.get('boss')), 'corps': 2 if t['rear'] else 1, 'stopped': False, 'shell': 610 in t['conditions'], 'withstands': list(t['withstands'])}
        about = {'ability': ability, 'word': word, 'A': three['A'], 'weapon': held, 'item': None, 'user': user, 'target': target, 'leans': False, 'magic weapon': False, 'own side': bool(side), 'all': several, 'in battle': True, 'weak': own.get('weak_category', 0) if by_weapon else 0, 'weak to': [x for x in weak.get(t.get('number'), []) if x], 'by weapon': by_weapon, 'sure': False, 'times': 1.0, 'gil': 0, 'kept': 0,
                 'actor': {'ids': [], 'abilities': []}, 'enhances': {}, 'field': [], 'whole': [], 'sword': None, 'takes': False, 'lays': 0, 'hands': (1, 1), 'arms': []}
        effects = [{'how': 4, 'fixed': 0, 'conditions': [], 'sub': 0, 'sub kind': 0, 'breath': False, 'heals all': False}] if 'Add_Heal' in line else []; shield = sum(p['evasion' if ability['ai'] == 1 else 'magic evasion'] for p in t.get('pieces', ()))
        main = {'ability': ability, 'weapon': dict(three, id=arm['id'] if arm else 1, category=held['category'], word=held['word'], critical=0), 'fists': dict(three, id=1, category=43, word='PUNCH', critical=0), 'item': None, 'user': {'party': u['party'], 'hp': u.get('hp', 9999), 'conditions': u['conditions']}, 'effects': effects, 'golem': ([], None), 'guards': [],
                'target': {'party': t['party'], 'level': t['level'], 'max hp': t.get('hp', 9999), 'hp': t.get('hp', 9999), 'max mp': 999, 'mp': 999, 'bears': [], 'undead': False, 'safe': target['safe'], 'defense': t['defense'], 'magic defense': t['magic defense'], 'pieces': t.get('pieces'), 'conditions': t['conditions']}, 'own side': bool(side), 'all': several, 'in battle': True, 'leans': False, 'magic weapon': False, 'silent': []}
        def act(d):
            now = dict(say, user=dict(say['user']), critical=False); numbers = []
            for name in line[:5]:
                v, left, hard = F5.formula(K, name, now, d) if name != 'NoParam' else (0, now['user']['mp'], now['critical']); numbers.append(v); now['user']['mp'] = left; now['critical'] = hard
            b, _marks = F5.beside(K, dict(about, attack=numbers[0], defense=numbers[1], chance=numbers[2] or ability['accuracy'], dodge=numbers[3], count=numbers[4], shield=shield, critical=100 if now['critical'] else u['critical']), d)
            out = F5.action(K, dict(main, numbers=numbers, beside=dict(zip(('kind', 'attack', 'defense', 'chance', 'dodge', 'count', 'shield', 'times', 'missed'), b), conditions=[])), d)[0]
            damage, hit = out[:2]; return damage, {F5.CRITICAL: 1, F5.MISS: 2, F5.ZERO: 3, F5.HEALS: 4}.get(hit, 0), 0 if hit == F5.MISS else 1, []
        return act

    @functools.cached_property
    def content_flags(self): return {i: [r['content_flag_id'] for r in rows] for i, rows in self.g.group('content_flag_group').items()} if 'content_flag_group' in self.g.tables and 'content_flag_id' in self.g.table('content_flag_group').columns else {}

    # -- what the rules want of the one who is struck
    @staticmethod
    def target_1(t): return {'evasion': t['evasion'], 'defense': t['defense'], 'conditions': t['conditions'], 'races': t['races'], 'elements': t['elements']}

    @staticmethod
    def target_3(t): return {'agility': t['agility'], 'evasion': t['evasion'], 'vitality': t['vitality'], 'defense': t['defense'], 'spirit': t['spirit'], 'magic defense': t['magic defense'], 'conditions': t['conditions'], 'party': False, 'job level': 1, 'row': 2 if t['rear'] else 1, 'elements': t['elements']}

    @staticmethod
    def target_4(t): return {'party': False, 'hp': t['hp'], 'defense': t['defense'], 'dodges': t['dodges'], 'evasion': t['evasion'], 'conditions': t['conditions'], 'elements': t['elements'], 'races': t['races'], 'withstands': t['withstands']}

    @staticmethod
    def blow_4(rear, their_rear, far): return {'rear': rear, 'their rear': their_rear, 'leads': False, 'their lead': False, 'jumps': False, 'bangles': False, 'their bangles': False, 'kind': FIGHT[4], 'reaches': far, 'chance': 0}

    @staticmethod
    def person_6(s, m, party): return {'party': party, 'level': s['level'], 'magic': s['magic'] if party else s['magic'] or s['level'], 'power': s['strength'], 'conditions': list(m.get('conditions', ())), 'earrings': 0, 'attack': s['attack'], 'defense': s['defense'], 'evasion': s['evasion'], 'elements': s['elements'], 'weak': 0, 'magic defense': s['magic defense'], 'magic evasion': s['magic evasion'],
                                       'species': s.get('races', []), 'hp': s.get('hp', 9999), 'max hp': s.get('hp', 9999), 'mp': 999, 'max mp': 999, 'undead': False, 'withstands': s.get('withstands', {}), 'addable': True}

    @staticmethod
    def blow_6(user, target, arm, rear, their_rear):
        return {'user': user, 'target': target, 'ability': {'id': 1, 'word': '', 'A': 0, 'base': 0, 'type': FIGHT[6]}, 'item': None, 'arm': {'elements': arm['elements'] if arm else [], 'species': arm['races'] if arm else [], 'dice': None, 'heals': False, 'drains': False, 'drains mp': False, 'mp critical': None}, 'flags': [], 'correction': 1.0, 'accessories': [0, 0, 0], 'hawk': 0, 'jump factor': 1.0,
                'targets': 1, 'plain': True, 'weapon move': user['party'], 'rear': rear and not (arm and arm['back']), 'their rear': their_rear, 'ignores rows': bool(arm and arm['back']), 'in battle': True, **dict.fromkeys(('sketch', 'bracelet', 'ultima', 'knife', 'jump', 'pierces', 'whole', 'rampage', 'turned away', 'golem', 'side', 'only all'), False)}


BOW, ARROW = NUM.BOW, NUM.ARROW


def g_row(game, i): return game.rows('weapon')[i]                          # the empty hand of the fifth game is its first weapon


def joined(answers):
    """The blows of both hands as one answer."""
    kinds = [k for _d, k, _n in answers]; return sum(d for d, _k, _n in answers), 1 if 1 in kinds else 0 if 0 in kinds else kinds[0], sum(n for _d, _k, n in answers), []


def landed(ask, d, what, kinds):
    got = [k for c, k in zip(what, kinds) if ask(d, c) == 0]; return (0 if got else 2), len(got), got


def trimmed_6(x): (damage, kind, came, laid), _also = x; return damage, kind, came, laid


Told = collections.namedtuple('Told', 'least mean most hit critical blows laid')


def tried(act, tries=2000, seed=0):
    """An act asked many times: least, mean and most damage (or healing), how often it strikes and how often critically (of 1), how many blows land, {condition: how often it is laid}."""
    d = Reals(seed); random.Random.seed(d, seed); amounts, hit, hard, blows, laid = [], 0, 0, 0, collections.Counter()
    for _ in range(tries):
        x = (tuple(act(d)) + (0, []))[:4]; amounts.append(x[0]); hit += x[1] not in (2, 3); hard += x[1] == 1; blows += x[2] if isinstance(x[2], int) else 0; laid.update(set(x[3] if isinstance(x[3], list) else ()))
    return Told(min(amounts), sum(amounts) / tries, max(amounts), hit / tries, hard / tries, blows / tries, {k: v / tries for k, v in laid.items()})


def find(names, text):
    """The number behind a name or a number typed: the same, else the first that begins so."""
    if text.isdigit() and int(text) in names: return int(text)
    low = text.lower(); return next((i for i, x in names.items() if x.lower() == low), None) or next((i for i, x in names.items() if x.lower().startswith(low)), None) or sys.exit('nothing here is called %r' % text)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game')
    for x in ('--who', '--foe', '--right', '--left', '--spell', '--job'): a.add_argument(x)
    a.add_argument('--level', type=int); a.add_argument('--job-level', type=int, default=1); a.add_argument('--skill', type=int, default=1); a.add_argument('--wear', nargs='*', default=[]); a.add_argument('--rear', action='store_true')
    for x in ('--people', '--foes', '--weapons', '--armor', '--spells'): a.add_argument(x, action='store_true')
    q = a.parse_args(); c = Calc(pr_game.Game(q.game))
    for asked, names in ((q.people, lambda: c.people), (q.foes, lambda: c.named('monster')), (q.weapons, lambda: c.named('weapon')), (q.armor, lambda: c.named('armor')), (q.spells, lambda: {i: x for i, (x, _f) in c.spells().items()})):
        if asked: print('\n'.join('%5d  %s' % x for x in names().items())); return 0
    hand = lambda x: None if not x else ('weapon', find(c.named('weapon'), x)) if any(n.lower().startswith(x.lower()) for n in c.named('weapon').values()) else ('armor', find(c.named('armor'), x))
    m = c.member(find(c.people, q.who or next(iter(c.people.values()))), q.level, find(c.jobs, q.job) if q.job else None, right=hand(q.right), left=hand(q.left), wear=[find(c.named('armor'), x) for x in q.wear], rear=q.rear, skill=q.skill, **{'job level': q.job_level}); t = c.foe(find(c.named('monster'), q.foe or '1'))
    print('%s, level %d: ' % (c.people[m['who']], m['level']) + ', '.join('%s %s' % (k, v) for k, v in c.sheet(m).items() if isinstance(v, (int, float)) and not isinstance(v, bool)))
    say = lambda what, x: print('%-34s %d to %d, %.1f in the mean; strikes %.1f %%, critical %.1f %%, %.2f blows' % (what, x.least, x.most, x.mean, 100 * x.hit, 100 * x.critical, x.blows) + ''.join('; lays %s %.1f %%' % (k, 100 * v) for k, v in x.laid.items()))
    name = c.title('monster', t['number']); say('attacks %s (HP %d)' % (name, t['hp']), tried(c.blow(m, t))); say('%s attacks' % name, tried(c.struck(t, m)))
    left = c.leaves(t['number']); print('%-34s %s' % ('%s leaves' % name, ', '.join('%s%s %.1f %%' % (c.title('content', i), ' x %d' % n if n > 1 else '', 100 * v) for (i, n), v in left.items()) or 'nothing'))
    if q.spell: i = find({i: x for i, (x, _f) in c.spells().items()}, q.spell); say('casts ' + c.title('ability', i), tried(c.cast(m, i, t)))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: sys.exit(0)
