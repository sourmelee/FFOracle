#!/usr/bin/env python3
"""Whole songs of PlayStation games as sound: the game's own sound program on the bench (`r3000.py`) plays into the chip with its echo (`spu.quick`), and the round of the song is found from where its tracks stand.

  from psx_songs import render
  import ff8_sound; song = render(lambda chip: ff8_sound.Driver(disc, chip=chip), 3)      # a Song: left, right, first, last, repeats, said

What a driver must have for it: `STEP`, how many samples pass between two steps of its program; `begin(n)`, song n from its beginning; `step()`, one step; `state()`, None once the song has ended, else something that
is equal whenever the tracks stand at the same places of the song with the same rests and repeats to go. `Driver(chip)` begins the program with that chip.

The song runs until a state comes again: from the first time it was there the song goes round. The round that is kept begins `SETTLE` seconds later, when what still sounds from the beginning of the song is gone, and
is as long as that. Waves and tremblings of a song do not stand at the same place after a round; so the last `JOIN` seconds of the round pass into those before its first sample, and no click is heard.
`spu_song.py` finds the round in another way, from the notes that begin in the chip; both agree where both find one (`verify.py`).
Songs whose tracks go round in different lengths (VIII's song 3: 288, 1,362, 2,724 and 5,448 ticks) come back together only after many rounds: the whole of it is one round here, as the game plays it.

  python3 -B tools/psx_songs.py            # its own test: a made-up driver, no game needed
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import spu

try: import numpy as np
except ImportError: np = None

RATE, SETTLE, JOIN, BEHIND = 44100, 4.0, .03, 2048


def where(m, mask, tracks, long, rests, repeats, counters, place, far):
    """Where the tracks of a song in Square's form AKAO stand, for a driver's `state`: `mask` has a bit for each that still plays (None once there is none), their records lie `long` bytes apart from `tracks` on.
    In a record: its place in the song at 0, `rests` the ticks left of its note and until it is let go, at 4 the places where up to four repeats begin, `repeats` how deep it stands in them, `counters` how often each came round.
    `far`: {place where a repeat begins, counted from `place` (the song): how far its counter matters, or that and the place that closes it} (`turns` of the game's tool); what goes round for ever counts on without end
    and is left out, and so is a repeat a track has left by a jump: it stays among the four and nobody asks for it any more (VII's songs 4, 8, 11, 17, 26)."""
    if not mask: return None
    out = [mask]
    for i in range(24):
        if not mask >> i & 1: continue
        p = m.at(tracks + long * i); deep = []
        for q in range(m.h[p + repeats >> 1] + 1):
            begins = m.w[p + 4 + 4 * q >> 2] - place; most = far.get(begins, 0); most, closes = most if isinstance(most, tuple) else (most, 1 << 32)
            if most and begins <= m.w[p >> 2] - place <= closes: deep.append((begins, min(most, m.h[p + counters + 2 * q >> 1])))
        out.append((m.w[p >> 2], *(m.h[p + r >> 1] for r in rests), tuple(deep)))
    return tuple(out)


class Silent(spu.Spu):
    """Keeps what is written and plays nothing."""
    def __init__(self): super().__init__(echo=True)
    def load(self, at, data): pass
    def write(self, address, v): self.regs[address - spu.BASE >> 1] = v & 0xFFFF


class Round:
    """Looks at a driver before every step. `begin`: the step at which the round begins, None while none is known; `end`: the step at which it begins again, or at which the song has ended.
    The tempo is not among what the tracks say. Where its fraction stands lets a place come again a step or two sooner (IX's song 4: once 31,102, then always 31,104): the length that most of the next `MORE` places say is
    the round's, and `begin` may be a step before the song's first. Where the tempo itself is another when the tracks stand as before, the lengths grow or shrink from place to place, and it is no round yet: the search
    begins anew from there (VII's song 34 ends slower than it begins and stays so; its round begins the second time)."""
    MORE = 256

    def __init__(self, driver): self.driver = driver; self.seen = {}; self.before = self.begin = self.end = self.back = None; self.long = []

    def look(self, k):
        now = self.driver.state()
        if now is None: self.end = k; return True
        if now != self.before:
            self.before = now
            if now not in self.seen: self.long = []                                                                       # not a round: what comes now was not heard before
            else:
                self.back = self.back if self.long else k; self.long.append(k - self.seen[now])
            self.seen[now] = k
        if self.long and (len(self.long) >= self.MORE or k - self.back >= self.long[0]):
            most = lambda x: max(sorted(set(x)), key=x.count)
            if len(self.long) >= 64 and abs(most(self.long[2:34]) - most(self.long[-32:])) > 2: self.seen = {now: k}; self.long = []; return False
            round_ = most(self.long); self.begin, self.end = self.back - round_, self.back
        return self.end is not None

    def nearly(self, short=24, long=72000):
        """For a song whose tracks have not all met again, since they go round in lengths that do not fit each other. First without those that go round within `short` ticks, a quarter of a beat (a noise that rustles on,
        VIII's song 11). Else by the largest group of tracks that go round in one length (VIII's song 75: 23 of 24), and then as many of their rounds as fit into `long` steps, five minutes: the others drift against
        them as they do in the game and only jump where the file closes. Sets begin and end."""
        order = list(self.seen.items()); order = [(s, k) for s, k in order if len(s) == len(order[-1][0]) and s[0] == order[-1][0][0]]; lengths = {}
        for j in range(1, len(order[-1][0])):
            first = {}
            for at, (s, _k) in enumerate(order):
                if s[j] in first: lengths[j] = at - first[s[j]]; break
                first[s[j]] = at

        def again(keep):
            first = {}
            for s, k in order if keep else ():
                now = tuple(s[j] for j in keep)
                if now not in first: first[now] = [k]
                elif k > first[now][-1] + 1: first[now].append(k)
            return min((v for v in first.values() if len(v) > 1), default=None)

        found = again([j for j in range(1, len(order[-1][0])) if lengths.get(j, short + 1) > short])
        if found: self.begin, self.end = found[:2]; return True
        groups = {}
        for j, n in lengths.items(): groups.setdefault(n, []).append(j)
        found = again(max(groups.values(), key=lambda g: (len(g), lengths[g[0]]))) if groups else None
        if found: self.begin = found[0]; self.end = max([k for k in found[1:] if k - found[0] <= long] or found[1:2])
        return bool(found)


def way(driver, n, longest=900.0):
    """(step at which the round begins, step at which it begins again), or (None, step at which the song ends), without sound: `driver` plays into `Silent`. A song that does neither within `longest` seconds is refused."""
    driver.begin(n); r = Round(driver)
    for k in range(int(longest * RATE / driver.STEP)):
        if r.look(k): return r.begin, r.end
        driver.step()
    if r.nearly(): return r.begin, r.end
    raise ValueError('song %s neither ends nor comes round in %d seconds' % (n, longest))


class Noted(Silent):
    """Plays nothing and keeps every note that begins: (step, voice, pitch, where its wave starts)."""
    def __init__(self): super().__init__(); self.k = 0; self.notes = []
    def write(self, address, v):
        super().write(address, v); a = address - spu.BASE - 0x188
        if a in (0, 2) and v: self.notes += [(self.k, i, self.regs[8 * i + 2], self.regs[8 * i + 3]) for i in range(8 * a, 8 * a + (16 if a == 0 else 8)) if v >> i - 8 * a & 1]


def twice(make, n, longest=900.0, most=60000, chip=None, near=8):
    """A proof of a round that does not look at the tracks: the notes that begin in one round begin again in the next. (notes of the round, of the next one, those without a partner within `near` steps on the same wave and
    pitch: a voice that takes a tone up again counts as a note); None for a song that ends or does not come round. Of a round longer than `most` steps that much is looked at. `chip`: another that keeps `notes` as `Noted` does."""
    chip = chip or Noted(); d = make(chip); d.begin(n); r = Round(d); k = 0; until = int(longest * RATE / d.STEP)
    while k < until and not r.look(k): chip.k = k; d.step(); k += 1
    if r.end is None or r.begin is None: return None
    long = min(r.end - r.begin, most)
    while k < r.end + long: chip.k = k; d.step(); k += 1
    sides = []
    for a in (r.begin, r.end):
        waves = {}
        for t, _voice, pitch, wave in chip.notes:
            if a <= t < a + long: waves.setdefault(wave, []).append((t - a, pitch))
        sides.append(waves)
    alone = 0
    for wave in set(sides[0]) | set(sides[1]):
        rest = list(sides[1].get(wave, ()))
        for t, pitch in sides[0].get(wave, ()):
            found = next((x for x in rest[:64] if abs(x[0] - t) <= near and abs(x[1] - pitch) <= max(8, pitch >> 5)), None)
            if found: rest.remove(found)
            else: alone += 1
        alone += len(rest)
    return sum(map(len, sides[0].values())), sum(map(len, sides[1].values())), alone


class Song:
    """`left`, `right`: samples, numbers that may go beyond 16 bits. `first`, `last`: the round, both heard, -1 with a song that is played once; behind `last` the sound goes on for a moment (nobody plays it, packed sound
    needs it). `repeats`: 1, or 0 for once."""
    def __init__(self, left, right, first, last, repeats, said): self.left, self.right, self.first, self.last, self.repeats, self.said = left, right, first, last, repeats, said

    def samples(self, loud=1.0):
        """The two sides woven, as whole numbers of 16 bits."""
        if np is not None: w = np.empty(2 * len(self.left)); w[::2] = self.left; w[1::2] = self.right; return np.clip(np.trunc(w * loud), -32768, 32767).astype('<i2').tobytes()
        import array
        a = array.array('h', (max(-32768, min(32767, int(x * loud))) for pair in zip(self.left, self.right) for x in pair))
        if sys.byteorder == 'big': a.byteswap()
        return a.tobytes()

    def top(self): return max((float(abs(x).max()) if np is not None else max(map(abs, x))) for x in (self.left, self.right)) if len(self.left) else 0.0


def render(make, n, longest=900.0, chip=None):
    """The song `n` of the driver `make(chip)` begins, as a `Song`."""
    chip = chip or spu.quick(echo=True); d = make(chip); d.begin(n); at = lambda k: int(k * d.STEP + 1e-6); parts = [], []; r = Round(d); done = k = 0; until = int(longest * RATE); known = False
    while done < until:
        if not known and r.look(k):
            known = True; begin, end = r.begin, r.end
            if begin is None: until = at(end) + int(30 * RATE)                                                            # the last notes and the echo die away
            else: first = at(begin) + int(SETTLE * RATE); round_ = at(end) - at(begin); until = first + round_ + 1
        if known and begin is None and k > end and all(v.env.phase == 'off' for v in chip.voices) and _still(parts): break
        d.step(); k += 1; m = at(k) - done
        for p, x in zip(parts, chip.mixed(m)): p.append(x if np is None else x.astype(np.float32))
        done += m
    if not known:
        if not r.nearly(): raise ValueError('song %s neither ends nor comes round in %d seconds' % (n, longest))
        begin, end = r.begin, r.end; round_ = at(end) - at(begin); first = min(at(begin) + int(SETTLE * RATE), done - round_ - 1)
    left, right = (np.concatenate(p) if np is not None else [x for one in p for x in one] for p in parts)
    if begin is None:
        heard = min(len(left), max(_last_heard(left, right), RATE // 10)); fade = min(heard, int(.05 * RATE)); left, right = left[:heard], right[:heard]
        for x in (left, right):
            for i in range(fade): x[heard - fade + i] *= 1 - i / fade
        return Song(left, right, -1, -1, 0, 'ends after %.1f seconds' % (at(end) / RATE) if _last_heard(left, right) else 'is silence')
    return closed(left, right, first, round_, 'goes round from %.1f seconds on, %.1f seconds long' % (max(0, at(begin)) / RATE, round_ / RATE))


def closed(left, right, first, round_, said, rate=RATE):
    """The Song of samples that hold one round from `first` on: its end passes into what stands before its beginning, and what follows the beginning stands behind its end once more."""
    last = first + round_ - 1; j = min(int(JOIN * rate), first, round_); out = []
    for x in (left, right):
        for i in range(j): w = (i + 1) / (j + 1); x[last - j + 1 + i] = x[last - j + 1 + i] * (1 - w) + x[first - j + i] * w
        tail = [x[first + i % round_] for i in range(BEHIND)]; out.append(np.concatenate((x[:last + 1], np.array(tail, dtype=np.float32))) if np is not None else x[:last + 1] + tail)
    return Song(*out, first, last, 1, said)


def _still(parts):
    """Nothing louder than one step of 16 bits in the last fifth of a second."""
    n = 0
    for x, y in zip(reversed(parts[0]), reversed(parts[1])):
        if max(map(abs, x)) > 2 or max(map(abs, y)) > 2: return False
        n += len(x)
        if n > RATE / 5: return True
    return False


def _last_heard(left, right):
    if np is not None: loud = np.nonzero((abs(left) > 8) | (abs(right) > 8))[0]; return int(loud[-1]) + 1 if len(loud) else 0
    return max((i + 1 for i, (x, y) in enumerate(zip(left, right)) if abs(x) > 8 or abs(y) > 8), default=0)


class Example:
    """A made-up sound program: one voice, a tune of `notes` (pitch, steps), of which those from `back` on come again and again, or none."""
    STEP = 44100 / 240

    def __init__(self, chip, notes, back):
        self.chip, self.notes, self.back = chip, notes, back; chip.load(0x1010, bytes([0, 4]) + b'\x77' * 7 + b'\x99' * 7 + bytes([0, 3]) + b'\x77' * 7 + b'\x99' * 7)
        for a, v in ((0x180, 0x3FFF), (0x182, 0x3FFF), (0, 0x1FFF), (2, 0x1FFF), (6, 0x1010 // 8), (8, 0x000F), (10, 0x1FC8)): chip.write(spu.BASE + a, v)

    def begin(self, _n): self.at, self.rest = 0, 0
    def state(self): return None if self.at >= len(self.notes) and not self.rest and self.back is None else (self.at, self.rest)

    def step(self):
        if not self.rest:
            if self.at >= len(self.notes):
                if self.back is None: self.chip.write(spu.BASE + 0x18C, 1); return
                self.at = self.back
            pitch, self.rest = self.notes[self.at]; self.at += 1; self.chip.write(spu.BASE + 4, pitch); self.chip.write(spu.BASE + 0x188, 1)
        self.rest -= 1


def test(say=print):
    notes = [(0x1000, 100), (0x1200, 480), (0x1400, 240), (0x0C00, 360)]; checks = {}
    a = render(lambda c: Example(c, notes, 1), 0); step = Example.STEP; checks['a tune that goes round: its round is as long as its notes'] = a.repeats == 1 and abs(a.last - a.first + 1 - 1080 * step) <= 1 and abs(a.first - 101 * step - SETTLE * RATE) <= 1
    checks['the sound goes on over the seam as it does inside'] = max(abs(a.left[a.last] - a.left[a.first - 1]), abs(a.right[a.last] - a.right[a.first - 1])) < abs(a.top()) * .05
    checks['the next round begins the same notes'] = twice(lambda c: Example(c, notes, 1), 0) == (3, 3, 0)
    b = render(lambda c: Example(c, notes, None), 0); checks['a tune that ends is played once and falls silent'] = b.repeats == 0 and b.first == b.last == -1 and 1180 * step < len(b.left) < 1180 * step + 3 * RATE and abs(b.left[-1]) < 50
    checks['the samples are woven, 16 bits'] = len(b.samples()) == 4 * len(b.left)
    for k, v in checks.items(): say('yes' if v else 'NO ', k)
    return all(checks.values())


if __name__ == '__main__': sys.exit(0 if test() else 1)
