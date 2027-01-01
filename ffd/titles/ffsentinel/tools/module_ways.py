#!/usr/bin/env python3
"""The doors of a game module: the reference rule of the ways between its maps (docs/modules/format.md, "Ways between maps").

  python3 -B tools/module_ways.py MODULE                         where one gets on foot from where the module begins
  python3 -B tools/module_ways.py MODULE --route 5000 [--out F]  a walk of so many steps through as many ways as it finds, a line a step
  python3 -B tools/module_ways.py --rule                         the rule in words

FFSeraph's traveller (src/neutral/travel.*, branch `modules`) walks the same route and must stand on the same square of the same map after every
step: its tests do so on the made-up module of docs/modules/example-ways, a private run on the owner's modules. The module is only read.
"""
import argparse
import collections
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

RULE = """\
A step that ends on a square of a way takes the way. So does a step that is refused because the square before one is blocked or lies outside the
map, when that square is one of a way: doors that are closed squares, and ways past a map's edge. Of several ways on a square the first row of
the table counts, of those that are `there` in a new game. A way that is `asked` is taken only when the player asks for it (Enter, A) standing on
it or before it. Who has come to stand on a way by a way has not stepped on it: he leaves it first.

way 0 leads to a square of a map, 1 back to where one came from, 2 to a square of a map with everything before it forgotten (out to the world).
Going by way 0, the square one stood on is remembered, unless `remembers` says 0; way 1 goes back to the last one and forgets it. The last 64
are kept. When nothing is remembered, way 1 leads to the first way of the table that leads here from another map and is remembered: a module
that begins inside a house can be left.

One stands on the square of arrival or, when that is blocked, on the free one nearest to it (steps across and down counted together; of equally
near ones the upper, of those the left one). One looks where one looked, unless `facing_to` says a direction (0 up, 1 down, 2 left, 3 right).
A way into a map the module does not have is not taken. A way whose column `by` is not 0 is for vehicles (tools/module_vehicles.py --rule), not for who walks.

A MAP THAT GOES ROUND (`round`): the square beyond the last one across, down or both ways is the first, so nothing lies outside the map there. Over that
seam the field's rule asks the sides of the squares the other way round, because it takes the direction from where the two squares lie: one that is
left on the last square to the right is asked for its left side.

LEVELS. A map may have more than one (0, the map's own walls, is the first). One stands on one level and only its walls count; it may go round otherwise
than the first (`round` of the level). Who steps onto a square
where that level has a lift is on the level it names from then on; arriving by a way or a saved game does not ask the lifts. A way lies on its
`level` (-1: on all) and leads to `to_level` of the other map; the square remembered is remembered with its level. When nothing is remembered, one
comes back to the level of the way that leads here (all: 0)."""

#: for the `from` of a table exits: what the columns every game's have say
SAYS = 'way: 0 to that square, the one left is remembered; 1 back to it; 2 out to that square, nothing is remembered (tools/module_ways.py --rule)'

STEPS = ((0, -1), (0, 1), (-1, 0), (1, 0))
KEPT = 64
#: the columns of `exits` the rule needs, and those it takes when they are there, with what holds without them
NEEDED = ('map', 'x', 'y', 'to_map', 'to_x', 'to_y', 'way')
#: what depends on the story, with what holds without the columns (tools/module_scenes.py --rule)
WHEN = {'from': 0, 'before': -1, 'needs': -1, 'without': -1}
ALLOWED = {'wide': 1, 'high': 1, 'remembers': 1, 'there': 1, 'asked': 0, 'facing_to': 4, 'level': -1, 'to_level': 0, 'by': 0, 'rides': 0, **WHEN}


#: the tables a recipe's maps and ways become
RECIPE_COLUMNS = {'maps': {'map': 'text', 'title': 'text'},
                  'exits': {'map': 'ref:maps', 'x': 'i16', 'y': 'i16', 'wide': 'u16', 'high': 'u16', 'to_map': 'i16', 'to_x': 'i16', 'to_y': 'i16', 'way': 'u8', 'remembers': 'u8', 'facing_to': 'u8'}}


def of_recipe(book, source):
    """The tables `maps` and `exits` of a recipe whose maps are named one by one (VII, VIII, IX): `maps` with `name` and `place`; `ways` with from, at (x, y, wide, high), to, arrive (x, y)
    and facing, and `when`, where the way waits for the story; `places_beyond`, where a way leads that the module has no map of. Places lie side by side, so a way is not one to come back by: each has its own."""
    import module_check
    here = [m['name'] for m in book['maps']]; beyond = book.get('places_beyond', []); names = here + [p['name'] for p in beyond]; lands = {m['name']: m for m in book['maps']}; rows = []
    if len(set(names)) != len(names): raise ValueError('two places of the recipe have one name')
    for n, w in enumerate(book.get('ways', [])):
        if w['from'] not in here or w['to'] not in names: raise ValueError(f"way {n} of the recipe: {w['from']} or {w['to']} is no place of it")
        x, y, wide, high = w['at']; to = w['arrive'] or (0, 0)
        if w['to'] in here:
            walls = lands[w['to']]['walls']
            if not w['arrive'] or not (0 <= to[1] < len(walls) and 0 <= to[0] < len(walls[0])) or walls[to[1]][to[0]] == '#': raise ValueError(f"way {n} of the recipe arrives on no free square of {w['to']}")
        rows.append({'map': names.index(w['from']), 'x': x, 'y': y, 'wide': wide, 'high': high, 'to_map': names.index(w['to']), 'to_x': to[0], 'to_y': to[1], 'way': 0, 'remembers': 0,
                     'facing_to': module_check.FACINGS.index(w['facing']) if w['facing'] else 4, **{**WHEN, **w.get('when', {})}})
    told = any('when' in w for w in book.get('ways', []))                                                            # some of them wait for the story
    if not told: rows = [{k: v for k, v in r.items() if k not in WHEN} for r in rows]
    source = dict(source, **{'from': 'the recipe: which places are joined by the game\'s own fields, the squares by hand; ' + SAYS})
    places = [{'map': m['name'], 'title': m['place']} for m in book['maps']] + [{'map': '', 'title': p['place']} for p in beyond]
    songs = [c for c in ('song', 'battle_song', 'won_song', 'lost_song') if any(c in m for m in book['maps'])]      # what plays there, by the number the game calls it by (format.md, "Songs on the maps")
    for p, m in zip(places, [*book['maps'], *beyond]): p.update({c: m.get(c, -1) for c in songs})
    return {name: {'table': name, 'source': source, 'columns': {**RECIPE_COLUMNS[name], **({c: 'i16' for c in songs} if name == 'maps' else {k: 'i32' for k in WHEN} if told else {})}, 'rows': r} for name, r in (('maps', places), ('exits', rows))}


class Land:
    """A map: its walls by the mark of every square, as packed. `through`: walls stop nobody (the cheat of FFSeraph's window, G)."""
    through = False
    def __init__(self, m):
        import module_check
        self.w, self.h = m['size']; self.levels = [[[module_check.WALLS[c] for c in row] for row in l['walls']] for l in (m, *m.get('levels', []))]; self.start = (m['start']['x'], m['start']['y'], module_check.FACINGS.index(m['start']['facing']))
        self.lifts = [[[-1 if c == '.' else int(c) for c in row] for row in l['lifts']] if 'lifts' in l else None for l in (m, *m.get('levels', []))]; self.around = [('x' in v, 'y' in v) for v in (l.get('round', m.get('round', '')) for l in (m, *m.get('levels', [])))]

    def inside(self, x, y): return 0 <= x < self.w and 0 <= y < self.h
    def blocked(self, x, y, level=0): return self.levels[level][y][x] == 1

    def next(self, x, y, d, level=0, by=1):
        """The square `by` steps on in the direction d on a level; it may lie outside where the map does not go round."""
        i, j = x + STEPS[d][0] * by, y + STEPS[d][1] * by; across, down = self.around[self.on(level)]; return i % self.w if across else i, j % self.h if down else j

    def step(self, x, y, d, level=0):
        """Whether one may step from x, y in the direction d: the field's own rule (CheckMovePass)."""
        i, j = self.next(x, y, d, level)
        if not self.inside(i, j): return False
        if self.through: return True
        a, b = self.levels[level][y][x], self.levels[level][j][i]
        if b in (1, 2): return b == 2
        if (i, j) == (x, y): return True
        if (i, j) != (x + STEPS[d][0], y + STEPS[d][1]): d = (0 if j < y else 1) if i == x else 2 if i < x else 3          # over the seam: the direction from where the two lie
        side = lambda v: v - 16 if v >= 16 else 15
        return bool((15 if a == 2 else side(a)) >> d & 1 and side(b) >> (d ^ 1) & 1)

    def lifted(self, x, y, level):
        """The level one is on after a step to x, y on `level`."""
        return level if not self.lifts[level] or self.lifts[level][y][x] < 0 else self.lifts[level][y][x]

    def free(self, x, y, level=0):
        if self.inside(x, y) and not self.blocked(x, y, level): return x, y
        return min(((abs(i - x) + abs(j - y), j, i) for j in range(self.h) for i in range(self.w) if not self.blocked(i, j, level)), default=(0, y, x))[:0:-1]

    def on(self, level): return min(max(level, 0), len(self.levels) - 1)                                             # a level the map has


class Ways:
    """A module's maps and ways. `where` is (row of maps, x, y, facing, squares remembered, level); a square remembered is (row, x, y, level)."""
    story = 0; set = frozenset()                                     # a new game; tools/module_scenes.py goes on from there

    def __init__(self, folder):
        self.folder = folder; read = lambda *p: json.load(open(os.path.join(folder, *p), encoding='utf-8'))
        m = read('module.json'); table = lambda name: read(m['tables'][name])['rows'] if name in m['tables'] else []
        self.maps = table('maps'); self.exits = []; self.lands = {}; self.on = collections.defaultdict(list)
        for n, r in enumerate(table('exits')):
            if any(k not in r for k in NEEDED): break
            e = {**ALLOWED, **{k: r[k] for k in (*NEEDED, *ALLOWED) if k in r}, 'row': n}; self.exits.append(e)
            if e['there'] and not e['by']: self.on[e['map']].append(e)      # the others are for vehicles (tools/module_vehicles.py)
        self.start = m['start']['map']; row = next((i for i, r in enumerate(self.maps) if r['map'] == self.start), None)
        if row is None: raise SystemExit('the table maps has no row for ' + self.start)
        self.begin = (row, *self.land(row).start, (), 0)

    def land(self, row):
        """The map of a row, or None when the module has none."""
        if row not in self.lands:
            name = self.maps[row]['map'] if 0 <= row < len(self.maps) else ''; path = os.path.join(self.folder, 'maps', name + '.json')
            if name and os.path.isfile(path):
                with open(path, encoding='utf-8') as f: self.lands[row] = Land(json.load(f))
            else: self.lands[row] = None
        return self.lands[row]

    def holds(self, r):
        """Whether the story has a row there."""
        return r['from'] <= self.story and (r['before'] < 0 or self.story < r['before']) and (r['needs'] < 0 or r['needs'] in self.set) and (r['without'] < 0 or r['without'] not in self.set)

    def at(self, row, x, y, asked=False, level=0):
        return next((e for e in self.on[row] if self.holds(e) and e['x'] <= x < e['x'] + e['wide'] and e['y'] <= y < e['y'] + e['high'] and bool(e['asked']) == asked and e['level'] in (-1, level)), None)

    def into(self, row): return next((e for e in self.exits if e['there'] and not e['by'] and e['way'] == 0 and e['remembers'] and e['to_map'] == row and e['map'] != row and self.land(e['map'])), None)

    def take(self, where, e):
        """Where a way leads from `where`, or None when it is not taken."""
        row, x, y, facing, behind, level = where
        if e['facing_to'] < 4: facing = e['facing_to']
        if e['way'] == 1:
            if behind: there = self.land(behind[-1][0]); return (behind[-1][0], *there.free(*behind[-1][1:]), facing, behind[:-1], behind[-1][3])
            back = self.into(row)
            if back is None: return None
            land = self.land(back['map']); on = land.on(back['level'])
            return (back['map'], *land.free(back['x'], back['y'], on), facing, (), on)
        land = self.land(e['to_map'])
        if land is None: return None
        kept = () if e['way'] == 2 else (behind + ((row, x, y, level),))[-KEPT:] if e['remembers'] else behind; on = land.on(e['to_level'])
        return (e['to_map'], *land.free(e['to_x'], e['to_y'], on), facing, kept, on)

    def step(self, where, d):
        """(where one stands after a step in the direction d, the way it took or None)"""
        row, x, y, _f, behind, level = where; land = self.land(row); i, j = land.next(x, y, d, level); went = land.step(x, y, d, level); on = land.lifted(i, j, level) if went else level
        now = (row, i, j, d, behind, on) if went else (row, x, y, d, behind, level)
        e = self.at(row, i, j, False, on) if went or not land.inside(i, j) or land.blocked(i, j, level) else None
        there = self.take(now, e) if e else None
        return (there, e) if there else (now, None)

    def ask(self, where):
        """The same for a question: what lies under one's feet, then what lies before one."""
        row, x, y, d, _b, level = where; e = self.at(row, x, y, True, level) or self.at(row, *self.land(row).next(x, y, d, level), True, level); there = self.take(where, e) if e else None
        return (there, e) if there else (where, None)

    # -- how far one gets ---------------------------------------------------------------------------------------------
    def stands(self, row, x, y, level): return False                         # somebody or something that never makes way (tools/module_people.py)

    def around(self, where):
        """The squares one reaches without taking a way, as {(x, y, level): (square before, direction)}, and the ways one can take: {row of exits: (square, direction or 'a')}."""
        row, x, y, _f, behind, level = where; land = self.land(row); seen = {(x, y, level): None}; todo = collections.deque([(x, y, level)]); ways = {}
        asked = [e for e in self.on[row] if e['asked']]
        while todo:
            p = todo.popleft()
            for d in range(4):
                i, j = land.next(p[0], p[1], d, p[2]); went = land.step(p[0], p[1], d, p[2]); on = land.lifted(i, j, p[2]) if went else p[2]
                if went or not land.inside(i, j) or land.blocked(i, j, p[2]):
                    e = self.at(row, i, j, False, on)
                    if e and self.take((row, i, j, d, behind, on) if went else (row, p[0], p[1], d, behind, p[2]), e): ways.setdefault(e['row'], (p, d)); continue
                if went and (i, j, on) not in seen and not self.stands(row, i, j, on): seen[(i, j, on)] = (p, d); todo.append((i, j, on))
            for e in asked:
                if e['x'] <= p[0] < e['x'] + e['wide'] and e['y'] <= p[1] < e['y'] + e['high'] and self.at(row, p[0], p[1], True, p[2]) is e: ways.setdefault(e['row'], (p, 'a'))
        return seen, ways

    def atlas(self):
        """How far one gets from the start: {row of maps: squares}, the ways taken, those that lead out of the module, squares of arrival that were moved."""
        spot = lambda w: (w[0], w[1], w[2], w[5]); seen = collections.defaultdict(set); taken = set(); closed = set(); moved = set(); todo = [self.begin]; came = {spot(self.begin)}
        while todo:
            where = todo.pop()
            if spot(where)[1:] in seen[where[0]] and spot(where) not in came: continue
            squares, ways = self.around(where); seen[where[0]] |= set(squares)
            for n in ways:
                e = self.exits[n]
                if n in taken and e['way'] == 1: continue
                taken.add(n); there = self.take((*where[:3], 1, *where[4:]), e)
                if there is None: continue
                if e['way'] != 1 and there[1:3] != (e['to_x'], e['to_y']): moved.add(n)
                if spot(there) in came or spot(there)[1:] in seen[there[0]]: continue
                came.add(spot(there)); todo.append(there)
            for e in self.on[where[0]]:
                if (self.into(where[0]) is None and not where[4] if e['way'] == 1 else self.land(e['to_map']) is None) and any((i, j, l) in squares for i in range(e['x'], e['x'] + e['wide']) for j in range(e['y'], e['y'] + e['high']) for l in range(len(self.land(where[0]).levels)) if e['level'] in (-1, l)): closed.add(e['row'])
        return seen, taken, closed, moved

    def route(self, many):
        """A walk of `many` steps that looks for the nearest way it has not taken yet: [(what is done: 0 to 3 a step, 4 a question; where)]."""
        where, out, used = self.begin, [], collections.Counter()
        while len(out) < many:
            seen, ways = self.around(where)
            if not ways: break
            row = min(ways, key=lambda n: (used[n], self.far(seen, ways[n][0]), n)); (p, d), path = ways[row], []
            while seen[p]: p, by = seen[p]; path.append(by)
            for by in [*reversed(path), d]:
                where, _e = self.ask(where) if by == 'a' else self.step(where, by); out.append((4 if by == 'a' else by, where))
                if len(out) >= many: break
            used[row] += 1
        return out

    @staticmethod
    def far(seen, p):
        n = 0
        while seen[p]: p = seen[p][0]; n += 1
        return n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('module', nargs='?'); ap.add_argument('--route', type=int, metavar='STEPS'); ap.add_argument('--out', metavar='FILE'); ap.add_argument('--rule', action='store_true'); ap.add_argument('--through', action='store_true', help='with walls that stop nobody'); ap.add_argument('--closed', action='store_true', help='name the ways that lead out of the module, and the maps one does not reach')
    a = ap.parse_args()
    if a.rule: print(RULE); return 0
    if not a.module: ap.error('the folder of a module is needed')
    Land.through = a.through; w = Ways(a.module)
    if a.route:
        lines = ['%d %d %d %d %d %d' % (what, row, x, y, facing, len(behind)) + (' %d' % level if level else '') for what, (row, x, y, facing, behind, level) in w.route(a.route)]; text = ''.join(s + '\n' for s in lines)
        if a.out:
            with open(a.out, 'w', encoding='ascii', newline='\n') as f: f.write(text)
        else: sys.stdout.write(text)
        return 0
    seen, taken, closed, moved = w.atlas(); have = [i for i, r in enumerate(w.maps) if w.land(i)]
    print('%s: from %s one reaches %d of %d maps %s, by %d ways; %d ways one comes to lead out of the module; %d squares of arrival were blocked and moved' % (a.module, w.start, len(seen), len(have), 'through walls' if a.through else 'on foot', len(taken), len(closed), len(moved)))
    if a.closed:
        for n in sorted(closed): e = w.exits[n]; print('  leads out: %s %d,%d -> %s' % (w.maps[e['map']]['map'], e['x'], e['y'], 'back, and nobody knows where to' if e['way'] == 1 else 'row %d' % e['to_map']))
        print('  not reached: ' + ' '.join(w.maps[i]['map'] for i in have if i not in seen))
    return 0


if __name__ == '__main__': sys.exit(main())
