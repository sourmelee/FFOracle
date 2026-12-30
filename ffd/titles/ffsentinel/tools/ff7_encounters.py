#!/usr/bin/env python3
"""Battles met on the way in Final Fantasy VII (PlayStation, USA) as rules that run: the danger that grows with every step, and which battle comes.

  python3 -B tools/ff7_encounters.py --bench DISC [--cases 20000]   # the rules here against the game's own program
  python3 -B tools/ff7_encounters.py --list DISC [FIELD ...]        # what waits in a field, and how far one gets before it comes

Read in FIELD.BIN 800ABA70 (the check), 800AB9C8 and 800ABA34 (its two ways through the 256 numbers at 800E0638), 800A6418's caller at
800A6D98 (when it is asked) and BATINI.X 801B23E0 (the first strike) [HIGH: equal on the bench].

The field asks in every picture in which the party's leader has moved; every eighth time the check is made. The danger grows by the
leader's speed over the field's rareness; a throw below danger * rate / 4096 brings a battle (rate: 16, Materia make it 2 to 32). First
the four special ones are tried in turn (two from behind, one from the side, one from both sides), then the six plain ones; a plain one
that was also the last is thrown for once more. Read-only.
"""
import argparse, os, random, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F

PICTURES = 8                        # the check is made every eighth picture of walking
WALKING, RUNNING = 2, 8             # the leader's speed in the field's scale (800A6B2C); 256 of it are one unit of the floor a picture
DICE = 0x800E0638                   # the field's own 256 numbers, each once
TURN = 13                           # what is taken off the first throws grows by this whenever the 256 are through
CAN_SURPRISE = 0x10                 # battles.flags: the party can have the first strike


class Road:
    """What the field keeps between two steps. `at`, `off` lie in the saved game, the rest is lost with the console's power."""
    def __init__(self, danger=0, beat=0, at=0, off=0, other=0, last=0): self.danger, self.beat, self.at, self.off, self.other, self.last = danger, beat, at, off, other, last

    def state(self): return [self.danger, self.beat, self.at, self.off, self.other, self.last]

    def wake(self): self.danger = self.beat = 0                 # a game begins or goes on (80011C1C), and a battle met is over (800A16CC)


def _signed(weight): return weight - 64 & 0xFF if weight > 31 else weight    # the game takes a weight for a signed number: 32 and more are nearly the whole byte


def throw(road, dice):
    """The throw for the danger and the first strike."""
    road.at = road.at + 1 & 0xFF
    if not road.at: road.off = road.off + TURN & 0xFF
    return dice[road.at] - road.off & 0xFF


def throw_which(road, dice): road.other = road.other + 1 & 0xFF; return dice[road.other] >> 2


def check(road, table, dice, speed, rate=16, first=16, halves=False):
    """Every eighth picture: (battle, whether the party may have the first strike), or None. `table`: used, rate and the ten (battle, weight) as tools/ff7_field.py reads them."""
    if not table['used'] & 1: return None
    road.danger += speed // table['rate']; surprise = throw(road, dice) < first & 0x7F
    if not throw(road, dice) < road.danger * rate >> 12: return None
    n = throw_which(road, dice); upto = 0
    for k, (battle, weight) in enumerate(table['special']):
        w = _signed(weight)
        if halves and k != 2: w = (weight - 64 if weight > 31 else weight) >> 1          # who is warned is met from behind and from both sides half as often
        upto = upto + w & 0xFF
        if n < upto: return battle, surprise and k > 1                                    # whoever comes from behind takes the first strike away
    battle = _plain(road, table, dice)
    if battle == road.last:
        again = _plain(road, table, dice, False)
        if again is None: return table['battles'][5][0], surprise                         # the sixth is taken without being remembered
        battle = again
    road.last = battle; return battle, surprise


def _plain(road, table, dice, sixth=True):
    n = throw_which(road, dice); upto = 0
    for battle, weight in table['battles'][:5]:
        upto = upto + _signed(weight) & 0xFF
        if n < upto: return battle
    return table['battles'][5][0] if sixth else None


def walk(road, table, dice, speed, **party):
    """A picture in which the leader moved."""
    road.beat = road.beat + 1 & 7
    return None if road.beat else check(road, table, dice, speed, **party)


def kind_of(battle, surprise): return 1 if surprise and battle['flags'] & CAN_SURPRISE and not battle['kind'] else battle['kind']


def tables_of(g):
    """(field, 0 or 1, table) of every table of battles that is used."""
    return [(f, k, t) for f in g.every_field if f.there for k, t in enumerate(f.battles) if t['used'] & 1]


#: the table `encounters` of a module: a row for each table of a field, or for the part of a map (x, y, wide, high; wide 0: all of it) that stands for that field
COLUMNS = {'map': 'ref:maps', 'second': 'u8', 'x': 'u16', 'y': 'u16', 'wide': 'u16', 'high': 'u16', 'rareness': 'u8', 'scale': 'u16', 'battles': 'list:u16', 'weights': 'list:u8'}


def rows_of(g, book):
    """The rows of `encounters` for a recipe whose maps say which fields they stand for (`encounters`: field, at)."""
    fields = {f.name: f for f in g.every_field}; out = []
    for n, m in enumerate(book['maps']):
        for part in m.get('encounters', []):
            f = fields[part['field']]; x, y, wide, high = part.get('at', (0, 0, 0, 0))
            out += [{'map': n, 'second': k, 'x': x, 'y': y, 'wide': wide, 'high': high, 'rareness': t['rate'], 'scale': f.scale, 'battles': [b for b, _w in t['battles'] + t['special']], 'weights': [w for _b, w in t['battles'] + t['special']]}
                    for k, t in enumerate(f.battles) if t['used'] & 1]
    return out


def table_of(row): pairs = list(zip(row['battles'], row['weights'])); return {'used': 1, 'rate': row['rareness'], 'battles': pairs[:6], 'special': pairs[6:]}


def find(rows, where, x, y, second):
    """The row for a square: the first that holds it."""
    return next((row for row in rows if row['map'] == where and row['second'] == second and (not row['wide'] or row['x'] <= x < row['x'] + row['wide'] and row['y'] <= y < row['y'] + row['high'])), None)


def square(road, row, dice, more=0, fewer=0, first=0, halves=False):
    """A square of a module's map is walked: one check, at a run (in eight pictures one runs 128 units of the floor at a scale of 512, which is Cloud's own height there).
    `more`, `fewer`, `first`: what the party's Materia say, summed up (tools/ff7_materia.py, party_of)."""
    rate = min(32, more + 16 - fewer & 0xFF) if fewer <= more + 16 else 2
    return check(road, table_of(row), dice, row['scale'] * RUNNING, rate, min(85, 16 + first & 0xFF), halves)


def made_up_rows(r, maps, battles):
    """Rows of no game: the first map has a part of its own and a second table."""
    def row(n, second, at):
        w = [r.randrange(4, 14) for _k in range(5)]; special = [r.randrange(0, 7) for _k in range(4)]
        return {'map': n, 'second': second, 'x': at[0], 'y': at[1], 'wide': at[2], 'high': at[3], 'rareness': r.choice((4, 8, 16)), 'scale': r.choice((512, 512, 1024)), 'battles': [r.randrange(battles) for _k in range(10)], 'weights': w + [max(0, 64 - sum(w))] + special}
    return [row(0, 0, (0, 0, 3, 3)), row(0, 1, (0, 0, 0, 0))] + [row(n, 0, (0, 0, 0, 0)) for n in range(maps)]


def dice_of(g): at, code = g.program('FIELD/FIELD.BIN')[:2]; return code[DICE - at:DICE - at + 256]


def bench(g, cases, seed=5, say=print):
    import r3000
    r = random.Random(seed); m = r3000.Machine(); m.load(0x80010000, g.main); p = g.program('FIELD/FIELD.BIN'); m.load(p[0], p[1]); m.r[28] = 0x80062D44; dice = dice_of(g)
    m.load(0x800A1498, struct.pack('<2I', 0x03E00008, 0)); m.load(0x800262D8, struct.pack('<2I', 0x03E00008, 0))     # the picture that shakes, and the clock on the screen
    put = lambda a, n, v: m._put(a, n, v & (1 << 8 * n) - 1); get = lambda a, n: m._get(a, n)
    tables = [t for _f, _k, t in tables_of(g)]; at = 0x80120000; wrong = []; met = [0] * 10; checks = 0; road = Road(); put(0x80071A54, 4, at); put(0x80114488, 4, 0); put(0x8009AC2F, 1, 0); put(0x800965E0, 2, 0); put(0x8007E774, 2, 0)
    for case in range(cases):
        t = r.choice(tables); rate, first, halves = r.choice((16, r.randrange(2, 33))), r.choice((16, r.randrange(86))), r.random() < .3; speed = r.choice((512, 1024, 650, 256)) * r.choice((WALKING, RUNNING)); second = r.random() < .3
        if r.random() < .2: t = dict(t, battles=[(r.randrange(1024), r.randrange(64)) for _k in range(6)], special=[(r.randrange(1024), r.choice((0, r.randrange(64)))) for _k in range(4)], rate=r.randrange(1, 256))
        if r.random() < .1: road = Road(r.randrange(5000), r.randrange(8), r.randrange(256), r.randrange(256), r.randrange(256), r.choice(t['battles'])[0])
        for a, n, v in ((0x8007173C, 4, road.danger), (0x8009C6D8, 1, road.beat << 5), (0x8009C540, 1, road.at), (0x8009AD2C, 1, road.off), (0x80071C20, 1, road.other), (0x8007E774, 2, road.last), (0x80062F19, 1, rate), (0x80062F1B, 1, first | halves << 7), (0x80074F14, 2, speed), (0x8009AC30, 1, second)): put(a, n, v)
        words = struct.pack('<2B10H', t['used'], t['rate'], *(b | w << 10 for b, w in t['battles'] + t['special'])) + b'\0\0'; m.write(at, (bytes(24) if second else words) + (words if second else bytes(24)))
        for _step in range(r.choice((8, 80, 800))):
            put(0x8009ABF5, 1, 0); put(0x8009ABF6, 2, 0); m.call(0x800ABA70); real = (get(0x8009ABF6, 2), bool(get(0x800716D0, 1) & 4)) if get(0x8009ABF5, 1) == 2 else None
            mine = walk(road, t, dice, speed, rate=rate, first=first, halves=halves); state = [get(0x8007173C, 4), get(0x8009C6D8, 1) >> 5, get(0x8009C540, 1), get(0x8009AD2C, 1), get(0x80071C20, 1), get(0x8007E774, 2)]; checks += not road.beat
            if real != mine or state != road.state(): wrong.append((case, t, real, mine, state, road.state())); break
            if real:
                k = [b for b, _w in t['special'] + t['battles']].index(real[0]) if real[0] in [b for b, _w in t['special'] + t['battles']] else 9; met[k] += 1; road.wake(); put(0x8007173C, 4, 0); put(0x8009C6D8, 1, 0); break
    say('%d ways, %d checks, %d battles met (%d of them special): %d differ from the game%s' % (cases, checks, sum(met), sum(met[:4]), len(wrong), ''.join('\n  %r' % (w,) for w in wrong[:4])))
    return not wrong


def main():
    import ff7_field
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0]); p.add_argument('--bench', metavar='DISC'); p.add_argument('--cases', type=int, default=4000); p.add_argument('--list', nargs='+', metavar=('DISC', 'FIELD')); a = p.parse_args()
    if a.list:
        g = ff7_field.Game(a.list[0]); dice = dice_of(g)
        for f, k, t in tables_of(g):
            if a.list[1:] and f.name not in a.list[1:]: continue
            far = []; road = Road()
            for _n in range(400):
                n = 0; road.wake()
                while not walk(road, t, dice, f.scale * RUNNING): n += 1
                far.append(n / 30)
            print('%s%s: rareness %d, scale %d, %.1f seconds of running on average' % (f.name, ', the second table' if k else '', t['rate'], f.scale, sum(far) / len(far)))
            for (b, w), how in zip(t['battles'] + t['special'], [''] * 6 + ['from behind', 'from behind', 'from the side', 'from both sides']):
                if w: print('  %2d of 64  %4d  %s%s' % (w, b, g.battle_name(b), ', ' + how if how else ''))
    if a.bench: return 0 if bench(ff7_field.Game(a.bench), a.cases) else 1
    return 0


if __name__ == '__main__': sys.exit(main())
