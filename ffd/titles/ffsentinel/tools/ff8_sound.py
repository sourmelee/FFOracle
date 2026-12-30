#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: songs, sounds and waves, in Square's own form AKAO (the kind of the later discs, read by tools/ff2_psx_sound.py).

  python3 -B tools/ff8_sound.py DISC --check
  python3 -B tools/ff8_sound.py DISC --list                 # the 98 songs: tracks, tempo, waves, where scripts load them
  python3 -B tools/ff8_sound.py DISC --song 5               # a song in words
  python3 -B tools/ff8_sound.py DISC --out DIR              # songs and sounds as MIDI, waves as WAV (DIR stays outside Git)

Where things are: song n is `root/30 + n` (800974F0 of the main program, 80037FB0): five numbers (2, the place of the song, its bytes, the place of its waves, their bytes), the song, its waves.
`root/28` and `root/29` are the waves every scene has (numbers 0 to 63), `tones/n` sixteen waves (128 to 143) a field loads for its sounds. `root/27` holds the 146 sounds of the game, part 7 of a field's second file
its own sounds, `world/6` to `11` and parts 42 to 45 of `world/4` the songs of the world map. 29 tracks of eight songs
set a voice of their own and then follow the notes of another track. Notes, lengths, tempo, volume, place and instruments go into the MIDI; bends, trembling and envelopes do not.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff2_psx_sound as S
import ff8_field as F
import ff8_psx as X
import ff8_world as W
from ff1_psx_sound import wav, wave

SONGS, FIRST_SONG, SETS, FIRST_SET = 98, 30, 88, 800                                   # the waves of `tones/n` call themselves 800 + n
LIST, NEEDS, SOUNDS = 16, 1040, 1552                                                   # root/27: 256 pairs of places, 256 numbers of the waves a sound needs, the tracks
LOAD = 0x0B5


def track(b, p, end, stop=False):
    """As `ff2_psx_sound.track`, with one command more: E0, alone, in one sound of a field (what it does is open). A track cut off by the end of its file ends there: one sound of a test room."""
    out = []
    while p < end and b[p] != 0xFF:
        c, v, q = (0xE0, b'', p + 1) if b[p] == 0xE0 else S.command(b, p)
        if q > end: break
        out.append((p, c, v)); p = q
        if stop and c == 0xA0: break
    return out, p


class Song(S.Song):
    """As on the disc of Final Fantasy II (Origins), but the tracks of one song (43) do not stand in order: a track ends where the next one behind it begins."""
    def __init__(self, b):
        if b[:4] != b'AKAO': raise ValueError('no AKAO')
        self.b = b; self.number, self.length = struct.unpack_from('<2H', b, 4); self.bank = struct.unpack_from('<I', b, 20)[0]; many = bin(struct.unpack_from('<I', b, 32)[0]).count('1'); i, d = struct.unpack_from('<2I', b, 48)
        self.instruments = 48 + i if i else None; self.drums = 52 + d if d else None; self.first = [64 + 2 * k + struct.unpack_from('<H', b, 64 + 2 * k)[0] for k in range(many)]
        marks = sorted(set(self.first) | {self.instruments or self.drums or self.length}); self.ends = [next((m for m in marks if m > p), self.length) for p in self.first]; self.tracks = [track(b, p, e) for p, e in zip(self.first, self.ends)]

    def echoes(self):
        """{track: the track whose notes it follows}: a short track sets its own voice and ends with a jump into another."""
        home = {a: k for k, (events, _e) in enumerate(self.tracks) for a, _c, _v in events}; out = {}
        for k, (events, _e) in enumerate(self.tracks):
            if events and events[-1][1] == 0xFE06:
                there = home.get(S.target(events[-1][0], events[-1][2]), k)
                if there != k: out[k] = there
        return out

    def midi(self):
        follow = self.echoes(); tracks = []
        for k, (events, end) in enumerate(self.tracks):
            if k in follow: at = S.target(events[-1][0], events[-1][2]); events = events[:-1] + [x for x in self.tracks[follow[k]][0] if x[0] >= at]
            tracks.append((events, end))
        return S.midi(tracks, 'song %d' % (self.number - 1))

    def instrument(self, i):
        """[(wave, lowest key, highest key, five bytes)] of instrument i, up to eight zeros or the end of the song."""
        p = self.instruments + struct.unpack_from('<H', self.b, self.instruments + 2 * i)[0] + 32; out = []
        while p + 8 <= len(self.b) and (self.b[p + 1] or self.b[p + 2]): out.append((*self.b[p:p + 3], self.b[p + 3:p + 8])); p += 8
        return out

    def tempo(self):
        """Beats a minute at the start: a word x 60 x 240 / (48 x 65,536), as on that disc."""
        w = next((struct.unpack('<H', v[-2:])[0] for t, _e in self.tracks for _a, c, v in t if c == 0xFE00), None); return None if w is None else w * 60 * 240 / (48 * 65536)


class Sounds:
    def __init__(self, disc): self.disc = disc; self.kept = {}

    def _keep(self, key, make):
        if key not in self.kept: self.kept[key] = make()
        return self.kept[key]

    def songs(self):
        """{n: (Song, its own Bank or None)}; the song calls itself n + 1."""
        def make():
            out = {}
            for n in range(SONGS):
                b = self.disc.read('root/%d' % (FIRST_SONG + n)); _two, song, size, waves, _bytes = struct.unpack_from('<5I', b); out[n] = Song(b[song:song + size]), S.Bank(b[waves:]) if b[waves:waves + 4] == b'AKAO' else None
            return out
        return self._keep('songs', make)

    def banks(self):
        """{number the waves call themselves: Bank}: those always there, then the sets of the fields."""
        def make():
            out = {}
            for name in ('root/28', 'root/29', *('tones/%d' % n for n in range(SETS) if self.disc.files['tones/%d' % n][1])): b = S.Bank(self.disc.read(name)); out[b.number] = b
            return out
        return self._keep('banks', make)

    def sounds(self):
        """{number: (tracks, the waves it needs: 0 none beyond those always there, 1 open, 800 + n the set `tones/n`)} of `root/27`; number 0 is none."""
        b = self.disc.read('root/27'); pairs = struct.unpack_from('<512H', b, LIST); needs = struct.unpack_from('<256H', b, NEEDS); out = {}
        for i in range(256):
            tracks = [track(b, SOUNDS + p, len(b), True) for p in pairs[2 * i:2 * i + 2] if p != 0xFFFF]
            if tracks: out[i] = tracks, needs[i]
        return out

    @staticmethod
    def steps(b):
        """A sound that stands alone: AKAO, how many steps (1 to 4), the waves it needs, a zero, four places counted from 32; a step is a pair of places of its tracks, then these. Returns ([tracks of each step], the waves)."""
        many, needs = struct.unpack_from('<2I', b, 4); out = []
        for p in struct.unpack_from('<4I', b, 16)[:many]: out.append([track(b, 36 + p + q, len(b), True) for q in struct.unpack_from('<2H', b, 32 + p) if q != 0xFFFF])
        return out, needs

    def field_sounds(self, field):
        """[(steps, waves) or None] of part 7 of a field's second file: a list of places, then the sounds; command 021 plays one by its number."""
        b = field.parts[7]
        if len(b) < 4: return []
        at = list(struct.unpack_from('<%dI' % (struct.unpack_from('<I', b)[0] // 4), b)); return [self.steps(b[p:e]) if p < len(b) and b[p:p + 4] == b'AKAO' and e > p else None for p, e in zip(at, at[1:] + [len(b)])]

    def loaded(self):
        """{song: fields whose scripts load it with a fixed number (command 0B5)}."""
        def make():
            out = collections.defaultdict(list)
            for f in F.fields(self.disc):
                if f.empty or f.script is None: continue
                w = [F.decode(x) for x in f.script.words]
                for i in range(1, len(w)):
                    if w[i][0] == LOAD and w[i - 1][0] == 7 and f.number not in out[w[i - 1][1]]: out[w[i - 1][1]].append(f.number)
            return dict(out)
        return self._keep('loaded', make)

    def of_the_world(self):
        """[(where, song of the list it is)] of the songs of the world map."""
        own = W.Own(self.disc); songs = {s.b[:s.length]: n for n, (s, _b) in self.songs().items()}; out = []
        for name, b in [('world/%d' % k, self.disc.read('world/%d' % k)[12:]) for k in range(6, 12)] + [('part %d of world/4' % k, own.part(k)) for k in (42, 44)]: s = Song(b); out.append((name, songs.get(b[:s.length], None)))
        return out


def turns(song):
    """{place behind a C8, where a repeat begins: how far its counter matters}: to the end when C9 closes it (so many times), not at all when CA does (for ever) unless a command inside leaves it at a number (FE08, FE09)."""
    out = {}
    for events, _end in song.tracks:
        for i, (at, c, _v) in enumerate(events):
            if c != 0xC8: continue
            deep = far = 0
            for _at, d, v in events[i + 1:]:
                if d == 0xC8: deep += 1
                elif deep: deep -= d in (0xC9, 0xCA)
                elif d == 0xC9: far = 0x10000; break
                elif d == 0xCA: break
                elif d in (0xFE08, 0xFE09): far = max(far, v[0] + 1)
            out[at + 1] = far
    return out


def song_numbers(_disc):
    """The numbers command 0B5 of a field can give; 45 is silence."""
    return range(SONGS)


class Driver:
    """The game's own sound program on the bench (r3000.py), playing into the chip (spu.py), as `ff7_sound.Driver` does for VII: what comes out is what its commands, envelopes and times make. Without the
    chip's echo for sounds; a `chip` that has one (`spu_fast.chip(echo=True)`) gets it from the game's own routines, by the kind each song names (its halfword 8) and as deep as its command FE02 says, for whole songs
    (`tools/psx_songs.py`: `begin`, `step`, `state`). The program is begun as 80011BA8 begins it: `root/27` (the 146 sounds) at 80067468, `root/28` and `root/29` (the waves always there) into the chip; its step is 8001AD60, called by root counter 2."""
    STEP = 44100 * 0x44E8 / 4233600                                             # samples between two steps: the counter counts 44E8h eighths of the clock (80014C30)
    SOUNDS, WAVES = 0x80067468, 0x801B0000
    PLACE, SONG, TRACKS, LONG = 0x8005F388, 0x80073D70, 0x80070D60, 0x110                 # where a song is put (80037E14: the first of two places), what the program keeps of it, its tracks

    ECHO = 0x2800                                                                # how loud song 5 makes the echo, and 49 others of the 98

    BATTLE = 5, None                                                             # the song of most battles: what 80038030 begins when no field said another with command 0CB (tools/battle_songs.py)

    def __init__(self, disc, chip=None, battle=False, song=None):
        """``battle``: a chip with the echo as a battle's song sets it, and that song's waves (``song``: another than 5), which are there before the battle loads its own."""
        import r3000
        import spu
        chip = chip or (spu.quick(True) if battle else None)
        self.disc = disc; self.m = m = r3000.Machine(); m.load(0x80010000, disc.program()); m.write(0x8005F0F0, bytes(0x8008E958 - 0x8005F0F0)); m.r[28] = 0x8005EC24; self.chip = chip = chip or spu.Spu(); m.io = chip.io; self.at = 0; H = m.hooks
        for a in (0x8003D23C, 0x8003DEC4, 0x8003E464, 0x8003E154, 0x8003E2D4, 0x8003DF74, 0x80014834, 0x8001A198, 0x80047460, 0x80042634): H[a] = lambda m: 0      # the library of the chip: its beginning, waiting, echo; counters that stand still
        for a in (0x800473C4, 0x80047498, 0x80047204, 0x80047244, 0x80047254): H[a] = lambda m: 1                                                              # events and the counter: said to be there
        if chip.echo: del H[0x8003DF74], H[0x8001A198]; H[0x8003EB84] = lambda m: 0                                                                         # the echo: on and off, its kind; the memory it empties is the chip's own here
        def begin(m): self.at = m.r[4]; return 0
        def send(m): chip.load(self.at, m.bytes(m.r[4], m.r[5])); m.w[m.at(0x80074ED4) >> 2] = 0; return 0
        H[0x8003E404], H[0x800147A8] = begin, send
        m.call(0x80012CC8); m.write(self.SOUNDS, disc.read('root/27')); m.call(0x80012D08, self.SOUNDS)
        for name in ('root/28', 'root/29'): m.write(self.WAVES, disc.read(name)); m.call(0x80013A5C, self.WAVES, 1)
        self.song = song or self.BATTLE
        if battle: self.waves(self.song[0]); m._put(m._get(0x80074F08, 4) + 0x48, 4, self.ECHO << 12); m._put(0x80077290, 4, m._get(0x80077290, 4) | 0x80)                              # a song sets it so: 80016884 hands it to the chip

    def begin(self, n):
        """Song n as a field begins it (commands 0B5 and 0B4): its waves into the chip (80037E60 calls 80013EE4), the song, 80012EAC, as loud as can be (80013710)."""
        self.waves(n); self.far = turns(Song(self.whole)); self.music()

    def waves(self, n):
        b = self.disc.read('root/%d' % (FIRST_SONG + n)); _two, song, size, waves, _bytes = struct.unpack_from('<5I', b); m = self.m; self.whole = b[song:song + size]
        if b[waves:waves + 4] == b'AKAO': m.write(self.WAVES, b[waves:]); m.call(0x80013EE4, self.WAVES, 1)

    def music(self):
        """The song whose waves went in last, from its beginning (80038030 does the same when a battle begins)."""
        m = self.m; m.write(self.PLACE, self.whole); m.call(0x80012EAC, self.PLACE); m.call(0x80013710, 0, 0x7F)

    def step(self): self.m.call(0x8001AD60)

    def state(self):
        """Where the song's tracks stand, None once all have ended (8001AA28 counts their rests, 8001D7EC, 8001D83C and 8001D9B8 their repeats)."""
        import psx_songs
        return psx_songs.where(self.m, self.m.w[self.m.at(self.SONG + 4) >> 2], self.TRACKS, self.LONG, (0x62, 0x64), 0xD4, 0x70, self.PLACE, self.far)

    def effect(self, number, longest=6.0):
        """[(left, right)] at 44,100 a second of a sound of the game, as 8001313C plays it for the menus, from its first sample to its last that is heard."""
        m, chip = self.m, self.chip; m.call(0x8001313C, number); out = []; due = 0.0; begun = chip.begun
        while len(out) < longest * 44100:
            m.call(0x8001AD60); due += self.STEP; n = int(due); due -= n; out += chip.run(n)
            if chip.begun > begun and all(v.env.phase == 'off' for v in chip.voices) and len(out) > 44100 * .2: break
        heard = [i for i, p in enumerate(out) if abs(p[0]) > 8 or abs(p[1]) > 8]; return out[heard[0]:heard[-1] + 1] if heard else []


def check(disc):
    s = Sounds(disc); c = collections.Counter(); bad = []; banks = s.banks()
    for n, (song, bank) in s.songs().items():
        c['songs'] += 1; c['tracks'] += len(song.tracks); c['songs that end where they say'] += song.length == len(song.b); t = song.tempo(); c['tempo a whole number of beats'] += t is not None and abs(t - round(t)) < .02
        if song.number != n + 1: bad.append('song %d calls itself %d' % (n, song.number))
        places = {a for events, _e in song.tracks for a, _c, _v in events}; c['tracks that follow another'] += len(song.echoes())
        for (events, end), stop in zip(song.tracks, song.ends): c['tracks that end where the next begins'] += set(song.b[end:stop]) <= {0xFF, 0} and stop - end <= 8; jumps = [S.target(a, v) for a, k, v in events if k == 0xFE06]; c['jumps'] += len(jumps); c['jumps that land on a command'] += sum(j in places for j in jumps)
        if bank: c['songs with waves of their own'] += 1; c['its waves are the ones it names'] += bank.number == song.bank; c['waves of songs'] += len(bank.waves()); c['waves fill the length they say'] += -64 < len(bank.data) - bank.size <= 4
        have = set(banks[0].waves()) | set(banks[5].waves()) | (set(bank.waves()) if bank else set())
        for i in {v[0] for t, _e in song.tracks for _a, k, v in t if k == 0xFE14}: rows = song.instrument(i); c['instruments'] += 1; c['instruments whose waves are there'] += bool(rows) and all(r[0] in have for r in rows)
    c['sets of waves'] = sum(n >= FIRST_SET for n in banks); c['waves of sets'] = sum(len(b.waves()) for n, b in banks.items() if n >= FIRST_SET)
    done = lambda tracks: all(e and e[-1][1] in (0xA0, 0xCA, 0xFE06) for e, _p in tracks)
    for i, (tracks, needs) in s.sounds().items(): c['sounds'] += 1; c['sounds that end'] += done(tracks); c['sounds whose waves are a set of the disc or none'] += needs in (0, 1) or needs in banks
    for f in F.fields(disc):
        if f.empty: continue
        for x in s.field_sounds(f):
            if x is None: c['empty places among the sounds of fields'] += 1; continue
            c['sounds of fields'] += 1; c['sounds of fields that end'] += all(map(done, x[0])); c['sounds of fields whose waves are there'] += x[1] == 0 or x[1] in banks
    c['songs the scripts load by number'] = len(s.loaded()); c['songs of the world among the 98'] = sum(n is not None for _w, n in s.of_the_world())
    return c, bad


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc'); p.add_argument('--check', action='store_true'); p.add_argument('--list', action='store_true'); p.add_argument('--song', type=int); p.add_argument('--out'); a = p.parse_args(); disc = X.Disc(a.disc); s = Sounds(disc)
    if a.check:
        c, bad = check(disc); print('ok' if not bad else 'NOT ok', dict(c)); [print('  ' + x) for x in bad[:20]]; sys.exit(bool(bad))
    if a.list:
        names = {f.number: f.name for f in F.fields(disc)}; where = collections.defaultdict(list); [where[n].append(w) for w, n in s.of_the_world()]
        for n, (song, bank) in s.songs().items(): t = song.tempo(); there = [names[i] for i in s.loaded().get(n, ())] + where[n]; print('%2d  %2d tracks, %s, waves %d: %s' % (n, len(song.tracks), 'no tempo' if t is None else '%.0f beats' % t, song.bank, ', '.join(there[:8]) + (' and %d more' % (len(there) - 8) if len(there) > 8 else '') or '-'))
    if a.song is not None:
        for k, (events, _e) in enumerate(s.songs()[a.song][0].tracks): print('track %d:' % k, ' '.join('%0*X%s' % (4 if c > 255 else 2, c, ':' + v.hex() if v else '') for _a, c, v in events))
    if a.out:
        def save(name, data): path = os.path.join(a.out, name); os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(data)
        def waves(folder, bank): [save('%s/%03d.wav' % (folder, i), wav(wave(w)[0], loop=wave(w)[1])) for i, (w, _l, _f, _k) in bank.waves().items()]
        for n, (song, bank) in s.songs().items():
            save('songs/song%02d.mid' % n, song.midi())
            if bank: waves('waves/song%02d' % n, bank)
        for number, bank in s.banks().items(): waves('waves/set%03d' % number, bank)
        for i, (tracks, _n) in s.sounds().items(): save('sounds/sound%03d.mid' % i, S.midi(tracks, 'sound %d' % i))


if __name__ == '__main__':
    main()
