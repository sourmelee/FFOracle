#!/usr/bin/env python3
"""A song of a PlayStation game as samples: the game's own sound program plays it on the bench, the chip's registers are written down step by step, and out of them come the place where the song comes round and the sound.

  import spu_song
  tape = spu_song.record(machine, chip, step, clock)     # machine: r3000.Machine with the program and the song begun; chip: spu.Spu, machine.io = chip.io; step: one step of the program; clock: samples between two steps
  song = spu_song.song(tape)                             # Song: samples (array of 16 bits, left and right in turn), first, last, repeats
  python3 -B tools/spu_song.py                           # its own test, no game needed

The rule. A song of these games has no end: its tracks jump back. The program is let run (it is some thirty times as fast as the music; the chip is what takes time), and what it writes is looked at, not heard: at each step the voices it
begins, with the wave and the pitch of each. When the end of that row of beginnings is the same as a stretch before it, note for note, the song comes round; the shortest such stretch counts, if the row agrees over at least one more
round and over ROUND seconds. The file holds the song from its first sample to the end of one round, LATER seconds after the place where the rounds begin to be alike, so that nothing of what came before still sounds; its last FADE samples
go over into those before the place it comes back to, so that a voice that is held makes no click. A song that begins no more voices is played once.
Nothing of a game is in here. Used by ff9_sound.py; the drivers of ff7_sound.py and ff8_sound.py fit it too.
"""
import array
import collections
import math
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spu

ROUND, LATER, FADE = 60, 3.0, 1024
CHIP = spu.BASE
Song = collections.namedtuple('Song', 'samples first last repeats steps')          # steps: (where the rounds begin, how long one is) in steps of the program, for looking at


class Tape:
    """What a sound program writes into the chip. `writes`: {step: [(address, size, value)]}; step 0 is what was written before the first."""
    def __init__(self, machine, chip, step, clock, echo=True):
        self.machine, self.chip, self.step, self.clock, self.echo = machine, chip, step, clock, echo; self.ram = bytes(chip.ram); self.regs = list(chip.regs); self.writes = {}; self.steps = 0; self.begun = []; self.now = list(chip.regs)
        self.old = machine.io; machine.io = self._io

    def _io(self, address, size, value=None):
        if value is not None and CHIP <= address < CHIP + 0x200: self.writes.setdefault(self.steps, []).append((address, size, value))
        return self.old(address, size, value)

    def run(self, steps):
        """So many steps more."""
        for _k in range(steps):
            self.steps += 1; self.step(); voices = 0
            for a, size, v in self.writes.get(self.steps, ()):
                for k in range(2 if size == 4 else 1):
                    self.now[(a - CHIP >> 1) + k] = v >> 16 * k & 0xFFFF
                    if a + 2 * k in (CHIP + 0x188, CHIP + 0x18A): voices |= (v >> 16 * k & 0xFFFF) << (16 if a + 2 * k == CHIP + 0x18A else 0)
            if voices: self.begun.append((self.steps, tuple((i, self.now[8 * i + 3], self.now[8 * i + 2]) for i in range(24) if voices >> i & 1)))

    def sample(self, step): return int(step * self.clock)

    def sound(self, steps):
        """The samples up to the beginning of step `steps`, left and right in turn, as an array of 16 bits; with the chip's echo."""
        c = spu.quick(self.echo); c.load(0, self.ram); c.regs = list(self.regs); out = array.array('h'); done = 0
        def on(n):
            if hasattr(c, 'sound'): out.frombytes(c.sound(n).tobytes())
            else:
                for p in c.run(n): out.extend(p)
        for s in sorted(k for k in self.writes if k < steps) + [steps]:
            at = self.sample(s)
            if at > done: on(at - done); done = at
            for w in self.writes.get(s, ()) if s < steps else (): c.io(*w)
        self.silent = all(v.env.phase == 'off' for v in c.voices); return out


def alike(a, b):
    """Two beginnings of voices are the same notes: the same voices, waves and pitches, the pitch to one part in fifty (a trembling voice does not begin twice at the same place of its trembling)."""
    return len(a) == len(b) and all(x[:2] == y[:2] and abs(x[2] - y[2]) * 50 <= max(x[2], y[2]) for x, y in zip(a, b))


def comes_round(begun, wide):
    """(index of the first beginning that comes again, how many beginnings later) of a row [(step, voices)], or None. `wide`: how many steps the row has to agree over at least."""
    n = len(begun); names = {}; row = []
    for _s, v in begun: row.append(names.setdefault(tuple(x[:2] for x in v), len(names)))
    for q in range(1, n // 2 + 1):
        if row[n - 1 - q] != row[n - 1] or row[n - 1 - 2 * q] != row[n - 1]: continue
        i = n - 1 - q; between = begun[n - 1][0] - begun[i][0]
        while i >= 0 and row[i] == row[i + q] and alike(begun[i][1], begun[i + q][1]) and abs(begun[i + q][0] - begun[i][0] - between) <= 2: i -= 1
        i += 1
        if n - q - i >= q and begun[n - 1 - q][0] - begun[i][0] >= wide: return i, q
    return None


def record(machine, chip, step, clock, echo=True): return Tape(machine, chip, step, clock, echo)


def find(tape, longest=1200):
    """Lets the program run until it is clear how the song goes on: (step where the rounds begin to be alike, step the file comes back to, step where it ends), or None for one that is played once. ValueError when neither is found within `longest`
    seconds. Nothing is heard here: some five seconds a song."""
    second = 44100 / tape.clock; tape.run(int(150 * second))
    while True:
        if tape.steps - (tape.begun[-1][0] if tape.begun else 0) > 45 * second: return None                # no voice begins any more
        found = comes_round(tape.begun, int(ROUND * second))
        if found: i, q = found; begun = tape.begun; j = next(k for k in range(i, len(begun)) if begun[k][0] >= begun[i][0] + LATER * second)
        if found and j + q < len(begun): return begun[i][0], begun[j][0], begun[j + q][0]
        if tape.steps > longest * second: raise ValueError('neither an end nor a place where it comes round within %d seconds' % longest)
        tape.run(tape.steps)


def song(tape, longest=1200):
    """The song as a file wants it."""
    second = 44100 / tape.clock; found = find(tape, longest)
    if not found:
        sound = tape.sound(min(tape.steps, (tape.begun[-1][0] if tape.begun else 0) + int(30 * second)))
        if tape.begun and not tape.silent: raise ValueError('its last voices are held for ever')
        n = len(sound)
        while n > 1 and abs(sound[n - 1]) < 4: n -= 1
        return Song(sound[:n + n % 2], -1, -1, 0, (0, 0))
    begins, a, b = found; sound = tape.sound(b); first, end = tape.sample(a), tape.sample(b); fade = min(FADE, first)
    for k in range(fade):
        for side in (0, 1): there, here = 2 * (first - fade + k) + side, 2 * (end - fade + k) + side; share = (k + 1) / (fade + 1); sound[here] = round(sound[here] * (1 - share) + sound[there] * share)
    return Song(sound, first, end - 1, 1, (begins, b - a))


def test(say=print):
    """A made-up program that writes made-up notes into the chip: two notes before, then three for ever; and one that ends."""
    wave_ = bytes([0, 4]) + b'\x77' * 7 + b'\x99' * 7 + bytes([0, 3]) + b'\x77' * 7 + b'\x99' * 7; yes = []
    class Machine: pass
    def made(notes, comes):
        chip = spu.Spu(); m = Machine(); m.io = chip.io; chip.load(0x1010, wave_); at = [0]
        for a, v in ((0x180, 0x3FFF), (0x182, 0x3FFF)): m.io(CHIP + a, 2, v)
        def step():
            at[0] += 1; k, late = divmod(at[0] - 1, 60)
            if late: return
            if k >= len(notes):
                if not comes: m.io(CHIP + 0x18C, 2, 1); return
                k = comes + (k - comes) % (len(notes) - comes)
            for a, v in ((0, 0x3FFF), (2, 0x3FFF), (4, notes[k]), (6, 0x1010 // 8), (8, 0x00FF), (10, 0x4000 | 0x100 | 5)): m.io(CHIP + a, 2, v)
            m.io(CHIP + 0x188, 2, 1)
        return song(record(m, chip, step, 184.0, echo=False))
    s = made([0x800, 0x900, 0x1000, 0x1400, 0x1800], 2); yes.append(('three notes come round after two', s.repeats == 1 and s.steps[1] == 180 and s.last + 1 - s.first == 180 * 184 and len(s.samples) == 2 * (s.last + 1)))
    s = made([0x800, 0x900, 0x1000], None); yes.append(('a song without a jump is played once', s.repeats == 0 and s.first == -1 and 0 < len(s.samples) < 2 * 44100 * 12))
    for name, right in yes: say('yes' if right else 'NO ', name)
    return all(right for _n, right in yes)


if __name__ == '__main__': sys.exit(0 if test() else 1)
