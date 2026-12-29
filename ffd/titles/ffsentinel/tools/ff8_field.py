#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: a field's second file: its parts, its texts and its script.

  python3 -B tools/ff8_field.py DISC --check                 every field: the script's parts fill it, every script begins and ends as it must, the stack agrees on every path
  python3 -B tools/ff8_field.py DISC --list                  the fields with their names, entities, scripts and texts
  python3 -B tools/ff8_field.py DISC --show 64 [--entity 3]  the scripts of a field in words
  python3 -B tools/ff8_field.py DISC --count                 how often each command is used
  python3 -B tools/ff8_field.py DISC --commands              the catalogue: every command with its name, what it takes, how sure
  python3 -B tools/ff8_field.py DISC --texts 64              the texts of a field
  python3 -B tools/ff8_field.py DISC --ground 64             its walking ground, ways out and door lines
  python3 -B tools/ff8_field.py DISC --bench                 the meter of chance battles through the game's routine and through ours

A field is three files (`field/3n`, `3n+1`, `3n+2`). The second, packed, is loaded at 800E1000: twelve places, then the parts. Part 10 is the script, part 8 the texts.
Commands and what they do to the stack: schemas/ff8_field_script.json. Evidence: docs/games/ff8-psx-field.md.
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X

BASE = 0x800E1000
SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'schemas', 'ff8_field_script.json')
#: the four kinds of entity in the order the script lists them, with the byte of the header that counts each and the size of its record in memory
KINDS = (('line', 1, 0x1A0), ('door', 0, 0x18C), ('background', 2, 0x1B4), ('figure', 3, 0x264))


def decode(word):
    """80037B7C: a command with a number in it (the top byte is the command, 24 signed bits the number) or a command alone."""
    if word >> 24: n = word & 0xFFFFFF; return word >> 24, n - (1 << 24) if n & 0x800000 else n
    return word, None


class Script:
    def __init__(self, b, schema=None):
        self.b = b; self.schema = schema or json.load(open(SCHEMA)); self.counts = b[:4]; table, code = struct.unpack_from('<HH', b, 4); self.problems = []; self.notes = []
        n = sum(self.counts)
        if not 8 + 2 * n <= table <= code <= len(b): raise ValueError('not a script: %d entities, table at %d, commands at %d, %d bytes' % (n, table, code, len(b)))
        if 8 + 2 * n != table: self.problems.append('%d entities, but the table of scripts begins at %d' % (n, table))
        words = struct.unpack_from('<%dH' % n, b, 8); kinds = [name for name, byte, _ in KINDS for _ in range(self.counts[byte])]
        self.entities = [(kind, w >> 7, (w & 0x7F) + 1) for kind, w in zip(kinds, words)]                        # (kind, its first script, how many)
        self.table = struct.unpack_from('<%dH' % ((code - table) // 2), b, table); self.words = struct.unpack_from('<%dI' % ((len(b) - code) // 4), b, code)
        if (code - table) % 2 or (len(b) - code) % 4: self.problems.append('the parts do not fill the script')
        self.starts = [t & 0x7FFF for t in self.table]

    def script(self, k):
        """(first command, one past the last) of script k."""
        a = self.starts[k]; later = [s for s in self.starts if s > a]; return a, min(later) if later else len(self.words)

    def check(self):
        C = self.schema['commands']; one = set(self.schema['one_value']); used = collections.Counter()
        for kind, first, n in self.entities:
            if first + n > len(self.table): self.problems.append('an entity names script %d of %d' % (first + n - 1, len(self.table)))
        for a in sorted(set(self.starts)):
            b = min([s for s in self.starts if s > a] or [len(self.words)]); seg = [decode(w) for w in self.words[a:b]]
            if not seg: continue
            self.walked = getattr(self, 'walked', 0) + 1
            if seg[0][0] != 5: self.problems.append('script at %d begins with %X' % (a, seg[0][0]))
            if seg[-1][0] != 6: self.notes.append('script at %d ends with command %X, not with the end' % (a, seg[-1][0]))
            depth = {}; todo = [(0, 0)]
            while todo:
                pc, d = todo.pop()
                while True:
                    if not 0 <= pc < len(seg): self.notes.append('script at %d: a jump leaves the script (to %d)' % (a, a + pc)); break
                    if pc in depth:
                        if depth[pc] != d: (self.notes if any(o_ == 0x5F for o_, _ in seg) else self.problems).append(     # 05F leaves its two values on the stack (its routine does not take them off)
                            'script at %d: two paths meet at %d with %d and %d on the stack' % (a, a + pc, depth[pc], d))
                        break
                    depth[pc] = d; o, p = seg[pc]; used[o] += 1; e = C.get('%03X' % o)
                    if e is None: self.problems.append('command %X at %d is not in the table' % (o, a + pc)); break
                    if (p is not None) != e['inline']: self.problems.append('command %X at %d %s a number' % (o, a + pc, 'has' if p is not None else 'lacks'))
                    d += (0 if p in one else -1) if o == 1 else e['stack']
                    if d < 0: self.problems.append('script at %d: the stack runs empty at %d' % (a, a + pc)); break
                    if o == 6:
                        if d: self.problems.append('script at %d ends at %d with %d on the stack' % (a, a + pc, d))
                        break
                    if o == 2: pc += p; continue
                    if o == 3: todo.append((pc + p, d))
                    pc += 1
        return used

    def words_of(self, k, texts=()):
        """Script k in words: values are folded into the command that takes them, in the order they were pushed."""
        C = self.schema['commands']; ops = self.schema['operations']; one = set(self.schema['one_value']); a, b = self.script(k); out = []; stack = []
        seg = [decode(w) for w in self.words[a:b]]; targets = {i + p for i, (o, p) in enumerate(seg) if o in (2, 3)}
        PUSH = {8: 't%d', 10: 'byte[%d]', 12: 'word[%d]', 14: 'long[%d]', 16: 'sbyte[%d]', 17: 'sword[%d]', 18: 'slong[%d]', 19: 'entity %d'}; POP = {9: 't%d', 11: 'byte[%d]', 13: 'word[%d]', 15: 'long[%d]'}

        def flush():
            for at, e in stack: out.append('%6d  push %s' % (at, e))
            del stack[:]
        for i, (o, p) in enumerate(seg):
            at = a + i
            if i in targets: flush()
            e = C.get('%03X' % o, {}); name = e.get('name') or 'command %03X' % o
            if o == 7: stack.append((at, str(p))); continue
            if o in PUSH: stack.append((at, PUSH[o] % p)); continue
            if o == 1 and 0 <= p < len(ops):
                if p in one and stack: at0, x = stack.pop(); stack.append((at0, '-' + x if p == 5 and x.isdigit() else '%s(%s)' % (ops[p], x))); continue
                if p not in one and len(stack) >= 2: (_, y), (at0, x) = stack.pop(), stack.pop(); stack.append((at0, '(%s %s %s)' % (x, ops[p], y))); continue
                flush(); out.append('%6d  operate %s' % (at, ops[p])); continue
            take = -e['stack'] if e.get('stack') and e['stack'] < 0 and o != 6 else 0
            if take > len(stack): flush(); args = None
            else: args = [x for _, x in stack[len(stack) - take:]] if take else []; del stack[len(stack) - take:]; flush()
            if o in POP: out.append('%6d  %s = %s' % (at, POP[o] % p, args[0] if args else '(the top value)'))
            elif o == 3: out.append('%6d  unless %s: go to %d' % (at, args[0] if args else '(the top value)', a + i + p))
            elif o == 2: out.append('%6d  go to %d' % (at, a + i + p))
            else:
                shown = '(%s)' % ', '.join(args) if args else ' (takes %d)' % take if args is None else ''
                text = ''
                if args and '%03X' % o in self.schema.get('texts', ()) and len(args) > 1 and args[1].lstrip('-').isdigit() and int(args[1]) < len(texts): text = '  "%s"' % texts[int(args[1])].replace('\n', ' / ')[:70]
                out.append('%6d  %s%s%s%s' % (at, name, ' [%d]' % p if p is not None and o > 0x13 else ' %d' % p if p is not None else '', ' ' + shown if shown.startswith('(') and p is not None and o > 0x13 else shown, text))
        flush(); return out


class Field:
    def __init__(self, disc, n, schema=None):
        self.number = n; name = 'field/%d' % (3 * n + 1); self.empty = not disc.packed(name); self.b = b = disc.read(name) if self.empty else disc.unpacked(name)
        if self.empty: self.name = ''; self.parts = []; self.script = None; self.texts = []; self.odd = 'its second file is not packed and has no parts (%d bytes)' % len(b); return
        at = [p - BASE for p in struct.unpack_from('<12I', b)]
        if at[0] != 48 or sorted(at) != at or at[-1] > len(b): raise ValueError('field %d: places of the parts %s' % (n, at))
        self.parts = [b[at[k]:at[k + 1] if k < 11 else len(b)] for k in range(12)]; self.name = self.parts[0][:8].split(b'\0')[0].decode('ascii', 'replace')
        self.script = None; self.odd = ''; t = self.parts[8]; self.texts = []
        try: self.script = Script(self.parts[10], schema) if len(self.parts[10]) >= 8 else None
        except ValueError as e: self.odd = str(e)
        if len(t) >= 4:
            k = struct.unpack_from('<I', t)[0] // 4; self.texts = [X.letters(t[p:], disc.words) for p in struct.unpack_from('<%dI' % k, t)]


    def ground(self):
        """The walking ground (part 2): ([three corners (x, y, z, fourth word) for each triangle], [its three neighbours, -1 none], bytes left over).
        The fourth word of a corner is its z again in 92 of 100; with an odd count two more bytes follow that are not zero (read by nothing found)."""
        m = self.parts[2]
        if len(m) < 4: return [], [], m
        n = struct.unpack_from('<I', m)[0]
        if 4 + 30 * n > len(m): raise ValueError('field %d: %d triangles do not fit %d bytes' % (self.number, n, len(m)))
        return [[struct.unpack_from('<4h', m, 4 + 24 * i + 8 * k) for k in range(3)] for i in range(n)], [struct.unpack_from('<3h', m, 4 + 24 * n + 6 * i) for i in range(n)], m[4 + 30 * n:]

    def views(self):
        """The views of the field (part 1; one, on 14 fields two): for each a dict with the rows of the turning ('matrix', 4,096 is one), the 'place' added after the turning, a 'shift' of the picture
        (two numbers; zero in all but three views), the 'zoom' (the distance of the screen from the eye) and a 'last' number (zero, or the zoom again; open). The first 32 bytes are the console's own
        form of a matrix with a place; the number at 18 repeats the ninth of the matrix and is read by nothing."""
        p = self.parts[1]; out = []
        for k in range(len(p) // 40):
            v = struct.unpack_from('<10h3i2h2H', p, 40 * k); out.append({'matrix': (v[0:3], v[3:6], v[6:9]), 'repeat': v[9], 'place': v[10:13], 'shift': v[13:15], 'zoom': v[15], 'last': v[16]})
        return out

    @staticmethod
    def see(view, point):
        """Where a point of the field falls on the picture: (across, down, how far from the eye), counted from the middle of the picture, or None behind the eye. The point is turned by the
        view's matrix, moved by its place, and divided by its distance times the zoom, as the console's geometry unit does (routines 800406A4, 80040734, 800408E4 take the view as it is)."""
        c = [sum(view['matrix'][i][j] * point[j] for j in range(3)) / 4096 + view['place'][i] for i in range(3)]
        return None if c[2] <= 0 else (c[0] * view['zoom'] / c[2] - view['shift'][0], c[1] * view['zoom'] / c[2] - view['shift'][1], c[2])

    def ways(self):
        """The ways out that stand in part 0 (twelve places of 32 bytes at 64h; scripts add more with command 0E4): the line to step over, the place of arrival (x, y, triangle), the field, four words that are open, and the facing on arrival, a byte that stands four times. 7FFFh as the field ends the list."""
        out = []
        for i in range(12):
            w = struct.unpack_from('<16h', self.parts[0], 0x64 + 32 * i)
            if w[9] == 0x7FFF: break
            out.append({'line': (w[0:3], w[3:6]), 'arrival': w[6:9], 'field': w[9], 'open': w[10:], 'facing': self.parts[0][0x64 + 32 * i + 28], 'facings': tuple(self.parts[0][0x64 + 32 * i + 28:0x64 + 32 * i + 32])})
        return out

    def doors(self):
        """The lines of the doors in part 0 (twelve places of 16 bytes at 1E4h): two ends and the number of the door, FFh for none."""
        out = []
        for i in range(12):
            t = struct.unpack_from('<6hBBh', self.parts[0], 0x1E4 + 16 * i)
            if t[6] != 0xFF: out.append({'line': (t[0:3], t[3:6]), 'door': t[6], 'open': t[7:]})
        return out

    def chances(self):
        """Battles met by chance: (the rate, the four battles), from parts 5 and 6; None when the field has none."""
        if len(self.parts[5]) != 4 or len(self.parts[6]) != 8 or not any(self.parts[6]): return None
        return self.parts[5][0], struct.unpack('<4H', self.parts[6])


#: the numbers of fields as scripts and ways out use them: a table of 16 bits in the field program (root/2 unpacked) gives the place of the field's three files in the list.
#: The table is used from 800C2568 (800980xx, the loader); its first 72 entries would lie in the list of files before it, so the numbers begin at 72. 0 is "not on this disc" (the first field, a test room, stands in).
FIRST_NUMBER, LAST_NUMBER = 72, 981                                                                    # the table follows the list of fields: 16 bits for each number from 72 on


def numbers(disc):
    """{number of a field: which of this disc's fields it is} for the fields that are on the disc (or on any of them, for `ff8_psx.Game`)."""
    if isinstance(disc, X.Game): return dict(disc.numbers)
    b = disc.unpacked('root/2'); out = {}; place, many = disc.places['field']; NUMBERS = place + 8 * many - 2 * FIRST_NUMBER
    for i in range(FIRST_NUMBER, LAST_NUMBER + 1):
        v = struct.unpack_from('<H', b, NUMBERS + 2 * i)[0]
        if v or i == FIRST_NUMBER: out[i] = v
    return out



def chance(disc):
    """The field program's 256 bytes of chance, and the address of the byte that says how far they are read. Both stand elsewhere on each disc (behind the list of fields, whose length differs);
    the routine that takes from them, 800A2EA4, has the same place on all four and names them."""
    b = disc.unpacked('root/2'); w = [struct.unpack_from('<I', b, 0x800A2EA4 - 0x80098000 + 4 * i)[0] for i in range(8)]; low = lambda v: (v & 0xFFFF ^ 0x8000) - 0x8000
    if [v >> 16 for v in w] != [0x3C03, 0x9062, 0x0004, 0x2442, 0xA062, 0x3C02, 0x9063, 0x2442]: raise ValueError('800A2EA4 is not the routine of chance')
    at = ((w[5] & 0xFFFF) << 16) + low(w[7]) - 0x80098000; return b[at:at + 256], ((w[0] & 0xFFFF) << 16) + low(w[1])


class Walk:
    """800A5D28, once for every frame the leader walks: the meter of chance battles. `step` gives the battle that starts, or None."""
    def __init__(self, table, rate, battles, meter=0, danger=0, last=0, at=0, lap=0, pick=0):
        self.table, self.rate, self.battles = table, rate, battles; self.meter, self.danger, self.last, self.at, self.lap, self.pick = meter, danger, last, at, lap, pick

    def step(self, speed, half=False, none=False, busy=False):
        """`speed`: the leader's speed (command 03D); `half`, `none`: the party abilities Enc-Half and Enc-None; `busy`: a change of place is on its way, a fade runs, or the script has switched battles off."""
        if busy or none: return None
        self.meter += self.rate >> 1 if half else self.rate
        if self.meter <= 0x100: return None
        self.meter &= 0xFF; self.danger = (self.danger + int(speed / 1348)) & 0xFFFF
        self.at = (self.at + 1) & 0xFF
        if self.at == 0: self.lap = (self.lap + 13) & 0xFF
        if (self.table[self.at] + self.lap) & 0xFF >= self.danger: return None
        self.danger = 0; self.pick = (self.pick + 1) & 0xFF; r = self.table[self.pick]; b = self.battles
        for limit, battle in ((0x80, b[0]), (0xC0, b[1]), (0xF0, b[2])):                              # 128, 64, 48 and 16 chances in 256; a battle is not met twice running, the next in the list is taken
            if r < limit and battle != self.last: self.last = battle; return battle
        self.last = b[3]; return b[3]


def bench_chances(disc, n=3000, say=print, seed=8):
    """The meter of chance battles through the field program's own routine and through `Walk`."""
    import random
    import r3000
    m = r3000.Machine(); m.load(0x80010000, disc.program()); m.write(0x8005F0F0, bytes(0x8008E958 - 0x8005F0F0)); two = disc.unpacked('root/2'); m.load(0x80098000, two); m.write(0x80098000 + len(two), bytes(0x20000)); m.r[28] = 0x8005EC24
    table = chance(disc)[0]; rng = random.Random(seed); bad = 0; state, figures, rates, battles = 0x801E0000, 0x801E1000, 0x801E4000, 0x801E4010
    m.write(0x800562C4, struct.pack('<I', state)); m.write(0x80085224, struct.pack('<I', figures)); m.write(0x801E4020, struct.pack('<II', rates, battles)); m.write(0x800C71F4, struct.pack('<I', 0x801E4020)); m.write(0x800C720C, struct.pack('<I', 0x801E4024))
    g16 = lambda a: struct.unpack('<H', m.bytes(a, 2))[0]
    for case in range(n // 50):
        w = Walk(table, rng.choice((4, 6, 8, 12, rng.randrange(256))), [rng.randrange(1024) for _ in range(4)], rng.randrange(257), rng.randrange(40), rng.randrange(1024), rng.randrange(256), rng.randrange(256), rng.randrange(256))
        if rng.random() < .3: w.battles[1] = w.battles[0]
        m.write(rates, bytes([w.rate, 0, 0, 0])); m.write(battles, struct.pack('<4H', *w.battles)); m.write(0x8005F164, struct.pack('<H', w.meter)); m.write(0x8005F0FE, struct.pack('<H', w.danger)); m.write(0x8005F120, struct.pack('<H', w.last))
        m.b[m.at(0x8005F151)] = w.at; m.b[m.at(0x8005F150)] = w.lap; m.b[m.at(0x8005F103)] = w.pick; leader = rng.randrange(4); m.write(0x8005F148, struct.pack('<I', leader))
        for k in range(50):
            speed = rng.choice((2048, 4096, 6000, rng.randrange(0x7FFF))); half, none = rng.random() < .3, rng.random() < .05; busy = rng.random() < .05
            m.write(figures + 0x264 * leader + 0x1FE, struct.pack('<H', speed)); m.b[m.at(0x80078DF8)] = (4 if half else 0) | (8 if none else 0) | rng.choice((0, 1, 2)); m.b[m.at(0x800704A8)] = 1 if busy else 0; m.write(0x800704AA, b'\xee\xee'); m.b[m.at(0x8005F130)] = 0
            m.call(0x800A5D28); real = g16(0x800704AA) if m.b[m.at(0x800704A8)] == 3 else None; own = w.step(speed, half, none, busy)
            ok = real == own and (g16(0x8005F164), g16(0x8005F0FE), g16(0x8005F120), m.b[m.at(0x8005F151)], m.b[m.at(0x8005F150)], m.b[m.at(0x8005F103)]) == (w.meter, w.danger, w.last, w.at, w.lap, w.pick); bad += not ok
            if not ok and bad < 4: say('step %d of case %d: the game %s, ours %s' % (k, case, real, own))
            if not ok: break
    say('%s %d walks of 50 frames: the meter, the danger and the battle met are %s' % ('BAD ' if bad else 'ok  ', n // 50, 'not the same in %d' % bad if bad else 'the same as in the game')); return not bad


def fields(disc):
    """Every field of the disc, read once and kept with it: many readers go through them all."""
    if not hasattr(disc, 'kept_fields'): schema = json.load(open(SCHEMA)); disc.kept_fields = [Field(disc, n, schema) for n in range(len([k for k in disc.files if k.startswith('field/')]) // 3)]
    return list(disc.kept_fields)


def check(disc):
    bad = []; notes = []; used = collections.Counter(); n = scripts = commands = texts = 0
    for f in fields(disc):
        if f.empty or f.script is None: notes.append('field %d%s has no script%s' % (f.number, ' (%s)' % f.name if f.name else '', ': ' + f.odd if f.odd else '')); continue
        s = f.script; u = s.check() if not s.problems else collections.Counter(); used += u; n += 1; scripts += getattr(s, 'walked', 0); commands += len(s.words); texts += len(f.texts)
        try:
            tri, nb, rest = f.ground()
            if len(rest) != (2 if len(tri) % 2 else 0): bad.append('field %d %s: %d bytes after the walking ground' % (f.number, f.name, len(rest)))
            for i, t in enumerate(nb):
                if any(not (x == -1 or 0 <= x < len(nb)) for x in t): bad.append('field %d %s: triangle %d names a neighbour that is not there' % (f.number, f.name, i)); break
                if any(x != -1 and i not in nb[x] for x in t): notes.append('field %d %s: triangle %d names a neighbour that does not name it back' % (f.number, f.name, i))
            if len(f.parts[0]) != 676: bad.append('field %d %s: part 0 has %d bytes' % (f.number, f.name, len(f.parts[0])))
        except ValueError as e: bad.append(str(e))
        bad += ['field %d %s: %s' % (f.number, f.name, p) for p in s.problems]; notes += ['field %d %s: %s' % (f.number, f.name, p) for p in s.notes]
    return n, scripts, commands, texts, used, bad, notes


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc')
    for flag in ('--check', '--list', '--count', '--commands', '--bench'): A.add_argument(flag, action='store_true')
    A.add_argument('--show', type=int); A.add_argument('--entity', type=int); A.add_argument('--texts', type=int); A.add_argument('--ground', type=int)
    a = A.parse_args(); d = X.Disc(a.disc)
    if a.check or a.count:
        n, scripts, commands, texts, used, bad, notes = check(d)
        if a.count:
            C = json.load(open(SCHEMA))['commands']
            for o, k in sorted(used.items()): print('%03X %-18s %7d  stack %+d' % (o, C['%03X' % o].get('name') or '', k, C['%03X' % o]['stack'] or 0))
            return 0
        print('\n'.join(bad[:30] + ['note: ' + x for x in notes[:60]])); print('%s: %d fields with a script, %d scripts, %d commands, %d texts; %d of %d commands of the table are used; %d notes' % ('BAD' if bad else 'ok', n, scripts, commands, texts, len(used), len(json.load(open(SCHEMA))['commands']), len(notes)))
        return 1 if bad else 0
    if a.bench: return 0 if bench_chances(d) else 1
    if a.commands:
        for k, e in json.load(open(SCHEMA))['commands'].items(): print('%s %-38s %s%2d  used %6d  %-6s %s' % (k, e.get('name') or '-', 'n ' if e['inline'] else '  ', e['stack'] or 0, e['used'], e['sure'].split(':')[0][:6], e.get('what') or ''))
    if a.list:
        for f in fields(d): print('%3d %-9s %s' % (f.number, f.name or '-', 'empty' if f.script is None else '%s; %d scripts, %d commands, %d texts' % (', '.join('%d %ss' % (f.script.counts[byte], name) for name, byte, _ in KINDS), len(f.script.table), len(f.script.words), len(f.texts))))
    if a.ground is not None:
        f = Field(d, a.ground); tri, nb, rest = f.ground(); print('field %d "%s": %d triangles; %d ways out in part 0, %d door lines' % (f.number, f.name, len(tri), len(f.ways()), len(f.doors())))
        N = numbers(d); mine = [k for k, v in N.items() if v == f.number]; print('  its number: %s' % (mine[0] if mine else 'none'))
        for w in f.ways(): print('  way out to field %d%s over %s - %s, arriving at (%d, %d) on triangle %d, more %s' % (w['field'], ' "%s"' % Field(d, N[w['field']]).name if w['field'] in N else ' (not on this disc)', *w['line'], *w['arrival'], w['open']))
        for w in f.doors(): print('  door %d at %s - %s' % (w['door'], *w['line']))
        for i, (t, x) in enumerate(zip(tri, nb)): print('%4d %s neighbours %s' % (i, ' '.join('(%d, %d, %d)' % c[:3] for c in t), x))
    if a.texts is not None:
        for i, t in enumerate(Field(d, a.texts).texts): print('%3d %r' % (i, t))
    if a.show is not None:
        f = Field(d, a.show); print('field %d "%s"' % (f.number, f.name))
        for i, (kind, first, n) in enumerate(f.script.entities):
            if a.entity not in (None, i): continue
            for k in range(first, first + n): print('%s %d, script %d (%d of its own)%s:' % (kind, i, k, k - first, ', marked' if f.script.table[k] & 0x8000 else '')); print('\n'.join(f.script.words_of(k, f.texts)))


if __name__ == '__main__':
    sys.exit(main())
