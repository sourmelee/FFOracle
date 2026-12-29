#!/usr/bin/env python3
"""The PlayStation's picture chip in plain Python: takes the words a program sends it (polygons, lines, rectangles, moves, settings) and paints them into the picture memory.

  from psx_gpu import Gpu
  g = Gpu(); g.put(x, y, w, h, words); g.send(words); png = g.rows(0, 0, 320, 240)

Used with the bench (`r3000.py`, `gte.py`) to see what a program of a game shows. By the chip's public description: 1,024 x 512 dots of 15 bits and a mark, four ways to
mix, pictures of 16, 256 or 32,768 colours, a window over the picture, the drawing area, colours running over a polygon. Right and lower edges of a polygon are not painted.
Left out: dithering (the chip strews the colours it mixes; `send` paints them evenly), and how long it takes.

  python3 -B tools/psx_gpu.py              its own test, no game needed
"""
import struct
import sys
from array import array

WORDS = {}                                                     # words of a command by its first byte; lines in a row have no fixed number
for _c in range(256):
    k = _c >> 5
    if k == 1: n = 4 if _c & 8 else 3; WORDS[_c] = 1 + n * (2 if _c & 4 else 1) + (n - 1 if _c & 16 else 0)
    elif k == 2: WORDS[_c] = 0 if _c & 8 else (4 if _c & 16 else 3)
    elif k == 3: WORDS[_c] = 2 + (1 if _c & 4 else 0) + (0 if _c & 24 else 1)
    elif k == 4: WORDS[_c] = 4
    elif k in (5, 6): WORDS[_c] = 3
    else: WORDS[_c] = 3 if _c == 2 else 1


def s11(v): return ((v & 0x7FF) ^ 0x400) - 0x400


def _mixes():
    """[way][behind << 5 | colour] for one part of a colour."""
    a = []
    for f in (lambda b, c: (b + c) >> 1, lambda b, c: min(31, b + c), lambda b, c: max(0, b - c), lambda b, c: min(31, b + (c >> 2))): a.append([f(i >> 5, i & 31) for i in range(1024)])
    return a


MIX = _mixes()


class Gpu:
    def __init__(self):
        self.v = array('H', bytes(1024 * 512 * 2)); self.area = (0, 0, 1023, 511); self.offset = (0, 0); self.page = 0; self.window = 0; self.mark = 0; self.unknown = 0; self.blind = False      # blind: only moves, fills, pictures and settings, no painting

    # -- the memory -------------------------------------------------------------------------------------------------------------------------
    def put(self, x, y, w, h, b):
        """Dots (2 bytes each) into a rectangle."""
        d = array('H', bytes(b[:2 * w * h])); v = self.v; x &= 1023
        for r in range(h):
            p = (y + r & 511) * 1024; row = d[w * r:w * (r + 1)]; n = min(w, 1024 - x); v[p + x:p + x + n] = row[:n]
            if n < w: v[p:p + w - n] = row[n:]

    def get(self, x, y, w, h):
        v = self.v; out = array('H')
        for r in range(h): p = (y + r & 511) * 1024; out.extend(v[p + (x & 1023):p + (x & 1023) + w]) if (x & 1023) + w <= 1024 else out.extend(v[p + (x + i & 1023)] for i in range(w))
        return out.tobytes()

    def move(self, x, y, w, h, to_x, to_y): self.put(to_x, to_y, w, h, self.get(x, y, w, h))

    def fill(self, x, y, w, h, rgb):
        c = (rgb >> 3 & 31) | (rgb >> 11 & 31) << 5 | (rgb >> 19 & 31) << 10; row = array('H', [c]) * w
        for r in range(h): p = (y + r & 511) * 1024 + (x & 1023); n = min(w, 1024 - (x & 1023)); self.v[p:p + n] = row[:n]

    def rows(self, x, y, w, h):
        """A rectangle as RGB, 8 bits each."""
        t = [i * 255 // 31 for i in range(32)]; d = struct.unpack('<%dH' % (w * h), self.get(x, y, w, h)); return b''.join(bytes((t[c & 31], t[c >> 5 & 31], t[c >> 10 & 31])) for c in d)

    # -- commands ---------------------------------------------------------------------------------------------------------------------------
    def send(self, words):
        i, n = 0, len(words)
        while i < n:
            w = words[i]; c = w >> 24; k = WORDS[c]
            if not k:                                                                                       # a row of lines: up to the word 5xxx5xxx
                j = i + (3 if not c & 16 else 4)
                while j < n and words[j] & 0xF000F000 != 0x50005000: j += 1
                if not self.blind: self._lines(c, words[i:j])
                i = j + 1; continue
            q = words[i:i + k]; i += k
            if len(q) < k: break
            if self.blind and 0x20 <= c < 0x80: self.page = self.page & ~0x9FF | q[4 if not c & 16 else 5] >> 16 & 0x9FF if c >> 5 == 1 and c & 4 else self.page
            elif c >> 5 == 1: self._polygon(c, q)
            elif c >> 5 == 2: self._lines(c, q)
            elif c >> 5 == 3: self._rectangle(c, q)
            elif c == 2: self.fill(q[1] & 0x3F0, q[1] >> 16 & 511, (q[2] & 0x3FF) + 15 & ~15, q[2] >> 16 & 511, w)
            elif c == 0x80: self.move(q[1] & 1023, q[1] >> 16 & 511, (q[3] - 1 & 1023) + 1, ((q[3] >> 16) - 1 & 511) + 1, q[2] & 1023, q[2] >> 16 & 511)
            elif c == 0xE1: self.page = w & 0x3FFF
            elif c == 0xE2: self.window = w & 0xFFFFF
            elif c == 0xE3: self.area = (w & 1023, w >> 10 & 511) + self.area[2:]
            elif c == 0xE4: self.area = self.area[:2] + (w & 1023, w >> 10 & 511)
            elif c == 0xE5: self.offset = s11(w), s11(w >> 11)
            elif c == 0xE6: self.mark = w & 3
            elif c == 0xA0:                                                                                 # a picture in the row of commands itself
                x, y, wide, high = q[1] & 1023, q[1] >> 16 & 511, (q[2] - 1 & 1023) + 1, ((q[2] >> 16) - 1 & 511) + 1; m = (wide * high + 1) // 2; b = struct.pack('<%dI' % len(words[i:i + m]), *words[i:i + m]); i += m
                if len(b) >= 2 * wide * high: self.put(x, y, wide, high, b)
            elif c not in (0, 1): self.unknown += 1

    def _texture(self, clut):
        """(function of u, v that gives a dot) with the present page and window."""
        v, page, t = self.v, self.page, self.window; px, py, deep = (page & 15) * 64, (page >> 4 & 1) << 8, page >> 7 & 3; cp = (clut >> 6 & 511) * 1024 + (clut & 63) * 16
        mu, mv, ou, ov = ~((t & 31) * 8) & 255, ~((t >> 5 & 31) * 8) & 255, (t >> 10 & 31 & t & 31) * 8, ((t >> 15 & 31) & (t >> 5 & 31)) * 8
        if deep == 0: return lambda a, b: v[cp + (v[((b & mv | ov) + py) * 1024 + (px + ((a & mu | ou) >> 2) & 1023)] >> 4 * (a & 3) & 15)] if mu & 7 == 7 else 0
        if deep == 1: return lambda a, b: v[cp + (v[((b & mv | ov) + py) * 1024 + (px + ((a & mu | ou) >> 1) & 1023)] >> 8 * (a & 1) & 255) & 0x7FFFF]
        return lambda a, b: v[((b & mv | ov) + py) * 1024 + (px + (a & mu | ou) & 1023)]

    def _polygon(self, c, q):
        n = 4 if c & 8 else 3; tex, shade, clear = c & 4, c & 16, c & 2; at, uv, col = [], [], [q[0]]; i = 1; clut = 0; ox, oy = self.offset
        for k in range(n):
            if shade and k: col.append(q[i]); i += 1
            at.append((s11(q[i]) + ox, s11(q[i] >> 16) + oy)); i += 1
            if tex:
                uv.append((q[i] & 255, q[i] >> 8 & 255))
                if k == 0: clut = q[i] >> 16
                elif k == 1: self.page = self.page & ~0x9FF | q[i] >> 16 & 0x9FF
                i += 1
        if not shade: col *= n
        col = [(w & 255, w >> 8 & 255, w >> 16 & 255) for w in col]; plain = tex and c & 1; mix = MIX[self.page >> 5 & 3] if clear else None; dot = self._texture(clut & 0x7FFF) if tex else None
        for t in ((0, 1, 2),) if n == 3 else ((0, 1, 2), (1, 2, 3)): self._triangle([at[j] for j in t], [col[j] for j in t], [uv[j] for j in t] if tex else None, dot, mix, plain, shade)

    def _triangle(self, at, col, uv, dot, mix, plain, shade):
        o = sorted(range(3), key=lambda j: (at[j][1], at[j][0])); (x0, y0), (x1, y1), (x2, y2) = (at[j] for j in o)
        if y0 == y2 or y2 - y0 > 511 or max(x0, x1, x2) - min(x0, x1, x2) > 1023: return
        area = (x1 - x0) * (y2 - y0) - (x2 - x0) * (y1 - y0)
        if not area: return
        left, top, right, bottom = self.area; v = self.v; setmark, keep = (self.mark & 1) << 15, self.mark & 2
        if y2 <= top or y0 > bottom: return
        def slopes(a, b, e): return ((b - a) * (y2 - y0) - (e - a) * (y1 - y0)) / area, ((e - a) * (x1 - x0) - (b - a) * (x2 - x0)) / area   # change by x, by y
        flat = not shade or col[0] == col[1] == col[2]; C = [col[j] for j in o]
        if not flat: dr, dg, db = (slopes(C[0][k], C[1][k], C[2][k]) for k in range(3))
        r0, g0, b0 = C[0]; neutral = uv is not None and (plain or flat and (r0, g0, b0) == (128, 128, 128))
        if uv is not None: T = [uv[j] for j in o]; (ux, uy), (vx, vy) = slopes(T[0][0], T[1][0], T[2][0]), slopes(T[0][1], T[1][1], T[2][1]); u0, w0 = T[0]
        long_ = (x2 - x0) / (y2 - y0)
        for y in range(max(y0, top), min(y2, bottom + 1)):
            e = x0 + long_ * (y - y0); f = x0 + (x1 - x0) * (y - y0) / (y1 - y0) if y < y1 else x1 + (x2 - x1) * (y - y1) / (y2 - y1); a, b = (e, f) if e < f else (f, e)
            xs = max(left, -int(-a // 1) if a == int(a) else int(a // 1) + 1); xe = min(right + 1, int(b) if b == int(b) else int(b // 1) + 1)
            if xs >= xe: continue
            p = y * 1024 + xs; X, Y = xs - x0, y - y0
            if uv is None:
                if flat:
                    q = r0 >> 3 | g0 >> 3 << 5 | b0 >> 3 << 10
                    if mix is None and not keep: v[p:p + xe - xs] = array('H', [q | setmark]) * (xe - xs); continue
                    qr, qg, qb = q & 31, q >> 5 & 31, q >> 10
                    for p in range(p, p + xe - xs):
                        d = v[p]
                        if keep and d >> 15: continue
                        v[p] = mix[(d & 31) << 5 | qr] | mix[d & 0x3E0 | qg] << 5 | mix[d >> 5 & 0x3E0 | qb] << 10 | setmark if mix else q | setmark
                    continue
                r, g, h = r0 + dr[0] * X + dr[1] * Y + .5, g0 + dg[0] * X + dg[1] * Y + .5, b0 + db[0] * X + db[1] * Y + .5; rx, gx, hx = dr[0], dg[0], db[0]
                for p in range(p, p + xe - xs):
                    qr, qg, qb = int(r) >> 3, int(g) >> 3, int(h) >> 3; r += rx; g += gx; h += hx
                    qr = 0 if qr < 0 else 31 if qr > 31 else qr; qg = 0 if qg < 0 else 31 if qg > 31 else qg; qb = 0 if qb < 0 else 31 if qb > 31 else qb; d = v[p]
                    if keep and d >> 15: continue
                    v[p] = mix[(d & 31) << 5 | qr] | mix[d & 0x3E0 | qg] << 5 | mix[d >> 5 & 0x3E0 | qb] << 10 | setmark if mix else qr | qg << 5 | qb << 10 | setmark
                continue
            u, w = u0 + ux * X + uy * Y + .001, w0 + vx * X + vy * Y + .001; R, G, B = r0, g0, b0
            if not flat and not plain: r, g, h = r0 + dr[0] * X + dr[1] * Y, g0 + dg[0] * X + dg[1] * Y, b0 + db[0] * X + db[1] * Y
            for p in range(p, p + xe - xs):
                q = dot(int(u), int(w)); u += ux; w += vx
                if not flat and not plain: R, G, B = int(r), int(g), int(h); r += dr[0]; g += dg[0]; h += db[0]
                if not q: continue
                if neutral: z = q
                else:
                    z = (q & 31) * R >> 7; k = (q >> 5 & 31) * G >> 7; j = (q >> 10 & 31) * B >> 7; z = (31 if z > 31 else z if z > 0 else 0) | (31 if k > 31 else k if k > 0 else 0) << 5 | (31 if j > 31 else j if j > 0 else 0) << 10 | q & 0x8000
                if keep and v[p] >> 15: continue
                if mix and q >> 15: d = v[p]; z = mix[(d & 31) << 5 | z & 31] | mix[d & 0x3E0 | z >> 5 & 31] << 5 | mix[d >> 5 & 0x3E0 | z >> 10 & 31] << 10 | 0x8000
                v[p] = z | setmark

    def _rectangle(self, c, q):
        kind = c >> 3 & 3; x, y = s11(q[1]) + self.offset[0], s11(q[1] >> 16) + self.offset[1]; tex = c & 4; i = 2; u = t = clut = 0
        if tex: u, t, clut = q[2] & 255, q[2] >> 8 & 255, q[2] >> 16 & 0x7FFF; i = 3
        w, h = (q[i] & 1023, q[i] >> 16 & 511) if kind == 0 else (1, 1) if kind == 1 else (8, 8) if kind == 2 else (16, 16)
        mix = MIX[self.page >> 5 & 3] if c & 2 else None; R, G, B = q[0] & 255, q[0] >> 8 & 255, q[0] >> 16 & 255; plain = tex and (c & 1 or (R, G, B) == (128, 128, 128)); left, top, right, bottom = self.area; v = self.v; setmark, keep = (self.mark & 1) << 15, self.mark & 2; dot = self._texture(clut) if tex else None
        one = R >> 3 | G >> 3 << 5 | B >> 3 << 10; a, b = max(x, left), min(x + w, right + 1)
        for Y in range(max(y, top), min(y + h, bottom + 1)):
            p = Y * 1024 + a; s = t + Y - y & 255
            if not tex and not mix and not keep and b > a: v[p:p + b - a] = array('H', [one | setmark]) * (b - a); continue
            for X in range(a, b):
                q_ = dot(u + X - x & 255, s) if tex else one | 0x8000; p = Y * 1024 + X
                if tex and not q_ or keep and v[p] >> 15: continue
                z = q_
                if tex and not plain: z = min(31, (q_ & 31) * R >> 7) | min(31, (q_ >> 5 & 31) * G >> 7) << 5 | min(31, (q_ >> 10 & 31) * B >> 7) << 10 | q_ & 0x8000
                if mix and q_ >> 15: d = v[p]; z = mix[(d & 31) << 5 | z & 31] | mix[d & 0x3E0 | z >> 5 & 31] << 5 | mix[d >> 5 & 0x3E0 | z >> 10 & 31] << 10 | (0x8000 if tex else 0)
                elif not tex: z = one
                v[p] = z | setmark

    def _lines(self, c, q):
        shade = c & 16; ox, oy = self.offset; pts = []; colour = q[0]; i = 1
        while i < len(q):
            if shade and pts: colour = q[i]; i += 1
            if i < len(q): pts.append((s11(q[i]) + ox, s11(q[i] >> 16) + oy, colour)); i += 1
        mix = MIX[self.page >> 5 & 3] if c & 2 else None; left, top, right, bottom = self.area; v = self.v; setmark, keep = (self.mark & 1) << 15, self.mark & 2
        for (x0, y0, c0), (x1, y1, c1) in zip(pts, pts[1:]):
            n = max(abs(x1 - x0), abs(y1 - y0))
            if n > 1023: continue
            for k in range(n + 1):
                t = k / n if n else 0; x, y = int(x0 + (x1 - x0) * t + .5), int(y0 + (y1 - y0) * t + .5)
                if not (left <= x <= right and top <= y <= bottom): continue
                z = [int((c0 >> s & 255) + ((c1 >> s & 255) - (c0 >> s & 255)) * t) >> 3 for s in (0, 8, 16)]; p = y * 1024 + x; d = v[p]
                if keep and d >> 15: continue
                v[p] = (mix[(d & 31) << 5 | z[0]] | mix[d & 0x3E0 | z[1]] << 5 | mix[d >> 5 & 0x3E0 | z[2]] << 10 if mix else z[0] | z[1] << 5 | z[2] << 10) | setmark


def test():
    bad = []; xy = lambda x, y: x & 0xFFFF | (y & 0xFFFF) << 16
    def same(what, a, b):
        if a != b: bad.append((what, a, b))
    g = Gpu(); g.send([0x280000FF, xy(10, 10), xy(20, 10), xy(10, 20), xy(20, 20)]); n = [i for i in range(1024 * 64) if g.v[i]]; same('a square of 10 has 100 dots', len(n), 100); same('its corner', (n[0], n[-1]), (10 * 1024 + 10, 19 * 1024 + 19)); same('red', g.v[n[0]], 31)
    g = Gpu(); g.send([0x200000FF, xy(0, 0), xy(8, 0), xy(0, 8)]); a = sum(1 for i in g.v if i); g.send([0x2000FF00, xy(8, 0), xy(0, 8), xy(8, 8)]); same('two halves make a square without a gap or a dot painted twice', (a, sum(1 for i in g.v if i), sum(1 for i in g.v if i == 31)), (a, 64, a))
    g = Gpu(); g.fill(0, 0, 32, 32, 0x808080); g.send([0xE1000020, 0x62404040, xy(0, 0), xy(16, 16)]); same('added', g.v[0], (16 + 8) * 0x421); g.send([0xE1000040, 0x62404040, xy(0, 0), xy(16, 16)]); same('taken away', g.v[0], 16 * 0x421)
    g = Gpu(); g.put(640, 0, 1, 1, struct.pack('<H', 0x3210)); g.put(0, 480, 4, 1, struct.pack('<4H', 0, 31, 0x8000 | 31 << 5, 31 << 10)); clut = 480 << 6; g.send([0x2D808080, xy(0, 0), clut << 16, xy(4, 0), 10 << 16 | 4, xy(0, 1), 1 << 8, xy(4, 1), 1 << 8 | 4]); same('a picture of 16 colours, 0 is clear', list(g.v[0:4]), [0, 31, 0x8000 | 31 << 5, 31 << 10])
    g.send([0xE100000A, 0x74808080, xy(100, 0), clut << 16]); same('the same as a small rectangle', list(g.v[100:104]), [0, 31, 0x8000 | 31 << 5, 31 << 10]); g.send([0x74408080, xy(200, 0), clut << 16]); same('half as blue', g.v[203], 15 << 10)
    g = Gpu(); g.send([0xE3000000 | 5 | 5 << 10, 0xE4000000 | 9 | 9 << 10, 0xE5000000 | 2, 0x60FFFFFF, xy(0, 0), xy(100, 100)]); same('the drawing area', sum(1 for i in g.v if i), 25)
    g = Gpu(); g.send([0x30000000, xy(0, 0), 0x0000FF, xy(256, 0), 0, xy(0, 256)]); same('colours run', (g.v[0], g.v[128] & 31, g.v[255]), (0, 15 if g.v[128] & 31 == 15 else 16, 31))
    g = Gpu(); g.send([0x48FFFFFF, xy(0, 0), xy(5, 0), xy(5, 5), 0x55555555, 0x60FFFFFF, xy(9, 9), xy(1, 1)]); same('a row of lines ends', (sum(1 for i in g.v if i), g.v[9 * 1024 + 9]), (12, 0x7FFF)); g.move(0, 0, 6, 6, 100, 100); same('moved', g.get(100, 100, 6, 6), g.get(0, 0, 6, 6))
    print('ok' if not bad else 'NOT ok: %s' % bad[:5]); return bad


if __name__ == '__main__': sys.exit(bool(test()))
