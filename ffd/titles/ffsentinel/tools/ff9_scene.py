#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: a field as one finds it: its scripts run for a while, then the picture with the figures where the scripts put them.

  python3 -B tools/ff9_scene.py DISC --check                      every field: what its scripts made, and whether each figure stands on the ground
  python3 -B tools/ff9_scene.py DISC --list 101 [--ticks 30]      the figures of a field: body, place, triangle, angle, motion, shown or hidden
  python3 -B tools/ff9_scene.py DISC --story                      the numbers the progress of the story is set to, and the fields that set them
  python3 -B tools/ff9_scene.py DISC --ways 101                   the ways into a field: which field leads there, with which number of entrance
  python3 -B tools/ff9_scene.py DISC 101 --out /tmp/101.png [--ground] [--hidden] [--ticks 30] [--way 0] [--progress 1000] [--set 2=5] [--camera 0]

The interpreter here follows the program's (main program 80052870, 80039C38, 80051F54): one row of runners, each with its own bytes; a turn ends at `wait`. What needs time (walking, a motion, a window) stops its
runner for good, so that the picture shows the beginning of a scene, not its end. Chance is always 0. The kept numbers are those of a new game (all zero) but for the way in and what --set and --progress give.
Pictures of the game do not go into the repository. Evidence: docs/games/ff9-psx-bodies.md.
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_script as S
import ff9_field as F
import ff9_bodies as B
import psx_3d as P

WAY, PROGRESS = 2, 0                                                                                   # the kept s16 that holds the number of the entrance, the kept u16 of the story's progress
LIGHT, FIGURES = 0x1F, 10
KINDS = {2: ('<i', 3), 3: ('<I', 3), 4: ('<b', 1), 5: ('<B', 1), 6: ('<h', 2), 7: ('<H', 2)}
s16 = lambda v: (v & 0xFFFF ^ 0x8000) - 0x8000


class Runner:
    """One entry of a script at work. `calls`: the functions it is in, the last one runs: [place, end, level, who waits for it]."""
    def __init__(self, entry, number, own): self.entry = entry; self.number = number; self.own = bytearray(own); self.calls = []; self.wait = 0; self.kind = 0; self.stopped = None; self.body = None; self.x = self.y = self.z = self.angle = 0; self.placed = False; self.motions = {}; self.motion = None; self.marks = 0xF; self.hidden = set(); self.ground = True; self.scale = None; self.begun = False


class Stop(Exception): pass


class Run:
    """The scripts of a field at work. `people()` gives the runners that have a body."""
    def __init__(self, script, kept=None, seed=0):
        self.s = script; self.kept = bytearray(2048); self.field = bytearray(256); self.runners = []; self.player = None; self.ended = None; self.commands = collections.Counter(); self.unknown = collections.Counter(); self.bodies = []; self.seed = seed; self.camera = 0; self.layers = {}; self.bits = 0
        for at, value in (kept or {}).items(): struct.pack_into('<H', self.kept, at, value & 0xFFFF)
        self.make(0, 0)

    # -- values ------------------------------------------------------------------------------------------------------------------------------
    def bank(self, r, v): return (self.kept, self.field, r.own, r.own)[v[0]]

    def get(self, r, v):
        b = self.bank(r, v); kind, n = v[1], v[2]
        if kind < 2: return b[n >> 3] >> (n & 7) & 1 if n >> 3 < len(b) else 0
        form, size = KINDS[kind]; t = bytes(b[n:n + size]).ljust(size, b'\0')
        if size == 3: k = int.from_bytes(t, 'little'); return (k ^ 0x800000) - 0x800000 if kind == 2 else k
        return struct.unpack(form, t)[0]

    def put(self, r, v, x):
        b = self.bank(r, v); kind, n = v[1], v[2]; x = int(x)
        if kind < 2:
            if n >> 3 < len(b): b[n >> 3] = b[n >> 3] & ~(1 << (n & 7)) | (bool(x) << (n & 7))
            return
        size = KINDS[kind][1]
        if n + size <= len(b): b[n:n + size] = (x & (1 << 8 * size) - 1).to_bytes(size, 'little')

    def who(self, n, r=None):
        if n == 255: return r
        if n == 250: return self.player
        return next((q for q in self.runners if q.number == n), None)

    def of(self, who, what, r):
        q = self.who(who, r)
        if q is None: return 0
        return {0: q.x, 1: q.y, 2: q.z, 3: q.angle, 4: q.marks, 5: q.number, 6: q.calls[-1][2] if q.calls else 7, 7: 0}.get(what, 0)

    def value(self, parts, r):
        stack = []
        def load(k): return self.get(r, k[1]) if k[0] == 'var' else self.of(*k[1], r) if k[0] == 'of' else k[1]
        def pop(): return stack.pop() if stack else ('number', 0)
        for what, v in parts:
            if what in ('var', 'number', 'of'): stack.append((what, v))
            elif what == 'who': stack.append(('number', v))
            elif what == 'mask': stack.append(('number', 0))
            elif what == 'each': stack.append(('number', 0))
            elif what == 'system': stack.append(('number', {2: 1, 5: 0, 10: r.x, 11: r.z}.get(v, 0)))
            else:
                name, n = (S.S['operators'].get('%02X' % v) or S.S['groups'].get('%02X' % v) or S.S['calls'].get('%02X' % v) or ('?', 1)); a = [pop() for _ in range(n)][::-1]; x = [load(k) for k in a]; out = 0
                if v in (4, 5, 6, 7):
                    new = x[0] + (1 if v in (4, 6) else -1); out = x[0] if v < 6 else new
                    if a[0][0] == 'var': self.put(r, a[0][1], new)
                elif v == 0x0D: out = -x[0]
                elif v == 0x0E: out = int(not x[0])
                elif v == 0x10: out = ~x[0]
                elif 0x11 <= v <= 0x1B or 0x20 <= v <= 0x21 or 0x24 <= v <= 0x28: out = self.two(v, *x)
                elif v == 0x2C or 0x2F <= v <= 0x35 or 0x3D <= v <= 0x3F:
                    out = x[1] if v == 0x2C else self.two({0x3D: 0x24, 0x3E: 0x25, 0x3F: 0x26}.get(v, v - 0x1E), *x)
                    if a[0][0] == 'var': self.put(r, a[0][1], out)
                elif v in (0x50, 0x51, 0x62, 0x63): k = x[0] * math.pi / (2048 if v < 0x60 else 128); out = int(4096 * (math.cos(k) if v in (0x50, 0x62) else math.sin(k)))
                elif v in (0x5D, 0x5E): out = self.angle(r, x[0], x[1]) if v == 0x5D else int(math.hypot(x[0] - r.x, x[1] - r.z))
                elif v in (0x60, 0x61): q = self.who(x[0], r); out = 0 if q is None else self.angle(r, q.x, q.z) if v == 0x60 else int(math.hypot(q.x - r.x, q.z - r.z))
                elif v == 0x66: out = int(math.atan2(x[0], x[1]) * 128 / math.pi) & 255
                else: self.unknown['value %02X %s' % (v, name)] += 1
                stack.append(('number', out))
        return load(stack[-1]) if stack else 0

    @staticmethod
    def angle(r, x, z): return int(math.atan2(r.x - x, r.z - z) * 128 / math.pi) & 255

    @staticmethod
    def two(v, a, b):
        if v in (0x12, 0x13):
            if not b: return 0
            q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1); return q if v == 0x12 else a - q * b
        return {0x11: lambda: a * b, 0x14: lambda: a + b, 0x15: lambda: a - b, 0x16: lambda: a << (b & 31), 0x17: lambda: a >> (b & 31), 0x18: lambda: int(a < b), 0x19: lambda: int(a > b), 0x1A: lambda: int(a <= b), 0x1B: lambda: int(a >= b),
                0x20: lambda: int(a == b), 0x21: lambda: int(a != b), 0x24: lambda: a & b, 0x25: lambda: a ^ b, 0x26: lambda: a | b, 0x27: lambda: int(bool(a and b)), 0x28: lambda: int(bool(a or b))}[v]()

    # -- runners -----------------------------------------------------------------------------------------------------------------------------
    def make(self, entry, number):
        if entry >= len(self.s.entries) or not self.s.entries[entry]['size']: return
        e = self.s.entries[entry]; r = Runner(entry, number or entry, max(e['own'], 1)); r.kind = e['kind']; self.runners.append(r); self.call(r, 0, 0)
        return r

    def span(self, entry, function):
        e = self.s.entries[entry]; starts = sorted({p for _n, p in e['functions']}); at = dict(e['functions']).get(function)
        return None if at is None else (at, dict(zip(starts, starts[1:] + [e['at'] + e['size']]))[at])

    def call(self, r, function, level, by=None):
        p = self.span(r.entry, function)
        if p: r.calls.append([p[0], p[1], level, by])
        return bool(p)

    def people(self): return [r for r in self.runners if r.body is not None]

    def tick(self):
        """One turn of every runner, in the order they were made."""
        for r in list(self.runners):
            if self.ended: return
            if r in self.runners: self.turn(r)

    def turn(self, r, limit=4000):
        if r.stopped: return
        if r.wait: r.wait -= 1; return
        for _ in range(limit):
            if not r.calls:
                if r.begun or not self.call(r, 1, 7): r.stopped = 'nothing more'; return
                r.begun = True
            top = r.calls[-1]
            if top[0] >= top[1]: r.calls.pop(); continue
            c = self.s.command(top[0]); top[0] = c.end; self.commands[c.op] += 1
            if c.op == 0: return
            if c.op == 4:
                r.calls.pop()
                if not r.calls and r.begun: self.call(r, 1, 7); return                                  # it goes on, one round a turn
                continue
            if c.op == 1: top[0] = c.to[0]; continue
            if c.op in (2, 3):
                if bool(r.last) == (c.op == 3): top[0] = c.to[0]                                              # 02 jumps when the last value is 0, 03 when it is not (80052968, 80052990)
                continue
            if c.op == 5: r.last = self.value(c.args[0], r); continue
            if c.op in (6, 0x0B, 0x0D): top[0] = dict(c.args[0]).get(r.last, c.args[1]); continue
            a = [self.value(v, r) if isinstance(v, list) else v for v in c.args]
            try:
                if self.act(r, c.op, a): return
            except Stop as e: r.stopped = str(e); return
        r.stopped = 'a loop without a wait'

    def act(self, r, op, a):
        """One of the larger commands; true when the turn ends."""
        name = S.COMMANDS[op][0]
        if op in (7, 8, 9): q = self.make(a[0], a[1]); return
        if op == 0x22: r.wait = max(0, a[0] - 1); return True
        if op in (0x10, 0x12, 0x14):
            q = self.who(a[1], r)
            if q is None or not self.span(q.entry, a[2]): return
            self.call(q, a[2], a[0]); q.wait = 0
            if op == 0x14: raise Stop('waits for %d of %d' % (a[2], a[1])) if q.stopped else Stop('waits for %d of %d' % (a[2], a[1]))
            return
        if op == 0x1C: q = self.who(a[0], r); self.runners = [k for k in self.runners if k is not q]; return True if q is r else None
        if op in (0x2A, 0x8C, 0x2B, 0xB6, 0xAE, 0xF5): self.ended = name, a; return True
        if op == 0x2C: self.player = r
        elif op == 0x2F: r.body = a[0]; r.eye = a[1]
        elif op in (0x33, 0x34, 0x35, 0x52): r.motions[name] = a[0]
        elif op == 0x36: r.angle = a[0] & 255
        elif op == 0x87:
            q = self.who(a[0], r)
            if q: q.angle = a[1] & 255
        elif op == 0x1D: r.x, r.z, r.y, r.placed = s16(a[0]), s16(a[1]), -32768, True
        elif op == 0xBF:
            q = self.who(a[0], r)
            if q: q.x, q.z, q.y, q.placed = s16(a[1]), s16(a[2]), -32768, True
        elif op == 0xA1: r.x, r.y, r.z, r.placed = s16(a[0]), s16(a[1]), s16(a[2]), True
        elif op == 0xAD:
            q = self.who(a[0], r)
            if q: q.x, q.y, q.z, q.placed = s16(a[1]), s16(a[2]), s16(a[3]), True
        elif op == 0xA8: r.ground = bool(a[0])
        elif op == 0x93: r.marks = a[0] & 0x3F
        elif op in (0x39, 0x3A):
            q = self.who(a[0], r)
            if q: (q.hidden.discard if op == 0x39 else q.hidden.add)(a[1])
        elif op == 0x40: r.motion = a[0]
        elif op == 0xBD:
            q = self.who(a[0], r)
            if q: q.motion = a[1]
        elif op == 0x42: r.motion = None
        elif op == 0xD4: r.scale = a
        elif op == 0x4C:
            q = self.who(a[0], r)
            if q: q.held = a[1], a[2]
        elif op == 0x7E: self.camera = a[0]
        elif op == 0x5B: self.layers[a[0]] = bool(a[1])
        elif op in (0x23, 0x24, 0xA2, 0xA5, 0xE8, 0xE2, 0xDC, 0x41, 0x50, 0xBC, 0xBE, 0x1F, 0x95, 0x54, 0x44, 0x1A): raise Stop(name)
        elif op == 0x43:
            q = Runner(a[0], r.number, max(1, self.s.entries[a[0]]['own'])); q.kind = 0; q.beside = r; self.runners.append(q); self.call(q, 0, 0)

    Runner.last = 0; Runner.held = None; Runner.eye = 0


def light(b):
    """Kind 1Fh: how light falls on the figures of a field: (rows by floor [(kind, shadow, size, rgb, floors)], rows by body {body: (shadow, size, rgb, depth)}); body -1: all others."""
    lamps, used, bodies, also = b[6:10]
    if len(b) != 12 + 12 * lamps + 8 * bodies: raise ValueError('the light of a field is %d bytes long' % len(b))
    rows = [struct.unpack_from('<8b4b', b, 12 + 12 * i) for i in range(used)]; at = 12 + 12 * lamps; out = {}
    for i in range(also): n, *v = struct.unpack_from('<h6b', b, at + 8 * i); out[n] = v[0], v[1], tuple(v[2:5]), v[5]
    return [(r[0], r[2], r[3], r[4:7], [f for f in r[8:] if f >= 0]) for r in rows], out


class Scene:
    """A field after some turns: `field` (picture and ground), `run` (its scripts), `figures()`."""
    def __init__(self, disc, number, ticks=30, kept=None):
        self.disc = disc; self.field = F.Field(disc, number); self.script = S.of(disc, F.FIELDS, number); self.run = Run(self.script, kept); self.own = B.Archive(disc, F.FIELDS, number); self.far = {}; self.light = light(self.field.things[LIGHT][0][1])
        self.own.pictures = [b for n, b in zip(self.own.names, self.own.pictures) if n < F.LATER]
        for _ in range(ticks):
            if self.run.ended: break
            self.run.tick()

    def under(self, x, z, y=-32768):
        """(triangle, height) of the ground a figure put at x, z stands on: the first below y."""
        best = None; g = self.field.ground
        for i, t in enumerate(g.triangles):
            c = g.corners(t); d = (c[1][2] - c[2][2]) * (c[0][0] - c[2][0]) + (c[2][0] - c[1][0]) * (c[0][2] - c[2][2])
            if not d: continue
            a = ((c[1][2] - c[2][2]) * (x - c[2][0]) + (c[2][0] - c[1][0]) * (z - c[2][2])) / d; b = ((c[2][2] - c[0][2]) * (x - c[2][0]) + (c[0][0] - c[2][0]) * (z - c[2][2])) / d
            if min(a, b, 1 - a - b) < -1e-9: continue
            h = a * c[0][1] + b * c[1][1] + (1 - a - b) * c[2][1]
            if h >= y - 1 and (best is None or h < best[1]): best = i, h
        return best

    def archive(self, body):
        """The archive that holds a body: the field's own, or the figure's (folder 10)."""
        if body in self.own.bodies: return self.own
        if body not in self.far: self.far[body] = B.Archive(self.disc, FIGURES, body) if body in self.disc.folders[FIGURES] else None
        return self.far[body]

    def figures(self, hidden=False):
        """[(runner, place on the ground or as given, triangle, archive)] of everybody who has a body and a place."""
        out = []
        for r in self.run.people():
            if not r.placed or not hidden and not r.marks & 1: continue
            k = self.under(r.x, r.z, r.y); at = (r.x, k[1] if k and (r.ground or r.y == -32768) else r.y, r.z); out.append((r, at, k and k[0], self.archive(r.body)))
        return out

    def motion(self, r, a):
        """The motion a figure is in: the one it was told, or its standing one; from its archive or the field's."""
        for n in (r.motion, r.motions.get('motion standing'), a.look(r.body) and a.look(r.body).motion):
            for q in (a, self.own):
                if n is not None and n in q.motions: return n, B.Motion(q.motions[n])
        return None, None

    def among(self, camera=0, hidden=False):
        """The dots of the figures for `ff9_field.Field.image`: [(depth, [(x, y, colour)])]."""
        c = self.field.picture.cameras[camera]; w, h = c.size; canvas = P.Canvas(w, h); rows, looks = self.light; every = next((q for q in rows if q[0] == 1), None)
        for r, at, triangle, a in self.figures(hidden):
            if a is None or r.body not in a.bodies: continue
            body = B.Body(a.bodies[r.body]); _n, m = self.motion(r, a)
            if m is not None and len(body.bones) not in m.bones(): m = None
            floor = self.field.ground.triangles[triangle].floor if triangle is not None else -1; lamp = next((q for q in rows if q[0] == 0 and floor in q[4]), every); mine = looks.get(r.body) or looks.get(-1) or (0, 0, (16, 16, 16), 0)
            colour = tuple((p + q) * 8 & 255 for p, q in zip(mine[2], lamp[3] if lamp else (0, 0, 0))); bones = body.pose(m, 0, (0 if m else 2048, r.angle << 4, 0), at); memory, dress = a.dress(r.body)
            body.parts = [p for i, p in enumerate(body.parts) if i not in r.hidden]
            def project(p, more=4 * (mine[3] + c.depth)): q = c.see(*p); return q and (q[0], q[1], q[2] + more)
            polygons = B.polygons(body, bones, dress, project)
            for q in polygons: q.colours = [colour] * len(q.at)
            canvas.paint(polygons, memory)
        groups = collections.defaultdict(list)
        for i, z in enumerate(canvas.deep):
            if z < 1e29: groups[int(z) >> 2].append((i % w, i // w, canvas.dots[i][:3]))
        return list(groups.items())

    def image(self, camera=None, hidden=False, ground=False, people=True):
        camera = self.run.camera if camera is None else camera; camera = camera if camera < len(self.field.picture.cameras) else 0; shown = self.field.picture.shown()
        for n, on in self.run.layers.items(): (shown.add if on else shown.discard)(n)
        w, h, out = self.field.image(camera, shown, self.among(camera, hidden) if people else ()); out = bytearray(out)
        if ground:
            for p, q, _t, edge in sorted(self.field.lines(camera), key=lambda k: k[3]): F.line(w, h, out, p, q, (255, 60, 60) if edge else (60, 220, 255))
        return w, h, bytes(out)


def fixed(parts): return parts[0][1] if len(parts) == 1 and parts[0][0] == 'number' else None


def story(disc):
    """{number: fields that set the kept word of the story's progress to it}."""
    out = collections.defaultdict(set)
    for _f, n, s in S.every(disc, (F.FIELDS,)):
        for _e, _k, a, b in s.functions():
            for c in s.function(a, b):
                if c.op == 5 and len(c.args[0]) == 3 and c.args[0][0][0] == 'var' and c.args[0][0][1][0] == 0 and c.args[0][0][1][1:] in ((6, PROGRESS), (7, PROGRESS)) and c.args[0][1][0] == 'number' and c.args[0][2] == ('do', 0x2C): out[c.args[0][1][1]].add(n)
    return {k: sorted(v) for k, v in sorted(out.items())}


def progress_of(script):
    """(points of the story from which something is different, numbers the field sets the progress to): from the comparisons with kept word 0; a comparison that leaves out its own number counts from the next."""
    asked = set(); given = set(); more = {0x18: (0,), 0x19: (1,), 0x1A: (1,), 0x1B: (0,), 0x20: (0, 1), 0x21: (0, 1)}                       # <, >, <=, >=, ==, !=
    for _e, _k, a, b in script.functions():
        for c in script.function(a, b):
            for parts in c.args:
                if not isinstance(parts, list): continue
                for x, n, do in zip(parts, parts[1:], parts[2:]):
                    if x[0] == 'var' and x[1] in ((0, 6, PROGRESS), (0, 7, PROGRESS)) and n[0] == 'number' and do[0] == 'do':
                        if do[1] == 0x2C: given.add(n[1])
                        else: asked |= {n[1] + k for k in more.get(do[1], ())}
    return sorted(q for q in asked if q > 0), sorted(given)


def ways(disc, only=None):
    """{field: [(from field, entrance or None)]}: a `to field` with a number of its own, and the number of the entrance set before it in the same function."""
    out = collections.defaultdict(set)
    for _f, n, s in S.every(disc, (F.FIELDS,)):
        for _e, _k, a, b in s.functions():
            way = None
            for c in s.function(a, b):
                if c.op == 5 and len(c.args[0]) == 3 and c.args[0][0] == ('var', (0, 6, WAY)) and c.args[0][1][0] == 'number' and c.args[0][2] == ('do', 0x2C): way = c.args[0][1][1]
                if c.op == 0x2B and not isinstance(c.args[0], list): out[c.args[0]].add((n, way))
    return {k: sorted(v, key=str) for k, v in sorted(out.items()) if only in (None, k)}


def regions(script):
    """The regions of a field: [(entry, corners [(x, z)], [(field it leads to or None for the world map, entrance or None)])]; a region that leads nowhere starts something else."""
    out = {}
    for e, _k, a, b in script.functions():
        way = None
        for c in script.function(a, b):
            q = out.setdefault(e, [None, []])
            if c.op == 0x29: q[0] = list(c.args)
            elif c.op == 5 and len(c.args[0]) == 3 and c.args[0][0] == ('var', (0, 6, WAY)) and c.args[0][1][0] == 'number' and c.args[0][2] == ('do', 0x2C): way = c.args[0][1][1]
            elif c.op == 0x2B and not isinstance(c.args[0], list) and (c.args[0], way) not in q[1]: q[1].append((c.args[0], way))
            elif c.op == 0xB6 and (None, way) not in q[1]: q[1].append((None, way))
    return [(e, q, to) for e, (q, to) in sorted(out.items()) if q]


def gifts(script):
    """What the entries of a field hand out: [(entry, [('item', number, how many)] and [('gil', how much)])], in the order of the script; numbers from 100h on are key items, from 200h on cards."""
    out = {}
    for e, _k, a, b in script.functions():
        for c in script.function(a, b):
            if c.op in (0x48, 0xCE) and not any(isinstance(v, list) for v in c.args):
                q = ('item', *c.args) if c.op == 0x48 else ('gil', *c.args)
                if q[0] == 'item' and q[1] >= 1000: continue                                          # a branch never taken: the makers' tool wrote gil as an item from 1000 on, the amount comes behind it
                if q not in out.setdefault(e, []): out[e].append(q)
    return [(e, q) for e, q in sorted(out.items()) if q]


def treasures(script, body=75):
    """The chests of a field, from the scripts that open them: [{entry, place (x, z), item, count, gil, mark}]. A chest is a person with the body of one (75, a shared figure) whose function 2 gives something once: `mark` is the saved
    bit that says so (its byte times 8 and the bit). The makers' tool wrote both ways, gil and item, into each script, and a number before them says which is taken: the function is followed with every question to the game answered yes."""
    out = []
    for e, k, a, b in script.functions():
        if k != 2 or script.entries[e]['kind'] != 2: continue
        begins = next((list(script.function(p, q)) for i, n, p, q in script.functions() if i == e and n == 0), []); shown = next((c.args[0] for c in begins if c.op == 0x2F), None); place = next((c.args for c in begins if c.op == 0x1D), None)
        if shown != body: continue
        found = {'entry': e, 'place': tuple(s16(v) if not isinstance(v, list) else None for v in place) if place else None, 'item': -1, 'count': 0, 'gil': 0, 'mark': None}; p, last, amount = a, 1, 0
        for _step in range(400):
            if p >= b: break
            c = script.command(p); p = c.end
            if c.op == 4: break
            if c.op == 1: p = c.to[0]
            elif c.op in (2, 3): p = c.to[0] if bool(last) == (c.op == 3) else p
            elif c.op == 5:
                q = c.args[0]; sets = len(q) == 3 and q[0][0] == 'var' and q[2] == ('do', 0x2C) and q[1][0] == 'number'; last = q[0][1] if len(q) == 1 and q[0][0] == 'number' else 1
                if sets and q[0][1][:2] == (0, 6) and not amount: amount = q[1][1]
                if sets and q[0][1][0] == 0 and q[0][1][1] < 2 and q[1][1] == 1 and found['mark'] is None: found['mark'] = q[0][1][2]
            elif c.op == 0x48 and not any(isinstance(v, list) for v in c.args): found['item'], found['count'] = c.args[0], found['count'] + c.args[1]
            elif c.op == 0xCE: found['gil'] = c.args[0] if not isinstance(c.args[0], list) else amount
        if found['mark'] is not None and (found['item'] >= 0 or found['gil']): out.append(found)              # without either it is a fight
    return out


def check(disc, ticks=30):
    c = collections.Counter(); bad = []; stops = collections.Counter()
    for n in sorted(disc.folders[F.FIELDS]):
        try: s = Scene(disc, n, ticks)
        except (ValueError, struct.error, IndexError, KeyError) as e: bad.append((n, repr(e))); continue
        c['fields'] += 1; c['ended'] += bool(s.run.ended); c['fields with a player'] += s.run.player is not None
        for r in s.run.runners: stops[r.stopped] += 1
        for r, at, t, a in s.figures(True):
            c['figures'] += 1; c['on the ground'] += t is not None; c['with their body'] += a is not None and r.body in a.bodies
            if a is None or r.body not in a.bodies: bad.append((n, r.entry, 'no body %d' % r.body)); continue
            k, m = s.motion(r, a); c['with a motion that fits'] += m is not None and len(B.Body(a.bodies[r.body]).bones) in m.bones()
    return c, bad, stops


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('field', nargs='?', type=int); a.add_argument('--check', action='store_true'); a.add_argument('--list', type=int); a.add_argument('--story', action='store_true'); a.add_argument('--ways', type=int)
    a.add_argument('--out'); a.add_argument('--ticks', type=int, default=30); a.add_argument('--way', type=int); a.add_argument('--progress', type=int); a.add_argument('--set', action='append', default=[]); a.add_argument('--camera', type=int); a.add_argument('--hidden', action='store_true'); a.add_argument('--ground', action='store_true')
    a = a.parse_args(); d = X.Disc(a.disc); kept = {int(k, 0): int(v, 0) for k, v in (q.split('=') for q in a.set)}
    if a.way is not None: kept[WAY] = a.way
    if a.progress is not None: kept[PROGRESS] = a.progress
    if a.check: c, bad, stops = check(d, a.ticks); print(dict(c)); print(len(bad), 'wrong', bad[:8]); print(stops.most_common(12)); return
    if a.story:
        for k, v in story(d).items(): print('%6d  %s' % (k, ' '.join(map(str, v))))
        return
    if a.ways is not None: print(ways(d, a.ways)); return
    if a.list is not None:
        s = Scene(d, a.list, a.ticks, kept); print(s.script.name, '; ended: %s %s' % s.run.ended if s.run.ended else '')
        for r in s.run.people(): f = next((q for q in s.figures(True) if q[0] is r), None); print('entry %2d number %3d%s body %5d at %s triangle %s angle %3d motion %s%s%s; %s' % (r.entry, r.number, ' (player)' if r is s.run.player else '', r.body, tuple(map(round, f[1])) if f else None, f and f[2], r.angle, f and s.motion(r, f[3])[0] if f and f[3] else None, '' if r.marks & 1 else ', hidden', ', parts hidden %s' % sorted(r.hidden) if r.hidden else '', r.stopped or 'at work'))
        print('not known here:', dict(s.run.unknown)); return
    if a.field is not None and a.out: w, h, o = Scene(d, a.field, a.ticks, kept).image(a.camera, a.hidden, a.ground); F.png(a.out, w, h, o); print(w, h)


if __name__ == '__main__': main()
