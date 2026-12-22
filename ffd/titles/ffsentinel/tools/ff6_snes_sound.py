#!/usr/bin/env python3
"""Read FF6 SNES music, sound effects and samples (Japanese and American cartridge).

  python3 -B tools/ff6_snes_sound.py ROM --check
  python3 -B tools/ff6_snes_sound.py ROM --list                    # songs: size, tracks, samples used
  python3 -B tools/ff6_snes_sound.py ROM --out DIR                 # every song as MIDI, every sample as WAV

Sequence language: data/ff6_snes_sound_commands.json (from the driver). Evidence: docs/games/ff6-snes-media.md.
Standard library only; writes only below --out. Exported sound stays on the owner's machine.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff6_rom import Rom, data
from ff5_snes_media import midi, wav

SONGS, SAMPLES, EFFECTS = 85, 63, 256
NOTE = (192, 96, 64, 72, 48, 32, 36, 24, 16, 12, 8, 6, 4, 3)                 # ticks, driver 17D1; a quarter has 48
UNUSED = 0x8A277                                                             # a complete song that no table names; here number 85
HEAD = 36                                                                   # start, end, 8 tracks, 8 tracks of the second set


class Sound(Rom):
    def __init__(self, path, b=None):
        super().__init__(path, b); self.length = {int(o['op'], 16): o['operands'] for o in data('data/ff6_snes_sound_commands.json')['ops']}

    def blob(self, table, i):
        a = self.u(table + 3 * i, 3) - 0xC00000; return a, self.b[a + 2:a + 2 + self.u(a)]

    def song(self, i):
        """(data, places of the 8 + 8 tracks, address of the start)."""
        d = self.blob(0x53E96, i)[1] if i < SONGS else self.b[UNUSED + 2:UNUSED + 2 + self.u(UNUSED)]; w = struct.unpack('<18H', d[:HEAD]); return d, [x - w[0] + HEAD & 0xFFFF for x in w[2:]], w[0]

    def instruments(self, i):
        """The song without an entry (number 85) has no list; it is played with that of song 2, its later form."""
        i = i if i < SONGS else 2; return [self.u(0x53F95 + 32 * i + 2 * k) for k in range(16)]    # sample number + 1; 0 = none

    def follow(self, d, heads, base):
        seen = {}; todo = [h for h in heads if h < len(d)]                   # an unused track starts at the end
        while todo:
            p = todo.pop()
            while p < len(d) and p not in seen:
                c = d[p]; n = 1 + self.length.get(c, 0); seen[p] = n
                if c in (0xF5, 0xF6, 0xFC): todo.append((d[p + n - 2] | d[p + n - 1] << 8) - base & 0xFFFF)
                if c == 0xF6 or 0xEB <= c <= 0xEF or c >= 0xFD: break
                p += n
        return seen

    def effects(self):
        """(block for SPC 2C00, [(track 1, track 2)]): 256 effects of up to two tracks, addresses 0 = none (driver 1616)."""
        a = 0x50000 + self.u(0x50012); d = self.b[a + 2:a + 2 + self.u(a)]
        return d, [struct.unpack('<HH', d[4 * i:4 * i + 4]) for i in range(EFFECTS)]

    def song_midi(self, i, loops=2, second=False):
        d, heads, base = self.song(i); tracks = []; tempo = []; own = self.instruments(i)
        for ch, start in enumerate(heads[8:] if second else heads[:8]):
            p = start; t = 0; octave = 5; trans = 0; ev = []; stack = []; held = None; back = {}; steps = 0; once = None; mch = ch if ch < 9 else ch + 1
            while p < len(d) and steps < 200000:
                steps += 1; c = d[p]; a = d[p + 1:p + 4]
                if c < 0xC4:
                    n, dur = divmod(c, 14); p += 1; dur = once or NOTE[dur]; once = None
                    if n != 12 and held is not None: ev.append((t, 0, bytes((0x80 | mch, held, 0)))); held = None
                    if n < 12: held = max(0, min(127, octave * 12 + n + trans + 12)); ev.append((t, 2, bytes((0x90 | mch, held, 100))))
                    t += dur; continue
                n = self.length.get(c, 0); target = (d[p + n - 1] | d[p + n] << 8) - base + HEAD & 0xFFFF if n > 1 else 0; p += 1 + n
                if c == 0xD6: octave = a[0]
                elif c == 0xD7: octave += 1
                elif c == 0xD8: octave -= 1
                elif c == 0xD9: trans = a[0] - (a[0] & 128) * 2
                elif c == 0xDA: trans += a[0] - (a[0] & 128) * 2
                elif c == 0xE8: once = a[0]
                elif c == 0xDC: ev.append((t, 1, bytes((0xC0 | mch, (a[0] if a[0] < 32 else max(0, own[a[0] & 15] - 1) + 32) & 127))))
                elif c in (0xC4, 0xC5): ev.append((t, 1, bytes((0xB0 | mch, 7, a[n - 1] & 127))))
                elif c in (0xC6, 0xC7): ev.append((t, 1, bytes((0xB0 | mch, 10, a[n - 1] & 127))))
                elif c in (0xF0, 0xF1): tempo.append((t, max(1, a[n - 1])))
                elif c == 0xE2: stack.append([p, a[0], octave, 1])
                elif c == 0xE3 and stack:
                    s = stack[-1]
                    if s[1] and s[3] > s[1]: stack.pop()
                    elif not s[1] and s[3] >= loops: break
                    else: s[3] += 1; p = s[0]
                elif c == 0xF5 and stack and stack[-1][3] == a[0]:
                    if stack[-1][1] and stack[-1][3] > stack[-1][1]: stack.pop()
                    p = target
                elif c == 0xF6:
                    back[p] = back.get(p, 0) + 1
                    if back[p] >= loops: break
                    p = target
                elif 0xEB <= c <= 0xEF or c >= 0xFD: break
            if held is not None: ev.append((t, 0, bytes((0x80 | mch, held, 0))))
            tracks.append(ev)
        return midi(tracks, [(t, 48 * 256 * 39e6 / 8000 / v) for t, v in tempo])   # timer 8000 / 39 Hz; a tick when the 8-bit sum of the tempo overflows

    def sample_wav(self, i): return wav(self.blob(0x53C5F, i)[1], self.u(0x53D1C + 2 * i))

    def check(self):
        out = []; good = 0; bad = []
        for i in range(SONGS):
            d, heads, base = self.song(i); q = HEAD
            seen = self.follow(d, heads, base - HEAD)
            for p in sorted(seen):
                if p != q: break
                q += seen[p]
            good += q == len(d)
            if q != len(d): bad.append('song %d stops at %d of %d' % (i, q, len(d)))
        out.append(('songs in which every byte belongs to one command', good, SONGS, bad))
        blobs = sorted((a, a + 2 + len(d)) for t, n in ((0x53E96, SONGS), (0x53C5F, SAMPLES)) for a, d in (self.blob(t, i) for i in range(n)))
        out.append(('songs and samples lie back to back', sum(x[1] == y[0] for x, y in zip(blobs, blobs[1:])), len(blobs) - 1, [(hex(x[1]), hex(y[0])) for x, y in zip(blobs, blobs[1:]) if x[1] != y[0]]))
        s = [self.blob(0x53C5F, i)[1] for i in range(SAMPLES)]
        out.append(('samples of whole 9-byte blocks with an end mark', sum(len(d) % 9 == 0 and d[-9] & 1 for d in s), SAMPLES, []))
        d, heads, base = self.song(SONGS)
        out.append(('the song without an entry at C8/A277: bytes read', HEAD + sum(self.follow(d, heads, base - HEAD).values()), len(d), []))
        d, E = self.effects(); heads = [x - 0x2C00 for e in E for x in e if x]; seen = self.follow(d, heads, 0x2C00); c = bytearray(len(d))
        for p, n in seen.items():
            for k in range(p, min(len(d), p + n)): c[k] += 1
        out.append(('sound-effect bytes that belong to one command', sum(x == 1 for x in c[1024:]), len(d) - 1024, ['%d twice' % sum(x > 1 for x in c)]))
        return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('rom')
    A.add_argument('--check', action='store_true'); A.add_argument('--list', action='store_true'); A.add_argument('--out'); a = A.parse_args(); r = Sound(a.rom)
    if a.check:
        for name, n, of, note in r.check(): print('%-55s %d of %d %s' % (name, n, of, note[:6] if n != of else ''))
    if a.list:
        for i in range(SONGS):
            d, h, _ = r.song(i); print('%2d  %5d bytes  %d tracks%s  samples %s' % (i, len(d), sum(x < len(d) for x in h[:8]), '' if h[:8] == h[8:] else ' (second set differs)', ' '.join(str(x - 1) for x in r.instruments(i) if x)))
    if a.out:
        for k in ('songs', 'samples'): os.makedirs(os.path.join(a.out, k), exist_ok=True)
        for i in range(SONGS + 1):
            with open(os.path.join(a.out, 'songs', '%02d.mid' % i), 'wb') as f: f.write(r.song_midi(i))
        for i in range(SAMPLES):
            with open(os.path.join(a.out, 'samples', '%02d.wav' % i), 'wb') as f: f.write(r.sample_wav(i))


if __name__ == '__main__':
    main()
