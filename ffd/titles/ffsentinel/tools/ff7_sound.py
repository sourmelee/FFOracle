#!/usr/bin/env python3
"""Songs, sounds and instruments of Final Fantasy VII for PlayStation (AKAO).

  python3 -B tools/ff7_sound.py DISC --check
  python3 -B tools/ff7_sound.py DISC --list                        # every song and where it is
  python3 -B tools/ff7_sound.py DISC --song 11 [--channel 0]       # a song in words
  python3 -B tools/ff7_sound.py DISC --out DIR                     # songs as MIDI, sounds as MIDI, instruments as WAV

Read in SCUS_941.63: 80030E7C reads a note, 800308D4 counts time, 80029C48 begins a song. Commands: data/ff7_song_commands.json. Evidence: docs/games/ff7-psx-sound.md.
DIR must stay outside Git. Standard library only.
"""
import argparse, collections, hashlib, json, os, struct, sys
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
import ff7_psx as F
from ff1_psx_sound import wave, wav
from ff7_psx import u16, u32
import r3000, spu
LANGUAGE = json.load(open(os.path.join(os.path.dirname(HERE), 'data', 'ff7_song_commands.json'), encoding='utf-8')); COMMANDS = {int(k, 16): (v['size'], v['words']) for k, v in LANGUAGE['commands'].items()}; LENGTHS = LANGUAGE['lengths']
SIGNED = {0xA4: 1, 0xC0: 0, 0xC1: 0, 0xD8: 0, 0xD9: 0, 0xDC: 0}
CLOCK = 33868800 / 8 / 0x43D1                            # how often a second the program looks: root counter 2 (8002988C)
TONES = 'C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'


def sort(c): return 'note' if c < 0x84 else 'tie' if c < 0x8F else 'rest' if c < 0xA0 else 'end' if c not in COMMANDS or c == 0xA0 else 'command'


class Tracks:
    """Something with channels: bytes, {channel: first place}."""
    def __init__(self, b, starts, name=''): self.b, self.starts, self.name = b, starts, name

    def target(self, p, c):
        """Where a jump at ``p`` goes."""
        q = p + (1 if c in (0xEC, 0xEE) else 2); return q + 2 + struct.unpack_from('<h', self.b, q)[0]

    def walk(self):
        """({place: number} of everything that can be reached, {place of a drum table})"""
        seen, drums = {}, set(); todo = list(self.starts.values()); b = self.b
        while todo:
            p = todo.pop()
            while p not in seen:
                c = b[p]; seen[p] = c; k = sort(c)
                if k == 'end': break
                if c == 0xEC: drums.add(self.target(p, c))
                if c in (0xEF, 0xF0, 0xF1): todo.append(self.target(p, c))
                if c == 0xEE: p = self.target(p, c); continue
                if c == 0xCA: break
                p += 1 + (COMMANDS[c][0] if k == 'command' else 0)
        return seen, drums

    def reached(self):
        """Set of the bytes that are read."""
        seen, drums = self.walk(); out = set()
        for p, c in seen.items(): out.update(range(p, p + 1 + (COMMANDS[c][0] if sort(c) == 'command' else 0)))
        return out, drums

    def play(self, channel, marks=0, limit=48 * 4 * 400):
        """[(time, kind, values)] of a channel until it ends or begins again; (time where it begins again, time to which it goes back) or None."""
        b = self.b; p = self.starts[channel]; t = 0; out = []; octave, over, fixed, last = 2, 0, 0, 0; stack = []; trans = 0; slur = full = held = False; drums = None; when = {}; rounds = 0; open_ = None
        def close(when):
            nonlocal open_
            if open_: out.append((open_[0], 'note', (open_[1], max(1, when - open_[0]), open_[2]))); open_ = None
        while t < limit and rounds < 200000:
            rounds += 1; c = b[p]; k = sort(c)
            if not stack: when.setdefault(p, t)
            if k == 'end': close(t); return out, None
            if k != 'command':
                n = over or fixed or LENGTHS[c % 11]; over = 0; last = n
                if k == 'rest': close(t)
                elif k == 'note':
                    tone = c // 11
                    if drums is not None: q = drums + 5 * tone; close(t); out.append((t, 'drum', (b[q], b[q + 2] | b[q + 3] << 8, b[q + 4]))); key = b[q + 1]
                    else: key = 12 * octave + tone + trans & 255
                    legato = held and open_ is not None; close(t); open_ = [t, key, legato]; held = slur
                t += n; p += 1; q = p; keep = self.keeps(q, stack)
                if k == 'note' and not (slur or full) and not keep: close(t - 2 if n > 2 else t)
                continue
            size, _w = COMMANDS[c]; x = b[p + 1:p + 1 + size]; here = p; p += 1 + size
            if c == 0xA2: over = x[0]; fixed = 0
            elif c == 0xDC: v = x[0] - 256 * (x[0] > 127); fixed = max(1, min(255, v + last)) if v else 0
            elif c == 0xA5: octave = x[0]
            elif c in (0xA6, 0xA7): octave = octave + (1 if c == 0xA6 else -1) & 15
            elif c == 0xC0: trans = x[0] - 256 * (x[0] > 127)
            elif c == 0xC1: trans += x[0] - 256 * (x[0] > 127)
            elif c == 0xC8: stack.append([p, 0, t]); stack = stack[-4:]
            elif c in (0xC9, 0xF0, 0xF1, 0xCA):
                if not stack: continue
                s = stack[-1]
                if c == 0xCA: close(t); return out, (t, s[2]) if t > s[2] else None
                if c == 0xC9:
                    s[1] += 1
                    if s[1] == (x[0] or 256): stack.pop()
                    else: p = s[0]
                elif s[1] + 1 == (x[0] or 256):
                    p = self.target(here, c)
                    if c == 0xF1: stack.pop()
            elif c == 0xEE:
                p = self.target(here, c)
                if p in when: close(t); return out, (t, when[p]) if t > when[p] else None
            elif c == 0xEF:
                if marks >= x[0]: p = self.target(here, c)
            elif c == 0xEC: drums = self.target(here, c)
            elif c == 0xED: drums = None
            elif c in (0xCC, 0xDA): slur = True
            elif c == 0xCD: slur = False
            elif c == 0xD0: full = True
            elif c in (0xD1, 0xDB, 0xCB): slur = full = False
            else: out.append((t, c, tuple(x)))
        close(t); return out, None

    def keeps(self, p, stack):
        """Whether the tone goes on behind ``p`` (800318BC looks ahead over the commands)."""
        b = self.b; depth = len(stack)
        for _ in range(64):
            c = b[p]; k = sort(c)
            if k == 'tie': return True
            if k != 'command': return False
            if c == 0xC9 and depth:
                s = stack[depth - 1]
                if s[1] + 1 == (b[p + 1] or 256): p += 2; depth -= 1
                else: p = s[0]
            elif c == 0xCA and depth: p = stack[depth - 1][0]
            elif c in (0xCB, 0xCD, 0xD1, 0xDB): p += 1
            elif c == 0xEE: p = self.target(p, c)
            elif c in (0xF0, 0xF1) and depth and stack[depth - 1][1] + 1 == (b[p + 1] or 256):
                p = self.target(p, c); depth -= c == 0xF1
            else: p += 1 + COMMANDS[c][0]
        return False

    def words(self, channel):
        out = []; seen, _d = Tracks(self.b, {0: self.starts[channel]}).walk()
        for p in sorted(seen):
            c = seen[p]; k = sort(c); n = LENGTHS[c % 11]
            if k == 'note': w = '%-2s %d' % (TONES[c // 11], n)
            elif k in ('tie', 'rest'): w = {'tie': 'goes on', 'rest': 'silence'}[k] + ' %d' % n
            elif k == 'end': w = 'ends'
            else:
                x = list(self.b[p + 1:p + 1 + COMMANDS[c][0]])
                if c in SIGNED: i = SIGNED[c]; x[i] -= 256 * (x[i] > 127)
                w = COMMANDS[c][1].format(*x)
                if c in (0xE8, 0xE9): w = w.replace('tempo to', 'tempo to %.1f' % beats(x[-2] | x[-1] << 8)).replace('tempo', 'tempo %.1f' % beats(x[-2] | x[-1] << 8)) if c == 0xE8 else 'tempo to %.1f in %d' % (beats(x[1] | x[2] << 8), x[0])
                elif c == 0xEA: w += ' %d' % (x[0] | x[1] << 8)
                elif c == 0xEB: w = 'depth of the reverb to %d in %d' % (x[1] | x[2] << 8, x[0])
                elif c == 0xFE: w += ' %d' % (x[0] | x[1] << 8)
                elif c in (0xEE, 0xEF, 0xF0, 0xF1, 0xEC): w += ' %04X' % self.target(p, c)
            out.append((p, w))
        return out


def beats(t): return t * CLOCK / 65536 * 60 / 48


class Song(Tracks):
    """'AKAO', number, length, kind of reverb, when it was made (six bytes in decimal), channels as bits, a place for each channel counted from behind itself."""
    def __init__(self, b, at=0):
        if b[at:at + 4] != b'AKAO': raise ValueError('no song at %X' % at)
        self.number, self.length, self.reverb = struct.unpack_from('<3H', b, at + 4); self.made = b[at + 10:at + 16]; self.whole = bytes(b[at:at + 16 + self.length]); b = b[at + 16:at + 16 + self.length]; self.mask = u32(b, 0); starts = {}; p = 4
        for c in range(24):
            if self.mask >> c & 1: starts[c] = p + 2 + u16(b, p); p += 2
        super().__init__(b, starts, 'song %d' % self.number); self.head = p

    @property
    def date(self): return '19%02X-%02X-%02X %02X:%02X:%02X' % tuple(self.made)

    def left(self):
        """Bytes that no channel reads, without the drum tables."""
        r, drums = self.reached(); r.update(range(self.head))
        for d in drums: r.update(range(d, d + 60))
        return [p for p in range(self.length) if p not in r]


def midi(tracks, title=''):
    """A MIDI file: a track for each channel; more than 16 go to a second port. Loop markers where the song begins again."""
    def var(n):
        o = [n & 127]; n >>= 7
        while n: o.append(n & 127 | 128); n >>= 7
        return bytes(reversed(o))
    def chunk(ev):
        out = bytearray(); t = 0
        for when, _o, data in sorted(ev, key=lambda e: (e[0], e[1])): out += var(when - t) + data; t = when
        return b'MTrk' + struct.pack('>I', len(out) + 4) + bytes(out) + b'\x00\xff\x2f\x00'
    head = [(0, 0, b'\xff\x03' + var(len(title)) + title.encode('ascii', 'replace'))]; parts = []; loops = []; plays = {c: tracks.play(c) for c in tracks.starts}
    for c, (ev, loop) in plays.items():
        ch = c % 16; out = [(0, 0, b'\xff\x21\x01' + bytes([c // 16])), (0, 1, bytes([0xB0 | ch, 10, 64]))]; program = None; loops += [loop] if loop else []
        for t, kind, x in ev:
            if kind == 'note': key, n, legato = x; key = min(127, key); out += [(t, 5, bytes([0x90 | ch, key, 100])), (t + n, 1, bytes([0x80 | ch, key, 0]))]
            elif kind == 'drum': out += [(t, 3, bytes([0xC0 | ch, x[0] & 127])), (t, 3, bytes([0xB0 | ch, 11, min(127, x[1] >> 7 & 127), ])), (t, 3, bytes([0xB0 | ch, 10, x[2] & 127]))]
            elif kind in (0xA1, 0xF4): out.append((t, 2, bytes([0xC0 | ch, x[0] & 127])))
            elif kind == 0xA3: out.append((t, 2, bytes([0xB0 | ch, 7, x[0] & 127])))
            elif kind == 0xA8: out.append((t, 2, bytes([0xB0 | ch, 11, x[0] & 127]))); program = x[0]
            elif kind == 0xA9: a = program if program is not None else 100; n = x[0] or 256; out += [(t + i, 2, bytes([0xB0 | ch, 11, int(a + (x[1] - a) * i / n) & 127])) for i in range(1, n + 1, max(1, n // 24))]; program = x[1]
            elif kind == 0xAA: out.append((t, 2, bytes([0xB0 | ch, 10, x[0] & 127])))
            elif kind == 0xE8: head.append((t, 2, b'\xff\x51\x03' + int(6e7 / max(4, beats(x[0] | x[1] << 8))).to_bytes(3, 'big')))
            elif kind == 0xE9: head.append((t + (x[0] or 256), 2, b'\xff\x51\x03' + int(6e7 / max(4, beats(x[1] | x[2] << 8))).to_bytes(3, 'big')))
            elif kind == 0xFD and x[0]: head.append((t, 2, bytes([0xFF, 0x58, 4, max(1, x[1]), {96: 1, 48: 2, 24: 3, 12: 4}.get(x[0], 2), 24, 8])))
            elif kind in (0xC2, 0xC3): out.append((t, 2, bytes([0xB0 | ch, 91, 80 if kind == 0xC2 else 0])))
        parts.append(chunk(out))
    if loops: e, s = collections.Counter(loops).most_common(1)[0][0]; head += [(s, 1, b'\xff\x06\x09loopStart'), (e, 1, b'\xff\x06\x07loopEnd')]
    parts.insert(0, chunk(head)); return b'MThd' + struct.pack('>IHHH', 6, 1, len(parts), 48) + b''.join(parts)


class Sound:
    def __init__(self, g): self.g = g

    def instruments(self, second=False):
        """[(first byte, repeat, eight bytes of the envelope, twelve pitches of the sixth octave)]; the second set stands behind the 53rd and is for the last battle."""
        b = self.g.read('SOUND/INSTR%s.DAT' % ('2' if second else '')); return [(*struct.unpack_from('<2I', b, 64 * i), b[64 * i + 8:64 * i + 16], struct.unpack_from('<12I', b, 64 * i + 16)) for i in range(75 if second else 128)]

    def waves(self, second=False): b = self.g.read('SOUND/INSTR%s.ALL' % ('2' if second else '')); return u32(b, 0), b[16:16 + u32(b, 4)]

    def wave(self, i, second=False):
        """(samples, place of the repeat, samples a second of the note C of the sixth octave) or None."""
        s, l, _e, pitch = self.instruments(second)[i]; base, b = self.waves(second)
        if not pitch[0] or not base <= s < base + len(b): return None
        v, _loop = wave(b[s - base:]); r = (l - s) // 16 * 28; return v, r if 0 <= r < len(v) else None, 44100 * pitch[0] / 4096

    def effects(self):
        b = self.g.read('SOUND/EFFECT.ALL'); d = b[4096:]
        return {i: Tracks(d, {c: u16(b, 4 * i + 2 * c) for c in (0, 1) if u16(b, 4 * i + 2 * c) != 0xFFFF}, 'sound %d' % i) for i in range(1024) if b[4 * i:4 * i + 4] != b'\xff\xff\xff\xff'}

    def files(self):
        yield from sorted(self.g.sizes)

    def songs(self):
        """{(number, sum): (Song, [places])} from every file of the disc, packed or not."""
        def find_all():
            out = {}
            for n in self.files():
                if n.startswith('MOVIE/') and n.endswith(('.STR', '.MOV')) or n.endswith(('.MIM', '.BSX', '.MAP', '.BOT', '.TIM')): continue
                b = self.g.read(n); packed = len(b) > 20 and 16 < u32(b, 0) <= len(b) - 4 < u32(b, 0) + 2048 and not n.startswith('SOUND/')
                if packed and not n.endswith('.SND'):
                    try: b = F.lzs(b)
                    except (IndexError, ValueError): pass
                q = b.find(b'AKAO')
                while q >= 0:
                    if q + 16 < len(b) and 0 < u16(b, q + 4) < 100 and b[q + 10] == 0x96: s = Song(b, q); out.setdefault((s.number, hashlib.sha1(s.b).hexdigest()[:8]), (s, []))[1].append(n)
                    q = b.find(b'AKAO', q + 4)
            return dict(sorted(out.items(), key=lambda e: e[0]))
        return self.g.kept('songs', find_all)


def numbered(g):
    """{number a song calls itself: the first Song of the disc with it} (39 and 45 come in two states)."""
    def make():
        out = {}
        for (n, _h), (song, _places) in Sound(g).songs().items(): out.setdefault(n, song)
        return out
    return g.kept('songs by number', make)


def song_numbers(g): return sorted(numbered(g))


def turns(song):
    """{place behind a C8, where a repeat begins: (how far its counter matters, the place that closes it)}, counted from the song's first byte behind its head: to the end when C9 closes it, not at all when CA does unless F0 or F1 leaves it at a number."""
    seen, _drums = song.walk(); out = {}
    for at in (p for p, c in seen.items() if c == 0xC8):
        p, deep, far = at + 1, 0, 0
        while p in seen and sort(seen[p]) != 'end':
            c = seen[p]
            if c == 0xC8: deep += 1
            elif deep: deep -= c in (0xC9, 0xCA)
            elif c == 0xC9: far = 0x10000; break
            elif c == 0xCA: break
            elif c in (0xF0, 0xF1): far = max(far, song.b[p + 1] + 1)
            p += 1 + (COMMANDS[c][0] if sort(c) == 'command' else 0)
        out[at + 1] = far, p
    return out


class Driver:
    """The game's own sound program on the bench (r3000.py), playing into the chip (spu.py): what comes out is what its commands, envelopes,
    slides and times make, not a description of them. Sounds without the chip's echo; a `chip` that has one gets it from the game's own routines, for whole
    songs (`tools/psx_songs.py`: `begin`, `step`, `state`); the memory it empties (800388E8) is the chip's own here."""
    SONG, TRACKS, LONG, AT, KEPT = 0x8009A108, 0x80096608, 0x108, 0x80180000, 0x80083580         # which channels play, what the program keeps of each; where a song is put here, and where 80029AF0 copies what stands behind its head and plays it
    STEP = 44100 * 0x43D1 / 4233600                                             # samples between two steps of the program: root counter 2 counts 43D1h eighths of the clock

    BATTLE = 8, 'FIELD/4SBWY_1.DAT'                                              # the song most orders of the fields give their battles (command F6; tools/battle_songs.py), and a field that has it

    def __init__(self, g, chip=None, battle=False, song=None):
        """``battle``: a chip with the echo that the battle's song leaves behind; the song itself is stopped. ``song``: (its number, a field that has it) where it is not song 8."""
        chip = chip or (spu.quick(True) if battle else None); self.g = g; self.m = m = r3000.Machine(); m.load(0x80010000, g.main); m.r[28] = 0x80062D44; self.chip = chip or spu.Spu(); m.io = self.chip.io; m.hooks[0x800388E8] = lambda m: 0; b = g.read('SOUND/INSTR.ALL')
        self.chip.load(u32(b, 0), b[16:16 + u32(b, 4)]); m.write(0x80075F28, g.read('SOUND/INSTR.DAT')); m.write(0x80089580, g.read('SOUND/EFFECT.ALL'))      # as 8002988C leaves them
        gp = m.at(0x80062D44); m.w[gp + 0x230 >> 2] = 0x80089580; m.w[gp + 0x240 >> 2] = 0x8008A580; m.call(0x800294BC)
        self.song = song or self.BATTLE
        if battle: self.room()

    def room(self):
        """The echo is a matter of the song that plays: its kind stands in the song's head (80029AF0), how loud it is in a command (A8h and on). So the battles' song begins and is stopped."""
        number, field = self.song; b = F.lzs(self.g.read(field)); at = b.find(b'AKAO' + struct.pack('<H', number)); self.whole = b[at:at + 16 + u16(b, at + 6)]; self.music()
        for _ in range(45): self.step()
        self.ask(0xF0)
        for _ in range(20): self.step()

    def music(self):
        """The battle's song from its beginning, as loud as the battle has it. Its waves are the ones that are always there."""
        self.m.write(self.AT, self.whole); self.ask(0x10, self.AT)

    def begin(self, n):
        """The song that calls itself n, as a field begins it (request 10h of 8002DA7C), as loud as can be (C0h)."""
        song = numbered(self.g)[n]; m = self.m; m.write(self.AT, song.whole); self.far = turns(song); self.ask(0x10, self.AT); self.ask(0xC0, 0x7F); self.step()                 # requests are answered at the next step

    def ask(self, what, *values):
        m = self.m; m.h[m.at(0x8009A000) >> 1] = what
        for k, v in enumerate(values): m.w[m.at(0x8009A004 + 4 * k) >> 2] = v
        m.call(0x8002DA7C)

    def step(self): self.m.call(0x800308D4)

    def state(self):
        """Where the song's channels stand, None once all have ended (800308D4 counts their rests, two bytes in one halfword; 80033224, 80033264 and 80033420 their repeats)."""
        import psx_songs
        return psx_songs.where(self.m, self.m.w[self.m.at(self.SONG) >> 2], self.TRACKS, self.LONG, (0x56,), 0xB8, 0xBA, self.KEPT, self.far)

    def effect(self, number, longest=6.0):
        """[(left, right)] at 44,100 a second of a sound, from its first sample to its last that is heard."""
        m, chip = self.m, self.chip; m.h[m.at(0x8009A000) >> 1] = 0x30; m.w[m.at(0x8009A004) >> 2] = m.w[m.at(0x8009A008) >> 2] = number; m.call(0x8002DA7C); out = []; due = 0.0; begun = chip.begun
        while len(out) < longest * 44100:
            m.call(0x800308D4); due += self.STEP; n = int(due); due -= n; out += chip.run(n)
            if chip.begun > begun and all(v.env.phase == 'off' for v in chip.voices) and len(out) > 44100 * .2: break
        heard = [i for i, p in enumerate(out) if abs(p[0]) > 8 or abs(p[1]) > 8]
        return out[heard[0]:heard[-1] + 1] if heard else []


def check(g):
    s = Sound(g); ok = True
    def say(good, text):
        nonlocal ok
        ok &= bool(good); print('%s %s' % ('ok  ' if good else 'BAD ', text))
    songs = s.songs(); left = 0; bad = []; n = notes = 0; looped = 0; used = set()
    for (k, h), (x, places) in songs.items():
        rest = x.left(); left += len(rest); n += len(x.starts)
        if any(x.b[p] for p in rest if p < x.length - 4): bad.append((k, len(rest)))
        for c in x.starts:
            ev, loop = x.play(c); notes += sum(e[1] == 'note' for e in ev); looped += loop is not None; used |= {e[2][0] for e in ev if e[1] in (0xA1, 'drum', 0xF4)}
        midi(x, x.name)
    say(True, '%d songs (%d numbers), %d channels, %d notes, %d channels that begin again; bytes nobody reads: %d%s' % (len(songs), len({k for k, _h in songs}), n, notes, looped, left, '; in songs %s' % bad if bad else ''))
    e = s.effects(); data = len(g.read('SOUND/EFFECT.ALL')) - 4096; r = set()
    for x in e.values(): a, d = x.reached(); r |= a; [r.update(range(q, q + 60)) for q in d]; midi(x, x.name)
    say(max(r) < data, '%d of 1024 sounds, %d bytes of %d read' % (len(e), len(r), data))
    for second in (False, True):
        base, b = s.waves(second); w = [s.wave(i, second) for i in range(len(s.instruments(second)))]; say(sum(x is not None for x in w) > 0, 'instruments%s: %d with a wave of %d, %d bytes of waves' % (' (last battle)' if second else '', sum(x is not None for x in w), len(w), len(b)))
    say(all(s.wave(i) or s.wave(i - 53, True) for i in used if i < 128), 'instruments the songs ask for: %d, each has a wave' % len(used)); return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); ap.add_argument('disc'); ap.add_argument('--check', action='store_true'); ap.add_argument('--list', action='store_true'); ap.add_argument('--song', type=int); ap.add_argument('--channel', type=int); ap.add_argument('--out'); a = ap.parse_args(); g = F.Game(a.disc); s = Sound(g)
    if a.check: sys.exit(0 if check(g) else 1)
    if a.list:
        for (n, h), (x, places) in s.songs().items(): print('%3d  %s  %5d bytes, %2d channels, reverb %d, made %s; %d files: %s' % (n, h, x.length, len(x.starts), x.reverb, x.date, len(set(places)), ', '.join(sorted({p.split('.')[0] for p in places})[:6])))
    if a.song is not None:
        for (n, _h), (x, _p) in s.songs().items():
            if n == a.song:
                for c in x.starts:
                    if a.channel in (None, c): print('channel', c); print('\n'.join('  %04X  %s' % w for w in x.words(c)))
                break
    if a.out:
        def save(name, data): p = os.path.join(a.out, name); os.makedirs(os.path.dirname(p), exist_ok=True); open(p, 'wb').write(data)
        for (n, h), (x, _p) in s.songs().items(): save('songs/song%02d_%s.mid' % (n, h), midi(x, x.name))
        for i, x in s.effects().items(): save('sounds/sound%04d.mid' % i, midi(x, x.name))
        for second in (False, True):
            for i in range(len(s.instruments(second))):
                w = s.wave(i, second)
                if w: save('instruments/%s%03d.wav' % ('last_' if second else '', i + 53 * second), wav(w[0], int(w[2]), w[1]))


if __name__ == '__main__': main()
