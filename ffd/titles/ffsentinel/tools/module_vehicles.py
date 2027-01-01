#!/usr/bin/env python3
"""What one rides, sails and flies in a game module: the reference rule of its vehicles (docs/modules/format.md, "Vehicles").

  python3 -B tools/module_vehicles.py MODULE                         the vehicles, where they wait, and how far one gets with all of them
  python3 -B tools/module_vehicles.py MODULE --route 5000 [--out F]  a walk of so many deeds that gets in and out wherever it can, a line a deed
  python3 -B tools/module_vehicles.py --rule                         the rule in words

FFSeraph (src/neutral/vehicles.*, travel.*, branch `modules`) goes the same route: after every deed one must be on the same square of the same map,
in the same vehicle, and every vehicle must wait at the same place. Its tests do so on the made-up module of docs/modules/example-vehicles, a private
run on the owner's modules. People and chests are not in it (tools/module_people.py): they stand in the way of who walks alone. Read-only.
"""
import argparse, collections, json, os, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import module_ways
from module_ways import STEPS, KEPT

RULE = """\
A vehicle is a row of the table `vehicles`; its number is the row. The table `vehicle_squares` says of the tiles of a map's first layer which vehicles
cross them (`by`, bit k for vehicle k), on which one gets out (`out`), and from which one dives or rises to the same square of another map (`dives`,
`dives_to`). A tile without a row is crossed by none. Where a map goes round, so do they; on a map with
levels who sits in one is on the level they were on, and lifts count as for who walks. Walls are for who walks; G, the cheat that lets one through them, changes nothing for vehicles.

A step to the square before one, for who is on foot or in a vehicle one leaves by a step (`gets_out` 0). The first that holds is done:
  1. A vehicle that one boards by a step (`gets_in` 0) waits on that square: one gets in there.
  2. On foot: the step is one of who walks, with the ways it takes (tools/module_ways.py --rule).
  3. In a vehicle that crosses the square: one goes there.
  4. A vehicle that is carried along (`gets_in` 1) and crosses the square: one gets in and goes there. Of several the first row.
  5. In a vehicle: when the square lets one out of it and is open to who walks, one gets out and stands there.
  6. The step is refused. On foot a way on a closed square is taken all the same, as ever.
In a vehicle one leaves by asking (`gets_out` 1) one goes wherever it crosses, over whatever waits there; every other step is refused.

Left behind, a vehicle waits on the square it was on (`waits` 1), is carried along again (`gets_in` 1), or is gone (`waits` 0).

Ways. A row of `exits` whose `by` is 0 is for who walks and for who comes in a vehicle that `enters`; another is for the vehicles of its bits alone.
Who comes to such a square in a vehicle takes the way: with `rides` 1 the vehicle goes along, and one arrives in it, on the square of arrival or the
nearest one it crosses (steps across and down together; the upper, then the left one); else it waits before the door, a carried one too, and one goes
in on foot. Who comes by a way to a square where a vehicle waits that one boards by a step or carries sits in it again; on a square closed to who walks
that holds for every vehicle.

Asking (Enter, A), in a vehicle, the first that holds: a way that waits to be asked for, on the square itself; the dive to the same square of the other
map, or the nearest one the vehicle crosses there; what it `becomes`, where the square lets one out of it; getting out of one that is left by asking,
where the square lets one out and is open to who walks. On foot: a way that is asked for; then a vehicle one boards by asking (`gets_in` 2) that waits
on the square one stands on.

In a new game those are there that say `there` 1, on `map`, `x`, `y`; the carried ones with the party. A cheat calls the others, when one is on foot: a
carried one is there from then on; another comes to wait on this map. One boarded by asking: on the square nearest to the party (steps together, upper,
left) that lets one out of it and is open to who walks. One boarded by a step: on a square it crosses beside one that who walks reaches from where the
party stands without taking a way; of the waters that touch such land the largest (counted over the sides of squares; of equal ones that with the upper,
then left square), and there the square nearest to the party. Where there is none it does not come. What it becomes is gone then: they are one."""

#: columns of `vehicles`: those the rule needs, and what holds without the others
NEEDED = ('name', 'figure', 'gets_in', 'gets_out')
ALLOWED = {'waits': 1, 'enters': 0, 'becomes': None, 'quick': 1, 'battles': 1, 'song': -1, 'looks': 1, 'rests': None, 'there': 0, 'map': 0, 'x': 0, 'y': 0}
#: columns of `vehicle_squares`
SQUARES = ('map', 'tile', 'by', 'out')
DIVES = {'dives': 0, 'dives_to': 0}
SAYS = ('gets_in 0 by a step onto it, 1 carried along, 2 by asking; gets_out 0 by a step, 1 by asking; waits: stays where one got out; enters: takes the ways of who walks; becomes: what asking makes of it; quick: times as quick as on foot; '
        'battles: they may come by chance; song: over that of the map, -1 none; looks, rests: the direction it looks and the figure it has while it waits; there: in a new game, at map, x, y (tools/module_vehicles.py --rule)')
SAYS_SQUARES = 'tile: a number of the map\'s first layer; bit k stands for row k of vehicles: by: it crosses such a square; out: one gets out there; dives: asking leads to the same square of the map dives_to'

State = collections.namedtuple('State', 'row x y facing behind level riding fleet')    # the first six as in tools/module_ways.py; fleet: of each vehicle (there or not, row of maps or -1, x, y)
NOWHERE = (-1, 0, 0)


class Vehicles:
    def __init__(self, folder):
        self.ways = w = module_ways.Ways(folder); read = lambda *p: json.load(open(os.path.join(folder, *p), encoding='utf-8')); m = read('module.json')
        table = lambda name: read(m['tables'][name])['rows'] if name in m['tables'] else []
        self.all = [{**ALLOWED, **r} for r in table('vehicles')]; self.rules = collections.defaultdict(dict); self.folder = folder; self._first = {}
        for r in table('vehicle_squares'): self.rules[r['map']][r['tile']] = {**DIVES, **r}
        self.led = collections.defaultdict(list)
        for e in w.exits:
            if e['there']: self.led[e['map']].append(e)
        self.begin = State(*w.begin, -1, tuple((r['there'], *((r['map'], r['x'], r['y']) if r['there'] and r['gets_in'] != 1 else NOWHERE)) for r in self.all))

    # -- squares
    def rule(self, row, x, y):
        """The row of `vehicle_squares` of a square, or None."""
        rules = self.rules.get(row)
        if not rules or not self.ways.land(row) or not self.ways.land(row).inside(x, y): return None
        if row not in self._first:
            with open(os.path.join(self.folder, 'maps', self.ways.maps[row]['map'] + '.json'), encoding='utf-8') as f: self._first[row] = json.load(f)['layers'][0]['tiles']
        return rules.get(self._first[row][y][x])

    def says(self, what, v, row, x, y): r = self.rule(row, x, y); return bool(r and r[what] >> v & 1)
    def crosses(self, v, row, x, y): return self.says('by', v, row, x, y)
    def lets_out(self, v, row, x, y, level): return self.says('out', v, row, x, y) and not self.ways.land(row).blocked(x, y, level)

    def nearest(self, row, x, y, fits):
        """The square nearest to x, y that fits: steps across and down together, then the upper, then the left one; or None."""
        if fits(x, y): return x, y
        land = self.ways.land(row); best = min(((abs(i - x) + abs(j - y), j, i) for j in range(land.h) for i in range(land.w) if fits(i, j)), default=None)
        return None if best is None else (best[2], best[1])

    # -- a deed
    def left(self, s, before=False):
        """The fleet once the vehicle one is in is left on the square it is on; `before` a door even a carried one waits."""
        if s.riding < 0: return s.fleet
        v = self.all[s.riding]; one = (1, s.row, s.x, s.y) if before or v['waits'] and v['gets_in'] != 1 else (1, *NOWHERE) if v['gets_in'] == 1 else (0, *NOWHERE)
        return s.fleet[:s.riding] + (one,) + s.fleet[s.riding + 1:]

    @staticmethod
    def into(fleet, v): return fleet[:v] + ((1, *NOWHERE),) + fleet[v + 1:]

    def waiting(self, s, row, x, y, how): return next((k for k, v in enumerate(self.all) if k != s.riding and v['gets_in'] in how and s.fleet[k] == (1, row, x, y)), None)

    def way(self, s, asked=False):
        """The way that who sits in a vehicle takes on the square they are on."""
        for e in self.led[s.row]:
            if e['x'] <= s.x < e['x'] + e['wide'] and e['y'] <= s.y < e['y'] + e['high'] and bool(e['asked']) == asked and e['level'] in (-1, s.level) and self.ways.holds(e) and (e['by'] >> s.riding & 1 if e['by'] else self.all[s.riding]['enters']): return e

    def go(self, s, e):
        """Through a way: the state behind it, or None when it is not taken."""
        if s.riding >= 0 and e['by'] and e['rides']:
            v = s.riding; facing = e['facing_to'] if e['facing_to'] < 4 else s.facing; behind = s.behind
            if e['way'] == 1:
                if behind: to, behind = behind[-1], behind[:-1]
                else:
                    back = next((q for q in self.ways.exits if q['there'] and q['way'] == 0 and q['remembers'] and q['to_map'] == s.row and q['map'] != s.row and q['by'] >> v & 1 and self.ways.land(q['map'])), None)
                    if back is None: return None
                    to = back['map'], back['x'], back['y'], back['level']
            else:
                to = e['to_map'], e['to_x'], e['to_y'], e['to_level']; behind = () if e['way'] == 2 else (behind + ((s.row, s.x, s.y, s.level),))[-KEPT:] if e['remembers'] else behind
            if self.ways.land(to[0]) is None: return None
            at = self.nearest(*to[:3], lambda i, j: self.crosses(v, to[0], i, j)); return None if at is None else State(to[0], *at, facing, behind, self.ways.land(to[0]).on(to[3]), v, s.fleet)
        there = self.ways.take(s[:6], e)
        if there is None: return None
        return self.back(s, there, e, self.left(s, True))

    def back(self, s, there, e, fleet):
        """The state of who took a way on foot: `there`, or in the vehicle that waits on the very square the way leads to."""
        q = self.ways.into(s.row) if e['way'] == 1 and not s.behind else None
        aim = s.behind[-1][:3] if e['way'] == 1 and s.behind else (q['map'], q['x'], q['y']) if q else (e['to_map'], e['to_x'], e['to_y']); land = self.ways.land(aim[0])
        k = self.waiting(s._replace(riding=-1, fleet=fleet), *aim, (0, 1, 2) if not land.inside(*aim[1:]) or land.blocked(*aim[1:], there[5]) else (0, 1))
        return State(*there, -1, fleet) if k is None else State(*aim, *there[3:], k, self.into(fleet, k))

    def arrive(self, s):
        """What comes of having come to a square in a vehicle: (state, the way it took or None)."""
        e = self.way(s); there = self.go(s, e) if e else None; return (there, e) if there else (s, None)

    def step(self, s, d):
        """(state after a step in the direction d, the way it took or None)"""
        land = self.ways.land(s.row); i, j = land.next(s.x, s.y, d, s.level); s = s._replace(facing=d); v = s.riding; to = dict(x=i, y=j, level=land.lifted(i, j, s.level) if land.inside(i, j) else s.level)
        if v >= 0 and self.all[v]['gets_out'] == 1: return self.arrive(s._replace(**to)) if self.crosses(v, s.row, i, j) else (s, None)
        k = self.waiting(s, s.row, i, j, (0,))
        if k is not None: return self.arrive(s._replace(**to, riding=k, fleet=self.into(self.left(s), k)))
        if v < 0 and land.step(s.x, s.y, d, s.level): return self.walked(s, d)
        if v >= 0 and self.crosses(v, s.row, i, j): return self.arrive(s._replace(**to))
        k = next((k for k, c in enumerate(self.all) if k != v and c['gets_in'] == 1 and s.fleet[k][0] and self.crosses(k, s.row, i, j)), None)
        if k is not None: return self.arrive(s._replace(**to, riding=k, fleet=self.into(self.left(s), k)))
        if v < 0: return self.walked(s, d)
        if self.lets_out(v, s.row, i, j, s.level) and land.step(s.x, s.y, d, s.level): return self.walked(s._replace(riding=-1, fleet=self.left(s)), d)
        return s, None

    def walked(self, s, d):
        """A step of who walks, by the rule of module_ways; coming back they may find a vehicle where they left it."""
        there, e = self.ways.step(s[:6], d)
        return (self.back(s, there, e, s.fleet) if e else State(*there, -1, s.fleet)), e

    def ask(self, s):
        v = s.riding
        if v < 0:
            there, e = self.ways.ask(s[:6])
            if e: return self.back(s, there, e, s.fleet), e
            k = self.waiting(s, s.row, s.x, s.y, (2,)); return (s if k is None else s._replace(riding=k, fleet=self.into(s.fleet, k))), None
        e = self.way(s, True); there = self.go(s, e) if e else None
        if there: return there, e
        r = self.rule(s.row, s.x, s.y)
        if r and r['dives'] >> v & 1 and self.ways.land(r['dives_to']):
            at = self.nearest(r['dives_to'], s.x, s.y, lambda i, j: self.crosses(v, r['dives_to'], i, j))
            if at: return s._replace(row=r['dives_to'], x=at[0], y=at[1], level=0), None
        b = self.all[v]['becomes']
        if b is not None and self.says('out', v, s.row, s.x, s.y): return s._replace(riding=b, fleet=self.into(s.fleet[:v] + ((0, *NOWHERE),) + s.fleet[v + 1:], b)), None
        if self.all[v]['gets_out'] == 1 and self.lets_out(v, s.row, s.x, s.y, s.level): return s._replace(riding=-1, fleet=self.left(s)), None
        return s, None

    # -- the cheat
    def on_foot(self, s):
        """The squares who walks reaches without taking a way, each as (x, y, level)."""
        return self.ways.around(s[:6])[0]

    def bodies(self, v, row):
        """{square: (squares of its body, the upper and left square of it)} of everything vehicle v crosses on a map, joined over the sides of squares."""
        if (v, row) not in self._first:
            land = self.ways.land(row); out = {}
            for y in range(land.h):
                for x in range(land.w):
                    if (x, y) in out or not self.crosses(v, row, x, y): continue
                    seen = {(x, y)}; todo = [(x, y)]
                    while todo:
                        p = todo.pop()
                        for d in range(4):
                            q = land.next(*p, d)
                            if q not in seen and self.crosses(v, row, *q): seen.add(q); todo.append(q)
                    for q in seen: out[q] = len(seen), (y, x)
            self._first[v, row] = out
        return self._first[v, row]

    def call(self, s, v):
        """The state after the cheat has called vehicle v; the same when it does not come."""
        if s.riding >= 0: return s
        one = self.all[v]; near = lambda q: (abs(q[0] - s.x) + abs(q[1] - s.y), q[1], q[0])
        if one['gets_in'] == 1: return s._replace(fleet=self.into(s.fleet, v))
        if one['gets_in'] == 2: at = self.nearest(s.row, s.x, s.y, lambda i, j: self.lets_out(v, s.row, i, j, s.level))
        else:
            bodies = self.bodies(v, s.row); shore = {self.ways.land(s.row).next(x, y, d, l) for x, y, l in self.on_foot(s) for d in range(4)} & set(bodies)
            at = min(shore, key=lambda q: (-bodies[q][0], bodies[q][1], *near(q)), default=None)
        if at is None: return s
        fleet = list(s.fleet); fleet[v] = 1, s.row, *at
        if one['becomes'] is not None: fleet[one['becomes']] = 0, *NOWHERE
        return s._replace(fleet=tuple(fleet))

    def called(self):
        """The vehicles the cheat offers: all but those that an earlier one becomes."""
        return [k for k in range(len(self.all)) if not any(self.all[q]['becomes'] == k for q in range(k))]

    # -- a walk that tries everything
    def around(self, s, most=6000):
        """{state: (the one before, the deed)} of what one reaches with the same vehicles, and the deeds that change more than the square: [(key, state, deed, state after)]."""
        seen = {s: None}; todo = collections.deque([s]); found = []; keys = set(); same = lambda a, b: (a.row, a.riding, a.fleet, a.behind) == (b.row, b.riding, b.fleet, b.behind)
        while todo and len(seen) < most:
            p = todo.popleft()
            for deed in (0, 1, 2, 3, 4):
                q, e = self.ask(p) if deed == 4 else self.step(p, deed)
                if e is None and same(p, q):
                    q = q._replace(facing=p.facing) if (q.x, q.y) == (p.x, p.y) else q
                    if q not in seen and not any(q._replace(facing=f) in seen for f in range(4)): seen[q] = p, deed; todo.append(q)
                    continue
                key = p.row, p.riding, q.riding, q.row, deed == 4, e['row'] if e else -1
                if key not in keys: keys.add(key); found.append((key, p, deed, q))
        return seen, found

    def route(self, many, seed=1):
        """[(the deed: 0 to 3 a step, 4 a question, 9 the game begins anew because nothing leads on, 10 + k vehicle k is called; the state after it)]: whatever has been done least comes next, the nearest of it."""
        s, out, used, lots = self.begin, [], collections.Counter(), seed; offered = self.called()
        def do(deed):
            nonlocal s
            s = self.call(s, deed - 10) if deed >= 10 else (self.ask(s) if deed == 4 else self.step(s, deed))[0]; out.append((deed, s))
        while len(out) < many:
            lots = lots * 1103515245 + 12345 & 0x7FFFFFFF
            if s.riding < 0 and offered and (lots >> 8) % 4 == 0: do(10 + offered[(lots >> 16) % len(offered)]); continue
            seen, found = self.around(s)
            if not found:
                if s.riding < 0 and offered and used['stuck'] < 20: used['stuck'] += 1; do(10 + offered[(lots >> 16) % len(offered)]); continue
                if used['anew'] == len(out): break                    # not even from the beginning
                s = self.begin; out.append((9, s)); used['anew'] = len(out); used['stuck'] = 0; continue
            used['stuck'] = 0; key, p, deed, _q = min(found, key=lambda f: (used[f[0]], f[0])); path = [deed]
            while seen[p]: p, by = seen[p]; path.append(by)
            for by in reversed(path):
                do(by)
                if len(out) >= many: break
            used[key] += 1
        return out

    # -- how far one gets when every vehicle comes wherever it can be boarded
    def far(self):
        """{row of maps} one comes to on foot and in vehicles, each of them there wherever one could board it."""
        W = self.ways; seen = set(); rows = set(); todo = [(self.begin.row, self.begin.x, self.begin.y, self.begin.level, -1)]; by_step = [k for k, v in enumerate(self.all) if v['gets_in'] < 2]; asked = [k for k, v in enumerate(self.all) if v['gets_in'] == 2]
        def add(q):
            if q not in seen: seen.add(q); todo.append(q)
        def lead(row, x, y, l, v, ask):
            for e in self.led[row]:
                if not (e['x'] <= x < e['x'] + e['wide'] and e['y'] <= y < e['y'] + e['high']) or e['level'] not in (-1, l) or not W.holds(e) or bool(e['asked']) and not ask: continue
                if (e['by'] >> v & 1 if e['by'] else self.all[v]['enters']) if v >= 0 else not e['by']:
                    if e['way'] == 1:                                # back: one has been there, but for who begins inside
                        back = None if e['by'] and e['rides'] else W.into(row)
                        if back: on = W.land(back['map']).on(back['level']); add((back['map'], *W.land(back['map']).free(back['x'], back['y'], on), on, -1))
                        return True
                    if W.land(e['to_map']) is None: return False
                    if v >= 0 and e['by'] and e['rides']:
                        at = self.nearest(e['to_map'], e['to_x'], e['to_y'], lambda i, j: self.crosses(v, e['to_map'], i, j))
                        if at: add((e['to_map'], *at, W.land(e['to_map']).on(e['to_level']), v))
                    else: on = W.land(e['to_map']).on(e['to_level']); add((e['to_map'], *W.land(e['to_map']).free(e['to_x'], e['to_y'], on), on, -1))
                    return True
            return False
        while todo:
            row, x, y, l, v = todo.pop(); land = W.land(row); rows.add(row)
            for d in range(4):
                i, j = land.next(x, y, d, l); on = land.lifted(i, j, l) if land.inside(i, j) else l
                if v < 0:
                    went = land.step(x, y, d, l)
                    if went or not land.inside(i, j) or land.blocked(i, j, l):
                        if lead(row, i, j, on if went else l, -1, True): continue
                    if went: add((row, i, j, on, -1))
                    for k in by_step:
                        if self.crosses(k, row, i, j) and not lead(row, i, j, on, k, False): add((row, i, j, on, k))
                    continue
                if self.crosses(v, row, i, j):
                    if not lead(row, i, j, on, v, False): add((row, i, j, on, v))
                elif self.all[v]['gets_out'] == 0 and self.lets_out(v, row, i, j, l) and land.step(x, y, d, l) and not lead(row, i, j, on, -1, False): add((row, i, j, on, -1))
            if v < 0:
                for k in asked:
                    if self.lets_out(k, row, x, y, l): add((row, x, y, l, k))
                continue
            r = self.rule(row, x, y); b = self.all[v]['becomes']
            if r and r['dives'] >> v & 1 and W.land(r['dives_to']):
                at = self.nearest(r['dives_to'], x, y, lambda i, j: self.crosses(v, r['dives_to'], i, j))
                if at: add((r['dives_to'], *at, 0, v))
            if b is not None and self.says('out', v, row, x, y): add((row, x, y, l, b))
            if self.all[v]['gets_out'] == 1 and self.lets_out(v, row, x, y, l): add((row, x, y, l, -1))
        return rows


def line(deed, s): return ' '.join(map(str, (deed, s.row, s.x, s.y, s.facing, len(s.behind), s.level, s.riding, *(n for one in s.fleet for n in one))))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('module', nargs='?'); ap.add_argument('--route', type=int, metavar='DEEDS'); ap.add_argument('--out', metavar='FILE'); ap.add_argument('--rule', action='store_true'); ap.add_argument('--seed', type=int, default=1)
    a = ap.parse_args()
    if a.rule: print(RULE); return 0
    if not a.module: ap.error('the folder of a module is needed')
    m = Vehicles(a.module)
    if a.route:
        text = ''.join(line(*r) + '\n' for r in m.route(a.route, a.seed))
        if a.out:
            with open(a.out, 'w', encoding='ascii', newline='\n') as f: f.write(text)
        else: sys.stdout.write(text)
        return 0
    if not m.all: print('%s has no vehicles' % a.module); return 0
    how = ('boarded by a step', 'carried along', 'boarded by asking'), ('left by a step', 'left by asking')
    for k, v in enumerate(m.all):
        maps = sorted(row for row, rules in m.rules.items() if any(r['by'] >> k & 1 for r in rules.values()))
        if k not in m.called(): print('%2d %-28s what another becomes when one asks' % (k, v['name'])); continue
        print('%2d %-28s %s, %s, %d times as quick; crosses squares of %s%s' % (k, v['name'], how[0][v['gets_in']], how[1][v['gets_out']], v['quick'], ', '.join(m.ways.maps[r].get('title') or m.ways.maps[r]['map'] for r in maps) or 'no map', '; there in a new game' if v['there'] else ''))
    foot = m.ways.atlas()[0]; rows = m.far(); print('%s: from %s one reaches %d maps on foot, %d with every vehicle, of %d' % (a.module, m.ways.start, len(foot), len(rows), sum(m.ways.land(i) is not None for i in range(len(m.ways.maps)))))
    return 0


if __name__ == '__main__': sys.exit(main())
