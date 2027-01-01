#!/usr/bin/env python3
"""A saved game of a module (*.ffmsave) read by itself: a second reader beside FFSeraph's (its src/neutral/save.h has the layout). Stdlib only.

  python3 -B tools/module_save.py FILE ... [--module DIR/modules/ID]     what the game holds, in lines; with the module by its names
  python3 -B tools/module_save.py --self-test                            damaged files must be refused

Every chunk is read to its last byte. A chunk this reader does not know is named with its size and flags. Read-only.
"""
import argparse
import os
import struct
import sys
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, HERE)
NEEDED = 'GAME', 'META', 'CARD', 'SPOT', 'RULE', 'CHAR', 'GAMS'
FACING = 'up', 'down', 'left', 'right'
NEWEST = {'JOBS': 2}  # chunks with more than one version; JOBS 2 has what is set in cells (docs/modules/ffd.md)


class Reader:
    def __init__(self, b): self.b, self.at = b, 0

    def take(self, n):
        if self.at + n > len(self.b): raise ValueError('a part ends too early')
        self.at += n
        return self.b[self.at - n:self.at]

    def u8(self): return self.take(1)[0]
    def u16(self): return struct.unpack('<H', self.take(2))[0]
    def u32(self): return struct.unpack('<I', self.take(4))[0]
    def i32(self): return struct.unpack('<i', self.take(4))[0]
    def u64(self): return struct.unpack('<Q', self.take(8))[0]
    def text(self): return self.take(self.u16()).decode('utf-8')
    def row(self): return [self.i32() for _ in range(self.u32())]
    def flags(self): return [bool(self.u8()) for _ in range(self.u32())]

    def end(self):
        if self.at != len(self.b): raise ValueError(f'{len(self.b) - self.at} bytes are left')


def chunks(b):
    """The file's chunks by name: (flags, bytes). Raises ValueError when it is not whole."""
    if b[:4] != b'FFMS': raise ValueError('no saved game of a module')
    if len(b) < 16: raise ValueError('it ends in its head')
    version, count, size, crc = struct.unpack('<HHII', b[4:16])
    if version != 1: raise ValueError(f'version {version}')
    if size != len(b): raise ValueError(f'{len(b)} bytes, and it says {size}')
    if zlib.crc32(b[16:]) != crc: raise ValueError('the check does not match')
    r, out = Reader(b[16:]), {}
    for _ in range(count):
        name = r.take(4).decode('latin-1'); flags = r.u32()
        if name in out: raise ValueError(f'{name} is there twice')
        out[name] = flags, r.take(r.u32())
    r.end()
    missing = [n for n in NEEDED if n not in out]
    if missing: raise ValueError('missing: ' + ', '.join(missing))
    return out


def bag(r):
    """[(place, table, row, how many)] of a bag: what lies in it stands by its table and row."""
    tables = [r.text() for _ in range(r.u16())]
    return [(r.u32(), tables[r.u16()], r.i32(), r.i32()) for _ in range(r.u32())]


def stones(r): return {r.u32(): (r.i32(), r.u32()) for _ in range(r.u32())}


def read(b):
    """All of it as plain values, each chunk under its name."""
    out, parts = {}, chunks(b)
    for name, (flags, data) in parts.items():
        r = Reader(data)
        if name == 'GAME': v = {'id': r.text(), 'saves': r.u32(), 'ruleset': r.text(), 'title': r.text(), 'version': r.text()}
        elif name == 'META': v = {'saved at': r.u64(), 'seconds': r.u32(), 'FFSeraph': r.text()}
        elif name == 'CARD': v = {'leader': r.text(), 'level': r.i32(), 'party': r.row(), 'jobs': r.row(), 'place': r.text()}
        elif name == 'SPOT': v = {'map': r.text(), 'x': r.i32(), 'y': r.i32(), 'facing': r.u32(), 'behind': [(r.text(), r.i32(), r.i32()) for _ in range(r.u32())]}
        elif name == 'RULE': v = {'values': [r.text() for _ in range(r.u16())], 'places': [r.text() for _ in range(r.u16())], 'levels': bool(r.u8())}
        elif name == 'CHAR':
            v = [{'row': r.i32(), 'level': r.i32(), 'experience': r.u32(), 'own': r.row(), 'added': r.row(), 'hp': r.i32(), 'mp': r.i32(), 'mood': r.i32(), 'worn': r.row()}
                 for _ in range(r.u32())]
        elif name == 'GAMS':
            v = {'party': r.row(), 'known': r.flags(), 'bag': bag(r)}
            v.update({'gil': r.u32(), 'chance': r.u32(), 'order of spells': r.i32()})
        elif name in ('STON', 'JOBS', 'HELD', 'GRDN', 'LIMT', 'LRND', 'MADE', 'CHST', 'BTLS', 'ROAD', 'PRTS', 'LEVL', 'RIDE', 'STRY', 'TALE'):
            version = r.u16()
            if not 1 <= version <= NEWEST.get(name, 1): raise ValueError(f'{name} is version {version}')
            if name == 'STON': v = {'characters': [stones(r) for _ in range(r.u32())], 'stock': stones(r)}
            elif name == 'JOBS':
                v = {'to choose from': r.flags(), 'characters': [
                    {'job': r.i32(), 'points': r.i32(), 'jobs': [(r.i32(), r.i32(), r.i32()) for _ in range(r.u32())], 'abilities': r.flags(), 'spells': r.flags(),
                     'cells': r.row() if version > 1 else []} for _ in range(r.u32())]}
            elif name == 'HELD':
                v = [{'held': [(r.i32(), r.i32()) for _ in range(r.u32())], 'junctions': r.row(), 'commands': r.row(), 'abilities': r.row()} for _ in range(r.u32())]
            elif name == 'GRDN':
                v = {'guardians': [{'here': bool(r.u8()), 'experience': r.u32(), 'hp': r.i32(), 'knows': sum(r.u32() << 32 * k for k in range(4)), 'points': r.row(), 'learning': r.i32(),
                                    'forgotten': r.u32()} for _ in range(r.u32())], 'characters': [{'with': r.u32(), 'bonds': r.row()} for _ in range(r.u32())]}
            elif name == 'LIMT': v = [{'level': r.i32(), 'gauge': r.i32(), 'known': r.u32(), 'beaten': r.i32(), 'used': r.row()} for _ in range(r.u32())]
            elif name == 'LRND': v = [{'points': r.row(), 'set': r.flags()} for _ in range(r.u32())]
            elif name == 'CHST': v = r.row()
            elif name == 'LEVL':  # on which level of its map each square of SPOT lies; there only when one of them is not the first
                v = {'party': r.u8(), 'behind': [r.u8() for _ in out['SPOT']['behind']]} if 'SPOT' in out else None
                if v is None or max(v['party'], *v['behind'], 0) not in (1, 2, 3): raise ValueError('LEVL says nothing, or names a level no map has')
            elif name == 'BTLS': v = {'left by scripts': [r.u8() for _ in range(r.u32())], 'run from': r.u32(), 'in the back row': r.flags()}
            elif name == 'ROAD': v = {'kept by the rule of the way': r.row(), 'fights won': r.row(), 'no battles': bool(r.u8())}
            elif name == 'RIDE': v = {'sits in': r.i32(), 'vehicles': [{'name': r.text(), 'here': bool(r.u8()), 'waits on': r.text(), 'x': r.i32(), 'y': r.i32()} for _ in range(r.u32())]}
            elif name == 'STRY': v = {'number': r.i32(), 'marks': r.row(), 'countdown': r.i32()}
            elif name == 'TALE': v = {'names': [r.text() for _ in range(r.u32())], 'story': bytes(r.u8() for _ in range(r.u32()))}  # its bytes: FFSeraph src/neutral/story_field.h
            elif name == 'PRTS':  # the parties and bags that wait; the party that is led and the bag that is carried are in GAMS, what is known with that bag is here
                many, led = r.u32(), r.i32(); v = {'led': led, 'parties': [r.row() for _ in range(many)]}; many, carried = r.u32(), r.i32()
                v.update({'carried': carried, 'bags': [{**({} if k == carried else {'bag': bag(r), 'gil': r.u32()}), 'abilities': r.flags(), 'spells': r.flags()} for k in range(many)]})
                if not (0 <= led < len(v['parties']) and 0 <= carried < many) or v['parties'][led]: raise ValueError('PRTS: the party that is led waits, or is not there')
            else: v = {'cards': r.row(), 'designs': r.flags(), 'shops visited': r.flags()}
        else:
            out[name] = f'not known to this reader: {len(data)} bytes' + (', and it must be known' if flags & 1 else ''); continue
        try: r.end()
        except ValueError as e: raise ValueError(f'{name}: {e}') from None
        out[name] = v
    many = len(out['CHAR'])
    for c in out['CHAR']:
        if len(c['own']) != len(out['RULE']['values']) or len(c['added']) != len(c['own']) or len(c['worn']) != len(out['RULE']['places']): raise ValueError('a character does not fit the names of RULE')
    if any(not -1 <= p < many for p in out['GAMS']['party']): raise ValueError('the party has somebody who is not there')
    return out


def lines(s, names=None):
    names = names or (lambda table, row: f'{table} {row}')
    g, m, at = s['GAME'], s['META'], s['SPOT']
    yield f"{g['title']} ({g['id']}, saves {g['saves']}, rules {g['ruleset']}, version {g['version']}), by FFSeraph {m['FFSeraph']}"
    yield f"saved {time.strftime('%Y-%m-%d %H:%M', time.localtime(m['saved at']))}, played {m['seconds'] // 3600}:{m['seconds'] // 60 % 60:02}"
    yield f"stands on {at['map'] or 'no map'} {at['x']},{at['y']}, looks {FACING[at['facing']]}" + (f", level {s['LEVL']['party']}" if 'LEVL' in s else '') + (f" ({s['CARD']['place']})" if s['CARD']['place'] else '') + f"; {len(at['behind'])} squares to come back to"
    game, rule = s['GAMS'], s['RULE']
    yield f"gil {game['gil']}, {len(game['bag'])} kinds in the bag, {sum(game['known'])} of {len(s['CHAR'])} characters met"
    jobs = s['JOBS']['characters'] if 'JOBS' in s else []
    for who in game['party']:
        if who < 0: yield '  -'; continue
        c = s['CHAR'][who]
        yield (f"  {names('characters', who)}: level {c['level']}, experience {c['experience']}, HP {c['hp']}, MP {c['mp']}; " +
               ', '.join(f'{n} {v}' for n, v in zip(rule['values'], c['own'])) + '; wears ' + ', '.join(f'{n} {v if v >= 0 else "-"}' for n, v in zip(rule['places'], c['worn'])) +
               (f"; job {jobs[who]['job']}, cells {' '.join(map(str, jobs[who]['cells']))}" if jobs and jobs[who]['cells'] else ''))
    if 'PRTS' in s:
        p = s['PRTS']
        yield f"party {p['led']} is led, bag {p['carried']} is carried"
        for k, party in enumerate(p['parties']):
            if k != p['led'] and any(who >= 0 for who in party): yield f"  party {k} waits: " + ', '.join(names('characters', who) if who >= 0 else '-' for who in party)
        for k, b in enumerate(p['bags']):
            known = f"{sum(b['abilities'])} abilities and {sum(b['spells'])} spells known to all who carry it"
            yield f"  bag {k}: " + (known if k == p['carried'] else f"gil {b['gil']}, {len(b['bag'])} kinds, {known}")
    if 'CHST' in s: yield f"{len(s['CHST'])} chests opened: " + ' '.join(map(str, s['CHST'][:40])) + (' ...' if len(s['CHST']) > 40 else '')
    if 'ROAD' in s: yield f"{len(s['ROAD']['fights won'])} fights at a place won" + (', no battle comes on the way' if s['ROAD']['no battles'] else '')
    if 'RIDE' in s:
        ride = s['RIDE']; yield 'sits in ' + (ride['vehicles'][ride['sits in']]['name'] if ride['sits in'] >= 0 else 'no vehicle') + '; ' + (', '.join(f"{v['name']} " + (f"waits on {v['waits on']} {v['x']},{v['y']}" if v['waits on'] else 'goes with the party') for v in ride['vehicles'] if v['here']) or 'none is there')
    if 'MADE' in s: yield f"{sum(s['MADE']['cards'])} cards, {sum(s['MADE']['designs'])} things known how to make, {sum(s['MADE']['shops visited'])} shops visited"
    more = [n if not isinstance(s[n], str) else f'{n} ({s[n]})' for n in s if n not in NEEDED]
    if more: yield 'also: ' + ', '.join(more)


def self_test():
    def text(t): return struct.pack('<H', len(t)) + t.encode()
    def row(*v): return struct.pack('<I', len(v)) + b''.join(struct.pack('<i', x) for x in v)
    def pack(parts):
        body = b''.join(n.encode() + struct.pack('<II', f, len(d)) + d for n, f, d in parts)
        return b'FFMS' + struct.pack('<HHII', 1, len(parts), 16 + len(body), zlib.crc32(body)) + body
    parts = [('GAME', 1, text('module-x') + struct.pack('<I', 1) + text('x') + text('X') + text('1')), ('META', 1, struct.pack('<QI', 0, 60) + text('0')),
             ('CARD', 1, text('A') + struct.pack('<i', 1) + row(0) + row(-1) + text('')), ('SPOT', 1, text('room') + struct.pack('<iiII', 1, 2, 3, 0)),
             ('RULE', 1, struct.pack('<H', 1) + text('hp') + struct.pack('<H', 0) + b'\1'), ('CHAR', 1, struct.pack('<IiiI', 1, 0, 1, 0) + row(9) + row(0) + struct.pack('<iii', 9, 0, 0) + row()),
             ('GAMS', 1, row(0) + struct.pack('<I', 1) + b'\1' + struct.pack('<H', 1) + text('items') + struct.pack('<IIHii', 1, 0, 0, 3, 7) + struct.pack('<IIi', 5, 1, 0)), ('LEVL', 1, struct.pack('<HB', 1, 2)), ('LATE', 0, b'??')]
    good = pack(parts); read(good); wrong = 0
    for level in (b'\0', b'\4', b'\1\1', b''):
        try: read(pack([(n, f, struct.pack('<H', 1) + level if n == 'LEVL' else d) for n, f, d in parts])); wrong += 1
        except ValueError: pass
    for bad in [good[:n] for n in range(len(good))] + [good + b'\0'] + [good[:i] + bytes([good[i] ^ 1 << k]) + good[i + 1:] for i in range(len(good)) for k in range(8)] + [pack(parts[1:]), pack(parts + parts[:1])]:
        try: read(bad)
        except (ValueError, IndexError): continue
        wrong += 1
    print('ok' if not wrong else f'{wrong} damaged files were taken')
    return 1 if wrong else 0


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument('files', nargs='*'); p.add_argument('--module', help="the module's folder, for its names"); p.add_argument('--self-test', action='store_true')
    a = p.parse_args()
    if a.self_test: return self_test()
    if not a.files: p.error('name a saved game, or --self-test')
    names = None
    if a.module:
        import module_check
        with open(os.path.join(a.module, 'tables.ffmd'), 'rb') as f: rows = module_check.read(f.read()).get('characters', {}).get('rows', [])
        names = lambda table, row: rows[row].get('name') or f'{table} {row}' if row < len(rows) else f'{table} {row}'  # noqa: E731
    bad = 0
    for path in a.files:
        try:
            with open(path, 'rb') as f: b = f.read()
            print('\n'.join(lines(read(b), names)))
        except (OSError, ValueError, IndexError) as e: print(f'{path}: {e}'); bad = 1
    return bad


if __name__ == '__main__': sys.exit(main())
