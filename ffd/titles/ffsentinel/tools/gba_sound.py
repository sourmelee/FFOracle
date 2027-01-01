#!/usr/bin/env python3
"""Songs of the Game Boy Advance as sound: the cartridge's own sound program (Nintendo's MP2000) on the bench, for Final Fantasy IV, V and VI Advance.

  python3 -B tools/gba_sound.py ROM.gba --song 154 --wav OUT.wav     one song with its round, 44,100 samples a second
  python3 -B tools/gba_sound.py ROM.gba --proof [--song N ...]        our mixing against the program's own, byte for byte
  python3 -B tools/gba_sound.py --self-test                           the console's four simple voices against sums worked out by hand

The program is the same in the three cartridges, only at another place (`PLACES`). What reads the notes, bends the pitch, shares out the voices and
sets the console's registers is run as it is (tools/arm9.py). What mixes the recorded waves is done here in numbers (`Mixer`), because it is nine tenths
of the work; `--proof` lets the program's own mixer run beside it and compares every byte. For listening the same sum is kept with its fractions,
where the program cuts it to 8 bits for the console's converter. The four simple voices (`Voices`: two square waves, a wave of 32 steps, noise)
are the console's: what they do follows its public description [MEDIUM: not compared with a console].

Two sums of a console that a listener notices are kept: a wave is played at 18,157 steps a second and each step is held, which gives the console its
brightness, and the recorded waves are heard one picture (1/60 second) after the simple voices.

Evidence: docs/platforms/gba-sound.md. The cartridge is only read. Needs numpy.
"""
import argparse, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import psx_songs
from arm9 import Cpu, M32, Stop

try: import numpy as np
except ImportError: np = None

RATE = 44100
CLOCK, PICTURE = 16777216, 280896                                             # the console's clock; clocks of one picture, in which the program works once
IDENT = 0x68736D53                                                             # "Smsh"
FIRST = 0x080B99D0                                                             # where the program begins in IV; all places below are IV's
PLACES = {b'FF4ADVANCE': FIRST, b'FF5ADVANCE': FIRST + 0x46258, b'FF6ADVANCE': FIRST + 0x78B64}
INIT, SYNC, MAIN, START = 0x080BA680, 0x080BA024, 0x080BA6F8, 0x080BA704       # begin everything; at each picture's end; the work of a picture; begin a song (its number)
MIXER, MIXER_END, INFO = 0x080B9A54, 0x080B9DDE, 0x03007FF0                    # the part that INIT copies into fast memory; where it puts back what it saved; where the program keeps its place


class Bench(Cpu):
    """The console's memory, its registers for sound, and three of its built-in routines."""

    def __init__(self, rom, chip):
        super().__init__(stack=0x03007E00, stack_bytes=16); self.parts = []; self.fast = self.map(0x03000000, 0x8000); self.map(0x02000000, 0x40000); self.map(0x08000000, rom)
        self.registers = bytearray(0x400); self.line = 0; self.chip = chip

    def _io_read(self, a, n):
        if a == 0x04000006: self.line = (self.line + 1) % 228; return self.line                                            # the line being drawn: INIT waits for one
        a -= 0x04000000; return int.from_bytes(self.registers[a:a + n], 'little')

    def _io_write(self, a, v, n):
        a -= 0x04000000; b = (v & (1 << 8 * n) - 1).to_bytes(n, 'little'); self.registers[a:a + n] = b
        for i, x in enumerate(b):
            if 0x60 <= a + i < 0xA0: self.chip.write(a + i, x)

    def _thumb(self, at):
        try: return super()._thumb(at)
        except Stop:
            w = self.read(at, 2); r = self.r
            if w == 0xDF06:                                                    # divide
                a, b = (x - (1 << 32) if x >> 31 else x for x in r[:2]); q = abs(a) // abs(b) * (1 if (a < 0) == (b < 0) else -1); r[0], r[1], r[3] = q & M32, a - q * b & M32, abs(q)
            elif w == 0xDF0B:                                                  # copy or fill
                n = r[2] & 0x1FFFFF; size = 4 if r[2] >> 26 & 1 else 2; self.put(r[1], self.bytes(r[0], size) * n if r[2] >> 24 & 1 else self.bytes(r[0], size * n))
            else: raise
            r[15] = at + 2


class Mixer:
    """What the program does with its recorded waves once a picture. `exact`: into its own buffer, in 8 bits, as it does; `heard`: the same sum with its fractions."""

    def __init__(self, bench, exact=False): self.c, self.exact = bench, exact; self.ring = {}; self.heard = None; self.waves = {}

    def wave(self, at):
        """(samples as numbers and what lies behind them, how many, where it goes round, whether it does) of the wave at `at`."""
        if at not in self.waves:
            head = self.c.bytes(at, 16); first, size = struct.unpack_from('<II', head, 8); self.waves[at] = np.frombuffer(self.c.bytes(at + 16, size + 2), 'i1').astype(np.int64), size, first
        return self.waves[at]

    def __call__(self, c):
        info, count, n = c.r[0], c.r[4], c.r[8]; m = c.fast; o = info - 0x03000000; at = c.r[5] - 0x03000000; period = m[o + 11]; reverb = m[o + 5]; ratio, = struct.unpack_from('<I', m, o + 0x18)
        here = at - o - 0x350; after = 0 if count == 2 else here + n; heard = np.zeros((2, n)); sides = 0, 0x630
        if reverb:
            zero = np.zeros((2, n)); heard += (self.ring.get(here, zero).sum(0) + self.ring.get(after, zero).sum(0)) * reverb / 512
        if self.exact:
            v = np.zeros(n, np.int64)
            if reverb:
                v = sum(np.frombuffer(m, 'i1', n, o + 0x350 + p + s).astype(np.int64) for p in (here, after) for s in sides) * reverb >> 9; v += (v & 0x80) >> 7
            sums = [v.copy() for _ in sides]
        loud = m[o + 7] + 1
        for q in range(o + 0x50, o + 0x50 + 64 * m[o + 6], 64):
            status = m[q]
            if not status & 0xC7: continue
            wave, = struct.unpack_from('<I', m, q + 0x24)
            if status & 0x80:                                                  # a note begins
                if status & 0x40: m[q] = 0; continue
                data, size, first = self.wave(wave); status = 3 | (0x10 if c.bytes(wave + 3, 1)[0] & 0xC0 else 0); struct.pack_into('<I', m, q + 0x28, wave + 16); struct.pack_into('<II', m, q + 0x18, size, 0); level = 0; phase = 'rise'
            else:
                data, size, first = self.wave(wave); level = m[q + 9]; phase = 'echo' if status & 4 else 'end' if status & 0x40 else {2: 'fall', 3: 'rise'}.get(status & 3, 'hold')
            low = False
            if phase == 'echo':
                left = m[q + 13] - 1; m[q + 13] = left & 255
                if left <= 0: m[q] = 0; continue
            elif phase == 'end':
                level = level * m[q + 7] >> 8; low = level <= m[q + 12]
            elif phase == 'fall':
                level = level * m[q + 5] >> 8
                if level <= m[q + 6]:
                    level = m[q + 6]
                    if level: status -= 1
                    else: low = True
            elif phase == 'rise':
                level += m[q + 4]
                if level >= 255: level = 255; status -= 1
            if low:
                level = m[q + 12]
                if not level: m[q] = 0; continue
                status |= 4
            m[q], m[q + 9] = status, level; level = level * loud >> 4; right, left = m[q + 2] * level >> 8, m[q + 3] * level >> 8; m[q + 10], m[q + 11] = right, left
            rest, part, step = struct.unpack_from('<iII', m, q + 0x18); place = struct.unpack_from('<I', m, q + 0x28)[0] - wave - 16; fixed = m[q + 1] & 8
            t = (np.arange(n + 1, dtype=np.int64) << 23) if fixed else part + (step * ratio & M32) * np.arange(n + 1, dtype=np.int64); j = place + (t >> 23); end = place + rest; over = j >= end; stop = n
            if over.any():
                if status & 0x10 and size > first: j = np.where(over, first + (j - end) % (size - first), j)
                else: stop = int(over.argmax()); m[q] = 0
            if m[q]: struct.pack_into('<I', m, q + 0x28, wave + 16 + int(j[n])); struct.pack_into('<i', m, q + 0x18, int(size - j[n]) if over[n] else int(end - j[n]))
            if m[q] and not fixed: struct.pack_into('<I', m, q + 0x1C, int(t[n] & 0x7FFFFF))
            a = data[j[:stop]]
            if not fixed: d = data[j[:stop] + 1] - a; f = (t[:stop] & 0x7FFFFF); fine = a + d * f / 8388608; a = a + (d * f >> 23)
            else: fine = a
            heard[0, :stop] += fine * right / 256; heard[1, :stop] += fine * left / 256
            if self.exact:
                for x, v in zip(sums, (right, left)): x[:stop] += a * v >> 8                                                       # each side cut to a byte, and the bytes added
        if self.exact:
            for s, x in zip(sides, sums): m[o + 0x350 + here + s:o + 0x350 + here + s + n] = (x & 255).astype('u1').tobytes()
        self.ring[here] = self.heard = heard; c.r[14] = c.mixer + MIXER_END - MIXER | 1


class Voices:
    """The console's four simple voices. `write`: a byte into one of its registers 60h to 9Fh; `run`: what they give for the next picture, in 2,432 steps, right and left, in units of the recorded waves (one voice at its
    loudest is a quarter of what the converter can: 60 of these from top to bottom)."""
    FINE = 8                                                                   # steps reckoned for one of the 304 the program mixes in a picture
    STEPS = 304 * FINE
    DUTY = .125, .25, .5, .75

    def __init__(self):
        self.r = bytearray(0xA0); self.on = [False] * 4; self.loud = [0] * 4; self.timer = [0] * 4; self.length = [0] * 4; self.phase = [0.0] * 4; self.bank = bytearray(32); self.clock = 0; self.sweep = 0; self.shadow = 0; self.noise = {}

    def write(self, a, v):
        if a >= 0x90: self.bank[(a - 0x90) + (0 if self.r[0x70] & 0x40 else 16)] = v; return                               # into the half that is not played
        self.r[a] = v
        for k, p in enumerate((0x62, 0x68, 0x72, 0x78)):
            if a == p: self.length[k] = 256 - v if k == 2 else 64 - (v & 63)
        for k, p in ((0, 0x63), (1, 0x69), (3, 0x79)):
            if a == p and not v & 0xF8: self.on[k] = False
        if a == 0x70 and not v & 0x80: self.on[2] = False
        for k, p in enumerate((0x65, 0x6D, 0x75, 0x7D)):
            if a == p and v & 0x80:
                self.on[k] = bool(self.r[0x70] & 0x80) if k == 2 else bool(self.r[(0x63, 0x69, 0, 0x79)[k]] & 0xF8); self.length[k] = self.length[k] or (256 if k == 2 else 64)
                if k != 2: e = self.r[(0x63, 0x69, 0, 0x79)[k]]; self.loud[k] = e >> 4; self.timer[k] = e & 7 or 8
                if k in (2, 3): self.phase[k] = 0.0
                if k == 0: self.shadow = self.pitch(0); self.sweep = self.r[0x60] >> 4 & 7 or 8

    def pitch(self, k): p = (0x64, 0x6C, 0x74)[k]; return self.r[p] | (self.r[p + 1] & 7) << 8

    def tick(self, step):
        """One of 512 steps a second: lengths every second one, the slide of the first voice every fourth, loudness every eighth."""
        if not step & 1:
            for k, p in enumerate((0x65, 0x6D, 0x75, 0x7D)):
                if self.r[p] & 0x40 and self.length[k]:
                    self.length[k] -= 1
                    if not self.length[k]: self.on[k] = False
        if step & 3 == 2 and self.r[0x60] & 0x70 and self.on[0]:
            self.sweep -= 1
            if self.sweep <= 0:
                self.sweep = self.r[0x60] >> 4 & 7; d = self.shadow >> (self.r[0x60] & 7); new = self.shadow - d if self.r[0x60] & 8 else self.shadow + d
                if new > 2047: self.on[0] = False
                elif self.r[0x60] & 7 and new >= 0: self.shadow = new; self.r[0x64] = new & 255; self.r[0x65] = self.r[0x65] & 0xF8 | new >> 8
        if step & 7 == 7:
            for k, p in ((0, 0x63), (1, 0x69), (3, 0x79)):
                e = self.r[p]
                if not e & 7: continue
                self.timer[k] -= 1
                if self.timer[k] <= 0: self.timer[k] = e & 7; self.loud[k] = max(0, min(15, self.loud[k] + (1 if e & 8 else -1)))

    def random(self, short):
        """How much of the noise lay high up to each of its steps, and how many steps it has before it comes again."""
        if short not in self.noise:
            x = 0x40 if short else 0x4000; tap = 0x60 if short else 0x6000; bits = []
            for _ in range(127 if short else 32767):
                bit = x & 1; x >>= 1; x ^= tap * bit; bits.append(bit)
            self.noise[short] = np.concatenate(([0], np.cumsum(bits))).astype(float), len(bits)
        return self.noise[short]

    def run(self):
        n = self.STEPS; out = np.zeros((2, n)); start = self.clock; done = 0; end = start + PICTURE
        while done < n:
            following = (self.clock // 32768 + 1) * 32768; upto = min(n, -(-(min(following, end) - start) * n // PICTURE)); m = upto - done
            if m > 0: self._piece(out[:, done:upto], m); done = upto
            if following > end: break
            self.clock = following; self.tick((following // 32768) & 7)
        self.clock = end; return out

    def _piece(self, out, m):
        turn = PICTURE / self.STEPS; who = self.r[0x81]; loud = (self.r[0x80] & 7) + 1, (self.r[0x80] >> 4 & 7) + 1; share = (.25, .5, 1, 1)[self.r[0x82] & 3]
        for k in range(4):
            if not self.on[k]: continue
            if k == 3:
                c = self.r[0x7C]; f = 524288 / ((c & 7) or .5) / (2 << (c >> 4)) if c >> 4 < 14 else 0; upto, size = self.random(bool(c & 8)); each = 1
            elif k == 2: f = 2097152 / (2048 - self.pitch(2)); size = 64 if self.r[0x70] & 0x20 else 32
            else: f = 131072 / (2048 - self.pitch(k))
            t = self.phase[k] + np.arange(m + 1) * (f * turn / CLOCK); wide = t[-1] - t[0]; self.phase[k] = t[-1] % (1 if k < 2 else size)
            if not wide: continue
            if k < 2: d = self.DUTY[self.r[(0x62, 0x68)[k]] >> 6]; whole = np.floor(t); high = whole * d + np.minimum(t - whole, d); mean = d; level = self.loud[k]
            else:
                if k == 2:
                    b = self.bank[16:] + self.bank[:16] if self.r[0x70] & 0x40 else self.bank; steps = [x for y in b for x in (y >> 4, y & 15)][:size]; upto = np.concatenate(([0], np.cumsum(steps))).astype(float); v = self.r[0x73]; level = .75 if v & 0x80 else (0, 1, .5, .25)[v >> 5 & 3]
                else: level = self.loud[3]
                turns = np.floor(t / size); x = t - turns * size; i = np.minimum(x.astype(int), size - 1); high = turns * upto[size] + upto[i] + (x - i) * (upto[i + 1] - upto[i]); mean = upto[size] / size
            y = (np.diff(high) / np.diff(t) - mean) * (level * 4 / 8 * share)
            for side in (0, 1):
                if who >> (0 if side == 0 else 4) + k & 1: out[side] += y * loud[side]


class Chip:
    """What comes out of the console, made into 44,100 samples a second: the recorded waves of the picture before, each step held, and the simple voices. For `psx_songs.render`."""
    REACH, PHASES = 60, 1024

    def __init__(self):
        self.voices_ = Voices(); self.waves = np.zeros((2, 304)); self.at = 0; self.held = np.zeros((2, 0)); self.first = 0; self.busy = True
        k = np.arange(-self.REACH, self.REACH + 1); wide = CLOCK / PICTURE * Voices.STEPS; cut = 20000 * 2 / wide; self.wide = wide; rows = []
        for p in range(self.PHASES + 1): x = k - p / self.PHASES; w = np.where(abs(x) <= self.REACH, .42 + .5 * np.cos(np.pi * x / self.REACH) + .08 * np.cos(2 * np.pi * x / self.REACH), 0) * np.sinc(x * cut); rows.append(w / w.sum())
        self.rows = np.array(rows)

    def write(self, a, v): self.voices_.write(a, v)

    def picture(self, waves):
        """The next picture: `waves`, what the program has mixed for the one after it."""
        out = self.voices_.run() + np.repeat(self.waves, Voices.FINE, 1); self.waves = waves; self.held = np.concatenate((self.held, out), 1)
        self.busy = bool(any(self.voices_.on) or abs(waves).max() > .5)

    @property
    def voices(self): return () if not self.busy else (_Sounding,)

    LOUD = 32767 / 128 / 2                                                     # two waves at their loudest reach the top of 16 bits

    def mixed(self, m):
        """The next `m` samples, right and left turned round to left and right."""
        t = (self.at + np.arange(m)) * (self.wide / RATE); self.at += m; i = np.floor(t).astype(np.int64); p = np.round((t - i) * self.PHASES).astype(int); need = int(i[-1]) + self.REACH + 1 - self.first if m else 0
        h = self.held
        if h.shape[1] < need: h = np.concatenate((h, np.zeros((2, need - h.shape[1]))), 1)
        before = self.REACH - int(i[0]) + self.first if m else 0
        if before > 0: h = np.concatenate((np.zeros((2, before)), h), 1)
        else: before = 0
        x = (i - self.first + before)[:, None] + np.arange(-self.REACH, self.REACH + 1); rows = self.rows[p]; out = [(h[s][x] * rows).sum(1) * self.LOUD for s in (1, 0)]
        if m: keep = max(0, int(i[-1]) - self.first - 4 * self.REACH); self.held = self.held[:, keep:]; self.first += keep
        return out


class _Sounding:
    class env: phase = 'on'


class Quiet:
    """Gives nothing: to see where the tracks stand. Keeps the notes that begin, for `psx_songs.twice`: (picture, voice, pitch, wave or -1 to -4 for the simple voices)."""
    def __init__(self): self.k = 0; self.notes = []; self.r = bytearray(0xA0)

    def write(self, a, v):
        self.r[a] = v
        if v & 0x80 and a in (0x65, 0x6D, 0x75, 0x7D): k = (0x65, 0x6D, 0x75, 0x7D).index(a); self.notes.append((self.k, 9 + k, self.r[a - 1] | (v & 7) << 8 if k < 3 else self.r[0x7C], -1 - k))


class Driver:
    """The sound program of a cartridge, for `psx_songs`: `begin` a song, `step` one picture, `state` where its tracks stand. `rom`: the cartridge's bytes; `songs`: where its list of songs lies (tools/mp2000.py)."""
    STEP = RATE * PICTURE / CLOCK

    def __init__(self, rom, songs, chip=None, own=False):
        self.first = PLACES.get(bytes(rom[0xA0:0xAA])); self.songs = songs; self.chip = chip or Quiet()
        if self.first is None: raise ValueError('not Final Fantasy IV, V or VI Advance')
        self.c = c = Bench(rom, self.chip); c.mixer = c.read(self.place(0x080BA6D8)) & ~1; self.mix = None
        if not own: self.mix = Mixer(c); c.hook(c.mixer, self.mix) if np is not None and not isinstance(self.chip, Quiet) else c.hook(c.mixer, self.skip)
        c.call(self.place(INIT) | 1)

    def place(self, a): return a - FIRST + self.first

    def skip(self, c):
        """Without sound: what the mixer would do to the voices is left out but for their ends, on which the choice of a voice hangs only for what is heard."""
        m = c.fast; o = c.r[0] - 0x03000000
        for q in range(o + 0x50, o + 0x50 + 64 * m[o + 6], 64):
            if m[q] & 0x40: m[q] = 0
            elif m[q] & 0x80: m[q] = 2; self.chip.notes.append((self.chip.k, (q - o) // 64 - 1, struct.unpack_from('<I', m, q + 0x20)[0], struct.unpack_from('<I', m, q + 0x24)[0]))
        c.r[14] = c.mixer + MIXER_END - MIXER | 1

    def begin(self, n):
        c = self.c; row = 0x08000000 + self.songs + 8 * n; players = c.read(self.place(0x080BA728)); self.player = c.read(players + 12 * c.read(row + 4, 2)); c.call(self.place(START) | 1, n); self.begun = False

    def state(self):
        c = self.c; m = c.fast; p = self.player - 0x03000000; status, = struct.unpack_from('<I', m, p + 4)
        if not self.begun: return 'begins'                                     # the tracks are told to begin and have not yet
        if not status & 0xFFFF or status >> 31: return None
        tracks = struct.unpack_from('<I', m, p + 0x2C)[0] - 0x03000000; out = []
        for q in range(tracks, tracks + 0x50 * m[p + 8], 0x50):
            if m[q] & 0x80: deep = m[q + 2]; out.append((q, m[q + 1], deep, m[q + 3], m[q + 7], bytes(m[q + 0x40:q + 0x44 + 4 * min(deep, 3)])))
        return tuple(out) or None

    def step(self):
        c = self.c; c.call(self.place(SYNC) | 1); c.call(self.place(MAIN) | 1); self.begun = True
        if self.mix and hasattr(self.chip, 'picture'): self.chip.picture(self.mix.heard)


def cartridge(path):
    """(bytes, where the list of songs lies, how many) of one of the three cartridges."""
    import ff4_gba_media, ff5_gba_media, ff6_gba
    with open(path, 'rb') as f: b = f.read()
    kind = {b'FF4ADVANCE': ff4_gba_media.Media, b'FF5ADVANCE': ff5_gba_media.Advance, b'FF6ADVANCE': ff6_gba.Advance}.get(b[0xA0:0xAA])
    if kind is None: raise ValueError('not Final Fantasy IV, V or VI Advance')
    return b, kind.SONGS - kind.BASE, kind.NSONGS


def play(game, n, longest=900.0):
    """The song `n` of `game` (what `cartridge` gives), as a `psx_songs.Song`."""
    return psx_songs.render(lambda chip: Driver(game[0], game[1], chip), n, longest, Chip())


def twice(game, n, longest=900.0):
    """A second look at a round: the notes that begin in it begin again in the next (`psx_songs.twice`)."""
    return psx_songs.twice(lambda chip: Driver(game[0], game[1], chip), n, longest, 18000, Quiet(), 2)


def proof(game, n, pictures=600):
    """(pictures compared, bytes that differ) between the program's own mixer and ours, both fed by the program, over the first `pictures` of song `n`."""
    a = Driver(game[0], game[1], own=True); b = Driver(game[0], game[1], own=True); b.mix = Mixer(b.c, exact=True); b.c.hook(b.c.mixer, b.mix); wrong = k = 0
    for d in (a, b): d.begin(n)
    for k in range(pictures):
        for d in (a, b): d.step()
        if a.c.fast != b.c.fast: wrong += sum(x != y for i, (x, y) in enumerate(zip(a.c.fast, b.c.fast)) if i < 0x7D00)
        if a.state() is None: break
    return k + 1, wrong


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('rom', nargs='?'); ap.add_argument('--song', type=int, action='append'); ap.add_argument('--wav'); ap.add_argument('--proof', action='store_true'); ap.add_argument('--self-test', action='store_true'); a = ap.parse_args()
    if a.self_test: return 0 if test() else 1
    if not a.rom: ap.error('a cartridge is needed')
    game = cartridge(a.rom)
    if a.proof:
        bad = 0
        for n in a.song or range(0, game[2], 17): k, wrong = proof(game, n); bad += wrong; print('song %3d: %4d pictures, %d bytes differ' % (n, k, wrong), flush=True)
        return 1 if bad else 0
    if not a.song or not a.wav: ap.error('--song N --wav FILE')
    s = play(game, a.song[0]); import wave
    with wave.open(a.wav, 'wb') as w: w.setparams((2, 2, RATE, 0, 'NONE', '')); w.writeframes(s.samples())
    print('song %d %s; loudest %d; round %d to %d' % (a.song[0], s.said, s.top(), s.first, s.last)); return 0


def test(say=print):
    """The simple voices and the step to 44,100 samples, against sums by hand."""
    def voices(*writes):
        v = Voices()
        for a, x in ((0x80, 0x77), (0x81, 0xFF), (0x82, 2), *writes): v.write(a, x)
        return v
    many = lambda v, n: np.concatenate([v.run() for _ in range(n)], 1); second = CLOCK / PICTURE; checks = {}
    x = many(voices((0x62, 0x80), (0x63, 0xF0), (0x64, 1750 & 255), (0x65, 0x80 | 1750 >> 8)), 60)[0]; turns = ((x[:-1] < 0) & (x[1:] >= 0)).sum()
    checks['a square wave of 131072 / (2048 - 1750) turns a second, 60 from top to bottom'] = abs(turns - 131072 / 298 * 60 / second) <= 1 and abs(np.ptp(x) - 60) < .01
    x = many(voices((0x68, 0), (0x69, 0xF0), (0x6C, 0), (0x6D, 0x84)), 20)[0]; checks['the narrow one is high an eighth of the time, and nothing stands beside its middle'] = abs((x > 0).mean() - .125) < .01 and abs(x.mean()) < .05
    x = many(voices((0x62, 0x80), (0x63, 0xF1), (0x64, 0), (0x65, 0x84)), 60)[0]; tops = [abs(p).max() for p in np.array_split(x, 60)]; checks['it dies away in 15 steps of 1/64 second'] = tops[13] > 0 and tops[15] == 0 and all(a >= b for a, b in zip(tops, tops[1:]))
    x = many(voices((0x62, 0x80 | 32), (0x63, 0xF0), (0x64, 0), (0x65, 0xC4)), 20)[0]; heard = np.nonzero(x)[0][-1] / Voices.STEPS / second; checks['a length of 32 is 32/256 second'] = abs(heard - .125) < .005
    ramp = [((2 * i & 15) << 4 | 2 * i + 1 & 15) for i in range(16)]; x = many(voices((0x70, 0x40), *((0x90 + i, b) for i, b in enumerate(ramp)), (0x70, 0x80), (0x73, 0x20), (0x74, 0), (0x75, 0x84)), 20)[0]
    checks['a wave of 32 steps, 60 from top to bottom, 65536 / 1024 turns a second'] = abs(np.ptp(x) - 60) < .5 and abs(((x[:-1] < -25) & (x[1:] >= -25)).sum() - 2 * 64 * 20 / second) <= 3
    v = voices((0x79, 0xF0), (0x7C, 0x08), (0x7D, 0x80)); x = many(v, 8)[0]; checks['noise comes again after 127 or 32,767 steps'] = v.random(True)[1] == 127 and v.random(False)[1] == 32767 and int(v.random(True)[0][-1]) == 64 and x.std() > 5
    chip = Chip(); wave = np.sin(np.arange(304 * 60) * 2 * np.pi * 1000 / (304 * second)).reshape(60, 304) * 100; at = lambda k: int(k * Driver.STEP + 1e-6); out = []
    for k in range(60): chip.picture(np.stack((wave[k], wave[k] * 0))); out.append(np.stack(chip.mixed(at(k + 1) - at(k))))
    y = np.concatenate(out, 1)[:, 2000:]; f = np.abs(np.fft.rfft(y[1] * np.hanning(y.shape[1]))); checks['a tone of 1,000 in the waves is one of 1,000, on the right side only'] = abs(f.argmax() * RATE / y.shape[1] - 1000) < 1.5 and abs(np.abs(y[1]).max() / Chip.LOUD - 100) < 12 and np.abs(y[0]).max() < 1e-6
    for k, ok in checks.items(): say('yes' if ok else 'NO ', k)
    return all(checks.values())


if __name__ == '__main__': sys.exit(main())
