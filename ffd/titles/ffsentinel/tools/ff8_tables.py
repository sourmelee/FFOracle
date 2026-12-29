#!/usr/bin/env python3
"""Final Fantasy VIII, PlayStation: the tables of the kernel by the names of `schemas/ff8_psx.json`.

  python3 -B tools/ff8_tables.py DISC --check              every table fills its part of the kernel to the byte; every text place ends inside its text part
  python3 -B tools/ff8_tables.py DISC --list               the tables
  python3 -B tools/ff8_tables.py DISC --table magic [--row 19]    rows in words
  python3 -B tools/ff8_tables.py DISC --text 55            a text part, line by line

Read-only. Fields called unknown or noted "open" are printed as numbers.
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff8_psx as X
from ff8_junction import Kernel

SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'schemas', 'ff8_psx.json')
SIZES = {'u8': 1, 'u16': 2, 'u24': 3, 'u32': 4}


class Tables:
    def __init__(self, disc, schema=None):
        self.schema = schema or json.load(open(SCHEMA)); self.kernel = Kernel(disc.read('root/128')); self.words = disc.words; self.tables = self.schema['tables']

    def size(self, f): t = f['type']; return int(t[3:-1]) if '[' in t else SIZES[t]

    def row(self, name, i):
        """{field: value} of a row; texts are read, lists are bytes."""
        t = self.tables[name]; b = self.kernel.row(t['part'], t['record'], i); out = {}
        for f in t['fields']:
            n = self.size(f); v = b[f['at']:f['at'] + n]
            if '[' in f['type']: out[f['name']] = bytes(v)
            else:
                v = int.from_bytes(v, 'little'); out[f['name']] = self.text(t['text'], v) if f.get('text') else v
        return out

    def text(self, part, place):
        if place == 0xFFFF: return ''
        return X.letters(self.kernel.b[self.kernel.at[part] + place:], self.words)

    def rows(self, name): return [self.row(name, i) for i in range(self.tables[name]['count'])]

    def bits(self, kind, v): names = self.schema['bitsets'][kind]; return 'none' if kind == 'buttons' and v == 0xFFFF else ', '.join((names[i] if i < len(names) and names[i] else 'bit %d' % i) for i in range(32) if v >> i & 1)

    def shown(self, name, i):
        t = self.tables[name]; row = self.row(name, i); out = []
        for f in t['fields']:
            v = row[f['name']]
            if f['name'] == 'name': continue
            if isinstance(v, bytes): v = v.hex(' ')
            elif f.get('bits'): v = self.bits(f['bits'], v) or '-'
            elif f['name'] == 'kind': v = '%d (%s)' % (v, self.schema['words']['kinds'].get(str(v), '?'))
            out.append('%s %s' % (f['name'], v))
        return '%3d %-18s %s' % (i + t.get('first', 0), row.get('name', ''), '; '.join(out))

    def check(self):
        """Problems: a table that does not end with its part, fields that overlap or leave a gap, a text place outside its part."""
        bad = []
        for name, t in self.tables.items():
            k = self.kernel; have = k.at[t['part'] + 1] - k.at[t['part']]
            if t['record'] * t['count'] != have: bad.append('%s: %d x %d is not %d' % (name, t['count'], t['record'], have))
            at = 0
            for f in sorted(t['fields'], key=lambda f: f['at']):
                if f['at'] != at: bad.append('%s: %s at %d, expected %d' % (name, f['name'], f['at'], at))
                at = f['at'] + self.size(f)
            if at != t['record']: bad.append('%s: fields end at %d of %d' % (name, at, t['record']))
            for f in t['fields']:
                if f.get('text'):
                    limit = k.at[t['text'] + 1] - k.at[t['text']]
                    for i in range(t['count']):
                        p = struct.unpack_from('<H', k.row(t['part'], t['record'], i), f['at'])[0]
                        if p != 0xFFFF and p >= limit: bad.append('%s %d: %s points to %d of %d' % (name, i, f['name'], p, limit))
        return bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--list', action='store_true'); A.add_argument('--table'); A.add_argument('--row', type=int); A.add_argument('--text', type=int)
    a = A.parse_args(); T = Tables(X.Disc(a.disc))
    if a.check:
        bad = T.check(); named = sum(1 for t in T.tables.values() for f in t['fields'] if not f['name'].startswith(('unknown', 'rest')) and f.get('note') != 'open'); every = sum(len(t['fields']) for t in T.tables.values())
        print('\n'.join(bad) or 'ok: %d tables fill their parts; %d of %d fields have a meaning' % (len(T.tables), named, every)); return bool(bad)
    if a.list:
        for name, t in T.tables.items(): print('%-20s part %2d, %3d x %3d  %s' % (name, t['part'], t['count'], t['record'], t['label']))
    if a.table:
        for i in ([a.row] if a.row is not None else range(T.tables[a.table]['count'])): print(T.shown(a.table, i))
    if a.text is not None:
        k = T.kernel; b = k.b[k.at[a.text]:k.at[a.text + 1]]; p = 0
        while p < len(b):
            e = b.index(b'\0', p) if b'\0' in b[p:] else len(b)
            if e > p: print('%5d %s' % (p, X.letters(b[p:e], T.words).replace('\n', ' / ')))
            p = e + 1


if __name__ == '__main__':
    sys.exit(main())
