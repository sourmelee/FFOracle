#!/usr/bin/env python3
"""Final Fantasy IX, PlayStation: the tables of the programs and the records of the battles, by the names of `schemas/ff9_psx.json`.

  python3 -B tools/ff9_tables.py DISC --check                     every record is covered to the byte, every name and help line is a whole line, every battle's record ends where its counts say
  python3 -B tools/ff9_tables.py DISC --list                      the tables
  python3 -B tools/ff9_tables.py DISC --table items [--row 1]    rows in words
  python3 -B tools/ff9_tables.py DISC --battle 67                 the groups, monsters and attacks of a battle
  python3 -B tools/ff9_tables.py DISC --monsters                  every different monster of the disc

Read-only. Fields called unknown or rest, or noted "open", are printed as numbers. Evidence: docs/games/ff9-psx-tables.md.
"""
import argparse
import json
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff9_psx as X
import ff9_text as T

SCHEMA = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'schemas', 'ff9_psx.json')
FORMS = {'u8': 'B', 's8': 'b', 'u16': 'H', 's16': 'h', 'u32': 'I'}
BATTLE = 0x800A7000
MENU = 0x801EDF00
BASES = {'main': 0x80010000, '0/11': BATTLE}
BATTLES, RECORD, TEXTS = 5, 0x10, 6                                                                  # the folder of the battles; the kinds of their record and their texts
AIMS = {0: 'anyone', 1: 'one of us', 2: 'one of them', 3: 'anyone or a side', 6: 'us or them', 7: 'all of us', 8: 'all of them', 11: 'one by chance', 12: 'everyone', 13: 'oneself', 15: 'none'}


def form(type):
    """struct form and count of a field's type."""
    many = int(type[type.index('[') + 1:-1]) if '[' in type else 0
    return FORMS[type.split('[')[0]], many


def width(type): f, many = form(type); return struct.calcsize('<%d%s' % (many or 1, f))


def values(fields, b):
    """{name: value} of a record; a field of several values is a tuple."""
    out = {}
    for f in fields: c, many = form(f['type']); v = struct.unpack_from('<%d%s' % (many or 1, c), b, f['at']); out[f['name']] = v if many else v[0]
    return out


def aim(word):
    """The first word of an action: whom it is for, on whose side the hand begins, what the window shows, its show, and the upper bits."""
    return {'whom': word & 15, 'ours': word >> 4 & 1, 'window': word >> 5 & 7, 'show': word >> 8 & 0x1FF, 'rest': word >> 17 & 0xFFF, 'marks': word >> 29}


class Tables:
    def __init__(self, disc, schema=None):
        self.disc = disc; self.schema = schema or json.load(open(SCHEMA, encoding='utf-8')); self.tables = self.schema['tables']; self._files = {}; self._lines = {}

    # -- where things stand ------------------------------------------------------------------------------------------------------------------
    def file(self, name):
        if name not in self._files:
            if name == 'main': b = self.disc.program()
            else: b = self.disc.read(*map(int, name.split('/')))
            self._files[name] = b
        return self._files[name]

    def place(self, text):
        """(bytes, offset) of a place of the schema."""
        parts = text.split(':')
        if len(parts) == 3: return X.Archive(self.file(parts[0])).of(int(parts[1]))[int(parts[2])], 0
        return self.file(parts[0]), int(parts[1], 16) - BASES.get(parts[0], MENU)

    def bytes(self, name):
        t = self.tables[name]; b, at = self.place(t['place']); return b[at:at + t['record'] * t['count']]

    def line(self, base, place):
        key = base, place
        if key not in self._lines: b, at = self.place(base); self._lines[key] = T.words(b, at + place, None, True)
        return self._lines[key]

    # -- rows --------------------------------------------------------------------------------------------------------------------------------
    def row(self, name, i):
        """{field: value}; names and helps are read as text."""
        t = self.tables[name]; b = self.bytes(name)[t['record'] * i:][:t['record']]; out = values(t['fields'], b)
        for f in t['fields']:
            if f.get('text'): out[f['name']] = self.line(f['text'], out[f['name']])
        return out

    def rows(self, name): return [self.row(name, i) for i in range(self.tables[name]['count'])]

    def bits(self, kind, v): names = self.schema['bitsets'][kind]; return ', '.join((names[i] if i < len(names) and names[i] else 'bit %d' % i) for i in range(32) if v >> i & 1)

    def item(self, i): return '-' if i == 255 else self.row('items', i)['name']

    def ability(self, i): return self.row('support', i - 192)['name'] if i >= 192 else self.row('actions', i)['name']

    def character(self, i): return self.schema['characters'][i] if i < 12 else 'set %d' % i

    def entry(self, name, i):
        """The name of a row of a table."""
        t = self.tables[name]
        if name == 'items': return self.item(i)
        if t.get('names'): return self.entry(t['names'], i + t.get('first', 0))
        if t.get('characters'): return self.character(i)
        return self.row(name, i).get('name', '')

    def shown(self, f, v):
        """A value in words."""
        if f.get('text'): return v.replace('\n', ' / ')
        if f.get('bits'): return self.bits(f['bits'], v) or '-'
        if f.get('aim'): a = aim(v); return '%s%s, window %d, show %d, marks %d' % (AIMS.get(a['whom'], a['whom']), ' (ours first)' if a['ours'] else '', a['window'], a['show'], a['marks'])
        if f.get('set'): return self.bits('statuses', self.row('status_sets', v)['statuses']) or '-' if v < 64 else v
        if f.get('words'): return self.schema['words'][f['words']].get(str(v), v)
        if f.get('ability'): return self.ability(v) if v else '-'
        if f.get('list'):
            many = v if isinstance(v, tuple) else (v,); out = []
            for q in many:
                if f['list'] == 'items':
                    if q == 255 and f['name'] == 'sells': break
                    out.append(self.item(q))
                elif f['list'] == 'abilities': out.append(self.ability(q) if q else '-')
                else: out.append(self.row(f['list'], q).get('name') or '-')
            return ', '.join(out)
        return ' '.join(map(str, v)) if isinstance(v, tuple) else v

    def words(self, fields, row): return '; '.join('%s %s' % (f['name'], self.shown(f, row[f['name']])) for f in fields if f['name'] != 'name')

    # -- battles -----------------------------------------------------------------------------------------------------------------------------
    def battles(self): return [n for n in sorted(self.disc.folders[BATTLES]) if self.battle(n)]

    def battle(self, number):
        """{'head', 'groups', 'monsters', 'attacks', 'texts', 'left'} of a battle; None where the file holds no record. A group's places are only as many as it has monsters."""
        a = self.disc.archive(BATTLES, number); things = a.of(RECORD)
        if not things: return None
        (id, b), = things.items(); S = self.schema['battle']; head = values(S['head']['fields'], b); at = 8; out = {'number': id, 'head': head, 'groups': [], 'monsters': [], 'attacks': []}
        g = S['group']; p = g['places']
        for i in range(head['groups']):
            r = values(g['fields'], b[at:]); r['places'] = [values(p['fields'], b[at + p['at'] + p['record'] * j:]) for j in range(p['count'])]; out['groups'].append(r); at += g['record']
        texts = a.of(TEXTS); out['texts'] = T.Texts(next(iter(texts.values())), True) if texts else None
        line = lambda i: out['texts'].plain(i) if out['texts'] else ''
        for i in range(head['kinds']): r = values(S['monster']['fields'], b[at:]); r['name'] = line(i); r['raw'] = b[at:at + 116]; out['monsters'].append(r); at += 116
        for i in range(head['attacks']): r = values(self.tables['actions']['fields'], b[at:]); r['name'] = line(head['kinds'] + i); out['attacks'].append(r); at += 16
        out['left'] = b[at:]; return out

    # -- check -------------------------------------------------------------------------------------------------------------------------------
    def check(self):
        bad = []; every = list(self.tables.items()) + [('battle ' + k, dict(v, place=None)) for k, v in self.schema['battle'].items()]
        for name, t in every:
            at = 0; fields = sorted(t['fields'], key=lambda f: f['at'])
            for f in fields:
                if f['at'] != at: bad.append('%s: %s at %d, expected %d' % (name, f['name'], f['at'], at))
                at = f['at'] + width(f['type'])
            if 'places' in t: at += t['places']['count'] * t['places']['record']
            if at != t['record']: bad.append('%s: the fields end at %d of %d' % (name, at, t['record']))
            if t['place'] is None: continue
            b = self.bytes(name)
            if len(b) != t['record'] * t['count']: bad.append('%s: only %d bytes' % (name, len(b)))
            if t['place'].count(':') == 2 and len(self.place(t['place'])[0]) - len(b) != t.get('rest', 0): bad.append('%s: the thing is %d bytes, the table %d' % (name, len(self.place(t['place'])[0]), len(b)))
            for f in t['fields']:
                if not f.get('text'): continue
                buf, base = self.place(f['text'])
                for i in range(t['count']):
                    p, = struct.unpack_from('<H', b, t['record'] * i + f['at'])
                    if p and buf[base + p - 1] != 0xFF: bad.append('%s %d: %s is not the start of a line' % (name, i, f['name']))
        for n in self.battles():
            r = self.battle(n); lines = r['head']['kinds'] + r['head']['attacks']
            if r['left']: bad.append('battle %d: %d bytes behind its record' % (n, len(r['left'])))
            if r['head']['form'] != 7 or r['head']['rest6']: bad.append('battle %d: head %s' % (n, r['head']))
            if any(g['monsters'] > 4 or any(p['kind'] >= r['head']['kinds'] for p in g['places'][:g['monsters']]) for g in r['groups']): bad.append('battle %d: a group names a monster that is not there' % n)
            behind = len(r['texts'] or ()) - lines - sum(m['texts'] for m in r['monsters'])                   # lines all battles have, and others
            if behind < 0: bad.append('battle %d: %d texts for %d names and %d lines' % (n, len(r['texts'] or ()), lines, sum(m['texts'] for m in r['monsters'])))
        return bad


def main():
    A = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); A.add_argument('disc'); A.add_argument('--check', action='store_true'); A.add_argument('--list', action='store_true'); A.add_argument('--table'); A.add_argument('--row', type=int)
    A.add_argument('--battle', type=int); A.add_argument('--monsters', action='store_true')
    a = A.parse_args(); t = Tables(X.Disc(a.disc))
    if a.check:
        bad = t.check(); fields = [f for q in list(t.tables.values()) + list(t.schema['battle'].values()) for f in q['fields'] + q.get('places', {}).get('fields', [])]
        named = [f for f in fields if not f['name'].startswith(('unknown', 'rest')) and 'open' not in f.get('note', '')]
        print('\n'.join(bad[:40]) or 'ok: %d tables and the records of %d battles; %d of %d fields have a meaning' % (len(t.tables), len(t.battles()), len(named), len(fields))); return bool(bad)
    if a.list:
        for name, q in t.tables.items(): print('%-16s %-18s %3d x %2d  %s' % (name, q['place'], q['count'], q['record'], q['label']))
    if a.table:
        q = t.tables[a.table]
        for i in ([a.row] if a.row is not None else range(q['count'])): print('%3d %-18s %s' % (i + q.get('first', 0), t.entry(a.table, i), t.words(q['fields'], t.row(a.table, i))))
    if a.battle is not None:
        r = t.battle(a.battle); S = t.schema['battle']
        print('battle %d, record %d: %s' % (a.battle, r['number'], t.words(S['head']['fields'], r['head'])))
        for i, g in enumerate(r['groups']): print('group %d: weight %d, camera %d, AP %d: %s' % (i, g['weight'], g['camera'], g['ability_points'], ', '.join('%s at %d %d %d turned %d, marks %d' % (r['monsters'][p['kind']]['name'], p['x'], p['y'], p['z'], p['turn'], p['marks']) for p in g['places'][:g['monsters']])))
        for m in r['monsters']: print('monster %s: %s' % (m['name'], t.words(S['monster']['fields'], m)))
        for m in r['attacks']: print('attack %s: %s' % (m['name'], t.words(t.tables['actions']['fields'], m)))
    if a.monsters:
        seen = {}
        for n in t.battles():
            for m in t.battle(n)['monsters']: seen.setdefault((m['name'], m['raw']), (m, []))[1].append(n)
        for (name, raw), (m, where) in sorted(seen.items(), key=lambda q: (q[1][0]['level'], q[0][0])): print('%-18s level %2d HP %5d gil %5d exp %5d leaves %s; stolen %s; battles %s' % (name, m['level'], m['hp'], m['gil'], m['experience'], ', '.join(map(t.item, m['leaves'])), ', '.join(map(t.item, m['stolen'])), ' '.join(map(str, where))))


if __name__ == '__main__':
    sys.exit(main())
