#!/usr/bin/env python3
"""The game's own tables of the module ff7 (module/1), written from your disc of Final Fantasy VII (PlayStation, USA).

  python3 -B tools/ff7_module_tables.py --plan                # the tables and their columns; needs no disc
  python3 -B tools/ff7_module_tables.py DISC --out FOLDER     # FOLDER/tables/NAME.json, and the line for module.json
  python3 -B tools/ff7_module_tables.py --made-up 1 --out FOLDER   # the same tables with made-up numbers, for tests; needs no disc

A table of the module is a table of the kernel under the name the schema gives it (schemas/ff7_psx.json), column for column: nothing
is reckoned, renamed or left out, so a rule of FFSeraph reads what the game's own routine reads, and the reference rules here
(tools/ff7_rules.py, tools/ff7_materia.py) run on the same numbers. Names and help lines are the disc's words: the module is the
owner's game and stays on his machine. Maps, figures and the manifest are written by FFOracle's tools/ff7_module.py, which calls this
(--disc). Because no field is left out, `raw` gives a table of the kernel back byte for byte from a table of the module: that is how
the reference rules run on a module (tools/module_vectors.py), made up or real. One byte has no field in the schema: the fourth of an
attack, 255 in all 128 records of the disc [HIGH: read]; `raw` writes it back as that.
Evidence: docs/games/ff7-psx.md, docs/games/ff7-psx-rules.md. Read-only on the disc.
"""
import argparse, json, os, random, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ff7_psx as F

GAME = 'Final Fantasy VII'
#: table of the module -> (table of the schema, rows or None for all, list of names, list of help lines)
TABLES = {
    'characters': ('growth', 9, 'characters', None),            # the nine who grow; the names list goes on with two who do not
    'curves': ('curves', None, None, None),
    'growth_steps': ('growth_steps', None, None, None),
    'commands': ('commands', None, 'commands', 'command_help'),
    'attacks': ('attacks', None, 'attacks', 'magic_help'),
    'items': ('items', None, 'items', 'item_help'),
    'weapons': ('weapons', None, 'weapons', 'weapon_help'),
    'armour': ('armour', None, 'armour', 'armour_help'),
    'accessories': ('accessories', None, 'accessories', 'accessory_help'),
    'materia': ('materia', None, 'materia', 'materia_help'),
    'materia_effects': ('materia_effects', None, None, None),
}
#: what reads them; the columns a provider needs are fixed with its code (roadmap M4, M5)
READ_BY = {'characters': 'ff7-levels, ff7-limits', 'curves': 'ff7-levels', 'growth_steps': 'ff7-levels', 'commands': 'ff7-battle', 'attacks': 'ff7-battle, ff7-materia',
           'items': 'items', 'weapons': 'ff7-equipment', 'armour': 'ff7-equipment', 'accessories': 'ff7-equipment', 'materia': 'ff7-materia', 'materia_effects': 'ff7-materia'}


def kind(field):
    """A field of the schema as a column of the format: u8, i16, list:u8 ..."""
    of, _x, many = field['type'].partition('*')
    one = ('i' if of[0] == 's' else 'u') + of[1:]
    return 'list:' + one if many else one


def columns(schema, name):
    of, _rows, names, helps = TABLES[name]
    out = {'name': 'text'} if names else {}
    if helps: out['help'] = 'text'
    out.update((f['name'], kind(f)) for f in schema['tables'][of]['fields'])
    return out


def plan(schema):
    lines = ['%s, %s: %d tables of the kernel as tables of the module' % (GAME, schema['edition'], len(TABLES))]
    for name, (of, rows, _n, _h) in TABLES.items():
        t = schema['tables'][of]
        lines.append('  %-16s %3d rows  %s (read by %s)\n      %s' % (name, rows or t['count'], t['label'], READ_BY[name], ', '.join('%s %s' % kv for kv in columns(schema, name).items())))
    return '\n'.join(lines)


def tables(g):
    """{name: the table as the format writes it} from a disc (ff7_psx.Game)."""
    source = {'game': GAME, 'edition': g.schema['edition'], 'from': 'INIT/KERNEL.BIN and the main program of the owner\'s disc, by schemas/ff7_psx.json'}
    out = {}
    for name, (of, rows, names, helps) in TABLES.items():
        count = rows or g.schema['tables'][of]['count']
        named = g.names(names) if names else None
        told = g.texts(helps) if helps else None
        made = []
        for i in range(count):
            row = {}
            if named is not None: row['name'] = named[i] if i < len(named) else ''
            if told is not None: row['help'] = told[i] if i < len(told) else ''
            row.update(g.fields(of, i))
            made.append(row)
        out[name] = {'table': name, 'source': source, 'columns': columns(g.schema, name), 'rows': made}
    return out


#: bytes of a record that the schema gives no field, and what stands there in every record of the disc
GAPS = {'attacks': {3: 255}}


def raw(schema, name, t):
    """The kernel's table from a table of the module, byte for byte: every field back at its place (names and help lines are no part of it)."""
    s = schema['tables'][TABLES[name][0]]; size = s['record']; out = bytearray(size * len(t['rows']))
    for i, row in enumerate(t['rows']):
        for at, value in GAPS.get(name, {}).items(): out[size * i + at] = value
        for f in s['fields']:
            of, _x, many = f['type'].partition('*'); wide = int(of[1:]) // 8; v = row[f['name']]
            for k, x in enumerate(v if many else [v]): out[size * i + f['at'] + wide * k:size * i + f['at'] + wide * (k + 1)] = x.to_bytes(wide, 'little', signed=of[0] == 's')
    return bytes(out)


#: rows of the made-up tables: few, but number 25 of the accessories and the Materia the rules know by number must be there
MADE_UP = {'characters': 3, 'curves': 16, 'growth_steps': 3, 'commands': 32, 'attacks': 128, 'items': 16, 'weapons': 16, 'armour': 8, 'accessories': 32, 'materia': 96, 'materia_effects': 24}


def made_up(schema, seed=1):
    """Tables of the same names and columns with numbers of no game, shaped so that the rules have something to do: curves that exist,
    values a rule can lift, slots in pairs. For tests and examples; `raw` and the reference rules take them like real ones."""
    r = random.Random(seed); source = {'game': 'example', 'edition': 'made up for this page', 'from': 'made up by tools/ff7_module_tables.py --made-up %d' % seed}
    pick = lambda *values: r.choice(values)
    def slots():
        out = []
        while len(out) < 8: out += pick([2, 3], [6, 7], [1], [5], [0], [0, 0])
        return out[:8]
    def one(name, f, of):
        n, kind = f['name'], f['type'].partition('*')
        many = int(kind[2] or 1); top = (1 << int(kind[0][1:])) - 1
        if n.endswith('_curve'): v = [r.randrange(MADE_UP['curves'])]
        elif name == 'curves': v = [x for _k in range(8) for x in (r.randrange(1, 160), r.randrange(0, 256))]      # a, then b as the byte the game reads signed
        elif name == 'growth_steps': v = [r.randrange(0, 4) for _k in range(12)] if of == 0 else sorted(r.randrange(40, 160) for _k in range(12))
        elif n == 'slots': v = slots()
        elif n == 'attributes': v = [pick(0, 1, 2, 3, 4, 5, 255, 255) for _k in range(many)]
        elif n == 'gains': v = [r.randrange(0, 60) for _k in range(many)]
        elif n == 'status': v = [pick(255, 255, r.randrange(0, 0x45))]
        elif n == 'element_effect': v = [pick(0, 1, 2, 3, 255)]
        elif n == 'growth': v = [pick(0, 1, 2, 3, 5)]
        elif n == 'level_when_joining': v = [r.randrange(-3, 4)]
        elif kind[0][0] == 's': v = [r.randrange(-(top + 1) // 2, (top + 1) // 2) for _k in range(many)]
        else: v = [r.randrange(0, top + 1) for _k in range(many)]
        return v if kind[2] else v[0]
    out = {}
    for name, (of, _rows, names, helps) in TABLES.items():
        made = []
        for i in range(MADE_UP[name]):
            row = {}
            if names: row['name'] = 'Made-up %s %d' % (name, i)
            if helps: row['help'] = 'Of no game.'
            row.update((f['name'], one(name, f, i)) for f in schema['tables'][of]['fields'])
            made.append(row)
        out[name] = {'table': name, 'source': source, 'columns': columns(schema, name), 'rows': made}
    return out


def write(folder, made):
    """Writes tables/NAME.json below ``folder``; returns {name: file} for the manifest."""
    os.makedirs(os.path.join(folder, 'tables'), exist_ok=True)
    listed = {}
    for name, t in made.items():
        listed[name] = 'tables/%s.json' % name
        with open(os.path.join(folder, listed[name]), 'w', encoding='utf-8', newline='\n') as f: json.dump(t, f, ensure_ascii=False, indent=1); f.write('\n')
    return listed


def main():
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('disc', nargs='?', help='a disc image of Final Fantasy VII (USA), or its folder of files')
    p.add_argument('--plan', action='store_true', help='print the tables and their columns')
    p.add_argument('--out', help='the folder of the module: tables are written into FOLDER/tables')
    p.add_argument('--made-up', type=int, metavar='SEED', help='numbers of no game instead of a disc')
    a = p.parse_args()
    if a.plan:
        print(plan(F.data('schemas/ff7_psx.json'))); return 0
    if (not a.disc and a.made_up is None) or not a.out: p.error('a disc (or --made-up SEED) and --out are needed, or --plan')
    made = made_up(F.data('schemas/ff7_psx.json'), a.made_up) if a.made_up is not None else tables(F.Game(a.disc)); listed = write(a.out, made)
    for name, t in made.items(): print('%-16s %3d rows, %2d columns -> %s' % (name, len(t['rows']), len(t['columns']), listed[name]))
    print('for module.json: "sources": %s' % json.dumps({'game': GAME, 'edition': made['items']['source']['edition']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
