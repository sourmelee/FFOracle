#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the scripts of fields, battles and the world (kind 05), in words.

  python3 -B tools/ff9_script.py DISC --check                      every function of every script is read to the byte where the next begins
  python3 -B tools/ff9_script.py DISC --field 100 [--entry 3]      the scripts of a field (or --battle 67, --world 9000)
  python3 -B tools/ff9_script.py DISC --names                      the fields with the names their scripts carry
  python3 -B tools/ff9_script.py DISC --count                      which commands are used, and how often
  python3 -B tools/ff9_script.py --commands                        the commands

A script begins with `EV`, a number (2) and how many entries; the place's name (Shift-JIS, then in the game's letters) up to 80h; eight bytes for each entry: its place counted from 80h, its size, the bytes of its
own variables, marks. An entry: its kind (0 code, 1 region, 2 person), how many functions, for each its number and its place counted from the third byte; then the commands. A command is a byte (FFh: two); from
10h on one that takes arguments has a byte of marks behind it, a bit set for each argument that is an expression. Sizes and names: `schemas/ff9_script.json`; evidence: docs/games/ff9-psx-script.md.
"""
import argparse
import collections
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_text as T

S = json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'schemas', 'ff9_script.json'), encoding='utf-8'))
KIND = 5                                                                                             # the kind of a script in an archive
WORLD, FIELDS, BATTLES = 3, 4, 5                                                                     # folders
WIDTH = {'u8': 1, 'u16': 2, 'u24': 3}
COMMANDS = {int(k, 16): (v['name'], v['args']) for k, v in S['commands'].items()}
CONSTANTS = {0x7D: 2, 0x7E: 4}
Command = collections.namedtuple('Command', 'at op args to end')                                     # args: numbers, or lists of an expression's parts; to: places it can go to


class Script:
    def __init__(self, b):
        if b[:2] != b'EV' or b[2] != 2: raise ValueError('no script')
        self.b = b; self.entries = []; self.name = T.words(b, self._second(b), None, True) if b[4] else ''
        for i in range(b[3]):
            at, size, own, marks = struct.unpack_from('<HHBB', b, 0x80 + 8 * i); f = []
            if size:
                e = 0x80 + at; head = e + 2 + 4 * b[e + 1]; f = [(n, e + 2 + p) for n, p in (struct.unpack_from('<HH', b, e + 2 + 4 * j) for j in range(b[e + 1]))]
            self.entries.append({'at': 0x80 + at, 'size': size, 'own': own, 'marks': marks, 'kind': b[0x80 + at] if size else None, 'functions': f})
        self.end = max([e['at'] + e['size'] for e in self.entries] or [0x80])

    @staticmethod
    def _second(b):
        """Where the name stands in the game's own letters: behind the one in Shift-JIS, whose letters take two bytes."""
        p = 4
        while p < 0x80 and 0x81 <= b[p] <= 0x9F: p += 2
        return p

    # -- commands ----------------------------------------------------------------------------------------------------------------------------
    def expression(self, p):
        """(parts, place behind): a part is (what, value)."""
        b = self.b; out = []
        while True:
            t = b[p]; p += 1
            if t & 0x80:                                                                             # a variable: bank, kind, place
                if t & 0x20: n = b[p] | b[p + 1] << 8; p += 2
                else: n = b[p]; p += 1
                out.append(('var', (t & 3, t >> 2 & 7, n)))
            elif t == 0x7F: return out, p
            elif t in CONSTANTS: n = CONSTANTS[t]; v = int.from_bytes(b[p:p + n], 'little'); v = (v ^ 0x8000) - 0x8000 if n == 2 else ((v & 0x3FFFFFF) ^ 0x2000000) - 0x2000000; p += n; out.append(('number', v))
            elif t == 0x78: out.append(('of', (b[p], b[p + 1]))); p += 2
            elif t == 0x79: out.append(('mask', b[p])); p += 1
            elif t == 0x7A: out.append(('system', b[p])); p += 1
            elif t == 0x29: out.append(('each', b[p])); p += 1
            elif t == 0x5F: out.append(('who', b[p])); p += 1
            else: out.append(('do', t))

    def command(self, p):
        b = self.b; op = b[p]; q = p + 1; u16 = lambda a: struct.unpack_from('<H', b, a)[0]
        if op in (1, 2, 3): v, = struct.unpack_from('<h', b, q); return Command(p, op, (), (q + 2 + v,), q + 2)
        if op == 5: e, q = self.expression(q); return Command(p, op, (e,), (), q)
        if op == 6: n = b[q]; cases = [(u16(q + 3 + 4 * i), q + 3 + u16(q + 5 + 4 * i)) for i in range(n)]; other = q + 3 + u16(q + 1); return Command(p, op, (cases, other), tuple(t for _, t in cases) + (other,), q + 3 + 4 * n)
        if op in (0x0B, 0x0D):
            n = b[q] if op == 0x0B else u16(q); q += op == 0x0D; first, = struct.unpack_from('<h', b, q + 1); cases = [(first + i, q + u16(q + 5 + 2 * i)) for i in range(n)]; other = q + u16(q + 3); return Command(p, op, (cases, other), tuple(t for _, t in cases) + (other,), q + 5 + 2 * n)
        if op in (7, 8, 9): return Command(p, op, (b[q], b[q + 1]), (), q + 2)
        if op == 0x1C: return Command(p, op, (b[q + 1],), (), q + 2)                                # its byte of marks is never looked at
        if op == 0xFF: op = 0xFF00 | b[q]; q += 1
        if op not in COMMANDS: raise ValueError('command %02X at %X' % (op, p))
        spec = COMMANDS[op][1]
        if not spec: return Command(p, op, (), (), q)
        marks = b[q]; q += 1; out = []
        if op == 0x29: n = b[q]; q += 1; return Command(p, op, tuple(struct.unpack_from('<hh', b, q + 4 * i) for i in range(n)), (), q + 4 * n)
        for i, (kind, _name) in enumerate(spec):
            if kind == 'function': out.append(b[q]); q += 1
            elif marks >> i & 1: e, q = self.expression(q); out.append(e)
            else: n = WIDTH[kind]; out.append(int.from_bytes(b[q:q + n], 'little')); q += n
        if marks >> len(spec): raise ValueError('marks %02X for %d arguments at %X' % (marks, len(spec), p))
        return Command(p, op, tuple(out), (), q)

    def function(self, start, end):
        while start < end: c = self.command(start); yield c; start = c.end

    def functions(self):
        """(entry, number of the function, start, end): a function ends where the next begins; two may share their commands."""
        for i, e in enumerate(self.entries):
            starts = sorted({p for _, p in e['functions']}); behind = dict(zip(starts, starts[1:] + [e['at'] + e['size']]))
            for n, p in e['functions']: yield i, n, p, behind[p]

    def problems(self):
        """What is not as it should be: a function that does not end where the next begins, a jump into the middle of a command."""
        bad = []; done = set()
        for i, n, p, q in self.functions():
            if (p, q) in done: continue
            done.add((p, q)); starts = {q}; to = set()
            try:
                for c in self.function(p, q): starts.add(c.at); to.update(c.to); last = c.end
            except (ValueError, IndexError, struct.error) as x: bad.append('entry %d, function %d: %s' % (i, n, x)); continue
            if p < q and last != q: bad.append('entry %d, function %d ends at %X, not %X' % (i, n, last, q))
            bad += ['entry %d, function %d: a jump to %X' % (i, n, t) for t in to - starts]
        return bad

    # -- words -------------------------------------------------------------------------------------------------------------------------------
    def said(self, parts):
        """An expression as one would write it."""
        stack = []; pop = lambda: stack.pop() if stack else ('?', True); inner = lambda x: x[0] if x[1] else '(%s)' % x[0]; push = lambda t, whole=True: stack.append((t, whole))      # (words, stands alone)
        for what, v in parts:
            if what == 'var': bank, kind, n = v; push('%s %s %X%s' % (('saved', 'field', 'own', 'own')[bank], S['kinds'][kind], n >> 3 if kind < 2 else n, '.%d' % (n & 7) if kind < 2 else ''))
            elif what == 'number': push(str(v))
            elif what == 'of': push('%s of %s' % (S['fields'].get(str(v[1]), v[1]), S['who'].get(str(v[0]), 'number %d' % v[0])))
            elif what == 'mask': push(S['masks'][v] if v < 5 else 'mask %d' % v)
            elif what == 'system': push('<%s>' % S['system'].get(str(v), v))
            elif what == 'each': push("each one's %s" % S['fields'].get(str(v), v))
            elif what == 'who': push(S['who'].get(str(v), 'number %d' % v))
            else:
                k = '%02X' % v
                if k in S['operators']:
                    name, n = S['operators'][k]
                    if n == 1: push('%s %s' % (name, inner(pop())), False)
                    else: y, x = pop(), pop(); push('%s %s %s' % (inner(x), name, inner(y)), False)
                elif k in S['groups'] or k in S['calls']: name, n = (S['groups'].get(k) or S['calls'][k]); a = [pop()[0] for _ in range(n)][::-1]; push('%s(%s)' % (name, ', '.join(a)))
                else: push('[%s](%s)' % (k, pop()[0]))
        return ' ; '.join(t for t, _ in stack)

    def words(self, c, texts=None):
        name, spec = COMMANDS[c.op]
        if c.op == 5: return self.said(c.args[0])
        if c.op in (1, 2, 3): return '%s to %X' % (name, c.to[0])
        if c.op in (6, 0x0B, 0x0D): return '%s: %s; else %X' % (name, ', '.join('%d: %X' % q for q in c.args[0]), c.args[1])
        if c.op == 0x29: return 'corners ' + ' '.join('%d,%d' % q for q in c.args)
        if c.op == 0xC4 and not isinstance(c.args[0], list): v = c.args[1]; return 'world: %s = %s' % (S['world'].get(str(c.args[0]), c.args[0]), self.said(v) if isinstance(v, list) else v)
        out = []
        for (kind, label), v in zip(spec, c.args):
            if isinstance(v, list): s = '{%s}' % self.said(v)
            elif label in ('who', 'what') and kind == 'u8' and str(v) in S['who']: s = S['who'][str(v)]
            elif kind == 'u16' and label not in ('text', 'motion', 'body', 'field', 'thing', 'number', 'scene') and v > 0x7FFF: s = str(v - 0x10000)
            elif label == 'text' and texts and v < len(texts): s = '%d "%s"' % (v, texts.plain(v).replace('\n', ' / '))
            elif label == 'function': s = S['functions_of'].get(str(v), str(v)) if v > 10 or v < 2 else str(v)
            else: s = str(v)
            out.append('%s %s' % (label, s))
        return name + (': ' + ', '.join(out) if out else '')


def of(disc, folder, number):
    """The script of a field, battle or world file; None where there is none."""
    b = disc.read(folder, number)
    if b[:1] != b'\xDB': return None
    return next((Script(t) for path, _i, t in X.kinds(X.Archive(b)) if path[-1] == KIND), None)


def name_of(disc, folder, number):
    """The name a script carries, without reading the rest of the file; '' where it has none."""
    b = X.seek(disc, folder, number, KIND, 0x80); return T.words(b, Script._second(b), None, True) if b and b[4] else ''


FIELDS_OF = json.load(open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'data', 'ff9_fields.json'), encoding='utf-8'))      # what takes long to gather from four discs: `index` does it
TEXTS = FIELDS_OF['texts']


def texts(disc, field):
    """The list of texts of a field, by what other files say about it (kind 14h; gathered from the four discs in data/ff9_fields.json); for the few fields that none leads to, the list of the nearest field of the same place [MEDIUM]."""
    if not hasattr(disc, '_texts'): disc._texts = {f: int(n) for n, fields in TEXTS.items() for f in fields}; disc._lists = {}; disc._places = {}
    t = disc._texts; n = t.get(field)
    if n is None:
        if not disc._places: disc._places = {k: name_of(disc, FIELDS, k).split('/')[0] for k in set(disc.folders[FIELDS]) | {field}}
        near = min(((abs(k - field), k) for k in t if disc._places.get(k) == disc._places[field]), default=None); n = t[near[1]] if near else None
    if n not in disc.folders[2]: return None                                                         # it stands on another disc
    if n not in disc._lists: disc._lists[n] = T.Texts(next(iter(disc.archive(2, n).of(6).values())), False)
    return disc._lists.get(n)


def every(disc, folders=(WORLD, FIELDS, BATTLES)):
    for f in folders:
        for n in sorted(disc.folders[f]):
            s = of(disc, f, n)
            if s: yield f, n, s


def index(disc):
    """{'texts': {list: fields}, 'songs': {song: fields and scripts of the world that name it}, 'chance': {field: battles met by chance}, 'sure': {field: battles its scripts begin}, 'cards': {opponent at cards: fields}} of all files of a game."""
    out = {'texts': collections.defaultdict(list), 'songs': collections.defaultdict(set), 'chance': {}, 'sure': collections.defaultdict(set), 'cards': collections.defaultdict(set)}
    for f, n in sorted(disc.texts_of_fields().items()): out['texts'][n].append(f)
    for f, n, s in every(disc, (WORLD, FIELDS)):
        met = []
        for _e, _k, a, b in s.functions():
            for c in s.function(a, b):
                q = c.args
                if c.op in (0xC5, 0xC6, 0xC7, 0xC8) and isinstance(q[0], int) and isinstance(q[1], int) and q[0] >> 12 & 3 == 0 and q[0] >> 8 & 15 in (0, 7): out['songs'][q[1]].add(n)
                elif c.op == 0xAE and isinstance(q[0], int): out['cards'][q[0]].add(n)
                elif c.op == 0x3C: met += [v for v in q[1:] if isinstance(v, int) and v not in met]
                elif c.op in (0x2A, 0x8C) and isinstance(q[-1], int): out['sure'][n].add(q[-1])
        if met and f == FIELDS: out['chance'][n] = met
    return {k: {n: sorted(v) if k != 'chance' else v for n, v in sorted(d.items())} for k, d in out.items()}


def show(s, only=None, texts=None):
    print(s.name)
    for i, e in enumerate(s.entries):
        if only is not None and i != only or not e['size']: continue
        print('entry %d, %s, %d bytes of its own%s' % (i, S['entries'].get(str(e['kind']), e['kind']), e['own'], ', marks %d' % e['marks'] if e['marks'] else ''))
        for j, n, p, q in s.functions():
            if j != i: continue
            print('  function %d (%s)' % (n, S['functions_of'].get(str(n), 'called')))
            for c in s.function(p, q): print('    %04X %s' % (c.at, s.words(c, texts)))


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc', nargs='?'); A.add_argument('--check', action='store_true'); A.add_argument('--field', type=int); A.add_argument('--battle', type=int); A.add_argument('--world', type=int); A.add_argument('--entry', type=int)
    A.add_argument('--names', action='store_true'); A.add_argument('--count', action='store_true'); A.add_argument('--commands', action='store_true')
    a = A.parse_args()
    if a.commands:
        for op, (name, args) in sorted(COMMANDS.items()): print('%02X %-24s %s%s' % (op, name, ', '.join('%s %s' % tuple(q) for q in args), '   | ' + S['commands']['%02X' % op]['note'] if S['commands']['%02X' % op].get('note') else ''))
    if not a.disc: return
    d = X.Disc(a.disc)
    if a.check:
        bad = []; n = f = 0
        for folder, number, s in every(d): n += 1; f += sum(1 for _ in s.functions()); bad += ['%d/%d: %s' % (folder, number, p) for p in s.problems()]
        print('\n'.join(bad[:40]) or 'ok: %d scripts with %d functions, each read to its end' % (n, f)); return bool(bad)
    if a.names:
        for _f, n, s in every(d, (FIELDS,)): print('%4d %s' % (n, s.name))
    if a.count:
        c = collections.Counter(x.op for _f, _n, s in every(d) for p, q in {(p, q) for _i, _n, p, q in s.functions()} for x in s.function(p, q))
        for op, n in c.most_common(): print('%6d %02X %s' % (n, op, COMMANDS[op][0]))
    for folder, number in ((FIELDS, a.field), (BATTLES, a.battle), (WORLD, a.world)):
        if number is not None:
            s = of(d, folder, number); lines = None
            if folder == BATTLES: t = d.archive(folder, number).of(6); lines = T.Texts(next(iter(t.values())), True) if t else None
            if folder == FIELDS: lines = texts(d, number)
            show(s, a.entry, lines)


if __name__ == '__main__':
    sys.exit(main())
