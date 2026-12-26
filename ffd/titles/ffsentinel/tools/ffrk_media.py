#!/usr/bin/env python3
"""Final Fantasy Record Keeper: figures, skeletons of bosses, shows of abilities, theatre scenes, maps, sounds. Read-only, stdlib only.

  python3 -B tools/ffrk_media.py DUMP --check [--part N]              every picture, sheet, figure and scene is read; every link leads to a file
  python3 -B tools/ffrk_media.py DUMP --figure NAME --out DIR         the poses of a figure and its moves as animated PNG
  python3 -B tools/ffrk_media.py DUMP --scene NAME [--tag idle] [--every 6] [--scale 2] [--bare] --out DIR     a scene drawn from its nodes
  python3 -B tools/ffrk_media.py DUMP --tree NAME                     a scene's nodes, marks and cues in words
  python3 -B tools/ffrk_media.py DUMP --names COLLECTION.zip --out DIR            names for pictures, from a collection that people sorted by hand
  python3 -B tools/ffrk_media.py DUMP --gallery [--called DIR/names.tsv] --out DIR   a page with every hero, enemy and boss, their numbers and names
  python3 -B tools/ffrk_media.py DUMP --music                         songs with their loops and what is here of them

DUMP is what ffrk_cache.py takes, or a folder that `ffrk_cache.py DUMP --match . --out DIR` wrote. NAME is a file or the end of one:
character/player/sab/100001/base, character/boss/201019/201019_1, ability/10255/launch, theatre/scenes/1002317/cut_01.

The app draws with a player of its own on cocos2d-x (libgame.so, namespace AnimationBuilder); what is taken from it is named
FUN_... at the place (addresses of the 64-bit library of the Japanese app 11.9.0, base 100000).
Pictures are scaled by whole numbers only, with hard pixels. Everything written stays below local/.
"""
import argparse, collections, hashlib, html, json, math, os, random, re, struct, sys, zipfile, zlib
import ffrk_cache


# ---- pictures --------------------------------------------------------------------------------------------------------------------
class Picture:
    """w x h pixels, 4 bytes each (red, green, blue, alpha; not multiplied)."""
    def __init__(self, w, h, data=None): self.w = w; self.h = h; self.data = bytearray(w * h * 4) if data is None else data

    def part(self, x, y, w, h):
        o = Picture(w, h)
        for r in range(max(0, -y), min(h, self.h - y)):
            a = ((y + r) * self.w + max(x, 0)) * 4; n = min(w, self.w - x) - max(0, -x)
            if n > 0: p = (r * w + max(0, -x)) * 4; o.data[p:p + n * 4] = self.data[a:a + n * 4]
        return o

    def put(self, other, x, y):
        """Lay a picture on this one, without blending."""
        for r in range(max(0, -y), min(other.h, self.h - y)):
            n = min(other.w, self.w - x) - max(0, -x); a = (r * other.w + max(0, -x)) * 4; b = ((y + r) * self.w + max(x, 0)) * 4
            if n > 0: self.data[b:b + n * 4] = other.data[a:a + n * 4]

    def turned(self):
        """A quarter turn to the left: sheets store some parts turned to the right."""
        o = Picture(self.h, self.w)
        for y in range(o.h):
            for x in range(o.w): a = (x * self.w + self.w - 1 - y) * 4; b = (y * o.w + x) * 4; o.data[b:b + 4] = self.data[a:a + 4]
        return o

    def bigger(self, k):
        if k == 1: return self
        o = bytearray()
        for y in range(self.h):
            row = self.data[y * self.w * 4:(y + 1) * self.w * 4]; line = b''.join(bytes(row[i:i + 4]) * k for i in range(0, len(row), 4)); o += line * k
        return Picture(self.w * k, self.h * k, o)

    def box(self):
        """(left, top, right, bottom) of what is not clear, or None."""
        a = self.data[3::4]; w = self.w; rows = [y for y in range(self.h) if any(a[y * w:(y + 1) * w])]
        if not rows: return None
        cols = [x for x in range(w) if any(a[rows[0] * w + x:(rows[-1] + 1) * w:w])]; return cols[0], rows[0], cols[-1] + 1, rows[-1] + 1

    def _lines(self): return b''.join(b'\0' + bytes(self.data[y * self.w * 4:(y + 1) * self.w * 4]) for y in range(self.h))
    def png(self): return PNG + chunk(b'IHDR', struct.pack('>IIBBBBB', self.w, self.h, 8, 6, 0, 0, 0)) + chunk(b'IDAT', zlib.compress(self._lines(), 6)) + chunk(b'IEND', b'')


PNG = b'\x89PNG\r\n\x1a\n'
def chunk(t, b): return struct.pack('>I', len(b)) + t + b + struct.pack('>I', zlib.crc32(t + b))


def film(pictures, seconds, loop=True):
    """Pictures of one size as an animated PNG."""
    p = pictures[0]; o = [PNG, chunk(b'IHDR', struct.pack('>IIBBBBB', p.w, p.h, 8, 6, 0, 0, 0)), chunk(b'acTL', struct.pack('>II', len(pictures), 0 if loop else 1))]; n = 0
    for i, (q, s) in enumerate(zip(pictures, seconds)):
        o.append(chunk(b'fcTL', struct.pack('>IIIIIHHBB', n, q.w, q.h, 0, 0, max(1, round(s * 1000)), 1000, 0, 0))); n += 1; z = zlib.compress(q._lines(), 6)
        if i: o.append(chunk(b'fdAT', struct.pack('>I', n) + z)); n += 1
        else: o.append(chunk(b'IDAT', z))
    return b''.join(o + [chunk(b'IEND', b'')])


def read_png(b):
    """All kinds of PNG that the game has: 1 to 8 (16) bits, with a palette, grey, in colour, in one or in seven passes."""
    if b[:8] != PNG: raise ValueError('no PNG: ' + repr(bytes(b[:6])))
    i = 8; z = []; pal = b''; clear = b''
    while i + 8 <= len(b):
        n, t = struct.unpack_from('>I4s', b, i); d = b[i + 8:i + 8 + n]; i += 12 + n
        if t == b'IHDR': w, h, bits, kind, _, _, lace = struct.unpack('>IIBBBBB', d)
        elif t == b'PLTE': pal = d
        elif t == b'tRNS': clear = d
        elif t == b'IDAT': z.append(d)
        elif t == b'IEND': break
    raw = zlib.decompress(b''.join(z)); many = {0: 1, 2: 3, 3: 1, 4: 2, 6: 4}[kind]; bpp = max(1, many * bits // 8); out = Picture(w, h); at = 0
    table = [bytes(pal[k * 3:k * 3 + 3]) + bytes([clear[k] if k < len(clear) else 255]) for k in range(len(pal) // 3)] if kind == 3 else None
    for x0, y0, dx, dy in (((0, 0, 8, 8), (4, 0, 8, 8), (0, 4, 4, 8), (2, 0, 4, 4), (0, 2, 2, 4), (1, 0, 2, 2), (0, 1, 1, 2)) if lace else ((0, 0, 1, 1),)):
        pw = (w - x0 + dx - 1) // dx; ph = (h - y0 + dy - 1) // dy
        if pw <= 0 or ph <= 0: continue
        n = (pw * many * bits + 7) // 8; last = bytearray(n)
        for y in range(ph):
            f = raw[at]; r = bytearray(raw[at + 1:at + 1 + n]); at += 1 + n
            if f == 1:
                for k in range(bpp, n): r[k] = (r[k] + r[k - bpp]) & 255
            elif f == 2: r = bytearray((p + q) & 255 for p, q in zip(r, last))
            elif f == 3:
                for k in range(n): r[k] = (r[k] + ((r[k - bpp] if k >= bpp else 0) + last[k]) // 2) & 255
            elif f == 4:
                for k in range(n):
                    a = r[k - bpp] if k >= bpp else 0; c = last[k - bpp] if k >= bpp else 0; e = last[k]; p = a + e - c; pa, pb, pc = abs(p - a), abs(p - e), abs(p - c)
                    r[k] = (r[k] + (a if pa <= pb and pa <= pc else e if pb <= pc else c)) & 255
            last = r
            if bits == 16: v = r[::2]
            elif bits == 8: v = r
            else: v = [(r[k * bits >> 3] >> (8 - bits - (k * bits & 7))) & ((1 << bits) - 1) for k in range(pw * many)]
            if kind == 3: px = b''.join([table[c] if c < len(table) else b'\0\0\0\xff' for c in v])
            elif kind == 6: px = bytes(v)
            elif kind == 2: k3 = bytes(clear[1::2]) if len(clear) == 6 else None; px = b''.join(bytes(v[k:k + 3]) + (b'\0' if bytes(v[k:k + 3]) == k3 else b'\xff') for k in range(0, pw * 3, 3))
            elif kind == 4: px = b''.join(bytes((v[k], v[k], v[k], v[k + 1])) for k in range(0, pw * 2, 2))
            else: m = 255 // ((1 << min(bits, 8)) - 1); px = b''.join(bytes((c * m, c * m, c * m, 255)) for c in v[:pw])
            if not lace: p = y * w * 4; out.data[p:p + w * 4] = px
            else:
                for k in range(pw): p = ((y0 + y * dy) * w + x0 + k * dx) * 4; out.data[p:p + 4] = px[k * 4:k * 4 + 4]
    return out


# ---- files by the names that other files use -------------------------------------------------------------------------------------
class Store:
    def __init__(self, dump):
        self.dump = dump if isinstance(dump, ffrk_cache.Dump) else ffrk_cache.Dump(dump); self.by = {ffrk_cache.short(n): n for n in self.dump.index}; self._json = {}; self._png = collections.OrderedDict(); self._sheet = {}

    @staticmethod
    def plain(address): return ffrk_cache.short(re.sub(r'^(?:\./|/)?(?:dff/static/|Content/)?', '', address.split('?')[0]))
    def has(self, address): return self.plain(address) in self.by
    def bytes(self, address): return self.dump.read(self.by[self.plain(address)])

    def json(self, address):
        n = self.plain(address)
        if n not in self._json: self._json[n] = json.loads(self.dump.read(self.by[n]))
        return self._json[n]

    def picture(self, address):
        n = self.plain(address)
        if n not in self._png:
            self._png[n] = read_png(self.dump.read(self.by[n]))
            if len(self._png) > 60: self._png.popitem(last=False)
        return self._png[n]

    def find(self, name, ends):
        """The full name of a file from its end."""
        for e in ends:
            l = [n for n in self.by if n.endswith(name + e) and (len(n) == len(name + e) or n[-len(name + e) - 1] == '/')]
            if l: return min(l, key=len)
        raise FileNotFoundError(name)

    def sheet(self, picture):
        """{part: {frame, sourceSize, ...}} of the sheet beside a picture; {} when it has none."""
        n = self.plain(picture)[:-4] + '.json'
        if n not in self._sheet: j = self.json(n) if n in self.by else {}; f = j.get('frames') if isinstance(j, dict) else None; self._sheet[n] = f if isinstance(f, dict) else {}
        return self._sheet[n]

    def part(self, picture, name):
        """One part of a sheet at its full size, with the clear border that the packer cut off."""
        f = self.sheet(picture)[name]; r = f['frame']; s = f['sourceSize']; o = Picture(s['w'], s['h'])
        q = self.picture(picture).part(r['x'], r['y'], *((r['h'], r['w']) if f.get('rotated') else (r['w'], r['h'])))
        o.put(q.turned() if f.get('rotated') else q, f['spriteSourceSize']['x'], f['spriteSourceSize']['y']); return o


# ---- figures: .sajson ------------------------------------------------------------------------------------------------------------
TICK = 1 / 30                                                     # one step of "duration" in seconds (constant 3D088889 in FUN_003e90b0)


class Figure:
    """Moves of a figure: {name: {loop, frames: [(seconds, [(sheet, part, x, y)])]}}"""
    def __init__(self, store, name):
        self.store = store; self.name = name; j = store.json(name); self.moves = {}
        for a, v in j['action'].items():
            fr = v.get('frame') or []; self.moves[a] = {'loop': bool(v.get('loop')), 'frames': [(f['duration'] * TICK, [(l['image'], l['uv'], *l['offset']) for l in reversed(f['layer']) if l.get('image')]) for f in fr]}

    def picture(self, layers):
        L = [(self.store.part(i, p), x, y) for i, p, x, y in layers if p in self.store.sheet(i)]
        if not L: return Picture(1, 1)
        if len(L) == 1 and not L[0][1] and not L[0][2]: return L[0][0]
        w = max(q.w + 2 * abs(x) for q, x, _ in L); h = max(q.h + 2 * abs(y) for q, _, y in L); c = Canvas(int(w), int(h))
        for q, x, y in L: c.draw(q, (1, 0, 0, 1, w / 2 + x, h / 2 + y), q.w, q.h, .5, .5)
        return c.picture()

    def at(self, move, seconds):
        """The layers shown `seconds` after a move began; the last frame stays unless the move loops."""
        m = self.moves.get(move)
        if not m or not m['frames']: return []
        whole = sum(s for s, _ in m['frames'])
        if m['loop'] and whole: seconds %= whole
        for s, l in m['frames']:
            if seconds < s - 1e-9: return l
            seconds -= s
        return m['frames'][-1][1]


# ---- scenes: AnimationBuilder ----------------------------------------------------------------------------------------------------
def value(keys, t):
    """A property at frame t (FUN_003cd0bc): keys go from their start to the start of the next one; "spline" uses the four values as a
    Bezier curve of the plain time, so the places of its handles in time do not count; any other type but "step" is a straight line."""
    p = [k['point'] for k in keys]
    if t <= p[0][0]: return p[0][1]
    if t >= p[-1][-2]: return p[-1][-1]
    for i, q in enumerate(p):
        a, z = (q[0], p[i + 1][0]) if i + 1 < len(p) else (q[0], q[-2])
        if t < z:
            end = p[i + 1][1] if i + 1 < len(p) else q[-1]; kind = keys[i]['type']; s = (t - a) / (z - a) if z > a else 0
            if kind == 'step': return q[1]
            if kind == 'spline' and len(q) >= 8: r = 1 - s; return r * r * r * q[1] + 3 * r * r * s * q[3] + 3 * r * s * s * q[5] + s * s * s * end
            return q[1] + (end - q[1]) * s
    return p[-1][-1]


def join(m, n):
    """Apply n, then m; (a, b, c, d, x, y) as on an HTML canvas."""
    a, b, c, d, x, y = m; e, f, g, h, u, v = n; return a * e + c * f, b * e + d * f, a * g + c * h, b * g + d * h, a * u + c * v + x, b * u + d * v + y


class Canvas:
    """Colours multiplied by alpha, as numbers 0..1, so that adding and laying over come out right."""
    def __init__(self, w, h): self.w = w; self.h = h; self.p = [0.0] * (w * h * 4)

    def draw(self, q, m, w, h, ax, ay, uv=None, colour=(1, 1, 1), alpha=1.0, add=False, wrap=False):
        """Picture q (or its part uv = x, y, w, h in pixels) as a box w x h whose point (ax, ay) lies in the origin of m. Hard pixels."""
        a, b, c, d, x, y = m; det = a * d - b * c
        if abs(det) < 1e-9 or not w or not h or alpha <= 0: return
        ux, uy, uw, uh = uv or (0, 0, q.w, q.h); X = [-ax * w, (1 - ax) * w]; Y = [-ay * h, (1 - ay) * h]
        px = [a * i + c * j + x for i in X for j in Y]; py = [b * i + d * j + y for i in X for j in Y]
        x0, x1 = max(0, math.floor(min(px))), min(self.w, math.ceil(max(px))); y0, y1 = max(0, math.floor(min(py))), min(self.h, math.ceil(max(py))); p = self.p; data = q.data; W, H = q.w, q.h; r_, g_, b_ = colour
        ka, kb, kc, kd = d / det * uw / w, -c / det * uw / w, -b / det * uh / h, a / det * uh / h
        for j in range(y0, y1):
            dy = j + .5 - y; dx = x0 + .5 - x; u = ka * dx + kb * dy + ax * uw; v = kc * dx + kd * dy + ay * uh; o = (j * self.w + x0) * 4
            for _ in range(x0, x1):
                if 0 <= u < uw and 0 <= v < uh:
                    s, t = int(ux + u), int(uy + v)
                    if wrap: s %= W; t %= H
                    if 0 <= s < W and 0 <= t < H:
                        i = (t * W + s) * 4; A = data[i + 3] * alpha / 255
                        if A > 0:
                            k = A / 255
                            if add: p[o] += data[i] * r_ * k; p[o + 1] += data[i + 1] * g_ * k; p[o + 2] += data[i + 2] * b_ * k
                            else: n = 1 - A; p[o] = p[o] * n + data[i] * r_ * k; p[o + 1] = p[o + 1] * n + data[i + 1] * g_ * k; p[o + 2] = p[o + 2] * n + data[i + 2] * b_ * k; p[o + 3] = p[o + 3] * n + A
                u += ka; v += kc; o += 4

    def picture(self, ground=None):
        o = Picture(self.w, self.h); d = o.data; p = self.p
        for i in range(0, len(p), 4):
            r, g, b, a = p[i:i + 4]
            if ground: r += ground[0] * (1 - a); g += ground[1] * (1 - a); b += ground[2] * (1 - a); a = 1
            else: a = max(a, min(1, max(r, g, b)))                                              # light that was added to nothing
            if a > 0: d[i] = min(255, round(r / a * 255)); d[i + 1] = min(255, round(g / a * 255)); d[i + 2] = min(255, round(b / a * 255)); d[i + 3] = min(255, round(a * 255))
        return o


def between(keys, x):
    """Straight lines between the values of a particle's life; x goes from 0 at birth to 1."""
    a = keys[0]
    for b in keys:
        if x < b['key']: s = (x - a['key']) / (b['key'] - a['key']) if b['key'] > a['key'] else 0; u, v = a['value'], b['value']; return [p + (q - p) * s for p, q in zip(u, v)] if isinstance(u, list) else u + (v - u) * s
        a = b
    return a['value']


class Particles:
    """A pb_ file: emitters as in GL2::ParticleEmitter (birth FUN_003fcfec, a step FUN_003fe6e4, movement FUN_003ff6a0). The game draws its chances anew each time;
    here every particle has a fixed seed, so that a picture comes out the same twice. Not drawn: streaks behind particles (one emitter of twenty)."""
    def __init__(self, store, name):
        self.store = store; self.name = name; j = store.json(name); self.fps = j.get('fps') or 60; self.emitters = []; l = list(j.get('tree') or [])
        while l: n = l.pop(0); l = (n.get('children') or []) + l; self.emitters += [n['attrs']] if n.get('type') == 'emitter' else []
        self.births = {}

    def born(self, i, until):
        """[(time, life, generator)] of all particles of emitter i up to a time, with the limit of how many live at once."""
        e = self.emitters[i]; b = self.births.setdefault(i, [[], 0]); rate = e['emitter_rate']; first = e['startframe'] / self.fps; long = e['time'] / self.fps if e['time'] > 0 else INF
        while rate > 0:
            t = first + (b[1] + 1) / rate
            if t > until or t - first > long or b[1] > 20000: break
            g = random.Random('%s %d %d' % (self.name, i, b[1])); b[1] += 1; life = g.uniform(e['emitter_lifetimeMin'], e['emitter_lifetimeMax'])
            if sum(q + z > t for q, z, _ in b[0][-e['emitter_maxParticles']:]) < e['emitter_maxParticles'] and life > 0: b[0].append((t, life, g.random()))
        return b[0]

    def texture(self, v):
        """(picture, part in pixels, turned over?) of a texture entry."""
        if not v or not self.store.has(v['image']): return None
        q = self.store.picture(v['image']); f = self.store.sheet(v['image']).get(v.get('packerid')) if v.get('packerid') else None
        if f: r = f['frame']; return q, (r['x'], r['y'], r['w'], r['h'])
        a, b = v.get('uvMin') or (0, 0), v.get('uvMax') or (1, 1); return q, (min(a[0], b[0]) * q.w, min(a[1], b[1]) * q.h, abs(b[0] - a[0]) * q.w, abs(b[1] - a[1]) * q.h)

    def draw(self, canvas, t, m, colour=(1, 1, 1), alpha=1.0):
        for i, e in enumerate(self.emitters):
            for birth, life, seed in self.born(i, t):
                age = t - birth
                if 0 <= age < life: self._one(canvas, e, age, life, random.Random(seed), m, colour, alpha)

    def _one(self, canvas, e, age, life, g, m, colour, alpha):
        x, y = e['emitter_position']; shape = e['emitShape_type']; U = g.uniform
        if shape == 'circle': a = U(0, 2 * math.pi); r = U(e['emitShape_circle_innerRadius'], e['emitShape_circle_outerRadius']); x += r * math.cos(a); y += r * math.sin(a)
        elif shape == 'line': a = math.radians(e['emitShape_line_angle']); l = U(-.5, .5) * e['emitShape_line_length']; w = U(-.5, .5) * e['emitShape_line_thickness']; x += l * math.cos(a) - w * math.sin(a); y += l * math.sin(a) + w * math.cos(a)
        else: x += U(-1, 1) * e['emitShape_box_max'][0]; y += U(-1, 1) * e['emitShape_box_max'][1]
        a = math.radians(e['initVel_angle'] + U(-1, 1) * e['initVel_angleDelta']); v = U(e['initVel_speedMin'], e['initVel_speedMax']); vx, vy = v * math.cos(a), v * math.sin(a); gx, gy = e['physics_accel']; k = e['physics_dragCoeff']; radial, side = e['physics_radialAccel'], e['physics_tangentialAccel']
        left = age
        while left > 0:                                                                                  # one step is exact unless something pulls to or around the middle
            h = min(left, 1 / 60) if radial or side else left; left -= h; ax, ay = gx, gy; r = math.hypot(x, y)
            if r and (radial or side): ax += x / r * radial + y / r * side; ay += y / r * radial - x / r * side
            if k: f = math.exp(-k * h); x += (ax * h + (vx - ax / k) * (1 - f)) / k; y += (ay * h + (vy - ay / k) * (1 - f)) / k; vx = ax / k + f * (vx - ax / k); vy = ay / k + f * (vy - ay / k)
            else: vx += ax * h; vy += ay * h; x += (vx - ax * h / 2) * h; y += (vy - ay * h / 2) * h
        turn = U(e['rotation_angle'], e['rotation_angleDelta']) + U(e['rotation_spinRateMin'], e['rotation_spinRateMax']) * age; now = age / life
        if e.get('oscl_position_enabled'):
            for n, axis in enumerate('XY'):
                lo, hi = e['oscl_pos_var_min' + axis], e['oscl_pos_var_max' + axis]; f = U(e['oscl_pos_var_speed_min'][n], e['oscl_pos_var_speed_max'][n]) if e['oscl_pos_speed_%s_random_enabled' % axis.lower()] else e['oscl_pos_var_speed_min'][n]
                p, q = (U(*lo), U(*hi)) if e['oscl_pos_var_%s_random_enabled' % axis.lower()] else (lo[0], hi[0]); d = abs(q - p) / 2 * math.sin(2 * math.pi * f * age)
                if n: y += d
                else: x += d
        if e.get('oscl_rotation_enabled'): turn += abs(e['oscl_rotation_var_angle_max'][0] - e['oscl_rotation_var_angle_min'][0]) / 2 * math.sin(2 * math.pi * e['oscl_rotation_var_speed'][0] * age)
        if e['rotation_alignToVelocity']: turn = math.degrees(math.atan2(vy, vx)) + e['rotation_alignToVelocityAngle']
        kind = e['color_type']; c = [U(p, q) for p, q in zip(e['color_rand_min'], e['color_rand_max'])] if kind == 'rand' else between(e['color_keyframes'], now) if kind == 'keyframes' and e.get('color_keyframes') else [1, 1, 1]
        if kind == 'randKeyframes' and e.get('color_randKeyframes'): s = g.random(); c = between([{'key': q['key'], 'value': [p + (r - p) * s for p, r in zip(q['value']['min'], q['value']['max'])]} for q in e['color_randKeyframes']], now)
        A = alpha * (e.get('alpha_constant', 1) if e['alpha_type'] == 'constant' else between(e['alpha_keyframes'], now)); sx, sy = e['scale_constant'] if e['scale_type'] == 'constant' else between(e['scale_keyframes'], now)
        lo, hi = e.get('size_rand_scale_min') or (1, 1), e.get('size_rand_scale_max') or (1, 1); w = U(lo[0], hi[0]); h = w if e['size_preserveAspectRatio'] else U(lo[1], hi[1]); r = math.radians(turn); add = e['emitter_blendMode'] == 'add'
        n = join(m, (math.cos(r) * sx * w, math.sin(r) * sx * w, -math.sin(r) * sy * h, math.cos(r) * sy * h, x, y)); c = [p * q for p, q in zip(c, colour)]; ax, ay = e['anchor']
        if e.get('sprite') and self.store.has(e['sprite'].get('file') or ''):
            for i, p, u, v in figure(self.store, e['sprite']['file']).at(e['sprite'].get('action'), age):
                if p in self.store.sheet(i): q = self.store.part(i, p); canvas.draw(q, join(n, (1, 0, 0, 1, u, v)), q.w, q.h, ax, ay, None, c, A, add)
            return
        kind = e.get('texture_type'); v = e.get('texture_constant') if kind == 'constant' else g.choice(e['texture_randPick']) if kind == 'randPick' and e.get('texture_randPick') else None
        if kind == 'keyframes': v = [q for q in e['texture_keyframes'] if q['key'] <= now or q is e['texture_keyframes'][0]][-1]['value']
        q = self.texture(v)
        if q: canvas.draw(q[0], n, q[1][2], q[1][3], ax, ay, q[1], c, A, add)


SHADOW = ('shadow_nul', 'shadow_img', 'image_shadow', 'shadow_action_nul', 'img_shadow')


class Scene:
    def __init__(self, store, name):
        self.store = store; self.name = name; j = store.json(name); self.fps = j.get('fps') or 60; self.size = (j.get('screenSize') or {}).get('w', 320), (j.get('screenSize') or {}).get('h', 480)
        self.tags = j.get('tag') or {}; self.tree = j.get('tree') or []; self.cues = sorted((a for a in j.get('action') or [] if 'frame' in a), key=lambda a: a['frame'])

    def nodes(self):
        l = [(n, 0) for n in reversed(self.tree)]
        while l: n, d = l.pop(); yield n, d; l += [(c, d + 1) for c in reversed(n.get('children') or [])]

    def cue(self, kind, node, t, start):
        """The last cue of a kind for a node between the start of the tag and frame t. Names with typing mistakes do nothing in the game either."""
        r = None
        for a in self.cues:
            if a['frame'] > t: break
            if a['frame'] >= start and a['actionName'] == kind and a.get('node') == node: r = a
        return r

    def show(self, canvas, t, start=None, skip=(), node=None):
        """The scene as a picture. A boss lies in its file as a hidden pattern; the battle copies its node character_nul to the place of the enemy (`view/EnemyView`)."""
        node = node or ('character_nul' if any(x.get('name') == 'base_visible_nul' for x in self.tree) and any(x.get('name') == 'character_nul' for x, _ in self.nodes()) else None)
        x = next((x for x, _ in self.nodes() if x.get('name') == node), None); f = ((x or {}).get('attrs') or {}).get('frame') or [0, 0]
        self.draw(canvas, t, (1, 0, 0, 1, canvas.w / 2 - f[0], canvas.h / 2 - f[1]) if node else (1, 0, 0, 1, 0, 0), start, only=node, skip=skip)

    def draw(self, canvas, t, m=(1, 0, 0, 1, 0, 0), start=None, colour=(1, 1, 1), alpha=1.0, only=None, depth=0, skip=()):
        if depth > 6: return
        start = -INF if start is None else start
        for n in self.tree:
            if only is None: self._node(canvas, n, t, m, start, colour, alpha, depth, True, skip)
            else:
                x = next((q for q, _ in self.nodes() if q.get('name') == only), None)
                if x: self._node(canvas, x, t, m, start, colour, alpha, depth, True, skip)
                return

    def _node(self, canvas, n, t, m, start, colour, alpha, depth, top, skip):
        a = n.get('attrs') or {}; kind = n.get('type'); name = n.get('name')
        if kind in ('collision', 'attractor', 'emitter', 'effect') or name in skip: return
        see = self.cue('action_setVisible', name, t, start)
        if not (str(see.get('visible')).lower() == 'true' if see and 'visible' in see else top or a.get('visible', True)): return
        k = a.get('anime') or {}; f = a.get('frame') or [0, 0, 0, 0]; at = lambda p, v: value(k[p], t) if k.get(p) else v; s = a.get('scale') or [1, 1]; c = a.get('color') or [1, 1, 1]
        alpha *= at('alpha', a.get('alpha', 1)); colour = (colour[0] * at('red', c[0]), colour[1] * at('green', c[1]), colour[2] * at('blue', c[2])); r = math.radians(at('rotZ', (a.get('rotation') or [0, 0, 0])[2]))
        if alpha <= 0: return
        sx, sy = at('scaleX', s[0]), at('scaleY', s[1]); m = join(m, (math.cos(r) * sx, math.sin(r) * sx, -math.sin(r) * sy, math.cos(r) * sy, at('posX', f[0]), at('posY', f[1]))); ax, ay = a.get('anchor') or (.5, .5); w, h = at('sizeX', f[2]), at('sizeY', f[3]); add = a.get('blend') == 'add'
        if kind in ('image', 'mask', 'window') and a.get('image') and self.store.has(a['image'].get('url', '')):
            url = a['image']['url']; q = self.store.picture(url); u = list(a['image'].get('uvs') or (0, 0, 1, 1)); wrap = False
            for i in range(2):
                if k.get('image_uvs_%d' % i): u[i] = value(k['image_uvs_%d' % i], t) % 1; wrap = True
            for i, z in ((2, w), (3, h)):
                if k.get('image_uvs_%d' % i): v = value(k['image_uvs_%d' % i], t); u[i] = z / (v * (q.w, q.h)[i - 2]) if v else 0; wrap = True
            if kind == 'image': canvas.draw(q, m, w, h, ax, ay, (u[0] * q.w, u[1] * q.h, u[2] * q.w, u[3] * q.h), colour, alpha, add, wrap or u[2] > 1 or u[3] > 1)
            elif kind == 'window': self._window(canvas, q, m, w, h, ax, ay, u, a.get('ninepatch') or {}, colour, alpha, add)
        elif kind == 'sprite' and (a.get('sprite') or {}).get('file') and self.store.has(a['sprite']['file']):
            v = a['sprite']; act = self.cue('action_setAction', name, t, start); since = act['frame'] if act else v.get('frame', 0) or 0; g = figure(self.store, v['file'])
            for i, p, x, y in g.at((act or {}).get('action') or v.get('action'), max(0, t - since) / self.fps):
                if p in self.store.sheet(i): q = self.store.part(i, p); canvas.draw(q, join(m, (1, 0, 0, 1, x, y)), q.w, q.h, ax, ay, None, colour, alpha, add)
        elif kind == 'particle' and (a.get('particle') or {}).get('file') and self.store.has(a['particle']['file']):
            since = a['particle'].get('frame', 0) or 0; stop = self.cue('action_suspendParticle', name, t, start); go = self.cue('action_resumeParticle', name, t, start)
            if t >= since and not (stop and (not go or go['frame'] < stop['frame'])): particles(self.store, a['particle']['file']).draw(canvas, (t - since) / self.fps, m, colour, alpha)
        elif kind == 'abjson' and (a.get('link') or {}).get('url') and self.store.has(a['link']['url']):
            sub = scene(self.store, a['link']['url']); run = None
            for q in k.get('linkAnim') or []:
                for when, do, tag in ((q['point'][0], q.get('startAction'), q.get('startTag')), (q['point'][-2], q.get('endAction'), q.get('endTag'))):
                    if start <= when <= t and do in ('play', 'stop'): run = (when, tag) if do == 'play' and tag in sub.tags else None
            if run: lo, hi, loop = (list(sub.tags[run[1]]) + [0])[:3]; e = (t - run[0]) * sub.fps / self.fps; sub.draw(canvas, lo + (e % max(1, hi - lo) if loop else min(e, hi - lo)), m, lo, colour, alpha, a['link'].get('node') or None, depth + 1, skip)
        for x in sorted(n.get('children') or [], key=lambda x: (((x.get('attrs') or {}).get('property') or {}).get('zorder') or 0) if isinstance((x.get('attrs') or {}).get('property'), dict) else 0): self._node(canvas, x, t, m, start, colour, alpha, depth, False, skip)

    def _window(self, canvas, q, m, w, h, ax, ay, u, n, colour, alpha, add):
        """A frame whose corners keep their size."""
        U, V, W, H = u[0] * q.w, u[1] * q.h, u[2] * q.w, u[3] * q.h; l, r, t, b = (n.get(k, 0) for k in ('left', 'right', 'top', 'bottom'))
        for y, v, hh, vh in ((0, 0, t, t), (t, t, h - t - b, H - t - b), (h - b, H - b, b, b)):
            for x, s, ww, sw in ((0, 0, l, l), (l, l, w - l - r, W - l - r), (w - r, W - r, r, r)):
                if ww > 0 and hh > 0 and sw > 0 and vh > 0: canvas.draw(q, join(m, (1, 0, 0, 1, x - ax * w, y - ay * h)), ww, hh, 0, 0, (U + s, V + v, sw, vh), colour, alpha, add)

    def words(self):
        o = ['%s: %d frames a second, %d x %d' % (self.name, self.fps, *self.size)] + ['  tag %s: %g to %g%s' % (k, v[0], v[1], ', again and again' if len(v) > 2 and v[2] else '') for k, v in sorted(self.tags.items(), key=lambda x: x[1][0])]
        o += ['  %g %s %s' % (a['frame'], a['actionName'].replace('action_', '', 1), ' '.join('%s=%s' % (k, v) for k, v in a.items() if k not in ('frame', 'actionName'))) for a in self.cues]
        for n, d in self.nodes():
            a = n.get('attrs') or {}; i = a.get('image') or a.get('sprite') or a.get('link') or a.get('particle') or {}; f = a.get('frame') or []
            o.append('  %s%s %s %s%s%s' % ('  ' * d, n.get('type'), n.get('name'), ' '.join('%g' % x for x in f), '  ' + (i.get('packerid') or (i.get('url') or i.get('file') or '').rsplit('/', 1)[-1]) if i else '', '  moves ' + ' '.join(a['anime']) if a.get('anime') else ''))
        return '\n'.join(o)


INF = float('inf'); _made = {}
def figure(store, name): n = store.plain(name); _made.setdefault(('f', id(store), n), None); _made[('f', id(store), n)] = _made[('f', id(store), n)] or Figure(store, n); return _made[('f', id(store), n)]
def particles(store, name): n = store.plain(name); _made.setdefault(('p', id(store), n), None); _made[('p', id(store), n)] = _made[('p', id(store), n)] or Particles(store, n); return _made[('p', id(store), n)]
def scene(store, name): n = store.plain(name); _made.setdefault(('s', id(store), n), None); _made[('s', id(store), n)] = _made[('s', id(store), n)] or Scene(store, n); return _made[('s', id(store), n)]


# ---- everything once -------------------------------------------------------------------------------------------------------------
def checks(store, part=None, parts=1):
    """{what: [good, all]} and the first few that fail."""
    out = collections.OrderedDict(); bad = []
    def say(what, ok, who): t = out.setdefault(what, [0, 0]); t[0] += bool(ok); t[1] += 1; (ok or len(bad) > 400) or bad.append((what, who))
    names = sorted(store.by); names = names[part::parts] if part is not None else names
    for n in names:
        if n.endswith('.png'):
            try: p = read_png(store.bytes(n)); say('pictures', len(p.data) == p.w * p.h * 4, n)
            except (ValueError, zlib.error, KeyError, IndexError) as e: say('pictures', False, '%s %s' % (n, e))
        elif n.endswith('.sajson'):
            f = Figure(store, n); say('figures', all(v['frames'] for v in f.moves.values()), n)
            for a, v in f.moves.items():
                for s, L in v['frames']:
                    for i, p, *_ in L:
                        if p: say('parts of moves that are in their sheet', p in store.sheet(i), '%s %s %s' % (n, a, p))
        elif n.startswith('lang/ab/') and n.endswith('.json'):
            j = json.loads(store.bytes(n)); m = j.get('meta') if isinstance(j, dict) else None
            if isinstance(j, dict) and 'frames' in j: 
                png = n[:-5] + '.png'
                if png in store.by and isinstance(j['frames'], dict):
                    w, h = struct.unpack('>II', store.bytes(png)[16:24]); say('sheets whose parts lie inside their picture', all(f['frame']['x'] + f['frame']['h' if f.get('rotated') else 'w'] <= w and f['frame']['y'] + f['frame']['w' if f.get('rotated') else 'h'] <= h for f in j['frames'].values()), n)
                continue
            if not isinstance(m, dict): continue
            if m.get('ver') == '0.06': say('particle files', True, n); continue
            if m.get('ver') != '0.05': continue
            s = Scene(store, n); say('scenes', all(len(v) >= 2 and v[0] <= v[1] for v in s.tags.values()), n)
            for x, _ in s.nodes():
                a = x.get('attrs') or {}
                for k, q in (('image', 'url'), ('sprite', 'file'), ('link', 'url'), ('particle', 'file')):
                    u = (a.get(k) or {}).get(q) if isinstance(a.get(k), dict) else None
                    if u and '.' in u.rsplit('/', 1)[-1]: say('files that scenes ask for (%s)' % k, store.has(u), '%s -> %s' % (n, u))
    return out, bad


def music(store):
    """[(id, name, start, end)] of the songs' loops."""
    out = []
    for n in sorted(store.by):
        if n.startswith('lang/bgm/') and n.endswith('.json'): j = store.json(n); out.append((re.sub(r'.*/|\.json', '', n), j))
    return out


def islands(q, least=24):
    """{sum of an island of pixels: how many pixels}: what hangs together in a picture, wherever it lies on the sheet."""
    solid = bytes(range(256)).translate(bytes(128) + b'\1' * 128); up = {}; runs = []; row = []

    def top(i):
        while up[i] != i: up[i] = up[up[i]]; i = up[i]
        return i
    for y in range(q.h):
        a = y * q.w * 4; before = row; row = []; k = 0
        for r in re.finditer(b'\1+', bytes(q.data[a + 3:a + q.w * 4:4]).translate(solid)):
            i = len(runs); up[i] = i; x, e = r.span(); runs.append((y, x, e)); row.append(i)
            while k < len(before) and runs[before[k]][2] < x: k += 1
            j = k
            while j < len(before) and runs[before[j]][1] <= e: up[top(before[j])] = top(i); j += 1
    all_ = collections.defaultdict(list); out = {}
    for i, r in enumerate(runs): all_[top(i)].append(r)
    for l in all_.values():
        n = sum(e - x for _, x, e in l)
        if n < least: continue
        x0 = min(x for _, x, _ in l); y0 = l[0][0]; m = hashlib.md5()
        for y, x, e in l:
            d = q.data[(y * q.w + x) * 4:(y * q.w + e) * 4]; del d[3::4]; m.update(b'%d %d ' % (y - y0, x - x0)); m.update(d)
        out[m.digest()] = n
    return out


def names(store, collection, say=lambda *a: None):
    """[(name in the collection, file or folder here, how sure from 0 to 1)]: equal files first, then the islands of pixels on the sheets of figures,
    since people put those sheets together anew. Two sheets that share a third of the smaller one's pixels are taken for the same figure."""
    z = zipfile.ZipFile(collection); there = [n for n in z.namelist() if n.lower().endswith('.png') and '__MACOSX' not in n]; out = []; known = {}
    for n in store.by:
        if n.endswith('.png'): known.setdefault(hashlib.md5(store.bytes(n)).digest(), n)
    rest = []
    for n in there:
        m = known.get(hashlib.md5(z.read(n)).digest())
        if m: out.append((n, m, 1.0))
        elif re.search('/(Bosses|Enemies|Playable Characters)', n): rest.append(n)
    say(len(out), 'of', len(there), 'pictures are the same file here'); own = collections.defaultdict(set); size = collections.Counter()
    for n in store.by:
        if n.startswith('lang/ab/character/') and n.endswith('.png'):
            k = n if '/enemy/' in n else n.rsplit('/', 1)[0]
            try: i = islands(store.picture(n))
            except ValueError: continue
            size[k] += sum(i.values())
            for h in i: own[h].add(k)
    for n in rest:
        i = islands(read_png(z.read(n))); v = collections.Counter()
        for h, c in i.items():
            for k in own.get(h, ()): v[k] += c
        for k, c in v.most_common(400 if '/Enemies/' in n else 3):
            if c >= min(size[k], sum(i.values())) / 3: out.append((n, k, round(c / min(size[k], sum(i.values())), 2)))
    return sorted(out, key=lambda r: (r[1], -r[2]))


#: folder of the collection -> game, for figures whose number does not say it
GAMES = {**{'FF%d' % i: 'FF ' + w for i, w in enumerate('I II III IV V VI VII VIII IX X XI XII XIII XIV XV'.split(), 1)}, 'FFT': 'FF Tactics', 'FFT0': 'FF Type-0', 'Core': 'Record Keeper', 'Classes': 'Record Keeper',
         'Special Events': 'Record Keeper', 'Mobius': 'Mobius FF', 'Brave Exvius': 'FF Brave Exvius', 'World of Final Fantasy': 'World of FF', 'Dimensions': 'FF Dimensions II', 'Kingdom Hearts': 'Kingdom Hearts', 'Dissidia': 'Dissidia FF'}


def name_list(store, rows):
    """{heroes, bosses, others: {number: name}, games: {number: game}} from what names() found, for data/ffrk_names.json. The bosses 2xxxxx, 3xxxxx
    and 4xxxxx with the same last five digits are one boss (seen for every pair that has a name twice, and by eye); 1, 5, 6 and 8 count for
    themselves. The digits before the last three are the game (554 of 557 matches
    agree, the other three are guests); 90 is a mixed bag, so there the folder counts."""
    out = {'heroes': {}, 'bosses': {}, 'others': {}, 'games': {}}; found = collections.defaultdict(list)
    for n, k, c in sorted(rows, key=lambda r: -float(r[2])):
        m = re.match(r'lang/ab/character/(?:player/sab|boss|summon)/(\d*90\d{3})\b', k); w = GAMES.get(n.split('/')[-2])
        if m and w: out['games'].setdefault(m[1], w)
    for n, k, c in rows:
        m = re.match(r'lang/ab/character/(player/sab|boss|dot/boss|summon)/(\d+)', k); w = re.sub(r'^.* - |\.png$', '', n)
        if m and not w.endswith(' Monsters') and w not in found[m[1], m[2]]: found[m[1], m[2]].append(w)
    for (g, i), w in found.items(): 
        if w: out[{'player/sab': 'heroes', 'boss': 'bosses'}.get(g, 'others')][i] = ' / '.join(w[:3])
    B = out['bosses']
    for n in store.by:
        m = re.match(r'lang/ab/character/boss/([234])(\d{5})/', n)
        if m and m[1] + m[2] not in B:
            w = next((B[x + m[2]] for x in '234' if x + m[2] in B), None)
            if w: B[m[1] + m[2]] = w
        if m and m[1] + m[2] not in out['games']:
            w = next((out['games'][x + m[2]] for x in '234' if x + m[2] in out['games']), None)
            if w: out['games'][m[1] + m[2]] = w
    return {k: dict(sorted(v.items(), key=lambda r: int(r[0]))) for k, v in out.items()}


def gallery(store, out, called=None, scale=2):
    """A page with a still picture of every hero, enemy and boss under its number, and its name where a list from --names has one."""
    label = collections.defaultdict(list); rows = collections.defaultdict(list); done = 0
    for l in open(called, encoding='utf-8') if called else ():
        k, _, n = l.rstrip('\n').split('\t'); label[re.sub(r'(/enemy)/img_(\d+)\.png$', r'\1/\2', k)].append(re.sub(r'^.* - |\.png$', '', n))
    for n in sorted(store.by):
        m = re.match(r'(lang/ab/character/(player/sab|enemy|boss|summon|dot/player|dot/boss))/(\d+)(?:\.sajson|/base\.sajson|/\3(?:_1)?\.(?:sajson|json))$', n)
        if not m or not n.endswith('.sajson') and '/boss/' not in n and '/summon/' not in n: continue
        try:
            if n.endswith('.sajson'): f = figure(store, n); a = f.moves.get('idle') or next(iter(f.moves.values())); q = f.picture(a['frames'][0][1])
            else: s = scene(store, n); c = Canvas(640, 640); t = s.tags.get('idle', (0,))[0]; s.show(c, t, t, SHADOW); q = c.picture(); q = q.part(*(lambda b: (b[0], b[1], b[2] - b[0], b[3] - b[1]))(q.box() or (0, 0, 1, 1)))
        except (KeyError, ValueError, IndexError, StopIteration) as e: rows[m[2]].append((m[3], None, repr(e))); continue
        f = '%s_%s%s.png' % (m[2].replace('/', '_'), m[3], '_figure' if n.endswith('.sajson') and m[2] == 'boss' else ''); ffrk_cache.write(os.path.join(out, 'pictures', f), q.bigger(scale).png()); done += 1
        rows[m[2]].append((m[3], f, ', '.join(list(dict.fromkeys(label.get('%s/%s' % (m[1], m[3]), [])))[:3])))
    word = {'player/sab': 'Heroes', 'enemy': 'Enemies', 'boss': 'Bosses', 'summon': 'Summons', 'dot/player': 'Heroes, still pictures of theatre', 'dot/boss': 'Others, theatre'}
    t = ['<!doctype html><meta charset="utf-8"><title>Record Keeper figures</title><style>body{background:#23232f;color:#ddd;font:14px sans-serif}h2{clear:both}figure{display:inline-block;margin:6px;padding:6px;background:#2f2f3f;text-align:center;vertical-align:bottom;max-width:340px}img{image-rendering:pixelated;max-width:330px}</style><input placeholder="number or name" oninput="for(const f of document.querySelectorAll(\'figure\'))f.hidden=!f.innerText.toLowerCase().includes(this.value.toLowerCase())"><style>figure[hidden]{display:none}</style>']
    for k in word:
        if k in rows: t.append('<h2>%s (%d)</h2>' % (word[k], len(rows[k]))); t += ['<figure>%s<figcaption>%s<br>%s</figcaption></figure>' % ('<img loading="lazy" src="pictures/%s">' % f if f else '(broken)', i, html.escape(n)) for i, f, n in rows[k]]
    ffrk_cache.write(os.path.join(out, 'index.html'), '\n'.join(t)); return done, {word[k]: len(v) for k, v in rows.items()}, [(k, i, e) for k, v in rows.items() for i, f, e in v if not f]


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('dump'); A.add_argument('--check', action='store_true'); A.add_argument('--part', type=int); A.add_argument('--parts', type=int, default=8)
    A.add_argument('--figure'); A.add_argument('--scene'); A.add_argument('--tree'); A.add_argument('--tag'); A.add_argument('--node', help='draw one node of the scene, in the middle'); A.add_argument('--every', type=float, default=4); A.add_argument('--scale', type=int, default=1); A.add_argument('--bare', action='store_true', help='without the shadow and without the size that the root gives'); A.add_argument('--music', action='store_true'); A.add_argument('--names', metavar='ZIP'); A.add_argument('--list', metavar='FILE.json', help='with --names: names alone, by number'); A.add_argument('--gallery', action='store_true'); A.add_argument('--called', metavar='NAMES.TSV'); A.add_argument('--out', default='.')
    O = A.parse_args(); S = Store(O.dump)
    if O.check:
        r, bad = checks(S, O.part, O.parts)
        for k, (g, n) in r.items(): print('%-50s %d of %d' % (k, g, n))
        for b in bad[:20]: print('  ', *b)
    if O.figure:
        n = S.find(O.figure, ('', '.sajson')); f = figure(S, n); base = os.path.join(O.out, re.sub(r'\W+', '_', n[:-7])); n = 0
        for p in sorted({p for v in f.moves.values() for _, L in v['frames'] for p in [tuple(L)]}): q = f.picture(p); ffrk_cache.write(os.path.join(base, 'poses', p[0][1]), q.bigger(O.scale).png()); n += 1
        for a, v in f.moves.items():
            if len(v['frames']) > 1: ffrk_cache.write(os.path.join(base, a + '.png'), film([f.picture(L).bigger(O.scale) for _, L in v['frames']], [s for s, _ in v['frames']]))
        print(base, n, 'poses,', len(f.moves), 'moves')
    if O.tree: print(scene(S, S.find(O.tree, ('', '.json'))).words())
    if O.scene:
        n = S.find(O.scene, ('', '.json')); s = scene(S, n); tag = O.tag or ('idle' if 'idle' in s.tags else 'play' if 'play' in s.tags else next(iter(s.tags))); lo, hi, *_ = s.tags[tag]; pics = []
        times = [lo + i * O.every for i in range(max(1, int((hi - lo) / O.every) + (hi == lo)))]
        for t in times: c = Canvas(*s.size); s.show(c, t, lo, SHADOW if O.bare else (), O.node); pics.append(c.picture())
        ffrk_cache.write(os.path.join(O.out, re.sub(r'\W+', '_', n[:-5]) + '_' + tag + '.png'), film([p.bigger(O.scale) for p in pics], [O.every / s.fps] * len(pics))); print(tag, len(pics), 'pictures')
    if O.names:
        r = names(S, O.names, print)
        if O.list: L = name_list(S, r); ffrk_cache.write(O.list, json.dumps({'about': 'Names of figures of Final Fantasy Record Keeper by number, as people wrote them on a collection of pictures in 2021; matched by tools/ffrk_media.py --names.', **L}, ensure_ascii=False, indent=0) + '\n'); print({k: len(v) for k, v in L.items()})
        ffrk_cache.write(os.path.join(O.out, 'names.tsv'), ''.join('%s\t%s\t%s\n' % (k, c, n) for n, k, c in r).encode()); print(len(r), 'names in', os.path.join(O.out, 'names.tsv'), '; folders of figures with one:', len({k for _, k, _ in r if '/character/' in k}))
    if O.gallery: n, r, b = gallery(S, O.out, O.called, max(O.scale, 2)); print(n, 'pictures', r, 'not drawn:', b)
    if O.music:
        for i, j in music(S): print(i, json.dumps(j, ensure_ascii=False))


if __name__ == '__main__': main()
