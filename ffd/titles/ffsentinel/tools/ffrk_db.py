#!/usr/bin/env python3
"""Final Fantasy Record Keeper: the database, as far as the server's answers that the app kept hold it. Read-only, stdlib only.

  python3 -B tools/ffrk_db.py DUMP [--check]                  tables and their rows; --check: every link leads to a row or is counted
  python3 -B tools/ffrk_db.py DUMP --table NAME [--match RE]  rows as lines
  python3 -B tools/ffrk_db.py DUMP --hero NAME                a hero with stats, what it may use, Soul Breaks and materia
  python3 -B tools/ffrk_db.py DUMP --out DIR                  every table as JSON (DIR should be below local/)

DUMP is what ffrk_cache.py takes (the app's folder or a packed archive) or a folder that `ffrk_cache.py DUMP --replies DIR` wrote.

The answers belong to one account, so they show what that account had: 247 heroes, but only its own equipment and Soul Breaks. Fields
of the account (levels, locks, dates, who carries what, numbers of users) are left out. Hidden numbers of abilities are not in them:
an ability or Soul Break is a name, a picture and a text here; its factors came only with a fight.
"""
import argparse, collections, json, os, re, sys
import ffrk_cache

SERIES = {101001: 'FF I', 102001: 'FF II', 103001: 'FF III', 104001: 'FF IV', 105001: 'FF V', 106001: 'FF VI', 107001: 'FF VII', 108001: 'FF VIII', 109001: 'FF IX', 110001: 'FF X', 111001: 'FF XI', 112001: 'FF XII', 113001: 'FF XIII', 114001: 'FF XIV',
          115001: 'FF XV', 150001: 'FF Tactics', 160001: 'FF Type-0', 170001: 'Kingdom Hearts', 190001: 'FF Gaiden', 200001: 'Core'}
# table: (list in an answer, key, what belongs to the account or repeats another table)
TABLES = {
    'heroes': ('buddies', 'buddy_id', r'^(id|exp|level|created_at|.*_\d+_id|weapon_id|armor_id|accessory_id|row|is_.*|record_tear.*|magia_.*|buddy_sacred.*|sphere_skill.*|dress_record.*|can_equip.*|allowed_soul.*|record_materia_step|series_.*(?<!series_id)|sp_.*|role_type|level_max|evolution_num|user_.*)$'),
    'soul_breaks': ('soul_strikes', 'id', r'^(created_at|is_.*|has_.*|recommend.*|.*usable_num|disabled.*|allowed_buddy_(image|name_image|series).*|soul_strike_category_name|thesaurus.*|disp_name|consume_ss_gauge)$'),
    'legend_materia': ('legend_materias', 'id', r'^(recommend.*|command_icon.*|buddy_name|disp_name|has_.*|created_at)$'),
    'record_materia': ('record_materias', 'record_materia_id', r'^(id|is_.*|created_at|buddy_(image|series|name).*|command.*|disp_.*|step|user_.*)$'),
    'abilities': ('abilities', 'ability_id', r'^(id|created_at|num|is_.*|user_.*|remaining.*|next_grade|grade|disp_name|command.*|sale.*|.*grade.*|arg.*num)$'),
    'equipment': ('equipments', 'equipment_id', r'^(id|exp|level|created_at|is_(?!weapon|armor|accessory|buddy_sacred).*|has_.*|can_.*|hammering.*|sp_.*|additional.*|user_.*|rarity|evolution_num|evol.*|required.*|.*(?<!_min)(?<!_max)_num|thumbnail.*|detail.*|atk|def|matk|mdef|mnd|acc|eva|hp|max_level|level_max|series_(acc|atk|def|eva|hp|m).*|sale.*)$'),
    'magicite': ('beasts', 'beast_id', r'^(id|exp|level|created_at|is_locked|can_.*|equip_can.*|user_.*|sp_.*|.*_exp_inherit.*|inheritable.*|level_to.*|evolution_num|max_level|required.*|skills|hp|atk|def|matk|mdef|mnd|spd|critical|rarity|passive_skill_master.*|small_.*)$'),
    'historia_crystals': ('historia_crystals', 'id', r'^(exp|level|user_.*|can_.*|link_num|evolution_num|max_level|required.*|small_.*|.*running.*|synchronization_num|historia_materia_master.*|hp|atk|def|matk|mdef|mnd|spd|rarity)$'),
    'historia_materia': ('historia_materias', 'id', r'^(disp_name|small_.*)$'),
    'soul_break_effects': ('choren_effect_collection', 'id', r'^$'),
    'memory_crystals': ('memory_crystals', 'memory_crystal_id', r'^(created_at|buddy_name)$'),
    'dungeons': ('dungeons', 'id', r'^(is_.*|user_.*|remaining.*|progress_map.*|has_.*|button.*|.*_at|battle_ticket.*|prizes)$'),
    'outfits': ('dress_records', 'dress_record_id', r'^(disp_name)$'),
    'motes': ('sphere_materials', 'id', r'^(num|created_at)$'),
    'growth_eggs': ('grow_eggs', 'id', r'^(num|created_at)$'),
    'functions': ('access_controls', 'id', r'^(is_unlocked)$')}


def answers(path):
    """[(address, value)] of the kept answers in JSON, cleaned of tokens and users."""
    if isinstance(path, ffrk_cache.Dump): return [(k, ffrk_cache.clean(json.loads(b))) for k, b in path.replies() if b[:1] == b'{']
    if os.path.isdir(path) and not any(os.path.isdir(os.path.join(p, 'cache', 'ddb_cache')) for p, _, _ in os.walk(path)):
        return [(f, ffrk_cache.clean(json.load(open(os.path.join(path, f), encoding='utf-8')))) for f in sorted(os.listdir(path)) if f.endswith('.json')]
    return [(k, ffrk_cache.clean(json.loads(b))) for k, b in ffrk_cache.Dump(path).replies() if b[:1] == b'{']


def tips(html):
    """The advice on a boss, which is a page: [{name, elements, breaks, immune}] with what is not the normal case."""
    out = []
    for part in re.split(r'<div class="s-tip-battle-title[^>]*>', html)[1:]:
        r = {'name': part.split('<')[0].strip(), 'elements': {}, 'breaks': {}, 'immune': []}
        for e, how in re.findall(r'p-icon-(\w+) img-rep[^>]*></div>\s*<div class="p-text-(\w+)', part):
            if how != 'none': r['elements'][{'thunder': 'lightning', 'soil': 'earth', 'darkness': 'dark'}.get(e, e)] = {'weak': 'weak', 'half': 'resists', 'void': 'nullifies', 'absorption': 'absorbs'}[how]
        r['breaks'] = {'mind' if a == 'spt' else a: int(n) for a, n in re.findall(r'p-text-(\w+) img-rep mlr-a"></div>\s*</div>\s*<div[^>]*><div class="p-text-lv-(\d+)', part)}
        r['immune'] = [x.strip() for x in re.findall(r'<span class="c-text-color-disable[^>]*>([^<]*)<', part)]; r['open to'] = [x.strip() for x in re.findall(r'<span>([^<]*)<', part)]; out.append(r)
    return out


class Database:
    def __init__(self, path):
        self.answers = answers(path); self.rows = {}; self.full = {}
        for t, (name, key, drop) in TABLES.items():
            r = {}; drop = re.compile(drop)
            for x in self.lists(name):
                if isinstance(x, dict) and key in x: self.full.setdefault((t, int(x[key])), x); r.setdefault(int(x[key]), {k: v for k, v in x.items() if not drop.match(k)})
            if r: self.rows[t] = dict(sorted(r.items()))
        skills = {}; passive = {}
        for x in self.lists('beasts'):
            for s in x.get('skills') or []: skills[int(s['id'])] = {k: v for k, v in s.items() if not k.startswith(('is_', 'image', 'disp')) and v != 0}
        self.rows['magicite_passives'] = dict(sorted(skills.items()))
        for x in self.lists('dungeons'):
            for c in x.get('captures') or []:
                for r in tips((c.get('tip_battle') or {}).get('html_content', '')): passive[len(passive)] = {'dungeon': x['id'], 'enemy_id': int(c['enemy_id']), **r}
        if passive: self.rows['bosses'] = passive
        h = self.rows.get('heroes', {}).get(10000200)
        if h: h['name'] = 'Tyro'                                       # the player gives this one a name of their own

    def lists(self, name):
        for _, a in self.answers:
            v = a.get(name) if isinstance(a, dict) else None
            if v: yield from (v.values() if isinstance(v, dict) else v)

    def curves(self):
        """{name: {id: {level: exp}}} of the tables of experience."""
        out = {}
        for k, a in self.answers:
            for n in ('level_to_exp_map', 'beast_inheritance_level_map'):
                if n in a: out[re.sub(r'__?\w*$', '', k.split('?')[0].replace('/', '_')) or k] = a[n]
        return out

    def shows(self):
        """{folder below ability/: [(table, id)]}: which show belongs to a Soul Break or an ability."""
        out = collections.defaultdict(list)
        for t, k in (('soul_breaks', 'ability_animation_id'), ('abilities', 'animation_id')):
            for i, x in self.rows.get(t, {}).items():
                if str(x.get(k) or 0) != '0': out[int(x[k])].append((t, i))
        return dict(out)

    def hero(self, name):
        n = name.lower(); return next(((i, h) for i, h in self.rows['heroes'].items() if h['name'].lower() == n), None) or next(((i, h) for i, h in self.rows['heroes'].items() if n in h['name'].lower()), None)

    def checks(self):
        """[(what, good, all)]"""
        R = self.rows; H = R['heroes']; out = []
        out.append(('Soul Breaks whose hero is known', sum(s['allowed_buddy_id'] in H or not s['allowed_buddy_id'] for s in R['soul_breaks'].values()), len(R['soul_breaks'])))
        out.append(('Legend Materia whose hero is known', sum(s['buddy_id'] in H for s in R['legend_materia'].values()), len(R['legend_materia'])))
        e = [x for x in R['equipment'].values() if x.get('soul_strike_id')]; out.append(('equipment whose Soul Break is known', sum(x['soul_strike_id'] in R['soul_breaks'] for x in e), len(e)))
        e = [x for x in R['equipment'].values() if x.get('legend_materia_id')]; out.append(('equipment whose Legend Materia is known', sum(x['legend_materia_id'] in R['legend_materia'] for x in e), len(e)))
        out.append(('memory crystals whose hero is known', sum(x['buddy_id'] in H for x in R['memory_crystals'].values()), len(R['memory_crystals'])))
        return out


def line(i, r): return '%s %s' % (i, '; '.join('%s %s' % (k, json.dumps(v, ensure_ascii=False) if isinstance(v, (dict, list)) else v) for k, v in r.items() if v not in ('', None, 0, [], {}) and 'image' not in k))


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('dump'); A.add_argument('--check', action='store_true'); A.add_argument('--table'); A.add_argument('--match'); A.add_argument('--hero'); A.add_argument('--out')
    O = A.parse_args(); D = Database(O.dump)
    if O.table:
        for i, r in D.rows[O.table].items():
            l = line(i, r)
            if not O.match or re.search(O.match, l, re.I): print(l)
    elif O.hero:
        i, h = D.hero(O.hero); print('%s, %s, %s' % (h['name'], SERIES.get(h['series_id'], h['series_id']), h.get('job_name') or '')); print(h['description']); print('  '.join('%s %s' % (k.upper(), h[k]) for k in ('hp', 'atk', 'def', 'matk', 'mdef', 'mnd', 'spd') if k in h))
        print('abilities: ' + ', '.join('%s %s' % (c['name'], c['rarity']) for c in h['ability_category'].values()))
        for t, k in (('soul_breaks', 'allowed_buddy_id'), ('legend_materia', 'buddy_id'), ('record_materia', 'buddy_id')):
            for j, s in D.rows[t].items():
                if s.get(k) == i: print('%s %s %s: %s' % (t[:-1] if t[-1] == 's' else t, j, s['name'], s['description']))
    elif O.out:
        for t, r in D.rows.items(): ffrk_cache.write(os.path.join(O.out, t + '.json'), json.dumps(r, ensure_ascii=False, indent=1))
        ffrk_cache.write(os.path.join(O.out, 'experience.json'), json.dumps(D.curves()))
    else:
        for t, r in D.rows.items(): print('%-20s %5d' % (t, len(r)))
        if O.check:
            for w, g, n in D.checks(): print('%-45s %d of %d' % (w, g, n))


if __name__ == '__main__': main()
