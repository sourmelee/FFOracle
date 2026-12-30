#!/usr/bin/env python3
"""The geometry unit of the PlayStation (coprocessor 2) for the bench of `r3000.py`: turning, projecting and lighting of points, to run programs that paint polygons, such as the shows of spells in FF7, FF8 and FF9.

  from gte import Gte
  g = Gte(); g.control(5, x); g.write(0, xy); g.do(0x4A180001); g.read(14)

Registers and commands by the unit's public description; whole numbers only, with its limits, its marks of overflow (control register 31) and its own way to divide. Left out: how long a command takes.

  python3 -B tools/gte.py              its own test: known results, limits, and turning beside plain reckoning; no game needed
"""
import sys

M = 0xFFFFFFFF


def s16(v): return ((v & 0xFFFF) ^ 0x8000) - 0x8000
def s32(v): return ((v & M) ^ 0x80000000) - 0x80000000


T16 = [i - (i >> 15 << 16) for i in range(0x10000)]                # 16 bits as a number with its sign

#: first guesses for one divided by d, 257 of them
GUESS = [max(0, (0x40000 // (i + 0x100) + 1) // 2 - 0x101) for i in range(0x101)]


def divide(h, z):
    """h x 65,536 / z as the unit does it: a guess from the table, made better twice; None when it is 2 or more."""
    if h >= z * 2: return None
    k = 16 - z.bit_length(); n = h << k; d = z << k; u = GUESS[d - 0x7FC0 >> 7] + 0x101; d = 0x2000080 - d * u >> 8; d = 0x80 + d * u >> 8; return min(0x1FFFF, n * d + 0x8000 >> 16)


class Gte:
    """`d`: the 32 data registers, `c`: the 32 control registers, both as they are kept (32 bits without sign)."""
    def __init__(self): self.d = [0] * 32; self.c = [0] * 32; self.flag = 0; self._k = None; self._div = {}; self._h = 0; self.quick = {}

    # -- registers -------------------------------------------------------------------------------------------------------------------------
    def read(self, n):
        d = self.d
        if n in (1, 3, 5, 8, 9, 10, 11): return s16(d[n]) & M
        if n in (7, 16, 17, 18, 19): return d[n] & 0xFFFF
        if n == 15: return d[14]
        if n in (28, 29): return sum(min(31, max(0, s16(d[9 + i]) >> 7)) << 5 * i for i in range(3))
        if n == 31: v = d[30]; v = ~v & M if v >> 31 else v; return 32 - v.bit_length()
        return d[n]

    def write(self, n, v):
        d = self.d; v &= M
        if n == 15: d[12], d[13], d[14] = d[13], d[14], v
        elif n == 28: d[9], d[10], d[11] = (v & 31) << 7, (v >> 5 & 31) << 7, (v >> 10 & 31) << 7
        elif n not in (29, 31): d[n] = v

    def look(self, n):
        """A control register as CFC2 gives it."""
        if n == 31: return self.flag
        return s16(self.c[n]) & M if n in (4, 12, 20, 26, 27, 29, 30) else self.c[n]

    def control(self, n, v):
        if n == 31: self.flag = v & 0x7FFFF000; self._sum()
        else: self.c[n] = v & M; self._k = None

    def _sum(self): self.flag = self.flag & 0x7FFFF000 | (0x80000000 if self.flag & 0x7F87E000 else 0)

    # -- limits ----------------------------------------------------------------------------------------------------------------------------
    def _mac(self, i, v):
        """A sum of 44 bits; marks 30 to 28 above, 27 to 25 below. The unit goes on with 44 bits."""
        if v > 0x7FFFFFFFFFF: self.flag |= 1 << 31 - i
        elif v < -0x80000000000: self.flag |= 1 << 28 - i
        return ((v & 0xFFFFFFFFFFF) ^ 0x80000000000) - 0x80000000000

    def _mac0(self, v):
        if v > 0x7FFFFFFF: self.flag |= 1 << 16
        elif v < -0x80000000: self.flag |= 1 << 15
        self.d[24] = v & M; return v

    def _ir(self, i, v, lm):
        low = 0 if lm else -0x8000
        if v < low or v > 0x7FFF: self.flag |= 1 << 25 - i; v = low if v < low else 0x7FFF
        self.d[8 + i] = v & M; return v

    def _keep(self, sums, shift, lm):
        """Three sums into MAC1 to MAC3 and, within limits, into IR1 to IR3."""
        out = []
        for i, v in enumerate(sums, 1): v = s32(v >> shift); self.d[24 + i] = v & M; out.append(self._ir(i, v, lm))
        return out

    def _z(self, v):
        if v < 0 or v > 0xFFFF: self.flag |= 1 << 18; v = 0 if v < 0 else 0xFFFF
        return v

    def _colour(self):
        """MAC1 to MAC3 / 16 behind the last two colours, with the code of register 6."""
        d = self.d; out = d[6] & 0xFF000000
        for i in range(3):
            v = s32(d[25 + i]) >> 4
            if v < 0 or v > 255: self.flag |= 1 << 21 - i; v = 0 if v < 0 else 255
            out |= v << 8 * i
        d[20], d[21], d[22] = d[21], d[22], out

    # -- matrices ---------------------------------------------------------------------------------------------------------------------------
    def matrix(self, n):
        """0 the turning, 1 the light, 2 the colour of the light: nine numbers of 16 bits."""
        c = self.c[8 * n:8 * n + 5]; q = [s16(v >> 16 * k) for v in c for k in (0, 1)]; return (q[0:3], q[3:6], q[6:9])

    def point(self, n): d = self.d; return [s16(d[2 * n]), s16(d[2 * n] >> 16), s16(d[2 * n + 1])] if n < 3 else [s16(d[9 + i]) for i in range(3)]

    def _times(self, m, v, add=(0, 0, 0)):
        """add x 4,096 + m x v, a sum of 44 bits after each step."""
        out = []
        for i in range(3):
            t = add[i] << 12
            for k in range(3): t = self._mac(i + 1, t + m[i][k] * v[k])
            out.append(t)
        return out

    # -- commands ---------------------------------------------------------------------------------------------------------------------------
    def _project(self, n, shift, lm, last):
        """RTPS for one point."""
        d, c = self.d, self.c; sums = self._times(self.matrix(0), self.point(n), [s32(c[5 + i]) for i in range(3)]); keep = self.flag; ir = self._keep(sums, shift, lm)
        z = sums[2] >> 12
        if -0x8000 <= z <= 0x7FFF and not keep & 1 << 22: self.flag &= ~(1 << 22)                      # the mark of the third looks at the sum / 4,096, whatever was asked for
        elif not -0x8000 <= z <= 0x7FFF: self.flag |= 1 << 22
        d[16], d[17], d[18] = d[17], d[18], d[19]; d[19] = self._z(z); q = divide(c[26] & 0xFFFF, d[19])
        if q is None: self.flag |= 1 << 17; q = 0x1FFFF
        xy = []
        for i in (0, 1):
            v = self._mac0(q * ir[i] + s32(c[24 + i])) >> 16
            if v < -0x400 or v > 0x3FF: self.flag |= 1 << 14 - i; v = -0x400 if v < 0 else 0x3FF
            xy.append(v & 0xFFFF)
        d[12], d[13], d[14] = d[13], d[14], xy[0] | xy[1] << 16
        if last:
            v = self._mac0(q * s16(c[27]) + s32(c[28])) >> 12
            if v < 0 or v > 0x1000: self.flag |= 1 << 12; v = 0 if v < 0 else 0x1000
            d[8] = v

    def _far(self, sums, shift, lm):
        """Towards the far colour by IR0; `sums` before they are made smaller."""
        c = self.c; near = [self._mac(i + 1, (s32(c[21 + i]) << 12) - v) for i, v in enumerate(sums)]; ir = self._keep(near, shift, 0); t = s16(self.d[8])
        self._keep([self._mac(i + 1, ir[i] * t + v) for i, v in enumerate(sums)], shift, lm)

    def _quick(self, points, last):
        """The same as `_project` for one or three points, unless the place that is added is so far that a sum could run over: then False."""
        d, c = self.d, self.c; k = self._k
        if k is None:
            m = self.matrix(0); t = [s32(v) for v in c[5:8]]
            if max(map(abs, t)) >> 30: return False
            k = self._k = (*m[0], *m[1], *m[2], *(v << 12 for v in t), s32(c[24]), s32(c[25]), s16(c[27]), s32(c[28]))
            if c[26] & 0xFFFF != self._h: self._h = c[26] & 0xFFFF; self._div = {}
        a, b, e, f, g, h, i, j, l, tx, ty, tz, ox, oy, qa, qb = k; div = self._div; flag = 0; out = []
        for n in points:
            v = d[2 * n]; x = T16[v & 0xFFFF]; y = T16[v >> 16]; z = T16[d[2 * n + 1] & 0xFFFF]
            X = tx + a * x + b * y + e * z >> 12; Y = ty + f * x + g * y + h * z >> 12; Z = tz + i * x + j * y + l * z >> 12
            I, J, K, Q = X, Y, Z, Z
            if not (-0x8000 <= X <= 0x7FFF and -0x8000 <= Y <= 0x7FFF and 0 <= Z <= 0x7FFF):
                if X < -0x8000: I = -0x8000; flag |= 0x1000000
                elif X > 0x7FFF: I = 0x7FFF; flag |= 0x1000000
                if Y < -0x8000: J = -0x8000; flag |= 0x800000
                elif Y > 0x7FFF: J = 0x7FFF; flag |= 0x800000
                if Z < 0:
                    Q = 0; flag |= 0x40000
                    if Z < -0x8000: K = -0x8000; flag |= 0x400000
                elif Z > 0x7FFF:
                    K = 0x7FFF; flag |= 0x400000
                    if Z > 0xFFFF: Q = 0xFFFF; flag |= 0x40000
            q = div.get(Q, 0)
            if q == 0: q = div[Q] = divide(self._h, Q)
            if q is None: q = 0x1FFFF; flag |= 0x20000
            p = q * I + ox; r = q * J + oy
            if not (-0x80000000 <= p <= 0x7FFFFFFF and -0x80000000 <= r <= 0x7FFFFFFF): flag |= (0x10000 if p > 0x7FFFFFFF or r > 0x7FFFFFFF else 0) | (0x8000 if p < -0x80000000 or r < -0x80000000 else 0)
            u = p >> 16; w = r >> 16
            if u < -0x400: u = -0x400; flag |= 0x4000
            elif u > 0x3FF: u = 0x3FF; flag |= 0x4000
            if w < -0x400: w = -0x400; flag |= 0x2000
            elif w > 0x3FF: w = 0x3FF; flag |= 0x2000
            out.append((u & 0xFFFF | (w & 0xFFFF) << 16, Q))
        v = q * qa + qb
        if not -0x80000000 <= v <= 0x7FFFFFFF: flag |= 0x10000 if v > 0 else 0x8000
        d[24] = v & M; v >>= 12
        if v < 0: v = 0; flag |= 0x1000
        elif v > 0x1000: v = 0x1000; flag |= 0x1000
        d[8] = v; d[9:12] = I & M, J & M, K & M; d[25:28] = X & M, Y & M, Z & M
        if len(out) == 3: d[16] = d[19]; (d[12], d[17]), (d[13], d[18]), (d[14], d[19]) = out
        else: d[12], d[13], d[14] = d[13], d[14], out[0][0]; d[16], d[17], d[18], d[19] = d[17], d[18], d[19], Q
        self.flag = flag | (0x80000000 if flag & 0x7F87E000 else 0); return True

    # -- commands made for one instruction word ------------------------------------------------------------------------------------------------
    def code(self, word):
        """Python that does a command, for the bench: a function made for this word where there is one (`quick` holds them by name), else `do`."""
        op = word & 63; name = 'c%07X' % (word & 0x1FFFFFF)
        if name not in self.quick:
            make = {0x01: self._one, 0x30: self._three, 0x06: self._round, 0x2D: self._depth, 0x2E: self._depth, 0x12: self._turn, 0x3D: self._share}.get(op); f = make and make(word)
            self.quick[name] = f or (lambda: self.do(word))
        return name + '()'

    def _one(self, word):
        return (lambda: self._quick((0,), True) or self.do(word)) if word & 0x80400 == 0x80000 else None

    def _three(self, word):
        return (lambda: self._quick((0, 1, 2), True) or self.do(word)) if word & 0x80400 == 0x80000 else None

    def _round(self, word):
        d = self.d
        def f():
            a, b, e = d[12:15]; ay = T16[a >> 16]; by = T16[b >> 16]; ey = T16[e >> 16]
            v = T16[a & 0xFFFF] * (by - ey) + T16[b & 0xFFFF] * (ey - ay) + T16[e & 0xFFFF] * (ay - by)
            if -0x80000000 <= v <= 0x7FFFFFFF: d[24] = v & M; self.flag = 0
            else: self.do(word)
        return f

    def _depth(self, word):
        d, c = self.d, self.c; four = word & 63 == 0x2E; k = 30 if four else 29
        def f():
            v = T16[c[k] & 0xFFFF] * ((d[16] & 0xFFFF if four else 0) + (d[17] & 0xFFFF) + (d[18] & 0xFFFF) + (d[19] & 0xFFFF))
            if 0 <= v <= 0xFFFFFFF: d[24] = v; d[7] = v >> 12; self.flag = 0
            else: self.do(word)
        return f

    def _within(self, x, y, z, low):
        """Three numbers into IR1 to IR3 within the limits; the marks."""
        flag = 0
        if x < low: x = low; flag = 0x81000000
        elif x > 0x7FFF: x = 0x7FFF; flag = 0x81000000
        if y < low: y = low; flag |= 0x80800000
        elif y > 0x7FFF: y = 0x7FFF; flag |= 0x80800000
        if z < low: z = low; flag |= 0x400000
        elif z > 0x7FFF: z = 0x7FFF; flag |= 0x400000
        self.d[9:12] = x & M, y & M, z & M; self.flag = flag

    def _turn(self, word):
        """A matrix x a point, with a place added or none; the far colour (2) and the odd matrix (3) are left to `do`."""
        n, who, add = word >> 17 & 3, word >> 15 & 3, word >> 13 & 3
        if n == 3 or add == 2: return None
        d, c, r, s, shift, low, i = self.d, self.c, 8 * n, 5 + 8 * add if add < 2 else None, 12 if word >> 19 & 1 else 0, 0 if word >> 10 & 1 else -0x8000, 2 * who
        def f():
            if s is None: tx = ty = tz = 0
            else:
                tx, ty, tz = c[s:s + 3]; tx = (tx ^ 0x80000000) - 0x80000000; ty = (ty ^ 0x80000000) - 0x80000000; tz = (tz ^ 0x80000000) - 0x80000000
                if not (-0x40000000 < tx < 0x40000000 and -0x40000000 < ty < 0x40000000 and -0x40000000 < tz < 0x40000000): self.do(word); return
            v0, v1, v2, v3, v4 = c[r:r + 5]
            if i < 6: v = d[i]; x = T16[v & 0xFFFF]; y = T16[v >> 16]; z = T16[d[i + 1] & 0xFFFF]
            else: x = T16[d[9] & 0xFFFF]; y = T16[d[10] & 0xFFFF]; z = T16[d[11] & 0xFFFF]
            p = (tx << 12) + T16[v0 & 0xFFFF] * x + T16[v0 >> 16] * y + T16[v1 & 0xFFFF] * z >> shift; q = (ty << 12) + T16[v1 >> 16] * x + T16[v2 & 0xFFFF] * y + T16[v2 >> 16] * z >> shift
            r_ = (tz << 12) + T16[v3 & 0xFFFF] * x + T16[v3 >> 16] * y + T16[v4 & 0xFFFF] * z >> shift
            if not shift: p = (p & M ^ 0x80000000) - 0x80000000; q = (q & M ^ 0x80000000) - 0x80000000; r_ = (r_ & M ^ 0x80000000) - 0x80000000
            d[25:28] = p & M, q & M, r_ & M
            if low <= p <= 0x7FFF and low <= q <= 0x7FFF and low <= r_ <= 0x7FFF: d[9:12] = p & M, q & M, r_ & M; self.flag = 0
            else: self._within(p, q, r_, low)
        return f

    def _share(self, word):
        """IR0 x IR1 to IR3, and the colour."""
        d, shift, low = self.d, 12 if word >> 19 & 1 else 0, 0 if word >> 10 & 1 else -0x8000
        def f():
            t = T16[d[8] & 0xFFFF]; x = t * T16[d[9] & 0xFFFF] >> shift; y = t * T16[d[10] & 0xFFFF] >> shift; z = t * T16[d[11] & 0xFFFF] >> shift
            d[25:28] = x & M, y & M, z & M; self._within(x, y, z, low); x >>= 4; y >>= 4; z >>= 4
            if x < 0 or x > 255: self.flag |= 0x200000; x = 0 if x < 0 else 255
            if y < 0 or y > 255: self.flag |= 0x100000; y = 0 if y < 0 else 255
            if z < 0 or z > 255: self.flag |= 0x80000; z = 0 if z < 0 else 255
            d[20:23] = d[21], d[22], d[6] & 0xFF000000 | x | y << 8 | z << 16
        return f

    def _light(self, n, shift, lm): self._keep(self._times(self.matrix(1), self.point(n)), shift, lm)
    def _shine(self, shift, lm): self._keep(self._times(self.matrix(2), self.point(3), [s32(v) for v in self.c[13:16]]), shift, lm)
    def _tint(self): rgb = self.d[6]; return [(rgb >> 8 * i & 255) * s16(self.d[9 + i]) << 4 for i in range(3)]

    def do(self, word):
        """A command, by its whole instruction word."""
        if word & 0x8043F == 0x80030 and self._quick((0, 1, 2), True) or word & 0x8043F == 0x80001 and self._quick((0,), True): return
        d, c = self.d, self.c; op = word & 63; shift = 12 if word >> 19 & 1 else 0; lm = word >> 10 & 1; self.flag = 0
        if op == 0x01: self._project(0, shift, lm, True)
        elif op == 0x30:
            for n in range(3): self._project(n, shift, lm, n == 2)
        elif op == 0x06:
            (x0, y0), (x1, y1), (x2, y2) = [(s16(d[n]), s16(d[n] >> 16)) for n in (12, 13, 14)]; self._mac0(x0 * y1 + x1 * y2 + x2 * y0 - x0 * y2 - x1 * y0 - x2 * y1)
        elif op in (0x2D, 0x2E): zs = d[17:20] if op == 0x2D else d[16:20]; d[7] = self._z(self._mac0(s16(c[29 if op == 0x2D else 30]) * sum(v & 0xFFFF for v in zs)) >> 12)
        elif op == 0x12:
            m = word >> 17 & 3; v = self.point(word >> 15 & 3); add = word >> 13 & 3
            m = self.matrix(m) if m < 3 else ([-((d[6] & 255) << 4), (d[6] & 255) << 4, s16(d[8])], [s16(c[1])] * 3, [s16(c[2])] * 3)
            if add == 2:                                                                                # the far colour: the unit forgets it and the first column, but marks what they would have done
                far = [s32(c[21 + i]) for i in range(3)]
                for i in range(3): self._ir(i + 1, s32(self._mac(i + 1, (far[i] << 12) + m[i][0] * v[0]) >> shift), 0)
                sums = [self._mac(i + 1, self._mac(i + 1, m[i][1] * v[1]) + m[i][2] * v[2]) for i in range(3)]
            else: sums = self._times(m, v, [s32(q) for q in c[5:8]] if add == 0 else [s32(q) for q in c[13:16]] if add == 1 else (0, 0, 0))
            self._keep(sums, shift, lm)
        elif op == 0x28: self._keep([s16(d[9 + i]) ** 2 for i in range(3)], shift, lm)
        elif op == 0x0C:
            a, b, e = self.point(3); m = self.matrix(0); x, y, z = m[0][0], m[1][1], m[2][2]; self._keep([y * e - z * b, z * a - x * e, x * b - y * a], shift, lm)
        elif op == 0x3D: t = s16(d[8]); self._keep([t * s16(d[9 + i]) for i in range(3)], shift, lm); self._colour()
        elif op == 0x3E: t = s16(d[8]); self._keep([self._mac(i + 1, (s32(d[25 + i]) << shift) + t * s16(d[9 + i])) for i in range(3)], shift, lm); self._colour()
        elif op == 0x11: self._far([s16(d[9 + i]) << 12 for i in range(3)], shift, lm); self._colour()
        elif op == 0x10: self._far([(d[6] >> 8 * i & 255) << 16 for i in range(3)], shift, lm); self._colour()
        elif op == 0x2A:
            for _ in range(3): self._far([(d[20] >> 8 * i & 255) << 16 for i in range(3)], shift, lm); self._colour()
        elif op == 0x29: self._far(self._tint(), shift, lm); self._colour()
        elif op == 0x14: self._shine(shift, lm); self._far(self._tint(), shift, lm); self._colour()
        elif op == 0x1C: self._shine(shift, lm); self._keep(self._tint(), shift, lm); self._colour()
        elif op in (0x1E, 0x20, 0x1B, 0x3F, 0x13, 0x16):
            for n in range(3 if op in (0x20, 0x3F, 0x16) else 1):
                self._light(n, shift, lm); self._shine(shift, lm)
                if op in (0x1B, 0x3F): self._keep(self._tint(), shift, lm)
                elif op in (0x13, 0x16): self._far(self._tint(), shift, lm)
                self._colour()
        else: raise ValueError('command %02X of the geometry unit' % op)
        self._sum()


def test():
    import random
    r = random.Random(1); bad = []

    def same(what, a, b):
        if a != b: bad.append((what, a, b))
    same('first guess', (GUESS[0], GUESS[1], GUESS[255], GUESS[256]), (0xFF, 0xFD, 0, 0))
    for _ in range(20000):
        z = r.randrange(1, 0x10000); h = r.randrange(0, min(0xFFFF, 2 * z)); q = divide(h, z); true = h * 0x10000 / z
        if abs(q - min(true, 0x1FFFF)) > 1.5 + true / 0x10000: bad.append(('divide', h, z, q, true)); break
    for _ in range(3000):                                                                               # a point turned, moved and put on the picture, beside plain reckoning
        g = Gte(); m = [[r.randrange(-4096, 4097) for _k in range(3)] for _i in range(3)]; t = [r.randrange(-3000, 3000), r.randrange(-3000, 3000), r.randrange(4000, 20000)]; v = [r.randrange(-1000, 1000) for _k in range(3)]; f = [q for row in m for q in row]
        for i in range(4): g.control(i, f[2 * i] & 0xFFFF | (f[2 * i + 1] & 0xFFFF) << 16)
        g.control(4, f[8]); [g.control(5 + i, t[i]) for i in range(3)]; g.control(24, 160 << 16); g.control(25, 120 << 16); g.control(26, 512); g.write(0, v[0] & 0xFFFF | (v[1] & 0xFFFF) << 16); g.write(1, v[2]); g.do(0x4A180001)
        p = [t[i] + (sum(m[i][k] * v[k] for k in range(3)) >> 12) for i in range(3)]; same('turned', [s32(g.read(25 + i)) for i in range(3)], p)
        if abs(p[0]) < 0x8000 and abs(p[1]) < 0x8000 and p[2] > 600:
            xy = g.read(14); sx, sy = s16(xy), s16(xy >> 16); wx, wy = 160 + p[0] * 512 / p[2], 120 + p[1] * 512 / p[2]
            if abs(wx) < 1000 and abs(wy) < 1000 and (abs(sx - wx) > 1.1 or abs(sy - wy) > 1.1): bad.append(('projected', (sx, sy), (wx, wy)))
        same('depth', g.read(19), min(0xFFFF, max(0, p[2])))
    for turn in range(4000):                                                                            # the quick way beside the whole one, with points near, far, beside the picture
        g, w = Gte(), Gte(); w._quick = lambda *a: False; big = r.choice((300, 3000, 30000))
        for n in range(8): v = r.getrandbits(32) if n < 5 else r.randrange(-big, big); g.control(n, v); w.control(n, v)
        for n, v in ((24, 160 << 16), (25, 112 << 16), (26, r.choice((200, 512, 1000))), (27, r.randrange(-3000, 3000)), (28, r.randrange(1 << 25))): g.control(n, v); w.control(n, v)
        for n in range(20): v = r.getrandbits(32) if n > 5 or n % 2 else r.randrange(-big, big) & 0xFFFF | (r.randrange(-big, big) & 0xFFFF) << 16; g.write(n, v); w.write(n, v)
        for word in (0x4A280030, 0x4A180001) if turn & 1 else (0x4A180001, 0x4A280030): g.do(word); w.do(word); same('quick and whole', ([g.read(i) for i in range(32) if i not in (15, 28, 29)], g.look(31)), ([w.read(i) for i in range(32) if i not in (15, 28, 29)], w.look(31)))
    for turn in range(6000):                                                                            # the commands made for one word beside `do`
        g, w = Gte(), Gte(); word = r.choice((0x1400006, 0x158002D, 0x168002E, 0x198003D, 0x190003D, 0x198043D, 0x180001, 0x280030, 0x400012 | r.randrange(256) << 13 | r.randrange(2) << 10)); small = r.random() < .7
        for n in range(31): v = r.getrandbits(32) if n < 5 or 8 <= n < 13 or 16 <= n < 21 or not small else r.randrange(-3000, 3000); g.control(n, v); w.control(n, v)
        for n in range(31): v = r.getrandbits(32) if not small or n in (6, 20, 21, 22) else r.randrange(-3000, 3000) & 0xFFFF | (r.randrange(-3000, 3000) & 0xFFFF) << 16; g.write(n, v); w.write(n, v)
        for _ in range(2): eval(g.code(word), dict(g.quick)); w._quick = lambda *a: False; w.do(word); same('%07X made and whole' % word, (g.d, g.look(31)), (w.d, w.look(31)))
        n = r.randrange(16); v = r.getrandbits(32); g.control(n, v); w.control(n, v); eval(g.code(word), dict(g.quick)); w.do(word); same('%07X after another number' % word, (g.d, g.look(31)), (w.d, w.look(31)))
    g = Gte(); [g.write(12 + i, x & 0xFFFF | (y & 0xFFFF) << 16) for i, (x, y) in enumerate(((0, 0), (10, 0), (0, 10)))]; g.do(0x4B400006); same('which way round', s32(g.read(24)), 100)
    g.write(15, 0x00050005); same('a row of places', (g.read(12), g.read(13), g.read(14), g.read(15)), (10, 10 << 16, 0x50005, 0x50005))
    for v, n in ((0, 32), (1, 31), (M, 32), (0x80000000, 1), (0x0000FFFF, 16)): g.write(30, v); same('leading bits', g.read(31), n)
    g.write(28, 0x7FFF); same('colour of 15 bits', (g.read(9), g.read(29)), (31 << 7, 0x7FFF))
    g = Gte(); g.write(6, 0x2C808080); g.write(8, 0); g.do(0x4A780010); same('half way to the far colour: nothing', g.read(22), 0x2C808080); g.write(8, 0x1000); g.do(0x4A780010); same('all the way', g.read(22), 0x2C000000)
    g = Gte(); g.control(5, 0x7FFFFFFF); g.control(26, 1000); g.do(0x4A180001); same('marks: limit of the first, too near', (g.look(31) >> 24 & 1, g.look(31) >> 17 & 1, g.look(31) >> 31), (1, 1, 1))
    g = Gte(); g.control(29, 0x155); [g.write(17 + i, 3000) for i in range(3)]; g.do(0x4B58002D); same('mean depth', g.read(7), 9000 * 0x155 >> 12)
    print('ok' if not bad else 'NOT ok: %s' % bad[:5]); return bad


if __name__ == '__main__': sys.exit(bool(test()))
