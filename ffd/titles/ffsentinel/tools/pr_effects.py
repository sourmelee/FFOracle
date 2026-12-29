#!/usr/bin/env python3
"""Effects of the six Pixel Remasters (battle, field, events): what each is made of, and its frames. Page: docs/games/pr-effects.md.

  python3 -B tools/pr_effects.py GAME_FOLDER                                  every effect: its parts, how long it lasts, which rows of the tables name it
  python3 -B tools/pr_effects.py GAME_FOLDER ef_ff0_fire                      one effect in words
  python3 -B tools/pr_effects.py GAME_FOLDER ef_ff0_fire --out DIR [--every 6] [--size 160 120] [--scale 1] [--back 000000]     its frames as PNG
  python3 -B tools/pr_shader.py ANDROID_FOLDER --check                       the picture program written out here beside the text of the Android version
  python3 -B tools/pr_effects.py GAME_FOLDER --census                         what the effects of the game use, counted

An effect is a tree of nodes: emitters of particles, solids, ribbons, sprites, and small programs of the makers (the reactions: shake, colour, move, change of sprite). The settings are read, the picture
program is written out from its text; how the engine moves a particle is made after its maker's description, and chance is ours. Standard library only, read-only; keep the output local."""
import argparse, collections, functools, glob, json, math, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_bundle, pr_game, pr_media  # noqa: E402

EFFECTS = 'Assets/GameAssets/Common/Res/Effects/'
WHOLE = 'effectprefab'
SHAPES = {0: 'ball', 1: 'skin of a ball', 2: 'half ball', 3: 'skin of a half ball', 4: 'cone', 5: 'box', 6: 'solid', 7: 'skin of a cone', 8: 'inside of a cone', 9: 'long skin of a cone', 10: 'circle', 11: 'ring', 12: 'line',
          13: 'solid shown', 14: 'solid with bones', 15: 'skin of a box', 16: 'edges of a box', 17: 'tyre', 18: 'rectangle', 19: 'sprite', 20: 'sprite shown'}
LOOKS = {0: 'facing the viewer', 1: 'drawn long along their way', 2: 'lying flat', 3: 'standing', 4: 'solids', 5: 'not drawn themselves'}
BIRTHS = {0: 'at birth', 1: 'when they hit', 2: 'at the end', 3: 'on a trigger', 4: 'when called'}
FACTORS = {0: 'nothing', 1: 'whole', 2: 'the ground', 3: 'itself', 4: '1 - the ground', 5: 'its alpha', 6: '1 - itself', 7: "the ground's alpha", 8: "1 - the ground's alpha", 9: 'its alpha, up to full', 10: '1 - its alpha'}
MIXES = {(5, 1): 'added', (1, 1): 'added whole', (5, 10): 'laid over', (1, 10): 'laid over (colour already times alpha)', (3, 1): 'added, squared', (0, 10): 'darkens', (0, 6): 'darkens', (1, 0): 'covers', (5, 0): 'covers'}
MODULES = {'SizeModule': 'size over life', 'ColorModule': 'colour over life', 'RotationModule': 'turning', 'VelocityModule': 'a wind of its own', 'ForceModule': 'a pull', 'ClampVelocityModule': 'a brake', 'NoiseModule': 'unrest',
           'UVModule': 'pictures one after the other', 'TrailModule': 'trails', 'SubModule': 'emitters of its own', 'InheritVelocityModule': 'the way of its emitter', 'RotationBySpeedModule': 'turning by speed',
           'SizeBySpeedModule': 'size by speed', 'ColorBySpeedModule': 'colour by speed', 'CollisionModule': 'hits', 'ExternalForcesModule': 'winds from outside'}


# ------------------------------------------------------------------ places
def turned(q, v):
    """A vector turned by a quaternion (x, y, z, w)."""
    x, y, z, w = q; a, b, c = v; tx, ty, tz = 2 * (y * c - z * b), 2 * (z * a - x * c), 2 * (x * b - y * a)
    return a + w * tx + y * tz - z * ty, b + w * ty + z * tx - x * tz, c + w * tz + x * ty - y * tx


def euler(x, y, z):
    """The quaternion of angles in radians, as the engine lays them: about z, then x, then y."""
    a, b, c, d, e, f = math.sin(x / 2), math.cos(x / 2), math.sin(y / 2), math.cos(y / 2), math.sin(z / 2), math.cos(z / 2)
    return d * a * f + c * b * e, c * b * f - d * a * e, d * b * e - c * a * f, d * b * f + c * a * e


def matrix(at, q, scale):
    """Place, turn and size as twelve numbers, a row for each of x, y, z."""
    a, b, c = (turned(q, tuple(s if i == k else 0 for i in range(3))) for k, s in enumerate(scale))
    return a[0], b[0], c[0], at[0], a[1], b[1], c[1], at[1], a[2], b[2], c[2], at[2]


def times(m, n):
    """First n, then m."""
    out = []
    for r in 0, 4, 8:
        a, b, c, d = m[r:r + 4]
        out += [a * n[0] + b * n[4] + c * n[8], a * n[1] + b * n[5] + c * n[9], a * n[2] + b * n[6] + c * n[10], a * n[3] + b * n[7] + c * n[11] + d]
    return tuple(out)


def put(m, v): a, b, c = v; return m[0] * a + m[1] * b + m[2] * c + m[3], m[4] * a + m[5] * b + m[6] * c + m[7], m[8] * a + m[9] * b + m[10] * c + m[11]
def swung(m, v): a, b, c = v; return m[0] * a + m[1] * b + m[2] * c, m[4] * a + m[5] * b + m[6] * c, m[8] * a + m[9] * b + m[10] * c


WHERE = (1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1, 0)
three = lambda v: (v['x'], v['y'], v['z'])


# ------------------------------------------------------------------ curves
def curve(keys, t):
    """The engine's curve: between two keys a cubic from their slopes; an endless slope is a step; before the first and after the last their values."""
    if not keys: return 0.0
    if t <= keys[0]['time']: return keys[0]['value']
    if t >= keys[-1]['time']: return keys[-1]['value']
    lo, hi = 0, len(keys) - 1
    while hi - lo > 1:
        m = (lo + hi) // 2
        if keys[m]['time'] <= t: lo = m
        else: hi = m
    a, b = keys[lo], keys[hi]; d = b['time'] - a['time']; s, e = a['outSlope'], b['inSlope']
    if d <= 0 or math.isinf(s) or math.isinf(e): return a['value']
    u = (t - a['time']) / d
    if (a.get('weightedMode', 0) & 2) or (b.get('weightedMode', 0) & 1):               # handles of a length of their own: a Bezier curve
        wa = a['outWeight'] if a['weightedMode'] & 2 else 1 / 3; wb = b['inWeight'] if b['weightedMode'] & 1 else 1 / 3; l, h = 0.0, 1.0
        for _ in range(24):
            m = (l + h) / 2; n = 1 - m
            if 3 * n * n * m * wa + 3 * n * m * m * (1 - wb) + m ** 3 < u: l = m
            else: h = m
        m = (l + h) / 2; n = 1 - m; return n ** 3 * a['value'] + 3 * n * n * m * (a['value'] + wa * d * s) + 3 * n * m * m * (b['value'] - wb * d * e) + m ** 3 * b['value']
    u2, u3 = u * u, u * u * u; return (2 * u3 - 3 * u2 + 1) * a['value'] + (u3 - 2 * u2 + u) * d * s + (3 * u2 - 2 * u3) * b['value'] + (u3 - u2) * d * e


class Dial:
    """A number that may be fixed, lie between two, or follow one or two curves (MinMaxCurve): ``dial(t, chance)``."""
    __slots__ = ('mode', 'a', 'b', 'one', 'two', 'steady', '_one')
    def __init__(self, c):
        self.mode, self.a, self.b, self.one, self.two = c['minMaxState'], c['scalar'], c['minScalar'], c['maxCurve']['m_Curve'], c['minCurve']['m_Curve']; self.steady = self.a if self.mode == 0 else None
        self._one = [curve(self.one, k / 256) for k in range(257)] if self.mode in (1, 2) else None

    def _read(self, t): x = (t if t < 1 else 1) * 256; i = int(x); return self._one[256] if i >= 256 else self._one[i] + (self._one[i + 1] - self._one[i]) * (x - i)

    def __call__(self, t=0.0, chance=0.0):
        if self.mode == 0: return self.a
        if self.mode == 3: return self.b + (self.a - self.b) * chance
        if self.mode == 1: return self.a * self._read(t)
        low = self.a * curve(self.two, t); return low + (self.a * self._read(t) - low) * chance

    def span(self):
        """The least and the most that it can say."""
        if self.mode == 0: return self.a, self.a
        if self.mode == 3: return min(self.a, self.b), max(self.a, self.b)
        v = [self.a * x for x in self._one] + ([self.a * curve(self.two, k / 32) for k in range(33)] if self.mode == 2 else []); return min(v), max(v)

    def words(self, by=1, unit=''):
        lo, hi = (by * x for x in self.span()); lo, hi = min(lo, hi), max(lo, hi)
        if self.mode in (0, 3): return '%.3g%s' % (lo, unit) if abs(hi - lo) < 1e-6 else '%.3g to %.3g%s' % (lo, hi, unit)
        a, b = by * self(0, .5), by * self(1, .5); return '%.3g%s' % (lo, unit) if abs(hi - lo) < 1e-6 else '%.3g, at the end %.3g%s' % (a, b, unit) if abs(max(a, b) - hi) < 1e-3 and abs(min(a, b) - lo) < 1e-3 else '%.3g, at the end %.3g, between %.3g and %.3g%s' % (a, b, lo, hi, unit)

    def idle(self, rest=0.0): lo, hi = self.span(); return abs(lo - rest) < 1e-7 and abs(hi - rest) < 1e-7


rgba = lambda c: (c['r'], c['g'], c['b'], c['a'])


def ramp(g):
    """A run of colours as 257 steps."""
    col = [(g['ctime%d' % k] / 65535, rgba(g['key%d' % k])[:3]) for k in range(g['m_NumColorKeys'])]; al = [(g['atime%d' % k] / 65535, g['key%d' % k]['a']) for k in range(g['m_NumAlphaKeys'])]
    def at(keys, t, mix):
        if not keys: return None
        if t <= keys[0][0]: return keys[0][1]
        for (p, a), (q, b) in zip(keys, keys[1:]):
            if t <= q: return b if g['m_Mode'] == 1 else mix(a, b, (t - p) / (q - p) if q > p else 1)
        return keys[-1][1]
    return [(at(col, k / 256, lambda a, b, u: tuple(x + (y - x) * u for x, y in zip(a, b))) or (1, 1, 1)) + (at(al, k / 256, lambda a, b, u: a + (b - a) * u) if al else 1,) for k in range(257)]


class Tint:
    """A colour that may be fixed, lie between two, or follow one or two runs (MinMaxGradient): ``tint(t, chance)``."""
    __slots__ = ('mode', 'a', 'b', 'one', 'two')
    def __init__(self, c): self.mode, self.a, self.b = c['minMaxState'], rgba(c['maxColor']), rgba(c['minColor']); self.one = ramp(c['maxGradient']) if self.mode in (1, 3, 4) else None; self.two = ramp(c['minGradient']) if self.mode == 3 else None

    def __call__(self, t=0.0, chance=0.0):
        if self.mode == 0: return self.a
        if self.mode == 2: return tuple(q + (p - q) * chance for p, q in zip(self.a, self.b))
        if self.mode == 4: t = chance
        k = min(256, max(0, int(t * 256 + .5)))
        if self.mode in (1, 4): return self.one[k]
        return tuple(q + (p - q) * chance for p, q in zip(self.one[k], self.two[k]))

    def plain(self): return self.mode == 0 and self.a == (1, 1, 1, 1)

    def words(self):
        say = lambda c: '#%02x%02x%02x' % tuple(min(255, max(0, round(255 * x))) for x in c[:3]) + (' at %.0f %%' % (100 * c[3]) if c[3] < .995 else '')
        if self.mode == 0: return say(self.a)
        if self.mode == 2: return 'between %s and %s' % (say(self.b), say(self.a))
        return ('one of a run: ' if self.mode == 4 else '') + ' > '.join(dict.fromkeys(say(self.one[k]) for k in (0, 64, 128, 192, 256)))


# ------------------------------------------------------------------ what lies in a file
class Solid:
    """A mesh: ``points``, ``normals``, ``uv``, ``faces`` (threes of numbers)."""
    def __init__(self, points, uv, faces, normals=None, name=''): self.points, self.uv, self.faces, self.normals, self.name = points, uv, faces, normals or [(0.0, 0.0, 1.0)] * len(points), name


SIZES = {0: (4, 'f', 1), 1: (2, 'e', 1), 2: (1, 'B', 255), 3: (1, 'b', 127), 4: (2, 'H', 65535), 5: (2, 'h', 32767), 6: (1, 'B', 1), 7: (1, 'b', 1), 8: (2, 'H', 1), 9: (2, 'h', 1), 10: (4, 'I', 1), 11: (4, 'i', 1)}


def solid(m):
    d, n, ch = m['m_VertexData']['m_DataSize'], m['m_VertexData']['m_VertexCount'], m['m_VertexData']['m_Channels']; wide = collections.Counter(); start = {}; at = 0
    for c in ch:
        if c['dimension'] & 15: wide[c['stream']] = max(wide[c['stream']], c['offset'] + (c['dimension'] & 15) * SIZES[c['format']][0])
    for s in sorted(wide): wide[s] = wide[s] + 3 & ~3; at = at + 15 & ~15; start[s] = at; at += wide[s] * n
    if at > len(d): raise ValueError('%s: points end at %d of %d' % (m['m_Name'], at, len(d)))
    def column(k, need):
        c = ch[k]; w = c['dimension'] & 15
        if not w: return None
        _s, code, by = SIZES[c['format']]; return [tuple(x / by for x in struct.unpack_from('<%d%s' % (w, code), d, start[c['stream']] + i * wide[c['stream']] + c['offset']))[:need] for i in range(n)]
    raw = m['m_IndexBuffer']; ix = struct.unpack('<%d%s' % (len(raw) // (4 if m['m_IndexFormat'] else 2), 'I' if m['m_IndexFormat'] else 'H'), raw); faces = []
    for s in m['m_SubMeshes']:
        if s['topology']: raise ValueError('%s: a solid of topology %d' % (m['m_Name'], s['topology']))
        at = s['firstByte'] // (4 if m['m_IndexFormat'] else 2); q = [i + s['baseVertex'] for i in ix[at:at + s['indexCount']]]; faces += list(zip(q[0::3], q[1::3], q[2::3]))
    return Solid(column(0, 3), column(4, 2) or [(0.0, 0.0)] * n, faces, column(1, 3), m['m_Name'])


def built_in(i):
    """The solids that the engine brings with it, by their numbers. The round ones are made here (LOW: how finely the engine cuts them)."""
    if i == 10210: return Solid([(-.5, -.5, 0), (.5, -.5, 0), (-.5, .5, 0), (.5, .5, 0)], [(0, 0), (1, 0), (0, 1), (1, 1)], [(0, 3, 1), (3, 0, 2)], [(0, 0, -1)] * 4, 'Quad')
    if i == 10209: p = [(5 - x, 0.0, 5 - z) for z in range(11) for x in range(11)]; return Solid(p, [(x / 10, z / 10) for z in range(11) for x in range(11)], [t for z in range(10) for x in range(10) for a in (z * 11 + x,) for t in ((a, a + 11, a + 1), (a + 1, a + 11, a + 12))], [(0, 1, 0)] * 121, 'Plane')
    if i == 10202:
        p, uv, f, nn = [], [], [], []
        for n, u, v in (((0, 0, 1), (-1, 0, 0), (0, 1, 0)), ((0, 0, -1), (1, 0, 0), (0, 1, 0)), ((0, 1, 0), (1, 0, 0), (0, 0, 1)), ((0, -1, 0), (1, 0, 0), (0, 0, -1)), ((1, 0, 0), (0, 0, 1), (0, 1, 0)), ((-1, 0, 0), (0, 0, -1), (0, 1, 0))):
            k = len(p); p += [tuple((n[j] + a * u[j] + b * v[j]) / 2 for j in range(3)) for b in (-1, 1) for a in (-1, 1)]; uv += [(0, 0), (1, 0), (0, 1), (1, 1)]; f += [(k, k + 3, k + 1), (k + 3, k, k + 2)]; nn += [n] * 4
        return Solid(p, uv, f, nn, 'Cube')
    names = {10206: 'Cylinder', 10207: 'Sphere', 10208: 'Capsule'}
    if i not in names: raise KeyError('a solid of the engine, %d' % i)
    a, b = 24, 12; p, uv, nn = [], [], []
    for y in range(b + 1):
        for x in range(a + 1):
            t = 2 * math.pi * x / a; h = math.pi * y / b - math.pi / 2
            if i == 10206: q = (math.cos(t) / 2, 2 * y / b - 1, math.sin(t) / 2); n = (math.cos(t), 0, math.sin(t))
            else: n = (math.cos(h) * math.cos(t), math.sin(h), math.cos(h) * math.sin(t)); q = tuple(c / 2 for c in n); q = q if i == 10207 else (q[0], q[1] + (.5 if q[1] >= 0 else -.5), q[2])
            p.append(q); nn.append(n); uv.append((x / a, y / b))
    return Solid(p, uv, [t for y in range(b) for x in range(a) for k in (y * (a + 1) + x,) for t in ((k, k + a + 1, k + 1), (k + 1, k + a + 1, k + a + 2))], nn, names[i])


class Picture:
    """A picture that covers a solid: rows from the lowest up, four bytes a dot, and how it goes on at its edges."""
    def __init__(self, name, width, height, data, smooth, wrap): self.name, self.width, self.height, self.data, self.smooth, self.wrap = name, width, height, data, smooth, wrap


class Paint:
    """A material: ``keys`` (words that switch parts of the picture program on), ``n`` numbers, ``c`` colours, ``tex`` {name: (bundle, id)}, ``mix`` (two factors)."""
    def __init__(self, name, keys, n, c, tex, shader, queue): self.name, self.keys, self.n, self.c, self.tex, self.shader, self.queue = name, keys, n, c, tex, shader, queue; self.mix = (int(n.get('_Src', n.get('_SrcBlend', 5))), int(n.get('_Dst', n.get('_DstBlend', 10))))

    def words(self):
        k = self.keys; out = [MIXES.get(self.mix, '%s, the ground times %s' % tuple(FACTORS.get(x, x) for x in self.mix))]; hexed = lambda c: '#%02x%02x%02x' % tuple(min(255, max(0, round(255 * x))) for x in c[:3])
        if 'GRDIENT_ON' in k: out.append('dark to light as %s to %s' % (hexed(self.c['_GradientBlackColor']), hexed(self.c['_GradientWhiteColor'])))
        if 'BASE_TO_ALPHA_ON' in k: out.append('its brightness is its alpha')
        for key, words in (('DISSOLVE_ON', 'dissolves as it fades'), ('SUBTRACT_ON', 'eaten away as it fades'), ('NOISE_ON', 'shimmers'), ('MASK_ON', 'through a mask'), ('SCROLL_ON', 'the picture runs'), ('MASK_SCROLL_ON', 'the mask runs'), ('POLAR_ON', 'bent into a ring'),
                           ('PIXELATE_ON', 'in coarse dots (%d)' % self.n.get('_PixelScale', 0)), ('CUTOFF_ON', 'cut off below %.2g' % self.n.get('_CutOffThreshold', 0)), ('ALPHA_EDGE_ON', 'with an edge of another colour'),
                           ('COLOR_REDUCTION_ON', 'in %d steps of colour' % self.n.get('_ColorReductionLevel', 0)), ('ALPHA_REDUCTION_ON', 'in %d steps of alpha' % self.n.get('_AlphaReductionLevel', 0))):
            if key in k: out.append(words)
        return ', '.join(out)


class Node:
    """A part of an effect: ``name``, ``kids``, ``at``, ``turn``, ``size``, ``on``, ``parts`` [(kind, what)]."""
    def __init__(self, name, on, at, turn, size): self.name, self.on, self.at, self.turn, self.size, self.kids, self.parts, self.path = name, on, at, turn, size, [], [], ''

    def walk(self):
        yield self
        for k in self.kids: yield from k.walk()

    def own(self): return matrix(self.at, self.turn, self.size)


class Emitter:
    """The settings of a particle system, its dials ready, and how its particles are drawn (``look``, ``paints``)."""
    def __init__(self, v): self.v = v; self.look = None; self.paints = []; self.solids = []; self.solid = None; self.subs = []; self.called = False

    def on(self, name): return self.v[name].get('enabled', False)


# ------------------------------------------------------------------ clips
crc = lambda s: __import__('zlib').crc32(s.encode())


class Clip:
    """A clip of movement: ``tracks`` [(crc of the node's path, kind of the part, crc of what moves, its kind, [curves])]; a curve answers ``at(k, t)``. The engine keeps cubics between keys (streamed), or one value (constant)."""
    def __init__(self, v):
        m = v['m_MuscleClip']; c = m['m_Clip']['data']; self.name, self.start, self.stop, self.again = v['m_Name'], m['m_StartTime'], m['m_StopTime'], m['m_LoopTime']; self.calls = [(e['time'], e['functionName']) for e in v['m_Events']]
        s = c['m_StreamedClip']; w = struct.pack('<%dI' % len(s['data']), *(x & 0xffffffff for x in s['data'])); n = s['curveCount']; self.curves = [[] for _ in range(n)]; p = 0
        while p < len(w):
            t, k = struct.unpack_from('<fi', w, p); p += 8
            for _ in range(k): i, a, b, d, e = struct.unpack_from('<i4f', w, p); p += 20; self.curves[i].append((t, a, b, d, e))
        if p != len(w): raise ValueError('%s: the clip ends at %d of %d' % (self.name, p, len(w)))
        if c['m_DenseClip']['m_CurveCount']: raise ValueError('%s: a clip with a value for every picture' % self.name)
        self.curves += [[(-1e30, 0, 0, 0, x)] for x in c['m_ConstantClip']['data']]; self.sprites = v['m_ClipBindingConstant']['pptrCurveMapping']; self.tracks = []; k = 0
        for g in v['m_ClipBindingConstant']['genericBindings']:
            wide = {1: 3, 2: 4, 3: 3, 4: 3}.get(g['attribute'], 1) if g['typeID'] == 4 else 1; self.tracks.append((g['path'], g['typeID'], g['attribute'], g['customType'], range(k, k + wide))); k += wide
        if k != len(self.curves): raise ValueError('%s: %d curves, %d of them bound' % (self.name, len(self.curves), k))

    def at(self, k, t):
        q = self.curves[k]; lo, hi = 0, len(q)
        if not q: return 0.0
        while hi - lo > 1:
            m = (lo + hi) // 2
            if q[m][0] <= t: lo = m
            else: hi = m
        s, a, b, c, d = q[lo]; u = t - s
        return d if not (a or b or c) else ((a * u + b) * u + c) * u + d

    def time(self, t):
        """The place in the clip after so many seconds."""
        long = self.stop - self.start
        return self.start + (t % long if self.again and long > 0 else min(t, long))


def spelled(v, at='', out=None):
    """{crc: (holder, key)} of every number of a part by the name the engine gives it (``ShapeModule.m_Position.x``)."""
    out = {} if out is None else out
    for k, x in v.items():
        name = '%s.%s' % (at, k) if at else k
        if isinstance(x, dict): spelled(x, name, out)
        elif isinstance(x, (int, float)): out[crc(name)] = v, k, name
    return out


# ------------------------------------------------------------------ all effects of a game
class Effects:
    def __init__(self, G): self.G = G; self._tex, self._solids, self._sprites = {}, {}, {}

    @functools.cached_property
    def names(self):
        """{name: [paths of its prefabs]}; the folder is the name."""
        out = {}
        for p in self.G.under(EFFECTS, '.prefab'):
            bits = p.split('/'); out.setdefault(bits[-3].lower(), []).append(p)
        return dict(sorted(out.items()))

    def whole(self, name):
        """The path of the prefab that holds the whole effect."""
        paths = self.names[name.lower()]; return next((p for p in paths if p.lower().endswith('/%s.prefab' % WHOLE)), paths[0])

    @functools.cached_property
    def rows(self):
        """{name: [rows of battle_effect_asset]}."""
        out = {}
        for i, r in self.G.rows('battle_effect_asset').items(): out.setdefault(str(r['asset_name']).lower(), []).append(i)
        return out

    @functools.cached_property
    def users(self):
        """{row of battle_effect_asset: [(table, row)]}: who names it."""
        out = {}
        for t in ('ability', 'weapon', 'item', 'monster', 'condition', 'command'):
            for i, r in self.G.rows(t).items():
                for c, v in r.items():
                    if 'effect_asset' in c and v: out.setdefault(int(v), []).append((t, i))
        return out

    def _beside(self, b, near):
        """{name of a file inside a bundle: bundle} for the bundles that an asset needs."""
        return {n.lower(): x for x in near for n in x.parts}

    def follow(self, home, near, i, p):
        """(bundle, id) that a pointer of object i leads to; a solid of the engine is ('engine', id); nothing is None."""
        if not p['m_PathID']: return None
        if not p['m_FileID']: return home, p['m_PathID']
        name = home.home[i].outside[p['m_FileID'] - 1].rsplit('/', 1)[-1].lower()
        if name == 'unity default resources': return 'engine', p['m_PathID']
        return (near[name], p['m_PathID']) if name in near else None

    def picture(self, where):
        """The dots of a texture, read once."""
        if where is None: return None
        b, i = where; key = id(b), i
        if key not in self._tex:
            name, w, h, form, data = b.picture(i); s = b.read(i)['m_TextureSettings']; rows = pr_media.lines(w, h, form, data)
            self._tex[key] = Picture(name, w, h, b''.join(reversed(rows)), s['m_FilterMode'] > 0, (s['m_WrapU'], s['m_WrapV']))
        return self._tex[key]

    def read(self, name, path=None):
        """The effect as a tree of nodes (``Effect``)."""
        path = path or self.whole(name); G = self.G; real = G.paths[path.lower()]; near = [G.bundle(n) for n in G.catalogue.assets[real]]; b = next(x for x in near if path.lower() in x.assets); return Effect(self, name, b, self._beside(b, near), b.find(path, 1))


class Effect:
    def __init__(self, E, name, b, near, root):
        self.E, self.name, self.b, self.near = E, name, b, near; self._objects, self._paint = {}, {}; self.nodes = {}; self.emitters = {}; self.others = []; self.root = self._node(root)
        self._bind(self.root)

    def _bind(self, root):
        """Tells every emitter which others it calls."""
        for n in root.walk():
            for _kind, x in n.parts:
                if isinstance(x, Emitter):
                    for s in x.v['SubModule']['subEmitters'] if x.on('SubModule') else ():
                        e = self.emitters.get(s['emitter']['m_PathID'])
                        if e is not None: x.subs.append((s['type'], e, s['properties'], s.get('emitProbability', 1.0))); e.called = True


    def part(self, i, p):
        """The tree of a prefab that object i names, made anew; None where it is not to be had."""
        at = self.follow(i, p)
        if at is None or at[0] == 'engine' or self._kind(at) != 1: return None
        if at[0] is self.b: root = self._node(at[1]); self._bind(root); return root
        other = Effect(self.E, self.name, at[0], self.near, at[1]); self.others.append(other); return other.root

    @staticmethod
    def _kind(at): return at[0].objects.get(at[1])

    def made(self):
        """The nodes of prefabs that the effect makes while it plays, for a look at their settings."""
        for n in self.root.walk():
            for kind, x in n.parts:
                if kind == 'script' and x[0] == 'EffectReactionInspector' and x[1]['currentType'] == 21:
                    r = self.part(n.id, x[1]['effectProperty']['createPrefabProperty']['createObj'])
                    if r is not None: yield from r.walk()

    def _object(self, i):
        if i not in self._objects: self._objects[i] = self.b.read(i)
        return self._objects[i]

    def follow(self, i, p): return self.E.follow(self.b, self.near, i, p)

    def script(self, i, p):
        at = self.follow(i, p); return at[0].read(at[1])['m_ClassName'] if at and at[0] != 'engine' and at[1] in at[0].objects else ''

    def paint(self, i, p):
        at = self.follow(i, p)
        if at is None or at[0] == 'engine': return None
        b, k = at; key = id(b), k
        if key not in self._paint:
            v = b.read(k); s = v['m_SavedProperties']; near = self.near; t = {n: (self.E.follow(b, near, k, x['m_Texture']), (x['m_Scale']['x'], x['m_Scale']['y']), (x['m_Offset']['x'], x['m_Offset']['y'])) for n, x in s['m_TexEnvs']}
            self._paint[key] = Paint(v['m_Name'], frozenset(v['m_ShaderKeywords'].split()), dict(s['m_Floats']), {n: rgba(c) for n, c in s['m_Colors']}, t, v['m_Shader']['m_PathID'], v['m_CustomRenderQueue'])
        return self._paint[key]

    def solid(self, i, p):
        at = self.follow(i, p)
        if at is None: return None
        if at[0] == 'engine': return built_in(at[1])
        key = id(at[0]), at[1]
        if key not in self.E._solids: self.E._solids[key] = solid(at[0].read(at[1]))
        return self.E._solids[key]

    def _node(self, i, path=''):
        o = self._object(i); parts = [c['component'] if 'component' in c else c for c in o['m_Component']]; ids = [c['m_PathID'] for c in parts]; tr = next(self._object(k) for k in ids if self.b.objects.get(k) in (4, 224))
        n = self.nodes[i] = Node(o['m_Name'], o['m_IsActive'], three(tr['m_LocalPosition']), tuple(tr['m_LocalRotation'][k] for k in 'xyzw'), three(tr['m_LocalScale'])); n.path = path; n.id = i; emitter = None
        for k in sorted(ids, key=lambda k: self.b.objects.get(k) == 199):                      # an emitter's look can stand before the emitter
            kind = self.b.objects.get(k)
            if kind in (None, 4, 224): continue
            v = self._object(k)
            if kind == 198: emitter = self.emitters[k] = Emitter(v); n.parts.append(('particles', emitter)); m = v['ShapeModule']['m_Mesh']; emitter.solid = self.solid(k, m) if v['ShapeModule']['enabled'] and v['ShapeModule']['type'] == 6 else None; emitter.node = n
            elif kind == 199:
                if emitter is not None: emitter.look = v; emitter.paints = [self.paint(k, p) for p in v['m_Materials']]; emitter.solids = [self.solid(k, v[q]) for q in ('m_Mesh', 'm_Mesh1', 'm_Mesh2', 'm_Mesh3')] if v['m_RenderMode'] == 4 else []
            elif kind == 95: n.parts.append(('clips', self.clips(k, v)))
            elif kind == 114: n.parts.append(('script', (self.script(k, v['m_Script']), v, k)))
            elif kind == 33: n.parts.append(('solid', self.solid(k, v['m_Mesh'])))
            elif kind == 23: n.parts.append(('solid look', (v, [self.paint(k, p) for p in v['m_Materials']])))
            elif kind == 96: n.parts.append(('ribbon', (v, [self.paint(k, p) for p in v['m_Materials']])))
            elif kind == 212: n.parts.append(('sprite', (v, [self.paint(k, p) for p in v['m_Materials']], self.follow(k, v['m_Sprite']))))
            else: n.parts.append(('other', (kind, v)))
        for c in tr['m_Children']: g = self._object(c['m_PathID'])['m_GameObject']['m_PathID']; n.kids.append(self._node(g, (path + '/' if path else '') + self._object(g)['m_Name']))
        return n

    def clips(self, i, animator):
        """The clips that an animator plays, the one it starts with first."""
        at = self.follow(i, animator['m_Controller'])
        if at is None or at[0] == 'engine': return []
        b, k = at; c = b.read(k); out = []
        for p in c.get('m_AnimationClips') or ():
            to = self.E.follow(b, self.near, k, p)
            if to and to[0] != 'engine': q = Clip(to[0].read(to[1])); q.sprites = [self.E.follow(to[0], self.near, to[1], s) for s in q.sprites]; out.append(q)
        return out

    def sprite(self, at):
        """(picture, (width, height), corners, their places in the picture, faces) of a sprite; one unit is one dot of the game."""
        if at is None or at[0] == 'engine': return None
        b, i = at; key = id(b), i
        if key not in self.E._sprites:
            s = b.read(i); d = s['m_RD']; near = {**self.near, **self._beside(b)}; u = d['uvTransform']
            if not d['texture']['m_PathID'] or s['m_SpriteAtlas']['m_PathID']:
                a = next((v for k, q in b.objects.items() if q == 687078895 for n, v in b.read(k)['m_RenderDataMap'] if repr(n) == repr(s['m_RenderDataKey'])), None)
                if a is None: self.E._sprites[key] = None; return None
                pic = self.E.picture(self.E.follow(b, near, next(k for k, q in b.objects.items() if q == 687078895), a['texture'])); u = a['uvTransform']
                if a['settingsRaw'] >> 2 & 15: raise ValueError('sprite %s lies turned in its picture' % s['m_Name'])
            else: pic = self.E.picture(self.E.follow(b, near, i, d['texture']))
            V = d['m_VertexData']; step = 4 * sum(c['dimension'] & 15 for c in V['m_Channels'] if c['stream'] == 0); pts = [struct.unpack_from('<2f', V['m_DataSize'], step * k) for k in range(V['m_VertexCount'])]; ix = struct.unpack('<%dH' % (len(d['m_IndexBuffer']) // 2), d['m_IndexBuffer'])
            self.E._sprites[key] = pic, (s['m_Rect']['width'] / s['m_PixelsToUnits'], s['m_Rect']['height'] / s['m_PixelsToUnits']), pts, [((x * u['x'] + u['y']) / pic.width, (y * u['z'] + u['w']) / pic.height) for x, y in pts], list(zip(ix[0::3], ix[1::3], ix[2::3]))
        return self.E._sprites[key]

    def _beside(self, b): return {n.lower(): b for n in b.parts}



# ------------------------------------------------------------------ in words
USE = {1: 'over the screen', 2: 'at the one who acts', 3: 'from the one who acts', 4: 'at the target', 5: 'on the one it helps'}
POINT = {1: 'upper right', 2: 'right', 3: 'lower right', 4: 'top', 5: 'middle', 6: 'feet', 7: 'upper left', 8: 'left', 9: 'lower left', 10: 'face', 11: 'mouth'}
EYE = {0: 'in front of the figures', 1: 'behind the figures', 2: 'before everything', 3: 'on the ground of the fight', 4: 'among the figures'}
WHO = {0: 'the target', 1: 'the ground', 2: 'a part', 3: 'the one who acts', 4: 'the target and what it rides'}
#: what each of the makers' reactions does (ReactitonType, so written; MEDIUM: from its name and its settings, 11, 15, 21 and 23 from its routine)
REACTIONS = {0: 'the screen shakes', 1: 'the shaking stops', 2: 'flickers', 3: 'is tinted', 4: 'lights up', 5: 'has its colours turned over', 6: 'is mixed in another way', 7: 'goes into coarse dots', 8: 'has a picture laid over it', 9: 'ripples', 10: 'is cut away', 11: 'a part flies from the one who acts to the target',
             12: 'a colour of the ready-made kind', 13: 'is covered in one colour', 14: 'moves', 15: 'a part moves', 16: 'takes a pose', 17: 'shows another picture', 18: 'a program of its own', 19: 'moves', 20: 'a monster changes its picture', 21: 'a new part comes', 22: 'the ground changes', 23: 'a part goes with a figure',
             24: 'goes to a place', 25: 'is hollowed out', 26: 'leaves pictures of itself behind', 27: 'goes in front or behind', 28: 'is moved', 29: 'fades to white', 30: 'is masked', 31: 'several move', 32: 'turns round', 33: 'whirls', 34: 'darts about', 35: 'goes to the target', 36: 'dissolves', 37: 'dice', 38: 'turns',
            }
#: from 39 on each game counts in its own way: by the makers' names
LATER = {'Offset': 'is shifted', 'ShakeEntity': 'trembles', 'PlaySe': 'a sound', 'SwitchBgSprite': 'the ground changes its picture', 'AlwaysUpdatingSprite': 'its picture is kept fresh', 'MoveCharaV2IgnoreSelfTarget': 'goes to a place', 'ConditionEffectView': 'the sign of a condition', 'WallDissolve': 'the wall dissolves'}
TYPES = 'Last.Battle.Effect.EffectReactionInspector/ReactitonType'


def does(G, k):
    """(what reaction k of this game does, the makers' name of it)."""
    name = (G.enum(TYPES) if G else {}).get(k, ''); return REACTIONS.get(k) or LATER.get(name) or name or 'reaction %d' % k, name


def reaction(effect, n, v, G=None):
    """One reaction in words."""
    p = v['effectProperty']; k = v['currentType']; s = p['shaderProperty']; who = WHO.get(3 if k == 24 else 0 if k == 28 else p['targetType'], '?'); (say, maker), more = does(G, k), ''; hexed = lambda c: '#%02x%02x%02x' % tuple(min(255, max(0, round(255 * c[i]))) for i in 'rgb')
    if k in (3, 4): more = Tint({'minMaxState': 1, 'maxColor': s['OverrideTargetColor'], 'minColor': s['OverrideTargetColor'], 'maxGradient': s['TintColor'], 'minGradient': s['TintColor']}).words()
    elif k == 2: more = 'in %s and %s' % (hexed(s['DamageColor1']), hexed(s['DamageColor2']))
    elif k == 13: more = hexed(s['OverrideTargetColor'])
    elif k == 16: poses = G.enum('Last.Battle.MotionType') if G else {}; more = str(poses.get(p['motion'], p['motion']))
    elif k == 21: at = effect.follow(n.id, p['createPrefabProperty']['createObj']); more = at[0].read(at[1])['m_Name'] if at and at[0] != 'engine' and effect._kind(at) == 1 else '(not there)'
    elif k in (11, 15, 23):
        w = p[{11: 'cruveProperty', 15: 'moveProperty', 23: 'followProperty'}[k]]; o = effect.nodes.get(w[{11: 'curvePrefab', 15: 'moveObject', 23: 'followPrefab'}[k]]['m_PathID']); at = effect.follow(n.id, w['followCreatePrefab']) if k == 23 and not w['followType'] else None
        more = o.name if o else at[0].read(at[1])['m_Name'] if at and at[0] != 'engine' and effect._kind(at) == 1 else ''
    elif k == 18: more = p.get('uniqueName', '')
    elif k == 22: more = str(p.get('changeBgId', ''))
    elif maker == 'PlaySe': more = str(p.get('changeSeId', ''))
    elif k == 26: more = '%d of them' % p['afterImageProperty']['size'] if 'afterImageProperty' in p else ''
    lone = k in (0, 1, 11, 15, 18, 20, 21, 22, 23, 31, 37) or maker in ('PlaySe', 'SwitchBgSprite')
    return '%5.2f s, for %.2f s: %s%s%s' % (p['delayTime'], p['playTime'], '' if lone else who + ' ', say, ' (%s)' % more if more else '')


def grains(e):
    """An emitter in words."""
    v = e.v; I = v['InitialModule']; out = []; look = e.look; mode = look['m_RenderMode'] if look else 5; E = v['EmissionModule']; bursts = E['m_Bursts'][:E['m_BurstCount']] if E['enabled'] else []; rate = Dial(E['rateOverTime']) if E['enabled'] else None; wait = Dial(v['startDelay'])
    many = ['%s at %.2g s%s' % (Dial(b['countCurve']).words(), b['time'], ', %s times every %.2g s' % (b['cycleCount'] or 'endlessly many', b['repeatInterval']) if b['cycleCount'] != 1 else '') for b in bursts if not Dial(b['countCurve']).idle()]
    if rate is not None and not rate.idle(): many.append(rate.words() + ' a second')
    out.append('for each particle of the one above' if e.called else ('goes on and on' if v['looping'] else 'works for %.3g s' % v['lengthInSec']) + (', after %s' % wait.words(unit=' s') if not wait.idle() else ''))
    out.append(('gives %s' % ', '.join(many) if many else 'gives nothing by itself') + (' (%d at most)' % I['maxNumParticles'] if I['maxNumParticles'] < 100 else ''))
    s = v['ShapeModule']; out.append('from a point' if not s['enabled'] else 'from a %s' % SHAPES.get(s['type'], 'shape %d' % s['type']) + (', %.3g wide' % (2 * s['radius']['value']) if s['type'] in (0, 1, 2, 3, 4, 7, 8, 9, 10, 11, 12, 17) else '') + (', opened %.3g degrees' % s['angle'] if s['type'] in (4, 7, 8, 9) else ''))
    out.append('living %s, %s big, going %s a second' % (Dial(I['startLifetime']).words(unit=' s'), Dial(I['startSize']).words(), Dial(I['startSpeed']).words())); t = Tint(I['startColor'])
    if not t.plain(): out.append('coloured ' + t.words())
    if e.on('ColorModule'): out.append('over its life ' + Tint(v['ColorModule']['gradient']).words())
    if e.on('SizeModule'): out.append('its size times ' + Dial(v['SizeModule']['curve']).words())
    more = [w for m, w in MODULES.items() if m not in ('ColorModule', 'SizeModule') and e.on(m)]
    if more: out.append('with ' + ', '.join(more))
    out.append(LOOKS.get(mode, 'look %d' % mode))
    if e.paints and e.paints[0] is not None and mode != 5: out.append(e.paints[0].words())
    return out


def length(show, most=1800):
    """Seconds until nothing is left; None when it goes on (some conditions and grounds do)."""
    while not show.over_yet():
        if show.frame >= most: return None
        show.step()
    return show.clock


def told(effect, G=None):
    """An effect in words, line by line."""
    import pr_effect_play as P
    out = []
    def go(n, d):
        pad = '  ' * d; use = None
        for kind, x in n.parts:
            if kind == 'script' and x[0] == 'EffectPositionInfo': use = '%s, %s, %s%s' % (USE.get(x[1]['usageType'], 'use %d' % x[1]['usageType']), POINT.get(x[1]['positionType'], '?'), EYE.get(x[1]['selectedCameraType'], '?'), ', after %.2g s' % x[1]['delayViewTime'] if x[1]['delayViewTime'] else '')
        z = n.size; out.append('%s%s%s%s' % (pad, n.name, '' if n.on else ' (off at first)', '  [%s]' % use if use else '') + ('  size %.3g' % z[0] if z[0] == z[1] == z[2] != 1 else '  size %.3g, %.3g, %.3g' % z if z != (1, 1, 1) else ''))
        for kind, x in n.parts:
            if kind == 'particles': out.append(pad + '    ' + '; '.join(grains(x)))
            elif kind == 'clips':
                for c in x[:1]: out.append('%s    moved by a clip of %.2f s%s, %d tracks' % (pad, c.stop - c.start, ', again and again' if c.again else '', len(c.tracks)))
            elif kind == 'script' and x[0] == 'EffectReactionInspector': out.append(pad + '    ' + reaction(effect, n, x[1], G))
            elif kind == 'script' and x[0] not in ('EffectPositionInfo', 'EffectCreateTool'): out.append('%s    a program of the makers: %s' % (pad, x[0]))
            elif kind == 'sprite': s = effect.sprite(x[2]) if x[2] else None; out.append('%s    a sprite%s' % (pad, ' of %g by %g' % s[1] if s else ''))
            elif kind == 'solid look': out.append('%s    a solid: %s' % (pad, x[1][0].words() if x[1] and x[1][0] else 'without a paint'))
            elif kind == 'ribbon': out.append('%s    a ribbon behind it, %.2g s long' % (pad, x[0]['m_Time']))
        for k in n.kids: go(k, d + 1)
    go(effect.root, 0); s = length(P.Show(effect)); out.append('It lasts %s.' % ('%.2f s' % s if s is not None else 'as long as it is wanted (it goes on by itself)')); return out


def census(E):
    """What the effects of a game use, counted."""
    c = collections.Counter()
    for name in E.names:
        e = E.read(name); c['effects'] += 1
        for n in e.root.walk():
            for kind, x in n.parts:
                c[{'particles': 'emitters', 'clips': 'nodes moved by clips', 'sprite': 'sprites', 'solid look': 'solids', 'ribbon': 'ribbons', 'script': 'makers: ' + x[0] if kind == 'script' else '', 'other': 'others'}.get(kind, kind)] += 1
                if kind == 'particles':
                    c['look: ' + LOOKS.get(x.look['m_RenderMode'] if x.look else 5, '?')] += 1
                    if x.on('ShapeModule'): c['shape: ' + SHAPES.get(x.v['ShapeModule']['type'], '?')] += 1
                    for m, w in MODULES.items(): c['with ' + w] += x.on(m)
                    for p in x.paints[:1]:
                        if p: c['mix: ' + MIXES.get(p.mix, 'another')] += 1
                elif kind == 'script' and x[0] == 'EffectReactionInspector': c['reaction: ' + does(E.G, x[1]['currentType'])[0]] += 1
    return c


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('folder'); a.add_argument('name', nargs='?'); a.add_argument('--out'); a.add_argument('--every', type=int, default=6); a.add_argument('--size', type=int, nargs=2, default=(256, 160), help='in dots'); a.add_argument('--scale', type=float, default=1.25, help='dots a unit; the game draws 1.25')
    a.add_argument('--back', default='101018'); a.add_argument('--seed', type=int, default=0); a.add_argument('--seconds', type=float, default=4.0); a.add_argument('--census', action='store_true'); a = a.parse_args(); G = pr_game.Game(a.folder); E = Effects(G)
    if a.census:
        for k, n in sorted(census(E).items()): print('%-60s %6d' % (k, n))
        return 0
    if a.name is None:
        for name, paths in E.names.items():
            rows = E.rows.get(name, []); who = ['%s %d%s' % (t, i, ' (%s)' % pr_game.plain(G.title(t, i)) if t in ('ability', 'weapon', 'item') and G.title(t, i) else '') for r in rows for t, i in E.users.get(r, ())]; print('%-34s %2d prefabs  %s%s' % (name, len(paths), 'row %s' % ', '.join(map(str, rows)) if rows else 'no row', '  ' + ', '.join(who[:4]) + (' and %d more' % (len(who) - 4) if len(who) > 4 else '') if who else ''))
        return 0
    e = E.read(a.name)
    if not a.out: print('\n'.join(told(e, G))); return 0
    import pr_effect_play as P
    os.makedirs(a.out, exist_ok=True); show = P.Show(e, a.seed); back = tuple(int(a.back[k:k + 2], 16) / 255 for k in (0, 2, 4)) + (1.0,); n = 0
    while show.clock < a.seconds and not show.over_yet():
        show.step()
        if show.frame % a.every == 0:
            with open(os.path.join(a.out, '%s_%04d.png' % (a.name, show.frame)), 'wb') as f: f.write(pr_media.Picture(P.draw(show, P.Canvas(tuple(a.size), a.scale, back)).rows()).png())
            n += 1
    print('%d pictures in %s' % (n, a.out)); return 0


if __name__ == '__main__':
    sys.modules['pr_effects'] = sys.modules['__main__']; sys.exit(main())
