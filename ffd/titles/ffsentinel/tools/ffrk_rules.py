#!/usr/bin/env python3
"""Final Fantasy Record Keeper: the rules of battle, written again in Python. Stdlib only.

  python3 -B tools/ffrk_rules.py --bench CODE [--cases N] [--seed S]    compare every rule with the game's own program
  python3 -B tools/ffrk_rules.py --battles CODE [--count N]             whole battles of the game's program against these rules
  python3 -B tools/ffrk_rules.py --hit ATK DEF FACTOR                   range of one physical attack on an enemy

CODE is the folder that `ffrk_cache.py DUMP --code CODE` writes; it stays local. --bench and --battles need Node.js: the program
tools/ffrk_bench.js loads the game's modules without its pictures, feeds them numbers of its own and prints what they answer.

Source: the global edition's program of 2022-09-11, modules scenes/battle/... (named beside each rule). rnd(n) is a whole number
0..n from the game's one source of chance, util.randomInt. All stats are those of the fight, after boosts and breaks.
Element, resistance and break tables of enemies come from the server and are no part of the program.
"""
import argparse, json, math, os, subprocess, sys

INF = float('inf')
MIN_DAMAGE = 5
CAP = 9999; CAP_STEP = 10000; CAP_LEVELS = 9                     # Conf.DEFAULT_DAMAGE_THRESHOLD and its steps: 9,999 to 99,999
ROW = {(1, 1): 10, (1, 2): 5, (2, 1): 5, (2, 2): 3}               # (attacker, target), 1 front, 2 back; tenths
WIDE = {2, 102, 103, 104, 105}                                    # ranges whose power is not divided: all, 2 to 5 neighbours


def lot(rnd, percent):
    """util.lotByFraction: true in `percent` of 100 cases; the drawn number is 0..99."""
    return rnd(99) < (percent or 0)


def pick(rnd, weights):
    """util.lot: the place of the drawn weight. Fails when the sum is 0."""
    s = rnd(int(sum(weights)) - 1)
    for i, w in enumerate(weights):
        s -= w or 0
        if s < 0: return i


# ---- stats (util/ParamCalculator, ActorParamHolder) ------------------------------------------------------------------------------
SOFT = {'atk': ((2.5, .3), (.35, 1.1)), 'matk': ((2.5, .3), (.35, 1.1)), 'mnd': ((2.5, .3), (.35, 1.1)),
        'def': ((4.5, 1.05), (.3, 1.5)), 'mdef': ((4.5, 1.05), (.3, 1.5)), 'atkSaCoef': ((1, .3), (.35, 1.1))}
HARD = {'def': (.2, 9), 'mdef': (.2, 9), 'atkSaCoef': (.3, 1)}


def boost_rate(stat, boosts):
    """Factor of all percent changes of one stat. boosts: [(kind, percent)], kind 1 status, 2 result.
    Changes multiply; the product of kind 1 is bent beyond two thresholds and held inside hard limits, that of kind 2 is not."""
    out = 1
    for kind in sorted({k for k, _ in boosts}):
        r = 1
        for k, p in boosts:
            if k == kind: r = r * (100 + p) / 100
        if kind == 1:
            (up, a), (low, b) = SOFT.get(stat, ((INF, 0), (0, 0)))
            if r > up: r = up + a * math.log(r - up + 1)
            elif 0 < r < low: r = low - b * math.log10(low - r + 1)
            lo, hi = HARD.get(stat, (.3, 3)); r = min(max(r, lo), hi)
        out *= r
    return out


def stat_now(stat, base, boosts, amounts=()):
    return math.floor(base * boost_rate(stat, boosts)) + math.floor(sum(amounts)) if boosts or amounts else base


def element_def(base, by_attach, by_status):
    """Factor of an element on a target after element resistance changes (ActorParamHolder/ElementDefAttributeMap): two kinds of
    changes, each summed; only the one of statuses is held in -6..6. The result is rounded to the nearest factor of the server's table."""
    return base - by_attach - max(-6, min(6, by_status))


def element_bonus(base, *changes): return base + max(-60, min(60, sum(changes)))          # ActorParamHolder/MatkElementMap


# ---- damage (util/DamageCalculator) ----------------------------------------------------------------------------------------------
def hit_chance(acc, eva, blind=False):
    return math.floor(max(min((8 * acc - 6 * eva) / 35 + 90, 100) * ((25 if blind else 100) / 100), 20))


def soft(x, low, least, high, most):
    """util/TanhAttenuator: straight between two thresholds, then ever flatter towards a limit."""
    if x < low: d = low - least; return low + (d * math.tanh((x - low) / d) if d else math.nan)
    if x > high: d = most - high; return high + d * math.tanh((x - high) / d)
    return x


def bonus_sum(*percent):
    """Element equipment, attached element and chain field are added, not multiplied; beyond 2.6 the sum is bent towards 3.2."""
    return soft((100 + sum(p - 100 for p in percent)) / 100, 0, 0, 2.6, 3.2)


def power(x, exponent, cap, soft_point, limit):
    """min(x^exponent, cap); at the cap it grows on, slowly: cap^(((x/soft point)^2)^0.05), up to the limit."""
    b = min(x ** exponent, cap)
    return min(cap ** (((x / soft_point) ** 2) ** .05), limit) if b >= cap else b


def spread(rnd): return 1 + 3 * rnd(100) ** 2 / 1e6                # up to 3 % more, small bonuses are the likely ones


def by_number(target_range, targets): return 100 if target_range in WIDE else max(100 - 10 * (targets - 1), 1)


def physical(rnd, atk, defence, factor, foe=True, acc=100, eva=0, crit=0, crit_factor=150, base_def=None, rows=(1, 1), indirect=False,
             target_range=1, targets=1, element=10, equip=100, attach=100, field=100, sure=False, sure_crit=False, no_def=False,
             no_def_boost=False, exponent=None, defending=False, hittable=True, blind=False, adjust=None):
    """(damage before the hooks, critical?) or None for a miss. factor in percent, element in tenths. foe: the target is an enemy."""
    if not hittable: return None
    if not sure and not lot(rnd, hit_chance(acc, eva, blind)): return None
    a = atk ** (exponent / 100) if exponent else atk
    d = 1 if no_def else base_def if no_def_boost else defence
    c = sure_crit or lot(rnd, crit)
    if foe and adjust: a = adjust(a) or a
    if foe: v = MIN_DAMAGE + power(a, 1.3, 6000, 806, 7400) * min((a / d) ** .5, 1000) * factor / 100
    else: v = MIN_DAMAGE + min(a ** 1.3, 2000) * min((a / d ** 1.2) ** .7, 1000) * factor / 100
    row = 10 if indirect else ROW[rows]
    return (v * (element / 10) * (by_number(target_range, targets) / 100) * ((crit_factor if c else 100) / 100) * (row / 10)
            * ((5 if defending else 10) / 10) * bonus_sum(equip, attach, field) * spread(rnd)), c


def magic(rnd, kind, stat, mdef, factor, foe=True, base_mdef=None, target_range=1, targets=1, element=10, equip=100, attach=100,
          field=100, no_def=False, no_def_boost=False, exponent=None, defending=False, hittable=True, least=0):
    """kind: black (MAG), white (MND), summon (MAG), ninja (MAG). Magic never misses by chance and has no critical hits here."""
    if not hittable: return None
    s = stat ** (exponent / 100) if exponent else stat
    d = 1 if no_def else base_mdef if no_def_boost else mdef
    if kind == 'ninja':
        v = min(s ** 1.15, 30) * min((s / d) ** .5, 1000) if foe else min(s ** 1.15, 2000) * min((s / d ** 1.2) ** .7, 1000)
    elif foe: v = power(s, 1.15, 3000, 1056, 3920) * min((s / d) ** .5, 1000)
    elif kind == 'summon': v = min(s ** 1.15, 2000) * min((s / d) ** .5, 1000)
    else: v = min(s ** 1.15, 2000) * min((s / d ** 1.2) ** .7, 1000)
    v = MIN_DAMAGE + v * factor / 100
    if kind == 'summon': v = max(v, MIN_DAMAGE + min((1 / d) ** .05, 1000) * least)
    return (v * (element / 10) * (by_number(target_range, targets) / 100) * ((5 if defending else 10) / 10)
            * bonus_sum(equip, attach, field) * spread(rnd))


def heal(mnd, factor): return -factor * (5 + mnd ** .75 / 256 * 100)
def item(max_hp, percent): return min(math.ceil(max(-max_hp * percent / 100, -CAP)), -1)     # potion 10, hi 25, X 50
def uses(most, percent): return -math.ceil(most * percent / 100)                              # ether 20, turbo ether 33


def by_hp_left(rate):
    """Attacks that grow as the attacker's HP falls (SITUATIONAL_RECALCULATE_DAMAGE); rate in percent."""
    if rate >= 70: f = .9 + (100 - rate) / 100 / 3
    elif rate >= 40: f = 1 + (70 - rate) / 100 / 3
    elif rate >= 20: f = 1.1 + (40 - rate) / 100 / 2
    else: f = 1.2 + (20 - rate) / 100 * 2 / 1.5
    return min(f, 1.4)


def capped(damage, level=0):
    """The last step: 9,999 and 10,000 more for every level that attack, statuses and materia give (0..9)."""
    top = CAP + CAP_STEP * min(max(level, 0), CAP_LEVELS); d = min(max(damage, -top), top)
    return math.floor(d) if d > 0 else min(math.ceil(d), -1) if d < 0 else 0


def chain(count): return (101 + count) / 100                       # ComboHelper: the first hit already counts, 1.02


# ---- damage factors and attack that depend on the fight (util/DamageCalculateParamAdjuster) -------------------------------------
def atk_from_def(atk, defence, base_def): return atk * .3 + base_def * min((defence / base_def) ** .18, 1.8) * .7
def atk_from_hp(atk, rate, slope, most): return (1 - (2 / (1 + math.exp(-rate * slope)) - 1)) * most + atk


def atk_valiant(atk, rate):
    b = atk / .9
    if rate > .3: r = b + (b * 1.07 - b) * ((1 - rate) / .7)
    elif rate > .2: r = b * 1.07 + (b * 1.13 - b * 1.07) * ((1 - rate - .7) / .1)
    elif rate > 0: r = b * 1.13 + (b * 1.5 - b * 1.13) * ((1 - rate - .8) / .2) ** 1.5
    else: r = atk
    return min(r, atk * 1.4)


def factor_hits_taken(low, high, slope, count): return (low - high) * (1 - math.e ** (-slope * count)) + high
def factor_uses(count, high, low, slope): return (1 / (1 + math.exp(-count * (slope / 10))) * 2 - 1) * (high - low) + low
def factor_doom(count, high, low, slope): return math.exp(-count * slope / 1e4) * (high - low) + low
def factor_hp(rate, slope, high, low): return min(math.exp(-(rate - 1) * slope / 1e4) * (high - low) + low, high)
def factor_enemies(alive, few, many, slope): return few + (many - few) * math.exp(-(alive - 1) * slope / 100)
def factor_gauge(points, thousandths, start, least): return max(thousandths * .001 * points + start, least)
def factor_atk(atk, factor, a, b, c): return math.floor((1 + min((1 / (1 + math.exp(-atk / 1e3 * (a / 100))) * 2 - 1) * (b / 100), c / 100)) * factor)


# ---- statuses, time, gauges ------------------------------------------------------------------------------------------------------
def status_chance(factor, foe=True, resistance=0, skill=100):
    """Percent of a status with `factor`; 998 and more never fail. skill: atkSaCoef of the attacker. foe: an enemy is immune when it
    has any resistance entry for the status."""
    if foe and resistance: return 0
    if factor >= 999 or factor == 998: return 100
    return min(factor if foe else 3 + factor / (resistance or 1) * 3, 100) * skill / 100


def atb_time(speed): return max(math.floor(4500 - speed / .15), 1)                # milliseconds to a full bar (ActorBase.getAtbTime)
def step(ms, factor): return math.floor(ms * factor / 100)                         # BattleTimeMgr: haste 200, slow 50, applied per frame
def gauge_attack(points, skill=0, weakness=False, extra=50): return math.floor(points * (max(skill + 100, 0) / 100) * (max((extra if weakness else 0) + 100, 0) / 100))
def gauge_hurt(skill=0): return math.floor(50 * (max(skill + 100, 0) / 100))      # Soul Break points for a blow from an enemy


class Box:
    """LotteryBox: an enemy's abilities lie in a box as often as their weight says; one is taken out each turn and the box is filled
    again when it is empty."""
    NOTHING = None

    def __init__(self, names, weights): self.names = list(names); self.full = list(weights); self.box = list(weights)

    def _done(self):
        if all(x <= 0 for x in self.box): self.box = list(self.full)

    def draw(self, rnd):
        i = pick(rnd, self.box); self.box[i] -= 1; self._done(); return self.names[i]

    def without(self, rnd, barred):
        """Draws until something allowed comes; what was drawn in vain is gone too. After 20 tries it takes the most frequent."""
        ok = [i for i, n in enumerate(self.names) if n not in barred]
        if not ok: return self.NOTHING
        if all(self.box[i] <= 0 for i in ok):
            self.box = list(self.full)
            if all(self.box[i] <= 0 for i in ok): return self.NOTHING
        for _ in range(20):
            n = self.draw(rnd)
            if n not in barred: return n
        best = max(ok, key=lambda i: self.box[i]); self.box[best] -= 1; self._done(); return self.names[best]




# ---- comparison with the game's program ------------------------------------------------------------------------------------------
class Draws:
    """The numbers that the game drew, handed out again in the same order; each with the range it was drawn from."""
    def __init__(self, l): self.l = list(l)
    def __call__(self, n):
        v, top = self.l.pop(0)
        if top != n: raise ValueError('draws 0..%s, the game 0..%s' % (n, top))
        return v


def run_case(c):
    k, i, r = c['k'], c['i'], Draws(c.get('r', []))
    if k == 'rate': v = stat_now(i['stat'], i['base'], [tuple(x) for x in i['boosts']], i['amounts'])
    elif k == 'phys':
        adj = i.pop('adj'); f = None
        if adj: f = {1: lambda a: atk_from_def(a, adj[1], adj[2]), 3: lambda a: atk_valiant(a, adj[1]), 4: lambda a: atk_from_hp(a, *adj[1:])}[adj[0]]
        i['rows'] = tuple(i['rows']); v = physical(r, adjust=f, **i); v = [0, False, False] if v is None else [v[0], True, v[1]]
    elif k == 'magic': v = magic(r, **i); v = [0, False] if v is None else [v, True]
    elif k == 'box':
        b = Box(i['names'], i['weights']); v = [b.without(r, x) if x is not None else b.draw(r) for x in i['turns']]
    elif k == 'status': p = status_chance(**i); v = p if i['factor'] >= 998 or p == 0 and i['foe'] and i['resistance'] else [p, lot(r, p)]
    else: v = globals()[k](*i)
    if r.l: raise ValueError('%d draws left' % len(r.l))
    return v


def same(a, b):
    if isinstance(a, (list, tuple)): return isinstance(b, list) and len(a) == len(b) and all(same(x, y) for x, y in zip(a, b))
    if isinstance(a, bool) or isinstance(b, bool) or a is None or b is None or isinstance(a, str): return a == b
    return a == b or abs(a - b) <= 1e-9 * max(abs(a), abs(b), 1)


def node(*args):
    p = subprocess.run(['node', os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ffrk_bench.js'), *map(str, args)], capture_output=True, text=True)
    if p.returncode: sys.exit('\n'.join(l for l in p.stderr.splitlines() if len(l) < 300) or 'node failed')
    return [json.loads(l) for l in p.stdout.splitlines() if l[:1] == '{']


def bench(code, cases, seed, show=3):
    """{rule: [equal, all]}"""
    out = {}
    for c in node(code, 'cases', cases, seed):
        t = out.setdefault(c['k'], [0, 0]); t[1] += 1; ask = json.dumps(c['i'])
        try: v = run_case(c); ok = same(v, c['o'])
        except Exception as e: v = repr(e); ok = False
        t[0] += ok
        if not ok and t[1] - t[0] <= show: print('  %s %s: game %s, here %s' % (c['k'], ask, c['o'], v))
    return out


def battles(code, count, seed, show=5):
    """Whole fights of the game's program: every blow, the bars and the gauges as these rules say them."""
    t = {'battles': 0, 'won': 0, 'blows': [0, 0], 'in a chain': 0, 'turn times': [0, 0], 'gauges': [0, 0]}
    for b in node(code, 'battles', count, seed):
        t['battles'] += 1; t['won'] += b['judge'] == 1; t['in a chain'] += sum(h['m'] > 1 for h in b['hits'])
        for h in b['hits']:
            if h['p']: h['i']['rows'] = tuple(h['i']['rows'])
            f = physical if h['p'] else magic; lo, hi = (f(lambda n, x=x: x if n == 100 else 0, **h['i']) for x in (0, 100))
            if h['p']: lo, hi = lo[0], hi[0]
            lo, hi = sorted((lo, hi)); ok = capped(lo * h['m']) <= h['d'] <= capped(hi * h['m']); t['blows'][0] += ok; t['blows'][1] += 1
            if not ok and t['blows'][1] - t['blows'][0] <= show: print('  blow', h, capped(lo * h['m']), capped(hi * h['m']))
        for s, ms in b['bars']: ok = atb_time(s) == ms; t['turn times'][0] += ok; t['turn times'][1] += 1
        for g in b['gauges']:
            v = min(1500, g['a'] + (gauge_hurt(g['skill']) if g.get('hurt') else gauge_attack(g['points'], g['skill'], g['weak']))); ok = v == g['b']
            t['gauges'][0] += ok; t['gauges'][1] += 1
            if not ok and t['gauges'][1] - t['gauges'][0] <= show: print('  gauge', g, v)
    return t


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('--bench'); A.add_argument('--battles')
    A.add_argument('--cases', type=int, default=2000); A.add_argument('--count', type=int, default=20); A.add_argument('--seed', type=int, default=1); A.add_argument('--hit', nargs=3, type=float); O = A.parse_args()
    if O.hit:
        a, d, f = O.hit; print('%d to %d' % tuple(capped(physical(lambda n, x=x: x if n == 100 else 0, a, d, f, sure=True)[0]) for x in (0, 100)))
    if O.bench:
        r = bench(O.bench, O.cases, O.seed)
        for k, (g, n) in sorted(r.items()): print('%-20s %d of %d' % (k, g, n))
        print('%d of %d equal' % tuple(map(sum, zip(*r.values()))))
    if O.battles: print(json.dumps(battles(O.battles, O.count, O.seed)))
    if not (O.hit or O.bench or O.battles): A.print_help()


if __name__ == '__main__': main()
