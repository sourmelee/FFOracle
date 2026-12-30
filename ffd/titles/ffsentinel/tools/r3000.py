#!/usr/bin/env python3
"""A bench for the PlayStation's processor (MIPS R3000A): runs routines of a program of yours, to compare them with a description of what they do.

  from r3000 import Machine
  m = Machine(); m.load(0x80010000, program); value = m.call(0x8001786C, 0)

Blocks of instructions are turned into Python and kept, so a routine of 10,000 steps takes some milliseconds. A block that runs often is made again as a longer piece, on over jumps with a
fixed end and past branches that are not taken, with its registers in variables of their own. `m.b`, `m.h`, `m.w` are
the memory in bytes, halves and words: index = address & 1FFFFFh, half of it, a quarter of it; `m.at(address)` gives the byte index.
`m.hooks[address] = function(machine)` stands in for a routine: it gets the arguments in m.r[4:8] and returns what v0 shall hold; `GO_ON`: it has only looked, the routine runs.
`m.go()` goes on after a hook has raised Pause; `m.state()` and `m.restore(s)` keep a moment and come back to it.
`m.io(address, size, value or None)` is asked for everything outside memory and scratchpad; by itself it refuses.

The geometry unit (cop2) is `gte.py`, there as `m.gte`. Left out: interrupts, caches, times. A value loaded from memory is there for the next instruction already; compilers
never lean on the old one. `m.load` puts a program there, `m.write` data (it keeps the blocks).
Many programs keep a pointer to their small variables in m.r[28] (gp), set by the first instructions: a routine called by itself needs it.

  python3 -B tools/r3000.py            # its own test: every instruction against its meaning, no game needed
"""
import os
import re
import struct
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from gte import Gte

M = 0xFFFFFFFF
END = 0x9FFFFFF0                                # the return address of a call from outside
RAM = 0x200000


def signed(v): return (v ^ 0x80000000) - 0x80000000


class Refused(Exception): pass


NARROW = {1, 3, 5, 7, 8, 9, 10, 11, 16, 17, 18, 19}      # those that are read with 16 bits, the first with their sign
PLAIN_IN, PLAIN_OUT = set(range(32)) - {15, 28, 29, 31}, {0, 2, 4, 6, 12, 13, 14, 20, 21, 22, 23, 24, 25, 26, 27, 30}      # registers of the geometry unit that are kept as they are written, and read as they are kept


class Pause(Exception):
    """Raised by a hook that has done its work, to stop a program there; `Machine.go` goes on behind it."""


GO_ON = object()                                                                                            # what a hook returns that has only looked: the routine itself runs


class Hooks(dict):
    """address -> function. A new address ends every piece that runs over it; an address that was hooked once is never run over again."""
    def __init__(self, machine): super().__init__(); self.machine = machine; self.known = set()

    def __setitem__(self, a, f):
        if a not in self:
            m = self.machine
            if a in self.known: m._blocks.pop(a, None)
            else:
                over = lambda s, e: s <= (a & 0x1FFFFF) < e; self.known.add(a); m._drop(over)
                for start, made in m._made.items(): made[:] = [x for x in made if not any(over(s, s + len(code)) for s, code in x[0])]
        super().__setitem__(a, f)

    def update(self, *others, **_no):
        for o in others:
            for a, f in dict(o).items(): self[a] = f

    def setdefault(self, a, f=None):
        if a not in self: self[a] = f
        return self[a]


HOT = 40                                        # a block that has run so often is made again as a longer piece
LONG = 160                                      # instructions of such a piece


class Access:
    """A load or store in a longer piece: the instruction by its parts, and the lines that look at the address themselves."""
    def __init__(self, line, op, base, turn, reg, off, size): self.line, self.op, self.base, self.turn, self.reg, self.off, self.size = line, op, base, turn, reg, off, size
    def plain(self): return self.line.split('\n')

    def short(self):
        """With the place of its base known."""
        o, k = self.off, self.base; at = 'w[q%d%s]' % (k, ' + %d' % (o >> 2) if o else '') if self.size == 4 else ('h[p%d%s >> 1]' if self.size == 2 else 'b[p%d%s]') % (k, ' + %d' % o if o else ''); T = 'r[%d]' % self.reg if self.reg else '0'
        if self.op == 50: return 'd[%d] = %s' % (self.reg, at)
        if self.op == 58: return '%s = d[%d]' % (at, self.reg)
        if self.op > 39: return '%s = %s%s' % (at, T, '' if self.size == 4 or not self.reg else ' & %d' % (255 if self.size == 1 else 65535))
        sign = {32: 0x80, 33: 0x8000}.get(self.op); return '%s = %s' % (T, '(%s ^ %d) - %d & M' % (at, sign, sign) if sign else at)


class Base(tuple):
    """Where a longer piece looks at the address in a register: the least and the greatest place asked for from it, the bits that must not be set."""
    def __new__(cls, reg, low, high, odd, at, steps): x = super().__new__(cls, (reg, low, high, odd)); x.at, x.steps = at, steps; return x

    def look(self):
        k, low, high, odd = self; r = 'r%d' % k
        return ['p%d = %s & 0x1FFFFF' % (k, r), 'if %s & %d or not %d <= p%d <= %d:' % (r, 0x1F800000 | odd, -low, k, RAM - high),
                ' if %s & %d == 0x1F800000 and %d <= %s & 0x3FF <= %d: p%d = %s & 0x3FF | 0x200000' % (r, 0x1FFFFC00 | odd, -low, r, 0x400 - high, k, r), ' else:', None, *(['q%d = p%d >> 2' % (k, k)] if odd == 3 else [])]


class Machine:
    def __init__(self, stack=0x801FFF00):
        self.b = bytearray(RAM + 0x400); v = memoryview(self.b); self.h, self.w = v.cast('H'), v.cast('I')
        assert struct.pack('=I', 1) == b'\1\0\0\0', 'needs a little-endian computer'
        self.r = [0] * 32; self.hi = self.lo = 0; self.stack = stack; self._blocks, self._made, self._where, self._ways, self._plains, self.steps = {}, {}, {}, {}, {}, 0; self.hooks = Hooks(self); self.gte = Gte(); self.cop0 = [0] * 32
        self._space = {'m': self, 'G': self._get, 'P': self._put, 'b': self.b, 'h': self.h, 'w': self.w, 'd': self.gte.d, 'c': self.gte.c, 'g': self.gte, 'M': M, 'again': self._again, 'plain': self._plain}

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
        a = address & 0x1FFFFF; self._drop(lambda s, e: s < a + n and a < e)

    def _drop(self, over):
        """The blocks go that have a part (from s to before e) of which `over` is true."""
        blocks, where = self._blocks, self._where
        for p in [p for p, f in blocks.items() if any(over(s, e) for s, e in where[f])]: del blocks[p]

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
            f = blocks.get(pc)
            if f is None:
                if pc in hooks:
                    try: v = hooks[pc](self)
                    except Pause: self.pc = r[31]; raise
                    if v is GO_ON: pc = self._plain(pc, r); continue
                    r[2] = (v or 0) & M; pc = r[31]; continue
                f = self._translate(pc)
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
    def _translate(self, start, hot=False):
        """The function for what stands at `start`. Until it is `hot`: up to a jump and the instruction behind it, or 200 instructions."""
        if not hot:
            for parts, f in self._made.get(start, ()):                                                    # the same words were there before
                if all(self.b[s:s + len(code)] == code for s, code in parts): self._blocks[start] = f; return f
        source, parts = self._piece(start) if hot else self._block(start); space = {}
        self._space.update(self.gte.quick); exec(source.replace('& M', '& 0xFFFFFFFF'), self._space, space); f = space['f']; made = self._made.setdefault(start, []); parts = [(s & 0x1FFFFF, bytes(self.b[s & 0x1FFFFF:(s & 0x1FFFFF) + 4 * n])) for s, n in parts]; self._where[f] = [(s, s + len(code)) for s, code in parts]
        if hot: made[:] = [x for x in made if x[1] is not self._blocks.get(start)]; made.insert(0, (parts, f))
        else: made.append((parts, f))
        self._blocks[start] = f; return f

    def _again(self, start, r): return self._translate(start, True)(r)

    def _block(self, start, counted=True):
        """(source, the parts of memory it was made from) of one plain block; `counted`: it asks for a longer piece when it is hot."""
        out, pc, n, count = ['n[0] += 1\nif n[0] > %d: return again(%d, r)' % (HOT, start)] if counted else [], start, 0, 0
        while True:
            line, jump = self._one(self._get(pc, 4), pc); n += 1
            if jump is None:
                if line: out.append(line)
                pc = pc + 4 & M
                if n == 200 or pc in self.hooks: out.append('return %d' % pc); break
                continue
            what, there = jump; next_, more = self._one(self._get(pc + 4, 4), pc + 4)
            if more is not None: raise Refused('a jump behind a jump at %08X' % pc)
            if what != 'go': out.append('t = ' + what)
            n += 1; out += [x for x in (line, next_) if x]
            if what == 'go' or there is None: out.append('return %d' % there if what == 'go' else 'return t'); break
            count = self._ways[pc] = [0, 0] if counted or pc not in self._ways else self._ways[pc]; out.append('if t: n[1] += 1; return %d\nreturn %d' % (there, pc + 8 & M)); break                  # how often it is taken: what a longer piece goes by
        return 'def f(r, n=%s, m=m, b=b, h=h, w=w, d=d, c=c, g=g):\n m.steps += %d\n%s' % ('m._ways[%d]' % pc if count else '[0]', n, ''.join(' %s\n' % x for part in out for x in part.split('\n'))), [(start, n)]

    def _plain(self, start, r):
        """Runs the plain block at `start` once: for a longer piece that meets an address it is not made for."""
        for (s, code), f in self._plains.get(start, ()):
            if self.b[s:s + len(code)] == code: return f(r)
        source, parts = self._block(start, False); space = {}; self._space.update(self.gte.quick); exec(source.replace('& M', '& 0xFFFFFFFF'), self._space, space); s, n = parts[0]; s &= 0x1FFFFF
        self._plains.setdefault(start, []).append(((s, bytes(self.b[s:s + 4 * n])), space['f'])); return space['f'](r)

    def _piece(self, start):
        """The same for a longer piece: on at the end of a jump with a fixed end, into a routine and back from it, and on the side of a branch that was taken more often; the other side is a way out. A jump back
        to the start runs in it. Registers are variables here: read at the beginning, given back at each way out. The address in a register that several loads and stores lean on is looked at once
        (`p7`: its place in `b`, `q7`: in `w`); if it is no place in memory or scratchpad, a plain block goes on from there."""
        out, parts, pc, n, known, loop, back = [], [[start, 0]], start, 0, self.hooks.known, False, None    # out: a line, a way out (indent, None or the address to go on at, steps) or an access; back: what r31 holds, if known
        turn, bases = [0] * 32, {}                                                             # how often each register was written; (register, turn) -> its accesses and where the first begins
        seen = lambda a: any(s <= a < s + 4 * k for s, k in parts)
        def put(line, x, at):
            """A line of the instruction word x, whose instruction (or the jump before it) begins at `at`."""
            if not line: return
            op, s, q = x >> 26, x >> 21 & 31, x >> 16 & 31; off = (x & 0xFFFF ^ 0x8000) - 0x8000; size = {32: 1, 36: 1, 40: 1, 33: 2, 37: 2, 41: 2, 35: 4, 43: 4, 50: 4, 58: 4}.get(op)
            if size and s and s != 31 and off % size == 0 and (q or op > 39) and (op != 50 or q in PLAIN_IN) and (op != 58 or q in PLAIN_OUT):
                g = bases.setdefault((s, turn[s]), ([], at)); g[0].append((off, size)); out.append(Access(line, op, s, turn[s], q, off, size))
            else: out.extend(line.split('\n'))
            for z in re.findall(r'(?m)^ *r\[(\d+)\] = ', line): turn[int(z)] += 1
        while True:
            try: x, y = self._get(pc, 4), self._get(pc + 4, 4); line, jump = self._one(x, pc); next_, more = self._one(y, pc + 4) if jump else (None, None)
            except Refused:                                                                                 # no instruction for us, such as the stop behind a division by nothing: if it comes to that, a plain block says so
                if not n: raise
                out.append(('', pc, n)); break
            at = len(out), pc, n; n += 1; parts[-1][1] += 1
            if jump is None and line.find('r[31] = ') >= 0: back = None
            if jump is None:
                put(line, x, at); pc = pc + 4 & M
                if n >= LONG or pc in known or pc in self.hooks: out.append(('', pc, n)); break
                continue
            what, there = jump; n += 1; parts[-1][1] += 1; end = pc + 8 & M
            if more is not None: raise Refused('a jump behind a jump at %08X' % pc)
            if there is None and what == 'r[31]' and back is not None and not line: what, there = 'go', back        # home from a routine that was gone into here
            if 'r[31] = ' in line: back = end if line == 'r[31] = %d' % end else None
            if 'r[31] = ' in next_: back = None
            if what == 'go':
                put(line, 0, at); put(next_, y, at)
                if there == start: loop = True; out.append(('', 'loop', n)); break
                if n >= LONG or there in known or there in self.hooks or seen(there): out.append(('', there, n)); break
                parts.append([there, 0]); pc = there; continue
            if there is None: out.append('t = ' + what); put(line, 0, at); put(next_, y, at); out.append(('', None, n)); break
            free = not set(re.findall(r'(?m)^ *(r\[\d+\]) = ', next_ + '\n' + line)) & set(re.findall(r'r\[\d+\]', what))      # nothing behind the branch changes what it asks for
            if not free: out.append('t = ' + what)
            ways = self._ways.get(pc); stop = there != start and (self._get(end, 4) & 0xFC00003F == 13 or ways is not None and ways[1] * 2 > ways[0] and not seen(there) and there not in known) or end == start      # the way on is the branch; always so when a stop is behind it
            put(line, 0, at); put(next_, y, at); out.append(('if not (%s):' if stop else 'if %s:') % (what if free else 't')); loop |= there == start; out.append((' ', 'loop' if start in (end, there) and (end == start or not stop) else end if stop else there, n)); loop |= end == start
            pc = end
            if stop:
                if there in known or there in self.hooks or seen(there): out.append(('', there, n)); break
                parts.append([there, 0]); pc = there; continue
            if n >= LONG or pc in known or pc in self.hooks or seen(pc): out.append(('', pc, n)); break
        once = {k for k, (a, _at) in bases.items() if len(a) < 2}
        for (s, k), (a, (i, at, steps)) in sorted(bases.items(), key=lambda q: -q[1][1][0]):
            if (s, k) not in once: out.insert(i, Base(s, min(0, min(o for o, _z in a)), max(0, max(o + z for o, z in a)), max(z for _o, z in a) - 1, at, steps))
        flat = []
        for x in out: flat += (x.plain() if (x.base, x.turn) in once else [x.short()]) if isinstance(x, Access) else [x]
        put_, need, given = set(), set(), []                                                                # registers written so far; read before they were written; written before each way out
        for x in flat:
            if isinstance(x, tuple):
                given.append(sorted(put_))
                if isinstance(x, Base) and x[0] not in put_: need.add(x[0])
                continue
            w = re.match(r' *r\[(\d+)\] = ', x); need |= {int(q) for q in re.findall(r'\br\[(\d+)\]', x[w.end():] if w else x)} - put_
            if w: (need if x[0] == ' ' and int(w.group(1)) not in put_ else put_).add(int(w.group(1))); put_.add(int(w.group(1)))
        if loop: need |= put_; given = [sorted(put_)] * len(given)
        given = iter(given); inner = ' ' if loop else ''; text = ['def f(r, m=m, b=b, h=h, w=w, d=d, c=c, g=g):'] + [' r%d = r[%d]' % (q, q) for q in sorted(need)] + ([' n = 0', ' while 1:'] if loop else [])
        for x in flat:
            if not isinstance(x, tuple): text.append(' ' + inner + re.sub(r'\br\[(\d+)\]', r'r\1', x)); continue
            look = x.look() if isinstance(x, Base) else None; indent, there, k = ('  ', 'plain(%d, r)' % x.at, x.steps) if look else x
            if look: i = look.index(None); text += [' ' + inner + y for y in look[:i]]
            home = '; '.join('r[%d] = r%d' % (q, q) for q in next(given)); count = 'm.steps += %s%d' % ('n + ' if loop else '', k)
            if there == 'loop':
                text += [' ' + inner + indent + y for y in ('n += %d' % k, 'if n < 100000: continue', *([home] if home else []), 'm.steps += n; return %d' % start)]; continue
            text.append(' ' + inner + indent + '%s%s; return %s' % (home + '; ' if home else '', count, 't' if there is None else there))
            if look: text += [' ' + inner + y for y in look[i + 1:]]
        return '\n'.join(text) + '\n', [tuple(p) for p in parts]

    def _one(self, w, pc):
        """(Python for the instruction, None or what it jumps by: ('go', address), (Python for the address, None) or (Python for the question, address when it is true)). `H` below turns a word round its sign: a, b compare
        as numbers with a sign when a ^ H, b ^ H compare without."""
        op, s, t, d, k, fn = w >> 26, w >> 21 & 31, w >> 16 & 31, w >> 11 & 31, w >> 6 & 31, w & 63
        u = w & 0xFFFF; i = (u ^ 0x8000) - 0x8000; R = 'r[%d]' % s if s else '0'; T = 'r[%d]' % t if t else '0'; there = pc + 4 + 4 * i & M
        def to(x, what): return 'r[%d] = %s' % (x, what) if x else ''
        H = '0x80000000'; S = lambda x: '(%s ^ %s) - %s' % (x, H, H) if x != '0' else '0'; yes = lambda q: '1 if %s else 0' % q
        def branch(when): return when, there
        link = 'r[31] = %d' % (pc + 8 & M)
        if op == 0:
            if fn == 0: return to(d, '%s << %d & M' % (T, k)), None
            if fn == 2: return to(d, '%s >> %d' % (T, k)), None
            if fn == 3: return to(d, '(%s) >> %d & M' % (S(T), k)), None
            if fn == 4: return to(d, '%s << (%s & 31) & M' % (T, R)), None
            if fn == 6: return to(d, '%s >> (%s & 31)' % (T, R)), None
            if fn == 7: return to(d, '(%s) >> (%s & 31) & M' % (S(T), R)), None
            if fn == 8: return '', (R, None)
            if fn == 9: return to(d, str(pc + 8 & M)), (R, None)
            if fn == 16: return to(d, 'm.hi'), None
            if fn == 17: return 'm.hi = ' + R, None
            if fn == 18: return to(d, 'm.lo'), None
            if fn == 19: return 'm.lo = ' + R, None
            if fn in (24, 25): return 'x = ' + ('(%s) * (%s)' % (S(R), S(T)) if fn == 24 else '%s * %s' % (R, T)) + '\nm.hi = x >> 32 & M\nm.lo = x & M', None
            if fn == 26: return ('x = %s\ny = %s\nif y == 0: m.lo, m.hi = (1 if x < 0 else M), x & M\nelse:\n q = abs(x) // abs(y)\n if (x < 0) != (y < 0): q = -q\n m.lo, m.hi = q & M, x - q * y & M' % (S(R), S(T))), None
            if fn == 27: return 'x, y = %s, %s\nm.lo, m.hi = (x // y, x %% y) if y else (M, x)' % (R, T), None
            if fn in (32, 33): return to(d, '%s + %s & M' % (R, T)), None
            if fn in (34, 35): return to(d, '%s - %s & M' % (R, T)), None
            if fn == 36: return to(d, '%s & %s' % (R, T)), None
            if fn == 37: return to(d, '%s | %s' % (R, T)), None
            if fn == 38: return to(d, '%s ^ %s' % (R, T)), None
            if fn == 39: return to(d, '~(%s | %s) & M' % (R, T)), None
            if fn == 42: return to(d, yes('(%s ^ %s) < (%s ^ %s)' % (R, H, T, H))), None
            if fn == 43: return to(d, yes('%s < %s' % (R, T))), None
        if op == 1 and t in (0, 1, 16, 17):
            return (link if t > 15 else ''), branch('%s %s %s' % (R, '<' if t & 1 else '>=', H))
        if op in (2, 3): return (link if op == 3 else ''), ('go', pc + 4 & 0xF0000000 | (w & 0x3FFFFFF) << 2)
        if op == 4: return '', ('go', there) if s == t else branch('%s == %s' % (R, T))
        if op == 5: return '', branch('%s != %s' % (R, T))
        if op == 6: return '', branch('not 0 < %s < %s' % (R, H))
        if op == 7: return '', branch('0 < %s < %s' % (R, H))
        if op in (8, 9): return to(t, '%s + %d & M' % (R, i)), None
        if op == 10: return to(t, yes('(%s ^ %s) < %d' % (R, H, i + 0x80000000))), None
        if op == 11: return to(t, yes('%s < %d' % (R, i & M))), None
        if op == 12: return to(t, '%s & %d' % (R, u)), None
        if op == 13: return to(t, '%s | %d' % (R, u)), None
        if op == 14: return to(t, '%s ^ %d' % (R, u)), None
        if op == 15: return to(t, str(u << 16)), None
        if op == 16 and s in (0, 4): return (to(t, 'm.cop0[%d]' % d) if s == 0 else 'm.cop0[%d] = %s' % (d, T)), None
        if op == 18 and w >> 25 & 1: return self.gte.code(w), None
        if op == 18 and s == 0 and d in PLAIN_OUT: return to(t, 'd[%d]' % d), None
        if op == 18 and s == 4 and d in PLAIN_IN: return 'd[%d] = %s' % (d, T), None
        if op == 18 and s == 0 and d in NARROW: return to(t, '((d[%d] & 0xFFFF) ^ 0x8000) - 0x8000 & M' % d if d < 16 else 'd[%d] & 0xFFFF' % d), None
        if op == 18 and s in (0, 2): return to(t, 'm.gte.%s(%d)' % ('look' if s else 'read', d)), None
        if op == 18 and s == 6 and d != 31: return 'c[%d] = %s%s' % (d, T, '\ng._k = None' if d < 8 or 23 < d < 29 else ''), None
        if op == 18 and s in (4, 6): return 'm.gte.%s(%d, %s)' % ('control' if s & 2 else 'write', d, T), None
        a = 'a = %s + %d & M\n' % (R, i); x = t or 32                       # a load into register 0 still reads
        def load(plain, size, sign, into=None):
            at = {1: 'b[%s]', 2: 'h[(%s) >> 1]', 4: 'w[(%s) >> 2]'}[size]; odd = size - 1
            v = 'v = %s if not a & %d else %s if a & %d == 0x1F800000 else G(a, %d)\n' % (at % 'a & 0x1FFFFF', 0x1F800000 | odd, at % 'a & 0x3FF | 0x200000', 0x1FFFFC00 | odd, size)
            return a + v + (into or (to(t, '(v ^ %d) - %d & M' % (sign, sign) if sign else 'v') or 'pass'))
        def store(size, v=None):
            at, cut = {1: ('b[%s]', ' & 255'), 2: ('h[(%s) >> 1]', ' & 65535'), 4: ('w[(%s) >> 2]', '')}[size]; odd = size - 1; v = v or T
            return a + 'v = %s%s\nif not a & %d: %s = v\nelif a & %d == 0x1F800000: %s = v\nelse: P(a, %d, v)' % (v if v[0] == 'r' or v == '0' or not cut else '(%s)' % v, cut if v != '0' else '', 0x1F800000 | odd, at % 'a & 0x1FFFFF', 0x1FFFFC00 | odd, at % 'a & 0x3FF | 0x200000', size)
        if op == 32: return load('', 1, 0x80), None
        if op == 33: return load('', 2, 0x8000), None
        if op == 35: return load('', 4, 0), None
        if op == 36: return load('', 1, 0), None
        if op == 37: return load('', 2, 0), None
        if op in (34, 38): return a + (to(t, 'm._left(a, %s, %s)' % (T, op == 38)) or 'pass'), None
        if op == 40: return store(1), None
        if op == 41: return store(2), None
        if op == 43: return store(4), None
        if op == 50: return a + load('', 4, 0, 'd[%d] = v' % t if t in PLAIN_IN else 'm.gte.write(%d, v)' % t)[len(a):], None
        if op == 58: return store(4, ('d[%d]' if t in PLAIN_OUT else 'm.gte.read(%d)') % t), None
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
