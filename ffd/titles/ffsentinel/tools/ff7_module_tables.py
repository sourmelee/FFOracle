#!/usr/bin/env python3
"""The game's own tables of the module ff7 (module/1), written from your disc of Final Fantasy VII (PlayStation, USA).

  python3 -B tools/ff7_module_tables.py --plan                # the tables and their columns; needs no disc
  python3 -B tools/ff7_module_tables.py DISC --out FOLDER     # FOLDER/tables/NAME.json, and the line for module.json

A table of the module is a table of the kernel under the name the schema gives it (schemas/ff7_psx.json), column for column: nothing
is reckoned, renamed or left out, so a rule of FFSeraph reads what the game's own routine reads, and the reference rules here
(tools/ff7_rules.py, tools/ff7_materia.py) run on the same numbers. Names and help lines are the disc's words: the module is the
owner's game and stays on his machine. Maps, figures and the manifest are written by FFOracle's tools/ff7_module.py, which calls this
(--disc).
Evidence: docs/games/ff7-psx.md, docs/games/ff7-psx-rules.md. Read-only on the disc.
"""
import argparse, json, os, sys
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
    a = p.parse_args()
    if a.plan:
        print(plan(F.data('schemas/ff7_psx.json'))); return 0
    if not a.disc or not a.out: p.error('a disc and --out are needed (or --plan)')
    made = tables(F.Game(a.disc)); listed = write(a.out, made)
    for name, t in made.items(): print('%-16s %3d rows, %2d columns -> %s' % (name, len(t['rows']), len(t['columns']), listed[name]))
    print('for module.json: "sources": %s' % json.dumps({'game': GAME, 'edition': made['items']['source']['edition']}))
    return 0


if __name__ == '__main__':
    sys.exit(main())
