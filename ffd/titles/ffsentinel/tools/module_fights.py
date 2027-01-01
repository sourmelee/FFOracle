#!/usr/bin/env python3
"""Fights that wait at a place of a game module's maps: the reference rule (docs/modules/format.md, "Battles on the maps").

  python3 -B tools/module_fights.py MODULE     which fights wait where, and what comes by chance
  python3 -B tools/module_fights.py --rule     the rule in words

What comes by chance is each game's own rule (the door `encounters`); this table is one for all. The module is only read.
"""
import argparse, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RULE = """\
A step of the party that ends on another square asks, in this order, and the first that answers is all that happens:
 1. a way (tools/module_ways.py --rule): it is taken, and no battle comes on the square one leaves, nor on the one where one arrives;
 2. a fight of the table `fights` that waits on that square and is not `asked`: the first of the table;
 3. the rule of the door `encounters`, where the ruleset has one, the party can fight and the cheat for peace is off.

A FIGHT WAITS while it has not been won, and, when it `needs` a mark, once the fight with that mark is won. `mark` is what a saved game remembers;
two rows with one mark are one fight. An asked row with repeat=1 still waits after victory.
Rows that are not `there` in a new game are passed over.
Who has a `figure` is seen on the first square of the fight, looking `facing`, and closes that square until the fight is won.

THE PLAYER ASKS (Enter, A), and nobody who speaks and no chest answers (tools/module_people.py --rule, 1 and 2): a figure of a fight on the square before one;
an `asked` fight on one's own square; an `asked` fight on the square before one; then ways.

BEFORE it the lines `says` are spoken, then the battle begins. When it is won, the mark is kept and the lines `after` are spoken. Who gets away has not won: it
waits on. A battle that is lost ends the game: the player loads a saved one, begins anew or leaves."""
#: the columns the rule needs, and those it takes when they are there, with what holds without them
FIGHTS = ('map', 'x', 'y', 'battle', 'mark')
ALLOWED = {'wide': 1, 'high': 1, 'needs': -1, 'asked': 0, 'figure': None, 'facing': 1, 'there': 1, 'says': (), 'after': ()}
#: the kinds builders write them in
COLUMNS = {'map': 'ref:maps', 'x': 'i16', 'y': 'i16', 'wide': 'u16', 'high': 'u16', 'battle': 'ref:battles', 'mark': 'u16', 'needs': 'i32', 'asked': 'u8', 'figure': 'ref:figures', 'facing': 'u8', 'there': 'u8',
           'says': 'list:ref:talk', 'after': 'list:ref:talk'}


def full(row): return {**ALLOWED, **row}
def waits(row, won): r = full(row); return bool(r['there']) and (r.get('repeat') == 1 or r['mark'] not in won) and (r['needs'] < 0 or r['needs'] in won)
def holds(row, x, y): r = full(row); return r['x'] <= x < r['x'] + r['wide'] and r['y'] <= y < r['y'] + r['high']
def at(rows, where, x, y, asked, won=()): return next((r for r in rows if r['map'] == where and full(r)['asked'] == asked and holds(r, x, y) and waits(r, won)), None)


def of_recipe(book, source, said, talk):
    """The table `fights` of a recipe whose squares are set by hand (VII, VIII, IX): `fights` with map, at (x, y, wide, high), battle, mark and what stands in ALLOWED; `figure` and `facing` by name. `said(lines)` gives the pages
    [(speaker, text)] of what stands in `says` and `after`; `talk`: a module_people.Talk, filled on."""
    row = {m['name']: i for i, m in enumerate(book['maps'])}; lands = {m['name']: m['walls'] for m in book['maps']}; figures = [f['name'] for f in book['figures']]; out = []
    for n, f in enumerate(book.get('fights', [])):
        x, y, wide, high = f['at']; walls = lands[f['map']]
        if not (0 <= x and 0 <= y and x + wide <= len(walls[0]) and y + high <= len(walls)): raise ValueError('fight %d of the recipe lies beside the map %s' % (n, f['map']))
        out.append({'map': row[f['map']], 'x': x, 'y': y, 'wide': wide, 'high': high, 'battle': f['battle'], 'mark': f['mark'], 'needs': f.get('needs', -1), 'asked': f.get('asked', 0), 'figure': figures.index(f['figure']) if f.get('figure') else None,
                    'facing': ('up', 'down', 'left', 'right').index(f.get('facing', 'down')), 'there': f.get('there', 1), 'from': f.get('from', 0), 'before': f.get('before', -1), **{k: talk.of(said(f[k])) if f.get(k) else [] for k in ('says', 'after')}})
    told = any(k in f for f in book.get('fights', []) for k in ('from', 'before')); columns = {**COLUMNS, **({'from': 'i32', 'before': 'i32'} if told else {})}
    if not told: out = [{k: v for k, v in r.items() if k in COLUMNS} for r in out]
    if any('repeat' in f for f in book.get('fights', [])):
        columns['repeat'] = 'u8'
        for row, f in zip(out, book['fights']): row['repeat'] = f.get('repeat', 0)
    return {'table': 'fights', 'source': dict(source, **{'from': "the battles the game's own scripts begin; the squares by hand (the recipe)"}), 'columns': columns, 'rows': out}


def check(tables, need):
    """The table `fights`, when it has the column `mark`; `need(true, sentence)` refuses."""
    t = tables.get('fights')
    if t is None or 'mark' not in t['kinds']: return
    kinds = t['kinds']
    for c in FIGHTS: need(c in kinds, f'fights has no column {c}')
    need('maps' in tables and tables['maps']['kinds'].get('map') == ('text',), 'the table fights needs the table maps with a column map, the names of the files')
    need(kinds['battle'][0] == 'ref', 'fights.battle is a ref to the table of battles')
    for c in ('says', 'after'): need(c not in kinds or kinds[c] == ('list', 'ref', 'talk'), f'fights.{c} is list:ref:talk')
    need('figure' not in kinds or kinds['figure'] == ('ref', 'figures'), 'fights.figure is ref:figures')
    for c in (*FIGHTS, *ALLOWED): need(c in ('says', 'after') or c not in kinds or kinds[c][0] not in ('text', 'list'), f'fights.{c} is a number')
    within = {'wide': (1, 1024), 'high': (1, 1024), 'mark': (0, 65535), 'needs': (-1, 65535), 'asked': (0, 1), 'facing': (0, 3), 'there': (0, 1), 'x': (-4096, 4096), 'y': (-4096, 4096)}
    marks = {r['mark'] for r in t['rows']}
    need('repeat' not in kinds or kinds['repeat'] == ('u8',), 'fights.repeat is u8')
    for n, row in enumerate(t['rows']):
        need(row.get('repeat', 0) in (0, 1) and (not row.get('repeat') or row.get('asked')), f'fights row {n} can repeat only an asked fight')
        for c in ('map', 'battle'): need(row[c] is not None, f'fights row {n}: {c} is no row of its table')
        for c, (least, most) in within.items(): need(c not in row or row[c] is not None and least <= row[c] <= most, f'fights row {n}: {c} is {least} to {most}, not {row.get(c)}')
        need(full(row)['needs'] < 0 or full(row)['needs'] in marks and full(row)['needs'] != row['mark'], f"fights row {n} waits for the mark {full(row)['needs']}, which no other fight has")


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument('module', nargs='?'); p.add_argument('--rule', action='store_true'); a = p.parse_args()
    if a.rule: print(RULE); return 0
    if not a.module: p.error('the folder of a module is needed')
    import module_check as M
    try: _m, tables = M.load(a.module)
    except M.Wrong as e: print('Wrong:', e); return 1
    maps = [r.get('title') or r['map'] for r in tables['maps']['rows']] if 'maps' in tables else []; monsters = [r['name'] for r in tables['monsters']['rows']] if 'monsters' in tables else []
    def who(n):
        row = tables['battles']['rows'][n] if 'battles' in tables else {}; names = [monsters[m] if m < len(monsters) else str(m) for m in row.get('monsters') or row.get('kinds') or []]
        return '%d (%s)' % (n, ', '.join('%s%s' % (k, ' x %d' % names.count(k) if names.count(k) > 1 else '') for k in dict.fromkeys(names)))
    shares = lambda r: r['weights'] if 'weights' in r else [b - a for a, b in zip([0, *r['upto']], [*r['upto'], 256])]                     # of VII in 64, of IX in 256
    for r in tables.get('fights', {'rows': []})['rows']: r = full(r); print(f"waits: {maps[r['map']]}, {r['x']},{r['y']} ({r['wide']} x {r['high']}){', asked' if r['asked'] else ''}{', once %d is won' % r['needs'] if r['needs'] >= 0 else ''}: battle {who(r['battle'])}, mark {r['mark']}")
    for r in tables.get('encounters', {'rows': []})['rows']:
        if 'battles' in r: print(f"by chance: {maps[r['map']]}{' at %d,%d (%d x %d)' % (r['x'], r['y'], r['wide'], r['high']) if r['wide'] else ''}{', the second table' if r.get('second') else ''}{', rate %d' % r['rate'] if 'rate' in r else ''}: " + '; '.join('%s: %d' % (who(b), w) for b, w in zip(r['battles'], shares(r)) if w))
    return 0


if __name__ == '__main__': sys.exit(main())
