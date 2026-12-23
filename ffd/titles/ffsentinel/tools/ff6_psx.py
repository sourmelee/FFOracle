#!/usr/bin/env python3
"""Final Fantasy VI on PlayStation (Final Fantasy Anthology, USA): the disc read as a cartridge, its text, songs, samples, streams.

  python3 -B tools/ff6_psx.py DISC.chd --check
  python3 -B tools/ff6_psx.py DISC.chd --dialogue 1234             # one dialogue of the 3,084
  python3 -B tools/ff6_psx.py DISC.chd --image FILE                # the data banks put back at their SNES offsets
  python3 -B tools/ff6_psx.py DISC.chd --out DIR --all             # programs, songs, effects, samples (streams on request)
  python3 -B tools/ff6_psx.py DISC.chd --out DIR --stream STR/F6XBG00.STR 0

Songs and effects are written as MIDI, samples and streams as WAV, programs as plain images (load address 0x800C8000).
The disc is only read. Keep DIR out of Git: the output is the game's own code, text and music.
Formats and evidence: docs/games/ff6-psx.md.
"""
import argparse, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from ff5_psx import Disc, adpcm, unpack, wav
from ff5_snes_media import midi
from ff6_rom import KINDS, LISTS, SMALL, Rom, data
from ff6_snes_media import Media

SLICE = 0x800C8000                                         # every program is unpacked to this address
PROGRAMS = ('BTL/BATTLE.PAC', 'NAR/NARITA.PAC', 'OGA/OGATA.PAC', 'HAR/HARATA.PAC', 'HAR/DEMO.PAC', 'HAR/END.PAC', 'DEODIR/DEO.PAC', 'OMAKEDIR/OMAKE.PAC')
SLOT, SONGS, EFFECTS, NUMBERS = 0x7000, 88, 264, 269        # song slots of SOUND/FF6BGM.BIN; song numbers; effect scripts; effect numbers
OWN = ('FF6BG53', 'FF6BG54')                                  # songs 0x53 and 0x54
EFFECT_AT, SONG_TABLE, EFFECT_TABLE = 0x2C28C, 0x2C6B0, 0x2C810   # SLUS_009.00: 0x80063A8C, 0x80063EB0, 0x80064010


def planar(px, depth):
    """A tile of 32 bytes, two dots a byte, low half first, in the bit planes of the SNES."""
    out = bytearray(8 * depth)
    for y in range(8):
        for x in range(8):
            v = px[4 * y + (x >> 1)] >> 4 * (x & 1) & 15
            for k in range(depth): out[(2 * y + (k & 1) + 16 * (k >> 1)) if k < 2 or depth == 4 else 16 + y] |= (v >> k & 1) << 7 - x
    return bytes(out)


class Anthology(Media):
    """The disc's copies of the data banks at the offsets of the Japanese cartridge (data/ff6_psx_banks.json), so that every table,
    map, script and picture reader works on the disc's own bytes. ``have`` marks what the disc holds. Names and texts are the disc's."""
    def __init__(self, path):
        self.disc = d = Disc(path); self.banks = m = data('data/ff6_psx_banks.json'); x = self.x = lambda s: int(s, 16)
        b = self.image = bytearray(0x300000); have = bytearray(0x300000); self.files = {}
        def put(at, s): b[at:at + len(s)] = s; have[at:at + len(s)] = b'\1' * len(s)
        for at, n, p, size in m['pieces']: put(x(at), self.get(n)[x(p):x(p) + x(size)])
        t = m['tables']['sprites']; f = self.get(t['tiles_file']); g = self.get(t['file'])
        for at, p, n in t['tiles']: put(x(at), b''.join(planar(f[q:q + 32], 4) for q in range(x(p), x(p) + 32 * n, 32)))
        low = struct.unpack_from('<165I', g, x(t['addresses'])); high = struct.unpack_from('<165I', g, x(t['attributes']))
        put(0xD024, b''.join(struct.pack('<H', a - x(t['base']) & 0xFFFF) for a in low))
        put(0xD16E, b''.join(struct.pack('<H', h & 0xFF00 | (a - x(t['base'])) >> 16 & 0x3F | 0xC0) for a, h in zip(low, high)))
        t = m['tables']['tile animation']; f = self.get(t['file']); at = struct.unpack_from('<20I', f, x(t['pointers'])); start = x(t['records'])
        put(0x9134, f[start:x(t['pointers'])]); low = struct.unpack_from('<7I', f, x(t['layer 3 pointers']))
        put(0x96D4, struct.pack('<7H', *(a - low[0] for a in low))); put(0x910A, struct.pack('<20H', *(a - SLICE - start for a in at)))
        t = m['tables']['monster entrances']; f = self.get(t['file']); a, z = x(t['scripts']), x(t['leave']); put(x(t['at']), f[a:z])
        for at, p, n in ((0x2E4AD, t['leave'], 18), (0x2E4D1, t['arrive'], 18), (0x2E595, t['more'], 9)):
            put(at, struct.pack('<%dH' % n, *(q - SLICE - a + x(t['at']) & 0xFFFF for q in struct.unpack_from('<%dI' % n, f, x(p)))))
        self.open(bytes(b), 'japan'); self.pictures(put); self.b = bytes(b); self.have = bytes(have)

    def get(self, n):
        if n not in self.files: self.files[n] = unpack(self.disc.file(n[:-1]))[0] if n[-1] == '*' else self.disc.file(n)
        return self.files[n]

    def pictures(self, put):
        """Battle pictures: the battle program's own table counts 8-byte units in MONCHR.BIN, where every tile takes 32 bytes; the menu's copy
        still has the numbers of the cartridge."""
        t = self.banks['tables']['battle pictures']; f = self.get(t['tiles']); g = self.get(t['file']); done = set()
        for i in range(416):
            _n, cells, _t, _p, (at, size) = self.monster(i); p = (self.x(t['at']) and struct.unpack_from('<H', g, self.x(t['at']) + 5 * i)[0]) * 8
            if (at, size) in done or not cells: continue
            done.add((at, size)); put(at, b''.join(planar(f[p + 32 * k:p + 32 * k + 32], size // len(cells) // 8) for k in range(len(cells))))

    # -- names and texts ---------------------------------------------------------------------------
    def name_table(self, table):
        """One list of names, by the name of its cartridge table; 'battle: ...' = the copies of the battle program."""
        t = self.banks['names']; x = self.x
        if table in t['fixed']:
            f, at, size, n = t['fixed'][table]; b = self.get(f); at = x(at); big = f != 'HAR/MENUMENU.BIN'
            return [' '.join(''.join(self.letter(c) if big and c < 0x80 else '' if big else ' ' if c == 0xD0 else SMALL.get(c, '') for c in b[p:p + size]).split()) for p in range(at, at + n * size, size)]
        f, at, n, end = t['ended'][table]; b = self.get(f); p = x(at); out = []
        for _ in range(n):
            q = b.index(int(end, 16), p); out.append(' '.join(''.join(' ' if c == 0x9F else self.letter(c) if 0x20 <= c < 0x78 or c == 0x7F else '' for c in b[p:q]).split())); p = q + 1
        self.ended = p; return out

    def names(self, kind): return [n for t in KINDS[kind] for n in self.name_table(t)]

    def string(self, b, p, field=False):
        """Text up to its closing 00. ``field``: pairs of letters from 80 on, a character's name for 02-0F, an operand after 11, 14 and 16;
        in battle texts 90 and up are the names."""
        out = ''; name = lambda i: '<%s>' % self.names('characters')[i]
        while b[p]:
            c = b[p]
            if c == 1: out += '\n'
            elif c >= 0x80 and field: out += ''.join(self.letter(v) for v in self.pairs[2 * (c - 0x80):2 * (c - 0x80) + 2])
            elif c >= 0x20: out += name(c - 0x90) if 0x90 <= c < 0x9E else self.letter(c) if c < 0x80 else '<%02x>' % c
            elif field and 2 <= c < 0x10: out += name(c - 2)
            elif field and c in (0x11, 0x14, 0x16): out += '<%02x %02x>' % (c, b[p + 1]); p += 1
            else: out += '<%02x>' % c
            p += 1
        return out, p + 1

    @property
    def pairs(self): t = self.banks['texts']['dialogue']; at = self.x(t['pairs']); return self.get(t['index'])[at:at + 256]

    def dialogue_at(self, i):
        """Place in NAR_BIN3.BIN. The word behind the pointers is the first entry of the second 64 KiB, plus two (0x80101DE0)."""
        t = self.banks['texts']['dialogue']; f = self.get(t['index']); second = struct.unpack_from('<H', f, self.x(t['second']))[0] - 2
        return struct.unpack_from('<H', f, self.x(t['pointers']) + 2 * i)[0] + (0x10000 if i >= second else 0)

    def dialogue(self, i): return self.string(self.get(self.banks['texts']['dialogue']['file']), self.dialogue_at(i), True)[0]

    def text_at(self, kind, i):
        t = self.banks['texts']; x = self.x
        if kind in t['count']:
            f, at, *n = t['count'][kind]; b = self.get(f); p = x(at)
            if n and i >= n[0]: return b'\0', 0                                 # the unnamed rare items have no help on the disc
            for _ in range(i): p = b.index(0, p) + 1
            return b, p
        f, at, base = t['pointers'][kind]; b = self.get(f); v = struct.unpack_from('<H', b, x(at) + 2 * i)[0]
        return b, v + x(base[0] if len(base) == 1 or v < x(base[1]) else base[2])

    def text(self, kind, i): return self.string(*self.text_at(kind, i))[0]


def unpack_bytes(b, p=0):
    """u32 size, then flag bytes (low bit first, 1 = plain) and u16 matches: distance << 5 | length - 3; before the start all is 0 (SLUS 0x8004D530)."""
    n = struct.unpack_from('<I', b, p)[0]; p += 4; o = bytearray(); f = 1
    while len(o) < n:
        if f == 1: f = b[p] | 0x100; p += 1
        if f & 1: o.append(b[p]); p += 1
        else:
            w = b[p] | b[p + 1] << 8; p += 2; d = w >> 5
            for _ in range((w & 31) + 3): o.append(o[-d] if 0 < d <= len(o) else 0)
        f >>= 1
    return bytes(o[:n]), p


class Snt:
    """A song or an effect of the sound system the program calls Snt: byte 22 or 23, ticks a beat, beats a minute, tracks, u32 track offsets.
    An event is a word: 10 bits of ticks until the next one, 8 bits of note or command, 14 bits of value (SLUS 0x80048AC0, 0x80049F38)."""
    def __init__(self, b, p=0):
        self.b = b; kind, self.beat, self.tempo, n = b[p:p + 4]
        if kind not in (0x22, 0x23): raise ValueError('no Snt sequence')
        at = struct.unpack_from('<%dI' % n, b, p + 4); self.heads = [p + 4 + 4 * n + a for a in at]

    def event(self, p):
        """(ticks to the next event, note or command, value or (velocity, ticks held), next place). 3FF ticks: the count follows in a word of its own."""
        w = struct.unpack_from('<I', self.b, p)[0]; p += 4; wait, c, v = w >> 22, w >> 14 & 255, w & 0x3FFF
        if wait == 0x3FF: wait = struct.unpack_from('<I', self.b, p)[0] >> 14; p += 4
        if c < 128:
            held = v & 0x3FF
            if held == 0x3FF: held = struct.unpack_from('<I', self.b, p)[0] >> 14; p += 4
            v = v >> 7 & 0x78, held
        return wait, c, v, p

    def track(self, p):
        """Events in stored order up to the end command 80, and the place behind it."""
        out = []
        while not out or out[-1][1] != 128: e = self.event(p); out.append(e); p = e[3]
        return out, p

    def end(self):
        """Place behind the last track when every track starts where the one before ends, else None."""
        p = self.heads[0]
        for h in self.heads:
            if h != p: return None
            p = self.track(h)[1]
        return p

    def midi(self, loops=2):
        tracks = []; tempo = [(0, 60e6 / self.tempo)]; plain = [c for c in range(16) if c != 9]
        for n, p in enumerate(self.heads):
            t = 0; ev = []; ch = plain[n % 15]; marks = {}; shift = 0
            for _ in range(200000):
                wait, c, v, q = self.event(p); signed = v if isinstance(v, tuple) or v < 0x2000 else v - 0x4000; put = lambda *m: ev.append((t, 1, bytes(m)))
                if c < 128:
                    k = max(0, min(127, c + shift))
                    if v[0]: ev.append((t, 2, bytes((0x90 | ch, k, v[0])))); ev.append((t + max(1, v[1]), 0, bytes((0x80 | ch, k, 0))))
                elif c == 0x80: break
                elif c == 0x83: put(0xB0 | ch, 7, min(127, v))
                elif c == 0x84: put(0xB0 | ch, 10, min(127, v))
                elif c == 0x87: put(0xC0 | ch, v & 127)
                elif c == 0x88: x = signed + 0x2000; put(0xE0 | ch, x & 127, x >> 7 & 127)
                elif c == 0xA5: tempo.append((t, 60e6 / max(1, v)))
                elif c == 0xC0: shift = (v >> 8 & 0x3F) - (v >> 7 & 0x40)
                elif 0x90 <= c < 0x98: marks[c & 7] = [q, v]
                elif c == 0x85 and v in marks:
                    m = marks[v]
                    if m[1] >= 126: m[1] = loops - 1                         # 127 = for ever, 126 = set by the program
                    if m[1]: m[1] -= 1; p = m[0]; continue
                t += wait; p = q
            tracks.append(ev)
        return midi(tracks, [(t, v * self.beat / 48) for t, v in tempo])


class Sounds:
    def __init__(self, disc): self.disc = disc; self.main = disc.file('SLUS_009.00')

    def block(self, i):
        """Song block i: slot i of FF6BGM.BIN up to the next header, or one of OWN by its name."""
        if i in OWN: return self.disc.file('SOUND/%s.BIN' % i)
        b = self.disc.file('SOUND/FF6BGM.BIN'); n = 1
        while (i + n) * SLOT < len(b) and b[(i + n) * SLOT + 12:(i + n) * SLOT + 16] != b'SNTp': n += 1
        return b[i * SLOT:(i + n) * SLOT]

    def songs(self): b = self.disc.file('SOUND/FF6BGM.BIN'); return [i for i in range(len(b) // SLOT) if b[i * SLOT + 12:i * SLOT + 16] == b'SNTp']

    def filler(self, i):
        """Slots 0, 37, 44, 56, 60 and 81 hold copies of song 27: the songs of these numbers are silence, recordings or unused."""
        x, y = self.block(i), self.block(27); return i != 27 and x[:23] == y[:23] and x[24:] == y[24:]

    def number(self, i, table=SONG_TABLE):
        """('seq', block) or (stream file, channel) of a song number (0-87); with EFFECT_TABLE of an effect number (0-268).
        Songs 0x53 and 0x54, the ending, are read from files of their own before the table is asked (SLUS 0x8004E1AC)."""
        if table == SONG_TABLE and i in (0x53, 0x54): return 'seq', OWN[i - 0x53]
        kind, _f, n = struct.unpack_from('<BBH', self.main, table + 4 * i); stream = lambda f, c: ('STR/F6X%s.STR' % ('BG00' if f == 0 else 'SE%02d' % (f - 1)), c)
        if table == SONG_TABLE: return stream(0, n) if kind == 1 else ('seq', n)
        return ('seq', n) if kind == 1 else stream(n >> 8, n & 255)

    def song(self, i): b = self.block(i); return Snt(b, struct.unpack_from('<3I', b)[2])

    def bank(self, b, p):
        """'SNTp': bytes of samples, tones of 16 bytes (sample, volume, pan, centre note, fine, bend down and up, envelope), u16 sample places in 8 bytes."""
        magic, size, tones, samples = struct.unpack_from('<4sIHB', b, p)
        if magic != b'SNTp': raise ValueError('no SNTp bank')
        q = p + 16 + 16 * tones; return size, [b[k:k + 16] for k in range(p + 16, q, 16)], [8 * v for v in struct.unpack_from('<%dH' % samples, b, q)], q + 2 * samples

    def samples(self):
        """The one sample bank, FF6.VB; its places are in FF6SE.SH."""
        size, _t, at, _e = self.bank(self.disc.file('SOUND/FF6SE.SH'), 0); b = self.disc.file('SOUND/FF6.VB'); return [b[p:q] for p, q in zip(at, at[1:])]

    def effect_places(self): return struct.unpack_from('<%dI' % (EFFECTS + 1), self.main, EFFECT_AT)

    def effect(self, i): return Snt(unpack_bytes(self.disc.file('SOUND/FF6SSE.BIN'), self.effect_places()[i])[0])

    def check(self):
        """[(claim, hits, of)]"""
        out = []; places = self.effect_places(); script = self.disc.file('SOUND/FF6SSE.BIN'); n = 0
        blocks = self.songs() + list(OWN)
        for i in blocks:
            b = self.block(i); h = struct.unpack_from('<3I', b); s = Snt(b, h[2]); e = s.end(); n += e is not None and len(b[e:].rstrip(b'\0')) < 4 and self.bank(b, h[1])[3] == h[2]
        out.append(('songs whose tracks lie back to back up to the end', n, len(blocks)))
        out.append(('song numbers that lead to a song or a stream (85 and 87 do not)', sum((k in blocks) if f == 'seq' else f in self.disc.files for f, k in (self.number(i) for i in range(SONGS))), SONGS))
        n = 0
        for i in range(EFFECTS):
            d, q = unpack_bytes(script, places[i]); e = Snt(d).end(); n += e is not None and len(d) - e in (0, 4) and places[i + 1] - q < 8
        out.append(('effect scripts unpacked to the next one and read to the end', n, EFFECTS))
        s = self.samples(); out.append(('samples of whole blocks that end inside their size', sum(len(x) % 16 == 0 and adpcm(x)[2] <= len(x) for x in s), len(s)))
        return out


def gallery(disc):
    """[(file, number, Tim)] of the bonus disc menu: 118 pictures of 640 x 480 in slots of 0x4C000 bytes, and 58 monsters."""
    import tim
    return [(f, i, t) for f, step in [('GALLERY%d' % k, 0x4C000) for k in range(1, 6)] + [('MONSTER1', 0), ('MONSTER2', 0)]
            for i, (_p, t) in enumerate(tim.walk(disc.file('OMAKEDIR/%s.BIN' % f), step))]


def checks(a):
    d = a.disc; out = []; n = 0
    for f in PROGRAMS: b = d.file(f); o, p = unpack(b); n += len(o) == struct.unpack_from('<I', b)[0] and not any(b[p:]) and len(b) - p < 4
    out.append(('programs unpacked to their last byte', n, len(PROGRAMS)))
    out.append(('bytes of the 3 MiB of the cartridge that the disc holds', sum(a.have), len(a.have)))
    size = len(d.file('BTL/MONCHR.BIN')); c = bytearray(size); t = a.banks['tables']['battle pictures']; g = a.get(t['file'])
    for i in range(416):
        k = len(a.monster(i)[1]); p = struct.unpack_from('<H', g, a.x(t['at']) + 5 * i)[0] * 8; c[p:p + 32 * k] = b'\1' * (32 * k)
    out.append(('bytes of MONCHR.BIN that belong to a battle picture', sum(c), size))
    ends = {'monster_attack_names': 0x1DA40, 'battle: monster_names': 0x1CF14, 'battle: command_names': 0x2DE3F, 'battle: item_names': 0x2EA2E}
    out.append(('name lists that end where the next data begins', sum(a.name_table(k) is not None and a.ended == v for k, v in ends.items()), len(ends)))
    b = d.file('NAR/NAR_BIN3.BIN'); at = [a.dialogue_at(i) for i in range(3084)]; last = a.string(b, max(at), True)[1]
    out.append(('dialogues that begin behind another one', sum(p == 0 or b[p - 1] == 0 for p in at), len(at))); out.append(('bytes up to the end of the last dialogue', last, len(b.rstrip(b'\0')) + 1))
    g = gallery(d); out.append(('bonus pictures', len(g), 176))
    return out + Sounds(d).check()


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--out')
    A.add_argument('--check', action='store_true'); A.add_argument('--all', action='store_true'); A.add_argument('--dialogue', type=int); A.add_argument('--image', metavar='FILE')
    for k in ('programs', 'songs', 'effects', 'samples', 'pictures'): A.add_argument('--' + k, action='store_true')
    A.add_argument('--stream', nargs=2, metavar=('FILE', 'CHANNEL')); a = A.parse_args(); need = a.check or a.image or a.dialogue is not None; r = Anthology(a.disc) if need else None; d = r.disc if r else Disc(a.disc)
    if a.image:
        with open(a.image, 'wb') as f: f.write(r.b)
    if a.dialogue is not None: print(r.dialogue(a.dialogue))
    if a.check:
        for name, n, of in checks(r): print('%-62s %d of %d' % (name, n, of))
        from ff6_script import Script, check
        import ff6_snes_anim, ff6_snes_media
        for k, (n, of) in {**ff6_snes_media.checks(r), **check(Script(r))[0]}.items(): print('as a cartridge: %-46s %d of %d' % (k, n, of))
        for name, n, steps, got, size, _twice in ff6_snes_anim.Animation.over(r).check(): print('as a cartridge: %s: %d, %d of %d bytes' % (name, n, got, size))
    want = lambda k: a.all or getattr(a, k)
    if not (a.stream or any(want(k) for k in ('programs', 'songs', 'effects', 'samples', 'pictures'))): return 0
    if not a.out: sys.exit('--out DIR is needed')
    def put(kind, name, b):
        p = os.path.join(a.out, kind); os.makedirs(p, exist_ok=True)
        with open(os.path.join(p, name), 'wb') as f: f.write(b)
    s = Sounds(d)
    if want('programs'):
        for f in PROGRAMS: put('programs', f.split('/')[1].replace('.PAC', '.img'), unpack(d.file(f))[0])
    if want('songs'):
        for i in s.songs() + list(OWN): put('songs', '%s.mid' % (i if i in OWN else '%02d' % i), s.song(i).midi())
    if want('effects'):
        for i in range(EFFECTS): put('effects', '%03d.mid' % i, s.effect(i).midi(1))
    if want('samples'):
        for i, b in enumerate(s.samples()): pcm, loop, _e = adpcm(b); put('samples', '%02d.wav' % i, wav(pcm, 44100, 1, loop))
    if want('pictures'):
        for f, i, t in gallery(d): put('pictures', '%s_%02d.png' % (f, i), t.png())
    if a.stream: put('streams', '%s_%s.wav' % (a.stream[0].split('/')[-1].split('.')[0], a.stream[1]), wav(d.stream(a.stream[0], int(a.stream[1])), 37800, 2))
    print('written to', a.out); return 0


if __name__ == '__main__':
    sys.exit(main())
