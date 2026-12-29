#!/usr/bin/env python3
"""Runs one routine of a Steam Pixel Remaster as the processor would, with a world of our own making around it: the routine's own code
decides, everything it asks of the rest of the game is answered here. Page: docs/games/pr-rules.md.

  python3 -B tools/pr_oracle.py GAME_FOLDER --calls Last.Battle.CalcExecuteFF1::PhysicalExecution   what the routine asks for, in order, with nothing answered
  python3 -B tools/pr_oracle.py GAME_FOLDER --check                                                  the rules of this game against its program (tools/pr_rules.py)

What is real: the code of the routine, of the routines named as ``own`` and of bodies of a few bytes (a getter, an empty constructor); the
places of fields; the tables of replaceable methods. What is ours: objects (a class and the fields we set), lists, texts, chance, and every
call out of the routine, answered by name. A call that nobody answers stops the run with its name: nothing is guessed.

Needs the Unicorn processor emulator (``pip install unicorn``), the one thing here beyond the standard library (owner's decision,
2026-12-25). Read-only; the program is never started, changed or copied."""
import argparse, bisect, os, re, struct, sys, zlib

sys.dont_write_bytecode = True
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pr_program  # noqa: E402

PAGE = 0x4000
CLASSES, STATICS, SLOTS, HEAP, STACK, STUBS = 0x100000000000, 0x200000000000, 0x300000000000, 0x400000000000, 0x500000000000, 0x600000000000
HEAP_SIZE, STACK_SIZE = 0x2000000, 0x100000
TABLE = 0x130                                                         # where a class keeps its replaceable methods: 16 bytes each, address then record
NATIVE = object()                                                     # a handler's answer: run the real code after all
RUNTIME = {0x869285AA: 'power of two reals', 0x8FDECEB1: 'what is left of a real after dividing', 0x080B88B7: 'a look into an array', 0xB64E1731: 'the place of a number in an array', 0xA34276B2: 'a number put into an array', 0x3CDB6FF6: 'the check of what goes into an array', 0xCCC6530B: 'the check of what goes into an array'}                              # routines of the C library, which have no name: CRC-32 of their first 18 bytes. The reals run as they are


class Stop(Exception):
    """The run could not go on; the text says what was asked."""


def signed(v): v &= 0xFFFFFFFF; return v - (1 << 32) if v >> 31 else v


class Thing:
    """An object of ours: its address, its class, and what we know of it."""
    def __init__(self, world, at, kind, facts): self.world, self.at, self.kind, self.facts = world, at, kind, facts
    def __index__(self): return self.at
    def __repr__(self): return '<%s %x>' % (self.kind, self.at)


class World:
    def __init__(self, folder, own=(), limit=4_000_000):
        from unicorn import Uc, UC_ARCH_X86, UC_MODE_64, UC_HOOK_BLOCK, UC_HOOK_MEM_UNMAPPED, x86_const as X
        self.P = P = pr_program.Program(folder); self.X = X; self.uc = uc = Uc(UC_ARCH_X86, UC_MODE_64); self.limit = limit
        for _n, va, size, raw, rsize in P.sections:
            lo = va & ~0xFFF; uc.mem_map(lo, (va + size - lo + 0xFFF) & ~0xFFF); uc.mem_write(va, P.b[raw:raw + rsize])
        uc.mem_map(HEAP, HEAP_SIZE); uc.mem_map(STACK, STACK_SIZE); uc.mem_map(STUBS, 0x10000); uc.mem_write(STUBS, b'\xf4' * 0x10000)
        self.tags = {}                                                 # address of a page of ours -> (kind, number)
        for k, (va, (kind, i)) in enumerate(P.slots.items()):
            at = SLOTS + k * PAGE
            if kind == 'class' and P.kind(i)[0] in (0x11, 0x12): at = CLASSES + P.kind(i)[1] * PAGE
            else: self.tags[at] = (kind, i)
            uc.mem_write(va, struct.pack('<Q', at))
        self.top = HEAP; self.things = {}; self.touched = set(); self.rules = {}; self.asks = []; self.patterns = []; self.native = []; self.depth = 0; self.asked = []; self.chance = None; self.aside = 0
        self.allowed = []; self._starts = None; self.debug = False; self.trap = None; self.now = (0, 0); self.init = set(); self.steps = 0
        for name in own: self.own(name)
        uc.hook_add(UC_HOOK_BLOCK, self._block); uc.hook_add(UC_HOOK_MEM_UNMAPPED, self._missing)
        self.string = P.names.index['System.String']

    # -- memory
    def read(self, at, n):
        try: return bytes(self.uc.mem_read(at, n))
        except Exception:                                              # a page of ours that no code has asked for yet
            if not self._missing(self.uc, 0, at, n, 0, None): raise Stop(self.fault) from None
            return bytes(self.uc.mem_read(at, n))
    def write(self, at, data): self.uc.mem_write(at, data)
    def u64(self, at): return struct.unpack('<Q', self.read(at, 8))[0]
    def i32(self, at): return struct.unpack('<i', self.read(at, 4))[0]

    def room(self, n):
        at = self.top; self.top += (n + 15) & ~15
        if self.top > HEAP + HEAP_SIZE: raise Stop('the heap of the world is full')
        return at

    def reset(self):
        """Forget every object and every static field that a run wrote."""
        self.write(HEAP, bytes(self.top - HEAP)); self.top = HEAP; self.boxes = set(); self.things.clear(); self.asked.clear(); self.built = []
        for at in self.touched: self.write(at, bytes(PAGE))

    def _missing(self, uc, access, at, size, value, data):
        page = at & ~(PAGE - 1)
        try:
            if CLASSES <= at < STATICS: uc.mem_map(page, PAGE); self._class(page, (page - CLASSES) // PAGE)
            elif STATICS <= at < SLOTS: uc.mem_map(page, PAGE); self.touched.add(page)
            elif SLOTS <= at < HEAP and page in self.tags: uc.mem_map(page, PAGE); self._slot(page, *self.tags[page])
            else: self.fault = 'reads %x, which nothing of ours and nothing of the program owns' % at; return False
        except Exception as e: self.fault = 'page %x: %r' % (page, e); return False
        return True

    def _class(self, page, t):
        P = self.P; out = bytearray(PAGE); struct.pack_into('<Q', out, 0xB8, STATICS + t * PAGE); struct.pack_into('<Q', out, 0x40, page)       # a class that is no array is the class of its own items: compared when a thing is taken out of its box
        if t < len(P.names.types):
            line = []; k = t
            while k is not None: line.insert(0, CLASSES + k * PAGE); k = P.parent(k)
            out[0x128] = len(line); struct.pack_into('<Q', out, 0xC8, page + PAGE - 0x200); struct.pack_into('<%dQ' % len(line), out, PAGE - 0x200, *line)   # "is it one of these?" is asked of the class itself: its depth and its line of parents
            for k, i in enumerate(P.table(t)[:(PAGE - TABLE) // 16]): struct.pack_into('<Q', out, TABLE + 16 * k, (P.address(i) if i is not None else None) or STUBS + 16 * k)
        self.write(page, bytes(out))

    def _slot(self, page, kind, i):
        if kind == 'text': self.write(page, self._text(self.P.text(i)))
        elif kind == 'method': self.write(page, struct.pack('<Q', self.P.address(i) or 0))
        elif kind == 'class' and self.P.type_name(i) in self.P.names.index: self.write(page + 0x40, struct.pack('<Q', self.klass(self.P.type_name(i))))
        elif kind == 'class' and self.P.type_name(i) == 'string':        # the class of texts keeps one thing of its own, the empty text, which code picks up without a call
            self.write(page + 0xB8, struct.pack('<Q', page + 0x2000)); self.write(page + 0x2000, struct.pack('<Q', page + 0x2100)); self.write(page + 0x2100, self._text(''))

    def _text(self, s): raw = s.encode('utf-16-le'); return struct.pack('<QQi', CLASSES + self.string * PAGE, 0, len(s)) + raw + b'\0\0'

    # -- things of ours
    def klass(self, name): return CLASSES + self.P.names.index[name] * PAGE

    def new(self, kind, size=0x200, **facts):
        """An object of class ``kind``: every fact that is a field of the class is written at its place; all are kept for answers by name."""
        t = self.P.names.index[kind]; at = self.room(size); self.write(at, struct.pack('<Q', CLASSES + t * PAGE)); th = self.things[at] = Thing(self, at, kind, dict(facts))
        for k, v in facts.items(): self.set(th, k, v)
        return th

    def set(self, th, name, v):
        th.facts[name] = v; spot = self.P.place(self.P.names.index[th.kind], name)
        if spot is None or callable(v): return
        at, ty = spot
        if isinstance(v, float): self.write(th.at + at, struct.pack('<f', v))
        elif isinstance(v, bool) or ty == 'bool': self.write(th.at + at, bytes([bool(v)]))
        elif isinstance(v, (Thing, list, dict)) or v is None: self.write(th.at + at, struct.pack('<Q', self.pointer(v)))
        elif isinstance(v, str): self.write(th.at + at, struct.pack('<Q', self.text(v)))
        elif ty in ('long', 'ulong') or v >> 32 >= 0x1000: self.write(th.at + at, struct.pack('<q', v))      # a long number, or the address of a thing
        else: self.write(th.at + at, struct.pack('<i', v))

    def static(self, kind, place, v):
        """Write a static field of a class, by its place in the block of static fields."""
        page = STATICS + self.P.names.index[kind] * PAGE
        if page not in self.touched: self.uc.mem_map(page, PAGE); self.touched.add(page)
        self.write(page + place, struct.pack('<Q', self.pointer(v) if not isinstance(v, (int, bool)) else int(v)))

    def text(self, s): at = self.room(0x18 + 2 * len(s)); self.write(at, self._text(s)); self.things[at] = Thing(self, at, 'System.String', {'text': s}); return at

    def said(self, at):
        """The text behind an address, ours or the program's."""
        if not at: return None
        n = self.i32(at + 0x10); return self.read(at + 0x14, 2 * n).decode('utf-16-le') if 0 <= n < 4096 else None

    def list(self, items, width=8):
        """A list as the program lays it out (count at 0x18, items behind 0x10), of addresses or of numbers of four bytes."""
        n = len(items); arr = self.room(0x20 + width * max(n, 4)); self.write(arr + 0x18, struct.pack('<Q', n)); self.write(arr + 0x20, b''.join(struct.pack('<Q' if width == 8 else '<i', int(x)) for x in items))
        at = self.room(0x28); self.write(at + 0x10, struct.pack('<Qii', arr, n, 0)); self.things[at] = Thing(self, at, 'list', {'items': list(items), 'width': width}); self.things[arr] = Thing(self, arr, 'array', {'items': list(items), 'width': width}); return self.things[at]

    def laid(self, th):
        """Write a list that has changed into memory again: the program reads the count and the block of items without asking."""
        items, width = th.facts['items'], th.facts.get('width', 8); n = len(items)
        if width not in (4, 8): return 0
        arr = self.room(0x20 + width * max(n, 4)); self.write(arr + 0x18, struct.pack('<Q', n))
        self.write(arr + 0x20, b''.join(struct.pack('<f', x) if th.facts.get('real') else struct.pack('<i', signed(int(x))) if width == 4 else struct.pack('<Q', int(x) & 0xFFFFFFFFFFFFFFFF) for x in items))
        self.write(th.at + 0x10, struct.pack('<Qi', arr, n)); self.things[arr] = Thing(self, arr, 'array', {'items': items, 'width': width}); return 0

    def pointer(self, v):
        if v is None: return 0
        if isinstance(v, str): return self.text(v)
        if isinstance(v, list): return self.list(v, 4 if v and all(isinstance(x, int) for x in v) else 8).at
        if isinstance(v, dict) and any(isinstance(x, Thing) for x in v.values()): return self.wide(v.items())
        if isinstance(v, dict): th = self.list([(k & 0xFFFFFFFF) | (x & 0xFFFFFFFF) << 32 for k, x in v.items()]); th.facts['pairs'] = dict(v); return th.at   # a pair of two numbers travels as one of eight bytes
        return int(v)

    def wide(self, items): th = self.list([]); th.facts.update(items=list(items), width=16, pairs=dict(items)); return th.at

    def pair(self, x): at = self.room(16); self.write(at, struct.pack('<qQ', x[0], int(x[1]))); return at

    def items(self, at):
        th = self.things.get(at)
        if th is not None and th.facts.get('live'):                      # an array that the program made and fills without a call: it is read from memory
            n = th.facts['live']; raw = self.read(at + 0x20, n * th.facts['width'])
            return [signed(v) for v in struct.unpack('<%di' % n, raw)] if th.facts['width'] == 4 else [self.things.get(v, v) for v in struct.unpack('<%dQ' % n, raw)]
        if th is not None and th.facts.get('width') == 16 and 'pairs' in th.facts: return list(th.facts['pairs'].items())      # as it stands now: the program may have added to it
        if th is not None and th.facts.get('pairs') and all(isinstance(x, int) for p in th.facts['pairs'].items() for x in p): return [(k & 0xFFFFFFFF) | (x & 0xFFFFFFFF) << 32 for k, x in th.facts['pairs'].items()]      # the same for pairs of two numbers
        if th is not None and 'items' in th.facts: return th.facts['items']
        raise Stop('%x is no list of ours' % at)

    # -- running
    def own(self, name):
        """Let the real code of 'Class::Method' (or of every method of 'Class::*') run."""
        P = self.P; names = [n for n in P.where if n.startswith(name[:-1])] if name.endswith('*') else [name]
        for n in names:
            for i in P.find(n):
                e = P.extent(P.address(i))
                if e and e not in self.allowed: bisect.insort(self.allowed, e)
        self._first = [e[0] for e in self.allowed]

    def disown(self, name):
        """Stop the real code of 'Class::Method' from running after all: its calls are answered like any other (a part with a rule of its own)."""
        for i in self.P.find(name):
            e = self.P.extent(self.P.address(i))
            if e in self.allowed: self.allowed.remove(e)
        self._first = [e[0] for e in self.allowed]; self.now = (0, 0)

    def _block(self, uc, at, size, data):
        lo, hi = self.now
        if lo <= at < hi: return
        k = bisect.bisect_right(self._first, at) - 1
        if k >= 0 and self.allowed[k][0] <= at < self.allowed[k][1]: self.now = self.allowed[k]; return
        self.trap = at; uc.emu_stop()

    def reg(self, name, value=None):
        r = getattr(self.X, 'UC_X86_REG_' + name.upper())
        if value is None: return self.uc.reg_read(r)
        self.uc.reg_write(r, value & 0xFFFFFFFFFFFFFFFF if isinstance(value, int) else value)

    def arg(self, k):
        """The k-th whole-number argument of the call that was stopped (0 = rcx)."""
        return self.reg(('rcx', 'rdx', 'r8', 'r9')[k]) if k < 4 else self.u64(self.reg('rsp') + 0x28 + 8 * (k - 4 + self.aside))

    def real(self, k): return struct.unpack('<f', struct.pack('<I', self.reg('xmm%d' % k) & 0xFFFFFFFF))[0]

    def call(self, va, *args, floats=None, real=False):
        """Run the code at an address with whole-number arguments (and reals by position in ``floats``); the answer is rax, or xmm0 as a real."""
        uc = self.uc; saved = uc.context_save(); now, trap, target, aside = self.now, self.trap, getattr(self, 'target', []), self.aside; self.aside = 0; self.depth += 1; ret = STUBS + 0x8000 + 16 * self.depth
        try:
            sp = (self.reg('rsp') if self.depth > 1 else STACK + STACK_SIZE - 0x1000) - 0x200; sp &= ~15; sp -= 8 * max(len(args) - 4, 0) + 0x28; sp &= ~15; sp -= 8
            self.write(sp, struct.pack('<Q', ret))
            for k, a in enumerate(args):
                a = self.pointer(a) if not isinstance(a, (int, bool)) else int(a)
                if k < 4: self.reg(('rcx', 'rdx', 'r8', 'r9')[k], a)
                else: self.write(sp + 0x28 + 8 * (k - 4), struct.pack('<Q', a & 0xFFFFFFFFFFFFFFFF))
            for k, f in (floats or {}).items(): self.reg('xmm%d' % k, struct.unpack('<I', struct.pack('<f', f))[0])
            self.reg('rsp', sp); pc = va; self.now = (0, 0)
            if not self._allowed(va): raise Stop('%x is not code that may run: name it as own' % va)
            while True:
                self.trap = None; self.fault = None
                try: uc.emu_start(pc, 0, count=self.limit)
                except Exception as e: raise Stop('%s at %s: %s' % (e, self.where(self.reg('rip')), self.fault or '')) from None
                at = self.trap
                if at is None: raise Stop('no end after %d steps, at %s' % (self.limit, self.where(self.reg('rip'))))
                if at == ret: break
                sp = self.reg('rsp'); back = self.u64(sp)
                try: out = self.answer(at)
                except Stop as e:
                    if ' (while ' in str(e) or self.reg('rsp') != sp: raise
                    raise Stop('%s (while %s was answered, called from %s with %x, %x, %x)' % (e, '/'.join(self.P.who(at)[:2]) or 'a routine of the runtime', self.where(back), self.arg(0), self.arg(1), self.arg(2))) from None
                if self.debug: print('   %s%s(%x, %x, %x, %x) from %s -> %s' % ('  ' * self.depth, '/'.join(self.P.who(at)[:2]) or '%x' % (at - self.P.base), self.arg(0), self.arg(1), self.arg(2), self.arg(3), self.where(back), 'runs' if out is NATIVE else out if isinstance(out, float) else '%x' % self.pointer(out) if not isinstance(out, int) else '%x' % (out & 0xFFFFFFFFFFFFFFFF)))
                if out is NATIVE: pc = at; continue
                if isinstance(out, float): self.reg('xmm0', struct.unpack('<I', struct.pack('<f', out))[0])
                else: self.reg('rax', self.pointer(out) if not isinstance(out, (int, bool)) else int(out))
                self.reg('rsp', sp + 8); pc = back; self.now = (0, 0)
            return self.real(0) if real else self.reg('rax')
        finally:
            self.depth -= 1; uc.context_restore(saved); self.now, self.trap, self.target, self.aside = now, trap, target, aside

    def let(self, at, end=None):
        """Let the code at an address run: a whole function of the program's table, or a leaf up to the next start that is known."""
        e = self.P.extent(at) if end is None else (at, end)
        if e is None:
            if self._starts is None: self._starts = sorted(set(self.P.starts) | set(self.P.at))
            k = bisect.bisect_right(self._starts, at); e = (at, min(self._starts[k] if k < len(self._starts) else at + 256, at + 256))
        if e not in self.allowed: bisect.insort(self.allowed, e); self._first = [x[0] for x in self.allowed]
        return NATIVE

    def _hops(self, at):
        out = []
        while self.read(at, 1)[0] == 0xE9 and len(out) < 4: out.append(at); at += 5 + struct.unpack('<i', self.read(at + 1, 4))[0]
        return out

    def _allowed(self, at): k = bisect.bisect_right(self._first, at) - 1; return k >= 0 and self.allowed[k][0] <= at < self.allowed[k][1]

    def where(self, at):
        e = self.P.extent(at)
        if not e: return '%x' % at
        return '%s+%x' % ('/'.join(self.P.who(e[0])[:2]) or '%x' % (e[0] - self.P.base), at - e[0])

    # -- answers
    def rule(self, name, answer):
        """Answer calls of 'Class::Method' (or of a pattern, when ``name`` is a compiled expression): a value, or a function of (world, name)."""
        if isinstance(name, str): self.rules[name] = answer
        else: self.patterns.append((name, answer))

    def answer(self, at):
        if STUBS + 0xF000 <= at < STUBS + 0xF030: return self._walked((at - STUBS - 0xF000) // 16)
        if STUBS + 0xE000 <= at < STUBS + 0xF000: name = self.asks[(at - STUBS - 0xE000) // 16]; self.target = []; return self.give(self.rules[name], name)
        P = self.P; names = P.who(at); self.target = P.numbers(at)
        if STUBS <= at < STUBS + 0x8000: raise Stop('a replaceable method without code was called (slot %d) from %s' % ((at - STUBS) // 16, self.where(self.u64(self.reg('rsp')))))
        if not names: return self.helper(at)
        e = P.extent(at); small = e is None or e[1] - e[0] <= 24      # no entry in the program's table of functions: a leaf, which calls nothing
        for name in names:
            if name in self.rules: return self.give(self.rules[name], name)
        th = self.things.get(self.arg(0))
        if th is not None and len(names) > 1:                          # of the names that share this code, the one of the object's own class counts
            line = self.line(th.kind); mine = [n for n in names if n.split('::')[0] in line]; names = mine or names
        if th is not None:
            for name in names:
                m = name.split('::')[1]; key = m[4:] if m.startswith('get_') else m
                if key in th.facts or m in th.facts: self.asked.append(name); return self.give(th.facts[key if key in th.facts else m], name)
        if small: return self.let(at)                                  # a getter, an empty constructor: several names share such a body, so the code is the better witness
        for name in names:
            for pattern, answer in self.patterns:
                if pattern.search(name): return self.give(answer, name)
        raise Stop('nobody answers %s (called from %s; first argument %s)' % (' / '.join(names[:3]), self.where(self.u64(self.reg('rsp'))), self.things.get(self.arg(0)) or hex(self.arg(0))))

    def show(self, at):
        """An object as the program would print it: a text, a boxed number, or the parts of an array one after the other."""
        if not at: return ''
        th = self.things.get(at); k = self.u64(at); kind = self.kind_of(k)
        if k == CLASSES + self.string * PAGE: return self.said(at)
        if th is not None and th.kind == 'array': return ''.join(self.show(self.u64(at + 0x20 + 8 * i)) for i in range(self.u64(at + 0x18)))
        if kind and kind[0] == 'value':
            name = kind[1]
            if name == 'System.Single': return '%g' % struct.unpack('<f', self.read(at + 0x10, 4))[0]
            if name == 'System.Boolean': return str(bool(self.read(at + 0x10, 1)[0]))
            return str(self.i32(at + 0x10))
        return '<%s>' % (th.kind if th else '?')

    def words(self):
        """Answer what only makes text, so that the notes the makers left in the code can be read as the run goes: they land in ``self.log``."""
        self.log = []; self.built = []
        def concat(w, name):
            n = w.P.method(w.target[0])[7]; line = ''.join(w.show(w.arg(k)) for k in range(n)); w.built.append(line); return w.text(line)
        def note(w, name):
            w.log.append(w.said(w.arg(0 if w.P.is_static(w.target[0]) else 1)) or ''); return 0
        def number(w, name):
            v = w.read(w.arg(0), 4); return w.text('%g' % struct.unpack('<f', v)[0] if 'Single' in name else str(struct.unpack('<i', v)[0]))
        same = lambda w, name: w.said(w.arg(0)) == w.said(w.arg(1))
        self.rule('System.String::Equals', same); self.rule('System.String::op_Equality', same); self.rule('System.String::op_Inequality', lambda w, n: not same(w, n)); self.rule('System.String::get_Chars', lambda w, n: ord(w.said(w.arg(0))[w.arg(1) & 0xFFFFFFFF])); self.rule('System.String::Concat', concat); self.rule(re.compile(r'::(Log|PrintBattleLog)$'), note); self.rule(re.compile(r'^System\.(Int32|Single|Boolean)::ToString$'), number)

    def line(self, kind):
        """A class and its parents, by name."""
        out = []; t = self.P.names.index.get(kind)
        while t is not None: out.append(self.P.names.name(t)); t = self.P.parent(t)
        return out

    def invoke(self, f, *args, real=False):
        """Call what a delegate of the program points at (its real code, which may run from then on): address at 0x10, owner at 0x20, record at 0x28."""
        ptr, owner, record = self.u64(f + 0x10), self.u64(f + 0x20), self.u64(f + 0x28); self.let(ptr); return self.call(ptr, owner, *args, record, real=real)

    def lists(self):
        """Answer the questions that the program puts to lists: the lists are ours, the tests in them (the small routines handed over) are the program's."""
        def count(w): return w.P.method(w.target[0])[7]
        def each(w, src):                                              # a pair of a number and an object is too wide for a register: a test on such pairs gets an address
            wide = w.things[src].facts.get('width') == 16 if src in w.things else False; return [(x, w.pair(x) if wide else x) for x in w.items(src)]
        def like(w, src, items):
            th = w.things[src].facts
            if th.get('width') == 16: return w.pointer(dict(items)) if items else w.wide([])
            return w.list(items, th['width'])
        def truth(w, f, x): return bool(w.invoke(f, x) & 0xFF)
        def any_(w, name): return bool(w.items(w.arg(0))) if count(w) == 1 else any(truth(w, w.arg(1), p) for _x, p in each(w, w.arg(0)))
        def all_(w, name): return all(truth(w, w.arg(1), p) for _x, p in each(w, w.arg(0)))
        def where(w, name): src, f = w.arg(0), w.arg(1); return like(w, src, [x for x, p in each(w, src) if truth(w, f, p)])
        def ordered(w, name):                                          # each is asked for its number once, in the order of the list; equals keep their order
            src = w.arg(0); down = 'Descending' in name; keys = [(signed(w.invoke(w.arg(1), p)), x) for x, p in each(w, src)]; return like(w, src, [x for _k, x in sorted(keys, key=lambda k: -k[0] if down else k[0])])
        def remove_all(w, name):
            th = w.things[w.arg(0)]; f = w.arg(1); keep = [x for x, p in list(each(w, w.arg(0))) if not truth(w, f, p)]; gone = len(th.facts['items']) - len(keep); th.facts['items'] = keep; w.laid(th); return gone
        def insert(w, name): th = w.things[w.arg(0)]; th.facts['items'].insert(w.arg(1) & 0xFFFFFFFF, w.things.get(w.arg(2), signed(w.arg(2)))); w.laid(th); return 0
        def number(w, name): return len(w.items(w.arg(0))) if count(w) == 1 else sum(truth(w, w.arg(1), p) for _x, p in each(w, w.arg(0)))
        def contains(w, name):
            tag = w.tags.get(w.arg(2)); words = bool(tag) and tag[0] == 'instance' and 'string' in [k for part in w.P.instance(tag[1])[1:] for k in part or ()]
            if words: return w.said(w.arg(1)) in [w.said(int(x)) for x in w.items(w.arg(0))]                      # words are compared letter by letter
            return w.arg(1) in [int(x) & 0xFFFFFFFFFFFFFFFF for x in w.items(w.arg(0))]
        def first(w, name):
            k = 0 if 'items' in getattr(w.things.get(w.arg(0)), 'facts', {}) else 1; src = w.arg(k); wide = w.things[src].facts['width'] == 16 if src in w.things else False   # ... and when one is the answer, it is written where the first argument points
            got = [x for x, p in each(w, src) if count(w) == 1 or truth(w, w.arg(k + 1), p)]
            if not got and 'OrDefault' not in name: raise Stop('%s of nothing' % name)
            if wide: w.write(w.arg(0), struct.pack('<qQ', got[0][0], int(got[0][1])) if got else bytes(16)); return w.arg(0)
            return got[0] if got else 0
        def same(w, name):
            src = w.arg(0); out = like(w, src, list(w.items(src)))
            if 'ToArray' in name and w.things[int(out)].facts.get('width') == 16:         # pairs side by side, as the program lays them out
                facts = w.things[int(out)].facts; its = facts['items']; arr = w.room(0x20 + 16 * max(len(its), 1)); w.write(arr + 0x18, struct.pack('<Q', len(its)) + b''.join(struct.pack('<qQ', k, int(v)) for k, v in its)); w.things[arr] = Thing(w, arr, 'array', dict(facts)); return arr
            return w.u64(int(out) + 0x10) if 'ToArray' in name else out   # an array is the block of items itself; code then reads it without asking
        def select(w, name):
            src, f = w.arg(0), w.arg(1); tag = w.tags.get(w.arg(2)); kind = w.P.instance(tag[1])[2][-1] if tag and tag[0] == 'instance' else 'int'; out = [w.invoke(f, p) for _x, p in each(w, src)]
            if kind in ('int', 'bool', 'byte', 'short', 'uint') or w.P.names.index.get(kind) is not None and w.P.names.types[w.P.names.index[kind]][25] & 1: return w.list([signed(v) for v in out], 4)   # numbers, or a kind that is counted in numbers
            return w.list([w.things.get(v, v) for v in out], 8)
        def groups(w, name): return w.list(list(dict.fromkeys(signed(w.invoke(w.arg(1), p)) for _x, p in each(w, w.arg(0)))), 4)   # the groups in the order in which they first come: here each is no more than its key (a number)
        def append(w, name): width = w.things[w.arg(0)].facts.get('width', 8); return w.list([*w.items(w.arg(0)), signed(w.arg(1)) if width == 4 else w.things.get(w.arg(1), w.arg(1))], width)
        def total(w, name): return sum(int(x) for x in w.items(w.arg(0))) if count(w) == 1 else sum(signed(w.invoke(w.arg(1), p)) for _x, p in each(w, w.arg(0)))
        def item(w, name): return w.items(w.arg(0))[w.arg(1) & 0xFFFFFFFF]
        def place(w, name):
            if 'items' not in getattr(w.things.get(w.arg(0)), 'facts', ()):                         # a pair is too wide for a register: where to write it comes first
                items = w.items(w.arg(1)); k = w.arg(2) & 0xFFFFFFFF; w.write(w.arg(0), struct.pack('<qQ', items[k][0], int(items[k][1])) if k < len(items) else bytes(16)); return w.arg(0)
            k = w.arg(1) & 0xFFFFFFFF; return w.items(w.arg(0))[k] if k < len(w.items(w.arg(0))) else 0
        def add(w, name): th = w.things[w.arg(0)]; th.facts['items'].append(w.real(1) if th.facts.get('real') else w.things.get(w.arg(1), signed(w.arg(1)) if th.facts.get('width') == 4 else w.arg(1))); return w.laid(th)
        def clear(w, name): th = w.things[w.arg(0)]; th.facts['items'] = []; w.laid(th); return 0
        def remove(w, name):
            th = w.things[w.arg(0)]; at = next((k for k, x in enumerate(th.facts['items']) if int(x) & 0xFFFFFFFFFFFFFFFF == w.arg(1)), None)
            if at is not None: del th.facts['items'][at]; w.laid(th)
            return at is not None
        def fresh(w, name):
            th = w.things[w.arg(0)]; given = [n for n, _t in w.P.parameters(w.target[0])] if w.target else []
            th.facts.update(items=list(w.items(w.arg(1))) if given == ['collection'] else [], width=4 if th.kind.endswith(('List<int>', 'List<float>')) else 8, real=th.kind.endswith('List<float>')); th.kind = 'list'; return w.laid(th)
        def pairs(w): return w.things[w.arg(0)].facts['pairs']
        def key(w): return w.arg(1) if w.arg(1) in w.things or w.arg(1) in w.tags else signed(w.arg(1))      # an object of ours, a word of the program, or a number
        def look(w, name):
            if key(w) not in pairs(w): raise Stop('%s: the list of pairs has no %d' % (name, key(w)))
            return pairs(w)[key(w)]
        def find(w, name):
            v = pairs(w).get(key(w)); tag = w.tags.get(w.arg(3)); kind = w.P.instance(tag[1])[1][-1] if tag and tag[0] == 'instance' else 'float' if isinstance(v, float) else 'int' if isinstance(v, int) else 'object'
            w.write(w.arg(2), struct.pack('<f', v or 0.0) if kind == 'float' else struct.pack('<i', signed(int(v or 0))) if kind == 'int' else bytes([bool(v)]) if kind == 'bool' else struct.pack('<Q', w.pointer(v) & 0xFFFFFFFFFFFFFFFF if v is not None else 0))
            return key(w) in pairs(w)                                  # a number takes four bytes: eight would wipe what lies beside it
        def table(w, name): th = w.things[w.arg(0)]; th.facts.update(pairs={}, real=th.kind.endswith(', float>')); return 0
        def put(w, name): th = w.things[w.arg(0)]; th.facts['pairs'][key(w)] = w.real(2) if th.facts.get('real') else w.things.get(w.arg(2), signed(w.arg(2))); return 0   # a real travels in its own register
        D = 'System.Collections.Generic.Dictionary`2::'; self.rule(D + 'ContainsKey', lambda w, n: key(w) in pairs(w)); self.rule(D + 'get_Item', look); self.rule(D + 'TryGetValue', find); self.rule(D + 'get_Count', lambda w, n: len(pairs(w))); self.rule(D + '.ctor', table); self.rule(D + 'Add', put); self.rule(D + 'set_Item', put); self.rule(D + 'get_Keys', lambda w, n: w.list(list(pairs(w)), 8 if any(k >> 31 not in (0, -1) for k in pairs(w)) else 4))
        def tour(w, name): w.write(w.arg(0), struct.pack('<QiiQQ', w.arg(1), 0, 0, 0, 0)); return w.arg(0)                 # a walk through pairs: dictionary, version, place, pair (two numbers, or a number and an object)
        def next_pair(w, name):
            at = w.arg(0); have = list(w.things[w.u64(at)].facts['pairs'].items()); place = w.i32(at + 12)
            if place >= len(have): return 0
            k, v = have[place]; w.write(at + 12, struct.pack('<iii', place + 1, k, v) if isinstance(v, int) else struct.pack('<iqQ', place + 1, k, w.pointer(v))); return 1
        self.rule(D + 'GetEnumerator', tour); self.rule(D[:-2] + '/Enumerator::MoveNext', next_pair); self.rule(D[:-2] + '/Enumerator::Dispose', 0)
        def drop(w, name): th = w.things[w.arg(0)]; th.facts['items'] = [x for k, x in enumerate(th.facts['items']) if k != w.arg(1) & 0xFFFFFFFF]; w.laid(th); return 0
        self.rule('System.Collections.Generic.List`1::RemoveAt', drop)
        self.rule('System.Collections.Generic.List`1::ToArray', lambda w, n: w.u64(w.arg(0) + 0x10) if w.items(w.arg(0)) else w.u64(w.list([]).at + 0x10))
        E = 'System.Linq.Enumerable::'; L = 'System.Collections.Generic.List`1::'
        def walk(w, name):                                             # a walk through a list: list, place, version and what stands there, written where the first argument points
            w.write(w.arg(0), struct.pack('<QiiQ', w.arg(1), 0, 0, 0)); return w.arg(0)
        def step(w, name):
            at = w.arg(0); src, place = w.u64(at), w.i32(at + 8); items = w.items(src)
            if place >= len(items): return 0
            w.write(at + 8, struct.pack('<iiQ', place + 1, 0, w.pointer(items[place]) if not isinstance(items[place], int) else items[place] & 0xFFFFFFFFFFFFFFFF)); return 1
        def values(w, name):                                           # all values of an enumeration, each in its box, negative ones last
            kind = w.P.type_name(w.tags[w.arg(0)][1]); out = []
            for v in sorted(w.P.names.enum(kind), key=lambda v: v & 0xFFFFFFFF): at = w.room(0x20); w.write(at, struct.pack('<QQi', w.klass(kind), 0, v)); w.boxes.add(at); out.append(at)
            return w.list(out)
        self.rule('System.Type::GetTypeFromHandle', lambda w, n: w.arg(0)); self.rule('System.Enum::GetValues', values)
        self.rule('System.Array::GetEnumerator', lambda w, n: w.new('System.Object', items=w.items(w.arg(0)), step=-1))
        self.rule(L + 'GetEnumerator', walk); self.rule('System.Collections.Generic.List`1/Enumerator::MoveNext', step); self.rule('System.Collections.Generic.List`1/Enumerator::Dispose', 0)
        for part, f in (('::GetEnumerator', walk), ('/Enumerator::MoveNext', step), ('/Enumerator::Dispose', 0)): self.rule('System.Collections.Generic.Dictionary`2/KeyCollection' + part, f)
        def maybe(w, name):                                             # a value that may be missing: the value, then whether there is one; a yes or no is one byte, a number four, a real eight
            of = kinds(w, w.arg(2))
            if {'double', 'System.Double'} & of: w.write(w.arg(0), struct.pack('<QQ', w.reg('xmm1') & 0xFFFFFFFFFFFFFFFF, 1)); return 0
            w.write(w.arg(0), bytes((w.arg(1) & 1, 1)) if {'bool', 'System.Boolean'} & of else struct.pack('<ii', signed(w.arg(1)), 1)); return 0
        def kinds(w, at): tag = w.tags.get(at); return {str(x) for part in w.P.instance(tag[1])[1:] if isinstance(part, (list, tuple)) for x in part} if tag else set()
        def there(w, name):
            if {'double', 'System.Double'} & kinds(w, w.arg(1)): w.reg('xmm0', w.u64(w.arg(0))); return 0
            return signed(w.i32(w.arg(0)))
        self.rules['System.Nullable`1::.ctor'] = maybe; self.rules['System.Nullable`1::get_Value'] = there
        self.rules['System.Collections.ArrayList::Clear'] = clear                  # one body for both kinds of list
        self.rules['System.Array::IndexOf'] = lambda w, name: next((k for k, v in enumerate(w.items(w.arg(0))) if int(v) == signed(w.arg(1))), -1)      # numbers only
        def gathered(w, name):
            its = list(w.items(w.arg(0))); f = w.arg(1); v = int(its[0])
            for x in its[1:]: v = signed(w.invoke(f, v, int(x)))
            return v
        def last(w, name):
            if w.arg(0) in w.things: return (list(w.items(w.arg(0))) or [0])[-1]
            got = list(w.items(w.arg(1)))[-1:]; w.write(w.arg(0), struct.pack('<qQ', got[0][0], int(got[0][1])) if got else bytes(16)); return w.arg(0)      # a pair, written where the first argument points
        self.rules['System.Linq.Enumerable::Aggregate'] = gathered; self.rules['System.Linq.Enumerable::LastOrDefault'] = last
        self.rules['System.Func`2::Invoke'] = lambda w, name: w.invoke(w.arg(0), w.arg(1))
        self.rules['System.Collections.Generic.Dictionary`2::get_Values'] = lambda w, name: w.list(list(pairs(w).values()), 4 if all(isinstance(v, int) for v in pairs(w).values()) else 8)
        def filled(w, name):                                            # an array whose content stands in the source: from the block that the makers' tool put aside
            th = w.things[w.arg(0)]; w.write(w.arg(0) + 0x20, w.P.block(w.tags[w.arg(1)][1], th.facts['live'] * th.facts['width'])); return 0
        self.rules['System.Runtime.CompilerServices.RuntimeHelpers::InitializeArray'] = filled
        for k, v in (('Any', any_), ('All', all_), ('Where', where), ('Count', number), ('Contains', contains), ('First', first), ('FirstOrDefault', first), ('ToList', same), ('ToArray', same), ('Select', select), ('Sum', total), ('GroupBy', groups), ('ElementAtOrDefault', place), ('Append', append), ('OrderBy', ordered), ('OrderByDescending', ordered)): self.rule(E + k, v)
        for k, v in (('get_Item', item), ('get_Count', lambda w, n: len(w.items(w.arg(0)))), ('Contains', contains), ('Add', add), ('.ctor', fresh), ('Remove', remove), ('Clear', clear), ('RemoveAll', remove_all), ('Insert', insert), ('AddRange', lambda w, n: w.things[w.arg(0)].facts['items'].extend(w.items(w.arg(1))) or w.laid(w.things[w.arg(0)]))): self.rule(L + k, v)

    def notes(self):
        """The makers' notes of a run: the lines handed to a log, or, where the log was compiled away with its call, the texts that were built for it
        (each text that the next one does not carry on)."""
        return self.log if any(l.strip('- ') for l in self.log) else [l for i, l in enumerate(self.built) if not (i + 1 < len(self.built) and self.built[i + 1].startswith(l))]

    def give(self, answer, name):
        self.asked.append(name); return answer(self, name) if callable(answer) else answer

    def helper(self, at):
        """A routine of the runtime, which has no name: told by what it is handed. A class makes an object, a box or an array; an object with a class is a cast."""
        if at in self.init: return 0
        walk = self._walk(at)
        if walk is not None: return walk
        known = RUNTIME.get(zlib.crc32(self.read(at, 18)))
        if not known and self._hops(at): last = self._hops(at)[-1]; known = RUNTIME.get(zlib.crc32(self.read(last + 5 + struct.unpack('<i', self.read(last + 1, 4))[0], 18)))
        if known == 'the check of what goes into an array': return self.arg(0)          # the program's own code puts only what fits
        if known and self.P.extent(at): return self.let(at)                             # these run as they are
        for k in (1, 2, 3):                                           # code shared by several lists has no name of its own, but the caller hands over which method it means
            tag = self.tags.get(self.arg(k))
            if not tag or tag[0] != 'instance' or self.arg(0) not in self.things: continue
            number = self.P.instance(tag[1])[0]; name = self.P.method_name(number)
            if len(self.P.parameters(number)) + (not self.P.is_static(number)) != k or ('Dictionary`2::' in name and 'pairs' not in self.things[self.arg(0)].facts): break   # left over in its register from an earlier call
            if not name.endswith('::.ctor') and not {'items', 'pairs', 'step'} & self.things[self.arg(0)].facts.keys(): break     # ... and here too: what is handed over is no list
            if name in self.rules: self.target = [number]; return self.give(self.rules[name], name)
            break
        if self.read(self.u64(self.reg('rsp')), 1)[0] == 0xCC:          # nothing follows the call: the routine gives up here, by an error of its own
            raise Stop('the routine raised an error at %s: mostly it met nothing where it needed an object' % self.where(self.u64(self.reg('rsp')) - 5))
        end = at
        for _ in range(4):                                             # a jump to a jump to ...: where it ends
            code = self.read(end, 5)
            if code[0] != 0xE9: break
            end += 5 + struct.unpack('<i', code[1:])[0]
        if end != at and self.P.extent(end) is None:                   # ... in a leaf: it may run (the note to the collector of garbage is one)
            self.let(end); return self.let(at, at + 5) if end == at + 5 + struct.unpack('<i', self.read(at + 1, 4))[0] else [self.let(x, x + 5) for x in self._hops(at)][-1]
        a, b = self.arg(0), self.arg(1); kind = self.kind_of(a)
        if kind is not None:
            code, name, size = kind
            if code == 'array': n = b & 0xFFFFFFFF; arr = self.room(0x20 + 8 * max(n, 1)); self.write(arr, struct.pack('<QQQQ', a, 0, 0, n)); self.things[arr] = Thing(self, arr, 'array', {'items': [0] * n, 'width': 4, 'live': n} if name == 'int[]' or self.P.names.index.get(name[:-2]) is not None and self.P.names.is_enum(self.P.names.index[name[:-2]]) else {'items': [0] * n, 'width': 8, 'live': n}); return arr
            if code == 'value': box = self.room(0x30); self.write(box, struct.pack('<QQ', a, 0) + self.read(b, 0x18)); self.boxes.add(box); return box
            obj = self.room(size); self.write(obj, struct.pack('<Q', a)); self.things[obj] = Thing(self, obj, name, {}); return obj
        kind = self.kind_of(b)
        if kind is not None: return a + 0x10 if kind[0] == 'value' and a else a if self._is(a, kind[1]) else 0
        th = self.things.get(a)
        if th is not None and th.kind == 'array' and b < self.u64(a + 0x18): width = th.facts.get('width', 8); self.write(a + 0x20 + width * b, struct.pack('<Q', self.arg(2))[:width]); return 0   # a store into an array of ours, done by a routine: array, place, item
        if a in self.boxes: return a + 0x10                             # out of its box again
        if b == 0 and (HEAP <= a < self.top or a in self.tags): return a                    # the test before a store into an array of ours, whose class does not name its items
        back = self.u64(self.reg('rsp')); prior = self.read(back - 11, 11)
        if prior[:2] == b'\x8b\x0d' and prior[6] == 0xE8: self.init.add(at); return 0   # mov ecx, [number of the method]; call: the routine that fills the slots, which are filled
        raise Stop('a routine of the runtime at %x was called from %s with %x, %x: not one that is known' % (at - self.P.base, self.where(back), a, b))

    def _walk(self, at):
        """A walk through a list of ours behind the runtime's interfaces: the object that walks, then the routine behind each question (None: this is about something else)."""
        kind = (self.kind_of(self.arg(1)) or ('', '', 0))[1]
        if kind.startswith('System.Collections.Generic.IEnumerable<') and self.arg(0) == 0 and 'items' in getattr(self.things.get(self.arg(2)), 'facts', ()):
            return self.new('System.Object', items=self.items(self.arg(2)), step=-1)
        walker = self.things.get(self.arg(2))
        if self.arg(0) == 1 and kind == 'System.Collections.IEnumerator' and walker is not None and 'step' in walker.facts: return self._walked(1, 2)       # what stands there, as a plain object
        if self.arg(0) == 0 and walker is not None and 'step' in walker.facts:           # a program that asks through a helper hands over number, interface and object, and wants the answer itself
            for k, name in enumerate(('System.Collections.IEnumerator', 'System.Collections.Generic.IEnumerator<', 'System.IDisposable')):
                if kind == name or name[-1] == '<' and kind.startswith(name): return self._walked(k, 2)
        if kind.startswith('System.Linq.IGrouping<') and self.arg(0) == 0: return self.arg(2)                      # the key of a group, which here is the group
        th = self.things.get(self.arg(0)); known = self.P.names.index.get(kind)
        if th is None and known is not None and self.P.names.types[known][8] & 0x20 and self.arg(2) in self.things and self.arg(0) < self.P.names.types[known][17]:      # the same through the helper
            name = self.P.method_name(self.P.names.types[known][10] + self.arg(0))
            if name in self.rules:
                for r, v in zip(('rcx', 'rdx', 'r8', 'r9'), [self.arg(k) for k in (2, 3, 4, 5)]): self.reg(r, v)
                self.target = []; self.aside = 2                         # number and interface came first: what lies on the stack is two further on
                try: return self.give(self.rules[name], name) or 0
                finally: self.aside = 0
        if th is not None and known is not None and self.P.names.types[known][8] & 0x20:              # a question of an interface of the game: by its name, which a rule has to answer
            row = self.P.names.types[known]; name = self.P.method_name(row[10] + self.arg(2)) if self.arg(2) < row[17] else None
            if name in self.rules:
                if name not in self.asks: self.asks.append(name)
                spot = self.room(16); self.write(spot, struct.pack('<QQ', STUBS + 0xE000 + 16 * self.asks.index(name), 0)); return spot
        if th is not None and 'step' in th.facts and self.arg(2) == 1 and kind == 'System.Collections.IEnumerator': spot = self.room(16); self.write(spot, struct.pack('<QQ', STUBS + 0xF010, 0)); return spot
        if th is None or 'step' not in th.facts or self.arg(2) != 0: return None
        for k, name in enumerate(('System.Collections.IEnumerator', 'System.Collections.Generic.IEnumerator<', 'System.IDisposable')):
            if kind == name or name[-1] == '<' and kind.startswith(name): spot = self.room(16); self.write(spot, struct.pack('<QQ', STUBS + 0xF000 + 16 * k, 0)); return spot
        return None

    def _walked(self, k, at=0):
        if k == 1 and self.arg(at) not in self.things and 'step' in getattr(self.things.get(self.arg(at + 1)), 'facts', ()):      # a pair is too wide for a register: where to write it comes first
            f = self.things[self.arg(at + 1)].facts; one = f['items'][f['step']]; self.write(self.arg(at), struct.pack('<qQ', one[0], int(one[1]))); return self.arg(at)
        f = self.things[self.arg(at)].facts
        if k == 0: f['step'] += 1; return f['step'] < len(f['items'])
        return int(f['items'][f['step']]) if k == 1 else 0

    def _is(self, a, name):
        """Whether an object of ours is of a class, by its line of parents. Lists, interfaces and whatever has no plain class pass: about them we know nothing."""
        index = self.P.names.index; th = self.things.get(a); k = index.get(th.kind) if th is not None else None; want = index.get(name)
        if k is None or want is None or self.P.names.types[want][8] & 0x20: return True              # 0x20: an interface
        while k is not None and k != want: k = self.P.parent(k)
        return k == want

    def kind_of(self, at):
        """('array' | 'value' | 'object', name, size) when an address is a class of ours."""
        P = self.P
        if CLASSES <= at < STATICS and (at - CLASSES) % PAGE == 0:
            t = (at - CLASSES) // PAGE; row = P.names.types[t]; return ('value' if row[25] & 1 else 'object'), P.names.name(t), 0x400
        tag = self.tags.get(at)
        if tag and tag[0] == 'class':
            code = P.kind(tag[1])[0]; return ('array' if code in (0x1d, 0x14) else 'value' if P.is_value(tag[1]) else 'object'), P.type_name(tag[1]), 0x400


def calls(folder, name, own=()):
    """What a routine asks for when nothing is answered: every question gets 0 and is written down."""
    w = World(folder, own=(name,) + tuple(own)); P = w.P; seen = []
    def zero(world, n): seen.append(n); return 0
    w.rule(re.compile('.'), zero)
    if not P.find(name): raise SystemExit('the program has no routine %s' % name)
    i = P.find(name)[0]; args = ([] if P.is_static(i) else [w.new(name.split('::')[0])]) + [0] * 12
    if P.returns(i).startswith('System.ValueTuple'): args.insert(0, w.room(0x80))   # an answer of several parts is written where the first argument points
    try: w.call(P.address(i), *args); end = 'came back'
    except Stop as e: end = str(e)
    return seen, end


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('--calls'); a.add_argument('--own', action='append', default=[]); a.add_argument('--check', action='store_true'); q = a.parse_args()
    if q.calls:
        seen, end = calls(q.game, q.calls, q.own)
        for n in seen: print(n)
        print('--', end)
    elif q.check:
        import pr_rules
        return pr_rules.check(q.game)
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: pass
