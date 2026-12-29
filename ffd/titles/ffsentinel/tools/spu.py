#!/usr/bin/env python3
"""The sound chip of the PlayStation, as far as sounds and songs without echo need it: 24 voices that play packed waves from the chip's own
memory with pitch, envelope and two loudnesses, noise, and a voice that bends the next one's pitch.

  from spu import Spu
  s = Spu(); s.load(0x1010, waves); s.write(0x1F801C00, 0x3FFF); ...; left_right = s.run(735)

`write` takes the 16-bit registers at their addresses (1F801C00 to 1F801DFF), so a driver of a game that runs on the bench of `r3000.py`
can play into it: `machine.io = spu.io`. `run(n)` gives n pairs of samples at 44,100 a second.
Left out: the echo (its registers are kept and do nothing), sweeping loudness (counted in `swept`), the chip's reading of a CD.
The curve between samples is made by the known formula of the chip's table, not copied from it; it differs by a few parts in 32,768.

  python3 -B tools/spu.py            # its own test, no game needed
"""
import math
import struct
import sys

BASE = 0x1F801C00
FILTERS = (0, 0), (60, 0), (115, -52), (98, -55), (122, -60)


def _curve():
    t = [0.0] * 512
    for n in range(512):
        k = 0.5 + n; s = math.sin(math.pi * k * 2.048 / 1024); a = (math.cos(math.pi * k * 2 / 1023) - 1) * .5; b = (math.cos(math.pi * k * 4 / 1023) - 1) * .08; t[511 - n] = s * (a + b + 1) / k
    for p in range(128):                                                       # the four that meet at a place make a whole
        whole = t[p] + t[p + 256] + t[511 - p] + t[255 - p]
        for i in (p, p + 256, 511 - p, 255 - p): t[i] /= whole
    return t


CURVE = _curve()


def block(b, at, old, older):
    """28 samples of a block of 16 bytes and its flags (1 the wave ends here, 2 it goes on at the repeat, 4 the repeat begins here)."""
    shift, f = b[at] & 15, min(4, b[at] >> 4 & 7); p, q = FILTERS[f]; out = []; shift = 9 if shift > 12 else shift
    for i in range(28):
        v = b[at + 2 + (i >> 1)] >> 4 * (i & 1) & 15; v = (v - 16 * (v > 7) << 12) >> shift; v = max(-32768, min(32767, v + (old * p + older * q + 32 >> 6))); older, old = old, v; out.append(v)
    return out, b[at + 1], old, older


class Envelope:
    """Loudness of a voice, 0 to 7FFFh, step by step."""
    def __init__(self): self.level, self.phase, self.wait = 0, 'off', 0

    def rate(self, shift, step, down, curved):
        """(steps to wait, change) at this level."""
        wait = 1 << max(0, shift - 11); much = (step - 8 if down else 7 - step) << max(0, 11 - shift)
        if curved and not down and self.level > 0x6000: wait *= 4
        if curved and down: much = much * self.level >> 15
        return wait, much

    def step(self, a, b):
        if self.phase == 'off': return
        if self.phase == 'attack': r = a >> 10 & 31, a >> 8 & 3, False, a >> 15
        elif self.phase == 'decay': r = a >> 4 & 15, 0, True, 1
        elif self.phase == 'sustain': r = b >> 8 & 31, b >> 6 & 3, b >> 14 & 1, b >> 15
        else: r = b & 31, 0, True, b >> 5 & 1
        if self.phase == 'sustain' and r[0] == 31 and r[1] == 3: return           # the slowest of all stands still
        wait, much = self.rate(*r); self.wait += 1
        if self.wait < wait: return
        self.wait = 0; self.level = max(0, min(0x7FFF, self.level + much))
        if self.phase == 'attack' and self.level == 0x7FFF: self.phase = 'decay'
        if self.phase == 'decay' and self.level <= ((a & 15) + 1) * 0x800: self.phase = 'sustain'
        if self.phase == 'release' and self.level == 0: self.phase = 'off'


class Voice:
    def __init__(self): self.env = Envelope(); self.at = self.back = 0; self.back_set = False; self.place = 0; self.old = self.older = 0; self.ring = [0, 0, 0]; self.now = []; self.stops = False


class Spu:
    def __init__(self):
        self.ram = bytearray(0x80000); self.regs = [0] * 256; self.voices = [Voice() for _i in range(24)]; self.noise, self.noise_wait = 1, 0; self.swept = 0; self.begun = 0

    def load(self, at, data): self.ram[at:at + len(data)] = data

    def io(self, address, size, value=None):
        """For r3000.Machine.io: registers of the chip are kept and act, all others answer 0."""
        if not BASE <= address < BASE + 0x200: return 0
        if value is None:
            v = sum(self.regs[(address - BASE >> 1) + k] << 16 * k for k in range(2 if size == 4 else 1))
            return self.regs[0x1AA >> 1] & 0x3F if address == 0x1F801DAE else v
        for k in range(2 if size == 4 else 1): self.write(address + 2 * k, value >> 16 * k & 0xFFFF)

    def write(self, address, v):
        i = address - BASE >> 1; self.regs[i] = v & 0xFFFF; r = address - BASE
        if r < 0x180 and r & 15 == 14: self.voices[r >> 4].back = v * 8; self.voices[r >> 4].back_set = True
        elif r < 0x180 and r & 15 in (0, 2) and v & 0x8000: self.swept += 1
        elif r in (0x188, 0x18A):
            for k in range(16):
                n = k + 16 * (r == 0x18A)
                if v >> k & 1 and n < 24: self.on(n)
        elif r in (0x18C, 0x18E):
            for k in range(16):
                n = k + 16 * (r == 0x18E)
                if v >> k & 1 and n < 24 and self.voices[n].env.phase != 'off': self.voices[n].env.phase = 'release'; self.voices[n].env.wait = 0

    def on(self, n):
        v = self.voices[n]; self.begun += 1; v.at = self.regs[8 * n + 3] * 8; v.back = v.at; v.back_set = False; v.place = 0; v.old = v.older = 0; v.ring = [0, 0, 0]; v.now = []; v.env.level = 0; v.env.phase = 'attack'; v.env.wait = 0
        self.fetch(v)

    def fetch(self, v):
        """The next block of a voice's wave."""
        at = v.at & 0x7FFF0; samples, flags, v.old, v.older = block(self.ram, at, v.old, v.older); v.now = v.ring + samples
        if flags & 4 and not v.back_set: v.back = at
        v.at = v.back if flags & 1 else at + 16; v.stops = flags & 3 == 1          # an end without a repeat silences the voice behind this block

    def run(self, n):
        """n pairs (left, right), each -32768 to 32767."""
        r = self.regs; out = []; big = [((x & 0x7FFF) << 1 ^ 0x8000) - 0x8000 for x in (r[0x180 >> 1], r[0x182 >> 1])]; bent = r[0x190 >> 1] | r[0x192 >> 1] << 16; noisy = r[0x194 >> 1] | r[0x196 >> 1] << 16; control = r[0x1AA >> 1]
        side = [[((x & 0x7FFF) << 1 ^ 0x8000) - 0x8000 for x in (r[8 * i], r[8 * i + 1])] for i in range(24)]
        for _k in range(n):
            self.noise_wait += 4 + (control >> 8 & 3)
            if self.noise_wait >= 0x8000 >> (control >> 10 & 15) and noisy:
                self.noise_wait = 0; x = self.noise; self.noise = (x << 1 | (x >> 15 ^ x >> 12 ^ x >> 11 ^ x >> 10 ^ 1) & 1) & 0xFFFF
            left = right = 0; before = 0
            for i, v in enumerate(self.voices):
                if v.env.phase == 'off': before = 0; continue
                p = v.place >> 12; w = v.now; f = v.place >> 4 & 255
                x = (self.noise ^ 0x8000) - 0x8000 if noisy >> i & 1 else CURVE[255 - f] * w[p] + CURVE[511 - f] * w[p + 1] + CURVE[256 + f] * w[p + 2] + CURVE[f] * w[p + 3]
                x = x * v.env.level / 32768; v.env.step(r[8 * i + 4], r[8 * i + 5]); left += x * side[i][0]; right += x * side[i][1]
                pitch = r[8 * i + 2]
                if bent >> i & 1 and i: pitch = max(0, int(((pitch ^ 0x8000) - 0x8000) * (before + 32768) / 32768)) & 0xFFFF
                before = x; v.place += min(pitch, 0x4000)
                while v.place >> 12 >= 28:
                    v.place -= 28 << 12; v.ring = w[28:31]
                    if v.stops: v.env.phase = 'off'; v.env.level = 0; break
                    self.fetch(v); w = v.now
            out.append((max(-32768, min(32767, int(left / 32768 * big[0] / 32768))), max(-32768, min(32767, int(right / 32768 * big[1] / 32768)))))
        return out


def wav(pairs, rate=44100):
    """The bytes of a WAV file, two channels, 16 bits."""
    d = b''.join(struct.pack('<2h', *p) for p in pairs); return b'RIFF' + struct.pack('<I', 36 + len(d)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 2, rate, 4 * rate, 4, 16) + b'data' + struct.pack('<I', len(d)) + d


def test(say=print):
    """A made-up wave: a square of 28 samples that repeats. Its loudness, pitch, envelope and end must be what the registers say."""
    s = Spu(); wave = bytes([0, 4]) + b'\x77' * 7 + b'\x99' * 7 + bytes([0, 3]) + b'\x77' * 7 + b'\x99' * 7; s.load(0x1010, wave)
    for a, v in ((0x1F801D80, 0x3FFF), (0x1F801D82, 0x3FFF), (0x1F801C00, 0x3FFF), (0x1F801C02, 0x1FFF), (0x1F801C04, 0x1000), (0x1F801C06, 0x1010 // 8), (0x1F801C08, 0x000F), (0x1F801C0A, 0x1FC0), (0x1F801D88, 1)): s.write(a, v)
    a = s.run(2800); tops = [i for i in range(1, len(a)) if a[i - 1][0] <= 0 < a[i][0]]; gaps = {tops[i] - tops[i - 1] for i in range(3, len(tops))}; loud = max(x for x, _y in a[1000:]), max(y for _x, y in a[1000:])
    s.write(0x1F801C0A, 0x1FC0 | 5); s.write(0x1F801D8C, 1); b = s.run(4000); end = next((i for i in range(len(b)) if all(p == (0, 0) for p in b[i:])), None)
    checks = {'the wave comes round every 28 samples at 44,100 a second': gaps == {28}, 'left is twice as loud as right': abs(loud[0] - 2 * loud[1]) <= 3 and 20000 < loud[0] < 32768,
              'a voice let go falls silent': end is not None and 0 < end < 4000 and s.voices[0].env.phase == 'off', 'the curve makes a whole': all(abs(CURVE[255 - f] + CURVE[511 - f] + CURVE[256 + f] + CURVE[f] - 1) < 1e-9 for f in range(256))}
    for k, v in checks.items(): say('yes' if v else 'NO ', k)
    return all(checks.values())


if __name__ == '__main__': sys.exit(0 if test() else 1)
