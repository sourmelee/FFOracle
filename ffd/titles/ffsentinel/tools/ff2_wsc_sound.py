#!/usr/bin/env python3
"""Final Fantasy II for WonderSwan Color: songs as lists of notes and as MIDI, the waves of the voices as WAV.

  python3 -B tools/ff2_wsc_sound.py ROM.wsc --check
  python3 -B tools/ff2_wsc_sound.py ROM.wsc --song 5                          # the tracks in words
  python3 -B tools/ff2_wsc_sound.py ROM.wsc --out local/ff2_wsc [--songs] [--waves]

Songs belong to the game: write them to local/ only, never to Git. Data: tools/ff2_wsc.py, data/ff2_wsc.json; page: docs/games/ff2-wsc.md."""
import argparse, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff2_wsc import BOOK, Rom, at

SCREENS = 3072000 / 40704                                                              # 256 dots by 159 lines: the driver runs once a screen
KEYS = ('C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'); LONG = (192, 96, 48, 24, 12, 6, 3, 32, 16, 8, 4, None)
END, LOOP = 'end', 'loop'


class Sound:
    def __init__(self, rom, book=BOOK): self.rom = rom; self.b = rom.b; self.k = book['sound']; self.base = at(self.k['songs']); self.count = self.k['count']

    def head(self, i):
        """(place, size, [places of the tracks]) of song ``i``, None where the list has a hole: C000:0122."""
        base = at(self.k['last']) if i == self.count - 1 else self.base + 2 * i; o = self.rom.u(base)
        if not o: return None
        p = (at(self.k['last']) if i == self.count - 1 else self.base) + o
        if self.b[p:p + 8] != b'MUSIC   ': raise ValueError('no song at %X' % p)
        return p, self.rom.u(p + 8), [p + 16 + 2 * t + self.rom.u(p + 16 + 2 * t) for t in range(self.b[p + 10])]

    def track(self, p, told=0):
        """([(tick, what, values)], {places read: bytes}, how it ends) of a track played through once, counted parts as often as the program plays them.
        ``told``: what command 1D of the event scripts has said to the song; D3 waits for it."""
        b, sizes = self.b, self.k['sizes']; now = 0; octave = 2; out = []; read = {}; marks = [(0, 0)] * 4; m = 0; steps = 0; first = {}
        while True:
            op = b[p]; n = sizes.get('%02X' % op, 0) if op >= 0x90 else int(op % 12 == 11); n = int(op % 12 == 11) if 0x90 <= op < 0xA8 else n; v = tuple(b[p + 1:p + 1 + n]); read[p] = n + 1; q = p + 1 + n; steps += 1; first.setdefault(p, now)
            if steps > 60000: return out, read, 'too long'
            if op < 0xA8:
                t = LONG[op % 12] or v[0]
                if op < 0x90: out.append((now, 'note', (12 * octave + op // 12, t)))
                else: out.append((now, 'hold' if op < 0x9C else 'rest', t))
                now += t
            elif op == 0xAD: octave = v[0]
            elif op == 0xAE: octave = (octave + 1) % 8
            elif op == 0xAF: octave = (octave - 1) % 8
            elif op == 0xC0: m = m + 1 & 3; marks[m] = (q, 0, now)
            elif op == 0xC1:
                to, times, since = marks[m]; marks[m] = (to, times + 1, since)
                if v[0] != times + 1: q = to
                else: m = m - 1 & 3
            elif op == 0xC2: out.append((now, LOOP, marks[m][2])); return out, read, LOOP
            elif op == 0xD2:
                q = p + 1 + (v[0] | v[1] << 8) & 0xFFFF | p & 0xFF0000
                if q in first and q <= p: out.append((now, LOOP, first[q])); return out, read, LOOP
            elif op == 0xD3:
                if v[0] <= told: q = p + 2 + (v[1] | v[2] << 8) & 0xFFFF | p & 0xFF0000
            elif op in (0xA8, 0xC4) or 0xC5 <= op <= 0xCF or op >= 0xDD: return out, read, END
            else: out.append((now, 'other', (op, *v)))
            p = q

    def register(self, note): return self.rom.u(at(self.k['pitches']) + 2 * note)

    def key(self, note):
        """MIDI key of a note: a wave of 32 steps at 3072000 / (2048 - register) steps a second."""
        return round(69 + 12 * math.log2(3072000 / (2048 - min(self.register(note), 2047)) / 32 / 440))

    def midi(self, i):
        chunks = []; tempo = []; var = lambda n: bytes([n >> k & 127 | (128 if k else 0) for k in (21, 14, 7, 0) if n >> k or not k])
        for t, place in enumerate(self.head(i)[2]):
            ev = []; on = None; volume = 15; notes, _, _ = self.track(place); last = 0; shift = 0
            for now, what, v in notes:
                last = max(last, now + (v[1] if what == 'note' else v if what in ('hold', 'rest') else 0)); op = v[0] if what == 'other' else 0
                if op == 0xB0: volume = v[1]
                elif op == 0xB1: volume = v[2]
                elif op == 0xB6: shift = v[1] - 256 if v[1] > 127 else v[1]
                elif op == 0xB7: shift += v[1] - 256 if v[1] > 127 else v[1]
                elif op == 0xA9: ev.append((now, bytes((0xC0 | t, v[1] & 127))))
                elif op in (0xD0, 0xD1): tempo.append((now, b'\xFF\x51\3' + int(48 * 94 / (SCREENS * max(1, v[-1])) * 1e6).to_bytes(3, 'big')))
                elif what in ('note', 'rest'):
                    if on is not None: ev.append((now, bytes((0x80 | t, on, 0)))); on = None
                    if what == 'note': on = max(0, min(127, self.key(max(0, min(95, v[0] + shift))))); ev.append((now, bytes((0x90 | t, on, 8 + min(15, volume) * 7))))
            if on is not None: ev.append((last, bytes((0x80 | t, on, 0))))
            d = b''; at_ = 0
            for now, m in ev: d += var(now - at_) + m; at_ = now
            chunks.append(d + b'\0\xFF\x2F\0')
        d = b''; at_ = 0
        for now, m in sorted(tempo): d += var(now - at_) + m; at_ = now
        return b'MThd' + struct.pack('>I3H', 6, 1, len(chunks) + 1, 48) + b''.join(b'MTrk' + struct.pack('>I', len(x)) + x for x in [d + b'\0\xFF\x2F\0'] + chunks)

    def waves(self):
        """Numbers of the waves that songs ask for."""
        return sorted({v[1] for i in range(self.count) if self.head(i) for p in self.head(i)[2] for _, what, v in self.track(p)[0] if what == 'other' and v[0] == 0xA9})

    def wave(self, k):
        """32 steps of 0 to 15, the low half of a byte first."""
        a = at(self.k['waves']) + 16 * k; return [x for c in self.b[a:a + 16] for x in (c & 15, c >> 4)]

    def wav(self, k): s = bytes(8 + 15 * v for v in self.wave(k)) * 375; return b'RIFF' + struct.pack('<I', 36 + len(s)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, 12000, 12000, 1, 8) + b'data' + struct.pack('<I', len(s)) + s


def checks(rom):
    s = Sound(rom); H = {i: s.head(i) for i in range(s.count)}; H = {i: h for i, h in H.items() if h}; out = []; ends = []; whole = full = 0
    for p, size, T in H.values():
        read = {}
        for t in T:
            for told in (0, 255): _, R, how = s.track(t, told); read.update(R); ends.append(how)
        cover = {x for a, n in read.items() for x in range(a, a + n)} | set(range(p, p + 16 + 2 * len(T))); last = max(cover) + 1; whole += last - p <= size < last - p + 16; full += len([x for x in range(p, last) if x not in cover]) == 0
    out.append(('tracks that end or go back, both ways of D3', sum(e in (END, LOOP) for e in ends), len(ends))); out.append(('songs whose tracks end within 16 bytes of the size in their head', whole, len(H)))
    out.append(('songs without a byte that no track reads', full, len(H))); return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--song', type=int)
    a.add_argument('--out'); a.add_argument('--songs', action='store_true'); a.add_argument('--waves', action='store_true'); a = a.parse_args(); s = Sound(Rom(a.rom)); C = s.k['commands']
    if a.check:
        ok = True
        for what, x, y in checks(s.rom): print('%-70s %d of %d' % (what, x, y)); ok &= x == y
        return 0 if ok else 1
    if a.song is not None:
        for t, p in enumerate(s.head(a.song)[2]):
            notes, _, how = s.track(p); print('track %d, at %06X, %s' % (t + 1, p, how))
            for now, what, v in notes: print('  %6d  %s' % (now, '%s%d for %d' % (KEYS[v[0] % 12], v[0] // 12, v[1]) if what == 'note' else '%s for %d' % (what, v) if what in ('hold', 'rest') else 'back to %d' % v if what == LOOP else '%s %s' % (C.get('%02X' % v[0], '%02X' % v[0]), ' '.join(map(str, v[1:])))))
    if a.out:
        def write(kind, name, d): os.makedirs(os.path.join(a.out, kind), exist_ok=True); open(os.path.join(a.out, kind, name), 'wb').write(d)
        if a.songs or not a.waves:
            for i in range(s.count):
                if s.head(i): write('songs', '%02d.mid' % i, s.midi(i))
        if a.waves or not a.songs:
            for k in s.waves(): write('waves', '%02d.wav' % k, s.wav(k))
    return 0


if __name__ == '__main__': sys.exit(main())
