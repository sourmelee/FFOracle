#!/usr/bin/env python3
"""A 6502 in plain Python, to run routines of the owner's Famicom programs and compare them with what the pages say.

  python3 -B tools/mos6502.py --self-test        # a few programs whose results are known

It knows the 151 documented instructions and no decimal mode (the Famicom's processor has none). It is a
bench, not a console: no pictures, no sound, no timing. `Bench` holds 64 KiB, lays banks of a cartridge into
them and answers chosen addresses itself (a bank switch, a wait for the screen, a number drawn by chance).
"""
import argparse, sys

IMP, ACC, IMM, ZP, ZPX, ZPY, ABS, ABX, ABY, IND, IZX, IZY, REL = range(13)
SIZE = [1, 1, 2, 2, 2, 2, 3, 3, 3, 3, 2, 2, 2]
OPS = {}
for base, name in ((0x00, 'ORA'), (0x20, 'AND'), (0x40, 'EOR'), (0x60, 'ADC'), (0x80, 'STA'), (0xA0, 'LDA'), (0xC0, 'CMP'), (0xE0, 'SBC')):
    for low, mode in ((0x01, IZX), (0x05, ZP), (0x09, IMM), (0x0D, ABS), (0x11, IZY), (0x15, ZPX), (0x19, ABY), (0x1D, ABX)):
        if not (name == 'STA' and mode == IMM): OPS[base + low] = (name, mode)
for base, name in ((0x00, 'ASL'), (0x20, 'ROL'), (0x40, 'LSR'), (0x60, 'ROR')):
    for low, mode in ((0x0A, ACC), (0x06, ZP), (0x16, ZPX), (0x0E, ABS), (0x1E, ABX)): OPS[base + low] = (name, mode)
for base, name in ((0xC0, 'DEC'), (0xE0, 'INC')):
    for low, mode in ((0x06, ZP), (0x16, ZPX), (0x0E, ABS), (0x1E, ABX)): OPS[base + low] = (name, mode)
for code, name, mode in (
        (0x90, 'BCC', REL), (0xB0, 'BCS', REL), (0xF0, 'BEQ', REL), (0x30, 'BMI', REL), (0xD0, 'BNE', REL), (0x10, 'BPL', REL), (0x50, 'BVC', REL), (0x70, 'BVS', REL),
        (0x24, 'BIT', ZP), (0x2C, 'BIT', ABS), (0x00, 'BRK', IMP), (0x18, 'CLC', IMP), (0xD8, 'CLD', IMP), (0x58, 'CLI', IMP), (0xB8, 'CLV', IMP),
        (0xE0, 'CPX', IMM), (0xE4, 'CPX', ZP), (0xEC, 'CPX', ABS), (0xC0, 'CPY', IMM), (0xC4, 'CPY', ZP), (0xCC, 'CPY', ABS),
        (0xCA, 'DEX', IMP), (0x88, 'DEY', IMP), (0xE8, 'INX', IMP), (0xC8, 'INY', IMP), (0x4C, 'JMP', ABS), (0x6C, 'JMP', IND), (0x20, 'JSR', ABS),
        (0xA2, 'LDX', IMM), (0xA6, 'LDX', ZP), (0xB6, 'LDX', ZPY), (0xAE, 'LDX', ABS), (0xBE, 'LDX', ABY),
        (0xA0, 'LDY', IMM), (0xA4, 'LDY', ZP), (0xB4, 'LDY', ZPX), (0xAC, 'LDY', ABS), (0xBC, 'LDY', ABX),
        (0xEA, 'NOP', IMP), (0x48, 'PHA', IMP), (0x08, 'PHP', IMP), (0x68, 'PLA', IMP), (0x28, 'PLP', IMP), (0x40, 'RTI', IMP), (0x60, 'RTS', IMP),
        (0x38, 'SEC', IMP), (0xF8, 'SED', IMP), (0x78, 'SEI', IMP), (0x86, 'STX', ZP), (0x96, 'STX', ZPY), (0x8E, 'STX', ABS),
        (0x84, 'STY', ZP), (0x94, 'STY', ZPX), (0x8C, 'STY', ABS), (0xAA, 'TAX', IMP), (0xA8, 'TAY', IMP), (0xBA, 'TSX', IMP), (0x8A, 'TXA', IMP),
        (0x9A, 'TXS', IMP), (0x98, 'TYA', IMP)):
    OPS[code] = (name, mode)
assert len(OPS) == 151
BRANCH = {'BCC': ('c', 0), 'BCS': ('c', 1), 'BEQ': ('z', 1), 'BNE': ('z', 0), 'BMI': ('n', 1), 'BPL': ('n', 0), 'BVC': ('v', 0), 'BVS': ('v', 1)}


class Cpu:
    """Registers a, x, y, sp, pc and the flags n, v, d, i, z, c; ``mem`` is anything indexed 0 to 65535."""

    def __init__(self, mem):
        self.mem = mem; self.a = self.x = self.y = 0; self.sp = 0xFD; self.pc = 0; self.n = self.v = self.d = self.z = self.c = 0; self.i = 1; self.steps = 0

    def flags(self, b=1): return self.n << 7 | self.v << 6 | 0x20 | b << 4 | self.d << 3 | self.i << 2 | self.z << 1 | self.c

    def set_flags(self, v): self.n, self.v, self.d, self.i, self.z, self.c = v >> 7 & 1, v >> 6 & 1, v >> 3 & 1, v >> 2 & 1, v >> 1 & 1, v & 1

    def push(self, v): self.mem[0x100 + self.sp] = v & 0xFF; self.sp = self.sp - 1 & 0xFF

    def pull(self): self.sp = self.sp + 1 & 0xFF; return self.mem[0x100 + self.sp]

    def nz(self, v): v &= 0xFF; self.n = v >> 7; self.z = int(v == 0); return v

    def word(self, at): return self.mem[at] | self.mem[at + 1 & 0xFFFF] << 8

    def add(self, v): t = self.a + v + self.c; self.v = int((~(self.a ^ v) & (self.a ^ t) & 0x80) != 0); self.c = t >> 8; self.a = self.nz(t)

    def compare(self, r, v): self.c = int(r >= v); self.nz(r - v)

    def step(self):
        m = self.mem; code = m[self.pc]
        if code not in OPS: raise ValueError('no instruction %02X at %04X' % (code, self.pc))
        name, mode = OPS[code]; p = self.pc + 1; self.pc = self.pc + SIZE[mode] & 0xFFFF; self.steps += 1; at = None
        if mode == IMM: at = p
        elif mode == ZP: at = m[p]
        elif mode == ZPX: at = m[p] + self.x & 0xFF
        elif mode == ZPY: at = m[p] + self.y & 0xFF
        elif mode == ABS: at = self.word(p)
        elif mode == ABX: at = self.word(p) + self.x & 0xFFFF
        elif mode == ABY: at = self.word(p) + self.y & 0xFFFF
        elif mode == IND: q = self.word(p); at = m[q] | m[q & 0xFF00 | q + 1 & 0xFF] << 8          # the page does not turn, as on the chip
        elif mode == IZX: q = m[p] + self.x & 0xFF; at = m[q] | m[q + 1 & 0xFF] << 8
        elif mode == IZY: q = m[p]; at = (m[q] | m[q + 1 & 0xFF] << 8) + self.y & 0xFFFF
        elif mode == REL: at = self.pc + (m[p] - 256 if m[p] & 0x80 else m[p]) & 0xFFFF
        if name in BRANCH:
            flag, want = BRANCH[name]
            if getattr(self, flag) == want: self.pc = at
        elif name == 'LDA': self.a = self.nz(m[at])
        elif name == 'LDX': self.x = self.nz(m[at])
        elif name == 'LDY': self.y = self.nz(m[at])
        elif name == 'STA': m[at] = self.a
        elif name == 'STX': m[at] = self.x
        elif name == 'STY': m[at] = self.y
        elif name == 'ADC': self.add(m[at])
        elif name == 'SBC': self.add(m[at] ^ 0xFF)
        elif name == 'AND': self.a = self.nz(self.a & m[at])
        elif name == 'ORA': self.a = self.nz(self.a | m[at])
        elif name == 'EOR': self.a = self.nz(self.a ^ m[at])
        elif name == 'CMP': self.compare(self.a, m[at])
        elif name == 'CPX': self.compare(self.x, m[at])
        elif name == 'CPY': self.compare(self.y, m[at])
        elif name == 'BIT': v = m[at]; self.n = v >> 7; self.v = v >> 6 & 1; self.z = int(not v & self.a)
        elif name in ('ASL', 'LSR', 'ROL', 'ROR'):
            v = self.a if mode == ACC else m[at]
            if name == 'ASL': carry = v >> 7; v = v << 1
            elif name == 'ROL': carry = v >> 7; v = v << 1 | self.c
            elif name == 'LSR': carry = v & 1; v = v >> 1
            else: carry = v & 1; v = v >> 1 | self.c << 7
            self.c = carry; v = self.nz(v)
            if mode == ACC: self.a = v
            else: m[at] = v
        elif name == 'INC': m[at] = self.nz(m[at] + 1)
        elif name == 'DEC': m[at] = self.nz(m[at] - 1)
        elif name == 'INX': self.x = self.nz(self.x + 1)
        elif name == 'INY': self.y = self.nz(self.y + 1)
        elif name == 'DEX': self.x = self.nz(self.x - 1)
        elif name == 'DEY': self.y = self.nz(self.y - 1)
        elif name == 'TAX': self.x = self.nz(self.a)
        elif name == 'TAY': self.y = self.nz(self.a)
        elif name == 'TXA': self.a = self.nz(self.x)
        elif name == 'TYA': self.a = self.nz(self.y)
        elif name == 'TSX': self.x = self.nz(self.sp)
        elif name == 'TXS': self.sp = self.x
        elif name == 'PHA': self.push(self.a)
        elif name == 'PLA': self.a = self.nz(self.pull())
        elif name == 'PHP': self.push(self.flags())
        elif name == 'PLP': self.set_flags(self.pull())
        elif name == 'JMP': self.pc = at
        elif name == 'JSR': self.push(self.pc - 1 >> 8); self.push(self.pc - 1); self.pc = at
        elif name == 'RTS': low = self.pull(); self.pc = (low | self.pull() << 8) + 1 & 0xFFFF
        elif name == 'RTI': self.set_flags(self.pull()); low = self.pull(); self.pc = low | self.pull() << 8
        elif name == 'BRK': self.push(self.pc + 1 >> 8); self.push(self.pc + 1); self.push(self.flags()); self.i = 1; self.pc = self.word(0xFFFE)
        elif name == 'CLC': self.c = 0
        elif name == 'SEC': self.c = 1
        elif name == 'CLD': self.d = 0
        elif name == 'SED': self.d = 1
        elif name == 'CLI': self.i = 0
        elif name == 'SEI': self.i = 1
        elif name == 'CLV': self.v = 0


class Memory(bytearray):
    """64 KiB. A single byte written at ``above`` or higher is handed to ``on_write(at, value)`` in place of being stored: that is where a
    cartridge's bank switch listens. Whole stretches (``lay``) are always stored."""
    above = 0x10000; on_write = None

    def __setitem__(self, at, v):
        if self.on_write is not None and at.__class__ is int and at >= self.above: self.on_write(at, v)
        else: bytearray.__setitem__(self, at, v)


class Bench:
    """64 KiB with a processor. ``lay(at, data)`` puts bytes in; ``hooks`` maps an address to a function called in place of the
    routine there (it gets the bench and may change registers and memory; the bench then returns to the caller as RTS would)."""
    HOME = 0xFFF0                                              # a call returns here; nothing is run at this address

    def __init__(self):
        self.mem = Memory(0x10000); self.cpu = Cpu(self.mem); self.hooks = {}

    def mmc3(self, prg, size=0x2000):
        """Lay a cartridge with the MMC3 switch: the last two banks stay at C000 and E000; writes to 8000 (which register) and 8001 (which bank)
        put banks at 8000 (register 6) and A000 (register 7). The other registers, for pictures, are not kept."""
        n = len(prg) // size; self.lay(0xC000, prg[(n - 2) * size:]); state = {'which': 0}

        def write(at, v):
            if at < 0xA000:
                if not at & 1: state['which'] = v & 7
                elif state['which'] in (6, 7): self.lay(0x8000 if state['which'] == 6 else 0xA000, prg[(v % n) * size:(v % n + 1) * size])
        self.mem.above = 0x8000; self.mem.on_write = write; return write

    def lay(self, at, data): self.mem[at:at + len(data)] = data

    def call(self, at, a=0, x=0, y=0, limit=5_000_000):
        """Run the routine at ``at`` until it returns; gives the processor back for its registers."""
        c = self.cpu; c.a, c.x, c.y, c.sp = a, x, y, 0xFD; c.set_flags(0x24); c.push(self.HOME - 1 >> 8); c.push(self.HOME - 1); c.pc = at; end = c.steps + limit
        while c.pc != self.HOME:
            hook = self.hooks.get(c.pc)
            if hook: hook(self); low = c.pull(); c.pc = (low | c.pull() << 8) + 1 & 0xFFFF; continue
            if c.steps >= end: raise RuntimeError('no return after %d instructions, at %04X' % (limit, c.pc))
            c.step()
        return c


def self_test():
    """Small programs with known answers: a multiplication by adding, a subtraction with borrow, shifts through the carry, an indirect jump, the stack."""
    out = []
    b = Bench(); b.lay(0x200, bytes.fromhex('a900a208186903cad0fa60')); out.append(('8 times 3 by adding', b.call(0x200).a, 24))
    b = Bench(); b.lay(0x200, bytes.fromhex('38a9058d0003a9018d0103ad0003e9098d0003ad0103e9008d010360')); b.call(0x200); out.append(('261 less 9, two bytes', b.mem[0x300] | b.mem[0x301] << 8, 252))
    b = Bench(); b.lay(0x200, bytes.fromhex('a981 0a 2a 2a 6a 4a 60'.replace(' ', ''))); c = b.call(0x200); out.append(('shifts through the carry', (c.a, c.c), (0x02, 1)))
    b = Bench(); b.lay(0x200, bytes.fromhex('a9208d0003a9028d0103a9306c0003')); b.lay(0x220, bytes.fromhex('a94260')); out.append(('a jump through a pointer', b.call(0x200).a, 0x42))
    b = Bench(); b.lay(0x200, bytes.fromhex('a97f48a9001869600868aa6860')); c = b.call(0x200); out.append(('the stack and the flags', (c.a, c.x & 0xC3), (0x7F, 0x00)))
    b = Bench(); b.lay(0x200, bytes.fromhex('a950186950a9d0e970a900e901a240e041a080c07f60')); c = b.call(0x200); out.append(('compare sets the carry when not below', (c.c, c.n), (1, 0)))
    b = Bench(); b.lay(0x200, bytes.fromhex('a97f186901 08 68 60'.replace(' ', ''))); c = b.call(0x200); out.append(('127 and 1 overflow', c.a & 0xC0, 0xC0))
    b = Bench(); prg = bytes(i >> 13 for i in range(0x10000)); b.mmc3(prg); b.lay(0x200, bytes.fromhex('a9068d0080a9038d0180a9078d0080a9058d0180ad0090aeffbfacffff60')); c = b.call(0x200)
    out.append(('the MMC3 switch puts banks 3 and 5 at 8000 and A000 and leaves the last one at E000', (c.a, c.x, c.y), (3, 5, 7)))
    b = Bench(); b.hooks[0x300] = lambda bench: setattr(bench.cpu, 'a', 99); b.lay(0x200, bytes.fromhex('20000318690160')); out.append(('a hook answers in place of a routine', b.call(0x200).a, 100))
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('--self-test', action='store_true'); a = a.parse_args()
    if a.self_test:
        bad = 0
        for what, got, want in self_test(): print('%s  %s: %r' % ('ok  ' if got == want else 'FAIL', what, got)); bad += got != want
        return int(bool(bad))
    print(__doc__); return 0


if __name__ == '__main__': sys.exit(main())
