#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: every figure that moves, as polygons a painter can take, frame by frame.

  python3 -B tools/ff8_actors.py DISC --check                                  every motion of every figure gives polygons whose places lie in its own pictures
  python3 -B tools/ff8_actors.py DISC --list battle|field 64|world|party        the figures and how many frames each of their motions has
  python3 -B tools/ff8_actors.py DISC --draw monster 7 --motion 2 --frames 8 --out OUT.png [--turn 30]     frames of a motion side by side (character 311, character 311+313 with a weapon, field 64:3, walker 0, thing 0x50)

DISC as in ff8_psx.py. The readers are `ff8_bodies.py` (battle), `ff8_figures.py` (fields) and `ff8_world.py` (world); this file only turns what they read into `psx_3d.Polygon`s (x across, y down, z
away from the eye; colours of 128 leave the picture as it is) and a picture memory, so that one fast painter serves them all. How long a frame lasts:
  fields: a motion moves on by a step of 16 sixteenths of a frame each picture (800B9288; the step is set to 10h where a figure is made; command 0E7 sets another) and the loop of the field waits
          two of the console's 60 screens a second (the call 80042634(2)): 30 frames a second [HIGH]
  world:  the loop waits two screens too, three in the airship (the word 800D2264) [HIGH]; one frame a picture [MEDIUM]
  battle: one frame each round of the loop, two when bit 9 of the motion's word is set (800BCA3C) [HIGH]; how many screens a round takes is not read: 15 a second by how it looks [MEDIUM]
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_bodies as B
import ff8_field as F
import ff8_figures as G
import ff8_psx as X
import ff8_world as W
import psx_3d as D

#: which character of the party a shared body of the fields (`module/n`) is: what the scripts say who take the part of a character (command 051) with that figure; `check` counts them again
CAST = {0: 0, 1: 0, 2: 0, 3: 0, 5: 0, 6: 0, 7: 0, 9: 1, 10: 1, 11: 1, 12: 1, 15: 2, 16: 2, 17: 2, 18: 3, 19: 3, 20: 3, 21: 3, 22: 4, 24: 4, 25: 4, 27: 5, 28: 5, 29: 5, 30: 5, 32: 6, 40: 7, 41: 7,
        43: 8, 44: 8, 45: 9, 46: 9, 47: 10, 48: 10, 49: 0, 50: 3, 51: 4, 52: 0, 65: 6,
        33: 6, 57: 5, 58: 3, 60: 0, 61: 4, 62: 0, 66: 5, 67: 4, 68: 3, 69: 1, 70: 2, 71: 8, 75: 0}                       # these are met on discs 2 to 4: 57 and 58 as children, 60 to 62 in space suits (61 takes two parts once each), 66 to 70 in soldiers' clothes
CHARACTERS = 'Squall', 'Zell', 'Irvine', 'Quistis', 'Rinoa', 'Selphie', 'Seifer', 'Edea', 'Laguna', 'Kiros', 'Ward'

PLAIN = ((128, 128, 128),)
STILL = (1, 0, 0, 0, 1, 0, 0, 0, 1), (0, 0, 0)


class Actor:
    rate = 30; first = 0

    def motions(self):
        """How many frames each motion has."""
        return [1]

    def corners(self, motion, frame):
        """Where the corners stand: one list for each object."""
        raise NotImplementedError

    def faces(self):
        """[(object, corners, places in the picture, page, colours, colour of its light, see-through way or None)]"""
        raise NotImplementedError

    def polygons(self, motion=0, frame=0, root=STILL):
        seen = [[D.placed(root, p) for p in o] for o in self.corners(motion, frame)]
        return [D.Polygon([seen[o][c] for c in cs], light, uv, page, colours, blend) for o, cs, uv, page, colours, light, blend in self.faces()]

    def memory(self): raise NotImplementedError


def _laid(words):
    """A picture memory from {place: word}."""
    m = D.Memory()
    for at, word in words.items(): m.v[at & 0x7FFFF] = word
    return m


class Fighter(Actor):
    """A body of battle (`ff8_bodies.Body`)."""
    rate = 15

    def __init__(self, body): self.body = body; self.kept = {}

    def motions(self): return [many for many, _at in self.body.motions]

    def corners(self, motion, frame):
        if not self.body.motions: return self.body.pose()
        if motion not in self.kept: self.kept[motion] = self.body.frames(motion)[0]
        there = self.kept[motion]; return self.body.pose(there[frame % len(there)] if there else None)

    def faces(self):
        out = []
        for o, thing in enumerate(self.body.objects):
            for cs, uv, colours, page, _mark, light in thing['faces']: out.append((o, cs, uv, page, colours, (light[:3],) if light else PLAIN, page >> 5 & 3 if (light[3] & 2 if light else page >> 9) else None))
        return out

    def memory(self): return _laid(self.body.v)


class Armed(Fighter):
    """A body of the party with a weapon: motion n of the weapon goes with motion n of the body, frame by frame, in the same space (the weapon's own bones carry it to the hands). Both files name page 10
    and the colours at (0, 224) for their pictures; the program moves them to where the fighter stands in its memory (800B9518), here the weapon's go one page and two rows on."""
    def __init__(self, body, weapon): Fighter.__init__(self, body); self.weapon = Fighter(weapon)

    def corners(self, motion, frame): return Fighter.corners(self, motion, frame) + self.weapon.corners(motion, min(frame, max(1, self.weapon.motions()[motion]) - 1))

    def faces(self): n = len(self.body.objects); return Fighter.faces(self) + [(o + n, cs, uv, page + 1, colours + 128, light, way) for o, cs, uv, page, colours, light, way in self.weapon.faces()]

    def memory(self): return _laid({**self.body.v, **{at + (2048 if at % 1024 < 256 else 64): word for at, word in self.weapon.body.v.items()}})


class Person(Actor):
    """A figure of the fields or of the world map: a `ff8_figures.Body`, the block `b` its pictures lie in, and its motions [(frames, bones, place)] in the block `m`, read by `read(m, place, bones, frame)`."""
    def __init__(self, body, b, places, m, motions, read=G.frame): self.body, self.b, self.places, self.m, self.moves, self.read = body, b, [p for p, mark in places if not mark & 0x80], m, motions, read

    def motions(self): return [frames for frames, _bones, _at in self.moves]

    def corners(self, motion, frame):
        moves = [m for m in self.moves if m[0]]
        if not moves: made = (0, 0, 0), [(0, 0, 0)] * len(self.body.bones)
        else: frames, bones, at = self.moves[motion] if self.moves[motion][0] else moves[0]; made = self.read(self.m, at, bones, frame % frames)
        return [[(-y, -z, x) for x, y, z in self.body.pose(*made)]]                         # their height is up along z; their front looks along less x

    def faces(self):
        """Each picture has a page of its own: 256 colours, 128 by 128 dots (all 407 of the disc), or 16 colours in the world's file."""
        out = []; deep = [struct.unpack_from('<I', self.b, p + 4)[0] == 9 for p in self.places]
        for f in self.body.faces: k = f['picture']; out.append((0, f['corners'], f['uv'], k | (128 if deep[k] else 0), (500 + k) << 6, PLAIN, None))
        return out

    def memory(self):
        m = D.Memory()
        for k, p in enumerate(self.places):
            _kind, size, _x, _y, cw, ch = struct.unpack_from('<4xII4H', self.b, p); q = p + 8 + size; _n, _x, _y, w, h = struct.unpack_from('<I4H', self.b, q)
            if w > 64 or h > 256 or k > 15: raise ValueError('a picture of %d by %d words, number %d' % (w, h, k))
            m.put(0, 500 + k, cw * ch, 1, self.b, p + 20); m.put(64 * k, 0, w, h, self.b, q + 12)
        return m


class Vehicle(Actor):
    """A thing of the world map without bones (`ff8_world.Thing`)."""
    def __init__(self, thing): self.thing = thing

    def corners(self, _motion, _frame): return [[c[:3] for c in self.thing.corners]]

    def faces(self): return [(0, cs, uv, self.thing.page & 0x19F, colours, PLAIN, 1 if mark else None) for cs, uv, colours, mark in self.thing.faces]

    def memory(self): return _laid(self.thing.v)


def _wide(m, at, bones, frame):
    """A frame of the world's figures: three numbers for the place and three for the turns of every bone."""
    at += frame * (6 + 6 * bones); return struct.unpack_from('<3h', m, at), [struct.unpack_from('<3h', m, at + 6 + 6 * i) for i in range(bones)]


def monster(disc, n): return Fighter(B.monster(disc, n)) if B.monster(disc, n) else None


def character(disc, n):
    body = B.character(disc, n)[1]; return Fighter(body) if body else None


def armed(disc, body, weapon): return Armed(B.character(disc, body)[1], B.character(disc, weapon)[1])


def party(disc):
    """[(name of the weapon, file of the body, file of the weapon)] for the 33 rows of the kernel's weapons, by the lists of the program (`ff8_bodies.files_of`); the weapon's file is None for those worn on the hands
    and for Edea's row, which has none."""
    import ff8_tables as T
    files = B.files_of(disc); out = []
    for row in T.Tables(disc).rows('weapons'):
        bodies, arms = files[row['character']]; n = arms[row['step']] if row['step'] < len(arms) else None; out.append((row['name'], bodies[0], n if n and B.character(disc, n)[1] else None))
    return out


def walker(walkers, k): f = walkers.figures[k]; return Person(f['body'], walkers.b, f['pictures'], walkers.b, f['motions'], _wide)


def people(disc, number, bodies=None):
    """The figures of a field: [(name, number of the shared body or None, how to make its Actor, or None where its pictures are not in its own block)]. `bodies`: a dictionary that keeps the shared bodies."""
    listed = G.Figures(disc, number, head=True); bodies = {} if bodies is None else bodies; out = []
    if not listed.named: return out                                                    # the test rooms: blocks in an older form

    def own(i, e): u = G.Figures(disc, number).unpacked(i); body = G.Body(u, e['body']); return Person(body, u, e['pictures'], u, G.motions(u, body.motions_at)[0])

    def cast(i, e):
        n = e['shared']
        if n not in bodies: bodies[n] = G.Shared(disc, n)
        s = bodies[n]; u = G.Figures(disc, number).unpacked(i); return Person(s.body, s.b, s.pictures, u, G.motions(u, 0)[0])
    for i, e in enumerate(listed.entries):
        if e['shared'] is None: out.append((e['name'], None, None if any(mark & 0x80 for _p, mark in e['pictures']) else (lambda i=i, e=e: own(i, e))))
        else: out.append((e['name'], e['shared'], None if disc.files['module/%d' % e['shared']][1] < 64 else (lambda i=i, e=e: cast(i, e))))
    return out


def cast_members(disc):
    """{shared body: Counter of the characters whose part it takes in the scripts that run at once}, over all fields."""
    import ff8_scene as S
    out = collections.defaultdict(collections.Counter)
    for f in F.fields(disc):
        if f.empty: continue
        listed = G.Figures(disc, f.number).entries
        for e in S.entering(f):
            k = e.get('model')
            if k is not None and k < len(listed) and listed[k]['shared'] is not None and 'character' in e: out[listed[k]['shared']][e['character']] += 1
    return out


def outside(actor):
    """How many places of an actor's faces find nothing in its picture memory's laid words (a place the picture does not cover)."""
    laid = set(actor.body.v) if isinstance(actor, Fighter) else set(actor.thing.v) if isinstance(actor, Vehicle) else None
    if laid is None: return sum(u > 127 or v > 127 for _o, _c, uv, _p, _l, _k, _b in actor.faces() for u, v in uv)
    return sum((((page >> 4 & 1) * 256 + v) * 1024 + (page & 15) * 64 + (u >> 1 if page >> 7 & 3 == 1 else u >> 2)) not in laid for _o, _c, uv, page, _l, _k, _b in actor.faces() for u, v in uv)


def figures(disc):
    """(kind, name, how to make it) of every figure of battle, field and world."""
    for n in range(144):
        if B.monster(disc, n) is not None: yield 'monster', str(n), (lambda n=n: monster(disc, n))
    for n in range(B.CHARACTERS[0], B.CHARACTERS[1] + 1):
        if B.character(disc, n)[1] is not None: yield 'character', B.WHO.get(n, 'weapon %d' % n), (lambda n=n: character(disc, n))
    bodies = {}
    for f in F.fields(disc):
        number = f.number; there = [] if f.empty else people(disc, number, bodies)
        for i, (name, shared, make) in enumerate(there):
            if make: yield 'field', '%d:%d %s%s' % (number, i, name, '' if shared is None else ' (cast %d)' % shared), make
    walkers = W.Walkers(disc); own = W.Own(disc)
    for k in range(len(walkers.figures)): yield 'walker', str(k), (lambda k=k: walker(walkers, k))
    for kind in W.KINDS:
        if kind >= W.FIRST_MODEL: yield 'thing', '%Xh' % kind, (lambda kind=kind: Vehicle(W.Thing(own, kind)))


def check(disc):
    c = collections.Counter(); bad = []
    for kind, name, make in figures(disc):
        a = make(); many = a.motions(); c[kind] += 1; c[kind + ' motions'] += len(many); c[kind + ' frames'] += sum(many); c['faces'] += len(a.faces()); c['places outside a picture'] += outside(a)
        for k in range(len(many)):
            if not many[k]: c['empty motions'] += 1; continue
            for o in a.corners(k, many[k] - 1):
                if any(not all(math.isfinite(v) for v in p) for p in o): bad.append('%s %s: motion %d' % (kind, name, k))
        a.memory()
    told = cast_members(disc)
    if any(who.get(CAST.get(n), 0) < who.most_common(1)[0][1] for n, who in told.items()): bad.append('the scripts give the shared bodies to other characters')
    c['parts of characters taken by shared bodies'] = sum(sum(who.values()) for who in told.values()); c['by the body of another'] = sum(sum(who.values()) - who.most_common(1)[0][1] for who in told.values())
    for name, body, weapon in party(disc):
        c['weapons of the kernel'] += 1
        if weapon is None: c['weapons without a body of their own'] += 1; continue
        own, its = [[many for many, _at in B.character(disc, n)[1].motions] for n in (body, weapon)]; c['weapons that move with their owner'] += own == its; c['motions of weapons a frame longer'] += sum(y == x + 1 for x, y in zip(own, its))
        if len(own) != len(its) or any(y - x not in (0, 1) for x, y in zip(own, its)): bad.append('%s does not move with its owner' % name)
    return c, bad


def find(disc, kind, which):
    if kind == 'monster': return monster(disc, int(which))
    if kind == 'character': body, _, weapon = which.partition('+'); return armed(disc, int(body), int(weapon)) if weapon else character(disc, int(body))
    if kind == 'field': number, i = which.split(':'); return people(disc, int(number))[int(i)][2]()
    if kind == 'walker': return walker(W.Walkers(disc), int(which))
    return Vehicle(W.Thing(W.Own(disc), int(which, 0)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--list', nargs='+', metavar=('WHERE', 'FIELD'))
    ap.add_argument('--draw', nargs=2, metavar=('KIND', 'WHICH')); ap.add_argument('--motion', type=int, default=0); ap.add_argument('--frames', type=int, default=6); ap.add_argument('--turn', type=int, default=30); ap.add_argument('--size', type=int, default=160); ap.add_argument('--out'); a = ap.parse_args(); disc = X.Disc(a.disc)
    if a.check:
        c, bad = check(disc); print('ok' if not bad else 'NOT ok', dict(c)); [print('  ' + x) for x in bad[:20]]; sys.exit(bool(bad))
    if a.list == ['party']:
        for name, body, weapon in party(disc): print('%-16s body battle/%d, weapon %s' % (name, body, 'battle/%d' % weapon if weapon else 'none of its own'))
    elif a.list:
        if a.list[0] == 'field': rows = [('field', '%s:%d %s' % (a.list[1], i, name), make) for i, (name, _s, make) in enumerate(people(disc, int(a.list[1]))) if make]
        else: rows = [r for r in figures(disc) if r[0] in {'battle': ('monster', 'character'), 'world': ('walker', 'thing')}[a.list[0]]]
        for kind, name, make in rows: m = make().motions(); print('%-8s %-22s %3d motions: %s' % (kind, name, len(m), ' '.join(map(str, m[:24])) + (' ...' if len(m) > 24 else '')))
    if a.draw and a.out:
        actor = find(disc, *a.draw); many = actor.motions()[a.motion]; memory = actor.memory(); root = D.turn(0, int(a.turn * 4096 / 360), 0), (0, 0, 0); shown = [i * many // a.frames for i in range(min(a.frames, many))] or [0]; s = a.size
        made = [actor.polygons(a.motion, i, root) for i in shown]; k, x, y = D.fit([p for ps in made for q in ps for p in q.at], s, s); canvas = D.Canvas(s * len(shown), s)
        for n, ps in enumerate(made):
            for q in ps: q.at = [(k * p[0] + x + n * s, k * p[1] + y, p[2]) for p in q.at]
            canvas.paint(ps, memory)
        import ff8_background
        ff8_background.png(a.out, canvas.w, canvas.h, canvas.rows()); print('%d frames, shown %s' % (many, shown))


if __name__ == '__main__':
    main()
