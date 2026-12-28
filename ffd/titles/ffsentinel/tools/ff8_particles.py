#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the particles of a field (sparkles, flames, smoke, rings, drops): their sheet, their kinds, their sources and how they fly.

  python3 -B tools/ff8_particles.py DISC --check                  every field with a sheet: both blocks land on their sizes; how many kinds and sources; what nobody reads
  python3 -B tools/ff8_particles.py DISC --bench                  the emission and the flight through the game's own routine (800A3FE0) and through `Show`, byte by byte
  python3 -B tools/ff8_particles.py DISC --field 125              the kinds and the sources of a field, and the scripts that switch them
  python3 -B tools/ff8_particles.py DISC --field 125 --sheet O.png        the sheet
  python3 -B tools/ff8_particles.py DISC --field 125 --out O.png [--frame 60] [--on 0 1 2]     the field with its particles after so many frames (all sources on; those named; with --on alone those that burn on entering)

The sheet stands at the end of the field's picture, the rest is part 9 of its second file: 10,016 bytes = 16 kinds of 372 and 16 sources of 254.
Pictures of the game do not go into the repository. Evidence: docs/games/ff8-psx-field.md, "Particles".
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
import ff8_field as F
import ff8_background as B

KINDS, KIND, SOURCES, SOURCE, STEP, ALIVE, ONE = 16, 372, 16, 254, 20, 128, 32
SIZE, PART = KINDS * KIND + SOURCES * SOURCE, 9
ON, OFF, HERE = 0x14E, 0x14F, 0x154                                                                    # the script's commands: source on, off, on at this figure


def divide(a, b):
    """Division as the console has it: towards zero."""
    q = abs(a) // abs(b); return q if (a < 0) == (b < 0) else -q


def s16(v): return (v & 0xFFFF ^ 0x8000) - 0x8000


class Sheet:
    """The picture of the particles: the row of its page it starts at, a word, 256 colours and rows of 256 dots of 16 colours down to the end of the page."""
    def __init__(self, b):
        self.row, self.word = struct.unpack_from('<2H', b); self.colours = struct.unpack_from('<256H', b, 4); self.dots = b[0x204:]
        if self.row > 255 or len(self.dots) != 128 * (256 - self.row): raise ValueError('a sheet from row %d with %d bytes of dots' % (self.row, len(self.dots)))

    def dot(self, u, v):
        """The colour of a dot (15 bits), or None outside the sheet. Only the first 16 colours are used: every particle is drawn with the list at (0, 232) of the video memory (800A2F70)."""
        if not (0 <= u < 256 and self.row <= v < 256): return None
        return self.colours[self.dots[128 * (v - self.row) + (u >> 1)] >> 4 * (u & 1) & 15]

    def image(self, first=0):
        out = bytearray()
        for i in range(2 * len(self.dots)):
            c = self.colours[16 * first + (self.dots[i >> 1] >> 4 * (i & 1) & 15)]; out += bytes(((c & 31) * 33 >> 2, (c >> 5 & 31) * 33 >> 2, (c >> 10 & 31) * 33 >> 2, 255))
        return 256, 256 - self.row, bytes(out)


class Kind:
    """One kind of particle: up to 17 steps of 20 bytes, then the numbers of its birth."""
    def __init__(self, b):
        self.b = b; self.steps = []
        for i in range(17):
            v = struct.unpack_from('<4h12B', b, STEP * i)
            self.steps.append({'speed': v[0:3], 'spin': v[3], 'width': v[4], 'height': v[5], 'u': v[6], 'v': v[7], 'across': v[8], 'down': v[9], 'frames': v[10], 'mix': v[11], 'light': v[12:15], 'open': v[15]})
        self.nearer, self.open_156, self.open_158, self.most, self.alive, self.open_15e = struct.unpack_from('<6h', b, 0x154)
        self.angle, self.angles, self.spins, bx, by, self.bz, vx, vy, vz, self.open_172 = struct.unpack_from('<10h', b, 0x160)
        self.box, self.speeds, self.double = (bx, by, self.bz & 0x7F), (vx, vy, vz), bool(self.bz & 0xFF80)

    @property
    def used(self): return self.most > 0 and self.steps[0]['frames'] > 0

    def flight(self):
        """The steps up to the first without frames, that one included: its values are what the last step runs towards."""
        out = []
        for i, s in enumerate(self.steps):
            out.append(s)
            if not s['frames'] or i == 16: break
        return out


class Source:
    """One place that gives off particles: a point, a line or a curve, a clock of phases, and four rows of a kind and its rate in each phase."""
    def __init__(self, b):
        self.b = b; self.points = [struct.unpack_from('<4h', b, 8 * i) for i in range(16)]
        self.rows = [(struct.unpack_from('<h', b, 0x90 + 18 * i)[0], tuple(b[0x80 + 18 * i:0x90 + 18 * i])) for i in range(4)]
        self.phases = tuple(b[0xD0:0xE0]); self.along = b[0xE0]; self.before, self.open_fa, self.form = struct.unpack_from('<3h', b, 0xF8)

    @property
    def used(self): return self.form in (1, 2, 3) and any(k >= 0 and any(r) for k, r in self.rows)


class Particles:
    """The particles of a field: `sheet`, 16 `kinds`, 16 `sources`."""
    def __init__(self, disc, n, field=None):
        self.field = field or F.Field(disc, n); self.number = n; self.b = self.field.parts[PART]; last = B.Background(disc, n).last; self.sheet = Sheet(last) if len(last) > 4 else None
        if (self.sheet is None) != (len(self.b) != SIZE): raise ValueError('field %d: a sheet without kinds, or the other way round' % n)
        self.kinds = [Kind(self.b[KIND * i:KIND * i + KIND]) for i in range(KINDS)] if self.sheet else []
        self.sources = [Source(self.b[KINDS * KIND + SOURCE * i:KINDS * KIND + SOURCE * i + SOURCE]) for i in range(SOURCES)] if self.sheet else []

    def switches(self):
        """The script's commands that switch a source: (entity, script, place, what, source or None)."""
        out = []; s = self.field.script
        if s is None: return out
        for i, w in enumerate(s.words):
            c, _ = F.decode(w)
            if c in (ON, OFF, HERE): p = F.decode(s.words[i - 1]); out.append((i, {ON: 'on', OFF: 'off', HERE: 'on at its figure'}[c], p[1] if p[0] == 7 else None))
        return out


class Show:
    """The particles in flight. `memory` has the game's own form: 16 kinds, 16 sources, 128 particles of 32 bytes; `step` is one frame (800A37A8, then 800A38B4 for each particle alive)."""
    def __init__(self, particles, table, on=None, chance=0):
        self.p = particles; self.table = table; self.chance = chance; m = self.m = bytearray(particles.b + bytes(ALIVE * ONE))
        for i in range(SOURCES):                                                                   # 800A3534, 800A3018: clocks and counts start at zero
            at = KINDS * KIND + SOURCE * i; m[at + 0xF0:at + 0xF6] = bytes(6)
        for i in range(KINDS): m[KIND * i + 0x15C:KIND * i + 0x160] = bytes(4)
        self.on = {i: None for i in range(SOURCES)} if on is None else dict(on)                     # source: None for its own place, or the place of a figure

    def h(self, at): return struct.unpack_from('<h', self.m, at)[0]
    def put(self, at, v): struct.pack_into('<H', self.m, at, v & 0xFFFF)
    def word(self, at): return struct.unpack_from('<i', self.m, at)[0]

    def random(self, most):                                                                        # 800A2EA4
        self.chance = self.chance + 13 & 255; return self.table[self.chance] * s16(most) >> 8

    def before(self):
        """What the game runs before the picture is first shown (800A3FE0): each source for the frames its `before` says."""
        most = max([0] + [s.before for s in self.p.sources]); kept = self.on
        for k in range(most): self.on = {i: v for i, v in kept.items() if self.p.sources[i].before >= k}; self.step(late=True)
        self.on = kept

    def step(self, late=False):
        for i in range(SOURCES):
            at = KINDS * KIND + SOURCE * i
            if i not in self.on:
                if not late: self.m[at + 0xF0:at + 0xF6] = bytes(6)
                continue
            if self.m[at + 0xD0 + self.h(at + 0xF4)] <= self.h(at + 0xF2):
                self.put(at + 0xF2, 0); self.put(at + 0xF4, self.h(at + 0xF4) + 1)
                if not self.m[at + 0xD0 + self.h(at + 0xF4)]: self.put(at + 0xF4, 0); self.put(at + 0xF0, 0)
            self.give(i, at); self.put(at + 0xF0, self.h(at + 0xF0) + 1); self.put(at + 0xF2, self.h(at + 0xF2) + 1)
        self.fly(late)

    def give(self, i, at):                                                                         # 800A355C
        phase = self.h(at + 0xF4)
        for k in range(4):
            kind = self.h(at + 0x90 + 18 * k)
            if kind == -1: continue
            many = 0; rate = self.m[at + 0x80 + 18 * k + phase]
            if rate >> 3 <= self.h(at + 0xC8 + 2 * k): self.put(at + 0xC8 + 2 * k, 0); many = rate if rate < 8 else 1
            self.put(at + 0xC8 + 2 * k, self.h(at + 0xC8 + 2 * k) + 1)
            place = self.on[i] if self.on[i] is not None else self.place(at)
            if place is not None: self.birth(kind, place, many)

    def place(self, at):
        """The point particles come from now: form 1 the first point, 2 on the way from the first to the second, 3 on the curve of three points (800A3488, 800A327C)."""
        form = self.h(at + 0xFC); a, b, c = (struct.unpack_from('<3h', self.m, at + 8 * i) for i in range(3)); now = self.h(at + 0xF0); whole = self.m[at + 0xE0]
        way = lambda p, q: s16(p + divide((q - p) * now, whole))
        if form == 1: return a
        if form == 2: return tuple(way(p, q) for p, q in zip(a, b)) if whole else a
        if form == 3: return tuple(way(way(p, q), way(q, r)) for p, q, r in zip(a, b, c)) if whole else a
        return None

    def birth(self, kind, place, many):                                                            # 800A303C
        at = kind * KIND; self.m[at + 0x14E] = 0; free = SIZE; h = self.h
        while many > 0 and h(at + 0x15C) < h(at + 0x15A):
            one = next((SIZE + ONE * i for i in range(ALIVE) if not self.m[SIZE + ONE * i + 0x1B]), None)
            if one is None: return
            self.put(at + 0x15C, h(at + 0x15C) + 1); self.m[one + 0x18] = kind & 255; self.m[one + 0x1B] = 1; many -= 1
            self.put(one + 0x12, self.random(h(at + 0x162) << 5) + h(at + 0x160) * 32 - h(at + 0x162) * 16)
            self.put(one + 0x16, self.random(h(at + 0x164) << 1) - h(at + 0x164))
            for i, most in enumerate((h(at + 0x166), h(at + 0x168), h(at + 0x16A) & 0x7F)): struct.pack_into('<I', self.m, one + 4 * i, place[i] * 16 + (s16(self.random(most)) << 8) - most * 128 & 0xFFFFFFFF)
            for i in range(3): most = h(at + 0x16C + 2 * i); self.put(one + 0xC + 2 * i, self.random(most << 5) - most * 16)
            self.m[one + 0x19] = self.m[one + 0x1A] = 0

    def fly(self, late=False):
        """One frame of flight for each particle (800A38B4): its speed is its own and that of its step, which runs towards the next step's."""
        for i in range(ALIVE):
            one = SIZE + ONE * i
            if not self.m[one + 0x1B]: continue
            kind = self.m[one + 0x18] * KIND; at = kind + STEP * self.m[one + 0x19]; self.move(one, at)
            if late and not self.m[at + 0xE]: self.end(one, kind)
            self.m[one + 0x1A] = self.m[one + 0x1A] + 1 & 255
            if self.m[at + 0xE] <= self.m[one + 0x1A]: self.m[one + 0x1A] = 0; self.m[one + 0x19] = self.m[one + 0x19] + 1 & 255
            if not late and not self.m[kind + STEP * self.m[one + 0x19] + 0xE]: self.end(one, kind)

    def end(self, one, kind): self.m[one + 0x1B] = 0; self.put(kind + 0x15C, self.h(kind + 0x15C) - 1)

    def move(self, one, at):
        frames = self.m[at + 0xE]; now = self.m[one + 0x1A]
        if not frames: return
        run = lambda k: self.h(at + k) + divide((self.h(at + STEP + k) - self.h(at + k)) * now, frames)
        self.put(one + 0x12, self.h(one + 0x12) + (self.h(one + 0x16) + run(6)) * 16)
        for i in range(3): struct.pack_into('<I', self.m, one + 4 * i, self.word(one + 4 * i) + self.h(one + 0xC + 2 * i) + run(2 * i) & 0xFFFFFFFF)

    def seen(self, view):
        """The particles alive as pictures: (depth, across, down, half width, half height, angle, u, v, across the sheet, down the sheet, light, mix), sizes in dots of the picture."""
        out = []
        for i in range(ALIVE):
            one = SIZE + ONE * i
            if not self.m[one + 0x1B]: continue
            k = self.p.kinds[self.m[one + 0x18]]; step = min(self.m[one + 0x19], 15); a, b = k.steps[step], k.steps[step + 1]; now = self.m[one + 0x1A]
            if not a['frames']: continue
            q = F.Field.see(view, [self.word(one + 4 * j) / 16 for j in range(3)])
            if q is None or q[2] / 4 + k.nearer <= 0: continue
            run = lambda p, q_: p + divide((q_ - p) * now, a['frames']); near = view['zoom'] / (q[2] / 4 + k.nearer) * (2 if k.double else 1)
            out.append((q[2] / 4 + k.nearer, q[0], q[1], run(a['width'], b['width']) * near, run(a['height'], b['height']) * near, self.h(one + 0x12) * 2 * math.pi / 4096, a['u'], a['v'], a['across'], a['down'], tuple(run(x, y) for x, y in zip(a['light'], b['light'])), a['mix']))
        return out

    def dots(self, view, limit=400):
        """`seen` as dots for `Background.image`: (depth, x, y, red, green, blue, mix). Light 128 is the sheet's own colour; mix 0 to 3 are the console's four ways, 4 covers."""
        out = []
        for d, x, y, w, h, turn, u, v, across, down, light, mix in self.seen(view):
            if not (0 < w < limit and 0 < h < limit): continue
            c, s = math.cos(turn), math.sin(turn); r = int(math.hypot(w, h)) + 1
            for py in range(int(y) - r, int(y) + r + 1):
                for px in range(int(x) - r, int(x) + r + 1):
                    a = (px + .5 - x) * c + (py + .5 - y) * s; b = -(px + .5 - x) * s + (py + .5 - y) * c
                    if not (-w <= a < w and -h <= b < h): continue
                    k = self.p.sheet.dot(u + int((a + w) / (2 * w) * across), v + int((b + h) / (2 * h) * down))
                    if k: out.append((d, px, py) + tuple(min(255, ((k >> 5 * j & 31) * 33 >> 2) * light[j] >> 7) for j in range(3)) + (mix if mix < 4 else 4,))
        return out


def every(disc):
    """The fields of a disc that have particles."""
    for f in F.fields(disc):
        if not f.empty and len(f.parts) > PART and len(f.parts[PART]) == SIZE: yield Particles(disc, f.number, f)


def check(disc):
    bad = []; n = kinds = sources = 0; forms = collections.Counter(); mixes = collections.Counter(); opened = collections.Counter(); without = 0
    for f in F.fields(disc):
        if f.empty: continue
        try: p = Particles(disc, f.number, f)
        except ValueError as e:
            if 'sheet' in str(e): bad.append(str(e))
            continue
        ops = {F.decode(w)[0] for w in f.script.words} & {ON, OFF, HERE} if f.script else set()
        if p.sheet is None:
            if ops: bad.append('field %d %s switches particles it does not have' % (f.number, f.name))
            without += 1; continue
        n += 1; ks = [k for k in p.kinds if k.used]; ss = [s for s in p.sources if s.used]; kinds += len(ks); sources += len(ss)
        for s in ss:
            forms[s.form] += 1
            for k, r in s.rows:
                if k != -1 and not 0 <= k < KINDS: bad.append('field %d %s: a source of kind %d' % (f.number, f.name, k))
            if s.open_fa: opened['source FA'] += 1
            if any(p_[3] for p_ in s.points): opened['source, fourth number of a point'] += 1
            if any(any(p_) for p_ in s.points[3:]): opened['source, points from the fourth on'] += 1
            if any(s.b[0xE1:0xF0]): opened['source E1 to EF'] += 1
        for k in ks:
            for i, t in enumerate(k.flight()):
                if t['frames']:
                    mixes[t['mix']] += 1
                    if t['v'] < p.sheet.row and t['width'] and t['height'] and any(t['light']): opened['step above the sheet'] += 1
                    if t['v'] + t['down'] > 256 or t['u'] + t['across'] > 256: opened['step over the edge'] += 1
                if t['open']: opened['step 13'] += 1
            for x in ('open_156', 'open_158', 'open_15e', 'open_172'):
                if getattr(k, x): opened['kind ' + x[5:].upper()] += 1
        for i, what, s in p.switches():
            if s is not None and not 0 <= s < 16: opened['switch of source %d (the program takes %d)' % (s, s & 15)] += 1
    return bad, dict(fields=n, without=without, kinds=kinds, sources=sources, forms=dict(sorted(forms.items())), mixes=dict(sorted(mixes.items())), open=dict(opened))


def bench(disc, say=print, frames=90, most=None):
    """The routine that runs a scene ahead (800A3FE0: sources, births, flight, ends) on the bench, against `Show.before`: the 14,112 bytes of kinds, sources and particles must be the same."""
    import random
    import r3000
    m = r3000.Machine(); m.load(0x80010000, disc.program()); m.write(0x8005F0F0, bytes(0x8008E958 - 0x8005F0F0)); two = disc.unpacked('root/2'); m.load(0x80098000, two); m.write(0x80098000 + len(two), bytes(0x20000)); m.r[28] = 0x8005EC24
    table, reader = F.chance(disc); base, figures = 0x801B0000, 0x801C0000; rng = random.Random(8); n = bad = births = 0
    for p in every(disc):
        if most and n >= most: break
        b = bytearray(p.b); on = {}; start = rng.randrange(256); marks = bytearray(16)
        for i, s in enumerate(p.sources):
            struct.pack_into('<h', b, KINDS * KIND + SOURCE * i + 0xF8, rng.randrange(frames // 2, frames))
            if s.form in (2, 3) and not s.along: continue                                          # the game would divide by zero
            if rng.random() < .85: on[i] = None; marks[i] = 1
            if rng.random() < .15:
                w = rng.randrange(20); at = tuple(rng.randrange(-2000, 2000) for _ in range(3)); on[i] = at; marks[i] = 0x80 | w; m.write(figures + 0x264 * w + 0x190, struct.pack('<3i', *(v * 4096 for v in at)))
                on = {j: (at if marks[j] == marks[i] else v) for j, v in on.items()}
        q = Particles.__new__(Particles); q.b = bytes(b); q.sources = [Source(q.b[KINDS * KIND + SOURCE * i:KINDS * KIND + SOURCE * i + SOURCE]) for i in range(16)]; own = Show(q, table, on, start); first = bytes(own.m)
        m.write(base, first + bytes(0x5F40 - len(first))); m.write(0x80070638, bytes(marks)); m.write(0x80085224, struct.pack('<I', figures)); m.b[m.at(reader)] = start
        m.call(0x800A3FE0, base); own.before(); real = m.bytes(base, len(own.m)); n += 1; births += sum(1 for i in range(ALIVE) if own.m[SIZE + ONE * i + 0x1B])
        if real != bytes(own.m) or m.b[m.at(reader)] != own.chance:
            bad += 1; at = next((i for i in range(len(real)) if real[i] != own.m[i]), None)
            if bad < 5: say('field %d %s: not the same from byte %s on' % (p.number, p.field.name, at if at is None else hex(at)))
    say('%s %d fields of up to %d frames, %d particles alive at the end: %s' % ('BAD ' if bad else 'ok  ', n, frames, births, 'not the same in %d' % bad if bad else 'byte for byte the same as in the game')); return not bad


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('disc'); a.add_argument('--check', action='store_true'); a.add_argument('--bench', action='store_true'); a.add_argument('--field', type=int)
    a.add_argument('--sheet'); a.add_argument('--out'); a.add_argument('--frame', type=int, default=60); a.add_argument('--on', type=int, nargs='*'); a = a.parse_args(); d = X.Disc(a.disc)
    if a.check:
        bad, v = check(d); print('\n'.join(bad[:30] + ['%s: %s' % ('BAD' if bad else 'ok', v)])); return 1 if bad else 0
    if a.bench: return 0 if bench(d) else 1
    if a.field is None: print('\n'.join('%4d %-10s sheet from row %3d, kinds %2d, sources %2d, switched %s' % (p.number, p.field.name, p.sheet.row, sum(k.used for k in p.kinds), sum(s.used for s in p.sources), sorted({(w, s) for _, w, s in p.switches()}, key=str)[:6]) for p in every(d))); return 0
    p = Particles(d, a.field)
    if p.sheet is None: print('field %d has no particles' % a.field); return 1
    if a.sheet: B.png(a.sheet, *p.sheet.image())
    if a.out:
        import ff8_scene as S
        w = Show(p, F.chance(d)[0], {i: None for i in a.on} if a.on else S.sources(p.field) if a.on is not None else None); w.before()
        for _ in range(a.frame): w.step()
        x = w.dots(p.field.views()[0]); width, height, rgba, _, _ = B.Background(d, a.field).image(layer=x); B.png(a.out, width, height, rgba); print('%d particles, %d dots' % (len(w.seen(p.field.views()[0])), len(x)))
    if not (a.sheet or a.out):
        for i, k in enumerate(p.kinds):
            if k.used: print('kind %2d: at most %d, box %s, speed %s, angle %d ± %d, spin ± %d%s; steps %s' % (i, k.most, k.box, k.speeds, k.angle, k.angles, k.spins, ', double size' if k.double else '', [(t['frames'], (t['width'], t['height']), t['speed'], t['light'], t['mix'], (t['u'], t['v'], t['across'], t['down'])) for t in k.flight()]))
        for i, s in enumerate(p.sources):
            if s.used: print('source %2d: form %d, %s, along %d, phases %s, before %d; %s' % (i, s.form, [q[:3] for q in s.points[:s.form]], s.along, [x for x in s.phases if x], s.before, [(k, [r for r, x in zip(rs, s.phases) if x]) for k, rs in s.rows if k >= 0]))
        print('switches: %s' % [(w, s) for _, w, s in p.switches()])
    return 0


if __name__ == '__main__': sys.exit(main())
