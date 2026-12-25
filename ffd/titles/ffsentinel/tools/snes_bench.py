#!/usr/bin/env python3
"""A bench for SNES programs: runs routines of the owner's cartridge and keeps what the picture chip would see.

It is no emulator for playing: no sound chip, no exact cycle counts. It is there to run a game's own routines (a spell on a
stage, a formula, an unpacker) and to look at the result, so that a description in docs/ can be held against the program.

The 65C816 code is turned into Python functions, one for each straight run of instructions, for known widths of the
registers and known data bank and direct page; addresses are then mostly known too. Decimal mode, DMA, HDMA, the
multiplier, NMI and the vertical IRQ are there; emulation mode, the pads beyond `pad`, and the sound chip are not
(its four ports give back what was written, which is what the games' greetings wait for).

  python3 -B tools/snes_bench.py ROM C2/0000 [--m 8|16] [--x 8|16] [--a N] [--frames N]     # call a routine, print registers

As a module:  m = Machine(rom_bytes); m.call(0xC12345, a=1); m.frame(); m.ram, m.vram, m.lines
"""
import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import snes_dis as D

LINE, LINES, SHOWN = 1364, 262, 224                      # master clocks of a line, lines of a frame, lines of the picture
STOP = 0x4FFE                                             # an address that no program uses: a call returns to it
WAIT = 0x4FF0
M8, X8, DEC = 1 << 24, 1 << 25, 1 << 26                  # bits of a block's key above the program counter
TWICE = {0x0D, 0x0E, 0x0F, 0x10, 0x11, 0x12, 0x13, 0x14, 0x1B, 0x1C, 0x1D, 0x1E, 0x1F, 0x20}      # registers written twice
DMA_REGS = ((0,), (0, 1), (0, 0), (0, 0, 1, 1), (0, 1, 2, 3), (0, 1, 0, 1), (0, 0), (0, 0, 1, 1))


class Stop(Exception):
    """The routine that `call` started has returned."""


class Trap(Exception):
    """Something the bench does not do."""


class Machine:
    def __init__(self, rom, hirom=None):
        rom = bytes(rom[512:] if len(rom) % 1024 == 512 else rom)
        self.rom = rom
        r = self.code = D.Rom.__new__(D.Rom)
        r.b = rom
        r.hi = r.score(0xffc0) >= r.score(0x7fc0) if hirom is None else hirom
        self.ram, self.sram = bytearray(0x20000), bytearray(0x2000)
        self.vram, self.cgram, self.oam = bytearray(0x10000), bytearray(512), bytearray(544)
        self.reg = bytearray(64)                          # 2100-213F as last written
        self.wide = {k: 0 for k in TWICE}                 # the registers of two bytes
        self.dmareg, self.io = bytearray(128), bytearray(32)
        self.a = self.x = self.y = self.d = self.db = 0
        self.s = 0x15FF
        self.n = self.v = self.c = self.i = 0
        self.z = 1
        self.pc = STOP | M8
        self.cyc = self.lim = self.extra = 0
        self.apu = bytearray(4)
        self.pad = 0
        self.hooks, self.watch, self.frames, self.nmi_flag, self.irq_flag = {}, {}, 0, 0, 0
        self.latch = self.latch7 = self.vread = 0
        self.va = self.wa = self.oa = self.ca = 0
        self.colour = [0, 0, 0]
        self.lines, self.hdma_on = [], True
        self.beam, self.second = [0, 0], [0, 0]
        self._map()
        self.sets, self.cur = {}, None
        self.switch(0, 0)

    BLOCKS = 'ram', 'sram', 'vram', 'cgram', 'oam', 'reg', 'dmareg', 'io', 'apu'
    WORDS = ('a', 'x', 'y', 's', 'n', 'v', 'c', 'i', 'z', 'pc', 'cyc', 'extra', 'pad', 'frames', 'nmi_flag', 'irq_flag', 'latch', 'latch7', 'vread', 'va', 'wa', 'oa', 'ca',
             'start')

    def keep(self):
        """Everything that a program can change, to come back to with `back`."""
        return ([bytes(getattr(self, k)) for k in self.BLOCKS], [getattr(self, k) for k in self.WORDS], dict(self.wide), list(self.colour), (self.db, self.d),
                (list(self.beam), list(self.second)))

    def back(self, kept):
        blocks, words, self.wide, self.colour = kept[0], kept[1], dict(kept[2]), list(kept[3])
        for k, v in zip(self.BLOCKS, blocks):
            getattr(self, k)[:] = v
        for k, v in zip(self.WORDS, words):
            setattr(self, k, v)
        self.switch(*kept[4])
        self.beam, self.second = (list(v) for v in kept[5])

    # ------------------------------------------------------------------------------------------------ memory
    def _map(self):
        ram, rom, sram = memoryview(self.ram), memoryview(self.rom), memoryview(self.sram)
        self.rp, self.wp = [None] * 2048, [None] * 2048
        size = len(rom)
        for page in range(2048):
            bank, off = page >> 3, (page & 7) << 13
            if bank in (0x7E, 0x7F):
                at = (bank & 1) << 16 | off
                self.rp[page] = self.wp[page] = ram[at:at + 8192]
                continue
            low = bank & 0x7F
            if low < 0x40 and off == 0:
                self.rp[page] = self.wp[page] = ram[:8192]
            elif low < 0x40 and off < 0x6000:
                pass
            elif self.code.hi and low < 0x40 and off == 0x6000:
                self.rp[page] = self.wp[page] = sram
            elif not self.code.hi and low >= 0x70 and off < 0x8000:
                self.rp[page] = self.wp[page] = sram
            elif self.code.hi or off >= 0x8000:
                at = (bank & 0x3F) << 16 | off if self.code.hi else low << 15 | off & 0x7FFF
                at %= size
                self.rp[page] = rom[at:at + 8192]

    def read(self, a):
        p = self.rp[a >> 13 & 2047]
        return p[a & 8191] if p is not None else self.io_read(a & 0xFFFF)

    def write(self, a, v):
        p = self.wp[a >> 13 & 2047]
        if p is not None:
            p[a & 8191] = v
        elif self.rp[a >> 13 & 2047] is None:
            self.io_write(a & 0xFFFF, v)

    def read2(self, a):
        o = a & 8191
        p = self.rp[a >> 13 & 2047]
        if p is not None and o != 8191:
            return p[o] | p[o + 1] << 8
        return self.read(a) | self.read(a + 1) << 8

    def write2(self, a, v):
        o = a & 8191
        p = self.wp[a >> 13 & 2047]
        if p is not None and o != 8191:
            p[o], p[o + 1] = v & 255, v >> 8
        else:
            self.write(a, v & 255)
            self.write(a + 1, v >> 8)

    def block(self, a, n):
        """n bytes from address a; the address wraps inside its bank, as DMA does."""
        out = bytearray()
        while n:
            p, o = self.rp[a >> 13], a & 8191
            k = min(n, 8192 - o)
            out += p[o:o + k] if p is not None else bytes(self.io_read(a + q & 0xFFFF) for q in range(k))
            n -= k
            a = a & 0xFF0000 | a + k & 0xFFFF
        return out

    # ------------------------------------------------------------------------------------------------ registers of the console
    def io_read(self, o):
        if 0x2140 <= o < 0x2180:
            return self.apu[o & 3]
        if 0x2134 <= o <= 0x2136:
            a = self.wide[0x1B]
            b = self.wide[0x1C] >> 8
            v = (a - (a >> 15 << 16)) * (b - (b >> 7 << 8))
            return v >> 8 * (o - 0x2134) & 255
        if o in (0x2139, 0x213A):
            v = self.vread >> 8 * (o == 0x213A) & 255
            if (o == 0x213A) == (self.reg[0x15] >> 7):
                a = self._va()
                self.vread = self.vram[a] | self.vram[a + 1] << 8
                self.va = self.va + (1, 32, 128, 128)[self.reg[0x15] & 3] & 0xFFFF
            return v
        if o == 0x213B:
            v = self.cgram[self.ca]
            self.ca = self.ca + 1 & 511
            return v
        if o == 0x2137:                                   # the counters of the beam, as they stand now
            t = self.cyc + self.extra - self.start
            self.beam, self.second = [t % LINE // 4, (t // LINE + SHOWN + 1) % LINES], [0, 0]
            return 0
        if o == 0x213C or o == 0x213D:
            k = o & 1
            v = self.beam[k] >> 8 * self.second[k] & 255
            self.second[k] ^= 1
            return v
        if o == 0x213F:
            self.second = [0, 0]
            return 3
        if o == 0x2180:
            v = self.ram[self.wa]
            self.wa = self.wa + 1 & 0x1FFFF
            return v
        if o == 0x4210:
            v, self.nmi_flag = self.nmi_flag << 7 | 2, 0
            return v
        if o == 0x4211:
            v, self.irq_flag = self.irq_flag << 7, 0
            return v
        if o == 0x4212:
            t = self.cyc + self.extra - self.start
            return (t // LINE < LINES - SHOWN - 1) << 7 | (t % LINE > 1096) << 6
        if 0x4214 <= o <= 0x4217:
            return self.io[o & 31]
        if o in (0x4218, 0x4219):
            return self.pad >> 8 * (o & 1) & 255
        if 0x4300 <= o < 0x4380:
            return self.dmareg[o & 127]
        return 0

    def io_write(self, o, v):
        if 0x2100 <= o < 0x2140:
            self.ppu(o & 63, v)
        elif 0x2140 <= o < 0x2180:
            self.apu[o & 3] = v
        elif o == 0x2180:
            self.ram[self.wa] = v
            self.wa = self.wa + 1 & 0x1FFFF
        elif 0x2181 <= o <= 0x2183:
            k = 8 * (o - 0x2181)
            self.wa = (self.wa & ~(255 << k) | v << k) & 0x1FFFF
        elif 0x4200 <= o < 0x4220:
            io = self.io
            io[o & 31] = v
            if o == 0x4203:
                q = io[2] * v
                io[0x16], io[0x17] = q & 255, q >> 8
                io[0x14] = v
            elif o == 0x4206:
                n = io[4] | io[5] << 8
                q, r = divmod(n, v) if v else (0xFFFF, n)
                io[0x14], io[0x15], io[0x16], io[0x17] = q & 255, q >> 8, r & 255, r >> 8
            elif o == 0x420B:
                self.dma(v)
        elif 0x4300 <= o < 0x4380:
            self.dmareg[o & 127] = v

    def _va(self):
        a, k = self.va, self.reg[0x15] >> 2 & 3
        if k == 1:
            a = a & 0xFF00 | a >> 5 & 7 | (a & 31) << 3
        elif k == 2:
            a = a & 0xFE00 | a >> 6 & 7 | (a & 63) << 3
        elif k == 3:
            a = a & 0xFC00 | a >> 7 & 7 | (a & 127) << 3
        return (a & 0x7FFF) << 1

    def ppu(self, r, v):
        reg = self.reg
        if r == 0x18 or r == 0x19:
            self.vram[self._va() + (r & 1)] = v
            if (r & 1) == reg[0x15] >> 7:
                self.va = self.va + (1, 32, 128, 128)[reg[0x15] & 3] & 0xFFFF
            return
        reg[r] = v
        if r in TWICE:
            if r < 0x15:
                self.wide[r] = v << 8 | self.latch
                self.latch = v
                if r in (0x0D, 0x0E):
                    self.wide[r + 0x100] = v << 8 | self.latch7
                    self.latch7 = v
            else:
                self.wide[r] = v << 8 | self.latch7
                self.latch7 = v
        elif r == 0x16 or r == 0x17:
            self.va = reg[0x16] | reg[0x17] << 8
            a = self._va()
            self.vread = self.vram[a] | self.vram[a + 1] << 8
        elif r == 0x21:
            self.ca = v * 2
        elif r == 0x22:
            self.cgram[self.ca] = v
            self.ca = self.ca + 1 & 511
        elif r == 0x02 or r == 0x03:
            self.oa = (reg[2] | (reg[3] & 1) << 8) * 2
        elif r == 0x04:
            if self.oa < 544:
                self.oam[self.oa] = v
            self.oa = self.oa + 1 & 1023
        elif r == 0x32:
            for k in range(3):
                if v >> 5 + k & 1:
                    self.colour[k] = v & 31

    def dma(self, which):
        for ch in range(8):
            if not which >> ch & 1:
                continue
            q = self.dmareg[16 * ch:16 * ch + 16]
            mode, port, src, n = q[0], q[1], q[2] | q[3] << 8 | q[4] << 16, (q[5] | q[6] << 8) or 0x10000
            self.extra += 8 * n
            step = (1, 0, -1, 0)[mode >> 3 & 3]
            regs = DMA_REGS[mode & 7]
            if mode & 0x80:
                for k in range(n):
                    self.write(src & 0xFF0000 | src + step * k & 0xFFFF, self.io_read(0x2100 + port + regs[k % len(regs)]))
            else:
                if step == 1:
                    data = self.block(src, n)
                elif step == 0:
                    data = bytes([self.read(src)]) * n
                else:
                    data = bytes(self.read(src & 0xFF0000 | src - k & 0xFFFF) for k in range(n))
                self._send(port, regs, data)
            if step:
                src = src + step * n & 0xFFFF
                self.dmareg[16 * ch + 2], self.dmareg[16 * ch + 3] = src & 255, src >> 8
            self.dmareg[16 * ch + 5] = self.dmareg[16 * ch + 6] = 0

    def _send(self, port, regs, data):
        n = len(data)
        if port == 0x18 and regs == (0, 1) and self.reg[0x15] == 0x80 and n % 2 == 0 and (self.va & 0x7FFF) * 2 + n <= 0x10000:
            at = (self.va & 0x7FFF) * 2
            self.vram[at:at + n] = data
            self.va = self.va + n // 2 & 0xFFFF
        elif port == 0x04 and regs[0] == 0 and len(set(regs)) == 1 and self.oa + n <= 544:
            self.oam[self.oa:self.oa + n] = data
            self.oa = self.oa + n & 1023
        elif port == 0x22 and len(set(regs)) == 1 and self.ca + n <= 512:
            self.cgram[self.ca:self.ca + n] = data
            self.ca = self.ca + n & 511
        elif port == 0x80 and self.wa + n <= 0x20000:
            self.ram[self.wa:self.wa + n] = data
            self.wa = self.wa + n & 0x1FFFF
        else:
            for k, v in enumerate(data):
                self.io_write(0x2100 + (port + regs[k % len(regs)] & 255), v)

    # ------------------------------------------------------------------------------------------------ the picture
    def snapshot(self):
        r = self.reg
        w = self.wide
        return (bytes(r[:0x34]), (w[0x0D], w[0x0F], w[0x11], w[0x13]), (w[0x0E], w[0x10], w[0x12], w[0x14]),
                (w[0x1B], w[0x1C], w[0x1D], w[0x1E], w[0x1F], w[0x20], w.get(0x10D, 0), w.get(0x10E, 0)), tuple(self.colour), bytes(self.cgram))

    def picture(self):
        """What the chip draws from: registers of every line (HDMA done) with VRAM and OAM as they are now."""
        self.lines = lines = []
        on = self.io[0x0C] if self.hdma_on else 0
        ch = []
        for k in range(8):
            if on >> k & 1:
                q = self.dmareg[16 * k:16 * k + 16]
                ch.append([q[0], q[1], q[4] << 16 | q[2] | q[3] << 8, q[7] << 16, 0, 0, False, True])       # mode, port, table, bank, address, count, repeat, alive
        last = None
        for y in range(SHOWN + 1):
            changed = y == 0
            for c in ch:
                if not c[7]:
                    continue
                regs = DMA_REGS[c[0] & 7]
                if c[5] == 0:
                    v = self.read(c[2])
                    c[2] = c[2] & 0xFF0000 | c[2] + 1 & 0xFFFF
                    if v == 0:
                        c[7] = False
                        continue
                    c[5], c[6] = v & 127 or 128, v > 128
                    if c[0] & 0x40:
                        c[4] = c[3] | self.read(c[2]) | self.read(c[2] + 1) << 8
                        c[2] = c[2] & 0xFF0000 | c[2] + 2 & 0xFFFF
                    go = True
                else:
                    go = c[6]
                if go:
                    changed = True
                    k = 4 if c[0] & 0x40 else 2
                    for r in regs:
                        self.io_write(0x2100 + (c[1] + r & 255), self.read(c[k]))
                        c[k] = c[k] & 0xFF0000 | c[k] + 1 & 0xFFFF
                c[5] -= 1
            if changed:
                last = self.snapshot()
            if y:
                lines.append(last)
        return lines

    # ------------------------------------------------------------------------------------------------ running
    def switch(self, db, d):
        self.db, self.d = db, d
        key = db << 16 | d
        cur = self.sets.get(key)
        if cur is None:
            cur = self.sets[key] = {}
        self.cur = cur

    def flags(self, pc):
        return ((128 if self.n else 0) | (64 if self.v else 0) | (32 if pc & M8 else 0) | (16 if pc & X8 else 0) | (8 if pc & DEC else 0)
                | (4 if self.i else 0) | (0 if self.z else 2) | (1 if self.c else 0))

    def setp(self, p):
        """Take a flags byte; returns the bits of the key that go with it."""
        self.n, self.v, self.i, self.z, self.c = p & 128, p & 64, p & 4, not p & 2, p & 1
        if p & 16:
            self.x &= 255
            self.y &= 255
        return (M8 if p & 32 else 0) | (X8 if p & 16 else 0) | (DEC if p & 8 else 0)

    def interrupt(self, vector):
        ram, s, pc = self.ram, self.s, self.pc
        ram[s], ram[s - 1], ram[s - 2], ram[s - 3] = pc >> 16 & 255, pc >> 8 & 255, pc & 255, self.flags(pc)
        self.s, self.i = s - 4, 4
        self.pc = self.read(vector) | self.read(vector + 1) << 8 | pc & (M8 | X8)

    start = 0

    def run(self, until):
        """Run to the given clock."""
        self.lim = until
        pc = self.pc
        try:
            while self.cyc < self.lim:
                if self.extra:
                    self.cyc += self.extra
                    self.extra = 0
                    continue
                f = self.cur.get(pc)
                if f is None:
                    f = self.compile(pc)
                self.pc = pc
                pc = f(self)
        finally:
            self.pc = pc

    def frame(self, picture=True):
        """One frame, from the start of the vertical pause to the end of the picture."""
        t = self.start = self.cyc
        self.nmi_flag = 1
        if self.io[0] & 0x80:
            self.interrupt(0xFFEA)
        self.run(t + LINE * (LINES - SHOWN - 1))
        self.nmi_flag = 0
        if picture:
            self.picture()
        if self.io[0] & 0x30 and not self.i:
            line = min((self.io[9] | (self.io[10] & 1) << 8), SHOWN) if self.io[0] & 0x20 else 0
            self.run(t + LINE * (LINES - SHOWN - 1 + line))
            self.irq_flag = 1
            if not self.i:
                self.interrupt(0xFFEE)
        self.run(t + LINE * LINES)
        self.frames += 1

    def begin(self, at, a=None, x=None, y=None, m8=True, x8=False, far=True, db=None, d=None):
        """Put a call of the routine at `at` on the stack; it goes back to STOP."""
        for k, v in (('a', a), ('x', x), ('y', y)):
            if v is not None:
                setattr(self, k, v)
        self.switch(self.db if db is None else db, self.d if d is None else d)
        s, ram, back = self.s, self.ram, STOP - 1
        if far:
            ram[s] = 0
            s -= 1
        ram[s], ram[s - 1] = back >> 8, back & 255
        self.s = s - 2
        if not far:                                       # a near return stays in its bank: catch it there
            self.hooks[at & 0xFF0000 | STOP] = _stop
        self.pc = at | (M8 if m8 else 0) | (X8 if x8 else 0)

    def call(self, at, frames=600, **k):
        """Call a routine and run until it returns, frames passing meanwhile; the number of frames it took."""
        self.begin(at, **k)
        n = 0
        try:
            while n < frames:
                self.frame(k.get('picture', False))
                n += 1
        except Stop:
            return n
        raise Trap('%06X has not returned after %d frames; at %06X' % (at, frames, self.pc & 0xFFFFFF))

    # ------------------------------------------------------------------------------------------------ from 65C816 to Python
    def compile(self, key):
        pc = key & 0xFFFFFF
        hook, watch = self.hooks.get(pc), self.watch.get(pc)
        if hook:
            f = hook
        elif watch:                                       # look, then go on
            go = Block(self, key).function()

            def f(m):
                watch(m)
                return go(m)
        elif pc & 0xFFFF == STOP:
            f = _stop
        else:
            f = Block(self, key).function()
            if in_ram(pc):
                return f                                  # code in RAM may change: made anew every time
        self.cur[key] = f
        return f


def in_ram(pc):
    return pc >> 16 in (0x7E, 0x7F) or pc & 0xFFFF < 0x2000 and pc >> 16 & 0x7F < 0x40


def _stop(m):
    raise Stop


def ret_far(m):
    """A hook that returns at once from a routine called with JSL."""
    r, s = m.ram, m.s
    m.s = s + 3
    m.cyc += 60
    return (r[s + 3] << 16 | (r[s + 1] | r[s + 2] << 8) + 1 & 0xFFFF) | m.pc & (M8 | X8 | DEC)


def ret_near(m):
    r, s = m.ram, m.s
    m.s = s + 2
    m.cyc += 60
    return (m.pc & 0xFF0000 | (r[s + 1] | r[s + 2] << 8) + 1 & 0xFFFF) | m.pc & (M8 | X8 | DEC)


def adc_dec(a, v, c, w, sub):
    """Decimal ADC or SBC over w digits: (result, carry, overflow)."""
    top = 10 ** w
    x, y = (sum((n >> 4 * k & 15) * 10 ** k for k in range(w)) for n in (a, v))
    t = x - y - (1 - c) if sub else x + y + c
    c = int(t >= 0) if sub else int(t >= top)
    t %= top
    return sum((t // 10 ** k % 10) << 4 * k for k in range(w)), c, 0


LIMIT = 48                                                # instructions of a block
COND = {'BEQ': 'not z', 'BNE': 'z', 'BMI': 'n', 'BPL': 'not n', 'BCC': 'not c', 'BCS': 'c', 'BVC': 'not v', 'BVS': 'v'}
SETS_NZ = {'LDA', 'LDX', 'LDY', 'AND', 'ORA', 'EOR', 'ADC', 'SBC', 'CMP', 'CPX', 'CPY', 'INC', 'DEC', 'INX', 'INY', 'DEX', 'DEY', 'ASL', 'LSR', 'ROL', 'ROR',
           'TAX', 'TAY', 'TXA', 'TYA', 'TXY', 'TYX', 'TSX', 'TDC', 'TSC', 'TCD', 'PLA', 'PLX', 'PLY', 'PLD', 'PLB', 'XBA', 'BIT'}
USES_NZ = {'PHP', 'BEQ', 'BNE', 'BMI', 'BPL', 'TSB', 'TRB', 'REP', 'SEP', 'JSR', 'JSL', 'RTS', 'RTL', 'RTI', 'JMP', 'JML', 'BRK', 'COP', 'MVN', 'MVP', 'WAI', 'STP', 'XCE',
           'BCC', 'BCS', 'BVC', 'BVS', 'PLB', 'PLD', 'TCD', 'BIT'}
ENV = {'STOP': Stop, 'TRAP': Trap, 'adc_dec': adc_dec}


class Block:
    """One run of instructions as a Python function: takes the machine, returns the key of what comes next."""

    def __init__(self, m, key):
        self.m, self.key = m, key
        self.db, self.d = m.db, m.d
        self.out, self.cyc = [], 0
        self.loop = False

    def fetch(self, pc, m8, x8):
        M = self.m
        if in_ram(pc):
            q = D.Rom.__new__(D.Rom)
            q.b = bytes(M.block(pc, 4)) + bytes(4)
            q.off = lambda a: a - pc
            return D.decode(q, pc, m8, x8)
        return D.decode(self.m.code, pc, m8, x8)

    # -- places: ('k', value) known byte(s) of ROM, ('r', index expression) RAM, ('e', address expression) anything
    def place(self, mode, v, x8):
        d, db, M = self.d, self.db, self.m
        idx = {'x': 'x', 'y': 'y'}
        if mode in ('d', 'dx', 'dy'):
            k = d + v & 0xFFFF
            if mode == 'd':
                return self.known(k)
            r = idx[mode[1]]
            return ('r', '%d+%s' % (k, r)) if x8 and k + 257 < 0x2000 else ('e', '%d+%s&65535' % (k, r))
        if mode in ('a', 'ax', 'ay', 'l', 'lx'):
            k = v if mode[0] == 'l' else db << 16 | v
            if mode in ('a', 'l'):
                return self.known(k)
            return self.indexed(k, idx[mode[1]], x8)
        if mode in ('di', 'diy', 'dxi', 'dil', 'dily'):
            k = d + v & 0xFFFF
            if mode == 'dxi':
                p = 'rd2(%d+x&65535)' % k
            else:
                p = self.get(self.known(k), 2)
            if mode[:3] == 'dil':
                p = '(%s|%s<<16)' % (p, self.get(self.known(k + 2 & 0xFFFF), 1))
            else:
                p = '(%d|%s)' % (db << 16, p)
            return 'e', p + ('+y' if mode[-1] == 'y' else '')
        if mode == 's':
            return 'r', 's+%d' % v
        if mode == 'siy':
            return 'e', '(%d|R[s+%d]|R[s+%d]<<8)+y' % (db << 16, v, v + 1)
        raise Trap('mode ' + mode)

    def known(self, k):
        bank, w = k >> 16, k & 0xFFFF
        if bank in (0x7E, 0x7F):
            return 'r', str(k - 0x7E0000)
        if bank & 0x7F < 0x40 and w < 0x2000:
            return 'r', str(w)
        p = self.m.rp[k >> 13]
        if p is not None and self.m.wp[k >> 13] is None and w & 8191 < 8190:
            return 'k', k
        return 'e', str(k)

    def indexed(self, k, r, x8):
        bank, w = k >> 16, k & 0xFFFF
        most = 257 if x8 else 65536
        if bank == 0x7E or bank == 0x7F and w + most < 0x10000:
            return 'r', '%d+%s' % (k - 0x7E0000, r)
        if bank & 0x7F < 0x40 and w + most < 0x2000:
            return 'r', '%d+%s' % (w, r)
        if bank >= 0xC0 and self.m.code.hi and (k - 0xC00000) + most < len(self.m.rom):
            return 'o', '%d+%s' % (k - 0xC00000, r)
        return 'e', '%d+%s' % (k, r)

    def get(self, place, n):
        kind, e = place
        if kind == 'k':
            v = self.m.read(e) | (self.m.read(e + 1) << 8 if n == 2 else 0)
            return str(v)
        if kind in 'ro':
            t = 'R' if kind == 'r' else 'O'
            if n == 1:
                return '%s[%s]' % (t, e)
            return '(%s[%s]|%s[%s]<<8)' % (t, e, t, self.plus(e))
        return ('rd(%s)' if n == 1 else 'rd2(%s)') % e

    @staticmethod
    def plus(e):
        head, sep, tail = e.partition('+')
        return str(int(head) + 1) + sep + tail if head.isdigit() else e + '+1'

    def put(self, place, n, v):
        kind, e = place
        if kind == 'k' or kind == 'o':
            return
        if kind == 'r':
            if n == 1:
                self.line('R[%s]=%s' % (e, v))
            elif v == '0':
                self.line('R[%s]=0;R[%s]=0' % (e, self.plus(e)))
            else:
                self.line('t=%s;R[%s]=t&255;R[%s]=t>>8' % (v, e, self.plus(e)))
        else:
            self.line(('wr(%s,%s)' if n == 1 else 'wr2(%s,%s)') % (e, v))

    def line(self, s):
        self.out.append(self.pad + s)

    def nz(self, e, w8):
        if self.live:
            self.line('z=%s;n=z&%d' % (e, 128 if w8 else 32768))

    def leave(self, target):
        """End of the block, or of one way through it."""
        self.line('@SAVE@')
        self.line('M.cyc%s' % ('=q+%d' % self.cyc if self.loop else '+=%d' % self.cyc))
        self.line('return ' + target)

    def scan(self, pc, m8, x8, dec):
        """The instructions of the block with the widths each runs under."""
        seq, seen = [], set()
        home = in_ram(pc)
        while len(seq) < LIMIT:
            if pc in seen or seq and (pc in self.m.hooks or pc in self.m.watch or in_ram(pc) and not home):
                return seq, ('go', pc, m8, x8, dec)
            seen.add(pc)
            n, name, mode, v = self.fetch(pc, m8, x8)
            nxt = pc & 0xFF0000 | pc + n & 0xFFFF
            seq.append((pc, name, mode, v, m8, x8, dec, nxt))
            if name == 'REP':
                m8, x8, dec = m8 and not v & 32, x8 and not v & 16, dec and not v & 8
            elif name == 'SEP':
                m8, x8, dec = m8 or bool(v & 32), x8 or bool(v & 16), dec or bool(v & 8)
            elif name == 'CLD':
                dec = False
            elif name == 'SED':
                dec = True
            elif name == 'BRA':
                nxt = pc & 0xFF0000 | pc + 2 + (v - 256 if v > 127 else v) & 0xFFFF
            elif name == 'BRL':
                nxt = pc & 0xFF0000 | pc + 3 + v & 0xFFFF
            elif name == 'JMP' and mode == 'a':
                nxt = pc & 0xFF0000 | v
            elif name in ('JML', 'JSL') and mode == 'l':
                nxt = v
            elif name == 'JSR' and mode == 'a':
                nxt = pc & 0xFF0000 | v
            elif name in ('RTS', 'RTL', 'RTI', 'JMP', 'JML', 'JSR', 'PLP', 'PLB', 'PLD', 'TCD', 'MVN', 'MVP', 'WAI', 'STP', 'BRK', 'COP', 'XCE', 'WDM'):
                return seq, None
            pc = nxt
        return seq, ('go', pc, m8, x8, dec)

    @staticmethod
    def state(pc, m8, x8, dec):
        return pc | (M8 if m8 else 0) | (X8 if x8 else 0) | (DEC if dec else 0)

    def function(self):
        key = self.key
        seq, end = self.scan(key & 0xFFFFFF, bool(key & M8), bool(key & X8), bool(key & DEC))
        back = [k for k, (pc, name, mode, v, m8, x8, dec, nxt) in enumerate(seq)
                if name in COND and self.state(pc & 0xFF0000 | nxt + (v - 256 if v > 127 else v) & 0xFFFF, m8, x8, dec) == key]
        if back:                                          # a loop to the block's own start stays inside the function
            seq, end = seq[:back[-1] + 1], None
            last = seq[-1]
            end = 'go', last[7], last[4], last[5], last[6]
            self.loop = True
        self.pad = '  ' if self.loop else ' '
        idle = self.loop and len(back) == 1 and all(s[1] in ('LDA', 'LDX', 'LDY', 'CMP', 'CPX', 'CPY', 'BIT', 'AND', 'NOP') or k == back[0] for k, s in enumerate(seq))
        # which N and Z are read before the next instruction sets them
        live, need = [False] * len(seq), True
        for k in range(len(seq) - 1, -1, -1):
            name = seq[k][1]
            live[k] = need
            if name in USES_NZ:
                need = True
            elif name in SETS_NZ:
                need = False
        for k, step in enumerate(seq):
            self.live = live[k]
            self.step(k, step, idle)
        if end:
            self.leave(str(self.state(*end[1:])))
        text = '\n'.join(self.out)
        import re
        names = set(re.findall(r'(?<![\w.])(al|ah|x|y|s|n|z|c|v)(?!\w)', text))
        used = [r for r in ('x', 'y', 's', 'n', 'z', 'c', 'v') if r in names]
        written = [r for r in used if re.search(r'(?<![\w.])%s(?:,\w+)*(=|\+=|-=|&=)(?!=)|(?<![\w.])\w+(?:,\w+)*,%s=(?!=)' % (r, r), text)]
        acc = 'al' in names or 'ah' in names
        accw = bool(re.search(r'(?<![\w.])a[lh](=|\+=|,\w+=)(?!=)', text))
        head = ['def f(M):', ' R=M.ram;O=M.rom;rd=M.read;rd2=M.read2;wr=M.write;wr2=M.write2']
        if used:
            head.append(' ' + ';'.join('%s=M.%s' % (r, r) for r in used))
        if acc:
            head.append(' al=M.a;ah=al&65280;al&=255')
        if self.loop:
            head.append(' q=M.cyc;lim=M.lim')
            head.append(' while 1:')
        save = ';'.join(['M.%s=%s' % (r, r) for r in written] + (['M.a=ah|al'] if accw else [])) or 'pass'
        env = dict(ENV)
        exec('\n'.join(head) + '\n' + text.replace('@SAVE@', save), env)
        f = env['f']
        f.source = text
        return f

    def branch(self, cond, target, idle):
        if self.loop and target == self.key:
            self.line('if %s:' % cond)
            self.pad += ' '
            outside = any('rd(' in q or 'rd2(' in q for q in self.out)
            if idle and not outside:                      # waits for an interrupt to change the memory
                self.line('q=max(q,lim)')
            else:
                self.line('q+=%d%s' % (self.cyc + 6, ';M.cyc=q' if outside else ''))
            self.line('if q<lim and not M.extra: continue')
            self.line('@SAVE@')
            self.line('M.cyc=q')
            self.line('return %d' % target)
            self.pad = self.pad[:-1]
            return
        self.line('if %s:' % cond)
        self.pad += ' '
        self.leave(str(target))
        self.pad = self.pad[:-1]

    def step(self, k, ins, idle):
        pc, name, mode, v, m8, x8, dec, nxt = ins
        L, get, M = self.line, self.get, self.m
        n = 1 if m8 else 2
        xn = 1 if x8 else 2
        full, xfull = (255, 65535)[not m8], (255, 65535)[not x8]
        self.cyc += (6 if pc >= 0xC00000 else 8) * (nxt - pc if 0 < nxt - pc < 5 and name not in COND else 2) + 6
        st = lambda p: self.state(p, m8, x8, dec)
        A = 'al' if m8 else '(ah|al)'

        def seta(e):
            if m8:
                L('al=%s' % e)
                self.nz('al', True)
            elif self.live:
                L('t=%s;al=t&255;ah=t&65280;z=t;n=t&32768' % e)
            else:
                L('t=%s;al=t&255;ah=t&65280' % e)

        def operand(size):
            if mode in ('m', 'x'):
                return str(v)
            self.cyc += 8 * size
            return get(self.place(mode, v, x8), size)
        if name in COND:
            self.branch(COND[name], st(pc & 0xFF0000 | pc + 2 + (v - 256 if v > 127 else v) & 0xFFFF), idle)
        elif name == 'LDA':
            seta(operand(n))
        elif name in ('LDX', 'LDY'):
            r = name[2].lower()
            L('%s=%s' % (r, operand(xn)))
            self.nz(r, x8)
        elif name in ('STA', 'STX', 'STY', 'STZ'):
            size = xn if name in ('STX', 'STY') else n
            self.cyc += 8 * size
            self.put(self.place(mode, v, x8), size, {'STA': A, 'STX': 'x', 'STY': 'y', 'STZ': '0'}[name])
        elif name in ('AND', 'ORA', 'EOR'):
            seta('%s%s%s' % (A, {'AND': '&', 'ORA': '|', 'EOR': '^'}[name], operand(n)))
        elif name in ('ADC', 'SBC'):
            top = 128 if m8 else 32768
            L('w=%s' % operand(n))
            if dec:
                L('t,c,v=adc_dec(%s,w,int(bool(c)),%d,%s)' % (A, 2 * n, name == 'SBC'))
            else:
                if name == 'SBC':
                    L('w^=%d' % full)
                L('u=%s;t=u+w+(1 if c else 0);v=~(u^w)&(u^t)&%d;c=t>>%d;t&=%d' % (A, top, 8 * n, full))
            seta('t')
        elif name in ('CMP', 'CPX', 'CPY'):
            r, size, f8 = {'CMP': (A, n, m8), 'CPX': ('x', xn, x8), 'CPY': ('y', xn, x8)}[name]
            L('t=%s-%s;c=t>=0' % (r, operand(size)))
            self.nz('t&%d' % (255 if f8 else 65535), f8)
        elif name == 'BIT':
            e = operand(n)
            L('t=%s;z=t&%s' % (e, A))
            if mode != 'm':
                L('n=t&%d;v=t&%d' % ((128, 64) if m8 else (32768, 16384)))
        elif name in ('INC', 'DEC', 'ASL', 'LSR', 'ROL', 'ROR', 'TSB', 'TRB'):
            top = 128 if m8 else 32768
            if mode == 'A':
                e = A
            else:
                self.cyc += 16 * n
                p = self.place(mode, v, x8)
                if p[0] == 'e' and not p[1].isdigit():
                    L('p=%s' % p[1])
                    p = 'e', 'p'
                e = get(p, n)
            if name in ('TSB', 'TRB'):
                L('t=%s;z=t&%s' % (e, A))
                L('t%s' % ('|=%s' % A if name == 'TSB' else '&=~%s' % A))
            elif name in ('INC', 'DEC'):
                L('t=%s%s1&%d' % (e, '+' if name == 'INC' else '-', full))
            elif name == 'ASL':
                L('t=%s;c=t&%d;t=t<<1&%d' % (e, top, full))
            elif name == 'LSR':
                L('t=%s;c=t&1;t>>=1' % e)
            elif name == 'ROL':
                L('t=%s;u=1 if c else 0;c=t&%d;t=t<<1&%d|u' % (e, top, full))
            else:
                L('t=%s;u=%d if c else 0;c=t&1;t=t>>1|u' % (e, top))
            if mode == 'A':
                seta('t')
            else:
                if name not in ('TSB', 'TRB'):
                    self.nz('t', m8)
                self.put(p, n, 't')
        elif name in ('INX', 'INY', 'DEX', 'DEY'):
            r = name[2].lower()
            L('%s=%s%s1&%d' % (r, r, '+' if name[0] == 'I' else '-', xfull))
            self.nz(r, x8)
        elif name in ('TAX', 'TAY'):
            r = name[2].lower()
            L('%s=%s' % (r, 'al' if x8 else 'ah|al'))
            self.nz(r, x8)
        elif name in ('TXA', 'TYA'):
            seta(name[1].lower() + ('&255' if m8 and not x8 else ''))
        elif name in ('TXY', 'TYX'):
            L('%s=%s' % (name[2].lower(), name[1].lower()))
            self.nz(name[2].lower(), x8)
        elif name == 'TXS':
            L('s=x' if not x8 else 's=s&65280|x')
        elif name == 'TSX':
            L('x=s' + ('&255' if x8 else ''))
            self.nz('x', x8)
        elif name in ('TDC', 'TSC'):
            L('t=%s;al=t&255;ah=t&65280' % (self.d if name == 'TDC' else 's'))
            self.nz('t', False)
        elif name == 'TCS':
            L('s=ah|al')
        elif name == 'XBA':
            L('al,ah=ah>>8,al<<8')
            self.nz('al', True)
        elif name in ('CLC', 'SEC'):
            L('c=%d' % (name == 'SEC'))
        elif name in ('CLI', 'SEI'):
            L('M.i=%d' % (4 if name == 'SEI' else 0))
        elif name == 'CLV':
            L('v=0')
        elif name in ('CLD', 'SED', 'NOP', 'WDM', 'BRA', 'BRL'):
            pass
        elif name in ('REP', 'SEP'):
            on = name == 'SEP'
            if v & 1:
                L('c=%d' % on)
            if v & 2:
                L('z=%d' % (not on))
            if v & 128:
                L('n=%d' % on)
            if v & 64:
                L('v=%d' % on)
            if v & 4:
                L('M.i=%d' % (4 * on))
            if v & 16 and on and not x8:
                L('x&=255;y&=255')
        elif name in ('PHA', 'PHX', 'PHY'):
            size = n if name == 'PHA' else xn
            r = {'PHA': A, 'PHX': 'x', 'PHY': 'y'}[name]
            self.push(r, size)
        elif name == 'PHB':
            self.push(str(self.db), 1)
        elif name == 'PHK':
            self.push(str(pc >> 16), 1)
        elif name == 'PHD':
            self.push(str(self.d), 2)
        elif name == 'PEA':
            self.push(str(v), 2)
        elif name == 'PEI':
            self.push(get(self.known(self.d + v & 0xFFFF), 2), 2)
        elif name == 'PER':
            self.push(str(pc + 3 + v & 0xFFFF), 2)
        elif name == 'PHP':
            L('t=(128 if n else 0)|(64 if v else 0)|(0 if z else 2)|(1 if c else 0)|M.i|%d' % ((32 if m8 else 0) | (16 if x8 else 0) | (8 if dec else 0)))
            self.push('t', 1)
        elif name in ('PLA', 'PLX', 'PLY'):
            size = n if name == 'PLA' else xn
            L('s+=%d' % size)
            e = 'R[s]' if size == 1 else '(R[s-1]|R[s]<<8)'
            if name == 'PLA':
                seta(e)
            else:
                r = name[2].lower()
                L('%s=%s' % (r, e))
                self.nz(r, x8)
        elif name == 'PLP':
            L('s+=1;t=R[s]')
            L('@SAVE@')
            L('M.cyc+=%d' % self.cyc)
            L('return %d|M.setp(t)' % nxt)
        elif name in ('PLB', 'PLD', 'TCD'):
            if name == 'PLB':
                L('s+=1;t=R[s]')
            elif name == 'PLD':
                L('s+=2;t=R[s-1]|R[s]<<8')
            else:
                L('t=ah|al')
            self.nz('t', name == 'PLB')
            L('M.switch(%s)' % ('t,%d' % self.d if name == 'PLB' else '%d,t' % self.db))
            self.leave(str(st(nxt)))
        elif name == 'XCE':
            L('if c: raise TRAP("emulation mode at %06X")' % pc)
            L('c=0')
            self.leave(str(st(nxt)))
        elif name in ('MVN', 'MVP'):
            dst, src = v & 255, v >> 8
            L('t=ah|al')
            if name == 'MVN':
                L('for k in range(t+1): wr(%d|(y+k&%d),rd(%d|(x+k&%d)))' % (dst << 16, xfull, src << 16, xfull))
                L('x=x+t+1&%d;y=y+t+1&%d' % (xfull, xfull))
            else:
                L('for k in range(t+1): wr(%d|(y-k&%d),rd(%d|(x-k&%d)))' % (dst << 16, xfull, src << 16, xfull))
                L('x=x-t-1&%d;y=y-t-1&%d' % (xfull, xfull))
            L('al=255;ah=65280;M.extra+=54*(t+1)')
            L('M.switch(%d,%d)' % (dst, self.d))
            self.leave(str(st(nxt)))
        elif name in ('JSR', 'JSL'):
            back = pc + len_of(name, mode) - 1
            if name == 'JSL':
                self.push(str(pc >> 16), 1)
            self.push(str(back & 0xFFFF), 2)
            if mode == 'axi':
                L('t=rd2(%d+x)' % (pc & 0xFF0000 | v))
                self.leave('%d|t' % st(pc & 0xFF0000))
        elif name in ('JMP', 'JML') and mode != 'a' and mode != 'l':
            if mode == 'axi':
                L('t=rd2(%d+x)' % (pc & 0xFF0000 | v))
                self.leave('%d|t' % st(pc & 0xFF0000))
            elif mode == 'ai':
                L('t=rd2(%d)' % v)
                self.leave('%d|t' % st(pc & 0xFF0000))
            else:
                L('t=rd2(%d)|rd(%d)<<16' % (v, v + 2))
                self.leave('%d|t' % st(0))
        elif name in ('JMP', 'JML'):
            pass
        elif name == 'RTS':
            L('s+=2;t=(R[s-1]|R[s]<<8)+1&65535')
            self.leave('%d|t' % st(pc & 0xFF0000))
        elif name == 'RTL':
            L('s+=3;t=R[s]<<16|(R[s-2]|R[s-1]<<8)+1&65535')
            self.leave('%d|t' % st(0))
        elif name == 'RTI':
            L('s+=4;t=R[s]<<16|R[s-1]<<8|R[s-2];w=R[s-3]')
            L('@SAVE@')
            L('M.cyc+=%d' % self.cyc)
            L('return t|M.setp(w)')
        elif name == 'WAI':
            L('M.cyc=M.lim')
            L('@SAVE@')
            L('return %d' % st(nxt))
        else:
            L('raise TRAP("%s at %06X")' % (name, pc))

    def push(self, e, size):
        if size == 1:
            self.line('R[s]=%s;s-=1' % e)
        elif e.isdigit():
            self.line('R[s]=%d;R[s-1]=%d;s-=2' % (int(e) >> 8, int(e) & 255))
        else:
            self.line('t=%s;R[s]=t>>8;R[s-1]=t&255;s-=2' % e)


def len_of(name, mode):
    return 4 if name == 'JSL' else 3


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('rom')
    A.add_argument('at')
    A.add_argument('--m', type=int, default=8)
    A.add_argument('--x', type=int, default=16)
    A.add_argument('--a', type=lambda v: int(v, 0), default=0)
    A.add_argument('--frames', type=int, default=60)
    a = A.parse_args()
    m = Machine(open(a.rom, 'rb').read())
    print('frames', m.call(D.addr(a.at), frames=a.frames, a=a.a, m8=a.m == 8, x8=a.x == 8))
    print('A %04X  X %04X  Y %04X  S %04X  D %04X  B %02X' % (m.a, m.x, m.y, m.s, m.d, m.db))


if __name__ == '__main__':
    main()
