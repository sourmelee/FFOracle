#!/usr/bin/env python3
"""Songs, sounds and waves of Final Fantasy II on PlayStation (Origins, USA), in Square's own form AKAO.

  python3 -B tools/ff2_psx_sound.py DISC.chd --check
  python3 -B tools/ff2_psx_sound.py DISC.chd --out DIR            # songs and sounds as MIDI, waves as WAV
  python3 -B tools/ff2_psx_sound.py DISC.chd --song 6             # a song in words

Song numbers are those of the event scripts. A track goes back by a jump at its end; the MIDI holds everything once and marks where it goes back to.
Notes, lengths, tempo, volume, place and instruments are carried over; bends, trembling and envelopes are not. DIR must stay outside Git.
Places: data/ff2_psx.json; evidence: docs/games/ff2-psx.md. Standard library only."""
import argparse, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff2_psx
from ff1_psx_sound import wav, wave
from ff2_psx import BOOK, members

SOUND = BOOK['sound']; LONG = {int(k, 16): v for k, v in SOUND['commands'].items()}; LONG_FE = {int(k, 16): v for k, v in SOUND['commands_fe'].items()}; LENGTHS = SOUND['lengths']


def command(b, p):
    """(number, values, next place); numbers behind FE count from FE00."""
    c = b[p]
    if c < 0x9A: return c, b'', p + 1
    if 0xF0 <= c <= 0xFD: return c, b[p + 1:p + 2], p + 2
    if c == 0xFE and b[p + 1] in LONG_FE: n = LONG_FE[b[p + 1]]; return 0xFE00 | b[p + 1], b[p + 2:p + 2 + n], p + 2 + n
    if c not in LONG: raise ValueError('no command %02X at %X' % (c, p))
    return c, b[p + 1:p + 1 + LONG[c]], p + 1 + LONG[c]


def track(b, p, end, stop=False):
    """([(place, number, values)], place behind the last one) of a track up to ``end`` or, with ``stop``, its command A0; FF fills the rest."""
    out = []
    while p < end and b[p] != 0xFF:
        at = p; c, v, p = command(b, p); out.append((at, c, v))
        if stop and c == 0xA0: break
    if p > end: raise ValueError('a track runs over %X' % end)
    return out, p


def target(at, v): return at + 2 + struct.unpack('<h', v[-2:])[0]


class Song:
    def __init__(self, b):
        if b[:4] != b'AKAO': raise ValueError('no AKAO')
        self.b = b; self.number, self.length = struct.unpack_from('<2H', b, 4); self.bank = struct.unpack_from('<I', b, 20)[0]; n = bin(struct.unpack_from('<I', b, 32)[0]).count('1'); i, d = struct.unpack_from('<2I', b, 48)
        self.instruments = 48 + i if i else None; self.drums = 52 + d if d else None; self.first = [64 + 2 * k + struct.unpack_from('<H', b, 64 + 2 * k)[0] for k in range(n)]
        ends = self.first[1:] + [self.instruments or self.drums or self.length]; self.tracks = [track(b, p, e) for p, e in zip(self.first, ends)]; self.ends = ends

    def instrument(self, i):
        """[(wave, lowest key, highest key, five bytes)] of instrument ``i``."""
        p = self.instruments + struct.unpack_from('<H', self.b, self.instruments + 2 * i)[0] + 32; out = []
        while self.b[p + 2] or self.b[p + 1]: out.append((*self.b[p:p + 3], self.b[p + 3:p + 8])); p += 8
        return out

    def midi(self): return midi(self.tracks, 'song %d' % self.number)


def effect(b):
    """[tracks] of a sound: one or two; some of the first run on into the second."""
    first = [24 + v for v in struct.unpack_from('<2H', b, 20) if v != 0xFFFF]; return [track(b, p, len(b), True) for p in first]


def midi(tracks, title):
    number = lambda v: bytes([v & 127]) if v < 128 else number(v >> 7)[:-1] + bytes([number(v >> 7)[-1] | 128, v & 127]); chunks = []; channel = 0; tempo = []
    for n, (events, _) in enumerate(tracks):
        ch = channel % 16; channel += 1; ch += ch >= 9; ch &= 15; now = 0; octave = 4; drums = False; out = []; on = None; marks = {target(a, v) for a, c, v in events if c == 0xFE06}; back = None; loops = []
        def off():
            nonlocal on
            if on is not None: out.append((now, 0, bytes([0x80 | on[0], on[1], 0])))
            on = None
        i = 0; todo = {a: k for k, (a, _, _) in enumerate(events)}; guard = 0
        while i < len(events) and guard < 200000:
            guard += 1; a, c, v = events[i]; i += 1
            if a in marks: out.append((now, 1, b'\xff\x06\x09loopStart'))
            if c < 0x9A or 0xF0 <= c <= 0xFD:
                if c < 0x9A: key, long = divmod(c, 11); long = LENGTHS[long]
                else: key, long = c - 0xF0, v[0]
                if key < 12:
                    off(); k = max(0, min(127, 12 * octave + key + 12)); on = (9 if drums else ch, k); out.append((now, 2, bytes([0x90 | on[0], k, 100])))
                elif key == 13: off()
                now += long
            elif c == 0xA5: octave = v[0]
            elif c == 0xA6: octave += 1
            elif c == 0xA7: octave -= 1
            elif c == 0xA1: out.append((now, 1, bytes([0xC0 | ch, v[0] & 127])))
            elif c == 0xFE14: out.append((now, 1, bytes([0xC0 | ch, v[0] & 127]))); drums = False
            elif c == 0xFE04: drums = True
            elif c == 0xFE05: drums = False
            elif c in (0xA8, 0xA9): out.append((now, 1, bytes([0xB0 | ch, 11, v[-1] & 127])))
            elif c == 0xA3: out.append((now, 1, bytes([0xB0 | ch, 7, v[0] & 127])))
            elif c in (0xAA, 0xAB): out.append((now, 1, bytes([0xB0 | ch, 10, v[-1] & 127])))
            elif c in (0xFE00, 0xFE01): tempo.append((now, int(1000000 * 48 * 65536 * SOUND['timer'] / 4233600 / max(1, struct.unpack('<H', v[-2:])[0]))))
            elif c == 0xC8: loops.append([i, 0])
            elif c == 0xC9 and loops:
                loops[-1][1] += 1
                if loops[-1][1] < v[0]: i = loops[-1][0]
                else: loops.pop()
            elif c == 0xCA and loops: i = loops[-1][0] if loops[-1][1] < 1 else i; loops[-1][1] += 1
            elif c == 0xFE06:
                if target(a, v) > a: i = todo.get(target(a, v), i)
                else: out.append((now, 1, b'\xff\x06\x07loopEnd')); break
            elif c == 0xA0: break
        off(); out.sort(key=lambda x: x[:2]); chunks.append(out)
    chunks[0] = sorted(chunks[0] + [(t, 0, b'\xff\x51\x03' + min(v, 0xFFFFFF).to_bytes(3, 'big')) for t, v in tempo], key=lambda x: x[:2]); name = title.encode()
    body = b''
    for n, out in enumerate(chunks):
        d = bytearray(b'\0\xff\x03' + bytes([len(name)]) + name if not n else b''); last = 0
        for t, _, e in out: d += number(t - last) + e; last = t
        d += b'\0\xff\x2f\0'; body += b'MTrk' + struct.pack('>I', len(d)) + bytes(d)
    return b'MThd' + struct.pack('>I3H', 6, 1, len(chunks), SOUND['quarter']) + body


class Bank:
    def __init__(self, b):
        if b[:4] != b'AKAO': raise ValueError('no AKAO')
        self.number = struct.unpack_from('<H', b, 4)[0]; self.home, self.size, self.first, self.count = struct.unpack_from('<4I', b, 16); self.rows = [struct.unpack_from('<2Ih3H', b, 64 + 16 * i) for i in range(self.count)]; self.data = b[64 + 16 * self.count:]; self.b = b

    def waves(self):
        """{number: (bytes, loop as a place in them, fine tuning, key)}; rows without a wave are left out."""
        at = [r[0] for r in self.rows]; out = {}; base = min(at) if self.count and min(at) >= self.home else 0
        for i, (a, loop, fine, key, _, _) in enumerate(self.rows):
            p = a - base; q = p
            while q + 16 <= len(self.data) and not self.data[q + 1] & 1: q += 16
            if q + 16 <= len(self.data): out[self.first + i] = self.data[p:q + 16], loop - a, fine, key
        return out


class Sound:
    def __init__(self, disc): self.disc = disc

    def songs(self):
        """{number of the maps and event scripts: Song}; the number in the song itself is one more."""
        a, n = SOUND['songs']; return {s.number - 1: s for s in (Song(self.disc.file(i)) for i in range(a, a + n) if i >= SOUND['first_song'])}

    def banks(self): a, n = SOUND['banks']; return [Bank(self.disc.file(i)) for i in range(a, a + n)]

    def effects(self, i):
        """[bytes] of the sounds of file ``i`` of the group, which play together or after another."""
        out = []
        def look(b):
            if b[:4] == b'PK02': [look(x) for x in members(b)]
            elif b[:4] == b'AKAO': out.append(b)
        look(self.disc.file(SOUND['effects'][0] + i)); return out


def checks(s):
    out = []; S = s.songs(); T = [(x, k) for x in S.values() for k in range(len(x.tracks))]; out.append(('songs as long as they say', sum(x.length == len(x.b) for x in S.values()), len(S)))
    out.append(('tracks that end where the next one begins, but for FF behind the last', sum(set(x.b[x.tracks[k][1]:x.ends[k]]) <= {0xFF} and x.ends[k] - x.tracks[k][1] <= 8 for x, k in T), len(T)))
    J = [(x, k, target(a, v)) for x, k in T for a, c, v in x.tracks[k][0] if c == 0xFE06]; out.append(('jumps that land on a command of their track', sum(t in {a for a, _, _ in x.tracks[k][0]} for x, k, t in J), len(J)))
    B = {b.number: b for b in s.banks()}; out.append(('songs whose bank is there', sum(x.bank in B for x in S.values()), len(S))); used = [(x, v[0]) for x, k in T for _, c, v in x.tracks[k][0] if c == 0xFE14]
    out.append(('instruments in use that name a wave for a stretch of keys', sum((lambda r: bool(r) and all(p[1] <= p[2] for p in r))(x.instrument(i)) for x, i in set(used)), len(set(used))))
    out.append(('banks whose waves fill the length they say, to 64 bytes', sum(-64 < len(b.data) - b.size <= 0 for b in B.values()), len(B))); good = n = 0
    for i in range(SOUND['effects'][1]):
        for x in s.effects(i): n += 1; E = effect(x); good += all(e and e[-1][1] in (0xA0, 0xCA, 0xFE06) for e, _ in E)
    out.append(('sounds whose tracks end', good, n)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc'); p.add_argument('--check', action='store_true'); p.add_argument('--out'); p.add_argument('--song', type=int); a = p.parse_args(); s = Sound(ff2_psx.Disc(a.disc))
    if a.check:
        for what, x, y in checks(s): print('%-72s %d of %d' % (what, x, y))
    if a.song is not None:
        x = s.songs()[a.song]; print('song %d, bank %d, %d tracks' % (a.song, x.bank, len(x.tracks)))
        for k, (e, _) in enumerate(x.tracks): print('track %d:' % k, ' '.join('%0*X%s' % (4 if c > 255 else 2, c, ':' + v.hex() if v else '') for _, c, v in e))
    if a.out:
        def save(name, data): path = os.path.join(a.out, name); os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(data)
        for n, x in s.songs().items(): save('songs/song%03d.mid' % n, x.midi())
        for i in range(SOUND['effects'][1]):
            for k, x in enumerate(s.effects(i)): save('sounds/sound%03d_%d.mid' % (i, k), midi(effect(x), 'sound %d' % i))
        for b in s.banks():
            for i, (w, loop, _, _) in b.waves().items(): v, l = wave(w); save('waves/bank%04d_%03d.wav' % (b.number, i), wav(v, loop=l))


if __name__ == '__main__': main()
