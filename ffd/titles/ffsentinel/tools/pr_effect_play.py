#!/usr/bin/env python3
"""The player behind tools/pr_effects.py: moves the particles, ribbons, solids and sprites of an effect of a Pixel Remaster and draws them. Page: docs/games/pr-effects.md.

The picture program (``dot``) is the game's own, written out from its text (tools/pr_effects.py --shader); ``pr_effects.py --check`` holds both against each other. How the engine moves a particle follows what its
makers say of each setting (MEDIUM); chance is ours, so no two showings are alike in the game or here. Standard library only."""
import itertools, math, os, random, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_effects as F  # noqa: E402
from pr_effects import Dial, Tint, crc, curve, euler, matrix, put, spelled, swung, three, times, turned  # noqa: E402

STEP = 1 / 60
TAU = 2 * math.pi
GRAVITY = -9.81


def back(m):
    """The way back of a place, turn and size."""
    a, b, c, x, d, e, f, y, g, h, i, z = m; k = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(k) < 1e-12: return F.WHERE
    k = 1 / k; n = ((e * i - f * h) * k, (c * h - b * i) * k, (b * f - c * e) * k, (f * g - d * i) * k, (a * i - c * g) * k, (c * d - a * f) * k, (d * h - e * g) * k, (b * g - a * h) * k, (a * e - b * d) * k)
    return n[0], n[1], n[2], -(n[0] * x + n[1] * y + n[2] * z), n[3], n[4], n[5], -(n[3] * x + n[4] * y + n[5] * z), n[6], n[7], n[8], -(n[6] * x + n[7] * y + n[8] * z)


def joined(p, q):
    """First q, then p."""
    a, b, c, d = p; x, y, z, w = q; return d * x + a * w + b * z - c * y, d * y - a * z + b * w + c * x, d * z + a * y - b * x + c * w, d * w - a * x - b * y - c * z


def unit(v): n = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2]); return (v[0] / n, v[1] / n, v[2] / n) if n > 1e-9 else (0.0, 0.0, 0.0)
def long(m, k): return math.sqrt(m[k] ** 2 + m[k + 4] ** 2 + m[k + 8] ** 2)


# ------------------------------------------------------------------ unrest
_P = list(range(256)); random.Random(1).shuffle(_P); _P += _P
_G = [(1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0), (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1), (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1), (1, 1, 0), (-1, 1, 0), (0, -1, 1), (0, -1, -1)]


def slope(x, y, z):
    """How a smooth field of chance rises at a place, along x, y and z."""
    i, j, k = math.floor(x), math.floor(y), math.floor(z); x -= i; y -= j; z -= k; i &= 255; j &= 255; k &= 255; out = [0.0, 0.0, 0.0]
    fx, fy, fz = (t * t * t * (t * (t * 6 - 15) + 10) for t in (x, y, z)); dx, dy, dz = (30 * t * t * (t * (t - 2) + 1) for t in (x, y, z))
    for a in 0, 1:
        for b in 0, 1:
            for c in 0, 1:
                g = _G[_P[_P[_P[i + a] + j + b] + k + c] & 15]; d = g[0] * (x - a) + g[1] * (y - b) + g[2] * (z - c); wx, wy, wz = (fx if a else 1 - fx), (fy if b else 1 - fy), (fz if c else 1 - fz)
                out[0] += g[0] * wx * wy * wz + d * (dx if a else -dx) * wy * wz; out[1] += g[1] * wx * wy * wz + d * wx * (dy if b else -dy) * wz; out[2] += g[2] * wx * wy * wz + d * wx * wy * (dz if c else -dz)
    return out


def swirl(x, y, z):
    """A current without a source or an end, made from three such fields."""
    a, b, c = slope(x, y, z), slope(x + 100.3, y + 27.1, z + 5.7), slope(x + 41.9, y + 211.7, z + 77.3); return c[1] - b[2], a[2] - c[0], b[0] - a[1]


# ------------------------------------------------------------------ particles
class Particle:
    __slots__ = ('age', 'life', 'at', 'way', 'size', 'turn', 'tint', 'r', 'born', 'trail', 'state', 'spin', 'pace', 'axes', 'number')


class Running:
    """An emitter at work. ``m`` is its place in the world as its particles see it."""
    def __init__(self, e, show, seed):
        v = e.v; I = v['InitialModule']; self.e, self.show, self.rng = e, show, random.Random(seed); self.alive = []; self.count = 0; self.clock = 0.0; self.owed = 0.0; self.going = False; self.ghosts = []; self.done_bursts = {}; self.last = None; self.v = v
        self.life, self.speed, self.tint, self.heavy, self.delay = Dial(I['startLifetime']), Dial(I['startSpeed']), Tint(I['startColor']), Dial(I['gravityModifier']), Dial(v['startDelay'])
        self.size = [Dial(I[k]) for k in (('startSize', 'startSizeY', 'startSizeZ') if I['size3D'] else ('startSize',))]; self.turn = [Dial(I[k]) for k in (('startRotationX', 'startRotationY', 'startRotation') if I['rotation3D'] else ('startRotation',))]
        E = v['EmissionModule']; self.rate = Dial(E['rateOverTime']) if E['enabled'] else None; self.by_way = Dial(E['rateOverDistance']) if E['enabled'] and not Dial(E['rateOverDistance']).idle() else None
        self.bursts = [(b['time'], Dial(b['countCurve']), b['cycleCount'], b['repeatInterval'], b.get('probability', 1.0)) for b in E['m_Bursts'][:E['m_BurstCount']]] if E['enabled'] else []
        on = lambda k: v[k] if v[k].get('enabled') else None; self.shape = on('ShapeModule')
        self.grow = self._axes(on('SizeModule'), 'curve', 'y', 'z'); self.whirl = self._axes(on('RotationModule'), 'x', 'y', 'curve', True); self.dye = Tint(on('ColorModule')['gradient']) if on('ColorModule') else None
        w = on('VelocityModule'); self.wind = None if w is None else [Dial(w[k]) for k in ('x', 'y', 'z', 'orbitalX', 'orbitalY', 'orbitalZ', 'radial', 'speedModifier')] + [[Dial(w[k]) for k in ('orbitalOffsetX', 'orbitalOffsetY', 'orbitalOffsetZ')], w['inWorldSpace']]
        f = on('ForceModule'); self.pull = None if f is None else ([Dial(f[k]) for k in 'xyz'], f['inWorldSpace']); c = on('ClampVelocityModule')
        self.brake = None if c is None else ([Dial(c[k]) for k in 'xyz'] if c['separateAxis'] else Dial(c['magnitude']), c['dampen'], Dial(c['drag']), c['multiplyDragByParticleSize'], c['multiplyDragByParticleVelocity'])
        n = on('NoiseModule'); self.unrest = None if n is None else ([Dial(n[k]) for k in (('strength', 'strengthY', 'strengthZ') if n['separateAxes'] else ('strength',))], n['frequency'], n['damping'], n['octaves'], n['octaveMultiplier'], n['octaveScale'],
                                                                   Dial(n['scrollSpeed']), Dial(n['positionAmount']), Dial(n['rotationAmount']), Dial(n['sizeAmount']), n['quality'])
        u = on('UVModule'); self.sheet = None if u is None else (u, Dial(u['frameOverTime']), Dial(u['startFrame'])); h = on('InheritVelocityModule'); self.heir = None if h is None else (h['m_Mode'], Dial(h['m_Curve']))
        self.by_speed = {k: x for k, x in (('size', on('SizeBySpeedModule')), ('turn', on('RotationBySpeedModule')), ('tint', on('ColorBySpeedModule'))) if x}
        if 'size' in self.by_speed: x = self.by_speed['size']; self.by_speed['size'] = Dial(x['curve']), x['range']['x'], x['range']['y']
        if 'turn' in self.by_speed: x = self.by_speed['turn']; self.by_speed['turn'] = Dial(x['curve']), x['range']['x'], x['range']['y']
        if 'tint' in self.by_speed: x = self.by_speed['tint']; self.by_speed['tint'] = Tint(x['gradient']), x['range']['x'], x['range']['y']
        t = on('TrailModule'); self.tail = None if t is None else (t, Dial(t['lifetime']), Dial(t['widthOverTrail']), Tint(t['colorOverTrail']), Tint(t['colorOverLifetime']))
        self.world = v['moveWithTransform'] == 1; self.wait = self.delay(0, self.rng.random()); self.m = self.first = F.WHERE

    @staticmethod
    def _axes(m, a, b, c, only_last=False):
        if m is None: return None
        return [Dial(m[a]), Dial(m[b]), Dial(m[c])] if m['separateAxes'] else [Dial(m[c if only_last else a])]

    def place(self, m, q, own):
        """The world as this emitter sees it, by its way to take the size of the nodes above."""
        mode = self.v['scalingMode']; self.whole = m
        self.m = m if mode == 0 else matrix((m[3], m[7], m[11]), q, own if mode == 1 else (1, 1, 1)); self.inv = back(self.m); self.q = q; self.big = (1, 1, 1) if mode == 2 else (long(self.m, 0), long(self.m, 1), long(self.m, 2)); self.own = own if mode == 2 else (1, 1, 1)

    def start(self):
        self.going = True; self.clock = 0.0; self.owed = 0.0; self.done_bursts = {}; self.last = None
        if self.v['prewarm'] and self.v['looping']:
            for _ in range(int(self.v['lengthInSec'] / STEP)): self.move(STEP)

    def stop(self): self.going = False; self.alive = []; self.ghosts = []

    # ---- birth
    def spot(self):
        """(place, way) of a new particle in the emitter's own space."""
        s, r = self.shape, self.rng
        if s is None: return (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        kind = s['type']; rad = s['radius']['value']; thick = s['radiusThickness']; arc = math.radians(s['arc']['value']); mode = s['arc']['mode']; turn_ = Dial(s['arc']['speed'])(0) if mode else 0
        if mode == 0: th = r.random()
        elif mode == 3: th = self.nth / max(1, self.many)
        else: th = self.clock * turn_ / 1; th = th % 1 if mode == 1 else 1 - abs(1 - th % 2)
        if s['arc']['spread'] and mode: th = math.floor(th / s['arc']['spread']) * s['arc']['spread']
        th *= arc; c, n = math.cos(th), math.sin(th)
        if kind in (0, 1, 2, 3):
            z = r.uniform(-1, 1) if kind < 2 else r.random(); f = math.sqrt(max(0, 1 - z * z)); d = (f * c, f * n, z); inner = 1 - thick if kind in (0, 2) else 1; k = rad * (inner ** 3 + (1 - inner ** 3) * r.random()) ** (1 / 3); p = (d[0] * k, d[1] * k, d[2] * k)
        elif kind in (4, 7, 8, 9):
            inner = 1 - thick if kind in (4, 8) else 1; f = math.sqrt(inner * inner + (1 - inner * inner) * r.random()); a = math.radians(min(s['angle'], 90)); d = unit((c * f * math.sin(a), n * f * math.sin(a), math.cos(a))); p = (rad * f * c, rad * f * n, 0.0)
            if kind in (8, 9): h = r.random() * s['length'] / max(1e-6, d[2]); p = tuple(x + h * y for x, y in zip(p, d))
        elif kind in (10, 11): inner = 1 - thick if kind == 10 else 1; f = math.sqrt(inner * inner + (1 - inner * inner) * r.random()); d = (c, n, 0.0); p = (rad * f * c, rad * f * n, 0.0)
        elif kind == 12: x = r.uniform(-1, 1) if s['radius']['mode'] == 0 else 2 * (self.nth / max(1, self.many - 1) if s['radius']['mode'] == 3 else self.clock * Dial(s['radius']['speed'])(0) % 1) - 1; p = (rad * x, 0.0, 0.0); d = (0.0, 1.0, 0.0)
        elif kind in (5, 15, 16):
            p = [r.uniform(-.5, .5) for _ in range(3)]
            if kind > 5:
                for k in r.sample(range(3), 1 if kind == 15 else 2): p[k] = math.copysign(.5, p[k])
            p = tuple(p); d = (0.0, 0.0, 1.0)
        elif kind == 17: w = TAU * r.random(); f = s['donutRadius'] * math.sqrt((1 - thick) ** 2 + (1 - (1 - thick) ** 2) * r.random()); d = (c * math.cos(w), n * math.cos(w), math.sin(w)); p = (rad * c + d[0] * f, rad * n + d[1] * f, d[2] * f)
        elif kind == 18: p = (r.uniform(-.5, .5), r.uniform(-.5, .5), 0.0); d = (0.0, 0.0, 1.0)
        elif kind == 6 and self.e.solid is not None:
            o = self.e.solid
            if s['placementMode'] == 0: i = r.randrange(len(o.points)); p, d = o.points[i], o.normals[i]
            else:
                a, b, g = r.choice(o.faces); u, w = r.random(), r.random()
                if s['placementMode'] == 1: w = 0
                elif u + w > 1: u, w = 1 - u, 1 - w
                p, d = (tuple(x[a][k] + u * (x[b][k] - x[a][k]) + w * (x[g][k] - x[a][k]) for k in range(3)) for x in (o.points, o.normals)); d = unit(d)
            if s['m_MeshNormalOffset']: p = tuple(x + y * s['m_MeshNormalOffset'] for x, y in zip(p, d))
        else: p, d = (0.0, 0.0, 0.0), (0.0, 0.0, 1.0)
        z = three(s['m_Scale']); q = euler(*(math.radians(x) for x in three(s['m_Rotation']))); o = three(s['m_Position']); p = turned(q, tuple(a * b for a, b in zip(p, z))); p = (p[0] + o[0], p[1] + o[1], p[2] + o[2]); d = unit(turned(q, tuple(a * b for a, b in zip(d, z))))
        if s['randomPositionAmount']: p = tuple(x + s['randomPositionAmount'] * r.uniform(-1, 1) for x in p)
        if s['sphericalDirectionAmount']: k = s['sphericalDirectionAmount']; g = unit(p); d = unit(tuple(x + (y - x) * k for x, y in zip(d, g)))
        if s['randomDirectionAmount']: k = s['randomDirectionAmount']; g = unit(tuple(r.gauss(0, 1) for _ in range(3))); d = unit(tuple(x + (y - x) * k for x, y in zip(d, g)))
        return tuple(a * b for a, b in zip(p, self.own)), d

    def give(self, late=0.0, parent=None):
        """One more particle, born so many seconds ago; from a parent it takes its place."""
        if len(self.alive) >= self.v['InitialModule']['maxNumParticles']: return
        r = self.rng; t = (self.clock % self.v['lengthInSec']) / self.v['lengthInSec']; p = Particle(); at, d = self.spot(); p.life = max(1e-4, self.life(t, r.random())); p.age = 0.0; s = self.speed(t, r.random()); way = tuple(s * x for x in d); I = self.v['InitialModule']
        one = r.random(); p.size = tuple(x(t, r.random()) for x in self.size); p.size = p.size if len(p.size) == 3 else p.size * 3
        a = [x(t, r.random()) for x in self.turn]; a = [-x if r.random() < I['randomizeRotationDirection'] else x for x in a]; p.turn = tuple(a) if len(a) == 3 else (0.0, 0.0, a[0]); p.tint = self.tint(t, one); p.r = [r.random() for _ in range(16)]; p.spin = -1 if r.random() < I['randomizeRotationDirection'] else 1; p.pace = 1.0; p.trail = []; p.state = None
        if self.shape is not None and self.shape['alignToDirection']: p.turn = (p.turn[0] + math.asin(max(-1, min(1, -d[1]))), p.turn[1] + math.atan2(d[0], d[2]), p.turn[2])
        m = self.m
        if parent is not None:
            home, x, w, share = parent; base = put(home.m, x) if not home.world else x; flow = swung(home.m, w) if not home.world else w; turned_ = swung(m, at)
            at = tuple(a + b for a, b in zip(base, turned_)); way = swung(m, way)
            if self.heir is not None: k = self.heir[1](0, r.random()); way = tuple(a + k * b for a, b in zip(way, flow))
            if not self.world: at = put(self.inv, at); way = swung(self.inv, way)
            if share is not None: p.tint = tuple(a * b for a, b in zip(p.tint, share[0])) if share[0] else p.tint; p.size = tuple(a * share[1] for a in p.size)
        elif self.world:
            at = put(m, at); way = swung(m, way)
            if self.heir is not None and self.last is not None: k = self.heir[1](0, r.random()); way = tuple(a + k * (b - c) / STEP for a, b, c in zip(way, (m[3], m[7], m[11]), self.last))
        p.at, p.way = at, way; p.axes = self.m if self.world else None; self.count += 1; p.number = self.count; self.alive.append(p)
        for kind, sub, share, odds in self.e.subs:
            if kind == 0 and r.random() < odds: p.state = p.state or []; p.state.append([self.show.running[sub], 0.0, 0.0, share, {}])
        if late: self._one(p, late)

    def _burst(self, done, clock, dt, length, parent=None):
        for k, (t0, many, cycles, gap, odds) in enumerate(self.bursts):
            n = done.get(k, 0)
            while (not cycles or n < cycles) and t0 + n * gap <= clock + 1e-9 and t0 + n * gap <= length:
                n += 1
                if self.rng.random() <= odds:
                    self.many = int(many(min(1, clock / length), self.rng.random()) + .5)
                    for self.nth in range(self.many): self.give(0, parent() if parent else None)
                if not gap and not cycles: break
            done[k] = n

    def _pay(self):
        many = int(self.owed); self.owed -= many
        for _ in range(min(many, self.v['InitialModule']['maxNumParticles'] - len(self.alive))): self.give()

    # ---- the step
    def move(self, dt):
        dt *= self.v['simulationSpeed']; length = self.v['lengthInSec']; self.nth, self.many = 0, 1
        if self.going and not self.e.called:
            if self.wait > 0: self.wait -= dt; extra = -self.wait; dt_ = extra if extra > 0 else 0
            else: dt_ = dt
            if dt_ > 0 and (self.v['looping'] or self.clock < length):
                before = self.clock; self.clock += dt_
                if self.v['looping'] and int(self.clock / length) != int(before / length): self.done_bursts = {}
                now = self.clock % length if self.v['looping'] else min(self.clock, length)
                self._burst(self.done_bursts, now, dt_, length)
                if self.rate is not None:
                    self.owed += self.rate(now / length, .5) * dt_; self._pay()
                if self.by_way is not None and self.last is not None:
                    self.owed += self.by_way(now / length, .5) * math.dist(self.last, (self.m[3], self.m[7], self.m[11])); self._pay()
            self.last = (self.m[3], self.m[7], self.m[11])
        keep = []
        for p in self.alive:
            if self._one(p, dt): keep.append(p)
            else:
                for kind, sub, share, odds in self.e.subs:
                    if kind == 2 and self.rng.random() < odds: q = self.show.running[sub]; q.done_bursts = {}; q._burst({}, 0.0, 0, max(q.v['lengthInSec'], 1e-3), lambda: (self, p.at, p.way, self._share(p, share)))
                if self.tail is not None and not self.tail[0]['dieWithParticles'] and p.trail: self.ghosts.append(p)
        self.alive = keep
        if self.tail is not None:
            self.ghosts = [p for p in self.ghosts if self._fade(p, dt)]

    def _share(self, p, bits): return (self.colour(p) if bits & 1 else None, self.extent(p)[0] if bits & 2 else 1.0) if bits & 3 else None

    def _one(self, p, dt):
        p.age += dt
        if p.age >= p.life: return False
        t = p.age / p.life; vx, vy, vz = p.way; r = p.r; x, y, z = p.at
        if self.heavy.steady != 0:
            g = GRAVITY * self.heavy(t, r[0]) * dt
            if g:
                if self.world: vy += g
                else: k = swung(self.inv, (0, g * 1.0, 0)); big = self.big[1]; vx += k[0] * big; vy += k[1] * big; vz += k[2] * big
        if self.pull is not None:
            f = tuple(d(t, r[1 + k]) * dt for k, d in enumerate(self.pull[0]))
            if self.pull[1] != self.world: f = swung(self.inv, f) if self.pull[1] else swung(p.axes or self.m, f)
            vx += f[0]; vy += f[1]; vz += f[2]
        if self.brake is not None:
            lim, soft, drag, by_size, by_pace = self.brake
            if isinstance(lim, list):
                v = [vx, vy, vz]
                for k in range(3):
                    top = abs(lim[k](t, r[4]))
                    if abs(v[k]) > top: v[k] = math.copysign(abs(v[k]) + (top - abs(v[k])) * soft, v[k])
                vx, vy, vz = v
            else:
                s = math.sqrt(vx * vx + vy * vy + vz * vz); top = max(0.0, lim(t, r[4]))
                if s > top and s > 0: k = (s + (top - s) * soft) / s; vx *= k; vy *= k; vz *= k
            k = drag(t, r[5])
            if k:
                s = math.sqrt(vx * vx + vy * vy + vz * vz)
                if by_size: e = max(self.extent(p)) / 2; k *= math.pi * e * e
                if by_pace: k *= s * s
                if s > 0: k = max(0.0, 1 - k * dt / s); vx *= k; vy *= k; vz *= k
        p.way = vx, vy, vz; ax = ay = az = 0.0; pace = 1.0
        if self.wind is not None:
            w = self.wind; f = (w[0](t, r[6]), w[1](t, r[7]), w[2](t, r[8]))
            if w[9] != self.world: f = swung(self.inv, f) if w[9] else swung(p.axes or self.m, f)
            ax, ay, az = f; pace = w[7](t, r[9]); ox, oy, oz, out = (w[k](t, r[10]) for k in (3, 4, 5, 6))
            if ox or oy or oz or out:
                c = tuple(d(t, r[11]) for d in w[8]); c = put(p.axes or self.m, c) if self.world else c; q = (x - c[0], y - c[1], z - c[2]); spin = (ox, oy, oz); spin = unitless(p.axes or self.m, spin) if self.world else spin
                n = euler_step(q, spin, dt * pace); g = unit(q); k = out * dt * pace; x, y, z = c[0] + n[0] + g[0] * k, c[1] + n[1] + g[1] * k, c[2] + n[2] + g[2] * k; vx, vy, vz = p.way = euler_step((vx, vy, vz), spin, dt * pace)
        if self.unrest is not None:
            s, freq, damp, octaves, by, wide, run, to_place, to_turn, to_size, quality = self.unrest; k = self.clock * run(0, .5); a = (0.0, 0.0, 0.0); amp = 1.0; f = freq
            for _ in range(octaves): g = swirl(x * f + k, y * f + 3.3, z * f + 9.1); a = tuple(i + amp * j for i, j in zip(a, g)); amp *= by; f *= wide
            n = [d(t, r[12]) for d in s]; n = n if len(n) == 3 else n * 3; e = 1 / freq if damp and freq > 0 else 1.0; k = to_place(t, r[13]) * e; ax += a[0] * n[0] * k; ay += a[1] * n[1] * k; az += a[2] * n[2] * k; k = to_turn(t, r[13])
            if k: p.turn = (p.turn[0], p.turn[1], p.turn[2] + a[2] * n[2] * k * dt)
        p.pace = pace * math.sqrt((vx + ax) ** 2 + (vy + ay) ** 2 + (vz + az) ** 2); p.at = x + (vx + ax) * dt * pace, y + (vy + ay) * dt * pace, z + (vz + az) * dt * pace
        if self.whirl is not None:
            w = [d(t, r[14]) * dt * p.spin for d in self.whirl]; p.turn = (p.turn[0] + w[0], p.turn[1] + w[1], p.turn[2] + w[2]) if len(w) == 3 else (p.turn[0], p.turn[1], p.turn[2] + w[0])
        if 'turn' in self.by_speed: d, lo, hi = self.by_speed['turn']; p.turn = (p.turn[0], p.turn[1], p.turn[2] + dt * p.spin * d(min(1, max(0, (p.pace - lo) / max(1e-6, hi - lo))), r[14]))
        if self.tail is not None and r[15] <= self.tail[0]['ratio']:
            at = p.at if self.world else put(self.m, p.at)
            if not p.trail or math.dist(p.trail[-1][1], at) >= self.tail[0]['minVertexDistance']: p.trail.append((0.0, at))
            self._fade(p, dt)
        for s in p.state or ():
            q = s[0]; L = q.v['lengthInSec']; delay = q.wait
            if s[1] == 0.0: s.append(delay)
            s[1] += dt; now = s[1] - s[5]
            if now < 0 or (now > L and not q.v['looping']): continue
            who = lambda: (self, p.at, p.way, self._share(p, s[3])); was = q.clock; q.clock = now
            q._burst(s[4], now % L if q.v['looping'] else now, dt, L, who)
            if q.rate is not None:
                s[2] += q.rate((now % L) / L, .5) * dt; many = int(s[2]); s[2] -= many
                for _ in range(min(many, q.v['InitialModule']['maxNumParticles'] - len(q.alive))): q.give(0, who())
            q.clock = was
        return True

    def _fade(self, p, dt):
        """Lets the trail of a particle grow old; false when nothing is left."""
        span = self.tail[1](p.age / p.life if p.age < p.life else 1, p.r[3]) * p.life
        p.trail = [(a + dt, x) for a, x in p.trail if a + dt < span]; return bool(p.trail)

    # ---- how it looks
    def extent(self, p):
        t = p.age / p.life; k = p.size
        if self.grow is not None: g = [d(t, p.r[2]) for d in self.grow]; k = tuple(a * b for a, b in zip(k, g if len(g) == 3 else g * 3))
        if 'size' in self.by_speed: d, lo, hi = self.by_speed['size']; g = d(min(1, max(0, (p.pace - lo) / max(1e-6, hi - lo))), p.r[2]); k = tuple(a * g for a in k)
        return k

    def colour(self, p):
        c = p.tint
        if self.dye is not None: c = tuple(a * b for a, b in zip(c, self.dye(p.age / p.life, p.r[1])))
        if 'tint' in self.by_speed: d, lo, hi = self.by_speed['tint']; c = tuple(a * b for a, b in zip(c, d(min(1, max(0, (p.pace - lo) / max(1e-6, hi - lo))), p.r[1])))
        return c

    def frame(self, p):
        """The part of the picture that a particle shows: (left, low, right, high), and the sprite where the frames are sprites."""
        if self.sheet is None: return (0.0, 0.0, 1.0, 1.0), None
        u, over, first = self.sheet; t = p.age / p.life; nx, ny = max(1, u['tilesX']), max(1, u['tilesY']); one = u['animationType'] == 1 and not u['mode']; n = len(u['sprites']) if u['mode'] else nx if one else nx * ny
        if u['timeMode'] == 2: k = first(0, p.r[10]) * n + p.age * u['fps']; k = int(k) % n
        else:
            t = min(1, max(0, (p.pace - u['speedRange']['x']) / max(1e-6, u['speedRange']['y'] - u['speedRange']['x']))) if u['timeMode'] == 1 else t * u['cycles'] % 1 if u['cycles'] != 1 else t
            k = int(math.floor(first(0, p.r[10]) * n + over(t, p.r[11]) * n + 1e-6)) % n if n else 0
        if u['mode']: return None, u['sprites'][k]['sprite'] if n else None
        row = (int(p.r[9] * ny) if u['rowMode'] == 1 else u['rowIndex']) if one else k // nx; k %= nx; return (k / nx, 1 - (row + 1) / ny, (k + 1) / nx, 1 - row / ny), None


def unitless(m, v): d = swung(m, v); n = math.dist(d, (0, 0, 0)); k = math.dist(v, (0, 0, 0)); return tuple(x * k / n for x in d) if n else v


def euler_step(p, w, dt):
    """A place carried round the axes x, y, z at so many radians a second."""
    n = math.sqrt(w[0] ** 2 + w[1] ** 2 + w[2] ** 2) * dt
    if n < 1e-9: return p
    s = math.sin(n / 2) * dt / n; return turned((w[0] * s, w[1] * s, w[2] * s, math.cos(n / 2)), p)


# ------------------------------------------------------------------ the show
class Face:
    """Something to paint: ``p`` corners (x, y) in units, ``uv``, ``tint`` (one colour, or one for each corner), ``paint``, ``order``. Four corners go round a leaning rectangle."""
    __slots__ = ('p', 'uv', 'tint', 'paint', 'order', 'pic', 'eye')
    def __init__(self, p, uv, tint, paint, order, pic=None): self.p, self.uv, self.tint, self.paint, self.order, self.pic, self.eye = p, uv, tint, paint, order, pic, 4


#: the four pictures that parts of a battle effect are drawn on before they are laid over the fight, by the number in a part's name: how far from the viewer each hangs (FxQuadParent of effect_prefabs_assets_all);
#: the figures stand at 0. Parts of eye 4 are drawn into the fight itself.
EYES = {3: 150, 1: 100, 4: 0, 0: -100, 2: -150}
#: such a picture is 640 by 320 dots and covers 512 by 256 units
FINE = 640 / 512
#: the points of a figure that a part can stand at (EffectPositionInfo): right or left, up or down, in halves of its size
POINTS = {1: (1, 1), 2: (1, 0), 3: (1, -1), 4: (0, 1), 5: (0, 0), 6: (0, -1), 7: (-1, 1), 8: (-1, 0), 9: (-1, -1), 10: (0, .5), 11: (0, .25)}


class Stage:
    """Who stands where, in units from the middle of the screen: ``actor`` and ``target`` (x, y), their sizes. The party stands at the right."""
    def __init__(self, actor=(96, -8), target=(-72, -8), size=(32, 40), aim=(48, 48)): self.actor, self.target, self.size, self.aim = actor, target, size, aim

    def spot(self, use, point):
        """Where a part stands: in the middle of the screen (use 1), at the one who acts (2, 3) or at the target (4)."""
        if use == 1: return 0.0, 0.0
        (x, y), (w, h) = (self.actor, self.size) if use in (2, 3) else (self.target, self.aim); a, b = POINTS.get(point, (0, 0)); return x + a * w / 2, y + b * h / 2

class Show:
    """An effect while it plays: ``step()`` goes a sixtieth of a second on, ``faces()`` is what is to be seen, the farthest first. Units are the game's (one dot of its figures); x to the right, y up, the middle of the screen at 0, 0.
    Without a stage everything stands in the middle when the effect belongs to one figure, else the two stand apart."""
    def __init__(self, effect, seed=0, stage=None):
        self.effect, self.clock, self.frame, self.seed = effect, 0.0, 0, seed; self.state = {}; self.running = {}; self.over = {}; self.ribbons = {}; self.eye = {}; self.players = []; self.wait = {}; self.count = 0; self._names = {}; self.since = {}; self.roots = [effect.root]
        self.events = [(x[1]['effectProperty']['delayTime'], n, x[1]) for n in effect.root.walk() for kind, x in n.parts if kind == 'script' and x[0] == 'EffectReactionInspector']; self.due = [e for e in self.events if e[2]['currentType'] in (11, 15, 21, 23)]; self.moving = []
        uses = {self._use(n)[0] for n in effect.root.walk() if self._info(n)} | {2 for e in self.events if e[2]['currentType'] in (11, 24)}; uses |= {self._use(q)[0] for q in effect.made() if self._info(q)}
        self.stage = stage or (Stage() if uses & {2, 3} and uses & {4, 0} or 2 in uses and any(e[2]['currentType'] in (11, 24) for e in self.events) else Stage((0, 0), (0, 0)))
        self._take(effect.root); self.state[effect.root][0] = True; self._place(0.0)

    @staticmethod
    def _info(n): return next((x[1] for kind, x in n.parts if kind == 'script' and x[0] == 'EffectPositionInfo'), None)

    @classmethod
    def _use(cls, n):
        """(whom a part belongs to, the point it stands at, the picture it is drawn on), as the game reads them: from its settings, or from the letters of its name."""
        i = cls._info(n)
        if i is not None: return i['usageType'], i['positionType'], i['selectedCameraType']
        k = n.name; return {'W': 1, 'A': 2, 'S': 3}.get(k[-5:-4], 4), 5, int(k[-1]) if k[-1:].isdigit() else 0

    def _take(self, root, eye=4, at=None):
        """Takes a tree of nodes into the show; parts are put where they belong."""
        for n in root.walk():
            self.count += 1; place = n.at; i = self._info(n)
            if i is not None or n is root and at is not None:
                use, point, look = self._use(n); x, y = self.stage.spot(use, point); place = (x + (at or (0, 0))[0], y + (at or (0, 0))[1], 0.0); self.eye[n] = look if look in EYES else 0
                if i is not None and i['delayViewTime'] > 0: self.wait[n] = self.clock + i['delayViewTime']
            self.state[n] = [n.on, place, n.turn, n.size, False, None, None]              # on, place, turn, size, seen before, world, turn in the world
            for kind, x in n.parts:
                if kind == 'particles': self.running[x] = Running(x, self, self.seed * 1009 + self.count)
                elif kind == 'clips' and x: self.players.append((n, x, {crc(self._under(n, q)): q for q in n.walk()}))

    def _happen(self):
        """What the makers' small programs do to parts of the effect itself: make one, send one along a way, move one, let one go with a figure."""
        for e in list(self.due):
            t, n, v = e
            if self.clock + 1e-9 < t: continue
            self.due.remove(e); p, kind = v['effectProperty'], v['currentType']
            if kind == 21:
                q = p['createPrefabProperty']; made = self.effect.part(n.id, q['createObj'])
                if made is None: continue
                self.roots.append(made); self._take(made, at=three(q['pos'])); s = self.state[made]; s[0] = True; s[2] = joined(euler(*(math.radians(x) for x in three(q['rotate']))), s[2])
                if three(q['scale']) != (1, 1, 1) and any(three(q['scale'])): s[3] = tuple(a * b for a, b in zip(s[3], three(q['scale'])))
            else:
                w = p[{11: 'cruveProperty', 15: 'moveProperty', 23: 'followProperty'}[kind]]; o = w[{11: 'curvePrefab', 15: 'moveObject', 23: 'followPrefab'}[kind]]; node = self.effect.nodes.get(o['m_PathID'])
                if kind == 23 and w['followType'] == 0:
                    node = self.effect.part(n.id, w['followCreatePrefab'])
                    if node is not None: self.roots.append(node); self._take(node, at=(0, 0)); s = self.state[node]; s[0] = True; s[2] = joined(euler(*(math.radians(x) for x in three(w['rotate']))), s[2])
                if node is not None and node in self.state: self.moving.append((t, max(1e-3, p['playTime']), kind, w, node, self.state[node][1]))
        for t, span, kind, w, node, first in self.moving:
            u = min(1.0, (self.clock - t) / span); s = self.state[node]
            if kind == 11:
                a = self.stage.spot(2, w['startPositionType']) if w['curveTarget'] == 0 else (w['startPos']['x'], w['startPos']['y']); b = self.stage.spot(4, w['endPositionType']) if w['curveTargetEnd'] == 0 else (w['endPos']['x'], w['endPos']['y'])
                a = a[0] + w['startPositionOffsetPos']['x'], a[1] + w['startPositionOffsetPos']['y']; b = b[0] + w['endPositionOffsetPos']['x'], b[1] + w['endPositionOffsetPos']['y']
                s[1] = a[0] + (b[0] - a[0]) * curve(w['animationCurveX']['m_Curve'], u), a[1] + (b[1] - a[1]) * curve(w['animationCurveY']['m_Curve'], u), 0.0
            elif kind == 15: s[1] = first[0] + w['maxPosition']['x'] * curve(w['x']['m_Curve'], u), first[1] + w['maxPosition']['y'] * curve(w['y']['m_Curve'], u), first[2]
            elif u < 1:
                who = 3 if v_target(self.events, w) == 3 else 0; home = self.stage.actor if who else self.stage.target; at = self.standing(who)[0]; x, y = self.stage.spot(2 if who else 4, w['positionType']); s[1] = x + at[0] - home[0] + w['pos']['x'], y + at[1] - home[1] + w['pos']['y'], 0.0

    @staticmethod
    def _under(n, q): return q.path[len(n.path) + 1 if n.path else 0:] if q is not n else ''

    def _clips(self):
        for n, clips, found in self.players:
            if not self._seen(n): self.since.pop(n, None); continue
            t0 = self.since.setdefault(n, self.clock); c = clips[0]; t = c.time(self.clock - t0)
            for path, kind, what, how, ks in c.tracks:
                q = found.get(path)
                if q is None: continue
                v = [c.at(k, t) for k in ks]; s = self.state[q]
                if kind == 4: s[1 if what == 1 else 3 if what == 3 else 2] = tuple(v) if what in (1, 3) else tuple(v) if what == 2 else euler(*(math.radians(x) for x in v))
                elif kind == 1: s[0] = v[0] > .5
                elif kind == 212 and how == 23: k = int(v[0] + .5); self.over.setdefault(q, {})['sprite'] = c.sprites[k] if 0 <= k < len(c.sprites) else None
                else: self._turn(q, kind, what, how, v[0])

    def _turn(self, q, kind, what, how, v):
        """A clip moves a number of a part: of a material (how 22), or of the part itself."""
        key = q, kind, what
        if key not in self._names:
            self._names[key] = None
            for k, x in q.parts:
                if how == 22:
                    paints = x.paints if k == 'particles' else x[1] if k in ('solid look', 'ribbon', 'sprite') else ()
                    for p in paints:
                        if p is None: continue
                        for n in p.n:
                            if crc(n) & 0x0fffffff == what & 0x0fffffff: self._names[key] = 'n', n
                        for n in p.c:
                            if crc(n) & 0x0fffffff == what & 0x0fffffff: self._names[key] = 'c', n, what >> 28 & 3
                elif k == 'particles' and kind == 198: x_ = spelled(x.v).get(what); self._names[key] = ('v', x_[2], x) if x_ else None
                elif k == 'particles' and kind == 199: x_ = spelled(x.look).get(what); self._names[key] = ('look', x_[2]) if x_ else None
                elif k == 'sprite' and kind == 212: x_ = spelled(x[0]).get(what); self._names[key] = ('look', x_[2]) if x_ else None
                elif k in ('solid look', 'ribbon') and kind in (23, 96): x_ = spelled(x[0]).get(what); self._names[key] = ('look', x_[2]) if x_ else None
        n = self._names[key]
        if n is None: return
        o = self.over.setdefault(q, {})
        if n[0] == 'c': o.setdefault(('c', n[1]), {})[n[2]] = v
        elif n[0] == 'v': self._dial(self.running[n[2]], n[1], v)
        else: o[n[:2]] = v

    @staticmethod
    def _dial(r, name, v):
        bits = name.split('.'); field = {'InitialModule.startSpeed': r.speed, 'EmissionModule.rateOverTime': r.rate, 'EmissionModule.rateOverDistance': r.by_way}.get('.'.join(bits[:2]))
        if field is not None:
            if bits[2] == 'scalar': field.a = v; field.steady = v if field.mode == 0 else None
            else: field.b = v
        elif name == 'simulationSpeed' or name == 'looping': r.v = {**r.v, name: v if name[0] == 's' else v > .5}
        elif bits[0] == 'ShapeModule' and r.shape is not None:
            r.shape = dict(r.shape); r.shape[bits[1]] = {**r.shape[bits[1]], bits[2]: v}
        elif name.startswith('InitialModule.startColor.maxColor.'): c = list(r.tint.a); c['rgba'.index(bits[3])] = v; r.tint.a = tuple(c)

    def _seen(self, n): s = self.state[n]; return s[4]

    def _place(self, dt):
        def go(n, m, q, on):
            s = self.state[n]; on = on and s[0] and self.clock + 1e-9 >= self.wait.get(n, 0); was = s[4]; s[4] = on; m = times(m, matrix(s[1], s[2], s[3])); q = joined(q, s[2]); s[5], s[6] = m, q
            for kind, x in n.parts:
                if kind == 'particles':
                    r = self.running[x]; r.place(m, q, s[3])
                    if on and not was: r.start()
                    elif was and not on: r.stop()
                elif kind == 'ribbon' and on: t = self.ribbons.setdefault(n, []); t.append((self.clock, (m[3], m[7], m[11])))
            for k in n.kids: go(k, m, q, on)
        for root in self.roots: go(root, F.WHERE, (0, 0, 0, 1), True)

    def step(self, dt=STEP):
        self._happen(); self._clips(); self._place(dt)
        for root in self.roots:
            for n in root.walk():
                for kind, x in n.parts:
                    if kind == 'particles' and self.state[n][4]: self.running[x].move(dt)
        self.clock += dt; self.frame += 1

    def looks(self, who):
        """(whether the tint is added, numbers, colours) for ``figure`` as the reactions have it at this moment; ``who``: 0 the target, 1 the ground, 3 the one who acts. None while nothing is done to it."""
        n, c, add, any_ = dict(PLAIN), {}, False, False
        for t, _n, v in self.events:
            p, kind = v['effectProperty'], v['currentType']; span = max(1e-3, p['playTime'])
            if kind not in (2, 3, 4, 5, 7) or not t <= self.clock < t + span or (0 if p['targetType'] == 4 else p['targetType']) != who: continue
            s = p['shaderProperty']; any_ = True; u = (self.clock - t) / span
            if kind == 2: c['_Color1'], c['_Color2'] = F.rgba(s['DamageColor1']), F.rgba(s['DamageColor2']); n['_ColorWeight'], n['_ColorSpeed'] = s['DamageWeight'], s['DamageSpeed']
            elif kind in (3, 4): q = F.ramp(s['TintColor'])[int(256 * u)]; add = kind == 4; c['_TintColor'] = (*(x * q[3] for x in q[:3]), 0.0) if add else q; n['_TintColorWeight'] = s['TintWeight']
            elif kind == 5: n['_NegaposiWeight'] = p['backGroundProperty']['NegaPosiWeight']
        return (add, n, c) if any_ else None

    def standing(self, who):
        """((x, y), pose) of the target (0) or the one who acts (3) as the reactions have them now: walks and leaps (24 the one who acts, 28 the target) along their two curves, poses by their number (MotionType; one of no length stays until the next), None for the usual one. After a walk the figure
        stays where it came to (MEDIUM: places and curves are the game's, how it leaves them was not read)."""
        S = self.stage; home = S.actor if who == 3 else S.target; at, pose = home, None
        for t, _n, v in sorted(self.events, key=lambda e: e[0]):
            if t > self.clock: break
            p, kind = v['effectProperty'], v['currentType']; u = min(1.0, (self.clock - t) / max(1e-3, p['playTime']))
            if kind == 16 and (3 if p['targetType'] == 3 else 0) == who: pose = p['motion'] if u < 1 or not p['playTime'] else p['changeMotion'] or None
            elif kind == (24 if who == 3 else 28):
                w = p['moveCharaV2Property' if kind == 24 else 'targetMoveProperty']; ends = []
                for side in 'start', 'end':
                    how, d, o = w[side + 'TargetType'], w[side + 'DirectPosition'], w[side + 'InjectionPosition']; x, y = (d['x'], d['y']) if how == 2 else S.target if how == 1 else S.actor if how == 0 else home; ends.append((x + o['x'], y + o['y']))
                (a, b), (c, d) = ends; at = a + (c - a) * curve(w['x']['m_Curve'], u), b + (d - b) * curve(w['y']['m_Curve'], u) + 4 * u * (1 - u) * w.get('parabolaValue', 0)
        return at, pose

    def shake(self):
        """How far the screen is shaken aside now; the strength is ours (LOW)."""
        on = any(v['currentType'] == 0 and t <= self.clock < t + v['effectProperty']['playTime'] for t, _n, v in self.events); return (2 * math.sin(self.clock * 95), 2 * math.cos(self.clock * 71)) if on else (0.0, 0.0)

    def over_yet(self):
        """Whether nothing is left to be seen or to come."""
        for e, r in self.running.items():
            if r.alive or r.ghosts: return False
            if r.going and not e.called and (r.v['looping'] or r.clock < r.v['lengthInSec']) : return False
        return not self.due and all(self.clock >= t for t in self.wait.values()) and all(self.clock >= c[0].stop - c[0].start for _n, c, _f in self.players) and all(self.clock >= t + x['effectProperty']['playTime'] for t, _n, x in self.events)

    def _paint(self, n, p):
        """A material with what the clips have changed in it."""
        o = self.over.get(n)
        if not o or p is None or not any(k[0] in 'nc' for k in o if isinstance(k, tuple)): return p
        num = {**p.n, **{k[1]: v for k, v in o.items() if isinstance(k, tuple) and k[0] == 'n'}}; col = dict(p.c)
        for k, v in o.items():
            if isinstance(k, tuple) and k[0] == 'c': c = list(col.get(k[1], (1, 1, 1, 1))); [c.__setitem__(i, x) for i, x in v.items()]; col[k[1]] = tuple(c)
        return F.Paint(p.name, p.keys, num, col, p.tex, p.shader, p.queue)

    def look(self, n, v, name):
        """A number of a part's looks, as a clip has left it."""
        o = self.over.get(n, {}).get(('look', name))
        if o is not None: return o
        for k in name.split('.'): v = v[k]
        return v

    def faces(self):
        out = []
        def go(n, eye):
            if not self.state[n][4]: return
            eye = self.eye.get(n, eye); first = len(out)
            for kind, x in n.parts:
                if kind == 'particles' and x.look is not None and self.look(n, x.look, 'm_Enabled'): self._grains(n, x, out)
                elif kind == 'solid look' and self.look(n, x[0], 'm_Enabled'): o = next((y for k, y in n.parts if k == 'solid'), None); o and x[1] and self._solid(o, self.state[n][5], self._paint(n, x[1][0]), (1, 1, 1, 1), self._order(x[0], x[1][0]), out)
                elif kind == 'sprite' and self.look(n, x[0], 'm_Enabled'): self._sprite(n, x, out)
                elif kind == 'ribbon' and self.look(n, x[0], 'm_Enabled'): self._ribbon(n, x, out)
            for f in out[first:]: f.eye = eye
            for k in n.kids: go(k, eye)
        for root in self.roots: go(root, 4)
        out.sort(key=lambda f: (-EYES[f.eye], f.order)); return out

    @staticmethod
    def _order(v, paint, depth=0.0): return v.get('m_SortingLayer', 0), v['m_SortingOrder'], (paint.queue if paint is not None and paint.queue >= 0 else 3000), -depth

    def _solid(self, o, m, paint, tint, order, out, uv=None):
        p = [put(m, x) for x in o.points]; l, b, r, t = uv or (0, 0, 1, 1)
        for a, c, d in sorted(o.faces, key=lambda f: -(p[f[0]][2] + p[f[1]][2] + p[f[2]][2])):
            side = (p[c][0] - p[a][0]) * (p[d][1] - p[a][1]) - (p[c][1] - p[a][1]) * (p[d][0] - p[a][0]); cull = paint.n.get('_Cull', 0) if paint else 0
            if cull == 2 and side > 0 or cull == 1 and side < 0: continue
            out.append(Face([p[k][:2] for k in (a, c, d)], [(l + (r - l) * o.uv[k][0], b + (t - b) * o.uv[k][1]) for k in (a, c, d)], tint, paint, order))

    def _sprite(self, n, x, out):
        v, paints, first = x; o = self.over.get(n, {}); at = first
        if 'sprite' in o: at = o['sprite']
        if at is None: return
        s = self.effect.sprite(at)
        if s is None: return
        pic, box, pts, uv, faces = s; m = self.state[n][5]; fx, fy = (-1 if self.look(n, v, k) else 1 for k in ('m_FlipX', 'm_FlipY')); c = [self.look(n, v, 'm_Color.' + k) for k in 'rgba']; paint = self._paint(n, paints[0] if paints else None); order = self._order(v, paint, m[11])
        if v.get('m_DrawMode'): k = [self.look(n, v, 'm_Size.x'), self.look(n, v, 'm_Size.y')]; w, h = box; fx *= k[0] / w if w else 1; fy *= k[1] / h if h else 1
        for a, b, d in faces: out.append(Face([put(m, (pts[k][0] * fx, pts[k][1] * fy, 0))[:2] for k in (a, b, d)], [uv[k] for k in (a, b, d)], tuple(c), paint, order, pic))

    def _ribbon(self, n, x, out):
        v, paints = x; q = v['m_Parameters']; span = v['m_Time']; t = self.ribbons.get(n, []); t[:] = [y for y in t if self.clock - y[0] <= span]
        if len(t) < 2 or not paints or paints[0] is None: return
        wide, run = q['widthCurve']['m_Curve'], F.ramp(q['colorGradient']); pts = [y[1] for y in reversed(t)]; self._strip(pts, [q['widthMultiplier'] * curve(wide, k / (len(pts) - 1)) for k in range(len(pts))], [run[int(256 * k / (len(pts) - 1))] for k in range(len(pts))], self._paint(n, paints[0]), self._order(v, paints[0], pts[0][2]), out)

    @staticmethod
    def _strip(pts, wide, tint, paint, order, out):
        side = []
        for k in range(len(pts)):
            a, b = pts[max(0, k - 1)], pts[min(len(pts) - 1, k + 1)]; dx, dy = b[0] - a[0], b[1] - a[1]; s = math.hypot(dx, dy); side.append((-dy / s, dx / s) if s > 1e-9 else side[-1] if side else (0, 1))
        for k in range(len(pts) - 1):
            a, b = pts[k], pts[k + 1]; u, w = k / (len(pts) - 1), (k + 1) / (len(pts) - 1); p = [(a[0] + side[k][0] * wide[k] / 2, a[1] + side[k][1] * wide[k] / 2), (a[0] - side[k][0] * wide[k] / 2, a[1] - side[k][1] * wide[k] / 2), (b[0] + side[k + 1][0] * wide[k + 1] / 2, b[1] + side[k + 1][1] * wide[k + 1] / 2),
                                                                     (b[0] - side[k + 1][0] * wide[k + 1] / 2, b[1] - side[k + 1][1] * wide[k + 1] / 2)]
            uv = [(u, 1), (u, 0), (w, 1), (w, 0)]; c = [tint[k], tint[k], tint[k + 1], tint[k + 1]]
            for f in (0, 1, 3), (0, 3, 2): out.append(Face([p[i] for i in f], [uv[i] for i in f], [c[i] for i in f], paint, order))

    def _grains(self, n, e, out):
        r = self.running[e]; v = e.look; mode = v['m_RenderMode']; paint = self._paint(n, e.paints[0]) if e.paints else None; piv = three(v['m_Pivot']); flip = [self.look(n, v, 'm_Flip.' + k) for k in 'xyz']; align = v['m_RenderAlignment']
        order = self._order(v, paint); fudge = v['m_SortingFudge']
        if r.tail is not None and len(e.paints) > 1 and e.paints[1] is not None: self._tails(n, e, r, out)
        if mode == 5 or paint is None: return
        some = r.alive if v['m_SortMode'] != 3 else r.alive
        if v['m_SortMode'] == 2: some = sorted(some, key=lambda p: -p.number)
        elif v['m_SortMode'] == 3: some = sorted(some, key=lambda p: p.number)
        for p in some:
            m = r.m if not r.world else p.axes; c = put(r.m, p.at) if not r.world else p.at; s = r.extent(p); big = r.big if not r.world else (long(m, 0), long(m, 1), long(m, 2)); sx, sy, sz = s[0] * big[0], s[1] * big[1], s[2] * big[2]
            box, sprite = r.frame(p); pic = None
            if sprite is not None:
                got = self.effect.sprite(self.effect.follow(n.id, sprite)) if sprite['m_PathID'] else None
                if got is None: continue
                pic, _wh, _p, uv, _f = got; box = min(u for u, _ in uv), min(w for _, w in uv), max(u for u, _ in uv), max(w for _, w in uv)
            elif box is None: continue
            l, b, rr, t = box; l, rr = (rr, l) if p.r[8] < flip[0] else (l, rr); b, t = (t, b) if p.r[7] < flip[1] else (b, t); tint = tuple(min(1.0, max(0.0, x)) for x in r.colour(p)); where = (*order[:3], -c[2] - fudge)
            if mode == 4:
                o = e.solids[0] if e.solids else None
                if o is None: continue
                q = euler(*p.turn); base = r.q if align in (2, 3) else (0, 0, 0, 1)
                if align == 2: k = times(m, matrix((0, 0, 0), q, s)); k = (k[0], k[1], k[2], c[0], k[4], k[5], k[6], c[1], k[8], k[9], k[10], c[2])
                else:
                    if align == 4: d = unit(p.way if r.world else swung(r.m, p.way)); base = facing(d)
                    k = matrix(c, joined(base, q), (sx, sy, sz))
                if any(piv): k = times(k, (1, 0, 0, piv[0], 0, 1, 0, piv[1], 0, 0, 1, piv[2]))
                self._solid(o, k, paint, tint, where, out, (l, b, rr, t)); continue
            if mode == 1:
                w = p.way if r.world else swung(r.m, p.way); speed = math.hypot(w[0], w[1]) * 1.0; d = (w[0] / speed, w[1] / speed) if speed > 1e-6 else (0.0, 1.0); far = sy * v['m_LengthScale'] + math.dist(w, (0, 0, 0)) * v['m_VelocityScale']; side = (-d[1] * sx / 2, d[0] * sx / 2)
                a, z = (.5 + piv[1]) * far, (-.5 + piv[1]) * far; head, tail = (c[0] + d[0] * a, c[1] + d[1] * a), (c[0] + d[0] * z, c[1] + d[1] * z)
                pts = [(tail[0] - side[0], tail[1] - side[1]), (head[0] - side[0], head[1] - side[1]), (head[0] + side[0], head[1] + side[1]), (tail[0] + side[0], tail[1] + side[1])]; out.append(Face(pts, [(rr, b), (l, b), (l, t), (rr, t)], tint, paint, where, pic)); continue
            x, y = .5 + piv[0], .5 + piv[1]; corners = [((piv[0] + a) * sx, (piv[1] + b_) * sy) for a, b_ in ((-.5, -.5), (.5, -.5), (.5, .5), (-.5, .5))]
            if align in (0, 3) and mode == 0:
                if p.turn[0] or p.turn[1]: q = euler(p.turn[0], p.turn[1], -p.turn[2]); pts = [turned(q, (a, b_, 0)) for a, b_ in corners]
                else: co, si = math.cos(p.turn[2]), -math.sin(p.turn[2]); pts = [(a * co - b_ * si, a * si + b_ * co) for a, b_ in corners]
            else:
                q = euler(*p.turn); base = r.q if align == 2 else facing(unit(p.way if r.world else swung(r.m, p.way))) if align == 4 else (0, 0, 0, 1)
                if mode == 2: base = euler(math.pi / 2, 0, 0)
                q = joined(base, q); pts = [turned(q, (a, b_, 0)) for a, b_ in corners]
            out.append(Face([(c[0] + a[0], c[1] + a[1]) for a in pts], [(l, b), (rr, b), (rr, t), (l, t)], tint, paint, where, pic))

    def _tails(self, n, e, r, out):
        t, _life, width, along, over = r.tail; paint = self._paint(n, e.paints[1]); order = (*self._order(e.look, paint)[:3], -e.look['m_SortingFudge'])
        if t['mode'] == 1:
            rows = [p for p in r.alive]; k = max(1, t['ribbonCount'])
            for lane in range(k): self._lane([(put(r.m, p.at) if not r.world else p.at, p) for p in reversed(rows) if p.number % k == lane], r, t, width, along, over, paint, order, out)
            return
        for p in r.alive + r.ghosts:
            if len(p.trail) > 1: self._lane([(x, p) for _a, x in reversed(p.trail)], r, t, width, along, over, paint, order, out)

    @staticmethod
    def _lane(pts, r, t, width, along, over, paint, order, out):
        if len(pts) < 2: return
        n = len(pts) - 1; wide, tint = [], []
        for k, (_x, p) in enumerate(pts):
            life = min(1, p.age / p.life); w = width(k / n, p.r[3]); w *= r.extent(p)[0] * r.big[0] if t['sizeAffectsWidth'] else 1; wide.append(w); c = tuple(a * b for a, b in zip(along(k / n, p.r[3]), over(life, p.r[3]))); c = tuple(a * b for a, b in zip(c, r.colour(p))) if t['inheritParticleColor'] else c; tint.append(tuple(min(1, max(0, x)) for x in c))
        Show._strip([x for x, _p in pts], wide, tint, paint, order, out)


def v_target(events, w): return next((v['effectProperty']['targetType'] for _t, _n, v in events if v['effectProperty']['followProperty'] is w), 0)


def facing(d):
    """The turn that lays the third axis along a way, as upright as may be."""
    if not any(d): return 0.0, 0.0, 0.0, 1.0
    return euler(math.asin(max(-1, min(1, -d[1]))), math.atan2(d[0], d[2]), 0)


# ------------------------------------------------------------------ the picture program
def fract(x): return x - math.floor(x)
def smooth(x): x = min(1.0, max(0.0, x)); return x * x * (3 - 2 * x)


def dot(k, n, c, tex, uv, tint, clock):
    """What the game's picture program (Last/LastEffectMaster) makes of one dot: (r, g, b, alpha), or None where it draws nothing. ``k`` the words that are switched on, ``n`` numbers, ``c`` colours, ``tex(name, u, v)`` a dot of a picture."""
    u, v = uv; r, g, b, a = tint; now = clock if n.get('_BuiltInTime', 1) else n.get('_ElapsedSec', 0)
    if n.get('_FlipX'): u += (1 - 2 * u) * n['_FlipX']                                 # FF6 alone
    if 'PIXELATE_ON' in k: s = int(n['_PixelScale']); u, v = math.floor(s * u) / s, math.floor(s * v) / s
    if 'NOISE_ON' in k:
        x = tex('_NoiseTex', (u + n['_NOffsetX']) * n['_NTileX'] + fract(now * n['_NoiseScrollX']), (v + n['_NOffsetX']) * n['_NTileY'] + fract(now * n['_NoiseScrollY'])); s = n['_NoiseScale'] * ((1 - a) if 'SCALE_WITH_ALPHA_ON' in k else 1); u += (x[0] - .5) * s; v += (x[1] - .5) * s
    mu, mv = u, v
    if 'POLAR_ON' in k: x, y = 2 * (u - .5), 2 * (v - .5); u, v = math.atan2(y, x) * .159154937 + .5, math.sqrt(x * x + y * y)
    bu, bv = u + n['_BaseOffsetX'], v + n['_BaseOffsetY']
    if 'SCROLL_ON' in k: bu += fract(now * n['_BaseScrollX']); bv += fract(now * n['_BaseScrollY'])
    p = tex('_MainTex', bu * n['_TileX'], bv * n['_TileY']); al = (p[0] + p[1] + p[2]) / 3 if 'BASE_TO_ALPHA_ON' in k else 1.0 if 'GRADIENT_TEX_ON' in k else p[3]
    if 'MASK_ON' in k:
        mu += n['_MOffsetX']; mv += n['_MOffsetY']
        if 'MASK_SCROLL_ON' in k: mu += fract(now * n['_MaskScrollX']); mv += fract(now * n['_MaskScrollY'])
        al *= tex('_MaskTex', mu * n['_MTileX'], mv * n['_MTileY'])[0]
    al *= 1 + n['_AEmission']
    if 'DISSOLVE_ON' in k: al = smooth((al - (1 - a)) / (a * n['_Edge']) if a * n['_Edge'] else 0.0) * n['_DissolveOffset']
    elif 'SUBTRACT_ON' in k: al = min(1.0, max(0.0, al - (1 - a)))
    else: al *= a
    full = al                                                                      # the edge is found before the steps
    if 'ALPHA_REDUCTION_ON' in k: s = int(n['_AlphaReductionLevel']); al = math.floor(al * s) / s
    if 'CUTOFF_ON' in k and al < n['_CutOffThreshold']: return None
    x, y, z = p[:3]
    if 'GRDIENT_ON' in k: d, l = c['_GradientBlackColor'], c['_GradientWhiteColor']; x, y, z = (d[i] + (l[i] - d[i]) * p[0] for i in range(3))
    if 'GRADIENT_TEX_ON' in k: q, base, s = tex('_GradientTex', p[0] + n['_GradientTexSpeed'] * now / 20, .5), c['_GradientTexBase'], n['_GradientTexBlend']; x, y, z = (base[i] + s * (q[i] - base[i]) for i in range(3))
    if 'RAMP_ON' in k: x, y, z = tex('_RampTex', p[0] + n.get('_Rspeed', 0) * now / 20, .5)[:3]
    if 'ALPHA_EDGE_ON' in k: s = n['_AlphaEdgeMax'] - n['_AlphaEdgeMin']; s = smooth((full - n['_AlphaEdgeMin']) / s) if s else 0.0; e = c['_AlphaEdgeColor']; x, y, z = e[0] + (x - e[0]) * s, e[1] + (y - e[1]) * s, e[2] + (z - e[2]) * s
    e = 1 + n['_Emission']; x, y, z = x * e * r, y * e * g, z * e * b
    if 'COLOR_REDUCTION_ON' in k: s = int(n['_ColorReductionLevel']); x, y, z = (math.floor(i * s) / s for i in (x, y, z))
    if 'PREMULTIPLYALPHA_ON' in k: x *= al; y *= al; z *= al
    return x, y, z, al


PLAIN = {'_MosaicWidth': 1.0, '_MosaicHeight': 1.0, '_MosaicBlock': 1e6, '_ColorStepVertical': 2.0, '_ColorWeight': 0.0, '_ColorSpeed': 0.0, '_FadeColorWeight': 0.0, '_FadeColorSpeed': 0.0, '_NegaposiWeight': 0.0, '_TintColorWeight': 0.0, '_HollowOut': 0.0}


def figure(add, n, c, tex, uv, clock):
    """What the picture program of the figures (Last/LastSpriteMaster) makes of one dot while a reaction runs: flicker through two colours by brightness and time, coarse dots, colours turned over, a tint that is
    multiplied in or, with ``add``, added. The words that only a few reactions switch on (dissolve, second picture, one colour for another) are left out."""
    w, h, b = n['_MosaicWidth'], n['_MosaicHeight'], n['_MosaicBlock']; sx, sy = min(1.0, h / w) / b, min(1.0, w / h) / b; u, v = math.trunc(uv[0] / sx) * sx, math.trunc(uv[1] / sy) * sy; p = tex('_MainTex', u, v); x = p[:3]
    for one, two, weight, speed in (('_Color1', '_Color2', n['_ColorWeight'] if v <= n['_ColorStepVertical'] else 0.0, n['_ColorSpeed']), ('_FadeColor1', '_FadeColor2', n['_FadeColorWeight'], n['_FadeColorSpeed'])):
        if weight: k = fract(clock * speed + .22 * x[0] + .707 * x[1] + .071 * x[2]); x = tuple(i + weight * (a + (z - a) * k - i) for i, a, z in zip(x, c[one], c[two]))
    x = [abs(n['_NegaposiWeight'] - min(1.0, max(0.0, i))) for i in x]; k = n['_TintColorWeight']; t = c.get('_TintColor', (1, 1, 1, 1)); r = [a + k * z for a, z in zip((*x, p[3]), t)] if add else [a * (1 - k + k * z) for a, z in zip((*x, p[3]), t)]
    return None if .1 - .33 * (r[0] + r[1] + r[2]) * n['_HollowOut'] < 0 else tuple(r)


def taker(pictures):
    """``tex(name, u, v)`` over pictures {name: Picture}; a picture that is not there is white, as in the engine."""
    def edge(k, n, how):
        if how == 1: return min(n - 1, max(0, k))
        if how == 2: k %= 2 * n; return k if k < n else 2 * n - 1 - k
        return k % n
    def tex(name, u, v):
        p = pictures.get(name)
        if p is None: return 1.0, 1.0, 1.0, 1.0
        w, h = p.width, p.height; x, y = u * w, v * h
        if not p.smooth: k = 4 * (edge(math.floor(y), h, p.wrap[1]) * w + edge(math.floor(x), w, p.wrap[0])); d = p.data; return d[k] / 255, d[k + 1] / 255, d[k + 2] / 255, d[k + 3] / 255
        x -= .5; y -= .5; i, j = math.floor(x), math.floor(y); fx, fy = x - i, y - j; out = [0.0] * 4
        for jj, wy in ((j, 1 - fy), (j + 1, fy)):
            for ii, wx in ((i, 1 - fx), (i + 1, fx)):
                k = 4 * (edge(jj, h, p.wrap[1]) * w + edge(ii, w, p.wrap[0])); q = wx * wy / 255
                for z in range(4): out[z] += q * p.data[k + z]
        return tuple(out)
    return tex


FACTOR = {0: lambda s, d, i: 0.0, 1: lambda s, d, i: 1.0, 2: lambda s, d, i: d[i], 3: lambda s, d, i: s[i], 4: lambda s, d, i: 1 - d[i], 5: lambda s, d, i: s[3], 6: lambda s, d, i: 1 - s[i], 7: lambda s, d, i: d[3], 8: lambda s, d, i: 1 - d[3],
          9: lambda s, d, i: min(s[3], 1 - d[3]) if i < 3 else 1.0, 10: lambda s, d, i: 1 - s[3]}


class Canvas:
    """A plain picture to paint on: ``size`` in dots, ``scale`` dots a unit, ``middle`` the dot where 0, 0 lies."""
    def __init__(self, size=(160, 120), scale=FINE, back=(0, 0, 0, 1), middle=None):
        self.w, self.h = size; self.scale = scale; self.mid = middle or (self.w / 2, self.h / 2); self.d = [list(back) for _ in range(self.w * self.h)]

    def run(self, faces, pictures, clock):
        """Paints faces that share a material, one after the other."""
        for f in faces: self.paint(f, pictures, clock)

    def paint(self, face, pictures, clock):
        q, s = face.paint, self.scale; pts = [(self.mid[0] + x * s, self.mid[1] - y * s) for x, y in face.p]; tex = taker(pictures); one = None if isinstance(face.tint, list) else face.tint; fs, fd = (FACTOR.get(x, FACTOR[1]) for x in q.mix); alpha = int(q.n.get('_AlphaMask', 15)) & 1
        (ax, ay), (bx, by), (cx, cy) = pts[0], pts[1], pts[3 if len(pts) == 4 else 2]; det = (bx - ax) * (cy - ay) - (cx - ax) * (by - ay)
        if abs(det) < 1e-9 or not all(math.isfinite(v) for p in pts for v in p): return
        (u0, v0), (u1, v1), (u2, v2) = face.uv[0], face.uv[1], face.uv[3 if len(pts) == 4 else 2]; four = len(pts) == 4
        for y in range(max(0, math.floor(min(p[1] for p in pts))), min(self.h, math.ceil(max(p[1] for p in pts)))):
            for x in range(max(0, math.floor(min(p[0] for p in pts))), min(self.w, math.ceil(max(p[0] for p in pts)))):
                dx, dy = x + .5 - ax, y + .5 - ay; i = (dx * (cy - ay) - (cx - ax) * dy) / det; j = ((bx - ax) * dy - dx * (by - ay)) / det
                if i < 0 or j < 0 or (i >= 1 or j >= 1 if four else i + j >= 1): continue
                tint = one or tuple(a + (b - a) * i + (c - a) * j for a, b, c in zip(*face.tint)); c = dot(q.keys, q.n, q.c, tex, (u0 + (u1 - u0) * i + (u2 - u0) * j, v0 + (v1 - v0) * i + (v2 - v0) * j), tint, clock)
                if c is None: continue
                o = self.d[y * self.w + x]; c = tuple(min(1.0, max(0.0, t)) for t in c); n = [min(1.0, max(0.0, c[k] * fs(c, o, k) + o[k] * fd(c, o, k))) for k in range(4)]; o[:] = n if alpha else n[:3] + [o[3]]

    def clear(self): return Canvas((self.w, self.h), self.scale, (0, 0, 0, 0), self.mid)

    def lay(self, other):
        """Lays another picture over this one, its colours already times its alpha."""
        for o, c in zip(self.d, other.d):
            if any(c): k = 1 - c[3]; o[:] = [min(1.0, c[0] + o[0] * k), min(1.0, c[1] + o[1] * k), min(1.0, c[2] + o[2] * k), min(1.0, c[3] + o[3] * k)]

    def rows(self): return [bytes(round(255 * v) for p in self.d[y * self.w:(y + 1) * self.w] for v in p) for y in range(self.h)]


def draw(show, canvas, figures=None):
    """What is to be seen now, painted: each eye's parts on a clear picture of their own, which is then laid over the fight; ``figures(canvas)`` paints who stands there when their turn comes."""
    E = show.effect.E; parts = {}
    for f in show.faces():
        if f.paint is not None: parts.setdefault(f.eye, []).append(f)
    for eye in EYES:
        if eye == 4 and figures: figures(canvas)
        if eye not in parts: continue
        to = canvas if eye == 4 else canvas.clear()
        for (paint, pic), run in itertools.groupby(parts[eye], key=lambda f: (f.paint, f.pic)):
            pics = {n: E.picture(at) for n, (at, _s, _o) in paint.tex.items() if at is not None}
            if pic is not None: pics['_MainTex'] = pic
            to.run(list(run), pics, show.clock)
        if to is not canvas: canvas.lay(to)
    return canvas
