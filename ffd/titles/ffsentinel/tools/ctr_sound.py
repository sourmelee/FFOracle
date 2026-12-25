"""Streams (.bcstm) and waves (CWAV, also those inside a .bcsar) of the Nintendo 3DS as WAV.

    python3 tools/ctr_sound.py 3DS_IMAGE --list
    python3 tools/ctr_sound.py 3DS_IMAGE --out local/sound [--songs] [--waves] [--only bgm01]

Both files keep a table of references (u16 kind, u16 0, u32 where, counted from the start of the table). Sound is DSP-ADPCM: eight bytes hold fourteen steps, the
first byte which two of sixteen weights (each s16 of 2048) go with the last two values and how far a step is moved left; or 16 or 8 bits as they are. A stream has
blocks of 0x2000 bytes for each channel in turn. Read-only; standard library only."""
import argparse, io, os, struct, sys, wave
from array import array

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ctr

SIGNED = [n - 16 * (n > 7) for n in range(16)]


def dsp(b, weights, count, before=(0, 0)):
    """``count`` values of DSP-ADPCM as an array of 16 bits."""
    out = array('h'); add = out.append; one, two = before; pairs = [(weights[2 * k], weights[2 * k + 1]) for k in range(8)]; nibbles = [(SIGNED[c >> 4], SIGNED[c & 15]) for c in range(256)]
    for p in range(0, len(b) - 1, 8):
        h = b[p]; w1, w2 = pairs[h >> 4 & 7]; up = 1 << (h & 15) + 11
        for c in b[p + 1:p + 8]:
            for n in nibbles[c]:
                v = n * up + 1024 + w1 * one + w2 * two >> 11
                if not -32768 <= v <= 32767: v = 32767 if v > 0 else -32768
                add(v); two = one; one = v
    del out[count:]; return out


class Sound:
    """One CSTM or CWAV: ``rate``, ``channels``, ``frames``, ``loop`` (first frame that comes again, or None), ``kind`` (0 8 bits, 1 16 bits, 2 DSP-ADPCM)."""
    def __init__(self, b):
        self.b = b; self.magic = b[:4]
        if self.magic not in (b'CSTM', b'CWAV') or b[4:6] != b'\xff\xfe': raise ValueError('not a CSTM or CWAV')
        parts = {}
        for k in range(struct.unpack_from('<H', b, 16)[0]): kind, _, at, size = struct.unpack_from('<2H2I', b, 20 + 12 * k); parts[kind] = at, size
        self.parts = parts; info, data = parts[0x7000 if self.magic == b'CWAV' else 0x4000], parts[0x7001 if self.magic == b'CWAV' else 0x4002]; at = info[0] + 8; self.data = data[0] + 8
        if self.magic == b'CWAV':
            self.kind, again, self.rate, first, self.frames = struct.unpack_from('<2BxxIII', b, at); self.table = at + 20; self.block = None
        else:
            here = at + struct.unpack_from('<I', b, at + 4)[0]; self.kind, again, _n, _, self.rate, first, self.frames, self.blocks, self.block, _steps, self.last, _s, self.last_whole = struct.unpack_from('<4B9I', b, here)[:13]
            self.data += struct.unpack_from('<I', b, here + 0x34)[0]; self.table = at + struct.unpack_from('<I', b, at + 20)[0]
        self.channels, = struct.unpack_from('<I', b, self.table); self.loop = first if again else None

    def channel(self, c):
        """The values of one channel."""
        b = self.b; at = self.table + struct.unpack_from('<I', b, self.table + 8 + 8 * c)[0]
        if self.block is None: p = self.data + struct.unpack_from('<I', b, at + 4)[0]; more = at + struct.unpack_from('<I', b, at + 12)[0]; raw = b[p:p + self.size()]
        else:
            more = at + struct.unpack_from('<I', b, at + 4)[0]; n = self.channels; whole = self.block * n; raw = b''.join(b[p:p + self.block] for k in range(self.blocks - 1) for p in [self.data + whole * k + self.block * c])
            p = self.data + whole * (self.blocks - 1) + self.last_whole * c; raw += b[p:p + self.last]
        if self.kind == 2: weights = struct.unpack_from('<16h', b, more); return dsp(raw, weights, self.frames, struct.unpack_from('<2h', b, more + 34))
        if self.kind == 1: return array('h', raw[:2 * self.frames])
        if self.kind == 0: return array('h', ((v - 256 * (v > 127)) << 8 for v in raw[:self.frames]))
        raise ValueError('kind of sound %d' % self.kind)

    def seen(self, found):
        """(mean difference, mean size) of the two values that a stream says to stand before each block, as they were before they were packed, against ``found``, its channels."""
        at = self.parts[0x4001][0] + 8; n = self.channels; steps = self.block // 8 * 14; off = loud = 0
        for k in range(1, self.blocks):
            for c in range(n):
                for i, v in enumerate(struct.unpack_from('<2h', self.b, at + 4 * (n * k + c))): off += abs(v - found[c][steps * k - 1 - i]); loud += abs(v)
        many = max(1, 2 * n * (self.blocks - 1)); return off / many, loud / many

    def size(self): return -(-self.frames // 14) * 8 if self.kind == 2 else self.frames * (1 + self.kind)

    def wav(self):
        found = [self.channel(c) for c in range(self.channels)]; out = array('h', bytes(2 * self.channels * self.frames))
        for c, v in enumerate(found): out[c::self.channels] = v
        to = io.BytesIO()
        with wave.open(to, 'wb') as w: w.setnchannels(self.channels); w.setsampwidth(2); w.setframerate(self.rate); w.writeframes(out.tobytes())
        return to.getvalue()


def waves(b):
    """[bytes] of every CWAV inside of an archive of sounds."""
    out = []; p = b.find(b'CWAV\xff\xfe')
    while p >= 0:
        size, = struct.unpack_from('<I', b, p + 12); out.append(b[p:p + size]); p = b.find(b'CWAV\xff\xfe', p + max(size, 4))
    return out


def songs(c):
    """{name: (place, size)} of the streams of an image."""
    return {n.rsplit('/', 1)[-1].split('.')[0]: at for n, at in c.files.items() if n.lower().endswith('.bcstm') and 'dummy' not in n.lower()}


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('image'); p.add_argument('--list', action='store_true'); p.add_argument('--out'); p.add_argument('--songs', action='store_true')
    p.add_argument('--waves', action='store_true'); p.add_argument('--only', default=''); a = p.parse_args(); c = ctr.Ctr(a.image)
    def save(name, s):
        os.makedirs(a.out, exist_ok=True)
        with open(os.path.join(a.out, name + '.wav'), 'wb') as f: f.write(s.wav())
    if a.list or a.songs:
        for n, at in sorted(songs(c).items()):
            if a.only not in n: continue
            s = Sound(c.read(*at)); print('%-10s %d Hz, %d channels, %d:%02d%s' % (n, s.rate, s.channels, *divmod(s.frames // s.rate, 60), '' if s.loop is None else ', again from %.1f s' % (s.loop / s.rate)))
            if a.songs and a.out: save(n, s)
    if a.list or a.waves:
        for n, at in c.files.items():
            if not n.lower().endswith('.bcsar'): continue
            for i, b in enumerate(waves(c.read(*at))):
                s = Sound(b)
                if a.list: print('wave%04d   %d Hz, %d channels, %.2f s, kind %d' % (i, s.rate, s.channels, s.frames / s.rate, s.kind))
                if a.waves and a.out: save('wave%04d' % i, s)


if __name__ == '__main__': main()
