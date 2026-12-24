#!/usr/bin/env python3
"""Final Fantasy for WonderSwan Color: songs and sounds as lists of notes and as MIDI, the waves of the voices as WAV.

  python3 -B tools/ff1_wsc_sound.py ROM.wsc --check
  python3 -B tools/ff1_wsc_sound.py ROM.wsc --song 4                          # the four tracks in words
  python3 -B tools/ff1_wsc_sound.py ROM.wsc --out local/ff1_wsc [--songs] [--waves]

Songs belong to the game: write them to local/ only, never to Git. Data: tools/ff1_wsc.py, data/ff1_wsc.json; page: docs/games/ff1-wsc.md."""
import argparse, math, os, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff1_wsc import BOOK, Rom, at

SCREENS = 3072000 / 40704                                                              # 256 dots by 159 lines: the driver runs once a screen
KEYS = ('G', 'G#', 'A', 'A#', 'B', 'C', 'C#', 'D', 'D#', 'E', 'F', 'F#')
END, LOOP = 'end', 'loop'


class Sound:
    def __init__(self, rom, book=BOOK):
        self.rom = rom; self.b = rom.b; self.k = book['sound']; self.sets = []; p = at(self.k['sets']); first = 0
        while True:
            upto, place, bank = rom.u(p), rom.u(p + 2), rom.u(p + 4); base = (bank & 0x3F) << 16; n = (rom.u(base + place) - place) // 2
            self.sets.append((first, min(n, upto - first), base, place))
            if upto == 0xFFFF: break
            first = upto; p += 6
        self.count = sum(s[1] for s in self.sets)

    def head(self, i):
        """(place, base of the bank, [(slot, voice, place)], the place behind the head)"""
        for first, n, base, place in self.sets:
            if first <= i < first + n: break
        else: raise IndexError('song %d' % i)
        u = self.rom.u; h = u(base + place + 2 * (i - first)); last = u(base + h + 4); out = []
        for q in range(h, last, 6): out.append((u(base + q) // 0x34, u(base + q + 2) & 3, u(base + q + 4)))
        return h, base, out, h + 6 * len(out)

    def track(self, base, place):
        """([(ticks from the start, what, values)], ticks a tick lasts in screens, places read, how it ends) of a track, played through once: parts and counted repeats as often as the program plays them."""
        b = self.b; head = b[base + place:base + place + 4]; speed, fine = head[0] & 15, 0x80; i = 2; now = 0; out = [(0, 'wave', head[1]), (0, 'volume', head[2]), (0, 'speed', 1 - speed * fine / 2048)]
        if head[3]: out.append((0, 'noise', head[3]))
        marks = {}; left = {}; part = None; times = 0; read = {}; seen = set(); steps = 0
        while True:
            c, v = b[base + place + 2 * i], b[base + place + 2 * i + 1]; read[i] = 2; at_i = i; i += 1; steps += 1
            if steps > 60000: return out, read, 'too long'
            if c < 0xA0: out.append((now, 'note' if c & 15 < 12 else 'rest', (c, v))); now += v or 256
            elif c == 0xA0: out.append((now, 'volume', v))
            elif c == 0xA2: out.append((now, 'wave', v))
            elif c == 0xA4: out.append((now, 'noise', v))
            elif c == 0xA7: out.append((now, 'hold', v)); now += v or 256
            elif c == 0xAB: fine = v; out.append((now, 'speed', 1 - speed * fine / 2048))
            elif c == 0xAF: speed = v & 15; out.append((now, 'speed', 1 - speed * fine / 2048))
            elif c == 0xA9 and v in (0xFE, 0xFF): return out, read, 'by a value'
            elif c == 0xAC:                                                            # the count, then two bytes with the place of the part
                to = (b[base + place + 2 * i] | b[base + place + 2 * i + 1] << 8) >> 1; read[i] = 2
                if part is None: part, times = at_i, v; i = to
                elif times > 1: times -= 1; i = to
                else: part = None; i += 1
            elif c == 0xAD:
                if part is None: return out, read, 'a part without a call'
                i = part
            elif c == 0xB0 and v >> 4 == 15:
                if v & 15 not in marks: return out, read, 'no mark'
                out.append((now, LOOP, marks[v & 15][1])); return out, read, LOOP
            elif c == 0xB0: left[v >> 4] = v & 15
            elif 0xB1 <= c <= 0xBF:
                s = v & 15; left[s] = (left.get(s) or (c & 15) + 1) - 1
                if left[s]:
                    if s not in marks: return out, read, 'no mark'
                    i = marks[s][0]
            elif c == 0xFD: marks[v & 15] = i, now
            elif c == 0xFF: return out, read, END
            elif c >= 0xF0: return out, read, 'unknown'
            else: out.append((now, 'other', (c, v)))

    def register(self, note): return self.rom.u(at(self.k['pitches']) + 2 * note)

    def key(self, note):
        """MIDI key of a note: a wave of 32 steps at 3072000 / (2048 - register) steps a second."""
        return round(69 + 12 * math.log2(3072000 / (2048 - min(self.register(note), 2047)) / 32 / 440))

    def midi(self, i):
        chunks = []; tempo = []; var = lambda n: bytes([n >> k & 127 | (128 if k else 0) for k in (21, 14, 7, 0) if n >> k or not k]); _, base, tracks, _ = self.head(i)
        for t, (slot, voice, place) in enumerate(tracks):
            ev = []; on = None; volume = 15; noise = False; notes, _, _ = self.track(base, place); last = 0
            def stop(now):
                if on is not None: ev.append((now, bytes((0x80 | on[0], on[1], 0))))
            for now, what, v in notes:
                last = max(last, now + (v[1] or 256 if what in ('note', 'rest') else v or 256 if what == 'hold' else 0))
                if what == 'volume': volume = max(v >> 4, v & 15) if v > 15 else v
                elif what == 'wave': ev.append((now, bytes((0xC0 | voice, v & 127))))
                elif what == 'noise': noise = voice == 3 and v > 0
                elif what == 'speed' and not t: tempo.append((now, b'\xFF\x51\3' + int(48 / (SCREENS * v) * 1e6).to_bytes(3, 'big')))
                elif what == 'note': stop(now); c = 9 if noise else voice; k = max(0, min(127, 35 + (v[0] & 15) if noise else self.key(v[0]))); on = c, k; ev.append((now, bytes((0x90 | c, k, 8 + min(15, volume) * 7))))
                elif what == 'rest': stop(now); on = None
            stop(last); d = b''; at_ = 0
            for now, m in ev: d += var(now - at_) + m; at_ = now
            chunks.append(d + b'\0\xFF\x2F\0')
        d = b''; at_ = 0
        for now, m in tempo: d += var(now - at_) + m; at_ = now
        return b'MThd' + struct.pack('>I3H', 6, 1, len(chunks) + 1, 48) + b''.join(b'MTrk' + struct.pack('>I', len(x)) + x for x in [d + b'\0\xFF\x2F\0'] + chunks)

    def waves(self):
        """Numbers of the waves that tracks ask for."""
        return sorted({v for i in range(self.count) for s, voice, p in self.head(i)[2] if voice < 3 for _, what, v in self.track(self.head(i)[1], p)[0] if what == 'wave'})

    def wave(self, k):
        """32 steps of 0 to 15, the low half of a byte first."""
        a = at(self.k['waves']) + 16 * k; return [x for c in self.b[a:a + 16] for x in (c & 15, c >> 4)]

    def wav(self, k): s = bytes(8 + 15 * v for v in self.wave(k)) * 375; return b'RIFF' + struct.pack('<I', 36 + len(s)) + b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, 12000, 12000, 1, 8) + b'data' + struct.pack('<I', len(s)) + s


def covered(s):
    """({(base, place)}: places of heads and tracks, {place in the file: bytes} read) of all songs."""
    read = {}; ends = {}; marks = set()
    for i in range(s.count):
        h, base, T, last = s.head(i); marks |= {base + h} | {base + p for _, _, p in T}
        for x in range(h, last): read[base + x] = 'head'
        for _, _, p in T:
            _, R, how = s.track(base, p); ends[base + p] = how
            for x in range(4): read[base + p + x] = 'track'
            for k in R:
                for x in (0, 1): read[base + p + 2 * k + x] = 'track'
    return marks, read, ends


def checks(rom):
    s = Sound(rom); out = []; marks, read, ends = covered(s)
    out.append(('tracks that end, or go back to a mark, or branch by a value', sum(e in (END, LOOP, 'by a value') for e in ends.values()), len(ends)))
    good = n = 0; M = sorted(marks)
    for a, z in zip(M, M[1:]):
        if a >> 16 != z >> 16: continue
        n += 1; x = a
        while x < z and x in read: x += 1
        good += x == z or b'\xFF\xFF' in rom.b[x - 2:x + 4]                                       # seven tracks have older notes behind their end mark
    out.append(('heads and tracks read as far as where the next begins, or to an end mark', good, n)); return out


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('rom'); a.add_argument('--check', action='store_true'); a.add_argument('--song', type=int); a.add_argument('--out'); a.add_argument('--songs', action='store_true'); a.add_argument('--waves', action='store_true')
    a = a.parse_args(); s = Sound(Rom(a.rom)); C = s.k['commands']
    if a.check:
        ok = True
        for what, x, y in checks(s.rom): print('%-70s %d of %d' % (what, x, y)); ok &= x == y
        return 0 if ok else 1
    if a.song is not None:
        h, base, T, _ = s.head(a.song)
        for slot, voice, p in T:
            notes, _, how = s.track(base, p); print('slot %d, voice %d, at %06X, %s' % (slot, voice + 1, base + p, how))
            for now, what, v in notes: print('  %6d  %s' % (now, '%s%d for %d' % (KEYS[v[0] & 15], (v[0] >> 4) + 1, v[1]) if what == 'note' else 'rest for %d' % v[1] if what == 'rest' else '%s %02X' % (C.get('%02X' % v[0], '%02X' % v[0]), v[1]) if what == 'other' else '%s %s' % (what, v)))
    if a.out:
        both = not a.songs and not a.waves
        def write(kind, name, d): os.makedirs(os.path.join(a.out, kind), exist_ok=True); open(os.path.join(a.out, kind, name), 'wb').write(d)
        if a.songs or both:
            for i in range(s.count): write('songs', '%03d.mid' % i, s.midi(i))
        if a.waves or both:
            for k in s.waves(): write('waves', '%03d.wav' % k, s.wav(k))
    return 0


if __name__ == '__main__': sys.exit(main())
