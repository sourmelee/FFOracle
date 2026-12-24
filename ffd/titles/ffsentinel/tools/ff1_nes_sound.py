#!/usr/bin/env python3
"""Final Fantasy, Famicom and NES: the songs and the sounds of battle, read as the program's own routine reads them and compared with it on the bench.

  python3 -B tools/ff1_nes_sound.py ROM.nes --check                 # every song beside the program, picture of the screen by picture of the screen
  python3 -B tools/ff1_nes_sound.py ROM.nes --list                  # songs: length of one round, who asks for them
  python3 -B tools/ff1_nes_sound.py ROM.nes --song 4 [--voice 0]    # a song in words
  python3 -B tools/ff1_nes_sound.py ROM.nes --song 4 --wav OUT.wav [--rounds 2] | --midi OUT.mid
  python3 -B tools/ff1_nes_sound.py ROM.nes --effect 1 [--wav OUT.wav]            # one of the three sounds of battle

The routine is at 0D:B000 and runs once a picture of the screen (0F:C68B). A song is asked for by writing 40 + its number to 4B. It has three voices: two square
waves and the triangle; the noise is used by the program alone. There is no tempo: six lists of lengths, counted in pictures of the screen, take its place.
Evidence: docs/games/ff1-nes.md. Nothing is written but the file named. Standard library only."""
import argparse, os, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_nes
from ff3_nes_sound import render, wav, midi, FRAMES, NOTES

HOME, SONGS, COUNT = 0x34000, 0x8000, 24                           # bank 0D; eight bytes a song (0D:B033): three places and two bytes 0
PERIODS, OCTAVES = 0xB2F9, 0xB2F3                                  # 48 periods, four octaves; where each octave begins in them (0D:B2CD)
LENGTHS, SPEEDS, SHAPES = 0xB359, 0xB3B9, 0xB3C9                   # six lists of 16 lengths; 16 speeds of the loudness; its 16 shapes of 32 levels
VOICES = ('square 1', 'square 2', 'triangle')
WAVE = (0x70, 0x30)                                                # the wave of the two squares is fixed: a quarter and an eighth (0D:B0D5, 0D:B10E)
EFFECTS = 0x33FA4                                                  # 0C:BFA4: three places
#: songs by who asks for them; the maps' songs come from the list 0F:CFC5
PROGRAM = {1: 'a new party is made (0E:A239)', 2: 'the bridge is crossed (0D:B847), and the puzzle on the ship (0D:AE85)', 3: 'the end (0D:B803)', 4: 'the world, on foot', 5: 'the ship', 6: 'the airship', 15: 'a shop', 16: 'a battle', 17: 'the menu', 18: 'the party has fallen', 19: 'a battle is won', 20: 'one thing of the story is got (0F:D62D)', 21: 'song 1 again (0E:997A)', 24: 'a chest is opened (0F:D633)', 22: 'the game is saved (0E:ABC6)', 23: 'the inn, and things that heal (0E:B58A)'}


class Sound:
    def __init__(self, rom): self.rom = rom; self.b = rom.b

    def byte(self, at): return self.b[HOME + at - 0x8000]

    def word(self, at): return self.byte(at) | self.byte(at + 1) << 8

    def song(self, n):
        """The three places of song ``n``, 1 to 24."""
        return [self.word(SONGS + 8 * (n - 1) + 2 * v) for v in range(3)]

    def command(self, at, lengths=None):
        """(bytes, words) of the command at ``at``."""
        c = self.byte(at); long = lambda: '%d pictures' % self.byte(lengths + (c & 15)) if lengths else 'length %d' % (c & 15)
        if c < 0xC0: return 1, '%s for %s' % (NOTES[c >> 4], long())
        if c < 0xD0: return 1, '%s goes on (the triangle rests) for %s' % ('the note', long())
        if c < 0xD8: return 3, ('%d times more from %04X' % (c & 15, self.word(at + 1))) if c & 15 else 'on at %04X, for ever' % self.word(at + 1)
        if c < 0xE0: return 1, 'octave %d' % (c & 7)
        if c < 0xF0: return 1, 'shape of loudness %d' % (c & 15)
        if c == 0xF8: return 2, 'speed of the shape %d eighths' % self.byte(SPEEDS + (self.byte(at + 1) & 15))
        if 0xF9 <= c < 0xFF: return 1, 'list of lengths %d' % (c - 0xF9)
        return 1, 'end' if c == 0xFF else 'nothing'

    def listing(self, at):
        """[(address, bytes, words)] in the order of the bytes, to the end or to the jump that is for ever."""
        out = []; lengths = None
        while True:
            c = self.byte(at); lengths = LENGTHS + 16 * (c - 0xF9) if 0xF9 <= c < 0xFF else lengths; n, text = self.command(at, lengths); out.append((at, bytes(self.byte(at + i) for i in range(n)), text)); at += n
            if c in (0xFF, 0xD0): return out


class Player:
    """The routine itself, one picture of the screen at a time (0D:B0AF)."""

    def __init__(self, sound, n):
        self.s = sound; self.ticks = 0; self.events = []; self.ended = False; self.rounds = [0, 0, 0]; self.note = [None] * 3; self.chip = [[0x30, 0, 0, 0], [0x30, 0, 0, 0], [0x30, 0, 0, 0]]
        self.v = [{'ptr': p, 'shape': 0, 'pos': 0, 'wait': 0, 'octave': 0, 'lengths': 0, 'speed': 0, 'part': 0, 'loud': 0, 'loop': 0, 'low': 0, 'high': 0} for p in sound.song(n)]
        for v in range(3): self._read(v)

    def _read(self, i):                                              # 0D:B189
        s = self.s; v = self.v[i]
        while True:
            at = v['ptr']; c = s.byte(at)
            if c < 0xD0:
                v['wait'] = s.byte(v['lengths'] + (c & 15)); v['ptr'] = at + 1
                if c < 0xC0:
                    p = v['octave'] + 2 * (c >> 4); v['low'], v['high'] = s.byte(p), s.byte(p + 1); v['pos'] = v['part'] = 0; self._off(i); self.note[i] = (p - PERIODS) // 2; self.events.append((self.ticks, i, 'on', self.note[i]))
                elif i == 2: v['high'] = 0xFF; self._off(i)
                return
            if c < 0xD8:                                             # a count that is running goes down; at 0 the reading goes on behind the jump
                if v['loop']:
                    v['loop'] -= 1
                    if not v['loop']: v['ptr'] = at + 3; continue
                else: v['loop'] = c & 15; self.rounds[i] += not c & 15
                v['ptr'] = s.word(at + 1); continue
            if c < 0xE0: v['octave'] = PERIODS + s.byte(OCTAVES + (c & 7))
            elif c < 0xF0: v['shape'] = SHAPES + 32 * (c & 15)
            elif c == 0xFF: self.ended = True; return
            elif c == 0xF8: v['speed'] = s.byte(SPEEDS + (s.byte(at + 1) & 15)); v['ptr'] = at + 1
            elif c >= 0xF9: v['lengths'] = LENGTHS + 16 * (c - 0xF9)
            v['ptr'] += 1

    def _off(self, i):
        if self.note[i] is not None: self.events.append((self.ticks, i, 'off', self.note[i])); self.note[i] = None

    def frame(self):
        """One picture of the screen: first what was made ready is written, then the voices go on. [(on, new note, first byte, sweep, low, high)]"""
        out = []
        for i in range(2):
            v = self.v[i]; c = self.chip[i]; new = not v['high'] & 0x80; c[0] = v['loud'] | WAVE[i]; c[1] = 0x7F
            if new: c[2], c[3] = v['low'], v['high']; v['high'] = 0x80
            out.append((True, new, c[0], c[1], c[2], c[3]))
        v = self.v[2]; c = self.chip[2]; new = not v['high'] & 0x80
        if new: c[0], c[2], c[3] = 0x8F, v['low'], v['high']; v['high'] = 0x80
        elif v['high'] == 0xFF: c[0] = 0x80
        out.append((True, new, c[0], 0, c[2], c[3])); self.ticks += 1
        for i in range(3):
            v = self.v[i]; v['wait'] = v['wait'] - 1 & 0xFF
            if not v['wait']: self._read(i)
            else:
                v['part'] += v['speed']
                if v['part'] < 8: continue
                v['pos'] = min(v['pos'] + (v['part'] >> 3), 31); v['part'] &= 7
            v['loud'] = self.s.byte(v['shape'] + v['pos']) if v['shape'] else v['loud']
        return out

    def run(self, rounds=1, limit=int(FRAMES * 600)):
        frames = []
        while not self.ended and len(frames) < limit and not all(r >= rounds for r in self.rounds): frames.append(self.frame())
        for i in range(3): self._off(i)
        return frames, not self.ended


def effect(rom, n):
    """One of the three sounds of battle (0C:BEB8): [frames of (square 2, noise)]. Three bytes: pictures of the screen, records of the square wave, records of the noise; then
    records of eight bytes, five for the square wave (four for the chip and how long) and three for the noise (loudness, pitch, how long)."""
    b = rom.b; at = 0x30000 + (b[EFFECTS + 2 * n] | b[EFFECTS + 2 * n + 1] << 8) - 0x8000; length, squares, noises = b[at:at + 3]; at += 3; out = [[(False,) * 2 + (0,) * 4] * 2 for _ in range(length)]
    for v, many, first, size in ((0, squares, 0, 4), (1, noises, 5, 2)):
        t = 0
        for k in range(many):
            r = b[at + 8 * k + first:][:size + 1]
            for i in range(r[size]):
                if t + i < length: out[t + i][v] = (True, i == 0) + (tuple(r[:4]) if v == 0 else (r[0], 0, r[1], 0xFF))
            t += r[size]
    return out


def asked(rom):
    out = {n: [t] for n, t in PROGRAM.items()}
    for n in range(8): out.setdefault(7 + n, []).append('maps with set %d of squares' % n)
    return out


def beside(rom, n, frames):
    """How many of the first ``frames`` pictures of the screen song ``n`` writes the same bytes to the chip in the program as in ``Player``."""
    import mos6502
    b = mos6502.Bench(); b.lay(0x8000, rom.b[HOME:HOME + 0x4000]); b.lay(0xC000, rom.b[0x3C000:0x40000]); b.mem[0x4B] = 0x40 + n
    while b.mem[0x4B]: b.call(0xB000)                                # one voice is laid out per picture of the screen
    p = Player(Sound(rom), n); good = 0
    for _ in range(frames):
        b.call(0xB000); p.frame(); m = b.mem; good += [list(m[0x4000 + 4 * i:0x4004 + 4 * i]) for i in range(2)] == [c for c in p.chip[:2]] and [m[0x4008], m[0x400A], m[0x400B]] == [p.chip[2][k] for k in (0, 2, 3)]
        if p.ended or m[0x4B]: return good - (p.ended != (m[0x4B] == 0x80)), _ + 1
    return good, frames


def checks(rom, frames=1200):
    s = Sound(rom); out = []; say = lambda *a: out.append(a)
    say('lists that lie seam to seam: 48 periods, six lists of 16 lengths, 16 speeds, 16 shapes of 32', (PERIODS + 96 == LENGTHS) + (LENGTHS + 96 == SPEEDS) + (SPEEDS + 16 == SHAPES), 3)
    say('songs: the first begins where their list ends', s.song(1)[0], SONGS + 8 * COUNT); ideal = [round(1789773 / (16 * 130.813 * 2 ** (i / 12)) - 1) for i in range(48)]
    say('periods that are the tempered scale from the C of 130.8 in a second, within 1', sum(abs(s.word(PERIODS + 2 * i) - ideal[i]) <= 1 for i in range(48)), 48)
    good = of = 0
    for n in range(1, COUNT + 1): a, b = beside(rom, n, frames); good += a; of += b
    say('pictures of the screen in which the program writes to the chip what the player writes, 24 songs', good, of)
    ends = [Player(s, n).run()[1] for n in range(1, COUNT + 1)]; say('songs that end (%d) or go round (%d)' % (ends.count(False), ends.count(True)), len(ends), COUNT); return out


def main():
    a = argparse.ArgumentParser(description=__doc__.split('\n')[0]); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--list', action='store_true'); a.add_argument('--song', type=int); a.add_argument('--voice', type=int)
    a.add_argument('--effect', type=int, choices=(0, 1, 2)); a.add_argument('--wav', metavar='OUT.wav'); a.add_argument('--midi', metavar='OUT.mid'); a.add_argument('--rounds', type=int, default=2); a = a.parse_args(); rom = ff1_nes.Rom(a.rom); s = Sound(rom); bad = 0
    if a.check:
        for what, good, of in checks(rom): bad += good != of; print('%s  %s of %s  %s' % ('ok  ' if good == of else 'open', good, of, what))
    if a.list:
        who = asked(rom)
        for n in range(1, COUNT + 1): frames, again = Player(s, n).run(); print('song %2d (%02X)  %6.1f seconds, %s  %s' % (n, 0x40 + n, len(frames) / FRAMES, 'then round again' if again else 'then silence    ', '; '.join(who.get(n, []))))
    if a.effect is not None:
        f = effect(rom, a.effect)
        if a.wav: wav(a.wav, render(f, (1, 3)))
        print('sound of battle %d: %.2f seconds' % (a.effect, len(f) / FRAMES))
    if a.song is not None:
        if not (a.wav or a.midi):
            for v in range(3) if a.voice is None else [a.voice]:
                print('%s, from 0D:%04X' % (VOICES[v], s.song(a.song)[v]))
                for at, raw, text in s.listing(s.song(a.song)[v]): print('  0D:%04X  %-8s  %s' % (at, raw.hex(), text))
        p = Player(s, a.song); frames, again = p.run(a.rounds)
        if a.wav: wav(a.wav, render(frames, (0, 1, 2), fade=again)); print('%s: %.1f seconds' % (a.wav, len(frames) / FRAMES))
        if a.midi:
            with open(a.midi, 'wb') as f: f.write(midi([(0, None, 'tempo', FRAMES * 60 / 24)] + p.events, p.ticks, (0, 1, 2)))
            print('%s: %d notes' % (a.midi, sum(e[2] == 'on' for e in p.events)))
    return 1 if bad else 0


if __name__ == '__main__': sys.exit(main())
