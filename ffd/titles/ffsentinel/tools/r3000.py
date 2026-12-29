#!/usr/bin/env python3
"""A bench for the PlayStation's processor (MIPS R3000A): runs routines of a program of yours, to compare them with a description of what they do.

  from r3000 import Machine
  m = Machine(); m.load(0x80010000, program); value = m.call(0x8001786C, 0)

Blocks of instructions are turned into Python and kept, so a routine of 10,000 steps takes some milliseconds. `m.b`, `m.h`, `m.w` are
the memory in bytes, halves and words: index = address & 1FFFFFh, half of it, a quarter of it; `m.at(address)` gives the byte index.
`m.hooks[address] = function(machine)` stands in for a routine: it gets the arguments in m.r[4:8] and returns what v0 shall hold.
`m.go()` goes on after a hook has raised Pause; `m.state()` and `m.restore(s)` keep a moment and come back to it.
`m.io(address, size, value or None)` is asked for everything outside memory and scratchpad; by itself it refuses.

The geometry unit (cop2) is `gte.py`, there as `m.gte`. Left out: interrupts, caches, times. A value loaded from memory is there for the next instruction already; compilers
never lean on the old one. `m.load` puts a program there, `m.write` data (it keeps the blocks).
Many programs keep a pointer to their small variables in m.r[28] (gp), set by the first instructions: a routine called by itself needs it.

  python3 -B tools/r3000.py            # its own test: every instruction against its meaning, no game needed
"""
import os
import struct
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gte import Gte

M = 0xFFFFFFFF
END = 0x9FFFFFF0                                # the return address of a call from outside
RAM = 0x200000


def signed(v): return (v ^ 0x80000000) - 0x80000000


class Refused(Exception): pass


PLAIN_IN, PLAIN_OUT = set(range(32)) - {15, 28, 29, 31}, {0, 2, 4, 6, 12, 13, 14, 20, 21, 22, 23, 24, 25, 26, 27, 30}      # registers of the geometry unit that are kept as they are written, and read as they are kept


class Pause(Exception):
    """Raised by a hook that has done its work, to stop a program there; `Machine.go` goes on behind it."""


class Machine:
    def __init__(self, stack=0x801FFF00):
        self.b = bytearray(RAM + 0x400); v = memoryview(self.b); self.h, self.w = v.cast('H'), v.cast('I')
        assert struct.pack('=I', 1) == b'\1\0\0\0', 'needs a little-endian computer'
        self.r = [0] * 32; self.hi = self.lo = 0; self.stack = stack; self.hooks, self._blocks, self._made, self.steps = {}, {}, {}, 0; self.gte = Gte(); self.cop0 = [0] * 32

    # -- memory ---------------------------------------------------------------------------------------
    def at(self, a):
        """Index of an address in `b`: memory (three views of it) or the scratchpad behind it."""
        p = a & 0x1FFFFFFF
        if p < 0x800000: return p & 0x1FFFFF
        if 0x1F800000 <= p < 0x1F800400: return RAM + (p & 0x3FF)
        raise Refused('address %08X' % a)

    def write(self, address, b): p = self.at(address); self.b[p:p + len(b)] = b
    def load(self, address, b): self.write(address, b); self.forget(address, len(b))  # a program: blocks made from what stood there go
    def forget(self, address=None, n=0):
        if address is None: self._blocks.clear(); return
        a = address & 0x1FFFFF
        for p in [p for p in self._blocks if a - 804 < (p & 0x1FFFFF) < a + n]: del self._blocks[p]

    def bytes(self, address, n): p = self.at(address); return bytes(self.b[p:p + n])
    def io(self, address, size, value=None): raise Refused('%s of %d bytes at %08X' % ('read' if value is None else 'write', size, address))

    def _get(self, a, n):
        try: p = self.at(a)
        except Refused: return self.io(a, n)
        if p % n: raise Refused('uneven address %08X' % a)
        return int.from_bytes(self.b[p:p + n], 'little')

    def _put(self, a, n, v):
        try: p = self.at(a)
        except Refused: return self.io(a, n, v & (1 << 8 * n) - 1)
        if p % n: raise Refused('uneven address %08X' % a)
        self.b[p:p + n] = (v & (1 << 8 * n) - 1).to_bytes(n, 'little')

    def _left(self, a, old, right):
        """LWL and LWR: the bytes of the word around `a` go over those of `old`."""
        w = self._get(a & ~3 & M, 4); k = 8 * (a & 3)
        if right: return old & ~(M >> k) & M | w >> k
        return old & (0xFFFFFF >> k) | w << (24 - k) & M

    def _store_part(self, a, v, right):
        w = self._get(a & ~3 & M, 4); k = 8 * (a & 3)
        self._put(a & ~3 & M, 4, w & ~(M << k) & M | v << k & M if right else w & ~(M >> (24 - k)) & M | v >> (24 - k))

    # -- running --------------------------------------------------------------------------------------
    def call(self, address, *args, limit=20_000_000):
        """Run a routine to its end; arguments as the compiler passes them. Gives v0."""
        r = self.r; r[29] = self.stack - 0x40; r[31] = END
        for i, a in enumerate(args):
            if i < 4: r[4 + i] = a & M
            else: self._put(r[29] + 4 * i, 4, a)
        return self._run(address & M, limit)

    def go(self, limit=20_000_000):
        """Goes on where a hook said Pause."""
        return self._run(self.pc, limit)

    def _run(self, pc, limit):
        r = self.r; end = self.steps + limit; blocks, hooks = self._blocks, self.hooks
        while pc != END:
            if pc in hooks:
                try: r[2] = (hooks[pc](self) or 0) & M
                except Pause: self.pc = r[31]; raise
                pc = r[31]; continue
            f = blocks.get(pc) or self._translate(pc)
            pc = f(r)
            if self.steps > end: raise Refused('no end after %d steps, at %08X' % (limit, pc))
        return r[2]

    def state(self):
        """All that the processor and its memory hold, to come back to with `restore`."""
        g = self.gte; return bytes(self.b), list(self.r), self.hi, self.lo, self.stack, getattr(self, 'pc', None), list(self.cop0), list(g.d), list(g.c), g.flag

    def restore(self, s):
        self._blocks.clear()                                                                                # what still stands is found again by its words
        self.b[:] = s[0]; self.r[:] = s[1]; self.hi, self.lo, self.stack, self.pc = s[2:6]; self.cop0[:] = s[6]; g = self.gte; g.d[:], g.c[:], g.flag = s[7], s[8], s[9]; g._k = None

    # -- translating ----------------------------------------------------------------------------------
    def _translate(self, start):
        """One block: up to a jump and the instruction behind it, or 200 instructions."""
        for code, f in self._made.get(start, ()):                                                         # the same words were there before
            if self.b[start & 0x1FFFFF:(start & 0x1FFFFF) + len(code)] == code: self._blocks[start] = f; return f
        out, pc, n = [], start, 0
        while True:
            w = self._get(pc, 4); line, jump = self._one(w, pc); n += 1
            if jump is None:
                if line: out.append(line)
                pc = pc + 4 & M
                if n == 200 or pc in self.hooks: out.append('return %d' % pc); break
                continue
            next_, more = self._one(self._get(pc + 4, 4), pc + 4)
            if more is not None: raise Refused('a jump behind a jump at %08X' % pc)
            out.append(jump); n += 1
            if line: out.append(line)
            if next_: out.append(next_)
            out.append('return t'); break
        source = 'def f(r):\n m.steps += %d\n%s' % (n, ''.join(' %s\n' % x for part in out for x in part.split('\n'))); space = {'m': self, 'G': self._get, 'P': self._put, 'b': self.b, 'h': self.h, 'w': self.w, 'S': signed, 'M': M}
        exec(source, space); f = self._blocks[start] = space['f']; self._made.setdefault(start, []).append((bytes(self.b[start & 0x1FFFFF:(start & 0x1FFFFF) + 4 * n]), f)); return f

    def _one(self, w, pc):
        """(Python for the instruction, Python that sets t when it is a jump)."""
        op, s, t, d, k, fn = w >> 26, w >> 21 & 31, w >> 16 & 31, w >> 11 & 31, w >> 6 & 31, w & 63
        u = w & 0xFFFF; i = (u ^ 0x8000) - 0x8000; R = 'r[%d]' % s if s else '0'; T = 'r[%d]' % t if t else '0'; there = pc + 4 + 4 * i & M
        def to(x, what): return 'r[%d] = %s' % (x, what) if x else ''
        def branch(when): return 't = %d if %s else %d' % (there, when, pc + 8 & M)
        link = 'r[31] = %d' % (pc + 8 & M)
        if op == 0:
            if fn == 0: return to(d, '%s << %d & M' % (T, k)), None
            if fn == 2: return to(d, '%s >> %d' % (T, k)), None
            if fn == 3: return to(d, 'S(%s) >> %d & M' % (T, k)), None
            if fn == 4: return to(d, '%s << (%s & 31) & M' % (T, R)), None
            if fn == 6: return to(d, '%s >> (%s & 31)' % (T, R)), None
            if fn == 7: return to(d, 'S(%s) >> (%s & 31) & M' % (T, R)), None
            if fn == 8: return '', 't = ' + R
            if fn == 9: return to(d, str(pc + 8 & M)), 't = ' + R
            if fn == 16: return to(d, 'm.hi'), None
            if fn == 17: return 'm.hi = ' + R, None
            if fn == 18: return to(d, 'm.lo'), None
            if fn == 19: return 'm.lo = ' + R, None
            if fn in (24, 25): x = 'S(%s) * S(%s)' if fn == 24 else '%s * %s'; return 'x = ' + x % (R, T) + '\nm.hi = x >> 32 & M\nm.lo = x & M', None
            if fn == 26: return ('x, y = S(%s), S(%s)\nif y == 0: m.lo, m.hi = (1 if x < 0 else M), x & M\nelse:\n q = abs(x) // abs(y)\n if (x < 0) != (y < 0): q = -q\n m.lo, m.hi = q & M, x - q * y & M' % (R, T)), None
            if fn == 27: return 'x, y = %s, %s\nm.lo, m.hi = (x // y, x %% y) if y else (M, x)' % (R, T), None
            if fn in (32, 33): return to(d, '%s + %s & M' % (R, T)), None
            if fn in (34, 35): return to(d, '%s - %s & M' % (R, T)), None
            if fn == 36: return to(d, '%s & %s' % (R, T)), None
            if fn == 37: return to(d, '%s | %s' % (R, T)), None
            if fn == 38: return to(d, '%s ^ %s' % (R, T)), None
            if fn == 39: return to(d, '~(%s | %s) & M' % (R, T)), None
            if fn == 42: return to(d, 'int(S(%s) < S(%s))' % (R, T)), None
            if fn == 43: return to(d, 'int(%s < %s)' % (R, T)), None
        if op == 1 and t in (0, 1, 16, 17):
            return (link if t > 15 else ''), branch('S(%s) %s 0' % (R, '>=' if t & 1 else '<'))
        if op in (2, 3): return (link if op == 3 else ''), 't = %d' % (pc + 4 & 0xF0000000 | (w & 0x3FFFFFF) << 2)
        if op == 4: return '', branch('%s == %s' % (R, T))
        if op == 5: return '', branch('%s != %s' % (R, T))
        if op == 6: return '', branch('S(%s) <= 0' % R)
        if op == 7: return '', branch('S(%s) > 0' % R)
        if op in (8, 9): return to(t, '%s + %d & M' % (R, i)), None
        if op == 10: return to(t, 'int(S(%s) < %d)' % (R, i)), None
        if op == 11: return to(t, 'int(%s < %d)' % (R, i & M)), None
        if op == 12: return to(t, '%s & %d' % (R, u)), None
        if op == 13: return to(t, '%s | %d' % (R, u)), None
        if op == 14: return to(t, '%s ^ %d' % (R, u)), None
        if op == 15: return to(t, str(u << 16)), None
        if op == 16 and s in (0, 4): return (to(t, 'm.cop0[%d]' % d) if s == 0 else 'm.cop0[%d] = %s' % (d, T)), None
        if op == 18 and w >> 25 & 1: return 'm.gte.do(%d)' % w, None
        if op == 18 and s == 0 and d in PLAIN_OUT: return to(t, 'm.gte.d[%d]' % d), None
        if op == 18 and s == 4 and d in PLAIN_IN: return 'm.gte.d[%d] = %s' % (d, T), None
        if op == 18 and s in (0, 2): return to(t, 'm.gte.%s(%d)' % ('look' if s else 'read', d)), None
        if op == 18 and s in (4, 6): return 'm.gte.%s(%d, %s)' % ('control' if s & 2 else 'write', d, T), None
        a = 'a = %s + %d & M\n' % (R, i); x = t or 32                       # a load into register 0 still reads
        def load(plain, size, sign):
            fast = {1: 'b[a & 0x1FFFFF]', 2: 'h[(a & 0x1FFFFF) >> 1]', 4: 'w[(a & 0x1FFFFF) >> 2]'}[size]; odd = '' if size == 1 else ' and not a & %d' % (size - 1)
            v = 'v = %s if not a & 0x1F800000%s else G(a, %d)\n' % (fast, odd, size)
            return a + v + (to(t, '(v ^ %d) - %d & M' % (sign, sign)) if sign else to(t, 'v') or 'pass')
        def store(size):
            fast = {1: 'b[a & 0x1FFFFF] = v & 255', 2: 'h[(a & 0x1FFFFF) >> 1] = v & 65535', 4: 'w[(a & 0x1FFFFF) >> 2] = v'}[size]; odd = '' if size == 1 else ' and not a & %d' % (size - 1)
            return a + 'v = %s\nif not a & 0x1F800000%s: %s\nelse: P(a, %d, v)' % (T, odd, fast, size)
        if op == 32: return load('', 1, 0x80), None
        if op == 33: return load('', 2, 0x8000), None
        if op == 35: return load('', 4, 0), None
        if op == 36: return load('', 1, 0), None
        if op == 37: return load('', 2, 0), None
        if op in (34, 38): return a + (to(t, 'm._left(a, %s, %s)' % (T, op == 38)) or 'pass'), None
        if op == 40: return store(1), None
        if op == 41: return store(2), None
        if op == 43: return store(4), None
        if op == 50: return a + ('m.gte.d[%d] = G(a, 4)' if t in PLAIN_IN else 'm.gte.write(%d, G(a, 4))') % t, None
        if op == 58: return a + ('P(a, 4, m.gte.d[%d])' if t in PLAIN_OUT else 'P(a, 4, m.gte.read(%d))') % t, None
        if op in (42, 46): return a + 'm._store_part(a, %s, %s)' % (T, op == 46), None
        raise Refused('instruction %08X at %08X' % (w, pc))


def test():
    """Small programs with known results; False if one differs."""
    def run(words, **regs):
        m = Machine(); m.load(0x80010000, struct.pack('<%dI' % (len(words) + 2), *words, 0x03E00008, 0))                 # jr ra; nop
        for k, v in regs.items(): m.r[int(k[1:])] = v & M
        m.call(0x80010000); return m
    r3 = lambda fn, s=8, t=9, d=2, k=0: s << 21 | t << 16 | d << 11 | k << 6 | fn; im = lambda op, v, s=8, t=2: op << 26 | s << 21 | t << 16 | v & 0xFFFF; ok = True
    def same(name, got, want):
        nonlocal ok
        if got != want: ok = False; print('BAD ', name, hex(got), hex(want))
    a, c = 0xFFFFFFF0, 0x00000013
    for name, w, want in (('addu', r3(33), 3), ('subu', r3(35), a - c), ('and', r3(36), a & c), ('or', r3(37), a | c), ('xor', r3(38), a ^ c), ('nor', r3(39), ~(a | c) & M), ('slt', r3(42), 1), ('sltu', r3(43), 0),
                          ('sll', r3(0, k=4), c << 4), ('srl', r3(2, t=8, k=4), a >> 4), ('sra', r3(3, t=8, k=4), 0xFFFFFFFF), ('sllv', r3(4, s=9, t=9), c << 19 & M), ('srlv', r3(6, s=9, t=8), a >> 19), ('srav', r3(7, s=9, t=8), M),
                          ('addiu', im(9, -1), a - 1), ('slti', im(10, -15), 1), ('sltiu', im(11, -15), 1), ('andi', im(12, 0xFF), 0xF0), ('ori', im(13, 0xF), M), ('xori', im(14, 0xFFFF), 0xFFFF000F), ('lui', im(15, 0x8001), 0x80010000)):
        same(name, run([w], r8=a, r9=c).r[2], want)
    for x, y in ((-7, 2), (7, -2), (-7, -2), (7, 0), (-7, 0), (100, 9)):
        m = run([r3(26, d=0), r3(18), r3(16, d=3)], r8=x, r9=y); q = int(x / y) if y else (1 if x < 0 else -1); same('div %d %d' % (x, y), m.r[2], q & M); same('rest', m.r[3], x - (q * y if y else 0) & M)
    m = run([r3(24, d=0), r3(18), r3(16, d=3)], r8=-3, r9=5); same('mult', m.r[3] << 32 | m.r[2], -15 & (1 << 64) - 1); m = run([r3(25, d=0), r3(16)], r8=-3, r9=5); same('multu', m.r[2], 4)
    p = 0x80020000; m = run([im(43, 0, t=9), im(32, 3), im(36, 3, t=3), im(33, 2, t=4), im(37, 0, t=5), im(41, 6, t=9), im(40, 5, t=9), im(35, 4, t=6)], r8=p, r9=0x8182F384)
    for k, v in ((2, 0xFFFFFF81), (3, 0x81), (4, 0xFFFF8182), (5, 0xF384), (6, 0xF3848400)): same('load %d' % k, m.r[k], v)
    for k in range(4):                                                                                                  # an uneven word is put and fetched whole
        m = run([im(42, k + 3, t=9), im(46, k, t=9), im(34, k + 3), im(38, k)], r8=p, r9=0x12345678); same('uneven %d' % k, m.r[2], 0x12345678); same('its bytes', int.from_bytes(m.bytes(p + k, 4), 'little'), 0x12345678)
    m = run([im(9, 0, s=0), im(9, 1, s=2), im(5, -2, s=2, t=9), 0], r9=10); same('loop', m.r[2], 10)                      # bne back to the addiu
    m = run([im(9, 5, s=0), im(1, 2, s=9, t=0), im(9, 6, s=0), im(9, 7, s=0), 0], r9=-1); same('the instruction behind a jump', m.r[2], 6)
    m = run([im(43, 0, t=9), im(50, 0, t=12), 18 << 26 | 4 << 21 | 10 << 16 | 13 << 11, 18 << 26 | 4 << 21 | 11 << 16 | 14 << 11, 0x4B400006, im(18, 24 << 11, s=0), im(58, 4, t=12), im(18, 5 << 11, s=6, t=9), im(18, 5 << 11, s=2, t=3)], r8=p, r9=0, r10=10, r11=10 << 16)
    same('the geometry unit', m.r[2], 100); same('its control', m.r[3], 0); m = Machine(); m.load(0x80010000, struct.pack('<5I', im(9, 0, s=31, t=16), 3 << 26 | 0x4100, im(9, 1, s=2), 16 << 21 | 8, im(9, 1, s=2)))
    def stop(m): m.r[2] = 40; raise Pause
    m.hooks[0x80010400] = stop
    try: m.call(0x80010000); same('a hook that pauses', 0, 1)
    except Pause: same('went on', m.go(), 41)
    m = Machine(); m.load(0x80010000, struct.pack('<2I', 31 << 21 | 8, im(9, 7, s=0, t=2))); k = m.state(); one = m.call(0x80010000); m.write(0x80010004, struct.pack('<I', im(9, 9, s=0, t=2))); m._blocks.clear(); two = m.call(0x80010000); m.write(0x80010004, struct.pack('<I', im(9, 7, s=0, t=2))); m.restore(k); same('a moment kept, with other code between', (one, two, m.call(0x80010000)), (7, 9, 7))
    m = Machine(); m._put(0x1F800010, 4, 5); same('scratchpad', m._get(0x9F800010, 4), 5)
    print('ok   the instructions of the bench do what they should' if ok else 'BAD  see above'); return ok


if __name__ == '__main__':
    sys.exit(0 if test() else 1)
