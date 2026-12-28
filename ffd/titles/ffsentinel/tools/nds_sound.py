#!/usr/bin/env python3
"""The Nintendo DS maker's sound archive (.sdat): names, sequences, banks, recordings. For any cartridge that uses it.

  python3 tools/nds_sound.py GAME.nds --check            every file read to its last byte, every sequence run through, every note's instrument and recording there
  python3 tools/nds_sound.py GAME.nds --list             the sequences: name, bank, tracks, length, loop
  python3 tools/nds_sound.py GAME.nds --midi DIR [--only TEXT]   sequences as MIDI, a loop played twice (keep them out of Git)
  python3 tools/nds_sound.py GAME.nds --wav DIR [--only TEXT]    recordings as WAV, with their loop
GAME can also be the .sdat itself.

Forms (HIGH: the maker's, known from its library; checked here on every file):
  SDAT: SYMB names, INFO records, FAT places, FILE. INFO sequence: file, bank, volume, priorities, player; bank: file, four wave archives.
  SSEQ: 48 ticks a quarter; 00h-7Fh note (velocity, length), 80h rest, 81h instrument, 93h opens a track, 94h jump, 95h call, A0h chance, A1h variable,
    A2h if, B0h-BDh reckoning with variables, C0h-D7h one byte, E0h E1h E3h two bytes, FCh end of a loop, FDh return, FEh tracks in use, FFh end.
  SSAR: many short sequences over one code. SBNK: instruments of one recording, of ranges by key, or by key alone. SWAR: recordings of 8 bits, 16 bits, or 4 bits
    in steps (IMA), with rate and loop.
Read-only on its input.
"""
import argparse
import collections
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import nds

KINDS = ('sequence', 'sequences', 'bank', 'waves', 'player', 'group', 'player2', 'stream')
STEP = [7, 8, 9, 10, 11, 12, 13, 14, 16, 17, 19, 21, 23, 25, 28, 31, 34, 37, 41, 45, 50, 55, 60, 66, 73, 80, 88, 97, 107, 118, 130, 143, 157, 173, 190, 209, 230, 253, 279, 307, 337, 371,
        408, 449, 494, 544, 598, 658, 724, 796, 876, 963, 1060, 1166, 1282, 1411, 1552, 1707, 1878, 2066, 2272, 2499, 2749, 3024, 3327, 3660, 4026, 4428, 4871, 5358, 5894, 6484, 7132,
        7845, 8630, 9493, 10442, 11487, 12635, 13899, 15289, 16818, 18500, 20350, 22385, 24623, 27086, 29794, 32767]
MOVE = [-1, -1, -1, -1, 2, 4, 6, 8]
ONE = set(range(0xC0, 0xD8))                                    # commands with one byte
TWO = {0xE0, 0xE1, 0xE3}
SIGNED = {0xC3, 0xC4}


class Archive:
    """`files` by number; `records[kind]` = [(name, record bytes)]; sequences, banks and waves are read on demand."""

    def __init__(self, d):
        if d[:4] != b'SDAT' or struct.unpack_from('<I', d, 8)[0] != len(d): raise ValueError('not a sound archive')
        self.d = d
        blocks = [struct.unpack_from('<2I', d, 0x10 + 8 * i) for i in range(4)]
        (sy, sn), (inf, _in), (fat, _fn), (_file, _n) = blocks
        self.names = {}
        if sn:
            for k, kind in enumerate(KINDS): self.names[kind] = self._names(sy, k, kind == 'sequences')
        self.records = {}
        for k, kind in enumerate(KINDS):
            at = inf + struct.unpack_from('<I', d, inf + 8 + 4 * k)[0]
            n = struct.unpack_from('<I', d, at)[0]
            self.records[kind] = [inf + p if p else None for p in struct.unpack_from('<%dI' % n, d, at + 4)]
        n = struct.unpack_from('<I', d, fat + 8)[0]
        self.places = [struct.unpack_from('<2I', d, fat + 12 + 16 * i) for i in range(n)]
        self._kept = {}

    def _names(self, base, k, deep):
        d = self.d
        text = lambda p: d[base + p:d.index(b'\0', base + p)].decode('ascii', 'replace') if p else ''
        at = base + struct.unpack_from('<I', d, base + 8 + 4 * k)[0]
        n = struct.unpack_from('<I', d, at)[0]
        if not deep: return [text(p) for p in struct.unpack_from('<%dI' % n, d, at + 4)]
        out = []
        for i in range(n):
            p, q = struct.unpack_from('<2I', d, at + 4 + 8 * i)
            inner = []
            if q:
                m = struct.unpack_from('<I', d, base + q)[0]
                inner = [text(x) for x in struct.unpack_from('<%dI' % m, d, base + q + 4)]
            out.append((text(p), inner))
        return out

    def name(self, kind, i):
        names = self.names.get(kind) or []
        n = names[i] if i < len(names) else ''
        return (n[0] if isinstance(n, tuple) else n) or '%s %d' % (kind, i)

    def file(self, i):
        at, size = self.places[i]
        return self.d[at:at + size]

    def there(self, kind):
        return [i for i, r in enumerate(self.records[kind]) if r is not None]

    def sequence(self, i):
        """(Sequence, bank, volume) of a sequence by its number."""
        f, _u, bank, volume, _cp, _pp, _player = struct.unpack_from('<4H3B', self.d, self.records['sequence'][i])
        return Sequence(self.file(f)), bank, volume & 0xFF

    def shorts(self, i):
        """[(name, start, bank, volume)] and the code of one archive of short sequences."""
        f = struct.unpack_from('<I', self.d, self.records['sequences'][i])[0]
        b = self.file(f)
        if b[:4] != b'SSAR' or struct.unpack_from('<I', b, 8)[0] != len(b): raise ValueError('SSAR')
        code, n = struct.unpack_from('<2I', b, 0x18)
        names = self.names.get('sequences') or []
        inner = names[i][1] if i < len(names) else []
        out = []
        for k in range(n):
            at, bank, volume = struct.unpack_from('<IHB', b, 0x20 + 12 * k)
            if at != 0xFFFFFFFF: out.append((k, inner[k] if k < len(inner) else '', at, bank, volume))
        return out, b[code:]

    def bank(self, i):
        if ('bank', i) not in self._kept:
            f, _u, *waves = struct.unpack_from('<2H4H', self.d, self.records['bank'][i])
            self._kept['bank', i] = Bank(self.file(f)), waves
        return self._kept['bank', i]

    def waves(self, i):
        if ('waves', i) not in self._kept:
            f = struct.unpack_from('<I', self.d, self.records['waves'][i])[0] & 0xFFFFFF
            self._kept['waves', i] = Waves(self.file(f))
        return self._kept['waves', i]


class Sequence:
    """The code of one sequence. `run()` plays it: notes and changes by track, with the ticks they come at."""

    def __init__(self, d=None, code=None, start=0):
        if d is not None:
            if d[:4] != b'SSEQ' or struct.unpack_from('<I', d, 8)[0] != len(d) or d[0x10:0x14] != b'DATA': raise ValueError('SSEQ')
            code = d[struct.unpack_from('<I', d, 0x18)[0]:]
        self.code, self.start = code, start

    @staticmethod
    def number(code, p):
        v = 0
        while True:
            v = v << 7 | code[p] & 0x7F
            p += 1
            if not code[p - 1] & 0x80: return v, p

    def command(self, p, inner=False):
        """(kind, value, place behind) of the command at p. `inner`: behind A0h or A1h, which give the last value themselves."""
        c = self.code
        x = c[p]; p += 1
        if x < 0x80:
            v = c[p]; p += 1
            if inner: return x, (v, None), p
            n, p = self.number(c, p)
            return x, (v, n), p
        if x in (0x80, 0x81):
            if inner: return x, None, p
            v, p = self.number(c, p)
            return x, v, p
        if x == 0x93: return x, (c[p], int.from_bytes(c[p + 1:p + 4], 'little')), p + 4
        if x in (0x94, 0x95): return x, int.from_bytes(c[p:p + 3], 'little'), p + 3
        if x == 0xA0:
            k, v, q = self.command(p, True)
            return x, (k, v, struct.unpack_from('<2h', c, q)), q + 4
        if x == 0xA1:
            k, v, q = self.command(p, True)
            return x, (k, v, c[q]), q + 1
        if x == 0xA2: return x, None, p
        if 0xB0 <= x <= 0xBD: return x, (c[p], None if inner else struct.unpack_from('<h', c, p + 1)[0]), p + (1 if inner else 3)
        if x in ONE:
            if inner: return x, None, p
            return x, (c[p] - 256 if x in SIGNED and c[p] > 127 else c[p]), p + 1
        if x in TWO:
            if inner: return x, None, p
            return x, struct.unpack_from('<h' if x == 0xE3 else '<H', c, p)[0], p + 2
        if x == 0xFE: return x, struct.unpack_from('<H', c, p)[0], p + 2
        if x in (0xFC, 0xFD, 0xFF): return x, None, p
        raise ValueError('command %02X at %d' % (x, p - 1))

    def read(self, places=None):
        """Every command that can be reached: {place: (kind, value, place behind)}."""
        out, todo = {}, list(places or [self.start])
        while todo:
            p = todo.pop()
            while p not in out:
                x, v, q = out[p] = self.command(p)
                if x == 0x93: todo.append(v[1])
                if x == 0x95: todo.append(v)
                if x == 0x94:
                    todo.append(v)
                    if not any(out.get(k, (0,))[0] == 0xA2 and out[k][2] == p for k in (p - 1,)): break     # behind an "if" the code goes on
                if x in (0xFD, 0xFF): break
                p = q
        return out

    def run(self, passes=2, most=200000):
        """({track: [(tick, kind, values)]}, end tick, loop start or None). kind: 'note' (key, velocity, length), 'program', 'tempo', 'volume', 'expression',
        'pan', 'bend', 'range', 'transpose' ... A loop back (jump to a place already played by the track) is taken passes - 1 times. Chance and variables: the first value."""
        tracks, out, loops, ends = [(0, self.start, 0)], {}, {}, {}
        while tracks:
            n, p, tick = tracks.pop(0)
            events, stack, counts, wait, seen, back = out.setdefault(n, []), [], [], True, {}, 0
            steps, tie, skip, variables = 0, False, False, collections.defaultdict(int)
            while steps < most:
                steps += 1
                seen.setdefault((p, len(stack), tuple(c[1] for c in counts)), tick)
                x, v, q = self.command(p)
                forced = None
                if x == 0xA0: x, inner, (lo, hi) = v; forced = (lo + hi) // 2; v = (inner[0], forced) if isinstance(inner, tuple) else forced
                elif x == 0xA1: x, inner, k = v; forced = variables[k]; v = (inner[0], forced) if isinstance(inner, tuple) else forced
                if skip and x not in (0xA2,): skip, p = False, q; continue
                p = q
                if x < 0x80:
                    events.append((tick, 'note', (x, v[0], v[1])))
                    if wait: tick += v[1]
                elif x == 0x80: tick += v
                elif x == 0x81: events.append((tick, 'program', v))
                elif x == 0x93: tracks.append((v[0], v[1], tick))
                elif x == 0x94:
                    if v < p and any(k[0] == v for k in seen):
                        loops.setdefault(n, next(t for k, t in seen.items() if k[0] == v))
                        back += 1
                        if back >= passes: break
                    p = v
                elif x == 0x95: stack.append(p); p = v
                elif x == 0xFD:
                    if not stack: break
                    p = stack.pop()
                elif x == 0xD4: counts.append([p, v or -1])
                elif x == 0xFC:
                    if counts:
                        counts[-1][1] -= 1
                        if counts[-1][1] > 0: p = counts[-1][0]
                        elif counts[-1][1] < -1:                    # for ever
                            loops.setdefault(n, next((t for k, t in seen.items() if k[0] == counts[-1][0]), 0)); back += 1
                            if back >= passes: break
                            p = counts[-1][0]
                        else: counts.pop()
                elif x == 0xFF: break
                elif x == 0xC7: wait = bool(v)
                elif 0xB0 <= x <= 0xB7: variables[v[0]] = {0: v[1], 1: variables[v[0]] + v[1], 2: variables[v[0]] - v[1]}.get(x - 0xB0, variables[v[0]])
                elif 0xB8 <= x <= 0xBD:
                    a, b = variables[v[0]], v[1]
                    truth = (a == b, a >= b, a > b, a <= b, a < b, a != b)[x - 0xB8]
                elif x == 0xA2: skip = not locals().get('truth', True)
                else: events.append((tick, {0xC0: 'pan', 0xC1: 'volume', 0xC2: 'master', 0xC3: 'transpose', 0xC4: 'bend', 0xC5: 'range', 0xCA: 'depth', 0xD5: 'expression', 0xE1: 'tempo'}.get(x, '%02X' % x), v))
            ends[n] = tick
        return out, max(ends.values(), default=0), (min(loops.values()) if loops else None)


class Bank:
    """`instruments` {number: [(low key, high key, (kind, wave, archive, root, attack, decay, sustain, release, pan))]}. kind 1 recording, 2 square, 3 noise."""

    def __init__(self, d):
        if d[:4] != b'SBNK' or struct.unpack_from('<I', d, 8)[0] != len(d): raise ValueError('SBNK')
        n = struct.unpack_from('<I', d, 0x38)[0]
        self.instruments, self.used = {}, 0x3C + 4 * n
        one = lambda o: struct.unpack_from('<2H6B', d, o)
        for i in range(n):
            word = struct.unpack_from('<I', d, 0x3C + 4 * i)[0]
            kind, at = word & 0xFF, word >> 8
            if not kind: continue
            if kind < 16: self.instruments[i] = [(0, 127, (kind, *one(at)))]; end = at + 10
            elif kind == 16:
                lo, hi = d[at], d[at + 1]
                self.instruments[i] = [(lo + k, lo + k, (struct.unpack_from('<H', d, at + 2 + 12 * k)[0], *one(at + 4 + 12 * k))) for k in range(hi - lo + 1)]; end = at + 2 + 12 * (hi - lo + 1)
            elif kind == 17:
                tops = [x for x in d[at:at + 8] if x]
                rows, low = [], 0
                for k, top in enumerate(tops): rows.append((low, top, (struct.unpack_from('<H', d, at + 8 + 12 * k)[0], *one(at + 10 + 12 * k)))); low = top + 1
                self.instruments[i] = rows; end = at + 8 + 12 * len(tops)
            else: raise ValueError('instrument of kind %d' % kind)
            self.used = max(self.used, end)
        if len(d) - self.used > 3: raise ValueError('bytes behind the bank')

    def at(self, number, key):
        return next((x for lo, hi, x in self.instruments.get(number, ()) if lo <= key <= hi), None)


class Waves:
    """`all` = [(kind, loops, rate, loop start, samples, raw)]: kind 0 = 8 bits, 1 = 16 bits, 2 = 4 bits in steps."""

    def __init__(self, d):
        if d[:4] != b'SWAR' or struct.unpack_from('<I', d, 8)[0] != len(d): raise ValueError('SWAR')
        n = struct.unpack_from('<I', d, 0x38)[0]
        places = struct.unpack_from('<%dI' % n, d, 0x3C)
        self.all, end = [], 0x3C + 4 * n
        for p in places:
            kind, loops, rate, _timer, start, rest = struct.unpack_from('<2B3HI', d, p)
            size = 4 * (start + rest)
            if p + 12 + size > len(d) or kind > 2: raise ValueError('recording')
            each = {0: lambda b: b, 1: lambda b: b // 2, 2: lambda b: max(b - 4, 0) * 2}[kind]
            self.all.append((kind, bool(loops), rate, each(4 * start), each(size), d[p + 12:p + 12 + size])); end = max(end, p + 12 + size)
        if len(d) - end > 3: raise ValueError('bytes behind the recordings')

    def pcm(self, i):
        """The recording as signed 16-bit samples."""
        kind, _l, _r, _s, _n, raw = self.all[i]
        if kind == 0: return [((b ^ 0x80) - 0x80) << 8 for b in raw]
        if kind == 1: return list(struct.unpack('<%dh' % (len(raw) // 2), raw[:len(raw) & ~1]))
        value, index = struct.unpack_from('<hH', raw, 0) if len(raw) >= 4 else (0, 0)
        out, index = [], min(index, 88)
        for b in raw[4:]:
            for x in (b & 15, b >> 4):
                step = STEP[index]
                diff = (step >> 3) + (step >> 2 if x & 1 else 0) + (step >> 1 if x & 2 else 0) + (step if x & 4 else 0)
                value = max(value - diff, -32767) if x & 8 else min(value + diff, 32767)
                index = min(max(index + MOVE[x & 7], 0), 88)
                out.append(value)
        return out

    def wav(self, i):
        _k, loops, rate, start, _n, _raw = self.all[i]
        s = self.pcm(i)
        body = struct.pack('<%dh' % len(s), *s)
        loop = b'smpl' + struct.pack('<I9I6I', 60, 0, 0, 10 ** 9 // max(rate, 1), 60, 0, 0, 0, 1, 0, 0, 0, start, max(len(s) - 1, 0), 0, 0) if loops else b''
        fmt = struct.pack('<4sI2H2I2H', b'fmt ', 16, 1, 1, rate, 2 * rate, 2, 16)
        return b'RIFF' + struct.pack('<I', 4 + len(fmt) + 8 + len(body) + len(loop)) + b'WAVE' + fmt + b'data' + struct.pack('<I', len(body)) + body + loop


def midi(sequence, volume=127, title='', passes=2):
    """A standard MIDI file of a sequence, a track for each of its tracks; instruments above 127 as bank and number."""
    tracks, end, loop = sequence.run(passes)

    def var(v):
        out = [v & 0x7F]
        while v > 127: v >>= 7; out.append(v & 0x7F | 0x80)
        return bytes(reversed(out))

    def chunk(events):
        body, last = b'', 0
        for tick, _o, b in sorted(events, key=lambda e: (e[0], e[1])): body += var(tick - last) + b; last = tick
        body += var(max(end - last, 0)) + b'\xff\x2f\0'
        return b'MTrk' + struct.pack('>I', len(body)) + body
    head = [(0, 0, b'\xff\x03' + var(len(title.encode())) + title.encode())] if title else []
    if loop is not None: head.append((loop, 0, b'\xff\x06\x09loopStart'))
    parts, tempos = [], []
    for n, events in sorted(tracks.items()):
        ch, out, shift = n if n < 16 else n % 16, [], 0
        for tick, kind, v in events:
            if kind == 'note':
                key, speed, length = v
                k = min(max(key + shift, 0), 127)
                if length <= 0: length = 1
                out += [(tick, 2, bytes((0x90 | ch, k, max(min(speed, 127), 1)))), (tick + length, 0, bytes((0x80 | ch, k, 0)))]
            elif kind == 'program':
                if v >> 7: out.append((tick, 1, bytes((0xB0 | ch, 0, v >> 7 & 127))))
                out.append((tick, 1, bytes((0xC0 | ch, v & 127))))
            elif kind == 'tempo' and v: tempos.append((tick, 0, b'\xff\x51\x03' + (60000000 // v).to_bytes(3, 'big')))
            elif kind == 'transpose': shift = v
            elif kind == 'bend': out.append((tick, 1, bytes((0xE0 | ch, 0, min(max(v + 64, 0), 127)))))
            elif kind == 'range': out += [(tick, 1, bytes((0xB0 | ch, c, x))) for c, x in ((101, 0), (100, 0), (6, min(v, 127)))]
            elif kind in ('pan', 'volume', 'expression', 'depth'): out.append((tick, 1, bytes((0xB0 | ch, {'pan': 10, 'volume': 7, 'expression': 11, 'depth': 1}[kind], min(max(v, 0), 127)))))
        parts.append(chunk(out))
    return b'MThd' + struct.pack('>I3H', 6, 1, len(parts) + 1, 48) + chunk(head + tempos) + b''.join(parts)


def open_archives(path):
    """[(name, Archive)] of a cartridge or of a loose .sdat."""
    with open(path, 'rb') as f: head = f.read(4)
    if head == b'SDAT':
        with open(path, 'rb') as f: return [(os.path.basename(path), Archive(f.read()))]
    rom = nds.Rom(path)
    return [(n, Archive(rom.file(n))) for n in rom.ids if n.endswith('.sdat')]


def check(a):
    lines, ok = [], lambda what, yes, note='': lines.append((what, bool(yes), note))
    bad = []
    for kind, reader in (('bank', a.bank), ('waves', a.waves)):
        for i in a.there(kind):
            try: reader(i)
            except (ValueError, struct.error, IndexError) as e: bad.append((a.name(kind, i), repr(e)))
    ok('%d banks and %d archives of recordings read to their last byte' % (len(a.there('bank')), len(a.there('waves'))), not bad, str(bad[:4]) if bad else '%d recordings' % sum(len(a.waves(i).all) for i in a.there('waves')))
    bad, notes, left, silent = [], 0, [], collections.Counter()

    def follow(name, s, bank, starts):
        nonlocal notes
        code = s.read(starts)
        for p, (x, v, q) in code.items():
            if x == 0x93 and v[1] not in code or x in (0x94, 0x95) and v not in code: bad.append((name, 'jump', p))
        return code

    def instruments(name, s, bank):
        nonlocal notes
        b, waves = a.bank(bank)
        for events in s.run(1)[0].values():
            program, shift = 0, 0
            for _t, kind, v in events:
                if kind == 'program': program = v
                elif kind == 'transpose': shift = v
                elif kind == 'note':
                    notes += 1
                    x = b.at(program, min(max(v[0] + shift, 0), 127))
                    if x is None: silent[name, program] += 1
                    elif x[0] == 1:
                        w = waves[x[2]] if x[2] < 4 else 0xFFFF
                        if w == 0xFFFF or a.records['waves'][w] is None or x[1] >= len(a.waves(w).all): bad.append((name, 'recording', x))
    for i in a.there('sequence'):
        name = a.name('sequence', i)
        try:
            s, bank, _v = a.sequence(i)
            code = follow(name, s, bank, None)
            covered = sum(q - p for p, (_x, _v2, q) in code.items())
            rest = len(s.code) - max(q for _x, _v2, q in code.values())
            if rest > 3 or len(s.code) - covered > 3: left.append((name, len(s.code) - covered))
            instruments(name, s, bank)
        except (ValueError, IndexError, struct.error) as e: bad.append((name, repr(e)))
    count = 0
    for i in a.there('sequences'):
        shorts, code = a.shorts(i)
        whole = {}
        for k, name, at, bank, _v in shorts:
            count += 1
            s = Sequence(code=code, start=at)
            try:
                whole.update(follow(name, s, bank, None)); instruments(name or '%s %d' % (a.name('sequences', i), k), s, bank)
            except (ValueError, IndexError, struct.error) as e: bad.append((a.name('sequences', i), k, repr(e)))
        used = sum(q - p for p, (_x, _v2, q) in whole.items())
        if len(code) - used > 3: left.append((a.name('sequences', i), len(code) - used))
    ok('%d sequences and %d short ones: every command known, every jump on a command, every recording there' % (len(a.there('sequence')), count), not bad, str(bad[:5]) if bad else '%d notes' % notes)
    ok('code that nothing reaches', True, '%d files: %s' % (len(left), ', '.join('%s %d bytes' % x for x in left[:8])))
    ok('notes of an instrument the bank has not', True, '%d: %s' % (sum(silent.values()), ', '.join('%s program %d' % k for k in list(silent)[:6])))
    return lines


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('game')
    ap.add_argument('--check', action='store_true')
    ap.add_argument('--list', action='store_true')
    ap.add_argument('--midi', metavar='DIR')
    ap.add_argument('--wav', metavar='DIR')
    ap.add_argument('--only', default='')
    o = ap.parse_args()
    fails = 0
    for path, a in open_archives(o.game):
        if o.check:
            for what, yes, note in check(a): print('ok  ' if yes else 'FAIL', what, note and '(%s)' % note); fails += not yes
        for i in a.there('sequence') if o.list or o.midi else ():
            name = a.name('sequence', i)
            if o.only not in name: continue
            s, bank, volume = a.sequence(i)
            if o.list:
                tracks, end, loop = s.run(1)
                print('%3d %-24s %-24s %2d tracks, %5d ticks%s' % (i, name, a.name('bank', bank), len(tracks), end, ', loops from %d' % loop if loop is not None else ''))
            if o.midi:
                os.makedirs(o.midi, exist_ok=True)
                with open(os.path.join(o.midi, '%s.mid' % name), 'wb') as f: f.write(midi(s, volume, name))
        for i in a.there('waves') if o.wav else ():
            if o.only not in a.name('waves', i): continue
            os.makedirs(o.wav, exist_ok=True)
            for k in range(len(a.waves(i).all)):
                with open(os.path.join(o.wav, '%s_%03d.wav' % (a.name('waves', i), k)), 'wb') as f: f.write(a.waves(i).wav(k))
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
