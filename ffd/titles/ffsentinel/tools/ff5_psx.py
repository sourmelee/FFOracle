#!/usr/bin/env python3
"""Final Fantasy V on PlayStation (Final Fantasy Anthology, USA): programs, dialogue, songs, samples, streams.

  python3 -B tools/ff5_psx.py DISC.chd --check
  python3 -B tools/ff5_psx.py DISC.chd --message 1234              # one dialogue
  python3 -B tools/ff5_psx.py DISC.chd --image FILE                # the SNES data banks put back in SNES order
  python3 -B tools/ff5_psx.py DISC.chd --out DIR --all             # programs, songs, samples (streams on request)
  python3 -B tools/ff5_psx.py DISC.chd --out DIR --programs --songs --samples
  python3 -B tools/ff5_psx.py DISC.chd --out DIR --stream STR/IVSE01.STR 0

Programs are unpacked to plain images (load address 0x800C8000), songs are MIDI, samples and streams are WAV.
The disc is only read. Keep DIR out of Git: the output is the game's own code and music.
Formats and evidence: docs/games/ff5-psx.md.
"""
import argparse, os, struct, sys

import chd
from ff5_rom import data
from ff5_snes_media import Media

SONGS = 0x31CE8                                            # SLUS_008.79: 72 records of 6 bytes, by the song number of the SNES game
FILES = ('IVSE01', 'IVSE02', 'IVSE03', 'IVSE04', 'IVSE05', 'IVSE06', 'BTSE01', 'BTSE02', 'FVBGM1', 'FVBGM2', 'FVBGM3', 'IVSE11', 'IVSE07', 'OPENING', 'ENDING')
PACKED = ('BTL/BATTLE.BIN', 'KOK/KOKU.BIN', 'MNU/MENU.BIN', 'MNU/DEO.BIN'); WORDS = 0x44220
CTRL = {0x01: '\n', 0x40: '!', 0x41: '?', 0x42: '/', 0x43: ':', 0x44: '"', 0x45: "'", 0x46: '--', 0x47: '.', 0x48: ',', 0x49: '...', 0x4A: ';', 0x56: '.', 0x63: ' '}


def unpack(b, p=0):
    """u32 size, then groups of a flag halfword (8 bits, 1 = plain) and 8 halfwords. A match is distance << 5 | length - 2, in
    halfwords; what lies before the start reads as 0 (SLUS_008.79, 0x8004CC90). Returns data, end."""
    size = struct.unpack_from('<I', b, p)[0]; p += 4; o = []; f = 1
    while 2 * len(o) < size:
        if f == 1: f = b[p] | 0x100; p += 2
        t = b[p] | b[p + 1] << 8; p += 2
        if f & 1: o.append(t)
        else:
            d = t >> 5
            for _ in range((t & 31) + 2): o.append(o[-d] if 0 < d <= len(o) else 0)
        f >>= 1
    return struct.pack('<%dH' % len(o), *o)[:size], p


def wav(pcm, rate, channels=1, loop=None):
    d = struct.pack('<%dh' % len(pcm), *pcm); s = b''
    if loop is not None:
        s = b'smpl' + struct.pack('<16I', 60, 0, 0, 10 ** 9 // rate, 60, 0, 0, 0, 1, 0, 0, 0, loop, len(pcm) // channels - 1, 0, 0)
    f = b'fmt ' + struct.pack('<IHHIIHH', 16, 1, channels, rate, rate * 2 * channels, 2 * channels, 16) + b'data' + struct.pack('<I', len(d)) + d + s
    return b'RIFF' + struct.pack('<I', len(f) + 4) + b'WAVE' + f


K0, K1 = (0, 60, 115, 98, 122), (0, 0, -52, -55, -60)


def adpcm(b):
    """SPU blocks of 16 bytes. Returns samples, loop start (or None), end."""
    out = []; a = c = 0; loop = None; repeat = False; p = 0
    while p + 16 <= len(b):
        s, flag = b[p], b[p + 1]; k0, k1 = K0[min(s >> 4, 4)], K1[min(s >> 4, 4)]; s &= 15
        if flag & 4: loop = len(out)
        for x in b[p + 2:p + 16]:
            for v in (x & 15, x >> 4):
                v = ((v ^ 8) - 8 << 12 >> s) + (a * k0 + c * k1 + 32 >> 6); v = max(-32768, min(32767, v)); c = a; a = v; out.append(v)
        p += 16
        if flag & 1: repeat = bool(flag & 2); break
    return out, loop if repeat else None, p


class Vab:
    """Sony VAB header: programs of 16 tones each and the sizes of the samples."""
    def __init__(self, b, p=0):
        if b[p:p + 4] != b'pBAV': raise ValueError('no VAB')
        self.programs, self.tones, self.count = struct.unpack_from('<HHH', b, p + 18); q = p + 32
        self.prog = [b[q + 16 * i] for i in range(128)]; q += 2048
        self.tone = [b[q + 32 * i:q + 32 * i + 32] for i in range(16 * self.programs)]; q += 512 * self.programs
        self.sizes = [8 * v for v in struct.unpack_from('<256H', b, q)][1:self.count + 1]; self.end = q + 512


class Disc:
    def __init__(self, path):
        self.c = chd.Chd(path); self.files = {n: (l, z) for n, l, z in chd.iso(self.c)[1]}; self.cache = {}
    def file(self, n):
        if n not in self.cache: self.cache[n] = self.c.read(*self.files[n])
        return self.cache[n]

    def words(self):
        """The 41 frequent words and letter groups of codes 0x80-0xA8, 7 bytes each in NARITA.BIN."""
        b = self.file('NAR/NARITA.BIN'); return [b[WORDS + 7 * i:WORDS + 7 * i + 7].rstrip(b'\0') for i in range(41)]

    def messages(self):
        """2,160 dialogues in three blocks of 0xC000 bytes: 1,000, 1,000 and 160. The game counts zeros to find one (0x8003A720)."""
        b = self.file('NAR/FF5_MESS.BIN'); out = []
        for k, n in enumerate((1000, 1000, 160)): out += b[0xC000 * k:0xC000 * k + 0xC000].split(b'\0', n)[:n]
        return out

    def text(self, m):
        w = self.words(); s = ''
        for c in m:
            for x in (w[c - 0x80] if 0x80 <= c < 0xA9 else (c,)):
                s += CTRL.get(x) or (chr(63 + x) if 2 <= x < 0x1C else chr(69 + x) if 0x1C <= x < 0x36 else str(x - 0x36) if 0x36 <= x < 0x40 else '<%02X>' % x)
        return s

    # ---- sound
    def songs(self):
        """(name, VAB, SEQ bytes). Each song is u32 2, two offsets, a VAB header and a Sony SEQ in 0xD000 bytes."""
        b = self.file('SOUND/BGM.BIN'); out = [('song%02d' % i, b[0xD000 * i:0xD000 * i + 0xD000]) for i in range(len(b) // 0xD000)]
        out.append(('f5bg44', self.file('SOUND/F5BG44.BIN')))
        return [(n, Vab(x, struct.unpack_from('<I', x, 4)[0]), x[struct.unpack_from('<I', x, 8)[0]:]) for n, x in out]

    def song_numbers(self):
        """For each of the 72 song numbers of the game: ('seq', index in songs()) or (stream file, channel)."""
        b = self.file('SLUS_008.79'); r = [b[SONGS + 6 * i:SONGS + 6 * i + 2] for i in range(72)]
        return [('STR/%s.STR' % FILES[k & 0x7F], n) if k & 0x80 else ('seq', n) for n, k in r]

    def seq(self, s):
        """(MIDI track bytes, resolution, end). Sony's SEQ is a MIDI track with big-endian header; a tempo event has no length byte."""
        if s[:4] != b'pQES': raise ValueError('no SEQ')
        res = s[8] << 8 | s[9]; out = bytearray(b'\0\xff\x51\x03' + s[10:13]); p = 15; run = 0
        while True:
            q = p
            while s[p] & 0x80: p += 1
            p += 1; out += s[q:p]
            if s[p] & 0x80: run = s[p]; p += 1
            if run == 0xFF:
                k = s[p]
                if k == 0x2F: out += b'\xff\x2f\0'; return bytes(out), res, p + 2
                if k != 0x51: raise ValueError('meta %02X' % k)
                out += b'\xff\x51\x03' + s[p + 1:p + 4]; p += 4; continue
            n = 1 if run >> 4 in (0xC, 0xD) else 2
            if run < 0x80 or run >= 0xF0: raise ValueError('event %02X' % run)
            out += bytes((run,)) + s[p:p + n]; p += n

    def midi(self, s):
        t, res, _end = self.seq(s)
        return b'MThd' + struct.pack('>IHHH', 6, 0, 1, res) + b'MTrk' + struct.pack('>I', len(t)) + t

    def samples(self):
        """(name, sample bytes): the music bank, the bank of sound effects, and 95 effects with a bank of their own."""
        out = []
        for name, v, b in (('music', self.songs()[0][1], self.file('SOUND/BGM.VB')), ('effect', Vab(self.file('SOUND/JSE.VH')), self.file('SOUND/JSE.VB'))):
            p = 0
            for i, z in enumerate(v.sizes): out.append(('%s%02d' % (name, i), b[p:p + z])); p += z
            if p != len(b): raise ValueError('bank %s' % name)
        b = self.file('SOUND/SEDATA.BIN')
        for i in range(len(b) // 0x5000):
            x = b[0x5000 * i:0x5000 * i + 0x5000]; _n, h, d = struct.unpack_from('<3I', x); v = Vab(x, h); out.append(('own%02d' % i, x[d:d + v.sizes[0]]))
        return out

    def stream(self, name, channel, limit=None):
        """XA audio (4 bits, 37,800 Hz stereo, eight channels in turn) of one channel: left and right samples in turn."""
        l, z = self.files[name]; out = []; h = [[0, 0], [0, 0]]
        for i in range(channel, z // 2048, 8):
            s = self.c.sector(l + i)
            if s[17] != channel or not s[18] & 4: continue
            for g in range(24, 24 + 18 * 128, 128):
                two = [[], []]
                for u in range(8):
                    p = s[g + 4 + u]; sh = p & 15; k0, k1 = K0[min(p >> 4 & 3, 4)], K1[min(p >> 4 & 3, 4)]; a, c = h[u & 1]; o = two[u & 1]; nib = 4 * (u & 1)
                    for x in s[g + 16 + (u >> 1):g + 128:4]:
                        v = (((x >> nib & 15) ^ 8) - 8 << 12 >> sh) + (a * k0 + c * k1 + 32 >> 6); v = max(-32768, min(32767, v)); c = a; a = v; o.append(v)
                    h[u & 1] = [a, c]
                for a, c in zip(*two): out.append(a); out.append(c)
            if limit and len(out) >= limit: break
        return out


class Anthology(Media):
    """The disc read as a cartridge: its copies of the SNES banks at their SNES offsets (data/ff5_psx_banks.json), so that every
    table, map, script and picture reader of the SNES edition works on the disc's own bytes. ``have`` marks what the disc holds."""
    PROGRAM = 0x200000                                     # the unpacked battle program follows the 2 MiB

    def __init__(self, path):
        self.disc = d = Disc(path); m = self.banks = data('data/ff5_psx_banks.json'); b = bytearray(0x200000); have = bytearray(0x200000); x = lambda s: int(s, 16)
        files = {}
        def get(n):
            if n not in files: files[n] = unpack(d.file(n[:-1]))[0] if n[-1] == '*' else d.file(n)
            return files[n]
        def put(at, s): b[at:at + len(s)] = s; have[at:at + len(s)] = b'\1' * len(s)
        for at, n, p, size in m['pieces']: put(x(at), get(n)[x(p):x(p) + x(size)])
        t = m['tables']['world graphics and palette sets']
        for at in t['snes']: put(x(at), get(t['file'])[x(t['at']):x(t['at']) + t['length']])
        t = m['tables']['tile animation']; f = get(t['file'])
        for i in range(t['rows']):
            flags = f[x(t['flags']) + 12 * i:x(t['flags']) + 12 * i + 12]; src = struct.unpack_from('<12H', f, x(t['sources']) + 24 * i)
            put(x(t['snes']) + 36 * i, flags + struct.pack('<12H', *(v if g & 0x80 else v + 0x9B00 & 0xFFFF for g, v in zip(flags, src))))
        super().__init__(None, bytes(b) + get('BTL/BATTLE.BIN*')); self.have = bytes(have)

    def _pointer(self, name, i):
        return self.PROGRAM + self.u(self.PROGRAM + int(self.banks['tables'][name]['at'], 16) + 4 * i, 4) - 0x800C8000
    def script_at(self, i): return self._pointer('battle animation scripts', i)
    def frame_at(self, f): return self._pointer('battle animation frames', f)

    def text(self, i):
        if not hasattr(self, '_messages'): self._messages = self.disc.messages()
        return self.disc.text(self._messages[i])

    def names(self, kind):
        t = self.banks['names'][kind]; f = self.disc.file(t['file']); x = lambda s: int(s, 16)
        if 'at' in t:                                      # fixed records in the letters of the English cartridge, with a few signs of their own
            c = {int(k, 16): v for k, v in data('data/ff5_snes_rpge_charset.json')['codes'].items()}; c.update({0xA4: '-', 0xA5: '.', 0xAA: '+', 0xB0: '-'})
            return [''.join(c.get(v, '') for v in f[p:p + t['record']]).strip() for p in range(x(t['at']), x(t['at']) + t['record'] * t['count'], t['record'])]
        o = struct.unpack_from('<%dH' % (t['count'] + 1), f, x(t['pointers'])); a = x(t['text'])
        return [self.disc.text(bytes(0x63 if c == 0xFF else c for c in f[a + p:a + q] if c == 0xFF or c < 0xE3)).strip() if q > p else '' for p, q in zip(o, o[1:])]


def checks(d):
    out = {}; n = 0
    for f in PACKED:
        b = d.file(f); o, p = unpack(b); n += p == len(b) and len(o) == struct.unpack_from('<I', b)[0]
    out['packed programs, unpacked to their last byte'] = n, 4
    m = d.messages(); b = d.file('NAR/FF5_MESS.BIN'); rest = [b[0xC000 * k:0xC000 * k + 0xC000].split(b'\0', n)[n] for k, n in enumerate((1000, 1000, 160))]
    out['dialogue blocks: nothing after the last string'] = sum(not any(x) for x in rest), 3
    x = d.file('NAR/FF5_BINX.BIN'); out['the same strings in FF5_BINX.BIN'] = sum(x[a:a + len(b[0xC000 * k:0xC000 * k + 0xC000].rstrip(b'\0'))] == b[0xC000 * k:0xC000 * k + 0xC000].rstrip(b'\0') for k, a in enumerate((0xA60FC, 0xB1D80, 0xBD6BC))), 3
    n = 0; S = d.songs()
    for _n, v, s in S:
        _t, _r, e = d.seq(s); n += not any(s[e:]) and len(v.sizes) == v.count
    out['songs, zeros after the end event'] = n, len(S)
    n = d.song_numbers(); out['song numbers that lead to a song or a stream channel'] = sum(x < 55 if f == 'seq' else f in d.files and x < 8 for f, x in n), 72
    s = d.samples(); out['samples, whole blocks, ending inside their size'] = sum(len(b) % 16 == 0 and adpcm(b)[2] <= len(b) for _n, b in s), len(s)
    return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    A.add_argument('disc'); A.add_argument('--out'); A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true'); A.add_argument('--message', type=int)
    for k in ('programs', 'songs', 'samples'): A.add_argument('--' + k, action='store_true')
    A.add_argument('--image', metavar='FILE')
    A.add_argument('--stream', nargs=2, metavar=('FILE', 'CHANNEL'))
    a = A.parse_args(); d = Disc(a.disc)
    if a.image:
        with open(a.image, 'wb') as f: f.write(Anthology(a.disc).b[:0x200000])
    if a.check:
        for k, (x, n) in checks(d).items(): print('%-52s %d / %d' % (k, x, n))
    if a.message is not None: print(d.text(d.messages()[a.message]))
    if not (a.all or a.programs or a.songs or a.samples or a.stream): return
    if not a.out: sys.exit('--out DIR is needed')
    def put(kind, name, data):
        p = os.path.join(a.out, kind); os.makedirs(p, exist_ok=True); open(os.path.join(p, name), 'wb').write(data)
    if a.all or a.programs:
        for f in PACKED: put('programs', f.split('/')[1].replace('.BIN', '.img'), unpack(d.file(f))[0])
    if a.all or a.songs:
        for n, _v, s in d.songs(): put('songs', n + '.mid', d.midi(s))
    if a.all or a.samples:
        for n, b in d.samples():
            pcm, loop, _e = adpcm(b); put('samples', n + '.wav', wav(pcm, 44100 if n[0] == 'm' else 22050, 1, loop))
    if a.stream: put('streams', '%s_%s.wav' % (a.stream[0].split('/')[-1].split('.')[0], a.stream[1]), wav(d.stream(a.stream[0], int(a.stream[1])), 37800, 2))
    print('written to', a.out)


if __name__ == '__main__':
    main()
