#!/usr/bin/env python3
"""Songs, sounds and waves of Final Fantasy on PlayStation (Origins, USA), in the library's own forms SEQ and VAB.

  python3 -B tools/ff1_psx_sound.py DISC.chd --check
  python3 -B tools/ff1_psx_sound.py DISC.chd --out DIR            # songs and sounds as MIDI, waves as WAV

Song numbers are those of the WonderSwan Color. A SEQ is a MIDI file in all but its head and its tempo; its loops (controller 99 with 20
and 30) become markers. DIR must stay outside Git. Places: data/ff1_psx.json; evidence: docs/games/ff1-psx.md. Standard library only."""
import argparse, os, struct, sys

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff1_psx
from ff1_psx import BOOK

SOUND = BOOK['sound']; FILTERS = ((0, 0), (60, 0), (115, -52), (98, -55), (122, -60))


def number(b, p):
    """(value, place behind it) of a length in groups of seven bits."""
    v = 0
    while True:
        c = b[p]; p += 1; v = v << 7 | c & 127
        if not c & 128: return v, p


def sequence(b, p):
    """((ticks a quarter, microseconds a quarter, beats, their value), [(ticks since the last one, kind, bytes)], place behind it) of a SEQ."""
    if b[p:p + 4] != b'pQES' or struct.unpack_from('>I', b, p + 4)[0] != 1: raise ValueError('no SEQ at %X' % p)
    head = struct.unpack_from('>H', b, p + 8)[0], int.from_bytes(b[p + 10:p + 13], 'big'), b[p + 13], b[p + 14]; p += 15; out = []; state = 0
    while True:
        wait, p = number(b, p)
        if b[p] & 128: state = b[p]; p += 1
        if state == 0xFF:
            kind = b[p]; p += 1
            if kind == 0x2F: return head, out + [(wait, 'end', b'')], p + (b[p] == 0)
            if kind != 0x51: raise ValueError('event FF %02X at %X' % (kind, p))
            out.append((wait, 'tempo', b[p:p + 3])); p += 3
        elif state >> 4 in (8, 9, 10, 11, 14): out.append((wait, state, b[p:p + 2])); p += 2
        elif state >> 4 in (12, 13): out.append((wait, state, b[p:p + 1])); p += 1
        else: raise ValueError('event %02X at %X' % (state, p))


def midi(b, p, title=''):
    """A MIDI file of the SEQ at ``p``."""
    (ticks, tempo, beats, value), events, _ = sequence(b, p); out = bytearray(); late = 0
    def put(wait, data):
        n = [wait & 127]; wait >>= 7
        while wait: n.append(wait & 127 | 128); wait >>= 7
        out.extend(reversed(n)); out.extend(data)
    if title: put(0, b'\xff\x03' + bytes([len(title)]) + title.encode('ascii', 'replace'))
    put(0, b'\xff\x51\x03' + tempo.to_bytes(3, 'big')); put(0, bytes([0xFF, 0x58, 4, beats, value, 24, 8])); loop = False
    for wait, kind, data in events:
        late += wait
        if kind == 'end': put(late, b'\xff\x2f\x00')
        elif kind == 'tempo': put(late, b'\xff\x51\x03' + data)
        elif kind >> 4 == 11 and data[0] == 99 and data[1] in (20, 30): name = b'loopStart' if data[1] == 20 else b'loopEnd'; put(late, b'\xff\x06' + bytes([len(name)]) + name); loop = True
        elif kind >> 4 == 11 and data[0] == 6 and loop: loop = False; continue            # how often a loop runs: 127 for ever
        else: put(late, bytes([kind]) + data)
        late = 0
    return b'MThd' + struct.pack('>IHHH', 6, 0, 1, ticks) + b'MTrk' + struct.pack('>I', len(out)) + bytes(out)


def bank(b, p):
    """(programs, [(program, tone fields)], [(place from the start of the waves, length)], length of the head) of the VAB head at ``p``."""
    if b[p:p + 4] != b'pBAV': raise ValueError('no VAB at %X' % p)
    programs, tones, waves = struct.unpack_from('<3H', b, p + 18); head = 32 + 128 * 16 + 512 * programs + 512; T = []
    for k in range(16 * programs):
        q = p + 32 + 2048 + 32 * k
        prior, mode, volume, pan, centre, shift, low, high = b[q:q + 8]; a1, a2, owner, wave = struct.unpack_from('<HHhh', b, q + 16)
        if wave and k % 16 < b[p + 32 + 16 * owner if 0 <= owner < 128 else p + 32]: T.append((owner, {'wave': wave, 'volume': volume, 'pan': pan, 'centre': centre, 'fine': shift, 'low': low, 'high': high, 'envelope': (a1, a2)}))
    sizes = [8 * v for v in struct.unpack_from('<256H', b, p + head - 512)][1:waves + 1]; at = 0; W = []
    for n in sizes: W.append((at, n)); at += n
    return programs, T, W, head


def wave(b):
    """(samples, first of the loop or None) of the sound chip's blocks of sixteen bytes."""
    a = c = 0; out = []; loop = None
    for p in range(0, len(b) - 15, 16):
        shift, flags = b[p] & 15, b[p + 1]; f0, f1 = FILTERS[min(b[p] >> 4, 4)]
        if flags & 4 and loop is None: loop = len(out)
        for v in b[p + 2:p + 16]:
            for n in (v & 15, v >> 4):
                s = ((n - 16 if n > 7 else n) << 12 >> shift if shift <= 12 else 0) + (a * f0 + c * f1 + 32 >> 6); s = max(-32768, min(32767, s)); c = a; a = s; out.append(s)
        if flags & 1: break
    return out, loop


def wav(samples, rate=44100, loop=None):
    data = struct.pack('<%dh' % len(samples), *samples); smpl = b'' if loop is None else b'smpl' + struct.pack('<15I', 60, 0, 0, 1000000000 // rate, 60, 0, 0, 0, 1, 0, 0, 0, loop, max(loop, len(samples) - 1), 0)[:64] + struct.pack('<I', 0)
    body = b'WAVEfmt ' + struct.pack('<IHHIIHH', 16, 1, 1, rate, 2 * rate, 2, 16) + smpl + b'data' + struct.pack('<I', len(data)) + data; return b'RIFF' + struct.pack('<I', len(body)) + body


class Sound:
    def __init__(self, disc):
        self.disc = disc; self.b = disc.b; self._banks = {}

    def banks(self):
        """[(length of the head, of the waves, of the songs, sectors)]"""
        p = self.disc.at(SOUND['banks']); return [struct.unpack_from('<4I', self.b, p + 16 * i) for i in range(SOUND['bank_count'])]

    def bank(self, k):
        """The bytes of bank ``k``: its head, its waves, its songs."""
        if k not in self._banks: self._banks.clear(); self._banks[k] = self.disc.files.read(SOUND['file'], 2048 * (SOUND['first'] + SOUND['step'] * k), 2048 * self.banks()[k][3])
        return self._banks[k]

    def song(self, n):
        """(bank, place of its SEQ in the bank, volume), None for a number without a song."""
        p = self.disc.at(SOUND['songs']) + 12 * n; way, _, k, offset, volume, _ = struct.unpack_from('<hhhHHH', self.b, p)
        if n < 2 or not volume: return None
        h, w, s, _ = self.banks()[k]; return k, h + w + offset, volume

    def song_numbers(self): return [n for n in range(SOUND['song_count']) if self.song(n)]

    def midi(self, n): k, p, _ = self.song(n); return midi(self.bank(k), p, 'song %d' % n)

    def effects(self):
        """{number of a sound: place of its SEQ in the program}"""
        at, count = SOUND['effects']; p = self.disc.at(at); return {i: self.disc.link(p + 4 * i) for i in range(count) if self.disc.u4(p + 4 * i)}

    def effect_midi(self, i): return midi(self.b, self.effects()[i], 'sound %d' % i)

    def waves(self, k):
        """[bytes] of the waves of bank ``k``, -1 for the bank of the sounds."""
        if k < 0: _, _, W, _ = bank(self.b, self.disc.at(SOUND['effect_bank'])); raw = self.disc.files.read(SOUND['file'], 0, 2048 * SOUND['first'])
        else: b = self.bank(k); _, _, W, h = bank(b, 0); raw = b[h:]
        return [raw[p:p + n] for p, n in W]


def checks(s):
    out = []; good = songs = 0; ends = set()
    for k, (h, w, n, sectors) in enumerate(s.banks()):
        b = s.bank(k); _, _, W, head = bank(b, 0); p = h + w; count = 0
        while b[p:p + 4] == b'pQES': _, _, q = sequence(b, p); ends.add((k, p)); p = q; count += 1
        good += head == h and sum(x for _, x in W) == w and p - (h + w + n) in (0, 3) and not any(b[p:]); songs += count
    out.append(('banks whose head, waves and songs fill the lengths of the table (bank 20 is three bytes longer)', good, len(s.banks())))
    named = [s.song(n) for n in s.song_numbers()]; out.append(('songs of the table that begin a SEQ', sum((k, p) in ends for k, p, _ in named), len(named))); out.append(('SEQ of the banks that a number names', len({(k, p) for k, p, _ in named}), songs))
    E = s.effects(); out.append(('sounds whose SEQ ends', sum(sequence(s.b, p)[1][-1][1] == 'end' for p in E.values()), len(E)))
    n = m = 0
    for k in range(-1, len(s.banks())):
        for w in s.waves(k): n += 1; m += len(w) % 16 == 0 and any(w[p + 1] & 1 for p in range(0, len(w), 16))
    out.append(('waves with a last block', m, n)); return out


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('disc'); p.add_argument('--check', action='store_true'); p.add_argument('--out')
    a = p.parse_args(); s = Sound(ff1_psx.Disc(a.disc))
    if a.check:
        for what, x, y in checks(s): print('%-66s %d of %d' % (what, x, y))
    if a.out:
        def save(name, data): path = os.path.join(a.out, name); os.makedirs(os.path.dirname(path), exist_ok=True); open(path, 'wb').write(data)
        for n in s.song_numbers(): save('songs/song%03d.mid' % n, s.midi(n))
        for i in s.effects(): save('sounds/sound%03d.mid' % i, s.effect_midi(i))
        for k in range(-1, len(s.banks())):
            for i, w in enumerate(s.waves(k)): v, loop = wave(w); save('waves/%s_%02d.wav' % ('sounds' if k < 0 else 'bank%02d' % k, i), wav(v, loop=loop))


if __name__ == '__main__': main()
