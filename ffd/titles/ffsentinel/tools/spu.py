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
SMALL = [[(v - 16 * (v > 7) << 12) >> shift for v in range(16)] for shift in range(13)]                  # what four bits stand for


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
    small = SMALL[shift]
    for c in b[at + 2:at + 16]:
        for v in (small[c & 15], small[c >> 4]):
            v += old * p + older * q + 32 >> 6; v = -32768 if v < -32768 else 32767 if v > 32767 else v; older, old = old, v; out.append(v)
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
        self.echo = Echo() if echo else None; self.known = {}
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
        at = v.at & 0x7FFF0; key = bytes(self.ram[at:at + 16]), v.old, v.older; got = self.known.get(key)          # waves go round and round: a block is unpacked once
        if got is None:
            if len(self.known) > 20000: self.known.clear()
            got = self.known[key] = block(self.ram, at, v.old, v.older)
        samples, flags, v.old, v.older = got; v.now = v.ring + samples
        if flags & 4 and not v.back_set: v.back = at
        v.at = v.back if flags & 1 else at + 16; v.stops = flags & 3 == 1          # an end without a repeat silences the voice behind this block

    def run(self, n):
        """n pairs (left, right), each -32768 to 32767."""
        return [tuple(max(-32768, min(32767, int(x))) for x in p) for p in zip(*self.mixed(n))]

    def mixed(self, n):
        """The next n samples of the left and of the right side as the voices and the echo add up, before the chip cuts them to 16 bits. One voice after the other: a voice only looks at the one before it, and only if it is bent by it."""
        r = self.regs; wide = lambda x: ((x & 0x7FFF) << 1 ^ 0x8000) - 0x8000; word = lambda a: r[a >> 1] | r[(a >> 1) + 1] << 16; bent, noisy, sent = word(0x190), word(0x194), word(0x198); control = r[0x1AA >> 1]
        left, right, far_left, far_right = [0.0] * n, [0.0] * n, [0.0] * n, [0.0] * n; hiss = before = None
        if noisy:
            hiss = []; wait, x, pace, limit = self.noise_wait, self.noise, 4 + (control >> 8 & 3), 0x8000 >> (control >> 10 & 15)
            for _k in range(n):
                wait += pace
                if wait >= limit: wait = 0; x = (x << 1 | (x >> 15 ^ x >> 12 ^ x >> 11 ^ x >> 10 ^ 1) & 1) & 0xFFFF
                hiss.append((x ^ 0x8000) - 0x8000)
            self.noise_wait, self.noise = wait, x
        else: self.noise_wait += n * (4 + (control >> 8 & 3))
        for i, v in enumerate(self.voices):
            if v.env.phase == 'off' or not n: before = None; continue
            x = self._voice(v, i, n, hiss if noisy >> i & 1 else None, (before or [0.0] * n) if bent >> i & 1 and i else None); before = x if bent >> i + 1 & 1 else None; a, b = wide(r[8 * i]), wide(r[8 * i + 1])
            if a: left = [p + q * a for p, q in zip(left, x)]
            if b: right = [p + q * b for p, q in zip(right, x)]
            if sent >> i & 1 and self.echo: far_left = [p + q * a for p, q in zip(far_left, x)]; far_right = [p + q * b for p, q in zip(far_right, x)]
        a, b = (wide(x) / 32768 / 32768 for x in (r[0x180 >> 1], r[0x182 >> 1])); left = [p * a for p in left]; right = [p * b for p in right]
        if self.echo and n: back = self._echo([x / 32768 for x in far_left], [x / 32768 for x in far_right]); left = [p + q for p, q in zip(left, back[0])]; right = [p + q for p, q in zip(right, back[1])]
        return left, right

    def mix(self, n):
        """The same as two lists of 16 bits: left, right."""
        return [[-32768 if x < -32768 else 32767 if x > 32767 else int(x) for x in side] for side in self.mixed(n)]

    def _voice(self, v, i, n, hiss, bend):
        """n samples of a voice with its envelope, before the two loudnesses."""
        r = self.regs; e = v.env; pitch = min(r[8 * i + 2], 0x4000); a, b = r[8 * i + 4], r[8 * i + 5]; out = []; add = out.append; w, place = v.now, v.place; curve = CURVE; phase = None; own = r[8 * i + 2]; own = (own ^ 0x8000) - 0x8000
        for k in range(n):
            if hiss: x = hiss[k]
            else: p = place >> 12; f = place >> 4 & 255; x = curve[255 - f] * w[p] + curve[511 - f] * w[p + 1] + curve[256 + f] * w[p + 2] + curve[f] * w[p + 3]
            level = e.level; x = x * level / 32768; add(x)
            if e.phase != phase:                                                                              # what the envelope does from here on, until the next part of it begins
                phase = e.phase; curved = down = False; part = True
                if phase == 'attack': shift, step, curved = a >> 10 & 31, a >> 8 & 3, a >> 15
                elif phase == 'decay': shift, step, down, curved = a >> 4 & 15, 0, True, True
                elif phase == 'sustain': shift, step, down, curved = b >> 8 & 31, b >> 6 & 3, b >> 14 & 1, b >> 15; part = not (shift == 31 and step == 3)
                else: shift, step, down, curved = b & 31, 0, True, b >> 5 & 1
                pause = 1 << max(0, shift - 11); much = (step - 8 if down else 7 - step) << max(0, 11 - shift); slower = curved and not down; bows = curved and down; low = ((a & 15) + 1) * 0x800
            if part:
                e.wait += 1
                if e.wait >= (pause * 4 if slower and level > 0x6000 else pause):
                    e.wait = 0; level += much * level >> 15 if bows else much; level = 0 if level < 0 else 0x7FFF if level > 0x7FFF else level; e.level = level
                    if phase == 'attack' and level == 0x7FFF: e.phase = 'decay'
                    if e.phase == 'decay' and level <= low: e.phase = 'sustain'
                    if phase == 'release' and level == 0: e.phase = 'off'
            place += pitch if bend is None else min(max(0, int(own * (bend[k] + 32768) / 32768)) & 0xFFFF, 0x4000)
            while place >= 0x1C000:
                place -= 0x1C000; v.ring = w[28:31]
                if v.stops: e.phase = 'off'; e.level = 0; break
                self.fetch(v); w = v.now
            if e.phase == 'off': out += [0.0] * (n - k - 1); break
        v.place = place; return out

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
    def mix(self, n): return self.sound(n).T.tolist()

    def sound(self, n):
        """n rows of (left, right) as an array of 16 bits."""
        return self.np.clip(self.np.trunc(self.mixed(n)), -32768, 32767).astype(self.np.int16).T

    def mixed(self, n):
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
        return out


class QuickEcho(Echo):
    """The same echo: numpy for the two filters, and `step` written out for a row of rounds, with every place of the memory counted from its end (so that none has to be turned round)."""
    def __init__(self, numpy): super().__init__(); self.np = numpy; self.half = numpy.array(self.HALF); self.before = [numpy.zeros(38), numpy.zeros(38)]; self.after = [numpy.zeros(38), numpy.zeros(38)]

    def stretch(self, left, right):
        """`step` for as many rounds as there are samples."""
        k, m, n, now = self.k, self.memory, len(self.memory), self.now; at = lambda name, less=0: (k[name] - less) % n - n; iir, wall, il, ir, c1, c2, c3, c4, a1, a2 = (k[x] for x in ('iir', 'wall', 'in_l', 'in_r', 'c1', 'c2', 'c3', 'c4', 'a1', 'a2'))
        sl, sr, ol, or_ = (at(x) for x in ('same_l', 'same_r', 'other_l', 'other_r')); sl1, sr1, ol1, or1 = (at(x, 1) for x in ('same_l', 'same_r', 'other_l', 'other_r')); fsl, fsr, fol, for_ = (at(x) for x in ('from_same_l', 'from_same_r', 'from_other_l', 'from_other_r'))
        l1, l2, l3, l4, r1, r2, r3, r4 = (at('early%d_%s' % (i, s)) for s in 'lr' for i in (1, 2, 3, 4)); p1l, p1r, p2l, p2r = (at('pass%s_%s' % (i, s)) for i in '12' for s in 'lr'); b1l, b1r, b2l, b2r = (at('pass%s_%s' % (i, s), k['d' + i]) for i in '12' for s in 'lr'); outl, outr = [], []
        for x, y in zip(left, right):
            x *= il; y *= ir
            old = m[now + sl1]; m[now + sl] = (x + m[now + fsl] * wall - old) * iir + old; old = m[now + sr1]; m[now + sr] = (y + m[now + fsr] * wall - old) * iir + old
            old = m[now + ol1]; m[now + ol] = (x + m[now + for_] * wall - old) * iir + old; old = m[now + or1]; m[now + or_] = (y + m[now + fol] * wall - old) * iir + old
            x = c1 * m[now + l1] + c2 * m[now + l2] + c3 * m[now + l3] + c4 * m[now + l4]; y = c1 * m[now + r1] + c2 * m[now + r2] + c3 * m[now + r3] + c4 * m[now + r4]
            old = m[now + b1l]; x -= a1 * old; m[now + p1l] = x; x = x * a1 + old; old = m[now + b1r]; y -= a1 * old; m[now + p1r] = y; y = y * a1 + old
            old = m[now + b2l]; x -= a2 * old; m[now + p2l] = x; outl.append(x * a2 + old); old = m[now + b2r]; y -= a2 * old; m[now + p2r] = y; outr.append(y * a2 + old); now += 1
            if now == n: now = 0
        self.now = now; return outl, outr

    def run(self, left, right):
        np = self.np; ins = [np.concatenate((b, x)) for b, x in zip(self.before, (left, right))]; n = len(left); self.before = [x[len(x) - 38:] for x in ins]; first = self.odd % 2; low = [np.convolve(x, self.half, 'valid')[first::2].tolist() for x in ins]; made = self.stretch(*low)
        outs = []
        for i in (0, 1):
            mid = np.zeros(n); mid[first::2] = made[i]; mid *= 2; x = np.concatenate((self.after[i], mid)); self.after[i] = x[len(x) - 38:]; outs.append(np.convolve(x, self.half, 'valid'))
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
    rooms = {}
    for kind, row in {'large room': (0xE3, 0xA9, 0x6F60, 0x4FA8, 0xBCE0, 0x4510, 0xBEF0, 0xA680, 0x5680, 0x52C0, 0xDFB, 0xB58, 0xD09, 0xA3C, 0xBD9, 0x973, 0xB59, 0x8DA, 0x8D9, 0x5E9, 0x7EC, 0x4B0, 0x6EF, 0x3D2, 0x5EA, 0x31D, 0x31C, 0x238, 0x154, 0xAA, 0x8000, 0x8000)}.items():
        e = Spu(True); e.load(0x1010, bytes([0, 0, 0x77] + 13 * [0]) + bytes([0, 1] + 14 * [0]))                                # one block that knocks, then silence
        for a, v in ((0x1F801D80, 0x3FFF), (0x1F801D82, 0x3FFF), (0x1F801D84, 0x2800), (0x1F801D86, 0x2800), (0x1F801DA2, 0xF204), (0x1F801DAA, 0xC080), (0x1F801D98, 1), (0x1F801C00, 0x3FFF), (0x1F801C02, 0x3FFF), (0x1F801C04, 0x1000), (0x1F801C06, 0x1010 // 8), (0x1F801C08, 0x000F), (0x1F801C0A, 0x1FC0),
                     *((0x1F801DC0 + 2 * i, v) for i, v in enumerate(row)), (0x1F801D88, 1)): e.write(a, v)
        out = [abs(p[0]) for _ in range(300) for p in e.run(441)]; first = next(i for i in range(200, len(out)) if out[i] > 2); wait = min(row[a] - row[b] for a in (10, 11, 18, 19) for b in (12, 13, 14, 15, 20, 21, 22, 23) if row[a] > row[b] and a % 2 == b % 2) * 8      # from a wall to the nearest tap behind it, in steps of 4 samples at 22,050 a second
        parts = [max(out[i:i + 22050]) for i in range(first, len(out) - 22050, 22050)]; rooms[kind] = 0 <= first - wait < 60 and parts[0] > 4 * parts[1] > 0 and parts[-1] < 3
    checks = {'the echo of a knock comes when the nearest tap says and dies away': all(rooms.values()), 'the wave comes round every 28 samples at 44,100 a second': gaps == {28}, 'left is twice as loud as right': abs(loud[0] - 2 * loud[1]) <= 3 and 20000 < loud[0] < 32768,
              'a voice let go falls silent': end is not None and 0 < end < 4000 and s.voices[0].env.phase == 'off', 'the curve makes a whole': all(abs(CURVE[255 - f] + CURVE[511 - f] + CURVE[256 + f] + CURVE[f] - 1) < 1e-9 for f in range(256))}
    try: checks['the quick chip and the plain one give the same samples'] = same()
    except ImportError: say('--  the quick chip: no numpy on this machine')
    for k, v in checks.items(): say('yes' if v else 'NO ', k)
    return all(checks.values())


if __name__ == '__main__': sys.exit(0 if test() else 1)
