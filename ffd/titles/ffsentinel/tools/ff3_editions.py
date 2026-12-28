#!/usr/bin/env python3
"""Final Fantasy III: the Famicom game (Japan) beside its 3D remake (DS cartridge or PSP disc, USA).

  python3 tools/ff3_editions.py GAME.nes REMAKE --check       the pairs of numbers hold, and what of the old game the new one kept
  python3 tools/ff3_editions.py GAME.nes REMAKE --list monsters    level, HP, experience, gil, weak points, both sides
  python3 tools/ff3_editions.py GAME.nes REMAKE --list things      price, attack or defence, who may use it
  python3 tools/ff3_editions.py GAME.nes REMAKE --list spells      level, power, price, who may cast it
  python3 tools/ff3_editions.py GAME.nes REMAKE --list jobs        five stats and uses of magic at levels 1, 20, 50, 99
  python3 tools/ff3_editions.py GAME.nes REMAKE --list boxes       what lies in chests, pots and walls, place by place
  python3 tools/ff3_editions.py GAME.nes REMAKE --list shops       what is sold, place by place
  python3 tools/ff3_editions.py GAME.nes REMAKE --list battles     the monsters one meets by chance, place by place
      --place t01      only one place        --only-changed      leave out the lines that are equal

REMAKE is a .nds or .chd file. Numbers of one game become numbers of the other by data/ff3_editions.json, which holds numbers only; every name
printed comes from the owner's files (those of the remake). Read-only. Evidence and what was found: docs/games/ff3-editions.md.
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nds_maps
import ff3_nds_rules
import ff3_nes
import ff3_nes_media
import ff3_nes_rules

DATA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'data', 'ff3_editions.json')
STATS = ('strength', 'agility', 'vitality', 'intellect', 'mind')
LEVELS = (1, 20, 50, 99)
JOBS = ff3_nds_rules.JOBS
ELEMENTS = {0: 'undead', 2: 'drain', 3: 'lightning', 4: 'ice', 5: 'fire', 6: 'water', 7: 'earth', 8: 'light', 9: 'wind', 10: 'dark'}


def elements(bits): return ', '.join(v for k, v in ELEMENTS.items() if bits >> k & 1) or '-'


def numbers(text):
    out = []
    for part in text.split(','):
        a, _, b = part.partition('-'); out += range(int(a), int(b or a) + 1)
    return out


with open(DATA, encoding='utf-8') as _f: PAIRS = json.load(_f)
MONSTER, THING, JOB = (PAIRS[k]['to'] for k in ('monsters', 'things', 'jobs'))                # Famicom number -> number of the remake, or None
ELEMENT = {int(k): v for k, v in PAIRS['elements']['to'].items()}
PLACES = {k: numbers(v) for k, v in PAIRS['places']['of'].items()}
ARROWS = range(79, 87)


def partner(table, number):
    """The remake's number of a Famicom monster, thing or job (``table``: MONSTER, THING, JOB); one without a partner is its own number, negative."""
    return table[number] if table[number] is not None else -number


def carried(bits):
    """A Famicom byte of elements in the bits of the remake (its lowest, mending and draining, has no single partner)."""
    return sum(1 << new for old, new in ELEMENT.items() if bits >> old & 1)


class Old:
    """The Famicom game, everything in the numbers of the remake."""
    def __init__(self, rom):
        self.rom = rom if isinstance(rom, ff3_nes.Rom) else ff3_nes.Rom(rom)
        self.maps, self.people = ff3_nes_media.Maps(self.rom), ff3_nes.Scripts(self.rom)

    def users(self, old):
        """The jobs that may use a thing (0 to 151) or cast a spell (200 to 255), as numbers of the remake's jobs."""
        row = self.rom.row('equipment', old)['users'] if old < 152 else self.rom.row('spells', old - 200)['users']
        bits = self.rom.row('users', row & 63)['jobs']; return {JOB[i] for i in range(22) if bits >> i & 1}

    def boxes_of(self, code):
        """{(group, chest): (what, how many, battle)} of a place: the chests one can stand beside on its maps, then those of its maps that nobody
        reaches on foot because a scene opens the way. The first list of a group (0) counts for Ur only, which it was written for: the other maps that
        name it never chose one, and Amur, which has the first three chests of the second group, has a list of its own."""
        if not hasattr(self, '_beside'):
            self._beside = {(g, m[4]) for g in (0, 1) for n in range(256) if self.maps.header(g, n)['list_1'] or (g, n) == (0, 1) for m in self.maps.reached(g, n)[1] if m[3] in ('chest', 'hidden')}
        out = {}
        for n in PLACES.get(code, ()):
            group, number = n >> 8, n & 255
            if self.maps.header(group, number)['list_1'] == 0 and code != 't01': continue
            near = {m[:2] for m in self.maps.reached(group, number)[1]}
            for x, y, _what, chest, kind, value, battle in self.maps.holds(group, number):
                if (x, y) not in near and (group, chest) in self._beside: continue
                out[group, chest] = ('%d gil' % value, 1, battle) if kind == 'gil' else (partner(THING, value), 20 if value in ARROWS else 1, battle)
        return out

    def boxes(self):
        """{place: Counter of what lies in chests, pots and walls: numbers of things, or 'N gil'}"""
        return {c: collections.Counter(v[0] for v in self.boxes_of(c).values()) for c in PLACES}

    def shops(self):
        """{place: what its shops sell}"""
        out = collections.defaultdict(set)
        for code, maps in PLACES.items():
            for n in maps:
                for who, *_ in self.maps.people(n >> 8, n & 255):
                    shop = self.people.shop(n >> 8, who) if 0xE3 <= who < 0xFC else None
                    if shop: out[code] |= {partner(THING, x) for x in shop[1]}
        return dict(out)

    def _encounters(self, row, group):
        return {partner(MONSTER, m) for f in self.rom.row('encounters', row)['formations'] for m in self.rom.row('groups', self.rom.row('formations', 256 * group + f)['group'])['monsters'] if m != 255}

    def battles(self):
        """{place: the monsters of battles met by chance}. f01 to f04 are the worlds."""
        out = collections.defaultdict(set)
        for code, maps in PLACES.items():
            for n in maps:
                if self.rom.row('map_rates', n)['of_256']: out[code] |= self._encounters(self.rom.row('map_rows', n)['encounters'], n >> 8)
        for table, regions in (('world_regions', ['f01'] * 16), ('lower_regions', ['f03'] * 64), ('other_regions', ['f01', 'f01', 'f02', 'f03', 'f03', 'f03', 'f04'])):
            for i, code in enumerate(regions): out[code] |= self._encounters(self.rom.row(table, i)['encounters'], int(code != 'f01'))
        return dict(out)


class New:
    """The remake, read by place."""
    def __init__(self, maps):
        """``maps``: ff3_nds_maps.Maps or ff3_psp.Maps."""
        self.maps, self.game = maps, maps.game
        self.parties = {struct.unpack_from('<h', r, 0)[0]: {m for m in struct.unpack_from('<hhhhhhhh', r, 2)[::2] if m >= 0} for r in self.game.rows('monster_party_table')}

    def place(self, code):
        """The name shown in a place."""
        seen = [' '.join((self.maps.place(n)[0] or '').split()) for n in self.maps.names() if n.startswith(code)]
        return next((s for s in seen if s), '')

    def boxes(self):
        out = collections.defaultdict(collections.Counter)
        for name, _who, what, gil, _flag, _battle in self.maps.boxes(): out[name[:3]]['%d gil' % what if gil else what] += 1
        return dict(out)

    def shops(self):
        out = collections.defaultdict(set)
        for name, rows in self.game.shops().items(): out[name[:3]] |= {x for _kind, xs in rows for x in xs}
        return dict(out)

    def battles(self):
        """The zones that the ground of a map names, and its rare battle."""
        out = collections.defaultdict(set)
        squares = ['f%02d_%x%x' % (w, i // self.maps.world(w)[1], i % self.maps.world(w)[1]) for w in (1, 2, 3, 4) for i in range(len(self.maps.world(w)[2]))]
        for name in [n for n in self.maps.names() if n[0] in 'dt'] + squares:
            ground, rare = self.maps.ground(name), None if name[0] == 'f' else self.maps.rare(name)
            zones = {ground.says(ground.kinds[k])['battles'] for k in {f[1] for f in ground.faces}} - {None} if ground else set()
            if not zones and not rare: continue
            rows = {b for z in zones for b in self.maps.parameters(name)['battles'][z - 1]}
            for b in rows | ({rare[0]} if rare else set()): out[name[:3]] |= self.parties.get(b, set()) if b > 0 else set()
        return dict(out)


class Editions:
    """Both side by side; a pair is always (Famicom, remake)."""
    def __init__(self, old, new):
        """``old`` the Famicom file (or a ff3_nes.Rom), ``new`` the maps of the remake (ff3_nds_maps.Maps or ff3_psp.Maps)."""
        self.old, self.new = Old(old), New(new)
        self.rom, self.game = self.old.rom, self.new.game
        self.names, self.monster_names = self.game.names(), self.game.monster_names()
        self.new_monsters = {r['number']: r for r in self.game.table('monster_parameter')}
        self.new_things = {r['number']: dict(r, table=t) for t in ('items', 'weapons', 'armour', 'magic', 'key_items') for r in self.game.table(t)}

    def name(self, number): return self.names.get(number, str(number))

    def monsters(self):
        """[{'old', 'new', 'name', 'level', 'hp', 'exp', 'gil', 'weak', 'turns'}]; level to weak are pairs."""
        r, out = self.rom, []
        for i, n in enumerate(MONSTER):
            if n is None: continue
            a, b = r.row('monsters', i), self.new_monsters[n]
            out.append({'old': i, 'new': n, 'name': self.monster_names[n], 'level': (a['level'], b['level']), 'hp': (a['hp'], b['hp']), 'exp': (r.row('exp', r.row('exp_rows', i)['row'])['exp'], b['exp']),
                        'gil': (r.row('gil', i)['gil'], b['gil']), 'weak': (carried(a['weak']), b['weak_elements']), 'turns': b['actions']})
        return out

    def things(self):
        """Weapons, what is worn, things: 'price', 'power' (attack or defence), 'chance', 'users' as pairs; None where a side has no such number."""
        out = []
        for i, n in enumerate(THING[:200]):
            if n is None: continue
            b, w = self.new_things[n], self.rom.row('equipment', i) if i < 152 else None; weapon = b['table'] == 'weapons'
            out.append({'old': i, 'new': n, 'name': self.name(n), 'price': (self.rom.row('prices', i)['gil'], b.get('price')),
                        'power': (w['power'], b['attack'] if weapon else b['defense']) if w else (None, None), 'chance': (w['chance'], b['hit']) if w and weapon else (None, None),
                        'users': (self.old.users(i), {j for j in range(23) if b['jobs'] >> j & 1}) if w else (set(), set())})
        return out

    def spells(self):
        """The 56 spells: 'level', 'power', 'price', 'users' as pairs. The Famicom keeps the level only in the order: seven a level, the highest first."""
        out = []
        for i in range(200, 256):
            n = THING[i]; a, b = self.rom.row('spells', i - 200), self.new_things[n]
            out.append({'old': i, 'new': n, 'name': self.name(n), 'level': (8 - (i - 200) // 7, b['level'] + 1), 'power': (a['power'], b['power']), 'price': (self.rom.row('prices', i)['gil'], b['price']),
                        'users': (self.old.users(i), {j for j in range(23) if b['jobs'] >> j & 1})})
        return out

    def jobs(self):
        """[(name, [(level, Famicom stats, remake's stats, Famicom uses of magic, remake's)])] for LEVELS; the stats in the order of STATS."""
        curves, rows, out = self.game.rows('player_statusup_table'), self.game.table('player_job_status_table'), []
        for i, n in enumerate(JOB):
            row, lines = rows[n], []
            for level in LEVELS:
                stats, uses = ff3_nes_rules.job_stats(self.rom, i, level - 1)
                now = [curves[row[s + '_curve']][level - 1] for s in STATS]; magic = self.game.rows('mp%02d' % row['magic_uses'])[level - 1] if row['magic_uses'] else bytes(8)
                lines.append((level, stats, now, uses, list(magic)))
            out.append((JOBS[n], lines))
        return out

    def by_place(self, what):
        """{place: (Famicom, remake)} of 'boxes' (Counters), 'shops' or 'battles' (sets)."""
        a, b = getattr(self.old, what)(), getattr(self.new, what)(); empty = collections.Counter if what == 'boxes' else set
        return {c: (a.get(c, empty()), b.get(c, empty())) for c in sorted(set(a) | set(b)) if a.get(c) or b.get(c)}


def lines(e, what, place=None, changed=False):
    """The rows of one list as text."""
    def pair(p): return '%s' % p[0] if p[0] == p[1] else '%s > %s' % p
    def some(counted): return ', '.join('%s%s' % (e.name(k) if not isinstance(k, str) else k, ' x%d' % n if n > 1 else '') for k, n in sorted(counted.items(), key=lambda kv: str(kv[0]))) or '-'
    def jobs(p): return '' if p[0] == p[1] else '; also %s; no longer %s' % (', '.join(JOBS[j] for j in sorted(p[1] - p[0])) or '-', ', '.join(JOBS[j] for j in sorted(p[0] - p[1])) or '-')
    if what == 'monsters':
        for m in e.monsters():
            if not changed or any(m[k][0] != m[k][1] for k in ('level', 'hp', 'exp', 'gil', 'weak')):
                yield '%3d %3d  %-20s level %s, HP %s, exp %s, gil %s, weak to %s%s' % (m['old'], m['new'], m['name'], *(pair(m[k]) for k in ('level', 'hp', 'exp', 'gil')), pair(tuple(map(elements, m['weak']))), '; %d turns a round' % m['turns'] if m['turns'] != 1 else '')
    elif what in ('things', 'spells'):
        for t in getattr(e, what)():
            keys = ('price', 'power', 'chance') if what == 'things' else ('level', 'power', 'price')
            if changed and all(t[k][0] == t[k][1] for k in keys + ('users',)): continue
            yield '%3d %4d  %-18s %s%s' % (t['old'], t['new'], t['name'], ', '.join('%s %s' % (k, pair(t[k])) for k in keys if t[k][0] is not None), jobs(t['users']))
    elif what == 'jobs':
        for name, rows in e.jobs():
            yield name
            for level, a, b, u, v in rows: yield '  level %2d  %s > %s   magic %s > %s' % (level, ' '.join('%2d' % x for x in a), ' '.join('%2d' % x for x in b), '/'.join(map(str, u)), '/'.join(map(str, v)))
    else:
        for code, (a, b) in e.by_place(what).items():
            if place and code != place or (changed and a == b) or not (a or b): continue
            if what == 'battles': a, b = ({e.monster_names.get(k, 'none %d' % -k) for k in x} for x in (a, b))
            a, b = collections.Counter(a), collections.Counter(b)
            yield '%s %s: %d of %d and %d' % (code, e.new.place(code), sum((a & b).values()), sum(a.values()), sum(b.values()))
            if a - b: yield '    only in the Famicom game: ' + some(a - b)
            if b - a: yield '    only in the remake: ' + some(b - a)


def checks(e):
    """[(what, what was read, what is expected)]"""
    m, t, s = e.monsters(), e.things(), e.spells(); r = e.rom; psp = hasattr(e.game, 'lists')                       # the PSP disc has one box less
    out = []; add = lambda *x: out.append(x)
    pairs = [x for x in MONSTER if x is not None]; things = [x for x in THING if x is not None]
    met = {x for i in range(512) for x in r.row('groups', r.row('formations', i)['group'])['monsters'] if x != 255}
    add('monsters with a partner; no two share one; all are rows of the remake', (len(pairs), len(set(pairs)), set(pairs) <= set(e.new_monsters)), (226, 226, True))
    add('the five without one stand in no battle of the Famicom game', [i for i, x in enumerate(MONSTER) if x is None and i in met], [])
    add('things with a partner, no two the same, all known to the remake', (len(things), len(set(things)), set(things) <= set(e.new_things)), (249, 249, True))
    add('a weapon is a weapon, what is worn is worn, a spell is a spell', sorted({(('weapons', 'armour', 'things', 'spells')[(i > 87) + (i > 151) + (i > 199)], e.new_things[x]['table']) for i, x in enumerate(THING) if x is not None}),
        [('armour', 'armour'), ('spells', 'magic'), ('things', 'items'), ('things', 'key_items'), ('weapons', 'weapons')])
    add('spells on the same level in both', sum(x['level'][0] == x['level'][1] for x in s), 56)
    add('gil of a monster the same', sum(x['gil'][0] == x['gil'][1] for x in m), 120)
    add('experience of a monster 2, 2.5, 3 or 4 times as much', [sum(x['exp'][1] == k * x['exp'][0] for x in m) for k in (2, 2.5, 3, 4)], [60, 73, 23, 14])
    old, new = [r.row('levels', i)['exp'] for i in range(98)], [int.from_bytes(x, 'little') for x in e.game.rows('exp')][1:]
    add('experience for a level: the same up to level 16; the furthest apart in ten millions', (next(i for i, (a, b) in enumerate(zip(old, new)) if a != b) + 1, max(abs(a - b) for a, b in zip(old, new))), (16, 317))
    add('prices of things the same, of those that have one in both', (sum(x['price'][0] == x['price'][1] for x in t if x['price'][1] is not None), sum(x['price'][1] is not None for x in t)), (103, 183))
    boxes, battles, shops = map(e.by_place, ('boxes', 'battles', 'shops'))
    add('boxes that hold the same in the same place, of those of the Famicom game and of the remake', tuple(sum(sum(x.values()) for x in y) for y in ([a & b for a, b in boxes.values()], [a for a, _ in boxes.values()], [b for _, b in boxes.values()])), (334 - psp, 424, 424 - psp))
    add('goods of shops sold in the same place in both, of each', tuple(sum(map(len, y)) for y in ([a & b for a, b in shops.values()], [a for a, _ in shops.values()], [b for _, b in shops.values()])), (313, 346, 357))
    add('monsters met by chance in the same place in both, of each', tuple(sum(map(len, y)) for y in ([a & b for a, b in battles.values()], [a for a, _ in battles.values()], [b for _, b in battles.values()])), (205, 226, 221))
    add('boxes of gil, of each', tuple(sum(n for y in boxes.values() for k, n in y[i].items() if isinstance(k, str)) for i in (0, 1)), (24, 22))
    users = t[:87 + 63] + s; users = [x['users'] for x in users if x['users'][0] or x['users'][1]]; onion, ninja = JOBS.index('Onion Knight'), JOBS.index('Ninja'); free = {0, onion, ninja}
    add('weapons, worn things and spells used by the same jobs, leaving out Freelancer, Onion Knight and Ninja; those the Onion Knight gained; those the Ninja lost',
        (sum(a - free == b - free for a, b in users), len(users), sum(onion in b - a for a, b in users), sum(ninja in a - b for a, b in users)), (91, 203, 162, 106))
    add('the remake lets every job begin with 5 in each of the five stats', all(now == [5] * 5 for _n, rows in e.jobs() for level, _old, now, *_ in rows if level == 1), True)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n')[0], epilog=__doc__.split('\n', 2)[2], formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('old'); p.add_argument('new'); p.add_argument('--check', action='store_true')
    p.add_argument('--list', choices=('monsters', 'things', 'spells', 'jobs', 'boxes', 'shops', 'battles')); p.add_argument('--place'); p.add_argument('--only-changed', action='store_true')
    a = p.parse_args()
    if a.new.lower().endswith('.chd'):
        import ff3_psp
        maps = ff3_psp.Maps(a.new)
    else: maps = ff3_nds_maps.Maps(a.new)
    e = Editions(a.old, maps); bad = 0
    if a.check:
        for what, read, expected in checks(e):
            ok = expected is None or read == expected; bad += not ok; print('%-4s %s  %s' % ('ok' if ok else 'FAIL', read, what))
    if a.list:
        for line in lines(e, a.list, a.place, a.only_changed): print(line)
    if not (a.check or a.list): p.print_help()
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
