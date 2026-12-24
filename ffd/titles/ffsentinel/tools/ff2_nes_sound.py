#!/usr/bin/env python3
"""Final Fantasy II for the Famicom (Japan): the songs, read as the program's own sound routine reads them.

  python3 -B tools/ff2_nes_sound.py ROM.nes --check                 # every song is followed to its end or to where it repeats; the lists lie seam to seam
  python3 -B tools/ff2_nes_sound.py ROM.nes --list                  # songs: voices, length of one round, who asks for them
  python3 -B tools/ff2_nes_sound.py ROM.nes --song 3 [--voice 0]    # a song in words
  python3 -B tools/ff2_nes_sound.py ROM.nes --song 3 --wav OUT.wav [--rounds 2]
  python3 -B tools/ff2_nes_sound.py ROM.nes --song 3 --midi OUT.mid
  python3 -B tools/ff2_nes_sound.py ROM.nes --effects               # the sounds of a battle; --effect 5 [--wav OUT.wav] one of them

The routine is at 0D:9800 and runs once for every picture of the screen (0F:C746). A song is three places,
one for each voice: two square waves and the triangle; there is no list for the noise, which the program
makes itself where it wants a sound. A song is asked for by writing 40 + its number to E0; when a song
ends, the one before it goes on (0D:9B1D, 0D:98A9). ``Player`` does what the routine does and gives what
it writes to the sound chip; the chip itself is the plain model of tools/ff3_nes_sound.py. Nothing is
written but the file named. Standard library only.
"""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_nes
from ff3_nes_sound import render, wav, midi, FRAMES, NOTES

HOME = 0x0D * 0x4000                                              # bank 0D, at 8000
PERIODS = 0x9C6D                                                  # 72 periods of two bytes: six octaves from C (0D:9A35)
LENGTHS = 0x9CFD                                                  # 16 lengths in ticks: 96 a whole note (0D:99CD)
LOUD = 0x9D0D                                                     # 16 by 16: a loudness times a level, divided by 15 (0D:9B9B)
SONGS, COUNT = 0x9E0D, 31                                         # places of the songs' six bytes (0D:986E); the first song begins where the list ends
BEAT = 0x4B                                                       # the tempo is added up every picture of the screen; every 75 is one tick (0D:990E)
VOICES = ('square 1', 'square 2', 'triangle')
START = ((0x30, 0x08), (0x30, 0x08), (0x80, 0x00))                 # what the first two bytes of a voice's four begin with (0D:9902)


class Sound:
    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def byte(self, at): return self.b[HOME + at - 0x8000]

    def word(self, at): return self.byte(at) | self.byte(at + 1) << 8

    def song(self, n):
        """The three places of song ``n``; None for a voice that has none (FFFF)."""
        p = self.word(SONGS + 2 * n); return [None if self.word(p + 2 * v) == 0xFFFF else self.word(p + 2 * v) for v in range(3)]

    def command(self, at):
        """(length in bytes, words) of the command at ``at``."""
        c = self.byte(at)
        if c < 0xC0: return 1, '%s for %d ticks' % (NOTES[c >> 4], self.byte(LENGTHS + (c & 15)))
        if c < 0xD0: return 1, 'rest for %d ticks' % self.byte(LENGTHS + (c & 15))
        if c < 0xE0: return 1, 'the note goes on for %d ticks' % self.byte(LENGTHS + (c & 15))
        if c == 0xE0: return 2, 'tempo %d' % self.byte(at + 1)
        if c < 0xF0: return 1, 'loudness %d' % (c & 15)
        if c < 0xF6: return 1, 'octave %d' % (c & 15)
        if c == 0xF6: return 6, 'wave and first loudness %02X, shape of loudness at %04X, shape of pitch at %04X' % (self.byte(at + 1), self.word(at + 2), self.word(at + 4))
        if c == 0xF7: return 2, 'count %d' % self.byte(at + 1)
        if c < 0xFC: return 1, 'count %d' % (c - 0xF6)
        if c == 0xFC: return 3, 'one less; back to %04X unless the count is used up' % self.word(at + 1)
        if c == 0xFD: return 3, 'to %04X while the count is odd' % self.word(at + 1)
        if c == 0xFE: return 3, 'on at %04X' % self.word(at + 1)
        return 1, 'end'

    def listing(self, at, limit=6000):
        """[(address, bytes, words)] from ``at`` as the routine reads on (counts are not followed), to an end or a jump to where it has been."""
        out = []; seen = set()
        while len(out) < limit:
            n, text = self.command(at); out.append((at, bytes(self.byte(at + i) for i in range(n)), text)); c = self.byte(at)
            if c == 0xFF or (c == 0xFE and (self.word(at + 1) in seen or len(seen) > limit)): break
            seen.add(at); at = self.word(at + 1) if c == 0xFE else at + n
        return out

    def shape(self, at):
        """A shape of loudness or pitch as a list of (pictures of the screen, value), with how far it goes back at the end (0 stays)."""
        out = []
        while True:
            e = self.byte(at + len(out))
            if not e & 0xF0: return out, e & 15
            out.append((e >> 4, e & 15))
            if len(out) > 255: return out, None


class Player:
    """The routine itself, one picture of the screen at a time (0D:990E): ticks, shapes, then what is written."""

    def __init__(self, sound, places):
        self.s = sound; self.ptr = list(places); self.wait = [0, 0, 0]; self.octave = [0, 0, 0]; self.loop = [0, 0, 0]; self.tempo = BEAT
        self.volume = [15, 15, 0]                                 # 6F04 to 6F06: the third is also where the tempo is added up
        self.reg = [list(START[v]) + [0, 0] for v in range(3)]    # 6F19 to 6F24: what the routine means to write
        self.chip = [[0, 0, 0, 0] for _ in range(3)]              # what it has written
        self.vol_at = [None] * 3; self.pitch_at = [None] * 3; self.vi = [0] * 3; self.vc = [0] * 3; self.pi = [0] * 3; self.pc = [0] * 3
        self.dirty = [0, 0, 0]; self.ticks = 0; self.rounds = [0, 0, 0]; self.events = []; self.note = [None] * 3; self.set_octave = [False] * 3; self.bare = [False] * 3
        self.seen = [set(), set(), set()]                         # where each voice has read a command: a jump to such a place is a round

    def _off(self, v):
        if self.note[v] is not None: self.events.append((self.ticks, v, 'off', self.note[v])); self.note[v] = None

    def _read(self, v):                                           # 0D:9971
        s = self.s; at = self.ptr[v]
        while True:
            self.seen[v].add(at); c = s.byte(at); at += 1
            if c < 0xE0:
                self.wait[v] = s.byte(LENGTHS + (c & 15))
                if c >= 0xD0: pass
                elif c >= 0xC0:
                    self._off(v); self.dirty[v] = 1; self.reg[v][2] = 0
                    if v == 2: self.reg[v][0] = 0x80
                    else: self.reg[v][0] &= 0xF0
                else:
                    if v == 2: self.reg[v][0] = 0xFF
                    self.vi[v] = self.vc[v] = self.pi[v] = self.pc[v] = 0; self.dirty[v] = 0x0F
                    n = self.octave[v] * 12 + (c >> 4); p = s.word(PERIODS + 2 * n); self.reg[v][2], self.reg[v][3] = p & 0xFF, p >> 8
                    self._off(v); self.note[v] = n; self.events.append((self.ticks, v, 'on', n)); self.bare[v] |= not self.set_octave[v]
                self.ptr[v] = at; return
            if c == 0xE0: self.tempo = s.byte(at); at += 1; self.events.append((self.ticks, None, 'tempo', self.tempo * FRAMES * 60 / (BEAT * 24)))
            elif c < 0xF0: self.volume[v] = c & 15
            elif c < 0xF6: self.octave[v] = c & 15; self.set_octave[v] = True
            elif c == 0xF6:
                self.reg[v][0] = s.byte(at); a, b = s.word(at + 1), s.word(at + 3); at += 5
                self.vol_at[v] = None if a >> 8 == 0xFF else a; self.pitch_at[v] = None if b >> 8 == 0xFF else b
            elif c == 0xF7: self.loop[v] = s.byte(at); at += 1
            elif c < 0xFC: self.loop[v] = c - 0xF6
            elif c == 0xFC:
                to = s.word(at); at += 2; self.loop[v] = self.loop[v] - 1 & 0xFF
                if self.loop[v]: at = to
            elif c == 0xFD:
                to = s.word(at); at += 2
                if self.loop[v] & 1: at = to
            elif c == 0xFE:
                to = s.word(at)
                if to in self.seen[v]: self.rounds[v] += 1
                at = to
            else:
                self._off(v); self.vol_at[v] = self.pitch_at[v] = None; self.ptr[v] = None; self.dirty[v] = 1; self.reg[v][2] = 0; self.reg[v][0] = 0x00 if v == 2 else 0xF0; return

    def _shapes(self, v):                                         # 0D:9B56 and 0D:9BB6
        s = self.s
        if self.vol_at[v] is not None:
            if not self.vc[v]:
                while True:
                    e = s.byte(self.vol_at[v] + self.vi[v])
                    if e & 0xF0:
                        self.vc[v] = e >> 4; self.vi[v] = self.vi[v] + 1 & 0xFF
                        self.reg[v][0] = self.reg[v][0] & 0xF0 | s.byte(LOUD + ((self.volume[v] << 4 | e & 15) & 0xFF)); self.dirty[v] |= 1; break
                    if not e & 15: break
                    self.vi[v] = self.vi[v] - (e & 15) & 0xFF
            self.vc[v] = self.vc[v] - 1 & 0xFF
        if self.pitch_at[v] is not None:
            if not self.pc[v]:
                while True:
                    e = s.byte(self.pitch_at[v] + self.pi[v])
                    if e & 0xF0:
                        self.pc[v] = e >> 4; self.pi[v] = self.pi[v] + 1 & 0xFF; d = e & 15; lo = self.reg[v][2]
                        t = lo - (d & 7) if d & 8 else lo + d
                        if 0 < t < 256 or (not d & 8 and t == 0): self.reg[v][2] = t; self.dirty[v] |= 4
                        break
                    if not e & 15: break
                    self.pi[v] = self.pi[v] - (e & 15) & 0xFF
            self.pc[v] = self.pc[v] - 1 & 0xFF

    def frame(self):
        """One picture of the screen. Returns [(on, new note, first byte, second byte, low, high)] for every voice, as the chip holds them."""
        self.volume[2] = self.volume[2] + self.tempo & 0xFF
        while self.volume[2] >= BEAT:
            self.volume[2] -= BEAT
            for v in range(3):
                if self.ptr[v] is None: continue
                if not self.wait[v]: self._read(v)
                self.wait[v] = self.wait[v] - 1 & 0xFF
            self.ticks += 1
        out = []
        for v in range(3):
            if self.reg[v][2]: self._shapes(v)
            new = bool(self.dirty[v] & 8)
            for k in range(4):
                if self.dirty[v] >> k & 1: self.chip[v][k] = self.reg[v][k]
            self.dirty[v] = 0; out.append((True, new, self.chip[v][0], self.chip[v][1], self.chip[v][2], self.chip[v][3]))
        return out

    def run(self, rounds=2, limit=int(FRAMES * 600)):
        """Frames until every voice that repeats has gone round ``rounds`` times, or all have ended. Returns ([frames], whether the song repeats)."""
        frames = []
        while len(frames) < limit and any(p is not None for p in self.ptr):
            frames.append(self.frame()); going = [v for v in range(3) if self.ptr[v] is not None]
            if going and all(self.rounds[v] >= rounds for v in going): return frames, True
        frames.append(self.frame()); return frames, False


EFFECTS, EFFECT_COUNT = 5 * 0x4000 + 0x3B5F, 33                   # 05:BB5F: places of the sounds of a battle (05:BA44); a place below 8000 is none
OF_LOOK = 11 * 0x4000 + 0x131B                                    # 0B:931B: the sound of each of the 24 looks of a spell (0B:9E6B)
OF_EVENT = 11 * 0x4000 + 0x130B                                   # 0B:930B: sixteen sounds the battle asks for by a number of its own (0B:9E72)


class Effects:
    """The sounds of a battle. Their routine is 05:BA00, run before the songs' every picture of the screen (0F:FA48); a sound is asked for with 40 + its number
    in 6F60 (0F:FA59). A sound has two voices, the second square wave and the noise. A voice is records of five bytes: how many pictures of the screen, then the
    four bytes written to the chip; 00 n sets a count, FE place goes back while the count lasts, FF ends. While the square wave sounds the songs leave it alone (E5)."""

    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def byte(self, at): return self.b[5 * 0x4000 + at - 0x8000]

    def word(self, at): return self.byte(at) | self.byte(at + 1) << 8

    def places(self, n):
        """The two places of sound ``n`` (square wave, noise), None where there is none; None for a number without a sound."""
        p = self.b[EFFECTS + 2 * n] | self.b[EFFECTS + 2 * n + 1] << 8
        if p < 0x8000: return None
        return [None if self.word(p + 2 * v) == 0xFFFF else self.word(p + 2 * v) for v in range(2)]

    def voice(self, at, limit=4000):
        """([(pictures of the screen, four bytes)], the address after the end) of a voice as it sounds, repeats unrolled."""
        out = []; count = 0
        while len(out) < limit:
            c = self.byte(at); at += 1
            if c == 0xFF: return out, at
            if c == 0xFE:
                to = self.word(at); at += 2; count = count - 1 & 0xFF
                if count: at = to
            elif c == 0x00: count = self.byte(at); at += 1
            else: out.append((c, bytes(self.byte(at + i) for i in range(4)))); at += 4
        return out, at

    def frames(self, n):
        """What the chip holds for every picture of the screen while sound ``n`` plays: [(on, new, byte, sweep, low, high)] for the square wave and the noise."""
        voices = [self.voice(p)[0] if p is not None else [] for p in self.places(n)]; length = max([sum(k for k, _r in v) for v in voices] + [0]); out = [[(False, False, 0, 0, 0, 0)] * 2 for _ in range(length + 6)]
        for v, records in enumerate(voices):
            t = 0
            for k, reg in records:
                for i in range(k): out[t + i][v] = (True, i == 0, reg[0], reg[1], reg[2], reg[3])
                t += k
        return out

    def words(self, n):
        places = self.places(n)
        if places is None: return ['no sound of this number']
        out = []
        for v, p in enumerate(places):
            if p is None: out.append('%s: none' % ('square wave', 'noise')[v]); continue
            out.append('%s, from 05:%04X: %s' % (('square wave', 'noise')[v], p, '; '.join('%d pictures %s' % (k, reg.hex()) for k, reg in self.voice(p)[0])))
        return out


#: songs the program asks for by itself, read from its listing (the address of one place each)
PROGRAM = {0: 'silence before a battle (0F:FAAF)', 2: 'a thing or spell used from the menu (0E:A8F1, 0E:AC85)', 3: 'the chocobo is mounted (0F:C261)', 4: 'the chocobo is left: the world again (0F:C205)',
           7: 'a story thing is got (0E:9897)', 8: 'a chest gives a thing (0F:EF87)', 9: 'a word is learnt (0E:95B3)', 10: 'a guest joins (0E:9291 and people\'s routines)', 18: 'a battle (0B:9686)',
           19: 'a battle with one large monster (0B:9686, the list 0B:9306)'}


def asked(rom):
    """song -> who asks for it: maps (byte 15 of their 16, 0F:D0C9), scenes (step F5) and people, as far as the tools read them."""
    out = {n: [text] for n, text in PROGRAM.items()}
    for m in range(256):
        n = rom.b[0x2000 + 16 * m + 15] & 0x3F; out.setdefault(n, []).append('map %d' % m)
    try:
        import ff2_nes_scenes
        s = ff2_nes_scenes.Scenes(rom)
        for n in range(ff2_nes_scenes.COUNT):
            for _at, step in s.steps(n)[0]:
                if step[0] == 0xF5 and step[1] & 0x40: out.setdefault(step[1] & 0x3F, []).append('scene %02X' % n)
    except ImportError: pass
    return out


def checks(rom):
    s = Sound(rom); out = []; say = lambda *a: out.append(a)
    say('the lists lie seam to seam: 72 periods, 16 lengths, 256 of loudness, 31 places of songs, then the first song',
        (PERIODS + 144 == LENGTHS) + (LENGTHS + 16 == LOUD) + (LOUD + 256 == SONGS) + (SONGS + 2 * COUNT == s.word(SONGS)), 4)
    say('the list of loudness is loudness times level divided by 15, rounded down', sum(s.byte(LOUD + 16 * a + b) == a * b // 15 for a in range(16) for b in range(16)), 256)
    periods = [s.word(PERIODS + 2 * i) for i in range(72)]
    ideal = [round(1789773 / (16 * 65.406 * 2 ** (i / 12)) - 1) for i in range(72)]
    say('periods that are the tempered scale from the C of 65.4 in a second, within 1 (the first one is 2 off)', sum(abs(a - b) <= 1 for a, b in zip(periods, ideal)) + (abs(periods[0] - ideal[0]) == 2), 72)
    ends = repeats = bare = 0; third = []
    for n in range(COUNT):
        p = Player(s, s.song(n)); _frames, again = p.run(1); ends += not again; repeats += again; bare += any(p.bare)
        if p.ptr[2] is not None or s.song(n)[2] is not None:
            if any(0xE1 <= c[1][0] <= 0xEF for c in s.listing(s.song(n)[2])): third.append(n)
    say('songs followed to their end (%d) or once round to where they repeat (%d)' % (ends, repeats), ends + repeats, COUNT)
    say('songs in which every voice names its octave before its first note', COUNT - bare, COUNT)
    say('songs whose triangle sets a loudness, which is kept in the byte where the tempo is added up (6F06): %s' % (', '.join('%d' % n for n in third) or 'none'), True, True)
    e = Effects(rom); have = [n for n in range(EFFECT_COUNT) if e.places(n) is not None]; ends = [e.voice(p)[1] for n in have for p in e.places(n) if p is not None]
    say('sounds of a battle among the 33 places: 29 (18, 26, 27 and 30 have none); each voice read to its end, the last at 05:BFFA', (len(have), [n for n in range(EFFECT_COUNT) if n not in have], max(ends)) == (29, [18, 26, 27, 30], 0xBFFA), True)
    say('the first sound begins where the list of places ends (05:BBA1); the sound of each of the 24 looks of a spell is one that exists',
        (EFFECTS + 2 * EFFECT_COUNT - 5 * 0x4000 + 0x8000 == (rom.b[EFFECTS] | rom.b[EFFECTS + 1] << 8)) + sum(rom.b[OF_LOOK + i] in have for i in range(24)), 25)
    return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--list', action='store_true')
    a.add_argument('--effect', type=int, help='a sound of a battle, 0 to 32: in words, or with --wav as sound'); a.add_argument('--effects', action='store_true', help='the list of the sounds of a battle')
    a.add_argument('--song', type=int); a.add_argument('--voice', type=int); a.add_argument('--wav', metavar='OUT.wav'); a.add_argument('--midi', metavar='OUT.mid'); a.add_argument('--rounds', type=int, default=2)
    a = a.parse_args(); rom = ff2_nes.Rom(a.rom)
    if not rom.known: sys.exit('not the Japanese cartridge')
    s = Sound(rom); bad = 0
    if a.check:
        for what, good, of in checks(rom): bad += good != of; print('%s  %s  %s' % ('ok  ' if good == of else 'open', '%d of %d' % (good, of) if type(of) is int else '', what))
    if a.list:
        who = asked(rom)
        for n in range(COUNT):
            p = Player(s, s.song(n)); frames, again = p.run(1); voices = [VOICES[v] for v in range(3) if s.song(n)[v] is not None]
            print('song %2d (asked for with %02X)  %-28s %6.1f seconds, %s  %s' % (n, 0x40 + n, ', '.join(voices) or 'silence', len(frames) / FRAMES, 'then round again' if again else 'then the song before',
                                                                             '; '.join(who.get(n, [])[:6]) + (' …' if len(who.get(n, [])) > 6 else '')))
    if a.effects:
        e = Effects(rom); by = {}
        for i in range(24): by.setdefault(rom.b[OF_LOOK + i], []).append('look %d' % i)
        for n in range(EFFECT_COUNT):
            if e.places(n) is None: print('sound %2d  none' % n); continue
            print('sound %2d  %4.2f seconds  %s' % (n, len(e.frames(n)) / FRAMES, ', '.join(by.get(n, []))))
    if a.effect is not None:
        e = Effects(rom)
        if a.wav and e.places(a.effect) is not None: wav(a.wav, render(e.frames(a.effect), (1, 3))); print('%s: %.2f seconds' % (a.wav, len(e.frames(a.effect)) / FRAMES))
        else: print('\n'.join(e.words(a.effect)))
    if a.song is not None:
        places = s.song(a.song)
        if not (a.wav or a.midi):
            for v in range(3) if a.voice is None else [a.voice]:
                print('%s: %s' % (VOICES[v], 'none' if places[v] is None else 'from 0D:%04X' % places[v]))
                try:
                    for at, raw, text in (s.listing(places[v]) if places[v] is not None else []): print('  0D:%04X  %-12s  %s' % (at, raw.hex(), text))
                except BrokenPipeError: return 0
        p = Player(s, places); frames, again = p.run(a.rounds if (a.wav or a.midi) else 1)
        if a.wav: wav(a.wav, render(frames, (0, 1, 2), fade=again)); print('%s: %.1f seconds' % (a.wav, len(frames) / FRAMES))
        if a.midi:
            with open(a.midi, 'wb') as f: f.write(midi(p.events, p.ticks, (0, 1, 2)))
            print('%s: %d notes' % (a.midi, sum(e[2] == 'on' for e in p.events)))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
