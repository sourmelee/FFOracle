#!/usr/bin/env python3
"""Music and sounds of the six Pixel Remasters: what a game has, where a song starts again, and each as WAV. Page: docs/games/pr-engine.md.

  python3 -B tools/pr_sound.py GAME_FOLDER                               the list: file, number, length, title in the game's sound player, where it starts again
  python3 -B tools/pr_sound.py GAME_FOLDER --out DIR --only bgm_ff1_19   as WAV (files or titles that hold this text); the place where it starts again stands in the file
  python3 -B tools/pr_sound.py GAME_FOLDER --check                       every file read to its last byte, every frame's checksum, every song's length

The files are Square Enix's sound containers (``mabf`` music, ``sabf`` sounds) with one stream of CRI's HCA each. The game's sound library (sead.dll) keeps two tables that the tool reads from there and
does not hold itself: the window of the transform, and the 256 bytes that the music is laid over with. Standard library only, read-only; keep what it writes out of Git. A minute of music takes about four seconds."""
import argparse, array, cmath, functools, math, os, struct, sys, wave

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import pr_game  # noqa: E402

AUDIO = 'Assets/GameAssets/'; RATE, HCA = 44100, 7


def word(form, b, at): return struct.unpack_from('<' + form, b, at)[0]


def text(b, at): return b[at:b.index(b'\0', at)].decode('ascii')


# -- the container

class Stream:
    """One recording: ``rate``, ``channels``, ``samples``, ``loop`` (first and last sample that are played over and over, or None)."""

    def __init__(self, data, at):
        self.data, self.at = data, at; self.channels, self.codec = data[at + 4], data[at + 5]; self.rate = word('I', data, at + 8); first, last = struct.unpack_from('<2I', data, at + 12); self.loop = (first, last) if last else None
        extra, size = struct.unpack_from('<2I', data, at + 20); start = at + word('H', data, at + 2)                # a head of the container's own, the head of the HCA, the frames
        if self.codec != HCA: raise ValueError('codec %d is not read' % self.codec)
        self.first = start + extra; self.end = self.first + size; self.head = data[start + data[start + 1]:self.first]; self.masked = data[start] >= 1 and bool(data[start + 13]); self.code = Header(self.head); self.samples = self.code.samples

    def frames(self, library):
        b = self.data[self.first:self.end]
        if not self.masked: return b
        lay = library.mask; k = self.data[self.at + 28]; lay = (lay[k:] + lay[:k]) * (len(b) // 256 + 1); n = len(b)          # byte 28 of the entry says where in the 256 the laying begins
        return (int.from_bytes(b, 'little') ^ int.from_bytes(lay[:n], 'little')).to_bytes(n, 'little')


class Sound:
    """One file: ``name``, ``music`` or not, ``streams``; ``plays``: what is played when [(moment in milliseconds, stream, volume, the numbers of the track that are not read yet {kind: value})];
    ``way``: entry, exit, loop start and loop end of a song's one section; ``seconds``: how long a sound says it is."""

    def __init__(self, data):
        if data[:4] not in (b'mabf', b'sabf'): raise ValueError('neither mabf nor sabf')
        self.data = data; self.music = data[:4] == b'mabf'; self.bank = text(data, 16)
        if word('I', data, 12) != len(data): raise ValueError('the file says %d bytes and has %d' % (word('I', data, 12), len(data)))
        at = 16 + (data[9] + 16) // 16 * 16; self.parts = {data[at + 16 * k:at + 16 * k + 4].decode().strip(): word('I', data, at + 16 * k + 8) for k in range(data[8])}
        self.streams = [Stream(data, m) for m in self.rows('mtrl')]; self.end = self.streams[-1].end if self.streams else len(data); self.way = None; self.plays = [(0, 0, 1.0, {})] * bool(self.streams); self.seconds = 0.0
        entry = (self.rows('musc' if self.music else 'snd') or [None])[0]
        if self.music:
            size = word('H', data, entry + 2); self.name = text(data, entry + size); part = entry + word('I', data, entry + size + (data[entry + 0x48] + 16) // 16 * 16); self.way = struct.unpack_from('<4I', data, part + 8)
        else:
            self.name = text(data, entry + word('H', data, entry + 2)); self.seconds = word('f', data, entry + 0x24); self.plays = []; tracks = self.rows('trk'); self.lengths = []; self.last = 0.0
            for at in self.rows('seq'):                                                                          # they run side by side
                now = 0
                for kind, body in self.orders(at):
                    if kind == 3: now += word('I', data, body)
                    elif kind == 2:
                        self.last = max(self.last, now / 1000 + word('f', data, body + 8)); track = word('I', data, body)
                        if track >= len(tracks): continue                                                        # a sound that is only a name
                        t = tracks[track]; facts = {k: word('f', data, x) for k, x in self.orders(t)}; volume = facts.pop(3, 1.0); m = word('H', data, t + 4); self.lengths.append((m, word('f', data, body + 8)))
                        self.plays.append((now, m, volume, {k: v for k, v in facts.items() if k in (5, 6, 7, 8) and v != (k in (6, 7))}))
                    else: raise ValueError('an order %d is not read' % kind)

    def rows(self, part): at = self.parts[part]; return [at + word('I', self.data, at + 16 + 4 * k) for k in range(word('H', self.data, at + 4))]

    def orders(self, at):
        """The orders of a sequence or a track: (kind, where its numbers lie). Kind 1 ends."""
        at += word('H', self.data, at + 2)
        while self.data[at + 2] != 1: yield self.data[at + 2], at + self.data[at + 1]; at += self.data[at + 1] + self.data[at + 3]

    @property
    def plain(self): return len(self.plays) == 1 and self.plays[0][0] == 0 and self.plays[0][2] in (0.0, 1.0)     # nothing to mix

    @property
    def rate(self): return self.streams[0].rate

    @property
    def channels(self): return max(s.channels for s in self.streams)

    @property
    def loop(self): return self.streams[0].loop if self.streams and self.plain else None

    @property
    def samples(self): return max((now * self.rate // 1000 + self.streams[m].samples for now, m, _v, _f in self.plays), default=0)


class Library:
    """The two tables of the game's sound library."""

    def __init__(self, folder):
        self.path = next((os.path.join(r, f) for r, _d, fs in os.walk(folder) for f in fs if f in ('sead.dll', 'libsead.so')), None)
        if self.path is None: raise FileNotFoundError('sead.dll')

    @functools.cached_property
    def data(self):
        with open(self.path, 'rb') as f: return f.read()

    @functools.cached_property
    def window(self):
        """128 numbers whose squares add up to 1 from both ends, the second half negative; they begin near 0.00069."""
        at = -4
        while True:
            at = self.data.index(struct.pack('<f', 0.0006905337795615196), at + 4); w = struct.unpack_from('<128f', self.data, at)
            if all(abs(w[k] ** 2 + w[127 - k] ** 2 - 1) < 1e-5 for k in range(64)): return w

    @functools.cached_property
    def mask(self):
        at = self.data.index(bytes.fromhex('3a323232037e12f7')); return self.data[at:at + 256]


# -- HCA 2.0

class Header:
    def __init__(self, b):
        if b[:4] != b'HCA\0': raise ValueError('no HCA')
        big = lambda form, at: struct.unpack_from('>' + form, b, at)[0]
        if big('H', 4) != 0x200: raise ValueError('HCA %x is not read' % big('H', 4))
        self.size = big('H', 6); at = 8; self.loop = None; self.cipher = 0
        if checksum(b[:self.size]): raise ValueError('the checksum of the head is wrong')
        while at < self.size - 2:
            tag = bytes(x & 0x7F for x in b[at:at + 4]); at += 4
            if tag == b'fmt\0': v = big('I', at); self.channels, self.rate, self.frames, self.before, self.after = v >> 24, v & 0xFFFFFF, big('I', at + 4), big('H', at + 8), big('H', at + 10); at += 12
            elif tag == b'comp': self.frame = big('H', at); self.least, self.most, self.tracks, self.config, self.total, self.base, self.stereo, self.group = b[at + 2:at + 10]; at += 12
            elif tag == b'loop': self.loop = struct.unpack_from('>IIHH', b, at); at += 12
            elif tag == b'ciph': self.cipher = big('H', at); at += 2
            elif tag == b'rva\0': at += 4
            elif tag == b'pad\0': break
            else: raise ValueError('a part %r is not read' % tag)
        if self.cipher: raise ValueError('the stream is enciphered (%d)' % self.cipher)
        if self.stereo: raise ValueError('joint stereo is not read (no file of the six games has it)')
        self.samples = 1024 * self.frames - self.before - self.after; self.high = -(-(self.total - self.base) // self.group) if self.group else 0


CRC = []
for _k in range(256):
    _v = _k << 8
    for _ in range(8): _v = (_v << 1 ^ 0x8005) & 0xFFFF if _v & 0x8000 else _v << 1
    CRC.append(_v)


def checksum(b):
    v = 0
    for x in b: v = (v << 8 & 0xFFFF) ^ CRC[v >> 8 ^ x]
    return v


FINE = [14] * 6 + [13] * 6 + [12] * 6 + [11] * 6 + [10] * 7 + [9] * 6 + [8] * 6 + [7, 6, 6, 5, 4, 4, 4, 3, 3, 3, 2, 2, 2, 2] + [1] * 9                     # how finely a line is written, by how far it stands above the noise
BITS = (0, 2, 3, 3, 4, 4, 4, 4, 5, 6, 7, 8, 9, 10, 11, 12)
SCALE = [math.sqrt(128) * 2 ** ((k - 63) * 53 / 128) for k in range(64)]
STEP = [1.0] + [2 / (2 * k + 1) for k in range(1, 8)] + [2 / (2 ** k - 1) for k in range(5, 13)]
LIFT = [0.0] + [2 ** ((k - 63) * 53 / 128) for k in range(1, 127)] + [0.0]


def codes(most):
    """The words of a line that goes from -most to most: {word: (value, bits)} for words of the full length. The small values have the shorter words."""
    n = BITS[most]; short = (1 << n) - (2 * most + 1); out = []; k = 0; order = [0] + [s * v for v in range(1, most + 1) for s in (1, -1)]
    for v in order:
        if len(out) >= 1 << n: break
        long = k >= short; out += [(v, n if long else n - 1)] * (1 if long else 2); k += 1
    return out


WORDS = [[(0, 0)]] + [codes(k) for k in range(1, 8)]


class Decoder:
    def __init__(self, head, library):
        self.h = head; self.window = library.window; self.old = [[0.0] * 128 for _ in range(head.channels)]

    def frame(self, b):
        """The samples of one frame: for each channel 1,024 numbers from about -1 to 1."""
        h = self.h
        if checksum(b): raise ValueError('the checksum of a frame is wrong')
        v = int.from_bytes(b, 'big'); left = 8 * len(b)

        def read(n):
            nonlocal left
            left -= n; return v >> left & (1 << n) - 1
        if read(16) != 0xFFFF: raise ValueError('a frame does not begin with FFFF')
        noise = (read(9) << 8) - read(7); channels = []
        for _ in range(h.channels):
            count = h.base; how = read(3); scale = [0] * 128
            if how >= 6: scale[:count] = [read(6) for _ in range(count)]
            elif how:
                last = (1 << how) - 1; now = scale[0] = read(6)
                for k in range(1, count): d = read(how); now = read(6) if d == last else now + d - (last >> 1); scale[k] = now
            if h.high: scale[128 - h.high:] = [read(6) for _ in range(h.high)]
            fine = []
            for k in range(count):
                s = scale[k]
                if not s: fine.append(0); continue
                at = (noise + k >> 8) + 1 - (5 * s >> 1); fine.append(max(h.least, min(h.most, 15 if at < 0 else FINE[at] if at < len(FINE) else 0)))
            channels.append((scale, fine, [SCALE[s] * STEP[f] for s, f in zip(scale, fine)], []))
        for _ in range(8):
            for _scale, fine, gain, out in channels:
                row = []
                for f, g in zip(fine, gain):
                    if not f: row.append(0.0); continue
                    n = BITS[f]
                    if f < 8: left -= n; value, used = WORDS[f][v >> left & (1 << n) - 1]; left += n - used; row.append(value * g); continue
                    left -= n; w = v >> left & (1 << n) - 1; m = w >> 1
                    if not m: left += 1
                    row.append((-m if w & 1 else m) * g)
                out.append(row + [0.0] * (128 - len(row)))
        if h.group:                                                                      # the high lines are the low ones once more, folded over at the border
            for scale, _fine, _gain, rows in channels:
                for row in rows:
                    low = h.base - 1; high = h.base
                    for lift in scale[128 - h.high:]:
                        for _ in range(h.group):
                            if high >= h.total or low < 0: break
                            row[high] = LIFT[max(lift - scale[low] + 63, 0)] * row[low]; high += 1; low -= 1
                    row[high - 1] = 0.0
        return [self.waves(c, x[3]) for c, x in enumerate(channels)]

    def waves(self, c, rows):
        w, old, out = self.window, self.old[c], []
        for row in rows:
            t = turned(row); out += [w[k] * t[k + 64] + old[k] for k in range(64)]; out += [w[k + 64] * t[127 - k] - old[k + 64] for k in range(64)]
            old = [w[127 - k] * t[63 - k] for k in range(64)] + [w[63 - k] * t[k] for k in range(64)]
        self.old[c] = old; return out


TURN = [cmath.exp(-1j * math.pi * (8 * k + 1) / 1024) for k in range(64)]
ROUND = [[cmath.exp(-2j * math.pi * k / n) for k in range(n // 2)] for n in (2, 4, 8, 16, 32, 64)]
SWAP = [int('{:06b}'.format(k)[::-1], 2) for k in range(64)]


def turned(x):
    """The transform of 128 lines (DCT-IV) by way of 64 pairs."""
    z = [complex(x[2 * k], x[127 - 2 * k]) * TURN[k] for k in range(64)]; z = [z[k] for k in SWAP]; n = 2
    for turn in ROUND:
        half = n >> 1
        for at in range(0, 64, n):
            for k in range(half): a = z[at + k]; b = z[at + k + half] * turn[k]; z[at + k] = a + b; z[at + k + half] = a - b
        n <<= 1
    out = [0.0] * 128
    for k in range(64): y = z[k] * TURN[k]; out[2 * k] = y.real / 8; out[127 - 2 * k] = -y.imag / 8
    return out


def recording(stream, library, tell=None):
    """One stream as whole numbers of 16 bits: for each channel its samples."""
    h = stream.code; d = Decoder(h, library); b = stream.frames(library); out = [array.array('h') for _ in range(h.channels)]
    if len(b) < h.frames * h.frame: raise ValueError('%d bytes for %d frames of %d' % (len(b), h.frames, h.frame))
    for k in range(h.frames):
        for row, wave_ in zip(out, d.frame(b[k * h.frame:(k + 1) * h.frame])): row.extend(max(-32768, min(32767, round(x * 32767))) for x in wave_)
        if tell and k % 200 == 199: tell(k + 1, h.frames)
    return [row[h.before:h.before + h.samples] for row in out]


def samples(sound, library, tell=None):
    """The whole sound as whole numbers of 16 bits, channel after channel for each moment, put together as its sequences say. A track that begins silent (volume 0: the game brings it in) is heard in full."""
    parts = [recording(s, library, tell) for s in sound.streams]; n = sound.channels
    if sound.plain: rows = parts[sound.plays[0][1]]
    else:
        rows = [[0.0] * sound.samples for _ in range(n)]
        for now, m, volume, _facts in sound.plays:
            at = now * sound.rate // 1000
            for c in range(n):
                row = rows[c]
                for k, x in enumerate(parts[m][c % len(parts[m])], at): row[k] += x * (volume or 1.0)
        rows = [array.array('h', (max(-32768, min(32767, round(x))) for x in row)) for row in rows]
    if len(rows) == 1: return rows[0]
    both = array.array('h', bytes(2 * n * len(rows[0])))
    for c, row in enumerate(rows): both[c::n] = row
    return both


def wav(path, sound, data):
    """A WAV; where a song starts again stands in a ``smpl`` part, as players and editors read it."""
    with wave.open(path, 'wb') as f: f.setnchannels(sound.channels); f.setsampwidth(2); f.setframerate(sound.rate); f.writeframes(data.tobytes() if sys.byteorder == 'little' else array.array('h', data).byteswap() or data.tobytes())
    if sound.loop:
        with open(path, 'r+b') as f:
            f.seek(0, 2); body = struct.pack('<9I6I', 0, 0, 1000000000 // sound.rate, 60, 0, 0, 0, 1, 0, 0, 0, *sound.loop, 0, 0); f.write(b'smpl' + struct.pack('<I', len(body)) + body); n = f.tell(); f.seek(4); f.write(struct.pack('<I', n - 8))


# -- a game

def sounds(g):
    """{path: name of the file without its endings}, music first."""
    return {p: os.path.basename(p).split('.')[0] for end in ('.mab.bytes', '.sab.bytes') for p in g.under(AUDIO, end)}


def titles(g, lang='en'):
    """{name of a file: what the game's own sound player calls the song}, the older recordings (``_original``) by their own lines."""
    files = {r['id']: r['asset_name'].split('.')[0].lower() for r in g.table('bgm_asset').rows}; out = {}
    for r in g.table('sound_player_list').rows:
        if r['bgm_asset_id'] in files: out[files[r['bgm_asset_id']] + '_original' * str(r['message_id']).upper().endswith('_ORIGINAL')] = g.text(r['message_id'], lang)
    return out


def numbers(g):
    """{name of a file: its numbers in ``bgm_asset`` (songs) or ``se_asset`` (sounds)}: with these the scripts and tables ask for it."""
    out = {}
    for t in ('bgm_asset', 'se_asset'):
        for r in g.table(t).rows: out.setdefault(r['asset_name'].split('.')[0].lower(), []).append(r['id'])
    return out


def length(s): return '%d:%04.1f' % divmod(s.samples / s.rate, 60)


SHORT = 'ff6_se718_bushifang_01'                                         # says 1.399 s, its recording has 0.244 s, in every game that brings it along


def check(g, library, only=''):
    """[(what, whether it holds, what was found)]: every file that is there."""
    n = frames = songs = loops = masked = missing = pieces = 0; bad = []; short = 0
    for path in sounds(g):
        if only not in path: continue
        try: b = g.raw(path)
        except FileNotFoundError: missing += 1; continue
        s = Sound(b); n += 1; songs += s.music; pieces += len(s.streams); loops += bool(s.loop); good = s.end <= len(b) and not any(b[s.end:]) and (s.music or abs(s.last - s.seconds) < 0.0011)
        if not all(abs(s.streams[m].samples / s.streams[m].rate - x) < 0.0011 for m, x in getattr(s, 'lengths', ())): short += 1; good = good and s.name == SHORT
        for t in s.streams:
            h = t.code; stream = t.frames(library); masked += t.masked; good = good and len(stream) == h.frames * h.frame and h.rate == t.rate and h.channels == t.channels and (t.loop is None or t.samples == t.loop[1] + 1)
            for k in range(h.frames): frame = stream[k * h.frame:(k + 1) * h.frame]; frames += 1; good = good and frame[:2] == b'\xff\xff' and not checksum(frame)
        if not good: bad.append(s.name or path)
    return [('every file read to its last byte, every frame begins with FFFF and has the right checksum, a song that starts again ends one sample behind the last that is played over, a sound is as long as it says', not bad and n > 0,
             '%d files (%d songs), %d recordings (%d laid over, %d start again), %d frames; %d files are not in the folder%s' % (n, songs, pieces, masked, loops, frames, missing, '; %s is shorter than it says' % SHORT * bool(short) + ('; not good: %d, ' % len(bad) + ', '.join(bad[:5]) if bad else '')))]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument('game'); a.add_argument('--out'); a.add_argument('--only', default=''); a.add_argument('--check', action='store_true'); q = a.parse_args()
    g = pr_game.Game(q.game); library = Library(q.game)
    if q.check:
        found = check(g, library, q.only)
        for what, holds, seen in found: print('PASS ' if holds else 'FAIL ', what, '|', seen)
        return 0 if all(x[1] for x in found) else 1
    called, number = titles(g), numbers(g)
    for path, name in sounds(g).items():
        title = called.get(name.lower(), '')
        if q.only.lower() not in path.lower() and q.only.lower() not in title.lower(): continue
        try: s = Sound(g.raw(path))
        except FileNotFoundError: print('%-44s not in this folder' % name); continue
        if not s.streams: print('%-44s a name without a recording' % name); continue
        print('%-44s %-9s %8s  %s%s%s%s' % (name, ', '.join(map(str, number.get(name.lower(), ()))), length(s), 'stereo' if s.channels == 2 else 'mono  ' if s.channels == 1 else '%d channels' % s.channels, '  ' * bool(title) + title, '' if s.plain else '  %d times, from %s s' % (len(s.plays), ', '.join('%.2f' % (x[0] / 1000) for x in s.plays)), '  again from %.2f s to %.2f s' % tuple(x / s.rate for x in s.loop) if s.loop else ''))
        if q.out: os.makedirs(q.out, exist_ok=True); wav(os.path.join(q.out, name + '.wav'), s, samples(s, library))
    return 0


if __name__ == '__main__':
    try: sys.exit(main())
    except BrokenPipeError: sys.exit(0)
