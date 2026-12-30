#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: songs, sounds and waves, in Square's own form AKAO (the kind of the later discs, read by tools/ff2_psx_sound.py and tools/ff8_sound.py).

  python3 -B tools/ff9_sound.py DISC --check
  python3 -B tools/ff9_sound.py DISC --list                 # the songs: tracks, tempo, waves, which fields ask for them
  python3 -B tools/ff9_sound.py DISC --song 5               # a song in words
  python3 -B tools/ff9_sound.py DISC --menus DIR            # the menus' sounds as WAV, played by the game's own sound program
  python3 -B tools/ff9_sound.py DISC --play 4 30 --into DIR   # songs as WAV, played by the game's own sound program with the chip's echo, and where they come round
  python3 -B tools/ff9_sound.py DISC --out DIR              # songs and sounds as MIDI, waves and recordings as WAV (DIR stays outside Git)

Kind 07 is a song, 08 a sound, 09 a set of waves, 18h one long wave played as it is. Folder 9 holds a song with its waves in each file, folder 11 sets of waves by number; fields, battles, weapons
and folder 1 bring sounds of their own. Evidence: docs/games/ff9-psx-sound.md.
"""
import argparse
import collections
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_psx_sound as S
import ff8_sound as E
import ff9_psx as X
from ff9_field import FIELDS as F
from ff1_psx_sound import wav, wave

SONG, SOUND, WAVES, LONG, GROUP = 7, 8, 9, 0x18, 0x1B                                                  # kinds
SONGS, SETS = 9, 11                                                                                     # folders
NONE_FE = 0x1A, 0x1B, 0x1D, 0x1E                                                                        # commands behind FE without values that the earlier games lack (table 8006FCE0)


def command(b, p):
    if b[p] == 0xFE and b[p + 1] in NONE_FE: return 0xFE00 | b[p + 1], b'', p + 2
    if b[p] == 0xE0: return 0xE0, b'', p + 1
    return S.command(b, p)


def track(b, p, end, stop=False):
    out = []
    while p < end and b[p] != 0xFF:
        c, v, q = command(b, p)
        if q > end: raise ValueError('a track runs over %X' % end)
        out.append((p, c, v)); p = q
        if stop and c in (0xA0, 0xCA): break                                                            # a sound ends, or goes round for ever
    return out, p


class Song(E.Song):
    """`number` is the song's own; the file and the archive count differently."""
    def __init__(self, b):
        if b[:4] != b'AKAO': raise ValueError('no AKAO')
        self.b = b; self.number, self.length = struct.unpack_from('<2H', b, 4); self.bank, = struct.unpack_from('<I', b, 20); many = bin(struct.unpack_from('<I', b, 32)[0]).count('1'); i, d = struct.unpack_from('<2I', b, 48)
        self.instruments = 48 + i if i else None; self.drums = 52 + d if d else None; self.first = [64 + 2 * k + struct.unpack_from('<H', b, 64 + 2 * k)[0] for k in range(many)]
        marks = sorted(set(self.first) | {self.instruments or self.drums or self.length}); self.ends = [next((m for m in marks if m > p), self.length) for p in self.first]; self.tracks = [track(b, p, e) for p, e in zip(self.first, self.ends)]

    def round(self):
        """How long one round is by the notes, in the program's ticks: the length between a track's jump back and the place it jumps to, for all tracks together (the least common multiple); 0 when no track jumps back. A tick is 65,536 / tempo
        steps of the program (`FE00`), 240 steps a second."""
        follow = self.echoes(); out = 1; any_ = False
        for k, (events, _end) in enumerate(self.tracks):
            if k in follow: at = S.target(events[-1][0], events[-1][2]); events = events[:-1] + [x for x in self.tracks[follow[k]][0] if x[0] >= at]
            place = {a: i for i, (a, _c, _v) in enumerate(events)}; now = i = 0; loops = []; first = {}
            for _guard in range(200000):
                if i >= len(events): break
                a, c, v = events[i]; i += 1; first.setdefault(a, now)
                if c < 0x9A: now += S.LENGTHS[c % 11]
                elif 0xF0 <= c <= 0xFD: now += v[0]
                elif c == 0xC8: loops.append([i, 0])
                elif c == 0xC9 and loops:
                    loops[-1][1] += 1
                    if loops[-1][1] < v[0]: i = loops[-1][0]
                    else: loops.pop()
                elif c in (0xCA, 0xFE06):
                    to = events[loops[-1][0]][0] if c == 0xCA and loops else S.target(a, v) if c == 0xFE06 else None
                    if to in first: long = now - first[to]; any_ |= long > 0; out = math.lcm(out, long) if long else out; break
                    if to in place: i = place[to]
                elif c == 0xA0: break
        return out if any_ else 0


def parts(b):
    """A sound, kind 08: how many parts follow one another, then the places of all but the first; each part has the places of one or two tracks. -> (set of waves, [[(events, end)]])"""
    many, bank = struct.unpack_from('<2I', b, 4); base = 0x14 + 4 * (many - 1); places = (0,) + struct.unpack_from('<%dI' % (many - 1), b, 0x14); out = []
    for k, p in enumerate(places): at = base + p; end = base + places[k + 1] if k + 1 < many else len(b); out.append([track(b, at + 4 + v, end, True) for v in struct.unpack_from('<2H', b, at) if v != 0xFFFF])
    return bank, out


class Long:
    """Kind 18h: one long wave, or two for left and right, with the speed it is played at. `sides`: the bytes of each."""
    def __init__(self, b):
        if b[:4] != b'AKAO': raise ValueError('no AKAO')
        self.size, _z, two, self.pitch, self.volume = struct.unpack_from('<5I', b, 16); step = -(-self.size // 2048) * 2048; self.sides = [b[64 + step * k:64 + step * k + self.size] for k in range(1 + two)]; self.left = len(b) - 64 - step * two - self.size
    def samples(self, side=0):
        """The console plays it out of a small buffer, so marks for going round stand in the middle; they are left out here."""
        b = bytearray(self.sides[side]); b[1::16] = bytes(len(b[1::16])); return wave(bytes(b))[0]
    @property
    def rate(self): return 44100 * self.pitch // 4096


def things(disc, kind, folders=(1, 4, 5, 8, 9, 11)):
    """Every thing of a kind on a disc: (folder, file, number, bytes); archives in archives are looked into. The other folders hold no sound."""
    for f in folders:
        for n in sorted(disc.folders[f]):
            b = X.Slow(disc, f, n)
            for _k, number, p, q in b.things((kind,)): yield f, n, number, b.get(p, q - p)


def song_of(disc, number):
    """(song, its waves) of file 9/number: the two stand side by side there, each with its number; the song says whose waves it wants."""
    b = X.Slow(disc, SONGS, number); found = {kind: {n: b.get(p, q - p) for _k, n, p, q in b.things((kind,))} for kind in (SONG, WAVES)}
    if number not in found[SONG]: raise LookupError('file %d/%d holds no song %d' % (SONGS, number, number))
    song = found[SONG][number]; bank, = struct.unpack_from('<I', song, 20); return song, next(v for v in found[WAVES].values() if struct.unpack_from('<I', v, 4)[0] == bank)


def song_numbers(disc):
    """The songs of folder 9 on this disc."""
    return sorted({k for _f, _n, k, _v in things(disc, SONG, (SONGS,))})


class Sounds:
    def __init__(self, disc): self.disc = disc
    def songs(self): return {k: Song(v) for _f, _n, k, v in things(self.disc, SONG, (SONGS, 1))}
    def banks(self): return {k: S.Bank(v) for f in (SONGS, 1, SETS) for _f, _n, k, v in things(self.disc, WAVES, (f,))}
    def sounds(self): return {k: v for _f, _n, k, v in things(self.disc, SOUND)}
    def long(self): return {k: v for _f, _n, k, v in things(self.disc, LONG)}


class Driver:
    """The game's own sound program on the bench (r3000.py), playing into the chip (spu.py), as `ff7_sound.Driver` and `ff8_sound.Driver` do: what comes out is what its commands, envelopes and times make. The menus'
    sounds without the chip's echo, songs with it (`echo`: the program sets it itself, 8005C86C; a song names its kind). The program is begun as 80056B18 begins it; the waves of the menus' sounds (set 132, beside them in
    1/10010) go where they say (80056700); its step is 8005D6BC, called by root counter 2. A song is begun by 80055290 with the place where it stands."""
    STEP = 44100 * 0x44E8 / 4233600                                                                     # samples between two steps: the counter counts 44E8h eighths of the clock (80056B18)
    MENUS, WAVES_OF_MENUS, AT = (1, 10010), 132, 0x80180000
    SONG, TRACKS, LONG_ONE = 0x8007F858, 0x8007BD48, 0x134                                                # what the program keeps of the song that plays, its tracks

    ECHO = 0x2800                                                                                       # how loud song 0 makes the echo, and most others

    BATTLE = 0, None                                                                                    # the song of most battles (tools/battle_songs.py)
    LOW = 0x80004000                                                                                    # a place for a battle's song that no call of a battle writes over (the console's own memory)

    def __init__(self, disc, echo=False, chip=None, battle=False, song=None):
        """``battle``: a chip with the echo as a battle's song sets it, and that song's waves (``song``: another than 0), which are there before the battle loads its own."""
        import r3000
        import spu
        chip = chip or (spu.quick(True) if battle else None)
        self.disc = disc; echo = echo or bool(chip and chip.echo); self.echo = echo
        self.m = m = r3000.Machine(); m.load(0x80010000, disc.program()); m.r[28] = 0x80070514; self.chip = chip = chip or spu.Spu(); m.io = chip.io; self.at = 0; H = m.hooks; files = disc.archive(*self.MENUS); self.sounds = files.of(SOUND)
        def begin(m): self.at = m.r[4]; return 0
        def send(m): chip.load(self.at, m.bytes(m.r[4], m.r[5])); self.at += m.r[5]; return 0
        H[0x8005652C], H[0x80056644] = begin, send
        for a in (0x800566D0, 0x80056CBC, 0x80056CCC, 0x80056E8C, 0x80056FCC, 0x80016ED0, *((0x800185A0,) if echo else (0x8005C86C, 0x80056DBC))): H[a] = lambda m: 0   # waiting for the chip, the counter's event, emptying the echo's memory; or the echo altogether
        m.call(0x8005681C); m.write(self.AT, files.of(WAVES)[self.WAVES_OF_MENUS]); m.call(0x80056700, self.AT, 1)
        self.song = song or self.BATTLE
        if battle: self.waves(self.song[0]); m._put(m._get(0x80080A10, 4) + 0x48, 4, self.ECHO << 12); m._put(0x80083160, 4, m._get(0x80083160, 4) | 0x80)      # a song sets it so: 80058D9C hands it to the chip

    def effect(self, number, longest=6.0):
        """[(left, right)] at 44,100 a second of a sound of the menus, asked for as 8002F488 does (in the middle, as loud as can be), from its first sample to its last that is heard."""
        m, chip = self.m, self.chip; m.write(self.AT, self.sounds[number]); m.call(0x800553EC, self.AT, 0x800000, 0x80, 0x7F); out = []; due = 0.0; begun = chip.begun
        while len(out) < longest * 44100:
            m.call(0x8005D6BC); due += self.STEP; n = int(due); due -= n; out += chip.run(n)
            if chip.begun > begun and all(v.env.phase == 'off' for v in chip.voices) and len(out) > 44100 * .2: break
        heard = [i for i, p in enumerate(out) if abs(p[0]) > 8 or abs(p[1]) > 8]; return out[heard[0]:heard[-1] + 1] if heard else []

    def tape(self, number):
        """`spu_song.Tape` of song `number`, begun."""
        import spu_song
        m = self.m; song, waves = song_of(self.disc, number); m.write(self.AT, waves); m.call(0x80056700, self.AT, 1); tape = spu_song.record(m, self.chip, lambda: m.call(0x8005D6BC), self.STEP, self.echo)
        m.write(self.AT, song); m.call(0x80055290, self.AT); return tape

    def begin(self, number):
        """Song `number`, as loud as it can be, for `psx_songs.py`, which finds its round from where its tracks stand (`state`)."""
        self.waves(number); self.far = E.turns(Song(self.whole)); self.music(self.AT)

    def waves(self, number): self.whole, waves = song_of(self.disc, number); self.m.write(self.AT, waves); self.m.call(0x80056700, self.AT, 1)

    def music(self, at=LOW):
        """The song whose waves went in last, from its beginning."""
        m = self.m; m.write(at, self.whole); m.call(0x80055290, at); m.call(0x800559C8, 0, 0x7F)

    def step(self): self.m.call(0x8005D6BC)

    def state(self):
        """Where the song's tracks stand, None once all have ended (8005D384 counts their rests, 800602A4, 800602F4 and 80060470 their repeats)."""
        import psx_songs
        return psx_songs.where(self.m, self.m.w[self.m.at(self.SONG + 4) >> 2], self.TRACKS, self.LONG_ONE, (0x96, 0x98), 0xF4, 0xA2, self.AT, self.far)

    def song(self, number):
        """`spu_song.Song` of song `number` (file 9/number), as loud as it can be: its samples and where it comes round."""
        import spu_song
        return spu_song.song(self.tape(number))


def deed(what):
    """The first number of the script commands C5 to C8 in words, 800B0124 of the fields' program: bits 12 and 13 what for, 8 to 11 what to do, 7 a sound kept ready (6 in which of two places), 0 to 5 what of it."""
    kind = ('song', 'sound', 'long wave', 'waves')[what >> 12 & 3]; do = ('play', 'stop', 'set', 'slide', 'slide from, to', 'set all', 'slide all', 'load', 'remember', 'go on')[what >> 8 & 15] if what >> 8 & 15 < 10 else 'do %d' % (what >> 8 & 15); of = what & 63
    more = {1: ' loudness', 2: ' tempo', 3: ' pitch', 4: ' echo', 5: ' side'}.get(of, ' (%d)' % of if of else '') if do.split()[0] in ('set', 'slide') else ' (%d)' % of if of else ''
    return '%s: %s%s%s' % (kind, do, more, ', kept at %d' % (what >> 6 & 1) if kind == 'sound' and what & 128 else '')


def players(disc=None):
    """{song: fields and scripts of the world that name it}, as gathered from the four discs by ff9_script.index."""
    import ff9_script as T
    return {int(n): set(v) for n, v in T.FIELDS_OF['songs'].items()}


def check(disc):
    q = Sounds(disc); songs, banks, sounds, long = q.songs(), q.banks(), q.sounds(), q.long(); out = []; T = [(x, k) for x in songs.values() for k in range(len(x.tracks))]
    out.append(('songs as long as they say', sum(x.length == len(x.b) for x in songs.values()), len(songs)))
    out.append(('tracks that end where the next one begins, but for FF behind the last', sum(set(x.b[x.tracks[k][1]:x.ends[k]]) <= {0xFF} and x.ends[k] - x.tracks[k][1] <= 8 for x, k in T), len(T)))
    J = [(x, S.target(a, v)) for x, k in T for a, c, v in x.tracks[k][0] if c == 0xFE06]; out.append(('jumps that land on a command of the song', sum(t in {a for e, _p in x.tracks for a, _c, _v in e} for x, t in J), len(J)))
    out.append(('songs whose waves are there', sum(x.bank in {b.number for b in banks.values()} for x in songs.values()), len(songs))); used = {(x, v[0]) for x, k in T for _a, c, v in x.tracks[k][0] if c == 0xFE14}
    out.append(('instruments in use that name a wave for a stretch of keys', sum((lambda r: bool(r) and all(p[1] <= p[2] for p in r))(x.instrument(i)) for x, i in used), len(used)))
    out.append(('sets whose waves fill the length they say, to 64 bytes', sum(-64 < len(b.data) - b.size <= 64 for b in banks.values()), len(banks))); good = 0
    for v in sounds.values():
        try: good += all(e and (e[-1][1] in (0xA0, 0xCA, 0xFE06) or set(v[p:]) <= {0xFF}) for t in parts(v)[1] for e, p in t)
        except (ValueError, IndexError, struct.error): pass
    out.append(('sounds whose tracks end', good, len(sounds))); numbers = {b.number for b in banks.values()}; out.append(('sounds whose waves are there', sum(struct.unpack_from('<I', v, 8)[0] in numbers for v in sounds.values()), len(sounds)))
    out.append(('long waves of the size they say', sum(0 <= Long(v).left < 2048 and all(len(w) == Long(v).size for w in Long(v).sides) for v in long.values()), len(long))); return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('disc'); a.add_argument('--check', action='store_true'); a.add_argument('--list', action='store_true'); a.add_argument('--song', type=int); a.add_argument('--out'); a.add_argument('--menus'); a.add_argument('--play', type=int, nargs='+', metavar='SONG'); a.add_argument('--into', metavar='DIR'); a = a.parse_args(); q = Sounds(X.Disc(a.disc))
    if a.play:
        import module_songs
        for n in a.play:
            s = Driver(q.disc, True).song(n); print('song %d: %.1f s, %s' % (n, len(s.samples) / 88200, 'comes round to %.2f s (samples %d to %d)' % (s.first / 44100, s.first, s.last) if s.repeats else 'played once'))
            if a.into: os.makedirs(a.into, exist_ok=True); open(os.path.join(a.into, 'song-%03d.wav' % n), 'wb').write(module_songs.wav(44100, 2, s.samples))
        return
    if a.menus:
        import spu
        d = Driver(q.disc); os.makedirs(a.menus, exist_ok=True)
        for n in sorted(d.sounds):
            heard = d.effect(n); print('%4d %5.2f s' % (n, len(heard) / 44100))
            if heard: open(os.path.join(a.menus, '%04d.wav' % n), 'wb').write(spu.wav(heard))
        return
    if a.check:
        bad = 0
        for what, n, of in check(q.disc): bad += n != of; print('%-75s %d of %d' % (what, n, of))
        return 1 if bad else 0
    songs = q.songs()
    if a.song is not None:
        for k, (events, _e) in enumerate(songs[a.song].tracks): print('track', k); [print('  %04X %04X %s' % (p, c, v.hex(' '))) for p, c, v in events]
        return
    if a.out:
        def save(name, data): path = os.path.join(a.out, name); os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(data)
        for n, x in songs.items(): save('songs/%03d.mid' % n, x.midi())
        for n, b in q.banks().items(): [save('waves/%03d/%03d.wav' % (n, i), wav(wave(w)[0], loop=wave(w)[1])) for i, (w, _l, _f, _k) in b.waves().items()]
        for n, v in q.sounds().items(): save('sounds/%04d.mid' % n, S.midi([t for p in parts(v)[1] for t in p], 'sound %d' % n))
        for n, v in q.long().items(): x = Long(v); [save('long/%03d%s.wav' % (n, ('', ' left', ' right')[(len(x.sides) > 1) * (k + 1)]), wav(x.samples(k), rate=x.rate)) for k in range(len(x.sides))]
        return
    where = players(q.disc)
    for n, x in sorted(songs.items()): t = x.tempo(); w = sorted(where.get(n, ())); print('song %3d: own number %3d, %2d tracks, %s beats a minute, waves %d; %d places: %s' % (n, x.number, len(x.tracks), '%.0f' % t if t else '?', x.bank, len(w), ' '.join(map(str, w[:12]))))


if __name__ == '__main__': sys.exit(main())
