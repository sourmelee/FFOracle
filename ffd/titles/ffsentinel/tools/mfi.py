#!/usr/bin/env python3
"""MFi songs (.mld) of i-mode phones: titles, contents and MIDI. Used by Final Fantasy, Final Fantasy II, Final Fantasy Legends, Final Fantasy IV and The After Years.

  python3 -B tools/mfi.py FILE.mld [...] [--midi DIR]        title, date, length; writes DIR/name.mid
  python3 -B tools/mfi.py --archive FILE [--midi DIR]        all songs of an archive that ff4_phone.py or dimensions.py opens
  python3 -B tools/mfi.py --archive FILE --check             every track must end with its last byte

Song: 'melo', u32 size, u16 size of the header, two bytes of kind, number of tracks, then parts of a tag, u16 size and bytes; then 'trac', u32 size.
A track has four voices. Event: wait, then
  a note:     voice (2 bits) and key (6), length, loudness (6) and octave (2: 0, +1, -2, -1). Key 0 is A2 (MIDI 45), on the drum channel 35.
  FF command: C0 to CF tempo (the low bits: ticks a beat), DC wait of 256 ticks each, DD loop, D0 part of the song, DF end; E0 voice, E1 bank, E2 volume, E3 side, E4 and E9 pitch
              bend (coarse and fine, 32 = none), E7 its range, EA vibrato, F0 and on: data of the sound chip, with a u16 length.
  3F, 7F or BF command: of the fourth form of MFi, one byte below 80 and one more than `exst` tells, else `exst` bytes; 7F 00 and 7F 80 come with sounds that bring a wave along.
Not read: E8, those, and the voices that a song brings along (bank 54). Read-only, standard library only; keep the output local.
"""
import argparse, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dimensions, ff4_phone  # noqa: E402

TICKS = {0: 6, 1: 12, 2: 24, 3: 48, 4: 96, 5: 192, 6: 384, 8: 15, 9: 30, 10: 60, 11: 120, 12: 240, 13: 480, 14: 960}
OCTAVE, DRUMS = (0, 12, -24, -12), 9


class Song:
    def __init__(self, b):
        if b[:4] != b'melo': raise ValueError('no MFi song')
        self.kind, end, p, self.parts = b[10:12], 10 + struct.unpack_from('>H', b, 8)[0], 13, {}
        while p + 6 <= end: n = struct.unpack_from('>H', b, p + 4)[0]; self.parts[b[p:p + 4].decode('latin1')] = b[p + 6:p + 6 + n]; p += 6 + n
        p, self.tracks = end, []
        while p + 8 <= len(b):
            n = struct.unpack_from('>I', b, p + 4)[0]
            if b[p:p + 4] == b'trac': self.tracks.append(b[p + 8:p + 8 + n])
            p += 8 + n
        if p != len(b) or len(self.tracks) != b[12]: raise ValueError('song ends at %d of %d' % (p, len(b)))
        self.note, self.extra = (int.from_bytes(self.parts.get(k, b''), 'big') for k in ('note', 'exst'))

    title = property(lambda s: s.parts.get('titl', b'').decode('cp932', 'replace').strip())
    date = property(lambda s: s.parts.get('date', b'').decode('ascii', 'replace'))

    def events(self, k):
        """[(tick, command or None for a note, bytes)]; a note is (voice and key, length, loudness and octave)."""
        d, p, t, out = self.tracks[k], 0, 0, []
        while p < len(d):
            t += d[p]; s = d[p + 1]; p += 2
            if s & 63 != 63: n = 1 + self.note; out.append((t, None, d[p - 1:p + n])); p += n; continue
            c = d[p]; p += 1
            if c >= 0xF0: n = struct.unpack_from('>H', d, p)[0]; p += 2
            else: n = 1 if s == 255 else self.extra + 1 if c < 0x80 else self.extra
            if s == 255: out.append((t, c, d[p:p + n]))
            if s == 255 and c == 0xDC: t += 256 * d[p]
            p += n
            if s == 255 and c == 0xDF: break
        if p != len(d): raise ValueError('track %d ends at %d of %d' % (k, p, len(d)))
        return out

    def midi(self):
        tracks, beat = [self.events(k) for k in range(len(self.tracks))], None
        for t, c, v in sorted((e for tr in tracks for e in tr if e[1] is not None and e[1] >> 4 == 0xC), key=lambda e: e[0]): beat = beat or TICKS.get(c & 15)
        beat = beat or 48; out = []                              # (tick, order, message)
        meta = lambda kind, d: b'\xff' + bytes((kind, len(d))) + d
        if self.title: out.append((0, 0, meta(3, self.title.encode('utf-8')[:127])))
        bank, bend = {}, {}
        for k, track in enumerate(tracks):
            for t, c, v in track:
                if c is None:
                    ch = 4 * k + (v[0] >> 6); key = (v[0] & 63) + (35 if ch == DRUMS else 45 + (OCTAVE[v[2] & 3] if len(v) > 2 else 0)); loud = (v[2] >> 2) * 2 + 1 if len(v) > 2 else 100
                    if 0 <= key < 128 and ch < 16: out += [(t, 5, bytes((0x90 | ch, key, loud))), (t + max(v[1], 1), 1, bytes((0x80 | ch, key, 0)))]
                    continue
                x = v[0] if v else 0; ch = 4 * k + (x >> 6); n = x & 63
                if c >> 4 == 0xC and x: out.append((t, 0, meta(0x51, round(60e6 / x * beat / TICKS.get(c & 15, beat)).to_bytes(3, 'big'))))
                elif c == 0xDD: out.append((t, 6 if x & 1 else 2, meta(6, b'loopEnd' if x & 1 else b'loopStart')))
                elif c == 0xE1: bank[ch] = n
                elif c == 0xE0 and ch != DRUMS: out.append((t, 3, bytes((0xC0 | ch, n + 64 * (bank.get(ch, 2) == 3)))))
                elif c in (0xE2, 0xE3): out.append((t, 3, bytes((0xB0 | ch, 7 if c == 0xE2 else 10, min(127, 2 * n + (n > 31))))))
                elif c in (0xE4, 0xE9): pair = bend.setdefault(ch, [32, 32]); pair[c == 0xE9] = n; z = max(0, 8192 + 4 * (64 * (pair[0] - 32) + pair[1] - 32)); out.append((t, 4, bytes((0xE0 | ch, z & 127, z >> 7))))
                elif c == 0xE7: out += [(t, 3, bytes((0xB0 | ch, a, y))) for a, y in ((101, 0), (100, 0), (6, n))]
                elif c == 0xEA: out.append((t, 3, bytes((0xB0 | ch, 1, 2 * n))))
        out.sort(key=lambda e: e[:2]); body, now = bytearray(), 0
        for t, _o, m in out:
            d, now = t - now, t; q = bytes((d & 127,)); d >>= 7
            while d: q = bytes((d & 127 | 128,)) + q; d >>= 7
            body += q + m
        body += b'\0\xff\x2f\0'
        return b'MThd' + struct.pack('>I3H', 6, 0, 1, beat) + b'MTrk' + struct.pack('>I', len(body)) + bytes(body)

    def seconds(self):
        """Length of one pass, loops not counted."""
        tr = [self.events(k) for k in range(len(self.tracks))]; speed = sorted((t, TICKS.get(c & 15, 48) * v[0] / 60) for e in tr for t, c, v in e if c is not None and c >> 4 == 0xC and v[0]) or [(0, 100)]
        end = max((e[-1][0] for e in tr if e), default=0); total = 0
        for (t, r), (u, _r) in zip(speed, speed[1:] + [(end, 1)]): total += max(0, u - t) / r
        return total


def archive(path):
    """{name: bytes}: the songs of a dumped scratchpad, whichever of the games it holds."""
    try: packs = ff4_phone.open_file(path)
    except (ValueError, KeyError, IndexError, struct.error): packs = []
    out = {}
    for name, a in packs:
        for g, rows in enumerate(ff4_phone.packed(a['sndpack.dat'], True) if 'sndpack.dat' in a else []):
            for i, b in enumerate(rows):
                if b[:4] == b'melo': out['%s_%s_%03d' % (name, ('song', 'sound')[g] if g < 2 else g, i)] = b
    if not packs:
        with open(path, 'rb') as f: files, _ = dimensions.scratchpad(f.read())
        if 'snd.dat' in files: out = {'%d_%03d' % k: b for k, b in dimensions.songs(files['snd.dat']).items()}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument('files', nargs='*'); ap.add_argument('--archive'); ap.add_argument('--midi'); ap.add_argument('--check', action='store_true'); q = ap.parse_args(); songs = archive(q.archive) if q.archive else {}; bad = 0
    for f in q.files:
        with open(f, 'rb') as fh: songs[os.path.splitext(os.path.basename(f))[0]] = fh.read()
    for name, b in songs.items():
        try: s = Song(b); m = s.midi()
        except (ValueError, IndexError, struct.error) as x: bad += 1; print('FAIL', name, x); continue
        if not q.check: print('%-24s %6.1f s  %s  %s' % (name, s.seconds(), s.date, s.title))
        if q.midi:
            os.makedirs(q.midi, exist_ok=True)
            with open(os.path.join(q.midi, re.sub(r'[\\/:*?"<>|]', '_', name + (' ' + s.title if s.title else '')) + '.mid'), 'wb') as f: f.write(m)
    if q.check: print('%s %d songs' % ('FAIL' if bad else 'ok  ', len(songs)))
    return bad


if __name__ == '__main__':
    sys.exit(1 if main() else 0)
