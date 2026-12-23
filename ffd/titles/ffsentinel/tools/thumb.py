#!/usr/bin/env python3
"""Runs one routine of a 32-bit ARM library (Thumb code) in memory: enough to see what a routine writes, without copying it.

  python3 -B tools/thumb.py LIB SYMBOL [ARG ...]      prints the result and the outside functions that were called

Integer instructions only. Calls that leave the library (libc) are answered here: memcpy, memmove, memset, memcmp, malloc; all others return 0.
"""
import argparse, struct, sys

M = 0xFFFFFFFF


def signed(v, n=32): return v - (1 << n) if v >> n - 1 & 1 else v


def expand(i):
    """Thumb modified immediate (12 bits) -> value."""
    b = i & 255
    if i < 0x400: return (b, b << 16 | b, b << 24 | b << 8, b * 0x01010101)[i >> 8]
    b |= 128; k = i >> 7; return (b >> k | b << 32 - k) & M


class Machine:
    SIZE, STACK, HEAP, END = 0x3000000, 0x27F0000, 0x2800000, 0x2FFFFF0

    def __init__(self, path=None, data=None):
        b = data
        if b is None:
            with open(path, 'rb') as f: b = f.read()
        if b[:5] != b'\x7fELF\x01': raise ValueError('not a 32-bit ELF file')
        self.m = m = bytearray(self.SIZE); o, = struct.unpack_from('<I', b, 32); z, n = struct.unpack_from('<2H', b, 46); S = [struct.unpack_from('<10I', b, o + z * i) for i in range(n)]
        for s in S:
            if s[2] & 2 and s[1] != 8 and s[3]: m[s[3]:s[3] + s[5]] = b[s[4]:s[4] + s[5]]
        self.symbols = {}; names = []; sym = next(s for s in S if s[1] == 11); strings = S[sym[6]][4]
        for p in range(sym[4], sym[4] + sym[5], 16): q, v, size = struct.unpack_from('<3I', b, p); q += strings; names.append((b[q:b.index(0, q)].decode(), v)); self.symbols[names[-1][0]] = v, size
        self.outside = {}; self.next = 0x2F00000                              # places of functions of other libraries
        for s in S:
            if s[1] != 9: continue
            for p in range(s[4], s[4] + s[5], 8):
                at, i = struct.unpack_from('<2I', b, p); t = i & 255; name, v = names[i >> 8]
                if t in (2, 21, 22):
                    if not v:
                        v = next((a for a, x in self.outside.items() if x == name), 0)
                        if not v: v = self.next; self.outside[v] = name; self.next += 4
                    struct.pack_into('<I', m, at, v)
        self.r = [0] * 16; self.f = [0, 0, 0, 0]; self.heap = self.HEAP; self.calls = []; self.steps = 0; self.on_call = {}

    # -- memory and flags -------------------------------------------------------------------------
    def rd(self, a, n=4):
        if not 0 <= a <= self.SIZE - n: raise MemoryError('read at %08X, pc %06X' % (a, self.pc))
        return int.from_bytes(self.m[a:a + n], 'little')

    def wr(self, a, v, n=4):
        if not 0 <= a <= self.SIZE - n: raise MemoryError('write at %08X, pc %06X' % (a, self.pc))
        self.m[a:a + n] = (v & (1 << 8 * n) - 1).to_bytes(n, 'little')

    def nz(self, v): self.f[0] = v >> 31 & 1; self.f[1] = int(v == 0); return v

    def add(self, a, b, c=0, s=True):
        t = a + b + c; v = t & M
        if s: self.nz(v); self.f[2] = t >> 32; self.f[3] = (~(a ^ b) & (a ^ v)) >> 31 & 1
        return v

    def cond(self, c):
        n, z, k, v = self.f; q = (z, k, n, v, k and not z, n == v, n == v and not z, True)[c >> 1]; return bool(q) != bool(c & 1) if c < 14 else True

    def shift(self, v, t, n, s=False):
        """t: 0 lsl, 1 lsr, 2 asr, 3 ror"""
        if not n: return v
        if t == 0: q = v << n; c = q >> 32 & 1
        elif t == 1: q = v >> n; c = v >> n - 1 & 1
        elif t == 2: q = signed(v) >> n; c = signed(v) >> min(n, 32) - 1 & 1
        else: n &= 31; q = v >> n | v << 32 - n; c = q >> 31 & 1
        if s: self.f[2] = c
        return q & M

    def go(self, a):
        self.pc = a & ~1

    # -- running ----------------------------------------------------------------------------------
    def leave(self):
        name = self.outside[self.pc]; r = self.r; a, b, c = r[:3]; v = 0
        if name in ('memcpy', 'memmove', '__aeabi_memcpy', '__aeabi_memcpy4'): self.m[a:a + c] = self.m[b:b + c]; v = a
        elif name == 'memset': self.m[a:a + c] = bytes([b & 255]) * c; v = a
        elif name in ('memcmp', 'strncmp'): x, y = self.m[a:a + c], self.m[b:b + c]; v = 0 if x == y else 1 if x > y else M
        elif name in ('malloc', 'calloc'): n = a * b if name == 'calloc' else a; v = self.heap; self.heap += n + 15 & ~15
        elif name == 'free': pass
        else: self.calls.append((name, r[:4]))
        r[0] = v; self.go(r[14])

    def run(self, at, *args, limit=2000000):
        r = self.r; at = self.symbols[at][0] if isinstance(at, str) else at
        for i, a in enumerate(args): r[i] = a & M
        r[13] = self.STACK; r[14] = self.END | 1; self.go(at); self.it = []; stop = self.steps + limit
        while self.pc != self.END:
            if self.pc in self.outside: self.leave(); continue
            if self.pc in self.on_call:
                v = self.on_call[self.pc](self)
                if v is not None: r[0] = v & M; self.go(r[14]); continue
            if self.steps > stop: raise RuntimeError('limit reached at %06X' % self.pc)
            self.steps += 1; self.step()
        return r[0]

    def bad(self, *w): raise NotImplementedError('instruction %s at %06X' % (' '.join('%04X' % x for x in w), self.pc0))

    def step(self):
        p = self.pc0 = self.pc; m = self.m; w = m[p] | m[p + 1] << 8; wide = w >> 11 in (29, 30, 31); r = self.r; self.pc = p + (4 if wide else 2); r[15] = p + 4; free = True
        if self.it:
            c = self.it.pop(0); free = False
            if not self.cond(c): return
        self.free = free                                                      # outside an IT block the short forms set the flags
        if wide: self.wide(w, m[p + 2] | m[p + 3] << 8)
        else: self.short(w)

    def alu(self, op, a, b, s):
        """The 16 operations of the short form 010000."""
        if op == 0: return self.nz(a & b) if s else a & b
        if op == 1: return self.nz(a ^ b) if s else a ^ b
        if op in (2, 3, 4, 7): v = self.shift(a, (0, 0, 0, 1, 2, 0, 0, 3)[op] if op != 2 else 0, b & 255, s); return self.nz(v) if s else v
        if op == 5: return self.add(a, b, self.f[2], s)
        if op == 6: return self.add(a, ~b & M, self.f[2], s)
        if op == 9: return self.add(~b & M, 0, 1, s)
        if op == 12: v = a | b
        elif op == 13: v = a * b & M
        elif op == 14: v = a & ~b & M
        elif op == 15: v = ~b & M
        return self.nz(v) if s else v

    def short(self, w):
        r = self.r; s = self.free; d = w & 7; n = w >> 3 & 7; k = w >> 6 & 31; h = w >> 12; q = w >> 11
        if q < 3: t = q; k = k or (32 if t else 0); v = self.shift(r[n], t, k, s); r[d] = self.nz(v) if s else v
        elif q == 3:
            b = w >> 6 & 7; b = b if w & 0x400 else r[b]; r[d] = self.add(r[n], ~b & M, 1, s) if w & 0x200 else self.add(r[n], b, 0, s)
        elif h in (2, 3):
            d = w >> 8 & 7; b = w & 255; o = q & 3
            if o == 0: r[d] = self.nz(b) if s else b
            elif o == 1: self.add(r[d], ~b & M, 1)
            elif o == 2: r[d] = self.add(r[d], b, 0, s)
            else: r[d] = self.add(r[d], ~b & M, 1, s)
        elif w >> 10 == 16:
            o = w >> 6 & 15
            if o == 8: self.nz(r[d] & r[n])
            elif o == 10: self.add(r[d], ~r[n] & M, 1)
            elif o == 11: self.add(r[d], r[n])
            else: r[d] = self.alu(o, r[d], r[n], s)
        elif w >> 10 == 17:
            o = w >> 8 & 3; n = w >> 3 & 15; d |= w >> 4 & 8
            if o == 0: v = r[d] + r[n] & M; self.go(v) if d == 15 else r.__setitem__(d, v)
            elif o == 1: self.add(r[d], ~r[n] & M, 1)
            elif o == 2: self.go(r[n]) if d == 15 else r.__setitem__(d, r[n])
            else:
                t = r[n]
                if w & 128: r[14] = self.pc | 1
                self.go(t) if n != 15 else self.arm(r[15] & ~3)
        elif q == 9: r[w >> 8 & 7] = self.rd((r[15] & ~3) + 4 * (w & 255))
        elif h == 5:
            a = r[n] + r[w >> 6 & 7] & M; o = w >> 9 & 7
            if o < 3: self.wr(a, r[d], (4, 2, 1)[o])
            else: v = self.rd(a, (0, 0, 0, 1, 4, 2, 1, 2)[o]); r[d] = signed(v, 8) & M if o == 3 else signed(v, 16) & M if o == 7 else v
        elif h in (6, 7, 8):
            z = {6: 4, 7: 1, 8: 2}[h]; a = r[n] + k * z & M
            if w & 0x800: r[d] = self.rd(a, z)
            else: self.wr(a, r[d], z)
        elif h == 9:
            a = r[13] + 4 * (w & 255); d = w >> 8 & 7
            if w & 0x800: r[d] = self.rd(a)
            else: self.wr(a, r[d])
        elif h == 10: r[w >> 8 & 7] = ((r[13] if w & 0x800 else r[15] & ~3) + 4 * (w & 255)) & M
        elif h == 11:
            o = w >> 8 & 15
            if o == 0: r[13] += (-4 if w & 128 else 4) * (w & 127)
            elif o in (1, 3, 9, 11):
                if (r[d] == 0) == (o < 8): self.go(r[15] + (w >> 3 & 31) * 2 + (w >> 9 & 1) * 64)
            elif o == 2: v = r[n]; r[d] = (signed(v & 0xFFFF, 16) & M, signed(v & 255, 8) & M, v & 0xFFFF, v & 255)[w >> 6 & 3]
            elif o in (4, 5): self.block(13, (w & 255) | (w & 256) << 6, False, True, True)
            elif o in (12, 13): self.block(13, (w & 255) | (w & 256) << 7, True, False, True)
            elif o == 15 and w & 15:                                         # it
                c = w >> 4 & 15; x = w & 15; self.it = [c]
                while x & 7: self.it.append(c & 14 | x >> 3); x = x << 1 & 15
            elif o != 15: self.bad(w)
        elif h == 12: n = w >> 8 & 7; self.block(n, w & 255, bool(w & 0x800), False, not (w & 0x800 and w >> n & 1))
        elif h == 13:
            if w >> 8 & 15 > 13: self.bad(w)
            if self.cond(w >> 8 & 15): self.go(r[15] + 2 * signed(w & 255, 8))
        elif q == 28: self.go(r[15] + 2 * signed(w & 0x7FF, 11))
        else: self.bad(w)

    def arm(self, p):
        """ARM code: only the jumps to functions of other libraries."""
        r = self.r
        while True:
            w = self.rd(p); n, d = w >> 16 & 15, w >> 12 & 15; a = p + 8 if n == 15 else r[n]
            if w >> 24 == 0xEA: p += 8 + 4 * signed(w & 0xFFFFFF, 24); continue
            if w >> 20 == 0xE28: k = w >> 7 & 30; b = w & 255; r[d] = a + ((b >> k | b << 32 - k) & M if k else b) & M
            elif w >> 20 in (0xE59, 0xE5B):
                v = self.rd(a + (w & 0xFFF) & M)
                if d == 15: return self.go(v)
                r[d] = v
            elif w >> 20 == 0xE08 and not w >> 4 & 0xFF:
                k = w & 15; v = a + (p + 8 if k == 15 else r[k]) & M
                if d == 15: p = v; continue
                r[d] = v
            elif w >> 4 == 0xE12FFF1: return self.go(r[w & 15])
            else: raise NotImplementedError('ARM instruction %08X at %06X' % (w, p))
            p += 4

    def block(self, n, regs, load, down, back):
        r = self.r; L = [i for i in range(16) if regs >> i & 1]; a = r[n] - 4 * len(L) if down else r[n]; end = a if down else a + 4 * len(L)
        if back: r[n] = end
        for i in L:
            if load: v = self.rd(a); self.go(v) if i == 15 else r.__setitem__(i, v)
            else: self.wr(a, r[i])
            a += 4

    def wide(self, w, x):
        r = self.r; n = w & 15; d = x >> 8 & 15; t = x >> 12; o = w >> 4 & 0x7F; s = bool(w & 16)
        if w >> 11 == 30 and x & 0x8000:                                     # branches
            S = w >> 10 & 1; j1, j2 = x >> 13 & 1, x >> 11 & 1
            if not x & 0x5000:
                if w >> 7 & 7 == 7: self.bad(w, x)
                if self.cond(w >> 6 & 15): self.go(r[15] + 2 * signed(S << 19 | j2 << 18 | j1 << 17 | (w & 63) << 11 | x & 0x7FF, 20))
                return
            a = 2 * signed(S << 23 | (j1 ^ S ^ 1) << 22 | (j2 ^ S ^ 1) << 21 | (w & 0x3FF) << 11 | x & 0x7FF, 24)
            if x & 0x4000: r[14] = self.pc | 1
            if x & 0x1000: self.go(r[15] + a)
            else: self.arm((r[15] & ~3) + a)
            return
        if w >> 11 == 30:                                                    # immediates
            i = (w >> 10 & 1) << 11 | (x >> 12 & 7) << 8 | x & 255
            if not w & 0x200: return self.logic(w >> 5 & 15, n, d, expand(i), s)
            q = w >> 4 & 31; f = (x >> 12 & 7) << 2 | x >> 6 & 3
            if q == 0: r[d] = ((r[15] & ~3 if n == 15 else r[n]) + i) & M
            elif q == 10: r[d] = ((r[15] & ~3 if n == 15 else r[n]) - i) & M
            elif q == 4: r[d] = n << 12 | i
            elif q == 12: r[d] = r[d] & 0xFFFF | (n << 12 | i) << 16
            elif q == 22: k = (x & 31) - f + 1; y = (1 << k) - 1; r[d] = r[d] & ~(y << f) & M | ((r[n] & y) << f if n != 15 else 0)
            elif q in (20, 28): k = (x & 31) + 1; v = r[n] >> f & (1 << k) - 1; r[d] = signed(v, k) & M if q == 20 else v
            else: self.bad(w, x)
        elif w >> 9 == 0x74:
            if w & 0x40:                                                     # two registers, table branch
                if w & 0x1F0 == 0xD0 and x & 0xF0 in (0, 16): z = 2 if x & 16 else 1; self.go(r[15] + 2 * self.rd((r[n] if n != 15 else r[15]) + r[x & 15] * z & M, z)); return
                if not w & 0x120: self.bad(w, x)
                k = 4 * (x & 255) * (1 if w & 128 else -1); a = r[n] if n != 15 else r[15] & ~3; e = a + k & M; a = e if w & 0x100 else a
                if s: r[t], r[d] = self.rd(a), self.rd(a + 4)
                else: self.wr(a, r[t]); self.wr(a + 4, r[d])
                if w & 32: r[n] = e
            else: self.block(n, x, s, w >> 7 & 3 == 2, bool(w & 32) and not (s and x >> n & 1))
        elif w >> 9 == 0x75:                                                 # registers with a shift
            k = (x >> 12 & 7) << 2 | x >> 6 & 3; y = x >> 4 & 3; b = r[x & 15]
            if y == 3 and not k: b = b >> 1 | self.f[2] << 31
            else: b = self.shift(b, y, k or (32 if y else 0), s and w >> 5 & 15 < 5)
            self.logic(w >> 5 & 15, n, d, b, s)
        elif w >> 9 == 0x7C:                                                 # one register to or from memory
            z = 1 << (w >> 5 & 3); a = r[n]; back = False; e = a
            if n == 15: a = (r[15] & ~3) + (x & 0xFFF) * (1 if w & 128 else -1)
            elif w & 128: a += x & 0xFFF
            elif x & 0x800:
                k = (x & 255) * (1 if x & 0x200 else -1); e = a + k; a = e if x & 0x400 else a; back = bool(x & 0x100)
            else: a += r[x & 15] << (x >> 4 & 3)
            a &= M
            if s:
                if t == 15 and z < 4: return                                  # preload
                v = self.rd(a, z); v = signed(v, 8 * z) & M if w & 0x100 else v
                if back: r[n] = e & M
                self.go(v) if t == 15 else r.__setitem__(t, v)
            else:
                self.wr(a, r[t], z)
                if back: r[n] = e & M
        elif w >> 8 == 0xFA:
            y = r[x & 15]
            if x & 0x80 and not w & 0x80:
                y = self.shift(y, 3, 8 * (x >> 4 & 3)); v = {0: signed(y & 0xFFFF, 16), 1: y & 0xFFFF, 4: signed(y & 255, 8), 5: y & 255}.get(w >> 4 & 7)
                if v is None: self.bad(w, x)
                r[d] = (v + (r[n] if n != 15 else 0)) & M
            elif not x & 0xF0: v = self.shift(r[n], w >> 5 & 3, y & 255, s); r[d] = self.nz(v) if s else v
            elif w & 0xF0 == 0xB0 and x & 0xF0 == 0x80: r[d] = 32 - y.bit_length()
            else: self.bad(w, x)
        elif w >> 8 == 0xFB:
            a, b = r[n], r[x & 15]; o = w >> 4 & 15
            if o == 0: v = a * b; r[d] = (v if t == 15 else r[t] - v if x & 16 else r[t] + v) & M
            elif o in (8, 10): v = (signed(a) * signed(b) if o == 8 else a * b) & (1 << 64) - 1; r[t], r[d] = v & M, v >> 32
            elif o in (9, 11): r[d] = 0 if not b else a // b if o == 11 else (abs(signed(a)) // abs(signed(b)) * (-1 if (a ^ b) >> 31 else 1)) & M
            elif o == 1: y, z = signed((a >> 16 if x & 32 else a) & 0xFFFF, 16), signed((b >> 16 if x & 16 else b) & 0xFFFF, 16); r[d] = (y * z + (r[t] if t != 15 else 0)) & M
            else: self.bad(w, x)
        else: self.bad(w, x)

    def logic(self, op, n, d, b, s):
        r = self.r; a = r[n]
        if op in (8, 10, 11, 13, 14):
            v = {8: lambda: self.add(a, b, 0, s), 10: lambda: self.add(a, b, self.f[2], s), 11: lambda: self.add(a, ~b & M, self.f[2], s), 13: lambda: self.add(a, ~b & M, 1, s), 14: lambda: self.add(b, ~a & M, 1, s)}[op]()
        else:
            if op > 4: self.bad(op, n)
            v = (a & b, a & ~b & M, b if n == 15 else a | b, ~b & M if n == 15 else a | ~b & M, a ^ b)[op]
            if s: self.nz(v)
        if d != 15: r[d] = v


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('lib'); A.add_argument('symbol'); A.add_argument('args', nargs='*', type=lambda t: int(t, 0)); a = A.parse_args()
    m = Machine(a.lib); print('result %08X after %d instructions' % (m.run(a.symbol, *a.args), m.steps))
    for name, r in m.calls: print('  %s(%s)' % (name, ', '.join('%X' % x for x in r)))
    return 0


if __name__ == '__main__': sys.exit(main())
