#!/usr/bin/env python3
"""Final Fantasy III (Famicom): the songs and sound effects, read as the program's own sound routine reads them.

  python3 -B tools/ff3_nes_sound.py ROM.nes --check                 # every song and effect is followed to its end or to where it repeats
  python3 -B tools/ff3_nes_sound.py ROM.nes --list                  # songs: voices, length of one round, the maps that name them
  python3 -B tools/ff3_nes_sound.py ROM.nes --song 3 [--voice 0]    # a song in words
  python3 -B tools/ff3_nes_sound.py ROM.nes --song 3 --wav OUT.wav [--rounds 2]
  python3 -B tools/ff3_nes_sound.py ROM.nes --song 3 --midi OUT.mid
  python3 -B tools/ff3_nes_sound.py ROM.nes --effect 5 --wav OUT.wav

The routine is bank 36 (docs/games/ff3-nes.md, "Sound"). A song is five places, one for each voice: two square waves, the triangle, the noise
and a click on the sample output. ``Player`` does what the routine does on every picture of the screen (60.1 in a second) and gives the values it
would write to the sound chip; ``wav`` turns those into sound with a plain model of the chip. Nothing is written but the file named. Standard
library only.
"""
import argparse, math, os, struct, sys, wave

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff3_nes                                                    # noqa: E402

BANK = 0x2000
HOME = 0x36 * BANK                                                # the routine and its lists, at 8000
LENGTHS = HOME + 0x805                                            # 16 lengths in ticks: 96 a whole note (36:8805)
GATES = HOME + 0x815                                              # 16 times after which a note is let go (36:8815)
LOUD = HOME + 0x825                                               # 16 by 16: a loudness times a level (36:8825)
PERIODS = HOME + 0x72D                                            # 72 periods of two bytes: six octaves from C (36:872D)
NOISES = HOME + 0x7BD                                             # 72 bytes for the noise (36:87BD)
SHAPES = HOME + 0x1A7C                                            # 41 places of loudness shapes (36:9A7C)
BENDS = HOME + 0x1EAB                                             # 16 places of pitch shapes (36:9EAB)
EFFECTS = HOME + 0x12C5                                           # 97 places of sound effects (36:92C5)
SONGS, EFFECT_COUNT, SHAPE_COUNT, BEND_COUNT = 65, 97, 41, 16
#: songs from..to: (bank at A000, where the list of places is) (36:899F, 36:8A00)
LISTS = ((0x00, 0x19, 0x37, 0x37 * BANK), (0x19, 0x2B, 0x38, 0x38 * BANK), (0x2B, 0x37, 0x39, HOME + 0xC77), (0x37, 0x3B, 0x39, 0x39 * BANK + 0x13AE),
         (0x3B, 0x41, 0x09, 0x09 * BANK + 0x1400))
VOICES = ('square 1', 'square 2', 'triangle', 'noise', 'click')
NOTES = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B')
RATE, FRAMES, CLOCK = 22050, 60.0988, 1789773.0
NOISE_STEPS = (4, 8, 16, 32, 64, 96, 128, 160, 202, 254, 380, 508, 762, 1016, 2034, 4068)     # of the console, not of the cartridge


class Sound:
    def __init__(self, rom):
        self.r = rom if isinstance(rom, ff3_nes.Rom) else ff3_nes.Rom(rom); self.b = self.r.b

    def word(self, p): return self.b[p] | self.b[p + 1] << 8

    def at(self, bank, address):
        """Where an address of the sound data lies: 8000 to 9FFF is the routine's own bank, A000 to BFFF the bank a song switches in."""
        if 0x8000 <= address < 0xA000: return HOME + address - 0x8000
        if 0xA000 <= address < 0xC000: return bank * BANK + address - 0xA000
        raise ValueError('address %04X is outside the sound data' % address)

    def song(self, n):
        """(bank, [place of each of the five voices or None]) of song ``n``."""
        for lo, hi, bank, table in LISTS:
            if lo <= n < hi:
                p = self.at(bank, self.word(table + 2 * (n - lo)))
                return bank, [None if self.word(p + 2 * c) == 0xFFFF else self.at(bank, self.word(p + 2 * c)) for c in range(5)]
        raise IndexError('songs are 0 to %d' % (SONGS - 1))

    def effect(self, n):
        """(bank, [place of the square voice, place of the noise voice]) of sound effect ``n``; either can be None."""
        if not 0 <= n < EFFECT_COUNT: raise IndexError('effects are 0 to %d' % (EFFECT_COUNT - 1))
        p = self.at(0, self.word(EFFECTS + 2 * n)); return 0x36, [None if self.word(p + 2 * c) == 0xFFFF else self.at(0, self.word(p + 2 * c)) for c in range(2)]

    # -- in words ----------------------------------------------------------------------------------
    def command(self, bank, p):
        """(length in bytes, words, place jumped to or None) of the command at ``p``."""
        v = self.b[p]
        if v < 0xE0:
            n = self.b[LENGTHS + (v & 15)]; kind = v >> 4
            return 1, ('%s for %d' % (NOTES[kind], n) if kind < 12 else 'rest for %d' % n if kind == 12 else 'held for %d more' % n), None
        if v == 0xE0: return 2, 'tempo %d' % self.b[p + 1], None
        if v <= 0xEE: return 1, 'loudness %d' % (v - 0xDF), None
        if v <= 0xF4: return 1, 'octave %d' % (v - 0xEF), None
        if v <= 0xF7: return 3, 'wave %s, loudness shape %s, pitch shape %s' % (('1/8', '1/4', '1/2')[v - 0xF5], *('none' if x & 0x80 else x for x in self.b[p + 1:p + 3])), None
        if v == 0xF8: return 2, 'sweep %02X' % self.b[p + 1], None
        if v == 0xF9: return 1, 'octave 4, loudness shape 0, loudness 8', None
        if v == 0xFA: return 1, 'octave 5, loudness shape 1, loudness 15', None
        if v == 0xFB: return 2, 'begin a stretch played %d times' % self.b[p + 1], None
        if v == 0xFF: return 1, 'end', None
        to = self.at(bank, self.word(p + 1))
        return 3, ('back to %05X until the count is used up' if v == 0xFC else 'in the last round on to %05X' if v == 0xFD else 'go to %05X') % to, to

    def listing(self, bank, p, limit=4000):
        """[(place, words)] of one voice from ``p``: straight on, to its end or to a jump to where it has been."""
        out, seen = [], set()
        while p not in seen and len(out) < limit:
            seen.add(p); n, words, to = self.command(bank, p); out.append((p, words))
            if self.b[p] == 0xFF: break
            if self.b[p] == 0xFE:
                if to in seen: break
                p = to
            else: p += n
        return out


class Voice:
    """What the routine keeps for one voice (7F4A to 7FFF, one byte for each voice in every row)."""
    def __init__(self, place, kind):
        self.p, self.kind, self.on = place, kind, place is not None
        self.new = self.rest = False; self.wait = 0; self.octave = 0; self.lo = self.hi = 0; self.out = 0; self.sweep = 8; self.wave = 0x30; self.loud = 15
        self.gate = 0; self.depth = -1; self.counts = [0, 0]; self.phase = 0; self.shape = 0xFF; self.i = 0; self.count = 0; self.rate = 0; self.acc = 0; self.level = 0
        self.bend = 0xFF; self.bi = 0; self.bcount = 0; self.rounds = 0; self.note = None; self.passed = {}


class Player:
    """The routine itself, one picture of the screen at a time. ``frames()`` gives, for each, what would be written for every voice."""
    def __init__(self, sound, bank, places, kinds, master=15, effect=False):
        self.s, self.b, self.bank, self.master, self.effect = sound, sound.b, bank, master, effect
        self.v = [Voice(p, k) for p, k in zip(places, kinds)]; self.tempo = 0x96; self.acc = 0; self.ticks = 0; self.events = []

    def _read(self, v):                                           # 36:820B
        b, s = self.b, self.s
        while True:
            c = b[v.p]
            if c < 0xE0:
                v.p += 1; v.wait = b[LENGTHS + (c & 15)]
                if c >= 0xD0: return
                if c >= 0xC0: v.rest = True; self._note(v, None); return
                v.new, v.rest = True, False; v.phase = v.i = v.acc = v.bcount = v.bi = 0
                self._note(v, 12 * v.octave + (c >> 4))
                if v.kind == 4: return
                if v.kind != 2:                                   # 36:831D: how long the note is held, with all that is tied to it
                    g, q = b[GATES + (c & 15)], v.p
                    while 0xD0 <= b[q] < 0xE0: g += b[GATES + (b[q] & 15)]; q += 1
                    v.gate = g & 0xFFFF
                    if v.kind == 3: v.lo = b[NOISES + 12 * v.octave + (c >> 4)]; return
                k = PERIODS + 2 * (12 * v.octave + (c >> 4)); v.lo, v.hi = b[k], b[k + 1]; return
            if c == 0xE0: self.tempo = b[v.p + 1]; self.events.append((self.ticks, None, 'tempo', self.tempo)); v.p += 2
            elif c <= 0xEE: v.loud = c - 0xDF; v.p += 1
            elif c <= 0xF4: v.octave = c - 0xEF; v.p += 1
            elif c <= 0xF7: v.wave = (0x30, 0x70, 0xB0)[c - 0xF5]; v.shape, v.bend = b[v.p + 1], b[v.p + 2]; v.p += 3
            elif c == 0xF8: v.sweep = b[v.p + 1]; v.p += 2
            elif c == 0xF9: v.octave, v.shape, v.loud = 4, 0, 8; v.p += 1
            elif c == 0xFA: v.octave, v.shape, v.loud = 5, 1, 15; v.p += 1
            elif c == 0xFB: v.depth += 1; v.counts[v.depth & 1] = b[v.p + 1]; v.p += 2
            elif c == 0xFC:
                k = v.depth & 1; v.counts[k] = v.counts[k] - 1 & 0xFF
                if v.counts[k]: v.p = s.at(self.bank, s.word(v.p + 1))
                else: v.p += 3; v.depth -= 1
            elif c == 0xFD:
                if v.counts[v.depth & 1] & 1: v.depth -= 1; v.p = s.at(self.bank, s.word(v.p + 1))
                else: v.p += 3
            elif c == 0xFE:
                to = s.at(self.bank, s.word(v.p + 1)); key = (v.p, v.depth, tuple(v.counts))
                if key in v.passed: v.rounds += 1
                v.passed[key] = self.ticks; v.p = to
            else: v.on = False; self._note(v, None); return

    def _note(self, v, n):
        if v.note is not None: self.events.append((self.ticks, self.v.index(v), 'off', v.note))
        v.note = n
        if n is not None: self.events.append((self.ticks, self.v.index(v), 'on', n))

    def _tick(self, v):                                           # 36:81E6
        if not v.on: return
        if v.wait == 0: self._read(v)
        v.wait = v.wait - 1 & 0xFF
        if v.gate: v.gate -= 1

    def _shape(self, v):                                          # 36:8595
        b = self.b
        if v.phase >= 3: v.out = 0; return
        if v.phase == 1 and v.gate == 0: v.phase, v.i = 2, 0
        if v.shape & 0x80: v.out = 0xFF if self.master >= 5 else 0; return
        t = self.s.at(0, self.s.word(SHAPES + 2 * v.shape)); p = self.s.at(0, self.s.word(t + 2 * v.phase))
        if v.phase == 0:                                          # 36:85FA: one level for each picture of the screen
            level = v.level = b[p + v.i]; v.i += 1
            if b[p + v.i] & 0x80: v.phase, v.i = 1, 0
        else:                                                     # 36:8635: the level falls by one each time the rate has added up to 100
            if v.level == 0: v.phase, v.out = 3, 0; return
            if v.i == 0: v.rate = b[p]; v.i = 1; v.count = 0
            v.acc += v.rate
            if v.acc >= 100:
                v.acc -= 100; v.level -= 1
                if v.level == 0: v.phase, v.out = 3, 0; return
            level, y, waver = v.level, v.i, True                  # a waver around the level: (pictures, step) pairs; a 0 holds, a byte from 80 on goes back
            if v.count == 0:
                c = b[p + y]
                if c == 0: waver = False
                else:
                    if c & 0x80: y = y + c & 0xFF; c = b[p + y]
                    v.count = c; y += 2; v.i = y
            if waver: d = b[p + y - 1]; level = max(0, level + d - 256) if d & 0x80 else min(15, level + d); v.count = v.count - 1 & 0xFF
        out = b[LOUD + (v.loud << 4 | level)]
        v.out = out if self.effect else b[LOUD + (self.master << 4 | out)]

    def _bend(self, v):                                           # 36:86D5
        b = self.b
        if v.bend & 0x80: return
        p = self.s.at(0, self.s.word(BENDS + 2 * v.bend))
        if v.bcount == 0:
            y = v.bi; c = b[p + y]
            if c == 0: return
            if c & 0x80: y = y + c & 0xFF; c = b[p + y]
            v.bcount = c; y += 2; v.bi = y; d = b[p + y - 1]
            v.lo = max(0, v.lo + d - 256) if d & 0x80 else min(255, v.lo + d)
        v.bcount = v.bcount - 1 & 0xFF

    def frame(self):
        """One picture of the screen (36:8B2D, 36:8C58). Returns [(on, new note, wave and loudness byte, sweep, low, high)] for every voice."""
        if self.effect:
            for v in self.v: self._tick(v)
        else:
            self.acc += self.tempo
            while self.acc >= 0x96:
                self.acc -= 0x96
                for v in reversed(self.v): self._tick(v)
                self.ticks += 1
        out = []
        for v in self.v:
            if v.on and v.kind != 4:
                if v.rest: v.out = 0
                else: self._shape(v); self._bend(v)
            out.append((v.on, v.new, v.wave | v.out if v.kind < 2 else v.out, v.sweep, v.lo, v.hi)); v.new = False
        return out

    def run(self, rounds=2, limit=FRAMES * 600):
        """Frames until every voice that repeats has gone round ``rounds`` times, or all have ended. Returns ([frames], whether the song repeats)."""
        frames = []
        while len(frames) < limit and any(v.on for v in self.v):
            frames.append(self.frame())
            going = [v for v in self.v if v.on]
            if going and all(v.rounds >= rounds for v in going): return frames, True
        return frames, False


def player(sound, song=None, effect=None, master=15):
    if effect is not None:
        bank, places = sound.effect(effect); return Player(sound, bank, places, (1, 3), master, True)
    bank, places = sound.song(song); return Player(sound, bank, places, (0, 1, 2, 3, 4), master)


# -- sound out of the written values: a plain model of the console's five voices --------------------
def render(frames, kinds, fade=False):
    """16-bit samples at RATE from the frames of ``Player``. Squares with their wave and sweep, triangle, noise and the click; mixed as the
    console's makers describe it in straight lines."""
    per = RATE / FRAMES; total = int(len(frames) * per); mix = [0.0] * total
    noise = [0] * 32767; reg = 1
    for i in range(32767): noise[i] = (~reg) & 1; reg = reg >> 1 | ((reg ^ reg >> 1) & 1) << 14
    short = [0] * 93; reg = 1
    for i in range(93): short[i] = (~reg) & 1; reg = reg >> 1 | ((reg ^ reg >> 6) & 1) << 14
    waves = ((0, 1, 0, 0, 0, 0, 0, 0), (0, 1, 1, 0, 0, 0, 0, 0), (0, 1, 1, 1, 1, 0, 0, 0), (1, 0, 0, 1, 1, 1, 1, 1))
    tri = [15 - i for i in range(16)] + list(range(16))
    for c, kind in enumerate(kinds):
        phase = 0.0; period = 0; a = 0; steps = 0.0; level = 0.0; sweep_clock = 0; held = 0
        for f, frame in enumerate(frames):
            on, new, byte, sweep, lo, hi = frame[c]; a, b = int(f * per), int((f + 1) * per)
            if kind == 4:                                         # the click: the output jumps up for one picture of the screen
                if new and on: level = 1.0
                for i in range(a, b): mix[i] += 0.3 * level; level *= 0.985
                continue
            if not on: continue
            if kind < 2:
                if new: period = lo | (hi & 7) << 8; sweep_clock = 0
                elif not sweep & 0x80: period = period & 0x700 | lo
                if sweep & 0x80 and sweep & 7:                    # the console's sweep, twice in a picture of the screen
                    for _ in range(2):
                        sweep_clock += 1
                        if sweep_clock > (sweep >> 4 & 7):
                            sweep_clock = 0; d = period >> (sweep & 7); period = period - d - (1 if c == 0 and len(kinds) > 2 else 0) if sweep & 8 else period + d
                vol = byte & 15
                if period < 8 or period > 0x7FF or not vol: continue
                step = CLOCK / (16.0 * (period + 1)) * 8 / RATE; w = waves[byte >> 6]; g = 0.00752 * vol
                for i in range(a, b): mix[i] += g * w[int(phase) & 7]; phase += step
            elif kind == 2:
                period = lo | (hi & 7) << 8 if new else period & 0x700 | lo
                if not byte & 0x7F or period < 2: continue
                step = CLOCK / (32.0 * (period + 1)) * 32 / RATE
                for i in range(a, b): mix[i] += 0.00851 * tri[int(phase) & 31]; phase += step
            else:
                vol = byte & 15
                if not vol: continue
                step = CLOCK / NOISE_STEPS[lo & 15] / RATE; table = short if lo & 0x80 else noise; n = len(table); g = 0.00494 * vol
                for i in range(a, b): mix[i] += g * table[int(steps) % n]; steps += step
    out = bytearray(2 * total); last = 0.0; dc = 0.0; tail = int(2 * RATE) if fade else 0
    for i, x in enumerate(mix):                                   # take the standing part away, as the console's output does
        dc += (x - last); last = x; dc *= 0.9995; y = dc * (min(1.0, (total - i) / tail) if tail else 1.0)
        struct.pack_into('<h', out, 2 * i, max(-32767, min(32767, int(y * 75000))))
    return bytes(out)


def wav(path, samples):
    with wave.open(path, 'wb') as w: w.setnchannels(1); w.setsampwidth(2); w.setframerate(RATE); w.writeframes(samples)


def midi(events, ticks, kinds):
    """A MIDI file (format 1, 24 ticks to a quarter note) from the notes the routine started: C of octave 0 is the C two octaves below
    middle C for the squares and one lower for the triangle, as the periods sound; the noise and the click go to the drum channel."""
    def number(n):
        out = [n & 0x7F]; n >>= 7
        while n: out.append(n & 0x7F | 0x80); n >>= 7
        return bytes(reversed(out))
    def track(items):
        data, t = bytearray(), 0
        for when, bytes_ in sorted(items, key=lambda x: x[0]): data += number(when - t) + bytes_; t = when
        data += b'\x00\xff\x2f\x00'; return b'MTrk' + struct.pack('>I', len(data)) + bytes(data)
    tracks = [track([(0, b'\xff\x51\x03' + (400000).to_bytes(3, 'big'))] + [(t, b'\xff\x51\x03' + int(60000000 / max(1, v)).to_bytes(3, 'big')) for t, c, k, v in events if k == 'tempo'])]
    for c, kind in enumerate(kinds):
        ch = 9 if kind >= 3 else c; items = [(0, bytes((0xC0 | ch, 80 if kind < 2 else 38)))] if kind < 3 else []
        for t, who, k, n in events:
            if who != c or k not in ('on', 'off'): continue
            key = (36, 36 if n % 12 < 4 else 38 if n // 12 else 42)[kind == 3] if kind >= 3 else n + (36, 36, 24)[kind]
            items.append((t, bytes((0x90 | ch if k == 'on' else 0x80 | ch, key & 0x7F, 96 if k == 'on' else 0))))
        tracks.append(track(items))
    return b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks), 24) + b''.join(tracks)


def checks(s):
    """[(what, got, wanted)]."""
    def whole(bank, places):
        ok = True
        for p in places:
            if p is None: continue
            L = s.listing(bank, p); ok = ok and len(L) < 4000 and (s.b[L[-1][0]] in (0xFF, 0xFE))
        return ok
    songs = [s.song(n) for n in range(SONGS)]; effects = [s.effect(n) for n in range(EFFECT_COUNT)]
    shapes, bends = set(), set()
    for bank, places in songs + effects:
        for p in places:
            for q, _w in (s.listing(bank, p) if p is not None else ()):
                if 0xF5 <= s.b[q] <= 0xF7: shapes.add(s.b[q + 1]); bends.add(s.b[q + 2])
    done = []
    for n in range(SONGS):
        pl = player(s, n); frames, again = pl.run(rounds=1, limit=FRAMES * 400); done.append(again or not any(v.on for v in pl.v))
    return [('songs whose voices all read to an end or to a jump back', sum(whole(*x) for x in songs), SONGS),
            ('sound effects whose voices all read to an end or to a jump back', sum(whole(*x) for x in effects), EFFECT_COUNT),
            ('loudness shapes the songs and effects name that exist (below %d, or none)' % SHAPE_COUNT, sum(x < SHAPE_COUNT or x >= 0x80 for x in shapes), len(shapes)),
            ('pitch shapes they name that exist (below %d, or none)' % BEND_COUNT, sum(x < BEND_COUNT or x >= 0x80 for x in bends), len(bends)),
            ('songs that, played, end or come round within 400 seconds', sum(done), SONGS)]


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom')
    a.add_argument('--check', action='store_true'); a.add_argument('--list', action='store_true'); a.add_argument('--song', type=int); a.add_argument('--effect', type=int)
    a.add_argument('--voice', type=int); a.add_argument('--wav'); a.add_argument('--midi'); a.add_argument('--rounds', type=int, default=2)
    a = a.parse_args(); s = Sound(a.rom); bad = 0
    if a.check:
        for what, got, wanted in checks(s):
            print('%-4s  %d of %d  %s' % ('ok' if got == wanted else 'open', got, wanted, what)); bad += got != wanted
    if a.list:
        import ff3_nes_media
        m = ff3_nes_media.Maps(s.r); used = {}
        for g in (0, 1):
            for n in range(256):
                v = m.header(g, n)['song']
                if v < 0x80: used.setdefault(v, []).append('%d/%d' % (g, n))
        for n in range(SONGS):
            pl = player(s, n); frames, again = pl.run(rounds=1)
            print('%2d  voices %s  %6.1f s %s  maps %s' % (n, ''.join(str(i) if v.p is not None else '-' for i, v in enumerate(pl.v)), len(frames) / FRAMES,
                                                         'repeats' if again else 'ends   ', ' '.join(used.get(n, [])[:8]) or '-'))
    if a.song is not None or a.effect is not None:
        pl = player(s, a.song, a.effect); kinds = [v.kind for v in pl.v]
        if not (a.wav or a.midi):
            for i, v in enumerate(pl.v):
                if v.p is None or a.voice not in (None, i): continue
                print('-- %s' % VOICES[v.kind])
                for p, words in s.listing(pl.bank, v.p): print('%05X  %s' % (p, words))
        else:
            frames, again = pl.run(rounds=a.rounds)
            if a.wav: wav(a.wav, render(frames, kinds, fade=again)); print('%s: %.1f s' % (a.wav, len(frames) / FRAMES))
            if a.midi: open(a.midi, 'wb').write(midi(pl.events, pl.ticks, kinds)); print('%s: %d ticks' % (a.midi, pl.ticks))
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
