#!/usr/bin/env python3
"""People and chests on the maps of a game module: the reference rule (docs/modules/format.md, "People and chests").

  python3 -B tools/module_people.py MODULE                       who stands on its maps, who walks, who speaks, what its chests hold
  python3 -B tools/module_people.py MODULE --route 6000 [--out F]  a walk of so many steps of the game through its maps, a line a step
  python3 -B tools/module_people.py --rule                       the rule in words

FFSeraph (src/neutral/people.*, travel.*, branch `modules`) walks the same route: after every step of the game everybody must stand on the same
square, looking the same way, as far on the way to the next one, and whoever is spoken to must be the same. The module is only read.
"""
import argparse
import collections
import json
import os
import random
import sys
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import module_ways  # noqa: E402

RULE = """\
The game steps 30 times a second. In each step the party moves first, then everybody on the map in the order of the table `people`. While the
picture changes from one map to another nobody moves, nor while somebody speaks or the menu is open.

WHO IS THERE. Those of the table who are `there` in a new game and whose map it is. They are at their places whenever one comes to the map.
Who is `solid` stands in the way of the party and of everybody else, on the square they stand on and, walking, on the one they walk to as well.
Who is not solid stands in nobody's way. The party stands in the way of everybody who is solid.

WHO WALKS (moves 1). They wait, then try the four directions in an order that is drawn, and take the first that is free: the field's rule for a
step lets them, the square lies in their area and is one of those they keep to (`keeps`, y * width of the map + x; none named: all are), nobody
solid and no chest is on it, the party is not, and no way (`exits`) lies on it, so that a door is never shut by somebody. They look where they
go, and need `pace` steps of the game a square. Then, or when no direction is free, they wait again: `pause` steps, times 80 to 120 in a
hundred, drawn. When one comes to the map everybody first waits a drawn part of their pause.
Who is not solid walks through the party and everybody else.
moves 0 stays; `treads` 1 shows the walk on the spot while they stand, which changes nothing else.

WHAT IS DRAWN BY LOT. A number that begins at (row of the map + 1) * 2654435761 + (how many ways were taken) * 40503, of 32 bits, 1 for 0. For
each lot: x ^= x << 13, x ^= x >> 17, x ^= x << 5; the lot below n is (x >> 8) mod n. A wait is pause * (80 + lot below 41) / 100, whole, at least 1;
the first wait is pause * (lot below 101) / 100 + 1. The order of directions: of those left (up, down, left, right) the one at the place of
a lot below their number, which is then taken out; the next lot is drawn only when that direction is not free.

WHO IS SPOKEN TO. The player asks (Enter, A) while the party stands. The first of these that is there answers:
 1. on the square before one, somebody who has something to say (standing there, or walking from or to it);
 2. a chest that has not been opened, before one or under one's feet;
 3. when the square before one is closed and nobody is on it, the first on the squares behind it (up to 8) whose `over` is at least the number of
    squares between: 1 over a counter, more through a deep grille;
 4. a way that is asked for (tools/module_ways.py --rule).
Who is spoken to and `turns` looks at the party, unless they are walking. Who does not walk about looks again where they looked, when all is said.
Who or what `heals` makes everybody of the party whole in the moment it answers, in the party's places and in the reserve: 1 the HP, 2 the MP, 4 what
ails them, added up (a spring, a bed, a friendly healer).

CHESTS. A `solid` chest closes its square, opened or not. It holds `count` of what has the number `number` in the bag, or `gil`, or a new stone of the kind
`stone` (a row of the table of the door `materia`), or nothing. It is opened when the bag or the stock has room, once: `mark` is what a saved game remembers, and chests with one mark (the same chest on two forms of a map) are
opened together. `closed` and `opened` are the squares of the map's sheets drawn there, 0 for none.

LEVELS AND SEAMS. Everybody and every chest is on one level of the map (`level`, 0 the first), and only who is on the same level stands in the way, answers or is asked. A
lift takes those who walk about onto the other level as it takes the party. On a map that goes round (tools/module_ways.py --rule) the square before one, the ones behind a
counter and the next one of somebody who walks lie beyond the seam; an area is asked with the square one comes to. Who is on no level (-1) is only seen, at one place,
also where the map goes round."""

STEPS = module_ways.STEPS
WALK, DARK = 6, 12          # steps of the game a square of the party takes, and a change of maps
FAR = 8                     # the most squares that may lie between the party and somebody who is spoken to
#: the columns the rule needs, and those it takes when they are there, with what holds without them
PEOPLE = ('map', 'x', 'y', 'figure', 'says')
WHEN = module_ways.WHEN     # what depends on the story
PEOPLE_ALLOWED = {'facing': 1, 'solid': 1, 'turns': 1, 'moves': 0, 'treads': 0, 'pause': 95, 'pace': 12, 'area_x': 0, 'area_y': 0, 'area_wide': 0, 'area_high': 0, 'keeps': (), 'over': 0, 'heals': 0, 'level': 0, 'there': 1, **WHEN}
CHESTS = ('map', 'x', 'y', 'mark')
CHESTS_ALLOWED = {'number': -1, 'count': 1, 'gil': 0, 'stone': -1, 'solid': 1, 'closed': 0, 'opened': 0, 'level': 0, 'there': 1}
#: the kinds builders write them in; `says` holds rows of the table `talk`
PEOPLE_COLUMNS = {'map': 'ref:maps', 'x': 'i16', 'y': 'i16', 'figure': 'ref:figures', 'facing': 'u8', 'solid': 'u8', 'turns': 'u8', 'moves': 'u8', 'treads': 'u8', 'pause': 'u16', 'pace': 'u8',
                  'area_x': 'i16', 'area_y': 'i16', 'area_wide': 'u16', 'area_high': 'u16', 'keeps': 'list:u16', 'over': 'u8', 'heals': 'u8', 'level': 'i8', 'there': 'u8', **{k: 'i32' for k in WHEN}, 'says': 'list:ref:talk'}
CHEST_COLUMNS = {'map': 'ref:maps', 'x': 'i16', 'y': 'i16', 'mark': 'u16', 'number': 'i32', 'count': 'u16', 'gil': 'u32', 'stone': 'i32', 'solid': 'u8', 'closed': 'u16', 'opened': 'u16', 'level': 'u8', 'there': 'u8'}
TALK_COLUMNS = {'speaker': 'text', 'text': 'text'}


class Talk(dict):
    """For builders: the table `talk` while it is filled, every page once."""
    def of(self, pages): return [self.setdefault(p, len(self)) for p in pages if p[1]]
    def rows(self): return [{'speaker': a, 'text': b} for a, b in self]


def kinds(columns, rows):
    """For builders: the kinds of the common columns that these rows have."""
    return {k: v for k, v in columns.items() if rows and k in rows[0]}


def behind(open_, x, y):
    """For builders without a word of their game about counters: 1 when nobody can stand beside (x, y), but somebody behind one closed square. `open_(x, y)`: a square of the map one may stand on."""
    return int(not any(open_(x + dx, y + dy) for dx, dy in STEPS) and any(open_(x + 2 * dx, y + 2 * dy) for dx, dy in STEPS))


def of_recipe(book, source, said, holds, talk=None):
    """The tables `people`, `talk` and `chests` of a recipe whose squares are set by hand beside the game's own places (VII, VIII, IX). `people`: map, at (squares [x, y]; more than one for something wide, such as a spring), figure (a name of
    `figures`, or null) and what stands in PEOPLE_ALLOWED; `chests`: map and at. The game says the rest: `said(person)` gives the pages [(speaker, text)], `holds(chest)` {mark, number, count, gil, stone}. `chest_pictures`: the sheet with a closed
    and an opened chest that the builder puts behind the sheets of every map that has chests, and behind those two the pictures of `more` (name), which a chest may name as its `picture`: that one is gone when it is taken.
    `talk`: the lines another table of the module has already (tools/module_fights.py)."""
    lands = {m['name']: m for m in book['maps']}; row = {m['name']: i for i, m in enumerate(book['maps'])}; figures = [f['name'] for f in book['figures']]; facings = 'up', 'down', 'left', 'right'; talk = Talk() if talk is None else talk; P, C = [], []
    for n, p in enumerate(book.get('people', [])):
        says = talk.of(said(p)); more = {k: p.get(k, list(v) if v == () else v) for k, v in PEOPLE_ALLOWED.items() if k != 'facing'}
        for x, y in p['at']:
            if not (0 <= y < len(lands[p['map']]['walls']) and 0 <= x < len(lands[p['map']]['walls'][0])): raise ValueError('somebody of the recipe (%d) stands beside the map %s' % (n, p['map']))
            P.append({'map': row[p['map']], 'x': x, 'y': y, 'figure': figures.index(p['figure']) if p['figure'] else None, 'facing': facings.index(p.get('facing', 'down')), **more, 'says': says})
    pictures = book.get('chest_pictures')
    for n, c in enumerate(book.get('chests', [])):
        land = lands[c['map']]; (x, y), = c['at']; sheet = len(land['sheets']) * 256
        own = 2 + [q['name'] for q in pictures['more']].index(c['picture']) if c.get('picture') else 0
        if land['walls'][y][x] == '#': raise ValueError('chest %d of the recipe stands on a closed square of %s' % (n, c['map']))
        C.append({'map': row[c['map']], 'x': x, 'y': y, **{k: v for k, v in CHESTS_ALLOWED.items() if k in ('number', 'count', 'gil', 'stone')}, 'solid': c.get('solid', 1), **holds(c), 'closed': sheet + 1 + own if pictures else 0, 'opened': 0 if own or not pictures else sheet + 2})
    make = lambda name, columns, rows, what: {'table': name, 'source': dict(source, **{'from': what}), 'columns': columns, 'rows': rows}
    return {'people': make('people', kinds(PEOPLE_COLUMNS, P), P, "who stands where: the game's own scripts; the squares by hand beside the game's places (the recipe)"), 'talk': make('talk', TALK_COLUMNS, talk.rows(), "the game's own lines, chosen by number in the recipe"),
            'chests': make('chests', kinds(CHEST_COLUMNS, C), C, "what they hold and the mark they are remembered by: the game's own scripts; the squares by hand beside the game's places (the recipe)")}


class Lots:
    def __init__(self, row, arrivals): self.x = ((row + 1) * 2654435761 + arrivals * 40503) & 0xFFFFFFFF or 1

    def below(self, n):
        x = self.x; x ^= x << 13 & 0xFFFFFFFF; x ^= x >> 17; x ^= x << 5 & 0xFFFFFFFF; self.x = x
        return (x >> 8) % n


class Somebody:
    def __init__(self, r, lots, land):
        self.r = r; self.x, self.y, self.facing = r['x'], r['y'], r['facing']; self.elapsed = 0; self.walking = False; self.land = land; self.level = land.on(r['level']) if r['level'] >= 0 else -1
        self.wait = r['pause'] if lots is None else r['pause'] * lots.below(101) // 100 + 1 if r['moves'] == 1 else 0

    def to(self): return self.land.next(self.x, self.y, self.facing, self.level)
    def on(self, x, y, level): return self.level == level and ((self.x, self.y) == (x, y) or self.walking and self.to() == (x, y))


class Town(module_ways.Ways):
    """A module's maps with everybody on them, a step of the game at a time."""
    def __init__(self, folder):
        super().__init__(folder); m = json.load(open(os.path.join(folder, 'module.json'), encoding='utf-8'))
        def table(name):
            if name not in m['tables']: return []
            with open(os.path.join(folder, m['tables'][name]), encoding='utf-8') as f: return json.load(f)['rows']
        self.talk = table('talk'); self.people = self.common(table('people'), PEOPLE, PEOPLE_ALLOWED); self.chests = self.common(table('chests'), CHESTS, CHESTS_ALLOWED)
        self.row, self.x, self.y, self.facing, self.behind, self.level = self.begin; self.walking = 0; self.wary = False; self.blocked = False; self.arrivals = 0; self.dark = 0; self.next = None; self.marks = set(); self.turned = None; self.heard = -1
        self.come()

    @staticmethod
    def common(rows, needed, allowed): return [{**allowed, **{k: r[k] for k in (*needed, *allowed) if k in r}, 'row': i} for i, r in enumerate(rows)] if rows and all(k in rows[0] for k in needed) else []

    def come(self):
        land = self.land(self.row); lots = self.lots = Lots(self.row, self.arrivals)
        self.here = [Somebody(r, lots, land) for r in self.people if r['there'] and r['map'] == self.row and self.holds(r) and land.inside(r['x'], r['y'])]
        self.boxes = [c for c in self.chests if c['there'] and c['map'] == self.row and land.inside(c['x'], c['y'])]

    # what tools/module_scenes.py knows more of
    def speaks(self, p): return bool(p.r['says'])
    def asked(self, i, j): return False                               # a scene on the squares

    def stands(self, row, x, y, level):
        """For who looks for a way and has been stopped before: a square closed for good, by somebody who stays there or by a chest."""
        return self.wary and any(p['there'] and p['solid'] and p['map'] == row and (p['x'], p['y'], self.land(row).on(p['level'])) == (x, y, level) and not p.get('moves') for p in self.people + self.chests)

    def taken(self, x, y, level, but=None):
        return any(p is not but and p.r['solid'] and p.on(x, y, level) for p in self.here) or any(c['solid'] and (c['x'], c['y'], self.land(self.row).on(c['level'])) == (x, y, level) for c in self.boxes)

    def party_on(self, x, y, level): return self.level == level and ((self.x, self.y) == (x, y) or bool(self.walking) and self.land(self.row).next(self.x, self.y, self.facing, self.level) == (x, y))

    def step_of_the_game(self, held):
        """held: a direction, or None."""
        if self.turned: self.turned[0].facing = self.turned[1]; self.turned = None
        if self.dark:
            if self.dark == DARK // 2: self.row, self.x, self.y, self.facing, self.behind, self.level = self.next; self.arrivals += 1; self.walking = 0; self.blocked = False; self.come()
            self.dark = (self.dark + 1) % (DARK + 1)
            return
        land = self.land(self.row); stood, faced = self.blocked, self.facing
        if not self.walking:
            self.blocked = False
            if held is not None:
                self.facing = held; i, j = land.next(self.x, self.y, held, self.level)
                if land.step(self.x, self.y, held, self.level) and not self.taken(i, j, self.level): self.walking = 1
                else: self.blocked = True
        else: self.walking += 1
        e = None
        if self.walking == WALK:
            self.x, self.y = land.next(self.x, self.y, self.facing, self.level); self.walking = 0; self.level = land.lifted(self.x, self.y, self.level); e = self.at(self.row, self.x, self.y, False, self.level)
        elif self.blocked and (not stood or faced != self.facing):
            i, j = land.next(self.x, self.y, self.facing, self.level)
            if not land.inside(i, j) or land.blocked(i, j, self.level): e = self.at(self.row, i, j, False, self.level)
        if e: self.go(e)
        if not self.dark:
            for p in self.here: self.move(p, land)

    def go(self, e):
        there = self.take((self.row, self.x, self.y, self.facing, self.behind, self.level), e)
        if there: self.next = there; self.dark = 1
        return bool(there)

    def move(self, p, land):
        r = p.r
        if p.walking:
            p.elapsed += 1
            if p.elapsed >= r['pace']: p.x, p.y = p.to(); p.level = land.lifted(p.x, p.y, p.level); p.walking = False; p.elapsed = 0; p.wait = self.pause(r)
            return
        if r['moves'] != 1: return
        p.wait -= 1
        if p.wait > 0: return
        left = [0, 1, 2, 3]
        while left:
            d = left.pop(self.lots.below(len(left)))
            if self.free(p, land, d): p.facing = d; p.walking = True; p.elapsed = 0; return
        p.wait = self.pause(r)

    def pause(self, r): return max(1, r['pause'] * (80 + self.lots.below(41)) // 100)

    def free(self, p, land, d):
        r = p.r; i, j = land.next(p.x, p.y, d, p.level)
        if r['area_wide'] and not (r['area_x'] <= i < r['area_x'] + r['area_wide'] and r['area_y'] <= j < r['area_y'] + r['area_high']): return False
        if r['keeps'] and j * land.w + i not in r['keeps']: return False
        if not land.step(p.x, p.y, d, p.level) or self.at(self.row, i, j, False, p.level) or self.at(self.row, i, j, True, p.level): return False
        return not r['solid'] or not self.taken(i, j, p.level, p) and not self.party_on(i, j, p.level)

    def ask(self):
        """Who or what answers: the row of `people`; -2 - the row of `chests`; -1 nobody (a way that is asked for may be taken)."""
        if self.turned: self.turned[0].facing = self.turned[1]; self.turned = None
        if self.dark or self.walking: return -1
        land = self.land(self.row); level = self.level; i, j = land.next(self.x, self.y, self.facing, level)
        p = next((p for p in self.here if self.speaks(p) and p.on(i, j, level)), None)
        if p is None:
            c = next((c for c in self.boxes if c['mark'] not in self.marks and land.on(c['level']) == level and (c['x'], c['y']) in ((i, j), (self.x, self.y))), None)
            if c: self.marks.add(c['mark']); return -2 - c['row']
            if land.inside(i, j) and land.blocked(i, j, level) and not any(p.on(i, j, level) for p in self.here):
                p = next((p for k in range(1, FAR + 1) for p in self.here if self.speaks(p) and p.r['over'] >= k and p.on(*land.next(self.x, self.y, self.facing, level, k + 1), level)), None)
        if p is None:
            if self.asked(i, j): return -1
            e = self.at(self.row, self.x, self.y, True, level) or self.at(self.row, i, j, True, level)
            if e: self.go(e)
            return -1
        if p.r['turns'] and not p.walking:
            if p.r['moves'] != 1: self.turned = p, p.facing
            p.facing = self.facing ^ 1
        return p.r['row']

    def state(self):
        """The party as numbers, and a sum over everybody on the map."""
        all_ = ' '.join(f"{p.r['row']} {p.x} {p.y} {p.facing} {int(p.walking)} {p.elapsed}" + (f' {p.level}' if p.level else '') for p in self.here)
        return (self.row, self.x, self.y, self.facing, self.walking, self.dark, len(self.behind), zlib.crc32(all_.encode()), *([self.level] if self.level else []))


def route(town, many, seed=1):
    """A walk that looks for ways it has taken least, for people and for chests: [(what is held or 4 for a question, 5 for nothing; who answered; the state after it)]."""
    dice = random.Random(seed); used = collections.Counter(); out = []; plan = []; stopped = 0

    def tick(held): town.step_of_the_game(held); out.append((5 if held is None else held, -1, *town.state()))

    def ask(): heard = town.ask(); out.append((4, heard, *town.state()))

    while len(out) < many:
        if town.dark or town.walking: tick(dice.choice((None, town.facing, dice.randrange(4)))); continue
        if not plan:
            seen, ways = town.around((town.row, town.x, town.y, town.facing, town.behind, town.level)); land = town.land(town.row); goals = []
            for n, (p, d) in ways.items(): goals.append((used['way', n], town.far(seen, p), ('way', n), p, d))
            for p in town.here + town.boxes:
                x, y, on, row = (p.x, p.y, p.level, ('one', p.r['row'])) if isinstance(p, Somebody) else (p['x'], p['y'], land.on(p['level']), ('chest', p['row']))
                near = [((*land.next(x, y, d ^ 1, on, k), on), d) for d in range(4) for k in range(1, 2 + (p.r['over'] if isinstance(p, Somebody) else 0)) if (*land.next(x, y, d ^ 1, on, k), on) in seen]
                if near: q, d = min(near, key=lambda c: town.far(seen, c[0])); goals.append((used[row], town.far(seen, q), row, q, 'a%d' % d))
            if not goals: tick(dice.randrange(4)); continue
            _n, _far, row, p, d = min(goals); used[row] += 1; path = []
            while seen[p]: p, by = seen[p]; path.append(by)
            plan = [*reversed(path), d]; tries = 0
        by = plan[0]
        if isinstance(by, str) and by[0] == 'a':
            if by != 'a': tick(int(by[1]))                 # look at them; who has gone is not run after
            while town.walking: tick(None)
            if not town.dark: ask()
            plan = []
            continue
        before = town.x, town.y, town.row; tick(by)
        while (town.walking or town.dark) and len(out) < many: tick(by if town.walking else None)
        if (town.x, town.y, town.row) == before:
            tries += 1                                     # somebody stands there: wait, then think again
            for _ in range(dice.randrange(12)): tick(None)
            if tries > 3: plan = []; stopped += 1; town.wary = stopped > 99
        else: plan.pop(0)
        if plan and town.row != before[2]: plan = []
    return out[:many]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('module', nargs='?'); ap.add_argument('--route', type=int, metavar='STEPS'); ap.add_argument('--out', metavar='FILE'); ap.add_argument('--rule', action='store_true'); ap.add_argument('--begin', metavar='MAP', help='begin the route on another map')
    a = ap.parse_args()
    if a.rule: print(RULE); return 0
    if not a.module: ap.error('the folder of a module is needed')
    town = Town(a.module)
    if a.begin:
        town.start = a.begin; row = next(i for i, r in enumerate(town.maps) if r['map'] == a.begin); town.row, town.x, town.y, town.facing, town.behind, town.level = row, *town.land(row).start, (), 0; town.come()
    if a.route:
        text = ''.join(' '.join(map(str, s)) + '\n' for s in route(town, a.route))
        if a.out:
            with open(a.out, 'w', encoding='ascii', newline='\n') as f: f.write(text)
        else: sys.stdout.write(text)
        return 0
    P = [p for p in town.people if p['there']]; C = [c for c in town.chests if c['there']]
    print(f"{a.module}: {len(P)} people in a new game ({len(town.people)} in all) on {len({p['map'] for p in P})} maps; {sum(p['moves'] == 1 for p in P)} walk about, {sum(bool(p['says']) for p in P)} have something to say, "
          f"{sum(p['figure'] is None for p in P)} are not seen; {len(C)} chests, {len({c['mark'] for c in C})} marks, {sum(c['gil'] > 0 for c in C)} with gil")
    return 0


if __name__ == '__main__': sys.exit(main())
