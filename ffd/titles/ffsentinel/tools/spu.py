#!/usr/bin/env python3
"""The sound chip of the PlayStation, as far as sounds and songs need it: 24 voices that play packed waves from the chip's own memory with
pitch, envelope and two loudnesses, noise, a voice that bends the next one's pitch, and the echo.

  from spu import Spu
  s = Spu(); s.load(0x1010, waves); s.write(0x1F801C00, 0x3FFF); ...; left_right = s.run(735)
  s = quick(echo=True)             # the same chip many times faster where numpy is on the machine, with its echo

`write` takes the 16-bit registers at their addresses (1F801C00 to 1F801DFF), so a driver of a game that runs on the bench of `r3000.py`
can play into it: `machine.io = spu.io`. `run(n)` gives n pairs of samples at 44,100 a second. `Quick` counts from one write to the next at
once instead of sample by sample; its samples are the same [HIGH: the test below, and every sound of the three games' menus].
Without `echo` the chip's echo is left out (its registers are kept and do nothing). The echo is counted without rounding to 16 bits.
Left out: sweeping loudness (counted in `swept`), the chip's reading of a CD.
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


class Echo:
    """The chip's echo, 22,050 times a second for each side: two reflections that come back damped (the same side, the other side), four early
    ones, and two filters that let every pitch through. Its registers are 1F801DC0 to 1F801DFF, places in units of 8 bytes of the chip's memory
    behind 1F801DA2. `run` takes what the voices send into it and gives what comes out, before the loudness of the echo."""
    NAMES = ('d1', 'd2', 'iir', 'c1', 'c2', 'c3', 'c4', 'wall', 'a1', 'a2', 'same_l', 'same_r', 'early1_l', 'early1_r', 'early2_l', 'early2_r', 'from_same_l', 'from_same_r', 'other_l', 'other_r', 'early3_l', 'early3_r', 'early4_l', 'early4_r',
             'from_other_l', 'from_other_r', 'pass1_l', 'pass1_r', 'pass2_l', 'pass2_r', 'in_l', 'in_r')
    SHARES = 'iir', 'c1', 'c2', 'c3', 'c4', 'wall', 'a1', 'a2', 'in_l', 'in_r'
    HALF = [0.0] * 39                                                         # between 44,100 and 22,050 a second
    for _i, _v in ((19, 16384), (18, 10246), (16, -2960), (14, 1332), (12, -616), (10, 266), (8, -103), (6, 35), (4, -10), (2, 2), (0, -1)): HALF[_i] = HALF[38 - _i] = _v / 32768

    def __init__(self): self.set = None; self.memory = []; self.now = 0; self.before = [[0.0] * 38, [0.0] * 38]; self.after = [[0.0] * 38, [0.0] * 38]; self.odd = 0

    def tune(self, regs):
        """Takes over the registers (128 half words from 1F801D00 on); another place of its memory empties it."""
        values = tuple(regs[0xC0 >> 1:0x100 >> 1]) + (regs[0xA2 >> 1],)
        if values == self.set: return
        if not self.set or values[-1] != self.set[-1]: self.memory = [0.0] * max(64, 0x40000 - values[-1] * 4); self.now = 0
        self.set = values; n = len(self.memory); self.k = {name: ((v ^ 0x8000) - 0x8000) / 32768 if name in self.SHARES else v * 4 % n for name, v in zip(self.NAMES, values)}

    def step(self, left, right):
        """One round of 22,050 a second."""
        k, m, n, now = self.k, self.memory, len(self.memory), self.now; iir, wall = k['iir'], k['wall']
        for x, mine, back in ((left * k['in_l'], 'same_l', 'from_same_l'), (right * k['in_r'], 'same_r', 'from_same_r'), (left * k['in_l'], 'other_l', 'from_other_r'), (right * k['in_r'], 'other_r', 'from_other_l')):
            old = m[(now + k[mine] - 1) % n]; m[(now + k[mine]) % n] = (x + m[(now + k[back]) % n] * wall - old) * iir + old
        out = [sum(k['c%d' % i] * m[(now + k['early%d_%s' % (i, s)]) % n] for i in (1, 2, 3, 4)) for s in 'lr']
        for i in '12':
            for side, s in enumerate('lr'): at = now + k['pass%s_%s' % (i, s)]; a = k['a' + i]; back = m[(at - k['d' + i]) % n]; y = out[side] - a * back; m[at % n] = y; out[side] = y * a + back
        self.now = (now + 1) % n; return out

    def run(self, left, right):
        h = self.HALF; ins = [b + list(x) for b, x in zip(self.before, (left, right))]; n = len(left); mid = ([], []); self.before = [x[len(x) - 38:] for x in ins]; taps = [i for i in range(39) if h[i]]
        for j in range(n):
            if (j + self.odd) % 2: y = 0.0, 0.0
            else: y = self.step(*(sum(h[i] * x[j + i] for i in taps) for x in ins))
            mid[0].append(2 * y[0]); mid[1].append(2 * y[1])
        self.odd = (self.odd + n) % 2; outs = [b + x for b, x in zip(self.after, mid)]; self.after = [x[len(x) - 38:] for x in outs]
        return [[sum(h[i] * x[j + i] for i in taps) for j in range(n)] for x in outs]


class Spu:
    def __init__(self, echo=False):
        self.echo = Echo() if echo else None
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
        r = self.regs; out = []; wet = []; sent = r[0x198 >> 1] | r[0x19A >> 1] << 16; big = [((x & 0x7FFF) << 1 ^ 0x8000) - 0x8000 for x in (r[0x180 >> 1], r[0x182 >> 1])]; bent = r[0x190 >> 1] | r[0x192 >> 1] << 16; noisy = r[0x194 >> 1] | r[0x196 >> 1] << 16; control = r[0x1AA >> 1]
        side = [[((x & 0x7FFF) << 1 ^ 0x8000) - 0x8000 for x in (r[8 * i], r[8 * i + 1])] for i in range(24)]
        for _k in range(n):
            self.noise_wait += 4 + (control >> 8 & 3)
            if self.noise_wait >= 0x8000 >> (control >> 10 & 15) and noisy:
                self.noise_wait = 0; x = self.noise; self.noise = (x << 1 | (x >> 15 ^ x >> 12 ^ x >> 11 ^ x >> 10 ^ 1) & 1) & 0xFFFF
            left = right = 0; before = 0; far = [0.0, 0.0]
            for i, v in enumerate(self.voices):
                if v.env.phase == 'off': before = 0; continue
                p = v.place >> 12; w = v.now; f = v.place >> 4 & 255
                x = (self.noise ^ 0x8000) - 0x8000 if noisy >> i & 1 else CURVE[255 - f] * w[p] + CURVE[511 - f] * w[p + 1] + CURVE[256 + f] * w[p + 2] + CURVE[f] * w[p + 3]
                x = x * v.env.level / 32768; v.env.step(r[8 * i + 4], r[8 * i + 5]); left += x * side[i][0]; right += x * side[i][1]
                if sent >> i & 1: far[0] += x * side[i][0]; far[1] += x * side[i][1]
                pitch = r[8 * i + 2]
                if bent >> i & 1 and i: pitch = max(0, int(((pitch ^ 0x8000) - 0x8000) * (before + 32768) / 32768)) & 0xFFFF
                before = x; v.place += min(pitch, 0x4000)
                while v.place >> 12 >= 28:
                    v.place -= 28 << 12; v.ring = w[28:31]
                    if v.stops: v.env.phase = 'off'; v.env.level = 0; break
                    self.fetch(v); w = v.now
            out.append((left / 32768 * big[0] / 32768, right / 32768 * big[1] / 32768)); wet.append(far)
        if self.echo and out: back = self._echo([f[0] / 32768 for f in wet], [f[1] / 32768 for f in wet]); out = [(a + c, b + d) for (a, b), c, d in zip(out, *back)]
        return [tuple(max(-32768, min(32767, int(x))) for x in p) for p in out]

    def _echo(self, left, right):
        """What the voices sent into the echo comes back, with the loudness of the echo (1F801D84, 86); its master switch is bit 7 of 1F801DAA."""
        r = self.regs
        if not r[0x1AA >> 1] & 0x80: return [[0.0] * len(left)] * 2
        self.echo.tune(r[0x100 >> 1:0x200 >> 1]); loud = [((x ^ 0x8000) - 0x8000) / 32768 for x in (r[0x184 >> 1], r[0x186 >> 1])]; return [[x * v for x in side] for v, side in zip(loud, self.echo.run(left, right))]


def quick(echo=False):
    """The chip that counts from one write to the next at once, where numpy is on the machine; else the plain one, whose samples are the same."""
    try: import numpy
    except ImportError: return Spu(echo)
    return Quick(numpy, echo)


class Quick(Spu):
    """`run` for a whole stretch at once, a voice after the other: between two writes a voice's pitch and loudnesses stand still, so its places in the wave are a row of numbers."""
    def __init__(self, numpy, echo=False):
        super().__init__(echo); self.np = np = numpy; c = np.array(CURVE); self.curves = c[255::-1], c[511:255:-1], c[256:], c[:256]; self.kept = {}
        if echo: self.echo = QuickEcho(np)

    def load(self, at, data): super().load(at, data); self.kept = {}

    def fetch(self, v):
        at = v.at & 0x7FFF0; key = at, v.old, v.older
        if key not in self.kept: self.kept[key] = block(self.ram, at, v.old, v.older)
        samples, flags, v.old, v.older = self.kept[key]; v.now = v.ring + samples
        if flags & 4 and not v.back_set: v.back = at
        v.at = v.back if flags & 1 else at + 16; v.stops = flags & 3 == 1

    def loudness(self, env, a, b, n):
        """The envelope's levels for up to n samples, as `Envelope.step` makes them one by one; fewer when the voice falls silent."""
        np = self.np; levels, times = [], []; left = n
        while left and env.phase != 'off':
            if env.phase == 'attack': r = a >> 10 & 31, a >> 8 & 3, False, a >> 15
            elif env.phase == 'decay': r = a >> 4 & 15, 0, True, 1
            elif env.phase == 'sustain': r = b >> 8 & 31, b >> 6 & 3, b >> 14 & 1, b >> 15
            else: r = b & 31, 0, True, b >> 5 & 1
            if env.phase == 'sustain' and (r[0] == 31 and r[1] == 3 or env.level == (0 if r[2] else 0x7FFF)):    # it stands still, or stands at the end of its way
                levels.append(env.level); times.append(left)
                if not (r[0] == 31 and r[1] == 3): env.wait = (env.wait + left) % env.rate(*r)[0]
                break
            wait, much = env.rate(*r); many = min(left, max(1, wait - env.wait)); levels.append(env.level); times.append(many); left -= many; env.wait += many
            if env.wait < wait: break
            env.wait = 0; env.level = max(0, min(0x7FFF, env.level + much))
            if env.phase == 'attack' and env.level == 0x7FFF: env.phase = 'decay'
            if env.phase == 'decay' and env.level <= ((a & 15) + 1) * 0x800: env.phase = 'sustain'
            if env.phase == 'release' and env.level == 0: env.phase = 'off'
        return np.repeat(np.array(levels, dtype=np.float64), times)

    def hiss(self, n, noisy, control):
        """The noise of n samples."""
        speed, wait = 4 + (control >> 8 & 3), 0x8000 >> (control >> 10 & 15)
        if not noisy: self.noise_wait += speed * n; return None
        out = []; at, x = self.noise_wait, self.noise
        for _k in range(n):
            at += speed
            if at >= wait: at = 0; x = (x << 1 | (x >> 15 ^ x >> 12 ^ x >> 11 ^ x >> 10 ^ 1) & 1) & 0xFFFF
            out.append((x ^ 0x8000) - 0x8000)
        self.noise_wait, self.noise = at, x; return self.np.array(out, dtype=self.np.float64)

    def run(self, n): return [tuple(p) for p in self.sound(n).tolist()]

    def sound(self, n):
        """n rows of (left, right) as an array of 16 bits."""
        np = self.np; r = self.regs; mix = np.zeros((2, n)); far = np.zeros((2, n)); word = lambda a: r[a >> 1] | r[(a >> 1) + 1] << 16; bent, noisy, sent = word(0x190), word(0x194), word(0x198); wide = lambda x: ((x & 0x7FFF) << 1 ^ 0x8000) - 0x8000
        hiss = self.hiss(n, noisy, r[0x1AA >> 1]); before = None
        for i, v in enumerate(self.voices):
            if v.env.phase == 'off' or not n: before = None; continue
            pitch = r[8 * i + 2]; bends = bent >> i & 1 and i
            if bends:
                b = np.zeros(n) if before is None else before; p = np.minimum(np.maximum(0, np.trunc(((pitch ^ 0x8000) - 0x8000) * (b + 32768) / 32768)).astype(np.int64) & 0xFFFF, 0x4000); ends = v.place + np.cumsum(p); at = ends - p
            else: pitch = min(pitch, 0x4000); at = v.place + pitch * np.arange(n, dtype=np.int64); ends = at + pitch
            stream = list(v.now); many = n; place = int(ends[-1]); base = 0; silent = False                       # the wave as far as this stretch goes; `many`: samples until it ends
            while place - base >> 12 >= 28:
                base += 28 << 12; v.ring = v.now[28:31]
                if v.stops: silent = True; many = int(np.searchsorted(ends, base, 'left')) + 1; break
                self.fetch(v); stream += v.now[3:]
            loud = self.loudness(v.env, r[8 * i + 4], r[8 * i + 5], many)
            if len(loud) < many: many = len(loud)
            elif silent: v.env.phase = 'off'; v.env.level = 0
            v.place = (int(ends[many - 1]) if many else v.place) - base; at = at[:many]
            if noisy >> i & 1: x = hiss[:many]
            else: w = np.array(stream, dtype=np.float64); k = at >> 12; f = at >> 4 & 255; c = self.curves; x = c[0][f] * w[k] + c[1][f] * w[k + 1] + c[2][f] * w[k + 2] + c[3][f] * w[k + 3]
            x = x * loud / 32768; both = x * wide(r[8 * i]), x * wide(r[8 * i + 1])
            for s in (0, 1):
                mix[s][:many] += both[s]
                if sent >> i & 1: far[s][:many] += both[s]
            before = x if many == n else np.concatenate((x, np.zeros(n - many)))
        out = np.stack([mix[s] / 32768 * wide(r[(0x180 >> 1) + s]) / 32768 for s in (0, 1)])
        if self.echo and n: out = out + np.array(self._echo(far[0] / 32768, far[1] / 32768))
        return np.clip(np.trunc(out), -32768, 32767).astype(np.int16).T


class QuickEcho(Echo):
    """The echo in stretches as short as its shortest way back; only the damping, which leans on the sample before, goes one by one."""
    def __init__(self, numpy): super().__init__(); self.np = numpy; self.half = numpy.array(self.HALF); self.before = [numpy.zeros(38), numpy.zeros(38)]; self.after = [numpy.zeros(38), numpy.zeros(38)]

    def tune(self, regs):
        old = self.memory; super().tune(regs)
        if self.memory is not old: self.memory = self.np.zeros(len(self.memory))
        k = self.k; n = len(self.memory); row = []                              # what `stretch` does in its order: (reads, place)
        for mine, back in (('same_l', 'from_same_l'), ('same_r', 'from_same_r'), ('other_l', 'from_other_r'), ('other_r', 'from_other_l')): row += [(True, k[back]), (False, k[mine])]
        row += [(True, k['early%d_%s' % (i, s)]) for s in 'lr' for i in (1, 2, 3, 4)]
        for i in '12':
            for s in 'lr': at = k['pass%s_%s' % (i, s)]; row += [(True, (at - k['d' + i]) % n), (False, at)]
        apart = [2048]
        for i, (reads, at) in enumerate(row):                                   # a stretch must be so short that whoever reads finds what one round after the other would leave there
            for j, (other, to) in enumerate(row):
                if other or i == j and not reads: continue
                if reads: apart.append((at - to) % n if j < i else (to - at) % n)
                elif j < i: apart.append((at - to) % n)
        self.longest = min(d for d in apart if d)

    def stretch(self, left, right):
        """`step` for as many rounds as nothing written comes back in."""
        np, k, m, n = self.np, self.k, self.memory, len(self.memory); many = len(left); row = self.now + np.arange(many); iir, wall = k['iir'], k['wall']
        for x, mine, back in ((left * k['in_l'], 'same_l', 'from_same_l'), (right * k['in_r'], 'same_r', 'from_same_r'), (left * k['in_l'], 'other_l', 'from_other_r'), (right * k['in_r'], 'other_r', 'from_other_l')):
            old = float(m[(self.now + k[mine] - 1) % n]); made = []
            for v in (x + m[(row + k[back]) % n] * wall).tolist(): old = (v - old) * iir + old; made.append(old)
            m[(row + k[mine]) % n] = made
        out = [sum(k['c%d' % i] * m[(row + k['early%d_%s' % (i, s)]) % n] for i in (1, 2, 3, 4)) for s in 'lr']
        for i in '12':
            for side, s in enumerate('lr'): at = row + k['pass%s_%s' % (i, s)]; a = k['a' + i]; back = m[(at - k['d' + i]) % n]; y = out[side] - a * back; m[at % n] = y; out[side] = y * a + back
        self.now = (self.now + many) % n; return out

    def run(self, left, right):
        np = self.np; ins = [np.concatenate((b, x)) for b, x in zip(self.before, (left, right))]; n = len(left); self.before = [x[len(x) - 38:] for x in ins]; first = self.odd % 2; low = [np.convolve(x, self.half, 'valid')[first::2] for x in ins]; made = [[], []]
        for at in range(0, len(low[0]), self.longest):
            for side, y in zip(made, self.stretch(low[0][at:at + self.longest], low[1][at:at + self.longest])): side.append(y)
        outs = []
        for i in (0, 1):
            mid = np.zeros(n); mid[first::2] = 2 * np.concatenate(made[i]) if made[i] else 0; x = np.concatenate((self.after[i], mid)); self.after[i] = x[len(x) - 38:]; outs.append(np.convolve(x, self.half, 'valid'))
        self.odd = (self.odd + n) % 2; return outs


def wav(pairs, rate=44100):
    """The bytes of a WAV file, two channels, 16 bits."""
    d = b''.join(struct.pack('<2h', *p) for p in pairs); return b'RIFF' + struct.pack('<I', 36 + len(d)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 2, rate, 4 * rate, 4, 16) + b'data' + struct.pack('<I', len(d)) + d


def same(rounds=60, seed=1):
    """Made-up waves and random registers played by both chips: voices that come round, end, hiss and bend each other, with the echo and without."""
    import random
    import numpy
    r = random.Random(seed); waves = bytearray()
    for n in range(24):                                                       # 2 to 9 blocks each; two in three come round
        many = r.randrange(2, 10); back = r.randrange(many)
        for k in range(many): waves += bytes([r.randrange(13) | r.randrange(5) << 4, (4 if k == back else 0) | (0 if k < many - 1 else 3 if n % 3 else 1)]) + bytes(r.randrange(256) for _i in range(14))
    starts = [i for i in range(0, len(waves), 16) if i == 0 or waves[i - 15] & 1]; room = [r.randrange(0x40, 0x900) for _i in range(32)]
    for echo in (False, True):
        a, b = Spu(echo), Quick(numpy, echo); writes = [(0x180, 0x3FFF), (0x182, 0x3000), (0x184, 0x2000), (0x186, 0x1800), (0x1A2, 0xF000), (0x1AA, 0xC080)]
        writes += [(0x1C0 + 2 * i, r.randrange(0x2800) if name == 'iir' else r.randrange(-0x2800, 0x2800) & 0xFFFF if name in Echo.SHARES else room[i]) for i, name in enumerate(Echo.NAMES)]
        for c in (a, b): c.load(0x1000, waves)
        for _round in range(rounds):
            for _i in range(r.randrange(1, 9)):
                v = r.randrange(24); at = 16 * v; kind = r.randrange(8)
                if kind < 4: writes += [(at, r.randrange(0x4000)), (at + 2, r.randrange(0x4000)), (at + 4, r.choice([0x400, 0x1000, r.randrange(0x4800)])), (at + 6, (0x1000 + r.choice(starts)) // 8), (at + 8, r.randrange(0x10000)), (at + 10, r.randrange(0x10000)), (0x188 + 2 * (v > 15), 1 << v % 16)]
                elif kind < 6: writes.append((0x18C + 2 * (v > 15), 1 << v % 16))
                elif kind == 6: writes.append((at + 4, r.randrange(0x4000)))
                else: writes.append((r.choice([0x190, 0x194, 0x198, 0x19A]), r.randrange(0x10000) & r.randrange(0x10000)))
            for w, v in writes: a.write(BASE + w, v); b.write(BASE + w, v)
            writes = []; n = r.randrange(1, 400); p, q = a.run(n), b.run(n)
            if any(abs(x[0] - y[0]) > echo or abs(x[1] - y[1]) > echo for x, y in zip(p, q)) or len(p) != len(q): return False
    return True


def test(say=print):
    """A made-up wave: a square of 28 samples that repeats. Its loudness, pitch, envelope and end must be what the registers say."""
    s = Spu(); wave = bytes([0, 4]) + b'\x77' * 7 + b'\x99' * 7 + bytes([0, 3]) + b'\x77' * 7 + b'\x99' * 7; s.load(0x1010, wave)
    for a, v in ((0x1F801D80, 0x3FFF), (0x1F801D82, 0x3FFF), (0x1F801C00, 0x3FFF), (0x1F801C02, 0x1FFF), (0x1F801C04, 0x1000), (0x1F801C06, 0x1010 // 8), (0x1F801C08, 0x000F), (0x1F801C0A, 0x1FC0), (0x1F801D88, 1)): s.write(a, v)
    a = s.run(2800); tops = [i for i in range(1, len(a)) if a[i - 1][0] <= 0 < a[i][0]]; gaps = {tops[i] - tops[i - 1] for i in range(3, len(tops))}; loud = max(x for x, _y in a[1000:]), max(y for _x, y in a[1000:])
    s.write(0x1F801C0A, 0x1FC0 | 5); s.write(0x1F801D8C, 1); b = s.run(4000); end = next((i for i in range(len(b)) if all(p == (0, 0) for p in b[i:])), None)
    checks = {'the wave comes round every 28 samples at 44,100 a second': gaps == {28}, 'left is twice as loud as right': abs(loud[0] - 2 * loud[1]) <= 3 and 20000 < loud[0] < 32768,
              'a voice let go falls silent': end is not None and 0 < end < 4000 and s.voices[0].env.phase == 'off', 'the curve makes a whole': all(abs(CURVE[255 - f] + CURVE[511 - f] + CURVE[256 + f] + CURVE[f] - 1) < 1e-9 for f in range(256))}
    try: checks['the quick chip and the plain one give the same samples'] = same()
    except ImportError: say('--  the quick chip: no numpy on this machine')
    for k, v in checks.items(): say('yes' if v else 'NO ', k)
    return all(checks.values())


if __name__ == '__main__': sys.exit(0 if test() else 1)
