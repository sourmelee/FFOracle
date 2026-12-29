#!/usr/bin/env python3
"""Final Fantasy IV: the Super Famicom game beside its 3D remake (DS cartridge, USA).

  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --check       the pairs of numbers hold, and what of the old game the new one kept
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list monsters   level, HP, experience, gil, weak points, race, both sides
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list things     price, attack or defence, evasion, who may use it
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list spells     power, MP, what it lays
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list members    five stats and HP at levels, and when each spell is learned
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list boxes      what lies in chests, place by place
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list shops      what is sold, place by place
  python3 tools/ff4_editions.py GAME.sfc REMAKE.nds --list battles    the monsters one meets by chance, place by place
      --place d06      only one place        --only-changed      leave out the lines that are equal

GAME is any of the four cartridges (Japan, Easy Type, USA 1.0 and rev 1); numbers of --check are those of the Japanese one. Numbers of one game become numbers of
the other by data/ff4_editions.json, which holds numbers only; every name printed comes from the owner's remake. Read-only. Evidence: docs/games/ff4-editions.md.
"""
import argparse
import collections
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_nds
import ff4_nds_maps
import ff4_rom

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff4_editions.json')
STATS = ('strength', 'stamina', 'speed', 'intellect', 'spirit')                                # the remake's names; the cartridge says strength, vitality, agility, wisdom, will
OLD_STATS = ('strength', 'vitality', 'agility', 'wisdom', 'will')
LEVELS = (10, 20, 30, 40, 50, 60, 70)
LOWER = 256                                                                                   # maps from 256 on, and what they number, belong to the underworld and the moon


def numbers(text):
    out = []
    for part in text.split(','):
        a, _, b = part.partition('-'); out += range(int(a), int(b or a) + 1)
    return out


with open(DATA, encoding='utf-8') as _f: PAIRS = json.load(_f)
MONSTER, THING, SPELL, MEMBER = (PAIRS[k]['to'] for k in ('monsters', 'things', 'spells', 'members'))     # number of the cartridge -> of the remake, or None
ELEMENT, KIND, CONDITION = ({int(k): v for k, v in PAIRS[n]['to'].items()} for n in ('elements', 'kinds', 'conditions'))
PLACES = {k: numbers(v) for k, v in PAIRS['places']['of'].items()}


def partner(table, number):
    """The remake's number of a monster, thing or spell of the cartridge; one without a partner is its own number, negative (0 is -1000)."""
    return table[number] if number < len(table) and table[number] is not None else -(number or 1000)


def carried(bits, table):
    """A set of the cartridge's bits in those of the remake (``table``: ELEMENT, KIND, CONDITION)."""
    return sum({1 << new for old, new in table.items() if bits >> old & 1})


class Old:
    """The cartridge, everything in the numbers of the remake."""
    def __init__(self, rom):
        self.rom = rom if isinstance(rom, ff4_rom.Rom) else ff4_rom.Rom(rom)

    def effect(self, row):
        """(elements, conditions) of a row of weapons, armour or spells."""
        n = row['element_status']
        if n == 0x7F: return 0, 0
        p = self.rom.table('element_status')[0] + 3 * n
        return carried(self.rom.b[p], ELEMENT), carried(self.rom.u(p + 1), CONDITION)

    def users(self, i):
        """The members of the remake that may use a weapon (0 to 96) or a piece of armour (97 to 175)."""
        w = self.rom.fields('weapons', i) if i < 97 else self.rom.fields('armour', i - 97)
        jobs = self.rom.fields('equip_sets', w['who'])['jobs']
        return {JOBS[k] for k in range(16) if jobs >> k & 1 and k in JOBS}

    def monsters_of(self, formation):
        f = self.rom.fields('formations', formation)
        return {partner(MONSTER, f[k]) for k, n in (('monster_a', f['counts'] >> 6), ('monster_b', f['counts'] >> 4 & 3), ('monster_c', f['counts'] >> 2 & 3)) if n and f[k] != 255}

    def boxes(self):
        """{place: Counter of what lies in its chests: numbers of things, or 'N gil'}"""
        out = {}
        for code, maps in PLACES.items():
            found = [p for m in maps for p in self.rom.points(m) if p['kind'] == 'treasure']
            if found: out[code] = collections.Counter(partner(THING, p['item']) if 'item' in p else '%d gil' % p['gil'] for p in found)
        return out

    def shops(self):
        """{place: what its shops sell}: the command ED of the scripts that a map's people and points start."""
        out = collections.defaultdict(set)
        for code, maps in PLACES.items():
            for m in maps:
                rows = [r for p in self.rom.people(m) for r in self.rom.talk(p['person'])[0]] + [r for p in self.rom.points(m) if p['kind'] == 'event' for r in self.rom.point(p['event'])]
                for script in {r[2] for r in rows}:
                    for _p, raw in self.rom.script_bytes(self.rom.script_at(script))[0]:
                        for shop in self._shops(raw):
                            out[code] |= {partner(THING, x) for x in self.rom.row('shops', shop) if x != 0xFF}
        return dict(out)

    def _shops(self, raw):
        """Shops named by a command or by the block that a command repeats (EB)."""
        at = 0
        while at < len(raw):
            if raw[at] == 0xEB: at += 3; continue
            if raw[at] == 0xED: yield raw[at + 1]
            at += self.rom.command_length(raw, at)

    def battles(self):
        """{place: the monsters of battles met by chance}. f00 to f02 are the worlds."""
        out, r = collections.defaultdict(set), self.rom
        for code, maps in PLACES.items():
            for m in maps:
                if r.row('encounter_rate_maps', m)[0]:
                    for f in r.row('encounter_groups', r.row('encounter_group_maps', m)[0]): out[code] |= self.monsters_of(f + (LOWER if m >= LOWER else 0))
        for world, table in enumerate(('encounter_group_overworld', 'encounter_group_underworld', 'encounter_group_moon')):
            for i in range(r.table(table)[2]):
                if world == 0 and not r.row('encounter_rate_overworld', i)[0]: continue
                for f in r.row('encounter_groups_world', r.row(table, i)[0]): out['f0%d' % world] |= self.monsters_of(f + (LOWER if world else 0))
        return dict(out)

    def members(self):
        """{member of the remake: (first level, {level: (five stats, HP)})} for the persons that grow, up to level 70; the first line a person has is where he joins."""
        out = {}
        for i in range(self.rom.table('members')[2]):
            row = self.rom.fields('members', i); who = MEMBER[row['id'] - 1]
            if row['id'] > self.rom.table('growth')[2] or who in out: continue
            stats, hp, rows = {k: row[k] for k in OLD_STATS}, row['max_hp'], {row['level']: ([row[k] for k in OLD_STATS], row['max_hp'])}
            for level, gains, more, _mp, _exp in self.rom.growth(row['id'] - 1)[0]:
                if level <= row['level']: continue
                for k, n in gains.items(): stats[k] = min(stats[k] + n, 99)
                hp += more; rows[level] = ([stats[k] for k in OLD_STATS], hp)
            out[who] = row['level'], rows
        return out


    def learned(self):
        """{member of the remake: {spell: level}}; 1 for the spells a member has when he joins, as in the remake."""
        out = collections.defaultdict(dict)
        for i in range(min(self.rom.table('spell_lists')[2], len(JOBS))):
            row = self.rom.fields('spell_lists', i)
            for k in ('white', 'black', 'summon'):
                if row[k] != 0xFF:
                    for level, spell in [(1, x) for x in self.rom.starts_with(row[k])] + self.rom.learned(row[k]): out[JOBS[i]].setdefault(partner(SPELL, spell), level)
        return dict(out)


#: bits of the cartridge's jobs -> members of the remake (Rydia as a child and grown are two jobs)
JOBS = {0: 0, 1: 2, 2: 4, 3: 6, 4: 9, 5: 3, 6: 10, 7: 8, 8: 7, 9: 1, 10: 11, 11: 5, 12: 12, 13: 13}


class New:
    """The remake, read by place."""
    def __init__(self, maps):
        self.maps, self.game = maps, maps.game
        self.parties = {n: set(monsters) for n, monsters, _row in self.game.parties()}

    def place(self, code):
        """The name shown in a place."""
        seen = [' '.join((self.maps.place(n)[0] or '').split()) for n in self.maps.names() if n.startswith(code)]
        return next((s for s in seen if s), {'f00': 'the world', 'f01': 'the underworld', 'f02': 'the moon'}.get(code, ''))

    def boxes(self):
        out = collections.defaultdict(collections.Counter)
        for name, _who, what, gil, _flag, _battle in self.maps.boxes(): out[name[:3]]['%d gil' % what if gil else what] += 1
        return dict(out)

    def shops(self):
        out, shops = collections.defaultdict(set), self.game.shops()
        for name, _op, _p, words in self.maps.every('shop'): out[name[:3]] |= set(shops[words[0]][1])
        return dict(out)

    def battles(self):
        out = collections.defaultdict(set)
        squares = ['f%02d_%x%x' % (w, i // self.maps.world(w)[1], i % self.maps.world(w)[1]) for w in (0, 1, 2) for i in range(self.maps.world(w)[0] * self.maps.world(w)[1])]
        for name in [n for n in self.maps.names() if n[0] in 'dt'] + squares:
            p, ground = self.maps.parameters(name), self.maps.ground(name)
            if not p or not ground: continue
            zones = {s['zone'] for s in map(ground.says, ground.kinds) if s['floor']}
            for b in {b for z in zones for b in p['battles'][z]} | {p['rare']}: out[name[:3]] |= self.parties.get(b, set())
        return {k: v for k, v in out.items() if v}

    def members(self):
        """{member: [(five stats, HP in the mean) for every level from 1 on]}"""
        out = {}
        for who in sorted(set(MEMBER)):
            hp, out[who] = 0, []
            for r in self.game.table('growth_%02d' % who):
                hp += r['hp_least'] + r['hp_most']; out[who].append(([r[k] for k in STATS], (hp + 1) // 2))
        return out

    def learned(self):
        """{member: {spell or ability: level}}"""
        return {who: {r['ability']: r['level'] for r in self.game.table('learn_%02d' % who)} for who in sorted(set(MEMBER)) if 'learn_%02d' % who in self.game.schema['tables']}


class Editions:
    """Both side by side; a pair is always (cartridge, remake)."""
    def __init__(self, old, new):
        """``old`` a file or a ff4_rom.Rom, ``new`` a file or a ff4_nds_maps.Maps."""
        self.old, self.new = Old(old), New(new if isinstance(new, ff4_nds_maps.Maps) else ff4_nds_maps.Maps(ff4_nds.Game(new)))
        self.rom, self.game = self.old.rom, self.new.game
        self.names, self.monster_names = self.game.names(), self.game.monster_names()
        self.new_monsters = {r['number']: r for r in self.game.table('monster_parameter')}
        self.new_things = {r['number']: dict(r, table=t) for t in ('rare_items', 'items', 'armour', 'weapons') for r in self.game.table(t)}
        self.new_spells = {r['number']: r for r in self.game.table('magic_parameter')}

    def name(self, number): return self.names.get(number) or ('none %d' % -number if number < 0 else str(number))

    def monsters(self):
        """[{'old', 'new', 'name', 'level', 'hp', 'exp', 'gil', 'weak', 'kind'}]; level to kind are pairs."""
        out = []
        for i, n in enumerate(MONSTER):
            if n is None: continue
            a, b = self.rom.monster(i), self.new_monsters[n]
            out.append({'old': i, 'new': n, 'name': self.monster_names[n], 'level': (a['level'], b['level']), 'hp': (a['hp'], b['hp']), 'exp': (a['exp'], b['experience']), 'gil': (a['gil'], b['gil']),
                        'weak': (carried(a['weak'], ELEMENT), b['weak']), 'kind': (carried(a['race'], KIND), b['kind'])})
        return out

    def things(self):
        """[{'old', 'new', 'name', 'price', 'power', 'hit', 'magic', 'users'}]: power is attack or defence, hit is hit or evasion, magic is magic defence; None where a side has none."""
        out = []
        for i, n in enumerate(THING):
            if n is None: continue
            b, gear = self.new_things[n], i < 176
            w = self.rom.fields('weapons', i) if i < 97 else self.rom.fields('armour', i - 97) if gear else None
            weapon = i < 97
            out.append({'old': i, 'new': n, 'name': self.name(n), 'price': (self.rom.price(i), b.get('price')),
                        'power': (w['attack'] if weapon else w['defence'], b['attack'] if weapon else b['defense']) if gear else (None, None),
                        'hit': (w['hit'] if weapon else w['evasion'], b['hit'] if weapon else b['evasion']) if gear else (None, None),
                        'magic': (w['magic_defence'], b['magic_defense']) if gear and not weapon else (None, None),
                        'users': (self.old.users(i), {k for k in range(14) if b['who'] >> k & 1}) if gear else (set(), set())})
        return out

    def spells(self):
        """[{'old', 'new', 'name', 'power', 'cost', 'lays'}] for spells, summons and what monsters do; lays: conditions."""
        out = []
        for i, n in enumerate(SPELL):
            b = self.new_spells.get(n)
            if n is None or b is None: continue
            a = self.rom.fields('spells', i); element, laid = self.old.effect(a)
            out.append({'old': i, 'new': n, 'name': self.name(n), 'power': (a['power'], b['power']), 'cost': (a['mp'], b['cost']), 'lays': (laid, b['condition'] | b['condition_high'] << 32), 'element': (element, b['element'])})
        return out

    def members(self):
        """[(member, [(level, cartridge's five stats, remake's, cartridge's HP, remake's in the mean)])] at LEVELS."""
        out, new = [], self.new.members()
        for who, (first, rows) in sorted(self.old.members().items()):
            levels = [x for x in [first] + [x for x in LEVELS if x > first] if x in rows]
            out.append((who, [(level, rows[level][0], new[who][level - 1][0], rows[level][1], new[who][level - 1][1]) for level in levels]))
        return out

    def learned(self):
        """{member: {spell of the remake: (level in the cartridge or None, level in the remake or None)}} for the spells that both games know."""
        known, new, out = {n for n in SPELL if n}, self.new.learned(), {}
        for who, old in self.old.learned().items():
            now = {n: level for n, level in new.get(who, {}).items() if n in known}
            out[who] = {n: (old.get(n), now.get(n)) for n in sorted(set(old) | set(now))}
        return out

    def by_place(self, what):
        """{place: (cartridge, remake)} of 'boxes' (Counters), 'shops' or 'battles' (sets)."""
        a, b = getattr(self.old, what)(), getattr(self.new, what)(); empty = collections.Counter if what == 'boxes' else set
        return {c: (a.get(c, empty()), b.get(c, empty())) for c in sorted(set(a) | set(b)) if a.get(c) or b.get(c)}


def lines(e, what, place=None, changed=False):
    """The rows of one list as text."""
    g = e.game
    def pair(p): return '%s' % p[0] if p[0] == p[1] else '%s > %s' % p
    def some(counted): return ', '.join('%s%s' % (e.name(k) if not isinstance(k, str) else k, ' x%d' % n if n > 1 else '') for k, n in sorted(counted.items(), key=lambda kv: str(kv[0]))) or '-'
    def bits(f): return lambda v: ', '.join(f(v)) or '-'
    def who(p): return '' if p[0] == p[1] else '; also %s; no longer %s' % tuple(', '.join(g.schema['characters'][k] for k in sorted(x)) or '-' for x in (p[1] - p[0], p[0] - p[1]))
    if what == 'monsters':
        for m in e.monsters():
            if not changed or any(m[k][0] != m[k][1] for k in ('level', 'hp', 'exp', 'gil', 'weak')):
                yield '%3d %3d  %-20s level %s, HP %s, exp %s, gil %s, weak to %s, kind %s' % (m['old'], m['new'], m['name'], *(pair(m[k]) for k in ('level', 'hp', 'exp', 'gil')), pair(tuple(map(bits(g.elements), m['weak']))), pair(tuple(map(bits(g.kinds), m['kind']))))
    elif what == 'things':
        for t in e.things():
            if changed and all(t[k][0] == t[k][1] for k in ('price', 'power', 'hit', 'magic', 'users')): continue
            yield '%3d %4d  %-18s %s%s' % (t['old'], t['new'], t['name'], ', '.join('%s %s' % (k, pair(t[k])) for k in ('price', 'power', 'hit', 'magic') if t[k][0] is not None), who(t['users']))
    elif what == 'spells':
        for t in e.spells():
            if changed and all(t[k][0] == t[k][1] for k in ('power', 'cost', 'lays')): continue
            yield '%3d %4d  %-18s power %s, MP %s, element %s, lays %s' % (t['old'], t['new'], t['name'], pair(t['power']), pair(t['cost']), pair(tuple(map(bits(g.elements), t['element']))), pair(tuple(bits(lambda v: g.conditions(v & 0xFFFFFFFF, v >> 32))(x) for x in t['lays'])))
    elif what == 'members':
        learned = e.learned()
        for member, rows in e.members():
            yield g.schema['characters'][member]
            for level, a, b, hp, now in rows: yield '  level %2d  %s > %s   HP %d > %d' % (level, ' '.join('%2d' % x for x in a), ' '.join('%2d' % x for x in b), hp, now)
            if member in learned: yield '  learns ' + ', '.join('%s %s' % (e.name(n), pair(tuple('-' if x is None else x for x in p))) for n, p in learned[member].items() if not changed or p[0] != p[1])
    else:
        for code, (a, b) in e.by_place(what).items():
            if place and code != place or (changed and a == b) or not (a or b): continue
            if what == 'battles': a, b = ({e.monster_names.get(k, 'none %d' % -k) for k in x} for x in (a, b))
            a, b = collections.Counter(a), collections.Counter(b)
            yield '%s %s: %d of %d and %d' % (code, e.new.place(code), sum((a & b).values()), sum(a.values()), sum(b.values()))
            if a - b: yield '    only in the cartridge: ' + some(a - b)
            if b - a: yield '    only in the remake: ' + some(b - a)


def checks(e):
    """[(what, what was read, what is expected of the Japanese cartridge and the American remake)]"""
    m, t, s, r = e.monsters(), e.things(), e.spells(), e.rom; out = []; add = lambda *x: out.append(x)
    pairs, things, deeds = ([x for x in table if x is not None] for table in (MONSTER, THING, SPELL))
    add('monsters, things, spells and deeds with a partner; no two share one', (len(pairs), len(set(pairs)), len(things), len(set(things)), len(deeds), len(set(deeds))), (211, 211, 247, 247, 139, 139))
    add('every partner is a row of the remake', (set(pairs) <= set(e.new_monsters), set(things) <= set(e.new_things), set(deeds) <= set(e.names)), (True, True, True))
    kind = lambda i: 'weapons' if i < 97 else 'armour' if i < 176 else 'things'
    add('a weapon is a weapon and what is worn is worn', sorted({(kind(i), e.new_things[n]['table']) for i, n in enumerate(THING) if n is not None}), [('armour', 'armour'), ('things', 'items'), ('things', 'rare_items'), ('weapons', 'weapons')])
    raced = [x['kind'] for x in m if x['kind'][0]]
    add('monsters whose race in the cartridge is among their kinds in the remake, of those that have one', (sum(a & b == a for a, b in raced), len(raced)), (87, 88))
    weak = [x['weak'] for x in m if x['weak'][0] or x['weak'][1]]
    add('weak to the same elements, of those weak to any in either', (sum(a == b for a, b in weak), len(weak)), (45, 123))
    add('HP the same; twice as much', (sum(x['hp'][0] == x['hp'][1] for x in m), sum(2 * x['hp'][0] == x['hp'][1] for x in m)), (34, 29))
    gear, arms = [x for x in t if x['old'] >= 97 and x['power'][0] is not None], [x for x in t if x['old'] < 97]
    add('armour with the same defence, evasion and magic defence, of all', (sum(all(x[k][0] == x[k][1] for k in ('power', 'hit', 'magic')) for x in gear), len(gear)), (72, 79))
    add('weapons with the same attack, of all; with the same chance to hit', (sum(x['power'][0] == x['power'][1] for x in arms), len(arms), sum(x['hit'][0] == x['hit'][1] for x in arms)), (34, 92, 8))
    add('weapons and armour for the same members, of all', (sum(x['users'][0] == x['users'][1] for x in arms + gear), len(arms + gear)), (122, 171))
    add('prices the same, of those that have one in both', (sum(x['price'][0] == x['price'][1] for x in t if x['price'][1] is not None), sum(x['price'][1] is not None for x in t)), (93, 229))
    own = [x for x in s if x['old'] < 72]
    add('spells that cost the same, of 71 the cartridge has', (sum(x['cost'][0] == x['cost'][1] for x in own), len(own)), (26, 71))
    laid = [x['lays'] for x in s if x['old'] >= 97 and x['lays'][0]]
    add('deeds of monsters that lay the same conditions, of those that lay any', (sum(a == b for a, b in laid), len(laid)), (14, 21))
    met = {k for f in range(512) for k in (r.fields('formations', f)[c] for c in ('monster_a', 'monster_b', 'monster_c')) if k != 255}
    add('monsters without a partner that stand in a formation', sorted(i for i, n in enumerate(MONSTER) if n is None and i in met), [176, 193, 194, 196, 207, 208, 209, 214, 215, 216, 217, 218])
    for what, words in (('boxes', 'boxes that hold the same in the same place, of the cartridge and of the remake'), ('shops', 'goods sold in the same place, of each'), ('battles', 'monsters met by chance in the same place, of each')):
        both = e.by_place(what); size = (lambda x: sum(x.values())) if what == 'boxes' else len
        add(words, tuple(sum(map(size, y)) for y in ([a & b for a, b in both.values()], [a for a, _b in both.values()], [b for _a, b in both.values()])), {'boxes': (364, 403, 428), 'shops': (183, 227, 242), 'battles': (199, 221, 224)}[what])
    last = {who: rows[-1] for who, rows in e.members()}
    add('members at level 70 with the same five stats, of 13', (sum(a == b for _l, a, b, *_ in last.values()), len(last)), (3, 13))
    learned = [p for lists in e.learned().values() for p in lists.values() if None not in p]
    add('spells learned at the same level by the same member, of those that both games teach by level', (sum(a == b for a, b in learned), len(learned)), (123, 173))
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog=__doc__.split('\n', 2)[2], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('old'); p.add_argument('new'); p.add_argument('--check', action='store_true')
    p.add_argument('--list', choices=('monsters', 'things', 'spells', 'members', 'boxes', 'shops', 'battles')); p.add_argument('--place'); p.add_argument('--only-changed', action='store_true')
    a = p.parse_args(); e = Editions(a.old, a.new); bad = 0
    if a.check:
        for what, read, expected in checks(e):
            ok = expected is None or read == expected; bad += not ok; print('%-4s %s  %s' % ('ok' if ok else 'FAIL', read, what))
    if a.list:
        for line in lines(e, a.list, a.place, a.only_changed): print(line)
    if not (a.check or a.list): p.print_help()
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
