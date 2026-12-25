#!/usr/bin/env python3
"""Final Fantasy, MSX2 (1989): songs and sounds, read from the owner's game disk and written as MIDI.

  python3 -B tools/ff1_msx_sound.py GAME.dsk --check               # what is read whole
  python3 -B tools/ff1_msx_sound.py GAME.dsk --list                # the songs, their tracks and lengths
  python3 -B tools/ff1_msx_sound.py GAME.dsk --song TOWN           # its commands
  python3 -B tools/ff1_msx_sound.py GAME.dsk --midi OUT_FOLDER     # all of them

Writes only below the folder named. A song has three tracks for the sound chip of the MSX (PSG) and nine for the FM chip of a music
cartridge (MSX-MUSIC); both play together. Evidence: docs/games/ff1-msx.md."""
import argparse, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff1_msx

#: how many bytes a command takes in the list of commands (4000:373F of MAIN.COM), its name, how many bytes follow it
COMMANDS = ((36, 'note', 0), (1, 'rest', 0), (2, 'octave by', 0), (8, 'octave', 0), (2, 'volume by', 0), (16, 'volume', 0), (32, 'instrument', 0), (16, 'repeat', 0), (1, 'end of repeat', 0), (16, 'fade', 0), (16, 'slide', 0),
            (4, 'length by', 0), (91, 'length', 0), (8, 'gate', 0), (1, 'length', 1), (1, 'repeat', 1), (1, 'instrument', 1), (1, 'register', 2), (1, 'swing', 1), (1, 'switch', 1))
FM = ('own', 'violin', 'guitar', 'piano', 'flute', 'clarinet', 'oboe', 'trumpet', 'organ', 'horn', 'synthesizer', 'harpsichord', 'vibraphone', 'synthesizer bass', 'bass', 'electric guitar')
GENERAL = (80, 40, 24, 0, 73, 71, 68, 56, 16, 60, 81, 6, 11, 38, 32, 27)        # General MIDI for the sounds of the FM chip
TRACKS = ('PSG A', 'PSG C', 'PSG B') + tuple('FM %d' % (i + 1) for i in range(9))
DRUMS = {9: (36, 36), 10: (38, 45), 11: (42, 49)}                # the last three tracks are drums: bass drum; snare or tom; hi-hat or cymbal, by the last switch
TICKS = 60                                                       # a second: one step a picture of the screen


def command(b, p):
    """(name, number, what follows, the place behind it) of the command at ``p``; a 0 ends a track."""
    v = b[p]
    if not v: return 'end', 0, b'', p + 1
    v -= 1
    for many, name, more in COMMANDS:
        if v < many: return name, v, b[p + 1:p + 1 + more], p + 1 + more
        v -= many


class Song:
    def __init__(self, b):
        self.b = b; self.first = struct.unpack_from('<H', b)[0]; self.tracks = []; at = 2      # a word (how many tracks sound), then the tracks: the place of the next one, the commands
        while True:
            then = struct.unpack_from('<H', b, at)[0]
            if not then: self.end = at + 2; break
            self.tracks.append((at + 2, then)); at = then

    def listing(self, k):
        p, stop = self.tracks[k]; out = []
        while True:
            name, n, more, then = command(self.b, p); out.append((p, name, n, more)); p = then
            if name == 'end' or p >= stop: return out, p

    def play(self, k, rounds=1, most=TICKS * 900):
        """([(tick, length, key, volume, instrument, slurred, noise)], the ticks of the track, the tick it goes on from for ever or None). An endless repeat is gone through ``rounds`` times."""
        psg = k < 3; b = self.b; p, stop = self.tracks[k]; now = 0; octave = volume = 0; length = 1; gate = 0; tone = drum = 0; out = []; stack = []; tie = False; back = None
        while now < most and p < stop:
            at = p; name, n, more, p = command(b, p); n = more[0] if more and name != 'register' else n
            if name == 'end': break
            if name == 'note' or name == 'instrument' and psg:
                held = length - (length * gate >> 3)
                key = DRUMS[k][drum] if k in DRUMS else 12 * (octave + 1 + psg) + n // 3 if name == 'note' else None     # three pitches a key, 17 cents apart; songs use the middle one
                out.append((now, held if not tie else length, key, volume, tone, tie, n if key is None else None)); tie = False; now += length
            elif name == 'rest': now += length
            elif name == 'octave by': octave = octave + (1 if n else -1) & 7
            elif name == 'octave': octave = n
            elif name == 'volume by': volume = volume + (1 if n else -1) & 15
            elif name == 'volume': volume = n
            elif name == 'instrument': tone = n
            elif name == 'length by': length = length + (-2, -1, 1, 2)[n] & 255
            elif name == 'length': length = n or 256
            elif name == 'gate': gate = n
            elif name == 'repeat': stack.append([p, n, now])
            elif name == 'end of repeat' and stack:
                if stack[-1][1] == 0:
                    back = stack[-1][2] if back is None else back; rounds -= 1
                    if rounds <= 0: break
                    p = stack[-1][0]
                else:
                    stack[-1][1] -= 1
                    if stack[-1][1]: p = stack[-1][0]
                    else: stack.pop()
            elif name == 'switch' and n == 0: tie = True
            elif name == 'switch' and n > 3: drum = int(n > 4)
        return out, now, back

    def midi(self, rounds=1):
        """A file of 30 steps a quarter at 120 quarters a minute, so that a step is a picture of the screen."""
        chunks = [b'\0\xff\x51\x03' + (500000).to_bytes(3, 'big') + b'\0\xff\x2f\0']
        for k in range(len(self.tracks)):
            notes, end, _back = self.play(k, rounds)
            if not notes: continue
            chan = k; events = []; tone = None; name = TRACKS[k].encode(); body = b'\0\xff\x03' + bytes([len(name)]) + name
            for at, held, key, volume, sound, _tie, noise in notes:
                program = 80 if k < 3 else GENERAL[sound] if sound < 16 else 81
                drum = noise is not None or k in DRUMS
                if not drum and program != tone: events.append((at, 1, bytes([0xC0 | chan, program]))); tone = program
                on = (0x99, key or 42) if drum else (0x90 | chan, min(127, key)); loud = 24 + 6 * volume
                events += [(at, 2, bytes([on[0], on[1], loud])), (at + max(1, held), 0, bytes([on[0], on[1], 0]))]
            now = 0
            for at, _order, raw in sorted(events, key=lambda e: e[:2]): body += number(at - now) + raw; now = at
            chunks.append(body + number(max(0, end - now)) + b'\xff\x2f\0')
        return b'MThd' + struct.pack('>IHHH', 6, 1, len(chunks), 30) + b''.join(b'MTrk' + struct.pack('>I', len(c)) + c for c in chunks)


def number(v):
    out = [v & 127]
    while v > 127: v >>= 7; out.append(v & 127 | 128)
    return bytes(reversed(out))


class Effects:
    """The 18 sounds of FF.BGE: a count, a word each (its place), then pieces of a length and commands, up to a length of 0. They sound on PSG C, over the song."""
    def __init__(self, b):
        self.b = b; n = struct.unpack_from('<H', b)[0]; self.places = struct.unpack_from('<%dH' % n, b, 2); self.end = 0; self.pieces = []
        for p in self.places:
            found = []
            while b[p]: found.append((p + 1, p + 1 + b[p])); p += 1 + b[p]
            self.pieces.append(found); self.end = max(self.end, p + 1)

    def song(self, i):
        """The sound as a song of one track."""
        s = Song.__new__(Song); s.b = self.b; s.first = 1; s.tracks = [self.pieces[i][-1]]; s.end = self.end; return s


def songs(disk): return {n[:-4]: Song(b) for n, b in disk.files.items() if n.endswith('.BGM')}


def effects(disk): return Effects(disk.files['FF.BGE'])


def checks(disk):
    out = []; S = songs(disk); whole = alike = 0
    for s in S.values():
        L = [s.play(k) for k in range(len(s.tracks))]; whole += all(s.listing(k)[1] == t[1] for k, t in enumerate(s.tracks)) and not any(s.b[s.end:]) and s.first == len(s.tracks)
        round_ = {e - b for n, e, b in L if n and b is not None}; alike += all(max(round_) % r == 0 for r in round_) if round_ else max(e for _n, e, _b in L) > 0
    out.append(('songs whose tracks are read to their last byte, with nothing behind them', whole, len(S))); out.append(('songs whose tracks go round together', alike, len(S)))
    E = effects(disk); out.append(('sounds whose pieces are read to their last byte', sum(all(E.song(i).listing(0)[1] == p[-1][1] for _ in (0,)) for i, p in enumerate(E.pieces)), len(E.pieces))); out.append(('bytes behind the sounds, but for the mark 1A of the end', len(E.b[E.end:].rstrip(b'\0').lstrip(b'\x1a')), 0)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); add = p.add_argument; add('disk'); add('--check', action='store_true'); add('--list', action='store_true'); add('--song'); add('--midi'); a = p.parse_args(); d = ff1_msx.Disk(a.disk); S = songs(d)
    if a.check: [print('%-90s %s of %s' % x) for x in checks(d)]
    if a.list:
        for n, s in S.items(): P = [s.play(k) for k in range(len(s.tracks))]; print('%-9s %2d %s' % (n, s.first, ' '.join('%d%s' % (e, '' if b is None else '<%d' % b) if notes else '-' for notes, e, b in P)))
        E = effects(d); print('sounds', [E.song(i).play(0)[1] for i in range(len(E.pieces))], [len(p) for p in E.pieces])
    if a.song:
        s = S[a.song.upper()]
        for k in range(len(s.tracks)): print(TRACKS[k], ' | '.join(' '.join(map(str, (n, v, *m) if m else (n, v))) for _p, n, v, m in s.listing(k)[0]))
    if a.midi:
        os.makedirs(a.midi, exist_ok=True)
        for n, s in [*S.items(), *(('sound%02d' % (i + 1), effects(d).song(i)) for i in range(len(effects(d).pieces)))]: open(os.path.join(a.midi, n + '.mid'), 'wb').write(s.midi())
    return 0


if __name__ == '__main__': sys.exit(main())
