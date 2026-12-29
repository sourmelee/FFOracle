#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: every figure that moves, as polygons a painter can take, frame by frame.

  python3 -B tools/ff9_actors.py DISC --check                      every motion of every figure gives polygons in its first and its last frame
  python3 -B tools/ff9_actors.py DISC --list party|monsters|weapons|world|field 100      the figures and how many frames each of their motions has
  python3 -B tools/ff9_actors.py DISC --draw party 2 --motion 3 --frames 8 --out OUT.png [--turn 30]     frames of a motion side by side

The readers are ff9_bodies.py (bodies, motions, pictures) and ff9_script.py (which motions a person of a field asks for). The characters' bodies for battle stand in folder 10, by their set of clothes:
the battle program's table at 800F5200, the nineteen sets first, then the same in Trance for the first fourteen (800ABA10). Evidence: docs/games/ff9-psx-bodies.md.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_bodies as B
import ff9_psx as X
import ff9_script as S
import ff9_tables as Q
import psx_3d as P

TABLE = 0x800F5200
SETS = ('Zidane with daggers', 'Zidane with a sword', 'Vivi', 'Garnet, long hair, rod', 'Garnet, short hair, rod', 'Garnet, long hair, racket', 'Garnet, short hair, racket', 'Steiner', 'Steiner in the castle', 'Quina', 'Eiko with a flute', 'Eiko with a racket', 'Freya', 'Amarant',
        'Cinna', 'Marcus', 'Blank', 'Blank in armour', 'Beatrix')
WALKERS = {41: 'a chest', 307: 'Moogle', 308: 'a chocobo', 309: 'Garnet', 310: 'Zidane', 311: 'a tent', 312: 'a dolphin', 313: 'a cargo ship of the air', 314: 'a silver airship', 315: 'a small yellow airship', 316: 'the theatre ship', 317: 'the blue airship with a face', 318: 'a small yellow airship, second body',
           319: 'the theatre ship, second body', 320: 'the dark airship', 321: 'the ship', 452: 'a shadow'}                  # by eye [MEDIUM]
CAST = {98: 'Zidane', 8: 'Vivi', 5489: 'Steiner', 185: 'Garnet, long hair', 76: 'Garnet, short hair', 192: 'Freya', 273: 'Quina', 509: 'Amarant', 443: 'Eiko', 204: 'Beatrix'}           # the bodies of the characters in fields: the field program's list at 800C9CCC; whose each is, by eye [HIGH but for Garnet's hair, MEDIUM]
FIGURES, FIGHTERS, WEAPONS, WORLD, FIELDS = 10, 7, 8, 3, 4                                              # folders
ASK = {n for n, (name, _args) in S.COMMANDS.items() if name.startswith('motion ') or name in ('motion', 'play motion')}
STILL = (1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0)


class Figure:
    """A body with its pictures and motions: `numbers` are the motions' own numbers, in the order of `motions()`. Without a motion it stands as it was built."""
    rate = 30

    def __init__(self, archive, body, asked=None, more=None):
        self.archive = archive; self.number = body; self.body = B.Body(archive.bodies[body]); store = {**(more.motions if more else {}), **archive.motions}; self.kept = {}
        fits = lambda n: n in store and len(self.body.bones) in B.Motion(store[n]).bones()
        self.numbers = [n for n in (asked if asked else sorted(store)) if fits(n)] or [n for n in sorted(store) if fits(n)]; self.store = store; self.dress = None

    def motions(self): return [B.Motion(self.store[n]).frames for n in self.numbers] or [1]
    def _look(self):
        if self.dress is None: self.dress = self.archive.dress(self.number)
        return self.dress
    def memory(self): return self._look()[0]

    def polygons(self, motion=0, frame=0, root=STILL):
        if self.numbers:
            m = self.kept.get(motion)
            if m is None: m = self.kept[motion] = B.Motion(self.store[self.numbers[motion]])
            bones = self.body.pose(m, min(frame, m.frames - 1), (0, 0, 0))
        else: bones = self.body.pose(None, 0, (2048, 0, 0))
        return B.polygons(self.body, bones, self._look()[1], lambda p: P.placed(root, p))


def bodies_of_sets(disc):
    """[(name, number of the body in folder 10, whether in Trance)]"""
    v = struct.unpack_from('<33H', disc.read(0, 11), TABLE - Q.BATTLE); return [(SETS[i % 19], n, i >= 19) for i, n in enumerate(v)]


def party(disc): return [(name + (', Trance' if trance else ''), n, lambda n=n: Figure(B.Archive(disc, FIGURES, n), n)) for name, n, trance in bodies_of_sets(disc)]


def monsters(disc, tables):
    """[(names of the monsters with this body, its number, maker)], a body once."""
    names = collections.OrderedDict()
    for b in tables.battles():
        for m in tables.battle(b)['monsters']: names.setdefault(m['body'], collections.OrderedDict())[m['name']] = b
    return [(', '.join(names.get(n, ())) or 'body %d' % n, n, lambda n=n: Figure(B.Archive(disc, FIGHTERS, n), n)) for n in sorted(disc.folders[FIGHTERS])]


def weapons(disc, tables):
    names = collections.defaultdict(list)
    for i, w in enumerate(tables.rows('weapons')): names[w['body']].append(tables.item(i))
    return [(', '.join(names.get(n, ())) or 'weapon %d' % n, n, lambda n=n: Figure(B.Archive(disc, WEAPONS, n), n)) for n in sorted(disc.folders[WEAPONS])]


def walkers(disc, numbers=range(9000, 9013)):
    """The figures of the world map, each from the first of its scripts' files that has it."""
    seen = collections.OrderedDict()
    for f in numbers:
        if f in disc.folders[WORLD]:
            a = B.Archive(disc, WORLD, f)
            for n in a.bodies: seen.setdefault(n, a)
    return [(WALKERS.get(n, 'figure %d' % n), n, lambda n=n, a=a: Figure(a, n)) for n, a in sorted(seen.items())]


def people(disc, field):
    """The persons of a field: [(entry of the script, number of the body, maker)]; their motions are those their entry asks for."""
    s = S.of(disc, FIELDS, field); a = B.Archive(disc, FIELDS, field); out = []; body = collections.OrderedDict(); asked = collections.defaultdict(list)
    for e, _k, p, q in s.functions():
        for c in s.function(p, q):
            if c.op == 0x2F and isinstance(c.args[0], int): body.setdefault(e, c.args[0])
            if c.op in ASK:
                for v in c.args:
                    if isinstance(v, int) and v in a.motions and v not in asked[e]: asked[e].append(v)
    for e, n in body.items():
        if n in a.bodies: out.append((e, n, lambda n=n, e=e: Figure(a, n, asked[e])))
        elif n in disc.folders[FIGURES]: out.append((e, n, lambda n=n, e=e: Figure(B.Archive(disc, FIGURES, n), n, asked[e], a)))
    return out


def figures(disc):
    t = Q.Tables(disc); yield from (('party', *r) for r in party(disc)); yield from (('monsters', *r) for r in monsters(disc, t)); yield from (('weapons', *r) for r in weapons(disc, t)); yield from (('world', *r) for r in walkers(disc))


def check(disc, fields=True):
    c = collections.Counter(); bad = []

    def look(where, f):
        c['figures'] += 1
        for k, many in enumerate(f.motions()):
            c['motions'] += 1; c['frames'] += many
            for frame in {0, max(0, many - 1)}:
                try: n = len(f.polygons(k, frame))
                except (ValueError, IndexError, struct.error) as e: bad.append((where, k, frame, repr(e))); continue
                if not n and any(p.faces for p in f.body.parts) and not any(f.polygons(k, frame, (P.turn(t, 0, 0), (0, 0, 0))) for t in (1024, 3072)): bad.append((where, k, frame, 'nothing to be seen'))      # one body of the world is a flat disc
    for kind, name, n, make in figures(disc): look((kind, n), make())
    if fields:
        for number in sorted(disc.folders[FIELDS]):
            for e, n, make in people(disc, number): look((number, e, n), make())
    return dict(c), bad


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc', nargs='+'); a.add_argument('--check', action='store_true'); a.add_argument('--list', nargs='+'); a.add_argument('--draw', nargs='+'); a.add_argument('--motion', type=int, default=0)
    a.add_argument('--frames', type=int, default=8); a.add_argument('--turn', type=float, default=30); a.add_argument('--size', type=int, default=200); a.add_argument('--out'); a = a.parse_args(); disc = X.Game(a.disc) if len(a.disc) > 1 else X.Disc(a.disc[0])
    if a.check: c, bad = check(disc); print(c, len(bad), bad[:8]); return 1 if bad else 0
    kind, *which = a.list or a.draw; t = Q.Tables(disc)
    rows = people(disc, int(which[0])) if kind == 'field' else {'party': lambda: party(disc), 'monsters': lambda: monsters(disc, t), 'weapons': lambda: weapons(disc, t), 'world': lambda: walkers(disc)}[kind]()
    if a.list:
        for i, (name, n, make) in enumerate(rows): f = make(); print('%3d  body %5d  %s: %s' % (i, n, name, ' '.join('%d(%d)' % q for q in zip(f.numbers, f.motions()))))
        return
    import ff9_field as F
    f = rows[int(which[-1])][2](); many = f.motions()[a.motion]; root = P.turn(0, round(a.turn * 4096 / 360), 0), (0, 0, 0); shots = [f.polygons(a.motion, k * many // a.frames, root) for k in range(a.frames)]; k, x, y = P.fit([p for s in shots for q in s for p in q.at], a.size, a.size); out = [bytearray() for _ in range(a.size)]
    for s in shots:
        c = P.Canvas(a.size, a.size, (58, 62, 74, 255)); c.paint([P.Polygon([(k * p[0] + x, k * p[1] + y, p[2]) for p in q.at], q.colours, q.uv, q.page, q.clut, q.blend) for q in s], f.memory()); r = c.rows()
        for j in range(a.size): out[j] += r[4 * a.size * j:4 * a.size * (j + 1)]
    F.png(a.out, a.size * a.frames, a.size, b''.join(out))


if __name__ == '__main__': sys.exit(main())
