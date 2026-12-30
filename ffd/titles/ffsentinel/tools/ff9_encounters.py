#!/usr/bin/env python3
"""Battles met on the way in Final Fantasy IX (PlayStation) as a rule that runs: the danger that grows with the way, and which battle comes.

  python3 -B tools/ff9_encounters.py --bench DISC [--cases 20000]   # the rule here against the game's own program
  python3 -B tools/ff9_encounters.py --list DISC [FIELD ...]        # what waits in a field, and how far one gets before it comes

Read in the main program (disc 1): 80038D3C the check, 8004A06C what a place begins with (its last part, 8007AE4C and 8007AE50), 800495xx its caller, which adds the way the leader has gone in
that round of the scripts [HIGH: equal on the bench]. A field's script says what comes: command 3Ch four battles and which of four ways to choose among them, command 57h how fast the danger grows.

A place begins with 1440 units of way to go before anything is counted; from then on every stretch of more than 960 units is a check. It adds the field's rate to the danger, and a throw (0 to 255)
below an eighth of the danger brings a battle: a second throw chooses one of the four, and when it is the one before, it is thrown for once more. A battle's own script begins like a place, so
after a battle the way counts from the beginning again. Read-only.
"""
import argparse, bisect, collections, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

BEFORE, STRETCH = 1440, 960          # the way until the counting begins; how much of it there is between two checks
CHOICES = 0x8006E648                 # four ways to choose among the four battles, each as three bounds and FFh
RATE, COMING = 0x57, 0x3C            # the scripts' commands
#: how much way a square of a module's map is. The ground of the eleven fields of the module over the squares one can walk on their maps gives 217 to 361 units, 295 in the middle [MEDIUM: Record Keeper has
#: drawn the places anew]; the leader runs 60 units in a round
SQUARE = 300


class Road:
    """What is kept between two steps. `seed`: of the throws here; the game takes them from its row of chance (8004BF20)."""
    def __init__(self, way=-BEFORE, danger=0, last=0, seed=1): self.way, self.danger, self.last, self.seed = way, danger, last, seed

    def state(self): return [self.way, self.danger, self.last]

    def wake(self): self.way, self.danger = -BEFORE, 0

    def throw(self): self.seed = self.seed * 1664525 + 1013904223 & 0xFFFFFFFF; return self.seed >> 24


def check(road, rate, battles, upto, throw):
    """80038D3C: the battle that comes, or None. `upto`: the three bounds of the way to choose."""
    if road.way <= STRETCH: return None
    road.way = 0; road.danger += rate
    if not throw() < road.danger >> 3: return None
    road.danger = 0; one = lambda: battles[bisect.bisect_right(upto, throw())]; battle = one()
    if battle == road.last: battle = one()
    road.last = battle; return battle or None


#: the table `encounters` of a module: what comes on a map (or on the part x, y, wide, high; wide 0: all of it)
COLUMNS = {'map': 'ref:maps', 'x': 'u16', 'y': 'u16', 'wide': 'u16', 'high': 'u16', 'rate': 'u8', 'battles': 'list:u16', 'upto': 'list:u8'}


def find(rows, where, x, y): return next((q for q in rows if q['map'] == where and (not q['wide'] or q['x'] <= x < q['x'] + q['wide'] and q['y'] <= y < q['y'] + q['high'])), None)


def square(road, row):
    """A square of a module's map is walked."""
    road.way += SQUARE; return check(road, row['rate'], row['battles'], row['upto'], road.throw)


def coming(disc, field):
    """(rate, which way to choose, the four battles) as the field's scripts say it first, or None."""
    import ff9_script
    s = ff9_script.of(disc, ff9_script.FIELDS, field); rate = four = None
    for _e, _k, a, b in s.functions():
        for c in s.function(a, b):
            if c.op == RATE and rate is None and isinstance(c.args[0], int): rate = c.args[0]
            if c.op == COMING and four is None and all(isinstance(q, int) for q in c.args): four = c.args
    return (rate, four[0], list(four[1:])) if rate and four else None


def bounds(disc, n):
    at = CHOICES - 0x80010000 + 4 * (n & 3); return list(disc.program()[at:at + 3])


def rows_of(disc, book):
    """The rows of `encounters` for a recipe: every map whose field has battles that come."""
    out = []
    for n, m in enumerate(book['maps']):
        c = coming(disc, m['field'])
        if c: out.append({'map': n, 'x': 0, 'y': 0, 'wide': 0, 'high': 0, 'rate': c[0], 'battles': c[2], 'upto': bounds(disc, c[1])})
    return out


def made_up_rows(r, maps, battles):
    """Rows of no game: the first map has a part of its own."""
    def row(n, at): return {'map': n, 'x': at[0], 'y': at[1], 'wide': at[2], 'high': at[3], 'rate': r.choice((40, 90, 200)), 'battles': [r.randrange(1, battles) for _k in range(4)], 'upto': sorted(r.randrange(1, 255) for _k in range(3))}
    return [row(0, (0, 0, 3, 3))] + [row(n, (0, 0, 0, 0)) for n in range(maps)]


def far(row, times=4000, seed=3):
    """How many squares one gets, on the average."""
    r = random.Random(seed); road = Road(seed=r.randrange(1 << 32)); n = met = 0
    while met < times:
        n += 1
        if square(road, row): met += 1; road.wake()
    return n / met


def bench(disc, cases, seed=5):
    import r3000
    r = random.Random(seed); m = r3000.Machine(); m.load(0x80010000, disc.program()); m.r[28] = 0x80070514; put = lambda a, n, v: m._put(a, n, v & (1 << 8 * n) - 1); get = m._get; G, S, P = 0x80140000, 0x80141000, 0x80150000
    put(0x8006794C, 4, G); put(G + 0x1C, 4, S); put(0x8007AECC, 4, P); put(0x8007B708, 4, 1); chosen = []; m.hooks[0x80021660] = lambda m: chosen.append(m.r[4]) or 0; road = Road(); wrong = []; met = checks = 0
    for case in range(cases):
        n = r.randrange(4); battles = [r.choice((r.randrange(1000), 67)) for _k in range(4)]; rate = r.choice((0, 22, 128, 255, r.randrange(256))); on = r.random() < .97
        if r.random() < .2: road = Road(r.randrange(-1500, 3000), r.randrange(3000), r.choice(battles))
        else: road.way += r.randrange(400)
        row = [r.randrange(256) for _k in range(8)]; m.write(0x8007B724, bytes(row)); put(0x8007B720, 4, 0x8007B724); put(P + 0x16EC, 1, on); put(P + 0x16EF, 1, rate); put(0x8007AE4C, 4, road.way); put(0x8007AE50, 4, road.danger); put(0x8007AE54, 4, road.last)
        for i, b in enumerate(battles): put(0x8007AE40 + 2 * i, 2, b)
        put(0x8007AE48, 1, n | r.randrange(64) << 2); del chosen[:]; m.call(0x80038D3C); way = get(0x8007AE4C, 4); theirs = [way - (way >> 31 << 32), get(0x8007AE50, 4), get(0x8007AE54, 4)], (chosen or [None])[0], get(0x8007B720, 4) - 0x8007B724
        before = road.state(); used = iter(row); left = [8]; throw = lambda: left.__setitem__(0, left[0] - 1) or next(used); mine = check(road, rate, battles, bounds(disc, n), throw) if on else None
        checks += road.way == 0; met += mine is not None
        if theirs != (road.state(), mine if mine or not chosen else 0, 8 - left[0]): wrong.append((case, before, rate, battles, row, theirs, road.state(), mine))
    return checks, met, wrong


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A = ap.add_argument; A('--bench'); A('--list', nargs='+'); A('--cases', type=int, default=20000); a = ap.parse_args()
    import ff9_psx
    if a.bench:
        checks, met, wrong = bench(ff9_psx.Disc(a.bench), a.cases); print('%d cases, %d checks, %d battles: %s' % (a.cases, checks, met, 'all equal' if not wrong else '%d are not equal, the first: %s' % (len(wrong), wrong[0],))); return bool(wrong)
    if a.list:
        d = ff9_psx.Disc(a.list[0])
        for f in map(int, a.list[1:]) if a.list[1:] else sorted(d.folders[4]):
            c = coming(d, f)
            if c: q = {'rate': c[0], 'battles': c[2], 'upto': bounds(d, c[1])}; print('field %4d: rate %3d, battles %s below %s: about every %d squares' % (f, c[0], ', '.join(map(str, c[2])), ', '.join(map(str, q['upto'])), far(q)))
        return 0
    ap.print_help(); return 0


if __name__ == '__main__': sys.exit(main())
