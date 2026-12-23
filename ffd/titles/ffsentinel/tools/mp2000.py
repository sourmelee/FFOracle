"""Nintendo's MP2000 sound driver ("Sappy"), used by the Game Boy Advance editions: songs as MIDI, samples as WAV.

A class that has the ROM as `b` adds `Mp2000` and names the song table (8-byte rows: header address, two player
numbers), its length, and the range of file offsets that holds the recorded waves. The driver is recognised by the
number 0x68736D53 ("Smsh") that its sound area carries.
"""
import struct

WAIT = list(range(25)) + [28, 30, 32, 36, 40, 42, 44, 48, 52, 54, 56, 60, 64, 66, 68, 72, 76, 78, 80, 84, 88, 90, 92, 96]


class Mp2000:
    SONGS, NSONGS, WAVES, BASE = 0, 0, (0, 1 << 25), 0                       # BASE: where `b` holds the ROM

    def _at(self, p): return self.BASE + (int.from_bytes(self.b[p:p + 4], 'little') & 0x1FFFFFF)

    def song(self, i):
        """(header offset, priority, reverb, voice group, track offsets)."""
        a = self._at(self.SONGS + 8 * i); n = self.b[a]
        return a, self.b[a + 2], self.b[a + 3], self._at(a + 4) if n else 0, [self._at(a + 8 + 4 * k) for k in range(n)]

    def track(self, p):
        b = self.b; run = 0; out = []
        while True:
            c = b[p]; at = p
            if c < 0x80: c = run
            else:
                p += 1
                if c >= 0xBD: run = c
            q = p
            if c == 0xB1: out.append((at, c, b'')); return out, p
            if 0x80 <= c <= 0xB0 or c == 0xB4: pass
            elif c in (0xB2, 0xB3): p += 4
            elif c == 0xB5: p += 5
            elif c == 0xB9: p += 3
            elif 0xBA <= c <= 0xC5 or c == 0xC8: p += 1
            elif c == 0xCD: p += 2
            elif c == 0xCE: p += b[p] < 0x80
            elif c >= 0xCF:
                while p - q < 3 and b[p] < 0x80: p += 1
            else: raise ValueError('command %02X at %06X' % (c, at))
            out.append((at, c, b[q:p]))

    def song_midi(self, i, loops=2):
        tracks = []; tempo = []
        for ch, start in enumerate(self.song(i)[4]):
            code, _end = self.track(start); at = {a: k for k, (a, _c, _d) in enumerate(code)}; mch = ch + (ch >= 9) & 15
            k = t = key = shift = 0; vel = 127; back = None; seen = {}; ev = []; ties = {}; steps = 0
            while k < len(code) and steps < 100000:
                steps += 1; _a, c, d = code[k]; k += 1
                if c <= 0xB0: t += WAIT[c - 0x80]
                elif c == 0xB1: break
                elif c == 0xB2:
                    seen[k] = seen.get(k, 0) + 1
                    if seen[k] >= loops: break
                    k = at.get(self.BASE + (int.from_bytes(d, 'little') & 0x1FFFFFF), len(code))
                elif c == 0xB3: back = k; k = at.get(self.BASE + (int.from_bytes(d, 'little') & 0x1FFFFFF), len(code))
                elif c == 0xB4 and back is not None: k = back; back = None
                elif c == 0xBB: tempo.append((t, 0, b'\xff\x51\x03' + int(3e7 / max(1, d[0])).to_bytes(3, 'big')))
                elif c == 0xBC: shift = d[0] - 256 * (d[0] >> 7)
                elif c == 0xBD: ev.append((t, 1, bytes((0xC0 | mch, d[0] & 127))))
                elif c in (0xBE, 0xBF, 0xC4): ev.append((t, 1, bytes((0xB0 | mch, {0xBE: 7, 0xBF: 10, 0xC4: 1}[c], d[0] & 127))))
                elif c == 0xC0: ev.append((t, 1, bytes((0xE0 | mch, 0, d[0] & 127))))
                elif c == 0xC1: ev += [(t, 1, bytes((0xB0 | mch, x, y))) for x, y in ((101, 0), (100, 0), (6, d[0] & 127))]
                elif c == 0xCE:
                    n = d[0] if d else key
                    if n in ties: ev.append((t, 0, bytes((0x80 | mch, ties.pop(n), 0))))
                elif c >= 0xCF:
                    if d: key = d[0]
                    if len(d) > 1: vel = d[1]
                    n = max(0, min(127, key + shift)); ev.append((t, 2, bytes((0x90 | mch, n, max(1, vel)))))
                    if c == 0xCF: ties[key] = n
                    else: ev.append((t + WAIT[c - 0xCF] + (d[2] if len(d) > 2 else 0), 0, bytes((0x80 | mch, n, 0))))
            ev += [(t, 0, bytes((0x80 | mch, n, 0))) for n in ties.values()]; tracks.append(ev)
        out = b'MThd' + struct.pack('>IHHH', 6, 1, len(tracks) + 1, 24)
        for ev in [tempo] + tracks:
            t0 = 0; s = bytearray()
            for t, _k, m in sorted(ev, key=lambda e: e[:2]):
                n = t - t0; t0 = t; v = [n & 127]
                while n > 127: n >>= 7; v.insert(0, n & 127 | 128)
                s += bytes(v) + m
            s += b'\0\xff\x2f\0'; out += b'MTrk' + struct.pack('>I', len(s)) + s
        return out

    def samples(self):
        """Offsets of every recorded wave that a voice group, key split or drum set names."""
        b = self.b; out = set()
        def voice(p, inner=False):
            t, x = b[p], self._at(p + 4)
            if t & 0xC0:
                if not inner:
                    for k in range(128):
                        if b[x + 12 * k + 7] == 8: voice(x + 12 * k, True)
            elif t & 7 == 0 and b[p + 7] == 8 and self.WAVES[0] <= x < self.WAVES[1]: out.add(x)
        for v in {self.song(i)[3] for i in range(self.NSONGS)} - {0}:
            for k in range(128): voice(v + 12 * k)
        return sorted(out)

    def sample_wav(self, a):
        _t, status, freq, start, size = struct.unpack_from('<HHIII', self.b, a); rate = freq // 1024
        d = bytes(x ^ 0x80 for x in self.b[a + 16:a + 16 + size]); d += b'\x80' * (len(d) & 1)
        smpl = b'smpl' + struct.pack('<IIIIIIIIII', 60 if status else 36, 0, 0, 10 ** 9 // max(1, rate), 60, 0, 0, 0, 1 if status else 0, 0)
        if status: smpl += struct.pack('<IIIIII', 0, 0, start, max(start, size - 1), 0, 0)
        f = b'fmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, rate, 1, 8) + b'data' + struct.pack('<I', len(d)) + d + smpl
        return b'RIFF' + struct.pack('<I', len(f) + 4) + b'WAVE' + f
