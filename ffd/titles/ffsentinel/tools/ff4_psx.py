#!/usr/bin/env python3
"""Final Fantasy IV for PlayStation (Final Fantasy Chronicles, USA 1.0): the disc read as a cartridge.

  python3 -B tools/ff4_psx.py DISC.chd --check                      # every record, script and text must end where the next begins
  python3 -B tools/ff4_psx.py DISC.chd --compare SNES_JAPAN.sfc     # which tables differ from the Japanese cartridge
  python3 -B tools/ff4_psx.py DISC.chd --text 0 | --map-text 36 | --names items
  python3 -B tools/ff4_psx.py DISC.chd --image FILE                 # the data put back at its cartridge offsets
  python3 -B tools/ff4_psx.py DISC.chd --sound                      # which piece of which stream a song is, what an effect plays
  python3 -B tools/ff4_psx.py DISC.chd --out DIR [--songs] [--effects] [--pictures]

ENGBIN/FF4.BIN is the Super Famicom cartridge from 0x44000 on with every pair of four-byte words swapped. So `Media` below is the reader of
tools/ff4_snes_media.py on a virtual cartridge; only letters, long texts and sound are its own. Evidence: docs/games/ff4-psx.md. The disc is only read;
keep DIR out of Git. Standard library only.
"""
import argparse, array, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff4_snes_media
from ff5_psx import Disc, adpcm, wav

DATA, FROM, MAIN = 'ENGBIN/FF4.BIN', 0x44000, 'SLUS_013.60'
#: what the readers need of the cartridge's first 0x44000 bytes: place there, length, place in the main program
SMALL = ((0x06D0B, 18, 0xA76D8), (0x00D8F, 3, 0xA6E88), (0x1F7BC, 17, 0xA8530))
WORDS, PAIRS = 0xA7154, (0xA7130, 0xA7230, 0xA7330)       # 22 words of ten bytes (code, length, letters); pairs of letters for codes 0x7C to 0xFF, a table for each kind of text
#: text that runs on elsewhere: kind -> [(place, length)] in the order in which the places continue each other
TEXTS = {0: ((0x80400, 0x7C00), (0x6E900, 0x827)), 1: ((0x88300, 0x7D00), (0x6E400, 0x400), (0x714A0, 0x243)), 2: ((0x9A700, 0x2500), (0x7CF50, 0x184))}
#: main program: eight bytes for each song (length, loop); two for each effect; count and delay of the effects that repeat
SONGS, SONG_ROWS, EFFECTS, EFFECT_ROWS, REPEATS = 0xA9024, 81, 0xA8F18, 128, 0xA8EB0
STREAMS, BANK, SAMPLES = 'SOUND/SPUBGM%d.STM', 'SOUND/FF4_SEA.SH', 'FF4_SEA.VB'
LONG = {0: 0x100000, 1: 0x110000, 2: 0x120000}             # where the virtual cartridge holds them in one piece
TALK = {**{0x20 + i: chr(65 + i) for i in range(26)}, **{0x3A + i: chr(97 + i) for i in range(26)}, **{0x60 + i: str(i) for i in range(10)},
        0x57: '"', 0x58: "'", 0x59: '-', 0x5A: '.', 0x5B: ',', 0x5C: '\u2026', 0x5D: ';', 0x5E: '&', 0x5F: ': ', 0x6A: '!', 0x6B: '?', 0x6D: '(', 0x6E: ')', 0xFF: ' '}
MENU = {**{0x42 + i: chr(65 + i) for i in range(26)}, **{0x5C + i: chr(97 + i) for i in range(26)}, **{0x80 + i: str(i) for i in range(10)},
        0x79: '!', 0x7A: '?', 0x7B: '/', 0x7D: "'", 0x7E: '-', 0x7F: '.', 0x8A: ': ', 0x8B: ',', 0x8C: '\u2026', 0x8F: '.', 0xFF: ' '}


def swap(b):
    w = array.array('I', b); w[::2], w[1::2] = w[1::2], w[::2]; return w.tobytes()


class Media(ff4_snes_media.Media):
    def __init__(self, path):
        self.disc = Disc(path)
        if DATA not in self.disc.files: raise ValueError('not Final Fantasy IV of Final Fantasy Chronicles')
        main = self.main = self.disc.file(MAIN); b = bytearray(FROM) + swap(self.disc.file(DATA)); b[0x7FC0:0x7FD5] = b'FINAL FANTASY 4'.ljust(21)
        for there, n, here in SMALL: b[there:there + n] = main[here:here + n]
        for kind, at in LONG.items():
            b += bytes(at - len(b))
            for p, n in TEXTS[kind]: b += b[p:p + n]
        super().__init__(path, bytes(b)); self.edition = 'psx'; self.glyphs = MENU; self.moved = {'battle_messages': {'at': '0x77100'}, 'battle_lines': {'at': '0x7B100'}, 'place_names': {'at': '0x9CC30'}}
        self.codes = {main[p]: ''.join(TALK[c] for c in main[p + 2:p + 2 + main[p + 1]]) for p in range(WORDS, WORDS + 220, 10)}

    # -- text -------------------------------------------------------------------------------------
    def words(self, p):
        """Text up to its closing 00, and where it ends. What people say has a table of letter pairs for each kind of text; menus and battles have single letters."""
        b = self.b; kind = max((k for k, at in LONG.items() if p >= at), default=None); out = ''
        if kind is None:
            while b[p]:
                c = b[p]
                if c == 1: out += '\n'
                elif c == 4: out += self.member_name(b[p + 1]); p += 1
                elif c in (5, 6): out += '<value %s>' % MENU.get(b[p + 1], b[p + 1]); p += 1
                else: out += MENU.get(c, '<%02x>' % c)
                p += 1
            return out, p + 1
        pairs = PAIRS[kind]
        while b[p]:
            c = b[p]
            if c == 1: out += '\n'
            elif c == 2: out += ' ' * b[p + 1]; p += 1
            elif c == 3: out += '<song %d>' % b[p + 1]; p += 1
            elif c == 4: out += self.member_name(b[p + 1]); p += 1
            elif c == 5: out += '<wait %d>' % b[p + 1]; p += 1
            elif c in (6, 7, 8): out += ('<clear>', '<item>', '<number>')[c - 6]
            elif c in self.codes: out += self.codes[c]
            elif c in TALK: out += TALK[c]
            elif c >= 0x7C: out += ''.join(TALK.get(x, '<%02x>' % x) for x in self.main[pairs + 2 * c:pairs + 2 * c + 2])
            else: out += '<%02x>' % c
            p += 1
        return out.replace(': \n', ':\n'), p + 1

    def member_name(self, i): return '<%s>' % self.small(self.row('names', i)).strip() if i < 14 else '<name %d>' % i

    def message_at(self, i, bank=1): return LONG[2] + self.u(0x9A500 + 2 * i) if bank == 3 else LONG[0] + self.u(0x80000 + 2 * i)

    def map_messages(self, m):
        t = [self.u(0x88000 + 2 * k) for k in range(384)]; a = t[m]; end = min([x for x in t if x > a], default=t[-1] + 2); p, out = LONG[1] + a, []
        while p < LONG[1] + end: s, p = self.words(p); out.append(s)
        return out

    # -- sound ------------------------------------------------------------------------------------
    def stream_song(self, i):
        """Where song ``i`` is: {'file', 'sector', 'pairs', 'loop'}; the loop is the pair it returns to, None without one. None for a number without sound.
        Rows hold a length in pairs of sectors and one more than the pair of the loop (-1: none); a song starts where the lengths before it in its file end."""
        row = lambda k: struct.unpack_from('<Ii', self.main, SONGS + 8 * k)
        n, loop = row(i)
        return {'file': i // 10, 'sector': 2 * sum(row(k)[0] for k in range(i - i % 10, i)), 'pairs': n, 'loop': None if loop < 1 else loop - 1} if n else None

    def song_pcm(self, i):
        """Two lists of samples at 44,100 a second, and the sample of the loop. Each sector is 2,048 bytes of one side, left first."""
        s = self.stream_song(i); d = self.disc.file(STREAMS % s['file'])[2048 * s['sector']:2048 * (s['sector'] + 2 * s['pairs'])]
        sides = [bytearray(b''.join(d[p:p + 2048] for p in range(o, len(d), 4096))) for o in (0, 2048)]
        for x in sides: x[1::16] = bytes(len(x) // 16)                      # the marks only tell the chip where its memory ends
        return adpcm(sides[0])[0], adpcm(sides[1])[0], None if s['loop'] is None else 3584 * s['loop']

    def song_wav(self, i):
        a, b, loop = self.song_pcm(i); both = array.array('h', bytes(4 * len(a))); both[::2], both[1::2] = array.array('h', a), array.array('h', b)
        return wav(both, 44100, 2, loop)

    def tones(self):
        """[{'sample', 'volume', 'pan', 'note', 'envelope'}]: the bank's tones; note is the key at which the sample plays at 44,100 a second."""
        b = self.disc.file(BANK); n = struct.unpack_from('<H', b, 8)[0]
        return [dict(zip(('sample', 'volume', 'pan', 'note', 'envelope'), (b[p + 1], b[p + 2], b[p + 3], b[p + 5] + b[p + 4] / 128, struct.unpack_from('<2H', b, p + 8)))) for p in range(16, 16 + 16 * n, 16)]

    def sample_places(self):
        b = self.disc.file(BANK); n = struct.unpack_from('<H', b, 8)[0]; q = 16 + 16 * n; return [8 * v for v in struct.unpack_from('<%dH' % ((len(b) - q) // 2), b, q)]

    def sound_effect(self, i):
        """What the program plays for effect ``i`` of the cartridge: {'tones', 'times', 'delay'}, or None where the table says no tone."""
        v = struct.unpack_from('<H', self.main, EFFECTS + 2 * i)[0]
        if v == 0xFFFF or v == 0xFF or i == 0: return None                     # 0xFF names a tone that the bank does not have
        n, d = struct.unpack_from('<2h', self.main, REPEATS + 4 * (v >> 8 & 31)) if v & 0x4000 else (1, 0)
        t = v & 0xFF; t -= t > 0x1E                                          # the table leaves out number 0x1F
        return {'tones': [t] + [t + 1] * (v >> 15), 'times': max(n, 1), 'delay': d}

    def tone_wav(self, t):
        t = self.tones()[t]; p = self.sample_places()[t['sample']]; pcm, loop, _e = adpcm(self.disc.file(SAMPLES)[p:]); return wav(pcm, round(44100 * 2 ** ((60 - t['note']) / 12)), 1, loop)


def compare(r, s):
    """[(table, rows that differ, of)] against the Japanese cartridge ``s``, texts and the places of texts left out; then monsters as the program sees them."""
    out = []
    for t in s.tables:
        n = s.table(t)[2]
        if t.endswith('names') or t in ('messages', 'messages_3', 'map_messages', 'battle_messages', 'battle_lines', 'vehicle_songs') or not s.table(t)[1]: continue
        out.append((t, sum(s.row(t, i) != r.row(t, i) for i in range(n)), n))
    out.append(('monsters', sum({k: v for k, v in s.monster(i).items() if k != 'name'} != {k: v for k, v in r.monster(i).items() if k != 'name'} for i in range(224)), 224)); return out


def sound_checks(r):
    """{claim: (hits, of)}"""
    out = {}; S = [r.stream_song(i) for i in range(SONG_ROWS)]; good = 0; total = {}
    for s in filter(None, S):
        d = r.disc.file(STREAMS % s['file']); p = 2048 * s['sector']; good += not any(d[p:p + 16]) and not any(d[p + 2048:p + 2064]); total[s['file']] = s['sector'] + 2 * s['pairs']
    out['songs that start with an empty block on both sides'] = (good, sum(map(bool, S)))
    out['streams that their songs fill (the row of the last song says 50 sectors more than its file has)'] = (sum(2048 * (n - 50 * (k == 8)) == len(r.disc.file(STREAMS % k)) for k, n in total.items()), 9)
    P, d, T = r.sample_places(), r.disc.file(SAMPLES), r.tones()
    out['samples that end where the next one begins, or one block before'] = (sum(b - a - adpcm(d[a:b])[2] in (0, 16) for a, b in zip(P, P[1:] + [len(d)])), len(P))
    E = [e for e in map(r.sound_effect, range(EFFECT_ROWS)) if e]; out['effects whose tones the bank holds'] = (sum(max(e['tones']) < len(T) for e in E), len(E)); return out


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--compare'); A.add_argument('--text', type=int)
    A.add_argument('--map-text', type=int); A.add_argument('--names'); A.add_argument('--image'); A.add_argument('--sound', action='store_true'); A.add_argument('--out')
    for n in ('songs', 'effects', 'pictures'): A.add_argument('--' + n, action='store_true')
    a = A.parse_args(); r = Media(a.disc)
    if a.check:
        import ff4_rom; bad = ff4_rom.check(r)
        for k, (n, of) in sound_checks(r).items(): print('%-4s %d of %d %s' % ('ok' if n == of else 'FAIL', n, of, k)); bad = bad or n != of
        return bad
    if a.compare:
        for t, n, of in compare(r, ff4_snes_media.Media(a.compare)): print('%-28s %4d of %4d rows differ' % (t, n, of))
    if a.text is not None: print(r.message(a.text) if a.text < 512 else r.message(a.text - 512, 3))
    if a.map_text is not None: print('\n--\n'.join(r.map_messages(a.map_text)))
    if a.names: print('\n'.join('%3d %s' % x for x in enumerate(r.places() if a.names == 'places' else r.names(a.names))))
    if a.image:
        with open(a.image, 'wb') as f: f.write(r.b[:0x100000])
    if a.sound:
        for i in range(SONG_ROWS):
            x = r.stream_song(i)
            if x: print('song %02x  stream %d sector %5d  %6.1f seconds  %s' % (i, x['file'], x['sector'], x['pairs'] * 3584 / 44100, 'once' if x['loop'] is None else 'returns to %.1f' % (x['loop'] * 3584 / 44100)))
        for i in range(EFFECT_ROWS):
            x = r.sound_effect(i)
            if x: print('effect %02x  tones %s%s' % (i, x['tones'], '  %d times, delay %d' % (x['times'], x['delay']) if x['times'] > 1 else ''))
    if a.out:
        def save(kind, name, data):
            os.makedirs(os.path.join(a.out, kind), exist_ok=True)
            with open(os.path.join(a.out, kind, name), 'wb') as f: f.write(data)
        if a.pictures: ff4_snes_media.export(r, a.out, ff4_snes_media.KINDS[:-2], range(384))
        if a.songs: [save('songs', 'song%02x.wav' % i, r.song_wav(i)) for i in range(SONG_ROWS) if r.stream_song(i)]
        if a.effects: [save('effects', 'tone%03d.wav' % i, r.tone_wav(i)) for i in range(len(r.tones()))]
    return 0


if __name__ == '__main__': sys.exit(main())
